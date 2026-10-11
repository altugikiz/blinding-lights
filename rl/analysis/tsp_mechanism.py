"""
tsp_mechanism.py (branch tsp-diag) — D2 read-only mechanism diagnostics.
Re-runs V3bmg60_s0, mptsp_mg60 (MP+TSP headlink), maxpressure_mg60 (plain MP headlink) on
seeds 2001-2020 at 1.5x and 2x, both windows, with the SAME settings as PROTOCOL_TSP.md and
NO change to controller logic. For each episode it:
  - returns the authoritative car E3 / tram delay (for the determinism check vs per_episode.csv),
  - hooks a per-second observer that records, every sim second: the TLS phase, the tram
    stop-line wait (recomputed with an independent ZoneFeatureComputer — same function the RL
    obs/MP+TSP use), and each tram's position/presence on its approach lane.
From these it derives, per episode:
  (a) # decisions with T_max force active (wait>=60) and whether each phase-1 service was
      "forced" (wait>=60 at the decision that started it);
  (b) tram stop-line wait at the instant phase 1 starts;
  (c) per tram arrival: time from first detection (on the approach lane, RL obs definition) to
      the start of the phase-1 green that serves it.
Writes rl/results/tsp_diag/mechanism.csv (per-episode aggregates) and prints the summary table.
"""
from __future__ import annotations
import os, sys, csv, types
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))

import numpy as np, pandas as pd
import evaluation as ev
import eval_v2net as E2
from eval_v2net_c import V2SNET, JCD_FREE_SPD
from masked_dqn import MaskedDQN
from max_pressure import MaxPressureController
from mp_tsp import MPTSPController, T_MAX
from sumo_rl import SumoEnvironment
from approach_defs import TARGET_TLS, GREEN_PHASE_STATES, TRAM_APPROACHES
from tls_env import ZoneFeatureComputer
import eval_tsp as ET

REPO = Path(__file__).resolve().parents[2]
DELTA = 5
PHASE1 = GREEN_PHASE_STATES[1]
TRAM_LANES = {"t30": TRAM_APPROACHES["tram_t3_0"]["lane"], "t31": TRAM_APPROACHES["tram_t3_1"]["lane"]}
CTRL = {
    "V3bmg60_s0": ("dqn", 60, "V3bmg60_s0_ck_200000.zip", True),   # has T_max force rule
    "mptsp_mg60": ("mptsp", 60, None, True),                        # has T_max force rule
    "maxpressure_mg60": ("mp", 60, None, False),                    # NO tram rule
}

_REC = None


def _observer_factory():
    rec = {"sec": [], "state": [], "wait": [], "trams": {}}  # trams: vid -> [first_seen, lane]
    zf_holder = {}
    def hook(inner):
        zf = ZoneFeatureComputer(inner.sumo); zf.initialize()
        zf_holder["zf"] = zf; zf_holder["wait_state"] = {}
    return rec, zf_holder, hook


def run_episode_instrumented(label, density, seed, window):
    kind, mg, model_file, has_rule = CTRL[label]
    rec = {"state_at_sec": {}, "dec_wait": {}, "tram_first_seen": {}, "tram_present_secs": {}}
    zf = {"obj": None, "ws": {}}
    route = ET.demand_file(density, seed)

    orig = SumoEnvironment._sumo_step
    def _patched(self):
        orig(self)
        s = getattr(self, "sumo", None)
        if s is None: return
        try:
            t = int(s.simulation.getTime())
            if zf["obj"] is None:
                zf["obj"] = ZoneFeatureComputer(s); zf["obj"].initialize()
            st = s.trafficlight.getRedYellowGreenState(TARGET_TLS)
            rec["state_at_sec"][t] = st
            # decision-aligned stop-line wait: advance the accumulator ONCE per decision
            # (every DELTA=5 s), exactly as the env/MP+TSP call tram_max_stopline_wait.
            if t % DELTA == 0:
                rec["dec_wait"][t] = zf["obj"].tram_max_stopline_wait(zf["ws"], DELTA)
            for lane in TRAM_LANES.values():
                for v in s.lane.getLastStepVehicleIDs(lane):
                    if v not in rec["tram_first_seen"]:
                        rec["tram_first_seen"][v] = t
                    rec["tram_present_secs"].setdefault(v, []).append(t)
        except Exception:
            pass
    SumoEnvironment._sumo_step = _patched

    try:
        common = dict(net_file_override=V2SNET, route_file_override=route, jcd_free_spd=JCD_FREE_SPD)
        if kind == "dqn":
            m = MaskedDQN.load(str(REPO / "rl" / "models" / "final" / model_file))
            outgoing = int(m.observation_space.shape[0]) > 29
            r = ev.run_episode("dqn", density, seed, E2.TRAM[window], model=m,
                               tram_service_mask=True, tram_t_max=60.0, max_green=mg,
                               tram_force=True, obs_outgoing=outgoing, **common)
        elif kind == "mptsp":
            mp = MPTSPController(zone_m=200.0, min_green=10, max_green=mg, delta_time=5, mode="headlink")
            r = ev.run_episode("maxpressure", density, seed, E2.TRAM[window], mp_ctrl=mp,
                               tram_service_mask=False, max_green=mg, tram_force=False, **common)
        else:
            mp = MaxPressureController(zone_m=200.0, min_green=10, max_green=mg, delta_time=5, mode="headlink")
            r = ev.run_episode("maxpressure", density, seed, E2.TRAM[window], mp_ctrl=mp,
                               tram_service_mask=False, max_green=mg, tram_force=False, **common)
    finally:
        SumoEnvironment._sumo_step = orig

    # ---- derive mechanism metrics from the per-second record ----
    secs = sorted(rec["state_at_sec"])
    dec_secs = sorted(rec["dec_wait"])
    def wait_at(t):  # decision-aligned wait at the latest decision second <= t
        cands = [d for d in dec_secs if d <= t]
        return rec["dec_wait"][cands[-1]] if cands else 0.0
    # phase-1 green-run starts: state==PHASE1 and previous recorded sec != PHASE1
    p1_starts = []; prev = None
    for t in secs:
        stt = rec["state_at_sec"][t]
        if stt == PHASE1 and prev != PHASE1:
            p1_starts.append(t)
        prev = stt
    waits_at_p1 = [wait_at(t0) for t0 in p1_starts]
    # forced == wait>=T_max at the serving decision AND the controller actually has the rule
    forced_p1 = sum(1 for w in waits_at_p1 if w >= T_MAX) if has_rule else 0
    # decisions where the T_max force was active (wait>=60) — only meaningful if has_rule
    force_active = (sum(1 for d in dec_secs if rec["dec_wait"][d] >= T_MAX) if has_rule else 0)
    # per-tram detection -> first phase-1 start after detection while present
    det_to_serve = []
    for vid, t_first in rec["tram_first_seen"].items():
        present = rec["tram_present_secs"].get(vid, [])
        last_present = max(present) if present else t_first
        served = next((t0 for t0 in p1_starts if t_first <= t0 <= last_present + DELTA), None)
        if served is not None:
            det_to_serve.append(served - t_first)
    return r, dict(
        has_rule=int(has_rule), n_p1=len(p1_starts), forced_p1=forced_p1,
        force_active_decisions=force_active,
        wait_p1_median=float(np.median(waits_at_p1)) if waits_at_p1 else float("nan"),
        wait_p1_p90=float(np.percentile(waits_at_p1, 90)) if waits_at_p1 else float("nan"),
        det_serve_median=float(np.median(det_to_serve)) if det_to_serve else float("nan"),
        det_serve_p90=float(np.percentile(det_to_serve, 90)) if det_to_serve else float("nan"),
        n_tram_served=len(det_to_serve),
    )


def main():
    ref = pd.concat([pd.read_csv(f) for f in
                     (REPO / "rl" / "results" / "tsp" / "per_episode").glob("*_episode.csv")],
                    ignore_index=True)
    # per_episode stores window as int (809 / 1700)
    refk = {(row.label, row.density, int(row.seed), int(row.window)):
            (float(row.car_e3), float(row.tram_delay)) for row in ref.itertuples()}
    WIN_INT = {"0809": 809, "1700": 1700}
    rows = []; mismatches = 0
    for label in CTRL:
        for density in ["1.5x", "2x"]:
            for seed in range(2001, 2021):
                for window in ["0809", "1700"]:
                    r, mech = run_episode_instrumented(label, density, seed, window)
                    ref_e3, ref_tram = refk[(label, density, seed, WIN_INT[window])]
                    de = abs(ref_e3 - r["e3_mean"]); dt = abs(ref_tram - r["tram_delay_mean"])
                    ok = de < 1e-6 and dt < 1e-6
                    if not ok: mismatches += 1; print(f"MISMATCH {label} {density} {seed} {window}: "
                                                       f"e3 {ref_e3} vs {r['e3_mean']}, tram {ref_tram} vs {r['tram_delay_mean']}")
                    rows.append(dict(label=label, density=density, seed=seed, window=window,
                                     car_e3=r["e3_mean"], tram_delay=r["tram_delay_mean"],
                                     det_match=int(ok), **mech))
    df = pd.DataFrame(rows)
    outd = REPO / "rl" / "results" / "tsp_diag"; outd.mkdir(parents=True, exist_ok=True)
    df.to_csv(outd / "mechanism.csv", index=False)
    print(f"\nDETERMINISM: {len(df)-mismatches}/{len(df)} episodes match per_episode.csv exactly")
    if mismatches:
        print("STOP: determinism check failed"); return
    print(f"\n{'controller':17}{'D':5}{'p1/ep':>7}{'forced/ep':>10}{'%p1 forced':>11}"
          f"{'wait@p1 med/p90':>18}{'det->serve med/p90':>20}")
    for label in CTRL:
        for density in ["1.5x", "2x"]:
            g = df[(df.label == label) & (df.density == density)]
            p1 = g.n_p1.mean(); fc = g.forced_p1.mean()
            pct = 100 * g.forced_p1.sum() / g.n_p1.sum() if g.n_p1.sum() else float("nan")
            print(f"{label:17}{density:5}{p1:>7.1f}{fc:>10.2f}{pct:>10.1f}%"
                  f"{g.wait_p1_median.median():>10.0f}/{g.wait_p1_p90.median():<7.0f}"
                  f"{g.det_serve_median.median():>11.0f}/{g.det_serve_p90.median():<7.0f}")


if __name__ == "__main__":
    main()

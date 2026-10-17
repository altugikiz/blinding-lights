"""
audit_item3_phase.py (branch final-audit) — ITEM 3: phase timing in the final configuration.

Re-runs (deterministic) the final RL model V3bD_w30_mg60_s0 and MP+pTSP mg60 D100 on 4 Study D
test seeds (8001-8004) x both windows x 1x/2x/3x, WITHOUT ambulance (ev.run_episode = the
measurement module of record, same path that produced study_d/test) and WITH one ambulance
(final-config TLSEnv + AmbulanceRule action mode, faithful copy of eval_ambulance_final.run_one
with added per-second force logging). Logs TLS state every second.

Per cell it records: determinism vs stored study_d test (no-amb only; STOP on mismatch), every
green interval's true duration, classification of every green < 10 s by cause, and transition
checks (yellow 3 s then all-red 3 s never skipped; no conflicting green via check_states b/c; no
green over max_green). Writes one JSON per cell under results/final_audit/item3/ (resumable) and
an aggregate item3_summary.json.

Read-only w.r.t. existing models/results. One process, nice.
"""
from __future__ import annotations
import os, sys, json, argparse, random, types
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import pandas as pd

import evaluation as ev
import eval_v2net as E2
from eval_v2net_c import V2SNET, JCD_FREE_SPD
from env_config import EnvConfig
from tls_env import TLSEnv
from masked_dqn import MaskedDQN
from mp_ptsp import MPPTSPController
from sumo_rl import SumoEnvironment
from junction_control_delay import JunctionControlDelayTracker
from approach_defs import TARGET_TLS, GREEN_PHASE_STATES
from signal_safety import check_states
from ambulance_rule import AmbulanceRule
import make_v2_demand, make_ambulance_v2 as MA

REPO = Path(__file__).resolve().parents[2]
OUTD = REPO/"rl"/"results"/"final_audit"/"item3"; OUTD.mkdir(parents=True, exist_ok=True)
DEM = OUTD/"demand"; DEM.mkdir(exist_ok=True); (OUTD/"amb").mkdir(exist_ok=True)
STORE = REPO/"rl"/"results"/"study_d"/"test"/"per_episode"
INV = {s: p for p, s in GREEN_PHASE_STATES.items()}
GREENS = set(GREEN_PHASE_STATES.values())
LEVELNUM = {"1x": 1.0, "2x": 2.0, "3x": 3.0}
OVERLAY = "--collision.check-junctions true --collision.action warn"
RLMODEL = REPO/"rl"/"models"/"final"/"V3bD_w30_mg60_s0.zip"
MAXGREEN = 60
MIN_GREEN = 10
YELLOW = 3
ALLRED = 3
APPROACH = "baha_north"
SEEDS = [8001, 8002, 8003, 8004]
WINDOWS = ["0809", "1700"]
DENS = ["1x", "2x", "3x"]
CTRLS = ["V3bD_w30_mg60_s0", "ptsp_mg60_D100"]


def demand(dens, seed):
    out = DEM/f"gen_{LEVELNUM[dens]}_{seed}.rou.xml"
    if not out.exists():
        make_v2_demand.generate(LEVELNUM[dens], seed, str(out))
    return str(out)


def amb_depart(seed, window, approach):
    rng = random.Random(f"{seed}|{window}|{approach}")
    return round(rng.uniform(600.0, 3000.0), 1)


def green_intervals_t(seq):
    """seq: list of (t,state). Return [(phase, dur_s, start_t, end_t)] for maximal green runs."""
    out = []
    cur = None; dur = 0; start = None; last = None
    for t, s in seq:
        g = INV.get(s)
        if g is not None and g == cur:
            dur += 1; last = t
        else:
            if cur is not None:
                out.append((cur, dur, start, last))
            cur = g; dur = 1 if g is not None else 0
            start = t if g is not None else None; last = t if g is not None else None
            if g is None:
                cur = None; dur = 0
    if cur is not None:
        out.append((cur, dur, start, last))
    return out


def transition_check(seq):
    """Between two different greens, require exactly YELLOW yellow seconds then ALLRED all-red.
    Returns dict with counts of good/bad transitions and examples."""
    allred_state = "r" * len(seq[0][1]) if seq else ""
    runs = []
    cur = None; dur = 0; start = None
    for t, s in seq:
        if s == cur:
            dur += 1
        else:
            if cur is not None:
                runs.append((cur, dur, start))
            cur = s; dur = 1; start = t
    if cur is not None:
        runs.append((cur, dur, start))
    # scan green -> (yellow)+ (allred)+ -> green transitions
    good = bad = 0; bad_ex = []
    i = 0
    while i < len(runs):
        st, dur, start = runs[i]
        if st in GREENS and i + 1 < len(runs):
            # look ahead until next green
            j = i + 1; yellow_s = 0; allred_s = 0; order_ok = True; seen_allred = False
            while j < len(runs) and runs[j][0] not in GREENS:
                rs, rdur, _ = runs[j]
                if "y" in rs or "Y" in rs:
                    if seen_allred:
                        order_ok = False  # yellow after all-red
                    yellow_s += rdur
                elif rs == allred_state:
                    seen_allred = True; allred_s += rdur
                j += 1
            if j < len(runs):  # found a following green
                if runs[j][0] == st:
                    # same green resumed (no real switch) -> not a phase transition; skip
                    i += 1; continue
                ok = (yellow_s == YELLOW and allred_s == ALLRED and order_ok)
                if ok:
                    good += 1
                else:
                    bad += 1
                    if len(bad_ex) < 10:
                        bad_ex.append({"t": start, "yellow_s": yellow_s, "allred_s": allred_s, "order_ok": order_ok})
        i += 1
    return {"good": good, "bad": bad, "bad_examples": bad_ex}


def classify_greens(gi, last_t, force_by_sec=None):
    """gi: [(phase,dur,start,end)]. force_by_sec: {sec: ('tram'|'amb'|None)} or None.
    Classify each green<10s. Returns counts dict + list of (phase,dur,start,cause)."""
    causes = {}
    details = []
    n = len(gi)
    for idx, (ph, dur, start, end) in enumerate(gi):
        if dur >= 10:
            continue
        cause = "other_unknown"
        if idx == 0:
            cause = "episode_start_initial"
        elif end is not None and end >= last_t - 1:
            cause = "episode_end_truncated"
        elif force_by_sec is not None:
            # any forced second within this interval?
            amb = any(force_by_sec.get(t) == "amb" for t in range(start, end + 1))
            tram = any(force_by_sec.get(t) == "tram" for t in range(start, end + 1))
            if amb:
                cause = "ambulance_rule"
            elif tram:
                cause = "tram_60s_force"
            else:
                cause = "green_only_quantum"
        else:
            # no force signal available (no-amb path): phase-1 short green may be tram-related
            cause = "green_only_quantum"
        causes[cause] = causes.get(cause, 0) + 1
        details.append({"phase": ph, "dur": dur, "start": start, "cause": cause})
    return causes, details


def over_max(gi):
    return [(ph, dur, start) for ph, dur, start, end in gi if dur > MAXGREEN]


# ───────────────────────── no-ambulance via ev.run_episode ─────────────────────────
def run_noamb(ctrl, dens, seed, window):
    route = demand(dens, seed); tram = E2.TRAM[window]
    seq = []; orig = SumoEnvironment._sumo_step
    def _h(self):
        orig(self); s = getattr(self, "sumo", None)
        if s is None:
            return
        try:
            seq.append((int(s.simulation.getTime()), s.trafficlight.getRedYellowGreenState(TARGET_TLS)))
        except Exception:
            pass
    SumoEnvironment._sumo_step = _h
    common = dict(net_file_override=V2SNET, route_file_override=route, jcd_free_spd=JCD_FREE_SPD,
                  all_red_s=ALLRED, decision_mode="green_only", extra_sumo_args=OVERLAY)
    try:
        if ctrl.startswith("V3bD"):
            mdl = MaskedDQN.load(str(RLMODEL))
            r = ev.run_episode("dqn", dens, seed, tram, model=mdl, tram_service_mask=True,
                               tram_t_max=60.0, max_green=MAXGREEN, tram_force=True, obs_outgoing=False, **common)
        else:
            mp = MPPTSPController(200.0, 10, MAXGREEN, 5, mode="headlink", D=100.0)
            r = ev.run_episode("maxpressure", dens, seed, tram, mp_ctrl=mp, tram_service_mask=False,
                               max_green=MAXGREEN, tram_force=False, **common)
    finally:
        SumoEnvironment._sumo_step = orig
    return r, seq


# ───────── with-ambulance: faithful copy of eval_ambulance_final.run_one + force log ─────────
def run_amb(ctrl, dens, seed, window):
    dep = amb_depart(seed, window, APPROACH)
    ambf = str(OUTD/"amb"/f"{APPROACH}_{seed}_{dep}.rou.xml"); MA.generate(APPROACH, dep, ambf)
    route = f"{demand(dens, seed)},{ambf}"; tram = E2.TRAM[window]
    rule = AmbulanceRule(D=200.0, H=15.0, mode="action", enabled=True)
    cfg = EnvConfig(obs_zone_m=200.0, reward_zone_m=200.0, enforce_max_green=True, max_green=MAXGREEN,
                    min_green=MIN_GREEN, yellow_time=YELLOW, delta_time=5, sim_seconds=3600, sumo_seed=seed,
                    use_trams=False, tram_service_mask=(ctrl == "V3bD_w30_mg60_s0"), tram_t_max=60.0,
                    all_red_s=ALLRED, decision_mode="green_only", reward_scale=1.0)
    env = TLSEnv(net_file=V2SNET, route_file=route, cfg=cfg, tram_route_file=tram)
    tag = f"{ctrl}_{dens}_{seed}_{window}"
    env._inner.additional_sumo_cmd = OVERLAY
    if ctrl == "V3bD_w30_mg60_s0":
        model = MaskedDQN.load(str(RLMODEL)); mp = None
        get_tram = lambda: getattr(env, "_tram_max_wait_s", 0.0) >= 60.0
    else:
        model = None; mp = MPPTSPController(zone_m=200.0, min_green=10, max_green=MAXGREEN, delta_time=5, mode="headlink", D=100.0)
        get_tram = lambda: False
    jcd = {"obj": None, "t": None}; states = []; force = {}
    orig = env._inner._sumo_step.__func__
    def patched(self):
        orig(self); t = int(float(self.sumo.simulation.getTime()))
        if jcd["obj"] is None:
            jcd["obj"] = JunctionControlDelayTracker(self.sumo, lane_free_spd=JCD_FREE_SPD)
        jcd["t"] = t; jcd["obj"].step(t)
        rule.observe(self.sumo, t, tram_waiting=get_tram())
        try:
            ryg = self.sumo.trafficlight.getRedYellowGreenState(TARGET_TLS); states.append((t, ryg))
            if rule.current_forced_phase() is not None:
                force[t] = "amb"
            elif get_tram():
                force[t] = "tram"
        except Exception:
            pass
    env._inner._sumo_step = types.MethodType(patched, env._inner)
    obs, _ = env.reset()
    if mp is not None:
        mp.reset()
    done = False
    while not done:
        if model is not None:
            a, _ = model.predict(obs, deterministic=True, apply_tram_force=True); a = int(a)
        else:
            a = int(mp.select_action())
        fp = rule.current_forced_phase()
        if fp is not None:
            a = int(fp)
        obs, _, term, trunc, _ = env.step(a)
        if mp is not None:
            mp.after_step()
        done = term or trunc
    t_end = jcd["t"] or 3600; jcd["obj"].flush_active(t_end)
    try:
        rule.finalize_timeloss(env._inner.sumo)
    except Exception:
        pass
    res = jcd["obj"].results()
    cars = [r["control_delay_s"] for r in res if not r["is_tram"] and not r["vid"].startswith("amb_")]
    trams = [r["control_delay_s"] for r in res if r["is_tram"]]
    n_sched = sum(1 for _ in __import__("xml.etree.ElementTree", fromlist=["x"]).parse(demand(dens, seed)).getroot().findall("vehicle"))
    n_arr = len(cars)
    metrics = {"e3_mean": (sum(cars)/len(cars) if cars else None),
               "tram_delay_mean": (sum(trams)/len(trams) if trams else None),
               "n_arrived_cars": n_arr, "n_sched": n_sched,
               "gridlock": int(n_arr < 0.9*n_sched),
               "tram_postponed": rule.intervention().get("tram_postponed", 0)}
    env.close()
    return metrics, states, force


def do_cell(ctrl, dens, seed, window, amb):
    tag = f"{ctrl}_{dens}_{seed}_{window}_{'amb' if amb else 'noamb'}"
    out = OUTD/f"{tag}.json"
    if out.exists():
        print(f"skip {tag}"); return
    if amb:
        metrics, seq, force = run_amb(ctrl, dens, seed, window)
        determ = "no_ref_amb"
    else:
        r, seq = run_noamb(ctrl, dens, seed, window); force = None
        metrics = {"e3_mean": r["e3_mean"], "tram_delay_mean": r["tram_delay_mean"],
                   "n_arrived_cars": r["n_arrived_cars"]}
        f = STORE/f"{ctrl}_{dens}_{seed}_{window}_episode.csv"
        determ = "no_ref"
        if f.exists():
            o = pd.read_csv(f).iloc[0]
            ok = all(abs(float(o[k]) - float(metrics[kk])) < 1e-4 for k, kk in
                     [("car_e3", "e3_mean"), ("tram_delay", "tram_delay_mean"), ("n_arrived_cars", "n_arrived_cars")])
            determ = "MATCH" if ok else "MISMATCH"
            if not ok:
                print(f"STOP determinism MISMATCH {tag}: stored e3={o.car_e3} got={metrics['e3_mean']} "
                      f"stored tram={o.tram_delay} got={metrics['tram_delay_mean']} "
                      f"stored arr={o.n_arrived_cars} got={metrics['n_arrived_cars']}")
                sys.exit(1)
    last_t = seq[-1][0] if seq else 3600
    gi = green_intervals_t(seq)
    causes, details = classify_greens(gi, last_t, force)
    trans = transition_check(seq)
    safety = check_states(seq, MIN_GREEN, GREENS)
    rec = {
        "tag": tag, "ctrl": ctrl, "dens": dens, "seed": seed, "window": window, "amb": amb,
        "determinism": determ, "metrics": {k: (round(v, 4) if isinstance(v, float) else v) for k, v in metrics.items()},
        "n_greens": len(gi), "green_min": min((d for _, d, _, _ in gi), default=0),
        "green_lt10": sum(1 for _, d, _, _ in gi if d < 10),
        "green_causes_lt10": causes, "green_lt10_details": details[:40],
        "over_max_green": over_max(gi),
        "transition_good": trans["good"], "transition_bad": trans["bad"], "transition_bad_examples": trans["bad_examples"],
        "safety_counts": safety["counts"],
    }
    with open(out, "w") as fh:
        json.dump(rec, fh, indent=2)
    print(f"[{tag}] det={determ} greens={len(gi)} <10={rec['green_lt10']} causes={causes} "
          f"trans_bad={trans['bad']} b={safety['counts']['b']} c={safety['counts']['c']} overmax={len(rec['over_max_green'])}",
          flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--aggregate", action="store_true")
    a = ap.parse_args()
    if a.aggregate:
        aggregate(); return
    for ctrl in CTRLS:
        for amb in (False, True):
            for dens in DENS:
                for seed in SEEDS:
                    for window in WINDOWS:
                        do_cell(ctrl, dens, seed, window, amb)


def aggregate():
    rows = []
    for f in sorted(OUTD.glob("*.json")):
        if f.name == "item3_summary.json":
            continue
        rows.append(json.load(open(f)))
    summ = {}
    det = {}
    for r in rows:
        det[r["determinism"]] = det.get(r["determinism"], 0) + 1
    agg = {}
    for r in rows:
        key = f"{r['ctrl']}|{r['dens']}|{'amb' if r['amb'] else 'noamb'}"
        d = agg.setdefault(key, {"n_cells": 0, "n_greens": 0, "green_lt10": 0, "green_min": 99,
                                 "causes": {}, "trans_bad": 0, "over_max": 0, "safety_b": 0, "safety_c": 0})
        d["n_cells"] += 1; d["n_greens"] += r["n_greens"]; d["green_lt10"] += r["green_lt10"]
        d["green_min"] = min(d["green_min"], r["green_min"])
        for c, n in r["green_causes_lt10"].items():
            d["causes"][c] = d["causes"].get(c, 0) + n
        d["trans_bad"] += r["transition_bad"]; d["over_max"] += len(r["over_max_green"])
        d["safety_b"] += r["safety_counts"]["b"]; d["safety_c"] += r["safety_counts"]["c"]
    for k, d in agg.items():
        d["green_lt10_share"] = round(d["green_lt10"]/d["n_greens"], 5) if d["n_greens"] else None
    summ = {"determinism": det, "by_cell": agg, "n_result_files": len(rows)}
    with open(OUTD/"item3_summary.json", "w") as fh:
        json.dump(summ, fh, indent=2)
    print(json.dumps(summ, indent=2))


if __name__ == "__main__":
    main()

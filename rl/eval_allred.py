"""
eval_allred.py (branch allred) — all-red clearance sensitivity driver (PROTOCOL_ALLRED.md).
One episode per invocation (resumable). Every controller runs with all_red_s=3, the detection
overlay (--collision.check-junctions true --collision.action warn) and event logging. Captures
the standard metrics PLUS the SAFETY_AUDIT metrics using exactly the audit code/definitions
(imported from analysis.safety_audit): junction-internal collision warnings and
not-cleared-at-green-onset counts (for all-red, "green onset" = first green step after all-red,
which the audit hook already detects because yellow+all-red match no green phase), plus phase
switches per episode.

Controllers (--label): V3bmg60_s0 (RL zero-shot), ptsp_mg60_D50 (MP+pTSP), mptsp_mg60 (MP+TSP),
maxpressure_mg60 (plain MP headlink). Demand: generated per (level, seed) into
rl/results/allred/demand/ (fresh seeds 5001-5020).
"""
from __future__ import annotations
import os, sys, csv, argparse
from collections import Counter
from pathlib import Path
sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import xml.etree.ElementTree as ET
import evaluation as ev
from masked_dqn import MaskedDQN
from max_pressure import MaxPressureController
from mp_tsp import MPTSPController
from mp_ptsp import MPPTSPController
from sumo_rl import SumoEnvironment
from approach_defs import TARGET_TLS, GREEN_PHASE_STATES
from signal_safety import check_states
import eval_v2net as E2
import make_v2_demand
from eval_v2net_c import V2SNET, JCD_FREE_SPD
from analysis.safety_audit import build_imap, GREEN, AUDIT  # EXACT audit definitions

REPO = Path(__file__).resolve().parents[1]
GREENS = set(GREEN_PHASE_STATES.values())
DEMAND = REPO / "rl" / "results" / "allred" / "demand"
LEVELNUM = {"1x": 1.0, "1.5x": 1.5, "2x": 2.0, "2.5x": 2.5}
MG = {"mg40": 40, "mg60": 60}
RL_LABELS = {"V3bmg60_s0": "V3bmg60_s0_ck_200000.zip"}
ALL_RED_S = 3


def demand_file(density, seed):
    DEMAND.mkdir(parents=True, exist_ok=True)
    out = DEMAND / f"gen_{LEVELNUM[density]}_{seed}.rou.xml"
    if not out.exists():
        make_v2_demand.generate(LEVELNUM[density], seed, str(out))
    return str(out)


def run_one(label, density, seed, window, events_dir=None):
    route = demand_file(density, seed)
    n_sched = sum(1 for _ in ET.parse(route).getroot().findall("vehicle"))
    # per-step audit hook (identical semantics to analysis/safety_audit.run)
    rec = {"imap": None, "internal_coll": [], "last_green": None,
           "notclear_onsets": 0, "notclear_veh": 0, "switches": 0}
    states = []
    orig = SumoEnvironment._sumo_step
    def _p(self):
        orig(self); s = getattr(self, "sumo", None)
        if s is None: return
        try:
            if rec["imap"] is None: rec["imap"] = build_imap(s)
            imap = rec["imap"]
            st = s.trafficlight.getRedYellowGreenState(TARGET_TLS)
            states.append((int(s.simulation.getTime()), st))
            cur = next((p for p, g in GREEN_PHASE_STATES.items() if st == g), None)
            for c in s.simulation.getCollisions():
                lane = getattr(c, "lane", "")
                if lane.startswith(":"):
                    def kof(vid):
                        try: return imap.get(s.vehicle.getLaneID(vid))
                        except Exception: return None
                    ka = kof(getattr(c, "collider", "")); kb = kof(getattr(c, "victim", ""))
                    if ka is None: ka = imap.get(lane)
                    rec["internal_coll"].append((ka, kb))
            if cur is not None and rec["last_green"] is not None and cur != rec["last_green"]:
                rec["switches"] += 1  # green-onset after all-red = a phase switch
                red_now = set(GREEN[rec["last_green"]]) - set(GREEN[cur])
                if red_now:
                    n = sum(s.lane.getLastStepVehicleNumber(ln) for ln, k in imap.items() if k in red_now)
                    if n > 0:
                        rec["notclear_onsets"] += 1; rec["notclear_veh"] += n
            if cur is not None: rec["last_green"] = cur
        except Exception: pass
    SumoEnvironment._sumo_step = _p
    try:
        common = dict(net_file_override=V2SNET, route_file_override=route, jcd_free_spd=JCD_FREE_SPD,
                      extra_sumo_args=AUDIT, all_red_s=ALL_RED_S)
        if events_dir:
            Path(events_dir).mkdir(parents=True, exist_ok=True)
            tag = f"{label}_{density}_{seed}_{window}"
            common.update(events_csv=str(Path(events_dir)/f"{tag}_events.csv"),
                          collision_output=str(Path(events_dir)/f"{tag}_collision.xml"),
                          error_log=str(Path(events_dir)/f"{tag}_sumo.log"))
        if label in RL_LABELS:
            mg = MG["mg60"]
            model = MaskedDQN.load(str(REPO/"rl"/"models"/"final"/RL_LABELS[label]))
            outgoing = int(model.observation_space.shape[0]) > 29
            r = ev.run_episode("dqn", density, seed, E2.TRAM[window], model=model,
                               tram_service_mask=True, tram_t_max=60.0, max_green=mg,
                               tram_force=True, obs_outgoing=outgoing, **common)
        else:
            if label.startswith("ptsp_"):
                _, mgs, dstr = label.split("_"); mg = MG[mgs]
                D = "FULL" if dstr == "FULL" else float(dstr[1:])
                mp = MPPTSPController(200.0, 10, mg, 5, mode="headlink", D=D)
            elif label.startswith("mptsp_"):
                mg = MG[label.split("_")[1]]; mp = MPTSPController(200.0, 10, mg, 5, mode="headlink")
            elif label.startswith("maxpressure_"):
                mg = MG[label.split("_")[1]]; mp = MaxPressureController(200.0, 10, mg, 5, mode="headlink")
            else:
                raise ValueError(f"unknown label {label}")
            r = ev.run_episode("maxpressure", density, seed, E2.TRAM[window], mp_ctrl=mp,
                               tram_service_mask=False, max_green=mg, tram_force=False, **common)
    finally:
        SumoEnvironment._sumo_step = orig
    safety = check_states(states, 10, GREENS)
    pairs = Counter(tuple(sorted((a if a is not None else -1, b if b is not None else -1)))
                    for a, b in rec["internal_coll"])
    return {
        "label": label, "density": density, "seed": seed, "window": window,
        "n_scheduled_cars": n_sched, "n_arrived_cars": r["n_arrived_cars"],
        "n_arrived_trams": r["n_arrived_trams"], "n_in_net": r["n_in_net"],
        "gridlock": int(r["n_arrived_cars"] < 0.9 * n_sched),
        "car_e3": r["e3_mean"], "tram_delay": r["tram_delay_mean"], "tram_n": r["tram_n"],
        "total_delay_s": r["total_delay_s"], "a_zone": r["delay_zone_completed"],
        "b_else": r["delay_elsewhere_completed"], "c_unfin": r["delay_unfinished"],
        "d_bklg": r["delay_backlog"], "teleports": None, "collisions": None,
        "safety_total": safety["total"],
        "internal_collisions": len(rec["internal_coll"]),
        "link_pairs": ";".join(f"{a}-{b}x{n}" for (a, b), n in pairs.items()),
        "notclear_onsets": rec["notclear_onsets"], "notclear_vehicles": rec["notclear_veh"],
        "phase_switches": rec["switches"],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True); ap.add_argument("--density", required=True)
    ap.add_argument("--seed", type=int, required=True); ap.add_argument("--window", required=True)
    ap.add_argument("--out-dir", required=True); ap.add_argument("--tag", required=True)
    ap.add_argument("--events-dir", default=None)
    a = ap.parse_args()
    row = run_one(a.label, a.density, a.seed, a.window, events_dir=a.events_dir)
    outd = Path(a.out_dir); outd.mkdir(parents=True, exist_ok=True)
    with open(outd / f"{a.tag}_episode.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(row.keys())); w.writeheader(); w.writerow(row)
    print(f"[{a.tag}] e3={row['car_e3']} tram={row['tram_delay']} arr={row['n_arrived_cars']}/{row['n_scheduled_cars']} "
          f"grid={row['gridlock']} intColl={row['internal_collisions']} notclr={row['notclear_vehicles']} sw={row['phase_switches']}")


if __name__ == "__main__":
    main()

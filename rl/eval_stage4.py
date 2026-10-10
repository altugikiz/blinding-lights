"""
eval_stage3b.py (branch v2-junction-only) — evaluate the SELECTED stage-4 models on the
corrected junction-only env, exactly as PROTOCOL_V2NET_C.md (same net sumo/v2s/, the SAME
50 generated demand files as v2net_b/v2net_c, cut T3 trams, E3 override, seeds 42-51, both
windows, paired design). Mask ACTIVE (trained regime). No training.

The selected models + their max_green are read from rl/results/stage4_selected.json,
written by select_stage3.py (copied into rl/models/final/ with unique stage-3 names).
Per episode: teleports, collisions (traci.getCollisions), per-link signal safety, gridlock.
"""
from __future__ import annotations
import os, sys, csv, json, argparse
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))

import evaluation as ev
from masked_dqn import MaskedDQN
from sumo_rl import SumoEnvironment
from approach_defs import TARGET_TLS, GREEN_PHASE_STATES
from signal_safety import check_states
import eval_v2net_b as E2b
import eval_v2net as E2
from eval_v2net_c import V2SNET, JCD_FREE_SPD

REPO = Path(__file__).resolve().parents[1]
SELECTED = json.loads((REPO / "rl" / "results" / "stage4_selected.json").read_text())
GREENS = set(GREEN_PHASE_STATES.values())
SCHED = E2b.SCHED

_CUR = None
_ORIG = SumoEnvironment._sumo_step


def _patched(self):
    _ORIG(self)
    if _CUR is None or getattr(self, "sumo", None) is None:
        return
    s = self.sumo
    try:
        t = int(s.simulation.getTime())
        _CUR.states.append((t, s.trafficlight.getRedYellowGreenState(TARGET_TLS)))
        for v in s.simulation.getStartingTeleportIDList():
            _CUR.teleports.add(v)
        for c in s.simulation.getCollisions():
            _CUR.collisions.append((t, c.collider, c.victim, c.lane))
    except Exception:
        pass


SumoEnvironment._sumo_step = _patched


class Col:
    def __init__(self):
        self.states = []; self.teleports = set(); self.collisions = []


def run_one(label, density, seed, window):
    global _CUR
    spec = SELECTED[label]
    mg = spec["max_green"]
    _CUR = Col()
    model = MaskedDQN.load(str(REPO / "rl" / spec["path"]))
    r = ev.run_episode("dqn", density, seed, E2.TRAM[window], model=model,
                       tram_service_mask=True, tram_t_max=60.0, max_green=mg,
                       tram_force=True, net_file_override=V2SNET,
                       route_file_override=E2b.demand_file(density, seed),
                       jcd_free_spd=JCD_FREE_SPD, obs_outgoing=True)
    tele = len(_CUR.teleports); ncoll = len(_CUR.collisions)
    safety = check_states(_CUR.states, 10, GREENS)
    sched = SCHED[density]
    _CUR = None
    return {
        "label": label, "density": density, "seed": seed, "window": window,
        "n_scheduled_cars": sched, "n_arrived": r["n_arrived"],
        "n_arrived_cars": r["n_arrived_cars"], "n_arrived_trams": r["n_arrived_trams"],
        "n_in_net": r["n_in_net"], "backlog": r["backlog"], "teleports": tele,
        "collisions": ncoll, "gridlock": int(r["n_arrived_cars"] < 0.9 * sched),
        "car_e3": r["e3_mean"], "tram_delay": r["tram_delay_mean"], "tram_n": r["tram_n"],
        "total_delay_s": r["total_delay_s"], "a_zone": r["delay_zone_completed"],
        "b_else": r["delay_elsewhere_completed"], "c_unfin": r["delay_unfinished"],
        "d_bklg": r["delay_backlog"], "ph0": r["phase_0_share"], "ph1": r["phase_1_share"],
        "ph2": r["phase_2_share"], "safety_a": safety["counts"]["a"],
        "safety_b": safety["counts"]["b"], "safety_c": safety["counts"]["c"],
        "safety_d": safety["counts"]["d"], "safety_total": safety["total"],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True); ap.add_argument("--density", required=True)
    ap.add_argument("--seed", type=int, required=True); ap.add_argument("--window", required=True)
    ap.add_argument("--out-dir", required=True); ap.add_argument("--tag", required=True)
    a = ap.parse_args()
    row = run_one(a.label, a.density, a.seed, a.window)
    outd = Path(a.out_dir); outd.mkdir(parents=True, exist_ok=True)
    with open(outd / f"{a.tag}_episode.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(row.keys())); w.writeheader(); w.writerow(row)
    print(f"[{a.tag}] e3={row['car_e3']} tram={row['tram_delay']} "
          f"arr={row['n_arrived_cars']}/{row['n_scheduled_cars']} grid={row['gridlock']} "
          f"tele={row['teleports']} coll={row['collisions']} safety={row['safety_total']}")


if __name__ == "__main__":
    main()

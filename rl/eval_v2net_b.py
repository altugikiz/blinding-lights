"""
eval_v2net_b.py (branch v2-junction-only) — junction-only evaluation with GENERATED demand
(rl/results/v2net_b/demand/gen_<level>_<seed>.rou.xml). No training.

Same controllers / env path as eval_v2net.py, but the passenger route file is the generated
per-(level,seed) demand. Adds per-episode teleports, COLLISIONS (traci.getCollisions) and the
per-link signal-safety check. Gridlock = arrived cars < 90% of the generated file's scheduled.
"""
from __future__ import annotations
import os, sys, csv, argparse
from pathlib import Path
import xml.etree.ElementTree as ET
sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))

import evaluation as ev
from masked_dqn import MaskedDQN
from max_pressure import MaxPressureController
from sumo_rl import SumoEnvironment
from approach_defs import TARGET_TLS, GREEN_PHASE_STATES
from signal_safety import check_states
import eval_v2net as E2

REPO = Path(__file__).resolve().parents[1]
DEMAND = REPO / "rl" / "results" / "v2net_b" / "demand"
LEVELKEY = {"1x": "1", "1.5x": "1.5", "2x": "2", "2.5x": "2.5", "3x": "3"}
GREENS = set(GREEN_PHASE_STATES.values())
SCHED = {"1x": 483, "1.5x": 731, "2x": 966, "2.5x": 1201, "3x": 1449}

_CUR = None
_ORIG = SumoEnvironment._sumo_step


class Col:
    def __init__(self):
        self.states = []
        self.teleports = set()
        self.collisions = []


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


def demand_file(density, seed):
    return str(DEMAND / f"gen_{LEVELKEY[density]}_{seed}.rou.xml")


def run_one(label, density, seed, window):
    global _CUR
    base, model_label, tsm, mg, min_green = E2.REG[label]
    _CUR = Col()
    model = mp = None
    if base in E2.V2ADD:
        ev.CONTROLLER_SPECS[base]["add_file"] = E2.V2ADD[base]
    if base == "dqn":
        model = MaskedDQN.load(str(REPO / "rl" / E2.RL_MODELS[model_label]))
    elif base == "maxpressure":
        mp = MaxPressureController(zone_m=200.0, min_green=10, max_green=mg,
                                   delta_time=5, mode="headlink")
    route = demand_file(density, seed)
    r = ev.run_episode(base, density, seed, E2.TRAM[window], model=model, mp_ctrl=mp,
                       tram_service_mask=tsm, tram_t_max=60.0, max_green=mg, tram_force=tsm,
                       net_file_override=E2.V2NET, route_file_override=route)
    tele = len(_CUR.teleports); ncoll = len(_CUR.collisions)
    safety = check_states(_CUR.states, min_green, GREENS)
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

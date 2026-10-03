"""
eval_v2net.py (branch v2-junction-only) — zero-shot evaluation on the reduced
junction-only network sumo/v2/osm.net.xml.gz. NO retraining.

Reuses evaluation.run_episode with its new net_file_override/route_file_override
(default None = original behaviour, golden unchanged). Adds, per episode: teleport
count and the per-link signal-safety check from rl/signal_safety.py. Gridlock is computed
per PROTOCOL_V2NET.md (arrived cars < 90% of the reduced-net scheduled cars).
"""
from __future__ import annotations
import os, sys, csv, types, argparse
from pathlib import Path
sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))

import evaluation as ev
from masked_dqn import MaskedDQN
from max_pressure import MaxPressureController
from sumo_rl import SumoEnvironment
from approach_defs import TARGET_TLS, GREEN_PHASE_STATES
from signal_safety import check_states

REPO = Path(__file__).resolve().parents[1]
V2NET = str(REPO / "sumo" / "v2" / "osm.net.xml.gz")
V2ADD = {"actuated_y3": str(REPO / "sumo" / "v2" / "tls_actuated_y3.add.xml"),
         "actuated_y3s": str(REPO / "sumo" / "v2" / "tls_actuated_y3_skip.add.xml")}
ROUTE = {d: str(REPO / "sumo" / "v2" / f"v2.passenger.{d}.rou.xml")
         for d in ("1x", "1.5x", "2x", "2.5x", "3x")}
TRAM = {"0809": str(REPO / "sumo" / "v2" / "v2.tram.0809.rou.xml"),
        "1700": str(REPO / "sumo" / "v2" / "v2.tram.1700.rou.xml")}
# reduced-net scheduled cars per density (vehicles in the cut route files)
SCHED = {}
import xml.etree.ElementTree as ET
for d, p in ROUTE.items():
    SCHED[d] = sum(1 for _ in ET.parse(p).getroot().findall("vehicle"))
GREENS = set(GREEN_PHASE_STATES.values())

RL_MODELS = {"V2mg40_s0": "models/final/V2mg40_s0_ck_190000_steps.zip",
             "V2mg40_s1": "models/final/V2mg40_s1_ck_190000_steps.zip",
             "V2mg40_s2": "models/final/V2mg40_s2_ck_10000_steps.zip"}
# label -> (base controller, kind-args)
REG = {
    "V2mg40_s0": ("dqn", "V2mg40_s0", True, 40, 10),
    "V2mg40_s1": ("dqn", "V2mg40_s1", True, 40, 10),
    "V2mg40_s2": ("dqn", "V2mg40_s2", True, 40, 10),
    "maxpressure_mg40": ("maxpressure", None, False, 40, 10),
    "maxpressure_mg60": ("maxpressure", None, False, 60, 10),
    "actuated_y3": ("actuated_y3", None, False, 60, 5),
    "actuated_y3s": ("actuated_y3s", None, False, 60, 5),
}

_CUR = None


class Collector:
    def __init__(self):
        self.states = []
        self.teleports = set()


_ORIG = SumoEnvironment._sumo_step


def _patched(self):
    _ORIG(self)
    if _CUR is not None and getattr(self, "sumo", None) is not None:
        try:
            t = int(self.sumo.simulation.getTime())
            _CUR.states.append((t, self.sumo.trafficlight.getRedYellowGreenState(TARGET_TLS)))
            for v in self.sumo.simulation.getStartingTeleportIDList():
                _CUR.teleports.add(v)
        except Exception:
            pass


SumoEnvironment._sumo_step = _patched



def run_one_episode(label, density, seed, window):
    """Wrapper that keeps the teleport count (computed before _CUR is cleared)."""
    global _CUR
    base, model_label, tsm, mg, min_green = REG[label]
    _CUR = Collector()
    model = mp = None
    if base in V2ADD:
        ev.CONTROLLER_SPECS[base]["add_file"] = V2ADD[base]
    if base == "dqn":
        model = MaskedDQN.load(str(REPO / "rl" / RL_MODELS[model_label]))
    elif base == "maxpressure":
        mp = MaxPressureController(zone_m=200.0, min_green=10, max_green=mg,
                                   delta_time=5, mode="headlink")
    r = ev.run_episode(base, density, seed, TRAM[window], model=model, mp_ctrl=mp,
                       tram_service_mask=tsm, tram_t_max=60.0, max_green=mg,
                       tram_force=tsm, net_file_override=V2NET,
                       route_file_override=ROUTE[density])
    tele = len(_CUR.teleports)
    safety = check_states(_CUR.states, min_green, GREENS)
    sched = SCHED[density]
    _CUR = None
    gridlock = int(r["n_arrived_cars"] < 0.9 * sched)
    return {
        "label": label, "density": density, "seed": seed, "window": window,
        "n_scheduled_cars": sched, "n_arrived": r["n_arrived"],
        "n_arrived_cars": r["n_arrived_cars"], "n_arrived_trams": r["n_arrived_trams"],
        "n_in_net": r["n_in_net"], "backlog": r["backlog"], "teleports": tele,
        "gridlock": gridlock, "car_e3": r["e3_mean"], "tram_delay": r["tram_delay_mean"],
        "tram_n": r["tram_n"], "total_delay_s": r["total_delay_s"],
        "a_zone": r["delay_zone_completed"], "b_else": r["delay_elsewhere_completed"],
        "c_unfin": r["delay_unfinished"], "d_bklg": r["delay_backlog"],
        "ph0": r["phase_0_share"], "ph1": r["phase_1_share"], "ph2": r["phase_2_share"],
        "safety_a": safety["counts"]["a"], "safety_b": safety["counts"]["b"],
        "safety_c": safety["counts"]["c"], "safety_d": safety["counts"]["d"],
        "safety_total": safety["total"],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--density", required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--window", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--tag", required=True)
    a = ap.parse_args()
    row = run_one_episode(a.label, a.density, a.seed, a.window)
    outd = Path(a.out_dir); outd.mkdir(parents=True, exist_ok=True)
    with open(outd / f"{a.tag}_episode.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(row.keys())); w.writeheader(); w.writerow(row)
    print(f"[{a.tag}] e3={row['car_e3']} tram={row['tram_delay']} arr={row['n_arrived_cars']}"
          f"/{row['n_scheduled_cars']} grid={row['gridlock']} tele={row['teleports']} "
          f"safety={row['safety_total']}")


if __name__ == "__main__":
    main()

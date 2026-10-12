"""
eval_confirm.py (branch confirm) — one unified evaluation driver for the confirmatory test.
Read-only (no training; no change to models/env/metric code). Handles every controller on the
corrected env sumo/v2s/ with generated demand (make_v2_demand), cut T3 trams, E3 override,
same metric path as eval_v2net_c / eval_stage4 / eval_mpfull.

Controllers (--label):
  RL models   V3mg40_s0 ... V4mg60_s2  (MaskedDQN; mask ON, tram_force ON; obs dim auto 29/38;
              max green from mg40/mg60 in the name)
  maxpressure_mg40 / maxpressure_mg60   (headlink Max-Pressure)
  mpfull_mg40 / mpfull_mg60             (full Max-Pressure, PressLight Def 5.3)
  actuated_y3 / actuated_y3s            (SUMO actuated programs, v2s add-files)
  alt                                   (fixed alternation baseline, ALTController)

Demand: generated per (level, seed) into rl/results/confirm/demand/gen_<lvl>_<seed>.rou.xml
(deterministic; seeds here are validation 101/102 and test 1001-1020 — never the 42-51 eval set).
"""
from __future__ import annotations
import os, sys, csv, argparse
from pathlib import Path
sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))

import xml.etree.ElementTree as ET
import evaluation as ev
from masked_dqn import MaskedDQN
from max_pressure import MaxPressureController
from alt_controller import ALTController
from sumo_rl import SumoEnvironment
from approach_defs import TARGET_TLS, GREEN_PHASE_STATES
from signal_safety import check_states
import eval_v2net as E2
import make_v2_demand
from eval_v2net_c import V2SNET, JCD_FREE_SPD

REPO = Path(__file__).resolve().parents[1]
V2SADD = {"actuated_y3": str(REPO / "sumo" / "v2s" / "tls_actuated_y3.add.xml"),
          "actuated_y3s": str(REPO / "sumo" / "v2s" / "tls_actuated_y3_skip.add.xml")}
GREENS = set(GREEN_PHASE_STATES.values())
DEMAND = REPO / "rl" / "results" / "confirm" / "demand"
LEVELNUM = {"1x": 1.0, "1.5x": 1.5, "2x": 2.0, "2.5x": 2.5, "3x": 3.0}

RL_MG = {"mg40": 40, "mg60": 60}
RL_LABELS = {  # label -> final-model filename
 "V3mg40_s0":"V3mg40_s0_ck_40000.zip","V3mg40_s1":"V3mg40_s1_ck_130000.zip","V3mg40_s2":"V3mg40_s2_ck_160000.zip",
 "V3mg60_s0":"V3mg60_s0_ck_40000.zip","V3mg60_s1":"V3mg60_s1_ck_10000.zip","V3mg60_s2":"V3mg60_s2_ck_10000.zip",
 "V3bmg40_s0":"V3bmg40_s0_ck_190000.zip","V3bmg40_s1":"V3bmg40_s1_ck_200000.zip","V3bmg40_s2":"V3bmg40_s2_ck_180000.zip",
 "V3bmg60_s0":"V3bmg60_s0_ck_200000.zip","V3bmg60_s1":"V3bmg60_s1_ck_130000.zip","V3bmg60_s2":"V3bmg60_s2_ck_40000.zip",
 "V4mg40_s0":"V4mg40_s0_ck_180000.zip","V4mg40_s1":"V4mg40_s1_ck_170000.zip","V4mg40_s2":"V4mg40_s2_ck_190000.zip",
 "V4mg60_s0":"V4mg60_s0_ck_180000.zip","V4mg60_s1":"V4mg60_s1_ck_70000.zip","V4mg60_s2":"V4mg60_s2_ck_170000.zip",
}

_CUR = None
_ORIG = SumoEnvironment._sumo_step
def _patched(self):
    _ORIG(self)
    if _CUR is None or getattr(self, "sumo", None) is None: return
    s = self.sumo
    try:
        t = int(s.simulation.getTime())
        _CUR.states.append((t, s.trafficlight.getRedYellowGreenState(TARGET_TLS)))
        for v in s.simulation.getStartingTeleportIDList(): _CUR.teleports.add(v)
        for c in s.simulation.getCollisions(): _CUR.collisions.append((t, c.collider, c.victim, c.lane))
    except Exception: pass
SumoEnvironment._sumo_step = _patched


class Col:
    def __init__(self): self.states=[]; self.teleports=set(); self.collisions=[]


def demand_file(density, seed):
    DEMAND.mkdir(parents=True, exist_ok=True)
    out = DEMAND / f"gen_{LEVELNUM[density]}_{seed}.rou.xml"
    if not out.exists():
        make_v2_demand.generate(LEVELNUM[density], seed, str(out))
    return str(out)


def sched(route):
    return sum(1 for _ in ET.parse(route).getroot().findall("vehicle"))


def run_one(label, density, seed, window, events_dir=None):
    global _CUR
    _CUR = Col()
    route = demand_file(density, seed)
    n_sched = sched(route)
    common = dict(net_file_override=V2SNET, route_file_override=route, jcd_free_spd=JCD_FREE_SPD)
    if events_dir:  # optional persistent event logging (default off -> unchanged)
        Path(events_dir).mkdir(parents=True, exist_ok=True)
        _tag = f"{label}_{density}_{seed}_{window}"
        common.update(events_csv=str(Path(events_dir)/f"{_tag}_events.csv"),
                      collision_output=str(Path(events_dir)/f"{_tag}_collision.xml"),
                      error_log=str(Path(events_dir)/f"{_tag}_sumo.log"))
    if label in RL_LABELS:
        mg = RL_MG["mg60" if "mg60" in label else "mg40"]
        model = MaskedDQN.load(str(REPO / "rl" / "models" / "final" / RL_LABELS[label]))
        outgoing = int(model.observation_space.shape[0]) > 29
        r = ev.run_episode("dqn", density, seed, E2.TRAM[window], model=model,
                           tram_service_mask=True, tram_t_max=60.0, max_green=mg,
                           tram_force=True, obs_outgoing=outgoing, **common)
    elif label.startswith("maxpressure_"):
        mg = RL_MG[label.split("_")[1]]
        mp = MaxPressureController(zone_m=200.0, min_green=10, max_green=mg, delta_time=5, mode="headlink")
        r = ev.run_episode("maxpressure", density, seed, E2.TRAM[window], mp_ctrl=mp,
                           tram_service_mask=False, max_green=mg, tram_force=False, **common)
    elif label.startswith("mpfull_"):
        mg = RL_MG[label.split("_")[1]]
        mp = MaxPressureController(zone_m=200.0, min_green=10, max_green=mg, delta_time=5, mode="full")
        r = ev.run_episode("maxpressure", density, seed, E2.TRAM[window], mp_ctrl=mp,
                           tram_service_mask=False, max_green=mg, tram_force=False, **common)
    elif label in ("actuated_y3", "actuated_y3s"):
        ev.CONTROLLER_SPECS[label]["add_file"] = V2SADD[label]
        r = ev.run_episode(label, density, seed, E2.TRAM[window],
                           tram_service_mask=False, max_green=60, tram_force=False, **common)
    elif label == "alt":
        alt = ALTController(min_green=10, delta_time=5, t_max=60.0)
        r = ev.run_episode("maxpressure", density, seed, E2.TRAM[window], mp_ctrl=alt,
                           tram_service_mask=False, max_green=60, tram_force=False, **common)
    else:
        raise ValueError(f"unknown label {label}")
    tele = len(_CUR.teleports); ncoll = len(_CUR.collisions)
    safety = check_states(_CUR.states, 10, GREENS); _CUR = None
    return {
        "label": label, "density": density, "seed": seed, "window": window,
        "n_scheduled_cars": n_sched, "n_arrived_cars": r["n_arrived_cars"],
        "n_arrived_trams": r["n_arrived_trams"], "n_in_net": r["n_in_net"],
        "gridlock": int(r["n_arrived_cars"] < 0.9 * n_sched),
        "car_e3": r["e3_mean"], "tram_delay": r["tram_delay_mean"], "tram_n": r["tram_n"],
        "teleports": tele, "collisions": ncoll, "safety_total": safety["total"],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True); ap.add_argument("--density", required=True)
    ap.add_argument("--seed", type=int, required=True); ap.add_argument("--window", required=True)
    ap.add_argument("--out-dir", required=True); ap.add_argument("--tag", required=True)
    ap.add_argument("--events-dir", default=None)
    a = ap.parse_args()
    row = run_one(a.label, a.density, a.seed, a.window, events_dir=getattr(a,"events_dir",None))
    outd = Path(a.out_dir); outd.mkdir(parents=True, exist_ok=True)
    with open(outd / f"{a.tag}_episode.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(row.keys())); w.writeheader(); w.writerow(row)
    print(f"[{a.tag}] e3={row['car_e3']} tram={row['tram_delay']} "
          f"arr={row['n_arrived_cars']}/{row['n_scheduled_cars']} grid={row['gridlock']} "
          f"tele={row['teleports']} coll={row['collisions']} safety={row['safety_total']}")


if __name__ == "__main__":
    main()

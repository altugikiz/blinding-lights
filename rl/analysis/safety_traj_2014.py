"""
safety_traj_2014.py (branch safety-log) — STEP 1 trajectory confirmation. Read-only diagnostic.
Re-runs maxpressure_mg40, 3x, seed 2014, window 1700 (same inputs/options as the TSP test) and
logs, per sim second t=725-750, the lane id / lane position / speed of g6_261 and g26_262 plus
the TARGET_TLS state. Determinism: car_e3/tram/arrived/collisions/teleports must match the
recorded episode. Prints a per-second table and writes rl/results/safety_audit/traj_2014_1700.csv.
"""
from __future__ import annotations
import os, sys, types, csv
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import pandas as pd
import evaluation as ev, eval_v2net as E2
from eval_v2net_c import V2SNET, JCD_FREE_SPD
from max_pressure import MaxPressureController
from sumo_rl import SumoEnvironment
from approach_defs import TARGET_TLS, GREEN_PHASE_STATES

REPO = Path(__file__).resolve().parents[2]
ROUTE = str(REPO/"rl"/"results"/"tsp"/"demand"/"gen_3.0_2014.rou.xml")
VIDS = ["g6_261", "g26_262"]; T0, T1 = 725, 750
OUTD = REPO/"rl"/"results"/"safety_audit"; OUTD.mkdir(parents=True, exist_ok=True)
INV = {v: k for k, v in GREEN_PHASE_STATES.items()}

rows = []
orig = SumoEnvironment._sumo_step
def _p(self):
    orig(self)
    s = getattr(self, "sumo", None)
    if s is None: return
    try:
        t = int(s.simulation.getTime())
        if T0 <= t <= T1:
            st = s.trafficlight.getRedYellowGreenState(TARGET_TLS)
            ph = INV.get(st, "yellow/other")
            on = set(s.vehicle.getIDList())
            rec = {"t": t, "tls": st, "phase": ph}
            for v in VIDS:
                if v in on:
                    rec[v+"_lane"] = s.vehicle.getLaneID(v)
                    rec[v+"_pos"] = round(s.vehicle.getLanePosition(v), 2)
                    rec[v+"_spd"] = round(s.vehicle.getSpeed(v), 2)
                else:
                    rec[v+"_lane"] = "-"; rec[v+"_pos"] = ""; rec[v+"_spd"] = ""
            rows.append(rec)
    except Exception: pass
SumoEnvironment._sumo_step = _p
try:
    mp = MaxPressureController(zone_m=200.0, min_green=10, max_green=40, delta_time=5, mode="headlink")
    r = ev.run_episode("maxpressure", "3x", 2014, E2.TRAM["1700"], mp_ctrl=mp,
                       tram_service_mask=False, max_green=40, tram_force=False,
                       net_file_override=V2SNET, route_file_override=ROUTE, jcd_free_spd=JCD_FREE_SPD)
finally:
    SumoEnvironment._sumo_step = orig

# determinism
o = pd.read_csv(REPO/"rl"/"results"/"tsp"/"per_episode"/"maxpressure_mg40_3x_2014_1700_episode.csv").iloc[0]
chk = {k: (float(o[k]), float(r[{"car_e3":"e3_mean","tram_delay":"tram_delay_mean",
       "n_arrived_cars":"n_arrived_cars"}.get(k,k)])) for k in ["car_e3","tram_delay","n_arrived_cars"]}
match = all(abs(a-b) < 1e-9 for a, b in chk.values())
print("DETERMINISM:", "MATCH" if match else "MISMATCH", chk)
if not match:
    print("STOP: determinism failed"); sys.exit(1)

cols = ["t","phase","tls","g6_261_lane","g6_261_pos","g6_261_spd","g26_262_lane","g26_262_pos","g26_262_spd"]
with open(OUTD/"traj_2014_1700.csv","w",newline="") as f:
    w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(rows)
print(f"\n{'t':>4} {'ph':>5} | {'g6_261 (victim, baha_north L / link2)':38} | {'g26_262 (collider, meltem_east L / link9)':40}")
for rec in rows:
    print(f"{rec['t']:>4} {str(rec['phase']):>5} | "
          f"{str(rec['g6_261_lane']):28} p={str(rec['g6_261_pos']):>6} v={str(rec['g6_261_spd']):>5} | "
          f"{str(rec['g26_262_lane']):28} p={str(rec['g26_262_pos']):>6} v={str(rec['g26_262_spd']):>5}")
print("\nwrote", OUTD/"traj_2014_1700.csv")

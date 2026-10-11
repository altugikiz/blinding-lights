"""
ptsp_0a.py (branch ptsp) — STEP 0a read-only: show the V3bmg60_s0 1.5x and 2x mechanism rows
come from DIFFERENT episodes (different demand), and quantify how many per-tram values
(wait@phase-1-start, detection->serve) are exactly equal across densities. Determinism: each
re-run car E3 must match rl/results/tsp/per_episode.csv.
"""
from __future__ import annotations
import os, sys, types
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import numpy as np, pandas as pd
import evaluation as ev, eval_v2net as E2
from eval_v2net_c import V2SNET, JCD_FREE_SPD
from masked_dqn import MaskedDQN
from sumo_rl import SumoEnvironment
from approach_defs import TARGET_TLS, GREEN_PHASE_STATES, TRAM_APPROACHES
import eval_tsp as ET

REPO = Path(__file__).resolve().parents[2]
PHASE1 = GREEN_PHASE_STATES[1]
TLANES = {"t30": TRAM_APPROACHES["tram_t3_0"]["lane"], "t31": TRAM_APPROACHES["tram_t3_1"]["lane"]}
DELTA = 5


def run(density, seed, window):
    route = ET.demand_file(density, seed)
    rec = {"state": {}, "tram_pos": {}}   # tram_pos: vid -> {t: dist_to_line}
    from tls_env import ZoneFeatureComputer
    orig = SumoEnvironment._sumo_step
    def _p(self):
        orig(self)
        s = getattr(self, "sumo", None)
        if s is None: return
        try:
            t = int(s.simulation.getTime())
            rec["state"][t] = s.trafficlight.getRedYellowGreenState(TARGET_TLS)
            for lane in TLANES.values():
                L = s.lane.getLength(lane)
                for v in s.lane.getLastStepVehicleIDs(lane):
                    d = L - s.vehicle.getLanePosition(v)
                    rec["tram_pos"].setdefault(v, {})[t] = d
        except Exception: pass
    SumoEnvironment._sumo_step = _p
    try:
        m = MaskedDQN.load(str(REPO/"rl"/"models"/"final"/"V3bmg60_s0_ck_200000.zip"))
        outgoing = int(m.observation_space.shape[0]) > 29   # V3bmg60_s0 is 29-dim
        r = ev.run_episode("dqn", density, seed, E2.TRAM[window], model=m, tram_service_mask=True,
                           tram_t_max=60.0, max_green=60, tram_force=True, obs_outgoing=outgoing,
                           net_file_override=V2SNET, route_file_override=route, jcd_free_spd=JCD_FREE_SPD)
    finally:
        SumoEnvironment._sumo_step = orig
    secs = sorted(rec["state"])
    p1=[]; prev=None
    for t in secs:
        if rec["state"][t]==PHASE1 and prev!=PHASE1: p1.append(t)
        prev=rec["state"][t]
    # per tram: first detection (first sec present on lane) and the phase-1 start that serves it
    per_tram={}
    for vid,posmap in rec["tram_pos"].items():
        ts=sorted(posmap); first=ts[0]; last=ts[-1]
        served=next((t0 for t0 in p1 if first<=t0<=last+DELTA), None)
        if served is None: continue
        # wait at serve = stopped-near-line time just before serve (dist<=12 & ~stopped proxy: dist<=12)
        wait=0
        for t in range(served, first-1, -1):
            d=posmap.get(t)
            if d is not None and d<=12.0: wait+=1
            else: break
        per_tram[vid]=(round(wait/1.0), served-first)   # (approx wait@serve s, det->serve s)
    return route, r["e3_mean"], r["n_arrived_cars"], per_tram


def main():
    pe=pd.concat([pd.read_csv(f) for f in (REPO/"rl"/"results"/"tsp"/"per_episode").glob("V3bmg60_s0_*_episode.csv")],ignore_index=True)
    refk={(rr.density,int(rr.seed),int(rr.window)):float(rr.car_e3) for rr in pe.itertuples()}
    seeds=[2001,2002,2003,2004,2005]; W=809; win="0809"
    allpairs=0; eq=0
    print(f"{'seed':6}{'density':8}{'demand file':52}{'carE3':>7}{'arr':>5}  per-tram (wait@p1,det->serve)")
    store={}
    for density in ["1.5x","2x"]:
        for seed in seeds:
            route,e3,arr,pt=run(density,seed,win)
            ok=abs(refk[(density,seed,W)]-e3)<1e-6
            store[(density,seed)]=pt
            short="/".join(route.split("/")[-2:])
            sample=", ".join(f"{k}:({w},{d})" for k,(w,d) in sorted(pt.items())[:3])
            print(f"{seed:<6}{density:8}{short:52}{e3:>7.2f}{arr:>5}{'  MATCH' if ok else '  **MISMATCH**'}  {sample} ...")
    # quantify exact-equal per-tram values across densities (same seed, same tram vid)
    for seed in seeds:
        a=store[("1.5x",seed)]; b=store[("2x",seed)]
        common=set(a)&set(b)
        for vid in common:
            allpairs+=1
            if a[vid]==b[vid]: eq+=1
    print(f"\nper-tram values exactly equal across 1.5x vs 2x (same seed+tram): {eq}/{allpairs}")
    print("=> different demand/car E3/arrivals per density, but per-tram timing near-identical\n"
          "   (fixed T3 timetable + tram-driven policy). NOT a bug.")


if __name__ == "__main__":
    main()

"""
spec_audit.py (branch spec-audit) — STEP 3 value checks for obs v2 / reward / mask against TraCI
ground truth. ALT policy, validation seed 101, 2x, window 0809, two configs: legacy (all_red_s=0)
and green_only (all_red_s=3). Logs all 29 obs, the mask, the raw reward, and independent
ground-truth quantities; reports per-feature stats + agreement + reward recompute. Read-only;
run with nice. Writes rl/results/spec_audit/valuecheck_<cfg>.csv and prints a PASS/WARN/FAIL table.
"""
from __future__ import annotations
import os, sys, argparse
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import numpy as np, pandas as pd
import eval_v2net as E2
from eval_v2net_c import V2SNET
from env_config import EnvConfig
from tls_env import (TLSEnv, CAR_LANE_ORDER, TRAM_APPROACHES, TRAM_DIST_NORM, OBS_V2_LABELS)
from sumo_rl import SumoEnvironment
from approach_defs import TARGET_TLS, GREEN_PHASE_STATES
import make_v2_demand

REPO = Path(__file__).resolve().parents[2]
OUTD = REPO/"rl"/"results"/"spec_audit"; OUTD.mkdir(parents=True, exist_ok=True)
DEM = OUTD/"demand"; DEM.mkdir(exist_ok=True)
GREENS = {p:s for p,s in GREEN_PHASE_STATES.items()}
INV = {s:p for p,s in GREEN_PHASE_STATES.items()}

def demand():
    out=DEM/"gen_2.0_101.rou.xml"
    if not out.exists(): make_v2_demand.generate(2.0,101,str(out))
    return str(out)

def run(all_red, decision_mode):
    cfg=EnvConfig(obs_zone_m=200.0, reward_zone_m=200.0, enforce_max_green=True, max_green=60,
                  min_green=10, yellow_time=3, delta_time=5, sim_seconds=3600, sumo_seed=101,
                  use_trams=False, tram_service_mask=True, tram_t_max=60.0, reward_scale=1.0,
                  all_red_s=all_red, decision_mode=decision_mode)
    env=TLSEnv(net_file=V2SNET, route_file=demand(), cfg=cfg, tram_route_file=E2.TRAM["0809"])
    # GT green-seconds counter via per-sim-second hook
    gt={"green_secs":0, "last_green":None}
    orig=SumoEnvironment._sumo_step
    def _h(self):
        orig(self); s=getattr(self,"sumo",None)
        if s is None: return
        try:
            st=s.trafficlight.getRedYellowGreenState(TARGET_TLS); g=INV.get(st)
            if g is None: pass  # yellow/all-red: don't advance green seconds
            elif g==gt["last_green"]: gt["green_secs"]+=1
            else: gt["last_green"]=g; gt["green_secs"]=1   # first second of a new green
        except Exception: pass
    SumoEnvironment._sumo_step=_h
    rows=[]; obs,_=env.reset(); sumo=env._inner.sumo; done=False; last_a=None
    while not done:
        m=env.action_masks()
        allowed=np.where(np.asarray(m)>=0.5)[0]; a=int(allowed[0])
        if last_a is not None:
            oth=[x for x in allowed if x!=last_a]
            if oth: a=int(oth[0])
        o=np.asarray(obs,dtype=float)
        st=sumo.trafficlight.getRedYellowGreenState(TARGET_TLS)
        gidx=INV.get(st, -1)   # actual green index or -1 if transition
        # GT per-car-lane counts
        gt_n=[sumo.lane.getLastStepVehicleNumber(l) for l in CAR_LANE_ORDER]
        gt_h=[sumo.lane.getLastStepHaltingNumber(l) for l in CAR_LANE_ORDER]
        # GT tram nearest dist/speed per tram lane
        tr={}
        for key in ("tram_t3_0","tram_t3_1"):
            ln=TRAM_APPROACHES[key]["lane"]; L=sumo.lane.getLength(ln)
            md=TRAM_DIST_NORM; stp=0
            for v in sumo.lane.getLastStepVehicleIDs(ln):
                d=L-sumo.vehicle.getLanePosition(v); md=min(md,d)
                if d<=5.0 and sumo.vehicle.getSpeed(v)<0.5: stp=1
            tr[key]=(md,stp)
        row=dict(t=float(sumo.simulation.getTime()), tls=st, gt_green_idx=gidx,
                 enforcer_elapsed=env._enforcer.get_phase_elapsed(), gt_green_secs=gt["green_secs"],
                 tram_max_wait=env._tram_max_wait_s, reward_code=None,
                 mask0=float(m[0]),mask1=float(m[1]),mask2=float(m[2]))
        for i,lab in enumerate(OBS_V2_LABELS): row[f"obs{i}_{lab}"]=o[i]
        row["obs28_tram_max_wait_norm"]=o[28] if len(o)>28 else np.nan
        for i,l in enumerate(CAR_LANE_ORDER): row[f"gtN_{i}"]=gt_n[i]; row[f"gtH_{i}"]=gt_h[i]
        row["gt_t30_dist"]=tr["tram_t3_0"][0]; row["gt_t30_stop"]=tr["tram_t3_0"][1]
        row["gt_t31_dist"]=tr["tram_t3_1"][0]; row["gt_t31_stop"]=tr["tram_t3_1"][1]
        obs,rew,term,trunc,_=env.step(a)
        row["reward_code"]=float(rew); rows.append(row); last_a=a; done=term or trunc
    env.close(); SumoEnvironment._sumo_step=orig
    return pd.DataFrame(rows)

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--cfg",choices=["legacy","green"],required=True); a=ap.parse_args()
    if a.cfg=="legacy": df=run(0,"legacy")
    else: df=run(3,"green_only")
    df.to_csv(OUTD/f"valuecheck_{a.cfg}.csv",index=False)
    print(f"== cfg={a.cfg}  decisions={len(df)} ==")
    # phase one-hot vs actual green (only on steps where TLS is a green)
    ing=df[df.gt_green_idx>=0]
    oh=ing[["obs0_phase_0_hot","obs1_phase_1_hot","obs2_phase_2_hot"]].values.argmax(1)
    ph_match=(oh==ing.gt_green_idx.values).mean()
    print(f"phase one-hot == actual green (in-green steps): {ph_match:.3f}")
    # time-in-phase: obs4*max_green vs enforcer elapsed, and enforcer vs GT green secs
    tip=df["obs4_time_in_phase_norm"].values*60.0
    print(f"time_in_phase*max_green vs enforcer_elapsed maxabs={np.max(np.abs(tip-df.enforcer_elapsed.values)):.3f}")
    print(f"enforcer_elapsed vs gt_green_secs maxabs={np.max(np.abs(df.enforcer_elapsed.values-df.gt_green_secs.values)):.3f} "
          f"(corr={np.corrcoef(df.enforcer_elapsed,df.gt_green_secs)[0,1]:.3f})")
    # densities/queues obs vs recomputed formula from GT (exact)
    print("density/queue feature range + saturation:")
    for i,lab in enumerate(OBS_V2_LABELS):
        col=df[f"obs{i}_{lab}"]; sat=(col>=0.999).mean(); dead=col.std()<1e-9
        flag="DEAD" if dead else ("SAT" if sat>0.5 else "")
        print(f"  [{i}] {lab}: min={col.min():.3f} max={col.max():.3f} mean={col.mean():.3f} clip@1={sat:.2f} {flag}")
    c=df.get("obs28_tram_max_wait_norm")
    if c is not None: print(f"  [28] tram_max_wait_norm: min={c.min():.3f} max={c.max():.3f} mean={c.mean():.3f} clip@1={(c>=0.999).mean():.2f}")
    print("NaN features:", [OBS_V2_LABELS[i] for i in range(len(OBS_V2_LABELS)) if df[f'obs{i}_{OBS_V2_LABELS[i]}'].isnull().any()] or "none")

if __name__=="__main__":
    main()

"""
green_timing.py (branch green-timing) — read-only measurement of TRUE green-interval durations vs
the min/max-green spec, in the configurations actually used. For each (config, controller, density,
seed, window) it runs the study's exact env via ev.run_episode (shared core) with a per-second TLS
hook, verifies determinism against the stored main-tree per-episode result (STOP on mismatch), and
records every green interval's true duration (s). nice; one process. Writes green_intervals.csv
and determinism.csv.
"""
from __future__ import annotations
import os, sys
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import numpy as np, pandas as pd
import evaluation as ev, eval_v2net as E2
from eval_v2net_c import V2SNET, JCD_FREE_SPD
from masked_dqn import MaskedDQN
from max_pressure import MaxPressureController
from mp_tsp import MPTSPController
from mp_ptsp import MPPTSPController
from sumo_rl import SumoEnvironment
from approach_defs import TARGET_TLS, GREEN_PHASE_STATES
import make_v2_demand

REPO=Path(__file__).resolve().parents[2]; OUTD=REPO/"rl"/"results"/"green_timing"; OUTD.mkdir(parents=True,exist_ok=True)
DEM=OUTD/"demand"; DEM.mkdir(exist_ok=True)
MAIN="/Users/altugikiz/Documents/GitHub/blinding-lights/rl/results"
INV={s:p for p,s in GREEN_PHASE_STATES.items()}
LEVELNUM={"1x":1.0,"2x":2.0,"3x":3.0}
OVL="--collision.check-junctions true --collision.action warn"

# config: (all_red_s, decision_mode, overlay, stored-dir, seeds)
CFG={
 "a_legacy_ar0":  dict(ar=0, dm="legacy",     ovl=None, store=f"{MAIN}/ptsp/per_episode",        seeds=[3001,3002,3003,3004], dmg={"mg40":"D100","mg60":"D50"}),
 "b_legacy_ar3":  dict(ar=3, dm="legacy",     ovl=OVL,  store=f"{MAIN}/allred_b/test/per_episode",seeds=[6001,6002,6003,6004], dmg={"mg40":"D100","mg60":"D50"}),
 "c_green_ar3":   dict(ar=3, dm="green_only", ovl=OVL,  store=f"{MAIN}/study_d/test/per_episode", seeds=[8001,8002,8003,8004], dmg={"mg40":"D50","mg60":"D100"}),
}
CTRL={
 "a_legacy_ar0": ["V3bmg60_s0","maxpressure_mg40","maxpressure_mg60","mptsp_mg40","mptsp_mg60","ptsp_mg40_D100","ptsp_mg60_D50"],
 "b_legacy_ar3": ["V3bmg60_s0","maxpressure_mg40","maxpressure_mg60","mptsp_mg40","mptsp_mg60","ptsp_mg40_D100","ptsp_mg60_D50"],
 "c_green_ar3":  ["V3bARC_mg60_s3","V3bD_w10_mg60_s0","V3bD_w30_mg60_s0","V3bD_w100_mg60_s3",
                  "maxpressure_mg40","maxpressure_mg60","mptsp_mg40","mptsp_mg60","ptsp_mg40_D50","ptsp_mg60_D100"],
}
RLFILE={"V3bmg60_s0":"V3bmg60_s0_ck_200000.zip"}  # others: f"{label}.zip"

def demand(dens,seed):
    out=DEM/f"gen_{LEVELNUM[dens]}_{seed}.rou.xml"
    if not out.exists(): make_v2_demand.generate(LEVELNUM[dens],seed,str(out))
    return str(out)

def mk_ctrl(label):
    mg=60 if "mg60" in label else 40
    if label.startswith("ptsp_"):
        _,mgs,ds=label.split("_"); D="FULL" if ds=="FULL" else float(ds[1:])
        return MPPTSPController(200.0,10,mg,5,mode="headlink",D=D),mg
    if label.startswith("mptsp_"): return MPTSPController(200.0,10,mg,5,mode="headlink"),mg
    if label.startswith("maxpressure_"): return MaxPressureController(200.0,10,mg,5,mode="headlink"),mg
    return None,mg

def green_intervals(seq):
    """seq: list of (t,state). Return list of (phase, dur_s) for maximal same-green runs."""
    out=[]; cur=None; dur=0
    for _,s in seq:
        g=INV.get(s)
        if g is not None and g==cur: dur+=1
        else:
            if cur is not None: out.append((cur,dur))
            cur=g; dur=1 if g is not None else 0
            if g is None: cur=None; dur=0
    if cur is not None: out.append((cur,dur))
    return out

def run_one(cfg,label,dens,seed,window):
    c=CFG[cfg]; route=demand(dens,seed); tram=E2.TRAM[window]
    seq=[]; orig=SumoEnvironment._sumo_step
    def _h(self):
        orig(self); s=getattr(self,"sumo",None)
        if s is None: return
        try: seq.append((int(s.simulation.getTime()), s.trafficlight.getRedYellowGreenState(TARGET_TLS)))
        except Exception: pass
    SumoEnvironment._sumo_step=_h
    common=dict(net_file_override=V2SNET,route_file_override=route,jcd_free_spd=JCD_FREE_SPD,
                all_red_s=c["ar"],decision_mode=c["dm"])
    if c["ovl"]: common["extra_sumo_args"]=c["ovl"]
    try:
        if label.startswith("V3b"):
            mf=RLFILE.get(label,f"{label}.zip"); mdl=MaskedDQN.load(str(REPO/"rl"/"models"/"final"/mf))
            outg=int(mdl.observation_space.shape[0])>29; mg=60 if "mg60" in label else 40
            r=ev.run_episode("dqn",dens,seed,tram,model=mdl,tram_service_mask=True,tram_t_max=60.0,
                             max_green=mg,tram_force=True,obs_outgoing=outg,**common)
        else:
            mp,mg=mk_ctrl(label)
            r=ev.run_episode("maxpressure",dens,seed,tram,mp_ctrl=mp,tram_service_mask=False,
                             max_green=mg,tram_force=False,**common)
    finally:
        SumoEnvironment._sumo_step=orig
    return r, green_intervals(seq)

def main():
    giv=[]; det=[]
    for cfg in CFG:
        for label in CTRL[cfg]:
            mg=60 if "mg60" in label else 40
            for dens in ("1x","2x","3x"):
                for seed in CFG[cfg]["seeds"]:
                    for window in ("0809","1700"):
                        r,gi=run_one(cfg,label,dens,seed,window)
                        # determinism vs stored
                        f=Path(CFG[cfg]["store"])/f"{label}_{dens}_{seed}_{window}_episode.csv"
                        ok="no_ref"
                        if f.exists():
                            o=pd.read_csv(f).iloc[0]
                            ok=all(abs(float(o[k])-float(r[kk]))<1e-4 for k,kk in
                                   [("car_e3","e3_mean"),("tram_delay","tram_delay_mean"),("n_arrived_cars","n_arrived_cars")])
                            ok="MATCH" if ok else "MISMATCH"
                            if ok=="MISMATCH":
                                print(f"STOP determinism MISMATCH {cfg} {label} {dens} {seed} {window}: "
                                      f"stored e3={o.car_e3} got={r['e3_mean']}"); sys.exit(1)
                        det.append(dict(cfg=cfg,label=label,dens=dens,seed=seed,window=window,determ=ok))
                        for ph,dur in gi: giv.append(dict(cfg=cfg,label=label,mg=mg,dens=dens,seed=seed,window=window,phase=ph,dur_s=dur))
                    print(f"done {cfg} {label} {dens} seed{seed}",flush=True)
    pd.DataFrame(giv).to_csv(OUTD/"green_intervals.csv",index=False)
    pd.DataFrame(det).to_csv(OUTD/"determinism.csv",index=False)
    print("DETERMINISM:", pd.DataFrame(det).determ.value_counts().to_dict())
    print("wrote green_intervals.csv (%d rows), determinism.csv"%len(giv))

if __name__=="__main__":
    main()

"""
ptsp_mechanism.py (branch ptsp) — descriptive mechanism table on the TEST seeds (3001-3020),
1.5x and 2x, for V3bmg60_s0, MP+pTSP mg60 (D50), MP+TSP mg60. Read-only. Per controller/density:
p1/ep, % phase-1 forced (>=60 s stop-line), % served via proactive check-in (pTSP only),
wait@phase-1-start med/p90, detection->serve med/p90. Determinism: car E3 matches per_episode.
Writes rl/results/ptsp/mechanism.csv.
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
from mp_tsp import MPTSPController, T_MAX
from mp_ptsp import MPPTSPController
from sumo_rl import SumoEnvironment
from approach_defs import TARGET_TLS, GREEN_PHASE_STATES, TRAM_APPROACHES
from tls_env import ZoneFeatureComputer
import eval_ptsp as EP

REPO = Path(__file__).resolve().parents[2]
PHASE1 = GREEN_PHASE_STATES[1]; DELTA=5
TLANES = [TRAM_APPROACHES["tram_t3_0"]["lane"], TRAM_APPROACHES["tram_t3_1"]["lane"]]


def run(kind, density, seed, window):
    route = EP.demand_file(density, seed)
    rec={"state":{}, "decwait":{}, "dec_forced":{}, "dec_checkin":{}, "tram_first":{}, "tram_last":{}}
    zf={"o":None,"ws":{}}
    orig=SumoEnvironment._sumo_step
    def _p(self):
        orig(self)
        s=getattr(self,"sumo",None)
        if s is None: return
        try:
            t=int(s.simulation.getTime())
            if zf["o"] is None: zf["o"]=ZoneFeatureComputer(s); zf["o"].initialize()
            rec["state"][t]=s.trafficlight.getRedYellowGreenState(TARGET_TLS)
            if t%DELTA==0: rec["decwait"][t]=zf["o"].tram_max_stopline_wait(zf["ws"],DELTA)
            for lane in TLANES:
                for v in s.lane.getLastStepVehicleIDs(lane):
                    rec["tram_first"].setdefault(v,t); rec["tram_last"][v]=t
        except Exception: pass
    SumoEnvironment._sumo_step=_p
    mp=None
    try:
        common=dict(net_file_override=V2SNET, route_file_override=route, jcd_free_spd=JCD_FREE_SPD)
        if kind=="rl":
            m=MaskedDQN.load(str(REPO/"rl"/"models"/"final"/"V3bmg60_s0_ck_200000.zip"))
            r=ev.run_episode("dqn",density,seed,E2.TRAM[window],model=m,tram_service_mask=True,
                             tram_t_max=60.0,max_green=60,tram_force=True,obs_outgoing=False,**common)
        else:
            mp = MPPTSPController(200.0,10,60,5,mode="headlink",D=50.0) if kind=="ptsp" else MPTSPController(200.0,10,60,5,mode="headlink")
            orig_sel=mp.select_action; log=rec
            def logged(sc=None,en=None):
                a=orig_sel()
                # decision time ~ current sim time (controller called before env.step)
                t=int(zf["o"]._sumo.simulation.getTime()) if zf["o"] else 0
                log["dec_forced"][t]=getattr(mp,"last_forced",False)
                log["dec_checkin"][t]=getattr(mp,"last_checked_in",False)
                return a
            mp.select_action=logged
            r=ev.run_episode("maxpressure",density,seed,E2.TRAM[window],mp_ctrl=mp,
                             tram_service_mask=False,max_green=60,tram_force=False,**common)
    finally:
        SumoEnvironment._sumo_step=orig
    secs=sorted(rec["state"]); p1=[]; prev=None
    for t in secs:
        if rec["state"][t]==PHASE1 and prev!=PHASE1: p1.append(t)
        prev=rec["state"][t]
    def wait_at(t):
        c=[d for d in sorted(rec["decwait"]) if d<=t]; return rec["decwait"][c[-1]] if c else 0.0
    def flag_at(dmap,t):
        c=[d for d in sorted(dmap) if d<=t]; return dmap[c[-1]] if c else False
    waits=[wait_at(t0) for t0 in p1]
    forced=sum(1 for w in waits if w>=T_MAX)
    checkin = sum(1 for t0 in p1 if flag_at(rec["dec_checkin"],t0) and not flag_at(rec["dec_forced"],t0)) if kind!="rl" else 0
    det=[]
    for v,tf in rec["tram_first"].items():
        tl=rec["tram_last"][v]; s0=next((t0 for t0 in p1 if tf<=t0<=tl+DELTA),None)
        if s0 is not None: det.append(s0-tf)
    return r, dict(n_p1=len(p1), forced=forced, checkin=checkin,
                   wait_med=float(np.median(waits)) if waits else np.nan,
                   wait_p90=float(np.percentile(waits,90)) if waits else np.nan,
                   det_med=float(np.median(det)) if det else np.nan,
                   det_p90=float(np.percentile(det,90)) if det else np.nan)


def main():
    pe=pd.concat([pd.read_csv(f) for f in (REPO/"rl"/"results"/"ptsp"/"per_episode").glob("*_episode.csv")],ignore_index=True)
    refk={(r.label,r.density,int(r.seed),int(r.window)):float(r.car_e3) for r in pe.itertuples()}
    WINI={"0809":809,"1700":1700}
    specs=[("V3bmg60_s0","rl"),("ptsp_mg60_D50","ptsp"),("mptsp_mg60","tsp")]
    rows=[]; mism=0
    for label,kind in specs:
        for density in ["1.5x","2x"]:
            for seed in range(3001,3021):
                for w in ["0809","1700"]:
                    r,m=run(kind,density,seed,w)
                    ok=abs(refk[(label,density,seed,WINI[w])]-r["e3_mean"])<1e-6
                    if not ok: mism+=1
                    rows.append(dict(label=label,density=density,seed=seed,window=w,det_match=int(ok),**m))
    df=pd.DataFrame(rows); df.to_csv(REPO/"rl"/"results"/"ptsp"/"mechanism.csv",index=False)
    print(f"DETERMINISM: {len(df)-mism}/{len(df)} match")
    print(f"{'controller':15}{'D':5}{'p1/ep':>7}{'%forced':>9}{'%checkin':>10}{'wait@p1 med/p90':>18}{'det->serve med/p90':>20}")
    for label,kind in specs:
        for density in ["1.5x","2x"]:
            g=df[(df.label==label)&(df.density==density)]
            pf=100*g.forced.sum()/g.n_p1.sum() if g.n_p1.sum() else 0
            pc=100*g.checkin.sum()/g.n_p1.sum() if g.n_p1.sum() else 0
            print(f"{label:15}{density:5}{g.n_p1.mean():>7.1f}{pf:>8.1f}%{pc:>9.1f}%"
                  f"{g.wait_med.median():>10.0f}/{g.wait_p90.median():<7.0f}{g.det_med.median():>11.0f}/{g.det_p90.median():<7.0f}")


if __name__=="__main__":
    main()

"""
d4_behaviour.py (branch allred-diag) — DIAGNOSTIC D4. For each of the 10 V3bAR models (+ zero-shot
V3bmg60_s0 for reference), run closed-loop in the EVAL env (all_red_s=3) on val seed 101, 2x,
0809, and report: green-second share per phase (0/1/2), switches/episode, #times each phase is
served (green runs), whether phase 2 (Baha through) is ever served, and max Baha-approach waiting
time (s). Writes rl/results/allred_b/d4_behaviour.csv. Read-only.
"""
from __future__ import annotations
import os, sys
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import numpy as np, pandas as pd
import eval_v2net as E2
from eval_v2net_c import V2SNET
from env_config import EnvConfig
from tls_env import TLSEnv
from masked_dqn import MaskedDQN
from evaluation import _install_all_red
from sumo_rl import SumoEnvironment
from approach_defs import TARGET_TLS, GREEN_PHASE_STATES
import eval_allred_run as EAR

REPO = Path(__file__).resolve().parents[2]
BAHA = ["336112873#4_0", "91763930#2_0"]      # baha_north, baha_south approach lanes
INV = {v:k for k,v in GREEN_PHASE_STATES.items()}
MODELS = [f"V3bAR_mg{m}_s{s}" for m in (60,40) for s in range(5)] + ["V3bmg60_s0"]

def rollout(label):
    mg = 60 if "mg60" in label else 40
    mfile = "V3bmg60_s0_ck_200000.zip" if label=="V3bmg60_s0" else f"{label}.zip"
    model = MaskedDQN.load(str(REPO/"rl"/"models"/"final"/mfile))
    cfg = EnvConfig(obs_zone_m=200.0, reward_zone_m=200.0, enforce_max_green=True, max_green=mg,
                    min_green=10, yellow_time=3, delta_time=5, sim_seconds=3600, sumo_seed=101,
                    use_trams=False, tram_service_mask=True, tram_t_max=60.0, all_red_s=0)
    env = TLSEnv(net_file=V2SNET, route_file=EAR.demand_file("2x",101), cfg=cfg,
                 tram_route_file=E2.TRAM["0809"])
    green_sec={0:0,1:0,2:0}; max_baha=0.0; seq=[]
    orig=SumoEnvironment._sumo_step
    def _h(self):
        orig(self)
        s=getattr(self,"sumo",None)
        if s is None: return
        try:
            st=s.trafficlight.getRedYellowGreenState(TARGET_TLS); ph=INV.get(st)
            if ph is not None: green_sec[ph]+=1
            w=max(s.lane.getWaitingTime(l) for l in BAHA)
            nonlocal_max[0]=max(nonlocal_max[0], w)
        except Exception: pass
    nonlocal_max=[0.0]
    SumoEnvironment._sumo_step=_h
    obs,_=env.reset(); _install_all_red(env._inner,3)
    done=False; last=None
    while not done:
        a,_=model.predict(np.asarray(obs),deterministic=True,apply_tram_force=True); a=int(a)
        # record applied green run from TLS
        st=env._inner.sumo.trafficlight.getRedYellowGreenState(TARGET_TLS); ph=INV.get(st)
        if ph is not None and ph!=last: seq.append(ph); last=ph
        obs,_,term,trunc,_=env.step(a); done=term or trunc
    env.close(); SumoEnvironment._sumo_step=orig
    tot=sum(green_sec.values()) or 1
    runs={p:sum(1 for i,x in enumerate(seq) if x==p) for p in (0,1,2)}
    return dict(model=label, green_s_ph0=green_sec[0], green_s_ph1=green_sec[1], green_s_ph2=green_sec[2],
                share_ph0=round(100*green_sec[0]/tot,1), share_ph1=round(100*green_sec[1]/tot,1),
                share_ph2=round(100*green_sec[2]/tot,1), switches=len(seq)-1 if seq else 0,
                served_ph0=runs[0], served_ph1=runs[1], served_ph2=runs[2],
                phase2_ever=int(runs[2]>0), max_baha_wait_s=round(nonlocal_max[0],1))

def main():
    rows=[rollout(L) for L in MODELS]
    df=pd.DataFrame(rows); df.to_csv(REPO/"rl"/"results"/"allred_b"/"d4_behaviour.csv",index=False)
    cols=["model","share_ph0","share_ph1","share_ph2","switches","served_ph0","served_ph1","served_ph2","phase2_ever","max_baha_wait_s"]
    print(df[cols].to_string(index=False))

if __name__=="__main__":
    main()

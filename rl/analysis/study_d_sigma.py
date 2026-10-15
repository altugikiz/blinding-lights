"""
study_d_sigma.py (branch study-d) — repeat the ORIGINAL sigma-derivation procedure (train_stage3b
comment: std of raw per-step reward; reference policy V3mg40_s0 ck_40000; seeds 500000-500004 one
per level 1x..3x; window 0809; 3600 s) for each tram_weight w in {10,30,100}, under green_only +
all_red_s=3, reward_scale=1.0 (raw reward). Training demand only. Prints sigma_w; writes
rl/results/study_d/sigma_w.csv.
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
import make_v2_demand

REPO = Path(__file__).resolve().parents[2]
OUTD = REPO/"rl"/"results"/"study_d"; OUTD.mkdir(parents=True, exist_ok=True)
DEM = OUTD/"sigma_demand"; DEM.mkdir(parents=True, exist_ok=True)
REF = str(REPO/"rl"/"models"/"final"/"V3mg40_s0_ck_40000.zip")   # original reference policy
LEVELS = [(1.0,500000),(1.5,500001),(2.0,500002),(2.5,500003),(3.0,500004)]  # one seed per level

def demand(level, seed):
    out = DEM/f"gen_{level}_{seed}.rou.xml"
    if not out.exists(): make_v2_demand.generate(level, seed, str(out))
    return str(out)

def episode_rewards(level, seed, w):
    cfg = EnvConfig(obs_zone_m=200.0, reward_zone_m=200.0, enforce_max_green=True, max_green=40,
                    min_green=10, yellow_time=3, delta_time=5, sim_seconds=3600, sumo_seed=seed,
                    use_trams=False, tram_service_mask=True, tram_t_max=60.0, reward_scale=1.0,
                    all_red_s=3, decision_mode="green_only", tram_weight=w)
    env = TLSEnv(net_file=V2SNET, route_file=demand(level,seed), cfg=cfg, tram_route_file=E2.TRAM["0809"])
    model = MaskedDQN.load(REF)
    obs,_=env.reset(); done=False; rr=[]
    while not done:
        a,_=model.predict(np.asarray(obs),deterministic=True,apply_tram_force=True)
        obs,rew,term,trunc,_=env.step(int(a)); rr.append(float(rew)); done=term or trunc
    env.close(); return rr

def main():
    rows=[]
    for w in (10,30,100):
        pooled=[]
        for level,seed in LEVELS:
            pooled += episode_rewards(level, seed, float(w))
        sig = float(np.std(pooled, ddof=1))
        rows.append({"tram_weight":w,"n_steps":len(pooled),"sigma_w":round(sig,4),
                     "mean":round(float(np.mean(pooled)),4),
                     "min":round(float(np.min(pooled)),2),"max":round(float(np.max(pooled)),2)})
        print(f"w={w}: sigma_w={sig:.4f} (n={len(pooled)}, mean={np.mean(pooled):.3f})", flush=True)
    pd.DataFrame(rows).to_csv(OUTD/"sigma_w.csv", index=False)
    print("wrote", OUTD/"sigma_w.csv")

if __name__=="__main__":
    main()

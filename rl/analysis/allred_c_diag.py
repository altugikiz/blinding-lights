"""
allred_c_diag.py (branch allred-c) — Study C STEP C diagnostics. For each of the 10 C models
(V3bARC, probed under green_only + all_red_s=3) and the 10 B models (V3bAR, probed under legacy +
all_red_s=3) report: learning-curve summary (first/mid/last-20 ep return, training gridlock share
from the train CSV), collapse probe (unmasked argmax one action >=95%), alternation-like flag
(switch at first free opportunity >=95%). Writes rl/results/allred_c/diagnostics.csv. Read-only.
"""
from __future__ import annotations
import os, sys
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import numpy as np, pandas as pd, torch as th
import eval_v2net as E2
from eval_v2net_c import V2SNET
from masked_dqn import MaskedDQN, _mask_from_obs, N_PHASES
from env_config import EnvConfig
from tls_env import TLSEnv

REPO = Path(__file__).resolve().parents[2]
VAL2X_101 = str(REPO/"rl"/"results"/"stage3"/"val_demand"/"val_2x_101.rou.xml")
OUTD = REPO/"rl"/"results"/"allred_c"; OUTD.mkdir(parents=True, exist_ok=True)
COLLAPSE=0.95; ALT=0.95

def probe(model_file, mg, decision_mode):
    model=MaskedDQN.load(model_file)
    cfg=EnvConfig(obs_zone_m=200.0, reward_zone_m=200.0, enforce_max_green=True, max_green=mg,
                  min_green=10, yellow_time=3, delta_time=5, sim_seconds=3600, sumo_seed=101,
                  use_trams=False, tram_service_mask=True, tram_t_max=60.0,
                  all_red_s=3, decision_mode=decision_mode)
    env=TLSEnv(net_file=V2SNET, route_file=VAL2X_101, cfg=cfg, tram_route_file=E2.TRAM["0809"])
    obs,_=env.reset(); raw=[]; cur=None; sw_opp=0; sw_tk=0; done=False; acts=[]
    while not done:
        ot=th.tensor(np.asarray(obs)[None,:],dtype=th.float32)
        with th.no_grad(): q=model.q_net(ot)[0].cpu().numpy()
        raw.append(int(np.argmax(q)))
        mask=_mask_from_obs(ot,apply_tram_force=True)[0].cpu().numpy()
        qm=q.copy(); qm[mask<0.5]=-np.inf; a=int(np.argmax(qm))
        avail=np.where(mask>=0.5)[0]
        if cur is not None and cur in avail and len(avail)>=2:
            sw_opp+=1
            if a!=cur: sw_tk+=1
        cur=a; acts.append(a)
        obs,_,term,trunc,_=env.step(a); done=term or trunc
    env.close()
    raw=np.array(raw); n=len(raw); counts={k:int((raw==k).sum()) for k in range(N_PHASES)}
    top=max(counts.values())/n; alt=(sw_tk/sw_opp) if sw_opp else 0.0
    return dict(raw_ph0=round(100*counts[0]/n,1),raw_ph1=round(100*counts[1]/n,1),raw_ph2=round(100*counts[2]/n,1),
                top_raw_share=round(100*top,1), collapsed=int(top>=COLLAPSE),
                alt_frac=round(100*alt,1), alternation_like=int(alt>=ALT))

def lc(prefix, name):
    f=REPO/"rl"/"results"/f"{prefix}_{name}_train.csv"
    d=pd.read_csv(f); r=d.ep_reward.values; k=20
    gl=d.gridlock.mean() if "gridlock" in d else float("nan")
    return dict(n_ep=len(d), ret_first20=round(float(np.mean(r[:k])),1),
                ret_mid20=round(float(np.mean(r[len(r)//2-10:len(r)//2+10])),1),
                ret_last20=round(float(np.mean(r[-k:])),1), train_gridlock_share=round(float(gl),3))

def main():
    rows=[]
    for fam,prefix,dm in (("C","allred_c","green_only"),("B","allred_b","legacy")):
        base = "V3bARC" if fam=="C" else "V3bAR"
        for V in (f"{base}_mg60", f"{base}_mg40"):
            mg=60 if "mg60" in V else 40
            for S in range(5):
                name=f"{V}_s{S}"
                r={"study":fam,"model":name,"max_green":mg,"decision_mode":dm,
                   **lc(prefix,name), **probe(f"models/final/{name}.zip", mg, dm)}
                rows.append(r)
                print(f"[{fam} {name}] trainGrid={r['train_gridlock_share']} ret {r['ret_first20']}->{r['ret_last20']} "
                      f"collapsed={r['collapsed']} alt_like={r['alternation_like']}", flush=True)
    pd.DataFrame(rows).to_csv(OUTD/"diagnostics.csv", index=False)
    print("wrote", OUTD/"diagnostics.csv")

if __name__=="__main__":
    main()

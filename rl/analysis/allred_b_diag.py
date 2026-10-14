"""
allred_b_diag.py (branch allred-retrain) — PROTOCOL_ALLRED_B Step C diagnostics for the 10
retrained models, UNDER all_red_s=3. For each model:
  - learning-curve summary from its training CSV (early vs late mean ep_reward, trend);
  - collapse probe (same fixed probe as analysis/collapse_check.py: 2x, val seed 101, 0809,
    mask active, tram_force on) with all_red_s=3; collapsed = unmasked argmax same action >=95%;
  - alternation-like flag = among free switch-opportunity decisions (mask allows staying AND at
    least one other phase), the applied action differs from the current phase >=95% of the time.
Writes rl/results/allred_b/diagnostics.csv. Read-only w.r.t. existing results.
"""
from __future__ import annotations
import os, sys, csv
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
OUTD = REPO/"rl"/"results"/"allred_b"; OUTD.mkdir(parents=True, exist_ok=True)
COLLAPSE = 0.95; ALT = 0.95

def probe(model_file, mg):
    model = MaskedDQN.load(model_file)
    cfg = EnvConfig(obs_zone_m=200.0, reward_zone_m=200.0, enforce_max_green=True,
                    max_green=mg, min_green=10, yellow_time=3, delta_time=5, sim_seconds=3600,
                    sumo_seed=101, use_trams=False, tram_service_mask=True, tram_t_max=60.0,
                    all_red_s=3)
    env = TLSEnv(net_file=V2SNET, route_file=VAL2X_101, cfg=cfg, tram_route_file=E2.TRAM["0809"])
    obs, _ = env.reset()
    raw=[]; applied=[]; cur=None; sw_opp=0; sw_taken=0; done=False
    while not done:
        ot = th.tensor(np.asarray(obs)[None,:], dtype=th.float32)
        with th.no_grad(): q = model.q_net(ot)[0].cpu().numpy()
        raw.append(int(np.argmax(q)))
        mask = _mask_from_obs(ot, apply_tram_force=True)[0].cpu().numpy()
        qm = q.copy(); qm[mask<0.5]=-np.inf; a=int(np.argmax(qm)); applied.append(a)
        avail = np.where(mask>=0.5)[0]
        # free switch opportunity: can stay (cur available) AND >=1 other phase available
        if cur is not None and cur in avail and len(avail) >= 2:
            sw_opp += 1
            if a != cur: sw_taken += 1
        cur = a
        obs,_,term,trunc,_ = env.step(a); done=term or trunc
    try: env.close()
    except Exception: pass
    raw=np.array(raw); n=len(raw)
    counts={k:int((raw==k).sum()) for k in range(N_PHASES)}
    top=max(counts.values())/n
    alt = (sw_taken/sw_opp) if sw_opp>0 else 0.0
    return dict(n_dec=n, raw_ph0=round(100*counts[0]/n,1), raw_ph1=round(100*counts[1]/n,1),
                raw_ph2=round(100*counts[2]/n,1), top_raw_share=round(100*top,1),
                collapsed=int(top>=COLLAPSE), sw_opportunities=sw_opp, sw_taken=sw_taken,
                alt_frac=round(100*alt,1), alternation_like=int(alt>=ALT))

def lc(name):
    f = REPO/"rl"/"results"/f"allred_b_{name}_train.csv"
    d = pd.read_csv(f); r = d.ep_reward.values; k=max(1,len(r)//5)
    early=float(np.mean(r[:k])); late=float(np.mean(r[-k:]))
    return dict(n_ep=len(d), ep_reward_early=round(early,2), ep_reward_late=round(late,2),
                ep_reward_trend=round(late-early,2))

def main():
    rows=[]
    for V in ("V3bAR_mg60","V3bAR_mg40"):
        mg = 60 if "mg60" in V else 40
        for S in range(5):
            name=f"{V}_s{S}"
            r={"model":name,"max_green":mg, **lc(name), **probe(f"models/final/{name}.zip", mg)}
            rows.append(r)
            print(f"[{name}] trend={r['ep_reward_trend']} collapsed={r['collapsed']} "
                  f"alt_like={r['alternation_like']} (alt {r['alt_frac']}% of {r['sw_opportunities']} opp)", flush=True)
    pd.DataFrame(rows).to_csv(OUTD/"diagnostics.csv", index=False)
    print("wrote", OUTD/"diagnostics.csv")

if __name__ == "__main__":
    main()

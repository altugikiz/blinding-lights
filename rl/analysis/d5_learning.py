"""
d5_learning.py (branch allred-diag) — DIAGNOSTIC D5. (1) Per-run episode-return trend (first/mid/
last 20 episodes) + gridlock/arrival indicators for the 10 allred_b train CSVs and the 6 old
stage-3b (no all-red) CSVs. (2) ALT-policy per-step RAW reward mean/std in the TRAINING env with
all_red_s=0 vs 3 (seed 500000, 2x, 0809), to check whether SIGMA=3.2080 is still a reasonable
scale under all-red. Read-only.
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
from evaluation import _install_all_red
import analysis.d2_equivalence as D2

REPO = Path(__file__).resolve().parents[2]
RES = REPO/"rl"/"results"
SIGMA = 3.2080

def trend(csv):
    d = pd.read_csv(csv); r = d.ep_reward.values; k=20
    g = d.gridlock.values if "gridlock" in d else np.array([])
    return dict(run=csv.stem, n_ep=len(d),
                ret_first20=round(float(np.mean(r[:k])),1), ret_mid20=round(float(np.mean(r[len(r)//2-10:len(r)//2+10])),1),
                ret_last20=round(float(np.mean(r[-k:])),1),
                grid_frac=round(float(g.mean()),3) if len(g) else None,
                ret_std=round(float(np.std(r)),1))

def alt_reward_std(all_red):
    route = D2.demand(2.0, 500000); tram = E2.TRAM["0809"]
    cfg = EnvConfig(obs_zone_m=200.0, reward_zone_m=200.0, enforce_max_green=True, max_green=60,
                    min_green=10, yellow_time=3, delta_time=5, sim_seconds=3600, sumo_seed=500000,
                    use_trams=False, tram_service_mask=True, tram_t_max=60.0, reward_scale=1.0,
                    all_red_s=(3 if all_red else 0))
    env = TLSEnv(net_file=V2SNET, route_file=route, cfg=cfg, tram_route_file=tram)
    obs,_=env.reset()
    if all_red: pass  # cfg path installs in reset
    done=False; rews=[]; acts=[]
    import numpy as _np
    while not done:
        m=env.action_masks(); allowed=_np.where(m>=0.5)[0]; a=int(allowed[0])
        if acts:
            oth=[x for x in allowed if x!=acts[-1]]
            if oth: a=int(oth[0])
        obs,rew,term,trunc,_=env.step(a); rews.append(float(rew)); acts.append(a); done=term or trunc
    env.close(); r=_np.array(rews)
    return dict(all_red=all_red, n=len(r), mean=round(float(r.mean()),4), std=round(float(r.std(ddof=1)),4),
                min=round(float(r.min()),3), max=round(float(r.max()),3))

def main():
    print("=== (1) training-return trends ===")
    rows=[]
    for p in sorted(RES.glob("allred_b_V3bAR_*_train.csv"))+sorted(RES.glob("stage3b_V3b*_train.csv")):
        rows.append(trend(p))
    df=pd.DataFrame(rows); print(df.to_string(index=False))
    df.to_csv(REPO/"rl"/"results"/"allred_b"/"d5_trends.csv",index=False)
    print("\n=== (2) ALT per-step RAW reward scale (training env) ===")
    r0=alt_reward_std(False); r3=alt_reward_std(True)
    for r in (r0,r3): print(f"  all_red={r['all_red']}: mean={r['mean']} std={r['std']} (n={r['n']}) min={r['min']} max={r['max']}")
    print(f"  SIGMA in use = {SIGMA}  (stage-3b probe std). ALT all_red=0 std={r0['std']}, all_red=3 std={r3['std']}")

if __name__=="__main__":
    main()

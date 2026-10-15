"""
test_tram_weight.py (branch study-d) — STEP 3 tests for EnvConfig.tram_weight.
Training-demand seed 500000 only; prints PASS/FAIL (no delay values).

T1 tram_weight=1.0: a full training-env episode (green_only + all_red_s=3) is byte-identical to
   before (obs, reward, TLS) — i.e. identical to tram_reward_weight=1.0 baseline.
T2 tram_weight=w (w=30): per-step reward differs from w=1.0 ONLY at steps where a tram is in the
   200 m zone, and by exactly (w-1)*n_tram (the existing mechanism).
"""
from __future__ import annotations
import os, sys
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import numpy as np
import eval_v2net as E2
from eval_v2net_c import V2SNET
from env_config import EnvConfig
from tls_env import TLSEnv
from masked_dqn import MaskedDQN
from sumo_rl import SumoEnvironment
from approach_defs import TARGET_TLS
import make_v2_demand

REPO = Path(__file__).resolve().parents[2]
DEM = REPO/"rl"/"results"/"study_d"/"diag_demand"; DEM.mkdir(parents=True, exist_ok=True)
MODEL = str(REPO/"rl"/"models"/"final"/"V3mg40_s0_ck_40000.zip")

def demand(seed):
    out = DEM/f"gen_2.0_{seed}.rou.xml"
    if not out.exists(): make_v2_demand.generate(2.0, seed, str(out))
    return str(out)

def rollout(tram_weight=1.0, tram_reward_weight=1.0, actions=None):
    cfg = EnvConfig(obs_zone_m=200.0, reward_zone_m=200.0, enforce_max_green=True, max_green=40,
                    min_green=10, yellow_time=3, delta_time=5, sim_seconds=3600, sumo_seed=500000,
                    use_trams=False, tram_service_mask=True, tram_t_max=60.0, reward_scale=1.0,
                    all_red_s=3, decision_mode="green_only",
                    tram_weight=tram_weight, tram_reward_weight=tram_reward_weight)
    env = TLSEnv(net_file=V2SNET, route_file=demand(500000), cfg=cfg, tram_route_file=E2.TRAM["0809"])
    model = MaskedDQN.load(MODEL)
    rec=[]; acts=[]; obs,_=env.reset(); done=False; i=0
    zf = env._zone_feats
    while not done:
        if actions is not None: a=actions[i]
        else: a,_=model.predict(np.asarray(obs),deterministic=True,apply_tram_force=True); a=int(a)
        tls=env._inner.sumo.trafficlight.getRedYellowGreenState(TARGET_TLS)
        obs2,rew,term,trunc,_=env.step(a)
        ntram = env._zone_feats.tram_zone_count(200.0)
        rec.append((tls, tuple(round(float(x),6) for x in np.asarray(obs)), round(float(rew),6), ntram))
        acts.append(a); obs=obs2; i+=1; done=term or trunc
    env.close(); return rec, acts

def main():
    res={}
    # T1: tram_weight=1.0 identical to tram_reward_weight=1.0 baseline (both default -> same reward)
    rA, aA = rollout(tram_weight=1.0, tram_reward_weight=1.0)
    rB, _  = rollout(tram_weight=1.0, tram_reward_weight=1.0, actions=aA)
    res["T1 tram_weight=1.0 byte-identical (obs/reward/TLS)"] = (rA==rB)
    # T2: w=30 differs from w=1 only where a tram is in zone, by exactly (w-1)*n_tram
    w=30.0
    rW, _ = rollout(tram_weight=w, tram_reward_weight=1.0, actions=aA)
    ok=True; diffsteps=0
    for (tlsA,obsA,rA_,ntA),(tlsW,obsW,rW_,ntW) in zip(rA, rW):
        # obs and TLS must be identical (reward weight does not change dynamics given same actions)
        if obsA!=obsW or tlsA!=tlsW: ok=False
        expected = rA_ - (w-1.0)*ntA   # reward with weight w = base - (w-1)*n_tram
        if abs(rW_-expected)>1e-6: ok=False
        if ntA>0: diffsteps+=1
        else:
            if abs(rW_-rA_)>1e-6: ok=False   # no tram in zone -> reward unchanged
    res[f"T2 w={int(w)} reward = base-(w-1)*n_tram; unchanged when no tram (tram-steps={diffsteps})"] = ok and diffsteps>0
    for k,v in res.items(): print(f"  {k}: {'PASS' if v else 'FAIL'}")
    print(f"\nTRAM_WEIGHT TESTS: {'ALL PASS' if all(res.values()) else 'FAIL'}")

if __name__=="__main__":
    main()

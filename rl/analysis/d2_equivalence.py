"""
d2_equivalence.py (branch allred-diag) — DIAGNOSTIC D2. Drive the TRAINING-path all-red env and
the EVALUATION-path all-red env with the SAME fixed action sequence on the SAME demand/tram, and
compare per decision step: TLS state, phase idx, obs (29 dims), action mask, reward (raw &
scaled), sim time. Report first divergence. Also run an all_red_s=0 control.

Both envs are TLSEnv (same class used by train_allred_b.Stage3DemandEnv and by
evaluation.run_episode). The ONLY difference exercised here is HOW all-red is installed:
  TRAIN path  = cfg.all_red_s=3  -> applied inside TLSEnv.reset (train_allred_b route)
  EVAL  path  = cfg.all_red_s=0  -> evaluation._install_all_red(inner,3) after reset (run_episode)
reward_scale is kept 1.0 for both (SIGMA scaling is a post-multiply that does not affect
obs/TLS/mask/actions; scaled = raw/3.2080 is reported separately). Read-only.
"""
from __future__ import annotations
import os, sys, argparse
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import numpy as np
import eval_v2net as E2
from eval_v2net_c import V2SNET, JCD_FREE_SPD
from env_config import EnvConfig
from tls_env import TLSEnv
from masked_dqn import MaskedDQN
from evaluation import _install_all_red
import make_v2_demand
import xml.etree.ElementTree as ET

REPO = Path(__file__).resolve().parents[2]
SIGMA = 3.2080
DEM = REPO/"rl"/"results"/"allred_b"/"diag_demand"; DEM.mkdir(parents=True, exist_ok=True)

def demand(level, seed):
    level=float(level)
    out = DEM/f"gen_{level}_{seed}.rou.xml"
    if not out.exists(): make_v2_demand.generate(level, seed, str(out))
    return str(out)

def build(route, tram, seed, mode):
    """mode: 'train3' (cfg all_red), 'eval3' (param all_red), 'off' (none)."""
    cfg = EnvConfig(obs_zone_m=200.0, reward_zone_m=200.0, enforce_max_green=True,
                    max_green=60, min_green=10, yellow_time=3, delta_time=5, sim_seconds=3600,
                    sumo_seed=seed, use_trams=False, tram_service_mask=True, tram_t_max=60.0,
                    tram_reward_weight=1.0, reward_scale=1.0,
                    all_red_s=(3 if mode=="train3" else 0))
    env = TLSEnv(net_file=V2SNET, route_file=route, cfg=cfg, tram_route_file=tram)
    return env

def reset_env(env, mode):
    obs, info = env.reset()
    if mode == "eval3":
        _install_all_red(env._inner, 3)
    return obs, info

def rollout(env, mode, actions=None, model=None):
    obs, _ = reset_env(env, mode)
    rec=[]; done=False; i=0; acts=[]
    while not done:
        m = env.action_masks()
        if model is not None:
            a,_ = model.predict(np.asarray(obs), deterministic=True, apply_tram_force=True); a=int(a)
        elif actions is not None:
            a = actions[i] if i < len(actions) else int(np.argmax(m))
        else:  # ALT: switch to next allowed phase if possible, else stay
            cur = int(np.argmax(obs[0:3])) if False else None
            allowed = np.where(m>=0.5)[0]
            a = int(allowed[0])
            # prefer a different phase than the last applied, to "switch at first opportunity"
            if acts:
                others=[x for x in allowed if x!=acts[-1]]
                if others: a=int(others[0])
        st = env._inner.sumo.trafficlight.getRedYellowGreenState(E2_TARGET) if False else None
        tls = env._inner.sumo.trafficlight.getRedYellowGreenState(TARGET)
        t = float(env._inner.sumo.simulation.getTime())
        rec.append((i, t, tls, tuple(round(float(x),6) for x in np.asarray(obs)), tuple(float(x) for x in m)))
        obs, rew, term, trunc, _ = env.step(a)
        rec[-1] = rec[-1] + (round(float(rew),6),)
        acts.append(a); i+=1; done=term or trunc
    return rec, acts

from approach_defs import TARGET_TLS as TARGET

def compare(rA, rB, label):
    n=min(len(rA),len(rB)); first=None
    for i in range(n):
        iA=rA[i]; iB=rB[i]
        # fields: idx,time,tls,obs,mask,reward
        diff=[]
        if iA[2]!=iB[2]: diff.append("tls")
        if iA[3]!=iB[3]: diff.append("obs")
        if iA[4]!=iB[4]: diff.append("mask")
        if abs(iA[5]-iB[5])>1e-6: diff.append("reward")
        if abs(iA[1]-iB[1])>1e-6: diff.append("time")
        if diff:
            first=(i,diff); break
    print(f"[{label}] steps train={len(rA)} eval={len(rB)}; "
          + ("IDENTICAL over all shared steps" if first is None and len(rA)==len(rB)
             else f"len-mismatch" if first is None else f"FIRST DIVERGENCE step {first[0]} fields={first[1]}"))
    if first is not None:
        i0=max(0,first[0]-3)
        for j in range(i0, min(first[0]+4, n)):
            a=rA[j]; b=rB[j]
            print(f"  step {j} t={a[1]:.0f}/{b[1]:.0f} tlsA={a[2]} tlsB={b[2]} rew {a[5]:.4f}/{b[5]:.4f} obs_eq={a[3]==b[3]} mask_eq={a[4]==b[4]}")
    return first

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--level",default="2.0"); ap.add_argument("--seed",type=int,default=500000)
    ap.add_argument("--window",default="0809"); a=ap.parse_args()
    route=demand(a.level, a.seed); tram=E2.TRAM[a.window]
    print(f"== demand level={a.level} seed={a.seed} window={a.window} ==")
    print(f"   scheduled cars = {sum(1 for _ in ET.parse(route).getroot().findall('vehicle'))}")

    # (b) zero-shot action sequence from EVAL env, replay open-loop in BOTH
    m=MaskedDQN.load(str(REPO/'rl'/'models'/'final'/'V3bmg60_s0_ck_200000.zip'))
    ev=build(route,tram,a.seed,"eval3"); rec_e,acts=rollout(ev,"eval3",model=m); ev.close()
    print(f"\n-- (b) zero-shot action replay (all_red_s=3) --  ({len(acts)} actions)")
    te=build(route,tram,a.seed,"train3"); rT,_=rollout(te,"train3",actions=acts); te.close()
    ee=build(route,tram,a.seed,"eval3");  rE,_=rollout(ee,"eval3", actions=acts); ee.close()
    compare(rT,rE,"zeroshot-replay all_red=3: TRAIN vs EVAL")

    # (a) ALT in both
    print("\n-- (a) ALT policy (all_red_s=3) --")
    ta=build(route,tram,a.seed,"train3"); rTa,altacts=rollout(ta,"train3"); ta.close()
    ea=build(route,tram,a.seed,"eval3");  rEa,_=rollout(ea,"eval3",actions=altacts); ea.close()
    compare(rTa,rEa,"ALT all_red=3: TRAIN vs EVAL")

    # control all_red_s=0
    print("\n-- control all_red_s=0 (train cfg off vs eval off) --")
    c1=build(route,tram,a.seed,"off"); r1,ca=rollout(c1,"off",actions=acts); c1.close()
    c2=build(route,tram,a.seed,"off"); r2,_=rollout(c2,"off",actions=acts); c2.close()
    compare(r1,r2,"all_red=0 control: env vs env")

if __name__=="__main__":
    main()

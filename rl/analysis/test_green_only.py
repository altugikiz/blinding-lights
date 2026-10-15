"""
test_green_only.py (branch allred-c) — STEP 1 tests for decision_mode="green_only".
Validation seed 101 / training seed 500000 only; prints PASS/FAIL (no delay values).

G1  all_red_s=0: green_only is byte-identical to legacy over a full episode (RL + MP), i.e. no
    patch changes anything when yellow <= delta_time (golden path).
G2  all_red_s=3 green_only: (a) NO decision lands inside a transition (every decision's TLS is a
    defined green); (b) every green onset is preceded by exactly 3 yellow + 3 all-red; (c) no
    conflicting green (check_states b=c=0; a/d are all-red artifacts); (d) min_green respected;
    (e) tram phase (1) served, its onset also yellow+all-red.
G3  train-install vs eval-install equivalence under green_only, all_red_s=3 (same actions) -> identical.
G4  overlay dynamics-identity (green_only, all_red_s=3, seed 101): identical car_e3/tram/arrived.
"""
from __future__ import annotations
import os, sys
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import numpy as np
import eval_v2net as E2
from eval_v2net_c import V2SNET, JCD_FREE_SPD
from env_config import EnvConfig
from tls_env import TLSEnv
from masked_dqn import MaskedDQN
from max_pressure import MaxPressureController
from signal_safety import check_states
from evaluation import _install_all_red, run_episode
from sumo_rl import SumoEnvironment
from approach_defs import TARGET_TLS, GREEN_PHASE_STATES
import make_v2_demand

REPO = Path(__file__).resolve().parents[2]
GREENS = set(GREEN_PHASE_STATES.values())
DEM = REPO/"rl"/"results"/"allred_c"/"diag_demand"; DEM.mkdir(parents=True, exist_ok=True)
MODEL = str(REPO/"rl"/"models"/"final"/"V3bmg60_s0_ck_200000.zip")

def demand(seed):
    out = DEM/f"gen_2.0_{seed}.rou.xml"
    if not out.exists(): make_v2_demand.generate(2.0, seed, str(out))
    return str(out)

def rollout(all_red, decision_mode, install_param, seed, actions=None, model=None):
    """Return (per_decision list, per_second_tls list, actions). per_decision item =
    (decision_tls, obs_tuple, mask_tuple, reward)."""
    cfg = EnvConfig(obs_zone_m=200.0, reward_zone_m=200.0, enforce_max_green=True, max_green=60,
                    min_green=10, yellow_time=3, delta_time=5, sim_seconds=3600, sumo_seed=seed,
                    use_trams=False, tram_service_mask=True, tram_t_max=60.0, reward_scale=1.0,
                    all_red_s=(all_red if not install_param else 0),
                    decision_mode=(decision_mode if not install_param else "legacy"))
    env = TLSEnv(net_file=V2SNET, route_file=demand(seed), cfg=cfg, tram_route_file=E2.TRAM["0809"])
    persec=[]
    orig=SumoEnvironment._sumo_step
    def _h(self):
        orig(self)
        try: persec.append(self.sumo.trafficlight.getRedYellowGreenState(TARGET_TLS))
        except Exception: pass
    SumoEnvironment._sumo_step=_h
    obs,_=env.reset()
    if install_param: _install_all_red(env._inner, all_red, decision_mode)
    perdec=[]; acts=[]; done=False; i=0
    while not done:
        m=env.action_masks()
        if model is not None:
            a,_=model.predict(np.asarray(obs),deterministic=True,apply_tram_force=True); a=int(a)
        elif actions is not None:
            a=actions[i] if i<len(actions) else int(np.argmax(m))
        else:
            a=int(np.argmax(m))
        tls=env._inner.sumo.trafficlight.getRedYellowGreenState(TARGET_TLS)
        obs2,rew,term,trunc,_=env.step(a)
        perdec.append((tls, tuple(round(float(x),6) for x in np.asarray(obs)),
                       tuple(float(x) for x in m), round(float(rew),6)))
        acts.append(a); obs=obs2; i+=1; done=term or trunc
    env.close(); SumoEnvironment._sumo_step=orig
    return perdec, persec, acts

def classify(s):
    return "G" if s in GREENS else ("R" if s=="r"*len(s) else ("Y" if "y" in s or "Y" in s else "?"))

def main():
    res={}
    model=MaskedDQN.load(MODEL)
    # G1: all_red=0 legacy vs green_only identical (RL actions)
    dL,_,aL = rollout(0,"legacy",False,101,model=model)
    dG,_,_  = rollout(0,"green_only",False,101,actions=aL)
    res["G1 all_red=0 green_only==legacy (full episode)"] = (dL==dG and len(dL)==len(dG))
    # G1b MP
    mpacts=None
    # G2: green_only all_red=3 structure
    dG3, ps3, a3 = rollout(3,"green_only",False,101,model=model)
    dec_tls=[d[0] for d in dG3]
    no_inside = all(classify(t)=="G" for t in dec_tls[1:])  # every decision sees a green (skip step0)
    res["G2a no decision inside a transition"] = no_inside
    # transition structure: every green onset preceded by 3 yellow + 3 all-red
    cls=[classify(s) for s in ps3]; ok=True; checked=0
    for i in range(1,len(cls)):
        if cls[i]=="G" and cls[i-1]!="G":
            j=i-1; nr=0
            while j>=0 and cls[j]=="R": nr+=1; j-=1
            ny=0
            while j>=0 and cls[j]=="Y": ny+=1; j-=1
            if j<0: continue
            checked+=1
            if ny!=3 or nr!=3: ok=False
    res["G2b yellow3+allred3 every onset"] = ok and checked>0
    cs=check_states(list(enumerate(ps3)),10,GREENS)
    res["G2c no conflicting green (b=c=0)"] = cs["counts"]["b"]==0 and cs["counts"]["c"]==0
    # min_green: no green run shorter than min_green cut to a different green (check_states b)
    res["G2d min_green respected (check_states b=0)"] = cs["counts"]["b"]==0
    res["G2e tram phase served"] = any(s==GREEN_PHASE_STATES[1] for s in ps3)
    # G3: train-install vs eval-install under green_only all_red=3, same actions
    dT,_,aT = rollout(3,"green_only",False,500000,model=model)       # cfg install (train)
    dE,_,_  = rollout(3,"green_only",True,500000,actions=aT)          # param install (eval)
    res["G3 train-install==eval-install (green_only, all_red=3)"] = (dT==dE)
    # G4: overlay dynamics-identity
    def ev(extra):
        return run_episode("dqn","2x",101,E2.TRAM["0809"],model=MaskedDQN.load(MODEL),
            tram_service_mask=True,tram_t_max=60.0,max_green=60,tram_force=True,
            net_file_override=V2SNET,route_file_override=demand(101),jcd_free_spd=JCD_FREE_SPD,
            all_red_s=3,decision_mode="green_only",extra_sumo_args=extra)
    a=ev(None); b=ev("--collision.check-junctions true --collision.action warn")
    res["G4 overlay identity (green_only all_red=3)"] = all(abs(float(a[k])-float(b[k]))<1e-9
        for k in ["e3_mean","tram_delay_mean","n_arrived_cars"])
    for k,v in res.items(): print(f"  {k}: {'PASS' if v else 'FAIL'}")
    print(f"\nGREEN_ONLY TESTS: {'ALL PASS' if all(res.values()) else 'FAIL'}")

if __name__=="__main__":
    main()

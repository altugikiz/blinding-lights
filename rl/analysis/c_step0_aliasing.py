"""
c_step0_aliasing.py (branch allred-c) — Study C STEP 0. Quantify decision aliasing under all-red.
At 2x, window 0809, all_red_s=3 (eval-install), for each controller count per episode:
  n_dec                 total decisions
  inside_transition     decisions where the TLS at the decision is yellow OR all-red
  inside_allred         of those, decisions inside the all-red sub-interval
  retarget              inside-all-red decisions whose action != the pending green (ts.green_phase)
                        => the action changes the upcoming green mid-transition
  reselect_ended        inside-all-red decisions whose action == the phase that just ended
                        (enforcer._last_green_phase, frozen through the transition)
Validation seed 101 and training-demand seed 500000 only. Read-only.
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
from max_pressure import MaxPressureController
from mp_ptsp import MPPTSPController
from evaluation import _install_all_red
from approach_defs import TARGET_TLS, GREEN_PHASE_STATES
import make_v2_demand

REPO = Path(__file__).resolve().parents[2]
DEM = REPO/"rl"/"results"/"allred_c"/"diag_demand"; DEM.mkdir(parents=True, exist_ok=True)
GREENS = set(GREEN_PHASE_STATES.values())
RLM = [f"V3bAR_mg{m}_s{s}" for m in (60,40) for s in range(5)]

def demand(seed):
    out = DEM/f"gen_2.0_{seed}.rou.xml"
    if not out.exists(): make_v2_demand.generate(2.0, seed, str(out))
    return str(out)

def build(route, mg):
    cfg = EnvConfig(obs_zone_m=200.0, reward_zone_m=200.0, enforce_max_green=True, max_green=mg,
                    min_green=10, yellow_time=3, delta_time=5, sim_seconds=3600, sumo_seed=101,
                    use_trams=False, tram_service_mask=True, tram_t_max=60.0, all_red_s=0)
    env = TLSEnv(net_file=V2SNET, route_file=route, cfg=cfg, tram_route_file=E2.TRAM["0809"])
    return env

def run(label, seed):
    mg = 60 if ("mg60" in label or label=="V3bmg60_s0") else 40
    env = build(demand(seed), mg)
    kind = "mp" if label in ("maxpressure_mg60","ptsp_mg60_D50") else "rl"
    if kind=="rl":
        mfile = "V3bmg60_s0_ck_200000.zip" if label=="V3bmg60_s0" else f"{label}.zip"
        model = MaskedDQN.load(str(REPO/"rl"/"models"/"final"/mfile)); mp=None
    else:
        model=None
        mp = (MaxPressureController(200.0,10,60,5,mode="headlink") if label=="maxpressure_mg60"
              else MPPTSPController(200.0,10,60,5,mode="headlink",D=50.0))
    obs,_ = env.reset(); _install_all_red(env._inner, 3)
    ts = env._inner.traffic_signals[TARGET_TLS]
    if mp is not None: mp.reset()
    c = dict(n_dec=0, inside=0, inside_ar=0, retarget=0, reselect=0)
    done=False
    while not done:
        sumo = env._inner.sumo
        st = sumo.trafficlight.getRedYellowGreenState(TARGET_TLS)
        in_ar = bool(getattr(ts, "_in_allred", False))
        in_trans = (st not in GREENS)          # yellow or all-red
        pending = int(ts.green_phase)          # target green set at the switch
        ended = env._enforcer._last_green_phase # frozen phase that just ended
        if model is not None:
            a,_ = model.predict(np.asarray(obs), deterministic=True, apply_tram_force=True); a=int(a)
        else:
            a = int(mp.select_action())
        c["n_dec"] += 1
        if in_trans: c["inside"] += 1
        if in_ar:
            c["inside_ar"] += 1
            if a != pending: c["retarget"] += 1
            if ended is not None and a == ended: c["reselect"] += 1
        obs,_,term,trunc,_ = env.step(a)
        if mp is not None: mp.after_step()
        done=term or trunc
    env.close()
    return {"controller":label, **c}

def main():
    ctrls = ["V3bmg60_s0"] + RLM + ["maxpressure_mg60","ptsp_mg60_D50"]
    rows=[run(L, 101) for L in ctrls]
    df=pd.DataFrame(rows)
    OUT=REPO/"rl"/"results"/"allred_c"; OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT/"aliasing.csv", index=False)
    print(df.to_string(index=False))

if __name__=="__main__":
    main()

"""
d3_zeroshot_trainenv.py (branch allred-diag) — DIAGNOSTIC D3. Run zero-shot V3bmg60_s0 under
all_red_s=3 on validation seeds 101/102 x {0809,1700} x {1.5x,2x} (8 episodes) via BOTH:
  EVAL path  = eval_allred_run.run_one (param-installed all-red; full metric path, car E3/tram)
  TRAIN path = a TLSEnv built the training way (cfg.all_red_s=3 + reward_scale=SIGMA; all-red
               installed inside TLSEnv.reset), model closed-loop, measuring arrived & gridlock.
If the TRAIN-path arrived/gridlock match the EVAL-path arrived/gridlock on every cell, the
training-env all-red path is behaviourally equivalent (no training-env bug). Read-only.
"""
from __future__ import annotations
import os, sys
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import numpy as np, xml.etree.ElementTree as ET
import eval_v2net as E2
from eval_v2net_c import V2SNET, JCD_FREE_SPD
from env_config import EnvConfig
from tls_env import TLSEnv
from masked_dqn import MaskedDQN
from sumo_rl import SumoEnvironment
import eval_allred_run as EAR

# Accumulate arrivals EVERY sim second (delta_time sumo steps per env.step), exactly as the
# training env (train_stage3b._patched_step) does — getArrivedNumber() is per-sim-step.
_ARR = {"n": 0}
_ORIG = SumoEnvironment._sumo_step
def _acc(self):
    _ORIG(self)
    if getattr(self, "sumo", None) is not None:
        try: _ARR["n"] += self.sumo.simulation.getArrivedNumber()
        except Exception: pass
SumoEnvironment._sumo_step = _acc

REPO = Path(__file__).resolve().parents[2]
SIGMA = 3.2080
MODEL = str(REPO/"rl"/"models"/"final"/"V3bmg60_s0_ck_200000.zip")

def train_env_rollout(route, tram, seed):
    """Training-way env: cfg.all_red_s=3 (installed in TLSEnv.reset), reward_scale=SIGMA."""
    model = MaskedDQN.load(MODEL)
    cfg = EnvConfig(obs_zone_m=200.0, reward_zone_m=200.0, enforce_max_green=True, max_green=60,
                    min_green=10, yellow_time=3, delta_time=5, sim_seconds=3600, sumo_seed=seed,
                    use_trams=False, tram_service_mask=True, tram_t_max=60.0, tram_reward_weight=1.0,
                    reward_scale=SIGMA, all_red_s=3)
    env = TLSEnv(net_file=V2SNET, route_file=route, cfg=cfg, tram_route_file=tram)
    _ARR["n"] = 0
    obs,_ = env.reset(); done=False
    while not done:
        a,_ = model.predict(np.asarray(obs), deterministic=True, apply_tram_force=True)
        obs,_,term,trunc,_ = env.step(int(a))
        done=term or trunc
    env.close()
    return _ARR["n"]

def main():
    rows=[]
    for seed in (101,102):
        for dens in ("1.5x","2x"):
            for w in ("0809","1700"):
                route = EAR.demand_file(dens, seed); tram = E2.TRAM[w]
                nsched = sum(1 for _ in ET.parse(route).getroot().findall("vehicle"))
                ev = EAR.run_one("V3bmg60_s0", dens, seed, w)   # EVAL path, all_red_s=3
                tr_arr = train_env_rollout(route, tram, seed)   # TRAIN path
                tr_grid = int(tr_arr < 0.9*nsched)
                rows.append(dict(seed=seed,dens=dens,win=w,nsched=nsched,
                    eval_carE3=ev["car_e3"], eval_tram=ev["tram_delay"],
                    eval_arr=ev["n_arrived_cars"], eval_grid=ev["gridlock"],
                    train_arr=tr_arr, train_grid=tr_grid,
                    arr_match=int(ev["n_arrived_cars"]==tr_arr), grid_match=int(ev["gridlock"]==tr_grid)))
    print(f"{'seed':5}{'dens':6}{'win':6}{'evalE3':>9}{'evalTram':>10}{'evalArr':>9}{'evalGrid':>9}{'trArr':>8}{'trGrid':>8}{'match':>7}")
    allm=True
    for r in rows:
        m = r["arr_match"] and r["grid_match"]; allm = allm and m
        print(f"{r['seed']:<5}{r['dens']:6}{r['win']:6}{r['eval_carE3']:>9.2f}{r['eval_tram']:>10.2f}{r['eval_arr']:>9}{r['eval_grid']:>9}{r['train_arr']:>8}{r['train_grid']:>8}{'OK' if m else 'DIFF':>7}")
    print(f"\nALL cells arrived+gridlock match (train-install == eval-install): {allm}")

if __name__=="__main__":
    main()

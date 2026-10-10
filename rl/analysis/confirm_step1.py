"""
confirm_step1.py (branch confirm) — STEP 1b behaviour check on the fixed collapse probe
(2x, seed 101, 08:00). Read-only. For ALT and all 18 selected stage-3/3b/4 models:
 - share of switch-allowed decisions where the controller switches phase (first-opportunity
   switch rate),
 - share of decisions where the tram phase is chosen VOLUNTARILY (action==1 while not forced),
 - whether the per-second signal (RYG) sequence is identical to ALT's on that episode.
Flag "alternation-like" if the first-opportunity switch rate >= 95%.
"""
from __future__ import annotations
import os, sys, types
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))

import numpy as np, torch as th
import eval_v2net as E2
from eval_v2net_c import V2SNET
from env_config import EnvConfig
from tls_env import TLSEnv
from masked_dqn import MaskedDQN, _mask_from_obs, OBS_PHASE_SLICE, OBS_MIN_GREEN, OBS_TRAM_WAIT, OBS_V2_SIZE
from approach_defs import TARGET_TLS
from alt_controller import ALTController

REPO = Path(__file__).resolve().parents[2]
VAL = str(REPO / "rl" / "results" / "stage3" / "val_demand" / "val_2x_101.rou.xml")
MODELS = {
 "V3mg40_s0":("models/final/V3mg40_s0_ck_40000.zip",40),"V3mg40_s1":("models/final/V3mg40_s1_ck_130000.zip",40),
 "V3mg40_s2":("models/final/V3mg40_s2_ck_160000.zip",40),"V3mg60_s0":("models/final/V3mg60_s0_ck_40000.zip",60),
 "V3mg60_s1":("models/final/V3mg60_s1_ck_10000.zip",60),"V3mg60_s2":("models/final/V3mg60_s2_ck_10000.zip",60),
 "V3bmg40_s0":("models/final/V3bmg40_s0_ck_190000.zip",40),"V3bmg40_s1":("models/final/V3bmg40_s1_ck_200000.zip",40),
 "V3bmg40_s2":("models/final/V3bmg40_s2_ck_180000.zip",40),"V3bmg60_s0":("models/final/V3bmg60_s0_ck_200000.zip",60),
 "V3bmg60_s1":("models/final/V3bmg60_s1_ck_130000.zip",60),"V3bmg60_s2":("models/final/V3bmg60_s2_ck_40000.zip",60),
 "V4mg40_s0":("models/final/V4mg40_s0_ck_180000.zip",40),"V4mg40_s1":("models/final/V4mg40_s1_ck_170000.zip",40),
 "V4mg40_s2":("models/final/V4mg40_s2_ck_190000.zip",40),"V4mg60_s0":("models/final/V4mg60_s0_ck_180000.zip",60),
 "V4mg60_s1":("models/final/V4mg60_s1_ck_70000.zip",60),"V4mg60_s2":("models/final/V4mg60_s2_ck_170000.zip",60),
}


def _mk_env(max_green, outgoing, tram_mask):
    cfg = EnvConfig(obs_zone_m=200.0, reward_zone_m=200.0, enforce_max_green=True,
                    max_green=max_green, min_green=10, yellow_time=3, delta_time=5,
                    sim_seconds=3600, sumo_seed=101, use_trams=False,
                    tram_service_mask=tram_mask, tram_t_max=60.0, obs_outgoing=outgoing)
    return TLSEnv(net_file=V2SNET, route_file=VAL, cfg=cfg, tram_route_file=E2.TRAM["0809"])


def _attach_ryg(env):
    seq = []
    inner = env._inner
    orig = inner._sumo_step.__func__
    def _p(self):
        orig(self)
        try: seq.append(self.sumo.trafficlight.getRedYellowGreenState(TARGET_TLS))
        except Exception: pass
    inner._sumo_step = types.MethodType(_p, inner)
    return seq


def run_alt():
    env = _mk_env(60, False, False); seq = _attach_ryg(env)
    alt = ALTController(min_green=10, delta_time=5, t_max=60.0)
    obs, _ = env.reset(); alt.reset(); done = False
    sw_allowed = sw_taken = 0
    while not done:
        mask = alt._enforcer.get_mask(); cur = alt._enforcer._last_green_phase
        a = alt.select_action()
        if float(np.asarray(mask).sum()) > 1.0:
            sw_allowed += 1
            if cur is not None and a != cur: sw_taken += 1
        obs, _, t, tr, _ = env.step(a); alt.after_step(); done = t or tr
    env.close()
    return seq, (sw_taken / sw_allowed if sw_allowed else float("nan"))


def run_model(path, mg):
    model = MaskedDQN.load(str(REPO / "rl" / path))
    outgoing = int(model.observation_space.shape[0]) > 29
    env = _mk_env(mg, outgoing, True); seq = _attach_ryg(env)
    obs, _ = env.reset(); done = False
    sw_allowed = sw_taken = vol_tram = n = 0
    while not done:
        ot = th.tensor(np.asarray(obs)[None, :], dtype=th.float32)
        mask = _mask_from_obs(ot, apply_tram_force=True)[0].cpu().numpy()
        a, _ = model.predict(obs, deterministic=True, apply_tram_force=True); a = int(a)
        cur = int(np.argmax(np.asarray(obs)[OBS_PHASE_SLICE]))
        min_ok = float(np.asarray(obs)[OBS_MIN_GREEN]) > 0.5
        tram_forced = (len(obs) > OBS_V2_SIZE and float(np.asarray(obs)[OBS_TRAM_WAIT]) >= 1.0 and min_ok)
        if float(mask.sum()) > 1.0:
            sw_allowed += 1
            if a != cur: sw_taken += 1
        if a == 1 and not tram_forced: vol_tram += 1
        n += 1
        obs, _, t, tr, _ = env.step(a); done = t or tr
    env.close()
    return seq, (sw_taken/sw_allowed if sw_allowed else float("nan")), vol_tram/n


def main():
    alt_seq, alt_sw = run_alt()
    print(f"ALT: first-opportunity switch rate = {100*alt_sw:.1f}%  (reference sequence, {len(alt_seq)} sim-seconds)\n")
    print(f"{'model':12}{'switch@1st%':>12}{'volTram%':>10}{'==ALT seq':>10}{'altlike':>9}")
    rows=[]
    for name,(path,mg) in MODELS.items():
        seq, sw, vt = run_model(path, mg)
        same = (len(seq)==len(alt_seq) and all(a==b for a,b in zip(seq,alt_seq)))
        altlike = sw >= 0.95
        rows.append((name, sw, vt, same, altlike))
        print(f"{name:12}{100*sw:>11.1f}{100*vt:>10.1f}{str(same):>10}{str(altlike):>9}")
    nalt = sum(1 for r in rows if r[4])
    print(f"\nalternation-like (switch@1st >= 95%): {nalt}/18")


if __name__ == "__main__":
    main()

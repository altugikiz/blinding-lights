"""
s6_v2.py — cost of a mask-forced Tram+rights phase in V2 (ONE model).

For every decision where the tram-service mask FORCES phase 1 while the policy's
base-preferred action (argmax Q over the min/max-green mask, no tram force) != 1,
log: Q-values (dQ = Q[pref]-Q[tram]), mean car halting 60 s before vs after, mean
per-step reward before vs after. Estimate break-even weight
  w_be = 1 + dQ / H,  H = sum_{k=0}^{K-1} gamma^k, K = T_max/delta_time = 12
(discounted steps a w=1 tram would keep loading the incoming pressure until the mask
fires anyway). Writes results/s6/<label>.csv (one row per forced event).
"""
from __future__ import annotations
import argparse, os, types
from pathlib import Path
import numpy as np
import torch as th
import pandas as pd

import evaluation as ev
from env_config import EnvConfig
from tls_env import TLSEnv
from masked_dqn import MaskedDQN
from approach_defs import APPROACHES, GREEN_PHASE_STATES, TARGET_TLS

T_MAX = 60.0
GAMMA = 0.99
K = int(T_MAX / 5)                      # 12 decision steps
H = sum(GAMMA ** k for k in range(K))   # ~11.36
CAR_LANES = [l for ap in APPROACHES.values() for l in ap.lanes]
CKPT = {"V2_s0": "models/stage1/V2_s0/ck_40000_steps.zip",
        "V2_s1": "models/stage1/V2_s1/ck_50000_steps.zip",
        "V2_s2": "models/stage1/V2_s2/ck_150000_steps.zip"}
DENS = ["1x", "2x", "3x"]
SEEDS = [42, 43, 44, 45, 46]


def car_halt(sumo):
    tot = 0
    for l in CAR_LANES:
        try:
            tot += sumo.lane.getLastStepHaltingNumber(l)
        except Exception:
            pass
    return tot


def run_one(model, dens, seed, tram):
    cfg = EnvConfig(obs_zone_m=200.0, reward_zone_m=200.0, enforce_max_green=True,
                    max_green=60, min_green=10, yellow_time=3, delta_time=5,
                    sim_seconds=3600, sumo_seed=seed, use_trams=False,
                    tram_service_mask=True, tram_t_max=T_MAX)
    env = TLSEnv(net_file=ev.NET_FILE, route_file=ev.ROUTE_BY_DENSITY[dens], cfg=cfg,
                 tram_route_file=tram)
    inner = env._inner
    halt_ts = []  # (t, car_halt) per sim second
    orig = inner._sumo_step.__func__
    def patched(self):
        orig(self)
        halt_ts.append((float(self.sumo.simulation.getTime()), car_halt(self.sumo)))
    inner._sumo_step = types.MethodType(patched, inner)

    obs, _ = env.reset()
    events = []            # (t_event, dQ, reward_at)
    reward_ts = []         # (t, reward)
    t = 0.0
    done = False
    while not done:
        # base mask (min/max green only), tram-force condition
        base = env._enforcer.get_mask() if env._enforcer is not None else np.ones(3, np.float32)
        switch_allowed = float(np.asarray(base).sum()) > 1.0
        tram_wait = getattr(env, "_tram_max_wait_s", 0.0)
        forcing = (tram_wait >= T_MAX) and switch_allowed
        # Q-values and base-preferred action
        with th.no_grad():
            q = model.q_net(th.tensor(obs[None, :], dtype=th.float32)).numpy()[0]
        qb = q.copy()
        qb[np.asarray(base) < 0.5] = -np.inf
        base_pref = int(np.argmax(qb))
        a, _ = model.predict(obs, deterministic=True)
        a = int(a)
        obs, reward, te, trunc, _ = env.step(a)
        t += 5.0
        reward_ts.append((t, float(reward)))
        if forcing and a == 1 and base_pref != 1:
            dQ = float(q[base_pref] - q[1])
            events.append((t, dQ))
        done = te or trunc
    env.close()

    # window stats around each event
    def win_mean(series, t0, lo, hi):
        vals = [v for (tt, v) in series if t0 + lo <= tt < t0 + hi]
        return float(np.mean(vals)) if vals else float("nan")
    rows = []
    for (te_, dQ) in events:
        rows.append({"density": dens, "seed": seed, "t": te_, "dQ": round(dQ, 3),
                     "halt_before": round(win_mean(halt_ts, te_, -60, 0), 2),
                     "halt_after": round(win_mean(halt_ts, te_, 0, 60), 2),
                     "reward_before": round(win_mean(reward_ts, te_, -60, 0), 2),
                     "reward_after": round(win_mean(reward_ts, te_, 0, 60), 2),
                     "w_be": round(1.0 + dQ / H, 2)})
    return rows


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--label", required=True, choices=list(CKPT))
    args = ap.parse_args()
    out = Path("results/s6"); out.mkdir(parents=True, exist_ok=True)
    of = out / f"{args.label}.csv"
    if of.exists():
        return
    model = MaskedDQN.load(CKPT[args.label])
    tram = ev.generate_tram_routes("08:00", "09:00")
    allrows = []
    for dens in DENS:
        for seed in SEEDS:
            for r in run_one(model, dens, seed, tram):
                r["label"] = args.label
                allrows.append(r)
    try: os.unlink(tram)
    except OSError: pass
    pd.DataFrame(allrows).to_csv(of, index=False)
    print(f"{args.label}: {len(allrows)} forced events; H={H:.2f}")


if __name__ == "__main__":
    main()

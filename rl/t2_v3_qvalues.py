"""
t2_v3_qvalues.py — V3 Q-value diagnostic at tram-waiting steps.

For each selected V3 model, over 1x/2x/3x x seeds 42-44 (window 08:00), at every step
where a tram is within the 200 m incoming zone AND stopped at its stop line, log the
Q-values of all 3 actions and the min/max-green mask. Report: how often Q(Tram+rights)
is below BOTH other actions, its mean rank, and how often the Tram+rights action was
VALID (not masked) at those steps. Writes results/t2_v3_qvalues.csv.
"""
from __future__ import annotations
import os, types
from pathlib import Path
import numpy as np
import torch as th
import pandas as pd

import evaluation as ev
from env_config import EnvConfig
from tls_env import TLSEnv
from masked_dqn import MaskedDQN
from approach_defs import TRAM_APPROACHES

PHASE_TRAM = 1
NEAR = 12.0
CKPT = {"V3_s0": "models/stage1/V3_s0/ck_80000_steps.zip",
        "V3_s1": "models/stage1/V3_s1/ck_40000_steps.zip"}
DENS = ["1x", "2x", "3x"]
SEEDS = [42, 43, 44]


def tram_stopped_at_line(sumo):
    for ta in TRAM_APPROACHES.values():
        lane = ta["lane"]
        try:
            L = sumo.lane.getLength(lane)
        except Exception:
            L = ta["length_m"]
        for v in sumo.lane.getLastStepVehicleIDs(lane):
            try:
                if (L - sumo.vehicle.getLanePosition(v)) <= NEAR and sumo.vehicle.getSpeed(v) < 0.1:
                    return True
            except Exception:
                pass
    return False


def run_one(model, dens, seed, tram, rows, label):
    cfg = EnvConfig(obs_zone_m=200.0, reward_zone_m=200.0, enforce_max_green=True,
                    max_green=60, min_green=10, yellow_time=3, delta_time=5,
                    sim_seconds=3600, sumo_seed=seed, use_trams=False)
    env = TLSEnv(net_file=ev.NET_FILE, route_file=ev.ROUTE_BY_DENSITY[dens], cfg=cfg,
                 tram_route_file=tram)
    inner = env._inner
    obs, _ = env.reset()
    done = False
    while not done:
        if tram_stopped_at_line(inner.sumo):
            with th.no_grad():
                q = model.q_net(th.tensor(obs[None, :], dtype=th.float32)).numpy()[0]
            mask = env.action_masks()  # min/max-green mask (V3 has no tram mask)
            tram_valid = bool(mask[PHASE_TRAM] > 0.5)
            # rank of tram action (1 = highest Q)
            order = np.argsort(-q)
            rank = int(np.where(order == PHASE_TRAM)[0][0]) + 1
            rows.append({"label": label, "density": dens, "seed": seed,
                         "q0": round(float(q[0]), 3), "q1_tram": round(float(q[1]), 3),
                         "q2": round(float(q[2]), 3),
                         "tram_is_lowest": bool(q[1] < q[0] and q[1] < q[2]),
                         "tram_rank": rank, "tram_valid": tram_valid,
                         "mask": f"{int(mask[0])}{int(mask[1])}{int(mask[2])}"})
        a, _ = model.predict(obs, deterministic=True)
        obs, _, te, tr, _ = env.step(int(a))
        done = te or tr
    env.close()


def main():
    ev.golden_check(verbose=True)
    rows = []
    tram = ev.generate_tram_routes("08:00", "09:00")
    for label, ck in CKPT.items():
        model = MaskedDQN.load(ck)
        for dens in DENS:
            for seed in SEEDS:
                run_one(model, dens, seed, tram, rows, label)
    try: os.unlink(tram)
    except OSError: pass
    df = pd.DataFrame(rows)
    df.to_csv("results/t2_v3_qvalues.csv", index=False)

    print("\n" + "=" * 90)
    print("T2  V3 Q-VALUES AT TRAM-WAITING STEPS (tram in zone AND stopped at line)")
    print("=" * 90)
    for label in CKPT:
        g = df[df.label == label]
        if not len(g):
            print(f"  {label}: no tram-waiting steps"); continue
        print(f"\n== {label} ==  tram-waiting steps n={len(g)}")
        print(f"   mean Q: phase0={g.q0.mean():.2f}  phase1_tram={g.q1_tram.mean():.2f}  phase2={g.q2.mean():.2f}")
        print(f"   Q(tram) is the LOWEST of the 3 actions: {100*g.tram_is_lowest.mean():.1f}% of steps")
        print(f"   mean rank of Q(tram) (1=best,3=worst): {g.tram_rank.mean():.2f}")
        print(f"   Tram+rights action was VALID (min/max-green mask): {100*g.tram_valid.mean():.1f}% of steps")
        vv = g[g.tram_valid]
        if len(vv):
            print(f"   among VALID steps: Q(tram) lowest {100*vv.tram_is_lowest.mean():.1f}%, mean rank {vv.tram_rank.mean():.2f}")
    print(f"\nAggregate (both V3 seeds, n={len(df)}): Q(tram) lowest {100*df.tram_is_lowest.mean():.1f}%, "
          f"tram valid {100*df.tram_valid.mean():.1f}%, mean rank {df.tram_rank.mean():.2f}")


if __name__ == "__main__":
    main()

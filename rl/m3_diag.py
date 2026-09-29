"""
m3_diag.py — Pilot training dynamics (M3).

Prints:
  1. DQN hyperparameters actually used + the exploration schedule base.
  2. Per-checkpoint table: epsilon, mean episode reward, mean TD loss (if logged),
     validation car E3 (1x/3x) and gridlocks.
  3. Reward-scale comparison: per-step V1 zone reward (zone_m=200) vs the old
     sumo-rl pressure (zone_m=0) on the SAME episode.
"""
from __future__ import annotations
import os, sys
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import traci

import evaluation as ev
from env_config import EnvConfig
from tls_env import TLSEnv, ZoneFeatureComputer

TOTAL = 40_000
FRAC = 0.3
EPS0, EPS1 = 1.0, 0.05
DECAY_STEPS = FRAC * TOTAL  # 12000


def epsilon(t):
    return max(EPS1, EPS0 + (EPS1 - EPS0) * min(1.0, t / DECAY_STEPS))


def main():
    print("=" * 78)
    print("M3  PILOT TRAINING DYNAMICS")
    print("=" * 78)
    print("\n1) DQN hyperparameters actually used (train_v1_pilot.py):")
    hp = {
        "learning_rate": "1e-4 (set)",
        "batch_size": "32 (set)",
        "buffer_size": "50_000 (set; SB3 default 1_000_000)",
        "learning_starts": "1000 (set; SB3 default 100)",
        "exploration_fraction": "0.3 (set; SB3 default 0.1)",
        "exploration_initial_eps": "1.0 (SB3 default, not overridden)",
        "exploration_final_eps": "0.05 (set)",
        "target_update_interval": "500 (set; SB3 default 10_000)",
        "train_freq": "4 (SB3 default, not overridden)",
        "gradient_steps": "1 (SB3 default, not overridden)",
        "gamma": "0.99 (set)",
        "tau": "1.0 (SB3 default, hard update)",
        "seed": "42 (set)",
    }
    for k, v in hp.items():
        print(f"   {k:<26}= {v}")
    print(f"\n   exploration schedule base: total_timesteps=40_000 passed to learn()")
    print(f"   (reset_num_timesteps=False, model created fresh at num_timesteps=0)")
    print(f"   epsilon decays 1.0 -> 0.05 LINEARLY over first {DECAY_STEPS:.0f} steps "
          f"(0.3 x 40_000), then constant 0.05.")

    # 2) per-checkpoint table
    l2 = pd.read_csv(ev.__dict__.get("RESULTS_DIR", Path("results")) / "l2_checkpoint_selection.csv") \
        if False else pd.read_csv(Path("results") / "l2_checkpoint_selection.csv")
    train = pd.read_csv(Path("results") / "v1_pilot_s42_train.csv")
    print("\n2) Per-checkpoint table:")
    print(f"   {'steps':>6}{'epsilon':>9}{'mean_ep_rew':>13}{'TDloss':>9}"
          f"{'E3_1x':>8}{'E3_3x':>8}{'gridlocks':>10}")
    for steps in sorted(l2["ckpt_steps"].unique()):
        eps = epsilon(steps)
        # mean episode reward over the 4000-step window ending at this checkpoint
        lo, hi = steps - 4000, steps
        win = train[(train["timestep"] > lo) & (train["timestep"] <= hi)]
        mean_rew = win["ep_reward"].mean() if len(win) else float("nan")
        g = l2[l2["ckpt_steps"] == steps]
        e3_1x = g[g["density"] == "1x"]["e3_mean"].astype(float).mean()
        e3_3x = g[g["density"] == "3x"]["e3_mean"].astype(float).mean()
        n_grid = int(g["gridlock"].sum())
        print(f"   {steps:>6}{eps:>9.3f}{mean_rew:>13.1f}{'n/a':>9}"
              f"{e3_1x:>8.2f}{e3_3x:>8.2f}{n_grid:>10}")
    print("   TDloss: not logged during training (verbose=0, no logger; replay buffer")
    print("   not saved with checkpoints) -> not recoverable without retraining (DO NOT train).")

    # 3) reward scale comparison on one episode
    print("\n3) Reward scale — V1 zone reward (zone_m=200) vs old sumo-rl pressure (zone_m=0),")
    print("   same episode (actuated program, 1x, seed 42, with trams):")
    tram = ev.generate_tram_routes("08:00", "09:00")
    cfg = EnvConfig(obs_zone_m=200.0, reward_zone_m=200.0, enforce_max_green=False,
                    max_green=60, min_green=10, yellow_time=3, delta_time=5,
                    sim_seconds=3600, sumo_seed=42, use_trams=False)
    env = TLSEnv(net_file=ev.NET_FILE, route_file=ev.ROUTE_1X, cfg=cfg, tram_route_file=tram)
    obs, _ = env.reset()
    zfc = ZoneFeatureComputer(traci)
    zfc.initialize()
    zone_rews, srl_rews = [], []
    done = False
    while not done:
        obs, reward, te, tr, _ = env.step(0)
        zone_rews.append(float(reward))                    # V1 zone reward (zone_m=200)
        srl_rews.append(float(zfc.zone_pressure(zone_m=0.0)))  # == sumo-rl pressure
        done = te or tr
    env.close()
    try: os.unlink(tram)
    except OSError: pass
    def stats(a):
        a = np.array(a)
        return a.min(), a.mean(), a.max(), a.std()
    zmn, zme, zmx, zsd = stats(zone_rews)
    smn, sme, smx, ssd = stats(srl_rews)
    print(f"   {'reward':<26}{'min':>10}{'mean':>10}{'max':>10}{'std':>10}")
    print(f"   {'V1 zone (zone_m=200)':<26}{zmn:>10.2f}{zme:>10.2f}{zmx:>10.2f}{zsd:>10.2f}")
    print(f"   {'sumo-rl pressure (zone=0)':<26}{smn:>10.2f}{sme:>10.2f}{smx:>10.2f}{ssd:>10.2f}")
    print(f"   n_steps={len(zone_rews)}")


if __name__ == "__main__":
    main()

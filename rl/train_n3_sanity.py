"""
train_n3_sanity.py — N3 learning-sanity run (SHORT diagnostic; NOT V1/V2/V3 training).

V1 env at FIXED 1x density, NO trams, 40k steps, the SAME DQN hyperparameters as
dqn_domain_random_s1 (notably exploration_fraction=0.1). TD loss is logged. Two
variants:
  U  reward_scale = 1.0    (raw zone pressure)
  S  reward_scale = 72.0   (zone saturation ~72 veh -> reward roughly in [-1, 1])
Each with 2 seeds. Checkpoints saved every 4k steps; after training each checkpoint
is evaluated (validation car E3 at 1x WITH trams, seed 42) so training and eval
never share a SUMO process.

Question: does either learn, and does it reach Max-Pressure's 1x E3 (~5.7 s)?
"""
from __future__ import annotations
import os, sys
from pathlib import Path
import numpy as np
import pandas as pd
from stable_baselines3.common.callbacks import BaseCallback, CheckpointCallback

from env_config import EnvConfig
from tls_env import TLSEnv
from masked_dqn import MaskedDQN
import evaluation as ev

REPO = Path(__file__).parent
NET = ev.NET_FILE
ROUTE_1X = ev.ROUTE_1X
OUT = REPO / "models" / "n3_sanity"
OUT.mkdir(parents=True, exist_ok=True)
RES = REPO / "results"

TOTAL = 40_000
CKPT = 4_000
ZONE_SAT = 72.0   # empirical max incoming zone count (reward min -72 in M3/N2)


class StepLogger(BaseCallback):
    """Log per-episode reward and the most recent TD loss."""
    def __init__(self):
        super().__init__()
        self.rows = []
        self._ep_r = 0.0
        self._ep_n = 0

    def _on_step(self):
        self._ep_r += float(self.locals["rewards"][0])
        self._ep_n += 1
        if self.locals["dones"][0]:
            loss = getattr(self.model, "_last_td_loss", float("nan"))
            self.rows.append({"timestep": self.num_timesteps,
                              "ep_reward": round(self._ep_r, 2),
                              "ep_steps": self._ep_n,
                              "td_loss": loss})
            self._ep_r = 0.0
            self._ep_n = 0
        return True


def run_variant(tag, reward_scale, seed):
    print(f"\n[TRAIN] variant={tag} seed={seed} reward_scale={reward_scale}", flush=True)
    cfg = EnvConfig(obs_zone_m=200.0, reward_zone_m=200.0, reward_scale=reward_scale,
                    enforce_max_green=True, max_green=60, min_green=10, yellow_time=3,
                    delta_time=5, sim_seconds=3600, sumo_seed=seed, use_trams=False)
    env = TLSEnv(net_file=NET, route_file=ROUTE_1X, cfg=cfg)
    model = MaskedDQN("MlpPolicy", env, learning_rate=1e-4, batch_size=32,
                      buffer_size=50_000, learning_starts=1000,
                      exploration_fraction=0.1, exploration_initial_eps=1.0,
                      exploration_final_eps=0.05, gamma=0.99,
                      target_update_interval=500, seed=seed, verbose=0)
    ckdir = OUT / f"{tag}_s{seed}"
    ckdir.mkdir(exist_ok=True)
    logger = StepLogger()
    ckcb = CheckpointCallback(save_freq=CKPT, save_path=str(ckdir),
                              name_prefix="ck", verbose=0)
    model.learn(total_timesteps=TOTAL, callback=[logger, ckcb], reset_num_timesteps=True)
    df = pd.DataFrame(logger.rows)
    df.to_csv(RES / f"n3_{tag}_s{seed}_train.csv", index=False)
    env.close()

    # post-hoc validation E3 at 1x WITH trams for each checkpoint
    tram = ev.generate_tram_routes("08:00", "09:00")
    val = []
    for ck in sorted(ckdir.glob("ck_*_steps.zip"),
                     key=lambda p: int(p.stem.split("_")[-2])):
        steps = int(ck.stem.split("_")[-2])
        m = MaskedDQN.load(str(ck))
        r = ev.run_episode("dqn", "1x", 42, tram, model=m)
        val.append({"steps": steps, "val_e3_1x": r["e3_mean"],
                    "arrived": r["n_arrived"], "gridlock": r["gridlock"],
                    "ph1": r["phase_1_share"]})
    try: os.unlink(tram)
    except OSError: pass
    vdf = pd.DataFrame(val)
    vdf.to_csv(RES / f"n3_{tag}_s{seed}_val.csv", index=False)
    return df, vdf


def curve(tag, seed, df, vdf):
    print(f"\n  === {tag} seed {seed} learning curve ===")
    print(f"    {'window':<10}{'mean_ep_rew':>13}{'mean_td_loss':>14}")
    for lo in range(0, TOTAL, CKPT):
        hi = lo + CKPT
        w = df[(df.timestep > lo) & (df.timestep <= hi)]
        mr = w["ep_reward"].mean() if len(w) else float("nan")
        ml = w["td_loss"].mean() if len(w) else float("nan")
        print(f"    {f'{lo//1000}-{hi//1000}k':<10}{mr:>13.2f}{ml:>14.4f}")
    print(f"    validation E3 @1x (with trams) per checkpoint:")
    print(f"    {'steps':>7}{'val_E3':>9}{'arrived':>9}{'ph1':>6}{'grid':>6}")
    for _, r in vdf.iterrows():
        print(f"    {int(r.steps):>7}{r.val_e3_1x:>9.2f}{int(r.arrived):>9}"
              f"{r.ph1:>6.2f}{str(r.gridlock)[0]:>6}")


def main():
    print("=" * 78)
    print("N3  LEARNING SANITY — V1 env, fixed 1x, no trams, 40k, old-DR hyperparams")
    print("  reference: Max-Pressure(headlink) 1x car E3 ~ 5.7 s; actuated(y3) ~10 s")
    print("=" * 78)
    results = {}
    for tag, rs in [("unscaled", 1.0), ("scaled", ZONE_SAT)]:
        for seed in (1, 2):
            df, vdf = run_variant(tag, rs, seed)
            results[(tag, seed)] = (df, vdf)
    for (tag, seed), (df, vdf) in results.items():
        curve(tag, seed, df, vdf)


if __name__ == "__main__":
    main()

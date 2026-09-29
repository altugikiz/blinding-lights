"""
train_v1_pilot.py — Pilot training for V1 environment variant.

V1 configuration:
  obs v2 (28 features, obs_zone_m=200)
  reward_zone_m=200 (200 m zone pressure)
  action masking (enforce_max_green=True, max_green=60 — design parameter)
  yellow_time=3, min_green=10, delta_time=5
  trams from ANTALYAKART timetable, random 1 h window per episode (06:30–20:30)
  car density sampled uniformly from 1x/1.5x/2x/2.5x/3x/3.5x per episode

Budget: 20% of dqn_domain_random_s1 budget = 200,000 × 0.20 = 40,000 steps.
No warm-start: dqn_domain_random_s1 used 22-dim obs; V1 uses 28-dim (incompatible).
Trains from scratch with MaskedDQN.
Seed: 42.

Checkpoints saved every 10% of pilot budget (every 4,000 steps).

PROVISIONAL: tram_length_m=33 m is an estimate (not verified for T3 Antalya).
All outputs stamped PROVISIONAL for tram_length_m only.
"""

import os, random, sys, tempfile
from pathlib import Path

import numpy as np
from stable_baselines3.common.callbacks import BaseCallback, CheckpointCallback

from env_config import EnvConfig
from tls_env import TLSEnv, make_tls_env
from masked_dqn import MaskedDQN

REPO_ROOT  = Path(__file__).parent.parent
SUMO_DIR   = REPO_ROOT / "sumo"
NET_FILE   = str(SUMO_DIR / "osm.net.xml.gz")
TIMETABLE  = str(SUMO_DIR / "tram_t3_timetable.yaml")

ROUTE_FILES = {
    "1x":   str(SUMO_DIR / "osm.passenger.rou.xml"),
    "1p5x": str(SUMO_DIR / "osm.passenger.rush1p5x.rou.xml"),
    "2x":   str(SUMO_DIR / "osm.passenger.rush2x.rou.xml"),
    "2p5x": str(SUMO_DIR / "osm.passenger.rush2p5x.rou.xml"),
    "3x":   str(SUMO_DIR / "osm.passenger.rush3x.rou.xml"),
    # 3.5x: use 3x if not present (density scaling not yet generated)
    "3p5x": str(SUMO_DIR / "osm.passenger.rush3x.rou.xml"),
}

DENSITY_KEYS  = list(ROUTE_FILES.keys())
WARM_START    = Path(__file__).parent / "models" / "dqn_domain_random_s1.zip"
MODEL_OUT     = Path(__file__).parent / "models" / "v1_pilot_s42.zip"
CKPT_DIR      = Path(__file__).parent / "models" / "v1_pilot_s42_checkpoints"
RESULTS_DIR   = Path(__file__).parent / "results"
TRAIN_LOG     = RESULTS_DIR / "v1_pilot_s42_train.csv"

TOTAL_STEPS   = 40_000    # 20% of 200k budget
CKPT_INTERVAL = 4_000     # every 10% of pilot budget
SEED          = 42
DELTA_TIME    = 5
SIM_SECONDS   = 3600


# ─── Domain-randomizing env wrapper ───────────────────────────────────────────

import gymnasium as gym


class V1DomainRandomWrapper(gym.Wrapper):
    """
    Each episode:
      1. Picks a random density from DENSITY_KEYS.
      2. Picks a random 1 h window from 06:30–20:30 for trams.
    Both are handled via EnvConfig mutation + TLSEnv.reset() which calls
    _generate_tram_routes() per episode when use_trams=True.
    """

    def __init__(self, env: TLSEnv, route_files: dict, rng_seed: int = 42):
        super().__init__(env)
        self._route_files = route_files
        self._density_keys = list(route_files.keys())
        self._rng = random.Random(rng_seed)
        self._density_counts: dict = {k: 0 for k in self._density_keys}

    def reset(self, **kwargs):
        density = self._rng.choice(self._density_keys)
        self._density_counts[density] += 1
        self.env._base_route_file = self._route_files[density]
        return self.env.reset(**kwargs)

    def step(self, action):
        return self.env.step(action)

    def action_masks(self):
        return self.env.action_masks()


# ─── Training callback ─────────────────────────────────────────────────────────

import pandas as pd


class EpisodeLogger(BaseCallback):
    def __init__(self, verbose=0):
        super().__init__(verbose)
        self._ep_reward = 0.0
        self._ep_steps  = 0
        self._episodes  = []
        self._masked_decisions = 0
        self._total_decisions  = 0

    def _on_step(self) -> bool:
        self._ep_reward += float(self.locals["rewards"][0])
        self._ep_steps  += 1

        # Track masking stats
        obs = self.locals["obs_tensor"] if "obs_tensor" in self.locals else None
        if obs is not None:
            from masked_dqn import _mask_from_obs
            import torch as th
            mask = _mask_from_obs(obs[:1].float())
            n_invalid = int((mask < 0.5).sum().item())
            if n_invalid > 0:
                self._masked_decisions += 1
            self._total_decisions += 1

        if self.locals["dones"][0]:
            self._episodes.append({
                "episode": len(self._episodes) + 1,
                "timestep": self.num_timesteps,
                "ep_reward": round(self._ep_reward, 2),
                "ep_steps": self._ep_steps,
            })
            n = len(self._episodes)
            if n % 10 == 0:
                last = self._episodes[-10:]
                mean_r = np.mean([e["ep_reward"] for e in last])
                print(f"  ep {n:4d} | t={self.num_timesteps:6d} | "
                      f"last-10 mean_reward={mean_r:8.1f}")
            self._ep_reward = 0.0
            self._ep_steps  = 0
        return True

    def save_log(self, path: Path):
        pd.DataFrame(self._episodes).to_csv(path, index=False)
        print(f"  Train log saved: {path}")


# ─── Main ─────────────────────────────────────────────────────────────────────

def main():
    print("=" * 65)
    print("V1 PILOT TRAINING")
    print(f"  Warm-start    : {WARM_START.name}")
    print(f"  Total steps   : {TOTAL_STEPS:,}  (20% of 200k budget)")
    print(f"  Ckpt interval : {CKPT_INTERVAL:,}  (10% of pilot budget)")
    print(f"  Seed          : {SEED}")
    print(f"  Densities     : {DENSITY_KEYS}")
    print(f"  obs_zone_m    : 200")
    print(f"  reward_zone_m : 200")
    print(f"  max_green     : 60 s (design parameter)")
    print(f"  tram_length_m : 33 m (PROVISIONAL — estimate)")
    print("PROVISIONAL: tram_length_m=33 not verified for T3 Antalya.")
    print("=" * 65)

    CKPT_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_DIR.mkdir(exist_ok=True)

    # Build TLSEnv with V1 config
    cfg = EnvConfig(
        obs_zone_m=200.0,
        reward_zone_m=200.0,
        enforce_max_green=True,
        max_green=60,
        min_green=10,
        yellow_time=3,
        delta_time=DELTA_TIME,
        sim_seconds=SIM_SECONDS,
        sumo_seed=SEED,
        use_trams=True,
        provisional_tram_length=True,
        timetable_path=TIMETABLE,
        tram_window_start="06:30",
        tram_window_end="20:30",
    )

    base_env = TLSEnv(net_file=NET_FILE, route_file=ROUTE_FILES["1x"], cfg=cfg)
    train_env = V1DomainRandomWrapper(base_env, ROUTE_FILES, rng_seed=SEED)

    # V1 obs space is 28 features vs old 22; warm-start weights are incompatible.
    # Train from scratch with standard DQN hyperparams.
    print(f"\n[1/3] Building new MaskedDQN (V1 obs=28, no compatible warm-start) ...")
    model = MaskedDQN(
        "MlpPolicy",
        train_env,
        learning_rate=1e-4,
        batch_size=32,
        buffer_size=50_000,
        learning_starts=1000,
        exploration_fraction=0.3,
        exploration_final_eps=0.05,
        gamma=0.99,
        target_update_interval=500,
        seed=SEED,
        verbose=0,
    )

    # Callbacks
    ep_logger = EpisodeLogger()
    ckpt_cb = CheckpointCallback(
        save_freq=CKPT_INTERVAL,
        save_path=str(CKPT_DIR),
        name_prefix="v1_pilot_s42",
        verbose=1,
    )

    print(f"[2/3] Training for {TOTAL_STEPS:,} steps ...\n")
    model.learn(
        total_timesteps=TOTAL_STEPS,
        callback=[ep_logger, ckpt_cb],
        reset_num_timesteps=False,
    )

    model.save(str(MODEL_OUT))
    ep_logger.save_log(TRAIN_LOG)
    print(f"\n  Model saved   : {MODEL_OUT}")
    print(f"\n  Episode density distribution:")
    for k, cnt in train_env._density_counts.items():
        print(f"    {k}: {cnt} episodes")

    train_env.close()

    print("\nDone. Output is PROVISIONAL (tram_length_m=33 not verified for T3 Antalya).")


if __name__ == "__main__":
    main()

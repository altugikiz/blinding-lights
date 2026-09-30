"""
train_stage1.py — stage-1 pre-registered training (V1/V2/V3). See configs/PROTOCOL.md.

Hyperparameters = those that trained dqn_domain_random_s1 (they learn; N3):
  lr 1e-4, batch 32, buffer 50k, learning_starts 1000, train_freq 4,
  target_update 500, gamma 0.99, exploration_fraction 0.1 (over 200k), net [64,64].

Usage:
    python train_stage1.py --variant V1 --seed 0 [--steps 200000] [--out-dir ...]

PROVISIONAL: tram_length_m=33 not verified for T3 Antalya.
"""
from __future__ import annotations
import argparse
import random
import time
from pathlib import Path

import numpy as np
import pandas as pd
import gymnasium as gym
from stable_baselines3.common.callbacks import BaseCallback, CheckpointCallback

from env_config import EnvConfig
from tls_env import TLSEnv
from masked_dqn import MaskedDQN

REPO = Path(__file__).parent
SUMO = REPO.parent / "sumo"
NET = str(SUMO / "osm.net.xml.gz")
TIMETABLE = str(SUMO / "tram_t3_timetable.yaml")

ROUTE_FILES = {
    "1x":   str(SUMO / "osm.passenger.rou.xml"),
    "1p5x": str(SUMO / "osm.passenger.rush1p5x.rou.xml"),
    "2x":   str(SUMO / "osm.passenger.rush2x.rou.xml"),
    "2p5x": str(SUMO / "osm.passenger.rush2p5x.rou.xml"),
    "3x":   str(SUMO / "osm.passenger.rush3x.rou.xml"),
    "3p5x": str(SUMO / "osm.passenger.rush3x.rou.xml"),  # no 3.5x file -> reuse 3x
}
DENSITY_KEYS = list(ROUTE_FILES.keys())

VARIANTS = {
    "V1": dict(tram_service_mask=False, tram_t_max=60.0, tram_reward_weight=1.0),
    "V2": dict(tram_service_mask=True,  tram_t_max=60.0, tram_reward_weight=1.0),
    "V3": dict(tram_service_mask=False, tram_t_max=60.0, tram_reward_weight=50.0),
    # Stage 2 (pre-registered; see configs/PROTOCOL_STAGE2.md): mask + weight combined.
    # max_green=40 comes from the T1 experiment (pass --max-green 40 at launch).
    "V4a": dict(tram_service_mask=True, tram_t_max=60.0, tram_reward_weight=10.0),
    "V4b": dict(tram_service_mask=True, tram_t_max=60.0, tram_reward_weight=50.0),
    # V2mg40: control = mask (T_max=60) + w_tram=1, launched at max_green=40. Isolates
    # the effect of w_tram vs V4a/V4b (same mask+max_green, weight 10/50).
    "V2mg40": dict(tram_service_mask=True, tram_t_max=60.0, tram_reward_weight=1.0),
}


class DomainRandomWrapper(gym.Wrapper):
    def __init__(self, env: TLSEnv, route_files: dict, rng_seed: int):
        super().__init__(env)
        self._rf = route_files
        self._keys = list(route_files.keys())
        self._rng = random.Random(rng_seed)
        self.density_counts = {k: 0 for k in self._keys}
        self.density_log = []

    def reset(self, **kw):
        d = self._rng.choice(self._keys)
        self.density_counts[d] += 1
        self.density_log.append(d)
        self.env._base_route_file = self._rf[d]
        return self.env.reset(**kw)

    def step(self, a):
        return self.env.step(a)

    def action_masks(self):
        return self.env.action_masks()


class StepLogger(BaseCallback):
    def __init__(self, log_path: Path):
        super().__init__()
        self.log_path = log_path
        self.rows = []
        self._r = 0.0
        self._n = 0
        self._t0 = time.time()

    def _on_step(self):
        self._r += float(self.locals["rewards"][0])
        self._n += 1
        if self.locals["dones"][0]:
            loss = getattr(self.model, "_last_td_loss", float("nan"))
            self.rows.append({"episode": len(self.rows) + 1,
                              "timestep": self.num_timesteps,
                              "ep_reward": round(self._r, 2),
                              "ep_steps": self._n,
                              "td_loss": loss,
                              "elapsed_s": round(time.time() - self._t0, 1)})
            pd.DataFrame(self.rows).to_csv(self.log_path, index=False)
            self._r = 0.0
            self._n = 0
        return True


def build_env(variant: str, seed: int, max_green: int = 60) -> DomainRandomWrapper:
    v = VARIANTS[variant]
    cfg = EnvConfig(
        obs_zone_m=200.0, reward_zone_m=200.0,
        enforce_max_green=True, max_green=max_green, min_green=10, yellow_time=3,
        delta_time=5, sim_seconds=3600, sumo_seed=seed,
        use_trams=True, provisional_tram_length=True, timetable_path=TIMETABLE,
        tram_window_start="06:30", tram_window_end="20:30",
        tram_service_mask=v["tram_service_mask"], tram_t_max=v["tram_t_max"],
        tram_reward_weight=v["tram_reward_weight"],
    )
    base = TLSEnv(net_file=NET, route_file=ROUTE_FILES["1x"], cfg=cfg)
    return DomainRandomWrapper(base, ROUTE_FILES, rng_seed=seed)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", required=True,
                    choices=["V1", "V2", "V3", "V4a", "V4b", "V2mg40"])
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--steps", type=int, default=200_000)
    ap.add_argument("--ckpt-interval", type=int, default=10_000)
    ap.add_argument("--max-green", type=int, default=60)
    ap.add_argument("--out-dir", default=None)
    args = ap.parse_args()

    out = Path(args.out_dir) if args.out_dir else (
        REPO / "models" / "stage1" / f"{args.variant}_s{args.seed}")
    out.mkdir(parents=True, exist_ok=True)
    res_dir = REPO / "results"
    res_dir.mkdir(exist_ok=True)
    stage_prefix = "stage2" if args.variant in ("V2mg40", "V4a", "V4b") else "stage1"
    train_log = res_dir / f"{stage_prefix}_{args.variant}_s{args.seed}_train.csv"

    print("=" * 70, flush=True)
    print(f"STAGE-1 TRAINING  variant={args.variant}  seed={args.seed}", flush=True)
    print(f"  steps={args.steps:,}  ckpt every {args.ckpt_interval:,}", flush=True)
    print(f"  knobs={VARIANTS[args.variant]}", flush=True)
    print(f"  out={out}", flush=True)
    print("  PROVISIONAL: tram_length_m=33 not verified for T3 Antalya.", flush=True)
    print("=" * 70, flush=True)

    print(f"  max_green={args.max_green}", flush=True)
    env = build_env(args.variant, args.seed, max_green=args.max_green)
    print(f"  obs_space={env.observation_space}  act_space={env.action_space}", flush=True)

    model = MaskedDQN(
        "MlpPolicy", env,
        learning_rate=1e-4, batch_size=32, buffer_size=50_000,
        learning_starts=1000, train_freq=4, gradient_steps=1,
        target_update_interval=500, gamma=0.99,
        exploration_fraction=0.1, exploration_initial_eps=1.0,
        exploration_final_eps=0.05, seed=args.seed, verbose=0,
    )
    logger = StepLogger(train_log)
    ckcb = CheckpointCallback(save_freq=args.ckpt_interval, save_path=str(out),
                              name_prefix="ck", verbose=1)
    t0 = time.time()
    model.learn(total_timesteps=args.steps, callback=[logger, ckcb],
                reset_num_timesteps=True)
    model.save(str(out / "final.zip"))
    dt = time.time() - t0
    print(f"\n  DONE variant={args.variant} seed={args.seed} in {dt/60:.1f} min "
          f"({1000*dt/args.steps:.1f} s/1k steps)", flush=True)
    print(f"  density counts: {env.density_counts}", flush=True)
    print(f"  train log: {train_log}", flush=True)


if __name__ == "__main__":
    main()

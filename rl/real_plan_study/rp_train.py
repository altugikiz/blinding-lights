"""
rp_train.py — DQN training for the real-plan study (PREREGISTRATION §4a + Amendment 1), with
exact checkpoint/resume.

Hyperparameters = final configuration (rl/train_study_d.py:252-259): lr 1e-4, batch 32,
buffer 50 000, learning_starts 1000, train_freq 4, gradient_steps 1, target_update_interval 500,
gamma 0.99, exploration_fraction 0.1, eps 1.0 -> 0.05 (passed; see rp_masked_dqn.py on how
the final configuration's MaskedDQN uses them), MlpPolicy default architecture, seed = training
seed. torch uses 1 thread (one core per run).

Outputs in --out-dir:
  ck_<N>_steps.zip   every --ckpt-interval timesteps (by num_timesteps, survives resumes)
  final.zip          after --steps timesteps
  train_log.csv      one row per finished episode
  resume/            state at the last episode boundary: model, replay buffer, RNG states
                     (numpy global, python, torch, action space, env generator snapshot taken
                     BEFORE the auto-reset's draw). Written to resume.tmp/ then swapped in.
  DONE               completion marker (written last)
Re-running the same command resumes from resume/ if it exists.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import pickle
import random
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np                                            # noqa: E402
import torch as th                                            # noqa: E402
from stable_baselines3.common.callbacks import BaseCallback   # noqa: E402

import rp_config as C                                         # noqa: E402
from rp_env import RPEnv                                      # noqa: E402
from rp_masked_dqn import RPMaskedDQN                         # noqa: E402

HYPER = dict(learning_rate=1e-4, batch_size=32, buffer_size=50_000, learning_starts=1000,
             train_freq=4, gradient_steps=1, target_update_interval=500, gamma=0.99,
             exploration_fraction=0.1, exploration_initial_eps=1.0, exploration_final_eps=0.05)
LOG_FIELDS = ["episode", "num_timesteps", "level", "demand_seed", "tram_window_start",
              "ep_reward_scaled", "n_steps", "n_arrived_cars", "n_scheduled_cars", "gridlock",
              "car_e3", "tram_delay", "force_firings", "invalid_actions", "td_loss",
              "wall_s"]


class TrainCallback(BaseCallback):
    def __init__(self, env: RPEnv, out: Path, ckpt_interval: int, n_logged: int):
        super().__init__()
        self.env, self.out, self.ckpt_interval = env, out, ckpt_interval
        self.ep_r, self.ep_n, self.n_logged = 0.0, 0, n_logged
        self.t0 = time.time()

    def _on_step(self) -> bool:
        m = self.model
        self.ep_r += float(self.locals["rewards"][0])
        self.ep_n += 1
        if m.num_timesteps % self.ckpt_interval == 0:
            m.save(str(self.out / f"ck_{m.num_timesteps}_steps.zip"))
        if self.locals["dones"][0]:
            le = self.env.last_episode or {}
            self.n_logged += 1
            row = {"episode": self.n_logged, "num_timesteps": m.num_timesteps,
                   "level": le.get("level"), "demand_seed": le.get("demand_seed"),
                   "tram_window_start": le.get("tram_window_start"),
                   "ep_reward_scaled": round(self.ep_r, 6), "n_steps": self.ep_n,
                   "n_arrived_cars": le.get("n_arrived_cars"),
                   "n_scheduled_cars": le.get("n_scheduled_cars"), "gridlock": le.get("gridlock"),
                   "car_e3": le.get("car_e3"), "tram_delay": le.get("tram_delay"),
                   "force_firings": le.get("force_firings"),
                   "invalid_actions": le.get("invalid_actions"),
                   "td_loss": getattr(m, "_last_td_loss", ""),
                   "wall_s": round(time.time() - self.t0, 1)}
            log = self.out / "train_log.csv"
            new = not log.exists()
            with open(log, "a", newline="") as f:
                w = csv.DictWriter(f, fieldnames=LOG_FIELDS)
                if new:
                    w.writeheader()
                w.writerow(row)
            self.ep_r, self.ep_n = 0.0, 0
            n = self.n_logged
            # executed by RPMaskedDQN._on_step after the transition is stored (see there)
            m._post_step_hook = lambda: save_resume(m, self.env, self.out, n)
        return True


def save_resume(model, env: RPEnv, out: Path, n_logged: int):
    tmp = out / "resume.tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir()
    model.save(str(tmp / "model.zip"))
    model.save_replay_buffer(str(tmp / "replay.pkl"))
    state = {"np_global": np.random.get_state(), "py_random": random.getstate(),
             "torch": th.get_rng_state(), "action_space": model.action_space.np_random.bit_generator.state,
             "env_rng_before_reset": env.rng_state_before_reset,
             "num_timesteps": model.num_timesteps, "n_logged": n_logged}
    with open(tmp / "rng.pkl", "wb") as f:
        pickle.dump(state, f)
    (tmp / "complete").write_text("1\n")
    old = out / "resume.old"
    shutil.rmtree(old, ignore_errors=True)
    if (out / "resume").exists():
        os.replace(out / "resume", old)
    os.replace(tmp, out / "resume")
    shutil.rmtree(old, ignore_errors=True)


def _resume_dir(out: Path):
    for d in (out / "resume", out / "resume.old"):
        if (d / "complete").exists():
            return d
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--steps", type=int, default=200_000)
    ap.add_argument("--ckpt-interval", type=int, default=10_000)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--sigma", type=float, default=None, help="default: sigma.json")
    a = ap.parse_args()
    th.set_num_threads(1)
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    if (out / "DONE").exists():
        print("DONE already"); return
    sigma = a.sigma if a.sigma is not None else json.load(open(C.RES / "sigma.json"))["sigma"]
    env = RPEnv(sigma=sigma, train=True, seed=a.seed)
    rd = _resume_dir(out)
    if rd is None:
        for f in list(out.glob("ck_*_steps.zip")) + [out / "train_log.csv"]:
            if f.exists():
                f.unlink()                 # partial outputs of a run without any resume state
        model = RPMaskedDQN("MlpPolicy", env, seed=a.seed, verbose=0, **HYPER)
        n_logged = 0
        remaining, reset = a.steps, True
        print(f"start seed={a.seed} steps={a.steps} sigma={sigma}", flush=True)
    else:
        model = RPMaskedDQN.load(str(rd / "model.zip"), env=env)
        model.load_replay_buffer(str(rd / "replay.pkl"))
        st = pickle.load(open(rd / "rng.pkl", "rb"))
        # RNG states are restored AFTER load (load -> _setup_model -> set_random_seed)
        np.random.set_state(st["np_global"]); random.setstate(st["py_random"])
        th.set_rng_state(st["torch"])
        model.action_space.np_random.bit_generator.state = st["action_space"]
        env.rng.bit_generator.state = st["env_rng_before_reset"]
        n_logged = st["n_logged"]
        k = model.num_timesteps % model.train_freq.frequency
        model._resume_align = (model.train_freq.frequency - k) if k else None
        # keep exactly the log rows written up to the resume point
        log = out / "train_log.csv"
        if log.exists():
            rows = list(csv.DictReader(open(log)))[:n_logged]
            with open(log, "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=LOG_FIELDS); w.writeheader(); w.writerows(rows)
        for f in out.glob("ck_*_steps.zip"):
            if int(f.stem.split("_")[1]) > model.num_timesteps:
                f.unlink()               # written after the resume point; will be rewritten
        remaining, reset = a.steps - model.num_timesteps, False
        print(f"resume from {rd.name} at num_timesteps={model.num_timesteps} "
              f"(episodes {n_logged}), remaining {remaining}", flush=True)
    model.mask_fn = env.action_masks
    cb = TrainCallback(env, out, a.ckpt_interval, n_logged)
    t0 = time.time()
    model.learn(total_timesteps=remaining, callback=cb, reset_num_timesteps=reset)
    dt = time.time() - t0
    model.save(str(out / "final.zip"))
    env.close()
    (out / "DONE").write_text(f"steps={a.steps} wall_s_this_process={dt:.1f}\n")
    print(f"DONE seed={a.seed} steps={a.steps} in {dt:.1f}s ({remaining/dt:.1f} steps/s)", flush=True)


if __name__ == "__main__":
    main()

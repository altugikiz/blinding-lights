"""
L2 regularization (weight decay) experiment on v2 training config.

Identical to v2 hyperparameters + weight_decay=1e-4 via policy_kwargs.
Checkpoints every 20k steps; each checkpoint evaluated deterministically.
Best checkpoint selected by: lowest mean_wait AND no phase lock (>60%).
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from stable_baselines3 import DQN
from stable_baselines3.common.callbacks import CheckpointCallback, BaseCallback
from sumo_rl import SumoEnvironment

REPO_ROOT = Path(__file__).parent.parent
SUMO_DIR = REPO_ROOT / "sumo"
NET_FILE = SUMO_DIR / "osm.net.xml.gz"
ROUTE_FILE = SUMO_DIR / "osm.passenger.rou.xml"

RESULTS_DIR = Path(__file__).parent / "results"
RESULTS_DIR.mkdir(exist_ok=True)
MODELS_DIR = Path(__file__).parent / "models"

TARGET_TLS = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
SIM_SECONDS = 3600
DELTA_TIME = 5
TRAIN_STEPS = 100_000
CHECKPOINT_FREQ = 20_000
WEIGHT_DECAY = 1e-4

# v2 reference for pass/fail
V2_MEAN_WAIT = 14.67   # s
V2_LAST20_STD = 54.9   # reward std from RESULTS.md


def make_train_env(seed: int) -> SumoEnvironment:
    env = SumoEnvironment(
        net_file=str(NET_FILE),
        route_file=str(ROUTE_FILE),
        use_gui=False,
        num_seconds=SIM_SECONDS,
        delta_time=DELTA_TIME,
        single_agent=True,
        fixed_ts=False,
        sumo_warnings=False,
        add_system_info=True,
        add_per_agent_info=False,
        sumo_seed=seed,
        reward_fn="pressure",
        min_green=10,
    )
    env.ts_ids = [TARGET_TLS]
    env.observations = {TARGET_TLS: None}
    env.rewards = {TARGET_TLS: None}
    return env


def make_eval_env() -> SumoEnvironment:
    env = SumoEnvironment(
        net_file=str(NET_FILE),
        route_file=str(ROUTE_FILE),
        use_gui=False,
        num_seconds=SIM_SECONDS,
        delta_time=DELTA_TIME,
        single_agent=True,
        fixed_ts=False,
        sumo_warnings=False,
        add_system_info=True,
        add_per_agent_info=False,
        sumo_seed=42,
        reward_fn="pressure",
        min_green=10,
    )
    env.ts_ids = [TARGET_TLS]
    env.observations = {TARGET_TLS: None}
    env.rewards = {TARGET_TLS: None}
    return env


def eval_checkpoint(model_path: str) -> dict:
    model = DQN.load(model_path)
    env = make_eval_env()
    obs, _ = env.reset()
    ts = env.traffic_signals[TARGET_TLS]

    waits, queues, speeds = [], [], []
    phase_counts = {}
    done = False

    while not done:
        action, _ = model.predict(obs, deterministic=True)
        obs, _, term, trunc, info = env.step(int(action))
        waits.append(info.get("system_mean_waiting_time", 0.0))
        queues.append(ts.get_total_queued())
        speeds.append(ts.get_average_speed())
        p = ts.green_phase
        phase_counts[p] = phase_counts.get(p, 0) + 1
        done = term or trunc

    env.close()

    total = sum(phase_counts.values())
    phase_pct = {p: round(100 * c / total, 1) for p, c in sorted(phase_counts.items())}
    locked = any(v > 60.0 for v in phase_pct.values())

    return {
        "mean_wait_s": round(float(np.mean(waits)), 2),
        "max_wait_s": round(float(np.max(waits)), 2),
        "mean_queue": round(float(np.mean(queues)), 2),
        "mean_speed_norm": round(float(np.mean(speeds)), 3),
        "phase_pct": phase_pct,
        "phase_locked": locked,
    }


class EpisodeLogger(BaseCallback):
    def __init__(self):
        super().__init__()
        self._ep_reward = 0.0
        self._episodes = []

    def _on_step(self) -> bool:
        self._ep_reward += float(self.locals["rewards"][0])
        if self.locals["dones"][0]:
            self._episodes.append({
                "episode": len(self._episodes) + 1,
                "timestep": self.num_timesteps,
                "ep_reward": round(self._ep_reward, 2),
            })
            if len(self._episodes) % 20 == 0:
                last20 = [e["ep_reward"] for e in self._episodes[-20:]]
                print(f"  ep {len(self._episodes):4d} | t={self.num_timesteps:7d} | "
                      f"last-20 mean={np.mean(last20):8.1f}  std={np.std(last20):6.1f}")
            self._ep_reward = 0.0
        return True

    def last20_std(self) -> float:
        if len(self._episodes) < 20:
            return float("nan")
        return float(np.std([e["ep_reward"] for e in self._episodes[-20:]]))


def run_seed(seed: int):
    ckpt_dir = MODELS_DIR / f"l2_reg_s{seed}_checkpoints"
    ckpt_dir.mkdir(parents=True, exist_ok=True)

    print(f"\n{'='*60}")
    print(f"SEED {seed}  |  weight_decay={WEIGHT_DECAY}")
    print(f"{'='*60}")

    train_env = make_train_env(seed)

    model = DQN(
        "MlpPolicy",
        train_env,
        learning_rate=1e-3,
        buffer_size=50_000,
        batch_size=64,
        learning_starts=1_000,
        exploration_fraction=0.2,
        exploration_final_eps=0.05,
        target_update_interval=500,
        policy_kwargs={"optimizer_kwargs": {"weight_decay": WEIGHT_DECAY}},
        verbose=0,
        seed=seed,
    )

    ckpt_cb = CheckpointCallback(
        save_freq=CHECKPOINT_FREQ,
        save_path=str(ckpt_dir),
        name_prefix="l2_ckpt",
        verbose=0,
    )
    ep_cb = EpisodeLogger()

    model.learn(total_timesteps=TRAIN_STEPS, callback=[ckpt_cb, ep_cb], reset_num_timesteps=True)
    train_env.close()

    last20_std = ep_cb.last20_std()
    print(f"\n  Last-20 reward std: {last20_std:.1f}  (v2 reference: {V2_LAST20_STD})")

    # Eval each checkpoint
    print(f"\n  Evaluating checkpoints ...")
    checkpoints = sorted(ckpt_dir.glob("l2_ckpt_*steps.zip"))
    rows = []
    for ckpt in checkpoints:
        # SB3 CheckpointCallback names: l2_ckpt_20000_steps.zip
        step_str = ckpt.stem.split("_")[-2]
        step = int(step_str)
        print(f"    {ckpt.name} ...", end=" ", flush=True)
        r = eval_checkpoint(str(ckpt))
        phases_str = "  ".join(f"Ph{p}:{v}%" for p, v in r["phase_pct"].items())
        lock_flag = " LOCK" if r["phase_locked"] else ""
        print(f"mean_wait={r['mean_wait_s']}s  [{phases_str}]{lock_flag}")
        rows.append({"seed": seed, "checkpoint_step": step, **r,
                     "phase_str": phases_str, "last20_std": round(last20_std, 1)})

    # Select best: no lock first, then lowest mean_wait
    valid = [r for r in rows if not r["phase_locked"]]
    pool = valid if valid else rows
    best = min(pool, key=lambda r: r["mean_wait_s"])
    best["selected"] = True
    for r in rows:
        if r is not best:
            r["selected"] = False

    print(f"\n  Selected checkpoint: step {best['checkpoint_step']}  "
          f"mean_wait={best['mean_wait_s']}s  locked={best['phase_locked']}")

    # Copy selected model
    selected_src = ckpt_dir / f"l2_ckpt_{best['checkpoint_step']}_steps.zip"
    selected_dst = MODELS_DIR / f"dqn_l2_reg_s{seed}.zip"
    import shutil
    shutil.copy(selected_src, selected_dst)
    print(f"  Saved: {selected_dst.name}")

    return rows, last20_std, best


def main():
    all_rows = []
    seed_summaries = []

    for seed in [0, 1]:
        rows, last20_std, best = run_seed(seed)
        all_rows.extend(rows)
        seed_summaries.append({
            "seed": seed,
            "best_step": best["checkpoint_step"],
            "mean_wait_s": best["mean_wait_s"],
            "max_wait_s": best["max_wait_s"],
            "mean_queue": best["mean_queue"],
            "mean_speed_norm": best["mean_speed_norm"],
            "phase_locked": best["phase_locked"],
            "phase_str": best["phase_str"],
            "last20_std": round(last20_std, 1),
        })

    # Save checkpoint eval table
    df_ckpt = pd.DataFrame(all_rows)
    df_ckpt.drop(columns=["phase_pct"], errors="ignore").to_csv(
        RESULTS_DIR / "l2_reg_checkpoints.csv", index=False)

    # Print final summary + criteria
    print(f"\n{'='*60}")
    print("FINAL SUMMARY — L2 REG (weight_decay=1e-4)")
    print(f"{'='*60}")
    print(f"{'Seed':<6} {'BestStep':>9} {'mean_wait':>10} {'max_wait':>10} "
          f"{'queue':>7} {'speed':>7} {'locked':>7} {'last20_std':>11}")
    print("-" * 70)
    for s in seed_summaries:
        print(f"{s['seed']:<6} {s['best_step']:>9} {s['mean_wait_s']:>9.2f}s "
              f"{s['max_wait_s']:>9.2f}s {s['mean_queue']:>7.2f} "
              f"{s['mean_speed_norm']:>7.3f} {str(s['phase_locked']):>7} "
              f"{s['last20_std']:>11.1f}")

    print(f"\n--- CRITERIA ---")
    for s in seed_summaries:
        c1 = s["mean_wait_s"] <= V2_MEAN_WAIT
        c2 = s["last20_std"] <= V2_LAST20_STD * 1.1   # 10% tolerance
        c3 = not s["phase_locked"]
        print(f"\n  Seed {s['seed']}:")
        print(f"  [{'PASS' if c1 else 'FAIL'}] mean_wait <= v2 (14.67s) : {s['mean_wait_s']}s")
        print(f"  [{'PASS' if c2 else 'FAIL'}] last20_std <= v2×1.1 (60.4) : {s['last20_std']}")
        print(f"  [{'PASS' if c3 else 'FAIL'}] no phase lock : locked={s['phase_locked']}")


if __name__ == "__main__":
    main()

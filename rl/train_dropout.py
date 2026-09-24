"""
Dropout regularization experiment: v2 hyperparams + DropoutDQNPolicy(dropout_rate=0.1).
No weight decay — isolates dropout's effect from L2.
Checkpoint selection every 20k steps; best non-locked checkpoint selected.
"""

import shutil
from pathlib import Path

import numpy as np
import pandas as pd
from stable_baselines3 import DQN
from stable_baselines3.common.callbacks import CheckpointCallback, BaseCallback
from sumo_rl import SumoEnvironment

from dropout_policy import DropoutDQNPolicy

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
DROPOUT_RATE = 0.1


def make_train_env(seed: int) -> SumoEnvironment:
    env = SumoEnvironment(
        net_file=str(NET_FILE), route_file=str(ROUTE_FILE),
        use_gui=False, num_seconds=SIM_SECONDS, delta_time=DELTA_TIME,
        single_agent=True, fixed_ts=False, sumo_warnings=False,
        add_system_info=True, add_per_agent_info=False,
        sumo_seed=seed, reward_fn="pressure", min_green=10,
    )
    env.ts_ids = [TARGET_TLS]
    env.observations = {TARGET_TLS: None}
    env.rewards = {TARGET_TLS: None}
    return env


def make_eval_env() -> SumoEnvironment:
    env = SumoEnvironment(
        net_file=str(NET_FILE), route_file=str(ROUTE_FILE),
        use_gui=False, num_seconds=SIM_SECONDS, delta_time=DELTA_TIME,
        single_agent=True, fixed_ts=False, sumo_warnings=False,
        add_system_info=True, add_per_agent_info=False,
        sumo_seed=42, reward_fn="pressure", min_green=10,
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
    waits, queues, speeds, phase_counts = [], [], [], {}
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
    return {
        "mean_wait_s": round(float(np.mean(waits)), 2),
        "max_wait_s": round(float(np.max(waits)), 2),
        "mean_queue": round(float(np.mean(queues)), 2),
        "mean_speed_norm": round(float(np.mean(speeds)), 3),
        "phase_pct": phase_pct,
        "phase_locked": any(v > 60.0 for v in phase_pct.values()),
    }


class EpisodeLogger(BaseCallback):
    def __init__(self):
        super().__init__()
        self._ep_reward = 0.0
        self._episodes = []

    def _on_step(self) -> bool:
        self._ep_reward += float(self.locals["rewards"][0])
        if self.locals["dones"][0]:
            self._episodes.append({"episode": len(self._episodes) + 1,
                                    "timestep": self.num_timesteps,
                                    "ep_reward": round(self._ep_reward, 2)})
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


def run_seed(seed: int) -> tuple:
    ckpt_dir = MODELS_DIR / f"dropout_s{seed}_checkpoints"
    ckpt_dir.mkdir(parents=True, exist_ok=True)

    print(f"\n{'='*60}")
    print(f"SEED {seed}  |  DropoutDQNPolicy(dropout_rate={DROPOUT_RATE})  no weight_decay")
    print(f"{'='*60}")

    train_env = make_train_env(seed)
    model = DQN(
        DropoutDQNPolicy, train_env,
        learning_rate=1e-3, buffer_size=50_000, batch_size=64,
        learning_starts=1_000, exploration_fraction=0.2,
        exploration_final_eps=0.05, target_update_interval=500,
        policy_kwargs={"dropout_rate": DROPOUT_RATE},
        verbose=0, seed=seed,
    )

    ckpt_cb = CheckpointCallback(save_freq=CHECKPOINT_FREQ, save_path=str(ckpt_dir),
                                  name_prefix="dropout_ckpt", verbose=0)
    ep_cb = EpisodeLogger()
    model.learn(total_timesteps=TRAIN_STEPS, callback=[ckpt_cb, ep_cb],
                reset_num_timesteps=True)
    train_env.close()

    last20_std = ep_cb.last20_std()
    print(f"\n  Last-20 reward std: {last20_std:.1f}")

    print(f"  Evaluating checkpoints ...")
    checkpoints = sorted(ckpt_dir.glob("dropout_ckpt_*steps.zip"))
    rows = []
    for ckpt in checkpoints:
        step = int(ckpt.stem.split("_")[-2])
        print(f"    step {step:6d} ...", end=" ", flush=True)
        r = eval_checkpoint(str(ckpt))
        phases_str = "  ".join(f"Ph{p}:{v}%" for p, v in r["phase_pct"].items())
        lock_flag = " LOCK" if r["phase_locked"] else ""
        print(f"mean_wait={r['mean_wait_s']}s  [{phases_str}]{lock_flag}")
        rows.append({"seed": seed, "checkpoint_step": step, **r,
                     "phase_str": phases_str, "last20_std": round(last20_std, 1)})

    valid = [r for r in rows if not r["phase_locked"]]
    pool = valid if valid else rows
    best = min(pool, key=lambda r: r["mean_wait_s"])
    for r in rows:
        r["selected"] = (r is best)

    print(f"\n  Selected: step {best['checkpoint_step']}  "
          f"mean_wait={best['mean_wait_s']}s  locked={best['phase_locked']}")

    src = ckpt_dir / f"dropout_ckpt_{best['checkpoint_step']}_steps.zip"
    dst = MODELS_DIR / f"dqn_dropout_s{seed}.zip"
    shutil.copy(src, dst)
    print(f"  Saved: {dst.name}")

    return rows, last20_std, best


def main():
    all_rows, summaries = [], []

    for seed in [0, 1]:
        rows, last20_std, best = run_seed(seed)
        all_rows.extend(rows)
        summaries.append({
            "seed": seed, "config": "dropout_only",
            "best_step": best["checkpoint_step"],
            "mean_wait_s": best["mean_wait_s"],
            "max_wait_s": best["max_wait_s"],
            "phase_locked": best["phase_locked"],
            "phase_str": best["phase_str"],
            "last20_std": round(last20_std, 1),
        })

    df = pd.DataFrame(all_rows)
    df.drop(columns=["phase_pct"], errors="ignore").to_csv(
        RESULTS_DIR / "dropout_checkpoints.csv", index=False)

    # Four-way comparison
    v2 =       [{"config": "v2_final",      "seed": 0, "best_step": 100000, "mean_wait_s": "N/A†", "last20_std": 45.9, "phase_locked": False, "phase_str": "Ph0:29.4%  Ph2:70.6%"},
                 {"config": "v2_final",      "seed": 1, "best_step": 100000, "mean_wait_s": "N/A†", "last20_std": 43.5, "phase_locked": False, "phase_str": "—"}]
    ckpt_only= [{"config": "ckpt_only",     "seed": 0, "best_step":  80000, "mean_wait_s":   4.60, "last20_std": 45.9, "phase_locked": False, "phase_str": "Ph0:56.4%  Ph2:43.6%"},
                 {"config": "ckpt_only",     "seed": 1, "best_step":  40000, "mean_wait_s":   4.66, "last20_std": 43.5, "phase_locked": False, "phase_str": "Ph0:45.6%  Ph2:54.4%"}]
    l2 =       [{"config": "ckpt+L2",       "seed": 0, "best_step":  20000, "mean_wait_s":   4.84, "last20_std": 34.3, "phase_locked": False, "phase_str": "Ph0:55.0%  Ph2:45.0%"},
                 {"config": "ckpt+L2",       "seed": 1, "best_step":  20000, "mean_wait_s":   4.59, "last20_std": 38.0, "phase_locked": False, "phase_str": "Ph0:56.5%  Ph2:43.5%"}]

    print(f"\n{'='*72}")
    print("FOUR-WAY COMPARISON")
    print(f"{'='*72}")
    print(f"{'Config':<20} {'Seed':>4} {'BestStep':>9} {'mean_wait†':>11} "
          f"{'last20_std':>11} {'Locked':>7}")
    print("-" * 72)
    for r in v2 + ckpt_only + l2 + summaries:
        mw = r["mean_wait_s"] if isinstance(r["mean_wait_s"], str) \
            else f"{r['mean_wait_s']:.2f}s"
        print(f"{r['config']:<20} {r['seed']:>4} {r['best_step']:>9} {mw:>11} "
              f"{r['last20_std']:>11.1f} {str(r['phase_locked']):>7}")

    print(f"\n  † system_mean_waiting_time — not comparable in magnitude to v2's junction-level 14.67s")
    print(f"\n  Phase distributions (selected checkpoint):")
    for r in v2 + ckpt_only + l2 + summaries:
        print(f"    {r['config']:20s} seed{r['seed']}: {r['phase_str']}")


if __name__ == "__main__":
    main()

"""
Learning rate search: 5e-4, 1e-3 (v2 reference), 2e-3.
v2 hyperparams otherwise: no weight_decay, no dropout, checkpoint selection every 20k.
2 seeds × 3 lr values × 100k timesteps = 6 runs.
"""

import shutil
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

LR_VALUES = [5e-4, 1e-3, 2e-3]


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


def run(lr: float, seed: int) -> tuple:
    lr_tag = f"{lr:.0e}".replace("-0", "-")   # e.g. "5e-4", "1e-3", "2e-3"
    ckpt_dir = MODELS_DIR / f"lr{lr_tag}_s{seed}_checkpoints"
    ckpt_dir.mkdir(parents=True, exist_ok=True)

    print(f"\n{'='*60}")
    print(f"lr={lr}  seed={seed}")
    print(f"{'='*60}")

    train_env = make_train_env(seed)
    model = DQN(
        "MlpPolicy", train_env,
        learning_rate=lr,
        buffer_size=50_000, batch_size=64, learning_starts=1_000,
        exploration_fraction=0.2, exploration_final_eps=0.05,
        target_update_interval=500,
        verbose=0, seed=seed,
    )
    ckpt_cb = CheckpointCallback(save_freq=CHECKPOINT_FREQ, save_path=str(ckpt_dir),
                                  name_prefix="lr_ckpt", verbose=0)
    ep_cb = EpisodeLogger()
    model.learn(total_timesteps=TRAIN_STEPS, callback=[ckpt_cb, ep_cb],
                reset_num_timesteps=True)
    train_env.close()

    last20_std = ep_cb.last20_std()
    print(f"\n  Last-20 std: {last20_std:.1f}")

    print(f"  Evaluating checkpoints ...")
    checkpoints = sorted(ckpt_dir.glob("lr_ckpt_*steps.zip"))
    rows = []
    for ckpt in checkpoints:
        step = int(ckpt.stem.split("_")[-2])
        print(f"    step {step:6d} ...", end=" ", flush=True)
        r = eval_checkpoint(str(ckpt))
        phases_str = "  ".join(f"Ph{p}:{v}%" for p, v in r["phase_pct"].items())
        lock_flag = " LOCK" if r["phase_locked"] else ""
        print(f"mean_wait={r['mean_wait_s']}s  [{phases_str}]{lock_flag}")
        rows.append({"lr": lr, "seed": seed, "checkpoint_step": step, **r,
                     "phase_str": phases_str, "last20_std": round(last20_std, 1)})

    valid = [r for r in rows if not r["phase_locked"]]
    pool = valid if valid else rows
    best = min(pool, key=lambda r: r["mean_wait_s"])
    for r in rows:
        r["selected"] = (r is best)

    lock_count = sum(1 for r in rows if r["phase_locked"])
    print(f"  Selected: step {best['checkpoint_step']}  "
          f"mean_wait={best['mean_wait_s']}s  locked={best['phase_locked']}  "
          f"lock_rate={lock_count}/{len(rows)}")

    src = ckpt_dir / f"lr_ckpt_{best['checkpoint_step']}_steps.zip"
    dst = MODELS_DIR / f"dqn_lr{lr_tag}_s{seed}.zip"
    shutil.copy(src, dst)

    return rows, last20_std, best, lock_count


def main():
    all_rows, summaries = [], []

    for lr in LR_VALUES:
        for seed in [0, 1]:
            rows, last20_std, best, lock_count = run(lr, seed)
            all_rows.extend(rows)
            lr_tag = f"{lr:.0e}".replace("-0", "-")
            summaries.append({
                "lr": lr, "lr_tag": lr_tag, "seed": seed,
                "best_step": best["checkpoint_step"],
                "mean_wait_s": best["mean_wait_s"],
                "max_wait_s": best["max_wait_s"],
                "phase_locked": best["phase_locked"],
                "phase_str": best["phase_str"],
                "last20_std": round(last20_std, 1),
                "lock_rate": f"{lock_count}/5",
            })

    df = pd.DataFrame(all_rows)
    df.drop(columns=["phase_pct"], errors="ignore").to_csv(
        RESULTS_DIR / "lr_search_checkpoints.csv", index=False)

    # Summary table
    print(f"\n{'='*80}")
    print("LR SEARCH SUMMARY")
    print(f"{'='*80}")
    print(f"{'lr':<8} {'seed':>4} {'best_step':>10} {'mean_wait†':>11} "
          f"{'last20_std':>11} {'locked':>7} {'lock_rate':>10}")
    print("-" * 80)
    for s in summaries:
        print(f"{s['lr_tag']:<8} {s['seed']:>4} {s['best_step']:>10} "
              f"{s['mean_wait_s']:>10.2f}s {s['last20_std']:>11.1f} "
              f"{str(s['phase_locked']):>7} {s['lock_rate']:>10}")

    print(f"\n  Phase distributions (selected checkpoint):")
    for s in summaries:
        print(f"    lr={s['lr_tag']:6s} seed{s['seed']}: {s['phase_str']}")

    # Per-lr aggregated
    print(f"\n  Per-lr aggregated (mean across seeds):")
    print(f"  {'lr':<8} {'mean last20_std':>16} {'lock_rate_total':>16}")
    print(f"  {'-'*44}")
    for lr in LR_VALUES:
        lr_tag = f"{lr:.0e}".replace("-0", "-")
        sub = [s for s in summaries if s["lr"] == lr]
        mean_std = np.mean([s["last20_std"] for s in sub])
        total_locks = sum(int(s["lock_rate"].split("/")[0]) for s in sub)
        total_ckpts = sum(int(s["lock_rate"].split("/")[1]) for s in sub)
        print(f"  {lr_tag:<8} {mean_std:>16.1f} {total_locks}/{total_ckpts:>14}")

    print(f"\n  Reference (ckpt_only, lr=1e-3): last20_std 45.9/43.5, lock_rate 0/10")
    print(f"  Reference (L2,        lr=1e-3): last20_std 34.3/38.0, lock_rate 2/10")
    print(f"  Reference (dropout,   lr=1e-3): last20_std 38.6/40.0, lock_rate 3/10")


if __name__ == "__main__":
    main()

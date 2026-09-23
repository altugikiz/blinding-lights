"""
Long DQN run: 400,000 timesteps with v2 settings (pressure reward, min_green=10).

Purpose: determine whether the policy converges (reward plateau in last 20%)
or continues to fluctuate beyond the 100k run.

Outputs:
  rl/results/long_train_log.csv   — per-episode reward log
  rl/results/long_metrics.csv     — deterministic eval metrics
  rl/models/dqn_long.zip          — trained model
"""

import time
from pathlib import Path

import numpy as np
import pandas as pd

from dqn_shared import (
    RESULTS_DIR, MODELS_DIR,
    EpisodeLogCallback, make_dqn, make_env, run_eval,
)

TOTAL_TIMESTEPS = 400_000
STEPS_PER_EP    = 720          # SIM_SECONDS / DELTA_TIME
TRIPINFO_PATH   = "/tmp/long_eval_tripinfo.xml"
MODEL_OUT       = MODELS_DIR / "dqn_long.zip"
TRAIN_CSV       = RESULTS_DIR / "long_train_log.csv"
METRICS_CSV     = RESULTS_DIR / "long_metrics.csv"

V2_LAST20_MEAN  = 17.8   # from 100k v2 run (last 20 episodes)
V2_LAST20_STD   = None   # computed below from v2 log for comparison


def convergence_report(df: pd.DataFrame) -> None:
    """Print reward trend analysis: first/mid/last 20% slices + std dev."""
    n = len(df)
    slice_size = max(1, n // 5)

    slices = {
        "first 20%": df.head(slice_size),
        "mid   20%": df.iloc[n//2 - slice_size//2: n//2 + slice_size//2],
        "last  20%": df.tail(slice_size),
    }
    print("\n  Reward trend (episode total reward):")
    for label, s in slices.items():
        print(f"    {label}: mean={s.total_reward.mean():8.1f}  "
              f"std={s.total_reward.std():6.1f}  "
              f"min={s.total_reward.min():8.1f}  "
              f"max={s.total_reward.max():8.1f}")

    last = df.tail(slice_size)
    last_mean = last.total_reward.mean()
    last_std  = last.total_reward.std()

    # Compare with v2 100k last-20 stats if log exists
    v2_log = RESULTS_DIR / "dqn_train_log_v2.csv"
    if v2_log.exists():
        v2 = pd.read_csv(v2_log)
        v2_slice = v2.tail(max(1, len(v2) // 5))
        v2_mean = v2_slice.total_reward.mean()
        v2_std  = v2_slice.total_reward.std()
        print(f"\n  Last-20% comparison:")
        print(f"    100k v2 run : mean={v2_mean:8.1f}  std={v2_std:6.1f}")
        print(f"    400k run    : mean={last_mean:8.1f}  std={last_std:6.1f}")
        if last_std < v2_std * 0.8:
            verdict = "CONVERGED (std reduced >20% vs 100k)"
        elif abs(last_mean - v2_mean) < v2_std:
            verdict = "SIMILAR — 100k may have been sufficient"
        else:
            verdict = "DIFFERENT — longer training changed the policy"
        print(f"    Verdict: {verdict}")

    # Rolling mean to detect plateau
    roll = df.total_reward.rolling(20).mean().dropna()
    if len(roll) >= 40:
        early_roll = roll.iloc[:len(roll)//4].mean()
        late_roll  = roll.iloc[-len(roll)//4:].mean()
        delta_roll = late_roll - early_roll
        flat = abs(delta_roll) < 0.05 * abs(early_roll) if early_roll != 0 else False
        print(f"\n  Rolling-20 mean: early={early_roll:.1f}  late={late_roll:.1f}  "
              f"Δ={delta_roll:+.1f}  {'→ PLATEAU' if flat else '→ still drifting'}")


def main() -> None:
    n_eps = TOTAL_TIMESTEPS // STEPS_PER_EP
    est_min = TOTAL_TIMESTEPS / (100_000 / 9.1)
    print(f"Long DQN run: {TOTAL_TIMESTEPS:,} timesteps "
          f"(~{n_eps} episodes, ~{est_min:.0f} min estimated)")
    print("Settings: pressure reward, min_green=10, delta_time=5\n")

    train_env = make_env()
    model = make_dqn(train_env, seed=0)
    callback = EpisodeLogCallback()

    t0 = time.time()
    model.learn(total_timesteps=TOTAL_TIMESTEPS, callback=callback)
    elapsed = time.time() - t0
    train_env.close()

    model.save(str(MODEL_OUT))
    callback.save_csv(TRAIN_CSV)
    print(f"\nTraining done in {elapsed/60:.1f} min")

    log_df = pd.read_csv(TRAIN_CSV)
    convergence_report(log_df)

    summary = run_eval(model, tripinfo_path=TRIPINFO_PATH, label="400k model")
    summary.pop("df").to_csv(METRICS_CSV, index=False)
    print(f"\nMetrics saved to {METRICS_CSV}")


if __name__ == "__main__":
    main()

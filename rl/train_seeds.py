"""
Multi-seed DQN test: 3 independent 100k runs (seeds 0, 1, 2) with v2 settings.

Purpose: measure result variance — if seed 0 was lucky, other seeds will show
large spread in final reward, waiting time, or phase distribution.

Outputs:
  rl/results/seed_{N}_train_log.csv    — per-episode reward log per seed
  rl/results/seed_{N}_metrics.csv      — deterministic eval metrics per seed
  rl/results/seed_summary.csv          — aggregated table + mean ± std
  rl/models/dqn_seed_{N}.zip           — trained model per seed
"""

import time
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from dqn_shared import (
    RESULTS_DIR, MODELS_DIR,
    EpisodeLogCallback, make_dqn, make_env, run_eval,
)

SEEDS           = [0, 1, 2]
TOTAL_TIMESTEPS = 100_000
STEPS_PER_EP    = 720


def train_one_seed(seed: int) -> dict:
    """Train one model, run eval, return summary dict."""
    print(f"\n{'='*60}")
    print(f"Seed {seed} — {TOTAL_TIMESTEPS:,} timesteps")
    print(f"{'='*60}")

    train_env = make_env()
    model     = make_dqn(train_env, seed=seed)
    callback  = EpisodeLogCallback()

    t0 = time.time()
    model.learn(total_timesteps=TOTAL_TIMESTEPS, callback=callback)
    elapsed = time.time() - t0
    train_env.close()

    model_path = MODELS_DIR / f"dqn_seed_{seed}.zip"
    train_csv  = RESULTS_DIR / f"seed_{seed}_train_log.csv"
    model.save(str(model_path))
    callback.save_csv(train_csv)
    print(f"  Training done in {elapsed/60:.1f} min")

    log_df = pd.read_csv(train_csv)
    last20 = log_df.tail(max(1, len(log_df) // 5))

    summary = run_eval(
        model,
        tripinfo_path=f"/tmp/dqn_seed{seed}_tripinfo.xml",
        label=f"seed {seed}",
    )
    metrics_df = summary.pop("df")
    metrics_df.to_csv(RESULTS_DIR / f"seed_{seed}_metrics.csv", index=False)

    summary["seed"]             = seed
    summary["train_time_min"]   = round(elapsed / 60, 1)
    summary["last20_ep_mean"]   = round(last20.total_reward.mean(), 2)
    summary["last20_ep_std"]    = round(last20.total_reward.std(), 2)
    return summary


def print_seed_table(rows: list[dict]) -> None:
    keys_to_show = [
        "seed",
        "last20_ep_mean", "last20_ep_std",
        "tls_mean_waiting_s", "tls_max_waiting_s",
        "tls_mean_queue", "tls_max_queue",
        "tls_mean_speed",
        "completed_trips",
    ]
    # Collect phase keys present
    phase_keys = sorted(k for k in rows[0] if k.startswith("phase_"))
    keys_to_show += phase_keys

    print("\n" + "=" * 90)
    print("MULTI-SEED RESULTS (3 × 100k timesteps, pressure reward, min_green=10)")
    print("=" * 90)

    # Header
    col_w = 18
    header = "  ".join(f"{k:<{col_w}}" for k in keys_to_show)
    print(header)
    print("-" * len(header))

    # Rows
    for r in rows:
        line = "  ".join(f"{str(r.get(k,'')):<{col_w}}" for k in keys_to_show)
        print(line)

    print("-" * len(header))

    # Mean ± std across seeds
    numeric_keys = [k for k in keys_to_show if k != "seed"]
    means, stds = {}, {}
    for k in numeric_keys:
        vals = [r[k] for r in rows if isinstance(r.get(k), (int, float))]
        means[k] = round(np.mean(vals), 2) if vals else None
        stds[k]  = round(np.std(vals, ddof=1), 2) if len(vals) > 1 else None

    mean_line = f"  {'mean±std':<{col_w}}"
    for k in numeric_keys:
        cell = f"{means[k]}±{stds[k]}" if means[k] is not None else "-"
        mean_line += f"  {cell:<{col_w}}"
    print(mean_line)

    # Variance verdict
    print()
    wait_std  = stds.get("tls_mean_waiting_s", 0) or 0
    wait_mean = means.get("tls_mean_waiting_s", 1) or 1
    cv = wait_std / abs(wait_mean) * 100 if wait_mean else 0
    if cv < 10:
        verdict = f"LOW variance (CV={cv:.1f}%) — results are stable across seeds"
    elif cv < 25:
        verdict = f"MODERATE variance (CV={cv:.1f}%) — some sensitivity to seed"
    else:
        verdict = f"HIGH variance (CV={cv:.1f}%) — results depend heavily on seed"
    print(f"  Variance verdict (tls_mean_waiting_s): {verdict}")


def main() -> None:
    n_eps = TOTAL_TIMESTEPS // STEPS_PER_EP
    est_total = len(SEEDS) * TOTAL_TIMESTEPS / (100_000 / 9.1)
    print(f"Multi-seed DQN: {len(SEEDS)} seeds × {TOTAL_TIMESTEPS:,} timesteps "
          f"(~{n_eps} episodes each, ~{est_total:.0f} min total estimated)")
    print(f"Seeds: {SEEDS}\n")

    all_summaries = []
    for seed in SEEDS:
        summary = train_one_seed(seed)
        all_summaries.append(summary)

    # Aggregate CSV (one row per seed, no 'df' column)
    agg = [{k: v for k, v in s.items()} for s in all_summaries]
    pd.DataFrame(agg).to_csv(RESULTS_DIR / "seed_summary.csv", index=False)

    print_seed_table(all_summaries)
    print(f"\nSeed summary saved to {RESULTS_DIR / 'seed_summary.csv'}")


if __name__ == "__main__":
    main()

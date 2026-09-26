"""
Fairness reward experiment: domain_random_s1 warm-start + starvation penalty.

R = R_pressure - λ_f * Σ_{k∈{N,E,S,W}} max(0, W_k(t) - W_threshold)²

W_threshold = 15s  (≈ mean of P95 values from 5-seed audit: EAST 21.5s, SOUTH 15.7s,
                      WEST 5.8s, NORTH 9.8s → avg 13.2s, rounded up to 15s for headroom)
λ_f = 0.001        (calibrated: pressure per-step ~0.03–0.05; NORTH spike 131s gives
                    0.001×116²=13.5 — meaningful correction without overwhelming pressure)

Warm-start: dqn_domain_random_s1.zip (22-dim obs, same space, no weight padding needed)
3 seeds × 100k timesteps, checkpoint selection every 20k.

Evaluation:
  (a) Per-direction mean/max/P95 waiting time (N/E/S/W separately)
  (b) General traffic: mean_wait, throughput vs domain_random_s1 baseline
  (c) Phase lock check
"""

import os, sys, shutil, csv
from pathlib import Path
import numpy as np
from stable_baselines3 import DQN
from stable_baselines3.common.callbacks import CheckpointCallback, BaseCallback
from sumo_rl import SumoEnvironment

sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))

REPO_ROOT   = Path(__file__).parent.parent
NET_FILE    = REPO_ROOT / "sumo" / "osm.net.xml.gz"
ROUTE_FILE  = REPO_ROOT / "sumo" / "osm.passenger.rou.xml"
MODELS_DIR  = Path(__file__).parent / "models"
RESULTS_DIR = Path(__file__).parent / "results"
RESULTS_DIR.mkdir(exist_ok=True)

DR_S1_MODEL = MODELS_DIR / "dqn_domain_random_s1.zip"
TARGET_TLS  = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
SIM_SECONDS = 3600
DELTA_TIME  = 5
TRAIN_STEPS     = 100_000
CHECKPOINT_FREQ = 20_000

W_THRESHOLD = 15.0   # seconds — P95-based threshold
LAMBDA_F    = 0.001  # starvation penalty weight
DIRECTIONS  = ["EAST", "SOUTH", "WEST", "NORTH"]

# domain_random_s1 baseline (from domain_random_eval_s1.csv, 1x dqn row)
BASELINE_MEAN_WAIT = 4.74

APPROACH_TO_DIR = {
    "91763916#5":  "EAST",
    "963338738#0": "SOUTH",
    "336112873#4": "WEST",
    "91763930#2":  "NORTH",
}


# ---------------------------------------------------------------------------
# Fairness reward
# ---------------------------------------------------------------------------

def fairness_reward(ts) -> float:
    pressure = ts.get_pressure()
    lane_waits = ts.get_accumulated_waiting_time_per_lane()
    lane_w_map = dict(zip(ts.lanes, lane_waits))

    # Group lanes by direction, take mean per direction
    dir_mean = {}
    for d in DIRECTIONS:
        vals = [w for lane, w in lane_w_map.items()
                if APPROACH_TO_DIR.get(lane.rsplit("_", 1)[0]) == d]
        dir_mean[d] = float(np.mean(vals)) if vals else 0.0

    penalty = sum(max(0.0, dir_mean[d] - W_THRESHOLD) ** 2 for d in DIRECTIONS)
    return pressure - LAMBDA_F * penalty


# ---------------------------------------------------------------------------
# Environment factory
# ---------------------------------------------------------------------------

def make_env(sumo_seed=None) -> SumoEnvironment:
    kwargs = dict(
        net_file=str(NET_FILE), route_file=str(ROUTE_FILE),
        use_gui=False, num_seconds=SIM_SECONDS, delta_time=DELTA_TIME,
        single_agent=True, fixed_ts=False,
        reward_fn=fairness_reward,
        min_green=10, sumo_warnings=False,
        add_system_info=True, add_per_agent_info=False,
    )
    if sumo_seed is not None:
        kwargs["sumo_seed"] = sumo_seed
    env = SumoEnvironment(**kwargs)
    env.ts_ids = [TARGET_TLS]
    env.observations = {TARGET_TLS: None}
    env.rewards = {TARGET_TLS: None}
    return env


# ---------------------------------------------------------------------------
# Eval helpers
# ---------------------------------------------------------------------------

def eval_checkpoint(ckpt_path: str) -> dict:
    model = DQN.load(ckpt_path)
    env = make_env(sumo_seed=42)
    obs, _ = env.reset()
    ts = env.traffic_signals[TARGET_TLS]
    waits, phase_counts = [], {}
    done = False
    while not done:
        action, _ = model.predict(obs, deterministic=True)
        obs, _, term, trunc, info = env.step(int(action))
        waits.append(info.get("system_mean_waiting_time", 0.0))
        p = ts.green_phase
        phase_counts[p] = phase_counts.get(p, 0) + 1
        done = term or trunc
    env.close()
    total = sum(phase_counts.values())
    phase_pct = {p: round(100 * c / total, 1) for p, c in sorted(phase_counts.items())}
    return {
        "mean_wait_s": round(float(np.mean(waits)), 2),
        "phase_pct": phase_pct,
        "phase_locked": any(v > 60.0 for v in phase_pct.values()),
    }


def eval_full(model: DQN, sumo_seed: int) -> dict:
    """Full eval: per-direction wait stats + general traffic metrics."""
    env = make_env(sumo_seed=sumo_seed)
    obs, _ = env.reset()
    ts = env.traffic_signals[TARGET_TLS]

    lane_to_dir = {lane: APPROACH_TO_DIR.get(lane.rsplit("_", 1)[0])
                   for lane in ts.lanes}

    dir_series = {d: [] for d in DIRECTIONS}
    all_waits, phase_counts = [], {}
    trips = 0
    done = False

    while not done:
        action, _ = model.predict(obs, deterministic=True)
        obs, _, term, trunc, info = env.step(int(action))
        all_waits.append(info.get("system_mean_waiting_time", 0.0))

        lane_wait_list = ts.get_accumulated_waiting_time_per_lane()
        lane_w_map = dict(zip(ts.lanes, lane_wait_list))
        for d in DIRECTIONS:
            vals = [w for lane, w in lane_w_map.items() if lane_to_dir.get(lane) == d]
            dir_series[d].append(float(np.mean(vals)) if vals else 0.0)

        p = ts.green_phase
        phase_counts[p] = phase_counts.get(p, 0) + 1
        trips += env.sumo.simulation.getArrivedNumber()
        done = term or trunc

    env.close()
    total = sum(phase_counts.values())
    phase_pct = {p: round(100 * c / total, 1) for p, c in sorted(phase_counts.items())}

    result = {
        "sumo_seed": sumo_seed,
        "mean_wait_s": round(float(np.mean(all_waits)), 2),
        "max_wait_s":  round(float(np.max(all_waits)), 2),
        "trips": trips,
        "phase_pct": phase_pct,
        "phase_locked": any(v > 60.0 for v in phase_pct.values()),
    }
    for d in DIRECTIONS:
        s = np.array(dir_series[d])
        result[f"{d}_mean"] = round(float(np.mean(s)), 2)
        result[f"{d}_max"]  = round(float(np.max(s)), 2)
        result[f"{d}_p95"]  = round(float(np.percentile(s, 95)), 2)
    return result


# ---------------------------------------------------------------------------
# Episode logger
# ---------------------------------------------------------------------------

class EpisodeLogger(BaseCallback):
    def __init__(self):
        super().__init__()
        self._ep_reward = 0.0
        self._episodes = []

    def _on_step(self) -> bool:
        self._ep_reward += float(self.locals["rewards"][0])
        if self.locals["dones"][0]:
            self._episodes.append(self.num_timesteps)
            if len(self._episodes) % 20 == 0:
                recent = [self._ep_reward]  # approximation; just log
            self._ep_reward = 0.0
        return True

    def _on_step_log(self):
        pass


class EpisodeLogger(BaseCallback):
    def __init__(self):
        super().__init__()
        self._ep_reward = 0.0
        self._ep_rewards = []

    def _on_step(self) -> bool:
        self._ep_reward += float(self.locals["rewards"][0])
        if self.locals["dones"][0]:
            self._ep_rewards.append(round(self._ep_reward, 2))
            n = len(self._ep_rewards)
            if n % 20 == 0:
                last20 = self._ep_rewards[-20:]
                print(f"  ep {n:4d} | t={self.num_timesteps:7d} | "
                      f"last-20 mean={np.mean(last20):8.1f}  std={np.std(last20):6.1f}")
            self._ep_reward = 0.0
        return True

    def last20_std(self):
        if len(self._ep_rewards) < 20:
            return float("nan")
        return float(np.std(self._ep_rewards[-20:]))


# ---------------------------------------------------------------------------
# Train + eval one seed
# ---------------------------------------------------------------------------

def run_seed(seed: int) -> dict:
    print(f"\n{'='*60}")
    print(f"SEED {seed}  |  fairness reward  W_thr={W_THRESHOLD}s  λ_f={LAMBDA_F}")
    print(f"{'='*60}")

    ckpt_dir = MODELS_DIR / f"fairness_s{seed}_checkpoints"
    ckpt_dir.mkdir(parents=True, exist_ok=True)

    train_env = make_env(sumo_seed=seed)

    # Warm-start from domain_random_s1
    print("\n[0] Loading domain_random_s1 weights...")
    model = DQN.load(str(DR_S1_MODEL), env=train_env)
    model.learning_starts = 0   # buffer empty but skip warmup — already warm policy
    print("    Done.")

    ckpt_cb = CheckpointCallback(save_freq=CHECKPOINT_FREQ, save_path=str(ckpt_dir),
                                  name_prefix="fair_ckpt", verbose=0)
    ep_cb = EpisodeLogger()

    print(f"\n[1] Training {TRAIN_STEPS} steps...")
    model.learn(total_timesteps=TRAIN_STEPS, callback=[ckpt_cb, ep_cb],
                reset_num_timesteps=True)
    train_env.close()
    print(f"    Last-20 reward std: {ep_cb.last20_std():.1f}")

    # Checkpoint selection
    print("\n[2] Checkpoint evaluation...")
    checkpoints = sorted(ckpt_dir.glob("fair_ckpt_*steps.zip"))
    ckpt_rows = []
    for ckpt in checkpoints:
        step = int(ckpt.stem.split("_")[-2])
        r = eval_checkpoint(str(ckpt))
        phases_str = "  ".join(f"Ph{p}:{v}%" for p, v in r["phase_pct"].items())
        lock_flag = " LOCK" if r["phase_locked"] else ""
        print(f"    step {step:6d}  mean_wait={r['mean_wait_s']}s  [{phases_str}]{lock_flag}")
        ckpt_rows.append({"step": step, **r})

    valid = [r for r in ckpt_rows if not r["phase_locked"]]
    pool = valid if valid else ckpt_rows
    best = min(pool, key=lambda r: r["mean_wait_s"])
    lock_rate = sum(1 for r in ckpt_rows if r["phase_locked"])
    print(f"    Selected: step {best['step']}  mean_wait={best['mean_wait_s']}s  "
          f"lock_rate={lock_rate}/{len(ckpt_rows)}")

    best_path = ckpt_dir / f"fair_ckpt_{best['step']}_steps.zip"
    save_path  = MODELS_DIR / f"dqn_fairness_s{seed}.zip"
    shutil.copy(best_path, save_path)

    best_model = DQN.load(str(save_path))

    # Full eval: 3 SUMO seeds for stability
    print("\n[3] Full eval (3 SUMO seeds)...")
    eval_rows = []
    for eseed in [42, 43, 44]:
        r = eval_full(best_model, eseed)
        eval_rows.append(r)
        ph_str = "  ".join(f"Ph{p}:{v}%" for p, v in r["phase_pct"].items())
        print(f"    seed {eseed}: mean_wait={r['mean_wait_s']}s  trips={r['trips']}  "
              f"[{ph_str}]{'  LOCK' if r['phase_locked'] else ''}")
        for d in DIRECTIONS:
            print(f"      {d:6s}: mean={r[f'{d}_mean']:5.2f}s  "
                  f"max={r[f'{d}_max']:6.2f}s  p95={r[f'{d}_p95']:5.2f}s")

    return {
        "seed": seed, "best_step": best["step"],
        "lock_rate": f"{lock_rate}/{len(ckpt_rows)}",
        "eval_rows": eval_rows,
        "last20_std": round(ep_cb.last20_std(), 1),
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    results = []
    for seed in [0, 1, 2]:
        r = run_seed(seed)
        results.append(r)

    # Aggregate across train seeds and eval seeds
    print(f"\n{'='*80}")
    print("FAIRNESS REWARD SUMMARY  —  per-direction stats (mean across all eval runs)")
    print(f"{'='*80}")

    # Collect all eval rows
    all_eval = [er for r in results for er in r["eval_rows"]]

    print(f"\n{'Metric':<8} {'EAST':>9} {'SOUTH':>9} {'WEST':>9} {'NORTH':>9}  | "
          f"{'mean_wait':>10} {'trips':>7}")
    print("-" * 72)
    for r in results:
        for er in r["eval_rows"]:
            ph_str = "/".join(f"Ph{p}:{v}%" for p, v in er["phase_pct"].items())
            print(f"  s{r['seed']}/e{er['sumo_seed']}  "
                  f"EAST={er['EAST_mean']:4.2f}  SOUTH={er['SOUTH_mean']:4.2f}  "
                  f"WEST={er['WEST_mean']:4.2f}  NORTH={er['NORTH_mean']:4.2f}  "
                  f"mw={er['mean_wait_s']}s  trips={er['trips']}")

    print(f"\n--- Aggregate stats across all {len(all_eval)} eval runs ---")
    for metric in ["mean", "max", "p95"]:
        vals = {d: [er[f"{d}_{metric}"] for er in all_eval] for d in DIRECTIONS}
        row = "  ".join(f"{d}={np.mean(vals[d]):.2f}±{np.std(vals[d]):.2f}"
                        for d in DIRECTIONS)
        print(f"  {metric:5s}: {row}")

    print(f"\n--- Baseline comparison (domain_random_s1, sumo seed 42) ---")
    print(f"  Baseline EAST/SOUTH/WEST/NORTH mean: 3.04 / 2.60 / 0.98 / 2.30  "
          f"(WN/ES=0.58, NORTH max=170s)")
    print(f"  Baseline mean_wait: {BASELINE_MEAN_WAIT}s")
    agg_mw = np.mean([er["mean_wait_s"] for er in all_eval])
    agg_north_max = np.mean([er["NORTH_max"] for er in all_eval])
    print(f"  Fairness mean_wait: {agg_mw:.2f}s (delta: {agg_mw-BASELINE_MEAN_WAIT:+.2f}s)")
    print(f"  Fairness NORTH max: {agg_north_max:.1f}s (baseline avg: 131s)")

    print(f"\n--- Criterion check ---")
    print(f"  (a) NORTH max < 60s: "
          f"{'✓' if agg_north_max < 60 else '✗ FAIL'} ({agg_north_max:.1f}s)")
    any_lock = any(er["phase_locked"] for er in all_eval)
    print(f"  (b) No phase lock:   {'✓' if not any_lock else '✗ FAIL'}")
    print(f"  (c) mean_wait within ±0.5s of baseline: "
          f"{'✓' if abs(agg_mw - BASELINE_MEAN_WAIT) <= 0.5 else '✗ FAIL'} "
          f"(delta={agg_mw - BASELINE_MEAN_WAIT:+.2f}s)")

    # CSV
    csv_path = RESULTS_DIR / "fairness_eval.csv"
    with open(csv_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["train_seed", "best_ckpt", "lock_rate", "eval_seed",
                    "mean_wait_s", "max_wait_s", "trips", "phase_locked",
                    "EAST_mean", "EAST_max", "EAST_p95",
                    "SOUTH_mean", "SOUTH_max", "SOUTH_p95",
                    "WEST_mean", "WEST_max", "WEST_p95",
                    "NORTH_mean", "NORTH_max", "NORTH_p95"])
        for r in results:
            for er in r["eval_rows"]:
                w.writerow([r["seed"], r["best_step"], r["lock_rate"],
                            er["sumo_seed"], er["mean_wait_s"], er["max_wait_s"],
                            er["trips"], er["phase_locked"],
                            er["EAST_mean"], er["EAST_max"], er["EAST_p95"],
                            er["SOUTH_mean"], er["SOUTH_max"], er["SOUTH_p95"],
                            er["WEST_mean"], er["WEST_max"], er["WEST_p95"],
                            er["NORTH_mean"], er["NORTH_max"], er["NORTH_p95"]])
    print(f"\nCSV: {csv_path.name}")


if __name__ == "__main__":
    main()

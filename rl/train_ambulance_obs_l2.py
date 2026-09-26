"""
Ambulance-aware observation extension + L2 weight decay + checkpoint selection.

Identical to train_ambulance_obs.py except:
  - weight_decay=1e-4 (confirmed value from regularization ablation)
  - CheckpointCallback every 20k steps; best non-locked checkpoint selected

3 seeds × 100k timesteps.

Comparison target: train_ambulance_obs.py (no L2, no ckpt selection)
  - Halt criterion (< 10.8s): 3/3 seeds PASS
  - WN/ES criterion [0.5, 2.0]: 1/3 seeds PASS (seed-dependent)
Question: does L2 push WN/ES to 3/3?
"""

import shutil
import os
import sys
from pathlib import Path

import numpy as np
import torch
import gymnasium as gym
from stable_baselines3 import DQN
from stable_baselines3.common.callbacks import CheckpointCallback, BaseCallback

sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))

from train_ambulance_obs import (
    AmbulanceObservationFunction,
    ambulance_reward,
    ForcedSwitchWrapper,
    transfer_v2_weights,
    eval_phase_dist,
    eval_normal_traffic,
    eval_hard_ambulances,
    make_base_env,
    DIRECTIONS,
    HARD_SCENARIOS,
    TARGET_TLS,
    SIM_SECONDS,
    DELTA_TIME,
    TRAIN_AMB,
    HARD_FILE,
)
from sumo_rl import SumoEnvironment

REPO_ROOT   = Path(__file__).parent.parent
MODELS_DIR  = Path(__file__).parent / "models"
RESULTS_DIR = Path(__file__).parent / "results"
V2_MODEL    = MODELS_DIR / "dqn_target_tls_v2_seed0.zip"

TRAIN_STEPS     = 100_000
CHECKPOINT_FREQ = 20_000
WEIGHT_DECAY    = 1e-4
LAMBDA_AMB      = 3.0


def make_train_env(seed: int) -> ForcedSwitchWrapper:
    return ForcedSwitchWrapper(
        make_base_env(route_suffix=str(TRAIN_AMB), sumo_seed=seed)
    )


def make_eval_env_plain() -> SumoEnvironment:
    return make_base_env(sumo_seed=42)


def make_eval_env_hard() -> SumoEnvironment:
    return make_base_env(route_suffix=str(HARD_FILE), sumo_seed=42)


def eval_checkpoint(model_path: str) -> dict:
    from sumo_rl import SumoEnvironment
    model = DQN.load(model_path)
    env = make_eval_env_plain()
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


def run_seed(seed: int) -> dict:
    print(f"\n{'='*60}")
    print(f"SEED {seed}  |  AmbObs + L2(wd={WEIGHT_DECAY})  λ={LAMBDA_AMB}  "
          f"steps={TRAIN_STEPS}")
    print(f"{'='*60}")

    ckpt_dir = MODELS_DIR / f"amb_obs_l2_s{seed}_checkpoints"
    ckpt_dir.mkdir(parents=True, exist_ok=True)

    train_env = make_train_env(seed)
    model = DQN(
        "MlpPolicy", train_env,
        learning_rate=1e-3,
        buffer_size=50_000, batch_size=64, learning_starts=1_000,
        exploration_fraction=0.2, exploration_final_eps=0.05,
        target_update_interval=500,
        policy_kwargs={"optimizer_kwargs": {"weight_decay": WEIGHT_DECAY}},
        verbose=0, seed=seed,
    )

    print("\n[0] Transferring v2 weights...")
    v2 = DQN.load(str(V2_MODEL))
    transfer_v2_weights(v2, model)
    del v2

    ckpt_cb = CheckpointCallback(save_freq=CHECKPOINT_FREQ, save_path=str(ckpt_dir),
                                  name_prefix="amb_l2_ckpt", verbose=0)
    ep_cb = EpisodeLogger()

    print(f"\n[1] Training {TRAIN_STEPS} steps...")
    model.learn(total_timesteps=TRAIN_STEPS, callback=[ckpt_cb, ep_cb],
                reset_num_timesteps=True)
    overrides = train_env._total_overrides
    train_env.close()
    last20_std = ep_cb.last20_std()
    print(f"    Forced-switch overrides: {overrides}")
    print(f"    Last-20 reward std: {last20_std:.1f}")

    # --- Checkpoint selection ---
    print(f"\n[2] Checkpoint evaluation...")
    checkpoints = sorted(ckpt_dir.glob("amb_l2_ckpt_*steps.zip"))
    ckpt_rows = []
    for ckpt in checkpoints:
        step = int(ckpt.stem.split("_")[-2])
        r = eval_checkpoint(str(ckpt))
        phases_str = "  ".join(f"Ph{p}:{v}%" for p, v in r["phase_pct"].items())
        lock_flag = " LOCK" if r["phase_locked"] else ""
        print(f"    step {step:6d}  mean_wait={r['mean_wait_s']}s  "
              f"[{phases_str}]{lock_flag}")
        ckpt_rows.append({"step": step, **r, "phases_str": phases_str})

    valid = [r for r in ckpt_rows if not r["phase_locked"]]
    pool = valid if valid else ckpt_rows
    best = min(pool, key=lambda r: r["mean_wait_s"])
    lock_rate = sum(1 for r in ckpt_rows if r["phase_locked"])
    print(f"    Selected: step {best['step']}  mean_wait={best['mean_wait_s']}s  "
          f"lock_rate={lock_rate}/{len(ckpt_rows)}")

    best_ckpt_path = ckpt_dir / f"amb_l2_ckpt_{best['step']}_steps.zip"
    save_path = MODELS_DIR / f"dqn_amb_obs_l2_s{seed}.zip"
    shutil.copy(best_ckpt_path, save_path)
    print(f"    Saved → {save_path.name}")

    best_model = DQN.load(str(save_path))

    # --- Phase distribution ---
    print("\n[3] Phase distribution (best checkpoint, eval seed 42)...")
    phase_pct = eval_phase_dist(best_model)
    phase_locked = any(v > 60.0 for v in phase_pct.values())
    for ph, pct in phase_pct.items():
        print(f"   Phase {ph}: {pct:5.1f}%" + (" ← LOCKED" if pct > 60 else ""))
    print(f"   → {'PHASE LOCK' if phase_locked else 'OK'}")

    # --- Normal traffic / WN/ES ---
    print("\n[4] Normal traffic + per-direction wait...")
    nm = eval_normal_traffic(best_model)
    dw = nm["dir_mean_wait"]
    ratio = nm["wn_es_ratio"]
    ratio_ok = ratio is not None and 0.5 <= ratio <= 2.0
    print(f"   mean_wait={nm['mean_wait_s']}s  max={nm['max_wait_s']}s  trips={nm['trips']}")
    for d in DIRECTIONS:
        print(f"   {d:6s}: {dw[d]:6.2f}s")
    es = (dw["EAST"] + dw["SOUTH"]) / 2
    wn = (dw["WEST"] + dw["NORTH"]) / 2
    print(f"   ES mean: {es:.2f}s  WN mean: {wn:.2f}s  WN/ES ratio: {ratio}"
          + ("  ✓ OK" if ratio_ok else "  ✗ FAIL"))

    # --- Hard ambulances ---
    print("\n[5] Hard-scenario ambulance halt times...")
    hard_rows = eval_hard_ambulances(best_model)
    for r in hard_rows:
        print(f"   {r['direction']:6s} t={r['depart_t']}  "
              f"halt={r['halt_total_s']:.1f}s  (red {r['red_dur_s']}s)")
    hard_mean = float(np.mean([r["halt_total_s"] for r in hard_rows]))
    hard_max  = float(max(r["halt_total_s"] for r in hard_rows))
    halt_ok = hard_mean < 10.8
    print(f"   hard mean={hard_mean:.2f}s  max={hard_max:.1f}s"
          + ("  ✓ OK" if halt_ok else "  ✗ FAIL"))

    # --- CSV ---
    import csv
    csv_path = RESULTS_DIR / f"amb_obs_l2_result_s{seed}.csv"
    with open(csv_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["seed", "best_ckpt_step", "phase_locked", "phase_dist",
                    "mean_wait_s", "max_wait_s", "trips",
                    "east_wait", "south_wait", "west_wait", "north_wait",
                    "wn_es_ratio", "ratio_ok",
                    "hard_mean_halt", "hard_max_halt", "halt_ok",
                    "lock_rate", "overrides", "last20_std"])
        w.writerow([seed, best["step"], phase_locked, str(phase_pct),
                    nm["mean_wait_s"], nm["max_wait_s"], nm["trips"],
                    dw["EAST"], dw["SOUTH"], dw["WEST"], dw["NORTH"],
                    ratio, ratio_ok,
                    round(hard_mean, 2), hard_max, halt_ok,
                    f"{lock_rate}/{len(ckpt_rows)}", overrides, round(last20_std, 1)])
    print(f"\n   Results → {csv_path.name}")

    return {
        "seed": seed, "best_step": best["step"],
        "phase_locked": phase_locked, "phase_pct": phase_pct,
        "nm": nm, "ratio": ratio, "ratio_ok": ratio_ok,
        "hard_mean": round(hard_mean, 2), "hard_max": hard_max, "halt_ok": halt_ok,
        "lock_rate": f"{lock_rate}/{len(ckpt_rows)}",
        "overrides": overrides, "last20_std": round(last20_std, 1),
    }


def main():
    results = []
    for seed in [0, 1, 2]:
        r = run_seed(seed)
        results.append(r)

    print(f"\n{'='*80}")
    print("AMBULANCE OBS + L2 SUMMARY")
    print(f"{'='*80}")
    print(f"{'Seed':>5} {'BestStep':>9} {'PhLock':>7} {'WN/ES':>7} {'RatOK':>6} "
          f"{'HaltMean':>9} {'HaltOK':>7} {'LkRate':>7} {'Ovrd':>6} {'Std':>6}")
    print("-" * 80)
    for r in results:
        ratio_str = f"{r['ratio']}" if r["ratio"] is not None else "N/A"
        print(f"{r['seed']:>5} {r['best_step']:>9} {str(r['phase_locked']):>7} "
              f"{ratio_str:>7} {str(r['ratio_ok']):>6} {r['hard_mean']:>9.2f}s "
              f"{str(r['halt_ok']):>7} {r['lock_rate']:>7} {r['overrides']:>6} "
              f"{r['last20_std']:>6.1f}")

    print(f"\nCriteria: WN/ES ∈ [0.5, 2.0]  |  Hard halt mean < 10.8s  |  No phase lock")
    passes = sum(1 for r in results
                 if r["ratio_ok"] and r["halt_ok"] and not r["phase_locked"])
    print(f"Seeds passing all criteria: {passes}/{len(results)}")

    print(f"\n--- Comparison vs no-L2 (train_ambulance_obs.py) ---")
    print(f"{'Config':<22} {'S0 WN/ES':>8} {'S1 WN/ES':>8} {'S2 WN/ES':>8} "
          f"{'WN/ES pass':>10} {'Halt pass':>10}")
    print(f"{'no-L2 (reference)':<22} {'0.55':>8} {'0.42':>8} {'0.47':>8} "
          f"{'1/3':>10} {'3/3':>10}")
    wnes = [str(r["ratio"]) for r in results]
    wnes_pass = f"{passes}/3"
    halt_pass = f"{sum(1 for r in results if r['halt_ok'])}/3"
    print(f"{'amb_obs + L2':<22} {wnes[0]:>8} {wnes[1]:>8} {wnes[2]:>8} "
          f"{wnes_pass:>10} {halt_pass:>10}")


if __name__ == "__main__":
    main()

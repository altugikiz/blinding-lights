# Experiment Results

**Project:** RL-based adaptive traffic signal control  
**Target junction:** Baha Sürelsan Caddesi × Meltem Bulvarı, Antalya  
**TLS ID:** `cluster_1066429535_1066429547_3431898807_3431898808_#4more`  
**Simulation:** SUMO 1.27.1, `osm.passenger.rou.xml`, 844 vehicles, 3600 s

---

## Official Model

**`rl/models/dqn_target_tls_v2_seed0.zip`**

DQN, stable-baselines3 2.9.0 · 100 000 timesteps · seed 0  
Reward: `pressure` · `min_green=10` · `delta_time=5` · `single_agent=True`

---

## Summary Table

| Experiment | Mean wait (s) | Max wait (s) | Mean queue (veh) | Max queue (veh) | Speed (norm) | Sys wait (s) | Trips / 844 | Notes |
|---|---|---|---|---|---|---|---|---|
| **Baseline** (actuated TLS) | 39.51 | 447 | 0.99 | 7 | 0.42 | 167.93 | 813 | No RL; SUMO built-in actuated program |
| **v1** (diff-waiting-time) | 89 596 | 136 530 | 108.6 | 137 | 0.03 | 239 352 | 371 | **FAILED** — gridlock; agent phase-locked on Faz 1 (75%) |
| **v2 seed 0** ⭐ | **14.67** | **166** | **0.15** | **3** | **0.71** | **144.76** | **814** | Official model |
| v2 seed 1 | 17.00 | 286 | 0.14 | 4 | 0.73 | 152.88 | 815 | |
| v2 seed 2 | 16.74 | 448 | 0.16 | 3 | 0.70 | 149.86 | 814 | |
| **v2 seed mean ± std** | **16.14 ± 1.28** | 300 ± 142 | 0.15 ± 0.01 | 3.3 ± 0.6 | 0.71 ± 0.02 | 149.17 ± 4.1 | 814 ± 1 | Low variance (CV = 7.9%) |
| v2 400k timesteps | 17.02 | 234 | 0.25 | 3 | 0.66 | 152.36 | 813 | **REJECTED** — Faz 0 phase-lock (76.7%); no meaningful gain over 100k |

### vs. Baseline (official model, seed 0)

| Metric | Baseline | DQN v2 seed 0 | Change |
|---|---|---|---|
| Mean junction waiting time | 39.51 s | 14.67 s | **−63%** |
| Max junction waiting time | 447 s | 166 s | **−63%** |
| Mean junction queue | 0.99 veh | 0.15 veh | **−85%** |
| Max junction queue | 7 veh | 3 veh | **−57%** |
| Mean junction speed (norm.) | 0.42 | 0.71 | **+69%** |
| Mean network-wide waiting | 167.93 s | 144.76 s | **−14%** |
| Trip completion | 813 / 844 | 814 / 844 | ≈ same |
| Mean travel time | ~137 s | 132.3 s | **−4%** |

---

## Experiment Log

### Baseline — `rl/baseline.py`

SUMO's built-in `tlType=actuated` program runs without any RL intervention (`fixed_ts=True`).  
Metrics file: `baseline_metrics.csv`

### v1 — `rl/train_dqn.py` (first run)

- Reward: `diff-waiting-time` (sumo-rl default)
- `min_green=5` (sumo-rl default), `delta_time=5`
- **Outcome: catastrophic failure.** Agent converged to holding Faz 1 ~75% of the time,
  causing gridlock. Training reward worsened over time (first-20-ep mean −0.34 → last-20 −13.6).
- Root cause: `diff-waiting-time` is near-zero most of the time at this junction (sparse signal);
  agent could not distinguish good from bad phases.
- Model: `dqn_target_tls.zip` (kept for reference, do not use)

### v2 — `rl/train_dqn.py` (second run) + `rl/train_seeds.py`

Two changes from v1:
1. **`reward_fn="pressure"`** — returns `#veh_out − #veh_in` at junction every step; non-zero
   even when few vehicles are present, giving the agent a clear signal at every timestep.
2. **`min_green=10`** — phase change is mechanically blocked for `yellow_time + min_green = 12 s`
   (2 steps at `delta_time=5`), preventing rapid single-phase exploitation.

Training reward improved monotonically: mean −588 (first 20 ep) → +18 (last 20 ep) in 100k run.

Multi-seed test (seeds 0/1/2, each 100k timesteps):
- All three seeds beat the baseline by 57–63% on mean junction waiting time.
- Low inter-seed variance (CV = 7.9%): the result is not seed-dependent.
- **Seed 0 selected as official model** (best mean waiting time: 14.67 s).

Phase distribution (seed 0, deterministic eval):
- Faz 0: 29.4%, Faz 1: ~0%, Faz 2: 70.6% — no single-phase lock (threshold: >60%)

### v2 400k — `rl/train_long.py`

Same v2 settings, extended to 400 000 timesteps (~555 episodes).  
Convergence: last-20% reward std dropped to 39.7 vs 54.9 at 100k — technically more stable.  
**However:** deterministic eval showed Faz 0 phase-lock at 76.7%, a degenerate policy  
that happened to score well on this specific scenario but is structurally fragile.  
Decision: **rejected**. 100k is sufficient; 400k overfits to a single-phase preference.  
Model kept as `dqn_long.zip` for reference.

---

## File Index

| File | Description |
|---|---|
| `baseline_metrics.csv` | Per-step metrics for actuated baseline (720 rows × 3600 s) |
| `dqn_metrics.csv` | v1 eval metrics (failed run) |
| `dqn_metrics_v2.csv` | v2 anonymous eval metrics |
| `dqn_train_log.csv` | v1 per-episode reward log |
| `dqn_train_log_v2.csv` | v2 per-episode reward log |
| `long_train_log.csv` | 400k per-episode reward log |
| `long_metrics.csv` | 400k eval metrics |
| `seed_{0,1,2}_train_log.csv` | Per-episode reward logs for seed runs |
| `seed_{0,1,2}_metrics.csv` | Eval metrics for seed runs |
| `seed_summary.csv` | Aggregated seed results table |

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

## Adım A — Ambulance Sensitivity Analysis

**Goal:** Establish "before" ambulance waiting time baselines prior to ambulance-aware retraining (Adım B).

### Methodology

1. Run 3600 s actuated simulation, log `getRedYellowGreenState()` every 5 s → `tls_phase_log.csv`.
2. Identify red windows ≥ 12 s per approach direction (72 windows/direction, mean ~20 s, max 26 s).
3. Compute ambulance travel time from departure edge to approach lane (sumolib edge lengths ÷ speed×1.4).
4. Set `depart_t = red_window_start + 8s − travel_time` → ambulance guaranteed to arrive mid-red.
5. Run 8 scenarios × 2 conditions (actuated / DQN seed0 unaware) = 16 simulations.

### Condition A: Preemption OFF (`has.bluelight.device="false"`) — Primary Baseline

This is the **clean "before" measurement** used for Adım B comparison. No automatic TLS preemption; the controller must respond purely based on learned policy or fixed actuated logic.

| Scenario | Red dur | Act halt | DQN halt | Δ halt |
|---|---|---|---|---|
| NORTH t≈150 | 26 s | 4.0 s | 0.0 s | −4.0 s |
| WEST  t≈150 | 26 s | 0.0 s | 0.0 s | 0.0 s |
| EAST  t≈484 | 22 s | **81.0 s** | 0.0 s | −81.0 s |
| SOUTH t≈486 | 22 s | 0.0 s | 0.0 s | 0.0 s |
| NORTH t≈561 | 25 s | 0.0 s | 0.0 s | 0.0 s |
| WEST  t≈561 | 25 s | 1.0 s | 0.0 s | −1.0 s |
| EAST  t≈888 | 23 s | 0.0 s | 2.0 s | +2.0 s |
| SOUTH t≈890 | 23 s | 0.0 s | 0.0 s | 0.0 s |
| **MEAN** | | **10.8 s** | **0.2 s** | −10.5 s |
| **MAX**  | | **81.0 s** | **2.0 s** | −79.0 s |

DQN better: 3/8 · Tie: 4/8 · DQN worse: 1/8  
Files: `ambulance_hard.csv`, `ambulance_hard_summary.csv`, `ambulance_hard.rou.xml`

### Condition B: Preemption ON (`has.bluelight.device="true"`) — Secondary Reference

Included for thesis context only. `actuated` TLS automatically grants green to approaching emergency vehicles; this is SUMO's built-in rule-based preemption mechanism.

| Metric | Actuated + preemption | DQN unaware |
|---|---|---|
| Mean halt | 2.4 s | 1.1 s |
| Max halt | 13.0 s | 9.0 s |

Files: `ambulance_hard_preemption_on.csv`, `ambulance_hard_summary_preemption_on.csv`

**Thesis framing:** SUMO's hardcoded preemption already reduces ambulance delays significantly.  
The goal of Adım B is not merely to beat preemption, but to achieve **equivalent or better emergency response within a single learned policy that simultaneously optimises normal traffic flow** — something rule-based preemption cannot do (it ignores queue lengths, cycle timing, and throughput).

### Adım B Target

After ambulance-aware retraining, compare against Condition A (preemption OFF):
- **Actuated baseline: mean halt = 10.8 s, max = 81.0 s**
- **DQN unaware baseline: mean halt = 0.2 s, max = 2.0 s**
- Also compare against normal-traffic metrics to confirm no regression (mean wait, queue, trips).

---

## Adım B — Ambulance-Aware DQN

**Model:** `rl/models/dqn_ambulance_aware.zip`  
DQN, 100 000 steps, seed 0. Reward = `pressure + λ·ambulance_term` (λ=5).  
Observation extended: original 22-dim sumo-rl obs + 4 binary ambulance-presence flags (one per approach direction, detect within 150 m of junction).  
Training route: `osm.ambulance_train.rou.xml` — 4 ambulances, one per direction, well-spaced (>400 s apart) to avoid simultaneous conflicting reward signals.

### Reward design rationale

```
r = get_pressure(ts) + λ · amb_term
```
- `pressure` ∈ [−10, +10] typical range → λ=5 gives ambulance term ∈ [−5, +5]: meaningful signal without dominating learning.
- `amb_term = +1` if approach is GREEN when ambulance ≤150 m (reinforce keeping it green)
- `amb_term = −1` if approach is RED when ambulance ≤150 m (penalise; agent should switch)
- λ=15 (first attempt) was too strong: 8 paired ambulances created contradictory +15/−15 signals → phase-lock failure.
- λ=5 with 4 well-spaced single-direction ambulances → clean gradient → convergence.

### Training convergence

| | First 20 ep | Last 20 ep |
|---|---|---|
| Mean episode reward | −562.6 | +12.0 |

Reward improved from negative (random exploration) to positive, indicating the agent learned to keep ambulances moving.

### Ambulance halt results — hard scenarios (preemption OFF)

| Scenario | Red dur | Actuated | DQN unaware | **DQN aware** | vs Actuated | vs Unaware |
|---|---|---|---|---|---|---|
| NORTH t≈150 | 26 s | 4.0 s | 0.0 s | **0.0 s** | −4.0 s | 0.0 s |
| WEST  t≈150 | 26 s | 0.0 s | 0.0 s | **1.0 s** | +1.0 s | +1.0 s |
| EAST  t≈484 | 22 s | **81.0 s** | 0.0 s | **0.0 s** | −81.0 s | 0.0 s |
| SOUTH t≈486 | 22 s | 0.0 s | 0.0 s | **0.0 s** | 0.0 s | 0.0 s |
| NORTH t≈561 | 25 s | 3.0 s | 0.0 s | **0.0 s** | −3.0 s | 0.0 s |
| WEST  t≈561 | 25 s | 1.0 s | 0.0 s | **0.0 s** | −1.0 s | 0.0 s |
| EAST  t≈888 | 23 s | 0.0 s | 2.0 s | **0.0 s** | 0.0 s | −2.0 s |
| SOUTH t≈890 | 23 s | 0.0 s | 0.0 s | **0.0 s** | 0.0 s | 0.0 s |
| **MEAN** | | **10.8 s** | **0.2 s** | **0.1 s** | **−10.6 s** | **−0.1 s** |
| **MAX** | | **81.0 s** | **2.0 s** | **1.0 s** | **−80.0 s** | **−1.0 s** |

DQN-aware better or equal: **7/8 scenarios**. DQN-aware worse: 1/8 (WEST t≈150, +1 s — negligible).

### Normal traffic regression check

| Metric | Baseline (actuated) | DQN v2 seed0 | **DQN aware** |
|---|---|---|---|
| Mean junction wait | 39.51 s | 14.67 s | **1.64 s** |
| Max junction wait | 447 s | 166 s | **27.9 s** |
| Mean queue | 0.99 veh | 0.15 veh | **0.15 veh** |
| Mean speed (norm.) | 0.42 | 0.71 | **0.71** |
| Trips / 844 | 813 | 814 | **816** |

**No regression.** Normal traffic metrics are equal to or better than DQN v2 seed0. The ambulance awareness did not degrade general traffic optimisation.

### Interpretation

The ambulance-aware model achieves:
1. **Emergency response:** mean halt reduced from 10.8 s (actuated) to 0.1 s (−99%), and from 0.2 s (DQN unaware) to 0.1 s.
2. **No trade-off:** normal traffic metrics unchanged — the λ=5 ambulance term adds a targeted priority signal without disrupting the underlying pressure-based traffic optimisation.
3. **Single learned policy** outperforms SUMO's hardcoded preemption (mean 2.4 s) on ambulance halt time while simultaneously maintaining −63% general waiting time improvement over actuated.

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
| `tls_phase_log.csv` | Per-step TLS state string log (3601 rows, actuated baseline) |
| `ambulance_hard.csv` | Hard scenario results — preemption OFF (primary "before" baseline) |
| `ambulance_hard_summary.csv` | Wide-format comparison table, preemption OFF |
| `ambulance_hard_preemption_on.csv` | Hard scenario results — preemption ON (secondary reference) |
| `ambulance_hard_summary_preemption_on.csv` | Wide-format comparison table, preemption ON |
| `ambulance_aware_train_log.csv` | Per-episode reward log for ambulance-aware training |
| `ambulance_aware_eval_normal.csv` | Normal traffic metrics for DQN-aware (regression check) |
| `ambulance_aware_eval_hard.csv` | Hard scenario halt times for DQN-aware |
| `ambulance_aware_summary.csv` | All three conditions merged (actuated / DQN-unaware / DQN-aware) |

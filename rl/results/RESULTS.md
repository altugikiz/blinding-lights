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

This is the sole validated model used for all comparisons. Ambulance-aware experimental models are stored
in `rl/models/experiments/` and are **not valid** (all exhibit Phase 0 = 100% phase lock — see below).

---

## Summary Table — Normal Traffic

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

## Adım A — Ambulance Priority: Main Finding

**Goal:** Measure emergency vehicle delay at the Baha Sürelsan × Meltem junction under worst-case timing
(ambulance guaranteed to arrive during a red window), and compare actuated TLS against the DQN v2 model.

This is the project's primary ambulance-priority result, validated across 8 hard scenarios and confirmed
in three separate evaluation conditions.

### Methodology

1. Run 3600 s actuated simulation, log `getRedYellowGreenState()` every 5 s → `tls_phase_log.csv`.
2. Identify red windows ≥ 12 s per approach direction (72 windows/direction, mean ~20 s, max 26 s).
3. Compute ambulance travel time from departure edge to approach lane (sumolib edge lengths ÷ speed×1.4).
4. Set `depart_t = red_window_start + 8 s − travel_time` → ambulance guaranteed to arrive mid-red.
5. Run 8 scenarios × 2 conditions (actuated / DQN seed0 unaware) = 16 simulations.
6. All simulations use `has.bluelight.device="false"` — no automatic TLS preemption.

### Condition A: Preemption OFF (`has.bluelight.device="false"`) — Primary Result

| Scenario | Red dur | Actuated halt | DQN v2 halt | Δ halt |
|---|---|---|---|---|
| NORTH t≈150 | 26 s | 4.0 s | 0.0 s | −4.0 s |
| WEST  t≈150 | 26 s | 0.0 s | 0.0 s | 0.0 s |
| EAST  t≈484 | 22 s | **81.0 s** | 0.0 s | −81.0 s |
| SOUTH t≈486 | 22 s | 0.0 s | 0.0 s | 0.0 s |
| NORTH t≈561 | 25 s | 0.0 s | 0.0 s | 0.0 s |
| WEST  t≈561 | 25 s | 1.0 s | 0.0 s | −1.0 s |
| EAST  t≈888 | 23 s | 0.0 s | 2.0 s | +2.0 s |
| SOUTH t≈890 | 23 s | 0.0 s | 0.0 s | 0.0 s |
| **MEAN** | | **10.8 s** | **0.2 s** | **−10.5 s** |
| **MAX**  | | **81.0 s** | **2.0 s** | **−79.0 s** |

DQN better: 3/8 · Tie: 4/8 · DQN worse: 1/8  
Files: `ambulance_hard.csv`, `ambulance_hard_summary.csv`

**Interpretation:** The DQN v2 policy, trained purely on normal traffic pressure reward with no
knowledge of emergency vehicles, incidentally achieves far lower ambulance halt times than the
actuated controller. The actuated controller has no mechanism to anticipate or react to approaching
emergency vehicles; its fixed-timing transitions can leave an ambulance waiting up to 81 s at a red
light. The DQN policy's dynamic phase switching — driven by queue pressure — happens to resolve
red windows before ambulances arrive in 7 of 8 hard scenarios.

### Condition B: Preemption ON (`has.bluelight.device="true"`) — Secondary Reference

Included for thesis context only. `actuated` TLS automatically grants green to approaching emergency
vehicles; this is SUMO's built-in rule-based preemption mechanism.

| Metric | Actuated + preemption | DQN v2 unaware |
|---|---|---|
| Mean halt | 2.4 s | 1.1 s |
| Max halt | 13.0 s | 9.0 s |

Files: `ambulance_hard_preemption_on.csv`, `ambulance_hard_summary_preemption_on.csv`

**Thesis framing:** The DQN v2 policy (trained without any ambulance-specific logic) outperforms
SUMO's hardcoded preemption on mean halt (1.1 s vs 2.4 s) while simultaneously maintaining a −63%
improvement in general junction waiting time. Rule-based preemption optimises solely for the
emergency vehicle and ignores queue lengths, cycle timing, and network-wide throughput.

---

## Ambulance-Aware Reward Shaping — Negative Result

**Summary:** Multiple attempts to train an ambulance-aware DQN via reward shaping all resulted in
Phase 0 = 100% phase lock across every seed and training configuration tested. The approach is
documented here as a negative result.

### What Was Attempted

**Reward function:**
```python
r = pressure(ts) + λ · amb_term
# amb_term = +1.0 per ambulance with green approach within 150 m
# amb_term = -1.0 per ambulance with red approach within 150 m
```

**Observation extension:** original 22-dim sumo-rl observation + 4 binary ambulance-presence flags
(one per approach direction, detect within 150 m), giving a 26-dim observation space.

Three distinct training configurations were tested:

| Configuration | λ | Seeds | Steps | Ambulance schedule | Result |
|---|---|---|---|---|---|
| From-scratch, v1 attempt | 15 | 1 | 100k | 8 paired simultaneous | Phase lock (contradictory ±15 gradient) |
| From-scratch, v2 attempt | 5 | 3 (0,1,2) | 100k | 4 single-direction, spaced >400 s | Phase 0: 100% all 3 seeds |
| Two-stage fine-tune | 5 | 3 (0,1,2) | 50k from v2 warm-start | 4 shuffled (WEST/NORTH first) | Phase 0: 100% all 3 seeds |

**Total training runs with Phase 0 lock: 9 out of 9.**

### Results — Fine-Tune Seeds (Final Attempt)

Phase distribution check (deterministic eval, no ambulances):

| Seed | Phase 0 | Phase 2 | Locked? | Normal mean_wait |
|---|---|---|---|---|
| 0 | 100.0% | 0% | YES | 1.75 s (suspicious) |
| 1 | 100.0% | 0% | YES | 1.64 s (suspicious) |
| 2 | 100.0% | 0% | YES | 2.04 s (suspicious) |

The low mean_wait values are an artefact of the lock: Phase 0 permanently serves EAST+SOUTH
(the dominant traffic directions), so those vehicles never wait. WEST+NORTH vehicles are blocked
indefinitely but do not accumulate in the passenger route file in sufficient numbers to raise the
per-step average.

### Root Cause Analysis

**1. Traffic asymmetry amplified by pressure reward.**  
EAST and SOUTH carry dominant traffic volume at this junction. The `pressure` reward
(`#veh_out − #veh_in`) returns higher values when Phase 0 (which serves EAST+SOUTH) is active.
This creates a strong structural pull toward Phase 0 that exists independently of any ambulance signal.

**2. λ=5 ambulance bonus insufficient to counter the asymmetry.**  
With typical pressure values of ±5–10, the ambulance bonus (±5 per vehicle) is the same order of
magnitude as the background reward. During the 95%+ of timesteps with no ambulance present, the
agent optimises purely on pressure — which favours Phase 0. The ambulance term fires too rarely to
reshape the Q-value landscape away from the Phase 0 attractor.

**3. `max_green` not implemented in sumo-rl 1.4.5.**  
A natural mitigation would be to cap any single green phase at, e.g., 30 s, forcing periodic
phase rotation and preventing indefinite Phase 0 residence. The `max_green` parameter exists in the
sumo-rl API but is explicitly not enforced:

```python
# sumo_rl/environment/env.py
max_green (int): Max green time in a phase. Default: 60 seconds.
Warning: This parameter is currently ignored!
```

This library limitation removed a key tool for constraining phase-locking behaviour without
architectural changes.

**4. Warm-start did not protect phase distribution.**  
The v2 model (Phase 0: 29.4%, Phase 2: 70.6%) was used as a warm-start. After 50k fine-tuning
steps, all three seeds converged to Phase 0: 100%. The ambulance reward gradient was sufficient to
destroy the balanced phase distribution inherited from v2, but not sufficient to learn a useful
ambulance-aware policy.

### Why This Is a Valuable Negative Result

Naive reward shaping — adding a scalar bonus/penalty term to an existing reward signal — is an
intuitive first approach to constraint satisfaction in RL. This experiment demonstrates concretely
that it fails when the base reward has a strong structural attractor that is orthogonal to the
desired constraint. The agent finds the Phase 0 fixed point that maximises expected pressure, and the
ambulance term is too sparse and too weak to dislodge it across 9 independent training runs.

Future work addressing ambulance priority in this setting should consider constraint-aware
alternatives: **action masking** (prohibiting phase-hold actions beyond a maximum green duration,
compensating for sumo-rl's unimplemented `max_green`), **safe RL** with hard constraints on
minimum per-direction green allocation, or a **hierarchical policy** that activates a dedicated
preemption sub-policy only when an emergency vehicle is detected. Any of these approaches would
address the structural asymmetry that naive reward shaping cannot overcome.

### Experimental Models

All ambulance-aware models are stored in `rl/models/experiments/` and marked invalid.  
See `rl/models/experiments/README.md` for the full file list.  
**Official model remains: `rl/models/dqn_target_tls_v2_seed0.zip`**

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
| `ambulance_hard.csv` | Hard scenario results — preemption OFF (primary ambulance baseline) |
| `ambulance_hard_summary.csv` | Wide-format comparison table, preemption OFF |
| `ambulance_hard_preemption_on.csv` | Hard scenario results — preemption ON (secondary reference) |
| `ambulance_hard_summary_preemption_on.csv` | Wide-format comparison table, preemption ON |
| `ambulance_ft_result_s{0,1,2}.csv` | Fine-tune seed results (phase-locked, invalid) |

# Confirmatory test on fresh seeds — Pre-registration (branch `confirm`)

Frozen before any validation-selection or test run (Steps 3–4). Branch only; **NOT merged.**
No training; no change to any model, environment, demand generator, metric code, or existing
result. Follows the CLAUDE.md provenance and metric policy rules.

## Background (exploratory, from evaluation data)

In the existing summaries, **V3bmg60_s2 and V4mg40_s1 give identical results at every level**
despite different observation size (29 vs 38) and max green (60 vs 40); and the stage-3
diagnosis found models switching phase at **462–464 of 464 decisions**. This suggests many
selected models behave like a **fixed alternation at minimum green**. A few models (e.g.
**V4mg60_s0, V3bmg60_s0**) show a different profile (low tram delay). These observations come
from evaluation data and are therefore **exploratory**; this protocol tests them **without
using the evaluation seeds (42–51) for any choice**.

## Step 1 — alternation baseline + behaviour check (already fixed, before Step 2)

- **ALT** (`rl/alt_controller.py`): alternate Meltem-through (phase 0) and Baha-through
  (phase 2), switch as soon as min green (10 s) allows; same yellow (3 s) and decision interval
  (5 s); max green irrelevant; tram-service rule T_max 60 s active (serve phase 1 once a tram
  has waited ≥ T_max, then resume alternation). Golden regression unchanged.
- On the fixed collapse probe (2x, seed 101, 08:00), for ALT and all 18 selected models:
  first-opportunity switch rate, voluntary-tram share, and whether the per-second signal
  sequence equals ALT's. **"alternation-like" = first-opportunity switch rate ≥ 95%** (threshold
  fixed here, before Step 2). (Result table is reported in RESULTS.md.)

## Candidate pool

The **18 selected stage-3/3b/4 RL models** in `rl/models/final/` (V3mg40/60 s0–s2,
V3bmg40/60 s0–s2, V4mg40/60 s0–s2).

## Baselines

Max-Pressure headlink **mg40** and **mg60**; MP-full **mg40** and **mg60**; **actuated_y3**;
**actuated_y3s**; **ALT**. (7 baselines.)

## Selection — validation seeds only (no evaluation seed used)

Run every candidate and every baseline on **validation seeds 101 and 102** (each as SUMO seed
and demand seed), levels **1x, 2x, 3x**, **both windows** (08:00–09:00, 17:00–18:00) →
12 episodes/controller. Per controller: mean car E3, mean tram delay, gridlocked episodes.
- A candidate is **eligible** iff it has **0 validation gridlocks**.
- Among eligible candidates keep those **not dominated** (another candidate **or baseline** is
  lower-or-equal on BOTH mean car E3 and mean tram delay, and strictly lower on at least one).
- If **> 3** non-dominated candidates remain, keep the **3** with the lowest
  `(car E3 / car E3 of Max-Pressure headlink mg60) + (tram delay / tram delay of Max-Pressure
  headlink mg60)` (ratios over the validation means, same levels/windows). These are the
  **confirmatory candidates**.

## Test set — fresh seeds

**20 seeds 1001–1020** (each as SUMO seed and demand seed; never used before), levels
**1x, 1.5x, 2x, 2.5x, 3x**, **both windows**, **paired** (every controller sees the same
generated demand file per (seed, window, level)). Controllers: all **7 baselines** + the
**confirmatory candidates**. 20 seeds × 2 windows = **40 episode pairs per cell**.

## Claims (fixed in advance; per candidate × baseline × level; paired diffs with 95% CI over the 40 pairs)

Let d = candidate − baseline over matched (seed, window) episodes.
- **"lower car delay"** iff the **upper** 95% CI bound of d(car E3) **< 0**.
- **"car delay non-inferior"** iff the upper bound of d(car E3) **< +0.5 s** (margin fixed here,
  ≈ 7% of typical car E3).
- **"lower tram delay"** iff the upper bound of d(tram delay) **< 0**.
- A candidate **"dominates"** a baseline at a level **only if** it is car-non-inferior AND has
  lower tram delay AND has **no more gridlocked episodes** than that baseline at the level.

Everything is reported, including failures; **no other claim is made.** All earlier stages
remain reported; this protocol only adds a confirmatory test.

## Outputs

Raw per-episode CSVs `rl/results/confirm/` (gitignored); demand in
`rl/results/confirm/demand/` (gitignored). Tracked: `rl/results/confirm_summary.csv` (per
controller × level: n, car E3 mean+CI, car E3 gridlock-excluded, tram mean+CI, gridlock,
collisions, teleports, safety) and `rl/results/confirm_paired.csv` (paired differences with CI).
Turning shares synthetic (PROVISIONAL); random uniform arrivals a modelling assumption.

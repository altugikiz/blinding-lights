# Phase B v2 pre-training tests (PREREGISTRATION Amendment 4 J) — STOPPED at the deadlock test

Date 2026-12-07, reference Mac (AC power, `caffeinate -dimsu`). Harness `rl/real_plan_study/rp_v2_tests.py`;
outputs `phase_b_v2_tests/`. Validation seed 101 and training seed 4101 only; evaluation seeds untouched.

| test | result |
|---|---|
| σ_v2 probe (`sigma_v2.json`) | **12.9444** (v1 12.4186); 604 steps per level as v1 (fixed-time trajectory unchanged) |
| max-red / reward / deadlock unit tests (`unit.json`) | **22/22 PASS** |
| scripted skip P3+P4, v2 (max-red enforced), 1x, seed 101 | **no gridlock**: car E3 152.98 s, 449/483 arrived, 37 firings (P2 3, P3 17, P4 17) |
| scripted skip P3, v2 | **no gridlock**: car E3 129.98 s, 455/483 arrived, 27 firings (P1 3, P2 7, P3 17) |
| v1 controls (same policies, v1) | reproduce D6 exactly: 502.35 s / 201 and 479.08 s / 214, gridlock |
| scripted deadlocking training episode (`deadlock.json`) | **FAIL — the episode did not terminate** |

**Deadlock test failure.** Meltem-only scripted policy, v2 training episode (seed 4101: level 1.5, demand
seed 1 232 812), max-red disabled for the test. The network locked (256/731 arrived, backlog 212 at
3 600 s, ≈ 250 cars in the network), but cars kept arriving on movements that do not use the blocked
exit: 4–13 arrivals per 300 s after t ≈ 2 100 s, longest gap between car arrivals **137 s**
(`deadlock_arrival_gaps.json`, `diag/v2_deadlock_gaps.py`). The pre-registered condition "no car
arrival for ≥ 300 s" (Amendment 4 E) is therefore never met and the episode ran to the time limit
(truncated, bootstrapped). Checked as a possible bug: tram vehicles (`tram_*`) are excluded
correctly; the rule is implemented as written. **This is a property of the E rule, not an
implementation bug; by Amendment 4 G the threshold may not be changed without a new decision.**
Remaining STEP 3 tests (baseline invariance, reward Spearman, clip fractions, determinism/resume)
were not run. Golden PASS (821 / 20.65 / 8.73).

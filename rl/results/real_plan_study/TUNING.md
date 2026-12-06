# Baseline tuning (STEP 4, Phase A)

Date 2026-12-06, branch `real-plan-study`. Code at commit 234e254; selection script
`rl/real_plan_study/rp_tune_select.py`. Per-episode outputs: `tuning/selection/` (112 episodes),
`tuning/descriptive/` (168 episodes); aggregate `tuning/summary.csv`. **Validation seeds 101/102
only.** No evaluation seed was used.

**Grids** (PREREGISTRATION §6):
- Municipal replica: g_p ∈ {2, 3, 4, 5} s × d_det ∈ {20, 40, 60} m (12 configurations).
- MP+pTSP-adapted: mode ∈ {headlink, full} (2 configurations), D = 100 m.

**Setup:** main scenario, windows 0809/1700, every shared rule of the scheduler (8 s then 5 s
decisions, yellow 3 + all-red 3, PT on 100 m detection, shared 60 s force), overlay on.

**Selection rule** (§6): lowest validation mean car delay among configurations with 0 validation
gridlocks. Ties go to lower tram delay, then grid order. If no configuration has 0 gridlocks:
fewest gridlocks, then lowest car delay.

**Selection set** (Amendment 1 g): seeds 101/102 × windows 0809/1700 × densities 1.5x/2x =
8 episodes per configuration. Car delay = junction-zone car control delay E3; tram delay =
junction tram delay; means over the 8 episodes.

## Selection set (decides)

| configuration | car delay (s) | tram delay (s) | gridlocks /8 | arrived | 60 s force firings | collisions | signal violations | selected |
|---|---|---|---|---|---|---|---|---|
| replica:2:20 | 24.93 | 5.48 | 0 | 98.2% | 0 | 0 | 0 |  |
| replica:2:40 | 25.45 | 5.46 | 0 | 98.2% | 0 | 0 | 0 |  |
| replica:2:60 | 24.45 | 5.32 | 0 | 98.2% | 0 | 0 | 0 |  |
| replica:3:20 | 24.39 | 5.18 | 0 | 98.1% | 0 | 0 | 0 | **yes** |
| replica:3:40 | 25.81 | 5.64 | 0 | 98.3% | 0 | 0 | 0 |  |
| replica:3:60 | 24.79 | 4.87 | 0 | 98.2% | 0 | 0 | 0 |  |
| replica:4:20 | 24.80 | 4.73 | 0 | 98.2% | 0 | 0 | 0 |  |
| replica:4:40 | 27.42 | 5.61 | 0 | 98.3% | 0 | 0 | 0 |  |
| replica:4:60 | 25.02 | 5.39 | 0 | 98.3% | 0 | 0 | 0 |  |
| replica:5:20 | 25.76 | 3.75 | 0 | 98.2% | 0 | 0 | 0 |  |
| replica:5:40 | 28.02 | 5.18 | 0 | 98.0% | 0 | 0 | 0 |  |
| replica:5:60 | 25.95 | 4.69 | 0 | 98.3% | 0 | 0 | 0 |  |
| mp:headlink | 22.39 | 5.51 | 0 | 98.3% | 0 | 0 | 0 | **yes** |
| mp:full | 23.04 | 5.32 | 0 | 98.3% | 0 | 0 | 0 |  |

**Frozen** (`frozen_baselines.yaml`):
- Municipal replica **replica:3:20** (0-gridlock rule).
- MP+pTSP-adapted **mp:headlink** (0-gridlock rule).

## Descriptive densities (Amendment 1 g: never used for selection)

Same seeds and windows, 4 episodes per cell.

| configuration | 1x car / tram / grid /4 | 2.5x car / tram / grid /4 | 3x car / tram / grid /4 |
|---|---|---|---|
| replica:2:20 | 17.1 / 4.7 / 0 | 33.9 / 4.7 / 0 | 43.1 / 3.2 / 0 |
| replica:2:40 | 15.5 / 3.9 / 0 | 48.4 / 5.2 / 0 | 87.6 / 4.7 / 0 |
| replica:2:60 | 16.2 / 4.6 / 0 | 47.3 / 4.9 / 0 | 92.9 / 5.3 / 0 |
| replica:3:20 | 16.8 / 4.7 / 0 | 31.2 / 3.7 / 0 | 36.2 / 5.2 / 0 |
| replica:3:40 | 15.6 / 4.3 / 0 | 48.0 / 5.4 / 0 | 94.0 / 3.7 / 0 |
| replica:3:60 | 15.2 / 5.1 / 0 | 45.7 / 5.7 / 0 | 78.1 / 5.4 / 0 |
| replica:4:20 | 17.2 / 6.0 / 0 | 32.3 / 4.6 / 0 | 39.3 / 3.7 / 0 |
| replica:4:40 | 15.9 / 4.7 / 0 | 59.8 / 4.6 / 0 | 88.7 / 4.8 / 0 |
| replica:4:60 | 15.1 / 5.1 / 0 | 53.2 / 5.0 / 0 | 80.3 / 4.6 / 0 |
| replica:5:20 | 16.6 / 4.4 / 0 | 35.0 / 3.8 / 0 | 42.2 / 3.6 / 0 |
| replica:5:40 | 16.3 / 4.6 / 0 | 62.6 / 4.7 / 0 | 86.3 / 5.8 / 0 |
| replica:5:60 | 15.2 / 5.3 / 0 | 55.1 / 4.6 / 0 | 81.5 / 3.6 / 0 |
| mp:headlink | 14.7 / 5.8 / 0 | 34.8 / 5.5 / 0 | 72.7 / 5.7 / 0 |
| mp:full | 15.7 / 5.6 / 0 | 34.6 / 4.9 / 0 | 165.7 / 6.1 / 4 |

PROVISIONAL inputs (demand, network). Validation numbers are not test results and support no
hypothesis.

**Execution:** MAX_WORKERS=4 under `caffeinate -dimsu`. Run as two batches, the selection set and
the descriptive set, each expected under 10 minutes (226 s and 427 s), on battery power. The 10
minute power threshold was therefore not reached, and no AC check was required.

## Amendment 2a descriptive (approach-level-only MP; never used for selection)

PREREGISTRATION Amendment 2 a. Variant `mp:approach`: a phase's pressure is the number of
vehicles on its own car approach lanes within 200 m of the stop line, from lane positions only
(no movement, head link, route, upstream edges or outgoing counts; `rp_detectors.mp_scores`
mode "approach"). Same proactive tram rule, schedule, masks and 60 s force as `mp:headlink`.
Run 2026-12-06 on the Mac (simulation is byte-identical to Kaggle, platform check eb9096e):
validation seeds 101/102 × windows 0809/1700 × 1x/1.5x/2x/2.5x/3x, main scenario = 20 episodes
(`tuning/amendment2a/`, jobs `tuning/jobs_amendment2a.json`, MAX_WORKERS=4, 36 s). `mp:headlink`
values are the stored tuning episodes on the same seeds/windows (`selection/` for 1.5x/2x,
`descriptive/` for 1x/2.5x/3x). 4 episodes per cell.

| density | approach-only car / tram / gridlocks | headlink car / tram / gridlocks | paired car diff approach − headlink: mean [min, max] |
|---|---|---|---|
| 1x | 13.94 / 5.23 / 0 | 14.73 / 5.82 / 0 | −0.79 [−1.83, +0.28] |
| 1.5x | 19.45 / 5.23 / 0 | 19.57 / 5.94 / 0 | −0.12 [−1.77, +0.90] |
| 2x | 25.00 / 4.98 / 0 | 25.20 / 5.08 / 0 | −0.21 [−1.38, +1.35] |
| 2.5x | 34.13 / 5.67 / 0 | 34.79 / 5.45 / 0 | −0.66 [−1.26, +0.75] |
| 3x (near saturation) | 186.13 / 4.62 / **4** | 72.67 / 5.70 / 0 | +113.46 [+26.93, +294.75] |

approach-only: 0 force firings, 0 signal violations, 0 normal-lane collisions in all 20 episodes.

Reading (descriptive, n = 4 per cell, validation seeds): at 1x–2.5x the approach-level-only
variant is within about ±1–2 s of headlink per episode, so the head-vehicle movement and route
information add little there, as Amendment 2a expected. At 3x the approach-only variant
gridlocks in 4/4 episodes while headlink does not, so near saturation the movement/route
information matters. **The selection is unchanged** (`frozen_baselines.yaml`: mp:headlink).

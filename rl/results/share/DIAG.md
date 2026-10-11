# TSP diagnostics (exploratory, read-only)

Branch `tsp-diag` from `tsp` @ e806fcb. No new hypothesis tests, no protocol/result/model
change, no model selection. All re-runs reproduced the recorded `rl/results/tsp/per_episode.csv`
values exactly (determinism: D2 240/240 episodes, D3 13/13 gridlocked episodes).

## D1 — Information parity

RL observation tram features (`rl/tls_env.py` `tram_features_v2`, lines 348–409; appended to the
obs at `compute_v2_obs` line 454; plus the 29th feature set in `_zone_obs_v2` lines 769–770):

| obs idx | feature | lane(s) | detection range | measures | normalisation |
|---|---|---|---|---|---|
| 23 | `dist_t30` | `963340892#11_0` (T3:0) | whole approach lane (len 541 m), capped at 600 | nearest tram **distance to stop line** | `min(1, dist/600)` (1.0 = none) |
| 24 | `stopped_t30` | `963340892#11_0` | within 5 m of lane end | tram stopped at line (speed < 0.5) | {0,1} |
| 25 | `at_meltem_t30` | `963340892#11_0` | Meltem stop range | tram dwelling at Meltem stop (speed < 0.5) | {0,1} |
| 26 | `dist_t31` | `963340891#3_0` (T3:1) | whole approach lane (len 170 m), capped at 600 | nearest tram **distance to stop line** | `min(1, dist/600)` |
| 27 | `stopped_t31` | `963340891#3_0` | within 5 m of lane end | tram stopped at line | {0,1} |
| 28 | `tram_max_wait/T_max` | both tram lanes | within 12 m of line & speed < 0.1 | accumulated **stopped time at line** | `min(1, wait/60)` |

Code (quoted): `dist = t30_len - pos; if dist < min_dist: min_dist = dist` … `feats.extend([min(1.0, min_dist / TRAM_DIST_NORM), stopped_line, at_meltem])` (`tls_env.py:371-383`), with `TRAM_DIST_NORM = 600.0` (`tls_env.py:81`). The 60 s wait that the mask/forcing uses is `tram_max_stopline_wait` (`tls_env.py:242`): a tram counts only when `(lane_len - pos) <= 12.0 and speed < 0.1`, accumulating `delta_time` per decision.

MP+TSP (`rl/mp_tsp.py`) uses **only** `tram_max_stopline_wait(...) >= 60` (obs idx 28's source).

**Does the RL observation contain approach information that MP+TSP does not use? → YES.**
Evidence: the RL obs carries `dist_t30`/`dist_t31` — the nearest tram's distance to the stop
line over the **entire approach lane** (up to ~541 m / 170 m, normalised by 600 m), i.e. a tram
seen **approaching, long before it stops at the line**. MP+TSP's only tram input is the ≥ 60 s
accumulated **stopped-at-line** wait (tram within 12 m and nearly stationary); it sees nothing
of an approaching tram until that tram has already stopped at the line for 60 s. So RL has
upstream approach/distance information that MP+TSP does not use.

## D2 — Does RL serve trams before the 60 s force? (seeds 2001–2020, 1.5x & 2x; mechanism.csv)

| controller | density | phase-1 greens/ep | forced/ep | % phase-1 forced | wait@phase-1 start med/p90 (s) | detection→serve med/p90 (s) |
|---|---|---|---|---|---|---|
| V3bmg60_s0 (RL) | 1.5x | 10.5 | 0.00 | **0.0%** | **10 / 15** | **32 / 49** |
| V3bmg60_s0 (RL) | 2x | 10.5 | 0.00 | **0.0%** | **10 / 15** | **32 / 49** |
| MP+TSP headlink mg60 | 1.5x | 25.8 | 2.42 | 9.4% | 0 / 45 | 42 / 81 |
| MP+TSP headlink mg60 | 2x | 22.4 | 3.62 | 16.2% | 0 / 60 | 56 / 99 |
| plain MP headlink mg60 | 1.5x | 24.8 | 0.00 | 0.0% (no rule) | 0 / 49 | 44 / 105 |
| plain MP headlink mg60 | 2x | 21.3 | 0.00 | 0.0% (no rule) | 0 / 79 | 52 / 138 |

**Mechanism:** the RL controller serves the tram phase when a tram has waited at the stop line
only ~**10 s** (median; p90 15 s) and **never** via the 60 s force (0.0% of its phase-1 greens
are forced) — it serves trams **proactively**, taking a tram ~**32 s** after first detecting it
on the approach. MP+TSP, with the **identical** 60 s force, serves trams **later**
(detection→serve median 42–56 s): only 9–16% of its phase-1 greens are forced, the rest are
Max-Pressure's own pressure choice, so trams wait up to the 60 s threshold (wait@phase-1 p90
45–60 s). Plain MP (no rule) is similar but with a longer tail (det→serve p90 105–138 s). This
is the direct mechanism behind V3bmg60_s0's ~11–12 s tram delay vs MP+TSP's 16–48 s: **the
learned policy, not the shared tram rule.**

## D3 — MP+TSP gridlocks and non-monotonic values

**Gridlocked episodes (13 total; `gridlock_causes.csv`):** the first approach to spill back is
always a **Baha (minor-street) approach** — `baha_north` in 10/13, `baha_south` in 3/13; never
a Meltem approach. Onset 1177–3079 s.

**Did a forced tram phase precede any MP+TSP gridlock (phase-1 forced by wait ≥ 60 s within
120 s before spillback onset)?** For the 8 rule-controller (MP+TSP) gridlocks: **YES in 3/8**
(`mptspfull_mg40` 3x s2007/1700, `mptspfull_mg60` 2.5x s2014/1700, `mptsp_mg40` 3x s2003/0809 —
a forced tram phase started within 120 s before the Baha spillback), **NO in 5/8** (spillback
developed without a preceding forced tram phase). The 5 plain-MP/MP-full gridlocks are n/a (no
tram rule). So a forced tram phase **plausibly contributed in a minority (3/8)** of MP+TSP
gridlocks and was absent in the majority; gridlock is primarily Baha-approach spillback under
high demand, not a tram-forcing artifact.

**Non-monotonic MP+TSP full mg60 tram: 36.0 s at 2.5x vs 20.0 s at 3x.** This is a **single
gridlocked episode**: at 2.5x, seed 2014/1700 gridlocked with tram delay **714 s**; the other
39 episodes average **18.6 s**. Excluding gridlock, 2.5x = 18.6 s < 3x = 20.0 s — the trend is
monotonic; the 36.0 s cell mean is the one 714 s outlier averaged in (top-3 2.5x tram episodes:
714 [gridlock], 36, 31). 3x has 0 gridlock (all 40 episodes ≤ 41 s).

**Exploratory: MP+TSP headlink mg60 vs plain MP headlink mg60 car E3 at 3x, non-gridlocked only
(paired, both non-gridlocked, n=39):** mean diff **+0.39 s, 95% CI [+0.28, +0.49]** (MP+TSP
8.33 vs plain MP 7.94). I.e. adding the tram-priority layer costs ~0.4 s of car E3 at 3x on
non-gridlocked episodes. **Exploratory only** — not a pre-registered hypothesis.

## Files

`mechanism.csv` (240 rows, D2 per-episode), `gridlock_causes.csv` (13 rows, D3), this file.
Raw per-episode re-run outputs were not re-saved (identical to `rl/results/tsp/per_episode.csv`,
verified by the determinism checks).

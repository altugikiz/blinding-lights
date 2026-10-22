# Ambulance rule — paired effect distribution (read-only analysis)

Branch `ambulance-dist`. Source: `rl/results/ambulance_final/per_episode/*.csv` (stored;
no SUMO, no result change). `improvement = OFF − ON` ambulance zone time-loss, raw stored
values. **Stored precision = 0.1 s (1 decimal).** "Zero at stored
precision" = |improvement| < 0.05 s; since both OFF and ON time-loss are
on the 0.1 s grid, these zeros are also **bit-exact** (`n_bit_exact_zero` below).

**Integrity:** all cells have exactly 160 unique matched OFF/ON pairs (seed×window×approach), no missing/duplicate keys: **PASS**. Mean paired improvement agrees with `summary.csv` (OFF−ON) within 0.1 s in every cell: **PASS**.

## Per controller × density
| controller | density | mean | median | p25 | p75 | p90 | %zero | %>0 | %<0 | n<0 | min (worst) | mean>0 | median>0 | summary OFF−ON |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| V3bD_w30_mg60_s0 | 1x | 7.1956 | 0.0 | 0.0 | 16.175 | 20.82 | 56.2% | 43.1% | 0.6% | 1 | -0.1 | 16.687 | 16.8 | 7.196 |
| V3bD_w30_mg60_s0 | 2x | 7.8869 | 0.0 | 0.0 | 16.05 | 21.71 | 51.2% | 48.8% | 0.0% | 0 | — | 16.1782 | 16.2 | 7.886 |
| V3bD_w30_mg60_s0 | 3x | 8.0025 | 0.0 | 0.0 | 16.125 | 20.13 | 51.2% | 48.1% | 0.6% | 1 | -9.1 | 16.7468 | 16.5 | 8.002 |
| MPpTSP | 1x | 6.6669 | 0.0 | 0.0 | 13.9 | 20.72 | 64.4% | 35.6% | 0.0% | 0 | — | 18.714 | 16.7 | 6.667 |
| MPpTSP | 2x | 8.09 | 0.0 | 0.0 | 15.6 | 23.21 | 56.9% | 43.1% | 0.0% | 0 | — | 18.7594 | 17.1 | 8.089 |
| MPpTSP | 3x | 10.1275 | 3.85 | 0.0 | 18.7 | 25.57 | 46.2% | 52.5% | 1.2% | 2 | -50.3 | 19.9274 | 18.5 | 10.128 |

## Zero-improvement mechanism (only observed fields: ON time-loss, ON halt, ON arrival phase)
No per-episode request/grant/served time or queue length is logged, so mechanism beyond these
fields cannot be observed. Classes: **(a)** ON arrival on its own green with near-zero
time-loss (≤5 s); **(b)** ON time-loss > 5 s but improvement ≈ 0 (delayed, not helped);
**(c)** other/unclassifiable.
| controller | density | n_zero | (a) green+near-0 | (b) delayed not helped | (c) other |
|---|---|---|---|---|---|
| V3bD_w30_mg60_s0 | 1x | 90 | 6 | 23 | 61 |
| V3bD_w30_mg60_s0 | 2x | 82 | 8 | 30 | 44 |
| V3bD_w30_mg60_s0 | 3x | 82 | 5 | 46 | 31 |
| MPpTSP | 1x | 103 | 36 | 24 | 43 |
| MPpTSP | 2x | 91 | 29 | 34 | 28 |
| MPpTSP | 3x | 74 | 18 | 27 | 29 |

> **(b) interpretation is a HYPOTHESIS, not observed.** The data shows only that ON time-loss
> stays > 5 s and equals OFF (improvement ≈ 0). *Why* it was not helped (e.g. a queue ahead of
> the ambulance, or the request granted but the vehicle blocked downstream) is **not recorded**
> in the per-episode fields and is not asserted here.

## By ON arrival phase (observed association only; OFF arrival phase not recorded)
| controller | density | phase | n | mean imp | median imp | %>0 |
|---|---|---|---|---|---|---|
| V3bD_w30_mg60_s0 | 1x | red | 103 | 2.7563 | 0.0 | 17.5% |
| V3bD_w30_mg60_s0 | 1x | green | 57 | 15.2175 | 16.8 | 89.5% |
| V3bD_w30_mg60_s0 | 2x | red | 103 | 4.0291 | 0.0 | 28.2% |
| V3bD_w30_mg60_s0 | 2x | green | 57 | 14.8579 | 15.9 | 86.0% |
| V3bD_w30_mg60_s0 | 3x | red | 97 | 3.4371 | 0.0 | 20.6% |
| V3bD_w30_mg60_s0 | 3x | green | 63 | 15.0317 | 15.9 | 90.5% |
| MPpTSP | 1x | red | 100 | 6.074 | 0.0 | 35.0% |
| MPpTSP | 1x | green | 60 | 7.655 | 0.0 | 36.7% |
| MPpTSP | 2x | red | 100 | 7.174 | 0.0 | 39.0% |
| MPpTSP | 2x | green | 60 | 9.6167 | 4.85 | 50.0% |
| MPpTSP | 3x | red | 96 | 7.5448 | 0.0 | 41.7% |
| MPpTSP | 3x | green | 64 | 14.0016 | 16.7 | 68.8% |

Per-approach splits are in `EFFECT_DISTRIBUTION.csv` and `replay/ambulance_effect_distribution_report.json`.

**Pre-registered verdicts unchanged:** this is a descriptive re-analysis of the same stored
episodes; the A1 paired-CI acceptance (RESULTS.md "Ambulance rule — final configuration") is
not re-evaluated or altered.

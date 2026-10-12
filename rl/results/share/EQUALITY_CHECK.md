# PTSP 3x car-E3 equality check (branch ptsp @ bdbcfc7)

**Result: CASE 2 — legitimate rounding coincidence.** The RESULTS table showed 3x car E3 = 8.58
for V3bmg60_s0, MP+pTSP mg40 (D100) and MP+pTSP mg60 (D50). Those are the **gridlock-excluded**
means (marked ¹ in the table); at 4 decimals they are **distinct** and coincide only at 2 dp.
No reporting bug; no genuine per-episode equality.

## Evidence

**1a — 3x car E3, 4-decimal means (seeds 3001–3020, n=40):**

| controller | all-episode mean | gridlock-excluded mean | SD(all) | grid |
|---|---|---|---|---|
| V3bmg60_s0 | 8.5765 | **8.5765** (n40) | 2.5286 | 0 |
| MP+pTSP mg40 (D100) | 10.3875 | **8.5818** (n39) | 11.4246 | 1 |
| MP+pTSP mg60 (D50) | 9.0183 | **8.5790** (n39) | 2.8137 | 1 |
| MP+TSP mg60 | 8.2733 | 8.2733 (n40) | 0.4116 | 0 |
| plain MP mg60 | 8.3205 | 7.9141 (n39) | 2.5954 | 1 |

The three "8.58" values are **8.5765, 8.5818, 8.5790** — different at 4 dp, equal only when
rounded to 2 dp. Per-episode values differ everywhere (e.g. seed 3001/0809: 8.18 / 8.76 / 9.08).
All 5 controllers have **distinct** per-episode 3x car-E3 vectors (verified pairwise).

**1b — summary/report code is correct.** Each `ptsp_summary.csv` row was recomputed
independently by `groupby(controller,density)` on `per_episode.csv`: max |stored − recomputed|
over **all** cells (car_e3, car_e3_nogrid, tram) = **0.0005**, i.e. pure 3-decimal rounding in
the stored file. No wrong groupby key, no shared/overwritten column, no controller's rows copied
into another (all 10 controller-pair per-episode 3x vectors are distinct).

**1c — seed-block comparison (3x car E3):**

| block | V3bmg60_s0 mean/SD/min/med/max | plain MP mg60 mean/SD/min/med/max |
|---|---|---|
| 1001–1020 (confirm) | 7.90 / 0.29 / 7.17 / 7.88 / 8.64 | 42.56 / 152.5 / 7.40 / 7.97 / 699 (gridlock) |
| 2001–2020 (tsp) | 7.82 / 0.34 / 7.29 / 7.79 / 8.61 | 7.93 / 0.39 / 7.33 / 7.93 / 9.06 |
| 3001–3020 (ptsp) | 8.58 / 2.53 / 7.55 / 7.97 / 19.41 | 8.32 / 2.60 / 7.09 / 8.00 / 24.17 |

The ptsp-block V3bmg60_s0 **median (7.97)** matches the other blocks (7.88, 7.79); the higher
**mean (8.58)** is pulled up by one non-gridlock high-delay episode (max 19.41). The same seed
block shows an analogous tail for plain MP mg60 (max 24.17), so 8.58 is within normal seed
variation (a mean shifted by one tail episode), not anomalous.

**CASE-2 required output — 3x paired car-E3 differences (A−B), 95% CI:**

Gridlock-excluded (both episodes non-gridlocked), the three "8.58" controllers:
- V3bmg60_s0 − MP+pTSP mg40: **+0.016 [−0.837, +0.870]** (n=39)
- V3bmg60_s0 − MP+pTSP mg60: **+0.018 [−0.824, +0.860]** (n=39)
- MP+pTSP mg40 − MP+pTSP mg60: **+0.018 [−0.098, +0.134]** (n=38)

All three CIs span 0 (and the two pTSP agree to ±0.13) → the means are statistically
indistinguishable, consistent with the junction being **demand-bound at 3x**: on non-gridlocked
3x episodes car throughput is limited by demand, so different tram-priority policies yield
near-identical car E3. Other 3x pairs (all-episode and gridlock-excluded) are in
`ptsp_paired_diffs.csv` / recomputed here; e.g. gridlock-excluded V3bmg60_s0 − plain MP mg60
= +0.683 [−0.161, +1.526], MP+pTSP mg60 − plain MP mg60 = +0.665 [+0.556, +0.773].

## Conclusion

CASE 2. The equality is a 2-decimal rounding coincidence of three genuinely distinct,
statistically indistinguishable gridlock-excluded means (≈8.58) at the demand-bound 3x level.
**No pre-registered verdict changes** (H1, H1-reverse, H2 were computed from the full-precision
per-episode data, unaffected). Summary and paired-diff CSVs are correct and unchanged.

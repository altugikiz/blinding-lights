# v2net pre-stage-3 checks (branch v2-junction-only)

Read-only diagnosis; no training. `rl/analysis/v2net_checks.py`, commit `b43cfab`. Re-runs use seed 42 / 08:00 window on `sumo/v2/osm.net.xml.gz` unless noted.

## Task 1 — demand files

### 1a — totals and junction crossings

| level | full total | full cross | v2 total | v2 cross | dropped by cut (full−v2 total) |
|---|---|---|---|---|---|
| 1x | 844 | 446 | 483 | 446 | 361 |
| 1.5x | 1266 | 675 | 732 | 675 | 534 |
| 2x | 1688 | 892 | 966 | 892 | 722 |
| 2.5x | 2110 | 1121 | 1215 | 1121 | 895 |
| 3x | 2532 | 1338 | 1449 | 1338 | 1083 |

### 1b — hourly flow per approach and ratio to 1x (full files; v2 crossings equal full)

| level | baha_north | meltem_east | baha_south | meltem_west | ratio bn/me/bs/mw vs 1x |
|---|---|---|---|---|---|
| 1x | 68 | 156 | 77 | 145 | 1.000/1.000/1.000/1.000 (nominal 1.0) |
| 1.5x | 98 | 243 | 121 | 213 | 1.441/1.558/1.571/1.469 (nominal 1.5) |
| 2x | 136 | 312 | 154 | 290 | 2.000/2.000/2.000/2.000 (nominal 2.0) |
| 2.5x | 166 | 399 | 198 | 358 | 2.441/2.558/2.571/2.469 (nominal 2.5) |
| 3x | 204 | 468 | 231 | 435 | 3.000/3.000/3.000/3.000 (nominal 3.0) |

Per-movement ratios to 1x (full files): 
- 1x: baha.U=1.00 baha.l=1.00 baha.s=1.00 baha.l=1.00 baha.r=1.00 baha.s=1.00 melt.U=1.00 melt.l=1.00 melt.r=1.00 melt.s=1.00 melt.l=1.00 melt.r=1.00 melt.s=1.00
- 1.5x: baha.U=1.41 baha.l=1.50 baha.s=1.45 baha.l=1.54 baha.r=1.63 baha.s=1.54 melt.U=1.56 melt.l=1.45 melt.r=1.57 melt.s=1.57 melt.l=1.00 melt.r=1.38 melt.s=1.50
- 2x: baha.U=2.00 baha.l=2.00 baha.s=2.00 baha.l=2.00 baha.r=2.00 baha.s=2.00 melt.U=2.00 melt.l=2.00 melt.r=2.00 melt.s=2.00 melt.l=2.00 melt.r=2.00 melt.s=2.00
- 2.5x: baha.U=2.41 baha.l=2.50 baha.s=2.45 baha.l=2.54 baha.r=2.63 baha.s=2.54 melt.U=2.56 melt.l=2.45 melt.r=2.57 melt.s=2.57 melt.l=2.00 melt.r=2.38 melt.s=2.50
- 3x: baha.U=3.00 baha.l=3.00 baha.s=3.00 baha.l=3.00 baha.r=3.00 baha.s=3.00 melt.U=3.00 melt.l=3.00 melt.r=3.00 melt.s=3.00 melt.l=3.00 melt.r=3.00 melt.s=3.00

### 1c — departures per 5-min bin per approach (full files)

- **1x**:
    - baha_north: [3, 6, 6, 7, 5, 3, 5, 9, 3, 5, 11, 5]
    - meltem_east: [18, 14, 11, 13, 15, 16, 13, 11, 14, 9, 6, 16]
    - baha_south: [7, 6, 6, 5, 10, 10, 6, 8, 2, 4, 4, 9]
    - meltem_west: [15, 10, 13, 9, 12, 9, 10, 7, 15, 18, 15, 12]
- **1.5x**:
    - baha_north: [6, 9, 11, 5, 7, 9, 11, 10, 6, 9, 11, 4]
    - meltem_east: [25, 19, 18, 25, 20, 18, 12, 19, 25, 19, 18, 25]
    - baha_south: [9, 10, 9, 16, 11, 5, 6, 12, 8, 10, 9, 16]
    - meltem_west: [19, 19, 14, 16, 11, 21, 24, 21, 19, 19, 14, 16]
- **2x**:
    - baha_north: [6, 12, 12, 14, 10, 6, 10, 18, 6, 10, 22, 10]
    - meltem_east: [35, 29, 22, 26, 30, 32, 25, 23, 28, 18, 12, 32]
    - baha_south: [14, 12, 12, 10, 20, 20, 12, 16, 4, 8, 8, 18]
    - meltem_west: [30, 20, 26, 18, 24, 18, 20, 14, 30, 35, 31, 24]
- **2.5x**:
    - baha_north: [12, 15, 11, 14, 16, 15, 14, 15, 15, 13, 14, 12]
    - meltem_east: [38, 33, 36, 27, 32, 34, 36, 31, 26, 37, 31, 38]
    - baha_south: [16, 18, 21, 9, 16, 16, 23, 16, 8, 18, 16, 21]
    - meltem_west: [32, 27, 20, 39, 35, 30, 25, 22, 39, 36, 28, 25]
- **3x**:
    - baha_north: [9, 18, 18, 21, 15, 9, 15, 27, 9, 15, 33, 15]
    - meltem_east: [52, 44, 33, 39, 45, 48, 37, 35, 42, 27, 18, 48]
    - baha_south: [21, 18, 18, 15, 30, 30, 18, 24, 6, 12, 12, 27]
    - meltem_west: [45, 30, 39, 27, 36, 27, 30, 20, 46, 52, 46, 37]

### 1d — clone + jitter build (full files)

| level | base veh | clone-suffix counts | jitter (clone−base dep) min/median/max s |
|---|---|---|---|
| 1x | 844 | (none) | — |
| 1.5x | 844 | {'e1': 422} | (2399.5, 2399.5, 2399.5) |
| 2x | 844 | {'c1': 844} | (2.13, 2.13, 2.13) |
| 2.5x | 844 | {'e1': 844, 'e2': 422} | (1439.25, 1439.25, 2878.49) |
| 3x | 844 | {'c1': 844, 'c2': 844} | (1.42, 2.13, 2.84) |

v2 files are cut from the full files (`rl/make_v2net_routes.py`, free-flow depart shift via the original net); clone ids are preserved, departs shifted.

### 1e — duplicates / late departs / drops

| level | dup ids (full) | departs>3600 (full) | dup ids (v2) | departs>3600 (v2) |
|---|---|---|---|---|
| 1x | 0 | 0 | 0 | 7 |
| 1.5x | 0 | 0 | 0 | 5 |
| 2x | 0 | 0 | 0 | 14 |
| 2.5x | 0 | 0 | 0 | 11 |
| 3x | 0 | 0 | 0 | 21 |

### Nominal-level verdict

- 1x: per-approach ratio to 1x = 1.000/1.000/1.000/1.000 → MATCHES nominal 1.0
- 1.5x: per-approach ratio to 1x = 1.441/1.558/1.571/1.469 → DEVIATES
- 2x: per-approach ratio to 1x = 2.000/2.000/2.000/2.000 → MATCHES nominal 2.0
- 2.5x: per-approach ratio to 1x = 2.441/2.558/2.571/2.469 → DEVIATES
- 3x: per-approach ratio to 1x = 3.000/3.000/3.000/3.000 → MATCHES nominal 3.0

### Differences between 2x and 2.5x files (beyond vehicle count)

- clone-suffix scheme: 2x uses `['c1']` (one full clone set), 2.5x uses `['e1', 'e2']` (one full clone `_e1` + a HALF clone `_e2` of 422 vehicles); different suffix letters (`_c` vs `_e`).
- clone depart jitter (min/median/max s): 2x (2.13, 2.13, 2.13) vs 2.5x (1439.25, 1439.25, 2878.49).

## Task 2 — why car E3 is lower at 2.5x than 2x

### Overall car E3 and green-phase share (from the v2net evaluation CSVs, aggregate n=60 V2mg40 / 20 others, both windows)

| controller | density | car E3 | ph0 | ph1 | ph2 |
|---|---|---|---|---|---|
| V2mg40 | 1x | 5.59 | 0.574 | 0.041 | 0.385 |
| V2mg40 | 2x | 7.40 | 0.557 | 0.041 | 0.402 |
| V2mg40 | 2.5x | 7.00 | 0.529 | 0.041 | 0.430 |
| V2mg40 | 3x | 10.96 | 0.547 | 0.041 | 0.412 |
| maxpressure_mg40 | 1x | 5.02 | 0.615 | 0.161 | 0.224 |
| maxpressure_mg40 | 2x | 6.22 | 0.595 | 0.160 | 0.245 |
| maxpressure_mg40 | 2.5x | 6.44 | 0.588 | 0.099 | 0.313 |
| maxpressure_mg40 | 3x | 9.03 | 0.579 | 0.163 | 0.257 |
| maxpressure_mg60 | 1x | 4.90 | 0.639 | 0.139 | 0.222 |
| maxpressure_mg60 | 2x | 5.82 | 0.616 | 0.135 | 0.248 |
| maxpressure_mg60 | 2.5x | 6.37 | 0.596 | 0.090 | 0.314 |
| maxpressure_mg60 | 3x | 8.59 | 0.603 | 0.143 | 0.254 |
| actuated_y3 | 1x | 8.96 | 0.424 | 0.165 | 0.410 |
| actuated_y3 | 2x | 10.72 | 0.431 | 0.157 | 0.412 |
| actuated_y3 | 2.5x | 10.57 | 0.438 | 0.157 | 0.405 |
| actuated_y3 | 3x | 14.81 | 0.450 | 0.145 | 0.405 |
| actuated_y3s | 1x | 7.38 | 0.478 | 0.079 | 0.444 |
| actuated_y3s | 2x | 8.47 | 0.480 | 0.071 | 0.450 |
| actuated_y3s | 2.5x | 8.00 | 0.503 | 0.048 | 0.450 |
| actuated_y3s | 3x | 12.18 | 0.490 | 0.064 | 0.446 |

### Per-approach car E3 and zone-entry count (re-run, seed 42, 08:00 window)

| controller | density | E3 bn/me/bs/mw | zone-entry bn/me/bs/mw |
|---|---|---|---|
| V2mg40_s0 | 1x | 7.01/4.03/8.77/4.87 | 67/157/76/142 |
| V2mg40_s0 | 2x | 8.94/5.91/10.29/6.27 | 134/314/152/284 |
| V2mg40_s0 | 2.5x | 8.66/5.75/7.92/5.73 | 165/397/197/357 |
| V2mg40_s0 | 3x | 11.07/10.3/15.64/7.61 | 201/471/228/426 |
| maxpressure_mg40 | 1x | 8.01/3.31/8.5/3.68 | 67/157/76/142 |
| maxpressure_mg40 | 2x | 8.74/4.59/9.68/4.62 | 134/314/152/284 |
| maxpressure_mg40 | 2.5x | 8.68/4.68/10.6/4.32 | 165/397/197/357 |
| maxpressure_mg40 | 3x | 13.1/7.78/14.33/6.28 | 201/471/228/426 |
| maxpressure_mg60 | 1x | 7.22/2.9/8.85/2.79 | 67/157/76/142 |
| maxpressure_mg60 | 2x | 6.71/4.12/9.72/4.37 | 134/314/152/284 |
| maxpressure_mg60 | 2.5x | 9.39/4.78/11.64/4.56 | 165/397/197/357 |
| maxpressure_mg60 | 3x | 12.47/6.14/15.99/5.93 | 201/471/228/426 |
| actuated_y3 | 1x | 8.56/9.68/9.61/9.56 | 67/157/76/142 |
| actuated_y3 | 2x | 11.66/10.8/10.03/10.51 | 134/314/152/284 |
| actuated_y3 | 2.5x | 10.28/12.65/9.66/9.09 | 165/397/197/357 |
| actuated_y3 | 3x | 10.16/18.33/12.38/14.23 | 201/471/228/426 |
| actuated_y3s | 1x | 8.09/6.38/7.4/6.73 | 67/157/76/142 |
| actuated_y3s | 2x | 9.37/8.56/9.13/8.21 | 134/314/152/284 |
| actuated_y3s | 2.5x | 8.26/7.87/9.39/7.51 | 165/397/197/357 |
| actuated_y3s | 3x | 8.89/14.58/12.15/11.34 | 201/471/228/426 |

### 2x vs 2.5x detailed re-run (V2mg40_s0 and actuated_y3s, seed 42, 08:00): per-approach queue, stops/veh, no-stop share

| controller | density | qmax bn/me/bs/mw | qmean bn/me/bs/mw | stops/veh | no-stop share | n entered |
|---|---|---|---|---|---|---|
| V2mg40_s0 | 2x | 6.0/4.0/5.0/4.0 | 0.15/0.21/0.21/0.19 | 0.422 | 0.585 | 884 |
| V2mg40_s0 | 2.5x | 4.0/5.0/5.0/5.0 | 0.21/0.28/0.2/0.23 | 0.375 | 0.636 | 1116 |
| actuated_y3s | 2x | 6.0/6.0/4.0/6.0 | 0.18/0.39/0.17/0.3 | 0.481 | 0.523 | 884 |
| actuated_y3s | 2.5x | 4.0/6.0/4.0/6.0 | 0.19/0.44/0.25/0.35 | 0.476 | 0.53 | 1116 |

## Task 3 — teleports

15 v2net episodes each had exactly 1 teleport (from the per-episode `teleports` column). Re-run (read-only) with `traci.getCollisions()` to get the reason; corroborated by the SUMO warning `Teleporting vehicle ...; collision with ..., stage=move` (seen on a plain actuated run).

| controller | level | seed | window | t | lane | movement | accWait (s) | reason |
|---|---|---|---|---|---|---|---|---|
| V2mg40_s0 | 2.5x | 45 | 0809 | 2645 | `336112873#4_0` | baha_north/straight | 0.0 | collision (collision) with veh693_e1 |
| V2mg40_s2 | 1x | 43 | 0809 | 1459 | `91763930#2_0` | baha_south/right | 0.0 | collision (collision) with veh325 |
| V2mg40_s2 | 1x | 43 | 1700 | 1459 | `91763930#2_0` | baha_south/right | 0.0 | collision (collision) with veh325 |
| V2mg40_s2 | 1x | 45 | 0809 | 1459 | `91763930#2_0` | baha_south/right | 0.0 | collision (collision) with veh325 |
| V2mg40_s2 | 1x | 45 | 1700 | 1460 | `91763930#2_0` | baha_south/right | 0.0 | collision (collision) with veh325 |
| V2mg40_s2 | 1x | 48 | 0809 | 1459 | `91763930#2_0` | baha_south/right | 0.0 | collision (collision) with veh325 |
| V2mg40_s2 | 1x | 48 | 1700 | 1459 | `91763930#2_0` | baha_south/right | 0.0 | collision (collision) with veh325 |
| V2mg40_s2 | 2x | 48 | 0809 | 1460 | `91763930#2_0` | baha_south/right | 0.0 | collision (collision) with veh325 |
| actuated_y3 | 1x | 48 | 1700 | 1459 | `91763930#2_0` | baha_south/right | 0.0 | collision (collision) with veh325 |
| actuated_y3 | 2.5x | 46 | 0809 | 3006 | `336112873#4_0` | baha_north/U-turn | 0.0 | collision (collision) with veh71_e2 |
| actuated_y3s | 2.5x | 44 | 0809 | 1848 | `336112873#4_0` | baha_north/U-turn | 0.0 | collision (collision) with veh219_e1 |
| actuated_y3s | 2.5x | 48 | 0809 | 1248 | `336112873#4_0` | baha_north/U-turn | 0.0 | collision (collision) with veh719 |
| actuated_y3s | 2.5x | 51 | 1700 | 1248 | `336112873#4_0` | baha_north/U-turn | 0.0 | collision (collision) with veh719 |
| maxpressure_mg60 | 2.5x | 47 | 0809 | 965 | `336112873#4_0` | baha_north/U-turn | 0.0 | collision (collision) with veh552 |
| maxpressure_mg60 | 3x | 43 | 0809 | 1420 | `91763930#2_0` | baha_south/left | 0.0 | collision (collision) with veh327 |

**Count per controller:** V2mg40=8, actuated_y3=2, actuated_y3s=3, maxpressure_mg60=2

**Count per demand level:** 1x=7, 2.5x=6, 2x=1, 3x=1

**Count per movement:** baha_north/U-turn=5, baha_north/straight=1, baha_south/left=1, baha_south/right=8

## Findings

- **Demand files vs nominal.** 1x, 2x and 3x match their nominal level **exactly** — every
  approach and every movement is 1.000× / 2.000× / 3.000× the 1x file (base set plus 1 or 2
  full uniform clones). 1.5x and 2.5x are only **approximate** multiples: per-approach
  crossing ratios 1.44–1.57× and 2.44–2.57× (overall 675/446 = 2.513×... i.e. 1.513× for
  1.5x and 2.513× for 2.5x) and per-movement ratios 1.00–1.63× / 2.00–2.63×, because the
  half clone (`_e1` for 1.5x, `_e2` for 2.5x) is a fixed 422-vehicle subset that is not
  uniform across approaches/movements (e.g. meltem_west-left is 1.00× at 1.5x). No duplicate
  ids in any file; no full-file departs after 3600 s (the v2 cut files have 7–21 departs
  > 3600 s, pure free-flow-shift of late vehicles, dropped at sim end); the cut drops
  361–1083 vehicles/level (those never entering the reduced net) while keeping **every**
  junction crosser (v2 cross == full cross at every level).

- **What differs between the 2x and 2.5x files (beyond vehicle count).** (1) Clone scheme:
  2x = base + one FULL clone `_c1` (uniform → exact 2×); 2.5x = base + one full clone `_e1`
  + a HALF clone `_e2` (422 veh) → non-uniform ≈2.5×; different suffix letters (`_c` vs
  `_e`). (2) **Clone departure jitter:** 2x clones depart **+2.13 s** after their base (tight
  back-to-back pairs); 2.5x `_e` clones depart **+1439 to +2879 s** after their base (copies
  time-shifted ~24–48 min, spread across the hour) — a different construction. Consequence
  in the evaluation (re-run, seed 42, 08:00): 2.5x vehicles bunch LESS than 2x — V2mg40_s0
  stops/veh 0.375 (2.5x) vs 0.422 (2x), no-stop share 0.636 vs 0.585; actuated_y3s 0.476 vs
  0.481 and 0.530 vs 0.523 — so per-approach queues and car E3 are not higher at 2.5x than
  2x despite 25% more vehicles, which is why overall car E3 is ≤ at 2.5x than 2x for V2mg40
  (7.00 vs 7.40) and actuated_y3s (8.00 vs 8.47).

- **Where and why teleports occur.** All 15 teleports are **collisions** (SUMO reason
  `collision`, `stage=move`; accumulated waiting time 0 — not a jam/yield wait-threshold),
  each preceded by an "emergency stop at the end of lane because of a red traffic light" (a
  vehicle brakes hard at the stop line and the follower rear-ends it). They are
  **concentrated entirely on the two single-lane Baha approaches**: `91763930#2_0`
  (baha_south, 9 = right 8 + left 1) and `336112873#4_0` (baha_north, 6 = U-turn 5 +
  straight 1); **none on the multi-lane Meltem approaches**. Per level: 1x 7, 2.5x 6, 2x 1,
  3x 1 (7 of the 15 are the same base-vehicle collision — veh325 on baha_south — recurring
  across seeds/windows because the colliding base vehicles depart deterministically). 15
  collisions across 560 episodes (≤1 per episode).

### Provenance
- Task 1: route files `sumo/osm.passenger*.rou.xml`, `sumo/v2/v2.passenger.*.rou.xml`, commit `b43cfab`.
- Task 2: overall E3/phase from `rl/results/v2net/*_episode.csv`; per-approach/queue from re-run (seed 42, 08:00, reduced net), commit `b43cfab`.
- Task 3: re-run of the 15 teleport episodes on the reduced net, `traci.getCollisions()`, commit `b43cfab`.
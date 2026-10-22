# Scheduled-count audit (STEP 2, read-only) — branch replay-export

## Verdict
All eight studies used **Definition A** (per-seed demand-file vehicle count + 0.9 rule). Recomputing gridlock from the stored arrived/scheduled columns reproduces the stored gridlock column exactly (0 episodes change) in every study, and the stored scheduled column equals the regenerated demand-file count in all spot-checks. **No study used a non-canonical definition; no pre-registered verdict (C3 conditions, Study-D eligibility, any gridlock-dependent claim) changes.**


No new SUMO simulations. Gridlock recomputed from stored per-episode CSV columns; demand
vehicle counts regenerated via `make_v2_demand` (pure XML, no SUMO) for spot-checks.

## Definitions of "scheduled cars" in the codebase

**Definition A — canonical demand-file vehicle count + 0.9 rule.** The study run drivers
parse the episode's demand route file and count `<vehicle>` elements, then classify
`gridlock = int(n_arrived_cars < 0.9 * n_scheduled_cars)`. Code (identical pattern):
```
eval_confirm.py:81     return sum(1 for _ in ET.parse(route).getroot().findall("vehicle"))
eval_confirm.py:129    "gridlock": int(r["n_arrived_cars"] < 0.9 * n_sched)
eval_tsp.py:70,113     n_sched = sum(... findall("vehicle")); gridlock int(arrived<0.9*n_sched)
eval_ptsp.py:83,108    (same)
eval_allred.py:54,126  (same)  — all-red sensitivity
eval_allred_run.py:52,122      (same)  — Study B test driver
eval_allred_c_run.py:52,122    (same)  — Study C
eval_study_d_run.py:52,122     (same)  — Study D
eval_ambulance_final.py:119,129  n_sched from demand file (cars only, excl. ambulance);
                                 gridlock int(n_arr<0.9*n_sched)
```

**Definition B — `evaluation.run_episode`'s internal `n_scheduled_cars`.** A FIXED constant
per density, NOT the per-seed demand count, with a different gridlock rule:
```
evaluation.py:47   N_SCHEDULED = {"1x": 844, "2x": 1688, "3x": 2532}
evaluation.py:483  n_sched = N_SCHEDULED.get(density, 844)
evaluation.py:506  gridlock = (n_arrived_cars < 0.7*n_sched) or (n_in_net>300)  # 3x: <2300 or in_net>300
```
run_episode RETURNS this `n_scheduled_cars`/`gridlock`, **but every v2s study driver above
overwrites both** with Definition A before writing the per-episode CSV, so Definition B does
not enter any of the eight studies' reported gridlock. (It was the basis of the legacy
stage-1/2 gridlock, which is out of scope and already labelled legacy.) The replay recorder
originally mis-used Definition B's return value; STEP 1 fixes it to Definition A.

## Per-study: which definition, and data-backed recomputation

### confirm  (Definition A)
- episodes: **2100**; gridlock reclassified under the 0.9×demand-count rule vs the stored `gridlock` column: **0 changed**.
- demand-file spot-check (regenerated count == stored `n_scheduled_cars`): **all match** over 6 cells.

| controller × density | n | stored gridlock | recomputed gridlock | changed |
|---|---|---|---|---|
| V3bmg40_s0|1x | 4 | 0 | 0 | 0 |
| V3bmg40_s0|2x | 4 | 0 | 0 | 0 |
| V3bmg40_s0|3x | 4 | 0 | 0 | 0 |
| V3bmg40_s1|1x | 4 | 0 | 0 | 0 |
| V3bmg40_s1|2x | 4 | 0 | 0 | 0 |
| V3bmg40_s1|3x | 4 | 0 | 0 | 0 |
| V3bmg40_s2|1x | 4 | 0 | 0 | 0 |
| V3bmg40_s2|2x | 4 | 0 | 0 | 0 |
| V3bmg40_s2|3x | 4 | 0 | 0 | 0 |
| V3bmg60_s0|1.5x | 40 | 0 | 0 | 0 |
| V3bmg60_s0|1x | 44 | 0 | 0 | 0 |
| V3bmg60_s0|2.5x | 40 | 0 | 0 | 0 |
| V3bmg60_s0|2x | 44 | 0 | 0 | 0 |
| V3bmg60_s0|3x | 44 | 0 | 0 | 0 |
| V3bmg60_s1|1x | 4 | 0 | 0 | 0 |
| V3bmg60_s1|2x | 4 | 0 | 0 | 0 |
| V3bmg60_s1|3x | 4 | 0 | 0 | 0 |
| V3bmg60_s2|1x | 4 | 0 | 0 | 0 |
| V3bmg60_s2|2x | 4 | 0 | 0 | 0 |
| V3bmg60_s2|3x | 4 | 0 | 0 | 0 |
| V3mg40_s0|1x | 4 | 0 | 0 | 0 |
| V3mg40_s0|2x | 4 | 0 | 0 | 0 |
| V3mg40_s0|3x | 4 | 0 | 0 | 0 |
| V3mg40_s1|1x | 4 | 0 | 0 | 0 |
| V3mg40_s1|2x | 4 | 0 | 0 | 0 |
| V3mg40_s1|3x | 4 | 0 | 0 | 0 |
| V3mg40_s2|1x | 4 | 0 | 0 | 0 |
| V3mg40_s2|2x | 4 | 0 | 0 | 0 |
| V3mg40_s2|3x | 4 | 0 | 0 | 0 |
| V3mg60_s0|1x | 4 | 0 | 0 | 0 |
| V3mg60_s0|2x | 4 | 0 | 0 | 0 |
| V3mg60_s0|3x | 4 | 0 | 0 | 0 |
| V3mg60_s1|1x | 4 | 0 | 0 | 0 |
| V3mg60_s1|2x | 4 | 0 | 0 | 0 |
| V3mg60_s1|3x | 4 | 1 | 1 | 0 |
| V3mg60_s2|1x | 4 | 0 | 0 | 0 |
| V3mg60_s2|2x | 4 | 0 | 0 | 0 |
| V3mg60_s2|3x | 4 | 1 | 1 | 0 |
| V4mg40_s0|1x | 4 | 0 | 0 | 0 |
| V4mg40_s0|2x | 4 | 0 | 0 | 0 |
| V4mg40_s0|3x | 4 | 0 | 0 | 0 |
| V4mg40_s1|1x | 4 | 0 | 0 | 0 |
| V4mg40_s1|2x | 4 | 0 | 0 | 0 |
| V4mg40_s1|3x | 4 | 0 | 0 | 0 |
| V4mg40_s2|1x | 4 | 0 | 0 | 0 |
| V4mg40_s2|2x | 4 | 0 | 0 | 0 |
| V4mg40_s2|3x | 4 | 0 | 0 | 0 |
| V4mg60_s0|1.5x | 40 | 0 | 0 | 0 |
| V4mg60_s0|1x | 44 | 0 | 0 | 0 |
| V4mg60_s0|2.5x | 40 | 0 | 0 | 0 |
| V4mg60_s0|2x | 44 | 0 | 0 | 0 |
| V4mg60_s0|3x | 44 | 1 | 1 | 0 |
| V4mg60_s1|1x | 4 | 0 | 0 | 0 |
| V4mg60_s1|2x | 4 | 0 | 0 | 0 |
| V4mg60_s1|3x | 4 | 0 | 0 | 0 |
| V4mg60_s2|1x | 4 | 0 | 0 | 0 |
| V4mg60_s2|2x | 4 | 0 | 0 | 0 |
| V4mg60_s2|3x | 4 | 0 | 0 | 0 |
| actuated_y3s|1.5x | 40 | 0 | 0 | 0 |
| actuated_y3s|1x | 44 | 0 | 0 | 0 |
| actuated_y3s|2.5x | 40 | 0 | 0 | 0 |
| actuated_y3s|2x | 44 | 0 | 0 | 0 |
| actuated_y3s|3x | 44 | 0 | 0 | 0 |
| actuated_y3|1.5x | 40 | 0 | 0 | 0 |
| actuated_y3|1x | 44 | 0 | 0 | 0 |
| actuated_y3|2.5x | 40 | 0 | 0 | 0 |
| actuated_y3|2x | 44 | 0 | 0 | 0 |
| actuated_y3|3x | 44 | 0 | 0 | 0 |
| alt|1.5x | 40 | 0 | 0 | 0 |
| alt|1x | 44 | 0 | 0 | 0 |
| alt|2.5x | 40 | 1 | 1 | 0 |
| alt|2x | 44 | 0 | 0 | 0 |
| alt|3x | 44 | 0 | 0 | 0 |
| maxpressure_mg40|1.5x | 40 | 0 | 0 | 0 |
| maxpressure_mg40|1x | 44 | 0 | 0 | 0 |
| maxpressure_mg40|2.5x | 40 | 0 | 0 | 0 |
| maxpressure_mg40|2x | 44 | 0 | 0 | 0 |
| maxpressure_mg40|3x | 44 | 2 | 2 | 0 |
| maxpressure_mg60|1.5x | 40 | 0 | 0 | 0 |
| maxpressure_mg60|1x | 44 | 0 | 0 | 0 |
| maxpressure_mg60|2.5x | 40 | 0 | 0 | 0 |
| maxpressure_mg60|2x | 44 | 0 | 0 | 0 |
| maxpressure_mg60|3x | 44 | 2 | 2 | 0 |
| mpfull_mg40|1.5x | 40 | 0 | 0 | 0 |
| mpfull_mg40|1x | 44 | 0 | 0 | 0 |
| mpfull_mg40|2.5x | 40 | 0 | 0 | 0 |
| mpfull_mg40|2x | 44 | 0 | 0 | 0 |
| mpfull_mg40|3x | 44 | 2 | 2 | 0 |
| mpfull_mg60|1.5x | 40 | 0 | 0 | 0 |
| mpfull_mg60|1x | 44 | 0 | 0 | 0 |
| mpfull_mg60|2.5x | 40 | 0 | 0 | 0 |
| mpfull_mg60|2x | 44 | 0 | 0 | 0 |
| mpfull_mg60|3x | 44 | 2 | 2 | 0 |

### TSP  (Definition A)
- episodes: **2000**; gridlock reclassified under the 0.9×demand-count rule vs the stored `gridlock` column: **0 changed**.
- demand-file spot-check (regenerated count == stored `n_scheduled_cars`): **all match** over 6 cells.

| controller × density | n | stored gridlock | recomputed gridlock | changed |
|---|---|---|---|---|
| V3bmg60_s0|1.5x | 40 | 0 | 0 | 0 |
| V3bmg60_s0|1x | 40 | 0 | 0 | 0 |
| V3bmg60_s0|2.5x | 40 | 0 | 0 | 0 |
| V3bmg60_s0|2x | 40 | 0 | 0 | 0 |
| V3bmg60_s0|3x | 40 | 0 | 0 | 0 |
| V4mg60_s0|1.5x | 40 | 0 | 0 | 0 |
| V4mg60_s0|1x | 40 | 0 | 0 | 0 |
| V4mg60_s0|2.5x | 40 | 0 | 0 | 0 |
| V4mg60_s0|2x | 40 | 0 | 0 | 0 |
| V4mg60_s0|3x | 40 | 0 | 0 | 0 |
| maxpressure_mg40|1.5x | 40 | 0 | 0 | 0 |
| maxpressure_mg40|1x | 40 | 0 | 0 | 0 |
| maxpressure_mg40|2.5x | 40 | 1 | 1 | 0 |
| maxpressure_mg40|2x | 40 | 0 | 0 | 0 |
| maxpressure_mg40|3x | 40 | 0 | 0 | 0 |
| maxpressure_mg60|1.5x | 40 | 0 | 0 | 0 |
| maxpressure_mg60|1x | 40 | 0 | 0 | 0 |
| maxpressure_mg60|2.5x | 40 | 0 | 0 | 0 |
| maxpressure_mg60|2x | 40 | 0 | 0 | 0 |
| maxpressure_mg60|3x | 40 | 0 | 0 | 0 |
| mpfull_mg40|1.5x | 40 | 0 | 0 | 0 |
| mpfull_mg40|1x | 40 | 0 | 0 | 0 |
| mpfull_mg40|2.5x | 40 | 0 | 0 | 0 |
| mpfull_mg40|2x | 40 | 0 | 0 | 0 |
| mpfull_mg40|3x | 40 | 2 | 2 | 0 |
| mpfull_mg60|1.5x | 40 | 0 | 0 | 0 |
| mpfull_mg60|1x | 40 | 0 | 0 | 0 |
| mpfull_mg60|2.5x | 40 | 1 | 1 | 0 |
| mpfull_mg60|2x | 40 | 0 | 0 | 0 |
| mpfull_mg60|3x | 40 | 1 | 1 | 0 |
| mptsp_mg40|1.5x | 40 | 0 | 0 | 0 |
| mptsp_mg40|1x | 40 | 0 | 0 | 0 |
| mptsp_mg40|2.5x | 40 | 1 | 1 | 0 |
| mptsp_mg40|2x | 40 | 0 | 0 | 0 |
| mptsp_mg40|3x | 40 | 2 | 2 | 0 |
| mptsp_mg60|1.5x | 40 | 0 | 0 | 0 |
| mptsp_mg60|1x | 40 | 0 | 0 | 0 |
| mptsp_mg60|2.5x | 40 | 1 | 1 | 0 |
| mptsp_mg60|2x | 40 | 0 | 0 | 0 |
| mptsp_mg60|3x | 40 | 1 | 1 | 0 |
| mptspfull_mg40|1.5x | 40 | 0 | 0 | 0 |
| mptspfull_mg40|1x | 40 | 0 | 0 | 0 |
| mptspfull_mg40|2.5x | 40 | 0 | 0 | 0 |
| mptspfull_mg40|2x | 40 | 0 | 0 | 0 |
| mptspfull_mg40|3x | 40 | 2 | 2 | 0 |
| mptspfull_mg60|1.5x | 40 | 0 | 0 | 0 |
| mptspfull_mg60|1x | 40 | 0 | 0 | 0 |
| mptspfull_mg60|2.5x | 40 | 1 | 1 | 0 |
| mptspfull_mg60|2x | 40 | 0 | 0 | 0 |
| mptspfull_mg60|3x | 40 | 0 | 0 | 0 |

### PTSP  (Definition A)
- episodes: **1600**; gridlock reclassified under the 0.9×demand-count rule vs the stored `gridlock` column: **0 changed**.
- demand-file spot-check (regenerated count == stored `n_scheduled_cars`): **all match** over 6 cells.

| controller × density | n | stored gridlock | recomputed gridlock | changed |
|---|---|---|---|---|
| V3bmg60_s0|1.5x | 40 | 0 | 0 | 0 |
| V3bmg60_s0|1x | 40 | 0 | 0 | 0 |
| V3bmg60_s0|2.5x | 40 | 0 | 0 | 0 |
| V3bmg60_s0|2x | 40 | 0 | 0 | 0 |
| V3bmg60_s0|3x | 40 | 0 | 0 | 0 |
| V4mg60_s0|1.5x | 40 | 0 | 0 | 0 |
| V4mg60_s0|1x | 40 | 0 | 0 | 0 |
| V4mg60_s0|2.5x | 40 | 1 | 1 | 0 |
| V4mg60_s0|2x | 40 | 1 | 1 | 0 |
| V4mg60_s0|3x | 40 | 0 | 0 | 0 |
| maxpressure_mg40|1.5x | 40 | 0 | 0 | 0 |
| maxpressure_mg40|1x | 40 | 0 | 0 | 0 |
| maxpressure_mg40|2.5x | 40 | 0 | 0 | 0 |
| maxpressure_mg40|2x | 40 | 0 | 0 | 0 |
| maxpressure_mg40|3x | 40 | 0 | 0 | 0 |
| maxpressure_mg60|1.5x | 40 | 0 | 0 | 0 |
| maxpressure_mg60|1x | 40 | 0 | 0 | 0 |
| maxpressure_mg60|2.5x | 40 | 0 | 0 | 0 |
| maxpressure_mg60|2x | 40 | 0 | 0 | 0 |
| maxpressure_mg60|3x | 40 | 1 | 1 | 0 |
| mptsp_mg40|1.5x | 40 | 0 | 0 | 0 |
| mptsp_mg40|1x | 40 | 0 | 0 | 0 |
| mptsp_mg40|2.5x | 40 | 0 | 0 | 0 |
| mptsp_mg40|2x | 40 | 0 | 0 | 0 |
| mptsp_mg40|3x | 40 | 1 | 1 | 0 |
| mptsp_mg60|1.5x | 40 | 0 | 0 | 0 |
| mptsp_mg60|1x | 40 | 0 | 0 | 0 |
| mptsp_mg60|2.5x | 40 | 1 | 1 | 0 |
| mptsp_mg60|2x | 40 | 0 | 0 | 0 |
| mptsp_mg60|3x | 40 | 0 | 0 | 0 |
| ptsp_mg40_D100|1.5x | 40 | 0 | 0 | 0 |
| ptsp_mg40_D100|1x | 40 | 0 | 0 | 0 |
| ptsp_mg40_D100|2.5x | 40 | 0 | 0 | 0 |
| ptsp_mg40_D100|2x | 40 | 0 | 0 | 0 |
| ptsp_mg40_D100|3x | 40 | 1 | 1 | 0 |
| ptsp_mg60_D50|1.5x | 40 | 0 | 0 | 0 |
| ptsp_mg60_D50|1x | 40 | 0 | 0 | 0 |
| ptsp_mg60_D50|2.5x | 40 | 0 | 0 | 0 |
| ptsp_mg60_D50|2x | 40 | 0 | 0 | 0 |
| ptsp_mg60_D50|3x | 40 | 1 | 1 | 0 |

### all-red-sens  (Definition A)
- episodes: **640**; gridlock reclassified under the 0.9×demand-count rule vs the stored `gridlock` column: **0 changed**.
- demand-file spot-check (regenerated count == stored `n_scheduled_cars`): **all match** over 6 cells.

| controller × density | n | stored gridlock | recomputed gridlock | changed |
|---|---|---|---|---|
| V3bmg60_s0|1.5x | 40 | 0 | 0 | 0 |
| V3bmg60_s0|1x | 40 | 0 | 0 | 0 |
| V3bmg60_s0|2.5x | 40 | 0 | 0 | 0 |
| V3bmg60_s0|2x | 40 | 0 | 0 | 0 |
| maxpressure_mg60|1.5x | 40 | 0 | 0 | 0 |
| maxpressure_mg60|1x | 40 | 0 | 0 | 0 |
| maxpressure_mg60|2.5x | 40 | 0 | 0 | 0 |
| maxpressure_mg60|2x | 40 | 0 | 0 | 0 |
| mptsp_mg60|1.5x | 40 | 0 | 0 | 0 |
| mptsp_mg60|1x | 40 | 0 | 0 | 0 |
| mptsp_mg60|2.5x | 40 | 0 | 0 | 0 |
| mptsp_mg60|2x | 40 | 0 | 0 | 0 |
| ptsp_mg60_D50|1.5x | 40 | 0 | 0 | 0 |
| ptsp_mg60_D50|1x | 40 | 0 | 0 | 0 |
| ptsp_mg60_D50|2.5x | 40 | 0 | 0 | 0 |
| ptsp_mg60_D50|2x | 40 | 0 | 0 | 0 |

### B(allred_b)  (Definition A)
- episodes: **3400**; gridlock reclassified under the 0.9×demand-count rule vs the stored `gridlock` column: **0 changed**.
- demand-file spot-check (regenerated count == stored `n_scheduled_cars`): **all match** over 6 cells.

| controller × density | n | stored gridlock | recomputed gridlock | changed |
|---|---|---|---|---|
| V3bAR_mg40_s0|1.5x | 40 | 0 | 0 | 0 |
| V3bAR_mg40_s0|1x | 40 | 0 | 0 | 0 |
| V3bAR_mg40_s0|2.5x | 40 | 1 | 1 | 0 |
| V3bAR_mg40_s0|2x | 40 | 0 | 0 | 0 |
| V3bAR_mg40_s0|3x | 40 | 1 | 1 | 0 |
| V3bAR_mg40_s1|1.5x | 40 | 0 | 0 | 0 |
| V3bAR_mg40_s1|1x | 40 | 0 | 0 | 0 |
| V3bAR_mg40_s1|2.5x | 40 | 1 | 1 | 0 |
| V3bAR_mg40_s1|2x | 40 | 0 | 0 | 0 |
| V3bAR_mg40_s1|3x | 40 | 1 | 1 | 0 |
| V3bAR_mg40_s2|1.5x | 40 | 40 | 40 | 0 |
| V3bAR_mg40_s2|1x | 40 | 36 | 36 | 0 |
| V3bAR_mg40_s2|2.5x | 40 | 40 | 40 | 0 |
| V3bAR_mg40_s2|2x | 40 | 40 | 40 | 0 |
| V3bAR_mg40_s2|3x | 40 | 40 | 40 | 0 |
| V3bAR_mg40_s3|1.5x | 40 | 40 | 40 | 0 |
| V3bAR_mg40_s3|1x | 40 | 40 | 40 | 0 |
| V3bAR_mg40_s3|2.5x | 40 | 40 | 40 | 0 |
| V3bAR_mg40_s3|2x | 40 | 40 | 40 | 0 |
| V3bAR_mg40_s3|3x | 40 | 40 | 40 | 0 |
| V3bAR_mg40_s4|1.5x | 40 | 0 | 0 | 0 |
| V3bAR_mg40_s4|1x | 40 | 0 | 0 | 0 |
| V3bAR_mg40_s4|2.5x | 40 | 0 | 0 | 0 |
| V3bAR_mg40_s4|2x | 40 | 0 | 0 | 0 |
| V3bAR_mg40_s4|3x | 40 | 1 | 1 | 0 |
| V3bAR_mg60_s0|1.5x | 40 | 40 | 40 | 0 |
| V3bAR_mg60_s0|1x | 40 | 40 | 40 | 0 |
| V3bAR_mg60_s0|2.5x | 40 | 40 | 40 | 0 |
| V3bAR_mg60_s0|2x | 40 | 40 | 40 | 0 |
| V3bAR_mg60_s0|3x | 40 | 40 | 40 | 0 |
| V3bAR_mg60_s1|1.5x | 40 | 40 | 40 | 0 |
| V3bAR_mg60_s1|1x | 40 | 40 | 40 | 0 |
| V3bAR_mg60_s1|2.5x | 40 | 40 | 40 | 0 |
| V3bAR_mg60_s1|2x | 40 | 40 | 40 | 0 |
| V3bAR_mg60_s1|3x | 40 | 40 | 40 | 0 |
| V3bAR_mg60_s2|1.5x | 40 | 0 | 0 | 0 |
| V3bAR_mg60_s2|1x | 40 | 0 | 0 | 0 |
| V3bAR_mg60_s2|2.5x | 40 | 0 | 0 | 0 |
| V3bAR_mg60_s2|2x | 40 | 0 | 0 | 0 |
| V3bAR_mg60_s2|3x | 40 | 28 | 28 | 0 |
| V3bAR_mg60_s3|1.5x | 40 | 40 | 40 | 0 |
| V3bAR_mg60_s3|1x | 40 | 40 | 40 | 0 |
| V3bAR_mg60_s3|2.5x | 40 | 40 | 40 | 0 |
| V3bAR_mg60_s3|2x | 40 | 40 | 40 | 0 |
| V3bAR_mg60_s3|3x | 40 | 40 | 40 | 0 |
| V3bAR_mg60_s4|1.5x | 40 | 0 | 0 | 0 |
| V3bAR_mg60_s4|1x | 40 | 0 | 0 | 0 |
| V3bAR_mg60_s4|2.5x | 40 | 0 | 0 | 0 |
| V3bAR_mg60_s4|2x | 40 | 0 | 0 | 0 |
| V3bAR_mg60_s4|3x | 40 | 2 | 2 | 0 |
| V3bmg60_s0|1.5x | 40 | 0 | 0 | 0 |
| V3bmg60_s0|1x | 40 | 0 | 0 | 0 |
| V3bmg60_s0|2.5x | 40 | 0 | 0 | 0 |
| V3bmg60_s0|2x | 40 | 0 | 0 | 0 |
| V3bmg60_s0|3x | 40 | 0 | 0 | 0 |
| maxpressure_mg40|1.5x | 40 | 0 | 0 | 0 |
| maxpressure_mg40|1x | 40 | 0 | 0 | 0 |
| maxpressure_mg40|2.5x | 40 | 0 | 0 | 0 |
| maxpressure_mg40|2x | 40 | 0 | 0 | 0 |
| maxpressure_mg40|3x | 40 | 0 | 0 | 0 |
| maxpressure_mg60|1.5x | 40 | 0 | 0 | 0 |
| maxpressure_mg60|1x | 40 | 0 | 0 | 0 |
| maxpressure_mg60|2.5x | 40 | 0 | 0 | 0 |
| maxpressure_mg60|2x | 40 | 1 | 1 | 0 |
| maxpressure_mg60|3x | 40 | 2 | 2 | 0 |
| mptsp_mg40|1.5x | 40 | 0 | 0 | 0 |
| mptsp_mg40|1x | 40 | 0 | 0 | 0 |
| mptsp_mg40|2.5x | 40 | 0 | 0 | 0 |
| mptsp_mg40|2x | 40 | 1 | 1 | 0 |
| mptsp_mg40|3x | 40 | 1 | 1 | 0 |
| mptsp_mg60|1.5x | 40 | 0 | 0 | 0 |
| mptsp_mg60|1x | 40 | 0 | 0 | 0 |
| mptsp_mg60|2.5x | 40 | 0 | 0 | 0 |
| mptsp_mg60|2x | 40 | 1 | 1 | 0 |
| mptsp_mg60|3x | 40 | 3 | 3 | 0 |
| ptsp_mg40_D100|1.5x | 40 | 0 | 0 | 0 |
| ptsp_mg40_D100|1x | 40 | 0 | 0 | 0 |
| ptsp_mg40_D100|2.5x | 40 | 0 | 0 | 0 |
| ptsp_mg40_D100|2x | 40 | 0 | 0 | 0 |
| ptsp_mg40_D100|3x | 40 | 0 | 0 | 0 |
| ptsp_mg60_D50|1.5x | 40 | 0 | 0 | 0 |
| ptsp_mg60_D50|1x | 40 | 0 | 0 | 0 |
| ptsp_mg60_D50|2.5x | 40 | 0 | 0 | 0 |
| ptsp_mg60_D50|2x | 40 | 0 | 0 | 0 |
| ptsp_mg60_D50|3x | 40 | 1 | 1 | 0 |

### C(allred_c)  (Definition A)
- episodes: **3400**; gridlock reclassified under the 0.9×demand-count rule vs the stored `gridlock` column: **0 changed**.
- demand-file spot-check (regenerated count == stored `n_scheduled_cars`): **all match** over 6 cells.

| controller × density | n | stored gridlock | recomputed gridlock | changed |
|---|---|---|---|---|
| V3bARC_mg40_s0|1.5x | 40 | 0 | 0 | 0 |
| V3bARC_mg40_s0|1x | 40 | 0 | 0 | 0 |
| V3bARC_mg40_s0|2.5x | 40 | 0 | 0 | 0 |
| V3bARC_mg40_s0|2x | 40 | 0 | 0 | 0 |
| V3bARC_mg40_s0|3x | 40 | 0 | 0 | 0 |
| V3bARC_mg40_s1|1.5x | 40 | 0 | 0 | 0 |
| V3bARC_mg40_s1|1x | 40 | 0 | 0 | 0 |
| V3bARC_mg40_s1|2.5x | 40 | 0 | 0 | 0 |
| V3bARC_mg40_s1|2x | 40 | 0 | 0 | 0 |
| V3bARC_mg40_s1|3x | 40 | 0 | 0 | 0 |
| V3bARC_mg40_s2|1.5x | 40 | 0 | 0 | 0 |
| V3bARC_mg40_s2|1x | 40 | 0 | 0 | 0 |
| V3bARC_mg40_s2|2.5x | 40 | 0 | 0 | 0 |
| V3bARC_mg40_s2|2x | 40 | 0 | 0 | 0 |
| V3bARC_mg40_s2|3x | 40 | 0 | 0 | 0 |
| V3bARC_mg40_s3|1.5x | 40 | 0 | 0 | 0 |
| V3bARC_mg40_s3|1x | 40 | 0 | 0 | 0 |
| V3bARC_mg40_s3|2.5x | 40 | 0 | 0 | 0 |
| V3bARC_mg40_s3|2x | 40 | 0 | 0 | 0 |
| V3bARC_mg40_s3|3x | 40 | 0 | 0 | 0 |
| V3bARC_mg40_s4|1.5x | 40 | 0 | 0 | 0 |
| V3bARC_mg40_s4|1x | 40 | 0 | 0 | 0 |
| V3bARC_mg40_s4|2.5x | 40 | 0 | 0 | 0 |
| V3bARC_mg40_s4|2x | 40 | 0 | 0 | 0 |
| V3bARC_mg40_s4|3x | 40 | 0 | 0 | 0 |
| V3bARC_mg60_s0|1.5x | 40 | 0 | 0 | 0 |
| V3bARC_mg60_s0|1x | 40 | 0 | 0 | 0 |
| V3bARC_mg60_s0|2.5x | 40 | 0 | 0 | 0 |
| V3bARC_mg60_s0|2x | 40 | 0 | 0 | 0 |
| V3bARC_mg60_s0|3x | 40 | 0 | 0 | 0 |
| V3bARC_mg60_s1|1.5x | 40 | 0 | 0 | 0 |
| V3bARC_mg60_s1|1x | 40 | 0 | 0 | 0 |
| V3bARC_mg60_s1|2.5x | 40 | 0 | 0 | 0 |
| V3bARC_mg60_s1|2x | 40 | 0 | 0 | 0 |
| V3bARC_mg60_s1|3x | 40 | 0 | 0 | 0 |
| V3bARC_mg60_s2|1.5x | 40 | 0 | 0 | 0 |
| V3bARC_mg60_s2|1x | 40 | 0 | 0 | 0 |
| V3bARC_mg60_s2|2.5x | 40 | 0 | 0 | 0 |
| V3bARC_mg60_s2|2x | 40 | 0 | 0 | 0 |
| V3bARC_mg60_s2|3x | 40 | 0 | 0 | 0 |
| V3bARC_mg60_s3|1.5x | 40 | 0 | 0 | 0 |
| V3bARC_mg60_s3|1x | 40 | 0 | 0 | 0 |
| V3bARC_mg60_s3|2.5x | 40 | 0 | 0 | 0 |
| V3bARC_mg60_s3|2x | 40 | 0 | 0 | 0 |
| V3bARC_mg60_s3|3x | 40 | 0 | 0 | 0 |
| V3bARC_mg60_s4|1.5x | 40 | 0 | 0 | 0 |
| V3bARC_mg60_s4|1x | 40 | 0 | 0 | 0 |
| V3bARC_mg60_s4|2.5x | 40 | 0 | 0 | 0 |
| V3bARC_mg60_s4|2x | 40 | 0 | 0 | 0 |
| V3bARC_mg60_s4|3x | 40 | 0 | 0 | 0 |
| V3bmg60_s0|1.5x | 40 | 0 | 0 | 0 |
| V3bmg60_s0|1x | 40 | 0 | 0 | 0 |
| V3bmg60_s0|2.5x | 40 | 0 | 0 | 0 |
| V3bmg60_s0|2x | 40 | 0 | 0 | 0 |
| V3bmg60_s0|3x | 40 | 0 | 0 | 0 |
| maxpressure_mg40|1.5x | 40 | 0 | 0 | 0 |
| maxpressure_mg40|1x | 40 | 0 | 0 | 0 |
| maxpressure_mg40|2.5x | 40 | 0 | 0 | 0 |
| maxpressure_mg40|2x | 40 | 0 | 0 | 0 |
| maxpressure_mg40|3x | 40 | 0 | 0 | 0 |
| maxpressure_mg60|1.5x | 40 | 0 | 0 | 0 |
| maxpressure_mg60|1x | 40 | 0 | 0 | 0 |
| maxpressure_mg60|2.5x | 40 | 0 | 0 | 0 |
| maxpressure_mg60|2x | 40 | 0 | 0 | 0 |
| maxpressure_mg60|3x | 40 | 2 | 2 | 0 |
| mptsp_mg40|1.5x | 40 | 0 | 0 | 0 |
| mptsp_mg40|1x | 40 | 0 | 0 | 0 |
| mptsp_mg40|2.5x | 40 | 0 | 0 | 0 |
| mptsp_mg40|2x | 40 | 0 | 0 | 0 |
| mptsp_mg40|3x | 40 | 0 | 0 | 0 |
| mptsp_mg60|1.5x | 40 | 0 | 0 | 0 |
| mptsp_mg60|1x | 40 | 0 | 0 | 0 |
| mptsp_mg60|2.5x | 40 | 0 | 0 | 0 |
| mptsp_mg60|2x | 40 | 0 | 0 | 0 |
| mptsp_mg60|3x | 40 | 0 | 0 | 0 |
| ptsp_mg40_D50|1.5x | 40 | 0 | 0 | 0 |
| ptsp_mg40_D50|1x | 40 | 0 | 0 | 0 |
| ptsp_mg40_D50|2.5x | 40 | 1 | 1 | 0 |
| ptsp_mg40_D50|2x | 40 | 0 | 0 | 0 |
| ptsp_mg40_D50|3x | 40 | 0 | 0 | 0 |
| ptsp_mg60_D100|1.5x | 40 | 0 | 0 | 0 |
| ptsp_mg60_D100|1x | 40 | 0 | 0 | 0 |
| ptsp_mg60_D100|2.5x | 40 | 0 | 0 | 0 |
| ptsp_mg60_D100|2x | 40 | 0 | 0 | 0 |
| ptsp_mg60_D100|3x | 40 | 0 | 0 | 0 |

### D(study_d)  (Definition A)
- episodes: **7600**; gridlock reclassified under the 0.9×demand-count rule vs the stored `gridlock` column: **0 changed**.
- demand-file spot-check (regenerated count == stored `n_scheduled_cars`): **all match** over 6 cells.

| controller × density | n | stored gridlock | recomputed gridlock | changed |
|---|---|---|---|---|
| V3bARC_mg60_s3|1.5x | 40 | 0 | 0 | 0 |
| V3bARC_mg60_s3|1x | 40 | 0 | 0 | 0 |
| V3bARC_mg60_s3|2.5x | 40 | 0 | 0 | 0 |
| V3bARC_mg60_s3|2x | 40 | 0 | 0 | 0 |
| V3bARC_mg60_s3|3x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg40_s0|1.5x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg40_s0|1x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg40_s0|2.5x | 40 | 1 | 1 | 0 |
| V3bD_w100_mg40_s0|2x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg40_s0|3x | 40 | 2 | 2 | 0 |
| V3bD_w100_mg40_s1|1.5x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg40_s1|1x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg40_s1|2.5x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg40_s1|2x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg40_s1|3x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg40_s2|1.5x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg40_s2|1x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg40_s2|2.5x | 40 | 1 | 1 | 0 |
| V3bD_w100_mg40_s2|2x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg40_s2|3x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg40_s3|1.5x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg40_s3|1x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg40_s3|2.5x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg40_s3|2x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg40_s3|3x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg40_s4|1.5x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg40_s4|1x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg40_s4|2.5x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg40_s4|2x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg40_s4|3x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg60_s0|1.5x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg60_s0|1x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg60_s0|2.5x | 40 | 1 | 1 | 0 |
| V3bD_w100_mg60_s0|2x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg60_s0|3x | 40 | 1 | 1 | 0 |
| V3bD_w100_mg60_s1|1.5x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg60_s1|1x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg60_s1|2.5x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg60_s1|2x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg60_s1|3x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg60_s2|1.5x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg60_s2|1x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg60_s2|2.5x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg60_s2|2x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg60_s2|3x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg60_s3|1.5x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg60_s3|1x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg60_s3|2.5x | 40 | 2 | 2 | 0 |
| V3bD_w100_mg60_s3|2x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg60_s3|3x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg60_s4|1.5x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg60_s4|1x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg60_s4|2.5x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg60_s4|2x | 40 | 0 | 0 | 0 |
| V3bD_w100_mg60_s4|3x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg40_s0|1.5x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg40_s0|1x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg40_s0|2.5x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg40_s0|2x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg40_s0|3x | 40 | 1 | 1 | 0 |
| V3bD_w10_mg40_s1|1.5x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg40_s1|1x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg40_s1|2.5x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg40_s1|2x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg40_s1|3x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg40_s2|1.5x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg40_s2|1x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg40_s2|2.5x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg40_s2|2x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg40_s2|3x | 40 | 1 | 1 | 0 |
| V3bD_w10_mg40_s3|1.5x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg40_s3|1x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg40_s3|2.5x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg40_s3|2x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg40_s3|3x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg40_s4|1.5x | 40 | 40 | 40 | 0 |
| V3bD_w10_mg40_s4|1x | 40 | 40 | 40 | 0 |
| V3bD_w10_mg40_s4|2.5x | 40 | 40 | 40 | 0 |
| V3bD_w10_mg40_s4|2x | 40 | 40 | 40 | 0 |
| V3bD_w10_mg40_s4|3x | 40 | 40 | 40 | 0 |
| V3bD_w10_mg60_s0|1.5x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg60_s0|1x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg60_s0|2.5x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg60_s0|2x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg60_s0|3x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg60_s1|1.5x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg60_s1|1x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg60_s1|2.5x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg60_s1|2x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg60_s1|3x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg60_s2|1.5x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg60_s2|1x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg60_s2|2.5x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg60_s2|2x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg60_s2|3x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg60_s3|1.5x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg60_s3|1x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg60_s3|2.5x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg60_s3|2x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg60_s3|3x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg60_s4|1.5x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg60_s4|1x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg60_s4|2.5x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg60_s4|2x | 40 | 0 | 0 | 0 |
| V3bD_w10_mg60_s4|3x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg40_s0|1.5x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg40_s0|1x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg40_s0|2.5x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg40_s0|2x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg40_s0|3x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg40_s1|1.5x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg40_s1|1x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg40_s1|2.5x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg40_s1|2x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg40_s1|3x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg40_s2|1.5x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg40_s2|1x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg40_s2|2.5x | 40 | 1 | 1 | 0 |
| V3bD_w30_mg40_s2|2x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg40_s2|3x | 40 | 1 | 1 | 0 |
| V3bD_w30_mg40_s3|1.5x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg40_s3|1x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg40_s3|2.5x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg40_s3|2x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg40_s3|3x | 40 | 1 | 1 | 0 |
| V3bD_w30_mg40_s4|1.5x | 40 | 1 | 1 | 0 |
| V3bD_w30_mg40_s4|1x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg40_s4|2.5x | 40 | 35 | 35 | 0 |
| V3bD_w30_mg40_s4|2x | 40 | 10 | 10 | 0 |
| V3bD_w30_mg40_s4|3x | 40 | 39 | 39 | 0 |
| V3bD_w30_mg60_s0|1.5x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg60_s0|1x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg60_s0|2.5x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg60_s0|2x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg60_s0|3x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg60_s1|1.5x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg60_s1|1x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg60_s1|2.5x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg60_s1|2x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg60_s1|3x | 40 | 2 | 2 | 0 |
| V3bD_w30_mg60_s2|1.5x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg60_s2|1x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg60_s2|2.5x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg60_s2|2x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg60_s2|3x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg60_s3|1.5x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg60_s3|1x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg60_s3|2.5x | 40 | 1 | 1 | 0 |
| V3bD_w30_mg60_s3|2x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg60_s3|3x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg60_s4|1.5x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg60_s4|1x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg60_s4|2.5x | 40 | 1 | 1 | 0 |
| V3bD_w30_mg60_s4|2x | 40 | 0 | 0 | 0 |
| V3bD_w30_mg60_s4|3x | 40 | 0 | 0 | 0 |
| V3bmg60_s0|1.5x | 40 | 0 | 0 | 0 |
| V3bmg60_s0|1x | 40 | 0 | 0 | 0 |
| V3bmg60_s0|2.5x | 40 | 0 | 0 | 0 |
| V3bmg60_s0|2x | 40 | 0 | 0 | 0 |
| V3bmg60_s0|3x | 40 | 0 | 0 | 0 |
| maxpressure_mg40|1.5x | 40 | 0 | 0 | 0 |
| maxpressure_mg40|1x | 40 | 0 | 0 | 0 |
| maxpressure_mg40|2.5x | 40 | 0 | 0 | 0 |
| maxpressure_mg40|2x | 40 | 0 | 0 | 0 |
| maxpressure_mg40|3x | 40 | 0 | 0 | 0 |
| maxpressure_mg60|1.5x | 40 | 0 | 0 | 0 |
| maxpressure_mg60|1x | 40 | 0 | 0 | 0 |
| maxpressure_mg60|2.5x | 40 | 0 | 0 | 0 |
| maxpressure_mg60|2x | 40 | 0 | 0 | 0 |
| maxpressure_mg60|3x | 40 | 1 | 1 | 0 |
| mptsp_mg40|1.5x | 40 | 0 | 0 | 0 |
| mptsp_mg40|1x | 40 | 0 | 0 | 0 |
| mptsp_mg40|2.5x | 40 | 0 | 0 | 0 |
| mptsp_mg40|2x | 40 | 0 | 0 | 0 |
| mptsp_mg40|3x | 40 | 0 | 0 | 0 |
| mptsp_mg60|1.5x | 40 | 0 | 0 | 0 |
| mptsp_mg60|1x | 40 | 0 | 0 | 0 |
| mptsp_mg60|2.5x | 40 | 1 | 1 | 0 |
| mptsp_mg60|2x | 40 | 0 | 0 | 0 |
| mptsp_mg60|3x | 40 | 0 | 0 | 0 |
| ptsp_mg40_D50|1.5x | 40 | 0 | 0 | 0 |
| ptsp_mg40_D50|1x | 40 | 0 | 0 | 0 |
| ptsp_mg40_D50|2.5x | 40 | 0 | 0 | 0 |
| ptsp_mg40_D50|2x | 40 | 0 | 0 | 0 |
| ptsp_mg40_D50|3x | 40 | 1 | 1 | 0 |
| ptsp_mg60_D100|1.5x | 40 | 0 | 0 | 0 |
| ptsp_mg60_D100|1x | 40 | 0 | 0 | 0 |
| ptsp_mg60_D100|2.5x | 40 | 0 | 0 | 0 |
| ptsp_mg60_D100|2x | 40 | 0 | 0 | 0 |
| ptsp_mg60_D100|3x | 40 | 1 | 1 | 0 |

### ambulance-final  (Definition A)
- episodes: **1920**; gridlock reclassified under the 0.9×demand-count rule vs the stored `gridlock` column: **0 changed**.
- demand-file spot-check (regenerated count == stored `n_scheduled_cars`): **all match** over 6 cells.

| controller × density | n | stored gridlock | recomputed gridlock | changed |
|---|---|---|---|---|
| MPpTSP|1x | 320 | 0 | 0 | 0 |
| MPpTSP|2x | 320 | 0 | 0 | 0 |
| MPpTSP|3x | 320 | 0 | 0 | 0 |
| V3bD_w30_mg60_s0|1x | 320 | 0 | 0 | 0 |
| V3bD_w30_mg60_s0|2x | 320 | 0 | 0 | 0 |
| V3bD_w30_mg60_s0|3x | 320 | 0 | 0 | 0 |


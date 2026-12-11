# Real-plan study — Phase C plan (evaluation on seeds 10001–10020)

**PHASE_C_PLAN commit: `f0cd37a`** (this file and `jobs.json` were committed alone in that commit; this line was added afterwards in a separate commit; no other change). `jobs.json` is frozen from f0cd37a on.

Written 2026-12-08 on branch `real-plan-study` @ a64b6ef, **before the Phase C runner and analysis
code and before any episode on an evaluation seed** (only the job-list generator
`rl/real_plan_study/phase_c/make_jobs.py` exists, committed later; it simulates nothing). Committed alone together with `jobs.json` (this directory). From
that commit on, `jobs.json` is frozen. Golden regression (821 / 20.65 / 8.73) PASS before writing.

This plan implements PREREGISTRATION.md (§§ 1–11, Amendments 1–4, the Amendment 2a and 3 addenda
and the Amendment 4 corrigendum). It adds no hypothesis, no comparison and no decision rule. Where
the pre-registration leaves an operational detail open, the detail is fixed here and marked
**[operationalisation]**. Every result of Phase C is **PROVISIONAL** (demand and network
unverified; PREREGISTRATION header, CLAUDE.md "Demand provenance", "Network provenance"). The 3x
level is the **"3x demand stress test"** (CLAUDE.md naming rule) and is flagged "near saturation"
(§5).

## 0. Inputs verified (STEP 0, 2026-12-08)

- Branch `kaggle-runs` fetched at **831acc1** ("phase B v2 training-health check").
- `phase_b_v2/<arm>_<seed>/MANIFEST.json`: **32/32 complete**, every listed file's sha256 equals
  the file (all checkpoints, `final.zip`, logs, `collapse.csv`, `summary.json`). Every v2
  `summary.json` records CPU `Intel(R) Xeon(R) CPU @ 2.20GHz`, `cpu_check.pass = true`.
- `phase_b/<arm>_<seed>/MANIFEST.json` (v1): **32/32 complete**, all sha256 verified.
- `phase_b_v2/health/`: `TRAINING_HEALTH.md` (CPU `Intel(R) Xeon(R) CPU @ 2.20GHz`, match True),
  `health_episodes.csv` (210 rows, sha256 `3ad66c761a9027b71e38c70932efb7df294d8d52b1b05cc93f6f21d050b4475c`),
  `health_models.csv`.

### Models Phase C loads (exactly these 64 files; full sha256 in `jobs.json`)

`rl/results/real_plan_study/phase_b_v2/{eps,faithful}_{4101..4116}/final.zip` (v2) and
`rl/results/real_plan_study/phase_b/{eps,faithful}_{4101..4116}/final.zip` (v1, descriptive), from
branch `kaggle-runs`. Final model at 200 000 steps only (§4a "Training length", Amendment 2 c); no
checkpoint is evaluated. The runner verifies each file's sha256 against `jobs.json` before loading.

| seed | v2 eps | v2 faithful | v1 eps | v1 faithful |
|---|---|---|---|---|
| 4101 | `319e15d6f776bc08` | `d3dd2f83a9edcabf` | `1f4dd3ba3a389302` | `b73eb48f83a888c3` |
| 4102 | `1700147c614471e6` | `1bd34497ee166907` | `23e28387eb64e3fd` | `fac7a8dd203c84b5` |
| 4103 | `936513889cc7d5fe` | `6aa72f56693a4281` | `9866c21ef5369203` | `998d64874753feef` |
| 4104 | `6d8f05ded79cdc60` | `aadcabdd38ba7f91` | `1774c8b0d93c3b78` | `f9c79511d068abb5` |
| 4105 | `69f6f79290e604da` | `6886a278df8cb8e4` | `78ecc6b5eee2f35b` | `0ffb856b8bc4d87e` |
| 4106 | `6bc681f866fa2d7a` | `fe72013ee8dc1e1c` | `ffbadf3cbe90807a` | `12ceff06ec3400ed` |
| 4107 | `89a57013f9b0fe4e` | `a473d84e78e23e88` | `6e7fd8da947d672c` | `4a53e77f25964f4b` |
| 4108 | `7c1c67eeef1b1d70` | `22ad4b8c29a771cf` | `700f3bf33c9462ce` | `0dab7b9630cf812b` |
| 4109 | `0cc52f3fb00fa571` | `a586bacbc5aaccf0` | `5c0c142f418f0b58` | `b1b51943113016fb` |
| 4110 | `3d390fa71f505b11` | `6aff8c01a14813ee` | `e0e1bbc49d1d65df` | `b05229726724ded4` |
| 4111 | `1431b269bcc52358` | `14d229f78a027a95` | `7a9205826251ecab` | `670b21a3514892f4` |
| 4112 | `9a6212c0c6cfba25` | `6a7c7c5d8f64661b` | `cc5962914cbfbd14` | `4fe2beb93a859655` |
| 4113 | `16294e4707ff3dcb` | `6f26c10ebee3b975` | `9d437ce029aad825` | `b481ca5f492e5ee7` |
| 4114 | `2cac05e86d78b3a5` | `d2e046d45403b4b1` | `c7827133338f5ad3` | `997e5954373b5539` |
| 4115 | `9a66f17010a6ae37` | `15627358e0c9763b` | `a9dbd89b452e4310` | `98bc188544602304` |
| 4116 | `3ebaff4274ca2247` | `0fdb39edaf6dfb99` | `16d0483f70a0b619` | `d8595affa24ce3ad` |

(first 16 hex digits shown.) Frozen baselines: `replica:3:20` and `mp:headlink`
(`frozen_baselines.yaml`, §6), fixed-time `fixed` (§4d).

## 1. Eligibility and candidate selection

### 1.1 Rule (applied exactly; no change)

Source: §4a "Eligibility and candidate selection" → PROTOCOL_ALLRED_B.md "Eligibility",
"Candidate selection" + PROTOCOL_ALLRED_B_ADDENDUM.md §1–§7; Amendment 2 c (within each arm);
Amendment 4 A (v1 never enters), corrigendum 2 (v2 collapse on executed actions).

- **Validation set** (§6; B-addendum §1): seeds 101/102 × windows 0809/1700 × densities 1.5x/2x,
  main scenario = **8 episodes per model**. "Validation mean" = mean over the 8 episodes; gridlock,
  collision and teleport counts are sums over the 8.
- **Eligible** (B "Eligibility"; B-addendum §7) iff all of:
  1. **not collapsed:** the D10 collapse probe of the run's final model (one fixed 2x main episode,
     demand/SUMO seed 1 100 005, window 0809; §4a D10) shows no **executed** action in ≥ 95 % of
     decisions (Amendment 4 corrigendum 2). The value used is the pre-registered Phase B probe:
     row `final.zip` of `phase_b_v2/<run>/collapse.csv`, field `collapsed` (= `summary.json`
     `collapse_final`). All 32 v2 runs record 0.
  2. **0 validation gridlocks** (arrived cars < 0.9 × scheduled, §8) over the 8 episodes;
  3. **0 validation collisions and 0 teleports** over the 8 episodes, under the safety overlay
     (`coll_normal` and `teleports`; junction-internal collision warnings `coll_internal` are
     descriptive and do not affect eligibility, B-addendum §7).
- **Alternation-like flag** (B "Per-model diagnostics", B-addendum §5): flagged, still eligible.
  **[operationalisation]** For the 5-action real-plan schedule (§2: first decision at second 8 of a
  green) "switch at first opportunity" = at the first decision point of a green at which holding the
  current phase is valid under the executed mask, the executed action is a different phase.
  Flag iff that share is ≥ 95 % over the collapse-probe episode of the final model (same probe
  trajectory as D10). Descriptive; shown next to the model in every table.
- **Candidates** (B "Candidate selection"; B-addendum §2–§4): among the eligible models **of the
  arm**, those non-dominated on (validation mean car E3, validation mean tram delay) against all
  eligible models of the arm and the baseline set **{replica:3:20, mp:headlink}** (§4a: "the
  baseline set {tuned replica, tuned MP+pTSP-adapted}"). Domination = Pareto on the two 8-episode
  means (≤ on both, < on at least one); exact float ties dominate neither way (B-addendum §3–§4).
  If more than 3 remain, keep the 3 with the lowest validation car E3; ties at the cut by lower
  validation tram delay, then model name ascending (B-addendum §4). **k** = number of candidates
  (0 ≤ k ≤ 3).
- **Arms.** Applied separately to the **v2 eps arm (primary)** and the **v2 faithful arm
  (secondary, descriptive)** (Amendment 2 b–c). The **v1 models never enter eligibility or
  candidate selection** (Amendment 4 A).
- If the eps arm has k = 0: result "no eligible RL candidate" (§4a), RL failure criterion (i)
  (§11); the evaluation still runs for all controllers.

### 1.2 Select stage (needed: yes)

The v2 health data (Amendment 4 H; window 0809, densities 1x/2x/3x) is **not** the validation set
(windows 0809 + 1700, densities 1.5x/2x), so the eligibility rule needs new validation episodes.
They run on Kaggle in a separate **select stage** (`phase_c_kaggle.py --stage select`), Intel Xeon
@ 2.20 GHz only, **before any evaluation-seed episode**. The eval stage refuses to start unless
`phase_c/select/SELECTION.json` is on `kaggle-runs` and records a passed select stage.

Select-stage episodes (all on validation/probe seeds; listed in `jobs.json` → `select_stage`):

| block | episodes | purpose |
|---|---|---|
| 32 v2 models (16 eps + 16 faithful) × 8 validation episodes | 256 | validation means, gridlocks, collisions, teleports |
| `replica:3:20`, `mp:headlink` × 8 validation episodes | 16 | baseline points of the non-dominance set; each 8-episode mean must equal `frozen_baselines.yaml` (car 24.392 / tram 5.180 and 22.386 / 5.511, 0 gridlocks; |Δ| ≤ 0.0005) or the stage stops |
| 32 v2 final models × the D10 collapse probe (2x, seed 1 100 005, 0809) | 32 | alternation flag; reproducibility check: `decisions`, `applied_a0..a4`, `exec_top_share`, `collapsed`, `car_e3`, `tram_delay`, `gridlock`, `maxred_firings` must equal row `final.zip` of the stored `collapse.csv`, otherwise the stage stops |
| **total** | **304** | |

RL episodes run with the v2 RL mask (max-red enforced, Amendment 4 B), greedy
(`deterministic=True`) with the scheduler's exact mask (as Phase C, `rp_health.rl_episode`).
Baselines run in max-red shadow mode (Amendment 4 B). Output on `kaggle-runs`:
`rl/results/real_plan_study/phase_c/select/` = `select_episodes.csv`, `probe.csv`,
`SELECTION.json`, `SELECTION.md`, `MANIFEST.json` (sha256 + CPU).

### 1.3 Which models enter what

| set | models | role |
|---|---|---|
| decision tests (§9, Amendment 2 b) | the **k ≤ 3 v2 eps candidates** from §1.1 | confirmatory |
| same tests, descriptive | the k_f ≤ 3 v2 faithful candidates (own k_f, own Bonferroni level) | descriptive |
| seed robustness (§9, Amendment 1 a, 2 c) | **all 16 v2 eps** and **all 16 v2 faithful** models | per-arm, descriptive alongside claims |
| descriptive "v1: unconstrained 5-action design" (Amendment 4 A) | all 32 v1 models | per-model tables, seed robustness, v1 vs v2 |

All 64 models are evaluated on every cell regardless of eligibility (Amendment 2 c).

## 2. Evaluation jobs (`jobs.json`)

Sources: §5 (scenarios, densities), §7 (seeds, windows), §4b–4d (baselines), Amendment 2 c (all
16 per arm), Amendment 4 A/I (v1 descriptive; v2 both arms; baselines with shadow counts).

- **Controllers (67):** v2 eps 16, v2 faithful 16, v1 eps 16, v1 faithful 16, `replica:3:20`,
  `mp:headlink`, `fixed`.
- **Scenarios (2):** `main` (U-turn variant program, unchanged demand) and `sens` (`real_plan`
  program, U-turns red, U-turn trips removed from each demand file; scheduled count = remaining
  vehicles), §5. Every controller is frozen; the models were trained on `main` only (D9).
- **Densities (3):** 1x, 2x, 3x (§5).
- **Seeds × windows:** 10001–10020 × {0809, 1700} = **40 episodes per cell** (§7). SUMO seed =
  demand seed = evaluation seed (as every earlier evaluation in the study, `rp_run.run_one`).
- **Work unit** = one (controller, scenario, density) over all 40 episodes. **402 units,
  16 080 episodes.**
- **Design flag:** v2 models run `design="v2"` with max-red enforced in the RL mask (Amendment 4
  B); v1 models run `design="v1"` (unchanged v1 code path); baselines run `design="v2"` in shadow
  mode (never enforced; trajectory byte-identical to v1, Amendment 4 J), so their rows carry shadow
  counts.
- **Order** (`order` field; lane k of N takes units with `order % N == k`): per cell
  (main 1x, main 2x, main 3x, sens 1x, sens 2x, sens 3x) the 3 baselines then v2 eps/faithful by
  seed; then all v1 units in the same cell order. With N = 3 every lane mixes baselines and both v2
  arms, and the primary cells come first.
- `jobs.json` sha256 at freeze: `d162eb679ec8f4826476e5982d60c20f2b82afea89dae80735d0b3cd7bd63c56`.
  The runner refuses a `jobs.json` with another hash outside `--dry-run`.

## 3. Metrics (per episode; §8, Amendments 1 b, 4 B, 3 addendum)

| metric | field(s) | source |
|---|---|---|
| car delay | `car_e3` (junction-zone control delay E3) | §8; `rp_episode.RPEpisode.finish` |
| tram delay | `tram_delay` (incomplete trams flushed at 3600 s) | §8 |
| gridlock | `gridlock` = arrived cars < 0.9 × `n_scheduled_cars` (Definition A) | §8 |
| collisions / teleports | `coll_normal`, `coll_internal`, `teleports` (overlay `--collision.check-junctions true --collision.action warn`) | §8 |
| signal checks | `viol_conflict`, `viol_g_to_r`, `viol_r_to_y`, `min_green_viol` (true green < 8 s except episode end), `max_green_viol` | §8 |
| 60 s force | `force_firings` | Amendment 1 b |
| max-red (RL v2) | `maxred_firings`, `maxred_firings_P1..P4` | Amendment 4 B |
| shadow max-red (baselines) | `maxred_shadow_points`, `maxred_shadow_differs`, `maxred_shadow_P1..P4` | Amendment 4 B |
| insertion backlog at end | `backlog_end` (cars pending, v2 code path rows); `n_pending_end`, `delay_backlog` (all rows) | Amendment 4 D, §8 |
| total delay decomposition | `total_delay_s` = `delay_zone_completed` + `delay_elsewhere_completed` + `delay_unfinished` + `delay_backlog` | §8 secondary, CLAUDE.md metric policy |
| max queue / max red per approach | `maxq_*`, `maxred_*` (north/east/south/west) | §8 secondary |
| RL actions | `raw_a0..4`, `exec_a0..4`, `pt_valid_unforced`, `pt_chosen_unforced` | Amendment 4 H (descriptive) |
| green log | every green interval (phase, start, dur, end, truncated), compressed per unit | §8 signal checks |
| CPU per session | `cpu` in every gate report, unit manifest and lane status | Amendment 3 addendum |

v1 rows come from the unchanged v1 code path and have no max-red/shadow/`backlog_end` fields;
these are reported as "not recorded (v1 code path)", never imputed.

## 4. Statistics (analysis script `rl/real_plan_study/phase_c/analyze_phase_c.py`)

Sources: §9, Amendment 2 b, §11, §8 (Clopper–Pearson), code reference `rl/analysis/study_d_test.py`
(`paired`, `cond`, `cp`, `seed_robustness`).

- **Pairing:** by (seed, window), n = 40 per cell. Paired difference X − Y; CI = mean ±
  t_{n−1, 1−(1−L)/2} · sd(ddof 1)/√n (`study_d_test.paired`). **[operationalisation]** A pair with
  a missing value of the metric in either episode is dropped for that metric and the n used is
  reported (expected none).
- **"X dominates Y"** = C1 ∧ C2 ∧ C3 (§9), each reported separately:
  - **C1:** car E3 paired difference X − Y, CI upper bound **< +0.5 s**;
  - **C2:** tram delay paired difference X − Y, CI upper bound **< 0**;
  - **C3:** gridlock count over the 40 episodes, X ≤ Y.
- **Comparisons (confirmatory):** for each v2 eps candidate c (k ≤ 3), at **main 1x and main 2x**:
  H1 = c dominates `replica:3:20`; H1-reverse = replica dominates c; H2 = c dominates
  `mp:headlink`; H2-reverse = MP dominates c. **k × 4 × 2 comparisons.**
- **Bonferroni:** confidence level **L = 1 − 0.05/k** over candidates (§9; `study_d_test.LEVEL`).
  No further correction across densities or comparisons; stated next to every claim (§9).
- **Secondary (same level L):** the same four tests on `sens` 1x/2x (§9 "Sensitivity scenario: the
  same tests reported as secondary").
- **Descriptive:** 3x (main and sens) paired differences at level L, each with its gridlock-episode
  share (§5, §9, CLAUDE.md metric policy); fixed-time (§4d); v2 faithful candidates with their own
  k_f and L_f = 1 − 0.05/k_f (Amendment 2 b); v1 (Amendment 4 A).
- **Seed robustness (§9, Amendment 1 a):** for every model of every arm (16 v2 eps, 16 v2 faithful,
  and descriptively 32 v1) × scenario × density × {H1, H1-rev, H2, H2-rev}: the fraction of the 40
  seed-windows at which the per-episode conditions hold (C1: d_car < 0.5; C2: d_tram < 0; C3:
  gridlock_X ≤ gridlock_Y) — each condition and all three (`study_d_test.seed_robustness`).
  Reported next to every claim.
- **Clopper–Pearson** 95 % (two-sided, `study_d_test.cp`) on episode counts per controller × cell:
  gridlock episodes, episodes with ≥ 1 normal-lane collision, ≥ 1 teleport, ≥ 1 internal collision
  warning, ≥ 1 signal-check violation (conflict, G→r, r→y, min/max green), ≥ 1 force firing.
- **RL failure (§11), primary arm only:** (i) k = 0; (ii) no candidate passes H1 or H2 at any
  primary cell; (iii) for every candidate, at both main 1x and main 2x, H1-reverse or H2-reverse
  passes. Partial outcomes are reported per condition without an overall winner.
- **Caveats printed with the results:** max-red asymmetry next to every RL-vs-baseline comparison
  (Amendment 4 B "Limitation"); the information-parity caveat whenever an RL model loses to
  `mp:headlink` at 3x (H2-reverse passes, or higher mean car E3, or more gridlocks) (Amendment 2a
  addendum "Caveat"); PROVISIONAL demand/network; "3x demand stress test", near saturation.
- **v1 vs v2 (descriptive, Amendment 4 A):** per arm × training seed × cell, v2 − v1 differences of
  mean car E3, mean tram delay and gridlock count; per arm × cell the mean of those differences and
  the number of seeds where v2 is lower. **eps − faithful** per seed and cell (Amendment 2 b).
- **Per-density gridlock table:** every controller × scenario × density: k/40 with Clopper–Pearson.

**Inputs:** a directory holding the Phase C outputs of `kaggle-runs`
(`phase_c/units/<unit>/episodes.csv`, `MANIFEST.json`, `phase_c/select/SELECTION.json`,
`phase_c/gates/*.json`) and `jobs.json`. Manifest sha256 are verified; a unit with fewer than 40
episodes or a failed manifest is reported as missing (never filled).
**Outputs** (`--out`): `RESULTS_PHASE_C.md`, `per_episode.csv`, `summary.csv`, `decisions.csv`
(confirmatory + secondary + descriptive rows, each labelled), `seed_robustness.csv`,
`gridlock_by_density.csv`, `safety.csv`, `v1_vs_v2.csv`, `eps_vs_faithful.csv`, `cpu.csv`,
`failure_criteria.json`. RESULTS_PHASE_C.md states explicitly which conclusions are
**confirmatory (v2 eps, main 1x/2x)** and which are **descriptive**.

## 5. Platform, gate and runner (`rl/cloud/phase_c_kaggle.py`)

Sources: Amendment 3 (Kaggle only, never mixed with Mac runs), Amendment 3 addendum (CPU recorded
and verified before any episode), Amendment 4 I.

- **Platform:** Kaggle CPU notebook, venv from `rl/cloud/kaggle_bootstrap.sh`, CPU **`Intel(R)
  Xeon(R) CPU @ 2.20GHz`** only. Up to 4 parallel episodes (Amendment 1 e).
- **Gate at every session start (select and eval):**
  1. `/proc/cpuinfo` "model name" must equal `Intel(R) Xeon(R) CPU @ 2.20GHz`; otherwise push a gate
     report with the CPU and exit (no episode).
  2. Re-run 4 v2 health episodes and require **every field** to equal `health_episodes.csv` at
     `kaggle-runs` 831acc1 (sha256 above): `eps_4101` main 1x seed 101 0809; `eps_4102` main 3x
     seed 101 0809; `faithful_4101` main 3x seed 101 0809; `replica:3:20` main 1x seed 101 0809.
     On any mismatch: push the gate report and stop.
- **Units are atomic per session**; a completed unit pushes `episodes.csv` (40 rows),
  `greens.csv.gz`, `MANIFEST.json` (sha256 of both, CPU, session, code head, `jobs.json` sha256,
  model sha256). Complete units are skipped after manifest verification. Incomplete units are
  discarded and re-run from scratch in a later session (deterministic).
- **Seed safety:** outside `--dry-run` the evaluation seed list is read only from the frozen
  `jobs.json`; in `--dry-run` any seed ≥ 10000 raises.
- Output: branch `kaggle-runs`, `rl/results/real_plan_study/phase_c/{gates,select,units,lanes}/`.

## 6. Order of operations

1. This plan + `jobs.json` (frozen). 2. Runner + analysis code + tests + Mac dry run (validation
seeds 101/102 only; push branch `kaggle-dryrun-c`). 3. Kaggle select stage (one session) →
`SELECTION.json`. 4. Kaggle eval lanes (3 lanes). 5. Analysis. No reruns, parameter changes or
model changes after seeing test results (§9).

## 7. Estimated Kaggle compute (ESTIMATE)

COMPUTE_ESTIMATE.md "Amendment 4 update": 16 080 episodes × 4.59 s (Kaggle, 4 workers,
platform-check `timing.json`) ≈ 20.5 h on one lane, **≈ 6.9 h on 3 lanes**; select stage 304 ×
4.59 s ≈ 0.4 h. Unknown: run time of gridlocked RL episodes at 3x (more vehicles in the network),
Kaggle queueing, CPU assignment (sessions on another CPU run nothing).

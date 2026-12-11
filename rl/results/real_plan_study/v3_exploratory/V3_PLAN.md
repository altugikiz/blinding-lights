# v3 exploratory follow-up — plan (real-plan study)

This file has the same content as PREREGISTRATION.md "Amendment 5" (committed together, alone, before any v3 code). Later additions to this file are appended below the line "Addenda" and do not change the amendment text.

## Amendment 5 (2026-12-09) — exploratory follow-up "v3" (NOT confirmatory)

**Status: exploratory, hypothesis-generating only.** v3 was designed **after** the Phase C results were
known: the select stage gave k_eps = 0 and k_faithful = 0, so RL failure criterion (i) is met
(`phase_c/RESULTS_PHASE_C.md`). Because v3 is designed after seeing those results, **nothing v3 produces
can overturn, qualify or re-open the Phase C verdict** ("no eligible RL candidate"), and no v3 result may
be presented as a confirmatory test of §9. This amendment changes no earlier section, amendment, protocol,
job list, model or result. It is committed alone, before any v3 code exists. **v3 is reported whatever
its outcome.**

### 5.1 Motivation (post hoc)

The study author's reading of the Phase C outputs at ≥ 2x demand: when the RL-only max-red rule
(Amendment 4 B; R_P1..R_P4 = 159 / 169 / 184 / 184 s) forces service of a starved phase, that phase only
gets the 8 s minimum green before the agent may switch away again. The queue is not cleared and the
one-lane exit `336112873#8` locks (the mechanism of DIAGNOSIS.md D3). **Limit of the evidence:** the
committed Phase C outputs do not record which greens were started by the max-red rule (the green logs
have no "forced" flag, and the max-red events are only counted per episode). The mechanism therefore
cannot be checked from committed data alone. 8 s greens are common for every controller (in the Phase C
green logs at main 2x, 58–72 % of the replica's vehicle-phase greens and 64–75 % of the v2 eps greens
last exactly 8 s). v3 records forced greens explicitly (5.6), so the mechanism becomes measurable.

### 5.2 The single change vs v2: actuated forced green

Everything is as in v2 (Amendment 4 + corrigendum), except what happens **after** the max-red rule has
forced a phase.

- **v2 (unchanged reference):** the max-red rule restricts the mask to the overdue phase p. The agent's
  switch to p runs yellow 3 s + all-red 3 s, then green p. At p's first decision point (8 s) the
  ordinary mask returns, so the agent may end p after the 8 s minimum.
- **v3:** a green of p that was **started by an enforced max-red restriction** (a "forced green") is
  **actuated**:
  1. It starts like any green (yellow 3 s + all-red 3 s, then green p). The first decision point comes
     after the 8 s minimum green. The decision schedule is unchanged (8 s, then every 5 s; the last step
     is shortened so the green ends exactly at max green).
  2. At every decision point of the forced green, the **extension test of the municipal replica** is
     applied, with the **same code and the same frozen parameters** as the `replica:3:20` baseline
     (`rp_controllers.MunicipalReplica`; `frozen_baselines.yaml`: g_p = **3 s**, d_det = **20 m**).
     The test is: extend iff a vehicle crossed one of p's virtual point detectors 20 m upstream of
     the stop line within the last 3 s (`DetectorInterface.seconds_since_crossing(p, 20) < 3`), and
     elapsed < max green of p. No new parameter is introduced.
  3. **Extension:** the mask becomes {hold p} only. Every other action is masked, PT included. The
     agent's (forced) hold is executed and recorded as an executed action, exactly like a max-red
     forced step in v2.
  4. **End of the forced actuation:** at the first decision point where the test fails — gap-out, or
     max green reached (P1 **55** / P2 **45** / P3 **30** / P4 **30 s**, where hold is invalid as in
     v2) — the forced actuation ends. **Normal control resumes** at that same decision point with the
     ordinary v2 mask (every v2 rule, including max-red for another overdue phase, the 60 s tram force
     and PT availability).
- **Precedence:** 60 s tram force (Amendment 1 b) > forced-green extension > max-red selection of
  another overdue phase.
  - If the 60 s force restricts the mask during a forced green, the force mask applies unchanged, and
    the forced actuation ends when p's green ends.
  - While an extension holds p, the max-red rule is not applied to another phase. It is evaluated
    again at the decision point where the extension ends. The thresholds R_p already budget every other
    phase's full max green + 6 s, and the extension never exceeds p's max green.
- **Unchanged:** the PT cap (30 s) and all PT rules. PT is never a max-red phase, so it is never
  extended by this rule. Greens the agent chooses freely are ordinary v2 greens.
- **Sensing:** the extension test reads the replica's 20 m virtual point detectors, so the v3 RL
  episode registers that detector distance (the v2 RL episode had none). This is pre-registered
  replica sensing (§3). It feeds only the scheduler rule, never the agent. The agent's observation
  (31 features, v2 scaling) is unchanged and does not include the forced-green state.

**Everything else identical to v2:**
- phases P1–P4 + PT; yellow 3 s + all-red 3 s; min/max greens; the 60 s tram force and the PT
  re-lock guard;
- the max-red thresholds R_p = 159 / 169 / 184 / 184 s and their demand condition;
- the v2 observation;
- the v2 reward r = (−in − backlog − 29·n_tram)/σ_v2 with **σ_v2 = 12.9444** (`sigma_v2.json`). It is
  not re-derived: the σ probe runs the fixed-time controller without max-red, where a forced green
  never occurs, so the procedure would give the same value;
- the network and the training demand range;
- the DQN hyperparameters (§4a), **200 000 steps**, checkpoints every 10 000;
- the masked replay target and the executed-action replay buffer (Amendment 4 B);
- deadlock termination off (corrigendum 1);
- the **D10 collapse rule on executed actions** (corrigendum 2), with the probe episode run under the
  v3 mask.

**Baselines are byte-identical to the study.** Max-red is never enforced for a baseline (shadow mode,
Amendment 4 B/J), so a forced green never occurs for one. Baselines run the unchanged `rp_run.run_one`
code path with `design="v2"` exactly as in Phase C.

**Implementation:** behind an explicit flag (`forced_green="actuated"`; default `"fixed"` = v2), with
v1/v2 code paths unchanged. Before any Kaggle run, tests on the Mac (validation/training seeds only)
must show:
- (a) with the flag off, v2 is byte-identical to an existing v2 reference;
- (b) a forced green extends past 8 s while detector demand is present, and ends by gap-out or at
  max green;
- (c) actions are masked during a forced actuated green;
- (d) baselines are byte-identical;
- (e) a short v3 training smoke run is deterministic across two runs.

### 5.3 Arm and training

- **Arm: eps only** (masked epsilon-greedy, Amendment 2 b). The faithful arm is **dropped to halve the
  compute**. No v3 faithful result exists, and no v3 statement covers the faithful arm.
- **Training seeds: 5101–5116** (16 runs). They have never been used as SB3, torch or SUMO seeds.
  **Note:** the integers 5101–5116 *were* used in Phase B as the seeds of the environment's
  demand-draw generator (`default_rng(1000 + seed)` for seeds 4101–4116; PREREGISTRATION §7,
  Amendment 1 a). A v3 run with seed s draws its training demand from `default_rng(1000 + s)` =
  6101–6116, and its SB3/torch/SUMO streams are seeded with s. No v3 random stream is identical to a
  Phase B stream (different generator types and seeds). Training demand seeds are drawn from the same
  range 1 100 005–1 599 999 as v1/v2, so individual training demand files can coincide with Phase B
  draws, as they already do between Phase B runs.
- **Platform:** Kaggle, `Intel(R) Xeon(R) CPU @ 2.20GHz` only, CPU verified before anything else in
  every session (Amendment 3 addendum). Outputs on branch `kaggle-runs` under
  `rl/results/real_plan_study/v3_exploratory/`. No v3 training on the Mac beyond the short smoke and
  test runs of 5.2.

### 5.4 Evaluation

- **Seeds 20001–20020** (fresh; never used), × windows 0809 / 1700 = 40 episodes per cell. Scenarios
  main and sens, densities 1x / 2x / 3x: the Phase C grid. SUMO seed = demand seed = evaluation seed.
  **The Phase C evaluation seeds 10001–10020 are not used by v3** (the v3 runner refuses them).
- **Controllers:**
  - the 16 v3 eps models (final model at 200 000 steps), all cells;
  - the baselines `fixed`, `mp:headlink` and `replica:3:20`, re-run on 20001–20020 in all cells, so
    every comparison is seed-matched;
  - the **16 v2 eps models of Phase B** (`phase_b_v2/eps_4101..4116/final.zip`, sha256 as in
    `phase_c/jobs.json`), re-evaluated on 20001–20020, **main scenario only**, in their own v2 mode
    (max-red enforced, fixed forced green). This gives the seed-matched v3-vs-v2 comparison.
- **Validation (for eligibility):** each v3 model on validation seeds 101/102 × windows 0809/1700 ×
  1.5x/2x, main (8 episodes), in v3 mode. `replica:3:20` and `mp:headlink` are re-run on the same 8
  episodes. Their means must equal `frozen_baselines.yaml` (|Δ| ≤ 0.0005, 0 gridlocks) as in the
  Phase C select check, otherwise the analysis stops and reports the mismatch.

### 5.5 Reporting (all labelled EXPLORATORY; PROVISIONAL demand and network; 3x = "3x demand stress test")

- **Eligibility and candidates:** the Phase C rule (PHASE_C_PLAN.md §1.1), unchanged, applied to the
  16 v3 models:
  - eligible = not collapsed (D10 probe of the final model, executed actions, under the v3 mask) ∧
    0 validation gridlocks ∧ 0 validation collisions ∧ 0 teleports;
  - candidates = eligible and Pareto non-dominated on the validation means (car E3, tram) against the
    eligible v3 models and {replica:3:20, mp:headlink}, at most 3 (lowest car E3, ties by tram, then
    name);
  - alternation-like flag from the final probe;
  - k_v3 = the number of candidates.
- **C1 / C2 / C3**, computed exactly as PHASE_C_PLAN.md §4, with the same thresholds:
  - C1: car E3 paired difference, CI upper bound < +0.5 s;
  - C2: tram paired difference, CI upper bound < 0;
  - C3: gridlock count over the 40 episodes ≤ the comparator's;
  - pairing by (seed, window); confidence level 1 − 0.05/k_v3;
  - H1 / H1-rev vs `replica:3:20`, H2 / H2-rev vs `mp:headlink`; main 1x/2x, sens 1x/2x, and 3x with
    its gridlock share.
  
  They are reported **descriptively**: they are not decision tests. If k_v3 = 0, this is reported
  as "no eligible v3 candidate", and only seed robustness (below) is given. Seed robustness
  (per-episode C1 ∧ C2 ∧ C3 fractions over the 40 seed-windows) is reported for all 16 v3 models,
  plus Clopper–Pearson safety and gridlock tables, as Phase C.
- **v3 vs v2** (main 1x/2x/3x; v2 = the 16 v2 eps models re-evaluated on 20001–20020). Models are not
  paired by training seed (the seeds differ), so the comparison is at group level:
  - (i) the distribution of the 16 per-model 40-episode means (median, min, max) of car E3 and tram
    delay, v3 vs v2;
  - (ii) the paired difference over the 40 (seed, window) pairs of the across-model means
    (v3 mean over 16 − v2 mean over 16), with a 95 % t CI;
  - (iii) gridlock episodes /640 per group with Clopper–Pearson 95 %, and the number of models with
    0 gridlocks;
  - (iv) k_v3 next to the Phase C k_eps = 0 (context only: the Phase C select stage, a different
    model set).
- **Forced-green diagnostics (descriptive):** per cell, the number of forced greens, the share
  extended past 8 s, gap-out vs max-out vs ended by the tram force, the forced-green duration
  distribution, and max-red firings per phase.
- **Caveats printed with the results:**
  - max-red asymmetry (Amendment 4 B "Limitation"). It is stronger in v3: the RL mask now borrows the
    replica's actuation for forced greens, so v3 is partly a hybrid of the agent and the replica's
    extension rule. A v3-vs-replica difference reflects both;
  - the information-parity caveat (Amendment 2a addendum);
  - PROVISIONAL demand and network.

### 5.6 Logging added for v3 (v3 rows only; v1/v2 output layouts unchanged)

- per episode: forced greens started, decision points held by an extension, gap-outs, max-outs, ends
  by the tram force, total forced-green seconds;
- per forced green: phase, start, duration, end reason;
- in training: the same counts per episode and the number of steps whose action was forced by an
  extension.

### 5.7 Rules

- No design change, parameter tuning or re-run after seeing v3 results under this amendment. Only
  demonstrable implementation bugs may be fixed, each documented with its evidence. Any positive v3
  finding is a hypothesis for a future, separately pre-registered study with fresh seeds.
- **Order:**
  1. This amendment and `v3_exploratory/V3_PLAN.md` (same content), committed alone.
  2. v3 code behind the flag, and the tests (a)–(e) on the Mac.
  3. The Kaggle runner and the frozen v3 job list (`v3_exploratory/jobs_v3.json`; its sha256 is
     recorded in V3_PLAN.md before any Kaggle v3 run), plus the Mac reference values for the Kaggle
     gates.
  4. Kaggle `v3train` (3 lanes).
  5. Kaggle `v3eval` (3 lanes).
  6. The analysis script, committed before the v3 evaluation outputs are imported or read.

---

## Addenda

### Addendum 1 (2026-12-09) — frozen job list, gate references, compute estimate

Written after the v3 code and tests (step 2), before any Kaggle v3 run. It does not change the
amendment text above.

**Frozen job list:** `jobs_v3.json`, generated by `rl/real_plan_study/v3/make_jobs_v3.py`
(deterministic; `test_v3_jobs.py` checks that it reproduces the file byte for byte).
**sha256 `33fd7c03b119998abd6e21e0303b9f5766eed276694f6a10e2b54265bf5baee7`** (also hard-coded in
`v3_episode.FROZEN_JOBS_V3_SHA256`; the runner refuses any other file outside `--dry-run`).
- train: 16 runs `eps_5101`–`eps_5116`, lane k of N takes the runs with index % N == k.
- eval: **180 units, 6 624 episodes**:
  - 18 validation units of 8 episodes: 16 v3 models + `replica:3:20` + `mp:headlink`;
  - 96 v3 units, 18 baseline units and 48 v2 units of 40 episodes each;
  - lane k of N takes the units with order % N == k.
- The v3 model hashes cannot be in the list: the models do not exist yet. The first v3eval session
  reads them from each run's `MANIFEST.json` and freezes them in `v3_exploratory/eval/MODELS.json`
  on `kaggle-runs`; every later session verifies them.

**Tests and dry run before any Kaggle run:**
- tests (a)–(e) and the re-run of the existing suite: all PASS (`V3_TESTS.md`);
- Mac dry run of the runner against a local bare remote, validation seeds only: `V3_DRYRUN.md`.

Runner: `rl/cloud/v3_kaggle.py` (`--stage v3train | v3eval | verify-only`); notebook cells in
`rl/cloud/README.md`, section "v3 exploratory on Kaggle".

**Gate references (generated on the reference Mac, committed):**
- `rl/cloud/reference/v3/gate_episodes_mac.csv`: the 4 gate episodes, run with the code the runner
  executes. The two v2-path rows equal the Kaggle health CSV @831acc1 field by field (checked by
  `make_v3_reference.py` before writing). Simulation and greedy inference are byte-identical
  across platforms, so this is a valid Kaggle reference.
- `rl/cloud/reference/v3/mac_smoke_v3.json`: the v3 training smoke (test (e)).
  - Kaggle training is **not** bit-identical to the Mac after the first gradient update
    (KAGGLE_DETERMINISM.md; confirmed again here: the Mac and Kaggle v2 smoke logs agree in the
    3 warm-up episodes, ≤ 989 steps, and differ from episode 4 on, the first one with a TD loss).
  - So the Kaggle gate compares only the warm-up rows (num_timesteps ≤ 1 000) with this file. The
    full training reference `rl/cloud/reference/kaggle_smoke_reference_v3.json` is created on
    `kaggle-runs` by the first passing Intel gate of lane 0, as was done for v2.

**Compute estimate (ESTIMATE; Kaggle, 4 workers per lane).** Sources:
- Phase B v2 run wall-clock (training + D10 probe, 4 in parallel): mean 9 476 s, max 10 288 s
  (`phase_b_v2/*/summary.json` on `kaggle-runs`);
- Phase C `unit_seconds` (`phase_c/lanes/*.json`): v2 eps units 199 / 250 / 291 s (main 1x / 2x /
  3x); baselines 160–250 s. Lane wall-clock was 1.6–1.9 % above the sum of unit seconds;
- v3 overhead factor **1.25** (assumption). On the Mac, the v3 smoke ran 1.23× the v2 smoke when
  both ran concurrently (test (e) 258 s vs test (a) 209 s), from the per-second 20 m detector
  reads. Phase C replica units were 18–37 % slower than mp:headlink.

| stage | 3 lanes | sessions per lane | 1 lane |
|---|---|---|---|
| v3train (16 runs; 6/5/5 per lane = 2 waves of ≤ 4) | ≈ 7.4 h (range 6.0 h at factor 1.0 – 8.9 h at 1.5) | **1** | 4 waves ≈ 14.6 h → 2 sessions |
| v3eval (180 units) | ≈ 4.4 h per lane (3.8 – 5.0 h) | **1** | ≈ 12.9 h → 2 sessions |

Unknowns: the real v3 overhead, the run time of gridlocked episodes, Kaggle queueing and CPU
assignment (a session on another CPU runs nothing and must be restarted).

### Addendum 2 (2026-12-10) — analysis script committed before any v3eval output (step 6)

Written while v3train runs on Kaggle; v3eval has not run and no v3 evaluation output exists. It does
not change the amendment text, the job list or any threshold.

- **Analysis script:** `rl/real_plan_study/v3/analyze_v3.py`, committed in **`0ecb7f252e5fb281c987df7498e38f1058ea8598`**
  (with its tests `rl/real_plan_study/v3/test_analyze_v3.py`). It implements §5.5 by reusing the
  Phase C functions unchanged (`analyze_phase_c`, `pc_select`, `phase_c_kaggle.frozen_baseline_means`,
  `v3_episode.check_seed`). Output: `RESULTS_V3.md` plus CSVs in this directory, every one labelled
  "EXPLORATORY (Amendment 5), not confirmatory".
- **Guards before any computation:** the jobs_v3.json hash must equal the one recorded in Addendum 1;
  Phase C evaluation seeds 10001–10020 are refused; all 180 units present exactly once with the planned
  episodes and verified hashes; validation baselines equal `frozen_baselines.yaml` (§5.4).
- **Tests (synthetic fixtures only):** Phase C outputs reproduced byte for byte by the reused functions;
  guard failures; forced-green diagnostics on a hand-built fixture. The existing suite passes.
- **Not computable from the v3 logs:** tram delay accrued while a forced green was active (affected
  trams, seconds). The v3 unit outputs have no per-tram timing, so the script reports it as
  "not recorded" and does not estimate it. The forced greens ended by the 60 s tram force are reported.

### Addendum 3 (2026-12-11) — I/O only, after results

Written after `RESULTS_V3.md` was produced. It does not change the amendment text, the job list, any
threshold, any statistic or any result file.

- **What changed:** for Windows compatibility (non-UTF-8 locales and CRLF line endings, PR #16), the
  analysis code on branch `docs/setup-fixes` was edited in commit
  **`2299cf9f12d860045dee14787616885001c974de`**. The only change in these files is extra keyword
  arguments on file reads and writes: `encoding="utf-8"`, `newline="\n"`, or pandas
  `lineterminator="\n"`.
  - v3: `rl/real_plan_study/v3/analyze_v3.py`, `rl/real_plan_study/v3/v3_episode.py`,
    `rl/real_plan_study/v3/make_jobs_v3.py`, `rl/real_plan_study/rp_config.py`
  - reused Phase C code: `rl/real_plan_study/phase_c/analyze_phase_c.py`,
    `rl/real_plan_study/phase_c/supplement_phase_c.py`, `rl/real_plan_study/phase_c/pc_episode.py`,
    `rl/real_plan_study/phase_c/make_jobs.py`, `rl/cloud/phase_c_kaggle.py`
  - tests: `rl/real_plan_study/v3/test_analyze_v3.py`, `rl/real_plan_study/v3/test_v3_jobs.py`,
    `rl/real_plan_study/phase_c/test_phase_c.py`
- **Analysis logic unchanged:** for each file above, the Python syntax tree at `2299cf9` equals the
  one at `3b2b28c` once the `encoding`, `newline` and `lineterminator` keywords are removed.
  (Simulation-side only, not analysis code: commit `ed715e8cab182e5338f7dbdb37ebc520b854191e` also
  makes `rl/real_plan_study/rp_env.py` and `rl/evaluation.py` run `rl/make_tram_routes.py` with UTF-8
  stdio, and makes that script read and write its timetable and route file as UTF-8. The golden tram route file
  is byte-identical before and after.)
- **Evidence (macOS, 2026-12-11):**
  - `test_a_phase_c_outputs_reproduced_byte_for_byte` passes: Phase C outputs are reproduced byte for
    byte from the committed Phase C data.
  - Re-running `analyze_v3.py --data rl/results/real_plan_study/v3_exploratory` with the edited code
    (before it was committed) gave **14/14 outputs byte-identical** to the committed ones.
  - `make_jobs_v3.py` reproduces the frozen `jobs_v3.json` (`test_v3_jobs.py::test_make_jobs_reproduces_frozen_file`),
    and `phase_c/make_jobs.py` reproduces the frozen Phase C `jobs.json`
    (`test_phase_c.py::test_make_jobs_reproduces_frozen_file`, run with `KAGGLE_RUNS` set to a checkout of
    `origin/kaggle-runs` at `129c676`).
- **Provenance of RESULTS_V3.md:** the analyzer commit recorded in Addendum 2,
  `0ecb7f252e5fb281c987df7498e38f1058ea8598`, remains the version that produced `RESULTS_V3.md`. A
  re-run with the current code changes only the line in `RESULTS_V3.md` that records the analyzer
  commit (it would show `2299cf9…`). Every CSV and every other line is identical.

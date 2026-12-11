# Phase C — notes after results

`PHASE_C_PLAN.md` is not edited: its sha256 is recorded in `RESULTS_PHASE_C.md` and
`rl/real_plan_study/phase_c/supplement_phase_c.py`. `RESULTS_PHASE_C.md` is not edited either:
`test_a_phase_c_outputs_reproduced_byte_for_byte` compares it byte for byte. These notes record
changes made after the results and do not change any statistic, threshold, job or result file.

## 2026-12-11 — I/O-only edits to the analysis code (Windows compatibility)

- **What changed:** for Windows compatibility (non-UTF-8 locales and CRLF line endings, PR #16),
  branch `docs/setup-fixes`, commit **`2299cf9f12d860045dee14787616885001c974de`**. The only change
  in these files is extra keyword arguments on file reads and writes: `encoding="utf-8"`,
  `newline="\n"`, or pandas `lineterminator="\n"`.
  - `rl/real_plan_study/phase_c/analyze_phase_c.py`, `rl/real_plan_study/phase_c/supplement_phase_c.py`,
    `rl/real_plan_study/phase_c/pc_episode.py`, `rl/real_plan_study/phase_c/make_jobs.py`,
    `rl/cloud/phase_c_kaggle.py`, `rl/real_plan_study/rp_config.py`
  - tests: `rl/real_plan_study/phase_c/test_phase_c.py`
- **Analysis logic unchanged:** for each file above, the Python syntax tree at `2299cf9` equals the
  one at `3b2b28c` once the `encoding`, `newline` and `lineterminator` keywords are removed.
  (Simulation-side only, not analysis code: commit `ed715e8cab182e5338f7dbdb37ebc520b854191e` also
  makes `rl/real_plan_study/rp_env.py` and `rl/evaluation.py` run `rl/make_tram_routes.py` with UTF-8
  stdio, and makes that script read and write its timetable and route file as UTF-8.)
- **Evidence (macOS, 2026-12-11):**
  - `rl/real_plan_study/v3/test_analyze_v3.py::test_a_phase_c_outputs_reproduced_byte_for_byte`
    passes: `analyze_phase_c.py` + `supplement_phase_c.py` reproduce all 11 committed Phase C outputs
    (including `RESULTS_PHASE_C.md`) byte for byte.
  - `phase_c/make_jobs.py` reproduces the frozen `jobs.json`
    (`test_phase_c.py::test_make_jobs_reproduces_frozen_file`, run with `KAGGLE_RUNS` set to a checkout
    of `origin/kaggle-runs` at `129c676`).
  - The v3 analyzer, which reuses these functions, gave 14/14 byte-identical outputs on re-run (see
    `../v3_exploratory/V3_PLAN.md`, Addendum 3).

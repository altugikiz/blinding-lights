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

## 2026-12-12 — portability-only edits after the PR #20 Windows review

- **Why:** the Windows 11 review of PR #20 (Abdullah; `core.autocrlf=true`, SUMO from pip with only
  `SUMO_HOME` set) found three platform problems in the real-plan end-to-end test: SUMO was started
  as `sumo` from `PATH`; `sumo/v2s/tls_real_plan_uturn_sens.add.xml` and the generated demand file
  had CRLF on Windows, so their recorded sha256 changed; two manifest paths had backslashes.
- **What changed** (branch `docs/requirements-traceability`, commit **`d0de4f4`**):
  - SUMO binary: new `rl/sumo_bin.py` (`$SUMO_HOME/bin/sumo`, `sumo.exe` on Windows; `PATH` only if
    `SUMO_HOME` is unset), used by `rl/real_plan_study/rp_config.py` `sumo_cmd`,
    `replay/record_episode.py` `sumo_version`, `rl/analysis/audit_item6_trace.py`,
    `rl/real_plan_prep/capacity_run.py`, `rl/real_plan_prep/net_mapping.py`,
    `rl/analysis/test_event_log.py`. On the reference Mac `$SUMO_HOME/bin/sumo` and the `sumo` on
    `PATH` are the same binary (sha256 `14b68dae…`).
  - Line endings: `.gitattributes` gains `sumo/v2s/*.add.xml -text` and
    `sumo/v2s/osm.net.xml.gz -text`. `newline="\n"` (and `encoding="utf-8"` for the two replay JSON
    files) added on writes whose bytes are hashed: `rl/make_v2_demand.py`, `rl/real_plan_study/rp_demand.py`,
    `replay/record_realplan.py` (`metrics.json`, `manifest.json`), `rl/real_plan_study/rp_tune_select.py`
    (`frozen_baselines.yaml`), `rl/real_plan_study/v3/v3_tests.py` (`mac_smoke_v3.json`),
    `rl/cloud/make_reference.py`, `rl/cloud/phase_b_kaggle.py`, `rl/cloud/v3_kaggle.py`,
    `rl/cloud/phase_c_kaggle.py`. For each of these files except `record_realplan.py`, the Python syntax
    tree equals the one at `bb1f37d` once the `encoding`/`newline`/`lineterminator` keywords are removed.
  - Manifest paths: `replay/record_realplan.py` writes `tls_add_file` and `tram_file` with `as_posix()`.
  - Tests: `tests/test_portability.py` (new); the SUMO skip checks of `tests/test_e2e_realplan.py`,
    `tests/test_e2e_golden.py` and `tests/test_legacy_env_script.py` use the same resolver. No
    assertion of an existing test changed.
- **No statistic, threshold, job, result file, model or simulation input changed.** One side effect:
  `rl/make_v2_demand.py` is itself listed with its sha256 in `rl/results/final_audit/` (`977c9cd6…`
  at the audited commit); after this edit the file hashes to `dcf3a12d…`. Its output is unchanged
  (below). The final-audit records are not edited.
- **Evidence (macOS, 2026-12-12, before vs after, same commit `bb1f37d` plus the uncommitted edits):**
  - `python -m pytest -q`: 194 passed, 1 skipped before; 197 passed, 1 skipped after (194 + the 3
    new tests).
  - Golden: 821 / 20.65 / 8.73, PASS before and after.
  - Both real-plan demos re-recorded with `replay/record_realplan.py` into a temporary directory:
    every hashed input (jobs_v3 `33fd7c03…`, frozen_baselines `202bfc9d…`, net `535bf6e5…`, add-file
    `381b407d…`, tram `89002999…`, model eps_5107 `edd253f2…`) and the generated demand file
    (`91a315ac…`) have the same sha256; `events.csv` and `metrics.json` are byte-identical;
    `vehicles.csv.gz` / `signals.csv.gz` are byte-identical once the 4-byte gzip mtime is zeroed;
    `manifest.json` differs only in those two `.gz` sha256 values.
  - A fresh clone with `git -c core.autocrlf=true clone` checks out every hashed input as
    `i/lf w/lf` (`i/-text w/-text` for the network and the 16 model files) with the same sha256.
- **Windows re-run:** pending (Abdullah).

## 2026-12-13 — references to the shelved cloud option removed from `COMPUTE_ESTIMATE.md`

- `rl/results/real_plan_study/COMPUTE_ESTIMATE.md`: references to the shelved cloud option were removed from the title and the body (branch `docs/design-decisions`, PR #21). The title was shortened to "Compute estimate for the real-plan study"; in the body, the option's name was removed from the "platform checks" row and from the SUMO install note, one bullet that was only about that option was deleted, and one sentence about it was deleted from the following bullet. No measurement, number or other wording changed, and nothing was added. The file is not hashed or listed in any manifest, `rl/results/final_audit/`, these notes or a test; no statistic, threshold, job or result file changed.

# Phase C runner — Mac dry run (NOT FOR ANALYSIS)

2026-12-08, `rl/cloud/phase_c_kaggle.py` at code 01e7b65, Mac (Apple M4, AC power, `caffeinate
-dimsu`), push branch **`kaggle-dryrun-c`** (never `kaggle-runs`). Substitute evaluation seeds
**101, 102** (validation seeds) × windows 0809/1700 = 4 episodes per unit. **No evaluation seed
10001–10020 was simulated.** Models read from `kaggle-runs` @ 831acc1 (sha256 checked against
`jobs.json`). At most 4 parallel episode processes in total.

| check | result |
|---|---|
| unit tests (`test_phase_c.py`, 18 incl. synthetic analysis data) | **18 passed** (with `KAGGLE_RUNS` set: `make_jobs.py` reproduces the frozen `jobs.json` byte for byte) |
| Mac gate reference (`make_gate_reference.py`, ORIGINAL `rp_health` functions, design v2) | the 4 gate episodes (eps_4101 1x, eps_4102 3x, faithful_4101 3x, replica:3:20 1x; seed 101, 0809) are **field-by-field equal to the Kaggle health CSV @ 831acc1** |
| (a) CPU check without bypass (`--stage verify-only`) | **rejected** `Apple M4`; gate report pushed (`gates/gate_verify-only_lane0of1_20261208-081614.json`, pass false, failed_at cpu), exit rc 2, no episode |
| (b) gate against a TAMPERED reference (eps_4101 1x car_e3 153.9 → 153.8) | **FAIL** detected: 3/4 equal, diff `car_e3 ['153.8', '153.9']` reported; report pushed; exit rc 2 |
| gate with the Mac reference (every later session) | **PASS** 4/4 equal (8–13 s, 4 parallel); every report also records equality to the Kaggle health CSV: True |
| (c) select stage (`--dry-run-models eps_4101,eps_4102,faithful_4101`) | 40 validation episodes in 81.6 s; baselines' 8-episode means **equal `frozen_baselines.yaml`** (24.392 / 5.180 and 22.386 / 5.511, 0 gridlocks) → checks PASS; SELECTION.json / .md / select_episodes.csv / probe.csv / MANIFEST.json pushed. D10 probe re-run **not run in the dry run** (seed 1 100 005 ≥ 10000 is refused by the dry-run seed guard; recorded in SELECTION.json `probe_check`) |
| probe comparison logic (outside the runner; scratch script, `pc_episode` with the non-dry guard that whitelists the frozen probe seed) | probe re-runs of eps_4101 and faithful_4101 final models **equal the stored `collapse.csv` final rows** (all 14 compared fields) |
| (d) eval, 2 lanes concurrently (2 workers each), 8 units | lane 0: replica-3-20__main_1x, mp-headlink__main_2x, fixed__sens_1x, v1_faithful_4102__main_3x; lane 1: v2_eps_4101__main_1x, v2_faithful_4101__main_3x, v2_eps_4102__sens_3x, v1_eps_4101__sens_2x — **8/8 pushed** (episodes.csv, greens.csv.gz, MANIFEST.json each); one push needed a 2nd attempt (concurrent push → fetch-rebase-retry) |
| unit rows vs Kaggle health | `v2_eps_4101__main_1x` and `replica-3-20__main_1x` seed 101 / 0809 rows **equal** the health rows (every health field) |
| (e) rerun of lane 0 | gate PASS, **4/4 units skipped** ("complete (2 files verified)"), nothing re-run |
| (f) hard stop (`SESSION_T0` = now − 11.74 h, hard stop 15 min before 12 h) | running unit **killed and discarded**, nothing pushed for it; 0 orphan SUMO processes afterwards |
| (g) budget (`SESSION_T0` = now − 11.9 h) | unit **deferred** without starting |
| eval without a passed select stage | **refused** (rc 3) for a missing and for a failed `SELECTION.json` |
| `--dry-run-allow-cpu` / `--gate-reference` / other push branch without `--dry-run`; `--dry-run` to `kaggle-runs` | **refused** (pytest `test_runner_cli_refusals`) |
| seed guards | dry run: every seed ≥ 10000 raises (parent `Session` and each episode process); non-dry: seeds ≥ 10000 only from the frozen `jobs.json` (eval seeds + the D10 probe seed), `jobs.json` sha256 must equal the frozen hash (pytest) |
| files in the status dir (stands in for `/kaggle/working`) | 1–2 per session (`lane.log`, `progress.json`) |
| token | 0 occurrences in the work/status dirs, `.git/config`, the pushed branch files and its patches |
| analysis on the real dry-run output files (scratch jobs copy, 4 episodes per unit) | loads 8/8 units (manifest sha256 verified), writes all 11 outputs; RESULTS header "DRY/TEST DATA"; CPU check reported **False** (Apple M4) as it must |

Timing (Mac, 2 parallel per lane, 4 episodes per unit): units 12.1–14.1 s at 1x/2x and 16.1–18.1 s
at 3x, plus ≈ 3–20 s per unit for sync + commit + push.

The dry-run models' validation numbers in `kaggle-dryrun-c` (eps_4101 8/8, eps_4102 8/8,
faithful_4101 4/8 validation gridlocks; k = 0 in both arms of this 3-model subset) are a pipeline
check on the Mac, not a selection result.

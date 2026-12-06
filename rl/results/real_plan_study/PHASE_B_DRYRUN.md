# Phase B runner — Mac dry run (2026-12-06, NOT FOR ANALYSIS)

`rl/cloud/phase_b_kaggle.py --dry-run` on the reference Mac (AC power, `caffeinate -dimsu`, at
most 4 concurrent processes), pushing to branch **`kaggle-dryrun`** (commits 733b9f4 … 4e96bde,
on top of 0094dbc). Tiny runs: 3 000 steps, checkpoint every 1 000, seeds 4101–4104, 2 lanes. The
gate used the **Mac** smoke reference (`rl/cloud/reference/smoke_reference.json`). Auth used the
runner's `GITHUB_TOKEN` path, filled from `gh auth token` for the process only. The dry-run models
are meaningless (3 000 steps; all collapsed) and must not be analysed.

| check | how | result |
|---|---|---|
| sharding | `--lanes 2`, seeds 4101–4102 | lane 0 → eps_4101, eps_4102; lane 1 → faithful_4101, faithful_4102 (round-robin over the interleaved list); also verified offline for N = 1/2/3/5: every run assigned exactly once (N = 3 → 11/11/10) |
| determinism gate | both lanes, 2 concurrent smoke runs each (4 processes) | **PASS** on both lanes: g1 = g2 (5 hashes, 27 log rows) and both = Mac reference; 320 s. This also confirms that the final trainer code (arm option, logs, resume fix) reproduces Phase A |
| concurrent pushes | both lanes pushed gates, runs and status at the same time | all landed; retries visible (lane 1 gate at attempt 2, eps_4102 at attempt 3); 16 commits, no conflict |
| per-run push | contents of `phase_b/<run>/` | 10 files each: ck_*.zip, final.zip, train_log.csv, action_log.csv, collapse.csv, train_stdout.log.gz, summary.json, MANIFEST.json. 0 replay/resume/pkl files on the branch |
| re-invocation skips | lane 0 run again | "eps_4101: complete (9 files verified), skipped" (MANIFEST sha256 verified), "nothing to do", status pushed |
| session-budget stop | lane 0, seeds 4101–4103, `SESSION_T0` = now − 11.3 h | "budget: elapsed 11.30 h + expected 0.07 h + margin 0.75 h ≥ 12.0 h; not starting 1 run(s)" → eps_4103 deferred; a later normal invocation ran and pushed it |
| hard stop | lane 1, `SESSION_T0` = now − 11.6 h, margin 0, hard stop 23.5 min | faithful_4104 started, killed at 11.61 h, discarded, **not pushed**; status lists it under `discarded` |
| health stage | `--stage health`, seeds 4101–4102 (4 runs) | 42 episodes (4 × 6 + 18 baselines), TRAINING_HEALTH.md + CSVs pushed; first attempt exposed a typo (fixed) |
| token | `grep -F` of the token (never printed) in dry-run scratch, repo working tree, `.git/config`, all blobs of `kaggle-dryrun` | **0** hits everywhere; `.git/config` remote URL has no credentials |
| file counts | status dir per invocation (stands in for `/kaggle/working`) | 1–2 files (progress.json, lane.log); all scratch was under `--work` |
| commit identity | `git log` of the dry-run commits | author/committer = the repository owner; no co-author or tool trailer lines |

Bugs found and fixed during the dry run: localised git error text broke the "branch does not
exist" detection (now `ls-remote` + `LC_ALL=C`); health child read the wrong argument name;
`summary.json` `steps_per_s` used the last episode's timestep instead of the run length.

Not tested on the Mac: the real 12 h session, Kaggle's own file limits, three concurrent Kaggle
sessions, and the gate against the **Kaggle** reference (it runs at the start of every Kaggle
lane).

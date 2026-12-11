# Phase B v2 runner — Mac dry run (NOT FOR ANALYSIS)

2026-12-07, `rl/cloud/phase_b_kaggle.py --design v2` at code ccdba0f, Mac (Apple M4, AC power),
push branch **`kaggle-dryrun-v2`** (never `kaggle-runs`). Tiny protocol: seeds 4101 only, 2 lanes,
3 000 steps, checkpoint 1 000. Commands as in `rl/cloud/README.md` "Dry run (Mac, v2)".

| check | result |
|---|---|
| CPU check without bypass (lane 0) | **rejected** `Apple M4` ≠ `Intel(R) Xeon(R) CPU @ 2.20GHz`; pushed `phase_b_v2/gates/gate_lane0of2_20261207-092753.json` (pass false, CPU recorded), exit rc 2, no training |
| `--dry-run-allow-cpu` without `--dry-run` | refused ("--dry-run-allow-cpu is refused without --dry-run") |
| lane 0/2 with bypass | CPU check recorded as BYPASSED; v2 gate PASS (two concurrent v2 smoke runs identical; reference **created by this gate** and pushed as `rl/cloud/reference/kaggle_smoke_reference_v2.json`, CPU and smoke args recorded, 26 log rows); run eps_4101 trained, collapse-probed (v2 mask, executed-action rule) and pushed (73be594 gate, 48e8847 run) |
| lane 1/2 with bypass | v2 gate PASS **against the reference created by lane 0** (hashes and logs equal); run faithful_4101 pushed (d47d6ce, ecfadae) |
| run summary (`summary.json`) | v2 fields present: design, collapse rule (executed), exec top share 0.844 (raw 1.0 → raw rule would flag collapse, executed rule does not), training gridlock rate, backlog, max-red firings, terminated_deadlock 0, CPU check; 61.5 steps/s |
| v2 health stage (`--stage health`, 30 episodes, 3 workers) | CPU recorded (bypassed); TRAINING_HEALTH.md / health_episodes.csv / health_models.csv pushed (6362192); baseline means equal the v1 Kaggle health values (26.46 / 37.27 / 70.80) and shadow counts equal the invariance test (replica 15/6, MP 50/38, fixed 861/683) |

The dry-run reference on `kaggle-dryrun-v2` is a Mac reference and is not used on Kaggle:
`kaggle-runs` has no v2 reference, so the first Intel gate there creates it. The 3 000-step dry-run
models are untrained (4/6 health gridlocks each); not results.

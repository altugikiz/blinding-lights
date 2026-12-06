# rl/cloud — running the real-plan study on a Kaggle CPU notebook

Purpose: before Phase B runs on Kaggle instead of the reference Mac, check that Kaggle reproduces
the Phase A outputs (platform equivalence). Nothing here changes study code, frozen parameters,
demand files or results; evaluation seeds 10001–10020 are never used (only validation seeds
101/102 and the Phase A smoke training seed 4101).

| file | what |
|---|---|
| `kaggle_bootstrap.sh` | idempotent setup: uv, CPython 3.12.12, venv `/kaggle/temp/venv`, `rl/requirements-lock.txt` pinned (`--no-deps`), torch 2.14.0 from the PyTorch CPU index, eclipse-sumo 1.27.1; exits non-zero on any version mismatch with the lock |
| `platform_check.py` | the check (one command, resumable, `--push`) |
| `make_reference.py` | writes `reference/` on the Mac (already run; do not re-run elsewhere) |
| `reference/` | Mac references: `golden_full.json` (all golden-episode fields), `smoke_reference.json` (policy-parameter sha256 of smoke run_A ck_2500/5000/7500/10000 + final), `smoke_params.npz` (same parameters, to size a drift), `train_log.csv` (committed run_A log), `MANIFEST.json` (sha256 of every committed comparison file) |

Committed comparison material (used in place, not copied):
`rl/results/real_plan_study/verify/batch_w4/` (20 verification episodes: metrics `<tag>.csv` +
green intervals `<tag>_greens.csv`), `rl/results/real_plan_study/tuning/selection/` (112 selection
episodes, same layout), `rl/results/real_plan_study/frozen_baselines.yaml`.

## Kaggle notebook cell

Add the secret `GITHUB_TOKEN` (fine-grained, Contents read/write on this repo) under
Add-ons → Secrets, turn internet on, then run (interactive or "Save Version" batch):

```python
import os, subprocess
from kaggle_secrets import UserSecretsClient
os.environ['GITHUB_TOKEN'] = UserSecretsClient().get_secret('GITHUB_TOKEN')
subprocess.run('cd /kaggle/temp && rm -rf blinding-lights && git clone -q --branch real-plan-study https://x-access-token:$GITHUB_TOKEN@github.com/altugikiz/blinding-lights.git && cd blinding-lights && git remote set-url origin https://github.com/altugikiz/blinding-lights.git && bash rl/cloud/kaggle_bootstrap.sh && MAX_WORKERS=4 /kaggle/temp/venv/bin/python rl/cloud/platform_check.py --push', shell=True, check=True)
```

The token is expanded by the shell only inside the clone URL; `set-url` removes it from
`.git/config` immediately. `--push` authenticates through a credential helper that reads
`$GITHUB_TOKEN` from the environment at run time, so the token is never printed, logged, written to
a file or stored in `.git/config`.

Outputs: `/kaggle/working/platform_check/` (10 files) and, with `--push`, the same files committed
to branch `kaggle-runs` under `rl/results/platform_check/kaggle/` (branch created from the checked-out
HEAD if it does not exist). Commit author defaults to the repository owner's identity embedded in
`platform_check.py`; override with `GIT_AUTHOR_NAME` / `GIT_AUTHOR_EMAIL`.

Options: `--out` (`$OUT`, default `/kaggle/working/platform_check`), `--scratch` (`$SCRATCH`,
default `/kaggle/temp/pc_scratch`), `--max-workers` (`$MAX_WORKERS`, default 4, max 4),
`--sumo-home` (non-Kaggle runs; otherwise the venv's eclipse-sumo, then `$SUMO_HOME`).
Re-running skips every section whose `<section>.json` exists in `--out`.

Mac self-test (reference platform):

```bash
source rl/venv/bin/activate
caffeinate -dimsu env MAX_WORKERS=4 python rl/cloud/platform_check.py \
  --out /tmp/pc_mac/out --scratch /tmp/pc_mac/scratch --sumo-home "$SUMO_HOME"
```

## What the check runs

1. **golden** — `python evaluation.py` (golden_check force) and every scalar field of the golden
   episode vs `reference/golden_full.json`.
2. **verify** — the 20 verification episodes through the unchanged `rp_batch.py`; every metric
   column compared (exact-match count, max absolute / relative difference), green-interval files
   byte-exact; also re-generates the 15 committed main demand files and compares them byte-exact.
3. **selection** — the 112 tuning-selection episodes, same comparisons, plus the unchanged
   `rp_tune_select.py` rule applied to the new rows: are the frozen picks and the yaml values the
   same?
4. **smoke** — the exact Phase A smoke command (`rp_train.py --seed 4101 --steps 10000
   --ckpt-interval 2500`, fresh run): train_log.csv row by row excluding `wall_s`; policy-parameter
   sha256 at 2 500 / 5 000 / 7 500 / 10 000 and of `final.zip`.
5. **timing** — s per evaluation episode at 1 worker and at 2/3/4 workers (12 episodes
   rl_random/mp:full × 1x/2x/3x × seeds 101/102); training steps/s at 1 worker (section 4) and at
   the best worker count (that many concurrent copies of the smoke command, hash-checked too);
   projections for Phase B training (32 runs × 200 000 steps, pre-registered length; also 16
   runs) and for the training-health check (32 × 2 × 3 + 18 = 210 episodes), on 1 and on 3
   parallel sessions. The 32-run figures depend on Amendment 2 (two arms, eps and faithful, × 16
   seeds), approved and to be committed as the first step of Phase B; 16 runs is the committed
   pre-registration (Amendment 1 a).

## Verdicts and what they mean for Phase B

| verdict | meaning | Phase B |
|---|---|---|
| **IDENTICAL** | everything exact: golden fields, all metric files and green files, demand files, frozen selection, smoke log (excl. wall-clock) and all model hashes | may run on Kaggle |
| **NUMERIC_DRIFT** | only tiny float differences: integer columns, strings and every green file exact; float metric columns within abs 0.01 (one unit of the stored rounding) or rel 1e-6; frozen selection unchanged; golden values equal at stored precision; smoke log integer fields exact, float fields within the fixed relative tolerances, parameters within 1e-5 | may run on Kaggle; report the drift with the results |
| **DIFFERENT** | anything else (a different green sequence, count, gridlock flag, selection, training trajectory or model) | **stop and decide** before any Phase B run on Kaggle |

Each section also has its own verdict. The tolerances are fixed in `platform_check.py` and were
set before any non-Mac run.

## Reading the outputs

- `platform_check.md` — one table (verdict + key facts per section), measured timings, projections.
- `platform_check.json` — `verdict`, `sections` (per-section verdicts), `env` (CPU, OS, Python,
  package and SUMO versions, git HEAD), `results` (everything below), `tolerances`.
- `golden.json`, `verify.json`, `selection.json`, `smoke.json`, `timing.json` — per section:
  `mismatching_columns` (per column: n, exact, max_abs, max_rel, kind), `greens_files_different`,
  `frozen_selection`, `first_differing_row` of the training log, `hashes` (ref/new/equal),
  `params_max_abs_diff`, timings. These files are also the resume markers.
- `env.json` — the machine and versions at the first start.
- `episodes.tar.gz` — every re-run episode CSV and green file, the training logs and the golden
  fields, for a closer look at any difference. `logs.tar.gz` — console logs.

Projections are **estimates**. Training throughput comes from a 10 000-step smoke run (early,
untrained policy); Phase A measured mean 357.5 steps per episode at that stage, against 604 under
fixed time, so later throughput may differ. Evaluation throughput comes from 12 episodes.

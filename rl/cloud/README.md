# rl/cloud — running the real-plan study on a Kaggle CPU notebook

Purpose: before Phase B runs on Kaggle instead of the reference Mac, check that Kaggle reproduces
the Phase A outputs (platform equivalence); then run Phase B there (`phase_b_kaggle.py`, section
"Phase B on Kaggle"). Nothing here changes study code, frozen parameters, demand files or
results; evaluation seeds 10001–10020 are never used (only validation seeds 101/102, the Phase A
smoke training seed 4101, the training seeds 4101–4116 and the collapse-probe seed 1 100 005).

| file | what |
|---|---|
| `kaggle_bootstrap.sh` | idempotent setup: uv, CPython 3.12.12, venv `/kaggle/temp/venv`, `rl/requirements-lock.txt` pinned (`--no-deps`), torch 2.14.0 from the PyTorch CPU index, eclipse-sumo 1.27.1; exits non-zero on any version mismatch with the lock |
| `platform_check.py` | the check (one command, resumable, `--push`) |
| `make_reference.py` | writes `reference/` on the Mac (already run; do not re-run elsewhere) |
| `phase_b_kaggle.py` | Phase B runner: sharded, resumable training lanes + training-health check (section "Phase B on Kaggle" below) |
| `v3_kaggle.py` | v3 EXPLORATORY runner (PREREGISTRATION Amendment 5): stages `v3train` / `v3eval` / `verify-only` (section "v3 exploratory on Kaggle" below) |
| `KAGGLE_DETERMINISM.md` | Kaggle self-determinism analysis of the platform check (SELF_DETERMINISTIC) |
| `reference/` | Mac references: `golden_full.json` (all golden-episode fields), `smoke_reference.json` (policy-parameter sha256 of smoke run_A ck_2500/5000/7500/10000 + final), `smoke_params.npz` (same parameters, to size a drift), `train_log.csv` (committed run_A log), `MANIFEST.json` (sha256 of every committed comparison file); `kaggle_smoke_reference.json` = the Kaggle smoke run of eb9096e (hashes + log rows), the Phase B gate reference |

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
subprocess.run('mkdir -p /kaggle/temp && cd /kaggle/temp && rm -rf blinding-lights && git clone -q --branch real-plan-study https://x-access-token:$GITHUB_TOKEN@github.com/altugikiz/blinding-lights.git && cd blinding-lights && git remote set-url origin https://github.com/altugikiz/blinding-lights.git && bash rl/cloud/kaggle_bootstrap.sh && MAX_WORKERS=4 /kaggle/temp/venv/bin/python rl/cloud/platform_check.py --push', shell=True, check=True)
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

## Phase B on Kaggle (`phase_b_kaggle.py`)

Pre-registered by PREREGISTRATION Amendments 2 and 3: 32 trainings = arms {eps, faithful} ×
seeds 4101–4116, 200 000 steps each, checkpoint every 10 000, all on Kaggle. Determinism:
`KAGGLE_DETERMINISM.md`. Results go to branch **`kaggle-runs`** under
`rl/results/real_plan_study/phase_b/` (never to `real-plan-study`).

What one lane session does:
1. Clones `real-plan-study`, bootstraps the venv (`kaggle_bootstrap.sh`).
2. Checks out `kaggle-runs` in a detached worktree and skips every run of this lane whose
   `MANIFEST.json` sha256 values verify.
3. **Determinism gate**: the Phase A smoke command twice concurrently; both must match each other
   and `reference/kaggle_smoke_reference.json` (log rows excl. wall-clock, 5 policy-parameter
   hashes). On failure: pushes `phase_b/gates/gate_lane…json` and stops without training.
4. Runs its share of the work list (round-robin: run i goes to lane i mod N), 4 at a time. A run
   starts only if elapsed + expected run time + 45 min margin < 12 h (elapsed from `SESSION_T0`,
   set in the cell's first line; expected time measured live, prior 3.52 h). A hard stop 20 min
   before 12 h kills and discards unfinished runs.
5. Each finished run (training + D10 collapse probe on every checkpoint) is pushed as one commit:
   `phase_b/<arm>_<seed>/` = `ck_*_steps.zip` (20) + `final.zip`, `train_log.csv`,
   `action_log.csv`, `collapse.csv`, `train_stdout.log.gz`, `summary.json` (invalid actions,
   exploration count, PT choices, force firings, collapse, wall-clock, platform) and
   `MANIFEST.json` (sha256). No replay buffer or resume state is ever pushed. An unfinished run is
   re-run from scratch in a later session.
6. Pushes `phase_b/lanes/lane<k>of<N>_<time>.json` (assigned / skipped / completed / deferred /
   failed). Push = fetch–rebase–retry (5 attempts), so lanes never conflict.

Scratch lives in `/kaggle/temp/phase_b`; `/kaggle/working/phase_b_lane<k>/` holds only
`progress.json` and `lane.log` (2 files). The token is only read by a git credential helper at
run time (never in a URL, file, log or `.git/config`).

### Notebook cell — 1 lane (N = 1; 32 runs, 3 sessions of ≤ 12 h)

Secrets: `GITHUB_TOKEN` (fine-grained, Contents read/write on this repo); internet on; run as
"Save Version" (batch). Re-run the same cell in a new session to continue.

```python
import os, time, subprocess
os.environ['SESSION_T0'] = str(time.time())
from kaggle_secrets import UserSecretsClient
os.environ['GITHUB_TOKEN'] = UserSecretsClient().get_secret('GITHUB_TOKEN')
LANE, LANES = 0, 1
cmd = r'''set -e
mkdir -p /kaggle/temp
cd /kaggle/temp && rm -rf blinding-lights
git -c credential.helper='!f() { echo username=x-access-token; echo "password=$GITHUB_TOKEN"; }; f' clone -q --branch real-plan-study https://github.com/altugikiz/blinding-lights.git
cd blinding-lights
bash rl/cloud/kaggle_bootstrap.sh
/kaggle/temp/venv/bin/python rl/cloud/phase_b_kaggle.py --lane $LANE --lanes $LANES
'''
subprocess.run(['bash', '-c', cmd], check=True, env=dict(os.environ, LANE=str(LANE), LANES=str(LANES)))
```

### Notebook cells — 3 lanes (N = 3; ≈ 10.5 h, one session each)

Three notebooks (or three versions), started together; identical to the cell above except the
`LANE` line:

```python
LANE, LANES = 0, 3      # notebook 1
LANE, LANES = 1, 3      # notebook 2
LANE, LANES = 2, 3      # notebook 3
```

Lane 0 runs eps_4101, eps_4102 (index 3), …; with N = 3 the lanes get 11 / 11 / 10 runs. Any
N ≥ 1 works; a lane may be re-run any number of times (completed runs are skipped). Whether
Kaggle lets three CPU sessions of one account run concurrently is not verified here.

### Training-health check (after all 32 runs are on `kaggle-runs`)

Same cell with the last line replaced by
`/kaggle/temp/venv/bin/python rl/cloud/phase_b_kaggle.py --stage health` (210 episodes,
≈ 0.3 h). Pushes `phase_b/health/TRAINING_HEALTH.md`, `health_episodes.csv`,
`health_models.csv`. Diagnostic only (Amendment 2 d).

### Progress

- In the notebook: the log lines (`start …`, `done …`, `pushed …`, `budget: …`) and
  `/kaggle/working/phase_b_lane<k>/progress.json` (assigned, completed, deferred, live
  `progress` = timesteps per running run, elapsed hours).
- On GitHub / locally:
  `git fetch origin kaggle-runs && git ls-tree --name-only origin/kaggle-runs rl/results/real_plan_study/phase_b/`
  lists completed runs (`eps_4101`, …), `gates/` and `lanes/`; each run's `summary.json` has its
  numbers. 32 run directories = training done.

### Dry run (Mac)

```bash
caffeinate -dimsu env GITHUB_TOKEN="$(gh auth token)" rl/venv/bin/python rl/cloud/phase_b_kaggle.py \
  --dry-run --push-branch kaggle-dryrun --lane 0 --lanes 2 --seeds 4101,4102 --steps 3000 \
  --ckpt-interval 1000 --work /tmp/pb_dry/lane0 --status-dir /tmp/pb_dry/status0 \
  --gate-reference rl/cloud/reference/smoke_reference.json --sumo-home "$SUMO_HOME" --poll-s 5
```

(`--gate-reference` = the Mac smoke reference; `--gate skip`, `--prior-run-h` and `--budget-h`
are for testing.) Results of the Mac dry run: `rl/results/real_plan_study/PHASE_B_DRYRUN.md`.

## Phase B v2 on Kaggle (`phase_b_kaggle.py --design v2`)

PREREGISTRATION Amendment 4 + corrigendum: the same 32 runs (arms {eps, faithful} × seeds
4101–4116, 200 000 steps) with `rp_train.py --design v2` (max-red guarantee in the RL mask, v2
observation and reward; deadlock termination withdrawn, off). Results go to `kaggle-runs` under
`rl/results/real_plan_study/phase_b_v2/` (v1 `phase_b/` is never touched).

Differences from v1, per lane session:
1. **CPU first.** Before the gate it reads `/proc/cpuinfo` "model name". Anything other than
   `Intel(R) Xeon(R) CPU @ 2.20GHz` → pushes `phase_b_v2/gates/gate_lane…json` (with the CPU) and
   exits with rc 2, **no training**. Restart the session to get another machine.
2. **v2 gate:** the v2 smoke command (`--design v2 --arm eps --seed 4101 --steps 10000
   --ckpt-interval 2500`) twice concurrently; both identical to each other and to
   `rl/cloud/reference/kaggle_smoke_reference_v2.json` on `kaggle-runs`. **The first passing Intel
   gate creates and pushes that reference** (with the CPU recorded); later lanes must match it.
   Start lane 0 first and wait for its gate push (~15–20 min) before starting lanes 1 and 2, so that
   they compare against the same reference instead of each creating one.
3. D10 collapse probe per checkpoint under the v2 mask; collapse = executed-action share ≥ 95 %
   (corrigendum 2), raw share kept. `summary.json` adds the training gridlock rate (all / last
   quarter), mean backlog at episode end, max-red firings, executed action counts, the CPU check.

### Notebook cells — 3 lanes (v2)

Secrets: `GITHUB_TOKEN`; internet on; "Save Version" (batch). One notebook per lane; only the
`LANE` line differs (`0`, `1`, `2`).

```python
import os, time, subprocess
os.environ['SESSION_T0'] = str(time.time())
from kaggle_secrets import UserSecretsClient
os.environ['GITHUB_TOKEN'] = UserSecretsClient().get_secret('GITHUB_TOKEN')
LANE, LANES = 0, 3      # notebook 1; use 1 and 2 in notebooks 2 and 3
cmd = r'''set -e
mkdir -p /kaggle/temp
grep -m1 "model name" /proc/cpuinfo
cd /kaggle/temp && rm -rf blinding-lights
git -c credential.helper='!f() { echo username=x-access-token; echo "password=$GITHUB_TOKEN"; }; f' clone -q --branch real-plan-study https://github.com/altugikiz/blinding-lights.git
cd blinding-lights
bash rl/cloud/kaggle_bootstrap.sh
/kaggle/temp/venv/bin/python rl/cloud/phase_b_kaggle.py --design v2 --lane $LANE --lanes $LANES
'''
subprocess.run(['bash', '-c', cmd], check=True, env=dict(os.environ, LANE=str(LANE), LANES=str(LANES)))
```

A lane whose CPU check fails exits non-zero (the cell raises); re-run it as a new version.

### Notebook cell — v2 training-health check (after all 32 v2 runs are on `kaggle-runs`)

```python
import os, time, subprocess
os.environ['SESSION_T0'] = str(time.time())
from kaggle_secrets import UserSecretsClient
os.environ['GITHUB_TOKEN'] = UserSecretsClient().get_secret('GITHUB_TOKEN')
cmd = r'''set -e
mkdir -p /kaggle/temp
grep -m1 "model name" /proc/cpuinfo
cd /kaggle/temp && rm -rf blinding-lights
git -c credential.helper='!f() { echo username=x-access-token; echo "password=$GITHUB_TOKEN"; }; f' clone -q --branch real-plan-study https://github.com/altugikiz/blinding-lights.git
cd blinding-lights
bash rl/cloud/kaggle_bootstrap.sh
/kaggle/temp/venv/bin/python rl/cloud/phase_b_kaggle.py --design v2 --stage health
'''
subprocess.run(['bash', '-c', cmd], check=True, env=dict(os.environ))
```

It checks the CPU first (a mismatch pushes `phase_b_v2/health/cpu_reject_<time>.json` and stops), then
runs 210 episodes (≈ 0.3 h) and pushes `phase_b_v2/health/TRAINING_HEALTH.md`,
`health_episodes.csv`, `health_models.csv` (CPU recorded in the report). Diagnostic only.

### Dry run (Mac, v2)

```bash
caffeinate -dimsu env GITHUB_TOKEN="$(gh auth token)" rl/venv/bin/python rl/cloud/phase_b_kaggle.py \
  --design v2 --dry-run --dry-run-allow-cpu --push-branch kaggle-dryrun-v2 --lane 0 --lanes 2 \
  --seeds 4101 --steps 3000 --ckpt-interval 1000 --work /tmp/pb_dry_v2/lane0 \
  --status-dir /tmp/pb_dry_v2/status0 --sumo-home "$SUMO_HOME" --poll-s 5
```

`--dry-run-allow-cpu` is refused without `--dry-run`. Results: `PHASE_B_DRYRUN_V2.md`.

## Phase C on Kaggle (`phase_c_kaggle.py`)

Plan: `rl/results/real_plan_study/phase_c/PHASE_C_PLAN.md` (commit f0cd37a); frozen job list
`rl/results/real_plan_study/phase_c/jobs.json` (402 units = 67 controllers × {main, sens} × {1x, 2x,
3x}; each unit = 40 episodes on evaluation seeds 10001–10020 × windows 0809/1700; 16 080 episodes).
Models are read from `kaggle-runs` (sha256 checked against `jobs.json`); outputs go to `kaggle-runs`
under `rl/results/real_plan_study/phase_c/{gates,select,units,lanes}/`.

Every session first checks the CPU (`Intel(R) Xeon(R) CPU @ 2.20GHz`, else a gate report is pushed
and the session exits rc 2 — restart it) and then re-runs 4 v2 health episodes, which must equal
`phase_b_v2/health/health_episodes.csv` @ 831acc1 field by field (else report + rc 2).

**Order:** (1) the select stage, one session, until `phase_c/select/SELECTION.json` is pushed with
`"pass": true` (≈ 0.5 h); (2) the 3 eval lanes. An eval session refuses to start without a passed
select stage. A lane whose 12 h budget runs out defers its remaining units: re-run the same lane
notebook as a new version; completed units are skipped (manifest sha256 verified).

### Notebook cell — select stage (run first, once)

Secrets: `GITHUB_TOKEN`; internet on; "Save Version" (batch).

```python
import os, time, subprocess
os.environ['SESSION_T0'] = str(time.time())
from kaggle_secrets import UserSecretsClient
os.environ['GITHUB_TOKEN'] = UserSecretsClient().get_secret('GITHUB_TOKEN')
cmd = r'''set -e
mkdir -p /kaggle/temp
grep -m1 "model name" /proc/cpuinfo
cd /kaggle/temp && rm -rf blinding-lights
git -c credential.helper='!f() { echo username=x-access-token; echo "password=$GITHUB_TOKEN"; }; f' clone -q --branch real-plan-study https://github.com/altugikiz/blinding-lights.git
cd blinding-lights
bash rl/cloud/kaggle_bootstrap.sh
MAX_WORKERS=4 /kaggle/temp/venv/bin/python rl/cloud/phase_c_kaggle.py --stage select
'''
subprocess.run(['bash', '-c', cmd], check=True, env=dict(os.environ))
```

### Notebook cells — 3 eval lanes (after SELECTION.json is on `kaggle-runs`)

One notebook per lane; only the `LANE` line differs (`0`, `1`, `2`). The lanes can start together.

```python
import os, time, subprocess
os.environ['SESSION_T0'] = str(time.time())
from kaggle_secrets import UserSecretsClient
os.environ['GITHUB_TOKEN'] = UserSecretsClient().get_secret('GITHUB_TOKEN')
LANE, LANES = 0, 3      # notebook 1; use 1 and 2 in notebooks 2 and 3
cmd = r'''set -e
mkdir -p /kaggle/temp
grep -m1 "model name" /proc/cpuinfo
cd /kaggle/temp && rm -rf blinding-lights
git -c credential.helper='!f() { echo username=x-access-token; echo "password=$GITHUB_TOKEN"; }; f' clone -q --branch real-plan-study https://github.com/altugikiz/blinding-lights.git
cd blinding-lights
bash rl/cloud/kaggle_bootstrap.sh
MAX_WORKERS=4 /kaggle/temp/venv/bin/python rl/cloud/phase_c_kaggle.py --stage eval --lane $LANE --lanes $LANES
'''
subprocess.run(['bash', '-c', cmd], check=True, env=dict(os.environ, LANE=str(LANE), LANES=str(LANES)))
```

`--stage verify-only` runs the gate alone (same cell, replace the last command line).
Progress: `/kaggle/working/phase_c_<stage>_lane<k>/{lane.log, progress.json}` (2 files) and the
pushed `phase_c/units/<unit>/MANIFEST.json` / `phase_c/lanes/*.json` on `kaggle-runs`.

### Dry run (Mac; validation seeds only)

```bash
# gate reference reproduced on this machine by the ORIGINAL rp_health functions
rl/venv/bin/python rl/real_plan_study/phase_c/make_gate_reference.py --kaggle-health <health_episodes.csv @831acc1> \
  --models <kaggle-runs checkout>/rl/results/real_plan_study --work /tmp/pc_dry/ref --out /tmp/pc_dry/gate_ref_mac.csv
caffeinate -dimsu env GITHUB_TOKEN="$(gh auth token)" MAX_WORKERS=2 rl/venv/bin/python rl/cloud/phase_c_kaggle.py \
  --stage eval --dry-run --dry-run-allow-cpu --gate-reference /tmp/pc_dry/gate_ref_mac.csv \
  --push-branch kaggle-dryrun-c --dry-run-seeds 101,102 --dry-run-units <u1,u2,...> --lane 0 --lanes 2 \
  --work /tmp/pc_dry/lane0 --status-dir /tmp/pc_dry/status0 --sumo-home "$SUMO_HOME"
```

`--dry-run-seeds` must be < 10000 (any seed ≥ 10000 raises, also inside every episode process), so
the dry-run select stage skips the D10 probe re-run (seed 1 100 005). Results:
`rl/results/real_plan_study/phase_c/PHASE_C_DRYRUN.md`.

## v3 exploratory on Kaggle (`v3_kaggle.py`)

**EXPLORATORY, not confirmatory** (PREREGISTRATION Amendment 5; plan
`rl/results/real_plan_study/v3_exploratory/V3_PLAN.md`). One change vs v2: a max-red forced green is
actuated with the replica's extension rule. Work list = the frozen
`rl/results/real_plan_study/v3_exploratory/jobs_v3.json` (sha256 in V3_PLAN.md and
`v3_episode.FROZEN_JOBS_V3_SHA256`): 16 training runs (eps arm, seeds 5101–5116, 200 000 steps), then
180 evaluation units (6 624 episodes; seeds 20001–20020 × 0809/1700, plus validation seeds 101/102).
Results go to `kaggle-runs` under `rl/results/real_plan_study/v3_exploratory/`. The Phase C evaluation
seeds 10001–10020 are refused.

Every session first checks the CPU (`Intel(R) Xeon(R) CPU @ 2.20GHz`, else gate report + rc 2: restart
the session), then re-runs 4 gate episodes on validation seed 101, which must equal
`rl/cloud/reference/v3/gate_episodes_mac.csv` (2 of them also equal the Kaggle health CSV @831acc1; 2
drive Phase B v2 models in v3 mode). `v3train` additionally runs the v3 smoke command twice: identical to
each other, to `rl/cloud/reference/kaggle_smoke_reference_v3.json` on `kaggle-runs` (**created by lane
0's first passing gate**; lanes 1–2 wait up to 45 min for it, so all three notebooks can start together),
and in their warm-up rows (≤ 1 000 steps) to the Mac reference `rl/cloud/reference/v3/mac_smoke_v3.json`.
Kaggle training is not bit-identical to the Mac after the first gradient update (KAGGLE_DETERMINISM.md),
so the Mac file cannot serve as the full training reference.

**Order:** (1) `v3train` on 3 lanes (one session each, ≈ 7.5 h); (2) when all 16 runs are on
`kaggle-runs`, `v3eval` on 3 lanes (one session each, ≈ 4.5 h). `v3eval` refuses to start until the 16
runs are complete, and freezes their hashes in `v3_exploratory/eval/MODELS.json` the first time it runs.
A lane that runs out of its 12 h budget (30 min margin) defers the rest: re-run the same notebook as a new
version; complete runs/units are skipped (MANIFEST sha256 verified).

### Notebook cells — v3train, 3 lanes

Secrets: `GITHUB_TOKEN`; internet on; "Save Version" (batch). One notebook per lane; only the `LANE` line
differs.

```python
import os, time, subprocess
os.environ['SESSION_T0'] = str(time.time())
from kaggle_secrets import UserSecretsClient
os.environ['GITHUB_TOKEN'] = UserSecretsClient().get_secret('GITHUB_TOKEN')
LANE, LANES = 0, 3      # notebook 1; use 1 and 2 in notebooks 2 and 3
cmd = r'''set -e
mkdir -p /kaggle/temp
grep -m1 "model name" /proc/cpuinfo
cd /kaggle/temp && rm -rf blinding-lights
git -c credential.helper='!f() { echo username=x-access-token; echo "password=$GITHUB_TOKEN"; }; f' clone -q --branch real-plan-study https://github.com/altugikiz/blinding-lights.git
cd blinding-lights
bash rl/cloud/kaggle_bootstrap.sh
MAX_WORKERS=4 /kaggle/temp/venv/bin/python rl/cloud/v3_kaggle.py --stage v3train --lane $LANE --lanes $LANES
'''
subprocess.run(['bash', '-c', cmd], check=True, env=dict(os.environ, LANE=str(LANE), LANES=str(LANES)))
```

### Notebook cells — v3eval, 3 lanes (after the 16 runs are on `kaggle-runs`)

```python
import os, time, subprocess
os.environ['SESSION_T0'] = str(time.time())
from kaggle_secrets import UserSecretsClient
os.environ['GITHUB_TOKEN'] = UserSecretsClient().get_secret('GITHUB_TOKEN')
LANE, LANES = 0, 3      # notebook 1; use 1 and 2 in notebooks 2 and 3
cmd = r'''set -e
mkdir -p /kaggle/temp
grep -m1 "model name" /proc/cpuinfo
cd /kaggle/temp && rm -rf blinding-lights
git -c credential.helper='!f() { echo username=x-access-token; echo "password=$GITHUB_TOKEN"; }; f' clone -q --branch real-plan-study https://github.com/altugikiz/blinding-lights.git
cd blinding-lights
bash rl/cloud/kaggle_bootstrap.sh
MAX_WORKERS=4 /kaggle/temp/venv/bin/python rl/cloud/v3_kaggle.py --stage v3eval --lane $LANE --lanes $LANES
'''
subprocess.run(['bash', '-c', cmd], check=True, env=dict(os.environ, LANE=str(LANE), LANES=str(LANES)))
```

`--stage verify-only` runs the CPU check and the 4 gate episodes only (same cell, replace the last line;
`LANE`/`LANES` unused). Progress: `/kaggle/working/v3_<stage>_lane<k>/{lane.log, progress.json}` and the
pushed `v3_exploratory/{gates,lanes}/*.json` on `kaggle-runs`.

### Dry run (Mac; local bare remote, validation seeds only)

See `rl/results/real_plan_study/v3_exploratory/V3_DRYRUN.md` for the exact commands (a local bare
repository stands in for GitHub, so nothing is pushed anywhere).

# v3 Kaggle runner — Mac dry run (NOT FOR ANALYSIS)

Date 2026-12-09, reference Mac (Apple M4; the CPU check was bypassed with `--dry-run-allow-cpu` and
recorded as such). **Nothing was pushed to GitHub.** A local bare repository stood in for `origin`:
- it held `kaggle-runs` (copied from `origin/kaggle-runs`, for the Phase B v2 models and the
  health CSV) and this branch;
- the runner pushed only to its branch `kaggle-dryrun-v3` in that bare repository.

Validation and training seeds only; any seed ≥ 10000 raises in `--dry-run`, and 10001–10020
always raise. Short training (3 000 steps).

## Setup and commands

```bash
D=<scratch>; git init --bare $D/origin.git
git push $D/origin.git refs/remotes/origin/kaggle-runs:refs/heads/kaggle-runs HEAD:refs/heads/real-plan-study
git clone --branch real-plan-study $D/origin.git $D/clone     # + the uncommitted v3 files copied in
cd $D/clone
COMMON="--dry-run --dry-run-allow-cpu --push-branch kaggle-dryrun-v3 --lanes 2 --sumo-home $SUMO_HOME"
# v3train, lanes 0 and 1 started 20 s apart
env -u GITHUB_TOKEN MAX_WORKERS=2 rl/venv/bin/python rl/cloud/v3_kaggle.py --stage v3train --lane $k $COMMON \
  --train-seeds 5101,5102 --steps 3000 --ckpt-interval 1000 --work $D/w_train$k --status-dir $D/s_train$k --poll-s 5
# v3eval, lanes 0 and 1 together
env -u GITHUB_TOKEN MAX_WORKERS=2 rl/venv/bin/python rl/cloud/v3_kaggle.py --stage v3eval --lane $k $COMMON \
  --train-seeds 5101,5102 --dry-run-seeds 101,102 --work $D/w_eval$k --status-dir $D/s_eval$k \
  --dry-run-units val__v3_eps_5101,val__v3_eps_5102,val__replica-3-20,val__mp-headlink,fixed__main_2x,replica-3-20__main_2x,v3_eps_5101__main_2x,v3_eps_5102__sens_3x,v2_eps_4101__main_1x
```

## Outcome (all as designed)

| check | result |
|---|---|
| episode gate (4 episodes, every session) | PASS 4/4 in all 5 sessions (≈ 20–25 s) |
| v3train gate, lane 0 | the 2 concurrent smoke runs identical; no Kaggle-format reference on the branch → lane 0 created `rl/cloud/reference/kaggle_smoke_reference_v3.json` (in the dry run it is a Mac file); warm-up rows (2 episodes ≤ 1 000 steps) = Mac reference |
| v3train gate, lane 1 | waited for lane 0's reference (≈ 4 min), then PASS against it (hashes + log rows) and against the Mac warm-up rows |
| training | eps_5101 (lane 0) and eps_5102 (lane 1) trained, D10 probe on ck 1 000/2 000/3 000 + final under the v3 mask, pushed `train/<run>/` (checkpoints, final, logs, collapse.csv, summary.json with forced-green totals, MANIFEST) — e.g. eps_5101: 8 episodes, 163 forced greens, 543 extension steps (= `n_fx_forced` in action_log) |
| v3eval | `eval/MODELS.json` frozen from the 2 run manifests; 9 units over 2 lanes pushed (`episodes.csv`, `greens.csv.gz`, `forced_greens.csv.gz` for v3 units, MANIFEST with model sha256 / CPU / jobs sha256) |
| validation baselines | `val__replica-3-20` 8-episode means **24.392 / 5.180, 0 gridlocks** and `val__mp-headlink` **22.386 / 5.511, 0** = `frozen_baselines.yaml` exactly |
| re-run (resumability) | eval lane 0 re-run: gate, then all 5 units "complete (files verified), skipped" |
| status | `lanes/<stage>_lane<k>of2_<stamp>.json` pushed per session; `/kaggle/working`-equivalent status dir holds 2 files |

Not exercised here: budget deferral and hard stop. Their logic is copied from
`phase_b_kaggle.train_stage` / `phase_c_kaggle.eval_stage`, whose dry runs exercised it.

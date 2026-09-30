#!/usr/bin/env bash
# launch_stage2.sh — 9 stage-2 runs {V2mg40,V4a,V4b} x seeds {0,1,2}, max_green=40.
#
# Concurrency cap N_PAR (default 6). Threads pinned to 1. Each run writes its own log +
# checkpoints under rl/models/stage2/<variant>_s<seed>/.
#
# Q1-pgrep-bug fix: this script NEVER greps a process name to decide completion. It caps
# concurrency by counting only the exact child PIDs it started (kill -0 on tracked PIDs),
# and the final wait is bash `wait` on those PIDs — so a completion poll can never match
# the launcher's own polling loop.
#
# Progress/completion should also be checked by PID (see stage2_pids.txt) or by counting
# ck_*_steps.zip files, NOT by pgrep on "launch_stage2".
set -u
cd "$(dirname "$0")"
# shellcheck disable=SC1091
source venv/bin/activate
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1

N_PAR=${N_PAR:-6}
STEPS=${STEPS:-200000}
MAXGREEN=${MAXGREEN:-40}
ROOT="models/stage2"
mkdir -p "$ROOT"
: > stage2_pids.txt

PIDS=()
alive() { local c=0 p; for p in "${PIDS[@]:-}"; do kill -0 "$p" 2>/dev/null && c=$((c+1)); done; echo "$c"; }

echo "STAGE-2 LAUNCH  N_PAR=$N_PAR  STEPS=$STEPS  max_green=$MAXGREEN  start=$(date '+%F %T')"
for V in V2mg40 V4a V4b; do
  for S in 0 1 2; do
    while [ "$(alive)" -ge "$N_PAR" ]; do sleep 5; done
    d="$ROOT/${V}_s${S}"; mkdir -p "$d"
    nohup python train_stage1.py --variant "$V" --seed "$S" --steps "$STEPS" \
          --max-green "$MAXGREEN" --out-dir "$d" > "$d/train.out" 2>&1 &
    p=$!
    PIDS+=("$p")
    echo "$V s$S $p $d/train.out" >> stage2_pids.txt
    echo "launched $V s$S  pid=$p  log=$d/train.out  at=$(date '+%T')"
  done
done

echo "all 9 dispatched; PIDS=${PIDS[*]}"
wait
echo "ALL STAGE-2 RUNS COMPLETE  end=$(date '+%F %T')"

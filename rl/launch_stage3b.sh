#!/usr/bin/env bash
# launch_stage3b.sh — stage-3 retraining in the corrected junction-only environment.
# 6 runs {V3mg60,V3mg40} x seeds {0,1,2}, 200k steps each. See configs/PROTOCOL_STAGE3.md.
#
# Concurrency cap N_PAR (default 4). Threads pinned to 1. Each run writes its own log +
# checkpoints under rl/models/stage3b/<variant>_s<seed>/.
#
# CLAUDE.md pgrep rule: this script NEVER greps a process name to decide completion. It
# caps concurrency by counting only the exact child PIDs it started (kill -0 on tracked
# PIDs); the final wait is bash `wait` on those PIDs. Check progress by counting
# ck_*_steps.zip files, or by PID from stage3b_pids.txt — NEVER by pgrep on this script.
set -u
cd "$(dirname "$0")"
# shellcheck disable=SC1091
source venv/bin/activate
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1

N_PAR=${N_PAR:-4}
STEPS=${STEPS:-200000}
ROOT="models/stage3b"
mkdir -p "$ROOT"
: > stage3b_pids.txt

PIDS=()
alive() { local c=0 p; for p in "${PIDS[@]:-}"; do kill -0 "$p" 2>/dev/null && c=$((c+1)); done; echo "$c"; }

echo "STAGE-3b LAUNCH  N_PAR=$N_PAR  STEPS=$STEPS  start=$(date '+%F %T')"
for V in V3bmg60 V3bmg40; do
  for S in 0 1 2; do
    while [ "$(alive)" -ge "$N_PAR" ]; do sleep 5; done
    d="$ROOT/${V}_s${S}"; mkdir -p "$d"
    nohup python train_stage3b.py --variant "$V" --seed "$S" --steps "$STEPS" \
          --out-dir "$d" > "$d/train.out" 2>&1 &
    p=$!
    PIDS+=("$p")
    echo "$V s$S $p $d/train.out" >> stage3b_pids.txt
    echo "launched $V s$S  pid=$p  log=$d/train.out  at=$(date '+%T')"
  done
done

echo "all 6 dispatched; PIDS=${PIDS[*]}"
wait
echo "ALL STAGE-3b RUNS COMPLETE  end=$(date '+%F %T')"

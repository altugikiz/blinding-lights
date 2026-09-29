#!/usr/bin/env bash
# launch_stage1.sh — launch the 9 stage-1 training runs (V1/V2/V3 x seeds 0/1/2).
#
# Concurrency is capped (N_PAR, default 6) so at most N_PAR SUMO+DQN runs execute at
# once, leaving >=2 of the 10 cores free. Thread env is pinned to 1 to avoid torch
# oversubscription. Each run writes its own log + checkpoints under
# rl/models/stage1/<variant>_s<seed>/. Portable gate (works in bash 3.2 / zsh).
#
# Usage (detached):
#   nohup bash launch_stage1.sh > models/stage1/launcher.out 2>&1 &
set -u
cd "$(dirname "$0")"
# shellcheck disable=SC1091
source venv/bin/activate
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1

N_PAR=${N_PAR:-6}
STEPS=${STEPS:-200000}
ROOT="models/stage1"
mkdir -p "$ROOT"

PIDS=()
alive() { local c=0 p; for p in "${PIDS[@]:-}"; do kill -0 "$p" 2>/dev/null && c=$((c+1)); done; echo "$c"; }

echo "STAGE-1 LAUNCH  N_PAR=$N_PAR  STEPS=$STEPS  start=$(date '+%F %T')"
for V in V1 V2 V3; do
  for S in 0 1 2; do
    while [ "$(alive)" -ge "$N_PAR" ]; do sleep 5; done
    d="$ROOT/${V}_s${S}"; mkdir -p "$d"
    nohup python train_stage1.py --variant "$V" --seed "$S" --steps "$STEPS" \
          > "$d/train.out" 2>&1 &
    p=$!
    PIDS+=("$p")
    echo "launched $V s$S  pid=$p  log=$d/train.out  at=$(date '+%T')"
  done
done

echo "all 9 dispatched; PIDS=${PIDS[*]}"
wait
echo "ALL STAGE-1 RUNS COMPLETE  end=$(date '+%F %T')"

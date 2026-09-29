#!/usr/bin/env bash
# q1_launch.sh — validate all stage-1 checkpoints (180 tasks), max N_PAR concurrent.
set -u
cd "$(dirname "$0")"
# shellcheck disable=SC1091
source venv/bin/activate
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
N_PAR=${N_PAR:-8}
PIDS=()
alive() { local c=0 p; for p in "${PIDS[@]:-}"; do kill -0 "$p" 2>/dev/null && c=$((c+1)); done; echo "$c"; }
mkdir -p results/q1
echo "Q1 VALIDATION start=$(date '+%T')  N_PAR=$N_PAR"
for V in V1 V2 V3; do for S in 0 1 2; do
  for K in $(seq 10000 10000 200000); do
    while [ "$(alive)" -ge "$N_PAR" ]; do sleep 3; done
    python q1_validate.py --variant "$V" --seed "$S" --steps "$K" \
      > "results/q1/${V}_s${S}_ck${K}.log" 2>&1 &
    PIDS+=("$!")
  done
done; done
wait
echo "Q1 VALIDATION COMPLETE end=$(date '+%T')"

#!/usr/bin/env bash
# q2_launch.sh — final evaluation: 12 controllers x 2 windows = 24 tasks, gated.
set -u
cd "$(dirname "$0")"
# shellcheck disable=SC1091
source venv/bin/activate
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
N_PAR=${N_PAR:-8}
PIDS=()
alive() { local c=0 p; for p in "${PIDS[@]:-}"; do kill -0 "$p" 2>/dev/null && c=$((c+1)); done; echo "$c"; }
mkdir -p results/q2
LABELS="V1_s0 V1_s1 V1_s2 V2_s0 V2_s1 V2_s2 V3_s0 V3_s1 dqn_domain_random_s1 maxpressure actuated_y3 actuated_y3s"
echo "Q2 EVAL start=$(date '+%T') N_PAR=$N_PAR"
for L in $LABELS; do for W in 0809 1700; do
  while [ "$(alive)" -ge "$N_PAR" ]; do sleep 3; done
  python q2_eval.py --label "$L" --window "$W" > "results/q2/${L}_${W}.log" 2>&1 &
  PIDS+=("$!")
done; done
wait
echo "Q2 EVAL COMPLETE end=$(date '+%T')"

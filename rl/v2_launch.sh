#!/usr/bin/env bash
set -u
cd "$(dirname "$0")"
source venv/bin/activate
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
N_PAR=${N_PAR:-8}
PIDS=()
alive(){ local c=0 p; for p in "${PIDS[@]:-}"; do kill -0 "$p" 2>/dev/null && c=$((c+1)); done; echo "$c"; }
mkdir -p results/v2s2
LABELS="V2mg40_s0_mask V2mg40_s1_mask V2mg40_s2_mask V4a_s0_mask V4a_s1_mask V4a_s2_mask V4b_s0_mask V4b_s1_mask V4b_s2_mask V2mg40_s0_nomask V2mg40_s1_nomask V2mg40_s2_nomask V4a_s0_nomask V4a_s1_nomask V4a_s2_nomask V4b_s0_nomask V4b_s1_nomask V4b_s2_nomask V2s1_s0 V2s1_s1 V2s1_s2 maxpressure_mg40 maxpressure_mg60 actuated_y3 actuated_y3s dqn_domain_random_s1"
for L in $LABELS; do for W in 0809 1700; do
  while [ "$(alive)" -ge "$N_PAR" ]; do sleep 3; done
  python v2_eval.py --label "$L" --window "$W" > "results/v2s2/${L}_${W}.log" 2>&1 &
  PIDS+=("$!")
done; done
wait
echo "V2 EVAL COMPLETE"

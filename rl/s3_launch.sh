#!/usr/bin/env bash
set -u
cd "$(dirname "$0")"
# shellcheck disable=SC1091
source venv/bin/activate
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
N_PAR=${N_PAR:-8}
PIDS=()
alive() { local c=0 p; for p in "${PIDS[@]:-}"; do kill -0 "$p" 2>/dev/null && c=$((c+1)); done; echo "$c"; }
mkdir -p results/s3
for L in V1_s0 V1_s1 V1_s2 V2_s0 V2_s1 V2_s2 V3_s0 V3_s1 dqn_domain_random_s1 maxpressure actuated_y3 actuated_y3s; do
  while [ "$(alive)" -ge "$N_PAR" ]; do sleep 3; done
  python s3_eval.py --label "$L" > "results/s3/${L}.log" 2>&1 &
  PIDS+=("$!")
done
wait
echo "S3 COMPLETE"

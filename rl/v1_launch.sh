#!/usr/bin/env bash
set -u
cd "$(dirname "$0")"
source venv/bin/activate
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
N_PAR=${N_PAR:-8}
PIDS=()
alive(){ local c=0 p; for p in "${PIDS[@]:-}"; do kill -0 "$p" 2>/dev/null && c=$((c+1)); done; echo "$c"; }
mkdir -p results/v1
for V in V2mg40 V4a V4b; do for S in 0 1 2; do
  for K in $(seq 10000 10000 200000); do
    while [ "$(alive)" -ge "$N_PAR" ]; do sleep 3; done
    python v1_validate.py --variant "$V" --seed "$S" --steps "$K" > "results/v1/${V}_s${S}_ck${K}.log" 2>&1 &
    PIDS+=("$!")
  done
done; done
wait
echo "V1 VALIDATION COMPLETE"

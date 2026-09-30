#!/usr/bin/env bash
set -u
cd "$(dirname "$0")"
source venv/bin/activate
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
N_PAR=${N_PAR:-8}
PIDS=()
alive(){ local c=0 p; for p in "${PIDS[@]:-}"; do kill -0 "$p" 2>/dev/null && c=$((c+1)); done; echo "$c"; }
mkdir -p results/t1
launch(){ while [ "$(alive)" -ge "$N_PAR" ]; do sleep 3; done; python t1_eval.py --controller "$1" --max-green "$2" > "results/t1/$1_mg$2.log" 2>&1 & PIDS+=("$!"); }
for MG in 30 40 60; do
  launch maxpressure "$MG"
  launch V2_s0 "$MG"; launch V2_s1 "$MG"; launch V2_s2 "$MG"
done
# actuated reference (max_green inert for fixed_ts; run once at nominal 60)
launch actuated_y3 60
launch actuated_y3s 60
wait
echo "T1 COMPLETE"

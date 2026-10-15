#!/usr/bin/env bash
# launch_allred_c.sh (branch allred-retrain) — PROTOCOL_ALLRED_C.md Step 7.
# Launches the 10 retraining runs (V3bARC_mg{40,60}_s{0..4}), 200k steps each, in the background.
# One compute thread per process (OMP/MKL/OPENBLAS=1) so 10 single-threaded runs fit 10 physical
# cores without oversubscription; SUMO is launched synchronously by TraCI (one step at a time per
# run). Staggered 4 s starts avoid simultaneous SUMO socket races. Records child PIDs to a .pids
# file; completion is by output/checkpoint count, never by pgrep of this script's own name.
set -u
cd "$(dirname "$0")"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
PY=venv/bin/python
LOGD=results/allred_c_logs
mkdir -p "$LOGD" models/allred_c
PIDS=()
for V in V3bARC_mg60 V3bARC_mg40; do
  for S in 0 1 2 3 4; do
    name="${V}_s${S}"
    nohup $PY train_allred_c.py --variant "$V" --seed "$S" --steps 200000 \
        --ckpt-interval 10000 --out-dir "models/allred_c/${name}" \
        > "$LOGD/${name}.out" 2>&1 &
    PIDS+=($!)
    echo "launched $name pid=$!"
    sleep 4
  done
done
echo "${PIDS[@]}" > "$LOGD/.pids"
echo "ALL 10 LAUNCHED. pids: ${PIDS[*]}"

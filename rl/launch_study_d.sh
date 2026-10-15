#!/usr/bin/env bash
# launch_study_d.sh (branch study-d) — PROTOCOL_STUDY_D Step 5. Trains the 30 runs in 3 batches of
# 10 (one batch per tram_weight w, order 10 -> 30 -> 100). Each batch = 10 runs (mg40/mg60 x
# s0..4) up to 10 in parallel, 1 thread each, staggered. The launcher itself sequences the
# batches (runs batch, `wait`s for it, then the next) — detached via nohup; no polling in the
# interactive session. Child PIDs per batch recorded; completion by final.zip count.
set -u
cd "$(dirname "$0")"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
PY=venv/bin/python
LOGD=results/study_d_logs
mkdir -p "$LOGD" models/study_d

run_batch() {
  local W="$1"; local PIDS=()
  echo "=== BATCH w=$W start $(date +%H:%M:%S) ===" >> "$LOGD/_sequence.log"
  for V in mg60 mg40; do
    for S in 0 1 2 3 4; do
      name="V3bD_w${W}_${V}_s${S}"
      f="models/study_d/${name}/final.zip"
      if [ -f "$f" ]; then echo "skip $name (final.zip exists)" >> "$LOGD/_sequence.log"; continue; fi
      nohup $PY train_study_d.py --w "$W" --variant "$V" --seed "$S" --steps 200000 \
          --ckpt-interval 10000 --out-dir "models/study_d/${name}" > "$LOGD/${name}.out" 2>&1 &
      PIDS+=($!); echo "$name pid=$!" >> "$LOGD/_sequence.log"; sleep 4
    done
  done
  echo "${PIDS[@]}" > "$LOGD/.pids_w${W}"
  wait   # block until this batch's 10 runs finish before starting the next
  echo "=== BATCH w=$W done $(date +%H:%M:%S) ===" >> "$LOGD/_sequence.log"
}

for W in 10 30 100; do run_batch "$W"; done
echo "ALL 3 BATCHES DONE $(date +%H:%M:%S)" >> "$LOGD/_sequence.log"

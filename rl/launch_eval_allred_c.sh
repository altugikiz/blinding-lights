#!/usr/bin/env bash
# launch_eval_allred_b.sh (branch allred-retrain) — generic eval launcher for ALLRED_B.
# Usage: launch_eval_allred_b.sh <out_dir> <seeds_csv> <dens_csv> <nworkers> <ctrl1> <ctrl2> ...
# Runs each (ctrl,density,seed,window in {0809,1700}) once via eval_allred_c_run.py, all_red_s=3,
# overlay+logging on. Resumable: skips complete per-episode CSVs. Controllers are round-robined
# across <nworkers> background workers (staggered) to bound simultaneous SUMO starts. Child PIDs
# recorded; completion by output-file count (never pgrep of this script's name).
set -u
cd "$(dirname "$0")"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
PY=venv/bin/python
OUT="$1"; SEEDS="$2"; DENS="$3"; NW="$4"; shift 4
CTRLS=("$@")
EVOUT="$OUT/per_episode"; EV="$OUT/events"; LOGD="$OUT/logs"
mkdir -p "$EVOUT" "$EV" "$LOGD"
IFS=',' read -ra SEED_ARR <<< "$SEEDS"
IFS=',' read -ra DENS_ARR <<< "$DENS"

run_group() {
  local wid="$1"; shift; local mine=("$@") L D S W tag f
  for L in "${mine[@]}"; do
    for D in "${DENS_ARR[@]}"; do
      for S in "${SEED_ARR[@]}"; do
        for W in 0809 1700; do
          tag="${L}_${D}_${S}_${W}"; f="$EVOUT/${tag}_episode.csv"
          if [ -f "$f" ] && [ "$(wc -l < "$f")" -ge 2 ]; then continue; fi
          $PY eval_allred_c_run.py --label "$L" --density "$D" --seed "$S" --window "$W" \
              --out-dir "$EVOUT" --tag "$tag" --events-dir "$EV" >>"$LOGD/w${wid}.out" 2>&1
        done
      done
    done
  done
  echo "worker $wid done"
}

PIDS=()
for ((w=0; w<NW; w++)); do
  grp=()
  for ((i=w; i<${#CTRLS[@]}; i+=NW)); do grp+=("${CTRLS[$i]}"); done
  [ ${#grp[@]} -eq 0 ] && continue
  run_group "$w" "${grp[@]}" &
  PIDS+=($!); sleep 3
done
echo "${PIDS[@]}" > "$LOGD/.pids"
echo "launched ${#PIDS[@]} workers for ${#CTRLS[@]} controllers -> $OUT"
wait
echo "ALL EVAL WORKERS DONE ($OUT)"

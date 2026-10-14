#!/usr/bin/env bash
# launch_allred.sh (branch allred) — PROTOCOL_ALLRED.md Step 3 run.
# 4 parallel workers (one controller each), staggered. Resumable: skips episodes whose
# per-episode CSV already exists and is complete (header + 1 row). Completion is checked by
# output-file count, never by pgrep of this script's own name (CLAUDE.md rule).
set -u
cd "$(dirname "$0")"
PY=venv/bin/python
OUT=results/allred/per_episode
EV=results/allred/events
mkdir -p "$OUT" "$EV"
DENS=(1x 1.5x 2x 2.5x)
SEEDS=$(seq 5001 5020)
WINS=(0809 1700)
CTRLS=("$@")           # controllers passed as args (one worker per controller)

run_ctrl() {
  local L="$1" D S W tag f
  for D in "${DENS[@]}"; do
    for S in $SEEDS; do
      for W in "${WINS[@]}"; do
        tag="${L}_${D}_${S}_${W}"
        f="$OUT/${tag}_episode.csv"
        if [ -f "$f" ] && [ "$(wc -l < "$f")" -ge 2 ]; then continue; fi
        $PY eval_allred.py --label "$L" --density "$D" --seed "$S" --window "$W" \
            --out-dir "$OUT" --tag "$tag" --events-dir "$EV" >/dev/null 2>>"$OUT/${L}.err"
      done
    done
  done
  echo "worker done: $L"
}

PIDS=()
for L in "${CTRLS[@]}"; do
  run_ctrl "$L" &
  PIDS+=($!)
  sleep 2
done
echo "${PIDS[@]}" > "$OUT/.pids"
wait
echo "ALL WORKERS DONE"

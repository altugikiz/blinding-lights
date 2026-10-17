#!/usr/bin/env bash
# launch_ambulance_final.sh (branch ambulance-final) — PROTOCOL_AMBULANCE_FINAL STEP 3.
# 2 controllers x 2 rule-states x 3 densities x 20 seeds x 2 windows x 4 approaches = 1920 episodes.
# N workers (arg1, default 8), round-robin over cells, skip-if-complete (driver checks the file).
set -u
cd "$(dirname "$0")"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
PY=venv/bin/python
NW="${1:-8}"
LOGD=results/ambulance_final/logs; mkdir -p "$LOGD"
CTRLS=(V3bD_w30_mg60_s0 maxpressure_mp_ptsp_D100)   # label mapping below
# build the full cell list
CELLS=()
for ctrl in V3bD_w30_mg60_s0 MPpTSP; do
  for rule in on off; do
    for dens in 1x 2x 3x; do
      for seed in $(seq 9021 9040); do
        for win in 0809 1700; do
          for ap in baha_north meltem_east baha_south meltem_west; do
            CELLS+=("$ctrl|$rule|$dens|$seed|$win|$ap")
          done
        done
      done
    done
  done
done
echo "total cells: ${#CELLS[@]}"

worker() {
  local wid="$1"; shift
  for idx in "$@"; do
    IFS='|' read -r ctrl rule dens seed win ap <<< "${CELLS[$idx]}"
    local label="$ctrl"
    [ "$ctrl" = "MPpTSP" ] && label="MPpTSP"   # driver maps non-V3bD to MP+pTSP
    $PY eval_ambulance_final.py --controller "$ctrl" --density "$dens" --rule "$rule" \
        --seed "$seed" --window "$win" --approach "$ap" >>"$LOGD/w${wid}.out" 2>&1
  done
  echo "worker $wid done" >> "$LOGD/_seq.log"
}

PIDS=()
for ((w=0; w<NW; w++)); do
  grp=()
  for ((i=w; i<${#CELLS[@]}; i+=NW)); do grp+=("$i"); done
  worker "$w" "${grp[@]}" &
  PIDS+=($!); sleep 2
done
echo "${PIDS[@]}" > "$LOGD/.pids"
echo "launched ${#PIDS[@]} workers"
wait
echo "ALL DONE" >> "$LOGD/_seq.log"

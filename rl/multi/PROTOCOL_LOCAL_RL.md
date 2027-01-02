# Protocol: RL without neighbour information on five junctions (DRAFT until the team commits to it)

Status: EXPLORATORY, PROVISIONAL (synthetic demand, assumed signal plans at J2-J5). Nothing of this
protocol has been run yet, except the development steps listed in section 7.

## 1. Question

How good is a controller that sees only its own junction? This is the line that the GNN has to beat in
the next stage. The result does not have to be positive for the GNN stage to start; it has to be
measured cleanly.

## 2. Setup (fixed)

- Network `sumo/multi/j5`, demand scenarios even / west / east, trams from the T3 timetable.
- Same rules for every controller: min / max green, 3 s yellow + 3 s all-red, fixed tram rule,
  max-red rule (`env.py`).
- RL: `train.py`, one shared masked Double DQN for all junctions (`PhaseNet`, 2 x 64 units). Reward of
  a junction: minus the cars and trams in its zone and waiting to enter it. Settings from the
  single-junction study (learning rate 5e-4, gamma 0.95, batch 64, one update per decision). No tuning
  on this network.
- Training: 8 runs (seeds 1-8), 60 simulated hours each; each hour draws one scenario, one level of
  0.4 / 0.5 / 0.6 / 0.7 and one start time between 07:00 and 19:00. The final weights are used.

## 3. Baselines

Both are tuned on the same development seeds (201-203, scenarios x levels 0.5 and 0.7); one setting for
all cells, as RL also gets one model for all cells. Mean car delay in s:

| actuated, gap (cars) | 0 | 3 | **4** | 5 | 6 | 10 |
|---|---|---|---|---|---|---|
| | 86.6 | 56.9 | **53.3** | 54.6 | 55.4 | 62.0 |

| max pressure, hold (s) | 0 | 12 | 15 | **18** | 25 |
|---|---|---|---|---|---|
| | 103.4 | 69.6 | 65.1 | **64.3** | 75.8 |

Random valid actions are the lower limit.

## 4. Test

- Seeds 40001-40020, never used before. 20 pairs per cell.
- Primary cells: 3 scenarios x levels 0.5 and 0.7. Level 0.85 lies outside the training range and is
  descriptive only.
- Measure: mean delay per scheduled car over the hour (time loss + waiting to enter), and the same for
  trams. Unfinished cars and collisions are reported.
- All 8 runs are judged together (mean per seed). No run is dropped, added or retrained.

## 5. Decision rules (`referee.json`; its sha256 is in the verdict)

- Cars: "better" if the 95 % CI of the paired difference is below 0, "worse" if above 0, else
  "unclear".
- Trams: "no worse" if the upper end of the CI is below +4 s. Reason: 1 s per signal as in the
  single-junction test, and a tram passes 4 signals. Development runs suggest that this will fail
  against max pressure; the margin is not widened for that reason.
- "RL beats controller X" may be written only if the cars are better in all 6 primary cells. If the tram
  rule fails, this is said in the same sentence.
- No correction for testing 6 cells: the claim needs all of them, which is stricter than any single one.
- If RL is not better than random in every cell, training is faulty: stop and look for the error.

## 6. Order

1. This file, `referee.json` and the code are committed.
2. Training of the 8 runs on Kaggle (CPU), then the referee on the development seeds 211-214.
3. Models are committed. Only then the final test, once, with a ledger file.
4. The result is reported whatever it is. No change of models, rules or seeds afterwards.

The GNN stage gets its own protocol with the same training hours, scenarios, baselines and a new set of
test seeds.

## 7. What was seen before this protocol

- One short run (seed 901, 24 hours) to check the code. Development seeds 211-214, car delay RL /
  actuated / max pressure: level 0.5 even 28.3 / 31.7 / 35.2, west 34.6 / 38.1 / 41.4, east 35.7 / 40.7 /
  42.8; level 0.7 even 39.9 / 44.2 / 46.1, west 57.7 / 60.7 / 101.3, east 74.4 / 122.2 / 119.0; level
  0.85 west 200 / 146 / 275. Trams about 4-6 s slower than with max pressure.
- An earlier version of `env.py` counted only the cars on the last piece of each approach (0.2 m long at
  the east arm of J5). This made the classical controllers look much worse. Fixed before the tuning in
  section 3.

## 8. Limits

Signal plans, turning shares and peak-hour volumes are assumptions. A positive result says that RL
handles this simulated network better than two tuned classical controllers. It says nothing about the
real junctions.

## 9. Commands (Kaggle CPU notebook, internet on)

```python
import subprocess
subprocess.run("""
set -e
mkdir -p /kaggle/temp && cd /kaggle/temp
git clone -q --depth 1 --branch feat/multi-junction https://github.com/altugikiz/blinding-lights.git
cd blinding-lights && bash rl/cloud/kaggle_bootstrap.sh
PY=/kaggle/temp/venv/bin/python
python3 -m uv pip install --python $PY --no-deps libsumo==1.27.1
export SUMO_HOME=$($PY -c "import os, sumo; print(os.path.dirname(sumo.__file__))")
O=/kaggle/working/local_rl; mkdir -p $O
seq 1 8 | xargs -P 4 -I{} sh -c "$PY rl/multi/train.py sumo/multi/j5 --out $O/s{} --seed {} > $O/s{}.log 2>&1"
$PY rl/multi/referee.py $O/s1 $O/s2 $O/s3 $O/s4 $O/s5 $O/s6 $O/s7 $O/s8 --out $O/dev_verdict.json --workers 4
""", shell=True, check=True, executable="/bin/bash")
```

Final test, only after step 3: the same referee command with the committed models and
`--out final.json --final final_ledger.json`.

# Simplified RL setup and referee (EXPLORATORY, PROVISIONAL)

Status: development result on development seeds. It does not change the Phase C verdict
("no eligible RL candidate"). Demand and network are PROVISIONAL (see `CLAUDE.md`).
No existing file of the study was changed.

## Finding: v1-v3 were under-trained

v1-v3 used learning rate 1e-4, one gradient update per 4 decisions and batch 32. With learning
rate 5e-4, one update per decision and batch 64, the project's own v3 code (`rp_train.py`, SB3,
same reward, observation and mask) reaches the level of the classical controllers in 60 000
decisions. Validation seed 101, window 0809, mean car delay in s:

| setup | runs | 1x | 2x | 3x |
|---|---|---|---|---|
| project SB3 code, old optimiser settings | 2 | 46.3 | 55.4 | 79.2 |
| project SB3 code, new optimiser settings | 2 | 16.1 | 20.2 | 32.6 |

All arms: `rl/results/real_plan_study/simple_exploratory/ablation/summary.md`. One validation
episode per density and 2-3 training seeds per arm, so small differences between arms mean nothing.

## Setup

- `fast_traci.py`: runs the unchanged episode core on libsumo; same results as TraCI.
- `s_env.py`: trams are served by the baselines' fixed rule, the agent picks among P1-P4, the
  reward is the time integral of -(cars in the 200 m zone + backlog). Same 31 observations.
- `s_dqn.py`: masked Double DQN, 2 x 64 units, CPU.
- `run_ablation.py`, `confirm_sb3.py`: the experiments above.
- `referee.py`, `referee.json`: the only place where pass or fail is decided.

Extra packages: `pip install libsumo==1.27.1 eclipse-sumo==1.27.1`. `SUMO_HOME` must be set.

    python simple/run_ablation.py --out runs/cand --arms final --steps 100000 --seeds 21 22 23 24 25 26 27 28
    python simple/referee.py runs/cand/final_s* --out verdict.json

## Development verdict

Each step: 8 training runs of 100 000 decisions, final model, none dropped; seeds 111-120 x 2
windows, 20 pairs per density. Steps 1-2: training seeds 11-18. Step 3: training seeds 21-28.

1. Without the max-red rule: `PASS false`. One of 160 episodes at 3x gridlocked (run s14, seed 115,
   north approach red for 1092 s). File `dev_verdict.json`.
2. The same models with the study's max-red rule and v3 forced green switched on at run time, not
   retrained: `PASS true`, 0 gridlocks in 480 episodes. File `dev_verdict_maxred.json`.
   This step was chosen after seeing step 1, on the same seeds.
3. 8 new models trained AND evaluated with the max-red rule: `PASS true`, 0 gridlocks in 480
   episodes. File `dev_verdict_maxred_trained.json`. These models are in `models/` and are the
   candidates of `PROTOCOL_DRAFT.md`. The evaluation seeds are still the development seeds.

## Limits

- 3x = "3x demand stress test". There the tram delay is about 1.4 s worse than the replica's.
- The study's strict rule C2 (tram CI entirely below 0) is not met at 1x and 2x: with the same tram
  rule for every controller the tram delays are equal. The referee uses non-inferiority with a
  1.0 s margin; reasons in `PROTOCOL_DRAFT.md`. C1/C2/C3 are always reported as well.
- The RL has a max-red rule that the baselines do not have (Amendment 4 B limitation).
- The baselines were tuned on small grids (12 and 2 configurations).

## Kaggle (CPU notebook, internet on, no GPU)

The branch must be pushed first. Run once, only after the protocol is committed:

```python
import subprocess
subprocess.run("""
set -e
mkdir -p /kaggle/temp && cd /kaggle/temp
git clone -q --depth 1 --branch exp/simple-rl https://github.com/altugikiz/blinding-lights.git
cd blinding-lights && bash rl/cloud/kaggle_bootstrap.sh
PY=/kaggle/temp/venv/bin/python
python3 -m uv pip install --python $PY --no-deps libsumo==1.27.1
export SUMO_HOME=$($PY -c "import os, sumo; print(os.path.dirname(sumo.__file__))")
cd rl/real_plan_study
M=../results/real_plan_study/simple_exploratory/models
$PY simple/referee.py $M/final_s* --out /kaggle/working/final.json --final /kaggle/working/final_ledger.json --workers 4
""", shell=True, check=True, executable="/bin/bash")
```
If the repository is private, clone with the token as in `rl/cloud/README.md`.

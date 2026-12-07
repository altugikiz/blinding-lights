# PILOT — pipeline check, not a study result (PREREGISTRATION Amendment 4 K)

Mac (Apple M4, AC power, `caffeinate -dimsu`), 2026-12-07. One eps v2 training, seed 4101, 50 000
steps (`rp_train.py --design v2 --arm eps`, σ_v2 12.9444, deadlock termination off), 827 s
(60.5 steps/s). Never pooled with Kaggle results; by Amendment 4 G **no design parameter may change
because of it**. Comparison: v1 eps_4101 checkpoint at 50 000 steps (Kaggle-trained, `kaggle-runs`),
re-simulated on the Mac under v1 (D2 showed Mac re-simulation reproduces Kaggle episodes).
Evaluation: validation seed 101, window 0809, main; v2 model under the v2 RL mask (max-red enforced).
Code `rl/real_plan_study/rp_pilot_v2.py`; data `pilot_eval.csv`, `pilot_training_gridlock.json`,
`train_log.csv`, `action_log.csv`, model `pilot_eps_v2_4101_50000.zip`.

| model | density | car E3 | tram | gridlock | arrived | max-red firings P1/P2/P3/P4 | executed P1/P2/P3/P4/PT | PT chosen / valid unforced | backlog end |
|---|---|---|---|---|---|---|---|---|---|
| v2 pilot | 1x | 65.03 | 5.71 | 0 | 469/483 | 0/1/3/17 | 102/57/94/17/10 | 10/10 | 0 |
| v2 pilot | 2x | 125.14 | 8.09 | 1 | 762/966 | 1/0/16/17 | 61/272/28/17/10 | 10/10 | 68 |
| v2 pilot | 3x | 236.29 | 5.14 | 1 | 901/1449 | 2/0/17/17 | 46/352/26/17/10 | 10/10 | 339 |
| v1 eps_4101 @50k | 1x | 37.80 | 4.56 | 0 | 473/483 | — | 279/37/23/28/10 | 10/10 | — |
| v1 eps_4101 @50k | 2x | 106.63 | 6.09 | 0 | 901/966 | — | 141/46/38/35/10 | 10/10 | — |
| v1 eps_4101 @50k | 3x | 290.95 | 4.64 | 1 | 666/1449 | — | 134/106/6/10/10 | 10/10 | — |

0 collisions / teleports in all 6 episodes; 0 force firings.

**Training-episode gridlock rate per 10 000 steps** (all levels pooled):

| steps | v2 pilot | v1 eps_4101 |
|---|---|---|
| 1–10 000 | 15/27 (0.56) | 4/32 (0.13) |
| 10 001–20 000 | 19/27 (0.70) | 15/30 (0.50) |
| 20 001–30 000 | 16/26 (0.62) | 27/28 (0.96) |
| 30 001–40 000 | 19/25 (0.76) | 28/30 (0.93) |
| 40 001–50 000 | 22/25 (0.88) | 22/30 (0.73) |

Per level, steps 25 001–50 000: v2 1x 0/9, 1.5x 7/11, 2x 17/17, 2.5x 14/14, 3x 12/12; v1 1x 6/9,
1.5x 12/17, 2x 16/18, 2.5x 15/15, 3x 15/15. v2 last 25 episodes: 33.1 max-red firings and a backlog
of 127.6 cars at the end, on average.

**Observations (descriptive; no design change follows, Amendment 4 G):**
- The pipeline works end to end (training, checkpoints, v2 logs, evaluation under the v2 mask).
- Max-red removes the 1x training gridlock (0/23 v2 vs 9/26 v1 1x episodes) but **training
  episodes at ≥ 1.5x still gridlock at a high and rising rate**; at 50 000 steps the pilot policy
  mostly holds P2 (2x: 272 of 388 decisions) and serves P3/P4 almost only when max-red forces them,
  i.e. one minimum green (8 s) about every 184 s, which does not clear the one-lane Baha queues at
  2x–3x. The max-red rule works as specified (it bounds red time, not green time); this was checked
  and is not an implementation bug.
- One seed, 50 000 of 200 000 steps, Mac: not predictive of the Kaggle runs.

# Smoke training: NOT FOR ANALYSIS

Phase A pipeline check of the real-plan RL trainer (`rl/real_plan_study/rp_train.py`). It ran
seed 4101 for 10 000 steps (5 % of the pre-registered 200 000), with checkpoints every
2 500 steps for this check (the pre-registered interval is 10 000). The models are untrained
(warm-up plus the first ~9 000 greedy steps) and gridlock in most episodes. **No result in this
folder may be used for any analysis, selection or hypothesis.**

No evaluation seed was used. Demand came from the training range (1 100 005–1 599 999, drawn by
the trainer); trams used random training windows.

Only small files are committed: this README, `SMOKE_SUMMARY.md`, `resume_check.json`, and the two
training logs. Models, checkpoints and the resume state (replay buffer ≈ 13 MB per run, 109 MB in
total) stay local and are listed in `SMOKE_SUMMARY.md`.

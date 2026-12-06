# Smoke training summary (Phase A, NOT FOR ANALYSIS)

Date 2026-12-06; machine: the reference MacBook Air (fanless, 10 cores), **on battery power**
throughout (28–33 %). σ = 12.4186 (`../sigma.json`, pre-registered procedure D5: fixed-time
reference policy, probe seeds 1 100 000–1 100 004, 5 × 604 decision steps).

## Runs

| run | what | result |
|---|---|---|
| run_A | seed 4101, 10 000 steps, uninterrupted, 1 worker | 189.6 s, **52.7 steps/s**, 27 episodes; checkpoints ck_2500/5000/7500/10000 + final.zip + resume/ written |
| run_B | identical command, **SIGKILL** at 12 logged episodes + 3 s (mid-episode 13), then the same command again | resumed "from resume at num_timesteps=4195 (episodes 12), remaining 5805"; 117 s to finish |
| par4_copy1..4 | 4 identical copies of run_A started concurrently (MAX_WORKERS-equivalent 4) | 291.6 s each, **34.3 steps/s per run** (137 aggregate) |

## Checkpoint / resume

`resume_check.json`: run_B equals run_A in **all** of the following, **bit-identical**:
- final.zip q-network and target-network parameters;
- every checkpoint (2 500, 5 000, 7 500, 10 000);
- every row of `train_log.csv` except the wall-clock column (27 rows).

**What resume restores:** the model, the replay buffer, num_timesteps / _n_calls / _n_updates, and
the RNG states (numpy global, python, torch, action space). It also restores the env generator
state as it was before the auto-reset's draw, so the resumed episode draws the same demand and
tram window. Gradient updates stay on absolute multiples of train_freq.

**Fix found by this test** (committed): the first version saved the resume state inside the
SB3 callback. SB3 calls the callback *before* storing the step's transition and before
`_on_step`, so the saved buffer lacked the episode's last transition. Run_B then diverged from
episode 13 (first attempt quarantined in `quarantine/pre_resume_fix_*`). The save now runs at the
end of `RPMaskedDQN._on_step`. This change does not alter training: the pre-fix and post-fix
run_A final weights are identical. The same fix stops the env-bound `mask_fn` from being pickled
into model files.

**Determinism across concurrency:** all 4 concurrent copies have final weights and training logs
identical to run_A.

## Throughput and projected Phase B wall-clock (estimate)

- Measured: 52.7 steps/s at 1 worker; 34.3 steps/s per run at 4 workers (–35 % per run).
- Episode length in this early phase: mean 357.5 steps (warm-up/untrained policy, frequent
  switching). A later policy may decide more or less often; under fixed-time an episode has 604
  steps. Wall-clock per simulated hour is roughly constant, so the projection uses the measured
  wall time per episode and a range of steps per episode.
- Wall-clock per episode at 4 workers: 291.6 s / 27 episodes = 10.8 s.
- **One full run (200 000 steps) at 4 workers:**
  - at 34.3 steps/s: 200 000 / 34.3 = 5 831 s = 97 min (upper);
  - if episodes reach 604 steps: 200 000 / 604 = 331 episodes × 10.8 s = 3 575 s = 60 min.
- **16 full trainings at 4 workers** = 4 sequential batches of 4 → **4.0–6.5 h** (4 × 60–97 min).
- This is consistent with COMPUTE_ESTIMATE.md (Amendment 1 update: 4.4–5.1 h at 66–77 min per
  run).
- **Unknown:** throughput on AC power (all measurements were on battery, where macOS may limit
  performance) and under sustained thermal load over several hours on the fanless machine.

## Local-only files (not committed, total 109 MB)

`run_A/`, `run_B/`, `par4_copy{1..4}/` (ck_*.zip, final.zip, resume/ with replay.pkl ≈ 13 MB),
`quarantine/pre_resume_fix_*/`, `run_B_part{1,2}.log`, `par4_copy*.log`.

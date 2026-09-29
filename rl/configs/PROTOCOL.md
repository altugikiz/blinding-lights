# Stage-1 Training Protocol (FROZEN)

Frozen at commit-time, before any stage-1 training run. Do not edit after launch;
supersede with a new dated protocol if a change is needed.

Date frozen: 2026-09-29
Evaluation module of record: `rl/evaluation.py` (golden-gated).

## Variants (stage 1)

| variant | description | knobs |
|---|---|---|
| V1 | vehicle pressure (control) | `tram_service_mask=False`, `tram_reward_weight=1.0` |
| V2 | V1 + tram-service mask | `tram_service_mask=True`, `tram_t_max=60` s, `tram_reward_weight=1.0` |
| V3 | person-equivalent weighting | `tram_service_mask=False`, `tram_reward_weight=50` |

- V2 mask: if a tram has waited at its stop line ≥ `tram_t_max` (60 s), then after
  min_green ONLY the "Tram + right turns" phase (index 1) is valid. Implemented as a
  29th observation feature (`tram_max_wait / t_max`) consumed by `_mask_from_obs`, so
  the constraint applies at BOTH rollout and the DQN Bellman target. Unit test:
  `rl/test_v2_mask.py`.
- V3 weight `w_tram=50`: each tram in the incoming zone counts as 50 vehicles in the
  total junction pressure reward. **Label: "hypothetical passenger-equivalent
  weighting, not Antalya occupancy data" (PROVISIONAL, not calibrated).**
- The reward is total junction pressure (in − out), a single scalar with NO per-phase
  attribution (N0). "headlink" is a Max-Pressure controller option only.

## Common environment

- Observation: v2 (28 features; 29 for V2 with the tram-wait feature).
- Action masking: min_green = 10 s, max_green = 60 s (design parameter), yellow = 3 s.
- Reward zone: 200 m; `obs_zone_m = 200`, `reward_zone_m = 200`.
- Trams: ANTALYAKART timetable, random 1 h window per episode within 06:30–20:30.
- Car density: uniform over {1x, 1.5x, 2x, 2.5x, 3x, 3.5x} per episode. NOTE: no 3.5x
  route file exists, so 3.5x reuses the 3x route file (documented approximation,
  matching the earlier pilot).
- `tram_length_m = 33` (PROVISIONAL — estimate, not verified for T3 Antalya).
- `delta_time = 5 s`, episode length = 3600 s.

## Training (the hyperparameters that trained dqn_domain_random_s1; they learn — N3)

- Algorithm: MaskedDQN (`MlpPolicy`, net_arch [64, 64]).
- `learning_rate=1e-4`, `batch_size=32`, `buffer_size=50_000`, `learning_starts=1000`,
  `train_freq=4`, `gradient_steps=1`, `target_update_interval=500`, `gamma=0.99`,
  `tau=1.0`.
- Exploration: `initial_eps=1.0`, `final_eps=0.05`, `fraction=0.1` (linear decay over
  the first 20_000 of 200_000 steps).
- No warm-start (fresh init; N3 shows these hyperparameters learn from scratch).
- `total_timesteps = 200_000` per run; training seeds 0 / 1 / 2 (9 runs total).
- Checkpoints every 10_000 steps; TD loss logged (`train/loss` via MaskedDQN.train).
- Output: `rl/models/stage1/<variant>_s<seed>/` (checkpoints + train log CSV).

## Validation (checkpoint selection ONLY)

- Densities 1x / 2x / 3x × seeds 101 / 102, window 08:00–09:00, trams present.
- Rule: among checkpoints with ZERO gridlocks (density-aware rule: 1x
  arrived_cars < 591 OR in_net > 300; 2x arrived_cars < 0.7·1688 OR in_net > 300; 3x
  arrived_cars < 2300 OR in_net > 300), pick the one with the LOWEST mean car E3.
- Tram junction delay is NOT a selection criterion.

## Final evaluation (LATER — not part of this launch)

- Densities 1x / 2x / 3x × seeds 42–51, windows 08:00–09:00 AND 17:00–18:00.
- Controllers: V1, V2, V3 (selected checkpoints), dqn_domain_random_s1,
  Max-Pressure (headlink), actuated(y3), actuated(y3+skip).
- Metrics as in N1 (arrived, in-net, backlog, E3 mean/median/p95, total delay incl.
  unfinished + backlog, average travel time, gridlock, tram delay mean/max/% stopped,
  green-phase shares).
- Paired tests vs Max-Pressure and vs actuated(y3+skip).
- Ambulance: 8 hard scenarios (EPL off).

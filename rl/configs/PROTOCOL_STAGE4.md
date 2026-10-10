# Stage-4 Training Protocol — outgoing-lane observation

Branch `v2-junction-only` only; **NOT merged to main.** Exploratory. Frozen before any
stage-4 training; supersede with a new dated protocol if a change is needed, do not edit after
launch. Builds on `rl/configs/PROTOCOL_STAGE3B.md` (frozen) and the Part-B architecture audit.
Follows the CLAUDE.md provenance and metric policy rules.

Date frozen: 2026-10-10

## Purpose

The reward of stages 3 and 3b is `N_out − N_in` (signed zone pressure; `tls_env.py:174`), but
the observation contains **no outgoing-lane information** (audit Part B2): obs indices 0–28 are
the current phase, min/max-green timing, 7 incoming car-lane densities + 7 queues, 2 upstream
incoming approaches, tram features, and the tram-wait feature — nothing from the departure
lanes the reward's `N_out` term sums over. Stage 4 measures the effect of adding exactly that
missing information, **everything else identical to PROTOCOL_STAGE3B.md** (including the reward
and σ = 3.2080). Design reference: PressLight (Wei et al., KDD 2019) includes outgoing-lane
vehicle counts in the RL state.

## The single change

`EnvConfig.obs_outgoing = True` (default False). When True, the observation appends, **after
index 28**, one feature per departure (outgoing) lane used by the reward — the dedup
`getControlledLinks` out-lanes of the target TLS, including the two tram exit lanes
(`tls_env.DEPARTURE_LANES`, 9 lanes, asserted equal to `ZoneFeatureComputer._departure_lanes`
at runtime): the number of vehicles within 200 m downstream of the junction on that lane
(same counting as `_outgoing_zone_count`, `tls_env.py:253-263`) divided by that 200 m
segment's capacity, normalised **exactly as the incoming densities**
(`cap = min(len,200)/(MIN_GAP+mean_veh_len)`, `min(1, n/cap)`;
`ZoneFeatureComputer.outgoing_density`, reusing `per_lane_density_queue`'s formula).

Observation dimension **29 → 38**. Appended-lane order (obs[29..37]): `91763916#7_0`,
`336112873#8_0`, `963338738#3_1`, `91763930#6_0`, `91763916#7_1`, `91763916#7_2`,
`963340892#14_0` (tram T3:0 exit), `963338738#3_0`, `963340891#6_0` (tram T3:1 exit).

**Identity guarantee (verified before training):** with `obs_outgoing=True` vs the stage-3b
setup, `obs[0:29]` is bit-identical and `action_masks()` is identical at every step of a
720-step fixed-action probe (masks read only obs[3], obs[4], obs[28]); with the flag default
False the golden regression on the original net is unchanged (PASS 821/20.65/8.73).

Nothing else changes: network `sumo/v2s/`, demand generator, 50 km/h speeds, reward
(`N_out − N_in`, σ = 3.2080 via `reward_scale`), 3 actions, min/max-green masks, tram-service
rule (T_max 60), hyperparameters, 200 000 timesteps, checkpoint interval 10 000, seed wiring
(one `--seed` → RL algo, SUMO seed, demand `default_rng(1000+seed)`), and the selection rule
(incl. the earliest-step tie-break).

## Variants

**V4mg60** (max green 60) and **V4mg40** (max green 40), seeds 0/1/2, same seed wiring as
stage 3b — so each V4 run is paired with the stage-3b run of the same variant and seed (same
demand sequence and SUMO randomness). Trainer `rl/train_stage4.py` (copy of
`rl/train_stage3b.py` with `obs_outgoing=True` and the stage-4 variant names/paths; reward
scale σ = 3.2080 unchanged).

## Collapse probe and flag

Exactly as in stage 3b: `rl/analysis/collapse_check.py` (one probe episode 2x / val seed 101 /
08:00, same setup as selection), flag = unmasked argmax is the same action in ≥ 95 % of
decisions. Run on every stage-4 checkpoint (`rl/results/stage4_collapse.csv`). collapse_check
reads the model's own observation dimension, so it covers the 38-dim obs unchanged.

## Checkpoint selection

Identical rule to PROTOCOL_STAGE3B.md: validation 1x/2x/3x × seeds 101,102 (seed = SUMO and
demand seed), window 08:00–09:00, mask active, E3 override; among zero-gridlock checkpoints the
lowest mean car E3; earliest-step checkpoint on a tie. Validation seeds never the eval seeds.

## Evaluation

Exactly as PROTOCOL_STAGE3B.md: levels 1x–3x, eval seeds 42–51 (SUMO+demand), both windows,
paired design, metrics incl. collisions, teleports, signal safety, gridlock share; mask active
(trained regime). Reported for every cell **both with all episodes and with gridlocked episodes
excluded** (clearly labelled), **plus per-seed means** for car E3 and tram delay (stage-3b
seeds differed strongly). Summary CSV `rl/results/stage4_summary.csv`; raw CSVs
`rl/results/stage4/` (gitignored).

## Comparisons to report

- **V4 vs V3b** of the same variant, per seed and pooled.
- **V4mg60 vs Max-Pressure mg60** and **vs actuated_y3s**; **V4mg40 vs Max-Pressure mg40**
  (reused v2net_c results, identical environment).
- Car E3 and tram delay as means with 95 % CI and paired differences (same seed+window) with
  95 % CI; gridlock counts per cell; collapsed runs/checkpoints per variant.

## Wording rule (fixed in advance)

A variant may be described as **"lower car delay than Max-Pressure"** at a demand level **only
if** the paired car-E3 difference over **all** episodes has a 95 % CI **entirely below 0**
**AND** the variant has **no more gridlocked episodes than Max-Pressure** at that level. Tram
delay is reported alongside and never omitted. Otherwise the results are described as measured
without that claim.

## Status / assumptions

No success threshold; the outcome is reported as measured. Turning shares are synthetic
(PROVISIONAL); random uniform arrivals are a modelling assumption. **Stage-4 models are
candidates only and replace no existing model.** Timing gate: if all 6 runs would exceed 10 h
(from a 20 000-step benchmark × configured total_timesteps), STOP and report. ≤ 4 parallel
workers; no pgrep polling.

## Outputs

Checkpoints `rl/models/stage4/<variant>_s<seed>/` (untracked); per-episode training log with
the stage-3b columns (incl. raw and scaled per-step reward mean/std/min/max); selected models
copied to `rl/models/final/` as `V4mg60_s<seed>_<ckpt>.zip` / `V4mg40_...` (sha256 in its
README), no existing file overwritten; `rl/results/stage4_summary.csv`,
`rl/results/stage4_collapse.csv`, `rl/results/stage4_selected.json`,
`rl/results/stage4_val_*.csv`; `rl/models/stage4/` backed up as a tar.gz in
`~/blinding-lights-model-backup/` with sha256.

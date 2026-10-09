# Stage-3b Training Protocol — reward scaling

Branch `v2-junction-only` only; **NOT merged to main.** Exploratory. Frozen before any
stage-3b training; supersede with a new dated protocol if a change is needed, do not edit
after launch. Builds on `rl/configs/PROTOCOL_STAGE3.md` (frozen) and the stage-3 diagnosis
(`rl/results/stage3_diag.md`). Follows the CLAUDE.md provenance and metric policy rules.

Date frozen: 2026-10-09

## Purpose

To measure, under an otherwise identical setup, how dividing the training reward by a fixed
constant σ relates to (a) training stability — value divergence and the constant-action
collapse seen in V3mg60 s1/s2 in stage 3 — and (b) traffic performance. This is a measurement
of an association, not a controlled proof of cause.

## Identical to PROTOCOL_STAGE3.md except the reward scale

Everything in PROTOCOL_STAGE3.md is unchanged: environment (`sumo/v2s/` corrected net 50 km/h,
generated demand from `rl/make_v2_demand.py`, cut T3 trams, E3 free-flow override), algorithm
and all hyperparameters (MaskedDQN, lr 1e-4, batch 32, buffer 50 000, learning_starts 1000,
train_freq 4, gradient_steps 1, target_update 500, gamma 0.99, exploration 1.0→0.05 over
20 000 of 200 000 steps, net_arch [64,64]), observation (29-dim, mask on), action masks,
tram-service rule (T_max 60, w_tram 1), total timesteps 200 000, checkpoint interval 10 000,
**training seeds 0/1/2 with the identical seed wiring** (the one `--seed` feeds the RL
algorithm, the SUMO env, and the demand RNG `default_rng(1000+seed)`), the per-episode
uniform level draw over {1x,1.5x,2x,2.5x,3x} from the training demand-seed range
[500000,999999], and the **selection rule** (validation 1x/2x/3x × seeds 101,102, window
08:00–09:00, mask active; among zero-gridlock checkpoints the lowest mean car E3; **earliest
(lowest-step) checkpoint on a tie**) and the evaluation protocol (PROTOCOL_V2NET_C: levels
1x–3x, seeds 42–51 as SUMO+demand seed, both windows, paired design, metrics incl. collisions,
teleports, signal safety, gridlock share).

**The ONLY change:** the training reward is scaled

    r' = r / σ

applied per step at the point r is produced, via the existing `EnvConfig.reward_scale` field
(`tls_env.py:709-710`, `reward = reward / reward_scale`). The reward function, the reward
accumulation and the replay-buffer storage are otherwise unchanged. σ is **fixed for all six
runs** and is never recomputed per run or per episode.

### σ and its source (Step 1)

**σ = 3.2080.** Raw per-step rewards were not logged during stage-3 training, so σ was computed
from a probe: 5 episodes with the selected stage-3 **V3mg40_s0** model (`ck_40000_steps.zip`),
one each at 1x/1.5x/2x/2.5x/3x, demand seeds **500000, 500001, 500002, 500003, 500004**
respectively (from the training range [500000,999999], disjoint from the validation seeds
{101,102} and evaluation seeds {42–51}), window 08:00–09:00, `reward_scale=1.0`, recording the
raw per-decision reward returned by the training reward function (the same zone-pressure
reward stored in the replay buffer at the delta_time=5 s decision frequency). σ is the
standard deviation (ddof=1) of all 3600 recorded per-step rewards; mean −2.4753, min −18.0,
max 7.0. σ > 1, so scaling shrinks the rewards. (Probe code inline in the Step-1 run; the
scaled/raw per-step statistics are logged every stage-3b training episode for audit.)

## Variants

Two variants, identical to stage 3's two except the reward scale and the names:
**V3bmg60** (max green 60) and **V3bmg40** (max green 40). Both: mask ON, T_max 60, w_tram 1.
Trainer `rl/train_stage3b.py` (copy of `train_stage3.py` with `reward_scale=SIGMA` and
per-episode raw+scaled per-step reward logging; nothing else changed).

## Collapse flag and probe (Step 2) — shared by stage 3 and stage 3b

`rl/analysis/collapse_check.py`. For a checkpoint it runs ONE fixed probe episode (2x,
validation seed 101, 08:00 window, same env setup as selection: net `sumo/v2s/`, cut T3 trams,
mask active, tram_force on, E3 override) and reports: the distribution of the network's
**unmasked (pre-mask) argmax** action; the distribution of the **applied (post-mask)** action;
**mean |Q|** and the min/max Q over the episode; and the **collapse flag = the unmasked argmax
is the same action in ≥ 95 % of decisions**. The identical code and definition are applied to
every checkpoint of stage 3 (`rl/results/stage3_collapse.csv`) and stage 3b
(`rl/results/stage3b_collapse.csv`).

## How the outcome will be stated

Stability (number of collapsed runs and checkpoints, |Q| trajectories) and traffic performance
(car E3, tram delay, gridlock) are reported **separately**. A change in collapse frequency
between stage 3 and stage 3b is reported as an **association under this setup**, not as proof
of cause.

## Comparisons to report

- **V3bmg60 vs V3mg60** and **V3bmg40 vs V3mg40**, per seed (same seed = same demand and SUMO
  randomness) and pooled.
- Each 3b variant vs **Max-Pressure with the same max green** and vs **actuated_y3s** (reused
  v2net_c results, identical environment).
- Car E3 and tram delay as means with 95 % CI and paired differences (same seed+window) with
  95 % CI; gridlock share per cell; number of collapsed runs and checkpoints per variant.

## Status / assumptions

No success threshold; the outcome is reported as measured. Turning shares are synthetic
(PROVISIONAL); random uniform arrivals are a modelling assumption. **Stage-3b models are
candidates only and replace no existing model.**

## Outputs

Checkpoints `rl/models/stage3b/<variant>_s<seed>/` (untracked). Per-episode training log with
the stage-3 columns plus raw and scaled per-step reward mean/std/min/max. Selected models
copied to `rl/models/final/` as `V3bmg60_s<seed>_<ckpt>.zip` / `V3bmg40_...` (sha256 in its
README), no existing file overwritten. Raw eval CSVs under `rl/results/stage3b/` (gitignored);
tracked summary `rl/results/stage3b_summary.csv`; collapse table `rl/results/stage3b_collapse.csv`.
`rl/models/stage3b/` backed up as a tar.gz in `~/blinding-lights-model-backup/` with sha256.

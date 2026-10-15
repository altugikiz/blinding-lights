# All-red retraining study — Pre-registration (branch `allred-retrain`)

Frozen and committed **before any real training run**. Branch only; **not merged.** Follows
CLAUDE.md provenance/metric policy. Golden (821/20.65/8.73, all_red_s=0) PASS before/after the
code change; all-red unit tests PASS; smoke training run (all_red_s=3, training demand only, no
val/test seeds) ran without error and all-red transitions were confirmed in the training env.

## Reference configuration (now the default for this study)

All-red clearance of **3 s** after every 3 s yellow, before the next green, for **every
controller** (ITE/geometry-derived in PROTOCOL_ALLRED.md Step 0: uniform max over transitions,
W≤34.35 m, L=5.0 m, v=13.89 m/s). The safety overlay
`--collision.check-junctions true --collision.action warn` (verified dynamics-identical on a
0-teleport episode) and event logging are **on in every validation and test run**.

## One-change principle

RL retraining is identical to stage 3b (record below) **except** `EnvConfig.all_red_s=3`, applied
in the training env via the exact `evaluation._install_all_red` TrafficSignal patch (commit
9dce91b), reapplied each reset. **No** reward, observation, hyperparameter or σ change.

**Stage-3b training record (audited, unchanged except all_red_s):**
- Obs: v2 zone obs, **29 dims** (`obs_zone_m=200`, `obs_outgoing=False`), `act Discrete(3)`.
- Reward: zone pressure over 200 m (`reward_zone_m=200`), tram weighted `tram_reward_weight=1.0`,
  scaled `r' = r/σ`, **σ = 3.2080** (fixed, stage-3b Step-1 probe).
- Masks: `min_green=10`, `max_green` 40 or 60, tram service mask `tram_t_max=60`, `yellow_time=3`.
- DQN (MaskedDQN/MlpPolicy): lr 1e-4, batch 32, buffer 50 000, learning_starts 1000, train_freq 4,
  gradient_steps 1, target_update_interval 500, γ 0.99, exploration_fraction 0.1, eps 1.0→0.05.
- Total timesteps **200 000**, checkpoint every **10 000**; episode length 3600 s; **1 env**.
- Training demand: `make_v2_demand` on `sumo/v2s/`, levels {1,1.5,2,2.5,3}× uniform, demand seeds
  drawn from **500 000–999 999**, random tram window 06:30–20:30, cut T3 trams.
- Old wall-clock ≈ **45 min/run** (≈2700 s for 200 k steps; 277 episodes).

**Seed disjointness (verified):** training demand seeds 500 000–999 999 are disjoint from
validation 101/102 and from all test blocks 1001–1020, 2001–2020, 3001–3020, 5001–5020 and the
new **6001–6020** (all < 500 000). Test block **6001–6020 verified unused** across protocols,
demand files, result CSV seed columns and training configs.

## Training runs

V3b architecture, **max_green 40 and 60**, training seeds **0–4** → **10 runs**. Model names
**V3bAR_mg{40,60}_s{0..4}** (`train_allred_b.py`, out-dir `rl/models/allred_b/`). Old models
untouched; a pre-study backup of `rl/models/final/*.zip` with SHA256SUMS is in
`~/blinding-lights-model-backup/final_pre_allredb_20261014/` (V3bmg60_s0 hash 7a42656b… matches
the README table).

## Per-model diagnostics (all reported, none hidden)

Learning curves; collapse probe (`rl/analysis/collapse_check.py`: unmasked argmax ≥95% on the
fixed probe) under all_red_s=3; alternation-like flag (switch at first opportunity ≥95%) under
all_red_s=3.

## Validation

Seeds **101/102**, both windows, densities **1.5x and 2x**, all_red_s=3 — for all 10 models and
the classical baselines.

## Eligibility

A model is eligible iff: **not collapsed** AND **0 validation gridlocks** AND **0 validation
collisions/teleports**. Alternation-like models are eligible but **flagged**.

## Candidate selection

Among eligible models, keep those **non-dominated** on (validation mean car E3, validation mean
tram delay) against all eligible models and all baselines. If more than 3, keep the 3 with the
**lowest validation car E3**. If none, the study reports **"no eligible RL candidate"** and still
runs the test for baselines and zero-shot V3bmg60_s0.

## Classical tuning (same validation runs, all_red_s=3)

MP+pTSP D ∈ {50 m, 100 m, FULL} for mg40 and mg60, selected with the **PTSP rule**: lowest
validation tram delay among D whose car E3 is within **+0.5 s** of plain MP headlink of the same
mg; else lowest car E3. MP+TSP and plain MP headlink mg40/mg60 have no tunable parameter.

## Test

Fresh seeds **6001–6020**, both windows, densities **1x/1.5x/2x/2.5x/3x**, **n=40** per cell,
all_red_s=3. Controllers: RL candidates, all 10 retrained models (secondary), zero-shot
V3bmg60_s0, MP+pTSP (selected D, both mg), MP+TSP and plain MP (both mg).

## Hypotheses (primary at 1.5x/2x/2.5x; per RL candidate and per classical mg)

- **H1:** RL candidate dominates MP+pTSP.
- **H1-reverse (equal weight):** MP+pTSP dominates the RL candidate.
- **H2:** RL candidate dominates MP+TSP.

Dominance = **C1** (car E3 paired CI upper bound < +0.5 s) AND **C2** (tram paired CI upper bound
< 0) AND **C3** (gridlock ≤); each condition reported **separately**. With **k** candidates, use
paired **(1 − 0.05/k)** CIs (Bonferroni).

## Secondary

- **H3:** retrained candidate vs zero-shot V3bmg60_s0 (paired diffs).
- **Seed robustness:** for all 10 retrained models, per-density H1/H1-reverse/H2 condition
  outcomes on test (descriptive; fraction of seeds per outcome).
- **Safety** per controller × density: junction-internal collision warnings and
  not-cleared-at-green-onset (SAFETY_AUDIT code), collisions/teleports, phase switches/episode,
  with **Clopper–Pearson 95% CIs** on episode counts. No safety claim beyond description; fewer
  detected conflicts are **not** proof of safety.
- **1x and 3x:** descriptive only.

## Interpretation rules (fixed now)

- **H1 PASS** → under the all-red reference configuration, the retrained RL dominates tuned
  proactive TSP at that density **for these controllers, demand and seeds**.
- **H1-reverse PASS** → the reverse.
- **Neither** → report the trade-off **per condition** without an overall winner.
- **Seed robustness** is reported alongside any claim and must be stated in the thesis next to it.
- **No reruns, no parameter or model changes after seeing test results.**

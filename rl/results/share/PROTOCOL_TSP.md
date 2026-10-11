# MP+TSP comparison — Pre-registration (branch `tsp`)

Frozen and committed **before any evaluation run**. Branch only; **not merged.** No training;
no model/env/metric/result changed. Follows CLAUDE.md provenance and metric policy.

## Research question

Is V3bmg60_s0's advantage over Max-Pressure (lower tram delay, car delay non-inferior; see
RESULTS.md "Confirmatory test on fresh seeds") due to its **learned phase-selection policy**, or
only due to having **tram information + a tram rule** that plain Max-Pressure lacks? To isolate
this, MP+TSP is given **exactly** the RL controller's tram detection and tram-priority trigger,
with all other phase selection staying Max-Pressure's own logic.

## Step 0 findings (audit; read-only)

**(a) RL tram rule — what T_max=60 measures and how it forces.**
- Tram "wait" source: `ZoneFeatureComputer.tram_max_stopline_wait` (`rl/tls_env.py:242`). For
  each of the two tram approach lanes — **`963340892#11_0`** (T3:0 Müze→Varsak) and
  **`963340891#3_0`** (T3:1 Varsak→Müze) — a tram **counts as waiting** when it is within
  **near_m = 12.0 m** of the lane-end stop line **AND** speed **< 0.1 m/s**. While waiting, its
  wait accumulates **delta_time = 5 s** per decision; it is cleared the moment it stops waiting.
  The function returns the **max wait over trams**. So **T_max = 60 s is accumulated stopped
  time at the stop line**, not time since detection and not time since the tram phase was last
  served, pooled across both directions (whichever tram has waited longest).
- Forcing: `tram_mask.tram_service_mask` (`rl/tram_mask.py`), called by the env's
  `action_masks()` (`tls_env.py:794`). When `tram_max_wait >= T_max (60)` **AND** a switch is
  allowed (the base min/max-green mask has > 1 valid phase, i.e. `base.sum() > 1.0` — min_green
  met and the current phase not locked), the mask is reduced to **only phase 1** (Tram+rights,
  `GREEN_PHASE_STATES[1]`). The RL net reads the same trigger as obs feature 28 =
  `min(1, tram_max_wait/60)` and `_mask_from_obs` forces phase 1 when `obs[28] >= 1.0 &
  min_green_ok` (`rl/masked_dqn.py`) — identical condition. Otherwise the base mask is unchanged
  (the net/MP chooses freely among valid phases; **phase 1 is never pre-served on mere
  detection** — only forced at the 60 s threshold).
- Interaction: **min_green = 10 s** — no switch (hence no force) until the current phase has run
  10 s; **max_green = 40/60 s** — the current phase becomes invalid once elapsed ≥ max_green
  (forcing still only targets phase 1); **yellow = 3 s** inserted by sumo-rl on every phase
  change. The tram rule never overrides min_green.
- RL obs tram features (`tram_features_v2`, `tls_env.py`): per direction, nearest-tram distance
  to the stop line / `TRAM_DIST_NORM=600`, a stopped-at-line flag (dist ≤ 5 m & speed < 0.5),
  and (T3:0 only) an at-Meltem-stop flag; plus feature 28 = the normalised 60 s stop-line wait.

**(b) Did the existing MP baselines have the tram rule? NO.** In the confirmatory run every MP
is launched with `tram_service_mask=False, tram_force=False` (`rl/eval_confirm.py:100-101`
headlink, `:104-106` full), and `MaxPressureController` (`rl/max_pressure.py`) has **no tram
forcing** — it only includes the tram lanes in the pressure score, so phase 1 is chosen only if
its Max-Pressure score wins, never forced. **The 3x MP tram delay ~186–190 s is two compounded
effects:** (1) rule absent → tram delay rises monotonically with density even with no gridlock
(MP mg60 non-gridlocked tram 17→59→74→**90 s** at 1x→3x; measured from the confirm per-episode
data); (2) the **2/40** gridlocked 3x episodes have tram delay ≈ **1997 s** (a tram never
cleared), pulling the all-episode mean from 90 to ~190 s.

**(c) Golden regression** (821 / 20.65 / 8.73): **PASS** before any change.

## MP+TSP rule as implemented (`rl/mp_tsp.py`, `MPTSPController`)

MP+TSP subclasses `MaxPressureController` (headlink or full mode, unchanged) and, at each
decision: (1) reads `base = enforcer.get_mask()` (the same min/max-green mask RL uses);
(2) computes `tram_max_wait = ZoneFeatureComputer.tram_max_stopline_wait(wait_state, 5)` — the
**identical** function, lanes, near_m=12, speed<0.1, delta_time=5 as the RL obs; (3) sets
`switch_allowed = base.sum() > 1.0` (identical to `tls_env.action_masks()`); (4) `mask =
tram_service_mask(base, tram_max_wait, 60, switch_allowed)` — the **identical** function the RL
env calls; (5) picks `argmax` Max-Pressure score over the valid phases of `mask` (MP's own
logic; ties → lower index). Thus when the RL rule forces phase 1, MP+TSP serves phase 1; else
MP+TSP is plain Max-Pressure. One fixed rule, **no tunable parameters, no seed tuning**. The RL
rule is reproducible identically for MP (it depends only on SUMO state + `tram_mask`, no
RL-internal state), so no STOP was required. min_green 10, max_green mg40/mg60, yellow 3 s,
decision interval 5 s as the RL env. Unit tests (`rl/analysis/test_mp_tsp.py`): min_green never
violated + yellow inserted + no conflicting green (`check_states` total 0); forcing occurs only
where `tram_wait ≥ 60` and always serves phase 1; MP+TSP == plain MP on a tram-free episode —
**ALL PASS**; golden **PASS**.

## Hypotheses (fixed before runs)

- **H1 (primary):** **V3bmg60_s0 dominates MP+TSP headlink** (both mg40 and mg60) at
  **1.5x, 2x, 2.5x**, using the PROTOCOL_CONFIRM.md dominance definition: car E3 **non-inferior**
  (paired candidate−baseline 95% CI upper bound **< +0.5 s**) **AND lower tram delay** (paired
  95% CI upper bound **< 0**) **AND** gridlock count **≤** the baseline's, at that density.
- **H2 (secondary):** **MP+TSP reduces tram delay vs plain MP** (same mode and max green); the
  car-E3 cost is reported as paired diffs with 95% CI. Reported per density, no dominance claim.

Secondary controllers reported (no claims beyond H1/H2): **V4mg60_s0**, **MP-full+TSP
mg40/mg60**, **plain MP headlink mg40/mg60**, **plain MP-full mg40/mg60**. Every hypothesis is
reported **PASS/FAIL regardless of direction**; the 1001–1020 confirmatory results remain the
reference and are not replaced. **No model selection, no threshold choice, no reruns** based on
results. Fixed models from `rl/models/final/` (sha256 verified vs README): **V3bmg60_s0**
`7a42656b…` (ck_200000), **V4mg60_s0** `c23fc8bd…` (ck_180000).

## Design (mirrors PROTOCOL_CONFIRM.md exactly except the seeds)

- Env `sumo/v2s/`, generated demand (`make_v2_demand`), cut T3 trams, E3 override
  `jcd_free_spd` (car lanes 13.89 m/s); mask/tram params as the confirm run.
- Densities **1x, 1.5x, 2x, 2.5x, 3x**; both windows **08:00–09:00 and 17:00–18:00**; paired
  design (every controller sees the same demand file per (seed, window, level)).
- **Fresh demand+SUMO seeds 2001–2020** (verified never used before: no demand file and no
  protocol/result references them; 42–51, 101/102, 1001–1020 and 500000–500004 were the prior
  seeds). 20 seeds × 2 windows = **40 episode pairs per cell**.
- Metrics (same code path): car **E3** (JCD, `jcd_free_spd` 13.89), tram JCD delay, gridlock =
  arrived cars < 90% scheduled, collisions, teleports, signal-safety; means + 95% t-CI; paired
  diffs with 95% CI.
- Controllers: V3bmg60_s0, V4mg60_s0, MP+TSP headlink mg40/mg60, MP+TSP full mg40/mg60, plain
  MP headlink mg40/mg60, plain MP-full mg40/mg60 (12 controllers).

## Outputs

`rl/results/tsp/per_episode.csv`, `rl/results/tsp/tsp_summary.csv`,
`rl/results/tsp/tsp_paired_diffs.csv` (tracked); raw per-episode files and demand gitignored.
A "TSP comparison" section in RESULTS.md and a CLAUDE.md "Current state" update. Turning shares
synthetic (PROVISIONAL); random uniform arrivals a modelling assumption.

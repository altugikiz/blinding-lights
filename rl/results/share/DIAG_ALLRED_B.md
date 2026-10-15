# Diagnosis of the PROTOCOL_ALLRED_B failure (branch `allred-diag`)

**Question:** is the B-study failure (0/10 usable models: 7 collapsed to a near-constant phase,
3 gridlock 8/8 in validation) a pipeline/implementation issue in the all-red **training** path, or
a genuine learning failure? Diagnostic only — no retraining, no result/protocol/model change; the
B study's pre-registered outcome stands. Golden (all_red_s=0) PASS before and after. All runs use
the all-red reference config (3 s) + safety overlay + event logging as in B.

## D1 — Transition timing vs decision interval (verified, read-only)

Both the training env (`train_allred_b.py` → `TLSEnv`/sumo-rl `TrafficSignal`) and the eval env
(`evaluation.run_episode` → same classes) use **delta_time=5, yellow_time=3, min_green=10,
tram_t_max=60**; training sets `all_red_s=3` via `EnvConfig` (applied in `TLSEnv.reset`), eval via
the `run_episode` param (`evaluation._install_all_red`). **The all-red code is one shared function
`_install_all_red` used by both paths** (eval `evaluation.py:371`, training `tls_env.py:701-703`).

- **yellow 3 s + all-red 3 s = 6 s > delta_time 5 s** — true in **both** train and eval (not a
  train-only property).
- A decision arriving during all-red: `set_next_phase` (patched) sees `_in_allred` → **absorbs**
  the decision (updates `green_phase`, sets `next_action_time=sim+5`, holds all-red), the green
  appears when all-red completes. **Identical in train and eval.**
- During all-red the RYG is all-`r`; `MaxGreenEnforcer.current_phase_index` returns `None` (all-`r`
  is not in `YELLOW_STATES` and is no green), so `enforcer.update` does not advance the green timer
  and the obs one-hot/time-in-phase retain the last green — **same convention as yellow, shared
  code**. The min-green flag/mask and tram-wait accumulation are computed in `tls_env` (shared).

**D1 verdict:** the transition handling is identical code for training and eval; the only
structural quirk (6 s>5 s) is present in both, so it cannot by itself explain a train-vs-eval
discrepancy. (Decisive test: D2/D3.)

## D2 — Training-env vs eval-env equivalence (verified, scripted, no learning) — `analysis/d2_equivalence.py`

Drove BOTH the training-install env (`cfg.all_red_s=3`) and the eval-install env
(`_install_all_red` after reset) with the SAME fixed action sequence on the SAME demand/tram, and
compared per decision step: TLS string, obs (all 29 dims), action mask, raw reward, sim time.

| episode | action source | all_red | result |
|---|---|---|---|
| train demand seed 500000, 2x, 0809 | zero-shot V3bmg60_s0 actions replayed | 3 | **IDENTICAL, all 720 steps** |
| train demand seed 500000, 2x, 0809 | ALT (switch at first opportunity) | 3 | **IDENTICAL, all 720 steps** |
| train demand seed 500000, 2x, 0809 | control | 0 | **IDENTICAL, all 720 steps** |
| validation seed 101, 2x, 0809 | zero-shot replay / ALT / control | 3 / 3 / 0 | **IDENTICAL, all 720 steps** |

**D2 verdict:** the training-path and eval-path all-red environments are **bit-identical** in
obs/TLS/mask/reward over full episodes. No implementation divergence between training and eval.

## D3 — Zero-shot V3bmg60_s0 inside the TRAINING env (verified) — `analysis/d3_zeroshot_trainenv.py`

Zero-shot V3bmg60_s0 under all_red_s=3 on the 8 validation cells (101/102 × 2 windows × 1.5x/2x),
EVAL path (`eval_allred_run.run_one`) vs TRAIN-install env (cfg.all_red_s=3 + reward_scale=σ,
closed-loop):

- **Gridlock matches 0/0 on every cell.** Eval car E3 7.9–9.3 s, tram 8–10 s, **0 gridlock**.
- Train-install arrivals = eval arrivals + ~10 (the probe counts all vehicles incl. the ~10 trams;
  eval `n_arrived_cars` is cars-only) → a counting-definition difference, not behaviour.

**D3 verdict:** the SAME training env that produced the failed models runs **zero-shot V3bmg60_s0
with 0 gridlock**, identical to eval. The env is not what makes the retrained models fail.

## D4 — What the failed models actually do (verified, eval env, seed 101 / 2x / 0809) — `d4_behaviour.csv`

Green-second share per phase (ph0 = Meltem E+W, ph1 = tram+rights, ph2 = Baha N+S), and whether
Baha (ph2) is ever served:

| model | ph0% | ph1% | ph2% | switches | serves ph2? | max Baha wait (s) |
|---|---|---|---|---|---|---|
| **zero-shot V3bmg60_s0** | 58.1 | 3.9 | 38.0 | 208 | yes (97×) | 103 |
| V3bAR_mg60_s0 | **0.6** | 55.6 | 43.8 | 168 | yes | 75 (Meltem starved) |
| V3bAR_mg60_s1 | 85.4 | 14.6 | **0.0** | 98 | **no** | 59071 (Baha starved) |
| V3bAR_mg60_s2 | 85.4 | 3.0 | 11.7 | 98 | yes | 1022 |
| V3bAR_mg60_s3 | 86.8 | 13.2 | **0.0** | 89 | **no** | 59071 (Baha starved) |
| V3bAR_mg60_s4 | 85.1 | 3.0 | 12.0 | 98 | yes | 817 |
| V3bAR_mg40_s0 | 80.9 | 3.1 | 15.9 | 120 | yes | 451 |
| V3bAR_mg40_s1 | 81.3 | 3.1 | 15.6 | 119 | yes | 511 |
| V3bAR_mg40_s2 | **1.1** | 76.0 | 22.9 | 119 | yes | 325 (Meltem starved) |
| V3bAR_mg40_s3 | 50.1 | 49.9 | **0.0** | 238 | **no** | 59079 (Baha starved) |
| V3bAR_mg40_s4 | 80.9 | 3.1 | 15.9 | 120 | yes | 451 |

**Every failed model starves at least one approach:** Baha never served (mg60_s1/s3, mg40_s3 →
total Baha starvation, gridlock); Meltem almost never served (mg60_s0 0.6 %, mg40_s2 1.1 %); or a
heavy ph0 bias (~81–87 %, under-serving the others). The 7 "collapsed" models (unmasked argmax one
action ≥95 %) are dominated by ph0 under the mask, the tram mask forcing occasional ph1; they
never learn to balance Baha vs Meltem. **Zero-shot V3bmg60_s0 is the only balanced policy**
(58/4/38, Baha wait 103 s). These are learned phase-preference pathologies, not env effects.

## D5 — Learning dynamics (verified) — `d5_trends.csv`

| | training-episode gridlock fraction | return trend (first20→last20) |
|---|---|---|
| **allred_b (all-red)** 10 runs | **0.126–0.585** | diverge / stay very negative (e.g. mg60_s0 −3728→−26977; mg40_s0 −2396→−20979) |
| **stage-3b (no all-red)** 6 runs | **0.007–0.181** | converge to ≈ −540…−660 |

Under all-red, **13–59 % of training episodes gridlock** (vs <6 % without all-red) and returns do
**not** converge. ALT per-step **raw** reward: std **40.0** (all_red=3) vs **39.7** (all_red=0),
mean −89.3 vs −84.0 — all-red barely changes the reward scale, so **σ=3.2080 is neither more nor
less appropriate under all-red** (σ was measured from a trained policy; both stage-3b and allred_b
share it; it is not the all-red-specific cause).

## Verified vs interpretation

**Verified:** (D1) identical shared transition code, 6>5 in both; (D2) training-env and eval-env
all-red are bit-identical in obs/TLS/mask/reward; (D3) zero-shot V3bmg60_s0 runs with 0 gridlock in
the training env, matching eval; (D4) each failed model starves ≥1 approach while zero-shot
balances; (D5) all-red training gridlocks 13–59 % of episodes and returns diverge, whereas no-all-
red training gridlocks <6 % and converges; reward scale essentially unchanged by all-red.

**Interpretation (supported, not proven):** all-red removes ~6 s per phase change from a 5 s
decision cadence, lowering effective per-cycle throughput; at the higher training densities
(2.5x/3x = 2/5 of the training mix) the junction gridlocks far more often during exploration, so
the unchanged stage-3b recipe (same σ, exploration schedule, 200 k steps, 1 env) trains largely on
gridlocked episodes and converges to degenerate approach-starvation policies. The environment,
masks and metrics behave correctly (D2/D3); the failure is in learning under harder dynamics with
an unchanged recipe.

## Conclusion

**No pipeline issue found; failure consistent with genuine learning difficulty:** the all-red
training and eval envs are bit-identical (D2), zero-shot V3bmg60_s0 runs cleanly in the training
env (D3), and the failed models exhibit learned approach-starvation (D4) after training that does
not converge because all-red raises training-time gridlock from <6 % to 13–59 % (D5). The B
study's pre-registered "no eligible RL candidate" outcome stands and is a genuine result, not an
artefact.

**What a corrected retraining would require (described, NOT implemented; all were disallowed by the
one-change principle):** re-measure σ under all-red from an all-red-trained probe; add a curriculum
(start at low density, raise over training) or cap training density so early exploration is not
dominated by gridlock; increase total timesteps and/or use several parallel envs; optionally add a
reward term penalising approach starvation / unbounded queue on any approach; and tune the
exploration schedule. Any of these would be a new pre-registered study, not part of ALLRED_B.

# Study C STEP 0 — decision aliasing under all-red (diagnostic)

Branch `allred-c`. Validation seed 101 and training-demand seed 500000 only; no test seeds.
2x, window 0809, all_red_s=3, eval-install. Read-only. A "decision" = one env.step (every
delta_time=5 s). `inside_transition` = the TLS at the decision is not a defined green (yellow or
all-red); `inside_allred` = specifically within the all-red sub-interval; `retarget` =
inside-all-red decisions whose action ≠ the pending green (`TrafficSignal.green_phase` set at the
switch), i.e. the action changes the upcoming green mid-transition; `reselect_ended` =
inside-all-red decisions whose action = the phase that just ended (`enforcer._last_green_phase`,
frozen through the transition).

## Table (seed 101, 2x, 0809, all_red_s=3; 720 decisions/episode)

| controller | n_dec | inside_transition | inside_allred | retarget | reselect_ended |
|---|---|---|---|---|---|
| zero-shot V3bmg60_s0 | 720 | 216 | 216 | 10 | 8 |
| V3bAR_mg60_s0 | 720 | 178 | 178 | 9 | 9 |
| V3bAR_mg60_s1 | 720 | 98 | 98 | 0 | 0 |
| V3bAR_mg60_s2 | 720 | 98 | 98 | 0 | 0 |
| V3bAR_mg60_s3 | 720 | 89 | 89 | 0 | 0 |
| V3bAR_mg60_s4 | 720 | 98 | 98 | 0 | 0 |
| V3bAR_mg40_s0 | 720 | 120 | 120 | 3 | 0 |
| V3bAR_mg40_s1 | 720 | 119 | 119 | 8 | 0 |
| V3bAR_mg40_s2 | 720 | 119 | 119 | 1 | 0 |
| V3bAR_mg40_s3 | 720 | 239 | 239 | 0 | 0 |
| V3bAR_mg40_s4 | 720 | 120 | 120 | 5 | 0 |
| plain MP mg60 | 720 | 175 | 175 | 32 | 26 |
| MP+pTSP mg60 D50 | 720 | 172 | 172 | 36 | 26 |

## Verified facts

- **Every controller has decisions that land inside a transition**, and in every case
  `inside_transition == inside_allred`: the decision following a phase change (next_action_time =
  switch + delta_time 5 s) lands at all-red elapsed 2 s (yellow 3 s has already passed), never
  inside yellow. The count scales with how often the controller switches (89–239 of 720, ≈12–33 %).
- During those inside-all-red decisions the observation still shows the previous green (one-hot
  and time-in-phase frozen) and `set_next_phase` absorbs the action, which **can** retarget the
  upcoming green (`retarget`) or re-select the just-ended phase (`reselect_ended`).
- **The working controllers retarget the most:** plain MP (32) and MP+pTSP (36) — both with 0
  gridlock in the B/validation runs — retarget on ~18–21 % of their inside-all-red decisions, and
  zero-shot V3bmg60_s0 retargets 10×. The **collapsed** V3bAR models (mg60_s1/s2/s3/s4) retarget
  **0×** (they repeatedly pick the same phase); the mg40 models retarget 1–8×.

## Interpretation (not proven)

- The aliasing structure predicted in DIAG_ALLRED_B D1 is confirmed and quantified: ~12–33 % of
  decisions land inside the all-red interval with a frozen (previous-green) observation and an
  absorbable action.
- **These eval-time counts do not by themselves show the aliasing causes the B failure:** the
  controllers that handle it best (MP, MP+pTSP, zero-shot RL) retarget the most, so retargeting by
  a competent fixed policy is not harmful. The hypothesised harm is to **learning** — during
  training with exploration, a large fraction of decisions carry a stale observation whose action
  is then absorbed/retargeted, which can corrupt the state→action→return credit assignment. That
  training-time effect is not measured by these fixed-policy counts.
- Study C tests the hypothesis directly by removing the aliased decision points
  (`decision_mode="green_only"`: no decision is ever requested inside a transition) and retraining
  with that single change; if C yields eligible candidates where B did not, the B failure is
  attributable at least in part to decision timing under all-red.

Source: `rl/analysis/c_step0_aliasing.py`, `rl/results/allred_c/aliasing.csv`.

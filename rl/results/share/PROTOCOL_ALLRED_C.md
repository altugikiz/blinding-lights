# All-red retraining study C — Pre-registration (branch `allred-retrain`→`allred-c`)

Frozen and committed **before any training run**. Branch only; **not merged.** This protocol
**copies PROTOCOL_ALLRED_B.md and PROTOCOL_ALLRED_B_ADDENDUM.md in full** — all rules, eligibility,
candidate selection, Bonferroni, D re-selection, hypotheses (H1, H1-reverse, H2), secondary H3 and
seed robustness, safety, descriptive 1x/3x, and interpretation rules — **with only the differences
listed below.** Golden (all_red_s=0) PASS before/after; green_only unit tests PASS; smoke training
to follow. Follows CLAUDE.md provenance/metric policy.

## Motivation

- B outcome: **no eligible RL candidate** (7/10 collapsed, 3 gridlock 8/8 in validation).
- `DIAG_ALLRED_B.md`: the B failure is **not** a train/eval pipeline divergence (D2 bit-identical;
  D3 zero-shot runs clean in the training env); it is a genuine learning difficulty — all-red
  raises training-time gridlock from <6 % to 13–59 % and returns diverge (D5). D1 identified a
  decision-timing artefact: with yellow 3 s + all-red 3 s = 6 s > delta_time 5 s, the decision
  after every switch lands **inside the all-red interval** with a frozen (previous-green)
  observation and an absorbable/retargetable action.
- `ALIASING.md` (STEP 0): confirmed and quantified — ~12–33 % of decisions land inside all-red for
  every controller. (Interpretation caveat: fixed-policy retargeting is not itself harmful — the
  best controllers retarget most — so C tests the *learning-time* effect.)

## The ONE change vs B

**`decision_mode="green_only"`** for training AND for every controller in validation and test. On a
phase change the env runs the whole yellow + all-red with **no decision requested**, returning at
the first second of the new green (next_action_time = switch + max(delta_time, yellow+all_red)); no
decision ever lands inside a transition, so no stale-obs action can retarget a green mid-transition.
At all_red_s=0 this is identical to legacy. Green-time accounting (enforcer min/max green, tram 60 s,
MP+pTSP check-in/out and max-green bound) is **unchanged** — counted per decision in delta_time
units exactly as B; only a switch step's duration is variable (semi-MDP), reward computed at step
end with the existing definition, **γ unchanged**. Everything else in training is identical to B:
stage-3b recipe, **σ=3.2080**, 200 000 steps, checkpoint 10 000, seeds **0–4**, max_green 40 and 60,
obs 29-dim, reward, hyperparameters, demand (`make_v2_demand`, levels {1,1.5,2,2.5,3}×, demand seeds
500 000–999 999). **Model names `V3bARC_mg{40,60}_s{0..4}`** (`train_allred_c.py`,
out-dir `rl/models/allred_c/`). Old models untouched; backups + sha256 as in B.

## Differences in the evaluation configuration

- **All validation and test runs use `decision_mode="green_only"`, all_red_s=3**, with the safety
  overlay (`--collision.check-junctions true --collision.action warn`, dynamics-identical — G4) and
  event logging on, exactly as B otherwise.
- **Zero-shot V3bmg60_s0 is evaluated under green_only** as a reference (secondary, **not** a
  candidate; same role as in B's addendum §2).
- Validation seeds stay **101/102** (both windows, 1.5x and 2x).
- **Test seeds: fresh block 7001–7020** (verified unused across protocols, demand files, result CSV
  seed columns and training configs). Both windows, densities 1x/1.5x/2x/2.5x/3x, n=40 per cell.

## Unchanged from B (restated for bindingness)

Eligibility (not collapsed AND 0 validation gridlocks AND 0 validation collisions/teleports;
alternation-like eligible but flagged). Candidate selection (eligible RL non-dominated on validation
mean car E3 & tram delay vs all eligible models and the baseline set = selected-D MP+pTSP per mg +
MP+TSP mg40/mg60 + plain MP mg40/mg60; if >3 keep 3 lowest val car E3; ties per addendum §4; if none
"no eligible RL candidate" and the test still runs for baselines + zero-shot). Classical D selection
(PTSP rule, addendum §6), independently for mg40 and mg60. Test controllers: RL candidates, all 10
retrained (secondary), zero-shot V3bmg60_s0, MP+pTSP (selected D) mg40/mg60, MP+TSP mg40/mg60,
plain MP mg40/mg60. Primary (1.5x/2x/2.5x) per RL candidate × classical mg: H1 (RL dominates
MP+pTSP), H1-reverse (MP+pTSP dominates RL), H2 (RL dominates MP+TSP); dominance = C1 (car E3 paired
CI upper < +0.5 s) ∧ C2 (tram paired CI upper < 0) ∧ C3 (gridlock ≤), reported separately; with k
candidates use paired (1 − 0.05/k) Bonferroni CIs. Secondary: H3 (each candidate vs zero-shot),
seed robustness for all 10 retrained, safety (junction-internal collision warnings,
not-cleared-at-green-onset via the SAFETY_AUDIT code, collisions/teleports, phase switches/episode,
Clopper–Pearson CIs). 1x and 3x descriptive only. No reruns or changes after seeing test results.

## Interpretation addition (fixed now)

- If **C yields eligible candidates where B did not**, the thesis reports that the B failure is
  **attributable at least in part to decision timing under all-red** (the green_only fix).
- If **C also fails** (no eligible candidate, or candidates that do not change the B conclusions),
  the failure is reported as **robust to this fix**, and further changes (density curriculum, warm
  start from a no-all-red model, reward shaping against approach starvation) are **named as future
  work, not run** in this study.
- All B interpretation rules (H1/H1-reverse/H2 wording, seed robustness stated next to every claim,
  "fewer detected conflicts are not proof of safety") carry over unchanged.

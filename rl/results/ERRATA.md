# Errata — RL observation / reward / mask and green-timing audits

Documentation-only corrections from two read-only audits (no experiment was re-run; no model,
result data file, or historical protocol text was changed). Evidence files:
`rl/results/spec_audit/SPEC_AUDIT.md` and `rl/results/green_timing/GREEN_TIMING.md`.

## E1 — Reward wording (vs code)
Protocols (PROTOCOL_STAGE2/STAGE3) describe the reward as **"pressure (in − out)"** with **"the
tram counted w_tram× in the incoming term."** The code (`tls_env.py`) computes
**reward = zone_pressure = out − in** (maximised), and trams are **not** in the base
incoming/outgoing vehicle counts (they sit on separate tram lanes); the tram term is
**`reward -= (w − 1)·n_tram`**. Therefore the **effective tram weight is (w − 1)**, i.e. **0 at
w = 1**. The reward used in every study is as implemented; only the protocol prose is imprecise.
Evidence: SPEC_AUDIT.md (STEP 1/2, reward rows).

## E2 — Scope of "trams contributed 0 to the reward"
Correct where this was stated as "all earlier RL studies." It holds **only for the v2s studies
with `tram_reward_weight = 1.0`**: stage 3, stage 3b, the all-red sensitivity test, all-red B,
all-red C, and zero-shot V3bmg60_s0 (tram term = (1−1)·n = 0). It is **false** for the stage-1/2
variants on the legacy network — **V3 (w_tram 50), V4a (10), V4b (50)** had effective tram weights
**49 / 9 / 49**. **Study D** weights 10 / 30 / 100 give effective weights **9 / 29 / 99** (one less
than the nominal w). Evidence: SPEC_AUDIT.md "Required correction"; `train_stage1.py:46,49,50`.

## E3 — min_green / max_green semantics
The documented **"min_green 10 s"** is a threshold on the **decision counter**
(`MaxGreenEnforcer._phase_elapsed`, advanced in 5 s decision steps and not advanced during
yellow/all-red), **not** a guaranteed 10 s of true green. All non-actuated controllers (RL, plain
MP, MP+TSP, MP+pTSP, ALT) share this timer; actuated programs are SUMO `fixed_ts` (min/max from the
add-file). Measured true green durations (576 deterministic re-runs, all matching stored results;
GREEN_TIMING.md):
- **legacy, no all-red** (confirm/TSP/PTSP): median true green **12 s**, **~0.4 %** of greens
  < 10 s. Rare greens as short as **2 s** (≤0.2 %); **cause not determined** from
  `green_summary.csv` (consistent with a decision boundary falling ~2 s after green onset, not
  verified).
- **legacy, all-red 3 s** (Study B): median **9 s**, **68–89 %** of greens < 10 s.
- **green_only, all-red 3 s** (Studies C/D): median **10 s**, **≤0.2 %** of greens < 10 s.
- **No green exceeded max_green** in any configuration (the mask caps it).
- **Final configuration (green_only + all_red_s=3), FINAL_AUDIT re-run (ITEM 3, 96 cells, RL
  V3bD_w30_mg60_s0 and MP+pTSP mg60 D100):** every green shorter than 10 s observed — **0.14 %** of
  greens (25 of 17 835), floor **5 s** — is an **episode-end truncation** (a green still running when
  the 3600 s sim ended); **no rule- or controller-ended green < 10 s**. All 48 no-ambulance cells
  reproduced the stored Study D test metrics (determinism MATCH); yellow 3 s + all-red 3 s on every
  transition, 0 conflicting green, 0 over-max. See `rl/results/final_audit/FINAL_AUDIT.md`.

## E4 — Affected conclusions
- **All-red sensitivity test** (PROTOCOL_ALLRED, seeds 5001–5020) and **Study B** ran under
  legacy + all-red, i.e. with **predominantly sub-10 s greens for all controllers**. Their verdicts
  are **within-configuration fair** (every controller used the same timer) but were obtained
  **outside the documented min-green spec**.
- **Study C "one change vs B":** `decision_mode=green_only` changed **both** the decision timing
  (no decision inside a transition) **and** the effective min green (true greens restored from
  median ~9 s / mostly sub-10 s under B to median ~10 s / ≥99.8 % ≥10 s under C). The **B→C
  improvement cannot be attributed to decision timing alone** — the restored green durations are a
  second consequence of the same one-line change. (It is still a single code change.)
- **Studies C and D** ran with **spec-compliant greens**; their conclusions are **not affected**.

## E5 — Study D safety note (verified from `study_d/per_episode.csv`)
The 10 normal-lane collisions (overlay `collision.action=warn`) occurred in **4 episodes**:
`mptsp_mg60` 3x seed 8006/1700 (3), `V3bARC_mg60_s3` 3x seed 8012/1700 (2),
`V3bD_w100_mg40_s0` 3x seed 8003/1700 (3), `V3bD_w100_mg60_s1` 2x seed 8018/0809 (2). **None in the
three selected Study-D candidates** (V3bD_w10_mg60_s0, V3bD_w30_mg60_s0, V3bD_w100_mg60_s3). 0
teleports across all 7600 episodes.

## Limitations note — Ambulance rule (final configuration, not an erratum)
These are scope limits of the accepted ambulance re-evaluation (RESULTS.md "Ambulance rule — final
configuration"), recorded for honesty; no result changed.
- **Precedence not triggered in the study, verified in the audit.** The 1920 test episodes never
  produced a coincidence (`summary.csv` tram_postponed = 0 everywhere; ambulance and tram force never
  co-occurred), so test T3 was not exercised there. The ambulance-first / tram-postponed-then-served
  precedence was then verified by **3 deterministic constructed coincidence scenarios in FINAL_AUDIT**
  (ITEM 5; phase-0 and phase-2 ambulances; all PASS — ambulance first, tram postponed then served,
  yellow 3 s + all-red 3 s, no conflicting green, no rule-ended green < 10 s).
  See `rl/results/final_audit/FINAL_AUDIT.md`.
- **Arrival phase ON-only.** The ≈62 % red / ≈38 % green arrival mix was measured **only with the
  rule ON**; it was **not measured OFF** (`arrival_phase.csv` OFF rows 0/0) — a measurement
  limitation, not a result.
- **Conservative green floor.** The rule by design **never ends a green before 10 s true green**;
  the residual ON zone time-loss (≈3.4–5.6 s) partly reflects this choice, not an inherent floor.

## E6 — `LINK_MOVEMENTS` movement labels (2026-12-06, branch `real-plan-prep`)
`rl/approach_defs.py` `LINK_MOVEMENTS` gave wrong movement **text labels** for 14 of the 21 TLS
links. The (from-edge, from-lane, to-edge) tuples were correct. Labels were corrected to SUMO's
connection `dir` in `sumo/v2s/osm.net.xml.gz` (verified with sumolib: 0 mismatches after the fix;
mapping table in `sumo/data/real_signal_plan/REAL_PLAN_ANALYSIS.md` §1). Only the labels changed.

| link | approach | old label | new label |
|---|---|---|---|
| 0 | north | straight | right |
| 1 | north | U-turn | straight |
| 3 | north | right | U-turn |
| 8 | east | U-turn | left |
| 9 | east | left | U-turn |
| 10 | tram | tram-T3:0 | tram westbound |
| 11 | south | left | right |
| 12 | south | right | straight |
| 13 | south | straight | left |
| 15 | west | straight | right |
| 16 | west | U-turn | straight |
| 18 | west | right | left |
| 19 | west | left | U-turn |
| 20 | tram | tram-T3:1 | tram eastbound |

Unchanged: 2 left, 4 right, 5/6/7 straight, 14 U-turn, 17 straight.

**Effect on logic and on study results: none.** A repo-wide grep (`grep -rn LINK_MOVEMENTS`) finds
these consumers:
- `ambulance_rule.py:77` matches links by (from-edge, to-edge) only; the label is unpacked and
  ignored.
- `make_v2net_routes.py:28`, `analysis/gridlock_diag.py:47,51`, `analysis/demand_saturation.py:61,67`
  and `analysis/v2net_checks.py:38` use the label only through `.startswith("tram")`. The tram
  labels still start with "tram", so the filter is unchanged.
- `analysis/safety_audit.py:30` imports it and does not use it.
- No controller, environment, reward, observation, mask, metric or gridlock rule reads the labels.

No study result (E3, tram delay, gridlock, hypothesis verdicts) depends on them.

**Effect on descriptive text/tables: yes, old names in these existing outputs (left unchanged):**
- `rl/results/demand_saturation.md` per-movement tables. There, `meltem_west` "straight" =
  straight + right merged (both old labels were "straight"; e.g. 107 at 1x), "left" is the west
  U-turn, and "right" is the west left. The other approaches' names are permuted in the same way
  as in the table above.
- `rl/results/v2net_checks.md`: the collision/teleport table movement column (e.g.
  "baha_south/right" is the south straight, "baha_north/U-turn" is the north straight) and the
  text "meltem_west-left", which is the west U-turn.
- `rl/results/ambulance_followup.md`: "Link 13 (straight)" is the south left; "Link 19 (left)" is
  the west U-turn.
- Console output of `rl/m2_diag.py` (head-vehicle movement column).

The counts and link indices in these files are correct; only the movement names are wrong. To
translate an old name, use the table above.

## E7 — Masked DQN never explored after warm-up (2026-12-06, branch `real-plan-study`)
**Finding (code-verified, read-only).** SB3 explores in `DQN.predict` (ε-greedy:
`if not deterministic and np.random.rand() < self.exploration_rate`), which
`OffPolicyAlgorithm._sample_action` calls with `deterministic=False` once
`num_timesteps ≥ learning_starts`. `MaskedDQN.predict` (`rl/masked_dqn.py`, unchanged in every
commit that touched it: f48413b, a47bf01, d5d4148, e365ee1) overrides it with a masked argmax and
never reads `exploration_rate`. Therefore **every RL training that used `MaskedDQN` explored only
during the 1 000-step random warm-up** (`learning_starts=1000`, unmasked uniform actions); after
that the policy was always greedy, and the configured ε schedule (1.0 → 0.05 over the first 10 %
of training, `exploration_fraction=0.1`; 0.3 in the V1 pilot) had **no effect**.

**Affected trainings** (all use `MaskedDQN(`): the V1 pilot (`train_v1_pilot.py`, N-tasks),
`train_n3_sanity.py`, stage 1 and stage 2 (`train_stage1.py` via `launch_stage1.sh` /
`launch_stage2.sh`), stage 3 (`train_stage3.py`), stage 3b (`train_stage3b.py`), stage 4
(`train_stage4.py`), all-red B (`train_allred_b.py`), Study C (`train_allred_c.py`) and Study D
(`train_study_d.py`). **Not affected:** the earlier plain-SB3 `DQN` trainings (`train_dqn.py`,
`dqn_shared.py` users `train_seeds.py` / `train_long.py`, `train_l2_reg.py`, `train_dropout.py`,
`train_lr_search.py`, `train_checkpoint_only.py`, `train_ambulance*.py`, `finetune_*.py`,
`train_domain_random.py`, `train_fairness.py`), which use SB3's own ε-greedy `predict`.

**Affected results** (every RL result produced with the models above):
- `rl/results/RESULTS.md` sections "N-Task: Why the pilot did not learn", "Stage 1 results",
  "Stage 1 analysis (S1-S6)", "Stage 2 results (V0-V4)", "Ambulance priority rule (provisional
  network)" (RL rows), "Junction-only network, zero-shot" and the following v2net sections (RL
  rows), "Stage 3", "Stage 3b", "Stage 4", "Single-junction controllers, all stages",
  "Confirmatory test on fresh seeds", "TSP comparison", "Proactive TSP comparison", "All-red
  sensitivity" (zero-shot V3bmg60_s0), "All-red retraining study (B)", "Study C", "Study D",
  "Ambulance rule — final configuration" (RL rows), and the "Final audit" summary.
- Final audit: `rl/results/final_audit/FINAL_AUDIT.md`, `MANIFEST.md`, `item1_chain.json`,
  `item2_selection.json` (ITEM 2 "DQN training consistency" did not check exploration).
- Per-study result directories and training logs: `rl/results/stage3*/`, `stage4/`, `confirm/`,
  `tsp/`, `ptsp/`, `allred/`, `allred_b/`, `allred_c/`, `study_d/`, `ambulance_final/`,
  `stage1_*_train.csv`, `stage2_*_train.csv`, `stage3*_train.csv`, `stage4_*_train.csv`,
  `allred_b_*_train.csv`, `allred_c_*_train.csv`, `n3_*_train.csv`; the models in
  `rl/models/final/` (V1/V2/V2mg40/V3/V4a/V4b, V3mg*, V3bmg*, V4mg*, V3bAR*, V3bARC*, V3bD*); the RL
  replays in `replay/demo/`; the CLAUDE.md "Current state" RL claims that cite these sections.

**Not re-run.** No model, result file or protocol was changed. The real-plan study's
**secondary arm** (`faithful`, PREREGISTRATION Amendment 2 b) reproduces this behaviour on the real
plan, and its paired comparison with the primary masked-ε-greedy arm (`eps`) quantifies the
effect there (descriptively).

**Interpretation.** The earlier negative RL findings (collapse, gridlocking retrained models,
no RL candidate dominating the tuned classical controllers) **may be partly due to this flaw**:
those agents never explored beyond their first 1 000 steps. This is a possibility, not an
established cause; it was not tested in the earlier environments.

## E8 — Exact-resume skipped one gradient update at rollout-end resume points (2026-12-07, branch `real-plan-study`)

**Defect (found and fixed during Phase B pre-flight tests, commit 1c96024; PHASE_B_TESTS.md
finding 2).** In `rl/real_plan_study/rp_train.py` + `rp_masked_dqn.py` before 1c96024: when a run
resumed from `resume/` at a timestep that is a gradient-update step (num_timesteps divisible by
`train_freq` = 4 and past `learning_starts`), the uninterrupted run performs that rollout's gradient
update right after the saved step, but the resumed run skipped it. Fix: `RPMaskedDQN.
_resume_train_first` runs the pending update first. **Expected effect per affected resume: exactly
one skipped gradient update** (and from then on a run that is no longer bit-identical to the
uninterrupted one). Fresh (uninterrupted) runs were never affected.

**Scope of the audit.** The exact-resume mechanism exists only in the real-plan trainer
(`rp_train.py`, `resume/`). Every earlier RL trainer (`train_*.py`, stages 1–4, B, C, D, V1 pilot)
has no resume path (`grep resume` / `load_replay_buffer` over `rl/*.py`: none; `train_v1_pilot.py`
passes `reset_num_timesteps=False` to a freshly created model, not a resume), so no earlier study
training can have hit it. Sources audited: resume markers ("resume from …") in every training
stdout log (`kaggle-runs` `phase_b/*/train_stdout.log.gz`, `kaggle-dryrun` stdout logs), the smoke
logs (`real_plan_study/smoke/*.log`, `smoke/quarantine/*/run_B_part2.log`), and the test reports
(`phase_b_tests/phase_b_tests.json`, `phase_b_tests/resume_retest.json`).

| run | resume step | step mod 4 | code | hit the bug? |
|---|---|---|---|---|
| Phase A smoke `run_B` (seed 4101, faithful; SMOKE_SUMMARY.md) | 4 195 | 3 | pre-fix | no (not a rollout end) |
| Phase A smoke first attempt, `quarantine/pre_resume_fix_20261206_092316/run_B` | 4 195 | 3 | pre-fix (different, earlier bug: save inside the step) | no (this bug); quarantined |
| Phase B test `resume` (eps, seed 4101; phase_b_tests.json) | 4 664 | 0 | pre-fix | **yes** — FAIL (diverged at step 4 681); this is how the bug was found; scratch, NOT FOR ANALYSIS |
| Phase B retest `eps_k12` (resume_retest.json) | 4 664 | 0 | fixed | no (fixed) — PASS |
| Phase B retest `faithful_k11` | 3 864 | 0 | fixed | no (fixed) — PASS |
| Phase B retest `faithful_k12` | 4 195 | 3 | fixed | no — PASS |
| Phase B Kaggle runs, 32 (eps/faithful × 4101–4116) | none | — | fixed (7add2c8) | no — 0 resume markers in all 32 stdout logs; no cross-session resume (Amendment 3) |
| Phase B Kaggle dry run (`kaggle-dryrun`, 6 runs) | none | — | fixed | no — 0 resume markers |

**Result: no study model was affected.** The only affected run is the scratch test run that
exposed the bug. No re-runs; no model, result or protocol changed.

# Phase B pre-flight tests: training arms (PREREGISTRATION Amendment 2 b)

Date 2026-12-06, the reference Mac (AC power, `caffeinate -dimsu`, ≤ 4 processes). Training seed
4101 only; all runs are scratch, **NOT FOR ANALYSIS** (local only, not committed). Harness
`rl/real_plan_study/rp_phase_b_tests.py`; raw reports `phase_b_tests/phase_b_tests.json`
(full run, 16:06–16:20) and `phase_b_tests/resume_retest.json` (resume after the fix below).

Implementation: `rp_train.py --arm {faithful, eps}` (default **faithful**). `eps`: after the
1 000-step warm-up, with probability ε (SB3's configured schedule: 1.0 → 0.05 linearly over the
first 10 % of the run, then 0.05; `exploration_rate`) the action is drawn uniformly among the
valid actions of the scheduler's exact mask, otherwise the masked argmax. Draws use numpy's global
generator (saved and restored by the resume state). New outputs for both arms: `action_log.csv`
(per episode) and, with `--step-log`, `step_log.csv` (per step). Neither changes training.

## Results

| test | what | result |
|---|---|---|
| shape probe | observation shape SB3 passes to `predict` during training | **(1, 31)** in all 12 post-warm-up calls (see finding 1) |
| faithful = Phase A | `--arm faithful` (default) smoke run vs `rl/cloud/reference/` | **PASS**: 5/5 policy-parameter hashes equal (ck 2 500/5 000/7 500/10 000 + final), train_log 27/27 rows identical (excl. wall-clock) |
| ε schedule | 20 000-step eps run, ε logged per step | **PASS**: logged ε = SB3 linear schedule, max abs deviation 5.6e-16; warm-up exactly 1 000 steps |
| ε frequency | explored fraction per 1 000-step window vs binomial (expected Σε, sd √Σε(1−ε)), pass iff \|z\| ≤ 3 | **PASS**, 19/19 windows; \|z\| max 2.32; e.g. 1 001–2 000: 286 explored vs 287.7 expected (sd 13.6); later windows 39–66 vs 50 (sd 6.9) |
| explored actions valid | explored actions invalid under the exact mask | **0** of 1 222 explored; also 0 invalid greedy actions after warm-up; the only invalid actions are the 183 unmasked warm-up actions (episodes 1–4), as in Phase A |
| determinism, same seed twice | eps run alone vs concurrent copy 1; copy 1 vs copy 2 | **PASS**: hashes, train_log, action_log, step_log (9 785 steps incl. every ε and exploration draw) identical |
| determinism, 1 vs 4 workers | eps run alone vs each of 4 concurrent copies | **PASS** (4/4 identical) |
| eps ≠ faithful | sanity | eps and faithful models differ (as expected) |
| kill-and-resume, eps | SIGKILL mid-episode 13, resume from num_timesteps 4 664 | first run **FAIL** (diverged at step 4 681); after the fix **PASS**: hashes, train_log, action_log, step_log (ε state + RNG draws) identical |
| kill-and-resume, faithful | resume at 3 864 (rollout end) and 4 195 (mid-rollout) | **PASS** both (after the fix) |

Timing (Mac, eps, 10 000 steps): 171 s alone; 238 s per run with 4 concurrent.

## Findings

1. **Training acts with the observation-derived mask, not the exact mask.** SB3 calls
   `predict` with the VecEnv batch `(1, 31)`, so `RPMaskedDQN.predict` takes its batch path and
   falls back to `mask_from_obs`. VERIFICATION.md's sentence "The policy always acts with the
   exact mask" holds for evaluation (the exact mask is passed) but not for training. The two masks
   differ only under the PT re-lock guard (VERIFICATION.md), so a greedy training action can be
   invalid there; the environment then replaces it and counts it. In these tests: 0 such cases
   after warm-up. Not changed (the faithful arm must equal Phase A, and the eps arm keeps the same
   greedy path); the eps arm's exploration draws from the exact mask. Per-run invalid counts are
   reported by the Phase B runner (`summary.json`).
2. **Exact-resume bug, fixed.** When the resume point (an episode end) is also a rollout end
   (num_timesteps divisible by train_freq = 4, past learning_starts), the uninterrupted run
   performs that rollout's gradient update right after the saved step; the resumed run skipped it.
   The Phase A resume test (SMOKE_SUMMARY.md) resumed at 4 195 (≡ 3 mod 4) and so did not hit
   this case. Fix: `RPMaskedDQN._resume_train_first` runs the pending update at the start of the
   first `collect_rollouts` after `_setup_learn`, as SB3's loop would. Fresh (uninterrupted) runs
   are unaffected (the faithful smoke run still reproduces Phase A; the gate re-checks it).
   Phase B on Kaggle does not resume across sessions anyway (an unfinished run is re-run from
   scratch), so this only matters for resumes in general use.

## Golden regression

PASS (821 / 20.65 / 8.73) after these changes (see the STEP 3 commit message).

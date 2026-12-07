# Phase B v2 pre-training tests (PREREGISTRATION Amendment 4 J + corrigendum)

Date 2026-12-07, reference Mac (AC power, `caffeinate -dimsu`, ≤ 4 processes). Harness
`rl/real_plan_study/rp_v2_tests.py`; raw outputs in `phase_b_v2_tests/`. Validation seeds 101/102
and training seed 4101 only; **evaluation seeds 10001–10020 untouched**. Scratch training runs are
NOT FOR ANALYSIS. Golden regression PASS (821 / 20.65 / 8.73) at start, after STEP 2 and at the
end of the tests.

**Result: all applicable tests PASS.** The deadlock-termination test FAILED first and E was
withdrawn by the Amendment 4 corrigendum (c8c24fc) before continuing; that test is now N/A.

| test | result |
|---|---|
| σ_v2 (`../sigma_v2.json`) | **12.9444** (v1 12.4186); per level 6.14 / 7.39 / 7.16 / 7.52 / 10.87; 604 steps per level as v1 (fixed-time trajectory unchanged) |
| unit tests (`unit.json`) | **22/22 PASS**: R = 159/169/184/184; r_p from t = 0; threshold boundary (168 no, 169 yes for P2); demand required; largest r_p − R_p first, ties → lower index; demand read only past R; 60 s tram force has precedence; firing counted and r_p reset when served; overdue phase forced out of PT; shadow mode leaves the mask unchanged and only counts; v1 untouched; reward: exit term raises v1 by 20 for +20 exits, v2 unchanged; backlog −1 per car (trams excluded); tram weight 29 unchanged; deadlock rule / penalty arithmetic |
| scripted skip P3+P4, v2, 1x, seed 101 (`scripted.json`) | **no gridlock**: car E3 152.98 s, tram 3.46 s, 449/483 arrived, backlog 0; 37 max-red firings (P2 3, P3 17, P4 17) |
| scripted skip P3, v2 | **no gridlock**: car E3 129.98 s, tram 2.69 s, 455/483 arrived; 27 firings (P1 3, P2 7, P3 17) |
| v1 controls | reproduce D6 exactly: skip P3+P4 502.35 s, 201/483, gridlock; skip P3 479.08 s, 214/483, gridlock |
| baseline invariance, 112 tuning-selection episodes (`invariance_selection112.json`) | **PASS**: v2 vs stored v1 (`tuning/selection/`): every v1 field equal 112/112, green logs byte-equal 112/112, enforced firings 0. Shadow (would-be) points 67, action would differ at 30 (mp:headlink 37/18 in 8/7 episodes, mp:full 24/11, replica:3:60 2/1, replica 4:20/5:20/5:40/5:60 1/0 each, others 0) |
| baseline invariance, 18 health baseline episodes (`invariance_health18.json`) | **PASS**: v2 vs v1 (both on the Mac; the Mac v1 rows equal the Kaggle v1 health CSV in 18/18): fields 18/18, greens 18/18, enforced 0. Shadow: fixed 861 points / 683 differ (6/6 episodes), mp:headlink 50/38 (3 episodes differ), replica:3:20 15/6 (2 episodes differ) |
| reward: D4 branching Spearman of G vs −true waiting (`reward_branch_*`) | eps_4102 t=308: v1 **0.2**, v2 **0.2**; t=910: **−0.6 / −0.6**; t=1508: **1.0 / 1.0**; MP t=600: **0.9 / 0.9**; MP t=1502: **−0.27 / −0.27** (v1 values reproduce DIAGNOSIS D4). G values differ (v2 ≈ 25–35 % more negative; at t = 1508 the spread across actions is 33.4 under v2 vs 23.6 under v1) but the **action ranking is unchanged in all 5 states** |
| exit spillback / backlog | exit-lane vehicles no longer enter the reward; backlog lowers it by 1 per car (unit tests above; v2 formula has no `out` term) |
| observation clip fractions (`obs_clip.json`; eps_4102 + eps_4110 v1 models, 12 health episodes, 5 055 decisions; share of decisions with any feature of the group at 1.0) | lane density **0.581 → 0.237**; lane queue 0.577 → 0.237; Baha N lane 0.577 → **0**; Baha S lane 0.533 → **0**; Baha N upstream 0.355 → **0**; Baha S upstream 0.198 → **0.182**; any count feature 0.581 → 0.242. eps_4102 alone: Baha N lane 0.912 → 0, Baha S lane 0.838 → 0 (the v2 lane clips that remain are the 208 m Meltem W lanes, which hold more than 26.67 vehicles when full) |
| deadlock termination (`deadlock.json`, `deadlock_arrival_gaps.json`) | **N/A — Amendment 4 E withdrawn** (corrigendum 1). Kept as evidence: in a locked v2 training episode with max-red disabled (256/731 arrived, backlog 212) car arrivals never paused ≥ 300 s (longest gap 137 s), so the trigger never fired. Code kept, `deadlock_termination=False` by default |
| determinism, v2 (`train_determinism_resume.json`) | **PASS**: eps alone vs each of 4 concurrent copies, copy 1 vs copy 2, faithful twice: policy hashes (ck 2 500/5 000/7 500/10 000 + final), train_log (excl. wall-clock) and action_log identical |
| kill-and-resume, v2 | **PASS** for eps k=8 (resume at t=2 835, mod 4 = 3), eps k=12 (4 428, mod 0: rollout-end path), faithful k=8 (2 950, mod 2), faithful k=12 (4 526, mod 2): identical to the uninterrupted run |
| v1 path untouched | v1 faithful smoke reproduces `rl/cloud/reference/smoke_reference.json` (5/5 hashes, train_log); v1 baseline rows reproduce the stored tuning outputs |
| exact mask in v2 training | 0 invalid greedy actions after warm-up (eps and faithful) |

Descriptive (scratch eps v2 run, first 10 000 steps, NOT FOR ANALYSIS): 26 episodes, 18 gridlocked
(training episodes at levels up to 3x with ε still high), 745 max-red firings, 0 deadlock
terminations (rule off). Timing: 10 000 steps in 150 s alone, 213 s for 4 concurrent copies.

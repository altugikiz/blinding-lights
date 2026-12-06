# Training-health check (PREREGISTRATION Amendment 2 d) — DIAGNOSTIC ONLY

Generated 2026-12-06 16:41 by `rl/cloud/phase_b_kaggle.py --stage health` (DRY RUN, NOT FOR ANALYSIS).
**This check is diagnostic only. It is never used for selection, eligibility or exclusion (PREREGISTRATION §4a and Amendment 2 c are unchanged).**

Episodes: 42 = 4 models × seeds [101, 102] × ['1x', '2x', '3x'] (window 0809, main scenario) + frozen baselines ['replica:3:20', 'mp:headlink', 'fixed'] on the same cells. Validation seeds only. PROVISIONAL demand and network.

Flags: **collapsed** = one action is the unmasked argmax in ≥ 95 % of the model's decisions (D10 rule applied to these episodes); **never PT** = PT was valid without the 60 s force (tram detected) but never chosen; **force** = 60 s force firings; **gridlock** = episodes with arrived < 0.9 × scheduled.

Summary: collapsed 4/4; never PT 0/4; with force firings 0/4; with gridlocks 4/4.

| model | car E3 | tram | gridlocks | force | top share | collapsed | PT valid / chosen | never PT |
|---|---|---|---|---|---|---|---|---|
| eps_4101 | 517.85 | 3.75 | 6 | 0 | 1.0 | 1 | 60 / 60 | 0 |
| faithful_4101 | 105.98 | 5.75 | 2 | 0 | 1.0 | 1 | 60 / 60 | 0 |
| eps_4102 | 495.31 | 3.75 | 6 | 0 | 1.0 | 1 | 60 / 60 | 0 |
| faithful_4102 | 496.66 | 3.75 | 6 | 0 | 1.0 | 1 | 60 / 60 | 0 |

| baseline | car E3 | tram | gridlocks | force |
|---|---|---|---|---|
| replica:3:20 | 26.46 | 4.73 | 0 | 0 |
| mp:headlink | 37.27 | 5.67 | 0 | 0 |
| fixed | 70.8 | 0.79 | 0 | 0 |

Per-episode data: `health_episodes.csv`; per-model: `health_models.csv`. Means are over 6 episodes per model (1x/2x/3x pooled) and are not test results.

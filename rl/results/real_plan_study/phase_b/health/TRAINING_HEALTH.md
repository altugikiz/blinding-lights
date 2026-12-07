# Training-health check (PREREGISTRATION Amendment 2 d) — DIAGNOSTIC ONLY

Generated 2026-12-07 03:15 by `rl/cloud/phase_b_kaggle.py --stage health` (Kaggle).
**This check is diagnostic only. It is never used for selection, eligibility or exclusion (PREREGISTRATION §4a and Amendment 2 c are unchanged).**

Episodes: 210 = 32 models × seeds [101, 102] × ['1x', '2x', '3x'] (window 0809, main scenario) + frozen baselines ['replica:3:20', 'mp:headlink', 'fixed'] on the same cells. Validation seeds only. PROVISIONAL demand and network.

Flags: **collapsed** = one action is the unmasked argmax in ≥ 95 % of the model's decisions (D10 rule applied to these episodes); **never PT** = PT was valid without the 60 s force (tram detected) but never chosen; **force** = 60 s force firings; **gridlock** = episodes with arrived < 0.9 × scheduled.

Summary: collapsed 8/32; never PT 3/32; with force firings 7/32; with gridlocks 30/32.

| model | car E3 | tram | gridlocks | force | top share | collapsed | PT valid / chosen | never PT |
|---|---|---|---|---|---|---|---|---|
| eps_4101 | 49.72 | 3.6 | 0 | 0 | 0.9929 | 1 | 60 / 60 | 0 |
| faithful_4101 | 538.92 | 29.67 | 6 | 7 | 0.738 | 0 | 337 / 53 | 0 |
| eps_4102 | 533.97 | 2.84 | 6 | 0 | 0.9959 | 1 | 60 / 60 | 0 |
| faithful_4102 | 518.53 | 2.93 | 6 | 0 | 1.0 | 1 | 60 / 60 | 0 |
| eps_4103 | 413.77 | 4.24 | 6 | 0 | 0.6438 | 0 | 66 / 60 | 0 |
| faithful_4103 | 508.03 | 5.78 | 6 | 0 | 0.492 | 0 | 87 / 60 | 0 |
| eps_4104 | 562.82 | 71.58 | 6 | 60 | 0.5314 | 0 | 652 / 0 | 1 |
| faithful_4104 | 535.55 | 7.13 | 6 | 0 | 0.4885 | 0 | 107 / 60 | 0 |
| eps_4105 | 411.13 | 49.55 | 6 | 22 | 0.615 | 0 | 355 / 38 | 0 |
| faithful_4105 | 488.34 | 3.75 | 6 | 0 | 0.9458 | 0 | 60 / 60 | 0 |
| eps_4106 | 364.4 | 4.47 | 6 | 0 | 0.9928 | 1 | 60 / 60 | 0 |
| faithful_4106 | 404.89 | 3.96 | 6 | 0 | 0.8546 | 0 | 63 / 60 | 0 |
| eps_4107 | 233.48 | 20.11 | 4 | 0 | 0.5346 | 0 | 168 / 60 | 0 |
| faithful_4107 | 577.95 | 4.06 | 6 | 0 | 0.9216 | 0 | 60 / 60 | 0 |
| eps_4108 | 455.73 | 73.23 | 6 | 60 | 0.8037 | 0 | 507 / 0 | 1 |
| faithful_4108 | 491.53 | 71.7 | 6 | 57 | 0.5432 | 0 | 611 / 3 | 0 |
| eps_4109 | 349.59 | 3.05 | 6 | 0 | 0.962 | 1 | 60 / 60 | 0 |
| faithful_4109 | 215.33 | 3.04 | 4 | 0 | 0.8103 | 0 | 66 / 60 | 0 |
| eps_4110 | 55.08 | 6.12 | 0 | 0 | 0.8267 | 0 | 64 / 60 | 0 |
| faithful_4110 | 493.37 | 4.05 | 6 | 0 | 0.6518 | 0 | 68 / 60 | 0 |
| eps_4111 | 209.09 | 61.73 | 2 | 42 | 0.4509 | 0 | 489 / 18 | 0 |
| faithful_4111 | 504.96 | 5.03 | 6 | 0 | 0.6356 | 0 | 83 / 60 | 0 |
| eps_4112 | 403.08 | 8.31 | 6 | 0 | 0.5967 | 0 | 78 / 60 | 0 |
| faithful_4112 | 552.16 | 13.29 | 6 | 0 | 0.8081 | 0 | 154 / 60 | 0 |
| eps_4113 | 452.58 | 24.6 | 6 | 0 | 0.5789 | 0 | 305 / 60 | 0 |
| faithful_4113 | 453.31 | 8.54 | 6 | 0 | 0.4218 | 0 | 104 / 60 | 0 |
| eps_4114 | 432.14 | 17.55 | 6 | 0 | 0.5868 | 0 | 220 / 60 | 0 |
| faithful_4114 | 586.28 | 2.66 | 6 | 0 | 0.9991 | 1 | 60 / 60 | 0 |
| eps_4115 | 171.33 | 4.58 | 2 | 0 | 0.988 | 1 | 60 / 60 | 0 |
| faithful_4115 | 539.28 | 14.18 | 6 | 0 | 0.7206 | 0 | 152 / 60 | 0 |
| eps_4116 | 162.94 | 3.69 | 2 | 0 | 0.6419 | 0 | 75 / 60 | 0 |
| faithful_4116 | 543.14 | 72.83 | 6 | 60 | 0.9967 | 1 | 679 / 0 | 1 |

| baseline | car E3 | tram | gridlocks | force |
|---|---|---|---|---|
| replica:3:20 | 26.46 | 4.73 | 0 | 0 |
| mp:headlink | 37.27 | 5.67 | 0 | 0 |
| fixed | 70.8 | 0.79 | 0 | 0 |

Per-episode data: `health_episodes.csv`; per-model: `health_models.csv`. Means are over 6 episodes per model (1x/2x/3x pooled) and are not test results.

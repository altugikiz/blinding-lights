# Training-health check v2 (PREREGISTRATION Amendment 4 H + corrigendum) — DIAGNOSTIC ONLY

Generated 2026-12-07 19:00 by `rl/cloud/phase_b_kaggle.py --design v2 --stage health` (Kaggle). CPU: `Intel(R) Xeon(R) CPU @ 2.20GHz` (required `Intel(R) Xeon(R) CPU @ 2.20GHz`; match True).
**Diagnostic only; never used for selection, eligibility or exclusion.**

Episodes: 210 = 32 v2 models × seeds [101, 102] × ['1x', '2x', '3x'] (window 0809, main) + frozen baselines ['replica:3:20', 'mp:headlink', 'fixed']. Validation seeds only. PROVISIONAL demand and network.

Flags: **collapsed** = one EXECUTED action in ≥ 95 % of decisions (raw-argmax share shown); **max-red** = decision points where the max-red rule restricted the RL mask (by phase); **never PT** = PT valid without the force but never chosen; **gridlock** = arrived < 0.9 × scheduled. Training columns (descriptive): gridlocked training episodes overall / last quarter, mean insertion backlog at episode end.

Summary: collapsed 0/32; with gridlocks 32/32; never PT 1/32.

| model | car E3 | tram | gridlocks | force | exec top | raw top | collapsed | max-red P1/P2/P3/P4 | never PT | train gridlock (all / last ¼) | train backlog |
|---|---|---|---|---|---|---|---|---|---|---|---|
| eps_4101 | 177.06 | 8.1 | 4 | 0 | 0.7338 | 1.0 | 0 | 2/0/102/102 | 0 | 0.6169 / 0.6385 | 84.57 |
| faithful_4101 | 102.45 | 32.54 | 4 | 22 | 0.4768 | 0.4623 | 0 | 0/0/46/102 | 0 | 0.6423 / 0.5231 | 98.48 |
| eps_4102 | 160.2 | 3.34 | 4 | 0 | 0.6725 | 1.0 | 0 | 20/48/87/1 | 0 | 0.6306 / 0.7008 | 81.22 |
| faithful_4102 | 196.96 | 5.7 | 4 | 0 | 0.8322 | 0.9599 | 0 | 12/0/102/102 | 0 | 0.7612 / 0.812 | 124.03 |
| eps_4103 | 148.45 | 7.23 | 4 | 0 | 0.5382 | 0.9852 | 0 | 0/0/102/101 | 0 | 0.6229 / 0.763 | 91.15 |
| faithful_4103 | 192.76 | 7.06 | 4 | 0 | 0.6374 | 1.0 | 0 | 3/10/102/102 | 0 | 0.7786 / 0.8476 | 142.4 |
| eps_4104 | 195.14 | 19.65 | 4 | 6 | 0.7681 | 0.6238 | 0 | 0/16/102/102 | 0 | 0.7122 / 0.7833 | 106.18 |
| faithful_4104 | 189.83 | 72.3 | 4 | 60 | 0.741 | 0.8773 | 0 | 5/0/102/102 | 1 | 0.7876 / 0.8173 | 153.32 |
| eps_4105 | 151.45 | 7.8 | 4 | 0 | 0.7194 | 1.0 | 0 | 0/4/102/102 | 0 | 0.6561 / 0.7063 | 93.22 |
| faithful_4105 | 186.27 | 5.37 | 4 | 0 | 0.7603 | 1.0 | 0 | 0/27/102/102 | 0 | 0.7558 / 0.787 | 132.65 |
| eps_4106 | 213.49 | 6.13 | 4 | 0 | 0.7645 | 1.0 | 0 | 72/0/59/88 | 0 | 0.6034 / 0.5954 | 92.52 |
| faithful_4106 | 199.32 | 6.71 | 4 | 0 | 0.8346 | 0.9993 | 0 | 8/0/102/102 | 0 | 0.7957 / 0.7333 | 164.3 |
| eps_4107 | 176.0 | 4.96 | 4 | 0 | 0.4412 | 0.9942 | 0 | 24/29/37/102 | 0 | 0.6947 / 0.7373 | 113.19 |
| faithful_4107 | 167.48 | 40.04 | 4 | 29 | 0.6888 | 0.5414 | 0 | 17/0/97/103 | 0 | 0.8256 / 0.8515 | 175.47 |
| eps_4108 | 120.93 | 4.78 | 4 | 0 | 0.7568 | 1.0 | 0 | 10/0/102/66 | 0 | 0.6095 / 0.5954 | 79.06 |
| faithful_4108 | 196.79 | 8.32 | 4 | 0 | 0.8375 | 0.6431 | 0 | 7/0/102/102 | 0 | 0.8169 / 0.8396 | 156.34 |
| eps_4109 | 209.55 | 5.49 | 4 | 0 | 0.8535 | 0.8848 | 0 | 0/72/73/102 | 0 | 0.5824 / 0.6231 | 80.37 |
| faithful_4109 | 206.99 | 8.57 | 4 | 0 | 0.8104 | 1.0 | 0 | 7/0/102/102 | 0 | 0.7482 / 0.7905 | 153.93 |
| eps_4110 | 136.45 | 7.71 | 4 | 0 | 0.6027 | 1.0 | 0 | 1/0/90/100 | 0 | 0.649 / 0.6947 | 93.7 |
| faithful_4110 | 219.26 | 11.46 | 4 | 0 | 0.8253 | 0.6866 | 0 | 5/0/103/102 | 0 | 0.7982 / 0.8421 | 143.94 |
| eps_4111 | 183.76 | 7.0 | 4 | 0 | 0.755 | 0.7523 | 0 | 26/0/102/82 | 0 | 0.6878 / 0.7541 | 86.0 |
| faithful_4111 | 228.35 | 4.94 | 4 | 0 | 0.7985 | 0.9689 | 0 | 6/0/103/102 | 0 | 0.7741 / 0.8208 | 133.56 |
| eps_4112 | 224.29 | 7.84 | 4 | 0 | 0.8007 | 0.7716 | 0 | 57/41/0/102 | 0 | 0.6484 / 0.7073 | 85.2 |
| faithful_4112 | 272.91 | 39.57 | 4 | 21 | 0.4593 | 0.5064 | 0 | 5/8/102/102 | 0 | 0.7663 / 0.7767 | 150.91 |
| eps_4113 | 243.85 | 6.95 | 4 | 0 | 0.5923 | 1.0 | 0 | 63/0/104/60 | 0 | 0.6733 / 0.768 | 99.59 |
| faithful_4113 | 210.88 | 44.57 | 4 | 30 | 0.4819 | 0.4712 | 0 | 9/7/102/102 | 0 | 0.8 / 0.8058 | 171.73 |
| eps_4114 | 173.02 | 4.95 | 4 | 0 | 0.4774 | 1.0 | 0 | 65/0/102/13 | 0 | 0.7045 / 0.7398 | 98.28 |
| faithful_4114 | 195.77 | 9.47 | 4 | 0 | 0.8379 | 0.6714 | 0 | 9/0/102/102 | 0 | 0.7816 / 0.767 | 164.99 |
| eps_4115 | 200.74 | 7.88 | 4 | 0 | 0.8265 | 0.9557 | 0 | 0/84/68/87 | 0 | 0.5649 / 0.5915 | 79.5 |
| faithful_4115 | 177.59 | 49.8 | 4 | 35 | 0.6204 | 0.7272 | 0 | 14/10/74/103 | 0 | 0.7976 / 0.7282 | 160.55 |
| eps_4116 | 148.59 | 6.38 | 4 | 0 | 0.3797 | 0.9976 | 0 | 0/16/37/102 | 0 | 0.6139 / 0.6032 | 77.51 |
| faithful_4116 | 212.09 | 6.42 | 4 | 0 | 0.6667 | 1.0 | 0 | 4/0/102/102 | 0 | 0.8048 / 0.767 | 158.95 |

| baseline | car E3 | tram | gridlocks | force | shadow max-red points | ... action would differ | episodes affected |
|---|---|---|---|---|---|---|---|
| replica:3:20 | 26.46 | 4.73 | 0 | 0 | 15 | 6 | 2 |
| mp:headlink | 37.27 | 5.67 | 0 | 0 | 50 | 38 | 3 |
| fixed | 70.8 | 0.79 | 0 | 0 | 861 | 683 | 6 |

Baselines never have max-red enforced (Amendment 4 B); shadow counts are descriptive. Means over 6 episodes per model; not test results.

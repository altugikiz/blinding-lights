# Training-health check v2 (PREREGISTRATION Amendment 4 H + corrigendum) — DIAGNOSTIC ONLY

Generated 2026-12-07 09:38 by `rl/cloud/phase_b_kaggle.py --design v2 --stage health` (DRY RUN, NOT FOR ANALYSIS). CPU: `Apple M4` (required `Intel(R) Xeon(R) CPU @ 2.20GHz`; match False, BYPASSED for a dry run).
**Diagnostic only; never used for selection, eligibility or exclusion.**

Episodes: 30 = 2 v2 models × seeds [101, 102] × ['1x', '2x', '3x'] (window 0809, main) + frozen baselines ['replica:3:20', 'mp:headlink', 'fixed']. Validation seeds only. PROVISIONAL demand and network.

Flags: **collapsed** = one EXECUTED action in ≥ 95 % of decisions (raw-argmax share shown); **max-red** = decision points where the max-red rule restricted the RL mask (by phase); **never PT** = PT valid without the force but never chosen; **gridlock** = arrived < 0.9 × scheduled. Training columns (descriptive): gridlocked training episodes overall / last quarter, mean insertion backlog at episode end.

Summary: collapsed 0/2; with gridlocks 2/2; never PT 0/2.

| model | car E3 | tram | gridlocks | force | exec top | raw top | collapsed | max-red P1/P2/P3/P4 | never PT | train gridlock (all / last ¼) | train backlog |
|---|---|---|---|---|---|---|---|---|---|---|---|
| eps_4101 | 229.15 | 4.42 | 4 | 0 | 0.8252 | 1.0 | 0 | 0/114/102/31 | 0 | 0.5 / 0.5 | 46.12 |
| faithful_4101 | 240.11 | 6.91 | 4 | 0 | 0.7933 | 1.0 | 0 | 0/114/102/0 | 0 | 0.5 / 0.5 | 41.12 |

| baseline | car E3 | tram | gridlocks | force | shadow max-red points | ... action would differ | episodes affected |
|---|---|---|---|---|---|---|---|
| replica:3:20 | 26.46 | 4.73 | 0 | 0 | 15 | 6 | 2 |
| mp:headlink | 37.27 | 5.67 | 0 | 0 | 50 | 38 | 3 |
| fixed | 70.8 | 0.79 | 0 | 0 | 861 | 683 | 6 |

Baselines never have max-red enforced (Amendment 4 B); shadow counts are descriptive. Means over 6 episodes per model; not test results.

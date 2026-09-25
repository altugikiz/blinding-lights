# Experimental Models — NOT OFFICIAL

These models were produced during ambulance-aware reward shaping and observation extension
experiments. See `rl/results/RESULTS.md` for full details on each experiment.

## Official Models (in `rl/models/`)

| Purpose | Model | Status |
|---|---|---|
| General traffic control (1x–3x density) | `rl/models/dqn_domain_random_s1.zip` | **OFFICIAL** — 4/4 criteria PASS |
| Ambulance priority | — | **No official model yet** — observation extension 1/3 seeds pass (partial success) |

`dqn_target_tls_v2_seed0.zip` was the original official model; superseded by
`dqn_domain_random_s1.zip` for general traffic after the domain randomization experiment
confirmed 3x-density generalisation. Retained for historical reference.

---

## Experimental Model Index

### Ambulance-Aware Reward Shaping (from-scratch, λ=5) — REJECTED

| File | Experiment | Phase distribution | Status |
|---|---|---|---|
| dqn_ambulance_aware.zip | From-scratch, λ=5, seed 0 | Phase 0: 100% | REJECTED — phase lock |
| dqn_ambulance_aware_s0.zip | From-scratch, λ=5, seed 0 | Phase 0: 100% | REJECTED — phase lock |
| dqn_ambulance_aware_s1.zip | From-scratch, λ=5, seed 1 | Phase 0: 100% | REJECTED — phase lock |
| dqn_ambulance_aware_s2.zip | From-scratch, λ=5, seed 2 | Phase 0: 100% | REJECTED — phase lock |

### Ambulance-Aware Fine-Tune (v2 warm-start, λ=5) — REJECTED

| File | Experiment | Phase distribution | Status |
|---|---|---|---|
| dqn_ambulance_ft_s0.zip | v2 warm-start, λ=5, seed 0 | Phase 0: 100% | REJECTED — phase lock |
| dqn_ambulance_ft_s1.zip | v2 warm-start, λ=5, seed 1 | Phase 0: 100% | REJECTED — phase lock |
| dqn_ambulance_ft_s2.zip | v2 warm-start, λ=5, seed 2 | Phase 0: 100% | REJECTED — phase lock |

### Forced-Switch Fine-Tune (v2 warm-start + forced-switch, λ=5) — INCONCLUSIVE

| File | Experiment | Phase distribution | Status |
|---|---|---|---|
| dqn_ambulance_fs_s0.zip | v2 warm-start + forced-switch (40 s), λ=5, seed 0 | Phase 0: 55.1% ✓ | REJECTED — inconclusive (inconsistent across seeds, trips counter bug) |
| dqn_ambulance_fs_s1.zip | v2 warm-start + forced-switch (40 s), λ=5, seed 1 | Phase 0: 56.4% ✓ | REJECTED — inconclusive (val WEST halt=27 s outlier) |
| dqn_ambulance_fs_s2.zip | v2 warm-start + forced-switch (40 s), λ=5, seed 2 | Phase 0: 64.7% 🔴 | REJECTED — phase lock persisted despite forced-switch |

### Ambulance-Aware Observation Extension (v2 warm-start + obs extension, λ=3) — PARTIAL SUCCESS

| File | Experiment | WN/ES | Hard halt (mean) | Status |
|---|---|---|---|---|
| dqn_amb_obs_s0.zip | obs extension, λ=3, seed 0 | 0.55 ✓ | 1.00 s ✓ | EXPERIMENTAL — only seed passing all criteria |
| dqn_amb_obs_s1.zip | obs extension, λ=3, seed 1 | 0.42 ✗ | 0.00 s ✓ | EXPERIMENTAL — fails WN/ES balance |
| dqn_amb_obs_s2.zip | obs extension, λ=3, seed 2 | 0.47 ✗ | 0.00 s ✓ | EXPERIMENTAL — fails WN/ES balance |

**1/3 seeds pass all criteria.** Ambulance halt reduction is confirmed 3/3 seeds (0.0–1.0 s vs
actuated 10.8 s); WN/ES traffic balance is seed-dependent (1/3 pass). Retained as experimental
evidence; not promoted to official status. See RESULTS.md → "Ambulance-Aware Observation
Extension" for full analysis.

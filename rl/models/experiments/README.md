# Experimental Models — NOT OFFICIAL

These models were produced during ambulance-aware reward shaping experiments (Adım B).
All were found to exhibit Phase 0 = 100% phase lock and are invalid for evaluation.

See `rl/results/RESULTS.md` → "Ambulance-Aware Reward Shaping — Negative Result" for details.

**Official model remains: `rl/models/dqn_target_tls_v2_seed0.zip`**

| File | Experiment | Phase distribution | Status |
|---|---|---|---|
| dqn_ambulance_aware.zip | From-scratch, λ=5, seed 0 | Phase 0: 100% | REJECTED — phase lock |
| dqn_ambulance_aware_s0.zip | From-scratch, λ=5, seed 0 | Phase 0: 100% | REJECTED — phase lock |
| dqn_ambulance_aware_s1.zip | From-scratch, λ=5, seed 1 | Phase 0: 100% | REJECTED — phase lock |
| dqn_ambulance_aware_s2.zip | From-scratch, λ=5, seed 2 | Phase 0: 100% | REJECTED — phase lock |
| dqn_ambulance_ft_s0.zip | v2 warm-start fine-tune, λ=5, seed 0 | Phase 0: 100% | REJECTED — phase lock |
| dqn_ambulance_ft_s1.zip | v2 warm-start fine-tune, λ=5, seed 1 | Phase 0: 100% | REJECTED — phase lock |
| dqn_ambulance_ft_s2.zip | v2 warm-start fine-tune, λ=5, seed 2 | Phase 0: 100% | REJECTED — phase lock |
| dqn_ambulance_fs_s0.zip | v2 warm-start + forced-switch (40 s), λ=5, seed 0 | Phase 0: 55.1% ✓ | REJECTED — inconclusive (inconsistent across seeds, trips counter bug) |
| dqn_ambulance_fs_s1.zip | v2 warm-start + forced-switch (40 s), λ=5, seed 1 | Phase 0: 56.4% ✓ | REJECTED — inconclusive (val WEST halt=27 s outlier) |
| dqn_ambulance_fs_s2.zip | v2 warm-start + forced-switch (40 s), λ=5, seed 2 | Phase 0: 64.7% 🔴 | REJECTED — phase lock persisted despite forced-switch |

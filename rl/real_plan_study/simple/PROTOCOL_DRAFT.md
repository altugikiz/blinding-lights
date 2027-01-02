# Protocol for the final test

Status: frozen by commit 68dadfb, run once on 2027-01-01, verdict `PASS true` (`README.md`, "Final
test"). Only this status paragraph was changed after the run; the rules below are as frozen.

1. **Controllers:** the 8 models `final_s21` ... `final_s28` in
   `rl/results/real_plan_study/simple_exploratory/models/` (trained and evaluated with the max-red
   rule), `replica:3:20`, `mp:headlink`. No model is dropped, added or retrained.
2. **Seeds:** 30001-30020 x windows 0809/1700 = 40 pairs per density. They appear in no CSV seed
   column of the repository at commit 2eee0f2; the development tools refuse them.
3. **Densities:** 1x and 2x are primary. 3x (3x demand stress test) is descriptive, but a safety
   violation at any density fails the test (G2).
4. **Decision rule** (`referee.json`, sha256 in the verdict): against both baselines, at 1x and 2x,
   the 95 % CI of the paired car-delay difference is entirely below 0 and that of the tram-delay
   difference is below +1.0 s.
5. **Why a margin for trams.** All three controllers use the same tram rule, so the expected tram
   difference is 0. The study's C2 (CI below 0) then passes only by chance. Simulation with the
   spread seen on the development seeds (sd 0.95-1.55 s, n = 40, true difference 0), lowest pass
   probability over the 4 comparisons: margin 0 -> 0.03, 0.5 s -> 0.51, 1.0 s -> 0.98. 1.0 s is also
   the simulation step. The margin was chosen after seeing development results, before any final
   seed was run. C1/C2/C3 of the original study are reported next to it, and the word "dominates"
   is not used unless C2 holds.
6. **Platform:** Kaggle CPU notebook; command in `README.md`. G0 must pass there.
7. **Once:** the result is reported whatever it is. No change of models, thresholds or seeds after.
8. This test does not change the Phase C verdict. Demand and network stay PROVISIONAL.

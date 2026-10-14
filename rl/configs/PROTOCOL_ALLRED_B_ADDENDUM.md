# PROTOCOL_ALLRED_B addendum (before validation)

Clarifications only — these resolve application ambiguities in `PROTOCOL_ALLRED_B.md` (commit
24a5f04). They do **not** change any selection rule, hypothesis, seed or controller. Committed
alone before any validation run.

## 1. Validation aggregation unit
"Validation mean car E3 / tram delay" = the **mean over the 8 validation episodes** per
controller (seeds 101, 102 × windows 0809, 1700 × densities 1.5x, 2x). Gridlock /
collisions / teleports counts are **sums** over those 8 episodes. Same 8-episode set for every
controller and model.

## 2. Baselines entering the non-dominance check
The RL non-dominance comparison set is: **MP+pTSP at its selected D for each mg** (one per mg,
chosen by the PTSP rule), **MP+TSP mg40**, **MP+TSP mg60**, **plain MP headlink mg40**, **plain
MP headlink mg60** — i.e. after D selection, only the selected-D MP+pTSP (mg40 and mg60) enters;
the non-selected D variants do **not** enter the non-dominance set (they appear in the D table
with qualifies/selected flags). Zero-shot V3bmg60_s0 is reported in `selection.csv` but is **not**
a baseline in the RL candidate non-dominance set (it is an RL model; it is compared in test H3).

## 3. Domination definition (for non-dominance)
Model/controller X dominates Y iff X.car_e3 ≤ Y.car_e3 AND X.tram ≤ Y.tram AND at least one is
strictly `<` (standard Pareto domination, both objectives minimised, on the 8-episode means). A
model is "non-dominated" if **no** eligible RL model and **no** baseline in set (2) dominates it.

## 4. Tie handling
- **Non-dominance ties** (equal car_e3 AND equal tram, to full float precision): neither
  dominates the other; both remain non-dominated.
- **">3 candidates → keep the 3 with lowest validation car E3":** if a tie at the cut boundary
  leaves >3, break ties by **lower validation tram delay**, then by **model name ascending**
  (deterministic). Recorded in selection.csv.
- **D-selection tie** (equal validation tram among qualifying D): break by **lower car E3**, then
  **smaller D** (50 < 100 < FULL). "else lowest car E3" (no D qualifies within +0.5 s) ties break
  by smaller D.

## 5. Alternation-like flag reporting
The alternation-like flag (switch at first opportunity ≥95% under all_red_s=3, on the fixed
collapse probe trajectory) is recorded per model in `diagnostics.csv` and carried into
`selection.csv`. Alternation-like models **are eligible** (if not collapsed, 0 gridlock, 0
coll/tele) and **can be candidates**, but the flag is shown next to the model in every table
(diagnostics, selection, and the test seed-robustness/primary tables) so any claim involving such
a model states the flag. It never changes eligibility or selection.

## 6. "within +0.5 s of plain MP headlink of the same mg"
A D qualifies iff `D.car_e3 ≤ plainMP_same_mg.car_e3 + 0.5` (validation 8-episode means). Among
qualifying D, pick lowest validation tram delay (ties per §4). If no D qualifies, pick the D with
the lowest validation car E3 (ties per §4). Selected independently for mg40 and mg60.

## 7. Eligibility counts
"0 validation gridlocks" / "0 validation collisions/teleports" = **0 across all 8** validation
episodes. Collisions/teleports are counted under the safety overlay
(`--collision.check-junctions true --collision.action warn`); junction-internal collision
warnings are a separate descriptive safety metric and do **not** affect eligibility.

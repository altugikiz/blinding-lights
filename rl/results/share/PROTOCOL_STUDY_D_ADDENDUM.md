# PROTOCOL_STUDY_D addendum (before validation)

Clarifications only — no change to any rule, hypothesis, seed or controller. Committed alone
before any validation run. The **PROTOCOL_ALLRED_C addendum and PROTOCOL_ALLRED_B addendum apply
to D unchanged** (validation aggregation = mean over the 8 cells; non-dominance baseline set =
selected-D MP+pTSP per mg + MP+TSP mg40/mg60 + plain MP mg40/mg60; Pareto domination; tie
handling; alternation-like flag; D-qualify rule; eligibility counts; green_only tram-wait
accounting ≤1 s/switch). Below are the D-specific points.

## D1. Reporting w for candidates
`selection.csv` (and every D table) carries explicit `w`, `mg`, `seed` columns for each V3bD
model. A candidate is reported by its full name `V3bD_w{w}_mg{mg}_s{seed}`, so its tram weight w
is always stated next to any claim. w is **not** a selection criterion by itself: candidates are
chosen among all 30 models purely by the existing eligibility + non-dominance rules (B-addendum),
and the selected models' w is reported (w behaves "like the classical D" — selected only through
validation).

## D2. References and baseline set
`V3bARC_mg60_s3` (Study C candidate) and zero-shot `V3bmg60_s0` are **references**: `is_rl=1` in
selection.csv, but **not** candidate-eligible (only the 30 V3bD models are) and **not** in the
non-dominance baseline set. They appear in the test (H3 references).

## D3. H4 definition (descriptive)
"Learns tram service" = a model whose **validation mean tram delay is strictly below plain MP
headlink's of the SAME mg** (val mean over the 8 cells). Rationale: plain MP never prioritises
trams, so beating its tram delay indicates the model learned to serve trams.
- Compared against **plain MP of the same max_green** (mg40 models vs `maxpressure_mg40`, mg60
  models vs `maxpressure_mg60`).
- Threshold is **strict `<`**; a tie (equal to plain MP) counts as **not** learning service.
- Reported **per w** as the share of that w's **10 models** (mg40 s0–4 + mg60 s0–4), and also
  broken out **per w × mg** (share of 5) for transparency. Repeated on the test set descriptively
  (per-controller mean tram delay vs plain MP same mg, same strict `<`).

## D4. Everything else
Identical to C + its addenda: D-selection (PTSP rule, per mg, re-selected on D's validation),
eligibility, candidate non-dominance (max 3; if >3 keep 3 lowest val car E3; ties by lower val
tram then name; if none "no eligible RL candidate"), k and Bonferroni (1 − 0.05/k), hypotheses
H1/H1-reverse/H2 with C1/C2/C3 reported separately, secondary H3 (vs zero-shot and vs
V3bARC_mg60_s3) and seed robustness (grouped by w), safety, total delay, 1x/3x descriptive, and
all interpretation rules.

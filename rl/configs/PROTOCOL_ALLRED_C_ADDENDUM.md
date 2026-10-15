# PROTOCOL_ALLRED_C addendum (before validation)

Clarifications only — no change to any rule, hypothesis, seed or controller. Committed alone
before any validation run. The **PROTOCOL_ALLRED_B_ADDENDUM resolutions apply to C unchanged**
(§1 validation aggregation = mean over the 8 cells; §2 non-dominance baseline set = selected-D
MP+pTSP per mg + MP+TSP mg40/mg60 + plain MP mg40/mg60; §3 Pareto domination; §4 tie handling;
§5 alternation-like flag; §6 D-qualify rule; §7 eligibility counts). Below are the C-specific
points.

## C1. Zero-shot V3bmg60_s0 under green_only
Evaluated under `decision_mode="green_only", all_red_s=3` as a **reference**. It is recorded in
`selection.csv` with `is_rl=1` but is **not** a candidate (only the 10 `V3bARC_*` retrained models
are candidate-eligible) and is **not** in the non-dominance baseline set (B addendum §2). In the
test it is the H3 reference (each retrained candidate vs zero-shot, paired diffs). This mirrors
B exactly; green_only only changes the decision timing it runs under.

## C2. Tram stop-line wait accounting under green_only (documented; no rule change)
`TLSEnv.tram_max_stopline_wait` is called **once per decision step** and adds `delta_time = 5 s`
to a waiting tram's counter (it samples "near stop line + nearly stopped" at the decision point).
This is unchanged from B. Under green_only a **switch** step lasts 6 s (yellow 3 + all-red 3) but
still adds **5 s** (one call, delta_time), so it **undercounts the tram wait by 1 s on each switch
step a tram waits through**; **hold** steps last 5 s and are exact. Therefore:
- Maximum timing error of the T_max=60 tram-force trigger = **1 s per switch step** during which a
  tram is waiting (bounded; it can only delay the force, never advance it).
- This is the same per-decision quantum approximation as legacy (legacy also adds delta_time per
  decision irrespective of the true inter-decision wall time); green_only merely makes a switch
  step 1 s longer than the counted 5 s. **The T_max=60 rule itself is unchanged**; only its
  precision, by ≤1 s/switch. No rule, mask or selection logic is altered.

## C3. Everything else
Identical to B + B-addendum. D-selection, eligibility, candidate non-dominance (max 3, ties per
B §4), k and Bonferroni (1 − 0.05/k), hypotheses H1/H1-reverse/H2 with C1/C2/C3 reported
separately, secondary H3 and seed robustness, safety, descriptive 1x/3x, and all interpretation
rules carry over unchanged.

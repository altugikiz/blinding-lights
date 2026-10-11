# MP+pTSP (proactive transit signal priority) comparison — Pre-registration (branch `ptsp`)

Frozen and committed **before any run (including validation selection)**. Branch only; **not
merged.** No training; no change to any existing controller, model, env, metric, or result.
Golden regression (821 / 20.65 / 8.73) PASS before and after the code change. Follows CLAUDE.md
provenance and metric policy.

## Motivation

TSP diagnostics (D1, branch `tsp-diag`) showed the RL observation sees **approaching** trams
(distance-to-stop-line over the whole approach lane) while the reactive MP+TSP baseline used
only the ≥ 60 s stopped-at-line wait. This test **equalises the information**: MP+pTSP is given
the same tram approach distance the RL observation has, plus explicit proactive priority logic,
and is compared against V3bmg60_s0.

## Step 0 findings (read-only)

**0a — D2 equality is not a bug.** The `rl/results/tsp_diag/mechanism.csv` V3bmg60_s0 rows for
1.5x and 2x display equal aggregates (p1/ep 10.5, forced 0.00, wait@p1 10/15, det→serve 32/49)
because those are medians/means that coincide — the underlying episodes differ. For seeds
2001–2005, window 0809: 1.5x uses `demand/gen_1.5_<seed>.rou.xml` (car E3 5.93–6.57, arrived
719–727) and 2x uses `demand/gen_2.0_<seed>.rou.xml` (car E3 6.44–6.80, arrived 953–962) — all
determinism-matching `per_episode.csv`. Per-tram (wait@p1, det→serve) values are drawn from the
same small discrete set (e.g. (0,39),(8,44),(13,49),(18,54)); **16/50 per-tram values are
exactly equal across densities**, the rest differ by ±5 s. Cause: the **fixed T3 timetable**
(same trams regardless of car density) plus V3bmg60_s0's **tram-driven** serving. No bug; no
diagnostic fix needed. (det→serve is dominated by a fixed ~39 s detection→line transit along
the approach lane; the signal wait component, wait@p1, is 0–18 s.)

**0b — distance definition.** `tram_features_v2` (`rl/tls_env.py:358-384`): for each tram on the
approach lane, `pos = sumo.vehicle.getLanePosition(v)`, `dist = lane_len - pos` where
`lane_len = sumo.lane.getLength(lane)`; `min_dist = min` over trams; feature = `min(1.0,
min_dist / TRAM_DIST_NORM)` with `TRAM_DIST_NORM = 600.0`. When **no tram** is on the lane,
`min_dist` stays 600 → feature 1.0 ("none"). This `dist` is **distance to the stop line** (the
tram lane ends at the junction stop bar). Lanes/lengths: **t30 `963340892#11_0` = 541.09 m**;
**t31 `963340891#3_0` = 169.69 m**. `tram_max_stopline_wait` (`:242`) uses the **same two
lanes** → the same trams. **MP+pTSP uses exactly this distance**: `dist = getLength(lane) −
getLanePosition(v)`; check-in iff `dist ≤ D`.

**0c — phase 1 coverage.** `GREEN_PHASE_STATES[1] = "GrrgGrrrrrGGrrgGrrrrG"`: index 10 (tram
link T3:0) = `G` and index 20 (tram link T3:1) = `G`. Phase 1 serves **both** tram directions
simultaneously; `TRAM_APPROACHES` both list `served_in_phases=(1,)`. (Not a STOP.)

**0d — seed freshness for 3001–3020.** Checked (i) every `rl/configs/*` protocol — none
reference 3001–3020; (ii) generated demand files under `rl/results/*/demand/` and `sumo/v2s/` —
0 files with those seeds; (iii) every `rl/results/**/*.csv` seed column — 0 hits; (iv)
`rl/train_*.py` and `rl/models/final/README.md` — no training/eval seed references. Prior seeds
used: 42–51, 101/102, 1001–1020, 2001–2020, 500000–500004. **3001–3020 are unused → used here.**

## MP+pTSP rule (`rl/mp_ptsp.py`, subclass of MPTSPController, headlink; mg40 and mg60)

- **Check-in:** a tram is on an approach lane with distance-to-stop-line ≤ D (per-lane geometric
  threshold; FULL = that lane's length: t30 541.09 m, t31 169.69 m).
- **While ≥ 1 tram checked in:** at the first decision where a switch is allowed (min_green 10 s
  satisfied; yellow 3 s inserted by the env) select **phase 1**; if phase 1 is active, keep it.
  (Implemented as: when checked in and phase 1 is valid under the enforcer mask, return phase 1.)
- **Max green absolute:** phase 1 is never held beyond max_green (40/60). The enforcer mask makes
  the current phase invalid at elapsed ≥ max_green, so phase 1 at max_green is no longer valid →
  fall back to the normal MP argmax over allowed phases; the tram stays checked in and phase 1
  is re-selected at the next allowed switch.
- **Check-out:** a tram that crossed the stop line / left the approach lane is no longer in the
  lane's vehicle list → not counted; when none is checked in, plain MP argmax.
- **Multiple trams** (both directions / consecutive): the lock holds while ANY tram is checked
  in, still bounded by max_green.
- The existing **≥ 60 s stop-line force** (MP+TSP / `tram_mask.tram_service_mask`) remains active,
  identical to MP+TSP.
- All selections pass the enforcer mask → `rl/signal_safety.py check_states()` holds.
- Unit tests (`rl/analysis/test_mp_ptsp.py`): min_green/yellow/no-conflict; check-in→phase 1 at
  first allowed switch; phase 1 ≤ max_green then re-selected; check-out→MP; == MP+TSP when no
  tram within D; == plain MP with no trams — **ALL PASS**; golden PASS.

**D grid:** D ∈ {**50 m**, **100 m**, **FULL**}, FULL = per-lane length (t30 541.09, t31 169.69).

## D selection (validation seeds 101/102 only; 1.5x and 2x pooled; never test seeds)

For each mg variant, run the 3 D values on seeds 101,102 × {1.5x,2x} × both windows (same
episode design as the confirm/TSP validation). Choose the D with the **lowest mean tram delay**
among those whose **mean car E3 is within +0.5 s of plain MP headlink of the same mg**; if none
qualifies, choose the D with the **lowest mean car E3**. Selection is **final**; test seeds are
never used for selection. Written to `rl/results/ptsp/selection.csv`.

## Hypotheses (test seeds 3001–3020; per density 1.5x/2x/2.5x; per mg variant)

Dominance (PROTOCOL_CONFIRM.md) = ALL of, each reported separately PASS/FAIL (a failed
condition is never compensated):
- **C1** car E3 non-inferior: upper bound of the paired 95% CI of (A − B) car E3 **< +0.5 s**.
- **C2** tram delay lower: upper bound of the paired 95% CI of (A − B) tram **< 0**.
- **C3** gridlock count of A **≤** that of B.

- **H1 (primary):** V3bmg60_s0 dominates MP+pTSP headlink (A=V3bmg60_s0, B=MP+pTSP).
- **H1-reverse (primary, equal weight):** MP+pTSP headlink dominates V3bmg60_s0 (A=MP+pTSP, B=RL).
- **H2 (secondary):** MP+pTSP has lower tram delay than reactive MP+TSP (same mg), with the car
  E3 cost reported (paired diffs, 95% CI).
- **1x and 3x:** descriptive only, same table format, no claims.

## Interpretation rules (fixed now)

- If **H1 passes**: consistent with an advantage of the learned policy under the examined
  controllers, demand profiles and test seeds; **not** evidence of superiority over all
  classical TSP designs.
- If **H1-reverse passes**: supports that approach information + explicit priority logic explain
  the RL tram advantage.
- If **mixed**: report the car E3 / tram delay / gridlock trade-off per density, no overall winner.

## Gridlock reporting

For every cell: gridlock count and an exact **Clopper–Pearson 95% CI**. Explicitly: **0/40 does
not establish zero risk** (CP upper bound ≈ 8.8%).

## Test design (mirrors PROTOCOL_TSP.md)

Env `sumo/v2s/`, generated demand, cut T3 trams, E3 override `jcd_free_spd=13.89`; densities
**1x/1.5x/2x/2.5x/3x**, both windows (0809, 1700), seeds **3001–3020**, paired; metrics car E3,
car E3 no-grid, tram JCD delay, gridlock (arrived < 90% scheduled), collisions, teleports,
total-delay decomposition. 20 seeds × 2 windows = 40 episode pairs/cell.

**Controllers on the test:** V3bmg60_s0, V4mg60_s0 (secondary, no claims), MP+pTSP headlink
mg40/mg60 (selected D), MP+TSP headlink mg40/mg60, plain MP headlink mg40/mg60. Model sha256
verified vs `rl/models/final/README`: V3bmg60_s0 `7a42656b…`, V4mg60_s0 `c23fc8bd…`.

**No reruns, no model/parameter change after seeing test results.** The confirm (1001–1020) and
TSP (2001–2020) results remain references and are not replaced.

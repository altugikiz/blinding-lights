# Green-timing audit — true green durations vs the min/max-green spec (branch green-timing, read-only)

Worktree from `spec-audit` @ f54f61e. No code/config/model/protocol/result change; no training.
576 deterministic re-runs (first 4 test seeds × both windows × 1x/2x/3x), **all 576 determinism
MATCH** vs the stored study results (car_e3/tram/arrived, tol 1e-4). Scripts
`rl/analysis/green_timing.py`; data `green_intervals.csv` (104 410 greens), `green_summary.csv`,
`determinism.csv`.

## STEP 1 — Which controllers use the timer (verified)

All non-actuated controllers share **one** `MaxGreenEnforcer` (`tls_env.py`): `_phase_elapsed` is
set to `delta_time` (5) when the matched green changes and `+= delta_time` each decision, and is
**not advanced during yellow/all-red** (`update(): if gp is None: return`). It is called **once per
decision** (after the inner step), so a whole 5 s decision step is counted as 5 s of green even when
part of it was yellow or all-red.

| controller | uses this timer? | min/max green source |
|---|---|---|
| RL env (V2/V3/V3b/V3bAR/V3bARC/V3bD, zero-shot) | yes, via `_mask_from_obs` on obs[3] (min_green_flag) and obs[4] (time_in_phase) | enforcer |
| MaxPressureController (plain MP) | yes (`get_mask`) | enforcer |
| MP+TSP (`MPTSPController`) | yes (same mask) | enforcer |
| MP+pTSP (`MPPTSPController`) | yes (same mask; absolute max_green via mask) | enforcer |
| ALT (`ALTController`) | yes (own enforcer, max_green=1e9) | enforcer |
| actuated_y3 / y3s | **no** — SUMO `fixed_ts`; min/max from the add-file program | SUMO |

**Consequence:** the nominal `min_green 10 s` / `max_green` are thresholds on the **decision
counter** (`elapsed`), not on true green seconds. Because `elapsed` jumps to 5 at a green change
regardless of how much of that step was actually green, the true green at the first allowed switch
is **max_green/min_green minus the transition time that the quantum swallowed**.

## STEP 2 — True green durations in the configurations actually used (2x shown; full in green_summary.csv)

min / median / p95 / max true green (s), and share of greens below 10/7/5 s; greens over max_green.
(switches/hour = n_greens / 8 episodes.)

**(a) legacy, all_red_s=0** — confirm / TSP / PTSP tests:
| controller | min | med | p95 | %<10s | %<7s | over-max | sw/hr |
|---|---|---|---|---|---|---|---|
| V3bmg60_s0 | 2 | 12 | 22 | 0.2 | 0.1 | 0 | ~217 |
| plain MP mg40 / mg60 | 2 | 12 | 37/47 | 0.4 | 0.1 | 0 | ~178/169 |
| MP+TSP mg40 / mg60 | 2 | 12 | 37/47 | 0.4–0.5 | 0.2–0.3 | 0 | ~180/170 |
| MP+pTSP D100/D50 | 2 | 12 | 37/47 | 0.4 | 0.1–0.2 | 0 | ~182/173 |

**(b) legacy, all_red_s=3** — Study B:
| controller | min | med | p95 | %<10s | %<7s | over-max | sw/hr |
|---|---|---|---|---|---|---|---|
| V3bmg60_s0 (zero-shot) | 4 | 9 | 19 | **89.2** | 0.1 | 0 | ~220 |
| plain MP mg40 / mg60 | 4 | 9 | 39 | **67.6–68.6** | 0.1 | 0 | ~181/174 |
| MP+TSP mg40 / mg60 | 4 | 9 | 39 | **69.0–69.2** | 0.1 | 0 | ~183/177 |
| MP+pTSP D100/D50 | 4 | 9 | 39 | **69.1–69.4** | 0.1 | 0 | ~183/178 |

**(c) green_only, all_red_s=3** — Studies C / D:
| controller | min | med | p95 | %<10s | %<7s | over-max | sw/hr |
|---|---|---|---|---|---|---|---|
| V3bARC_mg60_s3 | 5 | 10 | 30 | 0.1 | 0.1 | 0 | ~192 |
| V3bD_w10 / w30 / w100 mg60 | 5 / 5 / 10 | 10 | 40/20/10 | ≤0.1 | ≤0.1 | 0 | ~183/205/224 |
| plain MP mg40 / mg60 | 10 / 5 | 10 | 35/45 | 0.0 / 0.1 | 0.0 | 0 | ~175/167 |
| MP+TSP mg40 / mg60 | 10 / 5 | 10 | 35/40 | 0.0 / 0.1 | 0.0 | 0 | ~176/171 |
| MP+pTSP D50/D100 | 5 | 10 | 35/40 | 0.1–0.2 | 0.0–0.2 | 0 | ~178/173 |

(1x/3x in `green_summary.csv` show the same pattern; no controller ever exceeds max_green — the
mask caps it — so the max-green side is honored in all configs.)

## Verified facts

- **No green ever exceeds max_green** in any config/controller (the mask makes the current phase
  invalid once `elapsed ≥ max_green`); true max green ≈ `max_green − (transition swallowed)`, e.g.
  mg60 max true green 57–60 s.
- **Legacy, all_red_s=0 (a):** the 10 s min is effectively honored in true seconds — median green
  12 s, only **0.2–0.5 %** of greens < 10 s, < 7 s ≈ 0.1 %. The theoretical 7 s floor (yellow 3 s
  swallowed) is almost never the actual switch point; short greens are rare edge cases (min 2 s,
  ≈0.1 %).
- **Legacy, all_red_s=3 (b, Study B):** **systematic sub-spec** — median true green **9 s**, and
  **68–89 % of all greens are shorter than the documented 10 s min**, floor 4 s. The enforcer
  counts the 3 s yellow + 3 s all-red inside its 5 s quantum, so the first allowed switch lands at
  ~9 s of true green and the controllers take it. RL (89 %) switches sub-10 s even more than the
  classical controllers (68–69 %).
- **green_only, all_red_s=3 (c, Studies C/D):** **spec effectively restored** — median true green
  **10 s**, only **≤0.2 %** of greens < 10 s, floor 5 s. green_only returns control at the first
  green second, which re-aligns the decision quantum with true green seconds.
- **Classical and RL are affected equally** (they share the timer). The config, not the controller
  family, sets the effect: (a) ~honored, (b) broadly violated, (c) ~honored.

## Effective min green per configuration

| config | nominal min_green | theoretical earliest true green | empirical median / % greens < 10 s |
|---|---|---|---|
| legacy ar0 (a) | 10 s | ~7 s (yellow swallowed) | 12 s / ~0.4 % |
| legacy ar3 (b, Study B) | 10 s | ~4–9 s (yellow+all-red swallowed) | **9 s / 68–89 %** |
| green_only ar3 (c, C/D) | 10 s | ~5 s (theoretical) | **10 s / ≤0.2 %** |

## Corrections needed (verified) vs interpretation

**Must be corrected:**
1. Protocols stating **"min_green 10 s"** (PROTOCOL_STAGE2/3, ALLRED, STUDY_D) describe a
   decision-counter threshold, **not** a guaranteed 10 s true green. In **Study B** this made the
   *majority* of greens shorter than 10 s (median 9 s) — the one config where the deviation is
   material.
2. The context/DIAG premise that **green_only lowers the effective min green to ~5 s** is the
   *theoretical* floor; **empirically green_only produced the most spec-compliant greens** (median
   10 s, ≤0.2 % < 10 s) — more compliant than legacy-ar3. So when stating the Study-C "one change
   vs B (decision_mode=green_only)", add that this single code change **also** changed the true
   green-duration distribution: Study B's broadly sub-10 s greens were restored to ~10 s under
   green_only. (It is still "one change" in code; the note is about its second measurable effect.)

**Interpretation (not a correctness bug in results):** every study's metrics (car E3, tram delay,
gridlock) were computed on the realized trajectories, so no reported number is invalidated; the
issue is that the *documented* min-green value overstates the enforced true green, most acutely in
Study B. RL-vs-classical comparisons within a config are fair (same timer).

## Described fix (NOT implemented) and re-run scope

Count true green **seconds** rather than decision×delta_time: advance the enforcer per simulation
second while the TLS shows a green (and never during yellow/all-red), and check min/max against
those seconds. This would make the first allowed switch land at a true 10 s in every config. If
adopted it would change the control timing and therefore **require re-running every RL study that
used the enforcer** (stages 1–4, allred B/C, Study D) plus the classical baselines, since their
green cadence (and thus all metrics) would shift — most noticeably Study B (legacy ar3), whose
greens would lengthen from ~9 s to ~10 s. Not done here (read-only audit).

# Spec audit — RL observation / reward / action mask (branch spec-audit, read-only)

Worktree `../bl-spec-audit` on `main` @ eeb67f0. No code/config/model/protocol/result change; no
training. Value checks: ALT policy, validation seed 101, 2x, window 0809, two configs — legacy
(all_red_s=0) and green_only (all_red_s=3). Scripts `rl/analysis/spec_audit.py`; raw logs
`valuecheck_{legacy,green}.csv`.

## STEP 1/2 — Spec table (documented def vs code), MATCH / MISMATCH / UNDOCUMENTED

Obs v2 is **29-dim** when the tram mask is on (28 from `compute_v2_obs` + index 28 tram-wait,
appended in `_zone_obs_v2`). Source: `tls_env.py` docstring L4-16, `OBS_V2_LABELS` L84-99,
`compute_v2_obs` L~·, `_zone_obs_v2` (appends [28]).

| idx | name | documented | code | verdict |
|---|---|---|---|---|
| 0–2 | phase one-hot | phase one-hot (docstring L5) | `current_green_phase==i`; `gp = enforcer._last_green_phase` (retained through yellow/all-red; all-zero only before the first green) | **MATCH** (holds last green during a transition — the documented yellow convention; green_only inherits it) |
| 3 | min_green_flag | 1=switch allowed (L6) | `1.0 if phase_elapsed>=min_green` | **MATCH** |
| 4 | time_in_phase_norm | elapsed/max_green clipped 1 (L7) | `min(1, phase_elapsed/max_green)` | **MATCH (formula)** / **UNDOCUMENTED**: `phase_elapsed` is the enforcer's per-decision `delta_time` quantum, **not** actual green seconds (see Step 3 WARN) |
| 5–11 | 7 car-lane densities | per-lane density (L8) | `per_lane_density_queue` → `min(1, n/cap)`, `cap=max(1,len/(MIN_GAP+mean_len))` | **MATCH**; normalisation constant UNDOCUMENTED in protocols (only in code) |
| 12–18 | 7 car-lane queues | per-lane queue (L9) | same, halting `min(1,h/cap)` | **MATCH** |
| 19–20 | baha_north upstream density,queue | L10 | `upstream_density_queue("baha_north",200)` | **MATCH** |
| 21–22 | baha_south upstream density,queue | L11 | `upstream_density_queue("baha_south",200)` | **MATCH** |
| 23 | tram_t30 dist/600 (1=none) | L12 | `min(1,min_dist/TRAM_DIST_NORM)`, `TRAM_DIST_NORM=600` | **MATCH** |
| 24 | tram_t30 stopped at line | L13 | `dist<=5 m and speed<0.5` | **MATCH** |
| 25 | tram_t30 at Meltem stop | L14 | pos in `_meltem_stop_range` and speed<0.5 (t30 only) | **MATCH** |
| 26 | tram_t31 dist/600 | L15 | same as [23] for t31 | **MATCH** |
| 27 | tram_t31 stopped at line | L16 | same as [24] for t31 | **MATCH** (asymmetry: t31 has **no** at-Meltem feature — documented) |
| 28 | tram_max_wait/60 | "29 features w/ tram-wait feature" (PROTOCOL_STAGE2 L60, STAGE3 L63) | `min(1, _tram_max_wait_s/tram_t_max)`, appended iff `tram_service_mask` | **MATCH** |

**"No tram" encoding:** dist features = 1.0 (600/600), stopped/at-Meltem = 0 — MATCH docstring
("1.0 = none").

**Reward** (`tls_env.py` reward block + `zone_pressure` L~191):
| item | documented | code | verdict |
|---|---|---|---|
| base pressure | "total junction pressure **(in − out)**" (PROTOCOL_STAGE2 L42, STAGE3 L65) | `zone_pressure = total_out − total_in` → `reward = out − in` | **MISMATCH (sign/wording)**: code reward = **−(in−out)**; the doc states the cost `in−out`, the code maximises its negation. Framing, but the literal text disagrees. |
| tram in reward | "tram counted **w_tram× in the incoming term**" (STAGE2 L42, STAGE3 L65) | trams are on tram lanes, **not** in `total_in`; `reward -= (w−1)·n_tram` | **MISMATCH**: effective tram weight is **(w−1)**, not w, and there is **no base in-count for trams** → at **w=1 a tram contributes exactly 0** to the reward (doc implies −1). |
| reward_scale | r′=r/σ (PROTOCOL_STAGE3B) | `reward/reward_scale` | **MATCH** |

**Action mask** (`masked_dqn._mask_from_obs` + `MaxGreenEnforcer.get_mask`):
| rule | documented | code | verdict |
|---|---|---|---|
| min_green not reached → only current phase | L24 | `~min_green_ok → mask=0, current=1` | **MATCH** |
| time_in_phase≥1 (max_green) → current invalid | L25 | `exhausted & min_green_ok → current=0` | **MATCH** |
| tram force → only phase 1 (Tram+rights) | PROTOCOL_STAGE2 mask | `obs[28]≥1 & min_green_ok → phase 1` | **MATCH** |
| behaviour during transitions | — | legacy: a decision can land mid-all-red (absorbed, `_install_all_red`); green_only: no decision inside a transition | **MATCH** (documented in PROTOCOL_ALLRED/_C) / **UNDOCUMENTED** in the obs docstring |

**Counts:** MATCH = 25 (obs 0–3, 5–28) + reward_scale + 4 mask rules; **MISMATCH = 2** (reward
sign-wording; tram weighting (w−1) vs w with zero base); **UNDOCUMENTED nuances = 3** (obs[4]
elapsed quantum; density normalisation constant; transition-decision behaviour). Doc-vs-doc: none
beyond the above (STAGE2 and STAGE3 agree with each other; both disagree with the code on reward).

## STEP 3 — Value checks vs TraCI ground truth (PASS / WARN / FAIL)

| check | legacy | green_only | verdict |
|---|---|---|---|
| phase one-hot == actual green (in-green steps) | 1.000 | 1.000 | **PASS** |
| time_in_phase_norm·max_green == enforcer elapsed | maxabs 0.000 | 0.000 | **PASS** |
| enforcer elapsed == actual green seconds | maxabs **3 s**, corr 0.999 | maxabs **15 s**, corr **0.14** | **WARN**: obs[4]/green-timer overcounts true green seconds by the yellow (legacy) and the whole yellow+all-red (green_only), because it advances in per-decision `delta_time` units |
| mask == `_mask_from_obs`(min/max green, tram) | 719/720 | 685/686 | **PASS** (the 1 is the reset/first step before any green) |
| reward finite, no NaN | range [−131,5] | [−131,5] | **PASS** |
| any obs NaN | none | none | **PASS** |
| feature dead (zero variance) | phase_2_hot, tram_t30_stopped, tram_t30_at_meltem | phase_2_hot, tram_t30_at_meltem | **WARN (scenario/policy)**: ALT never selected phase 2 and few trams stopped — these features *can* be nonzero; not an obs defect |
| features frequently clipped at 1.0 | baha_north/south density+queue+upstream (0.8–0.93), tram dist (0.94) | same | **WARN**: baha lanes are 1-lane short approaches → small capacity → `n/cap` saturates; documented normalisation, but low headroom |
| time_in_phase reaches 1.0 (max_green hit) | 0 steps | 0 steps | **WARN (scenario)**: ALT switches at min_green so obs[4] only spans 0–0.33; a max-green-holding policy would use the full range |

No feature was out-of-range, NaN, or inconsistent with its ground-truth counterpart. The only
quantitative inconsistency is **obs[4]/green-elapsed vs real green seconds under green_only** (WARN).

## Verified vs interpretation; affected studies

**Verified (code + value check):**
- Reward **tram term is (w−1)·n_tram with trams absent from the base pressure count** ⇒ at
  `tram_reward_weight/tram_weight = 1.0` trams contribute **0** to the reward. Affected (w=1, so
  0 tram reward): **stage 3, stage 3b, allred B, allred C, and zero-shot V3bmg60_s0** (all v2s,
  w=1). **Study D** uses w=10/30/100 ⇒ trams contribute (w−1)=9/29/99 — **nonzero but one less
  than the documented "w_tram×"** (effective 9/29/99, not 10/30/100). Direction: the documented
  reward overstates the tram's reward role; the models' tram behaviour is driven by the mask (w=1
  studies) or by the (w−1) term (Study D).
- Reward **sign** is `out − in` (reward to maximise), i.e. the negation of the documented
  `in − out` "pressure". No result is wrong from this (it is the intended reward); only the prose
  sign disagrees. Affects the wording in PROTOCOL_STAGE2/3 for every RL study.
- obs[4]/green-elapsed **overcounts** true green seconds under green_only (≤ full transition);
  affects **allred C and Study D** (green_only). Train and eval use the **same** enforcer quantum,
  so it is internally consistent (not a train/eval skew); interpretation: the policy's perceived
  "time in phase" is in decision units, which is coarser than wall-clock green — low impact,
  already noted as the semi-MDP quantum in PROTOCOL_ALLRED_C.
- phase one-hot, min_green flag, densities/queues/upstream/tram features and the mask all **MATCH**
  their definitions and ground truth. **No evidence of a wrong-lane, wrong-threshold, or NaN
  defect** in any of the 29 dims across the audited studies (stages 3/3b/4, B, C, D, zero-shot; the
  obs/mask code is shared with stages 1–2 on the legacy net, same definitions).

**Interpretation (not a defect):** the dead/clipped features are ALT-policy/scenario artefacts of
this one audit episode, not obs bugs.

## Required correction to an earlier statement

The Study-D/CLAUDE claim **"trams contributed 0 to the reward in all earlier RL studies"** is
correct **only for the v2s studies with `tram_reward_weight=1.0`** (stage 3, stage 3b, allred B,
allred C, zero-shot V3bmg60_s0). It is **NOT** true for the **stage-1/2 variants on the legacy
network**: **V3 (w_tram=50), V4a (w_tram=10), V4b (w_tram=50)** (`train_stage1.py:46,49,50`) gave
trams an effective weight **(w−1) = 49 / 9 / 49** (nonzero). The precise statement: *trams
contributed 0 to the RL reward exactly when the tram weight was 1 (all v2s RL studies); whenever
the weight was >1 (stage-1/2 V3/V4a/V4b, and Study D w=10/30/100) each in-zone tram contributed
−(weight−1), i.e. one less than the documented "weight×".*

Nothing fixed here (read-only audit).

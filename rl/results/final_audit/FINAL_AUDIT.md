# FINAL_AUDIT — end-to-end scientific & technical audit of the final reference version

Branch `final-audit` (not merged). Read-only audit of commit `4059048` (main HEAD). No model,
reward, observation, network, demand, controller, protocol or existing result file was changed;
new files are the audit scripts (`rl/analysis/audit_item*.py`) and this report + manifest.
Environment: `rl/venv` only (SUMO 1.27.1, Python 3.12.12, macOS arm64). See `MANIFEST.md` for the
venv-vs-base package finding. **Golden regression PASS at start and end** (arrived 821 / tram
20.65 / car E3 8.73), run inside `rl/venv`.

## Summary table
| item | sub-check | status |
|---|---|---|
| **1 Obs→DQN→action** | model sha256 vs README | **PASS** |
| | policy arch / obs space / action space vs training cfg | **PASS** |
| | driver-infer == model.predict == masked-argmax-Q (680 steps) | **PASS** |
| | NaN/inf in obs or Q; obs outside Box[0,1] | **PASS** (0 / 0 / 0) |
| **2 Reward & training** | w30 → effective (w−1)=29, reward sign out−in | **PASS** |
| | σ₃₀=13.3839, green_only+all_red_s=3, 200k steps, DQN hyperparams | **PASS** |
| | truncation vs termination + SB3 bootstrap on truncation | **PASS** (bootstraps correctly) |
| | reproduce Study D selection from validation CSVs | **PASS** (0 mismatches) |
| **3 Phase timing** | determinism vs stored (48 no-amb cells) | **PASS** (48/48 MATCH) |
| | yellow 3 s + all-red 3 s never skipped; no conflicting green; no over-max | **PASS** (0 bad / b=c=0 / 0) |
| | green<10 s classification; 5 s-floor vs ≤0.2 % reconciliation | **PASS** |
| **4 Measurement equiv.** | same net/free-speed/zone/all-red/gridlock params across controllers | **PASS** (with documented code-path scope diff) |
| | recompute car E3 & tram, 3 episodes/controller | **PASS** (6/6 MATCH) |
| **5 Ambulance & safety** | constructed coincidence precedence (3 scenarios, phase-0 & phase-2) | **PASS** (3/3) |
| | collisions/teleports/internal conflicts with CP CIs + caveat | **PASS** (reported) |
| **6 Reproducibility** | manifest (versions, sha256, seeds, prereg ordering) | **PASS** |
| | traceability of headline numbers | **PASS** (35/35 MATCH) |
| | doc contradiction scan | **PASS** (no material contradiction) |

**No FAIL. No NOT VERIFIED.** Two traceability checks are approximate/bound claims (see ITEM 6).

---

## ITEM 1 — Observation → DQN → action chain  (`audit_item1_chain.py`, `item1_chain.json`)
**Verified facts.**
- sha256 of `models/final/V3bD_w30_mg60_s0.zip` = `cc9ce77b…d0c2` = README line 93. **MATCH.**
- Policy `DQNPolicy`, Q-net MLP `29→64→64→3` (ReLU); observation space `Box(0,1, shape=(29,),
  float32)`; action space `Discrete(3)`. Matches `train_study_d.py` (MlpPolicy default `[64,64]`,
  obs 28 + tram-wait = 29, 3 phases).
- Seed 101, 2x, window 0809, final config, 680 decision steps: the driver inference path
  `model.predict(obs, deterministic=True, apply_tram_force=True)`, a second identical
  `model.predict`, and the manual masked-argmax of `q_net(obs)` (`_mask_from_obs` → −inf on invalid
  → argmax) were **identical at every one of the 680 steps** (0 mismatches).
- 0 NaN/inf in observations, 0 NaN/inf in Q-values, **0 steps with any observation outside
  Box[0,1]** (recorded per-feature min/max all within [0,1]).
- The mask changed the unmasked argmax on **99/680 = 14.56 %** of steps (min/max-green + 60 s
  tram-service force).

## ITEM 2 — Reward & DQN training consistency  (`audit_item2_selection.py`, `item2_selection.json`)
**Verified facts.**
- `train_study_d.py`: `tram_weight=30`; reward is `zone_pressure = total_out − total_in`
  (`tls_env.py:191`) with `reward -= (w−1)·n_tram` (`tls_env.py:753`) → **effective −29 per in-zone
  tram** at w=30; `reward_scale=SIGMA_W[30]=13.3839`; `all_red_s=3`; `decision_mode="green_only"`;
  200 000 steps; DQN lr 1e-4, batch 32, buffer 50k, learning_starts 1000, train_freq 4,
  gradient_steps 1, target_update 500, γ 0.99, ε 1.0→0.05 (frac 0.1) — matches PROTOCOL_STUDY_D.md
  (reward mechanism, σ, green_only/all-red, obs 29, 200k) and the stage-2/3b recipe it inherits.
- **Truncation finding.** The env sets `terminated=False` always and `truncated=dones["__all__"]`
  (sumo-rl: "episode ends when sim_step ≥ max_steps"); the 3600 s end is a **time-limit
  truncation**, never a termination. SB3 2.9.0 bootstraps correctly on it:
  `DummyVecEnv.step_wait` sets `buf_dones = terminated or truncated` and
  `info["TimeLimit.truncated"] = truncated and not terminated`; `_store_transition` writes the real
  `terminal_observation` as the buffer's next_obs; `ReplayBuffer.add` sets
  `timeouts = TimeLimit.truncated`; and `ReplayBuffer._get_samples` returns
  `dones * (1 − timeouts)`. `MaskedDQN.train` then uses `target = r + (1−dones)·γ·max_a′Q` with
  `dones=0` at a timeout → **the final step is NOT treated as terminal; bootstrapping occurs.**
  (`handle_timeout_termination` default True; no override passed.) **Correct.**
- **Study D selection reproduced independently** from the raw validation per-episode CSVs (val means
  over the 8 cells; eligibility = not-collapsed ∧ 0 gridlock/collision/teleport; D-qualify =
  `D.car_e3 ≤ plainMP_same_mg + 0.5`; Pareto non-dominance vs selected-D MP+pTSP + MP+TSP + plain
  MP; ≤3 by lowest val car E3): **29/30 eligible, k=3 candidates** (`V3bD_w10_mg60_s0`,
  `V3bD_w30_mg60_s0`, `V3bD_w100_mg60_s3`), **selected D mg40=D50, mg60=D100** — **0 mismatches**
  vs `selection.csv`. (Collapsed/alternation flags taken from `diagnostics.csv`, a separate probe.)

## ITEM 3 — Phase timing in the final configuration  (`audit_item3_phase.py`, `item3/`)
96 deterministic re-runs: RL `V3bD_w30_mg60_s0` and MP+pTSP mg60 D100 × seeds 8001–8004 × windows
0809/1700 × 1x/2x/3x, **with and without one ambulance**, TLS state logged every second.
**Verified facts.**
- **Determinism:** all **48 no-ambulance cells** reproduce the stored Study D test car_e3/tram/
  arrived within 1e-4 (**48/48 MATCH**); the 48 with-ambulance cells have no stored reference at
  these seeds (ambulance study used 9021–9040) and are reported `no_ref`.
- **Transitions:** every green→green phase switch shows exactly **3 s yellow then 3 s all-red,
  never skipped** (0 bad transitions in all 96 cells).
- **No conflicting green:** `check_states` b (min-green cut to a different green) = 0 and c
  (red→yellow) = 0 in all 96 cells. (`a`/`d` are the expected all-red artifacts, not failures.)
- **No green exceeds max_green** in any cell (0).
- **Green < 10 s:** 25 of 17 835 greens (**0.14 %**); **all 25 classified as episode-end
  truncation** (a green still running when the 3600 s sim ended). Minimum true green = **5 s**.
- **5 s-floor ↔ ≤0.2 % reconciliation.** Both statements are correct and describe the SAME
  phenomenon: the **minimum** true green under green_only+all-red is ~5 s (the Ambulance report's
  "green_only ~5 s floor" and GREEN_TIMING.md's "floor 5 s"), while the **share** below 10 s is
  ≤0.2 % (GREEN_TIMING.md) with a **median of 10 s**. They measure different quantities (minimum vs
  share) and do not conflict. This audit's independent re-run reproduces both (floor 5 s, 0.14 %
  < 10 s, median 10 s). The sub-10 s greens are green_only quantum / episode-end artifacts, **not
  rule-caused** (confirmed equal ON/OFF in the ambulance study and green_min=10 in the ITEM-5
  rule-active scenarios).

## ITEM 4 — Measurement equivalence across controllers  (`audit_item4_measure.py`, `item4_measure.json`)
**Verified facts.**
- Both run drivers use the **same** measurement parameters: net `sumo/v2s/osm.net.xml.gz`;
  `jcd_free_spd` single value **13.89 m/s**; E3 zone **200 m**; `all_red_s=3`;
  `decision_mode="green_only"`; overlay `--collision.check-junctions true --collision.action warn`
  (identical string); **gridlock = arrived < 0.9 × scheduled**; 3600 s; MP+pTSP mg60 **D100**; tram
  files and demand generator identical (sha256 recorded).
- **Code-path difference (documented, not a defect):** Study D test uses `evaluation.run_episode`
  (the module of record; it also computes the 4-part total-delay decomposition
  a_zone/b_else/c_unfin/d_bklg). The ambulance study uses `TLSEnv` + `JunctionControlDelayTracker`
  inline and reports car_e3/tram/gridlock/safety/ambulance-zone but **not** the network-wide
  total-delay decomposition. **Crucially, both compute car E3 and tram delay from the SAME
  `JunctionControlDelayTracker` with the SAME free speed and 200 m zone** — the difference is
  reporting scope, not the E3/tram definition. c_unfin/d_bklg are produced only by the
  `run_episode` path.
- **Recompute (3 episodes/controller):** Study D test (V3bD_w30_mg60_s0 ×2, ptsp_mg60_D100 ×1) and
  ambulance study (V3bD ×2, MPpTSP ×1, via the real drivers) — car E3, tram delay (and ambulance
  halt/time-loss) **all 6/6 MATCH** the stored per-episode values.

## ITEM 5 — Ambulance & safety  (`audit_item5_coincidence.py`, `item5_coincidence.json`)
### Part A — constructed ambulance/tram-force coincidence (the case the 1920-episode study never hit)
Final config, real RL controller + real `AmbulanceRule` (action mode, D=200, H=15) + real
precedence loop. A dense ambulance platoon (gap 1 s) on a conflicting approach holds its
protected-G non-tram phase continuously, engaging **before** the first in-window tram so that tram
is held at the stop line and its wait crosses 60 s **while an ambulance is active**. The platoon
size/timing is the only construction; rule/controller/env/precedence are production code.

| scenario | approach (req phase) | coincidence secs | tram_postponed | ambulance served first | tram served after | yellow3+allred3 | b/c conflict | rule-ended green<10 | PASS |
|---|---|---|---|---|---|---|---|---|---|
| S1 | baha_north (phase 2) | 60 | 178 | ✅ exec==req_phase | ✅ phase 1 after | ✅ (0 bad) | 0/0 | none (gmin 10) | **PASS** |
| S2 | meltem_east (phase 0) | 1 | 10 | ✅ | ✅ | ✅ | 0/0 | none (gmin 10) | **PASS** |
| S3 | baha_south (phase 2) | 9 | 35 | ✅ | ✅ | ✅ | 0/0 | none (gmin 10) | **PASS** |

**Verified:** the documented precedence (ambulance first, tram postponed, tram served afterwards)
**holds** in a live simulation — in every coincidence second the executed action equals the
ambulance's required phase (0 or 2) while the RL base preference was the tram phase 1; the rule's
`tram_postponed` counter is > 0; after the override ends phase 1 is served and the tram departs;
every transition keeps yellow 3 s + all-red 3 s; no conflicting green; and the rule never ended a
green below 10 s true green. This directly exercises test T3, which the 1920-episode study could
not (ambulance ∧ tram-force never coincided there; `tram_postponed = 0`).

### Part B — safety statistics (stored data, Clopper–Pearson 95 %)
- **Study D test, final controllers (40 ep/cell):** `V3bD_w30_mg60_s0` and `ptsp_mg60_D100` have
  **0 collisions and 0 teleports at every density** (1x–3x); per-density collision-episode CP95
  upper bound ≈ 0.088.
- **Junction-internal conflict onsets** (detection-only) rise with density for **both** controllers
  (RL: 2/32/105/253/546; MP+pTSP: 4/14/55/170/386 at 1x/1.5x/2x/2.5x/3x) — a network/phase-plan
  property (RL ≈ Max-Pressure), consistent with `SAFETY_AUDIT.md`.
- **Ambulance study (1920 ep):** 0 ambulance collisions; `tram_postponed = 0` (coincidence never
  occurred — hence Part A).
- **Caveat (stated explicitly):** 0 **detected** collisions/teleports does **not** establish the
  absence of geometric conflicts SUMO does not model; the overlay detects overlap on shared/internal
  lanes but junction-internal conflict warnings persist at 2x/3x for all controllers. Fewer detected
  conflicts ≠ proof of safety.

## ITEM 6 — Reproducibility & traceability  (`audit_item6_trace.py`, `MANIFEST.md`, `item6_*.json`)
- **Manifest:** `MANIFEST.md` — commit, SUMO/Python/package versions, sha256 of final models
  (both MATCH README), net, tram, demand & ambulance generators; seed blocks; and
  **pre-registration before first result verified for all three studies** (git commit time <
  earliest result mtime).
- **Traceability: 35/35 headline numbers MATCH** (tolerance = last reported digit) across
  Ambulance-final (A1 CIs, OFF→ON zone time-loss & halt, car-E3/tram paired-diff bounds,
  tram_postponed=0, 1920 episodes), Study D (σ₁₀/₃₀/₁₀₀, 29/30 eligible, k=3, D mg40=D50/mg60=D100,
  H4 shares, candidate tram 18/5/3 s, 10 collisions / 0 teleports / 7600 ep) and Study C (3400 ep,
  0 collisions/teleports, RL candidate tram band). Two are expressed as bound/approximate claims
  (car-E3 |diff| ≤ 0.03 → 0.029; tram diff ≤ 0.15 → 0.147; Study C RL tram "~68–73" → 67.9 at 1x) —
  each satisfied; listed in `item6_trace.json`.
- **Doc contradiction scan (RESULTS.md / ERRATA.md / CLAUDE.md): no material contradiction.**
  - *Min-green semantics:* consistent — all three state "min_green 10 s" is a decision-counter
    threshold (ERRATA E3); green_only (C/D) gives median 10 s true green, ≤0.2 % < 10 s, floor 5 s.
    The Ambulance report's "green_only ~5 s floor" is the minimum, not a claim of sub-spec greens,
    and it states the floor greens occur equally ON/OFF (not rule-caused). Limitation #3 ("never
    ends a green before 10 s true green") is consistent with this (the 5 s greens are green_only /
    episode-end artifacts, confirmed by ITEM 3 and gmin=10 in ITEM 5). Reconciled, not contradictory.
  - *Effective tram weight:* consistent — ERRATA E1/E2, RESULTS erratum and CLAUDE all state the
    effective weight is w−1 = 9/29/99 and that trams contributed 0 only in the v2s **w=1** studies
    (not stage-1/2 V3/V4a/V4b).
  - *Ambulance limitations:* consistent — body and the added limitations both state precedence was
    code-verified only and never triggered (tram_postponed=0), arrival phase measured ON-only, and
    the conservative 10 s-green floor. ITEM 5 Part A **adds** live-simulation evidence for the
    precedence (an enhancement, not a contradiction).

---

## Interpretation (separated from verified facts)
The final reference version is internally consistent and faithfully measured: the model file,
network architecture, observation, reward, training-time configuration and candidate selection all
match their protocols; the phase plan honours yellow 3 s + all-red 3 s, min/max-green and no
conflicting green in deterministic re-runs; the two final controllers are measured by one metric
engine; and the documented ambulance precedence behaves as specified when a coincidence is forced.
The provenance caveats already in CLAUDE.md remain in force and are **not** re-litigated here:
demand and network are PROVISIONAL (synthetic osmWebWizard demand, netconvert geometry, default
→ sourced speeds), the ambulance scenarios are hand-timed stress tests, and SUMO's collision
detection does not prove geometric safety. These are limitations of the underlying study, not audit
failures.

## Decisions needed
None. No FAIL or NOT VERIFIED. (Had any arisen, the instruction was to report, not fix.)

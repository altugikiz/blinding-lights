# Errata — RL observation / reward / mask and green-timing audits

Documentation-only corrections from two read-only audits (no experiment was re-run; no model,
result data file, or historical protocol text was changed). Evidence files:
`rl/results/spec_audit/SPEC_AUDIT.md` and `rl/results/green_timing/GREEN_TIMING.md`.

## E1 — Reward wording (vs code)
Protocols (PROTOCOL_STAGE2/STAGE3) describe the reward as **"pressure (in − out)"** with **"the
tram counted w_tram× in the incoming term."** The code (`tls_env.py`) computes
**reward = zone_pressure = out − in** (maximised), and trams are **not** in the base
incoming/outgoing vehicle counts (they sit on separate tram lanes); the tram term is
**`reward -= (w − 1)·n_tram`**. Therefore the **effective tram weight is (w − 1)**, i.e. **0 at
w = 1**. The reward used in every study is as implemented; only the protocol prose is imprecise.
Evidence: SPEC_AUDIT.md (STEP 1/2, reward rows).

## E2 — Scope of "trams contributed 0 to the reward"
Correct where this was stated as "all earlier RL studies." It holds **only for the v2s studies
with `tram_reward_weight = 1.0`**: stage 3, stage 3b, the all-red sensitivity test, all-red B,
all-red C, and zero-shot V3bmg60_s0 (tram term = (1−1)·n = 0). It is **false** for the stage-1/2
variants on the legacy network — **V3 (w_tram 50), V4a (10), V4b (50)** had effective tram weights
**49 / 9 / 49**. **Study D** weights 10 / 30 / 100 give effective weights **9 / 29 / 99** (one less
than the nominal w). Evidence: SPEC_AUDIT.md "Required correction"; `train_stage1.py:46,49,50`.

## E3 — min_green / max_green semantics
The documented **"min_green 10 s"** is a threshold on the **decision counter**
(`MaxGreenEnforcer._phase_elapsed`, advanced in 5 s decision steps and not advanced during
yellow/all-red), **not** a guaranteed 10 s of true green. All non-actuated controllers (RL, plain
MP, MP+TSP, MP+pTSP, ALT) share this timer; actuated programs are SUMO `fixed_ts` (min/max from the
add-file). Measured true green durations (576 deterministic re-runs, all matching stored results;
GREEN_TIMING.md):
- **legacy, no all-red** (confirm/TSP/PTSP): median true green **12 s**, **~0.4 %** of greens
  < 10 s. Rare greens as short as **2 s** (≤0.2 %); **cause not determined** from
  `green_summary.csv` (consistent with a decision boundary falling ~2 s after green onset, not
  verified).
- **legacy, all-red 3 s** (Study B): median **9 s**, **68–89 %** of greens < 10 s.
- **green_only, all-red 3 s** (Studies C/D): median **10 s**, **≤0.2 %** of greens < 10 s.
- **No green exceeded max_green** in any configuration (the mask caps it).

## E4 — Affected conclusions
- **All-red sensitivity test** (PROTOCOL_ALLRED, seeds 5001–5020) and **Study B** ran under
  legacy + all-red, i.e. with **predominantly sub-10 s greens for all controllers**. Their verdicts
  are **within-configuration fair** (every controller used the same timer) but were obtained
  **outside the documented min-green spec**.
- **Study C "one change vs B":** `decision_mode=green_only` changed **both** the decision timing
  (no decision inside a transition) **and** the effective min green (true greens restored from
  median ~9 s / mostly sub-10 s under B to median ~10 s / ≥99.8 % ≥10 s under C). The **B→C
  improvement cannot be attributed to decision timing alone** — the restored green durations are a
  second consequence of the same one-line change. (It is still a single code change.)
- **Studies C and D** ran with **spec-compliant greens**; their conclusions are **not affected**.

## E5 — Study D safety note (verified from `study_d/per_episode.csv`)
The 10 normal-lane collisions (overlay `collision.action=warn`) occurred in **4 episodes**:
`mptsp_mg60` 3x seed 8006/1700 (3), `V3bARC_mg60_s3` 3x seed 8012/1700 (2),
`V3bD_w100_mg40_s0` 3x seed 8003/1700 (3), `V3bD_w100_mg60_s1` 2x seed 8018/0809 (2). **None in the
three selected Study-D candidates** (V3bD_w10_mg60_s0, V3bD_w30_mg60_s0, V3bD_w100_mg60_s3). 0
teleports across all 7600 episodes.

## Limitations note — Ambulance rule (final configuration, not an erratum)
These are scope limits of the accepted ambulance re-evaluation (RESULTS.md "Ambulance rule — final
configuration"), recorded for honesty; no result changed.
- **Precedence code-verified only.** Ambulance-first / tram-postponed precedence was verified by
  code inspection (STEP 0), **never triggered** in the 1920 test episodes (`summary.csv`
  tram_postponed = 0 everywhere; ambulance and tram force never coincided), so test T3 was not
  exercised against a real coincidence.
- **Arrival phase ON-only.** The ≈62 % red / ≈38 % green arrival mix was measured **only with the
  rule ON**; it was **not measured OFF** (`arrival_phase.csv` OFF rows 0/0) — a measurement
  limitation, not a result.
- **Conservative green floor.** The rule by design **never ends a green before 10 s true green**;
  the residual ON zone time-loss (≈3.4–5.6 s) partly reflects this choice, not an inherent floor.

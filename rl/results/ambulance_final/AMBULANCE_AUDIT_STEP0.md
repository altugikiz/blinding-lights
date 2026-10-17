# Ambulance rule — STEP 0 audit (read-only) + infra validation (branch ambulance-final)

Branch `ambulance-final` from main @ 1895a80. No code/model/result/protocol change in this file;
golden PASS. Evidence: `rl/ambulance_rule.py`, `rl/configs/PROTOCOL_AMBULANCE.md`,
`rl/eval_ambulance.py` (legacy driver), `rl/make_ambulance_v2.py` (new v2s routes).

## Rule summary (ambulance_rule.py + PROTOCOL_AMBULANCE)
- Detection D=200 m upstream of the stop line; hold H=15 s from hold-clock start; measurement
  zone = 200 m route-distance upstream of the stop line. Grant = nearest detected supported
  ambulance; lock until cleared or H elapsed; no preemption.
- Two actuation modes: **action** (`current_forced_phase()` returns the required phase; the
  controller/env applies the normal yellow + min-green) and **tls** (direct
  `setRedYellowGreenState` / `setProgram("y3s")`, for the actuated program only).
- Supported movements (protected 'G' exists): **baha_north straight → phase 2**, **meltem_east
  straight → phase 0**. **Unsupported** (permissive 'g' only, rule inert): **baha_south straight**,
  **meltem_west left** (PROTOCOL_AMBULANCE "Supported vs unsupported", `ambulance_rule.py`
  classify_movement).
- Old verdict (legacy full net): rule cut ambulance halt 2.8–4.8 s (OFF) → 0.4–0.7 s (ON).

## Trace: every TLS-changing path (quoted)
All direct TLS writes are gated by `self.mode == "tls"`: `_end_request` (`setProgram`/`setPhase`/
`setPhaseDuration`, L323–347) and `actuated_apply` (`setRedYellowGreenState`, L363–400). In
**action** mode the rule writes **nothing** to the TLS — it only returns
`current_forced_phase() -> req_phase` (L354–357), which the controller feeds as its action and the
**env** applies via sumo-rl + MaxGreenEnforcer + the all-red/green_only patch.

(a) **Skip yellow 3 s / all-red 3 s?** Action mode: **no** — the forced phase goes through the env
    transition (yellow 3 + all-red 3 under the reference config). tls mode inserts its own yellow
    but no all-red (predates all-red) — **not used** for the RL/MP controllers.
(b) **End a green before 10 s true green?** Action mode: **no** — the env's `set_next_phase`
    guard (`time_since < yellow+min_green → hold current`) defers the forced switch until min-green;
    under green_only min-green ≈ 10 s true green (green-timing audit).
(c) **Conflicting green?** No — the forced phase is a defined `GREEN_PHASE_STATES` phase.
(d) **Tram 60 s force interaction?** `observe(..., tram_waiting)` only increments `tram_postponed`
    (L289–290); when an ambulance is active, `current_forced_phase()` returns the ambulance phase
    regardless of tram wait → **ambulance takes precedence; the tram is postponed and counted.**
    This is the chosen precedence (the rule's purpose is emergency priority; a waiting tram is
    recorded, not served, while the request is active, bounded by H=15 s).
(e) **green_only interaction?** `observe()` runs every sim second (per-second hook); the force is
    applied at the next **decision**, which green_only only issues at a green onset — so no force is
    requested mid-transition. Consistent.

## Can the rule wrap the reference controllers without changing them?
**Yes.** Both V3bD_w30_mg60_s0 (RL, 29-dim mask) and MP+pTSP mg60 D100 (`MPPTSPController`) select
an action each decision; the wrapper replaces that action with `current_forced_phase()` when a
request is active (action mode), leaving each controller's own logic untouched. No TLS bypass; all
transitions use the env's yellow+all-red+green_only+min-green. (Confirmed by code; the legacy
`eval_ambulance.py` already uses this action-override pattern for RL and MP.)

## Infrastructure validated
`make_ambulance_v2.py`: routable v2s routes for all four approaches (checked against the v2s net;
meltem_east upstream edge 91763916#2 is absent in the junction-only cut, so the routable chain is
`91763916#3 91763916#5 91763916#7`; baha_north `336112873#3 336112873#4 91763916#7`; baha_south
`91763930#1 91763930#2 91763916#7`; meltem_west `963338738#0 91763916#7`, 208 m). Single-ambulance
insertion at a fixed depart verified to run in v2s.

## Remaining (not fabricated here)
STEP 1 new driver `eval_ambulance_final.py` (v2s + all_red_s=3 + green_only + overlay + the two
controllers + single fixed-time ambulance; rule ON/OFF) and tests T1–T4 (seed 101); STEP 2
PROTOCOL_AMBULANCE_FINAL.md (pre-registered, incl. the ambulance/tram precedence above and the
fixed depart time per approach); STEP 3 run (seeds 9001–9020 × 2 windows × 4 approaches × 2
controllers × ON/OFF × {1x,2x,3x}). baha_south and meltem_west are unsupported → rule ON==OFF
(negative controls); A1 can only pass for baha_north/meltem_east.

## Seed-block correction (provenance)
The task's default test block **9001–9020 is NOT fresh**: PROTOCOL_AMBULANCE.md:147 used **9001,
9003, 9007** as legacy pilot seeds. Per the "else next unused block, recorded" rule, the Study
test block is **9021–9040** (verified unused across protocols, configs, demand files and result
CSV seed columns). This is the block the pre-registration (STEP 2) will fix.

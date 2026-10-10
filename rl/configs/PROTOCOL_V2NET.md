# Junction-only network evaluation — Pre-registration (branch `v2-junction-only`)

Frozen before the evaluation run. Exploratory, on a branch; NOT merged to main. No
retraining. Follows the CLAUDE.md metric policy and provenance rule.

## Purpose

Test the existing controllers at the Baha Sürelsan × Meltem Bulvarı junction with the same
arrivals but WITHOUT the outside-the-junction effects documented in RESULTS.md addendum
2026-10-02 / `gridlock_cause_3x.md`: the 3x jam that starts at the netconvert
`-AddedOnRampEdge` ramp artifact, and the six other netconvert-generated traffic lights.

## What is removed

- All six uncontrolled traffic lights (reduced net has exactly ONE traffic light, the
  controlled junction; verified).
- All `-AddedOnRamp/-AddedOffRamp` edges (verified: none remain).

## What is lost (and how departures are handled)

- **Platooned arrivals** from the upstream signals and **upstream delays** are gone:
  vehicles now arrive at the reduced-network boundary as free-flow-shifted single
  vehicles, not in signal-metered platoons.
- **Departure times are free-flow shifted** (`rl/make_v2net_routes.py`, using the ORIGINAL
  net): each vehicle's depart = original depart + free-flow travel time over the dropped
  upstream edges, so it reaches the boundary when it would have in free flow. Vehicles that
  never enter the reduced net are dropped; each kept vehicle is its maximal contiguous
  kept-edge run containing the junction crossing (single connected route, no teleports).
- On **meltem_west**, vehicles enter **208–211 m before the stop line** because the next
  traffic light upstream sat at that point (so meltem_west keeps only 208.2 m upstream, not
  300 m — the only approach under 300 m).

## Accepted geometry differences (Step 1) and their measured effect

The controlled junction is identical (TLS id, 21 links + from/to-lane mapping, 3 green + 3
yellow states, 9 controlled lanes, widths/speeds, stop-line coordinates, all 29 internal
lanes). Three boundary approach lanes had their upstream shape lengthened when their
upstream traffic light was removed (meltem_east +0.10 m, meltem_west +3.01 m, tram T3:0
+8.91 m). Their logical `length` attribute was **restored to the original**, so every
length-/position-dependent quantity is **0 % changed** and nothing moves relative to the
stop line (E3 free-flow baseline, the 200 m RL/E3 zone, the tram Meltem-stop → stop-line
distance 186.6 m). Only a cosmetic upstream shape remains (>200 m from the stop line).
Details: `rl/results/v2net_step1_identity.md`.

## Zero-shot

The RL models (V2mg40 s0/s1/s2) were trained on the FULL network and are **not retrained**.
Max-Pressure and the actuated programs are algorithmic/fixed. This is a zero-shot transfer
test of the same controllers and phase plan to the reduced network.

## Controllers (ambulance rule OFF, no ambulances)

- **V2mg40** with the tram-service mask — the 3 selected models in `rl/models/final/`
  (`V2mg40_s0_ck_190000`, `V2mg40_s1_ck_190000`, `V2mg40_s2_ck_10000`), obs v2 29-dim,
  max_green 40, tram_force on.
- **Max-Pressure** headlink at **max green 40** and **max green 60**.
- **actuated_y3** and **actuated_y3s** (SUMO actuated programs; byte-identical add-files on
  the reduced net, which are TLS-id/phase-string based).

## Demand / seeds / windows

- Demand levels **1x, 2x, 2.5x, 3x** (reduced route files `sumo/v2/v2.passenger.*.rou.xml`,
  cut from the committed full-net route files; per-approach and per-movement crossing counts
  verified EQUAL to `rl/results/demand_saturation.md` for every level).
- The **10 stage-2 evaluation seeds 42–51**.
- Both stage-2 windows: **08:00–09:00** and **17:00–18:00** (real T3 timetable, cut to the
  reduced net; tram arrival at the Meltem stop verified identical to the full net, Δ 0.0 s).

## Metrics (CLAUDE.md metric policy)

- **Primary:** car **E3** junction-zone control delay and **tram delay**
  (`JunctionControlDelayTracker`, hardcoded free-flow baseline = identical to full net).
- **Secondary:** total delay with its **zone / elsewhere / unfinished / backlog**
  decomposition; arrived vehicles; insertion backlog; teleports; **share of gridlocked
  episodes** (gridlock = arrived cars < 90 % of the reduced-net scheduled cars:
  1x<435, 2x<869, 2.5x<1094, 3x<1304).
- Reported as **means with 95 % CI** (unit of analysis = episode; RL pools its 3 models).
- Per-episode **per-link signal-safety** count recorded (`rl/signal_safety.py`).

## Comparison

Reduced network vs the **stage-2 full-network results** for the same controller and demand
level (full-net stage-2 covered 1x/2x/3x; 2.5x has no full-net stage-2 counterpart and is
reported reduced-only).

## Provenance / caveats

- Demand is still **synthetic (PROVISIONAL)** osmWebWizard demand (CLAUDE.md "Demand
  provenance"); the reduced network is a derived junction-only cut (PROVISIONAL).
- **3x is roughly the peak-hour level implied by the municipal daily volume** for Meltem
  Bulvarı (11,016 veh/day, Antalya Gürültü Eylem Planı) **only under the assumptions listed
  in `rl/results/demand_reality_check.md`** (assumed peak-hour share 7–10%, two-directional
  reading); it is not a measured peak hour.

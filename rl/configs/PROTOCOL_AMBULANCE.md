# Ambulance Priority Rule — Pre-registration Protocol (FROZEN)

Frozen before any evaluation run. No retraining. The rule is a runtime layer above the
existing controllers; models, the network and existing results are unchanged. Results are
on the **current provisional network and synthetic demand** (see CLAUDE.md "Network
provenance" / "Demand provenance"); they are not field measurements.

Date frozen: 2026-10-02.
Evaluation module of record for golden check: `rl/evaluation.py` (must PASS, unchanged).

## Definitions (verbatim)

- **Stop line:** the end of the ambulance's approach lane at the controlled junction.
- **Detection:** the first simulation step at which the ambulance is within D metres of the
  stop line, measured along its route.
- **Cleared:** the first simulation step at which the ambulance's rear end has left the
  internal lanes of the controlled junction, i.e. it is on the outgoing edge with lane
  position >= its own length.
- **Measurement zone for ambulance metrics:** from 200 m route-distance upstream of the stop
  line until "cleared".
- **Hold-clock start:** the instant the request is granted if the required phase is already
  active; otherwise the instant the required phase becomes active after the normal yellow
  transition.

## Detection distance

D = **200 m** (design parameter, NOT a real-world value).

## The single emergency mechanism

This rule (`rl/ambulance_rule.py`) is the ONLY emergency mechanism. The old Emergency
Priority Layer (`rl/eval_emergency_priority.py`, EPL) stays OFF and must never be active
together with this rule.

## Supported vs unsupported movements

The rule acts only for ambulance movements for which some phase gives the signal link a
**protected 'G'**. Movements with only a permissive 'g' are **unsupported**: the rule does
not act for them, they are excluded from the main scenario, and they are listed in the
report. (TLS link indices and phase states from `rl/approach_defs.py`
`GREEN_PHASE_STATES`.)

| movement | approach edge → out edge | link(s) | protected 'G' in | status | required phase |
|---|---|---|---|---|---|
| baha_north straight ("WEST") | `336112873#4` → `91763916#7` | 0 | phases 1 and 2 | **supported** | **2** (Baha through; tie-break = phase giving the whole approach the most protected greens) |
| meltem_east straight ("EAST") | `91763916#5` → `91763916#7` | 5,6,7 | phase 0 | **supported** | **0** (Meltem through) |
| baha_south straight ("NORTH") | `91763930#2` → `91763916#7` | 13 | — (only 'g' in phase 2) | **unsupported** | — |
| meltem_west left ("SOUTH") | `963338738#0` → `91763916#7` | 19 | — (only 'g' in phase 0) | **unsupported** | — |

## Rule behaviour

- **Grant:** when no request is active, the detected ambulance with the smallest distance to
  the stop line is granted priority.
- **Activation:** if the required phase is already active it is held, overriding max green.
  Otherwise the controller waits until the current phase has had its 10 s minimum green, runs
  the normal 3 s yellow, then activates the required phase.
- **Lock:** a granted request stays active until that ambulance is cleared or H seconds have
  passed since hold-clock start. Newly detected ambulances cannot preempt an active request;
  they are considered after it ends.
- **Expiry:** if H is reached before the ambulance is cleared, the request expires, is not
  granted again for that ambulance, and control returns to the underlying controller. Expired
  requests are counted and reported.
- **Hierarchy:** ambulance rule > tram-service rule > underlying controller. The tram rule
  resumes after the request ends.
- **Release:** when no request is active, control returns to the underlying controller at the
  next decision step, unchanged.
- **OFF:** the underlying controller is completely unchanged.

Actuation (one shared decision, two adapters): for RL and Max-Pressure (through `TLSEnv`) the
chosen agent action is overridden with the required phase (sumo_rl applies the 3 s yellow and
10 s min green; holding overrides max green). For SUMO actuated `y3s` (`fixed_ts`) the rule
drives the TLS directly via `setRedYellowGreenState` (10 s min green on the current phase,
then 3 s yellow, then the required green) and hands control back with `setProgram(..., "y3s")`
when the request ends.

## Maximum emergency hold H

H = **15 s** = the pilot 95th percentile (11 s) rounded up to the next multiple of 5 s. **H is
an experimental safety parameter, not a field value.**

## Vehicle type (PROVISIONAL)

The ambulance `vType` is copied verbatim from `sumo/osm.ambulance_hard.rou.xml` and is
**PROVISIONAL** (stress-test parameters, not measured): `vClass="emergency"`,
`speedFactor="1.4"`, `speedDeviation="0.0"`, `emergencyDecel="9.0"`, `length="5.5"`,
`width="2.1"`, `maxSpeed="22.2"`, and **`has.bluelight.device="false"` (stays off)**. The
existing ambulance vType is unchanged.

## Scenario

- Passenger demand **1x and 2x**; real T3 timetable (`make_tram_routes.py`, window
  08:00–09:00). **3x is excluded** (see RESULTS.md addendum 2026-10-02: 3x total delay is
  confounded by the upstream network artifact).
- **8 ambulances per hour**, using the route edges of the **supported** ambulance movements
  from Step 0 (WEST = `336112873#1 336112873#3 336112873#4 91763916#7`; EAST =
  `91763916#2 91763916#3 91763916#5 91763916#7`), alternating the two routes to reach 8.
  Depart times drawn uniformly at random in **[120 s, 3300 s]** from the episode seed
  (`numpy.default_rng(seed)`; `rl/make_ambulance_routes.py`). **8 per hour is a stress level
  for the priority mechanism, not a measured frequency.**

## Controllers

- **V2mg40** with the tram-service mask — the 3 selected models in `rl/models/final/`
  (`V2mg40_s0_ck_190000`, `V2mg40_s1_ck_190000`, `V2mg40_s2_ck_10000`), obs v2 29-dim,
  max_green 40, tram_force on.
- **Max-Pressure** headlink, max green 60.
- **actuated_y3s** (SUMO actuated y3+skip).
- Each with the ambulance rule **OFF** and **ON**.

## Seeds / design

- The **10 stage-2 evaluation seeds 42–51**, window 08:00–09:00.
- **Paired design:** same seed and the same ambulance departures for OFF and ON and for all
  controllers (ambulance file is seeded by the episode seed; traffic SUMO seed = episode
  seed).

## Metrics

- **Primary:** ambulance **halt time in the measurement zone** (seconds with speed
  < 0.1 m/s), per ambulance.
- **Secondary:** ambulance **time loss in the measurement zone** (Δ of SUMO `getTimeLoss`
  over the zone, the time-loss analogue of car E3); **car E3** delay (junction-zone control
  delay, excluding ambulances and trams, via `JunctionControlDelayTracker`); **tram delay**;
  **intervention cost per episode** = number of granted requests, number of expired requests,
  total seconds the underlying controller was overridden, and number of times the
  tram-service rule was postponed (counted only for RL, which is the only controller with a
  tram rule: decision-seconds with an active request while a tram was waiting ≥ t_max).
- **Per-ambulance timestamps in the raw CSV:** `detection_time`, `grant_time`,
  `hold_clock_start`, `cleared_time`, and derived `detection_to_grant`, `grant_to_green`,
  `green_to_clearance`.

## Statistics

- Unit of analysis is the **episode**. Ambulance metrics are averaged within the episode
  first (over ambulances that reached the zone).
- For each controller and density: mean with 95% CI; and the **paired difference**
  d_i = ON_i − OFF_i over episodes with the same seed (and same model for RL) as mean and
  95% t-interval. RL pools its 3 models as in the stage-2 protocol (**n = 30 pairs**); the
  others have **n = 10 pairs**.

## Sensitivity

D = **100 m**, 1x only, ON only.

## Pilot (pre-registration input)

- **Pilot seeds: 9001, 9003, 9007** — confirmed used nowhere else in the repo
  (`grep -rn "\b<seed>\b" rl/ sumo/ | grep -v venv/__pycache__` returns 0 lines each). These
  are disjoint from every evaluation/validation/training seed.
- Pilot: rule ON, no hold limit, 1x and 2x, each controller (RL = s0 model only), 3 seeds
  (18 episodes). Metric = time from hold-clock start until cleared, over granted requests
  whose ambulance reaches and clears.
- **Pilot distribution (n = 140 granted+cleared requests):** min 2 s, median 10 s, 95th
  percentile **11 s**, max 12 s.
- **Exclusions:** unsupported movements 0 (only supported routes are generated); requests
  that never activated 0; ambulances that never reached 0; **granted but never cleared 0**.
  (4 granted+cleared ambulances cleared under an already-compatible phase before the forced
  phase activated, so they have no `hold_clock_start` and are not in the 140; all 144 pilot
  ambulances were granted and cleared.)
- **Resulting H = 15 s.** Guard (Step 1d) passes: H ≤ 60 s and no supported ambulance was
  granted priority but never cleared.

## Provisional note

All results are on the current provisional network (osmWebWizard/netconvert, with the
`ramps.guess` artifact) and synthetic demand, with PROVISIONAL ambulance parameters. They are
not field measurements.

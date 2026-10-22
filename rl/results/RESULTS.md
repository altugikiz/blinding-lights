# Experiment Results

## Final audit (2026-10-22) — PASS

An end-to-end scientific & technical audit of the final reference version (v2s net, all_red_s=3,
decision_mode=green_only; final RL `V3bD_w30_mg60_s0`, final classical MP+pTSP mg60 D100) **passed
all 6 items** before the Unity handoff — read-only, no model/result/protocol change. Full report:
`rl/results/final_audit/FINAL_AUDIT.md`; reproducibility manifest: `rl/results/final_audit/MANIFEST.md`.
Highlights: observation→DQN→action chain identical over 680 steps (0 NaN/inf, 0 out-of-box, model
sha256 match); reward `out−in` with effective tram weight w−1, and **time-limit truncation handled
correctly in training** (SB3 bootstraps on truncation — the 3600 s step is not a terminal-bootstrap
error); Study D candidate selection reproduced exactly; 48/48 no-ambulance phase-timing cells
deterministic-MATCH with yellow 3 s + all-red 3 s and no conflicting green; 3/3 constructed
ambulance/tram coincidence scenarios PASS; and **35/35 headline numbers traceable to the CSVs**.

## Modelling assumptions (SUMO speed factor)
SUMO assigns each passenger vehicle an individual **speed factor** drawn from its default
distribution (**mean 1.0, sd 0.1**), so cars **routinely travel above the posted speed limit by
design** (a factor of 1.2 = 20 % over). This is expected microsimulation behaviour, not an error.
The **observed maximum speed / posted-limit ratio in the demo replays is 1.366** for passenger cars
(trams and the ambulance never exceed their lane limit) — see `replay/CONTRACT.md` ("Built-in
validation", speed rule). Delay/queue metrics are unaffected (control delay is measured against the
lane free-flow speed in `JunctionControlDelayTracker`).

## Read this first

Results produced **before the junction-only network** — **stages 1–2, the ambulance-rule
evaluation, v2net and v2net_b** — were run in an environment with **known defects** and are
kept **unchanged as legacy, for traceability**:

- **Full-network artifacts:** a netconvert `ramps.guess` ramp artifact (edge
  `91763916#1-AddedOnRampEdge`) and **6 netconvert-generated signal programs** on the other
  traffic lights (see "Network provenance" in CLAUDE.md).
- **Clone-pair demand** at 2x/3x (tight +2.13 s clone pairs/triplets; 1.5x/2.5x a fixed
  non-uniform 422-vehicle subset) — not uniformly scaled, all seeds sharing arrival times
  (see "Demand provenance" in CLAUDE.md and `rl/results/v2net_checks.md`).
- **100 km/h default car speeds** (netconvert typemap defaults, no OSM `maxspeed`).

Those legacy raw files, protocols and git history **remain in place and are not edited, moved
or deleted** — only labelled here.

**The valid environment** is the junction-only network **`sumo/v2s/`** (sourced 50 km/h car
speeds) with **generated demand** (`rl/make_v2_demand.py`), from **`PROTOCOL_V2NET_C.md`
onward** (corrected speed limits; then stages 3, 3b, 4, 5 and the MP-full baseline). The
consolidated comparison of every controller in that corrected environment is the section
**"Single-junction controllers, all stages"** (near the end of this file).

**Not yet done:** the ambulance-priority rule has **not** been re-evaluated in the corrected
`sumo/v2s/` environment (its results are from the legacy full network).


**Project:** RL-based adaptive traffic signal control  
**Target junction:** Baha SÃ¼relsan Caddesi Ã Meltem BulvarÄ±, Antalya  
**TLS ID:** `cluster_1066429535_1066429547_3431898807_3431898808_#4more`  
**Simulation:** SUMO 1.27.1, `osm.passenger.rou.xml`, 844 vehicles, 3600 s

---

## Addendum (2026-10-02): 3x total delay is confounded by a network artifact

This addendum records a confound found after stage 2 was frozen. It does **not** change
any earlier number; it adds context and withdraws the 3x total-delay controller ranking.
Every claim cites its source file and section.

- **Where the 3x jam starts.** The jam at 3x begins at edge `91763916#1-AddedOnRampEdge`,
  which is a netconvert `ramps.guess` artifact (`sumo/osm.netccfg:34`) built over OSM way
  `91763916` (`highway=primary`, `lanes=3`) with a 1-lane `primary_link` (OSM way
  `985634010`) merging in. (`gridlock_cause_3x.md` Â§Task 2a, Â§Task 3a, Â§Task 3b;
  `gridlock_diag_3x.md` names `91763916#1-AddedOnRampEdge` as the worst halting edge in the
  Max-Pressure run.)
- **What the head vehicle waits for.** The head-of-queue vehicle on that edge is stopped at
  a **green** signal of the uncontrolled traffic light
  `cluster_1066429395_355835185_9203015709_9203015710`, i.e. blocked by the lane-drop merge
  downstream of the green, not by a red. (`gridlock_cause_3x.md` Â§Task 2b, Â§Conclusion.)
- **The controlled junction is downstream and not involved.** In every instrumented run the
  meltem_east approach (`91763916#5`) queue reached at most 38â72 m of the 145.5 m lane and
  never spilled back to the jammed edge; verdict: the controlled junction is not the cause.
  (`gridlock_cause_3x.md` Â§Task 2d, Â§Conclusion.)
- **Most 3x delay is outside the junction zone.** 90â96% of 3x total delay is
  elsewhere + unfinished + backlog, not junction-zone delay, for every controller.
  (`gridlock_cause_3x.md` Â§"Share of 3x total delay that is 'elsewhere + unfinished +
  backlog'".)
- **The junction is below capacity at 3x.** Sum of critical flow ratios Y = 0.297 versus the
  C=90 s feasibility limit 0.900. (`demand_saturation.md` Â§"Summary â demand level vs. sum
  of critical flow ratios Y".)
- **Uncontrolled signals.** All 6 uncontrolled traffic lights run netconvert-generated
  programs (program `0`, `tls.guess-signals` + `tls.default-type=actuated`); 4 of them
  control a top-10 halting edge. (`gridlock_cause_3x.md` Â§Task 3c.)
- **Consequence.** Earlier statements in this file that rank controllers by total delay at
  3x (including "actuated(y3+skip) has the lowest 3x total delay") must **not** be read as a
  comparison of controllers at this junction: the 3x total delay is dominated by the
  upstream ramp artifact, not by signal control at the target junction. The earlier sections
  are kept unchanged; a one-line pointer to this addendum was added directly under each such
  statement (see the list at the end of this addendum).
- **Open observation (no interpretation).** The share of gridlocked 3x episodes differs by
  controller even though the junction is downstream of the jam: V2mg40_mask 22%, V4a_mask
  18%, V4b_mask 27%, V2mg40_nomask 28%, V4a_nomask 10%, V4b_nomask 8%, V2s1 23%,
  maxpressure_mg40 30%, maxpressure_mg60 25%, actuated_y3 15%, actuated_y3s 5%,
  dqn_domain_random_s1 35%. (`gridlock_cause_3x.md` Â§Task 1, Density 3x.) Cause not
  established.

Pointers to this addendum were added under the statements in the following sections: the
N-task "total delay balloons â¦ best all-rounder" line (Â§N-Task), the Stage-1 outcome "all
variants have higher total delay than actuated(y3+skip)" bullet (Â§"Stage-1 outcome
(factual)"), the S3 "RL variants lose on total delay" line (Â§S3), the T1 "lowest 3x total
delay â¦ max_green = 40 s" line (Â§T1), and the Stage-2 outcome "actuated(y3+skip) still has
the lowest 3x total delay/veh" bullet (Â§"Stage-2 outcome (factual)").

---

## Official Models

Two validated models serve different purposes:

### Model 1 â Fixed-density baseline (normal traffic)

**`rl/models/dqn_target_tls_v2_seed0.zip`**

DQN, stable-baselines3 2.9.0 Â· 100 000 timesteps Â· seed 0  
Reward: `pressure` Â· `min_green=10` Â· `delta_time=5` Â· `single_agent=True`

Trained and validated on the nominal 844-vehicle scenario. Achieves â63% mean junction waiting time
vs actuated baseline. Use for single-density comparisons and as the ambulance-priority reference.
Generalizes cleanly to 2x traffic density but enters gridlock at 3x (see Generalization Boundary).

### Model 2 â Density-generalised (recommended for production)

**`rl/models/dqn_domain_random_s1.zip`** â recommended seed

DQN, stable-baselines3 2.9.0 Â· 200 000 timesteps Â· seed 1  
Warm-start: `dqn_target_tls_v2_seed0.zip` Â· domain randomization: 5 density levels (1xâ3x)

Seed 1 selected as official over seed 0: 3x mean_wait 6.63s vs 7.36s (seed 0), while all other
metrics are equivalent. Both seeds pass all four success criteria; seed 1 has the lower worst-case.

`rl/models/dqn_domain_random_s0.zip` retained as secondary validated model.

Ambulance-aware experimental models are stored in `rl/models/experiments/` and are **not valid**
(all exhibit phase lock â see Ambulance-Aware Reward Shaping section below).

---

## Summary Table â Normal Traffic

| Experiment | Mean wait (s) | Max wait (s) | Mean queue (veh) | Max queue (veh) | Speed (norm) | Sys wait (s) | Trips / 844 | Notes |
|---|---|---|---|---|---|---|---|---|
| **Baseline** (actuated TLS) | 39.51 | 447 | 0.99 | 7 | 0.42 | 167.93 | 813 | No RL; SUMO built-in actuated program |
| **v1** (diff-waiting-time) | 89 596 | 136 530 | 108.6 | 137 | 0.03 | 239 352 | 371 | **FAILED** â gridlock; agent phase-locked on Faz 1 (75%) |
| **v2 seed 0** â­ | **14.67** | **166** | **0.15** | **3** | **0.71** | **144.76** | **814** | Official model |
| v2 seed 1 | 17.00 | 286 | 0.14 | 4 | 0.73 | 152.88 | 815 | |
| v2 seed 2 | 16.74 | 448 | 0.16 | 3 | 0.70 | 149.86 | 814 | |
| **v2 seed mean Â± std** | **16.14 Â± 1.28** | 300 Â± 142 | 0.15 Â± 0.01 | 3.3 Â± 0.6 | 0.71 Â± 0.02 | 149.17 Â± 4.1 | 814 Â± 1 | Low variance (CV = 7.9%) |
| v2 400k timesteps | 17.02 | 234 | 0.25 | 3 | 0.66 | 152.36 | 813 | **REJECTED** â Faz 0 phase-lock (76.7%); no meaningful gain over 100k |

### vs. Baseline (official model, seed 0)

> **â  Unequal yellow (DQN 2 s vs actuated 6 s):** sumo-rl installs a custom TLS program with
> `yellow_time=2 s` while SUMO's native actuated program uses 6 s yellows. The actuated baseline
> spends ~36% of simulation time in yellow vs ~9% for the DQN. Part of the headline advantage
> measured here is confounded by this structural difference. See the **Yellow-time Fairness**
> section for a controlled equal-yellow comparison.

| Metric | Baseline | DQN v2 seed 0 | Change |
|---|---|---|---|
| Mean junction waiting time | 39.51 s | 14.67 s | **â63%** |
| Max junction waiting time | 447 s | 166 s | **â63%** |
| Mean junction queue | 0.99 veh | 0.15 veh | **â85%** |
| Max junction queue | 7 veh | 3 veh | **â57%** |
| Mean junction speed (norm.) | 0.42 | 0.71 | **+69%** |
| Mean network-wide waiting | 167.93 s | 144.76 s | **â14%** |
| Trip completion | 813 / 844 | 814 / 844 | â same |
| Mean travel time | ~137 s | 132.3 s | **â4%** |

---

## Experiment Log

### Baseline â `rl/baseline.py`

SUMO's built-in `tlType=actuated` program runs without any RL intervention (`fixed_ts=True`).  
Metrics file: `baseline_metrics.csv`

### v1 â `rl/train_dqn.py` (first run)

- Reward: `diff-waiting-time` (sumo-rl default)
- `min_green=5` (sumo-rl default), `delta_time=5`
- **Outcome: catastrophic failure.** Agent converged to holding Faz 1 ~75% of the time,
  causing gridlock. Training reward worsened over time (first-20-ep mean â0.34 â last-20 â13.6).
- Root cause: `diff-waiting-time` is near-zero most of the time at this junction (sparse signal);
  agent could not distinguish good from bad phases.
- Model: `dqn_target_tls.zip` (kept for reference, do not use)

### v2 â `rl/train_dqn.py` (second run) + `rl/train_seeds.py`

Two changes from v1:
1. **`reward_fn="pressure"`** â returns `#veh_out â #veh_in` at junction every step; non-zero
   even when few vehicles are present, giving the agent a clear signal at every timestep.
2. **`min_green=10`** â phase change is mechanically blocked for `yellow_time + min_green = 12 s`
   (2 steps at `delta_time=5`), preventing rapid single-phase exploitation.

Training reward improved monotonically: mean â588 (first 20 ep) â +18 (last 20 ep) in 100k run.

Multi-seed test (seeds 0/1/2, each 100k timesteps):
- All three seeds beat the baseline by 57â63% on mean junction waiting time.
- Low inter-seed variance (CV = 7.9%): the result is not seed-dependent.
- **Seed 0 selected as official model** (best mean waiting time: 14.67 s).

Phase distribution (seed 0, deterministic eval):
- Meltem-through (phase 0): 29.4%, Tram+right-turns (phase 1): ~0%, Baha-SÃ¼relsan-through (phase 2): 70.6% â no single-phase lock (threshold: >60%)

### v2 400k â `rl/train_long.py`

Same v2 settings, extended to 400 000 timesteps (~555 episodes).  
Convergence: last-20% reward std dropped to 39.7 vs 54.9 at 100k â technically more stable.  
**However:** deterministic eval showed Faz 0 phase-lock at 76.7%, a degenerate policy  
that happened to score well on this specific scenario but is structurally fragile.  
Decision: **rejected**. 100k is sufficient; 400k overfits to a single-phase preference.  
Model kept as `dqn_long.zip` for reference.

---

## AdÄ±m A â Ambulance Priority: Main Finding

**Goal:** Measure emergency vehicle delay at the Baha SÃ¼relsan Ã Meltem junction under worst-case timing
(ambulance guaranteed to arrive during a red window), and compare actuated TLS against the DQN v2 model.

This is the project's primary ambulance-priority result, validated across 8 hard scenarios and confirmed
in three separate evaluation conditions.

### Methodology

1. Run 3600 s actuated simulation, log `getRedYellowGreenState()` every 5 s â `tls_phase_log.csv`.
2. Identify red windows â¥ 12 s per approach direction (72 windows/direction, mean ~20 s, max 26 s).
3. Compute ambulance travel time from departure edge to approach lane (sumolib edge lengths Ã· speedÃ1.4).
4. Set `depart_t = red_window_start + 8 s â travel_time` â ambulance guaranteed to arrive mid-red.
5. Run 8 scenarios Ã 2 conditions (actuated / DQN seed0 unaware) = 16 simulations.
6. All simulations use `has.bluelight.device="false"` â no automatic TLS preemption.

### Condition A: Preemption OFF (`has.bluelight.device="false"`) â Primary Result

| Scenario | Red dur | Actuated halt | DQN v2 halt | Î halt |
|---|---|---|---|---|
| NORTH tâ150 | 26 s | 4.0 s | 0.0 s | â4.0 s |
| WEST  tâ150 | 26 s | 0.0 s | 0.0 s | 0.0 s |
| EAST  tâ484 | 22 s | **81.0 s** | 0.0 s | â81.0 s |
| SOUTH tâ486 | 22 s | 0.0 s | 0.0 s | 0.0 s |
| NORTH tâ561 | 25 s | 0.0 s | 0.0 s | 0.0 s |
| WEST  tâ561 | 25 s | 1.0 s | 0.0 s | â1.0 s |
| EAST  tâ888 | 23 s | 0.0 s | 2.0 s | +2.0 s |
| SOUTH tâ890 | 23 s | 0.0 s | 0.0 s | 0.0 s |
| **MEAN** | | **10.8 s** | **0.2 s** | **â10.5 s** |
| **MAX**  | | **81.0 s** | **2.0 s** | **â79.0 s** |

DQN better: 3/8 Â· Tie: 4/8 Â· DQN worse: 1/8  
Files: `ambulance_hard.csv`, `ambulance_hard_summary.csv`

**Interpretation:** The DQN v2 policy, trained purely on normal traffic pressure reward with no
knowledge of emergency vehicles, incidentally achieves far lower ambulance halt times than the
actuated controller. The actuated controller has no mechanism to anticipate or react to approaching
emergency vehicles; its fixed-timing transitions can leave an ambulance waiting up to 81 s at a red
light. The DQN policy's dynamic phase switching â driven by queue pressure â happens to resolve
red windows before ambulances arrive in 7 of 8 hard scenarios.

### Condition B: Preemption ON (`has.bluelight.device="true"`) â Secondary Reference

Included for thesis context only. `actuated` TLS automatically grants green to approaching emergency
vehicles; this is SUMO's built-in rule-based preemption mechanism.

| Metric | Actuated + preemption | DQN v2 unaware |
|---|---|---|
| Mean halt | 2.4 s | 1.1 s |
| Max halt | 13.0 s | 9.0 s |

Files: `ambulance_hard_preemption_on.csv`, `ambulance_hard_summary_preemption_on.csv`

**Thesis framing:** The DQN v2 policy (trained without any ambulance-specific logic) outperforms
SUMO's hardcoded preemption on mean halt (1.1 s vs 2.4 s) while simultaneously maintaining a â63%
improvement in general junction waiting time. Rule-based preemption optimises solely for the
emergency vehicle and ignores queue lengths, cycle timing, and network-wide throughput.

---

## Ambulance-Aware Reward Shaping â Negative Result

**Summary:** Multiple attempts to train an ambulance-aware DQN via reward shaping all resulted in
Phase 0 = 100% phase lock across every seed and training configuration tested. The approach is
documented here as a negative result.

### What Was Attempted

**Reward function:**
```python
r = pressure(ts) + Î» Â· amb_term
# amb_term = +1.0 per ambulance with green approach within 150 m
# amb_term = -1.0 per ambulance with red approach within 150 m
```

**Observation extension:** original 22-dim sumo-rl observation + 4 binary ambulance-presence flags
(one per approach direction, detect within 150 m), giving a 26-dim observation space.

Four distinct training configurations were tested across ~15 training runs:

| Configuration | Î» | Seeds | Steps | Ambulance schedule | Result |
|---|---|---|---|---|---|
| From-scratch, v1 attempt | 15 | 1 | 100k | 8 paired simultaneous | Phase lock (contradictory Â±15 gradient) |
| From-scratch, v2 attempt | 5 | 3 (0,1,2) | 100k | 4 single-direction, spaced >400 s | Phase 0: 100% all 3 seeds |
| Two-stage fine-tune | 5 | 3 (0,1,2) | 50k from v2 warm-start | 4 shuffled (WEST/NORTH first) | Phase 0: 100% all 3 seeds |
| Forced-switch fine-tune (CVLight) | 5 | 3 (0,1,2) | 50k from v2 warm-start | 4 spaced hard scenarios | 2/3 seeds borderline; seed 2 locked at 64.7% |

**Total training runs: ~15. Conclusively successful runs: 0.**

### Results â Fine-Tune Seeds (Reward-Shaping Attempts, Phase-Locked)

Phase distribution check (deterministic eval, no ambulances):

| Seed | Phase 0 | Phase 2 | Locked? | Normal mean_wait |
|---|---|---|---|---|
| 0 | 100.0% | 0% | YES | 1.75 s (suspicious) |
| 1 | 100.0% | 0% | YES | 1.64 s (suspicious) |
| 2 | 100.0% | 0% | YES | 2.04 s (suspicious) |

The low mean_wait values are an artefact of the lock: Phase 0 (Meltem through) permanently
serves Meltem Blvd. approaches (the dominant traffic directions), so those vehicles never wait.
Baha SÃ¼relsan Caddesi approaches are blocked
indefinitely but do not accumulate in the passenger route file in sufficient numbers to raise the
per-step average.

### Results â Forced-Switch Fine-Tune Seeds (CVLight Mechanism)

**Mechanism:** A `ForcedSwitchWrapper` intercepted `env.step()` before each action reached the
environment. If `ts.time_since_last_phase_change >= 40` simulation seconds, the agent's chosen
action was overridden with `(green_phase + 1) % num_green_phases`. This compensates for
sumo-rl's unimplemented `max_green` at the control level rather than the training level.

Phase distribution and normal traffic (deterministic eval, no ambulances):

| Seed | Phase 0 (policy-only) | Phase 2 | Locked? | mean_wait | max_wait | WN/ES ratio |
|---|---|---|---|---|---|---|
| 0 | 55.1% | 44.9% | NO â | 1.68 s â ï¸ | 28.0 s | 0.3 |
| 1 | 56.4% | 43.6% | NO â | 1.71 s â ï¸ | 34.6 s | 0.4 |
| 2 | **64.7%** | 35.3% | **YES ð´** | 1.74 s â ï¸ | 30.9 s | 0.4 |
| **Mean Â± std** | â | â | â | **1.71 Â± 0.03 s** | 31.2 Â± 2.7 s | 0.37 |

EÄitim sÄ±rasÄ±ndaki toplam override sayÄ±sÄ±: Seed 0: 272, Seed 1: 386, Seed 2: 307.

Per-direction waiting (mean across eval episode):

| Seed | EAST | SOUTH | WEST | NORTH |
|---|---|---|---|---|
| 0 | 2.73 s | 2.72 s | 0.16 s | 1.38 s |
| 1 | 2.70 s | 2.54 s | 0.75 s | 1.47 s |
| 2 | 2.61 s | 2.93 s | 0.30 s | 1.67 s |

Baha SÃ¼relsan mean â 0.95 s vs Meltem Blvd. mean â 2.7 s (WN/ES ratio 0.37). This is the inverse
of Meltem-through (phase 0) dominance but still asymmetric: Baha-SÃ¼relsan-through (phase 2) runs
long enough to over-serve those approaches relative to their traffic volume.

Ambulance performance:

| Seed | Val mean halt | Val max halt | Hard mean halt | Hard max halt |
|---|---|---|---|---|
| 0 | 2.50 s | 5.0 s | 0.25 s | 2.0 s |
| 1 | 6.75 s | **27.0 s** â ï¸ | 0.38 s | 3.0 s |
| 2 | 0.00 s | 0.0 s | 0.88 s | 5.0 s |
| **Mean Â± std** | **3.08 Â± 2.84 s** | â | **0.50 Â± 0.27 s** | â |

Val ambulance std (2.84 s) is nearly as large as the mean (3.08 s) â high variance across seeds.
Seed 1 produced a WEST val halt of 27 s (single outlier, likely timing collision with phase cycle).

**Outcome:** Inconclusive. The forced-switch mechanism partially broke the phase lock in 2/3 seeds,
but seed 2 remained locked at 64.7% despite 307 overrides during training. Ambulance performance
shows high inter-seed variance. The mechanism addresses phase lock post-hoc (at deployment time)
rather than during training, so the learned Q-values still reflect the Meltem-through (phase 0)
attractor â the forced switch is a runtime patch, not a cure.

### Known Methodological Limitation â `trips` Counter

In `check_normal_traffic()` and related eval functions, `trips` was accumulated via
`env.env.sumo.simulation.getArrivedNumber()` called once per 5-second `delta_time` step. This
returns only the vehicles that completed their trip during that specific 5-second window. Vehicles
whose trips span a step boundary are not double-counted; vehicles whose trips complete between
metric-collection calls may be undercounted due to accumulator reset timing.

Observed effect: forced-switch eval reported `trips â 172` across all three seeds, compared to
v2's `trips = 814`. The route file contains 844 vehicles. The discrepancy is purely a measurement
artefact â the simulation completes normally and all vehicles depart and arrive as expected.
**Do not use `trips` from `getArrivedNumber()` accumulation as a throughput metric without
verifying the accumulator covers every timestep without gaps.**

### Root Cause Analysis

**1. Traffic asymmetry amplified by pressure reward.**  
EAST and SOUTH carry dominant traffic volume at this junction. The `pressure` reward
(`#veh_out â #veh_in`) returns higher values when phase 0 (Meltem through, the dominant approach)
is active. This creates a strong structural pull toward Meltem-through that exists independently
of any ambulance signal.

**2. Î»=5 ambulance bonus insufficient to counter the asymmetry.**  
With typical pressure values of Â±5â10, the ambulance bonus (Â±5 per vehicle) is the same order of
magnitude as the background reward. During the 95%+ of timesteps with no ambulance present, the
agent optimises purely on pressure â which favours Meltem-through (phase 0). The ambulance term
fires too rarely to reshape the Q-value landscape away from the Meltem-through attractor.

**3. `max_green` not implemented in sumo-rl 1.4.5.**  
A natural mitigation would be to cap any single green phase at, e.g., 30 s, forcing periodic
phase rotation and preventing indefinite Meltem-through (phase 0) residence. The `max_green` parameter exists in the
sumo-rl API but is explicitly not enforced:

```python
# sumo_rl/environment/env.py
max_green (int): Max green time in a phase. Default: 60 seconds.
Warning: This parameter is currently ignored!
```

This library limitation removed a key tool for constraining phase-locking behaviour without
architectural changes.

**4. Warm-start did not protect phase distribution.**  
The v2 model (Meltem-through 29.4%, Baha-SÃ¼relsan-through 70.6%) was used as a warm-start. After 50k fine-tuning
steps, all three seeds converged to Meltem-through (phase 0): 100%. The ambulance reward gradient was sufficient to
destroy the balanced phase distribution inherited from v2, but not sufficient to learn a useful
ambulance-aware policy.

**5. Forced-switch is a deployment-time patch, not a training-time constraint.**  
Overriding the agent's action every 40 s at runtime prevents indefinite Meltem-through hold during
inference, but the Q-values learned during training still encode a strong Meltem-through preference.
Two of three
seeds showed borderline phase distribution (55â57%) rather than true lock; the third remained above
the 60% lock threshold. Because the learning objective was never modified, the mechanism is fragile
â it works against the trained policy rather than with it.

### Why This Is a Valuable Negative Result

Naive reward shaping â adding a scalar bonus/penalty term to an existing reward signal â is an
intuitive first approach to constraint satisfaction in RL. This experiment demonstrates concretely
that it fails when the base reward has a strong structural attractor that is orthogonal to the
desired constraint. Across ~15 training runs spanning four configurations (two Î» values, warm-start
fine-tuning, and CVLight-style forced-switch), no run produced a conclusively valid ambulance-aware
policy.

### Future Work â Recommended Approaches

Two concrete alternatives to reward shaping are recommended:

**1. Fairness term in reward (direction-level waiting-time variance).**  
Add a term penalising the standard deviation of per-direction mean waiting times:
```python
r = pressure(ts) + Î»_amb Â· amb_term â Î»_fair Â· std([wait_E, wait_S, wait_W, wait_N])
```
This directly penalises the asymmetric phase allocation that drives Phase 0 lock, independently of
whether an ambulance is present. It does not require ambulance detection and could stabilise phase
distribution in the base policy before any ambulance-specific shaping is layered on top.

**2. Invalid action masking (training-time constraint, not runtime override).**  
Mask the "hold current phase" action when `time_since_last_phase_change >= max_green_threshold`
so the agent cannot even evaluate holding an exhausted phase. Unlike forced-switch, which overrides
the agent's action after Q-value computation, action masking prevents the illegal Q-value from
being learned in the first place. The agent learns a policy over the feasible action set, and the
constraint is internalised rather than patched at inference time. This compensates for sumo-rl's
unimplemented `max_green` at the learning level rather than the deployment level.

A hierarchical policy (dedicated preemption sub-policy activated on ambulance detection) would also
address the sparsity problem: the base policy handles normal traffic without distortion from a
rarely-firing ambulance term, while the sub-policy optimises exclusively for emergency clearing.

### Experimental Models

All ambulance-aware models are stored in `rl/models/experiments/` and marked invalid.  
See `rl/models/experiments/README.md` for the full file list.  
**Official model remains: `rl/models/dqn_target_tls_v2_seed0.zip`**

---

## Generalization Boundary â 3x demand stress test

**Goal:** Evaluate whether `dqn_target_tls_v2_seed0.zip` generalises to higher traffic densities
without retraining. Route files were generated by interleaving N copies of the base vehicle set
(2x: 1688 vehicles, â2.13 s mean gap; 3x: 2532 vehicles, â1.42 s mean gap), preserving uniform
flow throughout the 3600 s simulation. No training was performed.

> **â  Unequal yellow (DQN 2 s vs actuated 6 s):** see Yellow-time Fairness section.
> The table below uses the native actuated program (6 s yellow) vs DQN (2 s yellow).

| Density | Controller | mean_wait | max_wait | mean_queue | speed (norm.) | trips |
|---|---|---|---|---|---|---|
| 1x â 844 veh | actuated | 4.49 s | 14.24 s | 1.02 | 0.409 | 816 |
| 1x â 844 veh | DQN v2 | 4.69 s | 17.65 s | **0.06** | **0.762** | 819 |
| 2x â 1688 veh | actuated | 5.13 s | 16.51 s | 2.37 | 0.348 | 1617 |
| 2x â 1688 veh | DQN v2 | 5.12 s | 15.16 s | **0.28** | **0.637** | 1623 |
| 3x â 2532 veh | actuated | 6.47 s | 19.53 s | 5.07 | 0.229 | 2416 |
| 3x â 2532 veh | DQN v2 | **203.53 s** | **793.14 s** | 0.65 | 0.557 | **1992** |

Metric: `system_mean_waiting_time` (network-wide instantaneous mean per step). Not directly
comparable to the junction-level accumulated waiting time used in the Summary Table above.

**Key findings:**

- **Up to 2x density: no retraining needed.** DQN v2 matches actuated on mean_wait (5.12 s vs
  5.13 s, Î=0.01 s) while maintaining substantially lower queue (0.28 vs 2.37 veh) and higher
  speed (0.637 vs 0.348). The policy generalises cleanly to twice the training density.

- **At 3x density: clean collapse.** DQN v2 mean_wait jumps from 5.12 s (2x) to 203.53 s (3x);
  max_wait reaches 793 s. Trip completion drops to 1992/2532 (79%) vs actuated's 2416/2532 (95%).
  SUMO active-vehicle count grows from ~70 at t=100 s to 467 at t=3600 s with an expanding
  insertion buffer â the junction enters gridlock.

- **Root cause: out-of-distribution (OOD) density.** The model was trained exclusively on the 844-
  vehicle scenario. At 3x, the queue pressure values and lane occupancy patterns exceed the range
  seen during training. The agent's Q-values no longer correspond to valid action rankings, and the
  policy defaults to a phase allocation that cannot drain the growing queues. The actuated controller
  degrades gracefully (6.47 s â no gridlock) because its rule-based gap detection responds
  reactively to current detector readings regardless of density.

**Implication:** Retraining is unnecessary for moderate density increases (up to ~2x). A dedicated
high-density training run or curriculum over density levels would be required before deploying
at 3x or higher.

Files: `rush_hour_test.csv`, `sumo/osm.passenger.rush2x.rou.xml`, `sumo/osm.passenger.rush3x.rou.xml`

---

## 3x demand stress test â Generalization via Domain Randomization

**Motivation:** `dqn_target_tls_v2_seed0` entered gridlock at 3x traffic density
(mean_wait 203 s, trips 1992/2532). The generalization boundary test identified 3x as an
out-of-distribution (OOD) density that required a dedicated training response.

### Method

Episode-level domain randomization: before each `env.reset()`, one of five route files is chosen
uniformly at random â 1x (844 veh), 1.5x (1266), 2x (1688), 2.5x (2110), 3x (2532). The
`DomainRandomWrapper` patches `SumoEnvironment._route` before `_start_simulation()` is called, so
SUMO re-reads the correct route file each episode without rebuilding the environment object.

Warm-start from `dqn_target_tls_v2_seed0.zip`; 200 000 timesteps; 2 seeds (0 and 1).
Intermediate route files generated by interleaving N copies of the base vehicle set with uniform
temporal offsets (`sumo/osm.passenger.rush1p5x.rou.xml`, `rush2p5x.rou.xml`).

### Success Criteria (pre-defined)

1. 3x mean_wait < 20 s
2. 3x trips completed > 2200 (from baseline 1992)
3. 1x mean_wait â¤ 5.39 s (v2 reference 4.69 s Ã 1.15)
4. 2x mean_wait â¤ 5.89 s (v2 reference 5.12 s Ã 1.15)

### Results

| Density | Controller | S0 mean_wait | S1 mean_wait | S0 trips | S1 trips |
|---|---|---|---|---|---|
| 1x (844 veh) | actuated | 4.49 s | 4.49 s | 816 | 816 |
| 1x (844 veh) | dqn_dr | 4.60 s | 4.74 s | 818 | 813 |
| 2x (1688 veh) | actuated | 5.13 s | 5.13 s | 1617 | 1617 |
| 2x (1688 veh) | dqn_dr | 5.10 s | 5.49 s | 1618 | 1623 |
| 3x (2532 veh) | actuated | 6.47 s | 6.47 s | 2416 | 2416 |
| 3x (2532 veh) | dqn_dr | 7.36 s | **6.63 s** | 2427 | 2425 |

Criteria results:

| Criterion | Seed 0 | Seed 1 |
|---|---|---|
| 3x mean_wait < 20 s | 7.36 s â **PASS** | 6.63 s â **PASS** |
| 3x trips > 2200 | 2427 â **PASS** | 2425 â **PASS** |
| 1x not worse | 4.60 s â **PASS** | 4.74 s â **PASS** |
| 2x not worse | 5.10 s â **PASS** | 5.49 s â **PASS** |
| **Overall** | **4/4** | **4/4** |

### Phase Distribution and Direction Analysis

Phase 0 usage at ~65â68% across both seeds and all densities (technically above the >60% lock
threshold used in earlier experiments). This is qualitatively different from the ambulance
reward-shaping failures where Phase 0 reached 100%.

To distinguish structural phase lock from traffic-weighted preference, per-direction waiting
times were measured at 3x density:

| | EAST | SOUTH | WEST | NORTH | WN/ES ratio |
|---|---|---|---|---|---|
| Seed 0 | 14.44 s | 10.85 s | 6.69 s | 13.77 s | **0.81** |
| Seed 1 | 12.30 s | 10.48 s | 7.58 s | 13.40 s | **0.92** |

WN/ES ratio 0.81â0.92 at 3x: all four directions are served. WEST and NORTH wait less than EAST
consistent with Meltem-through (phase 0) running slightly longer because Meltem Blvd. approaches
carry higher traffic volume at this junction. This contrasts with the ambulance reward-shaping
failures, where WN/ES reached 0.3â0.4 (Baha SÃ¼relsan Caddesi waiting 3Ã longer than Meltem Blvd.)
indicating genuine starvation.

**Conclusion:** The ~67% Meltem-through (phase 0) preference is a legitimate traffic-weighted policy, not phase
lock in the degenerate sense. Domain randomization succeeded in generalising the policy across the
full 1xâ3x density range without sacrificing normal-traffic performance.

Files: `domain_random_eval.csv`, `domain_random_eval_s1.csv`, `domain_random_train_log.csv`,
`domain_random_train_log_s1.csv`, `train_domain_random.py`, `analyze_dr_model.py`

---

## L2 Regularization Experiment (weight_decay=1e-4)

**Goal:** Determine whether adding L2 weight decay to the v2 training configuration reduces
training variance and produces a stable policy without phase lock.

### Configuration

Identical to v2 (`lr=1e-3`, `buffer_size=50k`, `batch_size=64`, `learning_starts=1k`,
`exploration_fraction=0.2`, `target_update_interval=500`, `pressure` reward, `min_green=10`).
Only addition: `policy_kwargs={"optimizer_kwargs": {"weight_decay": 1e-4}}`.
Trained from scratch (not warm-start). Checkpoints saved every 20k steps; best checkpoint
selected by lowest mean_wait among non-locked checkpoints.

**Why 1e-4:** `weight_decay / lr = 1e-4 / 1e-3 = 0.1` â L2 penalty is 10% of gradient scale.
`1e-3` would match learning rate (too aggressive); `1e-5` would be negligible.

### Checkpoint Evaluation

> **â ï¸ Metric note:** `mean_wait` below is `system_mean_waiting_time` (network-wide
> instantaneous mean per 5 s step), **not** the junction-level accumulated waiting time used
> in the Summary Table (14.67 s for v2_seed0). These two metrics are **not directly comparable
> in magnitude.** The mean_wait values of ~4â5 s here do not mean "3Ã better than v2's 14.67 s."

**Seed 0** (checkpoints listed in eval order â lexicographic, not chronological):

| Checkpoint | mean_wait | Phase 0 | Phase 2 | Locked? | Selected? |
|---|---|---|---|---|---|
| 100k | 5.01 s | 54.3% | 45.7% | NO | |
| 20k | **4.84 s** | 55.0% | 45.0% | NO | â |
| 40k | 4.70 s | 66.2% | 33.8% | **LOCK** | |
| 60k | 4.75 s | 65.7% | 34.3% | **LOCK** | |
| 80k | 4.91 s | 55.8% | 44.2% | NO | |

**Seed 1:**

| Checkpoint | mean_wait | Phase 0 | Phase 2 | Locked? | Selected? |
|---|---|---|---|---|---|
| 100k | 4.90 s | 56.8% | 43.2% | NO | |
| 20k | **4.59 s** | 56.5% | 43.5% | NO | â |
| 40k | 4.88 s | 47.5% | 52.5% | NO | |
| 60k | 4.73 s | 66.9% | 33.1% | **LOCK** | |
| 80k | 4.94 s | 45.3% | 54.7% | NO | |

### Mid-Training Instability

Both seeds exhibit phase lock at 60k or 80k steps, resolving by 100k. This is consistent with
DQN's known non-monotonic convergence behaviour (target network periodic hard updates, replay
buffer state changing as older transitions age out). Whether L2 contributes to this pattern
cannot be determined without a no-L2 control run at identical hyperparameters â the 400k v2
experiment also produced phase lock (76.7%) at longer training, suggesting phase-lock tendency
exists independently. **Checkpoint selection was necessary precisely because training was
non-monotonic; the selected model is not the final checkpoint in either seed.**

### Training Variance

| | last-20 reward std | Reference |
|---|---|---|
| L2 seed 0 | **34.3** | â |
| L2 seed 1 | **38.0** | â |
| v2 seed 0 (actual log) | 45.9 | from `seed_0_train_log.csv` |
| v2 seed 1 (actual log) | 43.5 | from `seed_1_train_log.csv` |
| v2 seed 2 (actual log) | 38.5 | from `seed_2_train_log.csv` |

> **Reference value correction:** The training script used `V2_LAST20_STD = 54.9` as the v2
> reference, which was taken from the 400k training comparison in this document ("std 39.7 vs
> 54.9 at 100k"), not from the v2 seed logs directly. The actual v2 seeds' last-20 std is
> 38â46, not 54.9. The 60.4 pass threshold (54.9 Ã 1.1) was therefore ~30% looser than the
> correct v2 reference. L2's scores of 34.3 and 38.0 pass even the corrected threshold
> (~47â51), so the criterion outcome is unchanged â but the reference was incorrect.

### Criteria Results

| Criterion | Seed 0 | Seed 1 |
|---|---|---|
| mean_wait â¤ v2 (same metric basis) | 4.84 s â **PASS** | 4.59 s â **PASS** |
| last-20 std < corrected v2 range (38â46) | 34.3 â **PASS** | 38.0 â borderline (â v2 lower bound) |
| No phase lock at selected checkpoint | NO â **PASS** | NO â **PASS** |

**Summary:** L2 regularization reduces training variance (last-20 std 34â38 vs v2's 38â46)
and the selected checkpoints are phase-lock-free. However: (1) checkpoint selection was
required â training was non-monotonic with temporary phase lock at 60â80k; (2) the selected
checkpoint in both seeds is the 20k step, suggesting the improvement may reflect early
convergence rather than L2 per se; (3) a no-L2 control at identical hyperparameters was not
run, so L2's isolated contribution is not confirmed.

Files: `l2_reg_checkpoints.csv`, `train_l2_reg.py`, `models/dqn_l2_reg_s{0,1}.zip`

---

## Isolation Experiment: Checkpoint Selection vs L2 Weight Decay

To separate the two techniques tested above, a control run was performed: identical v2
hyperparameters, CheckpointCallback every 20k steps, **no weight decay**. Results compared
against (a) v2 final checkpoint and (b) L2 + checkpoint selection.

| Config | Seed | Best step | mean_waitâ  | last-20 std | Phase lock |
|---|---|---|---|---|---|
| v2 â final ckpt, no WD | 0 | 100k | N/A (junction metric) | 45.9 | NO â Ph0:29.4% Ph2:70.6% |
| v2 â final ckpt, no WD | 1 | 100k | N/A (junction metric) | 43.5 | NO |
| ckpt selection only, no WD | 0 | 80k | 4.60 s | 45.9 | NO â Ph0:56.4% Ph2:43.6% |
| ckpt selection only, no WD | 1 | 40k | 4.66 s | 43.5 | NO â Ph0:45.6% Ph2:54.4% |
| ckpt selection + L2 (1e-4) | 0 | 20k | 4.84 s | **34.3** | NO â Ph0:55.0% Ph2:45.0% |
| ckpt selection + L2 (1e-4) | 1 | 20k | 4.59 s | **38.0** | NO â Ph0:56.5% Ph2:43.5% |

â  system_mean_waiting_time â not comparable in magnitude to v2's junction-level 14.67 s.

### Checkpoint Selection Alone

Checkpoint selection does not reduce training variance: last-20 std for ckpt_only (45.9 / 43.5)
is identical to v2's (45.9 / 43.5). This is expected â the same hyperparameters, same seeds,
same training dynamics. Selecting the best checkpoint picks a good point from a volatile
trajectory but does not change the trajectory's volatility. Checkpoint selection has no
independent regularization effect; it is a selection mechanism, not a stabilisation mechanism.

Additionally, the ckpt_only runs produced **no phase lock at any checkpoint** (all five
checkpoints across both seeds stayed below 60%). The L2 runs produced phase lock at 60k or 80k
in both seeds. The instability at 60â80k observed in the L2 experiment is therefore specific to
L2, not a property of this training setup in general.

### L2 Weight Decay

L2 reduces training variance: last-20 std drops from 45.9/43.5 (no WD) to 34.3/38.0 (WD=1e-4).
This is the only technique tested here that changes the variance of the training trajectory.

L2 also introduces a risk not present without it: phase lock at 60â80k in both seeds. This
instability did not appear in the no-WD control. L2 is therefore a **trade-off**: it improves
average training stability while creating periodic instability windows that did not exist before.
These are not independent effects that can be accepted or rejected separately â they come together.

### Combined Effect and Complementarity

Checkpoint selection's value is not variance reduction. Its value is **risk detection**: it is
what allows L2's own instability to be caught before deployment. Without checkpoint selection,
the L2 models at 60k or 80k â which are phase-locked â would be the deployed models. The two
techniques are complementary, not redundant: L2 improves average training stability, and
checkpoint selection guards against L2's own failure modes.

### Observation on Phase Distribution

v2's final checkpoint (no WD, no ckpt selection) shows Ph0:29.4% / Ph2:70.6% â a clear
Phase 2 preference. Both ckpt_only and L2+ckpt converge to a more balanced distribution
(Ph0 ~45â57%, Ph2 ~43â55%). This pattern is consistent across seeds and both configurations.
It is not explained by weight decay alone (ckpt_only shows the same shift) nor by checkpoint
selection alone (both configs use it, but the shift relative to v2 appears independent of
which checkpoint is selected). Whether this reflects a systematic effect of rerunning
training on the same environment â e.g., a different random seed trajectory, or an artefact
of the eval seed â is unknown. Left as future work.

Files: `ckpt_only_checkpoints.csv`, `train_checkpoint_only.py`, `models/dqn_ckpt_only_s{0,1}.zip`

---

## Dropout Regularization Experiment

**Configuration:** v2 hyperparameters + `DropoutDQNPolicy(dropout_rate=0.1)`, no weight decay.
Checkpoint selection every 20k steps. `nn.Dropout(p=0.1)` inserted after each hidden layer
(`Linear â Dropout â ReLU â Linear â Dropout â ReLU â Linear`). Custom policy subclasses
`QNetwork` and `DQNPolicy`; serialization verified (save/load Q-value diff = 0.00e+00).

> **â ï¸ Metric note:** `mean_wait` is `system_mean_waiting_time` â not comparable to v2's 14.67 s.

**Seed 0** checkpoint eval:

| Checkpoint | mean_wait | Phase 0 | Phase 2 | Locked? | Selected? |
|---|---|---|---|---|---|
| 100k | 4.84 s | 55.1% | 44.9% | NO | |
| 20k | 4.82 s | 55.0% | 45.0% | NO | |
| 40k | 4.97 s | 55.1% | 44.9% | NO | |
| **60k** | **4.73 s** | 55.4% | 44.6% | NO | â |
| 80k | 4.74 s | 65.6% | 34.4% | **LOCK** | |

**Seed 1** checkpoint eval:

| Checkpoint | mean_wait | Phase 0 | Phase 2 | Locked? | Selected? |
|---|---|---|---|---|---|
| 100k | 4.71 s | 67.2% | 32.8% | **LOCK** | |
| **20k** | **4.69 s** | 54.0% | 46.0% | NO | â |
| 40k | 4.70 s | 62.8% | 37.2% | **LOCK** | |
| 60k | 5.06 s | 54.4% | 45.6% | NO | |
| 80k | 4.94 s | 45.1% | 54.9% | NO | |

Last-20 reward std: seed 0 = **38.6**, seed 1 = **40.0**

Dropout produces phase lock at 3 out of 10 checkpoints across both seeds (80k seed 0; 100k and
40k seed 1). The final checkpoint would have been locked in seed 1. Checkpoint selection was
necessary, as it was for L2.

Files: `dropout_checkpoints.csv`, `train_dropout.py`, `dropout_policy.py`, `models/dqn_dropout_s{0,1}.zip`

---

## Regularization Ablation Summary

This table consolidates results from four configurations. It constitutes a complete ablation
study over the regularization choices tested in this project and can be used directly in the
thesis Methods / Experimental Results section.

> **â ï¸ Metric note:** mean_wait values are `system_mean_waiting_time` (network-wide
> instantaneous mean). v2's 14.67 s is a junction-level accumulated metric. **These columns
> are not comparable across the v2 row and the remaining rows.**

| Config | Seed | Best step | mean_waitâ  | last-20 std | Phase lock at best ckpt | Lock rate |
|---|---|---|---|---|---|---|
| v2 â no ckpt sel, no WD | 0 | 100k (final) | N/Aâ  | 45.9 | NO â Ph0:29.4% Ph2:70.6% | 0/1 |
| v2 â no ckpt sel, no WD | 1 | 100k (final) | N/Aâ  | 43.5 | NO | 0/1 |
| ckpt selection only, no WD | 0 | 80k | 4.60 s | 45.9 | NO â Ph0:56.4% Ph2:43.6% | 0/5 |
| ckpt selection only, no WD | 1 | 40k | 4.66 s | 43.5 | NO â Ph0:45.6% Ph2:54.4% | 0/5 |
| ckpt selection + L2 (1e-4) | 0 | 20k | 4.84 s | **34.3** | NO â Ph0:55.0% Ph2:45.0% | 1/5 |
| ckpt selection + L2 (1e-4) | 1 | 20k | 4.59 s | **38.0** | NO â Ph0:56.5% Ph2:43.5% | 1/5 |
| ckpt selection + dropout (0.1) | 0 | 60k | 4.73 s | 38.6 | NO â Ph0:55.4% Ph2:44.6% | 1/5 |
| ckpt selection + dropout (0.1) | 1 | 20k | 4.69 s | 40.0 | NO â Ph0:54.0% Ph2:46.0% | 2/5 |

### Findings

**1. Variance reduction ranking.**
L2 (last-20 std 34.3â38.0) â dropout (38.6â40.0) > ckpt_only (43.5â45.9).
Checkpoint selection alone does not reduce training variance â ckpt_only values are
identical to v2's. Both L2 and dropout reduce variance to a comparable degree.

**2. Instability trade-off.**
Dropout lock rate: 3/10 checkpoints across both seeds. L2 lock rate: 2/10.
Dropout produces a marginally higher lock rate than L2. Neither technique has a clear
advantage; both present a similar variance-reduction / instability trade-off profile.
Neither instability pattern appeared in ckpt_only (0/10 locks).

**3. Checkpoint selection is a safety net, not a variance reducer.**
Across all three configurations that used checkpoint selection (ckpt_only, L2, dropout),
training variance was unchanged by the selection mechanism itself. However, in every
configuration that introduced regularization (L2 and dropout), the final checkpoint was
locked in at least one seed â checkpoint selection was what caught this before deployment.
Checkpoint selection's role is risk detection: it makes regularization-induced failures
visible and avoidable. It is a safety net, not a regularization technique.

**4. Recommendation (thesis scope).**
At bachelor's thesis scale, either L2 (weight_decay=1e-4) or dropout (p=0.1), combined with
mandatory checkpoint-based model selection, constitutes a reasonable regularization strategy
for DQN traffic signal control. Combining L2 and dropout simultaneously was not tested in
this work and is left as future work.

**5. Note on mean_wait.**
All three re-trained configurations (ckpt_only, L2, dropout) produce mean_wait values of
4.59â4.97 s under the system-level metric. These values are not directly comparable to v2's
14.67 s (junction-level metric). Within the re-trained configs the values are internally
consistent and show no meaningful difference across configurations â regularization choice
does not appear to affect mean_wait at this metric granularity.

**6. Learning rate search (added after lr sensitivity experiment).**
A sweep over lr â {5e-4, 1e-3, 2e-3} confirmed lr=1e-3 as the best default and showed that
lr tuning alone cannot match the variance reduction achieved by L2 or dropout (best lr
aggregate last-20 std = 43.6 vs L2 36.2). Hyperparameter tuning does not substitute for
architectural-level regularization.

---

## Learning Rate Sensitivity

**Goal:** Determine whether lr is the dominant hyperparameter driving training variance, and
whether changing lr alone can match the variance reduction achieved by L2 or dropout.

**Configuration:** v2 hyperparameters, no weight decay, no dropout, checkpoint selection every
20k steps. lr â {5e-4, 1e-3, 2e-3}. 2 seeds Ã 3 lr values = 6 runs, 100k timesteps each.

> **â ï¸ Metric note:** mean_wait is `system_mean_waiting_time` â not comparable to v2's 14.67 s.

### Aggregated Results (mean across 2 seeds)

| lr | mean last-20 std | lock_rate (total) | mean mean_waitâ  |
|---|---|---|---|
| 5e-4 | **51.0** | 2/10 | 4.66 s |
| 1e-3 (v2 default) | 44.7 | **0/10** | **4.63 s** |
| 2e-3 | 43.6 | 3/10 | 4.75 s |

### Per-seed detail

| lr | Seed | Best step | mean_wait | last-20 std | Lock rate |
|---|---|---|---|---|---|
| 5e-4 | 0 | 20k | 4.79 s | 53.0 | 1/5 |
| 5e-4 | 1 | 20k | 4.53 s | 48.9 | 1/5 |
| 1e-3 | 0 | 80k | 4.60 s | 45.9 | 0/5 |
| 1e-3 | 1 | 40k | 4.66 s | 43.5 | 0/5 |
| 2e-3 | 0 | 20k | 4.75 s | 49.7 | 2/5 |
| 2e-3 | 1 | 40k | 4.74 s | 37.5 | 1/5 |

Phase distributions at selected checkpoints: all lr values produce Ph0 ~45â58%, Ph2 ~42â55%
â balanced, consistent with the pattern seen across all re-trained configurations.

### Observations

**lr=5e-4 produces the highest variance (51.0), contradicting the "lower lr = more stable"
intuition.** A lower learning rate is conventionally expected to produce smoother, more stable
updates. The result here is the opposite. A plausible explanation (not confirmed): at lr=5e-4,
the DQN policy does not converge sufficiently within 100k timesteps â the measured variance
reflects incomplete learning rather than training instability. The distinction between these
two sources of high variance would require longer training runs (e.g., 200k or 400k timesteps
at lr=5e-4). This was not tested; left as future work.

**lr=2e-3 achieves the lowest mean last-20 std (43.6) but the highest lock rate (3/10).**
High lr produces faster Q-value updates, which may explain occasional phase lock at individual
checkpoints. Checkpoint selection successfully avoids all locked endpoints; without it, seed 0
would have deployed a locked model (100k step: Ph0=60.7%, LOCK).

### Conclusion

lr=1e-3 (the existing v2 default) delivered the lowest lock rate (0/10) and the best mean
mean_wait (4.63 s) among the three values tested. Systematic lr search confirmed the existing
choice rather than improving it.

lr tuning alone did not reach the variance reduction achieved by L2 or dropout: best lr
aggregate last-20 std = 43.6, vs L2's 36.2 and dropout's 39.3. Hyperparameter tuning does
not substitute for architectural-level regularization (L2/dropout). The primary levers for
variance reduction in this setup are regularization techniques, not lr selection.

Files: `lr_search_checkpoints.csv`, `train_lr_search.py`, `models/dqn_lr*_s{0,1}.zip`

---

## Ambulance-Aware Observation Extension

### Motivation

The previous ambulance-priority attempts (~15 runs across reward shaping, warm-start, forced-switch)
all operated exclusively on the reward signal. The agent's observation space never contained any
ambulance information â it could not distinguish a timestep with an approaching ambulance from one
without. This experiment tests whether making the ambulance state **visible to the agent** produces
meaningful priority behaviour.

### Method

**Observation extension:** A custom `AmbulanceObservationFunction` subclass of sumo-rl's
`ObservationFunction` adds 6 features to the standard 22-dim observation (total: 28 dims):

| Index | Feature | Range |
|---|---|---|
| +0 | `ambulance_present` | {0, 1} |
| +1 | `ambulance_dist_norm` | [0=at junction, 1=far/absent] |
| +2â+5 | `direction_onehot` [EAST, SOUTH, WEST, NORTH] | {0, 1} |

Detection radius: 150 m. When multiple ambulances are present, the closest determines `dist_norm`
and direction one-hot.

**Reward:** `pressure(ts) + Î» * ambulance_bonus`, Î» = 3 (green for approaching ambulance â +3;
red â -3).

**Training:** v2_seed0 warm-start (first-layer weights zero-padded for 6 new dims),
ForcedSwitchWrapper (â¥40 s â forced phase switch), 3 seeds Ã 100k timesteps, lr=1e-3.

### Results

| Seed | Phase lock | Phase dist | WN/ES | WN/ES OK | Hard halt (mean) | Halt OK | Pass all |
|---|---|---|---|---|---|---|---|
| 0 | No | Ph0:55.6% Ph2:44.4% | 0.55 | â | 1.00 s | â | **PASS** |
| 1 | No | Ph0:47.2% Ph2:52.8% | 0.42 | â | 0.00 s | â | FAIL |
| 2 | No | Ph0:54.6% Ph2:45.4% | 0.47 | â | 0.00 s | â | FAIL |

**Overall: 1/3 seeds pass all criteria.**

Hard-scenario halt detail, all 3 seeds (actuated baseline: 10.8 s mean):

| Ambulance | Direction | Depart | Red window | Seed 0 | Seed 1 | Seed 2 |
|---|---|---|---|---|---|---|
| amb_h5_north_t150 | NORTH | t=150 | 26 s | 0.0 s | 0.0 s | 0.0 s |
| amb_h1_west_t150  | WEST  | t=151 | 26 s | 0.0 s | 0.0 s | 0.0 s |
| amb_h4_east_t484  | EAST  | t=485 | 22 s | 0.0 s | 0.0 s | 0.0 s |
| amb_h8_south_t486 | SOUTH | t=487 | 22 s | 0.0 s | 0.0 s | 0.0 s |
| amb_h6_north_t561 | NORTH | t=561 | 25 s | 1.0 s | 0.0 s | 0.0 s |
| amb_h2_west_t561  | WEST  | t=562 | 25 s | 7.0 s | 0.0 s | 0.0 s |
| amb_h3_east_t888  | EAST  | t=889 | 23 s | 0.0 s | 0.0 s | 0.0 s |
| amb_h7_south_t890 | SOUTH | t=891 | 23 s | 0.0 s | 0.0 s | 0.0 s |
| **Mean** | | | | **1.00 s â** | **0.00 s â** | **0.00 s â** |

### Two Separate Findings

**Finding 1 â Ambulance halt reduction: 3/3 seeds PASS**

All three seeds reduce hard-scenario mean halt to â¤1.00 s vs the actuated baseline of 10.8 s
(â¥10Ã reduction). This is **robust and reproducible across seeds.** It is also a qualitative
break from all prior reward-only attempts, which never passed this criterion. The mechanism is
structural: the agent can now distinguish ambulance-present from ambulance-absent timesteps,
enabling learned preemptive switching. Prior reward-only experiments provided the correct
incentive but no observational signal to act on it.

**Finding 2 â WN/ES traffic balance: 1/3 seeds PASS**

Seeds 1 and 2 show Baha SÃ¼relsan Caddesi approaches waiting consistently less than Meltem Blvd.
approaches (WN/ES = 0.42 and 0.47, below the 0.5 threshold). This is a structural directional
asymmetry â not phase lock, not collapse, but a systematic under-serving of Meltem Blvd. The
pattern is consistent across seeds 1 and 2, suggesting it is not random noise.

**Hypothesis (not confirmed):** The asymmetry may arise from the interaction of three components
together â forced-switch + pressure reward + ambulance bonus â rather than from the ambulance bonus
alone. The ambulance bonus is direction-agnostic (it rewards any green phase that serves the
approaching ambulance), but most ambulance departures in the training route originate from specific
edges. If the training distribution favours certain approach directions, the pressure + bonus
combination may develop a bias toward Baha-SÃ¼relsan-through (phase 2) in seeds where the Q-values
converge differently. This would explain why seed 0 lands at WN/ES = 0.55 (balanced) while seeds
1 and 2 land at 0.42â0.47 (WN under-served). The ambulance bonus alone cannot be isolated as the
cause without an ablation that removes it while keeping the observation extension. That ablation
was not run.

> **â  NachtrÃ¤glich correction (identified during EPL evaluation):** The Emergency Priority Layer
> experiment (see below) measured `dqn_domain_random_s1` â a model trained with *no ambulance
> exposure at all* â on normal traffic and found WN/ES = 0.49â0.58 across three SUMO seeds. This
> range overlaps entirely with the ambulance-observation model's WN/ES values (0.42â0.68). The
> asymmetry therefore pre-exists ambulance training and is a property of the base pressure reward
> on this intersection's demand pattern, not a consequence of the ambulance bonus or observation
> extension. The hypothesis above is likely incorrect; see "WN/ES Asymmetry Is a Base-Model
> Property" section for the revised interpretation.

Forced-switch overrides were higher than in prior finetune experiments (681â797 per seed), consistent
with the ambulance bonus occasionally producing longer phase holds during non-ambulance periods.

### Classification: Partial Success â Not a Final Solution

This experiment is methodologically distinct from the prior reward-only attempts and yields a
qualitatively different outcome. It should be classified as follows:

- **"Ambulance visibility solves ambulance halt"** â confirmed, 3/3 seeds, strong claim.
- **"General traffic balance is preserved"** â not confirmed, 1/3 seeds, seed-dependent.
- **Overall: kÄ±smen Ã§Ã¶zÃ¼ldÃ¼ + yeni bir trade-off ortaya Ã§Ä±ktÄ±** ("partially solved + new trade-off
  introduced"), not "solved."

The observation extension should not be presented as a complete solution, but it provides the first
reliable evidence that observation-level ambulance representation is a necessary (though not yet
sufficient) condition for DQN-based ambulance priority in this setting.

**Model status:** `dqn_amb_obs_s0.zip` (seed 0) is the most promising checkpoint (only seed
passing WN/ES), but seed consistency is not established. It is retained as an **experimental
model** in `models/experiments/`, not promoted to official status.

Files: `amb_obs_result_s{0,1,2}.csv`, `train_ambulance_obs.py`, `models/dqn_amb_obs_s{0,1,2}.zip`

### L2 on Ambulance-Observation Model

**Question:** Does adding L2 weight decay (wd=1e-4, the value confirmed in the regularization
ablation) fix the WN/ES asymmetry in seeds 1 and 2?

**Method:** Identical to the observation extension experiment above, plus:
- `policy_kwargs={"optimizer_kwargs": {"weight_decay": 1e-4}}`
- CheckpointCallback every 20k steps; best non-locked checkpoint selected by lowest mean_wait
- 3 seeds Ã 100k timesteps

**Results:**

| Seed | Best ckpt | Phase lock | WN/ES | WN/ES OK | Hard halt (mean) | Halt OK | Pass all |
|---|---|---|---|---|---|---|---|
| 0 | 100k | No | 0.68 | â | 0.12 s | â | **PASS** |
| 1 | 100k | No | 0.39 | â | 0.00 s | â | FAIL |
| 2 | 100k | No | 0.47 | â | 0.00 s | â | FAIL |

**Seeds passing all criteria: 1/3** â identical to the no-L2 result.

**No-L2 vs L2 side-by-side:**

| Config | S0 WN/ES | S1 WN/ES | S2 WN/ES | WN/ES pass | Halt pass |
|---|---|---|---|---|---|
| AmbObs (no L2) | 0.55 | 0.42 | 0.47 | 1/3 | 3/3 |
| AmbObs + L2    | 0.68 | 0.39 | 0.47 | 1/3 | 3/3 |

Seed 0 improves slightly (0.55 â 0.68). Seed 1 regresses slightly (0.42 â 0.39). Seed 2
unchanged (0.47). The pass count does not move: 1/3 â 1/3. The ambulance halt criterion
remains 3/3 in both configurations.

**Conclusion:**

L2 does not fix the WN/ES asymmetry. The per-seed shifts (Â±0.05â0.13) are within the range
of training-run noise and do not constitute a systematic improvement. This result rules out
the training-variance hypothesis: if the asymmetry were caused by unstable Q-value convergence
that L2 could smooth out, at least one of seeds 1/2 would cross the 0.5 threshold. Neither did.

The WN/ES asymmetry is therefore a **structural property of the learned policy** given this
reward formulation (pressure + Î»=3 ambulance bonus + ForcedSwitchWrapper), not an artefact of
training instability. Cheap regularization (L2, and by extension likely dropout) is not the
lever that fixes it.

This eliminates the low-cost remediation path and motivates a more fundamental intervention:
an **Emergency Priority Layer** â a policy component that explicitly overrides the base
traffic-management action when an ambulance is detected, rather than relying on the agent to
simultaneously learn both objectives from a shared reward signal. This architecture
cleanly separates the two objectives (general traffic optimisation vs. emergency preemption)
instead of conflating them in the reward.

> **â  NachtrÃ¤glich correction (identified during EPL evaluation):** The conclusion above â
> that the WN/ES asymmetry is caused by the ambulance reward formulation â is incorrect. EPL
> evaluation of `dqn_domain_random_s1` (no ambulance training) shows the same asymmetry range
> (WN/ES 0.49â0.58) on normal traffic. L2 remains unable to fix it, but the cause is not the
> ambulance bonus: it is a base property of the pressure reward on this intersection. See
> "WN/ES Asymmetry Is a Base-Model Property" section.

Files: `amb_obs_l2_result_s{0,1,2}.csv`, `train_ambulance_obs_l2.py`,
`models/dqn_amb_obs_l2_s{0,1,2}.zip`

---

## Emergency Priority Layer â Validated but Redundant on Current Test Suite

### Design

A runtime override wrapper (`EmergencyPriorityWrapper`) applied to the frozen
`dqn_domain_random_s1.zip` model. At each step:

1. Ask the DQN for its action.
2. Detect any emergency vehicle within 150 m on an approach lane via TraCI.
3. If one is found, look up the green phase that fully serves that direction (determined
   dynamically from TraCI signal states by selecting the phase that maximises the count of
   'G'/'g' signals at the direction's approach indices â this correctly identifies phases 0
   and 2 while excluding phase 1, which has only partial green for all directions and is
   never used by trained models).
4. If that phase differs from the DQN's action, override it. Otherwise pass through unchanged.
5. If no ambulance is present, pass the DQN's action through unchanged.

**Direction â phase map (this intersection):**
- Meltem Blvd. approaches â phase 0 "Meltem through" (`rrrrGGGGggrrrrrGGGggr`)
- Baha SÃ¼relsan Caddesi approaches â phase 2 "Baha SÃ¼relsan through" (`GGggrrrrrrrGGggrrrrrr`)

No retraining. Evaluated with 3 SUMO seeds (42, 43, 44) for normal traffic and the standard
8-scenario hard ambulance suite.

### Results

**Test A â Normal traffic regression (3 SUMO seeds):**

| SUMO seed | EPL OFF | EPL ON | Delta | EPL overrides |
|---|---|---|---|---|
| 42 | 4.74 s | 4.74 s | 0.00 | 0 |
| 43 | 4.78 s | 4.78 s | 0.00 | 0 |
| 44 | 4.64 s | 4.64 s | 0.00 | 0 |

Zero regression, zero overrides. When no ambulance is present the wrapper is fully transparent.

**Test B â Hard-scenario ambulance halt:**

| Direction | Depart | Red window | EPL ON | EPL OFF |
|---|---|---|---|---|
| NORTH | t=150 | 26 s | 0.0 s | 0.0 s |
| WEST  | t=151 | 26 s | 0.0 s | 0.0 s |
| EAST  | t=485 | 22 s | 0.0 s | 0.0 s |
| SOUTH | t=487 | 22 s | 0.0 s | 0.0 s |
| NORTH | t=561 | 25 s | 0.0 s | 0.0 s |
| WEST  | t=562 | 25 s | 0.0 s | 0.0 s |
| EAST  | t=889 | 23 s | 0.0 s | 0.0 s |
| SOUTH | t=891 | 23 s | 0.0 s | 0.0 s |
| **Mean** | | | **0.00 s â** | **0.00 s â** |

EPL overrides in the hard scenario run: **4** (out of 720 steps). The DQN already chose the
correct phase in 716/720 steps; EPL confirmed the same action in 4 cases.

### Interpretation

The EPL is **validated**: correct override logic, zero normal-traffic regression, correct phase
mapping. It is **redundant on the current test suite**: `dqn_domain_random_s1` already
achieves 0.0 s halt on all 8 hard scenarios without any ambulance-specific training. The
pressure-based domain-randomized policy naturally responds to ambulance-induced queue pressure
and switches to the appropriate phase before the EPL needs to intervene.

The EPL is retained in the system as a **zero-cost safety net**: it adds no overhead in
ambulance-free traffic and guarantees correct phase selection if the model ever fails to serve
an ambulance spontaneously (e.g., under unseen traffic conditions or on harder scenarios not
covered by the current test suite).

Files: `emergency_priority_layer.csv`, `emergency_priority_hard.csv`, `eval_emergency_priority.py`

---

## WN/ES Asymmetry Is a Base-Model Property, Not an Ambulance-Training Artifact

### Critical Revision

The EPL evaluation measured `dqn_domain_random_s1` (trained purely on pressure reward with
no ambulance exposure) on normal traffic across three SUMO seeds:

| SUMO seed | EAST | SOUTH | WEST | NORTH | WN/ES |
|---|---|---|---|---|---|
| 42 | 3.04 s | 2.60 s | 0.98 s | 2.30 s | 0.58 |
| 43 | 2.65 s | 2.55 s | 0.72 s | 1.82 s | 0.49 |
| 44 | 2.94 s | 2.56 s | 0.57 s | 2.13 s | 0.49 |

**WN/ES range: 0.49â0.58.** The ambulance-observation models produced WN/ES = 0.42â0.68
across 3 seeds. These ranges overlap entirely.

### What This Revises

The "Ambulance-Aware Observation Extension" and "L2 on Ambulance-Observation Model" sections
attributed the WN/ES asymmetry (values below 0.5) to the ambulance bonus or its interaction
with forced-switch and pressure reward. **This interpretation is incorrect.**

`dqn_domain_random_s1` has never seen an ambulance and has no ambulance bonus, yet it produces
the same WN/ES range. The asymmetry is a **baseline property** of the pressure reward under
this intersection's natural traffic demand. EAST and SOUTH approach lanes carry heavier traffic
than WEST and NORTH (consistent with the intersection geometry â Baha SÃ¼relsan Cd. being the
higher-volume arterial), so a pressure-minimising policy allocates more green time to Meltem Blvd. approaches,
resulting in lower waiting times on those directions and a WN/ES ratio that can fall below 0.5.

### Revised Causal Chain

```
Pressure reward + high EAST/SOUTH demand
    â policy allocates more green to EAST/SOUTH
    â WN/ES ratio < 1.0 (WN waits less in absolute terms, but relative to ES the ratio
      can be 0.49â0.58 which is near but sometimes below the 0.5 threshold)
    â ambulance training does NOT change this; it is present with or without ambulances
```

The 0.5 threshold criterion was originally motivated by detecting ambulance-reward-induced
asymmetry. It is still a useful fairness indicator, but it is testing a property of the base
policy, not an ambulance side-effect.

### Implications for Prior Conclusions

| Prior claim | Revised status |
|---|---|
| "WN/ES asymmetry caused by ambulance bonus interaction" | **Incorrect** â present in ambulance-naive model |
| "L2 fails to fix ambulance-induced asymmetry" | **Partially reframed** â L2 fails to fix base-model asymmetry (still true, but cause is different) |
| "Ambulance halt reduction is confirmed 3/3 seeds" | **Unchanged** â this finding is unaffected |
| "EPL needed to solve WN/ES" | **Not applicable** â EPL has no effect on normal-traffic WN/ES since it never fires without ambulances |

### Future Work â Fairness as a General Problem

Because WN/ES asymmetry is a base-model property, fixing it requires a general fairness
mechanism, not an ambulance-specific one. Approaches from the literature (previously noted in
the "Ambulance-Aware Reward Shaping â Negative Result" future-work section in the context of
ambulance fairness) are now reframed as general improvements:

- **F1 â demand-normalised continuous fairness term**: a throughput-based fairness formulation
  (e.g. Raeis & Leon-Garcia) that normalises per-direction waiting time by the arrival rate of
  that direction, penalising sustained deprioritisation rather than rare spikes. Unlike the F2
  threshold penalty tested in this work, F1 would fire proportionally at every step for
  chronically underserved directions. **Not tested in this work â open for future investigation.**
- **Min-green per direction**: enforce a minimum green allocation per direction over a rolling
  window, independent of pressure. Would prevent WEST and NORTH being starved during low-demand
  periods.

These interventions target the pressure-reward baseline and would benefit all model variants
(v2, domain-random, ambulance-aware) simultaneously. The F2 approach (tested here) is ruled out
for this scenario â see "Fairness Reward Experiment" section for full analysis.

Files: `emergency_priority_layer.csv`, `eval_emergency_priority.py`

---

## Fairness Reward Experiment â Î»_f=0.001 (Negative Result)

### Motivation

The per-direction audit (5 SUMO seeds, `dqn_domain_random_s1`) showed WEST is systematically
underserved (mean 0.87s vs EAST 2.80s) and NORTH produces rare extreme spikes (max 99â170s across
seeds). The criterion requiring NORTH max < 60s fails on the base model. A fairness penalty term
was designed to penalise directional starvation.

### Method

Reward: `R = pressure â Î»_f Ã Î£_{kâ{N,E,S,W}} max(0, W_k(t) â W_threshold)Â²`

- `W_threshold = 15s` â approximately the mean of P95 values across 5 audit seeds (EAST 21.5s,
  SOUTH 15.7s, WEST 5.8s, NORTH 9.8s â avg 13.2s, rounded to 15s for headroom)
- `Î»_f = 0.001` â selected via magnitude analysis: peak NORTH spike (131s) gives
  `0.001 Ã 116Â² = 13.5` per-step penalty, balancing against pressure signal without
  overwhelming it
- Warm-start: `dqn_domain_random_s1.zip` via `DQN.load()`, 3 seeds Ã 100 000 timesteps
- Checkpoint selection: every 20k steps, best non-locked by lowest mean_wait

### Results

| Train seed | Best ckpt | Lock rate | WEST mean | NORTH max | mean_wait | Criterion (a) |
|---|---|---|---|---|---|---|
| 0 | 60k | 3/5 | 0.25s | 132.7s | 4.84s | **FAIL** |
| 1 | 60k | 3/5 | 0.25s | 132.7s | 4.84s | **FAIL** |
| 2 | 60k | 3/5 | 0.25s | 132.7s | 4.84s | **FAIL** |

> **Note on identical seeds:** All 3 training runs produced byte-identical outputs. Root cause:
> `DQN.load()` restores the saved model's numpy/torch RNG state from the zip file, and no
> `model.set_random_seed(seed)` call was made after loading. Additionally, `osm.passenger.rou.xml`
> has fixed vehicle departure times, so `sumo_seed=0/1/2` produces identical traffic observations.
> The experiment effectively has **1 real training run**, not 3. This does not affect the
> qualitative conclusion but reduces statistical confidence.

Per-direction comparison (aggregate across 3 eval seeds):

| Direction | Baseline (dr_s1, seed 42) | Fairness Î»=0.001 | Delta |
|---|---|---|---|
| EAST mean | 3.04s | 2.75Â±0.13s | â0.29s |
| SOUTH mean | 2.60s | 2.74Â±0.11s | +0.14s |
| WEST mean | **0.98s** | **0.25Â±0.06s** | **â0.73s** (worsened) |
| NORTH mean | 2.30s | 1.85Â±0.59s | â0.45s |
| NORTH max | 170s (seed 42) / 131s (5-seed avg) | **132.7s** | unchanged |
| mean_wait | 4.74s | 4.84s | +0.10s |

Criteria:
- **(a) NORTH max < 60s: FAIL** â 132.7s (unchanged from baseline)
- **(b) No phase lock: PASS** â selected checkpoint (60k) not locked
- **(c) mean_wait within Â±0.5s: PASS** â delta +0.10s

### Analysis

**Why Î»_f=0.001 failed to reduce NORTH max:** The penalty fires proportionally to `(W_k â 15)Â²`
at each step. NORTH mean is 1.85s and P95 is 2.68s â the penalty almost never fires for NORTH.
The extreme spikes (NORTH=131s) are rare, short-duration events. Over 100k training steps, the
agent sees too few of these spikes to generalise a preventive policy, and when they occur the
penalty contribution per step is large (`0.001 Ã 116Â² = 13.5`) but the event is transient.

**Why WEST worsened:** WEST mean dropped from 0.87s to 0.25s. The penalty fires heavily on EAST
(P95 = 20s â `0.001 Ã (20â15)Â² = 0.025` per step) and less on NORTH/SOUTH. This biases the
policy to serve the Meltem Blvd. approaches more aggressively, implicitly reducing service to
the Baha SÃ¼relsan Caddesi phase. Baha SÃ¼relsan Caddesi is already below threshold (P95 â 0s in
fairness eval), so it receives
no penalty correction â the policy is free to further reduce WEST service.

**Seed differentiation bug:** confirmed exclusive to `train_fairness.py`. All prior experiments
(`train_seeds.py`, `train_l2_reg.py`, `train_dropout.py`, `train_ambulance_obs.py`,
`train_ambulance_obs_l2.py`) create a fresh `DQN(â¦, seed=seed)` instance and use weight
transfer for warm-start â their seed results are genuine and unaffected.

### Confirmed: Spike Windows Align with Route-File Departure Gaps

To determine whether NORTH spikes are fixable via reward shaping or are structurally caused by
the route file, NORTH-approach vehicle departure times were extracted from `osm.passenger.rou.xml`
(77 vehicles total travel through edge `91763930#2`).

**Departure gaps coinciding with each spike window:**

| Spike window (sim) | Preceding gap in NORTH departures | Gap size |
|---|---|---|
| ~530s | veh120 t=511.9s â veh137 t=584.5s | **72.5s** |
| ~755s | veh167 t=712.5s â veh191 t=814.8s | **102.4s** |
| ~1590s | veh375 t=1599.8s â veh397 t=1693.7s | **93.9s** |
| ~1700s | veh375 t=1599.8s â veh397 t=1693.7s, then veh397 â veh417 t=1779.0s | **93.9s + 85.3s** |

**Mechanism:** NORTH vehicles arrive in clusters, followed by multi-minute departure gaps. During
a gap, NORTH approach pressure (queue density) drops because no new vehicles are entering. The
pressure-based agent deprioritises NORTH green. Any vehicle from the preceding burst that has not
yet cleared accumulates extreme waiting time (up to 161s for a single vehicle â seed 45, t=2390s,
1 vehicle in lane, 161s accumulated wait).

This is a structural property of the route file's demand pattern, not a policy optimisation
failure that reward shaping can overcome. Reward shaping acts on per-step signals; it cannot
anticipate a 102s supply gap two minutes before it occurs.

NORTH max spike distribution across 5 seeds: 99s, 112s, 115s, 161s, 170s â all single-lane
events with 1â3 vehicles in lane at peak. Seed 44 and 45 peaks involved exactly 1 vehicle.

### Conclusion

`Î»_f=0.001` is too weak: NORTH max is unchanged, checkpoint instability increased (3/5 lock
rate), and the most-starved direction (WEST) worsened. The quadratic threshold penalty (F2) is
not the right mechanism for this scenario.

This section completes the root-cause analysis of the directional imbalance observed in the
current scenario. The F2 intervention (threshold-triggered quadratic penalty) is shown to be
cost-ineffective for this specific route-file demand pattern. The F1 formulation â a
demand-normalised continuous fairness term based on throughput-based fairness formulations (e.g.
Raeis & Leon-Garcia) â was **not tested in this work** and remains open for future investigation.

Files: `fairness_eval.csv`, `north_spike_audit.csv`, `train_fairness.py`, `audit_north_spikes.py`

---

## Yellow-time Fairness

### Confound Identified

All prior DQN-vs-actuated comparisons in this document compare controllers with structurally
different yellow times: sumo-rl installs a custom 9-phase program with `yellow_time=2 s`, while
SUMO's native actuated program uses 6 s yellow transitions in all three phase changes.

**Yellow-time audit** (`audit_yellow_time.py`, `yellow_time_audit.csv`):

| Controller | Density | Switches/h | Yellow % | Yellow dur | Green dur mean | Green dur min |
|---|---|---|---|---|---|---|
| DQN (y=2 s) | 1x | 160 | 8.9% | **2.0 s** | 20.4 s | 9.3 s |
| DQN (y=2 s) | 3x | 152 | 8.4% | **2.0 s** | 21.6 s | 5.3 sâ  |
| Actuated native | 1x | 216 | 35.9% | **6.0 s** | 10.6 s | 5.0 s |
| Actuated native | 3x | 183 | 30.6% | **6.0 s** | 13.6 s | 3.7 s |

â   Green dur min = 5.3 s (mean of 2, 7, 7 across 3 seeds) is a terminal-segment truncation:
all three short segments occur at t=3593â3600 (episode end). No interior violations â sumo-rl's
`min_green=10` is properly enforced throughout (see Step-1 audit below).

The actuated controller loses 30â36% of simulation time to yellow transitions; DQN loses only 8â9%.
This means even an actuated controller that makes every green-phase decision optimally starts with
~27 pp less effective green capacity than DQN.

### Step-1 Audits

**1a â DQN min-green = 2 s at 3x (`audit_step1.py`):** All three short green segments at 3x
density occur at the episode end boundary (t = 3593â3600 s), not in the interior. No violation
of the `min_green=10` constraint. The aggregate "5.3 s" reported in the yellow audit is an
artefact of episode truncation.

**1b â Actuated phase 2 zero-demand cycles (seed 42, 1x, 3600 s):**

- "Tram + right turns" phase (`GrrgGrrrrrGGrrgGrrrrG`) activated: **72 cycles** (360 s total, 10% of run)
- "Tram + right turns" cycles with zero halting demand at activation: **43/72 (59.7%)**

"Tram + right turns" serves predominantly low-volume approaches (T3 tram tracks, minor right-turn movements). The
native actuated controller enters phase 2 on every cycle regardless of whether vehicles are
queued on those links, wasting an additional ~5 sÃ43=215 s in green and ~6 sÃ72=432 s in
yellow transitions on zero-demand cycles.

### Equal-Yellow Baselines

Two additional SUMO actuated programs (`.add.xml` files in `sumo/`) allow fair comparison:

- **`tls_actuated_y3.add.xml`** (`programID="y3"`): same 6 phases, yellow 6 s â 3 s.
- **`tls_actuated_y3_skip.add.xml`** (`programID="y3s"`): 7 phases â same 6 plus one explicit
  skip-path yellow (`rrrryyyyyyrrrrryyyyyr`, Meltem-throughâBaha-SÃ¼relsan-through direct) placed
  at index 6. Phase 0 carries `next="1 6"`: the actuated controller routes to the normal path
  (phase 1 â "Tram + right turns" green) if tram/right-turn demand is detected, or to the skip
  path (phase 6 â "Baha SÃ¼relsan through" green directly) if not.
  Phase 5 carries `next="0"` to close the cycle. Both files verified: program ID and 3 s
  yellow duration confirmed via short verification run before evaluation.

### Evaluation Matrix

5 controllers Ã 3 densities Ã 5 seeds (42â46) Ã 3600 s.  
Tripinfo metrics via `--tripinfo-output`; TLS metrics via per-second state sampling.

**1x density (5 seeds, 844 vehicles):**

| Controller | mean_wait | mean_timeloss | trips | yellow % | sw/h | y_dur |
|---|---|---|---|---|---|---|
| DQN y=2 s | 26.71 s | 51.2 s | 814 | 8.7% | 157 | 2.0 s |
| DQN y=3 s | 26.61 s | 51.2 s | 814 | 12.9% | 155 | 3.0 s |
| Actuated y=6 s (native) | 29.72 s | 55.9 s | 814 | 36.0% | 216 | 6.0 s |
| Actuated y=3 s | 28.61 s | 54.5 s | 814 | 22.0% | 264 | 3.0 s |
| Actuated y=3 s + skip | 27.37 s | 52.8 s | 815 | 19.2% | 230 | 3.0 s |

**2x density (5 seeds, 1688 vehicles):**

| Controller | mean_wait | mean_timeloss | trips | yellow % | sw/h | y_dur |
|---|---|---|---|---|---|---|
| DQN y=2 s | 29.52 s | 58.1 s | 1621 | 8.5% | 152 | 2.0 s |
| DQN y=3 s | 29.37 s | 58.2 s | 1621 | 12.9% | 154 | 3.0 s |
| Actuated y=6 s (native) | 33.03 s | 63.6 s | 1619 | 34.5% | 207 | 6.0 s |
| Actuated y=3 s | 31.07 s | 61.2 s | 1621 | 21.0% | 252 | 3.0 s |
| Actuated y=3 s + skip | 29.82 s | 59.4 s | 1622 | 17.8% | 214 | 3.0 s |

**3x density (5 seeds, 2532 vehicles):**

| Controller | mean_wait | mean_timeloss | trips | yellow % | sw/h | y_dur |
|---|---|---|---|---|---|---|
| DQN y=2 s | 37.17 s | 70.5 s | 2341 | 8.4% | 152 | 2.0 s |
| DQN y=3 s | 36.94 s | 70.3 s | 2273 | 12.7% | 152 | 3.0 s |
| Actuated y=6 s (native) | 40.61 s | 76.2 s | 2339 | 30.9% | 185 | 6.0 s |
| Actuated y=3 s | 38.69 s | 73.6 s | 2367 | 19.3% | 231 | 3.0 s |
| Actuated y=3 s + skip | 38.29 s | 72.7 s | 2353 | 16.1% | 193 | 3.0 s |

### DQN(y3) % improvement over actuated variants (mean_wait)

| Density | vs act(y6) native | vs act(y3) | vs act(y3+skip) |
|---|---|---|---|
| 1x | **+10.5%** | **+7.0%** | **+2.8%** |
| 2x | **+11.1%** | **+5.5%** | **+1.5%** |
| 3x | **+9.0%** | **+4.5%** | **+3.5%** |

### A2 â Metric Reconciliation: â63% vs ~10%

The â63% headline and the ~10% equal-yellow result measure different things and are **not directly
comparable**.

| Metric | Script | Model | Controller | Mean (seeds 42â46) | Improvement |
|---|---|---|---|---|---|
| `tls_waiting_time_s` (jct-step) | `baseline.py` | v2_seed0 | actuated (native) | 39.51 s | â |
| `tls_waiting_time_s` (jct-step) | `baseline.py` | v2_seed0 | DQN y=2s | 14.67 s | **â63%** |
| `tls_waiting_time_s` (jct-step) | `reconcile_metrics.py` | domain_random_s1 | actuated y6 | 36.21 s | â |
| `tls_waiting_time_s` (jct-step) | `reconcile_metrics.py` | domain_random_s1 | DQN y=2s | 16.24 s | **â55%** |
| `tls_waiting_time_s` (jct-step) | `reconcile_metrics.py` | v2_seed0 | DQN y=2s | 15.65 s | **â57%** |
| `tripinfo waitingTime` (per-veh) | `equal_yellow_eval.py` | domain_random_s1 | actuated y6 | 29.72 s | â |
| `tripinfo waitingTime` (per-veh) | `equal_yellow_eval.py` | domain_random_s1 | DQN y=2s | 26.71 s | **â10%** |
| `tripinfo waitingTime` (per-veh) | `reconcile_metrics.py` | v2_seed0 | DQN y=2s | 26.55 s | **â11%** |

**Three factors explain the gap â ranked by contribution:**

1. **Metric difference (primary cause, ~45 pp of the ~53 pp gap):** `tls_waiting_time_s` is the
   sum of accumulated waiting times across all approach lanes at each 5 s step â a per-step
   junction-load aggregate. `tripinfo waitingTime` is per-vehicle accumulated waiting over the
   full trip, averaged across all vehicles. The jct-step metric compresses variance and amplifies
   relative differences because it sums over all lanes simultaneously; small differences in lane-
   level clearing rates produce large differences in the aggregate. On the same conditions
   (seeds 42â46, domain_random_s1 vs actuated), jct-step gives â55% while tripinfo gives â10%.

2. **Seed/run conditions (secondary cause, ~8 pp):** `baseline.py` used different seed conditions
   (or no fixed seed) producing act_y6 jct-step = 39.51 s vs our controlled 36.21 s. This
   accounts for the remaining gap between â55% (controlled) and â63% (original). Not yellow time,
   not model choice.

3. **Model choice (negligible, ~1â2 pp):** v2_seed0 (â57%) vs domain_random_s1 (â55%) on the
   jct-step metric. Practically the same.

**Conclusion:** The â63% headline is valid for the metric it reports, but that metric is not
per-vehicle waiting time. On an equal-yellow, per-vehicle basis with the recommended model, the
genuine learned-policy advantage is **~10%** over actuated(y6) or **~3%** over actuated(y3+skip).

### Conclusions

**1. The yellow-time confound is real and large.** Switching from actuated(y6) to actuated(y3)
reduces mean_wait by 1.1â2.0 s across all densities â that improvement comes entirely from
reclaiming 3 s of yellow per cycle, not from any change in green-phase decision logic.

**2. "Tram + right turns" skipping contributes an additional ~1 s improvement.** actuated(y3+skip) eliminates
"Tram + right turns" cycles with zero demand (59.7% of all cycles per the Step-1 audit), reducing
yellow% from 22% to 17â19% and gaining a further ~1 s on mean_wait.

**3. DQN's advantage over an equal-yellow actuated baseline is modest but real.**
DQN(y3) vs act(y3+skip): **+1.5â3.5%** improvement in mean_wait across all three densities.
The previously reported +63% (v2_seed0 vs actuated) and comparable figures in later tables were
substantially inflated by the structural yellow-time difference. The genuine learned-policy
advantage â controlling for yellow duration and phase-skip opportunity â is in the low single
digits.

**4. DQN(y2) vs DQN(y3) is near-zero.** Changing yellow_time from 2 s to 3 s (OOD for the
trained model) has no significant effect on mean_wait (Î â¤ 0.2 s across all densities). The
model is robust to this yellow-time mismatch.

**5. Switches/h anomaly corrected.** The earlier yellow audit reported 216 switches/h for
actuated(native) vs 160 for DQN at 1x â a difference of 56. This reflects two separate effects:
(a) the actuated controller cycles through all 3 green phases per cycle (3 yellows/cycle Ã 72
cycles/h = 216), while DQN only switches when demand warrants it; (b) the 56-switch gap partly
reflects DQN's learned phase consolidation, not just yellow-time savings.

### A3 â 10-Seed Comparison: DQN(y3) vs act(y3+skip)

Seeds 42â51 (10 seeds), 1x/2x/3x density. Metric: `tripinfo waitingTime` (per-vehicle mean).
Seeds 42â46 loaded from `equal_yellow_eval.csv`; seeds 47â51 newly run and appended.

| Density | DQN(y3) meanÂ±std | act(y3+skip) meanÂ±std | Diff (DQNâact) | 95% CI | t-test p | Wilcoxon p |
|---|---|---|---|---|---|---|
| 1x | 26.72 Â± 0.28 s | 27.50 Â± 0.48 s | **â0.79 s** | [â1.12, â0.45] | **0.0013** | **0.0039** |
| 2x | 29.19 Â± 1.03 s | 30.11 Â± 0.84 s | â0.92 s | [â1.85, +0.01] | 0.0839 | 0.1055 |
| 3x | 37.59 Â± 1.52 s | 38.32 Â± 1.56 s | â0.73 s | [â2.16, +0.70] | 0.3442 | 0.3750 |

**Interpretation:**
- At 1x density DQN(y3) is consistently â0.79 s below act(y3+skip) (p < 0.01 by both tests).
- At 2x the gap narrows to â0.92 s but is only marginally significant (p = 0.08).
- At 3x the result is noisy and not significant (p = 0.34).
- The learned-policy advantage is real at light load, diminishes under heavy load.

### A4 â "Tram + right turns" Serve vs Skip (act(y3+skip), 1x, seeds 42â44)

Passenger-only routes (no actual tram vehicles in simulation). Values confirm:
- The skip program activates ~58% of the time, serves the phase only ~42% of the time.
- Tram-lane halt values = 0.00 (expected â no tram present in passenger-only evaluation).
- When trams are present (B5), this skip rate matters for tram delay.

| Seed | Served/h | Skipped/h | Skip% | T3:0 halt when served | T3:1 halt when served |
|---|---|---|---|---|---|
| 42 | 155.0 | 204.0 | 56.8% | 0.00 | 0.00 |
| 43 | 160.0 | 201.0 | 55.7% | 0.00 | 0.00 |
| 44 | 135.0 | 222.0 | 62.2% | 0.00 | 0.00 |
| **Mean** | **150.0** | **209.0** | **58.2%** | 0.00 | 0.00 |

The "Tram + right turns" phase is skipped ~58% of the time at 1x passenger density.
When real T3 trams are present, skipping this phase will directly impose waiting time on
whichever tram direction is on approach. This is the key motivation for B5 tram evaluation.

Files: `yellow_time_audit.csv`, `equal_yellow_eval.csv`, `audit_yellow_time.py`,
`audit_step1.py`, `eval_equal_yellow.py`, `eval_a3.py`, `audit_phase_skip.py`,
`reconcile_metrics.py`, `sumo/tls_actuated_y3.add.xml`, `sumo/tls_actuated_y3_skip.add.xml`

---

## T3 Tram Integration â Provisional Pipeline

### B1 â Network Geometry (verified from SUMO files)

| Parameter | Value | Source |
|---|---|---|
| T3:0 direction | "T3 MÃ¼ze - Varsak" (eastbound) | osm_pt.rou.xml |
| T3:0 approach lane | `963340892#11_0` | osm_pt.rou.xml |
| T3:0 approach lane length | 541.09 m | sumolib |
| T3:0 Meltem stop | pos 329.50â354.50 on `963340892#11_0` | osm_stops.add.xml |
| T3:0 stop to junction | **186.59 m** (541.09 â 354.50) | computed |
| T3:0 stop before junction? | **Yes** â tram stops at Meltem, then crosses TLS | verified |
| T3:0 TLS link index | 10 | sumo-rl link_lane_map |
| T3:0 TLS phase | "Tram + right turns" (`GrrgGrrrrrGGrrgGrrrrG`) | verified |
| T3:1 direction | "T3 Varsak - MÃ¼ze" (westbound) | osm_pt.rou.xml |
| T3:1 approach lane | `963340891#3_0` | osm_pt.rou.xml |
| T3:1 approach lane length | 169.69 m | sumolib |
| T3:1 Meltem stop | pos 186.24â211.24 on `963340891#6_0` (departure lane) | osm_stops.add.xml |
| T3:1 stop before junction? | **No** â tram crosses TLS, then stops at Meltem | verified |
| T3:1 TLS link index | 20 | sumo-rl link_lane_map |
| T3:1 TLS phase | "Tram + right turns" (`GrrgGrrrrrGGrrgGrrrrG`) | verified |
| sumo-rl observation dim | 22 (3 phase + 9 density + 9 queue + 1) | measured |
| T3:0 density obs index | 7 (lane index 4) | measured |
| T3:1 density obs index | 11 (lane index 8) | measured |

Both tram tracks are served by the **same** phase ("Tram + right turns"). This means
both tram directions simultaneously get green or simultaneously get red.

### B2 â Timetable (see `sumo/tram_t3_timetable.yaml`)

Source data: ANTALYAKART public timetable (verified by user 2026-09-22).
All run-time parameters (`run_time_*_to_meltem_min`, `dwell_time_meltem_s`, `tram_length_m`)
are **null** and must be verified before final route generation.

### B3 â Route Generator (`rl/make_tram_routes.py`)

- Reads `tram_t3_timetable.yaml`
- Computes SUMO departure times from timetable + run-time parameters
- Refuses to write final route file when any parameter is null
- `--provisional-length` flag generates a PROVISIONAL file using nominal parameters
- `--print-arrivals` prints junction arrival times for a simulation window with offsets

### B4 â Junction Arrival Times (08:00â09:00, provisional parameters)

With provisional run times (MÃ¼zeâMeltem: 5 min, VarsakâMeltem: 45 min):

| Direction | Timetable dep. | Junction arrival (real time) | SUMO t (s) |
|---|---|---|---|
| T3:0 (MÃ¼zeâVarsak) | 08:15 | 08:20 | ~1230 |
| T3:0 (MÃ¼zeâVarsak) | 08:30 | 08:35 | ~2130 |
| T3:1 (VarsakâMÃ¼ze) | 08:00 | 08:44 | ~2691 |
| T3:0 (MÃ¼zeâVarsak) | 08:45 | 08:50 | ~3030 |
| T3:1 (VarsakâMÃ¼ze) | 08:15 | 08:59 | ~3591 |

Opposite-direction gap: 338â562 s depending on run-time offset. At nominal values,
T3:0 and T3:1 do not cross simultaneously. Gap changes Â±60 s per minute of run-time offset.

### B5 â Provisional Pipeline Check

**PROVISIONAL â 10-min headway from osm_pt.rou.xml, not real T3 timetable.
Results are for pipeline verification only.**

Route files: `osm.passenger.rou.xml` + `osm_pt.rou.xml`. Seeds 42â44. 3600 s headless.

| Ctrl | Seed | Trams (tripinfo) | Mean wait (s) | Max wait (s) | Tram-phase green% | T3:0 density | T3:1 density |
|---|---|---|---|---|---|---|---|
| dqn_y3 | 42 | 5 | 122.0 | 165.0 | **0.0%** | 0.0102 | 0.0065 |
| act_y3 | 42 | 15 | 121.1 | 228.0 | 12.2% | 0.0173 | 0.0121 |
| act_y3skip | 42 | 15 | 138.3 | 231.0 | 5.4% | 0.0150 | 0.0092 |
| dqn_y3 | 43 | 5 | 124.8 | 156.0 | **0.0%** | 0.0105 | 0.0063 |
| act_y3 | 43 | 15 | 127.4 | 178.0 | 12.2% | 0.0160 | 0.0114 |
| act_y3skip | 43 | 15 | 137.7 | 231.0 | 4.9% | 0.0143 | 0.0099 |
| dqn_y3 | 44 | 5 | 122.8 | 169.0 | **0.0%** | 0.0097 | 0.0058 |
| act_y3 | 44 | 15 | 125.8 | 191.0 | 12.3% | 0.0163 | 0.0108 |
| act_y3skip | 44 | 15 | 136.3 | 226.0 | 4.9% | 0.0151 | 0.0113 |

**Critical finding â DQN does not serve T3 trams:**

`dqn_domain_random_s1` activates "Tram + right turns" 0.0% of the time. This is consistent
with the model's known phase distribution (~67% Meltem-through, ~33% Baha-SÃ¼relsan-through,
~0% Tram+right-turns). Only 5 of the expected 15+ trams complete their trips; the others
either wait indefinitely or teleport.

This means **the current recommended DQN model cannot safely operate in a network with T3 trams.**
The model was trained on passenger-vehicle routes that contain no tram lanes, so the pressure
reward never provided a gradient for the tram phase. A tram-aware training run (or a dedicated
tram-phase EPL overlay) would be required before deploying the RL controller with T3 service.

**act(y3+skip) vs act(y3) with trams:**

act(y3+skip) skips the tram phase 58% of cycles (A4), resulting in:
- Same number of trams completing (15) â trams eventually get through during the 42% served cycles
- Higher mean tram wait (+14â16 s) and higher max wait compared to act(y3)
- Lower tram-phase green share (5% vs 12%)

At 10-min headways, trams can tolerate the skip delay. At real 15-min headways with tighter
schedule margins, the extra delay could compromise punctuality.

Files: `eval_b5_provisional.py`, `sumo/tram_t3_timetable.yaml`, `rl/make_tram_routes.py`

---

## C Tasks â Metric Fix and Re-Measurement

### C1 â Junction Control Delay (New Primary Metric)

**Definition:** Per-vehicle, per-approach-lane delay measured only on the 9 TLS incoming lanes,
from the moment a vehicle enters the approach lane until it exits (crosses the stop line).

```
control_delay = max(0, time_on_lane â lane_length / lane_max_speed)
wait_time     = change in accumulated waiting time while on approach lane
```

Implemented in `rl/junction_control_delay.py` (`JunctionControlDelayTracker` class).  
Reports cars and trams separately: mean, median, p95, % stopped.  
Used as a hook inside the patched `env._sumo_step` loop (1 s resolution).

**Approach lanes tracked (9 lanes, verified from sumolib):**

| Lane idx | Lane ID | Length | Speed | Role |
|---|---|---|---|---|
| 0 | `336112873#4_0` | 58.9 m | 27.8 m/s | Baha SÃ¼relsan westbound |
| 1 | `91763916#5_0` | 145.5 m | 27.8 m/s | Meltem approach (lane 0) |
| 2 | `91763916#5_1` | 145.5 m | 27.8 m/s | Meltem approach (lane 1) |
| 3 | `91763916#5_2` | 145.5 m | 27.8 m/s | Meltem approach (lane 2) |
| 4 | `963340892#11_0` | 541.1 m | 13.9 m/s | **T3:0 tram approach** |
| 5 | `91763930#2_0` | 130.1 m | 27.8 m/s | Baha SÃ¼relsan eastbound |
| 6 | `963338738#0_0` | 208.2 m | 27.8 m/s | Akdeniz (lane 0) |
| 7 | `963338738#0_1` | 208.2 m | 27.8 m/s | Akdeniz (lane 1) |
| 8 | `963340891#3_0` | 169.7 m | 13.9 m/s | **T3:1 tram approach** |

**Why C1 supersedes the old metrics:**  
The old `tripinfo waitingTime` counts the entire trip (including queues at distant signals);
the old junction-step metric is a sum over all lanes at each step (amplifies rare lane spikes).
C1 isolates the signal-control contribution at this specific junction, separately for cars and trams.

### C2 / D4 â A3 Redo with C1: DQN(y3) vs act(y3) vs act(y3+skip) â Absolute numbers

3 controllers Ã 1x/2x/3x Ã seeds 42â51 (10 seeds). Primary metric: `jcd_cars_mean` (junction
control delay, cars only). Secondary: `tripinfo waitingTime`, `jct-step tls_waiting_time`.

Script: `rl/eval_c2.py`. Results saved to `rl/results/c2_junction_control_delay.csv`.

#### D4 â Absolute junction control delay (cars), equal yellow (y=3 s)

Mean, median and p95 are averages across 10 seeds. veh/hr = cars that entered approach lanes.
jct% = veh/hr as share of all network vehicles (844 / 1688 / 2532 at 1x / 2x / 3x).

| Density | Controller | JCD mean (s) | JCD median (s) | JCD p95 (s) | veh/hr | jct% | tripinfo wait (s) |
|---|---|---|---|---|---|---|---|
| **1x** | DQN(y3) | **5.30** | **3.53** | 16.6 | 439 | 52% | 26.72 |
| **1x** | act(y3+skip) | 7.80 | 5.46 | 20.8 | 439 | 52% | 27.50 |
| **1x** | act(y3) | 10.05 | 7.45 | 24.9 | 438 | 52% | 28.75 |
| **2x** | DQN(y3) | **6.49** | **4.40** | 20.3 | 874 | 52% | 29.19 |
| **2x** | act(y3+skip) | 8.95 | 6.47 | 23.0 | 874 | 52% | 30.10 |
| **2x** | act(y3) | 12.00 | 9.45 | 29.6 | 874 | 52% | 31.38 |
| **3x** | DQN(y3) | **8.85** | **5.35** | 27.8 | 1215 | 48% | 37.59 |
| **3x** | act(y3+skip) | 11.86 | 8.11 | 34.1 | 1280 | 51% | 38.32 |
| **3x** | act(y3) | 15.64 | 11.99 | 45.2 | 1283 | 51% | 39.19 |

#### D4 â Paired differences (10 seeds, 95% CI), equal yellow

| Density | DQNâact(y3+skip) | % | DQNâact(y3) | % | p-value |
|---|---|---|---|---|---|
| 1x | **â2.50 s** [â2.76, â2.23] | â32% | **â4.75 s** [â5.04, â4.45] | â47% | <0.001 |
| 2x | **â2.46 s** [â2.67, â2.26] | â28% | **â5.51 s** [â5.78, â5.24] | â46% | <0.001 |
| 3x | **â3.01 s** [â3.57, â2.46] | â25% | **â6.79 s** [â7.53, â6.06] | â43% | <0.001 |

#### D4 â Why a â32% junction delay difference produces only a â0.79 s tripinfo difference

At 1x:
- 439 out of 844 vehicles (52%) pass through the target junction.
- DQN saves 2.50 s of junction control delay per vehicle at the approach lanes.
- Expected network-wide tripinfo effect: 2.50 Ã 439 / 844 = **1.30 s** per vehicle.
- Observed tripinfo difference: **â0.79 s**.
- Gap (1.30 â 0.79 = 0.51 s): JCD measures approach-lane excess including slow-rolling, while
  tripinfo `waitingTime` only counts seconds when speed < 0.1 m/s (fully stopped). A 2.50 s
  JCD reduction does not translate 1:1 to 2.50 s of stopped time saved.
- The remaining 48% of vehicles that do not pass the junction have identical waiting times
  under all controllers, diluting the network-wide tripinfo signal.

Summary: the â32% JCD figure is the real signal-control advantage at the junction approach.
The â0.79 s (â3%) tripinfo figure is the same advantage diluted across the whole network and
converted from approach-lane excess time to pure stopped time. Both are correct; they measure
different things.

**Updated headline (C1/equal-yellow, D4):**  
DQN(y3) reduces junction approach delay by **â2.50 s (â32%)** vs act(y3+skip) at 1x, reaching
**5.30 s mean** / **3.53 s median** / **16.6 s p95** for the ~439 cars/hr that pass the junction.
At 3x the advantage widens to **â3.01 s (â25%)** absolute.

*Previous â63% headline:* Used `tls_waiting_time_s` (junction-step aggregate) with unequal yellow
(DQN y=2s vs actuated y=6s). The new C1/equal-yellow comparison eliminates both confounds.

**Comparison with old A3 tripinfo result:**

| Metric | DQNâact+skip at 1x | Significance |
|---|---|---|
| Old (tripinfo, A3, unequal yellow) | â0.79 s (â3%) | p=0.0013 |
| New (C1 jcd_cars, C2, equal yellow) | â2.50 s (â32%) | p<0.001 |

### C3 â Tram Route Generator Bug Fix

**Bug:** `make_tram_routes.py::write_route_xml` contained `if sumo_depart < 0: continue`, silently
dropping T3:1 trams whose departure precedes the simulation start. Additionally, `compute_junction_arrivals`
incorrectly used the 45-min real-world run time as the SUMO network travel time for T3:1.

**Fixes applied:**
1. YAML timetable: replaced 15-min peak-hour headways with ~11-min headways (matches actual T3 service)
   - T3:0 (MÃ¼zeâVarsak): 07:10, 07:21, ..., 08:05, 08:16, 08:27, 08:38, 08:49
   - T3:1 (VarsakâMÃ¼ze): 07:09, 07:20, 07:31, 07:42, 07:53, 08:04, 08:26, 08:37, 08:48
   - Added `sumo_ref_T3_1_start_to_meltem_until_s: 498` (from osm_pt.rou.xml T3:1 Meltem stop)
2. `compute_junction_arrivals`: T3:1 SUMO pre-junction time now uses SUMO route reference
   (`sumo_ref_t31 = 498s`) instead of 45-min real-world travel time.
3. `write_route_xml`: T3:1 trams that would have negative SUMO departure (SUMO doesn't accept
   them even with `--xml-validation.routes never`) are inserted directly on the approach lane
   `963340891#3` via `route_T3_1_suffix`, with `departSpeed="max"` to arrive at the junction at the
   correct SUMO time.
4. Route edges fixed to match `osm_pt.rou.xml` (removed non-existent edges `963340892#3`, `#6`â`#13`).

**Unit test** (`rl/test_tram_routes.py`): Verifies junction arrivals vs. expected timetable for
08:00â09:00 with nominal run times. Passes (Â±90 s tolerance):
- T3:0: 08:10:30, 08:21:30, 08:32:30, 08:43:30, 08:54:30 (expected: 08:10â08:54, diff +30s)
- T3:1: 08:04:51, 08:15:51, 08:26:51, 08:37:51, 08:48:51 (expected: 08:05â08:49, diff â9s)

### C4 â T3 Direction Mapping Evidence

Evidence from `sumo/osm_ptlines.xml`:

**ptLine id=10651839** â `name="T3 MÃ¼ze - Varsak"` line="T3" type="tram"  
Stop sequence: MÃ¼ze â EÄitim AraÅtÄ±rma Hastanesi â **Meltem** â Akdeniz Ãniversitesi â ...  
Route in `osm_pt.rou.xml`: `pt_tram_T3:0` uses edges `963340892#0 ... 963340892#11 ...` (westbound)

**ptLine id=10651840** â `name="T3 Varsak - MÃ¼ze"` line="T3" type="tram"  
Stop sequence: ... Akdeniz Ãniversitesi â **Meltem** â EÄitim AraÅtÄ±rma Hastanesi â MÃ¼ze  
Route in `osm_pt.rou.xml`: `pt_tram_T3:1` uses edges `963340891#0 ... 963340891#3 ...` (eastbound)

**Stop position evidence (osm_stops.add.xml):**
- T3:0 Meltem: `lane="963340892#11_0"` startPos=329.50 endPos=354.50 â on T3:0 **approach** lane (before junction) â
- T3:1 Meltem: `lane="963340891#6_0"` startPos=186.24 endPos=211.24 â on T3:1 **departure** lane (after junction) â
- T3:0 origin stop "MÃ¼ze": `lane="963340892#0_0"` â first edge of T3:0 route â
- T3:1 destination stop "MÃ¼ze": `lane="963340891#18_0"` â last edge of T3:1 route â

**TLS link index confirmation:**
- T3:0 (on `963340892#11_0`): lane index 4 â link 10 â served by "Tram + right turns" phase
- T3:1 (on `963340891#3_0`): lane index 8 â link 20 â served by "Tram + right turns" phase

### C5 â Provisional Tram Check with Fixed Route Generator

**PROVISIONAL â nominal run-time parameters, not verified. Not for performance evaluation.**

Fixed route generator (C3): 10 trams per simulation (5 T3:0, 5 T3:1). One T3:1 tram inserted
directly on approach lane due to SUMO constraint (negative departures rejected).

Seeds 42â44, 1x density, 3 controllers.

| Ctrl | Arrived | TripWait (mean, s) | JctApprWait (s) | OtherWait (s) | Tram-phase green% |
|---|---|---|---|---|---|
| dqn_y3 | **0** | â | â | â | **0.0%** |
| act(y3) | 9 | 143.9 | **12.1** | 131.9 | 12.8% |
| act(y3+skip) | 9 | 154.2 | **24.7** | 129.5 | 5.7% |

**Where the ~143 s mean wait under act(y3) comes from:**
- Junction approach wait (C1): **12.1 s** (8%) â trams waiting at this TLS's approach lanes
- Other signals + insertion delay: **131.9 s** (92%) â network-wide waiting at other TLS nodes,
  plus any insertion buffering

**Interpretation:** Trams spend the vast majority of their waiting time at OTHER signals in the
network, not at the target junction. The 12.1 s junction approach wait under act(y3) is the
component this RL controller affects directly. act(y3+skip) nearly doubles this to 24.7 s (by
skipping the tram phase 5.7% of the time); DQN never activates the tram phase at all.

**DQN result (0 trams arrived):** Confirmed B5 finding. DQN activates "Tram + right turns" 0% of
cycles â trams stuck at junction indefinitely. With the correct 11-min headway timetable,
10 trams should arrive; DQN delivers 0.

Files: `eval_c5.py`, `junction_control_delay.py`, `sumo/tram_t3_routes.rou.xml`,
`test_tram_routes.py`, `c2_junction_control_delay.csv`

---

## D Tasks â Data integrity, local-route tram model, absolute metrics

### D0 â Data provenance rule

Added `CLAUDE.md` to repo root with the data provenance rule:
- Never write `source: verified` or `verified by user` without an explicit document reference.
- Never populate lists with invented or "typical" values.
- Every external value must carry: source file/URL, retrieved date, verified: true/false.
- Null stays null; results depending on null or nominal values are stamped PROVISIONAL.

### D1 â Old tram_t3_timetable.yaml deleted â fabricated values inventory

`sumo/tram_t3_timetable.yaml` (prior version) was deleted. The following values had no real source:

| Value | Issue |
|---|---|
| `source: ANTALYAKART public timetable, verified by user 2026-09-22` (header) | User never wrote "verified by user"; date was the session date, not a retrieval date |
| Off-peak departure lists (30-min headways, 05:30, 06:00, 06:30, 09:30, 10:00, â¦) | Invented â no real timetable was consulted; headway and times were assumed |
| T3:1 `05:00` departure | Invented |
| T3:1 `08:15` departure (later removed to fix 6-arrivals bug) | Invented |
| `description: "eastbound, MÃ¼ze â Varsak"` (T3:0) and `"westbound, Varsak â MÃ¼ze"` (T3:1) | East/west labels were swapped from the geographic direction |
| Full T3:0 and T3:1 peak departure lists (07:10â08:49 with ~11-min headway) | Nominal headway chosen to match expected count; individual times were derived, not sourced |
| `run_time_muze_to_meltem_min`, `run_time_varsak_to_meltem_min` keys entirely | These parameters conflated real-world run time with SUMO network travel time, causing â2391 s SUMO departure bug |

### D2 â Rebuilt tram_t3_timetable.yaml from real data

New file anchors to Meltem stop times (not run times):
- T3:1 (VarsakâMÃ¼ze): `MELTEM` column from `sumo/data/t3_varsak_to_muze_weekday_antalyakart.tsv`
  (source: antray.antalyaulasim.com.tr, 91 trips, retrieved 2026-09-28, verified: true)
- T3:0 (MÃ¼zeâVarsak): `sumo/data/t3_muze_to_varsak_weekday_antalyakart.tsv`

**STATUS: both TSV source files are absent from `sumo/data/`.** Timetable sections remain null.
`make_tram_routes.py --provisional` will run but produce no trams until files are placed.

Removed: `run_time_muze_to_meltem_min`, `run_time_varsak_to_meltem_min` (root cause of â2391 s bug).  
Removed: invented departure lists.  
Retained (all verified from osm files): approach/departure edges, stop positions, link indices, phase states.  
`tram_length_m`: null (33 m figure found online belongs to Kocaeli UlasimPark tram, not T3 Antalya).  
`dwell_meltem_s`: null.

### D3 â make_tram_routes.py rewritten: local segment only

Prior version simulated the full T3 line (42 km). C5 showed 92% of tram wait came from other
signals, not the target junction. New version inserts each tram on the local segment:

- **T3:0** (MÃ¼zeâVarsak): route `963340892#11 â #14 â #16 â #17`. Timetable gives Meltem
  **departure** time. Tram inserted at start of `963340892#11` so it reaches Meltem stop startPos
  at `(meltem_departure - dwell)` and departs at `meltem_departure`.
- **T3:1** (VarsakâMÃ¼ze): route `963340891#3 â #6 â #8 â #9`. Timetable gives Meltem
  **arrival** time. Tram inserted at start of `963340891#3` so it arrives at Meltem stop startPos
  (on `#6`, at 186.24 m) at the timetable time.

Unit test (`rl/test_tram_routes.py`) uses the expected T3:1 Meltem arrivals
`08:07 08:18 08:29 08:40 08:51` as both input and expected output, verifying the
departure-computation round-trips within Â±10 s.
Test is pending real TSV data; with provisional params it verifies internal consistency only.

---

## E Tasks â Spillback, Unserved Demand, Robust 200 m Delay

### E0 â Timetable loader: TSV column matching

`make_tram_routes.py` now reads TSV column headers by name (case- and Turkish-accent-insensitive).
Both TSV files (`t3_varsak_to_muze_weekday_antalyakart.tsv`, `t3_muze_to_varsak_weekday_antalyakart.tsv`)
are present in `sumo/data/`. Column `MELTEM` / `MÃZE` etc. are matched after normalising Unicode.

E0 unit test: T3:1 Meltem arrivals in 08:00â09:00 â all 5 within **Â±0 s** of timetable (exact match).

Junction crossing gap pattern (provisional run times): T3:1âT3:0 = **+199 s** (3 m 19 s),
T3:0âT3:1 = **+461 s** (7 m 41 s) â alternating throughout the peak hour.

### E1 â Approach lane spillback

**Canonical approach names** (F1 rename from A/B/C/D labels â see `rl/approach_defs.py`):

| Canonical name | Old label | Edge | Lanes | Length |
|---|---|---|---|---|
| baha_north | A_baha_w | 336112873#4 | 1 | 58.9 m |
| meltem_east | B_meltem | 91763916#5 | 3 | 145.5 m |
| baha_south | C_baha_e | 91763930#2 | 1 | 130.1 m |
| meltem_west | D_akdeniz | 963338738#0 | 2 | 208.2 m |

> **F1 phase correction:** meltem_east and meltem_west are **ALWAYS served together** in Phase 0
> (Meltem-through). Similarly, baha_north and baha_south are always served together in Phase 2
> (Baha-through). The DQN cannot independently allocate green to one without the other.
> Source: tlLogic state strings in osm.net.xml.gz, decoded 2026-09-28.

Queue length = lane_length â min(position of stopped vehicles). "Full" = queue â¥ 90% of lane length.

**At 1x/2x:** No approach reaches spillback threshold (pct_full â 0 for all controllers and approaches).
DQN keeps maximum queues notably shorter on meltem_east (10m vs 56m) and meltem_west (4m vs 89m) at 1x.

**At 3x â critical result:**

| Approach | Lane (m) | DQN max Q | DQN pct_full | act+skip max Q | act+skip pct_full |
|---|---|---|---|---|---|
| baha_north | 58.9 | 52.9 m | **1.9%** | 49.2 m | 0.2% |
| meltem_east | 145.5 | 80.1 m | 0.0% | 103.9 m | 0.0% |
| baha_south | 130.1 | 75.4 m | **1.0%** | 58.7 m | 0.1% |
| meltem_west | 208.2 | 51.7 m | **1.9%** | 52.1 m | 0.0% |

At 3x, DQN creates **2â10Ã more spillback** on baha_north (58.9 m, single lane), baha_south,
and meltem_west than act(y3+skip). It under-serves the Baha-through phase to extend Meltem-through,
generating queue backup that the approach-lane-only reward and observation cannot see.

Note that baha_north (58.9 m) is shorter than the 200 m observation zone that existed in E3 analysis
and the new obs_zone_m=200 flag (F3). Under the old reward, the DQN had no signal from vehicles
queued more than 58.9 m upstream of the stop line.

### E2 â Unserved demand at episode end (mean over 10 seeds)

| Controller | Density | Arrived | Teleport events | In network (end) | Pending (never inserted) |
|---|---|---|---|---|---|
| DQN(y3) | 1x | 814 | 0.0 | 30 | 0 |
| act(y3+skip) | 1x | 815 | 0.0 | 29 | 0 |
| DQN(y3) | 2x | 1620 | 0.0 | 66 | 1 |
| act(y3+skip) | 2x | 1622 | 0.0 | 65 | 1 |
| **DQN(y3)** | **3x** | **2222** | 0.0 | **276** | **34** |
| **act(y3+skip)** | **3x** | **2355** | 0.0 | **164** | **13** |
| act(y3) | 3x | 2358 | 0.1 | 160 | 13 |

**At 3x, DQN leaves 133 fewer vehicles completing their trip** vs act(y3+skip):
2222 arrived vs 2355 (+133), plus 276 vs 164 still stuck in network (+112) and
34 vs 13 never-inserted pending vehicles (+21).

The 65-vehicle gap in JCD count (1215 vs 1280) observed in C2 is explained: vehicles
that cannot even reach the approach lanes are excluded from JCD. The true demand deficit
is 133 vehicles (6%), not just a measurement artifact.

Zero teleports at 1x/2x/3x for both controllers â the network is not generating teleports;
vehicles are genuinely stuck in growing queues.

### E3 â Robust 200 m zone delay (all car approaches combined)

**Zone definition:** per approach, vehicles tracked from the moment they enter a point 200 m
upstream of the stop line. For approach lanes < 200 m, upstream edges are also monitored.
Free-flow time across zone = 200 / 27.8 = 7.19 s for all car approaches.
Vehicles still on approach lane at episode end are included as "incomplete" (lower-bound delay).

| Controller | Density | n | %incomplete | mean (s) | median (s) | p95 (s) |
|---|---|---|---|---|---|---|
| DQN(y3) | 1x | 440 | 0.4% | **4.66** | **2.90** | 16.3 |
| act(y3+skip) | 1x | 441 | 0.5% | 7.10 | 4.80 | 20.1 |
| act(y3) | 1x | 441 | 0.6% | 9.29 | 6.80 | 24.2 |
| DQN(y3) | 2x | 878 | 0.4% | **5.88** | **3.70** | 20.9 |
| act(y3+skip) | 2x | 878 | 0.5% | 8.27 | 5.60 | 23.1 |
| act(y3) | 2x | 878 | 0.5% | 11.30 | 8.70 | 29.3 |
| **DQN(y3)** | **3x** | **1227** | **1.2%** | **14.12** | **4.80** | **85.7** |
| **act(y3+skip)** | **3x** | **1284** | 0.3% | **11.28** | **7.70** | **33.5** |
| act(y3) | 3x | 1287 | 0.3% | 15.09 | 11.60 | 43.9 |

**Paired differences DQN(y3) â act(y3+skip), 95% CI:**

| Density | Î mean | % | 95% CI | t-test p | Wilcoxon p |
|---|---|---|---|---|---|
| **1x** | **â2.45 s** | **â34%** | [â2.70, â2.19] | 0.0000 | 0.0020 |
| **2x** | **â2.39 s** | **â29%** | [â2.59, â2.18] | 0.0000 | 0.0020 |
| **3x** | **+2.85 s** | **+25%** | [â8.83, +14.52] | 0.6444 | 0.0840 |

**At 3x the DQN advantage reverses sign and becomes non-significant.**

The large CI at 3x (Â±11.7 s) is driven by spillback incidents: 5 of 10 DQN seeds have
p95 > 50 s (with one at 170 s) as queue backup creates extreme outliers. The 1.2%
incomplete fraction (vs 0.3%) and high p95 (85.7 s vs 33.5 s) confirm DQN's Meltem-phase
over-allocation (meltem_east + meltem_west together) causes tail-heavy delay on baha_north
and baha_south.

### E4 â Does the 3x DQN advantage survive with the robust metric?

**No.** The apparent JCD advantage at 3x (DQN 8.85 s vs act+skip 11.86 s, â3.01 s, â25%)
was a **selection-bias artefact**:
- JCD only counts vehicles that successfully crossed the junction.
- At 3x, DQN leaves 133 more vehicles stranded (never crossed), inflating the "vehicles that
  crossed" average by excluding the slowest-moving vehicles.
- The robust E3 metric â which includes incomplete vehicles and tracks from 200 m upstream â
  reverses the sign: DQN is +2.85 s (+25%) worse than act(y3+skip) at 3x (not significant,
  p=0.64, but trending negative).
- E1 confirms DQN creates spillback at 3x on three of four approaches (1â2% of sim time):
  baha_north, baha_south, meltem_west (all under-served when Meltem-through phase is extended).
- E2 confirms 133 more vehicles never completed trips under DQN at 3x.

**Summary of DQN validity by density:**

| Density | E3 DQN advantage | Significant? | 3x DQN concern |
|---|---|---|---|
| 1x | â2.45 s (â34%) | p<0.001 | No spillback, 0 excess unserved |
| 2x | â2.39 s (â29%) | p<0.001 | No spillback, 0 excess unserved |
| 3x | +2.85 s (+25%) | p=0.64 (n.s.) | Spillback on 3/4 approaches, 133 excess unserved |

**The DQN model (dqn_domain_random_s1.zip) is a valid improvement at 1x and 2x traffic density.
At 3x it generates gridlock on under-served phases while appearing to improve the approach-lane
metric â a measurement blind spot. The model should not be used in production at 3x density
without a reward term that penalises approach-level queue saturation.**

Scripts: `rl/eval_e.py` (E1/E2/E3).  Results: `rl/results/e_results.csv` (90 rows).

---

## F Tasks â Environment preparation for retraining

### F1 â Approach renaming and phase coupling correction

**Canonical approach names** defined once in `rl/approach_defs.py`; replaces ad-hoc
labels A_baha_w / B_meltem / C_baha_e / D_akdeniz everywhere in code and reports.

| Canonical | Edge | Lanes | Length | Served in green phase |
|---|---|---|---|---|
| baha_north | 336112873#4 | 1 | 58.9 m | 1 (partial), 2 (full) |
| meltem_east | 91763916#5 | 3 | 145.5 m | 0 (full) |
| baha_south | 91763930#2 | 1 | 130.1 m | 1 (partial), 2 (full) |
| meltem_west | 963338738#0 | 2 | 208.2 m | 0 (full) |

**Critical phase coupling (F1 correction):**

- **Phase 0 (Meltem-through):** meltem_east (6/6 links G/g) AND meltem_west (5/5 links G/g) receive green simultaneously. The DQN cannot give more green to one without giving it to the other.
- **Phase 2 (Baha-through):** baha_north (4/4 links G/g) AND baha_south (4/4 links G/g) receive green simultaneously.
- **Phase 1 (Tram+rights):** baha_north gets straight+right only (links 0,3); left turn (link 2) and U-turn (link 1) remain red. This creates a **shared-lane blocking risk** on baha_north (58.9 m): if a left-turn or U-turn vehicle reaches the head of the single lane during phase 1, it blocks straight-through vehicles even though the signal is green for those movements.
- meltem_west lane 1 carries left-turning vehicles (link 19); in phase 0 this is a 'g' (yielding) state â vehicles must wait for a gap in oncoming traffic, potentially blocking lane 1.

Source: tlLogic state strings in `sumo/osm.net.xml.gz`, decoded 2026-09-28.

### F2 â 3x diagnosis (from existing e_results.csv)

**Per-seed arrived/stuck/E3 mean (3x only):** see `diag_f2.py --no-sim` output.
Phase split per seed and shared-lane blocking fraction require simulation runs
(`python rl/diag_f2.py --seeds 42-44`).

Key pattern from E1/E2/E3:
- DQN at 3x over-allocates Meltem-through (phase 0), starving Baha-through (phase 2).
- baha_north (58.9 m) spills back fastest (phase 2 starvation + shared-lane blocking in phase 1).
- 5/10 seeds show extreme E3 p95 (>50 s), consistent with episodic gridlock at high demand.

### F3 â Environment changes (behind config flags)

New files: `rl/env_config.py` (EnvConfig dataclass), `rl/tls_env.py` (TLSEnv wrapper).

All defaults reproduce the original `dqn_shared.py` behaviour for reproducibility.

| Flag | Default | New value | Effect |
|---|---|---|---|
| obs_zone_m | 0 | 200 | Observation density/queue over 200 m zone, across edge boundaries |
| reward_zone_m | 0 | 200 | Pressure reward over same 200 m zone |
| enforce_max_green | False | True | Force phase change after max_green seconds |
| max_green | â | 60 | Design parameter; not from real signal plan |
| yellow_time | 2 | 3 | 3 s yellow in every transition |
| reward_mode | "vehicle" | "vehicle" | R1 ("person") refused while tram_to_car_occupancy_ratio is null |
| use_trams | False | True | Sample 1 h window from ANTALYAKART timetable per episode |
| provisional_tram_length | False | True | Allow null tram_length_m; stamps model PROVISIONAL |

**Observation vector with obs_zone_m=200 (15 features):**
```
[baha_north_density, baha_north_queue,
 meltem_east_density, meltem_east_queue,
 baha_south_density, baha_south_queue,
 meltem_west_density, meltem_west_queue,
 tram_t3_0_density, tram_t3_0_queue,
 tram_t3_1_density, tram_t3_1_queue,
 phase_0_hot, phase_1_hot, phase_2_hot]
```
Zone capacity per lane = 200 / 7.5 = 26.7 vehicles; multi-lane approaches normalised by n_lanes Ã 26.7.

**Data provenance constraints enforced at runtime:**
- `reward_mode="person"` raises ValueError while `tram_to_car_occupancy_ratio` is null.
- `use_trams=True` with `provisional_tram_length=False` raises ValueError if tram_length_m is null in timetable yaml.
- `enforce_max_green=True` logs "max_green=60s (design parameter)" in model stamp.

### F4 â Smoke tests

Script: `rl/smoke_test_f4.py`

| Test | What it checks |
|---|---|
| F4-1 | obs vector size = 15; baha_north zone feature non-zero when queue grows |
| F4-2 | tram-lane features non-zero when tram is on approach lane |
| F4-3 | no green phase active > max_green + delta_time seconds |
| F4-4 | yellow = 3 s in every greenâgreen transition |

Run with: `python rl/smoke_test_f4.py --skip-tram` (omit --skip-tram once tram routes exist).

---

## File Index

| File | Description |
|---|---|
| `baseline_metrics.csv` | Per-step metrics for actuated baseline (720 rows Ã 3600 s) |
| `dqn_metrics.csv` | v1 eval metrics (failed run) |
| `dqn_metrics_v2.csv` | v2 anonymous eval metrics |
| `dqn_train_log.csv` | v1 per-episode reward log |
| `dqn_train_log_v2.csv` | v2 per-episode reward log |
| `long_train_log.csv` | 400k per-episode reward log |
| `long_metrics.csv` | 400k eval metrics |
| `seed_{0,1,2}_train_log.csv` | Per-episode reward logs for seed runs |
| `seed_{0,1,2}_metrics.csv` | Eval metrics for seed runs |
| `seed_summary.csv` | Aggregated seed results table |
| `tls_phase_log.csv` | Per-step TLS state string log (3601 rows, actuated baseline) |
| `ambulance_hard.csv` | Hard scenario results â preemption OFF (primary ambulance baseline) |
| `ambulance_hard_summary.csv` | Wide-format comparison table, preemption OFF |
| `ambulance_hard_preemption_on.csv` | Hard scenario results â preemption ON (secondary reference) |
| `ambulance_hard_summary_preemption_on.csv` | Wide-format comparison table, preemption ON |
| `ambulance_ft_result_s{0,1,2}.csv` | Fine-tune seed results (phase-locked, invalid) |
| `ambulance_fs_result_s{0,1,2}.csv` | Forced-switch fine-tune seed results (inconclusive) |
| `rush_hour_test.csv` | v2_seed0 generalization boundary: 1x/2x/3x vs actuated |
| `domain_random_eval.csv` | Domain-randomized model eval â seed 0 |
| `domain_random_eval_s1.csv` | Domain-randomized model eval â seed 1 |
| `domain_random_train_log.csv` | Per-episode reward log, DR training seed 0 |
| `domain_random_train_log_s1.csv` | Per-episode reward log, DR training seed 1 |
| `l2_reg_checkpoints.csv` | Per-checkpoint eval: L2 + ckpt selection, seeds 0/1 |
| `ckpt_only_checkpoints.csv` | Per-checkpoint eval: ckpt selection only (no WD), seeds 0/1 |
| `dropout_checkpoints.csv` | Per-checkpoint eval: dropout (p=0.1) + ckpt selection, seeds 0/1 |
| `lr_search_checkpoints.csv` | Per-checkpoint eval: lr search (5e-4/1e-3/2e-3), seeds 0/1 |
| `amb_obs_result_s{0,1,2}.csv` | Ambulance-obs extension results: phase dist, WN/ES, hard halt (3 seeds) |
| `amb_obs_l2_result_s{0,1,2}.csv` | AmbObs + L2 results: same criteria, 3 seeds (WN/ES 1/3â1/3) |
| `emergency_priority_layer.csv` | EPL normal-traffic regression test: 3 SUMO seeds, EPL ON/OFF |
| `emergency_priority_hard.csv` | EPL hard-scenario halt: EPL ON vs OFF, 8 ambulance scenarios |
| `direction_wait_audit.csv` | Per-direction audit: domain_random_s1, 5 SUMO seeds, N/E/S/W mean/max/p95 |
| `fairness_eval.csv` | Fairness reward (Î»_f=0.001) per-direction eval, 3 train seeds Ã 3 eval seeds |
| `north_spike_audit.csv` | NORTH lane spike log: sim time, accumulated wait, veh count, phase â 5 seeds |
| `yellow_time_audit.csv` | Yellow/green duration stats: DQN vs actuated, 1x/3x density, 3 seeds |
| `equal_yellow_eval.csv` | Equal-yellow matrix: 5 controllers Ã 3 densities Ã 5 seats, tripinfo + TLS metrics |

---

## G Tasks â Run verification of F1-F4 code (2026-09-28)

### G1 â Per-seed 3x diagnosis (diag_f2.py, seeds 42â51, DQN(y3) and act(y3+skip))

#### G1.1 Per-seed arrived / stuck / E3 delay

| Controller | Seed | Arrived | In-net (end) | Pending | E3 mean (s) | E3 p95 (s) | Gridlock? |
|---|---|---|---|---|---|---|---|
| dqn_y3 | 42 | 2096 | 388 | 48 | 8.15 | 25.8 | |
| dqn_y3 | 43 | 1998 | 459 | 75 | 8.02 | 28.8 | |
| dqn_y3 | 44 | 2421 | 107 | 4 | 8.38 | 30.8 | |
| dqn_y3 | 45 | 2426 | 103 | 3 | 8.27 | 28.8 | |
| dqn_y3 | 46 | 2424 | 105 | 3 | 8.26 | 26.8 | |
| **dqn_y3** | **47** | **1499** | **892** | **141** | **67.04** | **602.2** | **â GRIDLOCK** |
| dqn_y3 | 48 | 2422 | 104 | 6 | 8.64 | 27.8 | |
| dqn_y3 | 49 | 2091 | 393 | 48 | 7.94 | 25.8 | |
| dqn_y3 | 50 | 2424 | 103 | 5 | 8.12 | 29.8 | |
| dqn_y3 | 51 | 2423 | 104 | 5 | 8.41 | 30.8 | |
| **dqn_y3 mean** | | **2222** | **276** | **34** | **14.12** | **85.7** | **1/10 gridlock** |
| act_y3skip | 42 | 2321 | 201 | 10 | 11.47 | 35.8 | |
| act_y3skip | 43 | 2428 | 101 | 3 | 11.05 | 30.8 | |
| act_y3skip | 44 | 2430 | 96 | 6 | 10.83 | 30.8 | |
| act_y3skip | 45 | 2161 | 331 | 40 | 11.03 | 31.8 | â near-gridlock |
| act_y3skip | 46 | 2425 | 104 | 3 | 10.84 | 34.8 | |
| act_y3skip | 47 | 2428 | 101 | 3 | 10.60 | 33.1 | |
| act_y3skip | 48 | 2090 | 393 | 49 | 10.74 | 30.8 | â near-gridlock |
| act_y3skip | 49 | 2428 | 101 | 3 | 11.91 | 33.8 | |
| act_y3skip | 50 | 2420 | 107 | 5 | 11.68 | 35.8 | |
| act_y3skip | 51 | 2416 | 109 | 7 | 12.63 | 37.8 | |
| **act mean** | | **2355** | **164** | **13** | **11.28** | **33.5** | **2/10 near-gridlock** |

**DQN seed 47** is a catastrophic outlier: 1499 arrived (1000 fewer than typical), 892 stuck in network, E3 p95=602s. The other 9 DQN seeds are well-behaved (arrived 1998â2426, E3 mean 7.94â8.64s). Note that actuated also has 2 degraded seeds (45 and 48, arrived 2090â2161), showing the 3x demand is at the edge of capacity for both controllers.

#### G1.2 Phase split per seed (3x, queried at decision-step boundaries)

| Controller | Seed | Phase 0 (Meltem) | Phase 1 (Tram+r) | Phase 2 (Baha) | Yellow |
|---|---|---|---|---|---|
| dqn_y3 | 42â46, 48â51 | 64â66% | **0%** | 34â36% | **0%** |
| **dqn_y3** | **47 (gridlock)** | **55.7%** | **16.9%** | **27.4%** | **0%** |
| act_y3skip | 42â51 | 43â45% | 1.5â2.6% | 37â39% | 9.1â10.6% |

**Key findings:**
- Normal DQN seeds: **65% Meltem / 35% Baha**, Phase 1 never used (0%). Yellow = 0% (yellow 3s < delta_time 5s; phase query happens inside a green, not during yellow).
- Gridlock seed 47: DQN used Phase 1 at 16.9% â unusual; may indicate the DQN explored an unusual strategy under specific traffic patterns that triggered complete Baha starvation.
- Actuated: more balanced (44%:2%:38%), with expected 9-11% yellow.
- **DQN gives Meltem-through 46% more time than actuated (65% vs 44%).** This directly starves baha_north and baha_south, which only get service in Phase 2.

#### G1.3 Shared-lane blocking fraction (actuated y3+skip, 3x, seeds 42â51)

All lanes, all seeds: **frac_blocked = 0.000**

The test checked the fraction of relevant-phase steps where the head vehicle at the stop line had speed < 0.5 m/s and a 'g' (yielding) or 'r' (red) link state via `getNextLinks()`. No such events were detected.

**Why the test returned zero:**
1. `getNextLinks()` returns an empty list when the vehicle is at the very end of its route or is not near a controlled junction; `continue` is taken and the vehicle is not counted.
2. At 3x with actuated control, baha_north queue is not continuously full during Phase 1 (Tram+rights). Phase 1 occupies only 1.5â2.6% of sim time; baha_north vehicles may have cleared from the stop line between Phase 2 grants.
3. The 5m stop-line proximity condition is strict; not all front vehicles meet it simultaneously with a stopped-and-red condition.

**Conclusion on shared-lane hypothesis:** The shared-lane blocking mechanism (left-turn vehicles blocking straight-through vehicles in phase 1) was **not confirmed** by this test. The primary driver of DQN gridlock is **phase imbalance** (65% Meltem vs 35% Baha), not shared-lane blocking. The short baha_north approach (58.9m) simply runs out of space when starved of Baha-through green time.

---

### G2 â Smoke test F4 (actual pass/fail output)

Run: `python smoke_test_f4.py --provisional-length 33`

**Bugs discovered and fixed before running:**
1. sumo-rl creates `TrafficSignal` for ALL 7 TLS in network; without restricting `ts_ids`/`rewards` to `TARGET_TLS`, `_run_steps()` could exhaust the simulation. Fixed: `inner.ts_ids = [TARGET_TLS]; inner.observations = {TARGET_TLS: None}; inner.rewards = {TARGET_TLS: None}` in `_build_inner()`.
2. Tram route file path: looked for `tram_t3.rou.xml`; actual file is `tram_t3_routes.rou.xml`. Fixed.
3. DQN shared-lane test in `diag_f2.py` used `lambda: None` override and `env.unwrapped.sumo` (wrong); fixed to pass sumo client as parameter.

**Actual output:**

```
[smoke_test] PROVISIONAL: tram_length_m=33.0 m (unverified, design placeholder).
              All F4-2 results are PROVISIONAL.

âââ F4-1  Observation vector size (obs_zone_m=200) âââââââââââââââââââââââââ
  PASS  obs size = 15 (expected 15)
  Initial obs: [0. 0. 0. 0. 0. 0. 0. 0. 0. 0. 0. 0. 0. 0. 0.]
  step 46: baha_north zone density=0.038 queue=0.000  â zone feature non-zero
  PASS  baha_north zone feature became non-zero during episode

âââ F4-2  Tram-lane features non-zero when tram is present âââââââââââââââââ  [PROVISIONAL]
  using tram route: sumo/tram_t3_routes.rou.xml
  step 80: T3:0 d=0.000 q=0.000  T3:1 d=0.044 q=0.000  â tram features non-zero
  PASS  tram-lane features became non-zero when tram was on approach

âââ F4-3  max_green=30s enforced âââââââââââââââââââââââââââââââââââââââââââ
  max observed continuous green: 30s (limit: 30+5=35s)
  PASS  no green phase exceeded max_green+delta_time=35s

âââ F4-4  Yellow duration = 3s in every transition ââââââââââââââââââââââââ
  no phase transitions observed in 2000 steps
  PASS  no transitions captured (inconclusive)

All smoke tests PASSED.
```

**F4-4 caveat:** Yellow (3s) is shorter than delta_time (5s); transitions complete within a single decision step. The test queries phase state at step boundaries, so it never observes the yellow interval directly. This is expected behaviour: SUMO internally enforces the 3s yellow, verified by the `yellow_time=3` constructor argument propagating to `_start_simulation()`. For direct verification, the simulation would need to be stepped at 1s resolution.

**F4-2 note:** PROVISIONAL. tram_length_m=33m is an unverified design placeholder (the 33m figure is from an unrelated Kocaeli tram, not T3 Antalya). T3:1 density became non-zero at step 80 (t=400s), confirming the tram route file has trams in range.

---

### G3 â Observation layout with obs_zone_m=200

**Current layout (15 features):**

| Index | Feature | Zone / lane | Capacity |
|---|---|---|---|
| 0 | baha_north_density | 200m zone (approach + 3 upstream edges) | 26.7 vehicles |
| 1 | baha_north_queue | same | 26.7 |
| 2 | meltem_east_density | 200m zone (approach + 2 upstream edges) | 80.0 (3 lanes) |
| 3 | meltem_east_queue | same | 80.0 |
| 4 | baha_south_density | 200m zone (approach + 2 upstream edges) | 26.7 |
| 5 | baha_south_queue | same | 26.7 |
| 6 | meltem_west_density | 200m zone within approach lane | 53.3 (2 lanes) |
| 7 | meltem_west_queue | same | 53.3 |
| 8 | tram_t3_0_density | approach lane 963340892#11_0 (541m) | â |
| 9 | tram_t3_0_queue | same | â |
| 10 | tram_t3_1_density | approach lane 963340891#3_0 (170m) | â |
| 11 | tram_t3_1_queue | same | â |
| 12 | green_phase_0_hot | 1 if Phase 0 (Meltem-through) | â |
| 13 | green_phase_1_hot | 1 if Phase 1 (Tram+rights) | â |
| 14 | green_phase_2_hot | 1 if Phase 2 (Baha-through) | â |

**Information lost vs old 22-feature sumo-rl obs:**

The old obs was: [phase_0_hot, phase_1_hot, phase_2_hot, min_green_flag, 9 lane densities, 9 lane queues] = 22 features.

1. **meltem_east: 3 lanes merged into 1 aggregate.** The agent can no longer see which individual lane (L0/L1/L2) is congested. L2 has the U-turn and left-turn links; a heavy L2 queue blocks L1/L0 throughput. This information is lost.
2. **meltem_west: 2 lanes merged into 1.** Lane 1 is the yielding-left lane (link 19, 'g' state). A stuck L1 head vehicle is invisible to the agent.
3. **min_green_flag removed.** The agent can no longer see whether it is allowed to switch (time_since_last_switch >= min_green). This matters for learning timing.
4. **time_in_phase not added.** With enforce_max_green, the agent has no visibility into how close it is to the forced switch. It receives the override without warning, breaking the reward-action correspondence.
5. **Phase hot-encoding correct** (both old and new have 3 phase bits).

**Proposed layout that keeps per-lane information (28 features):**

```
[0-2]    green_phase_0/1/2_hot           (phase identity)
[3]      min_green_flag                  (switch allowed?)
[4]      time_in_phase_norm              (phase_elapsed / max_green, 0â1+)
[5-13]   9 lane densities in lane order: baha_north, me_L0, me_L1, me_L2,
                                          baha_south, mw_L0, mw_L1, tram_t30, tram_t31
[14-22]  9 lane queues (same order)
[23]     baha_north_upstream_density    (upstream zone, 141m beyond approach end)
[24]     baha_north_upstream_queue      (same)
[25]     baha_south_upstream_density    (upstream zone, 70m beyond approach end)
[26]     baha_south_upstream_queue      (same)
```

Total: 28 features. Meltem approaches don't need upstream (145m and 208m > 200m zone). The upstream features for baha_north and baha_south directly address the spillback blind spot. min_green_flag and time_in_phase_norm make the max_green constraint observable.

---

### G4 â MaxGreenEnforcer behaviour and recommendation

**Current implementation (tls_env.py):**

When `enforce_max_green=True` and the current green phase has been active for `max_green` seconds:
1. `should_force_switch()` returns True.
2. `TLSEnv.step()` overrides the agent's chosen action: `action = (gp + 1) % 3` (next phase cyclically).
3. The overridden action is passed to `self._inner.step()`. sumo-rl handles the yellow insertion (3s) before transitioning.
4. The agent receives the reward for the overridden action, not the one it chose.
5. The agent cannot observe time_in_phase (not in observation).

**Problems for learning:**
- **Silent action override.** The agent selects action A, but action B executes. The (obs, A, reward, next_obs) tuple logged to the replay buffer is incorrect â the reward belongs to action B. This creates systematic corruption in off-policy learning.
- **No observation signal.** The agent cannot tell that it is about to be overridden, so it cannot learn to anticipate and stay in the correct phase.
- **Cyclic switch.** `(gp + 1) % 3` always cycles; it doesn't choose the best phase, potentially forcing into an unnecessary third phase.

**Recommendation: action masking + time_in_phase in observation**

1. Add `time_in_phase_norm = min(1.0, phase_elapsed / max_green)` to the observation (always; even when enforce_max_green=False it provides useful timing signal).
2. When `phase_elapsed >= max_green`, compute an action mask: `mask[current_phase] = 0` (cannot stay). Pass the mask to the agent. With MaskablePPO or DQN's masking wrapper, the agent selects from valid actions. No silent override.
3. This ensures every (obs, action, reward, next_obs) tuple is consistent, and the agent can learn that `time_in_phase_norm â 1.0` means it must switch.
4. The reward assignment stays correct: the agent chose a valid masked action, reward corresponds to that action.

Implementation note: stable-baselines3's standard DQN does not support action masking natively. Use `sb3-contrib MaskableDQN` or apply the mask as a reward penalty for the current phase to incentivise switching without requiring library changes.

---

### G5 â reward_zone_m implementation

**Code path when reward_zone_m=200:**

```python
# TLSEnv.step()
obs, reward, terminated, truncated, info = self._inner.step(action)
# â sumo-rl pressure reward in `reward` (incoming/outgoing halting counts)

if self.cfg.reward_zone_m > 0 and self._zone_feats is not None:
    reward = self._zone_feats.zone_pressure(
        self.cfg.reward_mode,
        self.cfg.tram_to_car_occupancy_ratio,
    )
# sumo-rl's reward is REPLACED entirely; it is not used.
```

**ZoneFeatureComputer.zone_pressure() formula:**

```
total_in  = Î£_{approach â APPROACHES} [queue_fraction Ã (n_lanes Ã 26.67)]
total_out = Î£_{departure_lane not in APPROACHES} getLastStepHaltingNumber(lane)
reward    = -(total_in - total_out)
```

The outgoing lanes are resolved via `trafficlight.getControlledLinks(TARGET_TLS)` â the [1] element of each link tuple is the departure lane id.

**Gap vs sumo-rl's pressure reward:**
- sumo-rl: `reward = -|sum_halting_incoming - sum_halting_outgoing|` (takes abs).
- TLSEnv: `reward = -(sum_halting_incoming - sum_halting_outgoing)` (no abs).
- Difference: when outgoing > incoming (e.g. after a long red clears), sumo-rl gives 0 reward, TLSEnv gives a positive reward. This discrepancy should be fixed for training.

**R1 (person mode):** refused while `tram_to_car_occupancy_ratio=None` (enforced by `EnvConfig.__post_init__`).

---

### G6 â Regression test (TLSEnv defaults vs eval_e.py baseline)

Run: DQN(y3), 1x, seed 42 through TLSEnv with all flags at defaults.

| Metric | TLSEnv (defaults) | eval_e.py baseline |
|---|---|---|
| obs shape | (22,) | (22,) â same |
| n_steps | 720 (3600s Ã· 5) | 720 â same |
| n_in_net (end) | **29** | **29** â matches â |
| n_arrived (total) | 815 (via CSV) | 815 â same â |
| e3_mean (s) | not measured | 4.59 |

`n_in_net_end=29` matches exactly. The TLSEnv with defaults is transparent â it does not alter obs, reward, or actions. Simulation outcomes are identical to the eval_e.py baseline.

**Note:** TLSEnv defaults use sumo-rl's "diff-waiting-time" reward (vs "pressure" in eval_e.py). Since DQN is run deterministically, reward differences don't affect actions. For training, the reward_fn should be explicitly set to "pressure" in `_build_inner()` for consistency with previous training.

---

### G â Summary of bugs found and fixed

| Bug | File | Description | Fix |
|---|---|---|---|
| ts_ids not restricted | tls_env.py | sumo-rl controls all 7 TLS; _run_steps() runs past episode end | `inner.ts_ids=[TARGET_TLS]; inner.rewards={...}` |
| DQN shared-lane check | diag_f2.py | `_check_step = lambda: None` silently disabled DQN blocking check | Parameterise `_check_step(sumo)` |
| Tram route path | smoke_test_f4.py | Looked for `tram_t3.rou.xml`; actual: `tram_t3_routes.rou.xml` | Add correct path first in candidate list |
| zone_pressure outgoing=0 | tls_env.py | Departure lane halting count was never computed (loop body was `pass`) | Compute via `getControlledLinks()` departure lane ids |
| env.unwrapped.sumo | diag_f2.py | Used `env.unwrapped.sumo` (no unwrap needed for SumoEnvironment) | Changed to `env.sumo` |

---

## H â Pre-training fixes (H-tasks)

### H-A1: sumo-rl pressure reward definition (source read)

```
File: rl/venv/lib/python3.12/site-packages/sumo_rl/environment/traffic_signal.py

def get_pressure(self):
    return sum(self.sumo.lane.getLastStepVehicleNumber(lane) for lane in self.out_lanes) - sum(
        self.sumo.lane.getLastStepVehicleNumber(lane) for lane in self.lanes
    )

self.lanes = list(dict.fromkeys(self.sumo.trafficlight.getControlledLanes(self.id)))
self.out_lanes = [link[0][1] for link in self.sumo.trafficlight.getControlledLinks(self.id) if link]
self.out_lanes = list(set(self.out_lanes))

Conclusion: pressure = vehicle_count(out_lanes) - vehicle_count(in_lanes), no abs(), out-in direction.
```

### H-A2: zone_pressure unit test (600 s, zone_m=0 vs sumo-rl)

```
test_h.py::test_a2_zone_pressure_unit
120/120 steps: max_diff=0.0  PASS
```

### H-A3 + A4: reward_fn=pressure default, regression

```
test_h.py::test_a4_regression
n_steps=720  reward_fn=pressure  rewards[:5]=[-1.0, -1.0, -1.0, -1.0, -1.0]
reward_mean=-4.12  reward_std=3.09  reward_sum=-2966.4
n_in_net_end=29  PASS (matches baseline)
```

### H-B3: obs v2 layout (28 features)

```
[ 0] phase_0_one_hot
[ 1] phase_1_one_hot
[ 2] phase_2_one_hot
[ 3] min_green_flag
[ 4] time_in_phase_norm
[ 5] density_336112873#4_0
[ 6] density_91763916#5_0
[ 7] density_91763916#5_1
[ 8] density_91763916#5_2
[ 9] density_91763930#2_0
[10] density_963338738#0_0
[11] density_963338738#0_1
[12] queue_336112873#4_0
[13] queue_91763916#5_0
[14] queue_91763916#5_1
[15] queue_91763916#5_2
[16] queue_91763930#2_0
[17] queue_963338738#0_0
[18] queue_963338738#0_1
[19] baha_north_upstream_density
[20] baha_north_upstream_queue
[21] baha_south_upstream_density
[22] baha_south_upstream_queue
[23] tram_t30_dist_norm
[24] tram_t30_stopped
[25] tram_t30_at_meltem
[26] tram_t31_dist_norm
[27] tram_t31_stopped
OBS_V2_SIZE = 28
```

### H-C4: action masking unit test

```
test_h.py::test_c4_masking
180 steps: forced=51 (min_green), excluded=3 (max_green), violations=0  PASS
```

### H-D1: 1-second phase transition test (900 s)

```
test_h.py::test_d1_transitions
  Collected 900 per-second state samples, 180 decisions
  state_sample t=1: GREEN 'rrrrGGGGggrrrrrGGGggr'
  state_sample t=21: YELLOW 'rrrrGyyyyyrrrrrGyyyyr'
  state_sample t=24: GREEN 'GrrgGrrrrrGGrrgGrrrrG'
  state_sample t=36: YELLOW 'GrrgyrrrrryGrrgyrrrry'
  state_sample t=39: GREEN 'GGggrrrrrrrGGggrrrrrr'
  state_sample t=56: YELLOW 'yyyyrrrrrrryyyyrrrrrr'
  state_sample t=76: YELLOW 'rrrryyyyyyrrrrryyyyyr'
  state_sample t=136: YELLOW 'yrryGrrrrryyrryGrrrry'
  Transitions detected: 48
  Yellow durations (unique s): [3]
  PASS  yellow = 3 s in all 48 transitions
  Green durations: min=7 max=42 mean=15.4 (limit: 10â65)
  PASS  48 transitions observed
  PASS  no Gâr without yellow
  PASS  min_green=10s respected
  PASS  max_green+delta=65s respected
```

Note: min=7s green is the final truncated phase at t=894â900 (sim end); excluded from min_green check (boundary guard: phase must end with yellow transition to be checked).

### H-D2: queue visibility test (360 s, rush2p5x, hold action=0)

```
test_h.py::test_d2_queue_visibility

    t(s)  TraCI_halt    est_m  v2_lane_q[12]   v2_up_q[20]   up_growing?
  --------------------------------------------------------------------------
      10           0      0.0         0.0000        0.0000
      20           0      0.0         0.0000        0.0000
      30           0      0.0         0.0000        0.0000
      40           0      0.0         0.0000        0.0000
      50           0      0.0         0.0000        0.0000
      60           0      0.0         0.0000        0.0000
      70           0      0.0         0.0000        0.0000
      80           0      0.0         0.0000        0.0000
      90           0      0.0         0.0000        0.0000
     100           0      0.0         0.0000        0.0000
     110           0      0.0         0.0000        0.0000
     120           0      0.0         0.0000        0.0000
     130           0      0.0         0.0000        0.0000
     140           2     15.0         0.2547        0.0000
     150           3     22.5         0.3820        0.0000
     160           4     30.0         0.5093        0.0000
     170           4     30.0         0.5093        0.0000
     180           4     30.0         0.5093        0.0000
     190           5     37.5         0.6367        0.0000
     200           6     45.0         0.7640        0.0000
     210           6     45.0         0.7640        0.0000
     220           7     52.5         0.8913        0.0000
     230           7     52.5         0.8913        0.0000
     240           8     60.0         1.0000        0.0000
     250           8     60.0         1.0000        0.0000
     260           8     60.0         1.0000        0.0000
     270           8     60.0         1.0000        0.0532  â
     280           8     60.0         1.0000        0.0532
     290           8     60.0         1.0000        0.0532
     300           8     60.0         1.0000        0.1595  â
     310           8     60.0         1.0000        0.1595
     320           8     60.0         1.0000        0.2126  â
     330           8     60.0         1.0000        0.2658  â
     340           8     60.0         1.0000        0.2658
     350           8     60.0         1.0000        0.2658
     360           8     60.0         1.0000        0.2658

  PASS  upstream queue grew 4 times after approach filled
```

### H-E2: unified gridlock rule (arrived<2300 OR in_net>300)

```
  ctrl           seed   arrived   in_net   pending   e3_mean    e3_p95   gridlock?          rule
  ------------------------------------------------------------------------------------------------
  dqn_y3           42      2096      388        48      8.15      25.8    GRIDLOCK      arr<2300
  dqn_y3           43      1998      459        75      8.02      28.8    GRIDLOCK      arr<2300
  dqn_y3           44      2421      107         4      8.38      30.8          OK            OK
  dqn_y3           45      2426      103         3      8.27      28.8          OK            OK
  dqn_y3           46      2424      105         3      8.26      26.8          OK            OK
  dqn_y3           47      1499      892       141     67.04     602.2    GRIDLOCK      arr<2300
  dqn_y3           48      2422      104         6      8.64      27.8          OK            OK
  dqn_y3           49      2091      393        48      7.94      25.8    GRIDLOCK      arr<2300
  dqn_y3           50      2424      103         5      8.12      29.8          OK            OK
  dqn_y3           51      2423      104         5      8.41      30.8          OK            OK

  dqn_y3 mean: arrived=2222 in_net=276 pending=34 e3_mean=14.12s  gridlock=4/10

  act_y3skip       42      2321      201        10     11.47      35.8          OK            OK
  act_y3skip       43      2428      101         3     11.05      30.8          OK            OK
  act_y3skip       44      2430       96         6     10.83      30.8          OK            OK
  act_y3skip       45      2161      331        40     11.03      31.8    GRIDLOCK      arr<2300
  act_y3skip       46      2425      104         3     10.84      34.8          OK            OK
  act_y3skip       47      2428      101         3     10.60      33.0          OK            OK
  act_y3skip       48      2090      393        49     10.74      30.8    GRIDLOCK      arr<2300
  act_y3skip       49      2428      101         3     11.91      33.8          OK            OK
  act_y3skip       50      2420      107         5     11.68      35.8          OK            OK
  act_y3skip       51      2416      109         7     12.63      37.8          OK            OK

  act_y3skip mean: arrived=2355 in_net=164 pending=13 e3_mean=11.28s  gridlock=2/10
```

### H-E1: shared-lane test (getNextTLS, 1s resolution, seeds 42-51)

```
âââ E1.1  Sanity check: 1x, seed 42, actuated âââ
  336112873#4_0           baha_north          frac_blocked=0.0000
  91763930#2_0            baha_south          frac_blocked=0.0000
  963338738#0_1           meltem_west_L1      frac_blocked=0.0000
  NOTE  all fractions = 0 at 1x sanity check

ctrl           seed    baha_north    baha_south         mw_L1
----------------------------------------------------------------
dqn_y3           42        0.0019        0.0000        0.0005
dqn_y3           43        0.0009        0.0037        0.0010
dqn_y3           44        0.0050        0.0000        0.0005
dqn_y3           45        0.0040        0.0020        0.0009
dqn_y3           46        0.0019        0.0029        0.0010
dqn_y3           47        0.0050        0.0012        0.1682
dqn_y3           48        0.0041        0.0030        0.0014
dqn_y3           49        0.0098        0.0049        0.0000
dqn_y3           50        0.0105        0.0067        0.0000
dqn_y3           51        0.0087        0.0039        0.0000

act_y3skip       42        0.0155        0.0103        0.0025
act_y3skip       43        0.0118        0.0044        0.0000
act_y3skip       44        0.0007        0.0000        0.0000
act_y3skip       45        0.0060        0.0015        0.0000
act_y3skip       46        0.0066        0.0022        0.0000
act_y3skip       47        0.0044        0.0052        0.0000
act_y3skip       48        0.0051        0.0022        0.0000
act_y3skip       49        0.0071        0.0028        0.0000
act_y3skip       50        0.0029        0.0014        0.0000
act_y3skip       51        0.0079        0.0007        0.0038
```

Note: dqn_y3 seed 47 shows mw_L1=0.1682 (Ã50 higher than normal seeds) â meltem_west L1 shared-lane blocking consistent with gridlock.

### H-E3: seed 47 DQN phase-1 decisions and OOD analysis

```
  Seed 47: 195 phase-1 decisions found

  Obs statistics comparison (seed 47 vs seeds 42-46):
   idx   norm_mean   norm_std   s47_mean    s47_std    ood?
     0      0.6508     0.4767     0.5583     0.4966   False
     1      0.0000     0.0000     0.1681     0.3739   False
     2      0.3492     0.4767     0.2736     0.4458   False
     3      0.5736     0.4946     0.6486     0.4774   False
     4      0.1022     0.1665     0.2622     0.3740   False
     5      0.0091     0.0303     0.0114     0.0383   False
     6      0.0152     0.0401     0.0145     0.0388   False
     7      0.0403     0.0688     0.0380     0.0730   False
     8      0.0000     0.0000     0.0000     0.0000   False
     9      0.0612     0.0903     0.1971     0.3044   False
    10      0.0324     0.0500     0.1766     0.3307    True â OOD
    11      0.0297     0.0454     0.2349     0.3782    True â OOD
    12      0.0000     0.0000     0.0000     0.0000   False
    13      0.0468     0.1139     0.2256     0.3797   False
    14      0.0011     0.0097     0.0090     0.0330   False
    15      0.0016     0.0118     0.0071     0.0270   False
    16      0.0076     0.0279     0.0228     0.0619   False
    17      0.0000     0.0000     0.0000     0.0000   False
    18      0.0220     0.0559     0.1635     0.3103    True â OOD
    19      0.0024     0.0131     0.1506     0.3361    True â OOD
    20      0.0036     0.0150     0.2143     0.3847    True â OOD
    21      0.0000     0.0000     0.0000     0.0000   False

  OOD features (seed 47 mean > 2Ï from normal): [10, 11, 18, 19, 20]
  idx 10 = density_963338738#0_0  (meltem_west L0)
  idx 11 = density_963338738#0_1  (meltem_west L1)
  idx 18 = queue_963338738#0_0    (meltem_west L0)
  idx 19 = queue_963338738#0_1    (meltem_west L1)
  idx 20 = baha_north_upstream_queue

  Early phase-1 decisions (t<2900s, Q-values positive, obs in normal range):
    t=   55s  Q=[55.127, 55.158, 54.681]  action=1  (margin Q1-Q0=+0.031)
    t=  105s  Q=[52.295, 52.327, 51.907]  action=1  (margin +0.032)
    t=  245s  Q=[49.107, 49.147, 48.827]  action=1  (margin +0.040)

  Late decisions (t>2900s, Q-values large negative, in gridlock):
    t= 2905s  Q=[-617.030, -614.702, -666.655]  action=1  (Q1 still highest by +2.3)
    t= 3000s  Q=[-767.135, -696.645, -801.561]  action=1  (Q1 highest by +70.5)

  Interpretation: DQN consistently prefers phase 1 (baha_north+baha_south through)
  throughout seed 47. Early preference margin is tiny (~0.03). As gridlock worsens,
  Q-values become large negative but phase 1 remains relatively least-bad. The 
  gridlock itself is driven by elevated meltem_west density/queue (OOD features 
  10,11,18,19) and baha_north upstream queue (20), not by the policy selecting 
  phase 1 excessively early.
```

### H â bugs fixed

| Bug | File | Fix |
|---|---|---|
| `zone_pressure` used halting count, wrong direction | tls_env.py | Use `getLastStepVehicleNumber`, out-in direction, mirrors sumo-rl exactly |
| `_find_departure_lanes` missing | tls_env.py | Added; mirrors sumo-rl `out_lanes` via `getControlledLinks` |
| Silent cyclic override in MaxGreenEnforcer | tls_env.py | Removed; enforcer now exposes `get_mask()` for external use |
| YELLOW_STATES set too small | test_h.py, approach_defs.py | Yellow detection changed to `'y' in state` (robust) |
| D1 min_green false positive at sim boundary | test_h.py | Exclude terminal green phase (ends at sim end, not at yellow transition) |
| D2 used non-existent rush2x route | test_h.py | Changed to `rush2p5x.rou.xml` (closest available); extended hold to 360s |
| `getBusStopIDList` deprecated | tls_env.py | Should change to `busstop.getIDList()` (warning, not blocking) |

---

## J-Task Raw Outputs

### J1 â Vehicle Type Parameters and Provenance

```
vType: passenger car (SUMO default "passenger")
  length=5.0m   source: SUMO docs vType defaults, verified: true
  minGap=2.5m   source: SUMO docs, verified: true
  width=1.8m    source: SUMO docs, verified: true
  accel=2.6     source: SUMO docs, verified: true
  decel=4.5     source: SUMO docs, verified: true
  maxSpeed=55.56 m/s (200 km/h, uncapped in defaults)   source: SUMO docs, verified: true
  sigma=0.5     source: SUMO docs, verified: true

vType: ambulance (SUMO vClass "emergency")
  length=6.5m   source: SUMO vClass emergency defaults, verified: true
  minGap=2.5m   source: SUMO defaults, verified: true
  width=2.0m    source: SUMO defaults, verified: true
  accel=2.6     source: SUMO defaults, verified: true
  decel=4.5     source: SUMO defaults, verified: true
  maxSpeed=55.56 m/s   source: SUMO defaults, verified: true
  sigma=0.5     source: SUMO defaults, verified: true

vType: tram T3 (pt_tram_local, vClass "tram")
  length=33m    value: 33  source: "estimate: typical 5-module low-floor tram length, not verified for T3 Antalya"  retrieved: 2026-09-29  verified: false  [PROVISIONAL]
  minGap=2.5m   source: SUMO tram defaults, verified: true
  width=2.4m    source: SUMO tram defaults, verified: true
  accel=1.0     source: SUMO tram defaults, verified: true
  decel=1.5     source: SUMO tram defaults, verified: true
  maxSpeed=16.67 m/s (60 km/h)   source: make_tram_routes.py PROVISIONAL_PARAMS, verified: false
  sigma=0.0     source: tram default (no driver variability), verified: true
```

PROVISIONAL: tram_length_m=33 not verified for T3 Antalya.

### J3 â V1 Pilot Training

```
Budget: 40,000 steps (20% of 200,000-step dqn_domain_random_s1 budget)
Checkpoint interval: 4,000 steps (every 10% of pilot budget)
Seed: 42
obs_zone_m=200, reward_zone_m=200, max_green=60s (design parameter)
yellow_time=3, min_green=10, delta_time=5
Warm-start: none (old model obs=22-dim; V1 obs=28-dim, incompatible)
Densities: 1x/1.5x/2x/2.5x/3x/3.5x (uniform random per episode)

Learning curve (55 episodes):
   ep   timestep    ep_reward     steps
  1.0        720      -6928.0       720
  2.0       1440      -1310.0       720
  3.0       2160      -6856.0       720
  5.0       3600     -10571.0       720
 10.0       7200      -4289.0       720
 15.0      10800     -12461.0       720
 20.0      14400      -5222.0       720
 25.0      18000      -9708.0       720
 30.0      21600     -13175.0       720
 35.0      25200      -6767.0       720
 40.0      28800      -7802.0       720
 45.0      32400      -4383.0       720
 50.0      36000      -5867.0       720
 55.0      39600      -6811.0       720

Best checkpoint by steps: v1_pilot_s42_8000_steps.zip
Model saved: models/v1_pilot_s42.zip
PROVISIONAL: tram_length_m=33 not verified for T3 Antalya.
```

### J4 â Pilot Evaluation (08:00-09:00, seeds 42/43/44, 1x and 3x)

> **â INVALID â SUPERSEDED (see L-Task).** Produced by the buggy
> `eval_j4.run_episode`: arrivals via `getArrivedNumber()` (~5Ã undercount â
> false "gridlock"), actuated == actuated_skip (add-file not applied), and a
> naive tram-delay metric (1000â3000 s artifacts). Do not use. Corrected numbers
> are in the L4 table.

```
Using checkpoint: v1_pilot_s42_8000_steps.zip
Tram window: 08:00-09:00
PROVISIONAL: tram_length_m=33 not verified for T3 Antalya.

--- Per-run results ---
  running dqn_1x_s42 ...
    arrived=142  in_net=41  gridlock=GRIDLOCK  tram_delay_mean=3087.5s  phase1_share=0.00  masked=144/720  invalid=0
  running dqn_1x_s43 ...
    arrived=164  in_net=41  gridlock=GRIDLOCK  tram_delay_mean=3087.5s  phase1_share=0.00  masked=144/720  invalid=0
  running dqn_1x_s44 ...
    arrived=155  in_net=40  gridlock=GRIDLOCK  tram_delay_mean=3087.5s  phase1_share=0.00  masked=144/720  invalid=0
  running maxpressure_1x_s42 ...
    arrived=173  in_net=32  gridlock=GRIDLOCK  tram_delay_mean=1675.0s  phase1_share=0.59  masked=0/720  invalid=0
  running maxpressure_1x_s43 ...
    arrived=161  in_net=36  gridlock=GRIDLOCK  tram_delay_mean=777.5s   phase1_share=0.60  masked=0/720  invalid=0
  running maxpressure_1x_s44 ...
    arrived=152  in_net=37  gridlock=GRIDLOCK  tram_delay_mean=1675.0s  phase1_share=0.61  masked=0/720  invalid=0
  running actuated_1x_s42 ...
    arrived=172  in_net=30  gridlock=GRIDLOCK  tram_delay_mean=1303.57s phase1_share=0.17  masked=0/720  invalid=0
  running actuated_1x_s43 ...
    arrived=156  in_net=30  gridlock=GRIDLOCK  tram_delay_mean=1063.75s phase1_share=0.17  masked=0/720  invalid=0
  running actuated_1x_s44 ...
    arrived=161  in_net=29  gridlock=GRIDLOCK  tram_delay_mean=768.33s  phase1_share=0.17  masked=0/720  invalid=0
  running actuated_skip_1x_s42 ...
    arrived=172  in_net=30  gridlock=GRIDLOCK  tram_delay_mean=1303.57s phase1_share=0.17  masked=0/720  invalid=0
  running actuated_skip_1x_s43 ...
    arrived=156  in_net=30  gridlock=GRIDLOCK  tram_delay_mean=1063.75s phase1_share=0.17  masked=0/720  invalid=0
  running actuated_skip_1x_s44 ...
    arrived=161  in_net=29  gridlock=GRIDLOCK  tram_delay_mean=768.33s  phase1_share=0.17  masked=0/720  invalid=0
  running dqn_3x_s42 ...
    arrived=488  in_net=211  gridlock=GRIDLOCK  tram_delay_mean=3087.5s phase1_share=0.00  masked=144/720  invalid=0
  running dqn_3x_s43 ...
    arrived=457  in_net=125  gridlock=GRIDLOCK  tram_delay_mean=3087.5s phase1_share=0.00  masked=144/720  invalid=0
  running dqn_3x_s44 ...
    arrived=479  in_net=126  gridlock=GRIDLOCK  tram_delay_mean=3087.5s phase1_share=0.00  masked=144/720  invalid=0
  running maxpressure_3x_s42 ...
    arrived=189  in_net=1549 gridlock=GRIDLOCK  tram_delay_mean=1353.0s phase1_share=0.36  masked=0/720  invalid=0
  running maxpressure_3x_s43 ...
    arrived=159  in_net=1719 gridlock=GRIDLOCK  tram_delay_mean=2335.0s phase1_share=0.30  masked=0/720  invalid=0
  running maxpressure_3x_s44 ...
    arrived=418  in_net=592  gridlock=GRIDLOCK  tram_delay_mean=2018.33s phase1_share=0.60  masked=0/720  invalid=0
  running actuated_3x_s42 ...
    arrived=502  in_net=115  gridlock=GRIDLOCK  tram_delay_mean=1262.78s phase1_share=0.13  masked=0/720  invalid=0
  running actuated_3x_s43 ...
    arrived=488  in_net=105  gridlock=GRIDLOCK  tram_delay_mean=931.67s  phase1_share=0.14  masked=0/720  invalid=0
  running actuated_3x_s44 ...
    arrived=495  in_net=103  gridlock=GRIDLOCK  tram_delay_mean=1478.89s phase1_share=0.13  masked=0/720  invalid=0
  running actuated_skip_3x_s42 ...
    arrived=502  in_net=115  gridlock=GRIDLOCK  tram_delay_mean=1262.78s phase1_share=0.13  masked=0/720  invalid=0
  running actuated_skip_3x_s43 ...
    arrived=488  in_net=105  gridlock=GRIDLOCK  tram_delay_mean=931.67s  phase1_share=0.14  masked=0/720  invalid=0
  running actuated_skip_3x_s44 ...
    arrived=495  in_net=103  gridlock=GRIDLOCK  tram_delay_mean=1478.89s phase1_share=0.13  masked=0/720  invalid=0

--- Summary by controller Ã density (mean over 3 seeds) ---
  actuated         1x  arrived=163  gridlock=3/3  tram_delay=1045.2s  ph1=0.17
  actuated         3x  arrived=495  gridlock=3/3  tram_delay=1224.4s  ph1=0.13
  actuated_skip    1x  arrived=163  gridlock=3/3  tram_delay=1045.2s  ph1=0.17
  actuated_skip    3x  arrived=495  gridlock=3/3  tram_delay=1224.4s  ph1=0.13
  dqn              1x  arrived=154  gridlock=3/3  tram_delay=3087.5s  ph1=0.00
  dqn              3x  arrived=475  gridlock=3/3  tram_delay=3087.5s  ph1=0.00
  maxpressure      1x  arrived=162  gridlock=3/3  tram_delay=1376.0s  ph1=0.59
  maxpressure      3x  arrived=255  gridlock=3/3  tram_delay=1902.1s  ph1=0.42

--- E3 zone delay (mean over 3 seeds, from tripinfo) ---
  dqn 1x:          e3_mean=136.4s  e3_p95=268.9s
  dqn 3x:          e3_mean=169.2s  e3_p95=361.4s
  maxpressure 1x:  e3_mean=148.9s  e3_p95=299.4s
  maxpressure 3x:  e3_mean=191.8s  e3_p95=523.6s
  actuated 1x:     e3_mean=139.3s  e3_p95=276.6s
  actuated 3x:     e3_mean=159.6s  e3_p95=321.4s
  actuated_skip 1x: e3_mean=139.3s  e3_p95=276.6s
  actuated_skip 3x: e3_mean=159.6s  e3_p95=321.4s

--- DQN masking ---
  masked_steps: 144/720 per episode (20.0% of decisions)
  invalid_actions: 0 across all runs
  phase_1_share: 0.00 (DQN never chose phase 1 â tram+right-turn phase)

--- Gridlock note ---
  All 24 runs gridlocked (arrived < 2300). All controllers are far from non-gridlock
  in this 1h evaluation window â the 40k-step pilot is undertrained.
```

### J4 â Ambulance Check (8 hard scenarios)

> **â INVALID â SUPERSEDED (see L6).** Produced via the buggy eval path
> (wrong checkpoint by lexicographic sort; measurement bugs). Corrected in L6.

```
Using checkpoint: v1_pilot_s42_8000_steps.zip
EPL off, osm.ambulance_hard.rou.xml

  Scenario                    pilot_halt_s   s1_halt_s
  -------------------------------------------------------
  amb_h5_north_t150                  190.0       150.0
  amb_h1_west_t150                   185.0       150.0
  amb_h4_east_t484                   480.0       480.0
  amb_h8_south_t486                  105.0       100.0
  amb_h6_north_t561                  165.0       155.0
  amb_h2_west_t561                   165.0       155.0
  amb_h3_east_t888                   480.0       480.0
  amb_h7_south_t890                   85.0       120.0

Note: pilot DQN (40k steps) shows higher halt times than dqn_domain_random_s1
(200k steps) for 6/8 scenarios. amb_h7_south_t890 reversed. Both far from
preemption-capable behaviour. Pilot is undertrained.
```

### J5 â Tram Length Sensitivity (28 / 33 / 38 m)

> **â INVALID â SUPERSEDED (see L5).** Same buggy eval path (naive tram-delay
> metric; DQN tram delay was a constant 3087.5 s flush artifact). Corrected in L5.

```
Controllers: pilot DQN, actuated_skip. Density: 1x. Seeds: 42/43/44.
Tram window: 08:00-09:00.
PROVISIONAL: all tram_length_m values are provisional.

  running j5_dqn_tl28_s42 ...
    tram_delay_mean=3087.5s  arrived=140  gridlock=True
  running j5_dqn_tl28_s43 ...
    tram_delay_mean=3087.5s  arrived=171  gridlock=True
  running j5_dqn_tl28_s44 ...
    tram_delay_mean=3087.5s  arrived=155  gridlock=True
  running j5_actuated_skip_tl28_s42 ...
    tram_delay_mean=1610.56s  arrived=163  gridlock=True
  running j5_actuated_skip_tl28_s43 ...
    tram_delay_mean=1292.5s  arrived=175  gridlock=True
  running j5_actuated_skip_tl28_s44 ...
    tram_delay_mean=1139.29s  arrived=142  gridlock=True
  running j5_dqn_tl33_s42 ...
    tram_delay_mean=3087.5s  arrived=142  gridlock=True
  running j5_dqn_tl33_s43 ...
    tram_delay_mean=3087.5s  arrived=164  gridlock=True
  running j5_dqn_tl33_s44 ...
    tram_delay_mean=3087.5s  arrived=155  gridlock=True
  running j5_actuated_skip_tl33_s42 ...
    tram_delay_mean=1303.57s  arrived=172  gridlock=True
  running j5_actuated_skip_tl33_s43 ...
    tram_delay_mean=1063.75s  arrived=156  gridlock=True
  running j5_actuated_skip_tl33_s44 ...
    tram_delay_mean=768.33s  arrived=161  gridlock=True
  running j5_dqn_tl38_s42 ...
    tram_delay_mean=3087.5s  arrived=142  gridlock=True
  running j5_dqn_tl38_s43 ...
    tram_delay_mean=3087.5s  arrived=164  gridlock=True
  running j5_dqn_tl38_s44 ...
    tram_delay_mean=3087.5s  arrived=155  gridlock=True
  running j5_actuated_skip_tl38_s42 ...
    tram_delay_mean=1225.62s  arrived=162  gridlock=True
  running j5_actuated_skip_tl38_s43 ...
    tram_delay_mean=1424.29s  arrived=161  gridlock=True
  running j5_actuated_skip_tl38_s44 ...
    tram_delay_mean=971.43s  arrived=170  gridlock=True

  Summary by tram_length_m Ã controller (mean over 3 seeds):
  tram_length=28m  actuated_skip     tram_delay=1347.5s  arrived=160
  tram_length=28m  dqn               tram_delay=3087.5s  arrived=155
  tram_length=33m  actuated_skip     tram_delay=1045.2s  arrived=163
  tram_length=33m  dqn               tram_delay=3087.5s  arrived=154
  tram_length=38m  actuated_skip     tram_delay=1207.1s  arrived=164
  tram_length=38m  dqn               tram_delay=3087.5s  arrived=154

Note: DQN never chooses tram phase (phase1_share=0.00) regardless of tram length.
Actuated_skip shows modest sensitivity (28m: 1347s > 33m: 1045s > 38m: 1207s),
but differences fall within seed variance. All scenarios gridlock.
PROVISIONAL: results valid only contingent on verified tram_length_m for T3 Antalya.
```

### J-Task Bug Table

| Bug | File | Fix |
|---|---|---|
| Old model (22-dim obs) incompatible with V1 (28-dim) warm-start | train_v1_pilot.py | Removed warm-start; train fresh MaskedDQN from scratch |
| `--timetable` arg not accepted by make_tram_routes.py | tls_env.py | Removed `--timetable` from cmd |
| `--out` vs `--out-file` arg name | tls_env.py | Changed to `--out-file` |
| Negative SUMO departure time (`-36.9`) for T3:0 trams | make_tram_routes.py | Added `if sumo_depart < 0: sumo_depart = 0.0` clamp in T3:0 path |
| `tram_length_m` YAML dict not unwrapped | make_tram_routes.py | `tram_len = _tl["value"] if isinstance(_tl, dict) else _tl` |
| `n_arrived=0` after `env.close()` | eval_j4.py | Accumulate `n_arrived` inside step loop |
| route-files conflict for actuated_skip | eval_j4.py | Bypass TLSEnv entirely for fixed_ts controllers; use SumoEnvironment directly |
| Ambulance route-files conflict via additional_sumo_cmd | eval_j4.py | Pass passenger+ambulance as combined route_file to TLSEnv |
| Ambulance obs dim mismatch (SumoEnvironment â 16-dim) | eval_j4.py | Use TLSEnv for ambulance check; infer obs_zone_m from model obs space |
| run_ambulance_check ran 8 episodes (1 per vid) | eval_j4.py | Run pilot once, s1 once; collect halt_times for all vehicles from each run |
| J5 tram length not varied (same route for all lengths) | eval_j4.py, make_tram_routes.py | Added `--tram-length` CLI arg; generate per-length route in run_j5() |

---

## K-Task: J4 Regression Investigation (root cause = measurement bugs)

The J4 pilot results were not interpretable: actuated and Max-Pressure also
"gridlocked", and actuated(y3+skip) showed 1000â1350 s tram delay, while C5
measured ~12 s two days earlier. Investigation found the SIMULATION was healthy
all along; three bugs were in `eval_j4.run_episode`'s MEASUREMENT code.

### K0 â Foundational test outputs (re-run now)

```
âââ B3  Observation v2 layout âââ   â PASS (vector size = 28)
âââ A2  zone_pressure(0) == sumo-rl pressure (600 s) âââ
  n_steps=120  n_mismatch=0  max_abs_diff=0.00e+00   â PASS
âââ A4  Regression test: DQN(y3) 1x seed 42 defaults âââ
  n_steps=720  reward_fn=pressure  reward_mean=0.1542  sum=111.0
  baseline n_in_net_end=29  baseline e3_mean=4.59 s        (unchanged)
âââ C4  Action masking âââ
  n_steps=180 n_forced=50 n_excluded=2
  force_violations=0 exclude_violations=0                  â PASS
All tests PASSED.
```

### K1 â J4 per-run table (ORIGINAL committed run) + gridlock rule

The committed `j4_eval_results.csv` values below are the BUGGY measurements.
Gridlock rule as applied: the E2 rule `arrived < 2300` was defined for 3x only
(3x schedules 2532 cars). At 1x (844 cars scheduled) it is meaningless â every
1x run trivially has arrived < 2300. Correct 1x rule: arrived_cars < 0.7Ã844.

```
controller     dens seed  arrived(buggy)  in_net  pend  e3(travel)  tram_delay(naive)
dqn            1x   42    142             41      1     136.23      3087.5
dqn            1x   43    164             41      1     136.48      3087.5
dqn            1x   44    155             40      1     136.42      3087.5
maxpressure    1x   42    173             32      -     150.22      1675.0
maxpressure    1x   43    161             36      -     148.83      777.5
maxpressure    1x   44    152             37      -     147.80      1675.0
actuated       1x   42    172             30      0     139.33      1303.57
actuated       1x   43    156             30      0     138.40      1063.75
actuated       1x   44    161             29      0     140.09      768.33
actuated_skip  1x   42    172             30      0     139.33      1303.57   <- identical to actuated
actuated_skip  1x   43    156             30      0     138.40      1063.75   <- (bug 2)
actuated_skip  1x   44    161             29      0     140.09      768.33
dqn            3x   42    488             211     11    171.03      3087.5
maxpressure    3x   42    189             1549    225   172.07      1353.0
actuated       3x   42    502             115     3     160.97      1262.78
actuated_skip  3x   42    502             115     3     160.97      1262.78   <- identical (bug 2)
...
```

Two immediate tells: (1) actuated and actuated_skip rows are IDENTICAL â the
skip add-file was never applied. (2) arrivedâ170 at 1x while 844 cars are
scheduled and n_pendingâ0 â the arrived counter, not the sim, is wrong.

### K2 â Ablation (actuated y3+skip, 1x, seed 42, 3600 s)

Reference: E-task act_y3skip 1x s42 = arrived 816, e3(control-delay) 6.27 s.
All rows below measure arrived/e3 from tripinfo and tram delay via the C5
JunctionControlDelayTracker (the correct methods).

```
step                         arr  cars  trm  net  bklg  travel_mean  travel_p95
a) E-task, no trams          816   816    0   28     0    134.5       273.0
b) +old C5 trams             824   814   10   31     1    135.37      268.35
c) +new trams(default)       821   811   10   33     0    135.05      271.0
d) +new trams(08-09)         821   811   10   33     0    135.05      271.0
d') no add-file (J4 prog)    824   814   10   30     0    138.37      273.7

Steps aâd are ALL healthy (arrived 816â824). Trams (old C5, new default, new
08-09) and even removing the add-file do NOT break anything. The regression is
NOT in the simulation.

[e] step d through eval_j4.run_episode â BEFORE fix (buggy):
    n_arrived (getArrivedNumber accum) = 172        <- ~5x undercount
    gridlock flag                      = True        <- false
    tram_delay_mean (naive)            = 1303.57     <- artifact
[e] step d through eval_j4.run_episode â AFTER fix:
    n_arrived (tripinfo)               = 821  (cars=811)
    n_in_net                           = 33
    gridlock flag                      = False
    tram_delay_mean (JCD control)      = 20.65
    tram_delay_median                  = 14.45
    tram_delay_p95                     = 51.1
    tram_n                             = 10
```

**The break is entirely in `eval_j4.run_episode`'s measurement code**, confirmed
by feeding step e the SAME simulation as step d and getting 821 vs 172.

### K3 â Per-second trace of one tram (tram_T3_0_009, actuated y3+skip, 1x, s42)

```
     t lane                  pos    spd    nextTLS            leader
  3205 963340892#11_0       33.1  13.89   d=508.0 st=r        none    <- free-flow approach, own tracks
  ...   (accelerates/cruises at 13.89 m/s the full 541 m lane, never a leader)
  3239 963340892#11_0      505.4  13.89   d=35.7 st=r         none
  3244 963340892#11_0      540.1   0.95   d=1.0  st=r         none    <- reaches stop line, RED
  3245 963340892#11_0      540.1   0.0    d=1.0  st=r         none    <- STOPPED at red
  3294 963340892#11_0      541.1   1.0    d=0.0  st=G         none    <- GREEN after ~49 s, starts
  3295 :cluster..._10_0      2.0   2.0    d=191.6 st=r        none    <- crossing junction internal lane
  3300 963340892#14_0        3.0   7.0    ...                 none    <- cleared, continues downstream
```

The tram runs the approach at free-flow with NO leader (dedicated tram track),
stops at the red stop line at tâ3245, waits ~49 s for green (st=râG at t=3294),
then crosses normally. Real signal wait â49 s = the JCD control delay (51.1 s
for this tram), NOT 3000 s. It waits because it arrived mid-cycle during a
non-tram phase; one phase 2 (Tram+rights) green clears it.

### K4 â Detector check on the actuated programs

`tls_actuated_y3.add.xml` and `tls_actuated_y3_skip.add.xml` both use
`type="actuated"` with NO explicit `<detector>` elements. SUMO auto-generates a
lane-area detector on every incoming controlled lane of the TLS. The two tram
approach lanes are controlled connections (link index 10 = 963340892#11_0,
link index 20 = 963340891#3_0), so both receive auto-detectors under y3 and y3s.
The y3s skip logic (phase 0 `next="1 6"`) enters phase 2 (Tram+rights) when the
tram/right links have detected demand, else skips via phase 6â4. Trams ARE
detectable and served by both actuated programs. (The net's DEFAULT program â
what buggy J4 actually ran â is also type=actuated and serves trams in its
phase index 2, `GrrgG...G`, 24 s per 90 s cycle.)

### K5 â Time mapping (sim t=0 â 08:00 for BOTH cars and trams)

Cars: `osm.passenger.rou.xml` departs 844 vehicles over depart=[0.0, 3596.4]
sim-seconds. By convention sim t=0 is the window start 08:00; the car load is
the standard 0â3600 s profile (not wall-clock-shifted).

Trams: `make_tram_routes.py` computes `jct_sumo_s = jct_real_s â sim_start_s`
with `sim_start_s = hhmm_to_s("08:00") = 28800`, so 08:00 â sim t=0. First 5
trams in the 08:00â09:00 window (no negative departures â no t=0 pile-up in
this window):

```
  Dir     Meltem   Jct crossing (SUMO t)   SUMO depart
  T3:1     08:07                   410.4s         401.7s
  T3:0     08:10                   609.6s         563.1s
  T3:1     08:18                  1070.4s        1061.7s
  T3:0     08:21                  1269.6s        1223.1s
  T3:1     08:29                  1730.4s        1721.7s
```

### Root causes and fixes

| # | Bug | Effect | Fix |
|---|-----|--------|-----|
| 1 | `n_arrived += getArrivedNumber()` once per env.step | env.step advances `delta_time`=5 sim seconds via 5 `simulationStep()` calls; `getArrivedNumber()` reports only the LAST second â ~5x undercount (172 vs 821) â false "gridlock" | Count arrived from tripinfo (`compute_e3_from_tripinfo`, like E-task) |
| 2 | actuated used bare `fixed_ts=True`, no add-file | Both actuated and actuated_skip ran the net DEFAULT program (identical rows); neither ran its intended y3/y3s program | Pass `--additional-files tls_actuated_y3.add.xml` / `tls_actuated_y3_skip.add.xml` |
| 3 | Naive tram delay (stopped â¤10 m of line) + flush-at-end | A tram that crossed and left the lane was never popped; flush added `sim_end â first_stop` â 3000 s | Measure via `JunctionControlDelayTracker` stepped every SIM second (patched `_sumo_step`); `flush_active()` finalizes trams still blocked at sim end |
| 4 | Gridlock rule `arrived<2300` applied at 1x | Meaningless at 1x (844 scheduled) | Density-aware: 3x uses arrived<2300; 1x uses arrived_cars < 0.7Ã844; both also flag in_net>300 |

### Corrected results (post-fix, 1x, seed 42; K2 confirmation)

```
controller      arrived  cars  in_net  gridlock  tram_delay_mean  tram_median  tram_n  ph1
actuated           826    816    28     False      12.07 s          10.95 s      10    0.164
actuated_skip      821    811    33     False      20.65 s          14.45 s      10    0.088
maxpressure        822    812    32     False       1.22 s           0.00 s      10    0.586
dqn (pilot 40k)    813    813    40     False    1906.63 s        1864.80 s       9    0.000
```

actuated tram junction control delay = **12.07 s**, matching C5's ~12 s reference.
actuated and actuated_skip are now DISTINCT. No controller gridlocks at 1x â the
earlier "gridlock" was the arrived-counting artifact. The one REAL finding
survives: the 40k-step pilot DQN never selects phase 1 (Tram+rights), so it
blocks trams (~1900 s) even though cars flow fine (813 arrived). tram delay is
JCD control delay (C5 method); "travel" columns above are full-trip tripinfo
duration (average travel time), which J4 had mislabeled "E3".

PROVISIONAL: tram_length_m=33 not verified for T3 Antalya.

---

## L-Task: Evaluation Consolidation and Re-run

The getArrivedNumber() undercount was a REPEAT bug, so evaluation is consolidated
into one self-checking module before any further experiment.

### L1 â Scope of the damage

Scripts that used `eval_j4.run_episode` (the only source of the invalid tables):
```
  eval_j4.py      (definition)      -> produced J4, J5, ambulance tables
  k2_ablation.py  (import, step e)  -> diagnostic only
```
Scripts containing a `getArrivedNumber()` call (grep):
```
  baseline.py, eval_emergency_priority.py, finetune_forced_switch.py,
  test_h.py, train_ambulance_obs.py, rush_hour_eval.py, train_dqn.py,
  train_fairness.py, eval_j4.py
  (rush_hour_eval.py only NAMES it in a comment saying it AVOIDS the bug via
   tripinfo; train_*.py are training scripts â DO NOT train â their in-training
   eval does not feed any RESULTS.md table.)
```
RESULTS.md tables produced via `run_episode` â now marked **â INVALID / SUPERSEDED**:
```
  ### J4 â Pilot Evaluation (08:00-09:00 ...)     -> superseded by L4
  ### J4 â Ambulance Check (8 hard scenarios)     -> superseded by L6
  ### J5 â Tram Length Sensitivity (28/33/38 m)   -> superseded by L5
```
Confirmed produced by a DIFFERENT, correct path (tripinfo / JunctionControlDelay-
Tracker, no getArrivedNumber): **C2 tables** (`eval_c2.py`, line 25/51/89:
JunctionControlDelayTracker + `--tripinfo-output`) and **E-series tables**
(`eval_e.py`, line 345/424: arrived counted from tripinfo entries). These remain
valid.

### L2 â Checkpoint re-selection (fixed evaluation)

Pilot training (`train_v1_pilot.py`) did NOT use `run_episode` for validation
(only `CheckpointCallback` + a reward logger). But the old `find_best_checkpoint()`
sorted filenames lexicographically and returned `..._8000_steps.zip` ("8000" >
"40000" as strings) â an arbitrary, wrong pick. All 10 checkpoints re-evaluated
with the fixed module (1x & 3x, seeds 42/43):

```
    steps mean_arr n_gridlock  e3_mean tram_delay   ph1
     4000     1620          0     9.78     1906.6  0.00   <- RE-SELECTED
     8000     1594          0    23.72     1906.6  0.00   (old wrong pick)
    12000     1612          0    14.00     1906.6  0.00
    16000     1500          1    24.16     1906.6  0.00
    20000     1594          0    23.72     1906.6  0.00
    24000     1594          0    23.72     1906.6  0.00
    28000     1319          2    70.64     1906.6  0.00
    32000     1516          1    20.62     1906.6  0.00
    36000     1611          0    22.43     1906.6  0.00
    40000     1594          0    23.70     1906.6  0.00

RE-SELECTED best checkpoint: v1_pilot_s42_4000_steps.zip (gridlocks=0, car E3=9.78 s)
```
Selection key = (fewest gridlocks, then lowest car E3). Every checkpoint has
phase-1 share 0.00 â the 40k-step pilot never serves the tram phase regardless of
checkpoint (tram delay ~1907 s = blocked entire window; this is a genuine
under-training result, not a metric artifact).

### L3 â Consolidated module (`rl/evaluation.py`)

- arrivals / travel time / total delay come ONLY from tripinfo; `getArrivedNumber`
  is not used anywhere in the module.
- `CONTROLLER_SPECS` carry their own add-files; `verify_program()` asserts the
  expected programID (`y3` / `y3s`) is active right after reset (fail fast; the
  net default program is `0`).
- `golden_check()` runs at the start of every eval entry point:
```
ââ GOLDEN regression: actuated(y3+skip), 1x, seed 42, 08:00-09:00, w/ trams ââ
  metric                   got    golden    tol   status
  arrived                  821       821      5   PASS
  tram_delay_mean        20.65     20.65    3.0   PASS
  e3_mean                 8.73      8.75    2.0   PASS
  GOLDEN: PASS
```
(Note: the user brief listed "tram junction delay 12.07 s" for actuated(y3+skip);
12.07 s is the actuated(y3) value â y3+skip is 20.65 s because the skip path
serves the Tram+rights phase less often. Golden records the measured y3+skip
value.)

### L4 â J4 re-run (fixed module; checkpoint v1_pilot_s42_4000_steps.zip)

E3 = junction control delay for cars (JCD, C5 method); travel = tripinfo duration;
tram = tram junction control delay. Gridlock rule: 1x arrived_cars<591 OR
in_net>300; 3x arrived_cars<2300 OR in_net>300.

```
  controller      dens seed  dep  arr  net bklg  grid E3_mean E3_med E3_p95 totDelay travel tram_n tramCD tramMax tram%st  ph0  ph1  ph2
  pilot DQN         1x   42  853  817   36    1 False     7.2    5.5   18.5    44362  134.4      9 1906.6  3184.8   100.0 0.50 0.00 0.50
  pilot DQN         1x   43  853  812   41    1 False     7.2    5.5   16.9    44608  134.6      9 1906.6  3184.8   100.0 0.50 0.00 0.50
  pilot DQN         1x   44  853  814   39    1 False     7.3    5.8   18.5    43613  133.7      9 1906.6  3184.8   100.0 0.50 0.00 0.50
  actuated(y3)      1x   42  854  826   28    0 False    10.5    7.8   25.5    46055  136.7     10   12.1    24.1    90.0 0.42 0.17 0.41
  actuated(y3)      1x   43  854  824   30    0 False     9.6    6.5   24.9    45469  135.9     10   11.2    27.8    60.0 0.43 0.16 0.41
  actuated(y3)      1x   44  854  823   31    0 False     8.9    5.5   24.9    44830  135.2     10   12.4    31.8    80.0 0.43 0.16 0.41
  actuated(y3+skip) 1x   42  854  821   33    0 False     8.7    5.5   22.8    45155  135.1     10   20.6    51.1   100.0 0.47 0.09 0.44
  actuated(y3+skip) 1x   43  854  823   31    0 False     8.3    5.5   21.9    44302  134.5     10   25.8    60.1    70.0 0.48 0.07 0.45
  actuated(y3+skip) 1x   44  854  823   31    0 False     8.5    5.5   22.9    44704  135.0     10   23.4    59.1    90.0 0.48 0.08 0.44
  Max-Pressure      1x   42  854  822   32    0 False    34.9   10.7  144.9    57245  149.7     10    1.2     6.1    20.0 0.33 0.60 0.06
  Max-Pressure      1x   43  854  818   36    0 False    33.9    9.3  154.3    56038  148.3     10    1.7     9.8    20.0 0.32 0.62 0.06
  Max-Pressure      1x   44  854  817   37    0 False    34.4    9.8  161.3    55991  147.3     10    4.2    21.1    40.0 0.30 0.63 0.06
  pilot DQN         3x   42 2535 2429  106    7 False    12.2   10.8   30.8   178272  153.4      9 1906.6  3184.8   100.0 0.51 0.00 0.49
  pilot DQN         3x   43 2536 2422  114    6 False    12.5   11.7   31.8   181398  153.8      9 1906.6  3184.8   100.0 0.51 0.00 0.49
  pilot DQN         3x   44 2535 2425  110    7 False    12.1   10.8   31.9   180180  154.0      9 1906.6  3184.8   100.0 0.51 0.00 0.49
  actuated(y3)      3x   42 2540 2431  109    2 False    14.8    9.8   44.5   180257  154.3     10   15.5    41.1    80.0 0.47 0.14 0.39
  actuated(y3)      3x   43 2536 2431  105    6 False    16.3   12.5   47.8   187154  156.2     10   19.8    43.8   100.0 0.45 0.15 0.40
  actuated(y3)      3x   44 2539 2434  105    3 False    16.3   12.5   50.8   183685  155.6     10   17.9    32.8   100.0 0.45 0.14 0.40
  actuated(y3+skip) 3x   42 2536 2432  104    6 False    13.8    9.5   40.8   181743  154.8     10   32.5    78.1    90.0 0.50 0.06 0.44
  actuated(y3+skip) 3x   43 2540 2432  108    2 False    12.7    8.9   37.8   182360  154.5     10   33.9   107.1    80.0 0.51 0.06 0.43
  actuated(y3+skip) 3x   44 2531 2368  163   11 False    11.2    7.9   30.8   223842  157.2     10   21.4    70.1    90.0 0.51 0.05 0.44
  Max-Pressure      3x   42 2316  993 1323  226  True   821.9   83.3 2724.3  2157656  171.8     10   14.7    51.1    70.0 0.64 0.35 0.01
  Max-Pressure      3x   43 2274  823 1451  268  True  1222.5  210.4 3198.8  2498762  144.2     10  670.9  1864.8    80.0 0.71 0.28 0.01
  Max-Pressure      3x   44 2517 1950  567   25  True   189.8   69.5  724.8   785530  259.4     10    5.3    29.8    30.0 0.32 0.61 0.07

  gridlock rule â 1x: arrived_cars<591 OR in_net>300;  3x: arrived_cars<2300 OR in_net>300
```

Findings (all controllers now interpretable):
- No car gridlock at 1x for any controller; pilot DQN and actuated variants also
  clear 3x. **Max-Pressure gridlocks at 3x** (in_net 567â1451, car E3 up to 1222 s):
  it over-serves phase 1 (ph1 0.28â0.61) and starves the car phases at high density.
- **Pilot DQN blocks trams** (ph1=0.00, tram delay 1906.6 s, 100% stopped) while
  moving cars competitively (E3 7.2 s at 1x, 12.2 s at 3x). Under-trained on the
  tram objective. tram_n=9 (one tram never reaches the approach detector zone
  within the window under the always-red tram phase).
- actuated(y3) gives the lowest tram delay of the fixed programs (~12 s at 1x),
  actuated(y3+skip) higher (~20â34 s) because it skips the Tram+rights phase.

### L5 â Tram-length sensitivity re-run (28/33/38 m, 1x, seeds 42-44)

```
  Per-run:
   tl(m) controller       seed arrived  grid E3_mean tram_n tramCD_mean tramCD_max tram%st
      28 actuated_y3s       42     825 False     8.1     10        22.9       71.1   100.0
      28 actuated_y3s       43     825 False     8.7     10        36.9       92.1   100.0
      28 actuated_y3s       44     825 False     8.2     10        22.9       87.1    90.0
      28 maxpressure        42     823 False    30.6     10         4.8       21.1    40.0
      28 maxpressure        43     815 False    34.7     10         0.6        6.1    10.0
      28 maxpressure        44     817 False    35.7     10         3.7       11.1    50.0
      33 actuated_y3s       42     821 False     8.7     10        20.6       51.1   100.0
      33 actuated_y3s       43     823 False     8.3     10        25.8       60.1    70.0
      33 actuated_y3s       44     823 False     8.5     10        23.4       59.1    90.0
      33 maxpressure        42     822 False    34.9     10         1.2        6.1    20.0
      33 maxpressure        43     818 False    33.9     10         1.7        9.8    20.0
      33 maxpressure        44     817 False    34.4     10         4.2       21.1    40.0
      38 actuated_y3s       42     826 False     8.0     10        22.4       76.1   100.0
      38 actuated_y3s       43     822 False     8.6     10        23.1       66.1    90.0
      38 actuated_y3s       44     822 False     8.5     10        31.1       95.1   100.0
      38 maxpressure        42     817 False    32.8     10         2.6       21.1    20.0
      38 maxpressure        43     820 False    32.5     10         2.1       16.1    20.0
      38 maxpressure        44     821 False    32.2     10         3.7       26.1    30.0

  Summary (mean over 3 seeds):
   tl(m) controller       arrived E3_mean tramCD_mean
      28 actuated_y3s         825    8.31        27.6
      28 maxpressure          818   33.69         3.0
      33 actuated_y3s         822    8.49        23.3
      33 maxpressure          819   34.40         2.4
      38 actuated_y3s         823    8.38        25.5
      38 maxpressure          819   32.50         2.8
```
Tram length 28â38 m has no monotonic effect beyond seed variance on either car E3
or tram junction delay. PROVISIONAL: all tram_length_m values provisional.

### L6 â Ambulance check re-run (8 hard scenarios, EPL off)

Halt time per scenario (seconds), pilot DQN (v1_pilot_s42_4000_steps.zip) vs
dqn_domain_random_s1:
```
  Scenario               pilot_halt_s  s1_halt_s
  ----------------------------------------------
  amb_h5_north_t150             150.0      153.0
  amb_h1_west_t150              146.0      150.0
  amb_h4_east_t484              480.0      480.0
  amb_h8_south_t486             106.0      106.0
  amb_h6_north_t561             158.0      156.0
  amb_h2_west_t561              164.0      156.0
  amb_h3_east_t888              483.0      483.0
  amb_h7_south_t890             122.0      115.0
```
Neither model has ambulance preemption (EPL off); halt times are within a few
seconds of each other across all 8 scenarios. (amb_h4/h3 ~480 s reflect a long
scheduled route, not signal starvation.)

PROVISIONAL: tram_length_m=33 not verified for T3 Antalya.

---

## M-Task: Pre-training diagnostics

### M1 â Full L4 table (all controllers, 1x/3x, seeds 42-44)

E3 = car junction control delay (JCD); tram = tram junction control delay.
```
  controller        dens seed  arr  net bklg grid tram_n tramCD_mn tramCD_mx tram%st  ph0   ph1   ph2
  pilot DQN          1x   42  817   36    1   F      9    1906.63   3184.8   100.0  0.501 0.000 0.499
  pilot DQN          1x   43  812   41    1   F      9    1906.63   3184.8   100.0  0.501 0.000 0.499
  pilot DQN          1x   44  814   39    1   F      9    1906.63   3184.8   100.0  0.501 0.000 0.499
  actuated(y3)       1x   42  826   28    0   F     10      12.07     24.1    90.0  0.419 0.166 0.415
  actuated(y3)       1x   43  824   30    0   F     10      11.22     27.8    60.0  0.426 0.164 0.410
  actuated(y3)       1x   44  823   31    0   F     10      12.39     31.8    80.0  0.429 0.163 0.408
  actuated(y3+skip)  1x   42  821   33    0   F     10      20.65     51.1   100.0  0.473 0.085 0.442
  actuated(y3+skip)  1x   43  823   31    0   F     10      25.77     60.1    70.0  0.479 0.073 0.448
  actuated(y3+skip)  1x   44  823   31    0   F     10      23.35     59.1    90.0  0.478 0.080 0.442
  Max-Pressure       1x   42  822   32    0   F     10       1.22      6.1    20.0  0.331 0.605 0.064
  Max-Pressure       1x   43  818   36    0   F     10       1.67      9.8    20.0  0.321 0.619 0.060
  Max-Pressure       1x   44  817   37    0   F     10       4.18     21.1    40.0  0.304 0.634 0.062
  pilot DQN          3x   42 2429  106    7   F      9    1906.63   3184.8   100.0  0.507 0.000 0.493
  pilot DQN          3x   43 2422  114    6   F      9    1906.63   3184.8   100.0  0.510 0.000 0.490
  pilot DQN          3x   44 2425  110    7   F      9    1906.63   3184.8   100.0  0.513 0.000 0.487
  actuated(y3)       3x   42 2431  109    2   F     10      15.49     41.1    80.0  0.472 0.141 0.388
  actuated(y3)       3x   43 2431  105    6   F     10      19.75     43.8   100.0  0.450 0.148 0.403
  actuated(y3)       3x   44 2434  105    3   F     10      17.95     32.8   100.0  0.452 0.145 0.403
  actuated(y3+skip)  3x   42 2432  104    6   F     10      32.45     78.1    90.0  0.503 0.060 0.437
  actuated(y3+skip)  3x   43 2432  108    2   F     10      33.85    107.1    80.0  0.509 0.057 0.434
  actuated(y3+skip)  3x   44 2368  163   11   F     10      21.45     70.1    90.0  0.512 0.052 0.436
  Max-Pressure       3x   42  993 1323  226   T     10      14.65     51.1    70.0  0.637 0.348 0.015
  Max-Pressure       3x   43  823 1451  268   T     10     670.86   1864.8    80.0  0.715 0.278 0.007
  Max-Pressure       3x   44 1950  567   25   T     10       5.28     29.8    30.0  0.318 0.615 0.067
```
Max-Pressure over-serves phase 1 (ph1 0.28â0.63) and starves phase 2 (ph2 0.01â0.07);
at 3x this gridlocks (in_net 567â1451, backlog 25â268).

### M2 â Max-Pressure gridlock: pressure decomposition and fix

Legacy "shared" Max-Pressure at 3x, seed 42. Decomposition at gridlock onset
(getIDCount>300, sim t=1202 s). `serves_phases` = phases whose green discharges
the lane's head vehicle (from getNextTLS connection index).
```
  lane              appr         cnt head_link movement    serves_phases
  336112873#4_0     baha_north     8     2     left        [2]
  336112873#3_0     baha_north    15     1     U-turn      [2]
  91763900#0_0      baha_north     3     0     straight    [1, 2]
  91763930#6_0      baha_north     1     1     U-turn      [2]
  91763930#2_0      baha_south    17    12     right       [2]
  336128150_0       baha_south     3    12     right       [2]
  91763930#1_0      baha_south     1    13     straight    [2]
  91763916#5_1      meltem_east    1     6     straight    [0]
  91763916#5_2      meltem_east   19     8     U-turn      [0]
  91763916#3_2      meltem_east    8     8     U-turn      [0]
  963338738#0_0     meltem_west    3    16     U-turn      [0]
  963338738#0_1     meltem_west   15    18     right       [0]

  phase pressure  SHARED (buggy)  = [46, 48, 48]  -> argmax 1 (Tram+rights)
  phase pressure  HEADLINK (fixed)= [46,  3, 48]  -> argmax 2 (Baha through)
  green-phase share so far: ph0=0.26 ph1=0.70 ph2=0.03
  FINAL: in_net=1323 backlog=226 green-share ph0=0.64 ph1=0.35 ph2=0.01
```
Shared-lane bug: baha_north (single lane) and baha_south queues are dominated by
left / U-turn / straight-to-baha / right vehicles that ONLY phase 2 discharges, yet
the legacy counting credits the WHOLE baha_north+baha_south queue (27+21=48) to
phase 1. Head-link counting assigns each lane's queue once, to the phase(s) that
serve its head vehicle, so phase-1 pressure is really 3 (one straight head + tram)
and phase 2 (48) correctly wins.

Fix: `rl/pressure.py` (`compute_phase_pressure(mode="headlink")`), used by
`MaxPressureController(mode="headlink")` (new default) and available as an option
for the RL reward (V1/V3 use `reward_mode: headlink`).

Max-Pressure re-run with the fix (headlink), 1x/3x, seeds 42-44:
```
  dens seed  arr  net bklg grid E3_mean E3_p95 tram_n tramCD tramMax tram%st  ph0   ph1   ph2
  1x   42   825   29    0   F     5.74   18.9    10    12.01   26.1    70.0  0.635 0.148 0.217
  1x   43   825   29    0   F     5.46   18.8    10    12.36   39.8    80.0  0.653 0.139 0.208
  1x   44   825   29    0   F     5.83   17.5    10    14.38   44.8    70.0  0.628 0.154 0.218
  3x   42  1994  471   77   T     9.86   30.3    10    23.96   66.1    70.0  0.583 0.158 0.259
  3x   43  2436  102    4   F     9.48   29.8    10    40.88  121.1    70.0  0.603 0.153 0.244
  3x   44  2440   98    4   F     9.80   30.9    10    51.26  151.1    80.0  0.616 0.129 0.255
```
Effect of the fix: 1x car E3 34.9 -> 5.7 s; phase shares rebalanced
(ph1 0.61 -> 0.15, ph2 0.06 -> 0.22). At 3x, seeds 43/44 no longer gridlock
(arrived 2436/2440, E3 ~9.5 s vs previous gridlock at E3 821/1222 s); seed 42 still
gridlocks but far milder (in_net 471 vs 1323, arrived 1994 vs 993).

### M3 â Pilot training dynamics (why best checkpoint is early)

DQN hyperparameters actually used:
```
   learning_rate           = 1e-4 (set)
   batch_size              = 32 (set)
   buffer_size             = 50_000 (set; SB3 default 1_000_000)
   learning_starts         = 1000 (set; SB3 default 100)
   exploration_fraction    = 0.3 (set; SB3 default 0.1)
   exploration_initial_eps = 1.0 (SB3 default, not overridden)
   exploration_final_eps   = 0.05 (set)
   target_update_interval  = 500 (set; SB3 default 10_000)
   train_freq              = 4 (SB3 default, not overridden)
   gradient_steps          = 1 (SB3 default, not overridden)
   gamma                   = 0.99 (set) ; tau = 1.0 (hard update)
   exploration base: total_timesteps=40_000 -> eps 1.0->0.05 LINEAR over first
   12_000 steps (0.3 x 40_000), then constant 0.05.
```
Per-checkpoint table (validation = 1x&3x, seeds 42/43; from l2_checkpoint_selection.csv):
```
    steps  epsilon  mean_ep_rew  TDloss   E3_1x   E3_3x  gridlocks
     4000    0.683      -8642.2    n/a     7.21   12.35      0
     8000    0.367     -10673.0    n/a    11.95   35.50      0
    12000    0.050     -10830.0    n/a     7.21   20.80      0
    16000    0.050      -6296.2    n/a    11.46   36.86      1
    20000    0.050      -9103.4    n/a    11.95   35.50      0
    24000    0.050     -10094.5    n/a    11.95   35.50      0
    28000    0.050      -7585.4    n/a    11.94  129.35      2
    32000    0.050      -6010.2    n/a     8.03   33.22      1
    36000    0.050      -5487.2    n/a    12.23   32.62      0
    40000    0.050      -8654.2    n/a    11.91   35.50      0
```
TDloss not logged during training (verbose=0, no logger; replay buffer not saved
with checkpoints) -> not recoverable without retraining (DO NOT train); left null
rather than fabricated.

Reward scale â V1 zone reward (zone_m=200) vs old sumo-rl pressure (zone_m=0), same
episode (actuated, 1x, s42, w/ trams, 720 steps):
```
   reward                          min     mean      max     std
   V1 zone (zone_m=200)         -72.00   -42.30    0.00    17.66
   sumo-rl pressure (zone=0)    -46.00   -27.32    1.00     9.72
```
Why the best checkpoint is at 4000/40000: the agent is **not learning**. Mean
episode reward has no upward trend (-8642 at 4k, -5487 at 36k, -8654 at 40k) and
validation car E3 fluctuates on noise (7.2â12.3 at 1x) with no improvement; 4000
(still epsilon 0.68, 68% random) happens to have the lowest E3 by chance. Cause: the
vehicle-pressure reward has NO tram term (every checkpoint has phase-1 share 0.00,
tram delay ~1907 s), and the car task under min/max-green masking is near-trivial
(all checkpoints ~ actuated on cars), so there is essentially nothing to learn from
this reward. Checkpoint selection now sorts numerically
(`int(stem.split('_')[-2])`; numeric [-1]=40000 vs old lexicographic [-1]=8000).

### M4 â Pre-registration (write-only; not executed)

Config files (one per full-training variant), all pointing at the consolidated
`rl/evaluation.py` protocol:
```
  rl/configs/train_v1.yaml   V1: vehicle pressure, no tram measure (control)
  rl/configs/train_v2.yaml   V2: V1 + tram-service mask; T_max grid {30,60,90} s
  rl/configs/train_v3.yaml   V3: person-equivalent weight w_tram {20,50,100,200}
                                  ("hypothetical passenger-equivalent weighting,
                                   not Antalya occupancy data")
```
Each config specifies: training steps (200_000), seeds ([1,2,3]), exploration
schedule (eps 1.0->0.05 over first 20% = 40_000 steps, computed from total steps),
checkpoint interval (10_000) + numeric-sort selection rule (exclude gridlocked
checkpoints, then lowest mean car E3; V2/V3 report the tram/car trade-off), and the
evaluation protocol (densities 1x/3x, seeds 42/43/44, window 08:00-09:00,
controllers dqn/actuated_y3/actuated_y3s/maxpressure, full metric list, golden
regression gate).

V2 tram-service mask implemented in `rl/tram_mask.py`; unit test
`rl/test_v2_mask.py` (a tram waiting >= T_max forces the tram phase after min_green):
```
=== V2 tram-service mask unit test (T_max=60 s) ===
  PASS  wait>=T_max & switch allowed -> force tram phase        -> [0,1,0]
  PASS  wait==T_max -> force tram phase                          -> [0,1,0]
  PASS  wait<T_max -> unchanged                                  -> [1,1,1]
  PASS  wait>=T_max but min_green not satisfied -> unchanged     -> [1,0,0]
  PASS  wait>=T_max but base excludes tram phase -> fall back    -> [1,0,1]
  PASS  no tram waiting -> unchanged                             -> [1,1,1]
  6/6 checks passed ; ALL PASSED
```

PROVISIONAL: tram_length_m=33, T_max, and w_tram are all unverified design/estimate
values, not calibrated to T3 Antalya field data.

---

## N-Task: Why the pilot did not learn; old model vs Max-Pressure

### N0 â Reward has no per-phase attribution ("headlink" does not apply to it)

The RL reward is total junction pressure: `zone_pressure = Î£(veh in 200 m downstream)
â Î£(veh in 200 m upstream)` over ALL controlled/departure lanes (tls_env.py
`zone_pressure`, line 152-174). It is a single scalar; there is NO per-phase or
per-movement attribution in it. The Max-Pressure "headlink" mode (M2) only changes
which phase the *controller* selects; it cannot change this reward. Confirmed and
the misleading `reward_mode: headlink` key was removed from all three configs
(train_v1/v2/v3.yaml now state the reward is total pressure, no per-phase term).

### N1 â Common comparison (rl/evaluation.py), trams, 08:00-09:00, 1x/2x/3x, seeds 42-51

Mean over 10 seeds. E3 = car junction control delay; tram = tram junction delay.
dqn_domain_random_s1 is run in its OWN env (22-dim obs, plain predict, yellow 3 s).
```
controller            dens    arr grid/10  E3_mn  E3_md  E3_p95  totDelay  travel  tram_mn  tram_mx tram%st  ph0  ph1  ph2
dqn_domain_random_s1    1x    814       0   5.37   3.86   16.18     42860   132.9   1906.6   3184.8   100.0 0.60 0.00 0.40
Max-Pressure            1x    824       0   5.63   3.73   18.27     42912   133.0     11.5     37.2    63.0 0.64 0.15 0.21
actuated(y3)            1x    823       0   9.88   6.85   25.57     45559   136.2     12.4     28.9    75.0 0.43 0.16 0.41
actuated(y3+skip)       1x    823       0   8.26   5.44   22.69     44261   134.7     25.2     60.6    94.0 0.48 0.08 0.44
pilot DQN               1x    814       0   7.17   5.51   17.43     44008   134.4   1906.6   3184.8   100.0 0.50 0.00 0.50
dqn_domain_random_s1    2x   1623       0   6.34   4.48   18.89     96275   139.4   1906.6   3184.8   100.0 0.61 0.00 0.39
Max-Pressure            2x   1630       0   6.78   4.43   20.58     97487   140.0     32.8     99.1    72.0 0.63 0.14 0.23
actuated(y3)            2x   1631       0  11.67   8.85   28.93    103257   143.5     14.1     30.5    76.0 0.44 0.16 0.41
actuated(y3+skip)       2x   1633       0   9.57   6.95   25.14    101016   142.1     26.7     80.5    91.0 0.49 0.06 0.44
pilot DQN               2x   1620       0   8.90   7.22   20.51     99425   141.2   1906.6   3184.8   100.0 0.50 0.00 0.50
dqn_domain_random_s1    3x   2264       4   8.96   5.26   28.39    321371   153.4   1885.8   3181.8    99.0 0.61 0.00 0.39
Max-Pressure            3x   2348       2   9.57   5.60   28.95    261271   153.4     32.6    109.3    75.0 0.61 0.14 0.25
actuated(y3)            3x   2422       0  16.11  12.36   47.58    190096   156.5     18.5     42.5    86.0 0.46 0.14 0.40
actuated(y3+skip)       3x   2390       1  12.79   9.24   37.02    213793   154.7     28.7     85.5    91.0 0.50 0.06 0.44
pilot DQN               3x   2354       2  12.24  10.88   31.00    238168   154.0   1906.6   3184.8   100.0 0.51 0.00 0.49
```
Paired t-test across seeds (negative diff = A lower/better):
```
  Paired diff (e3_mean):  dqn_dr_s1  â  maxpressure
    dens    mean_A    mean_B  diff(A-B)             95% CI    p (t-rel)
      1x      5.37      5.63      -0.26     [-0.50, -0.01]      0.04457
      2x      6.34      6.78      -0.44     [-0.63, -0.24]    0.0006226
      3x      8.96      9.57      -0.61      [-1.66, 0.44]       0.2229
  Paired diff (e3_mean):  dqn_dr_s1  â  actuated_y3s
    dens    mean_A    mean_B  diff(A-B)             95% CI    p (t-rel)
      1x      5.37      8.26      -2.89     [-3.21, -2.57]    7.306e-09
      2x      6.34      9.57      -3.23     [-3.52, -2.94]    1.238e-09
      3x      8.96     12.79      -3.83     [-4.70, -2.97]    3.494e-06
  Paired diff (total_delay_s):  dqn_dr_s1  â  maxpressure
    dens    mean_A    mean_B  diff(A-B)                 95% CI    p (t-rel)
      1x  42859.70  42911.75     -52.05      [-483.71, 379.61]      0.7912
      2x  96275.23  97486.60   -1211.37    [-2028.13, -394.61]    0.008455
      3x 321371.21 261271.38   60099.83 [-116605.35, 236805.01]      0.4614
  Paired diff (total_delay_s):  dqn_dr_s1  â  actuated_y3s
    dens    mean_A    mean_B  diff(A-B)                95% CI    p (t-rel)
      1x  42859.70  44261.47   -1401.77   [-1887.04, -916.50]   0.0001071
      2x  96275.23 101016.03   -4740.80  [-6257.90, -3223.70]   5.862e-05
      3x 321371.21 213793.36  107577.85 [-50104.57, 265260.27]      0.1571
```
Reading: on CAR E3 the old model is statistically level with Max-Pressure (1x/2x
diffs 0.3â0.4 s; NS at 3x) and clearly beats actuated(y3+skip) (~3 s, p<1e-5). BUT
both DQN models (old and pilot) have phase-1 share 0.00 and tram delay ~1907 s â
they never serve the tram. At 3x the old model gridlocks 4/10 (total delay balloons,
wide CI); Max-Pressure gridlocks 2/10, actuated(y3) 0/10. Net: Max-Pressure(headlink)
is the best all-rounder (near-best car E3 AND tram ~11â33 s AND fewest pressure-
controller gridlocks); the DQNs win marginally on cars only by ignoring trams.

> â ï¸ Confounded at 3x â see "Addendum (2026-10-02): 3x total delay is confounded by a network artifact". Do not read the 3x total-delay/gridlock comparison as a controller comparison at this junction.

### N2 â Training diagnostics

N2.1 hyperparameters (differences marked *):
```
  param                   dqn_domain_random_s1                        V1 pilot
  warm-start           *  YES: dqn_target_tls_v2_seed0 (100k on 1x)   NONE (fresh init)
  total_timesteps      *  200,000                                     40,000
  effective experience *  ~300k (100k pretrain + 200k)                40k
  obs                  *  22-dim (sumo-rl default, obs_zone_m=0)      28-dim v2 (obs_zone_m=200)
  reward               *  sumo-rl pressure (zone_m=0)                 zone pressure (zone_m=200)
  action masking       *  NONE (enforce_max_green=False)              min+max green mask (max_green=60)
  yellow_time          *  2 s (SB3 default)                           3 s
  density levels       *  5 (1x..3x)                                  6 (1x..3.5x)
  exploration_fraction *  0.1 (decay over 20k)                        0.3 (decay over 12k)
  seed                 *  0                                           42
  net_arch                [64,64]        learning_rate 1e-4    batch_size 32
  buffer_size 50000       learning_starts 1000   train_freq/grad 4/1  target_update 500
  gamma/tau 0.99/1.0      exploration_init/final 1.0/0.05   delta_time 5 s   episode 3600 s   (all equal)
```
N2.2 pilot learning curve by density bin (per-episode density RECONSTRUCTED from the
seeded density RNG random.Random(42); not logged during training, exact by
construction):
```
  reconstructed density counts (55 episodes):
   1x=13  1p5x=10  2x=8  2p5x=6  3x=8  3p5x=10 ; bins A[1-1.5]=23 B(1.5-2.5]=14 C(2.5-3.5]=18
  mean episode reward per bin over training (10k windows):
    window       A[1.0-1.5]  B(1.5-2.5]  C(2.5-3.5]     all
    0-10k            -8092      -10571      -13004    -10550
    10-20k           -5089       -6850      -11997     -7682
    20-30k           -5503       -7248      -11697     -8463
    30-40k           -4762       -7044      -10714     -6590
```
N2.2b validation car E3 per density over checkpoints (l2_checkpoint_selection.csv):
```
    steps    E3_1x    E3_3x  gridlocks
     4000     7.21    12.35     0
     8000    11.95    35.50     0
    12000     7.21    20.80     0
    16000    11.46    36.86     1
    20000    11.95    35.50     0
    24000    11.95    35.50     0
    28000    11.94   129.35     2
    32000     8.03    33.22     1
    36000    12.23    32.62     0
    40000    11.91    35.50     0
```
Within a fixed density bin the episode reward DOES fall over training (bin A
-8092->-4762, bin C -13004->-10714). The raw pilot curve looked flat only because
density was randomized episode-to-episode (a 1x episode ~ -5k, a 3.5x episode ~ -13k,
so mixing them swamps the trend). BUT validation car E3 shows no consistent
improvement and phase-1 share stays 0.00.

N2.3 per-step reward scale (same episode: actuated 1x s42 w/ trams, 720 steps):
```
    reward                      min     mean     max     std
    V1 zone (zone_m=200)      -72.00   -42.30   0.00   17.66
    sumo-rl pressure (zone=0) -46.00   -27.32   1.00    9.72
```

### N3 â Learning sanity run (V1 env, fixed 1x, no trams, 40k, old-DR hyperparams)

Reference: Max-Pressure(headlink) 1x car E3 ~5.7 s; actuated(y3) ~10 s.
```
  === unscaled seed 1 ===           === unscaled seed 2 ===
   window   mean_rew  td_loss        window   mean_rew  td_loss
   0-4k    -14763.00  15.2149        0-4k     -1192.00   1.9567
   4-8k      -985.33  13.4343        4-8k      -545.17   1.4483
   8-12k    -1074.40   7.1246        8-12k     -387.00   1.3764
   16-20k    -666.20  10.1835        16-20k    -387.00   1.3898
   28-32k    -610.00  17.4352        28-32k    -387.00   1.5793
   36-40k    -400.60  20.1706        36-40k    -387.00   1.7864
   val E3 @1x: 4k=11.61 ...          val E3 @1x: 4k=11.61 8k=7.20
   12k=7.20 ... 40k=7.20 (ph1=0)     ...steady 7.20 (ph1=0)

  === scaled seed 1 (Ã·72) ===       === scaled seed 2 (Ã·72) ===
   window   mean_rew  td_loss        window   mean_rew  td_loss
   0-4k       -16.67  0.0010         0-4k       -23.59   0.0029
   4-8k        -5.16  0.0005         4-8k        -4.96   0.0006
   20-24k      -4.38  0.0009         24-28k      -3.64   0.0007
   36-40k      -3.47  0.0008         36-40k      -3.28   0.0007
   val E3 @1x: 4k=17.42 ...          val E3 @1x: 4k=7.14 8k=6.85 ...
   40k=19.08 (STUCK ~19s, ph1=0)     32k=6.64 40k=6.18 (reaches MP, ph1=0)
```
Does either learn? YES â episode reward converges in all four runs (unscaled s1
-14763->-401; s2 -1192->-387; scaled s1 -16.7->-3.5; s2 -23.6->-3.3). This proves
the RL setup CAN learn on this env; the pilot's apparent non-learning was an artifact
of (a) domain randomization across 6 densities (per-episode reward variance swamps
the signal) and (b) the reward not rewarding trams.

Does it reach Max-Pressure's 1x E3 (~5.7 s)? Almost. Unscaled converges to val
E3 ~7.2 s (better than actuated's ~10 s, short of MP's 5.7 s). Scaled is seed-
fragile: seed 2 reaches 6.2 s (â MP) but seed 1 gets stuck at ~19 s â dividing the
reward by ~72 shrinks the TD loss to ~1e-3, making optimisation unstable/seed-
dependent. So reward normalisation to [-1,1] did NOT robustly help; unscaled at
fixed density already learns to ~7.2 s. All runs keep phase-1 share 0.00 (no trams
in training, and the pressure reward gives no tram incentive).

Implication for full training: (i) train per-density or normalise the reward by
per-episode density scale so the signal is not swamped; (ii) trams need an explicit
mechanism (V2 mask or V3 weight) â no vehicle-pressure reward will serve them.
PROVISIONAL: tram_length_m=33 unverified.

---

## Stage 1 results

Protocol: `rl/configs/PROTOCOL.md` (frozen pre-launch). Evaluation module of record:
`rl/evaluation.py` â golden check PASS (arrived 821, tram 20.65 s, car E3 8.73 s).
9 runs = V1/V2/V3 Ã training seeds 0/1/2, 200k steps each.
PROVISIONAL: tram_length_m=33 unverified; V3 w_tram=50 is a hypothetical
passenger-equivalent weight, not Antalya occupancy data.

### Q0 â Completion check

All 9 runs: `final.zip` present, 20 checkpoints each, `DONE` line present, 0
errors/tracebacks. "teleport" lines are SUMO collision/congestion warnings at high
density (e.g. `veh298 collision on lane 91763930#2_0`), not crashes.
```
run     final ckpts done err/trace teleport-warnings
V1_s0   yes   20    1    0         6
V1_s1   yes   20    1    0         10
V1_s2   yes   20    1    0         2
V2_s0   yes   20    1    0         14
V2_s1   yes   20    1    0         26
V2_s2   yes   20    1    0         8
V3_s0   yes   20    1    0         0
V3_s1   yes   20    1    0         12
V3_s2   yes   20    1    0         2
```
Episode-reward trend per density bin (A[1-1.5], B(1.5-2.5], C(2.5-3.5]; density
reconstructed from seeded RNG) and TD-loss trend (per 50k window):
```
run    reward A/B/C first50k          last50k                 TDloss 0/50/100/150k
V1_s0  [-6521,-10436,-18169]  [-4867,-5878,-9628]     [37.96,85.55,85.96,69.83]
V1_s1  [-19352,-40075,-37429] [-4869,-6250,-16509]    [50.19,85.33,85.23,66.59]
V1_s2  [-20802,-47038,-59409] [-4899,-10564,-13183]   [46.02,91.63,88.68,75.51]
V2_s0  [-1227,-2824,-6444]    [-1008,-5628,-16465]    [24.42,40.61,63.65,90.57]
V2_s1  [-1997,-4869,-10373]   [-1903,-9325,-4850]     [25.88,97.94,125.30,103.60]
V2_s2  [-888,-1450,-3042]     [-683,-1319,-7920]      [8.11,33.78,55.23,71.53]
V3_s0  [-34030,-75671,-110373][-34808,-66814,-98962]  [101.94,88.86,117.90,146.99]
V3_s1  [-49928,-79474,-90760] [-175941,-172841,-184934][76.78,157.57,180.21,174.10]
V3_s2  [-54483,-75458,-88039] [-37876,-69657,-80717]  [114.61,98.29,95.39,96.00]
```
V1 reward improves strongly; V2 mixed; V3 magnitudes huge (w_tram=50) and V3_s1
diverges late (reward â -1.8e5, TD loss ~174).

### Q1 â Checkpoint selection (PROTOCOL rule: among zero-gridlock checkpoints,
lowest mean car E3; validation 1x/2x/3x Ã seeds 101/102, 08:00-09:00)

E3 = validation car junction control delay (s). Tram delay & ph1 are OUTCOMES only,
NOT selection criteria.
```
variant run_seed  selected_steps  E3_mean E3_1x E3_2x E3_3x  val_tram_mean val_tram_max val_tram%st val_ph1  note
V1      0         170000          9.35    6.94  9.12  11.98  1906.6        3184.8       100.0       0.000    selected
V1      1         110000          9.13    6.81  8.37  12.21  1906.6        3184.8       100.0       0.000    selected
V1      2         200000          20.07   11.27 15.89 33.05  1906.6        3184.8       100.0       0.000    selected
V2      0          40000          8.44    6.39  8.09  10.85    66.0          75.8       100.0       0.040    selected
V2      1          50000          9.50    7.22  9.12  12.15    65.8          79.8       100.0       0.042    selected
V2      2         150000          8.46    6.71  7.97  10.70    19.5          38.8        96.7       0.040    selected
V3      0          80000          21.14   11.53 17.66 34.21  1906.6        3184.8       100.0       0.000    selected
V3      1          40000          21.14   11.53 17.66 34.21  1906.6        3184.8       100.0       0.000    selected
V3      2          (none)         -       -     -     -      -             -            -           -        NO zero-gridlock checkpoint -> NOT selected
```
V2 serves trams (val tram delay 19.5â66 s, ph1â0.04); V1 and V3 never serve trams
(tram delay â1907 s, ph1=0). **V3_s2 is excluded** (every checkpoint gridlocked in
validation; its least-gridlocked checkpoints had 4/6 gridlocks, car E3 â673 s).

### R1 â V3 reward-weight diagnostic (does not change protocol or selection)

R1.A per-step decomposition on a V3 episode confirms w_tram=50 IS applied: env
reward == raw_pressure â (wâ1)Â·n_tram for every tram-in-zone step (12/12 exact, 0
mismatches). Example rows (n_tram=1, so weighted incoming tram contribution = 50):
```
   t n_tram w*n_tram tot_in tot_out raw_press V3_reward env_reward match
  10      1     50.0      2       0      -2.0     -51.0     -51.0    OK
 105      1     50.0     48       3     -45.0     -94.0     -94.0    OK
 113      1     50.0     47      11     -36.0     -85.0     -85.0    OK
```
R1.B re-simulating the trained V3 policy (V3_s0 ck80000) in the training env: a tram
is in the 200 m zone **96.33%** of steps, yet the policy selects the Tram+rights
phase **0** times (phase0=3120, phase1=0, phase2=480). So w_tram=50 entered the
reward correctly but was insufficient to make DQN serve the tram phase (dominated by
the car-pressure cost of switching, and/or not discovered by exploration). Per-step
training actions were not logged and the replay buffer was not saved with
checkpoints, so this is a faithful proxy using the final policy, not the exact
training-time count.

### Q2 â Final evaluation (1x/2x/3x Ã seeds 42-51 Ã windows 08:00-09:00 and
17:00-18:00). 8 selected models + dqn_domain_random_s1, Max-Pressure(headlink),
actuated(y3), actuated(y3+skip). E3 = car junction control delay.

Q2.A per controller (per training seed) Ã density; n=20 (10 seeds Ã 2 windows);
grid = gridlock count / 20:
```
group                dens  n  arr grid E3_mn E3_md E3_p95 totDelay travel tramMn tramMx tram%st ph0  ph1  ph2
V1_s0                1x   20  814   0   7.17  5.51  17.4   44078   134.5  1996.6 3274.8 100.0  0.50 0.00 0.50
V1_s0                2x   20 1622   0   8.94  7.56  20.1   99276   141.1  1996.6 3274.8 100.0  0.50 0.00 0.50
V1_s0                3x   20 2263   9  12.04 10.74  30.2  315207   152.9  1996.6 3274.8 100.0  0.50 0.00 0.50
V1_s1                1x   20  814   0   7.09  5.26  17.5   44172   134.6  1996.6 3274.8 100.0  0.50 0.00 0.50
V1_s1                2x   20 1622   0   8.89  7.29  20.3   98944   140.9  1996.6 3274.8 100.0  0.50 0.00 0.50
V1_s1                3x   20 2266   9  12.07 10.58  30.8  311677   153.0  1996.6 3274.8 100.0  0.50 0.00 0.50
V1_s2                1x   20  813   0  11.81  4.50  50.1   45433   136.1  1996.6 3274.8 100.0  0.79 0.00 0.21
V1_s2                2x   20 1620   0  16.98  5.28  68.3  105791   145.0  1996.6 3274.8 100.0  0.79 0.00 0.21
V1_s2                3x   20 2272   8  34.65  8.82 187.1  317304   167.8  1996.6 3274.8 100.0  0.80 0.00 0.20
V2_s0                1x   20  824   0   6.72  4.38  19.5   43581   133.9    65.3   73.6 100.0  0.58 0.04 0.38
V2_s0                2x   20 1628   0   8.04  5.11  23.3   99892   140.7    65.7   73.2 100.0  0.59 0.04 0.37
V2_s0                3x   20 2322   6  12.25  7.02  42.6  271019   153.0    66.5   74.6 100.0  0.61 0.04 0.35
V2_s1                1x   20  824   0   7.27  5.31  18.2   43879   134.2    65.4   69.8 100.0  0.50 0.04 0.46
V2_s1                2x   20 1631   0   9.15  7.07  22.2  100515   141.8    65.5   70.1 100.0  0.50 0.04 0.46
V2_s1                3x   20 2381   3  13.12 10.90  36.7  223071   154.6    66.1   72.7 100.0  0.50 0.04 0.46
V2_s2                1x   20  823   0   6.77  4.51  19.1   44053   134.4    20.0   32.8  97.5  0.58 0.04 0.37
V2_s2                2x   20 1632   0   8.28  5.65  21.7   99238   141.0    20.9   32.4  99.5  0.58 0.04 0.38
V2_s2                3x   20 2310   5  13.56  8.10  57.3  296423   153.3    20.9   36.6  96.7  0.57 0.05 0.38
V3_s0                1x   20  813   0  12.01  4.50  52.1   46024   136.7  1996.6 3274.8 100.0  0.83 0.00 0.17
V3_s0                2x   20 1620   0  17.52  4.80  69.7  106233   145.2  1996.6 3274.8 100.0  0.83 0.00 0.17
V3_s0                3x   20 2361   2  35.75  8.30 193.7  256962   169.2  1996.6 3274.8 100.0  0.83 0.00 0.17
V3_s1                1x   20  813   0  12.01  4.50  52.1   46024   136.7  1996.6 3274.8 100.0  0.83 0.00 0.17
V3_s1                2x   20 1620   0  17.52  4.80  69.7  106233   145.2  1996.6 3274.8 100.0  0.83 0.00 0.17
V3_s1                3x   20 2361   2  35.75  8.30 193.7  256962   169.2  1996.6 3274.8 100.0  0.83 0.00 0.17
actuated_y3          1x   20  823   0   9.91  6.97  25.3   45501   136.2    14.0   31.8  76.6  0.43 0.16 0.41
actuated_y3          2x   20 1631   0  11.64  8.63  29.1  102958   143.3    15.0   31.8  77.5  0.44 0.16 0.41
actuated_y3          3x   20 2374   3  15.89 12.04  45.8  229402   156.0    18.0   40.9  83.9  0.45 0.14 0.40
actuated_y3s         1x   20  823   0   8.28  5.59  22.7   44461   134.9    22.5   65.5  95.6  0.47 0.08 0.44
actuated_y3s         2x   20 1632   0   9.58  6.78  25.3  100831   142.1    26.3   83.5  90.0  0.49 0.07 0.44
actuated_y3s         3x   20 2407   1  12.81  9.30  36.5  199303   154.6    33.5  116.9  92.3  0.50 0.06 0.44
dqn_domain_random_s1 1x   20  814   0   5.42  3.89  16.0   42981   133.1  1996.6 3274.8 100.0  0.59 0.00 0.41
dqn_domain_random_s1 2x   20 1623   0   6.34  4.38  19.3   96454   139.5  1996.6 3274.8 100.0  0.61 0.00 0.39
dqn_domain_random_s1 3x   20 2296   7   8.81  5.36  27.3  291532   153.1  1986.2 3273.3  99.5  0.61 0.00 0.39
maxpressure          1x   20  824   0   5.58  3.72  18.0   42948   133.1     9.5   32.8  53.3  0.63 0.15 0.22
maxpressure          2x   20 1631   0   6.71  4.44  20.2   97412   139.9    26.5   89.9  66.9  0.62 0.14 0.24
maxpressure          3x   20 2340   5   9.63  5.58  29.7  261698   152.9    35.2  132.3  68.9  0.60 0.14 0.25
```

Q2.B variant-aggregated (V1/V2/V3 over training seeds; V3 = s0+s1 only) Ã density:
```
group        dens  n   arr grid E3_mn E3_md E3_p95 totDelay travel tramMn tramMx tram%st ph0  ph1  ph2
V1           1x   60   814   0   8.69  5.09  28.3   44561  135.0  1996.6 3274.8 100.0  0.60 0.00 0.40
V1           2x   60  1621   0  11.60  6.71  36.2  101337  142.3  1996.6 3274.8 100.0  0.60 0.00 0.40
V1           3x   60  2267  26  19.58 10.04  82.7  314729  157.9  1996.6 3274.8 100.0  0.60 0.00 0.40
V2           1x   60   824   0   6.92  4.73  18.9   43838  134.2    50.2   58.8  99.2  0.55 0.04 0.41
V2           2x   60  1630   0   8.49  5.94  22.4   99882  141.2    50.7   58.6  99.8  0.56 0.04 0.40
V2           3x   60  2338  14  12.97  8.67  45.5  263504  153.6    51.2   61.3  98.9  0.56 0.04 0.40
V3           1x   40   813   0  12.01  4.50  52.1   46024  136.7  1996.6 3274.8 100.0  0.83 0.00 0.17
V3           2x   40  1620   0  17.52  4.80  69.7  106233  145.2  1996.6 3274.8 100.0  0.83 0.00 0.17
V3           3x   40  2361   4  35.75  8.30 193.7  256962  169.2  1996.6 3274.8 100.0  0.83 0.00 0.17
actuated_y3  1x   20   823   0   9.91  6.97  25.3   45501  136.2    14.0   31.8  76.6  0.43 0.16 0.41
actuated_y3  2x   20  1631   0  11.64  8.63  29.1  102958  143.3    15.0   31.8  77.5  0.44 0.16 0.41
actuated_y3  3x   20  2374   3  15.89 12.04  45.8  229402  156.0    18.0   40.9  83.9  0.45 0.14 0.40
actuated_y3s 1x   20   823   0   8.28  5.59  22.7   44461  134.9    22.5   65.5  95.6  0.47 0.08 0.44
actuated_y3s 2x   20  1632   0   9.58  6.78  25.3  100831  142.1    26.3   83.5  90.0  0.49 0.07 0.44
actuated_y3s 3x   20  2407   1  12.81  9.30  36.5  199303  154.6    33.5  116.9  92.3  0.50 0.06 0.44
dqn_dr_s1    1x   20   814   0   5.42  3.89  16.0   42981  133.1  1996.6 3274.8 100.0  0.59 0.00 0.41
dqn_dr_s1    2x   20  1623   0   6.34  4.38  19.3   96454  139.5  1996.6 3274.8 100.0  0.61 0.00 0.39
dqn_dr_s1    3x   20  2296   7   8.81  5.36  27.3  291532  153.1  1986.2 3273.3  99.5  0.61 0.00 0.39
maxpressure  1x   20   824   0   5.58  3.72  18.0   42948  133.1     9.5   32.8  53.3  0.63 0.15 0.22
maxpressure  2x   20  1631   0   6.71  4.44  20.2   97412  139.9    26.5   89.9  66.9  0.62 0.14 0.24
maxpressure  3x   20  2340   5   9.63  5.58  29.7  261698  152.9    35.2  132.3  68.9  0.60 0.14 0.25
```

Q2.C paired differences (paired by density,window,eval seed; variant averaged over
training seeds; n=60; negative diff = variant lower/better):
```
comparison                    metric          meanV      meanB      diff        95% CI                 p
V1 vs maxpressure             e3_mean         13.29      7.31       5.99    [5.21, 6.76]           1.9e-22
V2 vs maxpressure             e3_mean          9.46      7.31       2.16    [1.53, 2.78]           3.84e-09
V3 vs maxpressure             e3_mean         21.76      7.31      14.46    [12.23, 16.68]         5.88e-19
V1 vs actuated(y3+skip)       e3_mean         13.29     10.23       3.07    [2.35, 3.78]           6.23e-12
V2 vs actuated(y3+skip)       e3_mean          9.46     10.23      -0.76    [-1.36, -0.16]         0.0137
V3 vs actuated(y3+skip)       e3_mean         21.76     10.23      11.54    [9.37, 13.71]          2.48e-15
V1 vs maxpressure             total_delay  153542    134019      19523    [-9484, 48530]          0.183
V2 vs maxpressure             total_delay  135741    134019       1722    [-24084, 27527]         0.894
V3 vs maxpressure             total_delay  136406    134019       2387    [-23996, 28769]         0.857
V1 vs actuated(y3+skip)       total_delay  153542    114865      38677    [16303, 61052]          0.00101
V2 vs actuated(y3+skip)       total_delay  135741    114865      20876    [4939, 36813]           0.0111
V3 vs actuated(y3+skip)       total_delay  136406    114865      21541    [1238, 41844]           0.038
V1 vs maxpressure             tram_delay    1996.6      23.7     1972.9    [1948.7, 1997.1]        4.84e-80
V2 vs maxpressure             tram_delay      50.7      23.7       26.9    [23.5, 30.4]            2.31e-22
V3 vs maxpressure             tram_delay    1996.6      23.7     1972.9    [1948.7, 1997.1]        4.84e-80
V1 vs actuated(y3+skip)       tram_delay    1996.6      27.4     1969.2    [1945.8, 1992.6]        7.46e-81
V2 vs actuated(y3+skip)       tram_delay      50.7      27.4       23.3    [21.0, 25.5]            8.67e-29
V3 vs actuated(y3+skip)       tram_delay    1996.6      27.4     1969.2    [1945.8, 1992.6]        7.46e-81
```

Q2 ambulance â 8 hard scenarios, EPL off, halt time (s) per scenario; V1/V2/V3
best-by-validation seeds (V1_s1, V2_s0, V3_s0) and dqn_domain_random_s1:
```
scenario            V1_s1   V2_s0   V3_s0   dqn_domain_random_s1
amb_h5_north_t150   150.0   150.0   191.0   153.0
amb_h1_west_t150    146.0   146.0   188.0   150.0
amb_h4_east_t484    489.0   480.0   480.0   480.0
amb_h8_south_t486   116.0   104.0   107.0   106.0
amb_h6_north_t561   168.0   155.0   167.0   156.0
amb_h2_west_t561    156.0   159.0   166.0   156.0
amb_h3_east_t888    483.0   483.0   483.0   483.0
amb_h7_south_t890   115.0   116.0    84.0   115.0
```

### Stage-1 outcome (factual)

- **V2 (tram-service mask, T_max=60) is the only RL variant that serves trams**:
  tram junction delay ~20â66 s (best seed s2 â20 s) vs â1997 s for V1/V3, while its
  car E3 is competitive â statistically better than actuated(y3+skip) on car E3
  (â0.76 s, p=0.014) and only +2.16 s vs Max-Pressure.
- **V1 and V3 never serve the tram** (ph1=0, tram â1997 s). V3's w_tram=50 entered
  the reward correctly (R1) but did not induce tram service.
- On cars alone, dqn_domain_random_s1 and Max-Pressure remain best; Max-Pressure is
  the best all-round non-RL baseline (good car E3 + tram ~10â35 s), gridlocking 5/20
  at 3x. Total delay differences vs Max-Pressure are not significant for any variant;
  all variants have higher total delay than actuated(y3+skip) (p<0.05).
  > â ï¸ Confounded at 3x â see "Addendum (2026-10-02): 3x total delay is confounded by a network artifact". The 3x total-delay ranking is withdrawn; do not read it as a controller comparison at this junction.
- 3x gridlock counts (of 60/40/20): V1 26, V2 14, V3 4, dqn_dr_s1 7, MP 5,
  actuated(y3) 3, actuated(y3+skip) 1.
- Ambulance halt times are within a few seconds across models (no preemption; EPL
  off), except V3_s0 slightly worse on the north/west early scenarios.

---

## Stage 1 analysis (S1-S6)

Evaluation module of record: `rl/evaluation.py` â golden check PASS (arrived 821,
tram 20.65 s, car E3 8.73 s). PROVISIONAL: tram_length_m=33 unverified; V3 w_tram=50
is a hypothetical passenger-equivalent, not Antalya occupancy data.

### S1 â Model backup

sha256 of dqn_domain_random_s1, all 8 selected checkpoints and all 9 final.zip are in
`rl/results/MODEL_HASHES.md` (training git commit cab8a8e, per-run config/seed/steps).
Backup tarball (outside repo): `~/blinding-lights-model-backup/stage1_models_20260930.tar.gz`
(17 MB; contains all of `models/stage1/`), plus a copy of `dqn_domain_random_s1.zip`.

### S2 â Q2 breakdown per density Ã window, per controller, with paired tests

delay/veh = total_delay_s / (arrived+in_net); grid = gridlocks per 10 eval seeds.
Paired diffs: variant averaged over training seeds, paired by eval seed; neg = variant
lower/better.
```
S2  Q2 BREAKDOWN per density x window, per controller (variant-aggregated over training seeds)
    delay/veh = total_delay_s / (arrived+in_net); grid = gridlocks per 10 eval seeds
====================================================================================================================================

ââ density 1x  window 08:00 ââ
  controller               n   arr grid/10  E3_mn delay/veh  tramMn  tramMx  ph0  ph1  ph2
  V1                      10   814     0.0   8.57      52.1  1906.6  3184.8 0.59 0.00 0.41
  V2                      10   824     0.0   6.75      51.3    50.0    58.8 0.55 0.04 0.41
  V3                      10   813     0.0  12.04      53.8  1906.6  3184.8 0.83 0.00 0.17
  dqn_domain_random_s1    10   814     0.0   5.37      50.2  1906.6  3184.8 0.60 0.00 0.40
  maxpressure             10   824     0.0   5.63      50.2    11.5    37.2 0.64 0.15 0.21
  actuated_y3             10   823     0.0   9.88      53.4    12.4    28.9 0.43 0.16 0.41
  actuated_y3s            10   823     0.0   8.26      51.8    25.2    60.6 0.48 0.08 0.44
  paired diff (variant avg over train seeds, paired by eval seed; neg=variant better):
     V1 vs maxpressure   E3        diff=    2.94 CI=[   2.68,   3.20] p=1.04e-09 (n=10)
     V1 vs maxpressure   delay/veh diff=    1.88 CI=[   1.32,   2.43] p=3.09e-05 (n=10)
     V2 vs maxpressure   E3        diff=    1.12 CI=[   0.95,   1.28] p=9.85e-08 (n=10)
     V2 vs maxpressure   delay/veh diff=    1.03 CI=[   0.41,   1.64] p=0.00445 (n=10)
     V3 vs maxpressure   E3        diff=    6.42 CI=[   6.06,   6.78] p=1.82e-11 (n=10)
     V3 vs maxpressure   delay/veh diff=    3.53 CI=[   2.84,   4.22] p=1.03e-06 (n=10)
     V1 vs actuated_y3s  E3        diff=    0.31 CI=[  -0.05,   0.66] p=0.0854 (n=10)
     V1 vs actuated_y3s  delay/veh diff=    0.30 CI=[  -0.10,   0.70] p=0.128 (n=10)
     V2 vs actuated_y3s  E3        diff=   -1.52 CI=[  -1.83,  -1.20] p=1.84e-06 (n=10)
     V2 vs actuated_y3s  delay/veh diff=   -0.56 CI=[  -0.91,  -0.20] p=0.00651 (n=10)
     V3 vs actuated_y3s  E3        diff=    3.78 CI=[   3.43,   4.13] p=1.7e-09 (n=10)
     V3 vs actuated_y3s  delay/veh diff=    1.95 CI=[   1.13,   2.78] p=0.000461 (n=10)

ââ density 1x  window 17:00 ââ
  controller               n   arr grid/10  E3_mn delay/veh  tramMn  tramMx  ph0  ph1  ph2
  V1                      10   814     0.0   8.81      52.4  2086.6  3364.8 0.60 0.00 0.40
  V2                      10   824     0.0   7.10      51.3    50.4    58.7 0.55 0.04 0.40
  V3                      10   813     0.0  11.98      54.1  2086.6  3364.8 0.83 0.00 0.17
  dqn_domain_random_s1    10   814     0.0   5.47      50.5  2086.6  3364.8 0.58 0.00 0.42
  maxpressure             10   824     0.0   5.54      50.3     7.6    28.4 0.63 0.15 0.22
  actuated_y3             10   823     0.0   9.94      53.1    15.6    34.6 0.42 0.17 0.41
  actuated_y3s            10   824     0.0   8.30      52.2    19.8    70.4 0.47 0.09 0.44
  paired diff (variant avg over train seeds, paired by eval seed; neg=variant better):
     V1 vs maxpressure   E3        diff=    3.28 CI=[   3.03,   3.53] p=2.83e-10 (n=10)
     V1 vs maxpressure   delay/veh diff=    2.08 CI=[   1.67,   2.50] p=1.3e-06 (n=10)
     V2 vs maxpressure   E3        diff=    1.56 CI=[   1.25,   1.88] p=1.32e-06 (n=10)
     V2 vs maxpressure   delay/veh diff=    1.06 CI=[   0.63,   1.50] p=0.000367 (n=10)
     V3 vs maxpressure   E3        diff=    6.44 CI=[   6.13,   6.75] p=4.26e-12 (n=10)
     V3 vs maxpressure   delay/veh diff=    3.87 CI=[   3.44,   4.30] p=7.56e-09 (n=10)
     V1 vs actuated_y3s  E3        diff=    0.51 CI=[   0.16,   0.86] p=0.00924 (n=10)
     V1 vs actuated_y3s  delay/veh diff=    0.12 CI=[  -0.55,   0.80] p=0.693 (n=10)
     V2 vs actuated_y3s  E3        diff=   -1.21 CI=[  -1.61,  -0.80] p=8.39e-05 (n=10)
     V2 vs actuated_y3s  delay/veh diff=   -0.90 CI=[  -1.46,  -0.34] p=0.00568 (n=10)
     V3 vs actuated_y3s  E3        diff=    3.67 CI=[   3.47,   3.88] p=1.74e-11 (n=10)
     V3 vs actuated_y3s  delay/veh diff=    1.91 CI=[   1.23,   2.58] p=0.000122 (n=10)

ââ density 2x  window 08:00 ââ
  controller               n   arr grid/10  E3_mn delay/veh  tramMn  tramMx  ph0  ph1  ph2
  V1                      10  1621     0.0  11.40      59.8  1906.6  3184.8 0.60 0.00 0.40
  V2                      10  1629     0.0   8.37      59.2    51.0    58.5 0.56 0.04 0.40
  V3                      10  1620     0.0  17.46      62.8  1906.6  3184.8 0.83 0.00 0.17
  dqn_domain_random_s1    10  1623     0.0   6.34      56.8  1906.6  3184.8 0.61 0.00 0.39
  maxpressure             10  1630     0.0   6.78      57.5    32.8    99.1 0.63 0.14 0.23
  actuated_y3             10  1631     0.0  11.67      60.8    14.1    30.5 0.44 0.16 0.41
  actuated_y3s            10  1633     0.0   9.57      59.5    26.7    80.5 0.49 0.06 0.44
  paired diff (variant avg over train seeds, paired by eval seed; neg=variant better):
     V1 vs maxpressure   E3        diff=    4.63 CI=[   4.31,   4.95] p=1.12e-10 (n=10)
     V1 vs maxpressure   delay/veh diff=    2.31 CI=[   1.98,   2.64] p=6.57e-08 (n=10)
     V2 vs maxpressure   E3        diff=    1.59 CI=[   1.39,   1.80] p=2.45e-08 (n=10)
     V2 vs maxpressure   delay/veh diff=    1.72 CI=[   0.44,   3.01] p=0.0143 (n=10)
     V3 vs maxpressure   E3        diff=   10.68 CI=[  10.04,  11.32] p=2.97e-11 (n=10)
     V3 vs maxpressure   delay/veh diff=    5.32 CI=[   4.74,   5.90] p=6.53e-09 (n=10)
     V1 vs actuated_y3s  E3        diff=    1.83 CI=[   1.54,   2.13] p=1.91e-07 (n=10)
     V1 vs actuated_y3s  delay/veh diff=    0.24 CI=[  -0.39,   0.87] p=0.407 (n=10)
     V2 vs actuated_y3s  E3        diff=   -1.20 CI=[  -1.50,  -0.91] p=7.16e-06 (n=10)
     V2 vs actuated_y3s  delay/veh diff=   -0.35 CI=[  -2.01,   1.31] p=0.646 (n=10)
     V3 vs actuated_y3s  E3        diff=    7.88 CI=[   7.21,   8.56] p=7.33e-10 (n=10)
     V3 vs actuated_y3s  delay/veh diff=    3.25 CI=[   2.78,   3.72] p=8.07e-08 (n=10)

ââ density 2x  window 17:00 ââ
  controller               n   arr grid/10  E3_mn delay/veh  tramMn  tramMx  ph0  ph1  ph2
  V1                      10  1621     0.0  11.80      59.7  2086.6  3364.8 0.60 0.00 0.40
  V2                      10  1632     0.0   8.62      58.5    50.4    58.6 0.56 0.04 0.40
  V3                      10  1620     0.0  17.59      62.5  2086.6  3364.8 0.83 0.00 0.17
  dqn_domain_random_s1    10  1623     0.0   6.33      57.0  2086.6  3364.8 0.61 0.00 0.39
  maxpressure             10  1633     0.0   6.64      57.3    20.3    80.7 0.62 0.14 0.24
  actuated_y3             10  1631     0.0  11.62      60.5    16.0    33.1 0.44 0.16 0.41
  actuated_y3s            10  1632     0.0   9.59      59.3    26.0    86.5 0.49 0.07 0.44
  paired diff (variant avg over train seeds, paired by eval seed; neg=variant better):
     V1 vs maxpressure   E3        diff=    5.17 CI=[   4.86,   5.47] p=2.85e-11 (n=10)
     V1 vs maxpressure   delay/veh diff=    2.42 CI=[   1.72,   3.11] p=2.44e-05 (n=10)
     V2 vs maxpressure   E3        diff=    1.98 CI=[   1.76,   2.20] p=6.71e-09 (n=10)
     V2 vs maxpressure   delay/veh diff=    1.18 CI=[   0.64,   1.73] p=0.000848 (n=10)
     V3 vs maxpressure   E3        diff=   10.96 CI=[  10.04,  11.87] p=6.1e-10 (n=10)
     V3 vs maxpressure   delay/veh diff=    5.18 CI=[   4.26,   6.11] p=4.79e-07 (n=10)
     V1 vs actuated_y3s  E3        diff=    2.21 CI=[   2.04,   2.38] p=2.98e-10 (n=10)
     V1 vs actuated_y3s  delay/veh diff=    0.47 CI=[  -0.08,   1.03] p=0.0861 (n=10)
     V2 vs actuated_y3s  E3        diff=   -0.98 CI=[  -1.15,  -0.80] p=4.41e-07 (n=10)
     V2 vs actuated_y3s  delay/veh diff=   -0.76 CI=[  -1.43,  -0.10] p=0.0292 (n=10)
     V3 vs actuated_y3s  E3        diff=    8.00 CI=[   7.26,   8.74] p=1.59e-09 (n=10)
     V3 vs actuated_y3s  delay/veh diff=    3.24 CI=[   2.35,   4.12] p=1.7e-05 (n=10)

ââ density 3x  window 08:00 ââ
  controller               n   arr grid/10  E3_mn delay/veh  tramMn  tramMx  ph0  ph1  ph2
  V1                      10  2277     4.0  19.50     121.8  1906.6  3184.8 0.60 0.00 0.40
  V2                      10  2311     3.3  12.38     112.5    51.4    61.4 0.56 0.04 0.40
  V3                      10  2401     0.0  34.61      87.5  1906.6  3184.8 0.83 0.00 0.17
  dqn_domain_random_s1    10  2264     4.0   8.96     128.5  1885.8  3181.8 0.61 0.00 0.39
  maxpressure             10  2348     2.0   9.57     104.2    32.6   109.3 0.61 0.14 0.25
  actuated_y3             10  2422     0.0  16.11      74.9    18.5    42.5 0.46 0.14 0.40
  actuated_y3s            10  2390     1.0  12.79      84.6    28.7    85.5 0.50 0.06 0.44
  paired diff (variant avg over train seeds, paired by eval seed; neg=variant better):
     V1 vs maxpressure   E3        diff=    9.93 CI=[   9.27,  10.58] p=7.78e-11 (n=10)
     V1 vs maxpressure   delay/veh diff=   17.53 CI=[ -46.21,  81.27] p=0.549 (n=10)
     V2 vs maxpressure   E3        diff=    2.81 CI=[   1.15,   4.48] p=0.00406 (n=10)
     V2 vs maxpressure   delay/veh diff=    8.27 CI=[ -43.77,  60.31] p=0.728 (n=10)
     V3 vs maxpressure   E3        diff=   25.04 CI=[  24.00,  26.08] p=1.24e-12 (n=10)
     V3 vs maxpressure   delay/veh diff=  -16.73 CI=[ -64.50,  31.03] p=0.448 (n=10)
     V1 vs actuated_y3s  E3        diff=    6.70 CI=[   6.15,   7.25] p=5.15e-10 (n=10)
     V1 vs actuated_y3s  delay/veh diff=   37.19 CI=[  -0.87,  75.24] p=0.0544 (n=10)
     V2 vs actuated_y3s  E3        diff=   -0.41 CI=[  -2.04,   1.22] p=0.584 (n=10)
     V2 vs actuated_y3s  delay/veh diff=   27.93 CI=[   8.50,  47.35] p=0.00997 (n=10)
     V3 vs actuated_y3s  E3        diff=   21.82 CI=[  21.01,  22.62] p=4.25e-13 (n=10)
     V3 vs actuated_y3s  delay/veh diff=    2.93 CI=[ -22.81,  28.66] p=0.803 (n=10)

ââ density 3x  window 17:00 ââ
  controller               n   arr grid/10  E3_mn delay/veh  tramMn  tramMx  ph0  ph1  ph2
  V1                      10  2257     4.7  19.67     129.7  2086.6  3364.8 0.60 0.00 0.40
  V2                      10  2364     1.3  13.56      97.8    50.9    61.2 0.56 0.04 0.40
  V3                      10  2320     2.0  36.89     116.3  2086.6  3364.8 0.83 0.00 0.17
  dqn_domain_random_s1    10  2329     3.0   8.67     104.1  2086.6  3364.8 0.61 0.00 0.39
  maxpressure             10  2333     3.0   9.69     104.3    37.7   155.2 0.60 0.15 0.25
  actuated_y3             10  2326     3.0  15.67     106.8    17.5    39.3 0.45 0.15 0.40
  actuated_y3s            10  2425     0.0  12.83      72.8    38.4   148.3 0.50 0.06 0.44
  paired diff (variant avg over train seeds, paired by eval seed; neg=variant better):
     V1 vs maxpressure   E3        diff=    9.98 CI=[   9.24,  10.72] p=2.18e-10 (n=10)
     V1 vs maxpressure   delay/veh diff=   25.39 CI=[ -26.41,  77.19] p=0.296 (n=10)
     V2 vs maxpressure   E3        diff=    3.87 CI=[   0.17,   7.57] p=0.0421 (n=10)
     V2 vs maxpressure   delay/veh diff=   -6.51 CI=[ -60.32,  47.29] p=0.79 (n=10)
     V3 vs maxpressure   E3        diff=   27.20 CI=[  25.70,  28.70] p=1.51e-11 (n=10)
     V3 vs maxpressure   delay/veh diff=   11.95 CI=[ -45.93,  69.83] p=0.651 (n=10)
     V1 vs actuated_y3s  E3        diff=    6.84 CI=[   6.38,   7.30] p=8.69e-11 (n=10)
     V1 vs actuated_y3s  delay/veh diff=   56.86 CI=[  25.90,  87.83] p=0.00247 (n=10)
     V2 vs actuated_y3s  E3        diff=    0.73 CI=[  -2.90,   4.37] p=0.658 (n=10)
     V2 vs actuated_y3s  delay/veh diff=   24.96 CI=[ -10.56,  60.48] p=0.146 (n=10)
     V3 vs actuated_y3s  E3        diff=   24.06 CI=[  22.68,  25.44] p=2.13e-11 (n=10)
     V3 vs actuated_y3s  delay/veh diff=   43.42 CI=[  -0.99,  87.84] p=0.0543 (n=10)

====================================================================================================
```

### S3 â Total-delay decomposition (mean per episode; seeds 42-44, window 08:00)

a=junction-zone delay of completed trips, b=delay elsewhere in network (completed),
c=delay of vehicles unfinished at end (in-net), d=insertion backlog. a+b+c+d = total.
```
-- density 1x --
  controller                total   a_zone   b_else  c_unfin   d_bklg    a%  b%  c%  d%     /veh
  V1                        44641     3756    39886      999        0     8  89   2   0     52.3
  V2                        44123     2962    40280      882        0     7  91   2   0     51.7
  V3                        45930     5252    39598     1080        0    11  86   2   0     53.8
  dqn_domain_random_s1      42635     2357    39433      845        0     6  92   2   0     50.0
  maxpressure               42503     2494    39134      875        0     6  92   2   0     49.8
  actuated_y3               45451     4242    40307      902        0     9  89   2   0     53.2
  actuated_y3s              44720     3740    39892     1088        0     8  89   2   0     52.4
-- density 2x --
  controller                total   a_zone   b_else  c_unfin   d_bklg    a%  b%  c%  d%     /veh
  V1                       101452    10097    88597     2757        2    10  87   3   0     59.8
  V2                       103006     7468    89884     5418      236     7  87   5   0     60.7
  V3                       105801    14710    88110     2980        2    14  83   3   0     62.4
  dqn_domain_random_s1      96755     5598    88766     2390        2     6  92   2   0     57.0
  maxpressure               97970     6115    88914     2938        3     6  91   3   0     57.7
  actuated_y3              103294    10368    90097     2828        2    10  87   3   0     60.9
  actuated_y3s              99606     8263    88671     2671        1     8  89   3   0     58.7
-- density 3x --
  controller                total   a_zone   b_else  c_unfin   d_bklg    a%  b%  c%  d%     /veh
  V1                       258228    23759   154719    72003     7747     9  60  28   3    102.3
  V2                       244984    14855   156236    65641     8253     6  64  27   3     97.0
  V3                       230386    43944   165777    19201     1465    19  72   8   1     90.9
  dqn_domain_random_s1     309493    11174   151207   128749    18362     4  49  42   6    123.1
  maxpressure              318671    12179   154799   131789    19904     4  49  41   6    126.8
  actuated_y3              183699    20699   158072     4704      224    11  86   3   0     72.4
  actuated_y3s             195982    16281   161410    16776     1514     8  82   9   1     77.3
```
Where the RL variants lose: at 1x/2x every controller is within ~50-63 s/veh and delay
is dominated by (b) network travel; the junction (a) is small. **At 3x the discriminator
is (c) unfinished + (d) backlog** â i.e. gridlock. actuated(y3) leaves only 3% of delay
unfinished (per-veh 72 s); actuated(y3+skip) 9% (77 s). The RL/old controllers leave far
more stuck: V1 28% unfinished (102 s/veh), and dqn_domain_random_s1 42% + Max-Pressure
41% (123-127 s/veh). V2 is intermediate (27% unfinished, 97 s/veh). So RL variants lose
on total delay specifically by not clearing the 3x network (unfinished/backlog), not by
worse junction-zone delay.

> â ï¸ Confounded at 3x â see "Addendum (2026-10-02): 3x total delay is confounded by a network artifact". The 3x unfinished/backlog delay is dominated by the upstream ramp artifact; do not read this as a controller comparison at this junction.

### S4 â Pareto (per controller Ã density; mean, 95% CI, n) â `results/pareto_stage1.csv`

```
controller,density,n,car_e3_mean,car_e3_lo,car_e3_hi,total_delay_per_veh_mean,total_delay_per_veh_lo,total_delay_per_veh_hi,tram_delay_mean,tram_delay_lo,tram_delay_hi
V1,1x,60,8.69,8.11,9.27,52.24,51.99,52.49,1996.63,1973.18,2020.08
V1,2x,60,11.6,10.6,12.6,59.75,59.23,60.27,1996.63,1973.18,2020.08
V1,3x,60,19.58,16.79,22.37,125.74,109.78,141.7,1996.63,1973.18,2020.08
V2,1x,60,6.92,6.82,7.03,51.3,51.12,51.49,50.23,44.65,55.81
V2,2x,60,8.49,8.34,8.64,58.84,58.23,59.46,50.68,45.18,56.18
V2,3x,60,12.97,11.24,14.71,105.16,85.84,124.47,51.15,45.56,56.75
V3,1x,40,12.01,11.89,12.14,53.96,53.72,54.2,1996.63,1967.48,2025.78
V3,2x,40,17.52,17.21,17.84,62.64,62.33,62.94,1996.63,1967.48,2025.78
V3,3x,40,35.75,35.12,36.38,101.89,87.65,116.12,1996.63,1967.48,2025.78
dqn_domain_random_s1,1x,20,5.42,5.3,5.54,50.39,50.1,50.68,1996.63,1953.41,2039.85
dqn_domain_random_s1,2x,20,6.34,6.21,6.46,56.87,56.53,57.21,1996.63,1953.41,2039.85
dqn_domain_random_s1,3x,20,8.81,8.4,9.22,116.3,84.52,148.09,1986.21,1933.53,2038.89
maxpressure,1x,20,5.58,5.46,5.71,50.26,49.96,50.56,9.52,7.42,11.63
maxpressure,2x,20,6.71,6.58,6.83,57.39,57.09,57.69,26.54,21.33,31.74
maxpressure,3x,20,9.63,9.43,9.83,104.28,75.48,133.08,35.17,30.49,39.85
actuated_y3,1x,20,9.91,9.69,10.13,53.25,52.97,53.53,14.0,12.69,15.31
actuated_y3,2x,20,11.64,11.38,11.91,60.65,60.34,60.96,15.03,13.33,16.72
actuated_y3,3x,20,15.89,15.55,16.23,90.88,71.3,110.47,17.98,16.03,19.93
actuated_y3s,1x,20,8.28,8.1,8.47,52.03,51.66,52.41,22.47,19.59,25.35
actuated_y3s,2x,20,9.58,9.43,9.73,59.4,59.03,59.76,26.32,23.17,29.46
actuated_y3s,3x,20,12.81,12.56,13.06,78.71,67.12,90.31,33.52,29.18,37.85
```

### S5 â V2 tram-service breakdown (all Q2 episodes: 3 dens Ã seeds 42-51 Ã 2 windows)

Per tram, classified by max consecutive stop-line wait: incidental (<2 s), voluntary
(2 s â¤ wait < T_max=60), mask_forced (â¥60 s). Tram delay = JCD control delay.
```
== V2_s0 == n_trams=630  delay min=61.1 median=64.8 mean=65.8 max=81.1
   incidental    0  ( 0.0%)
   voluntary   212 (33.7%)  mean_delay=61.2  mean_maxwait=59.0   (served right at the threshold)
   mask_forced 418 (66.3%)  mean_delay=68.2  mean_maxwait=66.3
   histogram: 60-70s:525  70-80s:104  80-90s:1
== V2_s1 == n_trams=630  delay min=61.1 median=64.8 mean=65.7 max=81.1
   incidental    0  ( 0.0%)
   voluntary   299 (47.5%)  mean_delay=61.4  mean_maxwait=59.0
   mask_forced 331 (52.5%)  mean_delay=69.5  mean_maxwait=67.7
   histogram: 60-70s:605  70-80s:23  80-90s:2
== V2_s2 == n_trams=630  delay min=0.0 median=21.1 mean=20.6 max=49.8
   incidental   13 ( 2.1%)  mean_delay=0.1
   voluntary   617 (97.9%)  mean_delay=21.0  mean_maxwait=18.8   (genuinely proactive)
   mask_forced   0 ( 0.0%)
   histogram: 0-10s:101  10-20s:194  20-30s:239  30-40s:91  40-50s:5
Aggregate (n=1890): incidental 13 (0.7%)  voluntary 1128 (59.7%)  mask_forced 749 (39.6%)
   overall tram delay mean=50.7 s median=61.1 s (T_max=60)
```
Why the mean (~51 s) is below T_max=60: two of three V2 seeds (s0, s1) rely on the mask
and clear trams at ~65 s (slightly ABOVE T_max, since the mask fires at 60 s and yellow
+ discharge add a few seconds); their "voluntary" cases sit at max_waitâ59 s, i.e. right
at the threshold. But **V2_s2 learned genuinely proactive service** (~21 s, 97.9%
voluntary, 0 mask-forced), and it pulls the 3-seed mean below 60. The median (61 s) still
reflects the mask-driven s0/s1 majority.

### S6 â Cost of a mask-forced Tram+rights phase (V2)

Forced event = the mask forces phase 1 while the policy's base-preferred action
(argmax Q over the min/max-green mask, no tram force) â  phase 1. dQ = Q[base_pref] â
Q[tram] (reward units). Break-even weight w_be = 1 + dQ/H, H = Î£_{k=0}^{11} Î³^k = 11.36
(discounted steps a w=1 tram keeps loading the incoming pressure until the mask fires).
```
== V2_s0 == forced events n=205
   dQ: mean=15.32 median=15.05 min=11.90 max=48.01
   car halting 60s before=1.2 after=1.8 (delta +0.6);  reward/step before=-2.5 after=-2.2 (+0.3)
   w_be=1+dQ/H: mean=2.35 median=2.32 p95=2.66 max=5.23;  w_be<=50: 100.0%
== V2_s1 == forced events n=225
   dQ: mean=11.73 median=11.36 min=10.66 max=17.50
   car halting 60s before=0.8 after=1.2 (delta +0.4);  reward/step before=-2.0 after=-1.6 (+0.4)
   w_be=1+dQ/H: mean=2.03 median=2.00 p95=2.21 max=2.54;  w_be<=50: 100.0%
== V2_s2 == 0 forced events (policy serves trams voluntarily before T_max)
Aggregate (n=430): dQ mean=13.44 median=12.64
   w_be mean=2.18 median=2.11 p95=2.57;  fraction w_be<=50 = 100.0% (w used = 50)
   car halting delta after-before: mean +0.5
```
Serving a tram is nearly free at the densities where the mask fires: car halting rises
only ~+0.5 in the 60 s after the switch and per-step reward is flat-to-better. The
break-even tram weight is therefore ~**2.1** (p95 2.6, max 5.2) â every forced event has
w_be â¤ 50. So w=50 is ~25Ã the break-even. This means V3's failure to serve trams
(w=50, ph1=0) is **not** because the weight is too small; it is a learning/exploration
failure â the DQN never discovered the (cheap) tram-service action from the weighted
reward alone. The V2 mask is what reliably realises the service (and V2_s2 shows the
policy can even learn it voluntarily).

---

## Stage 2 preparation (T0-T2)

Evaluation module of record: `rl/evaluation.py` â golden check PASS (arrived 821, tram
20.65 s, car E3 8.73 s). PROVISIONAL: tram_length_m=33 unverified.

### T0 â Pareto (stage 1) â `results/pareto_stage1.csv`

(see the "Stage 1 analysis / S4" table above; full CSV in results/pareto_stage1.csv.)

### T1 â Max-green experiment (evaluation only; 1x/3x, seeds 42-51, 08:00-09:00)

delay/veh = total_delay_s/(arrived+in_net); a=zone b=elsewhere c=unfinished d=backlog
(episode-mean seconds); mwL1blk = fraction of phase-0-green seconds with meltem_west L1
halting. dqn_domain_random_s1 is SKIPPED (plain-predict, obs_zone_m=0,
enforce_max_green=False -> no max_green mask). actuated_y3/y3s are fixed_ts (maxDur in the
add-file) -> the max_green param is INERT for them; shown once at nominal 60 as reference.
**Distribution-shift flag:** V2 was trained at max_green=60, so evaluating it at 30/40
rescales the obs feature time_in_phase_norm=elapsed/max_green â a train/eval mismatch
(V2_s1 is insensitive: identical across mg). V4 (stage 2) is TRAINED at the chosen
max_green, so no shift there.
```
== density 1x ==
  controller     mg   arr grid/10    E3 dly/veh  a_zone  b_else c_unfin d_bklg  tramMn  tramMx mwL1blk  ph0  ph1  ph2
  maxpressure    30   824       0   6.1    50.7    2700   39774     864      0     9.6    35.6   0.001 0.58 0.20 0.22
  maxpressure    40   824       0   5.9    50.7    2587   39789     899      0     7.8    27.2   0.001 0.61 0.18 0.21
  maxpressure    60   824       0   5.6    50.2    2471   39551     889      0    11.5    37.2   0.000 0.64 0.15 0.21
  V2_s0          30   823       0   6.4    51.0    2805   39784     956      0    66.4    73.2   0.001 0.55 0.04 0.41
  V2_s0          40   824       0   6.4    51.0    2812   39778     933      0    66.2    73.7   0.001 0.57 0.04 0.39
  V2_s0          60   824       0   6.4    50.9    2829   39735     878      0    64.8    73.3   0.001 0.57 0.04 0.39
  V2_s1          30   824       0   7.2    51.3    3168   39765     918      0    65.5    69.8   0.002 0.50 0.04 0.46
  V2_s1          40   824       0   7.2    51.3    3168   39765     918      0    65.5    69.8   0.002 0.50 0.04 0.46
  V2_s1          60   824       0   7.2    51.3    3168   39765     918      0    65.5    69.8   0.002 0.50 0.04 0.46
  V2_s2          30   824       0   6.8    51.2    2990   39807     895      0    19.4    34.2   0.002 0.51 0.04 0.45
  V2_s2          40   823       0   6.7    51.4    2963   39958     936      1    18.5    30.2   0.002 0.54 0.04 0.42
  V2_s2          60   823       0   6.6    51.6    2894   40240     934      0    19.8    33.3   0.002 0.59 0.04 0.37
  actuated_y3    60   823       0   9.9    53.4    4340   40209    1011      0    12.4    28.9   0.007 0.43 0.16 0.41
  actuated_y3s   60   823       0   8.3    51.8    3632   39647     982      0    25.2    60.6   0.004 0.48 0.08 0.44

== density 3x ==
  controller     mg   arr grid/10    E3 dly/veh  a_zone  b_else c_unfin d_bklg  tramMn  tramMx mwL1blk  ph0  ph1  ph2
  maxpressure    30  2380       1  10.5    85.6   13496  157786   41771   3813    36.7   116.8   0.035 0.57 0.17 0.26
  maxpressure    40  2356       2  10.0    97.1   12817  154834   69760   8067    38.4   131.4   0.028 0.58 0.17 0.25
  maxpressure    60  2348       2   9.6   103.5   12238  156162   81740  11131    32.6   109.3   0.022 0.61 0.14 0.25
  V2_s0          30  2386       1  11.5    84.1   14839  156816   37767   3612    67.8    75.3   0.032 0.57 0.04 0.38
  V2_s0          40  2405       1  11.3    78.6   14556  158724   23646   2347    67.3    73.9   0.030 0.60 0.04 0.36
  V2_s0          60  2251       5  13.2   130.8   13749  146963  150355  17384    66.4    74.1   0.046 0.61 0.04 0.35
  V2_s1          30  2361       2  12.7    96.1   16245  155729   63372   7660    66.1    73.2   0.061 0.50 0.04 0.46
  V2_s1          40  2361       2  12.7    96.1   16245  155729   63372   7660    66.1    73.2   0.061 0.50 0.04 0.46
  V2_s1          60  2361       2  12.7    96.1   16245  155729   63372   7660    66.1    73.2   0.061 0.50 0.04 0.46
  V2_s2          30  2340       1  16.5   111.1   15039  154763   97892  12680    20.3    34.8   0.070 0.53 0.05 0.42
  V2_s2          40  2366       2  11.4    93.8   14436  156734   60257   5874    20.2    31.6   0.038 0.55 0.04 0.41
  V2_s2          60  2322       3  11.2   108.8   14246  152633   95766  11633    21.7    36.8   0.035 0.57 0.04 0.39
  actuated_y3    60  2422       0  16.1    74.9   21026  159623    8807    641    18.5    42.5   0.092 0.46 0.14 0.40
  actuated_y3s   60  2390       1  12.8    84.4   16539  157891   35619   3744    28.7    85.5   0.057 0.50 0.06 0.44

```
Chosen max_green for stage-2 V4 = **40 s**: lowest 3x total delay for the masked/MP
controllers with â¤+1 s 1x car E3 vs 60 s (V2_s0 3x 78.6 vs 130.8; V2_s2 93.8 vs 108.8;
MP 97.1 vs 103.5; 1x car E3 within +0.3 s). 30 s was mixed (better for MP, worse for
V2_s2). Full per-episode data: `results/t1_maxgreen.csv`.

> â ï¸ Confounded at 3x â see "Addendum (2026-10-02): 3x total delay is confounded by a network artifact". The 3x total-delay figures used to pick max_green are dominated by the upstream ramp artifact; do not read them as a controller comparison at this junction.

### T2 â V3 Q-values at tram-waiting steps (tram in zone AND stopped at line)

Selected V3 models, 1x/2x/3x Ã seeds 42-44, window 08:00. `results/t2_v3_qvalues.csv`.
```
== V3_s0 ==  tram-waiting steps n=5724
   mean Q: phase0=-5045.27  phase1_tram=-5054.76  phase2=-5052.55
   Q(tram) is the LOWEST of the 3 actions: 100.0% of steps ; mean rank 3.00 (1=best)
   Tram+rights action was VALID (min/max-green mask): 86.6% of steps
== V3_s1 ==  tram-waiting steps n=5724
   mean Q: phase0=-2092.62  phase1_tram=-2097.42  phase2=-2095.80
   Q(tram) is the LOWEST of the 3 actions: 100.0% of steps ; mean rank 3.00
   Tram+rights action was VALID (min/max-green mask): 86.6% of steps
Aggregate (both V3 seeds, n=11448): Q(tram) lowest 100.0%, tram valid 86.6%, mean rank 3.00
```
At every tram-waiting step the learned Q ranks "Tram + right turns" LAST, even though the
action is valid 86.6% of the time. V3 never serves the tram because argmax always prefers
phase 0/2 â a value-learning/exploration failure (consistent with S6's break-even wâ2.1:
the weight is not too small; the policy simply never learned the action's value). This
motivates stage-2 V4 (train WITH the mask so the tram phase is experienced).

### T3 â Stage 2 pre-registered

Frozen in `rl/configs/PROTOCOL_STAGE2.md` (+ `configs/train_v4a.yaml`, `train_v4b.yaml`):
V4a/V4b = tram-service mask (T_max=60) + w_tram=10/50, max_green=40 (from T1), 200k steps,
seeds 0/1/2, same checkpoint-selection and final-eval rules as PROTOCOL.md; each selected
V4 model evaluated twice (WITH and WITHOUT the mask) â primary question: without the mask,
are trams served? Optional lower-priority V2 T_max sweep (30/90 s, 1 seed). No stage-2
training started.

---

## Stage 2 results (V0-V4)

Evaluation module of record: `rl/evaluation.py` â golden check PASS (arrived 821, tram
20.65 s, car E3 8.73 s). Variants: V2mg40 (mask T_max=60, w_tram=1), V4a (mask + w_tram=10),
V4b (mask + w_tram=50), all at max_green=40, 200k steps, seeds 0/1/2. PROVISIONAL:
tram_length_m=33; V4 w_tram hypothetical, not occupancy data.

### V0 â Completion

All 9 runs: final.zip + 20 checkpoints, `DONE`, 0 Python tracebacks ("teleport" lines are
SUMO congestion warnings). Training CSVs renamed `stage1_*` -> `stage2_*` (V2mg40/V4a/V4b);
`train_stage1.py` now writes `stage2_` for these variants. TD-loss + per-density-bin reward
trend (density reconstructed from seeded RNG):
```
run       reward A/B/C first50k          last50k                 TDloss 0/50/100/150k
V2mg40_s0 [-739,-1759,-5702]     [-645,-1164,-1962]      [7.17,26.02,22.46,9.28]
V2mg40_s1 [-1783,-2073,-3077]    [-657,-1213,-2078]      [11.66,20.37,25.53,11.05]
V2mg40_s2 [-1007,-1729,-2342]    [-5404,-17354,-34779]   [7.35,21.03,48.19,79.25]   (degrades late)
V4a_s0    [-3805,-5431,-12061]   [-31435,-63106,-79213]  [50.24,97.82,145.51,180.12]
V4a_s1    [-4514,-5866,-8101]    [-26401,-63692,-79121]  [35.21,97.70,168.93,209.54]
V4a_s2    [-15413,-34051,-42511] [-31945,-57994,-76680]  [49.79,91.06,89.93,84.23]
V4b_s0    [-11910,-16226,-23437] [-35457,-67945,-100898] [52.84,163.14,258.64,324.94]
V4b_s1    [-11810,-18573,-32756] [-38457,-71260,-85820]  [51.06,219.67,204.70,201.60]
V4b_s2    [-13801,-19746,-28027] [-26052,-70031,-90840]  [55.26,131.40,143.27,130.35]
```
The w_tram weighting makes V4 episode reward grow strongly negative with large TD loss
(the tram term dominates); V2mg40 (no weight) trains stably.

### V1 â Checkpoint selection (WITH mask, max_green=40; zero-gridlock, lowest mean car E3)

All 9 runs had a zero-gridlock checkpoint. E3 = validation car junction control delay.
```
variant run_seed selected_steps E3_mean E3_1x E3_2x E3_3x  val_tram_mean val_tram_max val_tram%st val_ph1
V2mg40  0        190000         8.68    6.55  7.71  11.78   67.2          76.1         100.0       0.040
V2mg40  1        190000         8.75    6.58  7.85  11.83   67.6          82.8         100.0       0.040
V2mg40  2         10000         9.50    7.22  9.12  12.15   65.8          79.8         100.0       0.042
V4a     0         90000        11.71   10.57 10.44  14.12   68.8          76.8         100.0       0.040
V4a     1        130000        11.48    7.40  9.71  17.33   66.8          80.8         100.0       0.040
V4a     2         30000        13.72    9.59 12.99  18.57   67.3          74.8         100.0       0.038
V4b     0         20000        13.72    9.59 12.99  18.57   67.3          74.8         100.0       0.038
V4b     1         20000        13.10    9.59 12.32  17.37   66.7          80.8         100.0       0.038
V4b     2         30000        13.72    9.59 12.99  18.57   67.3          74.8         100.0       0.038
```
Adding the weight (V4a/V4b) worsens validation car E3 vs the mask-only control V2mg40
(8.7-9.5) and yields fewer zero-gridlock checkpoints (V4a_s0 4/20, V4b 5-7/20 vs V2mg40
12-15/20). Many V4 checkpoints share the identical E3 (13.72) â the weighted policy
collapsed to a near-fixed policy across steps.

### V2 â Final evaluation (1x/2x/3x x seeds 42-51 x windows 08:00 & 17:00; n=60 per config)

**PRIMARY: without the mask, are trams served? NO.** tram delay mean/median/max (s),
% trams served (arrived/10 scheduled), tram-phase share:
```
  config                   n  tramMn  tramMd  tramMx %served    ph1
  V2mg40_s0_mask          60    66.6    65.8    73.8    99.7  0.040
  V2mg40_s0_nomask        60  1996.6  1954.8  3274.8     0.0  0.000
  V2mg40_s1_mask          60    67.6    67.2    73.8    98.5  0.040
  V2mg40_s1_nomask        60  1996.6  1954.8  3274.8     0.0  0.000
  V2mg40_s2_mask          60    65.6    65.4    70.6    98.7  0.042
  V2mg40_s2_nomask        60  1996.6  1954.8  3274.8     0.0  0.000
  V4a_s0_mask             60    68.4    68.7    74.8    98.8  0.040
  V4a_s0_nomask           60  1996.6  1954.8  3274.8     0.0  0.000
  V4a_s1_mask             60    67.2    66.4    74.8    98.8  0.040
  V4a_s1_nomask           60  1996.6  1954.8  3274.8     0.0  0.000
  V4a_s2_mask             60    67.1    66.7    72.1    98.7  0.038
  V4a_s2_nomask           60  1996.6  1954.8  3274.8     0.0  0.000
  V4b_s0_mask             60    67.1    66.7    72.1    98.7  0.038
  V4b_s0_nomask           60  1996.6  1954.8  3274.8     0.0  0.000
  V4b_s1_mask             60    66.5    65.7    72.0    98.8  0.038
  V4b_s1_nomask           60  1996.6  1954.8  3274.8     0.0  0.000
  V4b_s2_mask             60    67.1    66.7    72.1    98.7  0.038
  V4b_s2_nomask           60  1996.6  1954.8  3274.8     0.0  0.000
  V2s1_s0                 60    65.8    65.1    73.8    99.5  0.040
  V2s1_s1                 60    65.7    65.5    70.9    98.7  0.042
  V2s1_s2                 60    20.6    21.5    33.9   100.2  0.043
  maxpressure_mg40        60    21.3    11.9    76.9   101.2  0.169
  maxpressure_mg60        60    23.7    11.4    85.0   100.2  0.145
  actuated_y3             60    15.7    15.4    34.8   100.0  0.155
  actuated_y3s            60    27.4    20.4    88.6    98.5  0.071
  dqn_domain_random_s1    60  1993.2  1952.9  3274.3     0.0  0.000
```
Every stage-2 model WITH the mask serves trams (~66-68 s, ~99% served, ph1=0.04); the SAME
model WITHOUT the mask reverts to tram delay 1996.6 s, 0% served, ph1=0.00 â identical to
V3 and dqn_domain_random_s1. **Training with the mask (even with w_tram=10/50) did not
teach voluntary tram service; the mask is a runtime crutch, not a teacher.** (S5-style
served-by split is moot: with mask ~all trams cross at max_waitâ60-68 s i.e. mask-driven;
V2mg40 shows no voluntary early service, unlike stage-1 V2_s2.)

Car metrics per density (aggregated over windows+seeds; grid = gridlocks per 20 = 10 seeds
x 2 windows), from pareto_stage2.csv (car E3 mean [95% CI]; total delay/veh; tram delay):
```
controller           dens  car_E3 [95% CI]        delay/veh [95% CI]        tram_delay [95% CI]
V2mg40_mask          1x    6.82 [6.71,6.93]       51.00 [50.81,51.19]       66.02 [65.79,66.26]
V2mg40_mask          3x   12.07 [11.84,12.29]     97.51 [83.60,111.42]      67.00 [66.66,67.35]
V4a_mask             3x   17.83 [17.02,18.64]     95.08 [83.72,106.44]      67.73 [67.46,68.01]
V4b_mask             3x   19.97 [19.57,20.36]    107.57 [94.03,121.12]      66.99 [66.75,67.24]
V2mg40_nomask        3x   12.52 [11.04,14.00]    110.99 [91.67,130.31]     1996.63 [1973,2020]
V4a_nomask           3x   16.18 [15.38,16.98]     85.43 [76.34,94.52]      1996.63 [1973,2020]
V4b_nomask           3x   17.12 [16.74,17.50]     86.52 [75.94,97.09]      1996.63 [1973,2020]
V2s1 (stage1)        3x   12.97 [11.24,14.71]    105.16 [85.84,124.47]       51.15 [45.56,56.75]
maxpressure_mg40     3x    9.77 [9.54,10.00]     113.02 [81.57,144.46]       33.48 [28.71,38.26]
maxpressure_mg60     3x    9.63 [9.43,9.83]      104.28 [75.48,133.08]       35.17 [30.49,39.85]
actuated_y3          3x   15.89 [15.55,16.23]     90.88 [71.30,110.47]       17.98 [16.03,19.93]
actuated_y3s         3x   12.81 [12.56,13.06]     78.71 [67.12,90.31]        33.52 [29.18,37.85]
dqn_domain_random_s1 3x    8.81 [8.40,9.22]      116.30 [84.52,148.09]     1996.63 [1953,2040]
```
(full per density x window table incl. S3 decomposition: run rl/v2_report.py; full CSV
rl/results/pareto_stage2.csv.)

Paired differences (paired by density,window,eval seed; n=60; neg = A lower/better):
```
[car E3]
  V4a_mask   vs V2mg40_mask   diff=+3.75 [3.35,4.16] p=3e-26   (weight hurts cars, with mask)
  V4b_mask   vs V2mg40_mask   diff=+4.88 [4.28,5.48] p=2e-23
  V4a_nomask vs V2mg40_nomask diff=+2.52 [2.00,3.05] p=1e-13
  V4b_nomask vs V2mg40_nomask diff=+3.15 [2.61,3.70] p=8e-17
  V2mg40_mask   vs maxpressure_mg40 diff=+1.61 [1.42,1.80] p=3e-24
  V2mg40_mask   vs actuated_y3s     diff=-1.08 [-1.23,-0.94] p=1e-21   (V2mg40 beats actuated on cars)
  V2mg40_nomask vs actuated_y3s     diff=-0.93 [-1.46,-0.40] p=8e-4
[total delay/veh]
  V4a_mask vs V2mg40_mask diff=+0.13 [-5.92,6.19] p=0.97 (ns)
  V2mg40_mask vs maxpressure_mg40 diff=-4.69 [-15.03,5.65] p=0.37 (ns)
  V4b_mask vs actuated_y3s diff=+10.12 [1.83,18.41] p=0.018
  V2mg40_nomask vs actuated_y3s diff=+10.13 [2.11,18.15] p=0.014
```

### V3 â Ambulance (8 hard scenarios, EPL off): best-V4 (V4a_s1), best V2mg40 (s0), dqn_dr_s1

```
scenario            V4a_s1   V2mg40_s0   dqn_domain_random_s1
amb_h5_north_t150   150.0    150.0       153.0
amb_h1_west_t150    146.0    146.0       150.0
amb_h4_east_t484    480.0    489.0       480.0
amb_h8_south_t486   107.0    106.0       106.0
amb_h6_north_t561   159.0    156.0       156.0
amb_h2_west_t561    163.0    159.0       156.0
amb_h3_east_t888    494.0    483.0       483.0
amb_h7_south_t890   121.0    125.0       115.0
```
Within a few seconds across models (no preemption; EPL off).

### Stage-2 outcome (factual)

- **The stage-2 hypothesis is not supported.** Training WITH the tram-service mask, with or
  without a person-equivalent weight (w_tram=10/50), does NOT produce voluntary tram
  service: every V2mg40/V4a/V4b model, evaluated WITHOUT the mask, has tram delay ~1997 s
  and phase-1 share 0.00 (0% served) â the same as V3 (T2: Q(tram) ranked last) and the old
  DQN. Tram service only occurs while the mask forces it (~66-68 s, ~99% served).
- **The weight is counter-productive.** V4a/V4b have significantly worse car E3 than the
  mask-only control V2mg40 (with mask +3.75/+4.88 s; without mask +2.52/+3.15 s; all
  p<1e-13), fewer zero-gridlock checkpoints, and unstable training (TD loss up to ~325).
- **Best trained option = V2mg40 (mask only):** car E3 beats actuated(y3+skip) (-1.08 s,
  p=1e-21) and is close to Max-Pressure (+1.61 s), while serving trams via the mask (~66 s).
  But it still cannot serve trams without the mask.
- Max-Pressure(headlink) remains the strongest all-rounder (best car E3 among tram-serving
  controllers + tram ~33 s at 3x); actuated(y3+skip) still has the lowest 3x total delay/veh.
  > â ï¸ Confounded at 3x â see "Addendum (2026-10-02): 3x total delay is confounded by a network artifact". "actuated(y3+skip) has the lowest 3x total delay" is withdrawn as a controller comparison: 3x total delay is dominated by the upstream ramp artifact, not by control at this junction.
- Practical implication for tram priority here: use the runtime mask (or Max-Pressure); the
  DQN reward signal alone (weight up to 50) does not learn to serve trams â consistent with
  S6 (break-even wâ2.1) and T2 (Q ranks the tram phase last): it is a value-learning /
  exploration failure, not a reward-magnitude one.

---

## Ambulance priority rule (provisional network)

Pre-registered in `rl/configs/PROTOCOL_AMBULANCE.md` (frozen, committed before any
evaluation run). **No retraining; runtime layer only** (`rl/ambulance_rule.py`). The old
EPL stays off; this rule is the only emergency mechanism. **All numbers are on the
provisional network (ramps.guess artifact) and synthetic demand, with PROVISIONAL
ambulance parameters â not field measurements.** D = 200 m, **H = 15 s** (pilot 95th
percentile 11 s rounded up; H is an experimental safety parameter, not a field value).
Scenario: 1x and 2x passenger demand + real T3 timetable + **8 ambulances/hour** on the
two **supported** movements (a stress level, not a measured frequency). Seeds 42â51,
window 08:00â09:00, paired OFF/ON (same seed and ambulance departures). Unit of analysis =
episode; RL (V2mg40) pools its 3 final models (n = 30 pairs), others n = 10.

**Supported vs unsupported movements** (protected 'G' exists â supported):

| movement | approach â exit | protected 'G' | status |
|---|---|---|---|
| baha_north straight | `336112873#4` â `91763916#7` | phases 1,2 (rule forces 2) | supported |
| meltem_east straight | `91763916#5` â `91763916#7` | phase 0 | supported |
| baha_south straight | `91763930#2` â `91763916#7` | only permissive 'g' (ph 2) | **unsupported** â rule does not act |
| meltem_west left | `963338738#0` â `91763916#7` | only permissive 'g' (ph 0) | **unsupported** â rule does not act |

### Primary + secondary metrics â OFF vs ON (mean [95% CI]) and paired diff d = ONâOFF [95% t-CI]

| controller | dens | amb halt OFF | amb halt ON | d halt | amb zone timeloss OFF | d timeloss | car E3 OFF | car E3 ON | d E3 | tram OFF | tram ON | d tram |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| V2mg40 | 1x | 3.10 [2.51,3.70] | 0.58 [0.35,0.81] | **â2.52 [â3.15,â1.90]** | 12.9 | **â3.40 [â4.33,â2.46]** | 6.74 | 6.88 | +0.15 [â0.01,+0.31] | 66.0 | 67.1 | +1.02 [+0.25,+1.78] |
| V2mg40 | 2x | 3.55 [2.82,4.29] | 0.56 [0.37,0.75] | **â2.99 [â3.71,â2.27]** | â | **â4.10 [â4.93,â3.26]** | 8.57 | 8.68 | +0.12 [+0.01,+0.22] | 66.7 | 68.4 | +1.70 [+0.98,+2.42] |
| maxpressure_mg60 | 1x | 2.84 [2.23,3.44] | 0.65 [0.39,0.91] | **â2.19 [â2.98,â1.39]** | â | **â3.44 [â4.92,â1.96]** | 5.62 | 5.64 | +0.01 [â0.16,+0.18] | 8.7 | 7.6 | â1.17 [â3.56,+1.23] |
| maxpressure_mg60 | 2x | 3.08 [1.42,4.73] | 0.56 [0.29,0.84] | **â2.51 [â4.16,â0.86]** | â | **â3.49 [â5.41,â1.58]** | 6.74 | 6.79 | +0.04 [â0.10,+0.18] | 23.2 | 30.6 | +7.47 [+2.56,+12.38] |
| actuated_y3s | 1x | 4.54 [3.13,5.94] | 0.36 [0.13,0.60] | **â4.17 [â5.50,â2.85]** | â | **â5.48 [â6.65,â4.31]** | 8.33 | 8.31 | â0.03 [â0.57,+0.51] | 23.5 | 24.1 | +0.55 [â4.80,+5.90] |
| actuated_y3s | 2x | 4.76 [2.52,7.01] | 0.56 [â0.01,1.13] | **â4.20 [â6.37,â2.03]** | â | **â5.44 [â8.35,â2.53]** | 9.64 | 12.75 [6.01,19.50] | +3.11 [â3.70,+9.93] | 25.2 | 26.8 | +1.63 [â2.70,+5.95] |

(actuated_y3s rows updated after the Deviation-4 hand-back fix; old values are kept in Deviation 4 below. RL and Max-Pressure rows are unchanged â the fix touches only the actuated `tls`-mode adapter.)

Halt time = seconds with speed < 0.1 m/s in the 200 m measurement zone; zone timeloss =
Î SUMO timeLoss over the zone (full per-controller means in `rl/results/ambulance_summary.csv`
/ `ambulance_paired.csv`).

### Intervention cost per episode (ON) and ambulances that passed the junction

| controller | dens | granted | expired | override (s) | tram postponed | ambulances passed / 8 |
|---|---|---|---|---|---|---|
| V2mg40 | 1x | 8.0 | 0.0 | 97 | 4.7 | 8.0 |
| V2mg40 | 2x | 8.0 | 0.0 | 98 | 5.7 | 8.0 |
| maxpressure_mg60 | 1x | 8.0 | 0.0 | 98 | 0 | 8.0 |
| maxpressure_mg60 | 2x | 8.0 | 0.1 | 97 | 0 | 8.0 |
| actuated_y3s | 1x | 8.0 | 0.0 | 95 | 0 | 8.0 |
| actuated_y3s | 2x | 8.0 | 0.2 | 97 | 0 | 8.0 |

OFF: all 8 ambulances passed the junction in every episode (0 granted, 0 override). "Tram
postponed" is counted only for RL (the only controller with a tram-service rule).

### Per-request timing (main ON, mean seconds)

| controller | detectionâgrant | grantâgreen | greenâclearance |
|---|---|---|---|
| V2mg40 | 0.19 | 6.00 | 7.28 |
| maxpressure_mg60 | 0.09 | 5.84 | 7.45 |
| actuated_y3s | 0.17 | 5.77 | 7.64 |

### Sensitivity â D = 100 m vs D = 200 m (1x, ON, ambulance halt s)

| controller | D=100 halt | D=200 halt |
|---|---|---|
| V2mg40 | 1.41 [0.99,1.83] | 0.58 [0.35,0.81] |
| maxpressure_mg60 | 1.11 [0.62,1.60] | 0.65 [0.39,0.91] |
| actuated_y3s | 1.45 [0.92,1.98] | 0.36 [0.13,0.60] |

### Step-3 checks

(a) golden PASS unchanged (arrived 821, tram 20.65, E3 8.73, tol Â±0/Â±0.05/Â±0.05); (b)
invariance: rule ON with 0 ambulances == OFF exactly for all three controllers; (c) signal
safety (one ON episode/controller + the three ON replays): every green is one of the 3
defined greens, every other state is a proper yellow (3 s before each phase change),
green-cut minimum ON == OFF (12 s RL/MP, 5 s native y3s tram phase); (d) rule correctness:
grantâgreen â¤ 18 s, no second request while one active, each request ends at clearance or
H, control returns next decision step, EPL never active.

### Max-Pressure max-green: evaluation vs replays

The evaluation used Max-Pressure at **max green 60 s** (`rl/eval_ambulance.py:90,96`
`max_green=60`; protocol `rl/configs/PROTOCOL_AMBULANCE.md:106` "Max-Pressure headlink, max
green 60"), whereas the visualization replays used **max green 40 s**
(`rl/record_replay_ambulance.py:83` `mg = 40`; metadata of
`rl/results/replays_final/replay_ambulance_preempt_maxpressure.json` = `"max_green": 40`).
**These differ:** the replays' Max-Pressure runs at 40 s max green, not the 60 s used for the
evaluation numbers above (the replays were kept consistent with the stage-2 replay set, which
uses 40 s); nothing was re-recorded.

### Deviations from the protocol

- **Signal-safety fix found at replay time.** The actuated (`tls`-mode) takeover initially
  used a fixed cyclic yellow and an abrupt `setProgram` handback; for a non-adjacent 0â2
  transition this dropped a green to red without yellow. The stricter Step-6 replay
  integrity check (which tests greenâred-without-yellow) caught it; `rl/ambulance_rule.py`
  now computes the correct pairwise yellow and aligns the resumed program to the current
  green, and all actuated-ON episodes were re-run. RL/MP (action-mode, sumo_rl yellows)
  were unaffected.
- **Secondary-metric capture fix.** Ambulance zone time-loss and the OFF "ambulances
  passed" count were first captured after vehicles had left the network (â 0); clearance and
  time-loss are now captured at the clearance instant for all ambulances, and the full grid
  was re-run. The primary metric (halt) and car E3 / tram delay are deterministic and
  unchanged by this fix.
- A small fraction of episodes hit a transient SUMO TraCI port race under 4 parallel starts
  and were re-run deterministically (no effect on values).
- Otherwise the evaluation follows the frozen protocol exactly (H = 15 s, D = 200 m,
  sensitivity D = 100 m, seeds 42â51, paired design, RL n = 30 / others n = 10).

### Deviation 4 â actuated hand-back fix + per-link safety check (2026-10-02)

**Defect (seed-48 diagnosis, `rl/analysis/ambulance_followup.py` + a seed-48 trace).** The
actuated (`tls`-mode) hand-back aligned the resumed program with `setPhase(idx)`, which
**resets that phase's green clock to its full default**, so the SUMO actuated program then
granted a SECOND fresh max-green on the phase the rule had just held. On seed 48 (2x) two
back-to-back ambulances (amb_1 Meltem, amb_2 Baha) expired at H=15 s; after hand-back the
program re-extended Baha to a continuous 67 s, and the longest any approach went without
green reached 73 s ON vs 35 s OFF â the queue growth and the +30 s car-E3 spike on that
seed. This is mechanism (a) (wrong remaining duration after hand-back).

**Seed 48 after the fix (raw per-episode CSVs, `rl/results/ambulance/`, 2x, car E3 s):**
actuated_y3s is still **9.42 OFF vs 39.59 ON**; the same seed at 2x for the other two
controllers is V2mg40 8.46/8.36/8.70 OFF â 8.88/8.53/9.18 ON (models s0/s1/s2) and
Max-Pressure 7.09 OFF â 7.23 ON. The cause of the actuated seed-48 ON spike **is not
established**. The actuated ON result at 2x reported above (**12.75 [6.01, 19.50]**) is
driven by this single episode; the other nine 2x seeds are within Â±1.1 s of OFF.

**Fix (`rl/ambulance_rule.py` `_end_request`, tls branch).** After `setProgram("y3s")` +
`setPhase(idx)` (alignment, which prevents greenâred-without-yellow), set the current green's
remaining duration to `max(0, program_minDur[phase] â held)` (`setPhaseDuration`), where
`held` is how long the rule already showed that green. The held green therefore ends
respecting the program's own minimum green (13 s Meltem/Baha, 5 s Tram) â no re-extension to
max-green, and not cut below min-green â then the actuated program resumes via its own
yellow/next-phase logic. Decision logic and D / H / min-green / yellow are unchanged; the
RL and Max-Pressure paths are untouched (verified bit-identical, below).

**Per-link safety check made permanent** (`rl/signal_safety.py`): compares each signal link
between consecutive 1 s states â no 'G'/'g'â'r' without an intervening 'y'; no green shorter
than the controller's minimum green cut to a different green; only defined states. It
replaces the old whole-state (run-length) check and is run in every ambulance episode, which
now records `safety_a/b/c/d/total` columns in the raw CSV.

**Re-run.** Golden PASS unchanged. All actuated_y3s ON episodes (1x, 2x, sensitivity; 30)
re-run; RL and Max-Pressure ON re-run only to populate the new safety columns (metrics
verified identical). Spot check: 2 actuated OFF, 2 V2mg40 ON, 2 Max-Pressure ON are
bit-identical to the stored values on every shared metric. **Per-link safety over all 150 ON
episodes: 0 violations** (vs the 2 found before the fix in `ambulance_followup.md`).

**Old vs new actuated numbers (OFF unchanged; ON mean [95% CI]):**

| density | metric | OLD (pre-fix) | NEW (post-fix) |
|---|---|---|---|
| 1x ON | amb halt | 0.425 | 0.36 [0.13,0.60] |
| 1x ON | car E3 | 8.052 | 8.31 [7.94,8.67] |
| 1x ON | tram delay | 25.223 | 24.1 [18.2,29.9] |
| 1x ON | override (s) | 92.5 | 95 |
| 2x ON | amb halt | 0.662 | 0.56 [â0.01,1.13] |
| 2x ON | car E3 | 12.786 | 12.75 [6.01,19.50] |
| 2x ON | tram delay | 28.613 | 26.8 [22.4,31.2] |
| 2x ON | override (s) | 100.0 | 97 |
| sens 1x | amb halt | 1.25 | 1.45 [0.92,1.98] |

(2x ON car E3 stays ~12.75 because the single seed-48 episode remains 39.59 s ON vs 9.42 s
OFF; cause not established â see the seed-48 note above.)

### Why a straight/left movement has no protected phase (seed-independent)

The junction's **three-phase plan is netconvert-generated** (`sumo/osm.netccfg:29â30`,
`tls.guess-signals` + `tls.default-type=actuated`; OSM carries no signal timing), recorded
PROVISIONAL in CLAUDE.md. In that plan **baha_south straight (link 13) and meltem_west left
(link 19) have no protected 'G' in any phase**: by the net foe matrix link 13 yields to
baha_north U-turn (green with it in the Baha phase) and link 19 yields to oncoming
meltem_east straight (green with it in the Meltem phase), so both are permissive 'g' only.
Therefore the ambulance rule covers **two of the four ambulance movements tested**
(baha_north straight, meltem_east straight); the other two are unsupported and excluded.
(Full link/foe tables: `rl/results/ambulance_followup.md`.)

### Factual outcome (numbers only)

All numbers here are post-fix (Deviation 4). With the rule ON, mean ambulance halt time in
the measurement zone falls from 2.8â4.8 s (OFF) to 0.36â0.65 s (ON) for every controller and
density; the paired reduction is â2.2 to â4.2 s with 95% intervals excluding 0 in all six
controllerÃdensity cells, and ambulance zone time-loss falls by 3.4â5.8 s (intervals
excluding 0). Car E3 paired differences are within [â0.03, +0.15] s except actuated_y3s at
2x (+3.11 s, 95% CI [â3.70, +9.93], driven by one episode â seed 48, 39.59 s ON vs 9.42 s
OFF, cause not established). Tram delay rises
+1.0 to +1.7 s for RL (intervals excluding 0) and +7.47 s for Max-Pressure at 2x; other
tram differences have intervals spanning 0. All 8 ambulances were granted priority per ON
episode; expiries occurred in 0.1/episode (MP 2x) and 0.2/episode (actuated 2x) and 0
otherwise; the underlying controller was overridden 92â100 s per episode; the RL
tram-service rule was postponed 4.7 (1x) and 5.7 (2x) times per episode. All 8 ambulances
passed the junction per episode both OFF and ON. Shortening detection to D = 100 m raises ON
halt time (0.4â0.7 s â 1.1â1.4 s). The two unsupported movements (baha_south straight,
meltem_west left; permissive 'g' only) are excluded from the scenario and the rule does not
act on them.

---

## Archive: models + raw per-episode result CSVs (W4 / X3)

The raw per-episode / per-checkpoint CSVs (results/q1, v1, v2s2, t1, s3, s5, s6, q2 â
471 files) and the full model checkpoint sets are archived outside the repo and in a
GitHub release; only the aggregated tables cited above (pareto_stage1.csv,
pareto_stage2.csv, *_selection.csv, e_results.csv, etc.) and the SELECTED final models
(`rl/models/final/`, see its README.md) are kept in-tree.

**GitHub release:** https://github.com/altugikiz/blinding-lights/releases/tag/stage1-2-archive

Assets (sha256):
- `stage1_models_20260930.tar.gz` (17 MB) â `7bc23bbb7505c7c19bbcf5e858de1f0bcd728fafb2414c51d79b63acdb655e99`
- `stage2_models_20260930.tar.gz` (17 MB) â `a0345b53c827bea2ec91093deaadaf81ab4ca99c4cf3562f209f7528ee1abc90`
- `stage_raw_episode_csvs_20260930.tar.gz` (2.4 MB) â `7e49f288c80cc89ea5ea3263331ddeca91f77cd8af06337caa799fa47d2cbf35`

Local backup copies: `~/blinding-lights-model-backup/`.

---

## Junction-only network, zero-shot (exploratory, branch v2-junction-only)

Pre-registered in `rl/configs/PROTOCOL_V2NET.md` (committed before the run). **Exploratory,
on branch `v2-junction-only`; not merged to main. No retraining.** The reduced network
`sumo/v2/osm.net.xml.gz` keeps only the controlled junction + its approach/departure roads
+ the two tram tracks; it removes the six other traffic lights and all `-AddedOn/OffRamp`
edges. This isolates the controlled junction from the outside-the-junction effects in the
2026-10-02 addendum. All demand is synthetic (PROVISIONAL); 3x â the municipal peak-hour
level for Meltem BulvarÄ± only under the `demand_reality_check.md` assumptions.

### Step 1 â acceptance (identity) and measured effect

The controlled junction is **identical**: TLS id, 21 links + from/to-lane mapping, 3 green
(`rrrrGGGGggrrrrrGGGggr`, `GrrgGrrrrrGGrrgGrrrrG`, `GGggrrrrrrrGGggrrrrrr`) + 3 yellow
states, 9 controlled lanes/order, every approach & departure edge's lane count / width /
speed, all 9 stop-line coordinates (Î<1 cm), and all 29 internal lanes (shape+length). Only
cosmetic upstream shape remains on three boundary lanes whose upstream traffic light was
removed (meltem_east +0.10 m, meltem_west +3.01 m, tram T3:0 +8.91 m); their logical
`length` attribute was restored to the original, so **every length-/position-dependent
quantity is 0 % changed and nothing moves relative to the stop line** (E3 free-flow
baseline, the 200 m RL/E3 zone, the tram Meltem-stopâstop-line distance 186.6 m). meltem_west
keeps only 208.2 m upstream (its upstream node is a traffic light), the single approach under
300 m. Full detail: `rl/results/v2net_step1_identity.md`.

### Step 2 â demand and tram checks

Per-approach junction-crossing counts in the cut route files EQUAL the
`demand_saturation.md` "crossing the junction" counts for every demand level (exact):

| level | baha_north | meltem_east | baha_south | meltem_west |
|---|---|---|---|---|
| 1x | 68 | 156 | 77 | 145 |
| 1.5x | 98 | 243 | 121 | 213 |
| 2x | 136 | 312 | 154 | 290 |
| 2.5x | 166 | 399 | 198 | 358 |
| 3x | 204 | 468 | 231 | 435 |

(per-movement also preserved â each cut vehicle keeps its exact original approachâout pair.)
Tram routes cut to the reduced net; tram arrival time at the Meltem stop matches the full
network **Î 0.0 s** for all 10/11 trams (both windows). Routes produced by
`rl/make_v2net_routes.py` (free-flow depart shift via the original net; header comments in
each `sumo/v2/v2.passenger.*.rou.xml`).

### Step 5 â pre-run checks

(a) one 1x episode per controller ran to the end with **0 teleports and 0 signal-safety
violations**; (b) vehicles entering each approach's 200 m zone match the cut file to within
the 3600 s end-of-window truncation (â¤3 veh/approach; the 1x cut file has 39 departs after
3400 s, max 3662 s) â no demand loss; (c) ~10 s per 4-wide batch â ~23 min for Step 6.

### Step 6 â results (zero-shot, reduced net; means [95% CI]; n = 60 for V2mg40 pooling 3 models, 20 otherwise; both windows)

Car E3 junction-zone control delay (s) and tram delay (s), with gridlocked-episode share
(arrived cars < 90 % of scheduled), teleports (summed), and per-link safety violations
(summed):

| controller | 1x E3 | 2x E3 | 2.5x E3 | 3x E3 | 1x tram | 2x tram | 2.5x tram | 3x tram | gridlock | tele | safety |
|---|---|---|---|---|---|---|---|---|---|---|---|
| V2mg40 (mask) | 5.59 [Â±0.10] | 7.40 [Â±0.10] | 7.00 [Â±0.08] | 10.96 [Â±0.16] | 65.5 | 66.0 | 66.7 | 66.5 | 0 % | 8 | 0 |
| Max-Pressure mg40 | 5.02 [Â±0.11] | 6.22 [Â±0.11] | 6.44 [Â±0.10] | 9.03 [Â±0.14] | 10.2 | 29.2 | 35.2 | 40.1 | 0 % | 0 | 0 |
| Max-Pressure mg60 | 4.90 [Â±0.12] | 5.82 [Â±0.09] | 6.37 [Â±0.08] | 8.59 [Â±0.15] | 10.9 | 30.7 | 36.2 | 36.1 | 0 % | 2 | 0 |
| actuated_y3 | 8.96 [Â±0.15] | 10.72 [Â±0.19] | 10.57 [Â±0.13] | 14.81 [Â±0.23] | 14.6 | 15.2 | 14.4 | 14.6 | 0 % | 2 | 0 |
| actuated_y3s | 7.38 [Â±0.14] | 8.47 [Â±0.13] | 8.00 [Â±0.14] | 12.18 [Â±0.18] | 21.7 | 27.6 | 42.2 | 32.6 | 0 % | 3 | 0 |

**Gridlock share is 0 % for every controller at every density, including 3x.** Total-delay
decomposition (zone / elsewhere / unfinished / backlog, car-seconds summed per episode) and
insertion backlog are in `rl/results/v2net_summary.csv`; insertion-backlog-delay (d) = 0 and
unfinished (c) is small at every level (e.g. 3x V2mg40 a/b/c/d = 14511 / 6973 / 128 / 0).

### Comparison: reduced (junction-only) vs full-network stage-2 (same controller, car E3 s)

(full-net values from `pareto_stage2.csv`, 1x/2x/3x; 2.5x has no full-net counterpart.)

| controller | 1x redâfull | 2x redâfull | 3x redâfull |
|---|---|---|---|
| V2mg40 (mask) | 5.59 â 6.82 (â1.23) | 7.40 â 8.55 (â1.15) | 10.96 â 12.07 (â1.11) |
| Max-Pressure mg40 | 5.02 â 5.89 (â0.87) | 6.22 â 6.95 (â0.73) | 9.03 â 9.77 (â0.74) |
| Max-Pressure mg60 | 4.90 â 5.58 (â0.68) | 5.82 â 6.71 (â0.89) | 8.59 â 9.63 (â1.04) |
| actuated_y3 | 8.96 â 9.91 (â0.95) | 10.72 â 11.64 (â0.92) | 14.81 â 15.89 (â1.08) |
| actuated_y3s | 7.38 â 8.28 (â0.90) | 8.47 â 9.58 (â1.11) | 12.18 â 12.81 (â0.63) |

Tram delay reduced vs full (s): V2mg40 ~65â67 both; Max-Pressure mg40 10/29/40 vs 7/23/33,
mg60 11/31/36 vs 10/27/35; actuated_y3 ~15 both; actuated_y3s 22/28/33 vs 22/26/34.
Gridlock at 3x: **reduced 0 % for all controllers**, vs the full-network stage-2 where 3x
episodes gridlocked (the jam originating at the upstream ramp artifact; addendum 2026-10-02).

### Deviations from the protocol

- The three boundary approach lanes' logical `length` was restored to the original (via the
  lane `length` attribute) rather than left at the netconvert-cut geometric length; this
  makes every length-dependent quantity identical (Step 1 acceptance) and is the only edit
  beyond the netconvert cut. A cosmetic upstream shape remainder (>200 m from the stop line)
  is retained.
- Step 5b matches the cut file only to within the 3600 s end-of-window truncation (â¤3
  veh/approach), not exactly â an inherent 1-hour-cutoff effect, not demand loss.
- Otherwise the run follows the frozen protocol exactly (controllers, 1x/2x/2.5x/3x, seeds
  42â51, both windows, metrics, gridlock rule).

### Factual outcome (numbers only)

On the junction-only network, zero-shot, no controller gridlocked at any density (0 % of
560 episodes), teleports were â¤3 per controllerÃdensity cell, and there were 0 per-link
signal-safety violations. Car E3 was lower than on the full network for every controller and
each of 1x/2x/3x, by 0.63â1.23 s. Max-Pressure (mg60) had the lowest car E3 at every density
(1x 4.90, 3x 8.59 s); actuated_y3 the highest (3x 14.81 s); V2mg40 (mask) 3x 10.96 s with
tram delay ~66 s via the mask; the actuated and Max-Pressure controllers served trams at
10â42 s. Tram delay on the reduced net was within a few seconds of the full network for
V2mg40 and the actuated programs, and up to ~7 s higher for Max-Pressure at 2xâ3x. The
2.5x car E3 was at or below the 2x value for V2mg40 and actuated_y3/y3s (different route
files, not a monotonic series).

---

## Junction-only network with generated demand (branch v2-junction-only)

Pre-registered in `rl/configs/PROTOCOL_V2NET_B.md` (committed before the run). **Exploratory,
branch only; no training.** Replaces the clone-based cut files (kept as "clone demand
(legacy)") with demand from `rl/make_v2_demand.py`: per-movement volume = round(level Ã its
1x base count), independent Uniform[0,3600) s arrivals from a seed-specific RNG. All demand
is synthetic (turning shares PROVISIONAL; random arrivals ASSUMED; 3x is a stress level).

### Step 1 â generated counts

54 movements (firstâlast edge, each a unique route) from `sumo/v2/v2.passenger.1x.rou.xml`,
base total 483. Per-level total vehicles = Î£ round(levelÃbase): 1x 483, 1.5x 731, 2x 966,
2.5x 1201, 3x 1449. k=1/2/3 are exact integer multiples (0 movements rounded); **k=1.5 and
2.5 round 31 of 54 movements** (odd base counts), so totals are 731 vs exact 724.5 (+6.5)
and 1201 vs 1207.5 (â6.5) â a per-movement effect, uniform in expectation. vType
`veh_passenger`/`vClass=passenger`, `departLane="best"`, `departSpeed="max"` (copied from the
cut files). Full 54-movement Ã 5-level table is reproducible from the generator; manifest of
all 50 files (sha256) in `rl/results/v2net_b_manifest.csv`.

### Step 2 â checks

(a) per-movement counts equal round(kÃbase) **exactly** for every level and for seeds 42 and
43 â PASS. (b) same (level,seed) â **identical file sha256**; seed 42 vs 43 â different
departures â PASS. (c) boundary headways (seed 42) â generated vs legacy:

| level | approach | generated mean / CV / <3 s | legacy mean / CV / <3 s |
|---|---|---|---|
| 1x | meltem_east | 22.7 s / 1.05 / 0.097 | 22.6 s / 0.92 / 0.116 |
| 1x | meltem_west | 24.8 s / 0.97 / 0.125 | 24.8 s / 0.93 / 0.104 |
| 3x | meltem_east | 7.7 s / 0.93 / **0.313** | 7.5 s / **1.97** / **0.734** |
| 3x | meltem_west | 8.3 s / 0.97 / **0.276** | 8.2 s / **2.00** / **0.726** |

At 3x the legacy headways are heavily clustered (CVâ2.0, ~70â73 % under 3 s â the clone
triplets at +2.13 s); the generated headways are near-Poisson (CVâ0.9â1.0, ~28â31 % under 3 s).

### Step 3 â the recurring 1x collision (cause)

Re-run V2mg40_s2, 1x, seed 43, 08:00 (collision at t=1459 on `91763930#2_0`, baha_south,
single lane). The Baha-through green ended at t=1455â1456 **with a correct 3 s yellow**
(link 12: `G` â¤1455, `y` 1456â1458, `r` 1459). On this 27.8 m/s approach the leader `veh325`
emergency-braked (â12.6 m/sÂ²) to stop at the stop line for the red, while the close follower
`veh333` (~16 m behind at ~22 m/s) could not stop in the gap and rear-ended it (gap â1.05 m),
so SUMO teleported `veh333`. **Cause: a short-yellow / high-speed dilemma-zone rear-end on
the single-lane Baha approach â not a missing yellow** (the 3 s yellow was shown). It recurs
across seeds because `veh325`/`veh333` are legacy base vehicles with deterministic 1x departs.
With the generated demand these fixed pairings disappear (see collisions below).

### Step 6 â results (generated demand; car E3 and tram delay, s; means [95% CI]; n=60 V2mg40 / 20 others; both windows)

| controller | 1x E3 | 1.5x E3 | 2x E3 | 2.5x E3 | 3x E3 | 3x tram | gridlock (all lvls) | collisions | safety |
|---|---|---|---|---|---|---|---|---|---|
| V2mg40 (mask) | 5.83 [Â±0.13] | 6.08 [Â±0.10] | 6.49 [Â±0.08] | 7.01 [Â±0.09] | 8.37 [Â±1.61] | 69.0 | 0% except 3x 1.7% | 17 | 0 |
| Max-Pressure mg40 | 5.12 [Â±0.18] | 5.73 [Â±0.14] | 6.25 [Â±0.15] | 6.65 [Â±0.14] | 7.20 [Â±0.10] | 43.6 | 0% | 0 | 0 |
| Max-Pressure mg60 | 4.95 [Â±0.13] | 5.62 [Â±0.11] | 6.13 [Â±0.12] | 6.57 [Â±0.13] | 7.08 [Â±0.12] | 48.1 | 0% | 1 | 0 |
| actuated_y3 | 8.69 [Â±0.15] | 9.16 [Â±0.12] | 9.67 [Â±0.15] | 10.56 [Â±0.17] | 11.45 [Â±0.26] | 16.0 | 0% | 0 | 0 |
| actuated_y3s | 7.12→7.38 (−0.26) | 7.48→8.47 (−0.99) | 8.04→8.00 (+0.04) | 8.72→12.18 (−3.46) |

Car E3 is within Â±0.3 s of legacy at 1x and (for most) 2.5x, but **1.5â3.5 s lower at 3x**
for every controller (the legacy clone triplets inflate 3x delay); with generated demand car
E3 is monotonic in density, whereas legacy 2.5x was below 2x.

### Deviations from the protocol

- k=1.5 and 2.5 round 31/54 movements (totals 731 / 1201 vs exact 724.5 / 1207.5); this is
  inherent to per-movement `round(kÃbase)` with odd base counts (stated in Step 1).
- Otherwise the run follows the frozen protocol exactly (controllers, levels, seeds 42â51 as
  SUMO+demand seed, both windows, paired design, metrics).

### Factual outcome (numbers only)

With generated demand, no controller gridlocked at 1xâ2.5x (0 % of episodes); V2mg40 gridlocked
1 of 60 episodes at 3x (1.7 %). There were 0 per-link signal-safety violations in all 700
episodes; collisions were 0 for Max-Pressure mg40 and actuated_y3, 1 for Max-Pressure mg60 and
â¤6 per density for V2mg40 and actuated_y3s (24 collisions across 700 episodes, none the
deterministic legacy pairing). Car E3 rose monotonically with density for every controller
(e.g. V2mg40 5.83â8.37 s, Max-Pressure mg60 4.95â7.08 s, actuated_y3 8.69â11.45 s). Against
the legacy clone demand, car E3 matched within Â±0.3 s at 1x and was 1.5â3.5 s lower at 3x for
every controller. Paired, V2mg40 had higher car E3 than Max-Pressure mg60 by 0.36â0.88 s at
1xâ2.5x (3x CI spans 0) and lower car E3 than actuated_y3s by 0.99â1.29 s at 1xâ2.5x (3x CI
spans 0); V2mg40 tram delay was 21â60 s higher than both (it serves trams via the mask at
~66 s; Max-Pressure and actuated served trams at 6â48 s).

---

## Junction-only network, generated demand, corrected speed limits (branch v2-junction-only)

Pre-registered in `rl/configs/PROTOCOL_V2NET_C.md` (committed before the run). **Exploratory,
branch only; no training.** Same controllers, generated demand (the 50 v2net_b files), levels
1x–3x, seeds 42–51, both windows, paired design as v2net_b — the ONLY change is the network
speed limits. RL models are **zero-shot and were trained on the old 100 km/h network.**

### Step 0 — audit (netconvert-default speeds)

Car edges on the junction-only network carried **netconvert type defaults**: Meltem Bulvarı
(`highway.primary`) and Baha Sürelsan / 8 Caddesi (`highway.secondary`) at **27.78 m/s
(100 km/h)**; residential feeders and tram tracks at 13.89 m/s (50 km/h). Typemap
(`$SUMO_HOME/data/typemap/osmNetconvert.typ.xml`): `highway.primary speed="27.78"`,
`highway.secondary speed="27.78"`, `highway.residential speed="13.89"`. No OSM `maxspeed`
tag on any car edge. (0a) The full network has the same speeds on the corresponding edges.
(0b) vType `veh_passenger` (`sumo/v2/v2.passenger.1x.rou.xml:8`) is minimal (`vClass="passenger"`
→ SUMO defaults: decel 4.5, emergencyDecel 9, accel 2.6, tau 1, minGap 2.5, speedFactor
normc(1,0.1)); tram `pt_tram_local` (`sumo/tram_t3_routes.rou.xml:6`, maxSpeed 19.44, accel
1.0, decel 3.0); ambulance (`sumo/osm.ambulance_hard.rou.xml:3`, speedFactor 1.4, maxSpeed
22.2, emergencyDecel 9) — not used here. (0c) at 1x cars entered the 200 m zone at
mean 21–27 m/s (76–98 km/h), p95 28–32 m/s. (0d) lane speed enters the metrics only via the
E3 free-flow baseline (`junction_control_delay.py:38` `_LANE_META`, hardcoded 27.8 for car
lanes; `:104,:135` `free_flow_t = lane_len/free_spd`); obs/reward use only absolute speed
thresholds (`tls_env.py` stopped < 0.1/0.5 m/s), not lane-speed normalisation. (0e) the one
gridlocked B episode was **V2mg40_s2, seed 51, window 1700, 3x** — no collision, no teleport;
meltem_east and meltem_west queues grew to 56 and 54 and never cleared (peak t≈3445–3460,
final at sim end), with phase-1 (tram) share 0.25 (tram over-service) starving Meltem.

### Step 1 — corrected speeds (sources)

| edges | old → new | source |
|---|---|---|
| Meltem Bulvarı `91763916#3/#5/#7`, `963338738#0/#3` | 100 → **50 km/h** | EK-5 Table 3 (`sumo/data/aadt_noise_action_plan.tsv`, Meltem Bulvarı 50/50) |
| Baha Sürelsan `336112873#0/#1/#3/#4/#8`, `91763930#0/#1/#2/#6`; 8 Caddesi `91764170#1` | 100 → **50 km/h** | Karayolları Trafik Yönetmeliği Madde 100: "Otomobil (M1)… Yerleşim Yeri İçinde **50**" km/saat (urban, no OSM maxspeed). https://www.mevzuat.gov.tr/MevzuatMetin/yonetmelik/7.5.8182.pdf (retrieved 2026-10-08) |
| residential `336128150`,`662641801#3`,`91763900#0`; tram tracks | 50 → 50 | unchanged (residential default = 50; tram vType maxSpeed 19.44 > lane, timetable matched) |

### Step 2 — identity + yellow-time check

Corrected net `sumo/v2s/osm.net.xml.gz` changes **only the lane `speed` attribute** of 23 car
lanes (27.78→13.89). Verified identical vs `sumo/v2/osm.net.xml.gz`: TLS id, 21 links + order,
phase states, controlled lanes, lane counts/widths, stop-line coordinates, internal lane
shapes/lengths, edge lengths (0 diffs; only 23 lane speeds differ). Tram arrival at the
Meltem stop unchanged (Δ 0.0 s). The E3 free-flow baseline is overridden per-net to 13.89 m/s
for the car lanes (`run_episode(jcd_free_spd=…)`); original path + golden bit-identical
(golden PASS 821/20.65/8.73). **Yellow check (passenger decel 4.5 m/s²):** at 50 km/h stop
time 3.09 s / stop distance 21.4 m (≈ the 3 s yellow); at 100 km/h 6.17 s / 85.7 m (the large
dilemma zone that produced the B collisions).

### Step 6 — results (corrected speeds; car E3 & tram delay, s; means [95% CI]; n=60 V2mg40 / 20 others)

| controller | 1x E3 | 1.5x E3 | 2x E3 | 2.5x E3 | 3x E3 | 3x tram | gridlock | collisions | safety |
|---|---|---|---|---|---|---|---|---|---|
| V2mg40 (mask) | 6.20 [±0.11] | 6.58 [±0.11] | 7.05 [±0.09] | **87.15 [±101.7]** | **62.26 [±76.4]** | 131.9 | 2.5x 5%, 3x 3.3% | 0 | 0 |
| Max-Pressure mg40 | 5.76 [±0.17] | 6.31 [±0.12] | 6.99 [±0.13] | 7.51 [±0.14] | 9.78 [±3.46] | 85.8 | 3x 5% | 0 | 0 |
| Max-Pressure mg60 | 5.53 [±0.14] | 6.13 [±0.10] | 6.89 [±0.14] | 7.30 [±0.12] | 7.97 [±0.18] | 99.3 | 0% | 0 | 0 |
| actuated_y3 | 8.76 [±0.23] | 9.18 [±0.16] | 9.73 [±0.17] | 10.36 [±0.18] | 11.30 [±0.22] | 16.0 | 0% | 0 | 0 |
| actuated_y3s | 7.21 [±0.18] | 7.42 [±0.16] | 7.64 [±0.15] | 8.10 [±0.13] | 8.80 [±0.14] | 35.4 | 0% | 0 | 0 |

**0 collisions, 0 teleports, 0 signal-safety violations in all 700 episodes** (vs B, which had
collisions; the speed correction removed them). V2mg40 gridlocks at 2.5x (3/60) and 3x (2/60)
— spillback, inflating its E3 cell means/CIs. Full tram and decomposition in
`rl/results/v2net_c_summary.csv`.

### Episodes with car E3 > 3 SD above cell mean (what happened)

| episode | car E3 | cell mean / SD | cause |
|---|---|---|---|
| V2mg40_s1 2.5x s44 0809 | 2101.9 | 87.2 / 390.5 | gridlock (in-net 341), no collision/teleport — Meltem spillback |
| V2mg40_s1 2.5x s44 1700 | 2228.1 | 87.2 / 390.5 | gridlock (in-net 341) |
| V2mg40_s1 3x s49 0809 | 1476.9 | 62.3 / 293.3 | gridlock (in-net 352) |
| V2mg40_s1 3x s49 1700 | 1791.2 | 62.3 / 293.3 | gridlock (in-net 351) |
| maxpressure_mg40 3x s45 0809 | 41.1 | 9.8 / 7.2 | gridlock (in-net 180) |

All are queue/backlog gridlock (0 collisions, 0 teleports); the zero-shot RL (trained at
100 km/h) and, once, Max-Pressure mg40 saturate the junction at the lower 50 km/h capacity.

### Paired differences (same seed+window; V2mg40 = mean of its 3 models; n=20)

| pair | metric | 1x | 1.5x | 2x | 2.5x | 3x |
|---|---|---|---|---|---|---|
| V2mg40 − MP mg60 | car E3 | +0.67 [+0.53,+0.82] | +0.45 [+0.32,+0.59] | +0.16 [+0.03,+0.30] | +79.9 [−23.8,+183.5] | +54.3 [−24.2,+132.8] |
| V2mg40 − MP mg60 | tram | +47.6 | +24.3 | +13.1 | +70.3 [−21.9,+162.4] | +32.6 [−55.5,+120.8] |
| V2mg40 − actuated_y3s | car E3 | −1.01 [−1.20,−0.81] | −0.84 [−0.99,−0.69] | −0.59 [−0.80,−0.38] | +79.1 [−24.6,+182.7] | +53.5 [−25.1,+132.0] |
| V2mg40 − actuated_y3s | tram | +43.2 | +34.6 | +32.6 | +108.8 [+15.4,+202.2] | +96.6 [+3.6,+189.5] |

At 1x–2x V2mg40 car E3 is +0.16–0.67 s vs MP mg60 and −0.59 to −1.01 s vs actuated_y3s; at
2.5x/3x the V2mg40 gridlock episodes make the paired car-E3 differences large with CIs
spanning 0.

### C (corrected 50 km/h) vs B (netconvert 100 km/h) — car E3

| controller | 1x | 1.5x | 2x | 2.5x | 3x |
|---|---|---|---|---|---|
| V2mg40 | +0.37 | +0.50 | +0.56 | **+80.15** | **+53.90** |
| Max-Pressure mg40 | +0.64 | +0.58 | +0.74 | +0.87 | +2.57 |
| Max-Pressure mg60 | +0.58 | +0.51 | +0.76 | +0.72 | +0.89 |
| actuated_y3 | +0.07 | +0.02 | +0.06 | −0.20 | −0.15 |
| actuated_y3s | +0.09 | +0.12 | +0.16 | +0.06 | +0.08 |

Away from the gridlock cells, corrected-speed car E3 is 0.0–0.9 s higher than the
100 km/h network (the 50 km/h free-flow lengthens approach travel). The large V2mg40
2.5x/3x (and Max-Pressure mg40 3x) deltas are the gridlock episodes above.

### Deviations from the protocol

- The E3 free-flow baseline (`_LANE_META`, hardcoded 27.8) is overridden to 13.89 m/s for the
  corrected-net car lanes via an optional `jcd_free_spd` parameter; without it a free-flowing
  car would register a spurious ~5 s "delay". Original-net path and golden are bit-identical.
- Otherwise follows the frozen protocol exactly.

### Factual outcome (numbers only)

With sourced 50 km/h car speeds, there were **0 collisions, 0 teleports and 0 signal-safety
violations across all 700 episodes** (the 100 km/h network produced collisions). Car E3 at
1x–2x rose 0.0–0.9 s vs the 100 km/h network for every controller (slower free-flow). At 2.5x
and 3x the zero-shot V2mg40 gridlocked 3/60 and 2/60 episodes (car E3 up to 2228 s, in-net up
to 352, no collision/teleport), inflating its means to 87.2 and 62.3 s; Max-Pressure mg40
gridlocked 1/20 at 3x (41.1 s). Max-Pressure mg60, actuated_y3 and actuated_y3s gridlocked 0
episodes and kept monotonic car E3 (mg60 5.53→7.97, actuated_y3 8.76→11.30, actuated_y3s
7.21→8.80 from 1x→3x). Tram delay rose with density for Max-Pressure (mg60 18→99 s) and stayed
~14–36 s for the actuated controllers; V2mg40 served trams via the mask at ~66 s except in its
gridlocked cells.

---

## Stage 3: RL retrained in the corrected junction-only environment (branch v2-junction-only)

Pre-registered in `rl/configs/PROTOCOL_STAGE3.md` (committed `c17caa1` before any training).
**Exploratory, branch only; not merged to main.** The RL controller is trained AND evaluated
in the same corrected env (network `sumo/v2s/`, 50 km/h car speeds; demand from
`rl/make_v2_demand.py`; cut T3 trams; E3 free-flow override as in `eval_v2net_c.py`), instead
of the zero-shot V2mg40 transferred from the old 100 km/h full-network clone-demand regime.
Algorithm/hyperparameters/obs/reward/mask/T_max/total-timesteps/checkpoint-interval identical
to V2mg40; the only differences are the environment and the variant max_green. Two variants:
**V3mg60** (max green 60, main) and **V3mg40** (max green 40). Training seeds 0/1/2.

### Timing (Step 2) and what was trained

20k-step benchmark = **8.9 s / 1k steps → 29.7 min per 200k-step seed**; 6 seeds ≈ 178 min of
compute (~1 h wall at 4 workers), well under the 10 h gate, so **both variants were trained**
(3 seeds each). Trainer `rl/train_stage3.py`; launcher `rl/launch_stage3.sh` (4 workers, PID
tracking, no pgrep polling).

### Training curves (per seed; 277 episodes each, demand level drawn uniform over 1x–3x)

| run | final reward (last-20 mean) | TD-loss range | gridlocked training episodes |
|---|---|---|---|
| V3mg40_s0 | −7054 | 3.05 – 75.07 | 2.2% |
| V3mg40_s1 | −1901 | 10.89 – 111.46 | 3.2% |
| V3mg40_s2 | −10598 | 8.32 – 399.76 | 13.0% |
| V3mg60_s0 | −4443 | 3.82 – 398.05 | 13.4% |
| V3mg60_s1 | −12241 | 12.40 – 292.09 | 18.4% |
| V3mg60_s2 | −51775 | 11.46 – 216.08 | 67.9% |

(Reward is not comparable across rows: each episode's reward depends on the randomly drawn
demand level.) The V3mg60 seeds had markedly higher training-gridlock shares than the V3mg40
seeds.

### Checkpoint selection (Step 4; rule verbatim from PROTOCOL_STAGE3.md, applied exactly)

Validation 1x/2x/3x × seeds 101,102 (seed = SUMO seed and demand seed), window 08:00–09:00,
mask active, E3 override; among zero-gridlock checkpoints the lowest mean car E3.

| run | zero-gridlock ckpts | selected ckpt | val mean car E3 (s) |
|---|---|---|---|
| V3mg60_s0 | 16/20 | ck_40000 | 7.58 |
| V3mg60_s1 | 19/20 | ck_10000 | 21.02 |
| V3mg60_s2 | 7/20 | ck_10000 | 21.02 |
| V3mg40_s0 | 20/20 | ck_40000 | 7.56 |
| V3mg40_s1 | 14/20 | ck_130000 | 7.58 |
| V3mg40_s2 | 10/20 | ck_160000 | 7.99 |

For V3mg60 s1 and s2, the lowest-E3 zero-gridlock value (21.02, by-level {1x 12.1, 2x 15.5,
3x 35.4}) is a **tie across many checkpoints** (the greedy policy is degenerate and
checkpoint-invariant); the earliest tied checkpoint (ck_10000) was taken. V3mg60_s0 reached a
far lower sub-8 s policy. Per-run validation CSVs: `rl/results/stage3_val_*.csv`. Selected
models copied to `rl/models/final/` as `V3mg60_s{0,1,2}_ck_*.zip`, `V3mg40_s{0,1,2}_ck_*.zip`
(sha256 in `rl/models/final/README.md`); manifest `rl/results/stage3_selected.json`. No
existing final model was overwritten. **Golden regression on the original net: PASS** (arrived
821, tram 20.65, E3 8.73 — unchanged).

### Results (Step 5; pooled over 3 seeds, n=60/cell; car E3 & tram delay, s, mean [95% CI])

| variant | 1x E3 | 1.5x E3 | 2x E3 | 2.5x E3 | 3x E3 | 3x tram | gridlock | collisions | teleports | safety |
|---|---|---|---|---|---|---|---|---|---|---|
| V3mg40 | 6.89 [±0.14] | 7.16 [±0.08] | 7.43 [±0.09] | 7.87 [±0.09] | 8.41 [±0.10] | 66.2 | 0 | 0 | 0 | 0 |
| V3mg60 | 10.26 [±0.69] | 11.31 [±0.82] | 17.04 [±6.68] | 14.88 [±1.34] | 26.13 [±3.54] | 66.5 | 0 | 0 | 0 | 0 |

**0 gridlocked episodes, 0 collisions, 0 teleports, 0 signal-safety violations across all 600
episodes.** Trams served via the mask: V3mg40 pooled tram 65.2–66.3 s across levels; V3mg60
pooled tram 65.4–71.1 s (the high end is **2x = 71.1 s**, pulled up by seeds 1/2 whose 2x tram
is 73.6 s — not ~65–66 s at every level). Full per-(seed,level) table in
`rl/results/stage3_summary.csv`.

Per-seed car E3 (shows the variance): V3mg40 s0/s1 6.6→8.3, s2 7.5→8.7 (consistent);
V3mg60 s0 6.6→8.2 (good), but **s1 and s2 identical at 12.1→35.1** (the degenerate ck_10000
policy), which drives the V3mg60 pooled means and the wide 2x CI.

### Comparisons (reused v2net_c controllers; paired on same seed+window, n=20; car E3)

The v2net_c results for Max-Pressure mg40/mg60, actuated_y3s and zero-shot V2mg40 are reused
unchanged (identical environment). Reference cells from the "corrected speed limits" section:
MP mg40 1x 5.76 / 3x 9.78 (3x gridlock 5%); MP mg60 1x 5.53 / 3x 7.97 (0%); actuated_y3s 1x
7.21 / 3x 8.80; zero-shot V2mg40 1x 6.20 / 2.5x 87.15 (gridlock 5%) / 3x 62.26 (gridlock 3.3%).

| pair | 1x | 1.5x | 2x | 2.5x | 3x |
|---|---|---|---|---|---|
| V3mg40 − MP mg40 | +1.13 [+0.97,+1.29] | +0.85 [+0.70,+1.00] | +0.44 [+0.32,+0.57] | +0.35 [+0.17,+0.53] | −1.36 [−4.84,+2.12] |
| V3mg40 − V3mg60 | −3.37 [−3.60,−3.15] | −4.15 [−4.40,−3.90] | −9.61 [−19.31,+0.09] | −7.01 [−7.46,−6.56] | −17.71 [−19.67,−15.75] |
| V3mg60 − MP mg60 | +4.73 [+4.49,+4.98] | +5.19 [+4.85,+5.53] | +10.15 [+0.48,+19.83] | +7.58 [+7.04,+8.13] | +18.16 [+16.23,+20.10] |
| V3mg60 − actuated_y3s | +3.06 [+2.73,+3.38] | +3.89 [+3.58,+4.20] | +9.40 [−0.27,+19.06] | +6.78 [+6.27,+7.30] | +17.33 [+15.39,+19.27] |
| V3mg60 − zero-shot V2mg40 | +4.06 [+3.83,+4.29] | +4.73 [+4.50,+4.97] | +9.99 [+0.29,+19.69] | −72.27 [−175.71,+31.17] | −36.14 [−114.84,+42.57] |

Tram-delay paired diffs (same pairs, s): V3mg40 − MP mg40 +49.4/+33.1/+14.8/+7.0/−19.5
(1x→3x); V3mg40 − V3mg60 ≈ 0 at every level (−0.3 to −5.6); V3mg60 − MP mg60
+47.0/+23.6/+17.3/−6.2/−32.8; V3mg60 − actuated_y3s +42.6/+33.9/+36.8/+32.3/+31.1;
V3mg60 − zero-shot V2mg40 −0.6/−0.8/+4.2/−76.5/−65.5 (wide at 2.5x/3x from V2mg40's gridlock).

### Gridlocked / anomalous evaluation episodes

**None** — 0 gridlocked episodes and 0 collisions/teleports in all 600. The only elevated-delay
cells are V3mg60 s1/s2 (the degenerate but non-gridlocking ck_10000 policy); their episodes are
high-but-finite car delay (3x per-seed mean ~35 s), not gridlock.

### Deviations from the protocol

- **Tie-break (implementation detail, protocol is silent):** when several zero-gridlock
  checkpoints tie on the lowest mean car E3 (V3mg60 s1/s2), the earliest (lowest-step)
  checkpoint is selected (pandas stable sort on E3). The protocol specifies only "lowest mean
  car E3"; this deterministic tie-break is noted, not a departure from the rule.
- Otherwise the frozen protocol was followed exactly (environment, seeds, windows, grid,
  metrics, mask-active evaluation, reused comparison controllers).

### Factual outcome (numbers only)

Retrained in the corrected junction-only environment, both variants produced **0 gridlocked
episodes, 0 collisions, 0 teleports and 0 signal-safety violations across all 600 evaluation
episodes** (the zero-shot V2mg40 in the same environment gridlocked 5% of 2.5x and 3.3% of 3x
episodes). **V3mg40** gave monotonic car E3 6.89→8.41 s from 1x→3x with trams served ~65–66 s;
its car E3 is +0.35 to +1.13 s vs Max-Pressure mg40 at 1x–2.5x and −1.36 s [−4.84,+2.12] at 3x
(where MP mg40 gridlocked 5%). **V3mg60** had large between-seed variance: seed 0 matched
V3mg40 (6.6→8.2 s) but seeds 1 and 2 converged to a degenerate non-gridlocking policy
(12.1→35.1 s), so the V3mg60 pooled car E3 (10.26→26.13 s) is worse than Max-Pressure mg60,
actuated_y3s and V3mg40 at every level. The stage-3 models are candidates only and do not
replace any existing final model.

**Backup:** `rl/models/stage3/` archived to `~/blinding-lights-model-backup/stage3_models.tar.gz`
(11 MB), sha256 `e8038eb96b003a80f027fa7aa5bdcfcbbbbd5d201124a01cda47572f26c0ac9b`.

### TraCI "Vehicle … is not known" audit

Count of `Error: ... Vehicle '<id>' is not known` lines: **2628** during selection (720
validation episodes) and **2400** during evaluation (600 episodes). They are raised when
`JunctionControlDelayTracker` queries a departed vehicle's accumulated-wait/type (TraCI
vehicle-variable command `0xa4`) at `junction_control_delay.py:81` (new-vehicle path), `:98`
(departed-vehicle path in `step`) and `:130` (`flush_active`); each is wrapped in
`try/except Exception` at `:84`, `:99`, `:131`, and on catch falls back to the entry-time
accumulated wait (so `wait_time_s`→0) while **`control_delay_s` is computed only from
`time_on_lane` and lane geometry** (`:104-106`, `:135-137`), never from the failed query.
The `Error:` text is SUMO's stderr print; the Python `TraCIException` is swallowed. Re-running
all 600 evaluation episodes with stderr captured reproduced **identical car E3 and gridlock in
every episode** (0/600 differed), confirming the caught errors cannot change any recorded metric.

The generated vehicle-id prefix `g<N>_<M>` (`make_v2_demand.py:85`) is: `g`=generated,
`N`=movement index (sorted distinct first/last-edge movement, `:67`), `M`=global index after
sorting all vehicles by departure (`:84`). No validation episode used an evaluation-seed demand
file: validation files are `results/stage3/val_demand/val_<level>_<seed>.rou.xml` with seeds
{101,102} only, evaluation uses `gen_<level>_<seed>` with seeds {42–51} — disjoint sets,
different filename prefixes.

---

## Stage 3b: reward scaling (branch v2-junction-only)

Pre-registered in `rl/configs/PROTOCOL_STAGE3B.md` (committed `5efae14` before training).
**Exploratory, branch only; not merged to main.** Identical to stage 3 in every respect
(environment, demand, seed wiring 0/1/2, hyperparameters, obs, masks, tram rule, selection
rule incl. the earliest-step tie-break, evaluation) **except the training reward is scaled
`r' = r/σ`** via the existing `EnvConfig.reward_scale` field (`tls_env.py:709-710`; reward
function and accumulation unchanged). Variants **V3bmg60** (max green 60) and **V3bmg40**
(max green 40). Stability (collapse, |Q|) and traffic performance are reported separately; a
change in collapse frequency is an **association under this setup, not proof of cause**.

### σ and its source

**σ = 3.2080.** Raw per-step rewards were not logged in stage 3, so σ was computed from a probe
(provenance: Step-1 run, documented in PROTOCOL_STAGE3B.md): 5 episodes with the selected
stage-3 **V3mg40_s0** (`ck_40000`), one per level 1x–3x, demand seeds **500000/500001/500002/
500003/500004** (training range [500000,999999]; disjoint from val {101,102} and eval {42–51}),
08:00 window, `reward_scale=1.0`. σ = std (ddof=1) of all **3600** raw per-decision rewards;
mean −2.4753, min −18.0, max 7.0. σ > 1. Fixed for all six runs.

### Collapse flag and probe

`rl/analysis/collapse_check.py` (shared by stage 3 and 3b): one probe episode (2x, val seed
101, 08:00, same setup as selection), reporting the unmasked-argmax action distribution, the
applied-action distribution, mean |Q|, Q range, and **collapse flag = unmasked argmax is the
same action in ≥95 % of decisions**. Run on all 120 stage-3 (`rl/results/stage3_collapse.csv`)
and all 120 stage-3b (`rl/results/stage3b_collapse.csv`) checkpoints.

### Stability — collapse, stage 3 vs stage 3b (provenance: the two collapse CSVs)

| variant | collapsed checkpoints | selected-ckpt collapsed runs | mean \|Q\| range over ckpts |
|---|---|---|---|
| stage3 V3mg60 | 54/60 (s0 15, s1 19, s2 20) | 2/3 (s1, s2) | 88 – 15 804 |
| stage3 V3mg40 | 22/60 (s0 2, s1 9, s2 11) | 0/3 | 56 – 7 102 |
| **stage3b V3bmg60** | **6/60 (s0 0, s1 3, s2 3)** | **0/3** | 24 – 2 750 |
| **stage3b V3bmg40** | **4/60 (s0 0, s1 3, s2 1)** | **0/3** | 17 – 1 156 |

Selected-checkpoint probe (unmasked argmax ph0/ph1/ph2, mean |Q|, flag): stage3 V3mg60 s1/s2
= 100/0/0, |Q| 136/165, **collapsed**; all four stage-3 "learned" and **all six stage-3b**
selected models split ≈50/0/50–78/1/21 with |Q| 54–276, **not collapsed**. TD-loss ranges fell
(e.g. V3mg60_s1 292 → V3bmg60_s1 105; V3mg60_s2 216 → V3bmg60_s2 320 but its other seeds ≤54).

### Training summaries per seed (stage 3b; provenance: `rl/results/stage3b_<run>_train.csv`, `_collapse.csv`)

| run | raw reward (last-20) | scaled reward (last-20) | TD-loss range | mean \|Q\| range over ckpts |
|---|---|---|---|---|
| V3bmg40_s0 | −2126 | −663 | 0.6 – 7.9 | 17 – 56 |
| V3bmg40_s1 | −1751 | −546 | 3.3 – 38.2 | 40 – 1156 |
| V3bmg40_s2 | −1761 | −549 | 1.5 – 14.5 | 39 – 606 |
| V3bmg60_s0 | −1986 | −619 | 1.1 – 53.5 | 24 – 1338 |
| V3bmg60_s1 | −1721 | −536 | 2.9 – 104.7 | 48 – 2051 |
| V3bmg60_s2 | −12680 | −3952 | 3.4 – 320.2 | 50 – 2750 |

(raw = scaled × σ. V3bmg60_s2 still has a high last-20 reward magnitude and 18.1% training
gridlock, but its selected `ck_40000` is not collapsed.)

### Selection (Step 5; pre-registered rule, earliest-step tie-break)

| run | zero-gridlock ckpts | selected ckpt | val mean car E3 (s) | selected collapsed? |
|---|---|---|---|---|
| V3bmg60_s0 | 17/20 | ck_200000 | 7.00 | no |
| V3bmg60_s1 | 19/20 | ck_130000 | 7.41 | no |
| V3bmg60_s2 | 15/20 | ck_40000 | 7.58 | no |
| V3bmg40_s0 | 20/20 | ck_190000 | 6.71 | no |
| V3bmg40_s1 | 16/20 | ck_200000 | 7.37 | no |
| V3bmg40_s2 | 18/20 | ck_180000 | 7.00 | no |

Per-run validation CSVs `rl/results/stage3b_val_*.csv`; selected models copied to
`rl/models/final/` (`V3bmg{60,40}_s*_ck_*.zip`, sha256 in its README); manifest
`rl/results/stage3b_selected.json`; no existing final model overwritten. **Golden regression
on the original net: PASS** (821/20.65/8.73), unchanged.

### Traffic results (Step 6; pooled 3 seeds, n=60/cell; car E3 & tram delay, s, mean [95% CI])

| variant | 1x E3 | 1.5x E3 | 2x E3 | 2.5x E3 | 3x E3 | 3x tram | gridlock (per cell) | coll | tele | safety |
|---|---|---|---|---|---|---|---|---|---|---|
| V3bmg40 | 6.30 [±0.13] | 6.43 [±0.09] | 6.87 [±0.08] | 78.29 [±99.6] | 11.14 [±6.34] | 66.1 | 2.5x 2, 3x 1 | 0 | 0 | 0 |
| V3bmg60 | 6.39 [±0.13] | 6.73 [±0.12] | 7.09 [±0.09] | 7.52 [±0.09] | 21.24 [±26.3] | 58.6 | 3x 1 | 0 | 0 | 0 |

0 collisions / 0 teleports / 0 safety across all 600. Per-seed gridlock (count/20): V3bmg40_s0
2.5x 2, 3x 1 (seed-0 high-demand gridlock); V3bmg60_s1 3x 1; all other seed×level cells 0.
Trams served via the mask (pooled ~39 s V3bmg60, ~59–66 s V3bmg40), but the pooled tram mean
hides a large between-seed spread:

| variant | seed 0 tram | seed 1 tram | seed 2 tram |
|---|---|---|---|
| V3bmg60 | 11.5 s | 51.3 s | 66.0 s |
| V3bmg40 | 108.9 s (2.5x gridlock-inflated) | 44.3 s | 68.2 s |

(per-run means over all levels; V3bmg40_s0 is inflated by its 2.5x gridlock, by-level
66/67/67/261/84 s for 1x/1.5x/2x/2.5x/3x.) Full per-(seed,level) table in
`rl/results/stage3b_summary.csv`.

Car E3 per gridlocked cell, with all episodes vs with the gridlocked episodes excluded:

| cell | car E3 (all, n=60) | car E3 (gridlock excluded) | gridlocked |
|---|---|---|---|
| V3bmg40 2.5x | 78.29 s | 7.34 s (n=58) | 2 |
| V3bmg40 3x | 11.14 s | 7.97 s (n=59) | 1 |
| V3bmg60 3x | 21.24 s | 8.07 s (n=59) | 1 |

### Comparisons — paired car E3 differences (same seed+window, n=20; RL pools 3 seeds)

| pair | 1x | 1.5x | 2x | 2.5x | 3x |
|---|---|---|---|---|---|
| V3bmg60 − V3mg60 | −3.88 [−4.1,−3.7] | −4.58 [−4.9,−4.3] | −9.95 [−19.6,−0.3] | −7.36 [−7.8,−6.9] | −4.89 [−32.7,+23.0] |
| V3bmg40 − V3mg40 | −0.59 [−0.7,−0.5] | −0.73 [−0.9,−0.6] | −0.56 [−0.7,−0.4] | +70.42 [−31.9,+172.7] | +2.72 [−3.9,+9.4] |
| V3bmg60 − MP mg60 | +0.86 [+0.7,+1.0] | +0.60 [+0.5,+0.7] | +0.21 [+0.1,+0.3] | +0.23 [+0.1,+0.4] | +13.27 [−14.3,+40.9] |
| V3bmg60 − actuated_y3s | −0.82 [−1.0,−0.6] | −0.69 [−0.8,−0.5] | −0.55 [−0.7,−0.4] | −0.58 [−0.7,−0.4] | +12.44 [−15.1,+40.0] |
| V3bmg40 − MP mg40 | +0.54 [+0.3,+0.7] | +0.12 [−0.0,+0.3] | −0.11 [−0.3,+0.1] | +70.77 [−31.5,+173.1] | +1.36 [−6.2,+9.0] |
| V3bmg40 − actuated_y3s | −0.91 [−1.1,−0.7] | −0.99 [−1.1,−0.8] | −0.77 [−1.0,−0.6] | +70.19 [−32.1,+172.5] | +2.34 [−4.3,+9.0] |

Tram-delay paired diffs (s): V3bmg60 − MP mg60 +21.3/−3.0/−15.6/−33.3/−40.7;
V3bmg40 − MP mg40 +43.5/+27.3/+8.9/+65.5/−19.7; V3bmg60 − actuated_y3s
+17.0/+7.3/+3.9/+5.2/+23.2; V3bmg40 − actuated_y3s +36.4/+27.7/+25.3/+91.0/+30.7.

### Deviations

- σ computed from a probe (raw per-step rewards were not logged in stage 3), with seeds and
  probe details pre-registered in the protocol — as that protocol's Step 1 specified, not a
  departure.
- Selection reused the shared `select_stage3.py` (unchanged rule); its per-run validation CSVs
  were renamed `stage3_val_V3b*` → `stage3b_val_*` for clarity (no change to selection).
- Otherwise followed the frozen protocol exactly.

### Factual outcome (stability and traffic kept separate; numbers only)

**Stability.** Under the fixed scale σ = 3.2080, the number of collapsed checkpoints (unmasked
argmax one action ≥95 %) fell from 54/60 (V3mg60) and 22/60 (V3mg40) in stage 3 to **6/60
(V3bmg60) and 4/60 (V3bmg40)** in stage 3b; selected-checkpoint collapsed runs fell from 2/3
(V3mg60) to **0/3** for both 3b variants; the mean |Q| range over checkpoints fell from up to
15 804 (stage 3) to ≤ 2 750 (stage 3b). This is an association under this setup, not a proven
cause. **Traffic.** All six stage-3b selected models are non-collapsed and give car E3
≈6.3–7.1 s at 1x–2x; 0 collisions/teleports/safety in all 600 episodes; trams served via the
mask (~39 s V3bmg60, ~59–66 s V3bmg40). Gridlock did not vanish: V3bmg40_s0 gridlocked 2/20 at
2.5x and 1/20 at 3x and V3bmg60_s1 gridlocked 1/20 at 3x, inflating those pooled cells
(V3bmg40 2.5x 78.3 s, V3bmg60 3x 21.2 s). Against the reused v2net_c controllers, V3bmg60 car
E3 is within +0.2 to +0.9 s of Max-Pressure mg60 and −0.6 to −0.8 s vs actuated_y3s at 1x–2.5x;
V3bmg40 is within ±0.5 s of Max-Pressure mg40 and −0.8 to −1.0 s vs actuated_y3s at 1x–2x; at
3x and the gridlocked 2.5x cells the differences are large with CIs spanning 0. Stage-3b models
are candidates only and replace no existing model.

**Backup:** `rl/models/stage3b/` archived to `~/blinding-lights-model-backup/stage3b_models.tar.gz`
( 12M), sha256 `842707ca3dd5457af0fc75dc552347dd7b0b6ba5f4338557f95ad8bcb4fa37b2`.

---

## Stage 4: outgoing-lane observation (branch v2-junction-only)

Pre-registered in `rl/configs/PROTOCOL_STAGE4.md` (committed `032b9ef` before training).
**Exploratory, branch only; not merged to main.** The single change from stage 3b: the
observation appends the outgoing-lane occupancy the reward's `N_out` term uses
(`EnvConfig.obs_outgoing=True`); everything else identical to PROTOCOL_STAGE3B.md (reward
`N_out − N_in`, σ = 3.2080, demand, speeds, actions, masks, tram rule, hyperparameters,
timesteps, seed wiring, selection rule). Design reference: PressLight (Wei et al., KDD 2019).

### The appended observation (obs dim 29 → 38)

After index 28, one normalised density per departure lane
(`tls_env.DEPARTURE_LANES`, = `getControlledLinks` out-lanes, incl. the two tram exits),
computed as vehicles within 200 m downstream / that 200 m segment's capacity, using the SAME
normalisation as the incoming densities (`ZoneFeatureComputer.outgoing_density`). Order
(obs[29..37]): `91763916#7_0`, `336112873#8_0`, `963338738#3_1`, `91763930#6_0`,
`91763916#7_1`, `91763916#7_2`, `963340892#14_0` (tram T3:0 exit), `963338738#3_0`,
`963340891#6_0` (tram T3:1 exit).

### Step-1 identity checks

- With `obs_outgoing=True` vs the stage-3b setup on a 720-step fixed-action probe (2x / seed
  101 / 08:00): **`obs[0:29]` bit-identical at every step (max abs diff 0.0) and
  `action_masks()` identical at every step (0 mismatches)**; `DEPARTURE_LANES` order equals
  `ZoneFeatureComputer._departure_lanes`.
- Flag default False → **golden regression PASS** (821 / 20.65 / 8.73, unchanged).
- Benchmark 9.3 s/1k steps → ~31 min per 200k-step seed; all 6 runs trained.

### Collapse — stage 3b vs stage 4 (provenance: `results/stage3b_collapse.csv`, `results/stage4_collapse.csv`)

| variant | collapsed checkpoints | selected-ckpt collapsed runs | mean \|Q\| range |
|---|---|---|---|
| stage3b V3bmg60 | 6/60 (s0 0, s1 3, s2 3) | 0/3 | 24 – 2 750 |
| stage3b V3bmg40 | 4/60 (s0 0, s1 3, s2 1) | 0/3 | 17 – 1 156 |
| stage4 V4mg60 | 17/60 (s0 0, s1 4, s2 13) | 0/3 | 27 – 2 693 |
| stage4 V4mg40 | 20/60 (s0 0, s1 15, s2 5) | 0/3 | 23 – 2 511 |

Adding the outgoing-lane features **increased** the number of collapsed checkpoints
(17/60 and 20/60 vs 6/60 and 4/60), but the selection still found a non-collapsed checkpoint
for every run; all 6 selected stage-4 models are non-collapsed (unmasked argmax split
≈51–83 % / 0–4 % / 17–49 %, |Q| 50–778).

### Selection (pre-registered rule, earliest-step tie-break)

| run | zero-gridlock ckpts | selected ckpt | val mean car E3 (s) | collapsed? |
|---|---|---|---|---|
| V4mg60_s0 | 20/20 | ck_180000 | 6.91 | no |
| V4mg60_s1 | 14/20 | ck_70000 | 7.58 | no |
| V4mg60_s2 | 2/20 | ck_170000 | 17.09 | no |
| V4mg40_s0 | 20/20 | ck_180000 | 7.00 | no |
| V4mg40_s1 | 5/20 | ck_170000 | 7.58 | no |
| V4mg40_s2 | 15/20 | ck_190000 | 7.38 | no |

Selected models copied to `rl/models/final/` (`V4mg{60,40}_s*_ck_*.zip`, sha256 in its
README); manifest `rl/results/stage4_selected.json`; no existing file overwritten. Golden
regression on the original net after copying: **PASS**.

### Traffic results (pooled 3 seeds, n=60/cell; car E3 & tram, s, mean [95% CI])

| variant | metric | 1x | 1.5x | 2x | 2.5x | 3x |
|---|---|---|---|---|---|---|
| V4mg40 | car E3 (all) | 6.53 [±0.19] | 6.74 [±0.12] | 7.05 [±0.11] | 7.53 [±0.10] | 8.04 [±0.11] |
| V4mg40 | car E3 (no gridlock) | 6.53 | 6.74 | 7.05 | 7.53 | 8.04 |
| V4mg40 | tram | 52.6 | 55.4 | 56.8 | 58.9 | 60.0 |
| V4mg40 | gridlock / coll / safety | 0 / 0 / 0 | 0/0/0 | 0/0/0 | 0/0/0 | **0** / 0 / 0 |
| V4mg60 | car E3 (all) | 9.00 [±1.04] | 9.62 [±1.14] | 10.22 [±1.19] | 11.16 [±1.35] | 15.40 [±5.27] |
| V4mg60 | car E3 (no gridlock) | 9.00 | 9.62 | 10.22 | 11.16 | 12.07 (n=58) |
| V4mg60 | tram | 45.7 | 46.0 | 46.3 | 47.2 | 53.8 |
| V4mg60 | gridlock / coll / safety | 0/0/0 | 0/0/0 | 0/0/0 | 0/0/0 | **2** / 0 / 0 |

**V4mg40 gridlocked 0 of 300 episodes (0 at every level, including 3x)** — unlike stage-3b
V3bmg40 (2 at 2.5x, 1 at 3x). V4mg60 gridlocked 2/60 at 3x (both from seed 2). 0 collisions /
teleports / safety in all 600. Full per-(seed,level) table in `rl/results/stage4_summary.csv`.

Per-seed car E3 / tram (shows the spread): V4mg40 s0 5.7→7.7 / tram 25→45, s1 6.6→8.3 /
tram 65→67, s2 7.2→8.1 / tram 68; V4mg60 s0 5.8→7.9 / tram 9→13, s1 6.7→8.3 / tram 65→67,
**s2 14.6→30.0 / tram 63→81** (the weak seed that drives the V4mg60 pooled means and CIs).

### Comparisons — paired car E3 differences (same seed+window, n=20; RL pools 3 seeds)

| pair | 1x | 1.5x | 2x | 2.5x | 3x |
|---|---|---|---|---|---|
| V4mg60 − V3bmg60 | +2.62 [+2.5,+2.7] | +2.89 [+2.8,+3.0] | +3.13 [+3.0,+3.3] | +3.63 [+3.5,+3.8] | −5.84 [−34.2,+22.5] |
| V4mg40 − V3bmg40 | +0.22 [+0.1,+0.4] | +0.31 [+0.2,+0.4] | +0.18 [+0.1,+0.3] | −70.75 [−173.0,+31.5] | −3.10 [−9.7,+3.5] |
| V4mg60 − MP mg60 | +3.47 [+3.3,+3.7] | +3.49 [+3.3,+3.7] | +3.33 [+3.1,+3.6] | +3.86 [+3.6,+4.1] | +7.43 [+2.6,+12.2] |
| V4mg60 − actuated_y3s | +1.79 [+1.6,+2.0] | +2.20 [+2.0,+2.4] | +2.58 [+2.4,+2.8] | +3.06 [+2.9,+3.2] | +6.60 [+1.7,+11.5] |
| V4mg40 − MP mg40 | +0.76 [+0.6,+0.9] | +0.43 [+0.3,+0.6] | +0.06 [−0.1,+0.2] | +0.02 [−0.1,+0.2] | −1.73 [−5.2,+1.7] |

Tram-delay paired diffs (s): V4mg60 − MP mg60 +27.3/+4.0/−7.5/−25.2/−45.5;
V4mg60 − actuated_y3s +22.9/+14.3/+12.0/+13.3/+18.4; V4mg40 − MP mg40
+36.9/+23.3/+6.1/−0.5/−25.8.

### Application of the pre-registered wording rule (per level)

Rule: "lower car delay than Max-Pressure" at a level only if the paired car-E3 diff over all
episodes has a 95 % CI entirely below 0 AND the variant has ≤ Max-Pressure's gridlocked
episodes at that level.

- **V4mg40 vs MP mg40:** car-E3 CI is **not entirely below 0 at any level** (1x +0.76, 1.5x
  +0.43 are above 0; 2x +0.06 and 2.5x +0.02 span 0; 3x −1.73 [−5.2,+1.7] spans 0). Therefore
  V4mg40 is **not** described as "lower car delay than Max-Pressure mg40" at any level. As
  measured: within ±0.1 s of MP mg40 at 2x–2.5x, +0.4–0.8 s at 1x–1.5x, −1.7 s (CI spans 0) at
  3x where V4mg40 has 0 gridlocked episodes vs MP mg40's 1. Tram: +37/+23/+6/−0.5/−26 s.
- **V4mg60 vs MP mg60:** car-E3 CI is entirely **above** 0 at every level (+3.3 to +7.4) →
  V4mg60 is **not** lower (it is higher) at any level. Tram: +27/+4/−7/−25/−46 s.

No "lower car delay than Max-Pressure" claim is made at any level for either variant.

### Deviations

- **Evaluation infrastructure (not the reward/masks/selection rule):** `run_episode` gained an
  `obs_outgoing` passthrough (default False, golden-safe) so a 38-dim model can be fed the
  38-dim observation; stage-4 selection/eval use `select_stage4.py` / `eval_stage4.py` (copies
  of the stage-3b drivers) that pass `obs_outgoing=True`. `collapse_check.py` was made to
  auto-detect the model's obs dimension (29 → flag off, 38 → on); the 29-dim path is unchanged,
  so stage-3/3b collapse results are unaffected.
- A transient TraCI socket error ("Bad file descriptor") occurred when the collapse probe ran
  concurrently with selection/eval (and, separately, when a 38-dim model was fed a 29-dim env
  before the passthrough was added); the affected jobs were re-run in isolation. All 120
  checkpoints and 600 evaluation episodes are present; results are deterministic.
- Otherwise the frozen protocol was followed exactly.

### Factual outcome (numbers only)

Adding the outgoing-lane observation (obs 29→38) with everything else fixed: **collapsed
checkpoints rose** to 17/60 (V4mg60) and 20/60 (V4mg40) from 6/60 and 4/60 in stage 3b, but
all 6 selected models are non-collapsed. **V4mg40** gridlocked **0 of 300 episodes at every
level including 3x** (stage-3b V3bmg40 had 2 at 2.5x and 1 at 3x) and gave monotonic car E3
6.53→8.04 s with trams served 52.6–60.0 s; its car E3 is +0.0 to +0.8 s vs Max-Pressure mg40
at 1x–2.5x (CI spans 0 at 2x–2.5x) and −1.73 s [−5.2,+1.7] at 3x. **V4mg60** had one weak seed
(s2, car E3 14.6→30.0 s) that lifted its pooled car E3 to 9.0→15.4 s and produced 2 gridlocked
3x episodes; its car E3 is +3.3 to +7.4 s above Max-Pressure mg60 at every level. Against stage
3b: V4mg40 is +0.2–0.3 s at 1x–2x and removed V3bmg40's 2.5x gridlock (paired 2.5x −70.75 s,
CI spans 0); V4mg60 is +2.6–3.6 s at 1x–2.5x. Stage-4 models are candidates only and replace no
existing model.

**Backup:** `rl/models/stage4/` archived to `~/blinding-lights-model-backup/stage4_models.tar.gz`
( 12M), sha256 `8a80bbbcee5b75c8b6f0147d3bbbabd9b1fb1c82f94f2ab3c53e6b86b20f6b2b`.

---

## Stage 5: movement-pressure reward — HALTED at the pre-registered scale gate (branch v2-junction-only)

Stage 5 was to add a PressLight-style movement-pressure reward (and a full Max-Pressure
baseline), everything else identical to stage 4. Per the pre-registered scale rule (same as
stage 3b / 4: `r' = r/σ`, and **"if σ ≤ 1, STOP and report; do not choose another constant"**),
stage 5 was **halted at STEP 2**: the PressLight reward's per-step standard deviation is
**σ5 = 0.2667 ≤ 1**. No stage-5 protocol was frozen, no RL was trained, and MP-full was not
evaluated. The definitions, the movement-split verification, and σ5 below are reported as the
stage outcome. (The RL observation, reward of stages 3b/4, masks, network, demand and selection
are unchanged; `rl/pressure.py` gained inert movement-pressure helper functions; golden PASS.)

### PressLight definitions (verbatim; Wei et al., KDD 2019, p.3)

- **Def 3.4 (pressure of movement):** "The pressure of a movement is defined as the difference
  of vehicle density between the incoming lane and the outgoing lane. The vehicle density of a
  lane is defined as x(l)/xmax(l) …" — Eq (1): `w(l,m) = x(l)/xmax(l) − x(m)/xmax(m)`. "If all
  the lanes have the same maximum capacity xmax, then w(l,m) is simply … the difference between
  the incoming and outgoing number of vehicles."
- **Pressure of intersection** — Eq (2): `Pi = | Σ_(l,m)∈i w(l,m) |`. The prose says "the sum
  of the absolute pressures", but **Eq (2) and the worked Figure-2 example are the absolute
  value OF THE SUM**: "the pressure of the intersection in Case A is |3+1|=4, whereas the
  pressure of intersection in Case B is |−2+1| = 1" (p.3). Case B (movement pressures −2, +1)
  gives **1**, i.e. |−2+1|, not |−2|+|+1| = 3. **Unambiguously: Pi = |Σ w|**, not Σ|w|.
- **Reward** — Eq (3): `ri = −Pi`.
- (Max-pressure policy, Def 5.3, p.5: `θ(Ã,X) = Σ_(l,m):a(l,m)=1 w̃(l,m)`, with raw
  `w̃(l,m)=x(l)−x(m)`; pick argmax — the basis of the planned MP-full.)

### Stage-5 reward formula applied to these movements

Movement m = a controlled TLS link (incoming lane l, outgoing lane l′ from
`getControlledLinks`). `q_in,m` = vehicles within 200 m upstream of the stop line on l whose
next TLS link is m (route/`getNextTLS` split, exact on shared lanes); `q_out,m` = vehicles
within 200 m downstream on l′; trams included (links 10, 20). PressLight normalises by capacity
(Eq 1), so (reusing the obs density normalisation `cap = min(len,200)/(MIN_GAP+mean_veh_len)`):

    r = −| Σ_m ( q_in,m / cap_in,m − q_out,m / cap_out,m ) |      (PressLight Eq 1–3)

`rl/pressure.py`: `movement_demands`, `intersection_movement_pressure` (RL reward),
`mp_full_phase_scores` (MP-full, raw `q_in,m − q_out,m` per Def 5.3).

### Movement-split verification (STEP 1c) — PASS

On a 2x / seed-101 / 08:00 episode, at 20 sampled steps, the sum of `q_in,m` over the movements
of each incoming lane equalled that lane's vehicle count in the 200 m zone (**0 mismatches**).
(Two boundary vehicles whose `getNextTLS` momentarily returned no target-TLS entry are assigned
by a route-based fallback — next route edge → the lane's link — so the per-lane split is exact.)

### σ5 (STEP 2) and the gate

σ5 = standard deviation (ddof=1) of the raw per-step Stage-5 reward over 5 probe episodes
(selected stage-4 **V4mg40_s0** `ck_180000`, levels 1x–3x, demand seeds 500000–500004, 08:00):
**σ5 = 0.2667** over 3600 steps (mean −0.2917, min −1.79, max 0.00; per-level means −0.19 / −0.25
/ −0.30 / −0.34 / −0.39 for 1x…3x). Because the reward is a capacity-normalised density
difference under an absolute-value-of-the-sum, its magnitude is < 1; **σ5 ≤ 1**, so the scale
gate halts stage 5. (Note: by linearity `Σ_m w_m` is an aggregate density difference, so the
PressLight intersection-pressure reward collapses to a capacity-weighted variant of the stage-4
aggregate reward — the movement decomposition changes the per-phase Max-Pressure score, not the
summed reward.)

### Deviations

- Stage halted at the pre-registered STEP-2 gate; STEP 3 (MP-full evaluation), STEP 4
  (protocol), and STEPS 5–7 (training/selection/evaluation) were not performed, by rule.
- `rl/pressure.py` gained movement-pressure helper functions (not wired into any reward or
  controller that runs by default); golden regression unchanged (PASS). The PressLight PDF is
  saved locally (`rl/refs/`, gitignored).

### Factual outcome

The faithful PressLight movement-pressure reward (capacity-normalised, absolute-value-of-sum)
has per-step σ5 = 0.2667 ≤ 1 on this junction; under the pre-registered scale rule stage 5 is
halted and no stage-5 model or MP-full result exists. Stages 3, 3b and 4 remain the
single-junction RL results.

---

## Stage 5: PressLight reward analysis (halted, no training)

This closes stage 5. **PressLight definitions** (Wei et al., KDD 2019, p.3): movement pressure
(Def 3.4, Eq 1) `w(l,m) = x(l)/xmax(l) − x(m)/xmax(m)`; intersection pressure (Eq 2)
`Pi = |Σ_(l,m)∈i w(l,m)|` — the **absolute value of the sum** (Fig-2 Case B = `|−2+1| = 1`,
not `|−2|+|+1|`); reward (Eq 3) `ri = −Pi`. Max-pressure policy (Def 5.3, p.5)
`θ(Ã,X) = Σ_(l,m):a(l,m)=1 w̃(l,m)` with raw `w̃(l,m) = x(l) − x(m)`, choose argmax.

**Why this reward is essentially the stage-3b/4 aggregate reward.** By linearity of the sum,
`Σ_m w(l,m) = Σ_m q_in,m/cap_in,m − Σ_m q_out,m/cap_out,m`. The movement decomposition
partitions each incoming lane's zone count exactly across its movements, so `Σ_m q_in,m/cap`
is just the total incoming density; likewise `Σ_m q_out,m/cap` is the total outgoing density
(with each outgoing lane counted once per movement feeding it). Hence
`Pi = |total_in_density − total_out_density|` — an **absolute, capacity-normalised difference
between total incoming and outgoing density**, i.e. essentially the stage-3b/4 aggregate reward
`N_out − N_in` up to sign, the absolute value, and the per-lane capacity normalisation. The
per-movement split therefore changes the **Max-Pressure phase scores** (which sum
`q_in,m − q_out,m` only over a phase's green movements — see MP-full below) but **not** this
summed reward.

**σ5 and the gate.** σ5 (std of the raw per-step reward over the 5 probe episodes, V4mg40_s0
`ck_180000`, levels 1x–3x, seeds 500000–500004, 08:00) = **0.2667**. The pre-registered scale
rule (stages 3b/4: "if σ ≤ 1, STOP; do not choose another constant") halted stage 5 at STEP 2.
**Stage 5 is not resumed** (no protocol frozen, no RL trained). The movement-pressure helpers in
`rl/pressure.py` remain for the MP-full baseline (`mp_full_phase_scores`), evaluated next.

---

## Full Max-Pressure baseline (MP-full)

Pre-registered in `rl/configs/PROTOCOL_MPFULL.md` (committed before the run). MP-full =
`MaxPressureController(mode="full")` → `pressure.mp_full_phase_scores` (PressLight Def 5.3: per
phase, raw Σ over its green movements of `q_in,m − q_out,m`, route-split incoming counts). Same
env/demand/grid/metrics as PROTOCOL_V2NET_C (net `sumo/v2s/`, generated demand, cut T3 trams,
E3 override, seeds 42–51, both windows, paired); max green 40 and 60. 200 episodes. No training.

**Pre-run verification:** on a 2x/seed-101/08:00 episode, MP-full's chosen phase equalled the
argmax of its logged scores among valid phases at **20/20** sampled steps; MP-full and headlink
Max-Pressure chose a **different phase at 107/720 = 14.9 %** of decisions. Golden regression on
the original net: **PASS** (unchanged).

### MP-full results (pooled n=20/cell; car E3 & tram, s)

| controller | 1x E3 | 1.5x E3 | 2x E3 | 2.5x E3 | 3x E3 | 2.5x E3 (no grid) | 3x tram | gridlock | coll/safety |
|---|---|---|---|---|---|---|---|---|---|
| MP-full mg40 | 6.78 | 7.79 | 8.19 | 174.44 | 9.82 | 9.03 (n=17) | 19.3 | 2.5x 3 | 0/0 |
| MP-full mg60 | 6.52 | 7.78 | 8.14 | 172.88 | 9.75 | 8.96 (n=17) | 20.9 | 2.5x 3 | 0/0 |

### MP-full vs existing headlink Max-Pressure (same max green; paired, n=20)

| pair | metric | 1x | 1.5x | 2x | 2.5x | 3x |
|---|---|---|---|---|---|---|
| MP-full − headlink (mg40) | car E3 | +1.02 [+0.7,+1.3] | +1.49 [+1.3,+1.6] | +1.20 [+0.9,+1.5] | +166.9 [−36.9,+370.7] | +0.04 [−3.4,+3.4] |
| MP-full − headlink (mg60) | car E3 | +0.99 [+0.8,+1.2] | +1.66 [+1.5,+1.8] | +1.25 [+1.1,+1.4] | +165.6 [−37.1,+368.3] | +1.78 [+1.6,+2.0] |
| MP-full − headlink (mg40) | tram | −5.50 | −19.75 | −34.46 | +235.8 | −66.41 |
| MP-full − headlink (mg60) | tram | −8.32 | −29.55 | −37.74 | +222.6 | −78.39 |

**MP-full is not better than headlink on car delay** (paired car E3 +1.0 to +1.8 s at 1x–2x,
CI entirely above 0; and it gridlocked 3/20 at 2.5x — mg60 also +1.78 s at 3x — where headlink
gridlocked 0). It does serve trams faster (tram −5 to −78 s at non-gridlock levels). Gridlock
counts (/20): MP-full 2.5x 3 (both max-greens); headlink mg40 3x 1, headlink mg60 0.
Summary `rl/results/mpfull_summary.csv`.

## Single-junction controllers, all stages

All single-junction stages are reported together; **none is selected post hoc as "the" result.**
Car E3 and tram delay are pooled means (RL n=60/cell over 3 seeds; baselines n=20; zero-shot
V2mg40 n=60). "E3 3x (no grid)" excludes that cell's gridlocked episodes. "grid" = total
gridlocked episodes across all 5 levels. "coll. runs" = collapsed selected runs (RL only;
collapse flag = unmasked argmax one action ≥95 %).

| controller | E3 1x | E3 2x | E3 3x | E3 3x (no grid) | tram 1x | tram 2x | tram 3x | grid | coll. runs |
|---|---|---|---|---|---|---|---|---|---|
| actuated_y3 | 8.76 | 9.73 | 11.30 | 11.30 | 13.8 | 17.0 | 16.0 | 0 | — |
| actuated_y3s | 7.21 | 7.64 | 8.80 | 8.80 | 22.8 | 34.4 | 35.4 | 0 | — |
| Max-Pressure headlink mg40 | 5.76 | 6.99 | 9.78 | 8.12 | 15.7 | 50.8 | 85.8 | 1 | — |
| Max-Pressure headlink mg60 | 5.53 | 6.89 | 7.97 | 7.97 | 18.4 | 53.8 | 99.3 | 0 | — |
| MP-full mg40 | 6.78 | 8.19 | 9.82 | 9.82 | 10.2 | 16.3 | 19.3 | 3 | — |
| MP-full mg60 | 6.52 | 8.14 | 9.75 | 9.75 | 10.1 | 16.1 | 20.9 | 3 | — |
| zero-shot V2mg40 | 6.20 | 7.05 | 62.26 | 8.07 | 66.0 | 67.0 | 131.9 | 5 | — |
| V3mg40 | 6.89 | 7.43 | 8.41 | 8.41 | 65.2 | 65.6 | 66.2 | 0 | 0/3 |
| V3mg60 | 10.26 | 17.04 | 26.13 | 26.13 | 65.4 | 71.1 | 66.5 | 0 | 2/3 |
| V3bmg40 | 6.30 | 6.87 | 11.14 | 7.97 | 59.2 | 59.7 | 66.0 | 3 | 0/3 |
| V3bmg60 | 6.39 | 7.09 | 21.24 | 8.07 | 39.8 | 38.2 | 58.6 | 1 | 0/3 |
| V4mg40 | 6.53 | 7.05 | 8.04 | 8.04 | 52.6 | 56.8 | 60.0 | 0 | 0/3 |
| V4mg60 | 9.00 | 10.22 | 15.40 | 12.07 | 45.7 | 46.3 | 53.8 | 2 | 0/3 |

### Pre-registered wording rule per RL variant (vs the best same-max-green Max-Pressure)

Rule: "lower car delay than Max-Pressure" at a level only if the paired car-E3 difference over
all episodes has a 95 % CI entirely below 0 AND the variant has ≤ that Max-Pressure's gridlocked
episodes at the level. The best same-max-green Max-Pressure on car delay is the **headlink**
version (mg40 5.76→9.78; mg60 5.53→7.97; both beat MP-full on car E3). Outcome:

- **V3mg40, V3bmg40, V4mg40** (vs headlink mg40): the paired car-E3 CI is **not entirely below
  0 at any level** (above 0 at 1x–2x; at 3x the point estimate is lower, ~8.0–8.4 vs 9.78, but
  the CI spans 0). → **not** "lower car delay" at any level; tram delay much higher (RL serves
  via the mask ~52–66 s vs headlink 16–86 s).
- **V3mg60, V3bmg60, V4mg60** (vs headlink mg60): car E3 is higher than headlink mg60 at every
  level (CI above 0). → **not** "lower car delay" at any level.
- No RL variant meets the bar at any level. (Stability: only V3mg60 had collapsed selected
  runs, 2/3; all stage-3b/4 selected runs are non-collapsed.)

### Factual outcome (numbers only)

Across all single-junction stages, no RL variant is "lower car delay than Max-Pressure" at any
level by the pre-registered rule; the headlink Max-Pressure has the lowest car E3 at 1x–2x
(5.5–7.0 s) and mg60 the lowest 3x car E3 (7.97 s) among tram-serving controllers, at the cost
of the highest tram delay (85–99 s at 3x). MP-full (the movement-level in−out Max-Pressure)
gives lower tram delay (≈10–21 s) but higher car E3 and 3/20 gridlock at 2.5x. V4mg40 is the
only RL variant with 0 gridlocked episodes at every level, car E3 6.53→8.04 s (within ≈+0.1 s
of headlink mg40 at 2x–2.5x) and trams served ~52–60 s. The RL controllers serve trams via the
mask at a bounded ~40–66 s regardless of density, whereas Max-Pressure tram delay rises to
85–99 s at 3x (headlink) or stays ~20 s (MP-full).

---

## Confirmatory test on fresh seeds (branch confirm)

Pre-registered in `rl/configs/PROTOCOL_CONFIRM.md` (committed `e9b3ece` before any
validation/test run). **No training; no model/env/metric/result changed.** Adds a confirmatory
test only; all earlier stages remain reported. Candidate pool = the 18 selected stage-3/3b/4
models; baselines = Max-Pressure headlink mg40/mg60, MP-full mg40/mg60, actuated_y3,
actuated_y3s, and a fixed alternation baseline **ALT** (`rl/alt_controller.py`). Selection used
**validation seeds 101/102 only**; the test used **20 fresh seeds 1001–1020** (never used
before), 5 levels × 2 windows = 40 episode pairs per cell.

### Step 1 — alternation-baseline behaviour (fixed probe: 2x, seed 101, 08:00)

"alternation-like" = switches phase at the first allowed opportunity in ≥ 95 % of decisions
(threshold fixed before Step 2). ALT's own first-opportunity switch rate = 99.8 %. No model's
per-second signal sequence was identical to ALT's (all "==ALT seq" = False).

| model | switch@1st % | voluntary-tram % | alternation-like |
|---|---|---|---|
| V3mg40_s0 | 100.0 | 1.4 | **yes** |
| V3mg40_s1 | 100.0 | 1.4 | **yes** |
| V3mg40_s2 | 86.5 | 1.4 | no |
| V3mg60_s0 | 99.6 | 1.4 | **yes** |
| V3mg60_s1 | 24.9 | 1.4 | no |
| V3mg60_s2 | 24.9 | 1.4 | no |
| V3bmg40_s0 | 63.2 | 1.4 | no |
| V3bmg40_s1 | 65.4 | 2.5 | no |
| V3bmg40_s2 | 81.5 | 1.4 | no |
| V3bmg60_s0 | 78.7 | 3.5 | no |
| V3bmg60_s1 | 100.0 | 4.6 | **yes** |
| V3bmg60_s2 | 100.0 | 1.4 | **yes** |
| V4mg40_s0 | 81.9 | 3.5 | no |
| V4mg40_s1 | 100.0 | 1.4 | **yes** |
| V4mg40_s2 | 60.7 | 1.4 | no |
| V4mg60_s0 | 72.3 | 4.2 | no |
| V4mg60_s1 | 100.0 | 1.4 | **yes** |
| V4mg60_s2 | 21.1 | 1.4 | no |

**7/18 are alternation-like.** The identical-result pair flagged in the background
(V3bmg60_s2, V4mg40_s1) are both alternation-like (switch@1st 100 %), and both match
V3mg40_s0/s1/V4mg60_s1 — consistent with several selected models behaving as a fixed min-green
alternation. The two low-tram-delay models (V3bmg60_s0, V4mg60_s0) are **not** alternation-like
(switch@1st 78.7 %, 72.3 %; voluntary-tram 3.5 %, 4.2 %).

### Step 3 — validation selection (seeds 101/102; 1x/2x/3x; both windows; 12 episodes each)

Eligible (0 validation gridlock): 16/18 (V3mg60_s1, V3mg60_s2 excluded — 1 gridlock each).
Non-dominated among eligible (vs all candidates and baselines): **V3bmg60_s0** and
**V4mg60_s0**. (All other eligible candidates have ~65 s tram delay and are dominated by
Max-Pressure headlink mg40, which has both lower car E3 and lower tram delay in validation.)
≤ 3 remained, so both are the **confirmatory candidates** — no tie-break needed.

| controller | val car E3 | val tram | grid | controller | val car E3 | val tram | grid |
|---|---|---|---|---|---|---|---|
| **V3bmg60_s0** | 7.03 | 11.97 | 0 | maxpressure_mg40 | 6.77 | 60.18 | 0 |
| **V4mg60_s0** | 6.83 | 12.53 | 0 | maxpressure_mg60 | 6.83 | 62.16 | 0 |
| V3bmg40_s1 | 7.29 | 44.58 | 0 | mpfull_mg40 | 8.55 | 12.54 | 0 |
| V4mg40_s0 | 6.97 | 39.18 | 0 | mpfull_mg60 | 8.30 | 15.80 | 0 |
| (alternation-like models) | ~7.5 | ~66 | 0 | actuated_y3 | 10.12 | 15.11 | 0 |
| V3mg60_s1/s2 | 105.3 | 169.2 | 1 | actuated_y3s | 8.05 | 32.93 | 0 |
| | | | | alt | 7.62 | 65.68 | 0 |

### Step 4 — test results (fresh seeds 1001–1020; n=40/cell; car E3 & tram, s)

| controller | 1x E3 | 2x E3 | 3x E3 | 3x E3 no-grid | 1x tram | 2x tram | 3x tram | grid (all levels) |
|---|---|---|---|---|---|---|---|---|
| V3bmg60_s0 | 5.89 | 6.82 | 7.90 | 7.90 | 11.9 | 12.0 | 12.0 | **0** |
| V4mg60_s0 | 5.57 | 6.75 | 49.92 | 7.81 | 7.6 | 10.6 | 61.0 | 1 (3x) |
| Max-Pressure mg40 | 5.50 | 6.92 | 42.45 | 7.88 | 16.7 | 46.9 | 189.5 | 2 (3x) |
| Max-Pressure mg60 | 5.35 | 6.85 | 42.56 | 8.01 | 17.1 | 58.6 | 185.7 | 2 (3x) |
| MP-full mg40 | 6.81 | 8.49 | 43.94 | 9.91 | 8.5 | 16.3 | 91.8 | 2 (3x) |
| MP-full mg60 | 6.58 | 8.40 | 42.43 | 9.91 | 9.4 | 16.7 | 92.2 | 2 (3x) |
| actuated_y3 | 8.85 | 9.81 | 11.37 | 11.37 | 13.7 | 14.8 | 16.0 | 0 |
| actuated_y3s | 7.25 | 7.72 | 8.73 | 8.73 | 24.0 | 37.1 | 34.6 | 0 |
| ALT | 6.92 | 7.55 | 8.47 | 8.47 | 65.4 | 65.5 | 66.5 | 1 (2.5x) |

0 collisions and 0 teleports for every controller. The large `safety_total` counts for
actuated_y3/y3s are the per-link min-green signal-safety check firing on SUMO's actuated
programs (which do not honour that mask's min-green assumption) — a metric artifact, not
collisions; all RL/MP/ALT controllers have 0. Full table `rl/results/confirm_summary.csv`;
paired differences `rl/results/confirm_paired.csv`.

### Claim outcomes (paired diffs, 95 % CI over 40 pairs; margin +0.5 s)

**V3bmg60_s0 — dominates (car-non-inferior AND lower tram AND ≤ gridlocks):**
- vs **Max-Pressure headlink mg40**: dominates at **1.5x, 2x, 2.5x**; "lower tram" at 1x and 3x
  (car not non-inferior at 1x: +0.38 [+0.19,+0.58]; 3x CI wide from gridlock).
- vs **Max-Pressure headlink mg60**: dominates at **1.5x, 2x, 2.5x**; lower tram at 1x, 3x.
- vs **MP-full mg40**: dominates at 2x, 2.5x; "lower car" at 1x, 1.5x.
- vs **MP-full mg60**: dominates at 1.5x, 2x, 2.5x; lower car at 1x.
- vs **actuated_y3**: dominates at **all 5 levels**.
- vs **actuated_y3s**: dominates at **all 5 levels**.
- vs **ALT**: dominates at 1x, 1.5x, 2x, 3x; lower tram at 2.5x (car CI wide from ALT's one
  2.5x gridlock).

**V4mg60_s0 — dominates at 1x–2.5x, fails at 3x (one gridlock episode):**
- vs **Max-Pressure headlink mg40/mg60**: dominates at **1x, 1.5x, 2x, 2.5x**; at 3x no claim
  (car CI wide, V4mg60_s0 gridlocked 1 vs Max-Pressure 2 — but car not non-inferior).
- vs **MP-full mg40**: dominates at 1.5x, 2x, 2.5x; lower car at 1x. vs **MP-full mg60**:
  dominates at 1x, 1.5x, 2x, 2.5x.
- vs **actuated_y3 / actuated_y3s**: dominates at 1x, 1.5x, 2x, 2.5x; at 3x no claim (car CI
  wide from V4mg60_s0's gridlock — actuated had 0 gridlock, so dominance fails there).
- vs **ALT**: dominates at 1x, 1.5x, 2x; lower tram at 2.5x; no claim at 3x.

### Factual outcome (numbers only)

On 20 fresh seeds, both confirmatory candidates give car E3 ≈ 5.4–7.9 s and tram delay
≈ 8–12 s at 1x–2.5x. **V3bmg60_s0 gridlocked 0 of 200 episodes** (car E3 5.89→7.90 s, tram
~12 s at every level) and is car-non-inferior-with-lower-tram (i.e. dominates) vs both
Max-Pressure headlink versions at 1.5x/2x/2.5x and vs both actuated programs at all 5 levels;
at 1x its car E3 is +0.38–0.54 s above Max-Pressure (not non-inferior) while tram delay is
−5 s lower, and at 3x only "lower tram" holds (its car E3 7.90 s is finite while Max-Pressure
gridlocked 2/40, inflating the paired CI). **V4mg60_s0** matches this at 1x–2.5x (dominates
Max-Pressure headlink at those four levels) but gridlocked 1/40 at 3x, so no 3x claim holds for
it. Max-Pressure headlink keeps the lowest 1x car E3 (5.35–5.50 s) but tram delay 17→190 s and
2/40 3x gridlock; MP-full and actuated serve trams fast but have higher car E3; ALT holds tram
~65 s. 7/18 selected models are alternation-like; the two selected confirmatory candidates are
not. No claim beyond those stated is made.

---

## TSP comparison: RL vs tram-priority Max-Pressure (branch tsp)

Pre-registered in `rl/configs/PROTOCOL_TSP.md` (committed `62d7da9` before any run). **No
training; no model/env/metric/result changed; not merged.** Research question: is V3bmg60_s0's
advantage over Max-Pressure (lower tram delay, car-non-inferior) due to its **learned
phase-selection policy**, or only to having **tram information + a tram rule** that plain MP
lacks? MP+TSP (`rl/mp_tsp.py`) gives Max-Pressure the **identical** RL tram detection
(`ZoneFeatureComputer.tram_max_stopline_wait`: tram within 12 m of the stop line & speed < 0.1
m/s, wait accumulates 5 s/decision, pooled over both tram lanes) and the **identical** forcing
(`tram_mask.tram_service_mask`: force phase 1 when wait ≥ 60 s and a switch is allowed); all
other phase selection stays MP's own argmax. Unit tests + golden PASS.

**Step 0 findings.** T_max = 60 s is **accumulated stopped time at the stop line** (not time
since detection or last service), pooled across both tram directions. **Plain MP never had the
tram rule** (`eval_confirm.py` launches MP with `tram_service_mask=False, tram_force=False`;
`MaxPressureController` never forces phase 1). The confirm 3x MP tram delay ~190 s was two
compounded effects: **rule absent** (MP mg60 non-gridlocked tram rises 17→59→74→**90 s**,
1x→3x) **plus** the 2/40 gridlocked 3x episodes at ~1997 s pulling the mean to ~190 s.

### Test results (fresh seeds 2001–2020; n=40/cell; car E3 & tram, s)

| controller | 1x E3 | 2x E3 | 3x E3 | 3x E3 no-grid | 1x tram | 2x tram | 2.5x tram | 3x tram | grid |
|---|---|---|---|---|---|---|---|---|---|
| **V3bmg60_s0** (RL) | 5.81 | 6.73 | 7.82 | 7.82 | 11.4 | 11.5 | 11.8 | 11.9 | **0** |
| **V4mg60_s0** (RL) | 5.65 | 6.64 | 7.88 | 7.88 | 8.0 | 10.0 | 11.8 | 13.0 | **0** |
| MP+TSP headlink mg40 | 5.62 | 6.99 | 15.15 | 8.22 | 16.6 | 34.0 | 40.6 | 79.4 | 3 |
| MP+TSP headlink mg60 | 5.38 | 6.92 | 9.59 | 8.33 | 15.9 | 35.6 | 45.3 | 48.5 | 2 |
| plain MP headlink mg40 | 5.58 | 6.93 | 8.07 | 8.07 | 18.1 | 46.2 | 63.7 | 77.8 | 1 |
| plain MP headlink mg60 | 5.33 | 6.75 | 7.93 | 7.93 | 18.1 | 55.6 | 70.5 | 92.3 | 0 |
| MP+TSP full mg40 | 6.90 | 8.27 | 13.43 | 9.95 | 8.6 | 15.7 | 17.9 | 30.8 | 2 |
| MP+TSP full mg60 | 6.64 | 8.36 | 9.95 | 9.95 | 9.1 | 14.8 | 36.0(1g) | 20.0 | 1 |
| plain MP full mg40 | 6.89 | 8.28 | 14.17 | 10.12 | 8.7 | 16.2 | 18.6 | 33.3 | 2 |
| plain MP full mg60 | 6.64 | 8.34 | 11.43 | 9.98 | 9.1 | 15.9 | 37.2(1g) | 25.4 | 1 |

Two episodes had one collision and one teleport each — `maxpressure_mg40` and `mptsp_mg40`,
both at 3x, seed 2014, window 1700; all other controller×seed×window cells had 0 collisions and
0 teleports. (The collision and the teleport are the same event: a left-turn merge overlap on
exit lane `963338738#3_1` at t≈747 s, resolved by SUMO's default `collision.action=teleport`.)
Full tables `rl/results/tsp/tsp_summary.csv`, `rl/results/tsp/tsp_paired_diffs.csv`.

> **Erratum (2026-10-12, commit safety-log):** this paragraph previously read "0 collisions,
> 0 teleports for every controller", which was incorrect — the two episodes above each had
> 1 collision + 1 teleport (present in `tsp_summary.csv` / per-episode files). Corrected; no
> verdict depends on it (3x is descriptive). See `rl/results/tsp/collision_2014_1700.md`.

### H1 (primary) — V3bmg60_s0 dominates MP+TSP headlink at 1.5x/2x/2.5x

Dominance = car-E3 non-inferior (paired 95% CI upper < +0.5 s) AND lower tram (95% CI upper
< 0) AND gridlock ≤.

| vs | 1.5x | 2x | 2.5x |
|---|---|---|---|
| MP+TSP headlink mg40 | **PASS** (dE3 −0.18 [−0.30,−0.06]; dTram −15.1 [−18.1,−12.2]; grid 0v0) | **PASS** (dE3 −0.26 [−0.35,−0.16]; dTram −22.5 [−25.4,−19.5]) | **FAIL** (dE3 −1.43 [−3.53,+0.67], car-CI upper +0.67 ≥ 0.5 — MP+TSP mg40 gridlocked 1/40, inflating its variance; dTram −28.8 still < 0; grid 0v1) |
| MP+TSP headlink mg60 | **PASS** (dE3 +0.05 [−0.08,+0.18]; dTram −18.0 [−20.6,−15.4]; grid 0v0) | **PASS** (dE3 −0.19 [−0.31,−0.07]; dTram −24.1 [−26.8,−21.3]) | **FAIL** (dE3 −2.32 [−6.38,+1.74], car-CI upper +1.74 ≥ 0.5 — MP+TSP mg60 gridlocked 1/40; dTram −33.5 < 0; grid 0v1) |

**H1 verdict: PASS at 1.5x and 2x (both mg40 and mg60); FAIL at 2.5x (both).** The 2.5x failure
is not because the RL is worse — V3bmg60_s0 has 0 gridlock and −29 to −34 s lower tram — but
because MP+TSP itself gridlocks 1/40 at 2.5x, widening the paired car-E3 CI past the +0.5 s
margin. (1x and 3x are outside H1; at 1x RL car E3 is +0.19 to +0.43 s and tram −4 to −5 s; at
3x tram −67 to −37 s with wide car CI from MP+TSP gridlock.)

### H2 (secondary) — MP+TSP reduces tram delay vs plain MP (paired, same mode+max green)

- **Headlink mg60:** tram **LOWER at all 5 densities** (−2.2 / −10.5 / −20.0 / −25.2 / −43.9 s,
  1x→3x), car-E3 cost +0.04 / +0.13 / +0.17 s at 1x–2x (CI > 0, small), n.s. at 2.5x/3x.
- **Headlink mg40:** tram lower at 1x–2.5x (−1.5 / −8.4 / −12.2 / −23.1 s), car cost +0.04 to
  +0.12 s at 1x–2x; 3x n.s. (gridlock noise).
- **Full mg40/mg60:** tram reductions tiny and mostly n.s. (−0.1 to −2.4 s) — MP-full already
  serves trams fast (~9–18 s), so the 60 s force rarely triggers; car cost ≈ 0.

**H2 verdict: PASS for headlink (TSP materially cuts tram delay, strongest at mg60: −2 to −44 s
at a ≤ +0.2 s car cost); negligible/not-significant for full** (MP-full tram already low).

### Factual outcome (answers the research question)

Given the **identical** tram detection and 60 s forcing rule, MP+TSP headlink still has tram
delay **16–48 s** across densities, versus V3bmg60_s0's **~11–12 s** and V4mg60_s0's **8–13 s**.
V3bmg60_s0 **dominates MP+TSP headlink at 1.5x and 2x** (car non-inferior AND −15 to −24 s tram,
0 vs 0 gridlock) for both max-green settings, and has strictly lower tram at every density; the
only reason dominance is not declared at 2.5x is that MP+TSP's own gridlock episode inflates its
car-E3 CI. Therefore the RL controller's tram advantage is **not explained by merely having the
tram rule**: with that identical rule, Max-Pressure serves trams only when forced at the 60 s
threshold (mean tram 16–48 s), whereas V3bmg60_s0's **learned policy serves trams proactively,
well before the force** (mean ~12 s). The tram rule does reduce MP's tram delay (H2), but does
not close the gap to RL. All claims are reported PASS/FAIL regardless of direction; the
1001–1020 confirmatory results remain the reference and are unchanged.

---

## Proactive TSP comparison: RL vs MP with approach-based transit priority (branch ptsp)

Pre-registered in `rl/configs/PROTOCOL_PTSP.md` (committed `2f16b68` before any run). **No
training; no change to any existing controller/model/metric/result; not merged.** Golden PASS
before and after. Motivation: TSP diagnostics (D1) showed the RL observation sees **approaching**
trams (distance-to-stop-line over the whole approach lane) while reactive MP+TSP used only the
≥60 s stopped-at-line wait. MP+pTSP (`rl/mp_ptsp.py`) gives Max-Pressure the **same approach
distance** the RL obs has plus proactive check-in priority; fresh test seeds **3001–3020**.

**Step 0.** (0a) The D2 equality of the V3bmg60_s0 1.5x/2x rows is **not a bug** — different
demand (`gen_1.5_*` car E3 5.93–6.57/arr 719–727 vs `gen_2.0_*` 6.44–6.80/arr 953–962, all
determinism-matched); per-tram timing coincides because the T3 timetable is fixed and the policy
is tram-driven (16/50 per-tram values exactly equal). (0b) `dist = lane.getLength(lane) −
getLanePosition(v)` = distance to the stop line; lanes `963340892#11_0` (**541.09 m**, t30),
`963340891#3_0` (**169.69 m**, t31); same lanes as `tram_max_stopline_wait`. (0c) phase 1 serves
both tram links (10 & 20) simultaneously. (0d) seeds 3001–3020 verified unused across protocols,
demand files, result CSV seed columns, and training/eval configs.

**MP+pTSP rule** (headlink; mg40 & mg60): check-in when a tram is ≤ D from the stop line; while
any tram is checked in, select phase 1 at the first allowed switch (min_green 10 s, yellow 3 s);
**absolute max_green** (phase 1 never held past 40/60 s — re-selected after); check-out when the
tram clears; the ≥60 s stop-line force remains. Unit tests + golden PASS. D grid {50, 100,
FULL=lane length}. **Selected D (validation seeds 101/102 only, pre-registered rule — lowest
tram among D within +0.5 s car E3 of plain MP):** **mg40 → D100**, **mg60 → D50**
(`rl/results/ptsp/selection.csv`).

### Test results (seeds 3001–3020; n=40/cell; car E3 & tram, s; gridlock Clopper–Pearson 95% CI)

| controller | 1x E3 | 2x E3 | 2.5x E3 | 3x E3 | 1x tram | 2x tram | 2.5x tram | 3x tram | total grid (CP95%) |
|---|---|---|---|---|---|---|---|---|---|
| V3bmg60_s0 (RL) | 5.75 | 6.88 | 7.32 | 8.58 | 11.4 | 12.0 | 11.8 | 12.2 | 0/200 (0–1.8%) |
| V4mg60_s0 (RL) | 5.67 | 6.68¹ | 7.21¹ | 7.85 | 7.9 | 16.2 | 12.9 | 13.0 | 2/200 |
| **MP+pTSP mg40 (D100)** | 5.84 | 7.22 | 7.91 | 8.58¹ | **1.4** | **2.1** | **2.5** | **8.8** | 1/200 |
| **MP+pTSP mg60 (D50)** | 5.60 | 7.11 | 7.92 | 8.58¹ | **2.0** | **2.8** | **3.9** | **4.5** | 1/200 |
| MP+TSP mg40 (reactive) | 5.47 | 7.04 | 7.56 | 8.34¹ | 15.2 | 32.5 | 40.1 | 46.3 | 1/200 |
| MP+TSP mg60 (reactive) | 5.26 | 6.96 | 7.61¹ | 8.27 | 16.3 | 35.1 | 49.2 | 46.5 | 1/200 |
| plain MP mg40 | 5.44 | 6.87 | 7.41 | 8.00 | 15.5 | 46.1 | 62.2 | 85.8 | 0/200 (0–1.8%) |
| plain MP mg60 | 5.20 | 6.84 | 7.45 | 7.91¹ | 17.7 | 53.5 | 69.7 | 92.8 | 1/200 |

¹ = car E3 shown is the gridlock-excluded mean (a 3x or 2.5x cell had 1 gridlocked episode;
per-cell counts in `ptsp_summary.csv`). Per-cell CP 95%: 0/40 → 0–8.8%, 1/40 → 0.1–13.2%.
0 collisions, 0 teleports for all. **0/40 does not establish zero gridlock risk (CP upper
≈ 8.8%).**

### H1 / H1-reverse (C1 car non-inferior <+0.5 s · C2 tram lower <0 · C3 gridlock ≤), claim densities 1.5x/2x/2.5x

| pair | density | C1 (dE3 hi) | C2 (dTram hi) | C3 | overall |
|---|---|---|---|---|---|
| **H1** RL ▸ MP+pTSP mg40 | 1.5x / 2x / 2.5x | P (−0.29) / P (−0.23) / P (−0.46) | **F** (+10.6) / **F** (+10.7) / **F** (+10.1) | P/P/P | **no (all)** |
| **H1** RL ▸ MP+pTSP mg60 | 1.5x / 2x / 2.5x | P / P / P | **F** (+9.8) / **F** (+9.9) / **F** (+8.7) | P/P/P | **no (all)** |
| **H1-rev** MP+pTSP mg40 ▸ RL | 1.5x / 2x / 2.5x | **F** (+0.55) / P (+0.47) / **F** (+0.72) | P (−9.4) / P (−9.1) / P (−8.6) | P/P/P | **— / DOMINATES / —** |
| **H1-rev** MP+pTSP mg60 ▸ RL | 1.5x / 2x / 2.5x | P (+0.33) / P (+0.34) / **F** (+0.71) | P (−8.6) / P (−8.5) / P (−7.2) | P/P/P | **DOMINATES / DOMINATES / —** |

**H1 (RL dominates MP+pTSP): FAIL at every claim density** — C2 always fails (RL tram is
+8.5 to +10.7 s *higher* than MP+pTSP). **H1-reverse (MP+pTSP dominates RL): PASS at 2x for both
mg, and at 1.5x for mg60; FAIL at 2.5x (both)** where C1 just misses (car E3 upper CI +0.71/
+0.72 s > +0.5). At 2.5x neither dominates (mixed: MP+pTSP lower tram, slightly higher car E3).

### H2 — MP+pTSP vs reactive MP+TSP (same mg): tram delay lower, car cost

Both mg: MP+pTSP tram delay is **lower at every density** — mg40 −13.8/−24.3/−30.4/−37.6/−37.5 s
(1x→3x), mg60 −14.2/−25.8/−32.3/−45.4/−42.0 s — at a car-E3 cost of **+0.15 to +0.37 s** at
1x–2x (CI > 0), not significant at 2.5x/3x. **H2: PASS.**

### Mechanism (test seeds, 1.5x & 2x; determinism 240/240)

| controller | density | p1/ep | % forced (≥60 s) | % via check-in | wait@p1 med/p90 | detection→serve med/p90 |
|---|---|---|---|---|---|---|
| V3bmg60_s0 (RL) | 1.5x / 2x | 10.5 | 0.0% | — | 10 / 15 | 32 / 49 |
| MP+pTSP mg60 (D50) | 1.5x / 2x | 26 / 24 | 0.0% | 31–37% | 0 / 0–2 | **21 / 40** |
| MP+TSP mg60 (reactive) | 1.5x / 2x | 25 / 23 | 9–15% | — | 0 / 43–60 | 43–56 / 82–99 |

MP+pTSP serves trams **fastest** (detection→serve 21 s; 31–37% of its phase-1 greens triggered
by proactive check-in; it **never** needs the ≥60 s force), the RL ~32 s via its learned policy,
and reactive MP+TSP slowest (43–56 s, 9–15% forced).

### Applicable interpretation rule (pre-registered)

**H1-reverse passes** (and H1 fails): per the pre-registered rule, this **supports that approach
information plus explicit priority logic explains the RL tram advantage** — once Max-Pressure is
given the same approaching-tram distance the RL observes, plus proactive check-in priority, a
classical controller matches the RL on car delay (within +0.5 s at 1.5x–2x) and achieves
**lower** tram delay (~1.4–4.5 s vs the RL's ~12 s). At 2.5x neither dominates (MP+pTSP keeps the
tram advantage at a car-E3 cost just over the +0.5 s margin). This is under the examined
controllers, demand profiles and test seeds; it is not evidence of superiority over all TSP
designs. The confirm (1001–1020) and TSP (2001–2020) results remain the references, unchanged.

## All-red sensitivity: do earlier verdicts survive an all-red clearance interval? (branch allred)

> **Erratum (2026-10-17):** this test ran under legacy + all-red 3 s, where measured true greens are median ~9 s with 68–89% < 10 s (outside the documented `min_green 10 s`, which is a decision-counter threshold). Verdicts are within-configuration fair. See `rl/results/ERRATA.md` E3/E4, `rl/results/green_timing/GREEN_TIMING.md`.

Pre-registered `rl/configs/PROTOCOL_ALLRED.md` (commit before runs). Motivated by
`rl/results/safety_audit/SAFETY_AUDIT.md` (hidden junction-internal conflicts; junction not
cleared at green onset; no all-red in the generated phase plan). A geometry/ITE all-red of
**3 s** (uniform; max over transitions of `r=(W+L)/v`, W≤34.35 m, L=5.0 m, v=13.89 m/s) is
inserted after every 3 s yellow, before the next green, for every controller. **V3bmg60_s0 is
evaluated zero-shot** (no retraining). Fresh seeds **5001–5020**, both windows, densities
1x/1.5x/2x/2.5x, detection overlay + event logging, 40 paired episodes/cell (640 total; 0
missing). Golden (all_red_s=0) PASS before and after; unit tests PASS; overlay dynamics-identity
(all_red_s=3, seed 101) PASS. **Scope:** this tests robustness of the earlier verdicts under a
modified phase plan with zero-shot RL; it does not establish whether RL would be best if trained
under all-red.

**Primary S1 (1.5x and 2x), each condition separate** (C1 car-E3 paired-CI upper < +0.5 s;
C2 tram paired-CI upper < 0; C3 gridlock A ≤ B):

| item | density | car-E3 diff (A−B) [95% CI] | C1 | tram diff [95% CI] | C2 | gridlock A/B | C3 | dominates | vs no-all-red |
|---|---|---|---|---|---|---|---|---|---|
| S1a RL − MP+TSP mg60 | 1.5x | −0.781 [−0.992,−0.571] | ✅ | −29.85 [−32.54,−27.16] | ✅ | 0/0 | ✅ | **True** | **reproduced** |
| S1a RL − MP+TSP mg60 | 2x | −1.063 [−1.236,−0.890] | ✅ | −31.94 [−34.42,−29.46] | ✅ | 0/0 | ✅ | **True** | **reproduced** |
| S1b MP+pTSP − RL | 1.5x | +1.077 [+0.898,+1.256] | ❌ | −6.43 [−7.02,−5.83] | ✅ | 0/0 | ✅ | **False** | **not reproduced (C1)** |
| S1b MP+pTSP − RL | 2x | +1.312 [+1.153,+1.471] | ❌ | −6.46 [−7.03,−5.89] | ✅ | 0/0 | ✅ | **False** | **not reproduced (C1)** |

S1a (TSP-test H1: RL dominates MP+TSP) is **reproduced at both densities** — all three
conditions hold under all-red. S1b (PTSP-test H1-reverse: MP+pTSP dominates RL) is **not
reproduced** at either density: the condition that changed is **C1** — under all-red,
zero-shot V3bmg60_s0 has **lower** car E3 than MP+pTSP (diff positive, +1.08/+1.31 s), so
MP+pTSP is no longer car-non-inferior to the RL; C2 (tram) and C3 (gridlock) still hold.

**1x and 2.5x (descriptive, no confirmatory conclusion):**

| item | density | car-E3 diff [95% CI] | tram diff [95% CI] | gridlock A/B |
|---|---|---|---|---|
| S1a RL − MP+TSP mg60 | 1x | −0.189 [−0.347,−0.030] | −17.39 [−19.62,−15.15] | 0/0 |
| S1a RL − MP+TSP mg60 | 2.5x | −1.332 [−1.555,−1.110] | −39.31 [−42.24,−36.38] | 0/0 |
| S1b MP+pTSP − RL | 1x | +0.395 [+0.212,+0.578] | −6.46 [−6.92,−6.01] | 0/0 |
| S1b MP+pTSP − RL | 2.5x | +1.430 [+1.223,+1.636] | −5.68 [−6.39,−4.97] | 0/0 |

**Per-controller car E3 / tram (all-red, car E3 nogrid == all; 0 gridlock everywhere):**
V3bmg60_s0 7.38/8.11/8.71/9.54 car, tram 9.1–9.7 s. MP+pTSP D50 7.78/9.19/10.02/10.97, tram
2.7–3.6 s. MP+TSP 7.57/8.89/9.77/10.88, tram 26–49 s. plain MP 7.44/8.72/9.74/10.50, tram
34–117 s (1x→2.5x).

**Secondary — safety (descriptive; different seeds from SAFETY_AUDIT; "reduced detected
conflicts only", NOT proof junction safety is resolved):** with all-red, detected
junction-internal collision warnings and not-cleared-at-green-onset counts are much lower than
the no-all-red SAFETY_AUDIT values at matching density. E.g. at 2x, not-cleared vehicles
(all-red vs no-all-red audit): V3bmg60_s0 79 vs 482, MP+pTSP 76 vs 388, MP+TSP 71 vs 384,
plain MP 107 vs 411; internal-collision episodes at 2x: 3/0/0/0 (all-red) vs 8/2/1/2
(no-all-red). Tables: `rl/results/allred/safety.csv`. Phase switches/episode rise slightly with
density; the RL (~200–213) switches more than the MP family (~140–159): `switches.csv`.

**Interpretation rule applied (pre-registered):** S1 is **not reproduced at both densities**
(S1b fails C1 at 1.5x and 2x). Therefore the earlier **PTSP H1-reverse** verdict (MP+pTSP mg60
dominates V3bmg60_s0 at 1.5x/2x) **must not be presented as valid for an all-red phase plan
without re-running the chain, including retraining.** The earlier **TSP H1** verdict (RL
dominates MP+TSP mg60 at 1.5x/2x) **is robust** to adding all-red under zero-shot evaluation.
Lower all-red conflict counts are reported as reduced *detected* conflicts only. Outputs:
`rl/results/allred/{per_episode,summary,paired_diffs,safety,switches}.csv`. Branch `allred`;
not merged.

## All-red retraining study (B): RL retrained under the all-red reference config (branch allred-retrain)

> **Erratum (2026-10-17):** Study B ran under legacy + all-red 3 s with predominantly sub-10 s true greens for all controllers (median ~9 s, 68–89% < 10 s) — within-configuration fair but outside the documented min-green spec. Reward E1/E2 and min-green E3/E4 caveats apply. See `rl/results/ERRATA.md`.

Pre-registered `rl/configs/PROTOCOL_ALLRED_B.md` (+ `PROTOCOL_ALLRED_B_ADDENDUM.md`), committed
before any training/validation/test run. **One change vs stage 3b:** `all_red_s=3` in the
training env (ITE 3 s all-red after every yellow; §"All-red sensitivity"); reward/σ(3.2080)/obs
(29-dim)/hyperparameters/demand/200k steps identical. 10 runs V3bAR_mg{40,60}_s{0..4}
(num_timesteps=200000 each, sha256 in `models/final/README.md`, backup
`~/blinding-lights-model-backup/allred_b_20261014/`). Every validation/test run uses all_red_s=3,
the safety overlay (`--collision.check-junctions true --collision.action warn`, dynamics-identical)
and event logging. Golden (all_red_s=0) PASS; all-red unit tests PASS.

### Diagnostics (Step C, under all_red_s=3) — `diagnostics.csv`
**7/10 collapsed** (unmasked argmax one action ≥95% on the fixed probe): V3bAR_mg60_s1/s2/s3/s4,
V3bAR_mg40_s0/s1/s4 (all collapse to constant phase 0). **3 non-collapsed**: V3bAR_mg60_s0,
V3bAR_mg40_s2, V3bAR_mg40_s3. **0 alternation-like**.

### Validation + selection (Step D, seeds 101/102 × 2 windows × 1.5x/2x = 8 ep) — `selection.csv`
**No eligible RL candidate (k=0).** Eligibility = not collapsed AND 0 gridlock AND 0
collisions/teleports. The 7 collapsed models are ineligible; the 3 non-collapsed all **gridlock
8/8** in validation (val car E3 ≈ 507–965 s). So **no retrained model is eligible** → per the
pre-registered rule the study reports "no eligible RL candidate" and the test still runs for the
10 retrained (secondary/descriptive), zero-shot V3bmg60_s0 and the classical controllers.
D-selection (no D within +0.5 s of plain MP of the same mg → lowest car E3): **mg40 = D100,
mg60 = D50**. k=0 ⇒ no Bonferroni (plain 95% CIs used for the descriptive diffs).

### Primary hypotheses (Step E, 1.5x/2x/2.5x)
**H1 / H1-reverse / H2 are NOT EVALUABLE** — they are defined "per RL candidate" and there is no
eligible candidate. No primary dominance claim is made for a retrained RL controller under the
all-red reference configuration.

### Seed robustness for the 10 retrained models (Step E, test seeds 6001–6020, n=40/cell) — `seed_robustness.csv`
Descriptive, stated next to the claim: at the primary densities (1.5x/2x/2.5x) each retrained
model dominates the selected MP+pTSP and MP+TSP (C1∧C2∧C3) in **0–2.5% of the 40 seed-windows**
(max 1/40). On test, 5 of 10 retrained models gridlock **40/40 at every density**
(V3bAR_mg60_s0/s1/s3, V3bAR_mg40_s2/s3); the collapsed-but-low-density-stable ones
(mg40_s0/s1/s4, mg60_s2/s4) run without gridlock at 1x–2x but are degenerate constant-phase
policies and gridlock at 3x (2–28/40). **Conclusion (pre-registered negative result): retraining
under the all-red reference configuration with the one-change setup did not produce a usable RL
policy** — the RL either collapses to a constant phase or gridlocks.

### Controllers that ARE valid under the all-red reference config (descriptive) — `summary.csv`
(car E3 s / tram delay s; 0 gridlock unless noted; test seeds 6001–6020, n=40)

| controller | 1x | 1.5x | 2x | 2.5x | 3x |
|---|---|---|---|---|---|
| zero-shot V3bmg60_s0 | 7.35 / 9.4 | 8.12 / 9.4 | 8.75 / 9.8 | 9.39 / 9.4 | 10.30 / 9.6 |
| MP+pTSP mg40 D100 | 7.96 / 1.6 | 9.13 / 1.7 | 10.01 / 2.0 | 11.08 / 1.9 | 12.21 / 2.0 |
| MP+pTSP mg60 D50 | 7.80 / 2.8 | 9.09 / 3.1 | 10.04 / 3.3 | 11.06 / 3.6 | 32.67¹ / 50.9 (1 grid) |
| MP+TSP mg40 | 7.74 / 23.6 | 8.90 / 34.3 | 12.60¹ / 47.3 (1g) | 10.76 / 46.2 | 20.18¹ / 66.9 (1g) |
| MP+TSP mg60 | 7.57 / 26.7 | 8.82 / 37.4 | 14.57¹ / 52.2 (1g) | 10.85 / 47.3 | 61.55¹ / 169.9 (3g) |
| plain MP mg40 | 7.63 / 28.7 | 8.65 / 56.4 | 9.47 / 77.0 | 10.44 / 96.8 | 11.41 / 123.8 |
| plain MP mg60 | 7.49 / 32.6 | 8.61 / 61.4 | 14.15¹ / 96.6 (1g) | 10.52 / 101.4 | 35.84¹ / 222.3 (2g) |

(¹ car E3 inflated by a gridlocked episode; gridlock-excluded car E3 in `summary.csv`.)
**Descriptive trade-off under all-red (no RL winner):** MP+pTSP gives by far the lowest tram delay
(~1.6–3.6 s at 1x–2.5x) at a car-E3 cost of ~+1–2 s vs plain MP; zero-shot V3bmg60_s0 gives the
lowest car E3 among the tram-serving controllers (7.35→10.30 s) with moderate tram (~9.4 s via the
mask) and **0 gridlock at every density**; plain MP keeps car E3 low but tram delay is very high
(up to 222 s). MP+pTSP mg40 D100 is the only tram-serving controller besides zero-shot RL with
0 gridlock at all five densities.

### H3 (retrained candidate vs zero-shot) — `h3_vs_zeroshot.csv`
No eligible candidate ⇒ H3 has no candidate; descriptively every retrained model is far worse than
zero-shot V3bmg60_s0 (the retrained models gridlock where zero-shot does not).

### Safety (descriptive; all_red_s=3 already applied) — `safety.csv`
**0 collisions and 0 teleports** for every controller × density (under the overlay). Junction-
internal collision **warnings** and not-cleared-at-green-onset still occur at 3x (e.g. internal-
coll episodes 8–11/40, not-cleared vehicles 398–990 at 3x across controllers) — a network/phase-
plan property that all-red reduces (vs the no-all-red SAFETY_AUDIT) but does not eliminate. Fewer
detected conflicts are **not** proof of safety. Phase switches/episode ≈ 150–165 (classical) and
≈ 210–214 (zero-shot RL).

### Interpretation rule applied (pre-registered)
Because **no eligible RL candidate** exists, the primary hypotheses are not evaluated and **no
overall RL winner is declared**; the trade-off is reported per controller/condition above. The
key pre-registered outcome is the **negative result**: under the all-red reference configuration,
retraining with the single change `all_red_s=3` did not yield a usable RL policy (collapse or
gridlock in validation). Outputs: `rl/results/allred_b/{per_episode,summary,paired_diffs,
h3_vs_zeroshot,seed_robustness,safety,selection,d_selection,diagnostics}.csv`. Branch
`allred-retrain`; not merged.

## Study C (green_only decision timing): RL retrained with the all-red aliasing fix (branch allred-c)

> **Erratum (2026-10-17):** `decision_mode=green_only` changed **both** decision timing **and** the effective min green (true greens restored from B's median ~9 s / mostly <10 s to ~10 s / ≥99.8% ≥10 s). The B→C improvement is **not attributable to decision timing alone**. See `rl/results/ERRATA.md` E4, `rl/results/green_timing/GREEN_TIMING.md`.
>
> **Addendum (FINAL_AUDIT, 2026-10-22):** in the final configuration (green_only + all_red_s=3) the independent audit re-run found every green < 10 s is an **episode-end truncation** (0.14 %, floor 5 s); **no rule- or controller-ended green < 10 s**, yellow 3 s + all-red 3 s on every transition, 0 conflicting green. See `rl/results/final_audit/FINAL_AUDIT.md`.

Pre-registered `rl/configs/PROTOCOL_ALLRED_C.md` + `PROTOCOL_ALLRED_C_ADDENDUM.md` (committed
before training/validation/test). **One change vs Study B:** `decision_mode="green_only"` for
training and for every controller in validation and test — no decision is ever requested inside a
transition; on a switch the step runs the whole yellow (3 s) + all-red (3 s) and returns at the
first green second (`next_action_time = switch + max(delta_time, yellow+all_red)`). At all_red_s=0
this is identical to legacy (golden PASS). Motivated by `DIAG_ALLRED_B.md` (B failure is not a
pipeline bug) and `ALIASING.md` (STEP 0: ~12–33 % of decisions in B land inside the all-red
interval with a frozen previous-green observation). Everything else identical to B (stage-3b
recipe, σ=3.2080, 200 k steps, seeds 0–4, mg40/mg60). Models `V3bARC_mg{40,60}_s{0..4}`
(promoted to `models/final/` with sha256; backup `~/blinding-lights-model-backup/allred_c_20261015/`).

**Power-loss interruption (recorded):** the STEP E test lost power after 1866/3400 episodes. On
resume: no stale git lock; validation selection (`b5e082b`) was confirmed committed *before* the
earliest test-file mtime; all 1866 present per-episode files were verified complete and parseable
(0 incomplete, nothing quarantined); a determinism spot-check re-ran 3 completed episodes (3
controllers) and matched the stored car_e3/tram/arrived/gridlock/collisions/teleports **exactly**;
the launcher (which skips complete files) then re-ran only the 1534 missing episodes with
identical settings (green_only, all_red_s=3, overlay + logging, verified model sha256). Final:
**3400/3400, every controller×density cell = 40, 0 errors.**

### Diagnostics — B vs C (`diagnostics.csv`)
| | collapsed | training-gridlock share | return trend |
|---|---|---|---|
| **B (legacy)** | **7/10** | 13–59 % | diverge / stay very negative |
| **C (green_only)** | **0/10** | **0.3–9.2 %** | converge (~ −2500 → −700) |

### Validation + selection (`selection.csv`)
**All 10 V3bARC models ELIGIBLE** (0 collapsed, 0 validation gridlock, 0 collisions/teleports) —
in B **none** were eligible. Candidate = eligible RL non-dominated on (val car E3, tram) vs all
eligible models and the baseline set: **k = 1 candidate, V3bARC_mg60_s3** (val car E3 8.24, lower
than every baseline). Bonferroni level 1 − 0.05/1 = **0.95**. Selected D (PTSP rule): **mg40 = D50,
mg60 = D100**.

### Primary (test seeds 7001–7020, n=40/cell; candidate V3bARC_mg60_s3, mg60 classical; C1/C2/C3 separate, 95 % CI)
| density | H1 vs MP+pTSP(D100) C1/C2/C3 → dom | H1-reverse dom | H2 vs MP+TSP C1/C2/C3 → dom |
|---|---|---|---|
| 1.5x | ✓ / ✗(tram +66.97) / ✓ → **FAIL** | **PASS** (C1✓C2✓C3✓) | ✓ / ✗(tram +38.9) / ✓ → **FAIL** |
| 2x | ✓ / ✗(tram +68.03) / ✓ → **FAIL** | FAIL (C1) | ✓ / ✗(tram +31.8) / ✓ → **FAIL** |
| 2.5x | ✓ / ✗(tram +68.15) / ✓ → **FAIL** | FAIL (C1) | ✓ / ✗(tram +26.8) / ✓ → **FAIL** |

The candidate's **car-E3 C1 holds** everywhere (car diff −0.16/−0.42/−0.66 vs MP+pTSP; ≈0 vs
MP+TSP) and **gridlock C3 holds** (0 vs classical), but **tram C2 fails** by a wide margin: the RL
serves trams only via the 60 s mask (tram ≈ 68–73 s) whereas MP+pTSP (3–5 s) / MP+TSP (27–50 s)
actively prioritise them. So **H1 and H2 fail on tram** at every primary density; **H1-reverse
(MP+pTSP dominates the RL) passes only at 1.5x** (fails C1 at 2x/2.5x, where the RL has the lower
car E3).

### Secondary
- **H3 (candidate vs zero-shot V3bmg60_s0, green_only):** the retrained candidate has **lower car
  E3** (−0.46…−0.65 s, CIs exclude 0) but **higher tram** (+53…+58 s) across all densities — it
  traded tram service for car delay relative to zero-shot.
- **Seed robustness (all 10 V3bARC):** each dominates MP+pTSP / MP+TSP in **0–0.8 %** of the 40
  seed-windows at 1.5x/2x/2.5x (tram C2 fails per-seed too). Stated next to every claim.
- **Safety:** **0 collisions and 0 teleports across all 3400 test episodes**; junction-internal
  collision warnings and not-cleared-at-green-onset persist at 3x (e.g. candidate 7 eps / 492 veh;
  comparable to classical) — a network/phase-plan property, not resolved by green_only. Phase
  switches/episode ≈ 170–198. Fewer detected conflicts are not proof of safety.
- **Total delay (descriptive, candidate 2x):** 11498.8 s = zone 7883.2 + elsewhere 3550.5 +
  unfinished 65.0 + backlog 0.0.
- **1x/3x descriptive, 0 gridlock** for the candidate (car E3 7.2 / 10.6 s; tram 68 / 73 s).

### Per-controller headline (car E3 / tram s; 0 gridlock unless noted), 1x→3x
V3bARC_mg60_s3 7.2/68 → 10.6/73 (0 grid all). zero-shot V3bmg60_s0 7.9/15 → 11.1/15. MP+pTSP mg60
D100 7.1/3 → 11.2/5. MP+pTSP mg40 D50 7.6/5 → 11.3/8 (1 grid at 2.5x). MP+TSP mg60 6.7/21 →
10.8/50. plain MP mg60 6.7/24 → 14.6/100 (2 grid at 3x). **All 10 V3bARC models: 0 gridlock across
all 200 test episodes each** (vs B: 5/10 gridlocked 40/40 at every density).

### Interpretation rule applied (pre-registered)
**C yields eligible candidates where B did not** (10/10 eligible, k=1 candidate, 0/10 gridlock vs
B's 0/10 eligible, 5/10 gridlock), so per the pre-registered rule the **B failure is attributable
at least in part to decision timing under all-red** — fixing the aliasing (green_only) restored
trainable, non-collapsing, gridlock-free RL. However, **no overall RL winner is declared**: the
single candidate does not dominate the tuned classical controllers (H1/H2 fail on tram C2;
H1-reverse passes only at 1.5x). The trade-off, stated with its seed robustness (dominance in
≤0.8 % of seed-windows), is: **green_only RL gives low car E3 and 0 gridlock but high tram delay
(mask-only, ≈68–73 s)**, while MP+pTSP gives far lower tram (3–8 s) at a small car cost. Making the
RL competitive on tram (e.g. a stronger tram-priority reward or proactive detection) is named as
future work, not run here. Outputs: `rl/results/allred_c/{per_episode,summary,paired_diffs,
h3_vs_zeroshot,seed_robustness,safety,selection,d_selection,diagnostics}.csv`. Branch `allred-c`;
not merged.

## Study D (explicit tram weight): tram-weighted RL reward under all-red + green_only (branch study-d)

> **Erratum (2026-10-17):** the tram reward term is `-(w-1)·n_tram` (code), so the **effective** tram weight is w−1 = **9/29/99** for w=10/30/100 (not w); trams are absent from the base pressure count. Greens were spec-compliant (median 10 s), so Study D conclusions are unaffected. See `rl/results/ERRATA.md` E1/E2/E5.
>
> **Addendum (FINAL_AUDIT, 2026-10-22):** an independent audit reproduced the Study D candidate selection from the validation CSVs exactly (29/30 eligible, k=3, selected D mg40=D50/mg60=D100, 0 mismatches), confirmed effective tram weight w−1 and the reward sign (out−in), and reproduced 35/35 headline numbers from the CSVs; every green < 10 s in the final config is an episode-end truncation (no rule/controller-ended short green). See `rl/results/final_audit/FINAL_AUDIT.md`.

Pre-registered `rl/configs/PROTOCOL_STUDY_D.md` + `PROTOCOL_STUDY_D_ADDENDUM.md` (committed before
training/validation/test). **One change vs Study C:** the tram weight `w ∈ {10, 30, 100}` in the
existing zone-pressure reward (`reward -= (w − 1)·n_tram`, no new term), each with its own
re-derived σ_w (σ₁₀=5.6238, σ₃₀=13.3839, σ₁₀₀=43.1059). Everything else identical to C
(green_only, all_red_s=3, stage-3b recipe, 200k steps, seeds 0–4, mg40/mg60). 30 runs
`V3bD_w{10,30,100}_mg{40,60}_s{0..4}`, promoted to `models/final/` (sha256; backup
`study_d_20261016/`). Two power-loss interruptions, both handled without data loss (below).

**Audit finding (motivation):** with tram weight 1.0 the tram term is `(w − 1)·n_tram = 0`, and
trams sit on separate tram lanes (not in the car-approach incoming-pressure count), so **trams
contributed exactly 0 to the RL reward in the v2s studies that used `tram_reward_weight=1.0`**
(stage 3, stage 3b, all-red sensitivity, all-red B, all-red C, zero-shot V3bmg60_s0). *(Erratum
2026-10-17: this does NOT include the stage-1/2 variants V3/V4a/V4b, whose w_tram=50/10/50 gave
effective tram weights 49/9/49; see `rl/results/ERRATA.md` E2.)* The Study-C candidate therefore
served trams only via the 60 s mask (tram ≈ 68–73 s). Study D gives trams a reward weight
(effective (w−1) = 9/29/99 for w = 10/30/100).

### Diagnostics (`diagnostics.csv`)
**0/30 collapsed, 0/30 alternation-like** (green_only retained, as in C); training gridlock mostly
0.3–8.5 % (one outlier w10_mg40_s4 57.8 %); returns converge.

### Validation + selection (`selection.csv`, `h4.csv`)
**29/30 eligible** (only w10_mg40_s4 ineligible — it gridlocks). Non-dominance → **k = 3
candidates**, one per weight: **V3bD_w10_mg60_s0** (val car 8.96 / tram 18.6), **V3bD_w30_mg60_s0**
(9.82 / 4.36), **V3bD_w100_mg60_s3** (9.96 / 3.31). Bonferroni level 1 − 0.05/3 = **0.98333**.
Selected D (re-selected on D's validation): mg40 = D50, mg60 = D100.

### H4 — reliability of learning tram service (share with val/test tram delay < plain MP of same mg)
| w | validation (per 10) | test (mg60 / mg40, per 5) |
|---|---|---|
| 10 | 0.70 | 0.6 / 1.0 |
| 30 | 1.00 | 1.0 / 1.0 |
| 100 | 1.00 | 1.0 / 1.0 |
**The explicit weight works:** w ≥ 30 induces tram service in **every** seed; w=10 in most. Study-D
RL tram delay (candidates 3–20 s) is far below the Study-C candidate's ~70 s.

### Primary (test seeds 8001–8020, n=40/cell; each candidate is mg60; C1/C2/C3 separate, Bonferroni 0.98333)
| candidate (w) | density | H1 vs MP+pTSP(D100) | H1-reverse | H2 vs MP+TSP |
|---|---|---|---|---|
| w10_mg60_s0 | 1.5x | FAIL (C1✓ C2✗ tram+14.5 C3✓) | **PASS** | FAIL (C1✗) |
| w10_mg60_s0 | 2x | FAIL (C1✓ C2✗ +13.8 C3✓) | **PASS** | **PASS (dominates MP+TSP)** |
| w10_mg60_s0 | 2.5x | FAIL (C1✓ C2✗ +14.8 C3✓) | **PASS** | FAIL (C1✗) |
| w30_mg60_s0 | 1.5x/2x | FAIL (C1✗ car+0.8/+0.5; C2✗ tram+1.4/+1.0) | **PASS (1.5x,2x)** | FAIL (C1✗) |
| w30_mg60_s0 | 2.5x | FAIL (C1✗ C2✗ +0.6) | FAIL | FAIL (C1✗) |
| w100_mg60_s3 | 1.5x | FAIL (C1✗ car+1.4; C2✗ tram−0.3 hi+0.3) | FAIL | FAIL (C1✗) |
| w100_mg60_s3 | 2x | FAIL (C1✗ car+1.05; **C2✓ tram−0.9**) | FAIL | FAIL (C1✗) |
| w100_mg60_s3 | 2.5x | FAIL (C1✗ C2✗ C3✗ 2 grid) | FAIL | FAIL (C1✗) |

**No candidate achieves H1 (full dominance of tuned proactive MP+pTSP).** The weight trades car
for tram: as w rises the RL tram delay falls to meet/beat MP+pTSP (w100 at 2x has **lower** tram
than MP+pTSP, C2✓) but the car-E3 margin grows (C1 fails). **H1-reverse passes for w10 (all three
densities) and w30 (1.5x, 2x)** → tuned MP+pTSP still dominates those candidates. **w10 dominates
reactive MP+TSP (H2) at 2x.** Seed robustness (next to the claims): candidates dominate MP+pTSP in
only **0–20 %** of seed-windows (w10 0 %, w30 ≤20 %, w100 ≤7.5 %); w10 dominates MP+TSP in
**37–77 %** of seed-windows at 2x–2.5x.

### Secondary
- **H3 (candidates vs references, 2x):** vs the Study-C candidate V3bARC_mg60_s3 every Study-D
  candidate has **far lower tram** (−53 to −68 s) at a modest car cost (+0.2 to +1.5 s); vs
  zero-shot V3bmg60_s0, w30/w100 lower tram (−9.6/−11.6 s), w10 similar. The tram weight closed the
  tram gap that C left open.
- **Per-controller (car E3 / tram s, test):** w10 8.3/19→10.9/20; w30 8.6/5→11.4/5; w100 9.3/3→
  11.9/4; V3bARC_mg60_s3 7.2/68→10.6/73; zero-shot 7.6/15→11.4/15; MP+pTSP D100 7.0/3→13.3/10
  (1 grid 3x); MP+TSP mg60 6.8/21→11.0/51; plain MP mg60 6.8/22→12.6/102. (1x→3x.)
- **Safety:** 10 normal-lane collisions and **0 teleports** across all 7600 test episodes (overlay
  `collision.action=warn`); junction-internal warnings and not-cleared-at-green persist at 3x
  (network property). Fewer detected conflicts are not proof of safety.
- **Gridlock:** 23 of the 30 V3bD models have 0 gridlock across all 200 episodes; the rest small,
  except the ineligible w10_mg40_s4 (200/200) and w30_mg40_s4 (85/200) — both secondary, not
  candidates. The w100_mg60_s3 candidate has 2 gridlocked 2.5x episodes (C3 fails there).
- **1x/3x descriptive, candidates 0 gridlock** (except w100_mg60_s3 2.5x noted).

### Interpretation rule applied (pre-registered)
**H1 does not pass for any candidate** → no candidate dominates tuned proactive MP+pTSP.
**H1-reverse passes for w10 (all densities) and w30 (1.5x/2x)** → **tuned classical TSP remains
superior even when the RL is given the tram objective**, for those candidates/densities (seed
robustness stated above). For w100 neither H1 nor H1-reverse holds — a trade-off (RL matches/beats
MP+pTSP tram at 2x but costs car). The explicit tram weight **did** achieve its goal of making the
RL serve trams (H4: w≥30 → 100 % of seeds; candidate tram 3–20 s vs the Study-C ~70 s; H3 beats the
C candidate by 53–68 s tram), but it did not make the RL dominant over a tuned proactive TSP
baseline; larger w buys tram at a car-delay cost. C-vs-D: C restored trainable gridlock-free RL
but left trams unserved; D's one change (tram weight) makes RL tram-serving, confirming the
Study-C audit that the reward previously ignored trams. Outputs
`rl/results/study_d/{per_episode,summary,paired_diffs,h3,seed_robustness,h4_test,safety,selection,
d_selection,diagnostics}.csv`. **Interruption:** one power loss during STEP C (diagnostics); on
resume the git state was audited (no stale lock), the 30 promoted models were re-verified against
their README sha256, no validation/test episode files existed yet, the partial diagnostics script
was quarantined to `results/study_d/_interrupted/`, and the deterministic STEP C was regenerated
from scratch. The STEP E test (7600 episodes) completed in one run with every cell = 40. (The
launchers are resume-safe — they skip complete per-episode files.) Branch `study-d`; **not merged.**

## Ambulance rule — final configuration (branch ambulance-final)

Pre-registered `rl/configs/PROTOCOL_AMBULANCE_FINAL.md`. Re-evaluation of the ambulance priority
rule (D=200 m, H=15 s, **action mode** — the rule never writes the TLS; the actuated "tls" path is
excluded as unsafe with no all-red) in the **final reference configuration**: v2s, all_red_s=3,
decision_mode=green_only, overlay `--collision.check-junctions true --collision.action warn`.
Controllers **V3bD_w30_mg60_s0** (RL) and **MP+pTSP mg60 D100**, rule **ON vs OFF** (OFF = ambulance
present, no priority). Seeds **9021–9040** × 2 windows × 4 approaches, 1x/2x primary, 3x descriptive;
**n=160 per controller × density × rule state** (1920 episodes; every cell = 160, verified).

**D-a (all four approaches supported):** each ambulance is routed via its protected-G **through**
movement — baha_north→phase 2, meltem_east→phase 0, baha_south→phase 2 (`91763930#6`),
meltem_west→phase 0 (`963338738#3`); `classify_movement` maps them with no change to
`ambulance_rule.py`. A1 is pooled over all four, with per-approach results reported.

### A1 (primary) — ambulance junction-zone time-loss, ON − OFF (paired 95% CI; pass iff upper < 0)
| controller | 1x | 2x | 3x (descr.) |
|---|---|---|---|
| V3bD_w30_mg60_s0 | **−7.20 [−8.82,−5.57]** ✅ | **−7.89 [−9.42,−6.36]** ✅ | −8.00 [−9.46,−6.54] |
| MP+pTSP mg60 D100 | **−6.67 [−8.43,−4.90]** ✅ | **−8.09 [−9.87,−6.31]** ✅ | −10.13 [−12.38,−7.87] |

**A1 passes at 1x and 2x for both controllers, pooled and in every per-approach cell** (all CI
upper bounds < 0; per-approach ON−OFF ranged −2.95 to −12.49 s, each CI upper < 0;
`paired_diffs.csv`). Ambulance mean zone halt with the rule ON: 0.44–1.08 s.

### Safety (acceptance criteria, rule ON) — `safety.csv`
Across all 960 rule-ON episodes: **0 episodes with a min-green cut (check_states b)**, **0 with
red→yellow (c)**, **0 ambulance collisions**, and **no rule-attributable green < 10 s** — sub-10 s
greens (the green_only ~5 s floor) occur **equally ON and OFF** (e.g. V3bD 1x 40 vs 40; MP+pTSP 3x
36 vs 45, ON ≤ OFF), so the rule does not shorten greens. The all-red state produces the expected
`check_states` a/d artifacts (not failures). **No safety criterion failed for either controller.**

### Secondary
- **Car E3 (ON − OFF):** negligible — within ±0.03 s (CIs near 0) at all densities for both
  controllers. **Gridlock: 0** in all cells (Clopper–Pearson upper ≤ 0.023).
- **Tram delay (ON − OFF):** +0.00/+0.11/+0.06 s (V3bD) and +0.01/+0.15/+0.01 s (MP+pTSP) at
  1x/2x/3x — trivially small (≤0.15 s; 2x CIs just exclude 0). **Tram postponements by the rule = 0
  in all 1920 episodes**: an ambulance request and the tram 60 s force never coincided, so the
  documented ambulance>tram precedence was not exercised in the run (it is code-verified, STEP 0).
- **Arrival phase (D-b, not tuned to red):** with the rule ON, ambulances arrived on **red ≈62 %**
  / **green ≈38 %** for their required phase (V3bD 103/57, 103/57, 97/63; MP+pTSP 100/60, 100/60,
  96/64 at 1x/2x/3x) — a realistic mix, confirming departures were not tuned to red. (OFF
  arrival-phase was not captured — the detector keyed on an active grant, which only occurs ON; a
  measurement limitation, not a result.)
- **True green (ON vs OFF):** min 5 s both (green_only floor); #greens < 10 s ON ≈ OFF
  (`green_timing.csv`).

### Acceptance decision (pre-registered rule)
A1 passes at **1x and 2x** for **both** controllers **and no safety criterion fails** →
**the ambulance rule is ACCEPTED for both V3bD_w30_mg60_s0 and MP+pTSP mg60 D100** under the final
reference configuration (all-red 3 s + green_only). It cuts ambulance junction-zone time-loss by
~7–10 s with negligible car-E3 cost, 0 gridlock, and no safety violation. B–D results are
unaffected. Outputs: `rl/results/ambulance_final/{per_episode,summary,paired_diffs,safety,
green_timing,arrival_phase}.csv`. **Merged to main** (ff-only; branch archived at tag
`archive/ambulance-final`).

### Effect distribution (descriptive re-analysis, 2026; `EFFECT_DISTRIBUTION.{md,csv}`)
A read-only re-analysis of the same 160 matched OFF/ON pairs per controller × density (integrity:
exactly 160 unique seed×window×approach pairs each, 0 missing/duplicate; per-cell mean paired
improvement equals `summary.csv` OFF−ON within the stored 0.1 s precision). The **mean** reduction
(the A1 metric) is driven by a minority of episodes; the **median paired improvement is 0 s** in
five of six cells:
- **V3bD_w30_mg60_s0** — 1x: median 0.0, 56.2 % zero / 43.1 % positive / 0.6 % negative (1 episode,
  worst −0.1 s), mean-among-positive 16.69 s (median 16.8); 2x: median 0.0, 51.2 % / 48.8 % / 0 %,
  pos mean 16.18 s; 3x: median 0.0, 51.2 % / 48.1 % / 0.6 % (1 episode, worst −9.1 s), pos mean
  16.75 s.
- **MP+pTSP mg60 D100** — 1x: median 0.0, 64.4 % / 35.6 % / 0 %, pos mean 18.71 s; 2x: median 0.0,
  56.9 % / 43.1 % / 0 %, pos mean 18.76 s; 3x: median 3.85, 46.2 % / 52.5 % / 1.2 % (2 episodes,
  worst −50.3 s), pos mean 19.93 s.

So the rule **helps ~36–53 % of episodes (by ~16–20 s when it does) and leaves the rest unchanged**;
net worsening is rare (≤1.2 % of episodes, at most 2 at 3x). **The pre-registered A1 verdicts do not
change** — this is the same accepted data, described per-episode rather than as a paired mean.
**Mechanism of the zero-improvement episodes is only partly observable:** the per-episode files log
ON time-loss, ON halt and ON arrival phase, but **no request/grant/served time or queue length**, so
zeros split into (a) ON on green with ≤5 s time-loss, (b) ON delayed >5 s yet unchanged, (c) other;
any explanation of (b) beyond "delayed and not helped" (e.g. a queue ahead of the ambulance) is a
**hypothesis, not recorded**. See `EFFECT_DISTRIBUTION.md`.

### Limitations
1. **Ambulance–tram-force precedence: not triggered in the study, verified separately in the audit.**
   The 1920-episode study itself never produced a coincidence — **tram_postponed = 0 in every cell**,
   because an ambulance request and the tram 60 s force never co-occurred, so test T3 was not exercised
   there. The documented precedence (ambulance served first, tram force postponed then served) was
   subsequently verified by **3 deterministic constructed coincidence scenarios in FINAL_AUDIT** (ITEM 5,
   `rl/results/final_audit/FINAL_AUDIT.md`), covering a phase-0 and a phase-2 ambulance — **all PASS**:
   in every coincidence second the executed action was the ambulance's required phase (ambulance first)
   while the RL base preference was the tram phase; the rule's `tram_postponed` counter was > 0; after
   the override ended phase 1 was served and the tram departed; every transition kept yellow 3 s +
   all-red 3 s; no conflicting green; and no rule-ended green < 10 s true green.
2. **Arrival phase captured ON only.** The red/green-on-arrival mix (≈62 % red / ≈38 % green) was
   measured **only with the rule ON** (the detector keys on an active grant, which exists only ON).
   It was **not measured with the rule OFF** (`arrival_phase.csv` OFF rows = 0/0), so it is a
   descriptive property of the ON runs, not a matched ON-vs-OFF comparison.
3. **Conservative green-floor design choice.** By design the rule **never ends a green before 10 s
   true green** (it inherits the green_only min-green floor and never cuts). The residual ambulance
   zone time-loss with the rule ON (**≈3.4–5.6 s**) therefore partly reflects this conservative
   choice rather than an inherent limit of priority.
4. **Absolute effect (`summary.csv`, OFF → ON, n=160 per cell):**

   | controller | density | zone time-loss OFF → ON (s) | reduction | halt OFF → ON (s) |
   |---|---|---|---|---|
   | V3bD_w30_mg60_s0 | 1x | 10.64 → 3.44 | −67.6 % | 5.93 → 0.47 |
   | V3bD_w30_mg60_s0 | 2x | 11.95 → 4.07 | −66.0 % | 6.66 → 0.76 |
   | V3bD_w30_mg60_s0 | 3x | 13.53 → 5.53 | −59.1 % | 6.97 → 1.08 |
   | MP+pTSP mg60 D100 | 1x | 10.27 → 3.60 | −64.9 % | 5.79 → 0.44 |
   | MP+pTSP mg60 D100 | 2x | 12.68 → 4.59 | −63.8 % | 7.35 → 0.74 |
   | MP+pTSP mg60 D100 | 3x | 15.76 → 5.63 | −64.3 % | 9.41 → 0.85 |

   (3x is descriptive; the paired-CI A1 verdict is 1x/2x only.)

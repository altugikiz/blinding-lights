# Verification of the real-plan implementation (STEP 3, Phase A)

Date 2026-12-06, branch `real-plan-study`. Implementation commits: 0320c7c, 59f91e6, 71769da.
Script: `rl/real_plan_study/rp_verify.py`. Raw output: `verify/verification.json`; per-episode
outputs: `verify/batch_w4/`, `verify/batch_w1/`. **Validation seed 101 only** (window 0809). No
evaluation seed (10001–10020) was used; `rp_run.py` refuses them by construction.

**Result: every check PASSES.** One test bug was found and fixed during the work (part D below).
One wording issue about information parity needs a decision (part F).

## A. Static: conflicting greens per phase (both programs)

All 45 phase states of each program were checked: 5 greens + 20 yellow + 20 all-red, 90 states
in total. A pair is a conflict if it is a foe in the request table or in the TraCI internal
foes, excluding pairs that leave from the same lane (`rl/results/real_plan_prep/foes.json`; same
rule as REAL_PLAN_ANALYSIS.md §2). Moving links = G, g, y.

| program | states | states with a conflicting pair moving | per-link transition issues (r→y, missing yellow, continuing link not G, wrong all-red) |
|---|---|---|---|
| `real_plan_uturn_sens` (main) | 45 | **0** | **0** |
| `real_plan` (sensitivity) | 45 | **0** | **0** |

## B. Runtime: every second of every verification episode

Batch: {fixed, replica g_p=3/d_det=40, MP+pTSP headlink, MP+pTSP full, RL env with a random
masked policy (seed 7)} × {main, sens} × {1x, 3x}, seed 101, window 0809, parity guard on,
overlay `--collision.check-junctions true --collision.action warn`. Values are from the
MAX_WORKERS=4 run; the MAX_WORKERS=1 run is identical (part C).

| controller | scenario | density | arrived/scheduled | gridlock | conflicting greens | G→r w/o yellow | r→y | min/max-green violations | truncated greens | PT starts (w/o detection) | 60 s force firings | collisions normal/internal | teleports | parity calls checked / violations |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| fixed-time (4d) | main | 1x | 469/483 (97.1%) | 0 | 0 | 0 | 0 | 0/0 | 1 | 10 (0) | 0 | 0/0 | 0 | 0 / 0 |
| fixed-time (4d) | main | 3x | 1360/1449 (93.9%) | 0 | 0 | 0 | 0 | 0/0 | 1 | 10 (0) | 0 | 0/0 | 0 | 0 / 0 |
| fixed-time (4d) | sens | 1x | 458/471 (97.2%) | 0 | 0 | 0 | 0 | 0/0 | 1 | 10 (0) | 0 | 0/0 | 0 | 0 / 0 |
| fixed-time (4d) | sens | 3x | 1322/1413 (93.6%) | 0 | 0 | 0 | 0 | 0/0 | 1 | 10 (0) | 0 | 0/0 | 0 | 0 / 0 |
| replica g_p=3 d_det=40 (4b) | main | 1x | 475/483 (98.3%) | 0 | 0 | 0 | 0 | 0/0 | 1 | 10 (0) | 0 | 0/0 | 0 | 3045 / 0 |
| replica g_p=3 d_det=40 (4b) | main | 3x | 1367/1449 (94.3%) | 0 | 0 | 0 | 0 | 0/0 | 1 | 10 (0) | 0 | 0/0 | 0 | 4650 / 0 |
| replica g_p=3 d_det=40 (4b) | sens | 1x | 463/471 (98.3%) | 0 | 0 | 0 | 0 | 0/0 | 1 | 10 (0) | 0 | 0/0 | 0 | 3113 / 0 |
| replica g_p=3 d_det=40 (4b) | sens | 3x | 1343/1413 (95.0%) | 0 | 0 | 0 | 0 | 0/0 | 1 | 10 (0) | 0 | 0/0 | 0 | 4405 / 0 |
| MP+pTSP headlink (4c) | main | 1x | 476/483 (98.6%) | 0 | 0 | 0 | 0 | 0/0 | 1 | 10 (0) | 0 | 0/0 | 0 | 11665 / 0 |
| MP+pTSP headlink (4c) | main | 3x | 1413/1449 (97.5%) | 0 | 0 | 0 | 0 | 0/0 | 1 | 10 (0) | 0 | 0/0 | 0 | 26876 / 0 |
| MP+pTSP headlink (4c) | sens | 1x | 463/471 (98.3%) | 0 | 0 | 0 | 0 | 0/0 | 0 | 10 (0) | 0 | 0/0 | 0 | 11573 / 0 |
| MP+pTSP headlink (4c) | sens | 3x | 1374/1413 (97.2%) | 0 | 0 | 0 | 0 | 0/0 | 1 | 10 (0) | 0 | 0/0 | 0 | 22678 / 0 |
| MP+pTSP full (4c) | main | 1x | 476/483 (98.6%) | 0 | 0 | 0 | 0 | 0/0 | 0 | 10 (0) | 0 | 0/0 | 0 | 37143 / 0 |
| MP+pTSP full (4c) | main | 3x | 1263/1449 (87.2%) | 1 | 0 | 0 | 0 | 0/0 | 1 | 10 (0) | 0 | 0/0 | 0 | 58223 / 0 |
| MP+pTSP full (4c) | sens | 1x | 460/471 (97.7%) | 0 | 0 | 0 | 0 | 0/0 | 1 | 10 (0) | 0 | 0/0 | 0 | 36210 / 0 |
| MP+pTSP full (4c) | sens | 3x | 1375/1413 (97.3%) | 0 | 0 | 0 | 0 | 0/0 | 1 | 10 (0) | 0 | 0/0 | 0 | 46138 / 0 |
| RL env, random masked policy (4a) | main | 1x | 472/483 (97.7%) | 0 | 0 | 0 | 0 | 0/0 | 1 | 10 (0) | 3 | 0/0 | 0 | 0 / 0 |
| RL env, random masked policy (4a) | main | 3x | 1343/1449 (92.7%) | 0 | 0 | 0 | 0 | 0/0 | 1 | 10 (0) | 3 | 0/0 | 0 | 0 / 0 |
| RL env, random masked policy (4a) | sens | 1x | 459/471 (97.5%) | 0 | 0 | 0 | 0 | 0/0 | 1 | 10 (0) | 3 | 0/0 | 0 | 0 / 0 |
| RL env, random masked policy (4a) | sens | 3x | 1350/1413 (95.5%) | 0 | 0 | 0 | 0 | 0/0 | 1 | 10 (0) | 3 | 0/0 | 0 | 0 / 0 |

- **Conflicting greens, missing yellow, r→y:** 0 in all 20 episodes. The check runs every second
  on the actual signal state.
- **Min/max green:** 0 violations. The only exceptions are the **green running at 3600 s** (the
  "truncated greens" column, at most 1 per episode). In 2 episodes the hour ended inside a
  transition, so there is none.
- **Decision schedule:** every completed green has a duration in {8, 13, 18, …} ∪ {max} for
  its phase. Checked over all greens of the 20 episodes: 0 exceptions.
- **PT only on detection:** 200 PT starts; 0 started without a tram detected within 100 m.
  Forced starts also have a tram at ≤ 12 m.
- **60 s force firings:** 0 for fixed-time, replica and both MP modes; 3 per episode for the
  random policy. The random policy ignores trams; the force then fires as the shared safety net.
- **Collisions:** 0 normal and 0 internal. Teleports: 0 (teleporting is disabled, as in every
  study).
- **Sensitivity demand:** U-turn trips removed for seed 101: 12 at 1x and 36 at 3x
  (`demand/uturn_removed.csv`, one row per removed vehicle). This matches REAL_PLAN_ANALYSIS.md §7.
- **Gridlock sanity:** see the arrived/scheduled column. One episode is gridlocked (MP-full, main
  3x: 1263/1449 = 87.2 %). The others arrive at 92.7–98.6 %.

## C. Determinism

| test | result |
|---|---|
| Same batch with MAX_WORKERS=1 vs MAX_WORKERS=4 (20 episodes) | **identical**: every column of every per-episode CSV and every green-interval CSV, 20/20 |
| One episode per controller run again in-process (main 1x) vs the batch row | **identical** for all 5 controllers (0 differing fields) |
| RL env driven by the fixed-time decision rule vs `rp_run.py` fixed (main 1x) | **identical**, 37/37 metric fields |

The fixed-time imitation test runs through the same episode core, so this shows the RL env adds
no side effects: observation and reward computation only read state.

## D. Transition sequence (per second)

Every change from one green to another was checked on the recorded per-second state strings: it
must show exactly 3 s of the program's `Y:a->b` state, then exactly 3 s of `AR:a->b`, then green b.

| run (replica g_p=3/d_det=40) | changes checked | bad | unknown states |
|---|---|---|---|
| main 1x | 229 | **0** | 0 |
| main 3x | 240 | **0** | 0 |
| sens 1x | 231 | **0** | 0 |
| sens 3x | 242 | **0** | 0 |

**Test bug, fixed:** the first version of this check decoded state strings back to phase names.
Several transitions share an identical string; for example, the plain all-red is all `r` for
every pair without continuing links. The decoding was therefore ambiguous and reported false
failures (221/229). The check now compares each run's string with the expected Y/AR strings of
the actual (from, to) pair. The scheduler itself was unchanged.

## E. Information parity

**Mechanism:**
- Controllers receive only the mask and the scheduler state (current phase, elapsed green,
  interrupted phase), plus the shared `DetectorInterface` (`rp_detectors.py`). No controller
  holds a TraCI handle.
- The 60 s force and PT availability are applied by the shared `Scheduler` for every controller.

**Runtime assertion (`ParityGuard`):** while a controller decides, a profile hook checks every
entry into the `traci` package and records a violation unless the call stack passes through
`rp_detectors.py`.
- Real controllers: 0 violations in all 20 episodes; 3 045–58 223 entry calls checked per
  episode. The fixed-time controller and the random policy make 0 calls; they use only the mask.
- **Negative control:** a test controller that calls `traci.vehicle.getIDCount()` directly was
  caught on every decision: 604 violations out of 604 calls.

**Inputs per controller (all through `DetectorInterface`):**

| controller | inputs |
|---|---|
| fixed-time | mask, scheduler state (PT availability = tram detected within 100 m, via the mask) |
| municipal replica | mask, scheduler state; `phase_demand` (vehicles in each approach's 200 m zone, for skipping); `seconds_since_crossing` (virtual point detector d_det upstream of the stop line on the phase's approach lanes) |
| MP+pTSP headlink | mask, scheduler state; `mp_scores("headlink")` = `pressure.lane_demands`: per incoming lane the 200 m zone vehicle count **and the head vehicle's next TLS link** (`getNextTLS`) |
| MP+pTSP full | mask, scheduler state; `mp_scores("full")` = `pressure.movement_demands`: per movement the 200 m upstream count split by each vehicle's next link, **and the 200 m downstream count on the exit lane** |
| RL | mask, scheduler state; `rl_observation` (31 features, below). Reward (training only): zone pressure **out − in** over 200 m upstream and downstream, − 29 · trams within 200 m |

## F. Finding needing a decision: §3 wording vs the reused definitions

PREREGISTRATION §3 says controllers see "vehicle positions, speeds and halting state on the 7 car
approach lanes and their 200 m upstream zones" and trams within 100 m. The reused
final-configuration definitions go somewhat beyond that wording:
1. **MP+pTSP full** (a pre-registered grid option, §6) reads **downstream exit-lane counts within
   200 m** and every vehicle's next movement. That is the PressLight definition
   (`pressure.movement_demands`).
2. **MP+pTSP headlink** reads the **head vehicle's next movement** (`getNextTLS`), exactly as the
   final configuration's MP.
3. **Upstream-zone membership** (RL observation features 21–24, replica skip, MP lane demands)
   uses each vehicle's route: the vehicle counts only if its route continues onto the approach
   edge. This is the existing `tls_env` / `pressure` definition, the same for every controller.

None of this was changed, because the pre-registration fixes these controllers by citing that
code. The tuning (STEP 4) runs the grid exactly as pre-registered, including MP-full. Whether
the thesis should treat items 1–2 as an information advantage of the MP baseline, or a future
amendment should restrict them, is **for the author to decide**. It is recorded here before any
evaluation.

## G. RL environment

**Observation length:** 31 at every decision (2 × 302 decisions checked).

**Mask unit tests (scheduler, 12 cases): 12/12 pass.**

| case | mask [P1 P2 P3 P4 PT] |
|---|---|
| P1 at 8 s, no tram | 1 1 1 1 0 |
| P1 at max 55 s | 0 1 1 1 0 |
| P3 at max 30 s | 1 1 0 1 0 |
| P2, tram detected | 1 1 1 1 1 |
| P2, tram detected, re-lock | 1 1 1 1 0 |
| P4, 60 s force | 0 0 0 0 1 |
| P4, 60 s force overrides re-lock | 0 0 0 0 1 |
| PT 8 s, tram detected (hold valid) | 1 1 1 1 1 |
| PT 8 s, no tram (hold invalid) | 1 1 1 1 0 |
| PT at cap 30 s, tram detected | 1 1 1 1 0 |
| PT at cap 30 s, force (cap absolute) | 1 1 1 1 0 |
| PT 13 s, force before cap | 0 0 0 0 1 |

**Observation-derived mask** (used in the DQN target): over 604 decisions of a random masked
policy (main 1x and 3x), it disagreed with the exact scheduler mask **0 times**. The only possible
disagreement is the PT re-lock guard, which the observation cannot represent; it did not occur
in these runs. The policy always acts with the exact mask.

**Fixed-time imitation through the env:** identical to the fixed-time controller (part C).

## Implementation notes (not deviations; recorded for transparency)

- **Exploration.** The final configuration's `MaskedDQN.predict` overrides SB3's ε-greedy
  `DQN.predict` (`rl/masked_dqn.py`). SB3 therefore explores only in its warm-up
  (num_timesteps < learning_starts = 1000, unmasked uniform actions), and the ε schedule has no
  effect afterwards. `RPMaskedDQN` reproduces this behaviour exactly. In the environment, an
  action invalid under the exact mask (possible only in warm-up) is replaced by hold, if valid,
  else the lowest valid index, and counted (`invalid_actions` in the training log). The final
  configuration's sumo-rl env instead ignored invalid switches before min green.
- **Tram-window RNG.** The random training tram window is drawn from the same generator as level
  and demand seed (`default_rng(1000 + seed)`), not from Python's global `random` as in
  `TLSEnv`, so that it is reproducible and resumable.
- **Threads.** torch uses 1 thread per training run (one core per run, MAX_WORKERS ≤ 4).
- **Virtual detector on short lanes.** If d_det exceeds the lane length (north lane 58.9 m with
  d_det = 60 m), the detector sits at the lane start.

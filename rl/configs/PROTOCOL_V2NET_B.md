# Junction-only evaluation with GENERATED demand — Pre-registration (branch `v2-junction-only`)

Frozen before the evaluation run. Exploratory, on a branch; NOT merged to main. **No
training.** Follows the CLAUDE.md metric policy and provenance rule.

## Purpose

Measure the controllers on the junction-only network (`sumo/v2/osm.net.xml.gz`) with a
**properly generated** demand that replaces the clone-based cut files. The generated demand
(`rl/make_v2_demand.py`): volume scales **uniformly per movement** (each movement =
round(level × its 1x base count)), and arrivals are **independent Uniform[0,3600) s** drawn
from a seed-specific RNG, so different seeds give different arrival times. This removes the
legacy artifacts documented in `rl/results/v2net_checks.md` (2x/3x clone pairs/triplets at
+2.13 s; 1.5x/2.5x non-uniform fixed 422-subset shifted 24–48 min; all seeds sharing arrivals).

The legacy cut files (`sumo/v2/v2.passenger.*.rou.xml`) are kept as **clone demand (legacy)**
and are untouched.

## Controllers (ambulance rule OFF, no ambulances)

- **V2mg40** with the tram-service mask — 3 selected models `rl/models/final/`
  (`V2mg40_s0_ck_190000`, `V2mg40_s1_ck_190000`, `V2mg40_s2_ck_10000`), obs v2 29-dim,
  max_green 40, tram_force on — **zero-shot** (trained on the full network, not retrained).
- **Max-Pressure** headlink at **max green 40** and **max green 60**.
- **actuated_y3** and **actuated_y3s** (SUMO actuated programs).

## Demand / seeds / windows

- Levels **1x, 1.5x, 2x, 2.5x, 3x** (generated).
- The **10 stage-2 evaluation seeds 42–51**; each seed is used **both** as the SUMO seed and
  as the demand seed (one generated demand file per (level, seed)).
- Both stage-2 windows **08:00–09:00** and **17:00–18:00** (real T3 tram timetable, cut to
  the reduced net; unchanged).
- **Paired design:** within a (seed, window) every controller sees the SAME generated demand
  file (demand depends on (level, seed), not window or controller).

## Metrics (CLAUDE.md metric policy)

- **Primary:** car **E3** junction-zone control delay and **tram delay**
  (`JunctionControlDelayTracker`; hardcoded free-flow baseline = identical to full net).
- **Secondary:** total delay with its **zone / elsewhere / unfinished / backlog**
  decomposition; arrived vehicles; insertion backlog; **teleports**; **collisions**
  (`traci.getCollisions()`); **share of gridlocked episodes** (arrived cars < 90 % of that
  demand file's scheduled cars).
- Reported as **means with 95 % CI** (unit = episode; RL pools its 3 models), and **paired
  differences** between controllers over matched (seed, window) episodes with 95 % t-CI
  (reported pairs: V2mg40 vs Max-Pressure mg60, V2mg40 vs actuated_y3s).
- Per-episode per-link signal-safety count recorded (`rl/signal_safety.py`).

## Comparison

Generated demand vs legacy clone demand on the **same network**, per controller and level
(the legacy results are the "Junction-only network, zero-shot" section already in RESULTS.md).

## Assumptions / status (PROVISIONAL)

- **Turning shares are synthetic** — per-movement base counts come from the osmWebWizard 1x
  base demand (`sumo/v2/v2.passenger.1x.rou.xml`), NOT measured turning counts.
- **Random (uniform) arrivals are an ASSUMPTION**, not a measurement; the base profile is
  flat so the generated process is stationary over the hour.
- **3x is a stress level**, not a measured peak hour (cf. `rl/results/demand_reality_check.md`).

## Outputs

Raw per-episode CSVs under `rl/results/v2net_b/` (gitignored); tracked summary
`rl/results/v2net_b_summary.csv`; tracked `rl/results/v2net_b_manifest.csv` with the sha256
of every generated demand file used.

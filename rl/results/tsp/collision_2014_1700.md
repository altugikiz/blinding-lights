# Collision / teleport in the TSP test — seed 2014, 3x, window 1700

Diagnostic re-run with event logging (branch `safety-log`). **No existing result file changed.**
Inputs verified identical to the TSP test by sha256: demand `gen_3.0_2014.rou.xml` `c83aab8b…`,
net `sumo/v2s/osm.net.xml.gz` `535bf6e5…`, tram `sumo/v2/v2.tram.1700.rou.xml` `a693993f…`.

## Determinism check (re-run vs `rl/results/tsp/per_episode/*_3x_2014_1700_episode.csv`)

| controller | car_e3 | tram_delay | arrived | collisions | teleports | match |
|---|---|---|---|---|---|---|
| maxpressure_mg40 | 8.19 == 8.19 | 66.66 == 66.66 | 1429 == 1429 | 1 == 1 | 1 == 1 | ✅ |
| mptsp_mg40 | 7.96 == 7.96 | 48.75 == 48.75 | 1428 == 1428 | 1 == 1 | 1 == 1 | ✅ |

## The event (verified, from SUMO `--collision-output` and `--error-log`)

Both controllers produced the **identical** event (same time, vehicles, lane, position, speeds):

- SUMO collision-output:
  `<collision time="747.00" type="collision" lane="963338738#3_1" pos="0.18"
  collider="g26_262" victim="g6_261" colliderType="veh_passenger" victimType="veh_passenger"
  colliderSpeed="4.37" victimSpeed="5.44" …>` (overlap gap = −7.06 m).
- SUMO error-log (teleport):
  `Warning: Teleporting vehicle 'g26_262'; collision with vehicle 'g6_261',
  lane='963338738#3_1', gap=-7.06, time=747.00, stage=move.`
  then `Warning: Vehicle 'g26_262' teleports beyond arrival edge '963338738#3', time=747.00.`
- Event CSVs (`*_events.csv`) captured the same at the decision step (hook timestamp 748 s,
  one step after SUMO's 747.00 s — the hook reads `getTime()` after the step; **747.00 s is the
  authoritative SUMO time**), with TLS state `rrrrGGGGggrrrrrGGGggr` = phase 0, phase_idx 0.

**The 1 collision and the 1 teleport are the same event:** the teleport is SUMO's
collision-resolution teleport of `g26_262` (`--collision.action=teleport`, default; and
`--time-to-teleport=-1` from sumo-rl disables jam teleports, so this is not a jam teleport).

## Vehicles, movements, lane

- `g6_261` (victim) route `… 336112873#4 963338738#3` = **baha_north → left turn** (link 2)
  onto exit edge `963338738#3`.
- `g26_262` (collider) route `91763916#5 963338738#3` = **meltem_east → left turn** (link 9)
  onto the **same** exit edge `963338738#3`.
- Lane `963338738#3_1` is a **normal outgoing (exit) edge lane** (no `:` internal-junction
  prefix; it is the downstream destination of the left-turn movements), and `pos=0.18 m` is at
  the **very start** of that exit lane, just past the junction. It is not a junction-internal
  lane and not an insertion edge.

## Signal state over the preceding 10 s (maxpressure_mg40; deterministic re-run)

```
t=736–738: yyyyrrrrrrryyyyrrrrrr   (yellow, transition into phase 0)
t=739–749: rrrrGGGGggrrrrrGGGggr   (phase 0, Meltem E+W through/right)
```
The collision at t≈747 occurred **8 s into a stable phase-0 green**, **not at a yellow/red
onset**. In phase 0 the two left movements have different signals: meltem_east-left (link 9) =
`g` (permissive), baha_north-left (link 2) = `r`. Both controllers record `safety_total=0`
(no conflicting-green per `rl/signal_safety.py check_states` on the TARGET_TLS phase strings).

## Verified vs interpretation

**Verified:**
- Same event in both runs: identical time 747.00 s, collider `g26_262`, victim `g6_261`, lane
  `963338738#3_1`, pos 0.18 m, speeds 4.37 / 5.44 m/s, overlap gap −7.06 m, type `collision`.
- The teleport is the collision-resolution teleport of that collision (SUMO log, same vehicle
  and time); with `time-to-teleport=-1` it is not a jam teleport.
- Both vehicles are **left turns merging onto the same exit edge** `963338738#3`
  (baha_north link 2 and meltem_east link 9); the event is on the normal exit lane, not a
  junction-internal lane; `collision.check-junctions=false`, so it was detected on that lane.
- It is **not** a yellow/red-onset event (phase 0 green stable from t=739).
- Controller-timing-dependent: of 2000 TSP episodes, only `maxpressure_mg40` and `mptsp_mg40`
  (both headlink **mg40**) produced it; all 8 other controllers on the **same demand** (incl.
  the mg60 versions) had 0/0.

**Interpretation (not proven):**
- The most likely mechanism is a **merge/overlap on the shared left-turn exit lane**:
  `g26_262` (permissive-left from meltem_east) turned onto `963338738#3_1` into the rear of
  `g6_261`, which was still clearing the start of that exit lane (left turn from baha_north
  served in an earlier phase), at 3x demand where the exit was congested. The `type="collision"`
  (rear/overlap, gap −7.06) at the lane start is consistent with this. Exactly why the two
  left-turners reached that point together under mg40 timing (and not under the other
  controllers) is **inference from the timing**, not independently proven.
- Confirming the precise cause would need per-second position/lane traces of `g6_261` and
  `g26_262` over t≈740–747 and the internal-junction right-of-way at the merge (e.g. a re-run
  with `--collision.action warn --fcd-output` and lane/junction logging) — described only, not
  run here.

## Files
`rl/results/tsp/safety_rerun/{maxpressure_mg40,mptsp_mg40}_3x_2014_1700_{events.csv,collision.xml,sumo.log}`
and `_episode.csv`. These are new diagnostic files; no existing result was modified.

# Safety audit — hidden junction conflicts behind the 2014/1700 collision

Branch `safety-log`. Read-only w.r.t. experiment results; no controller, phase plan, result, or
experiment SUMO option changed. Golden PASS before and after. The audit runs (Step 2) use the
**detection-only** options `--collision.check-junctions true --collision.action warn`, which were
verified non-perturbing (below); the experiments themselves keep `check-junctions=false`,
`collision.action=teleport` and are untouched.

## Step 1 — trajectory of the 2014/1700 event (verified)

Re-run of `maxpressure_mg40`, 3x, seed 2014, window 1700 (determinism MATCH: car_e3 8.19,
tram 66.66, arrived 1429, 1 collision, 1 teleport — equal to the recorded episode). Internal
via-lane lengths: link 2 (baha_north left) 20.95 m, link 9 (meltem_east left) 15.22 m; both feed
the **same** out-lane `963338738#3_1`. Per-second trajectory (`traj_2014_1700.csv`), key rows:

| t | phase | g6_261 (victim, baha_north-left = link 2) | g26_262 (collider, meltem_east-left = link 9) |
|---|---|---|---|
| 725–735 | 2 (Baha green) | on internal lane `…_2_0`, pos 13.7→20.85, decel to 0 (blocked at junction exit) | approaching on `91763916#5_2`, stops at line (link 9 red in phase 2) |
| 736–738 | yellow | advances to 2nd internal segment `…_21_0` (pos→1.5), creeping | still stopped at line |
| **739** | **0 (Meltem green)** | **still on internal lane `…_21_0`** (link 2 now RED), pos 1.5, ~0 m/s | enters internal `…_9_0` under permissive **'g'** (pos 0.9) |
| 740–747 | 0 | still on `…_21_0`, pos 1.5→5.8 | on `…_9_0`, pos 4.4→14.4 |
| **747** | 0 | — collision — | — SUMO: collision with g6_261, lane `963338738#3_1`, gap −7.06 → teleport g26_262 |
| 748–750 | 0 | emerges on out-lane `963338738#3_1` (pos 0.6→16.4) | (teleported away) |

**Verified answers:**
- **When did g6_261 enter the junction / its signal then?** It was on the junction-internal lane
  of link 2 by t≤725, i.e. it entered during **phase 2** when **link 2 (baha_north-left) is green**.
- **Was it on an internal lane at t=739 (phase-0 onset)?** **Yes** — on `…_21_0`, the 2nd internal
  segment of its left-turn path, still inside the junction, with link 2 now red. It had **not
  cleared**; it was blocked because its exit edge `963338738#3` was congested (3x).
- **When did g26_262 enter?** At **t=739**, the phase-0 onset, under link 9's permissive **'g'**.
- **Did g26_262 yield / did SUMO's foe logic see g6_261?** No — g26_262 proceeded through the
  internal lane into the merge and overlapped g6_261 (gap −7.06); with `collision.check-junctions
  =false` SUMO performed **no junction-internal conflict check**, so the foe on the internal lane
  was not prevented. Only the downstream overlap on the normal out-lane `963338738#3_1` was
  detected (t=747), then resolved by teleporting g26_262.
- **Junction travel time at observed speeds:** g6_261 was blocked (~24 s from internal entry to
  clearing); g26_262 traversed `…_9_0` in ~9 s. There is **no all-red clearance** — yellow (3 s,
  t=736–738) is followed directly by the conflicting green at t=739 while a vehicle is still inside.

## Step 2 — hidden-conflict sensitivity audit (exploratory; no hypothesis verdicts)

**Dynamics-identity check (required precondition):** on a representative 0-teleport episode
(`maxpressure_mg60`, 3x/2014/1700) the detection-only options gave **identical** car_e3 (8.22),
tram_delay (66.39) and arrived (1429) vs without them → the overlay is observational. (Caveat:
`collision.action=warn` suppresses the collision-resolution teleport, so it would change dynamics
only in episodes that teleported under the experiments — the 2 mg40/2014/1700 cells; those are not
re-measured as "identical".) PTSP test demand, seeds 3001–3020, both windows, 40 episodes/cell.

### (a) Junction-internal collision warnings (detected only with `check-junctions=true`; invisible to the experiments)
| controller | density | episodes w/ ≥1 internal coll (of 40) | total internal-coll warnings | link pairs (link_a-link_b:count) |
|---|---|---|---|---|
| V3bmg60_s0 | 1x | 0 | 0 | nan |
| V3bmg60_s0 | 2x | 8 | 16 | 2-9:12;13-19:4 |
| V3bmg60_s0 | 3x | 13 | 44 | 2-9:36;-1-9:4;8-16:2;2-12:1;-1-12:1 |
| ptsp_mg60_D50 | 1x | 0 | 0 | nan |
| ptsp_mg60_D50 | 2x | 2 | 4 | 2-9:4 |
| ptsp_mg60_D50 | 3x | 13 | 54 | 2-9:46;8-16:2;-1-9:2;8-12:2;1-13:1;-1-1:1 |
| mptsp_mg60 | 1x | 0 | 0 | nan |
| mptsp_mg60 | 2x | 1 | 2 | 2-12:1;-1-12:1 |
| mptsp_mg60 | 3x | 19 | 66 | 2-9:56;-1-9:2;1-8:2;2-12:2;-1-12:2;8-16:1;-1-16:1 |
| maxpressure_mg40 | 1x | 0 | 0 | nan |
| maxpressure_mg40 | 2x | 6 | 15 | 2-9:9;1-13:4;2-12:1;-1-12:1 |
| maxpressure_mg40 | 3x | 15 | 64 | 2-9:57;8-16:3;-1-16:1;2-12:1;-1-12:1;-1-9:1 |
| maxpressure_mg60 | 1x | 0 | 0 | nan |
| maxpressure_mg60 | 2x | 2 | 5 | 2-9:3;2-12:1;-1-12:1 |
| maxpressure_mg60 | 3x | 17 | 70 | 2-9:68;2-12:2 |
Link pairs: `2-9` = baha_north-left × meltem_east-left (the 2014/1700 pair); `2-12`, `8-16`,
`13-19`, `1-13`, `1-8` are other internal foes; `-1` = a colliding vehicle whose lane was not
mappable at that step (secondary internal segment). Counts are warnings, not distinct events.

### (b) "Junction not cleared at green onset": vehicles still on internal lanes of links that just turned red
| controller | density | episodes w/ ≥1 (of 40) | green onsets with uncleared veh | uncleared-vehicle count (summed) |
|---|---|---|---|---|
| V3bmg60_s0 | 1x | 34 | 73 | 80 |
| V3bmg60_s0 | 2x | 40 | 382 | 482 |
| V3bmg60_s0 | 3x | 40 | 1250 | 1918 |
| ptsp_mg60_D50 | 1x | 31 | 68 | 72 |
| ptsp_mg60_D50 | 2x | 40 | 309 | 388 |
| ptsp_mg60_D50 | 3x | 40 | 1068 | 1581 |
| mptsp_mg60 | 1x | 32 | 79 | 82 |
| mptsp_mg60 | 2x | 40 | 306 | 384 |
| mptsp_mg60 | 3x | 40 | 981 | 1401 |
| maxpressure_mg40 | 1x | 34 | 66 | 74 |
| maxpressure_mg40 | 2x | 40 | 306 | 370 |
| maxpressure_mg40 | 3x | 40 | 949 | 1365 |
| maxpressure_mg60 | 1x | 31 | 79 | 82 |
| maxpressure_mg60 | 2x | 40 | 328 | 411 |
| maxpressure_mg60 | 3x | 40 | 957 | 1394 |
## Verified vs interpretation

**Verified:**
- The 2014/1700 collision is a left-turn merge on the shared out-lane `963338738#3_1` by a vehicle
  (g6_261) that entered in phase 2 and was **still inside the junction at the phase-0 onset**, and a
  vehicle (g26_262) that entered under phase-0 permissive 'g' (Step 1 trajectory).
- With `check-junctions=true`, **internal-junction collisions are detected in many 3x episodes for
  every controller** (13–19 of 40; dominant pair 2-9), and in a few 2x episodes; **none at 1x**.
  These are invisible in the experiments (`check-junctions=false`).
- **"Not cleared at green onset" is pervasive**: 40/40 episodes at 2x and 3x for every controller,
  rising steeply with density (≈70 onsets at 1x → ≈300–410 at 2x → ≈950–1900 at 3x). It occurs for
  the RL controller (V3bmg60_s0) at a magnitude comparable to the Max-Pressure controllers.
- The detection overlay is non-perturbing on a normal (0-teleport) episode (identity check).

**Interpretation (not proven):**
- The hidden conflict is a property of the **network + phase plan** (left-turn movements from
  different approaches sharing the exit edge `963338738#3`, permissive 'g', and **no all-red
  clearance**) under congested exits at 2x/3x — not a property of a specific controller. The single
  collision that surfaced in the TSP experiment was the rare case where the overlap also reached the
  **normal** out-lane, which `check-junctions=false` can detect; the many internal-only conflicts
  stay on the junction-internal lanes and are not detected or resolved in the experiments.
- The per-controller differences in internal-collision counts at 3x are within a band (44–70
  warnings) and are **not** interpreted here as a controller ranking (exploratory measurement).

## What an all-red clearance interval would change (described only; not implemented)

Inserting an all-red interval between the yellow and the next conflicting green (e.g. 2–3 s of
all-red after phase 2 before phase 0) would give vehicles that entered on a permitted green time to
**clear the junction-internal lanes before a conflicting movement receives green**. In the 2014/1700
case it would have let g6_261 vacate `…_21_0`/the exit before g26_262 (link 9) was released, removing
the merge overlap. It would reduce the "not-cleared-at-green-onset" counts and the internal-conflict
exposure generally, at the cost of a small reduction in effective green time per cycle (throughput).
This is a **phase-plan change** and is deliberately **not** made here (it would change every result);
it is noted as the structural fix the audit points to.

## Files
`traj_2014_1700.csv` (Step 1), `audit_per_episode.csv`, `audit_summary.csv` (Step 2). New files only;
no existing result modified.

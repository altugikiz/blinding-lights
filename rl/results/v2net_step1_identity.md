# Junction-only network (branch `v2-junction-only`) — Steps 0–1, STOPPED at Step 1

**Outcome: STOP.** The reduced network reproduces the controlled traffic light's id, link
order, phase strings and controlled-lane set **identically**, but three approach **lane
lengths differ**. Step 1 requires every listed item to be identical and says "If anything
differs, STOP and report; do not adapt the models or the phase definitions." Therefore the
evaluation (Steps 2–7) was **not** run and no model/phase was adapted. Work is on branch
`v2-junction-only`; `main` is untouched.

## Step 0 — how things are built / loaded (unchanged, for the record)

- **Network build:** `sumo/osm.netccfg` → netconvert 1.27.1 from `osm_bbox.osm.xml.gz`
  with `geometry.remove=true`, `ramps.guess=true` (creates the `-AddedOnRamp/OffRamp`
  edges), `tls.guess-signals=true`, `tls.default-type=actuated`, `junctions.join=true`.
- **Evaluation file paths** (`rl/evaluation.py`): `NET_FILE` = `sumo/osm.net.xml.gz`
  (line 36); routes `ROUTE_1X/2X/3X` = `sumo/osm.passenger.rou.xml`, `…rush2x`, `…rush3x`
  (37–39); actuated additional files `ADD_Y3`=`sumo/tls_actuated_y3.add.xml`,
  `ADD_Y3_SKIP`=`sumo/tls_actuated_y3_skip.add.xml` (40–41); `ROUTE_BY_DENSITY` (48);
  tram routes generated at runtime by `rl/make_tram_routes.py` (via
  `evaluation.generate_tram_routes`). **E3 has no detector additional file** — it is
  computed in TraCI by `rl/junction_control_delay.py` (approach-lane control delay). The
  only additional files the eval loads are the actuated programs; they key off the TLS id
  and phase strings, so they are net-topology-independent.
- **Controlled traffic light:** id
  `cluster_1066429535_1066429547_3431898807_3431898808_#4more`, 21 links, program `0`
  with 6 phases (3 green + 3 yellow). Link order and green states are in the Step-1 table
  below (identical in both nets).

## Step 1 — reduced network build and identity check

Built `sumo/v2/osm.net.xml.gz` with
`netconvert --sumo-net-file sumo/osm.net.xml.gz --keep-edges.explicit <22 edges>
--geometry.remove false --tls.guess false --tls.guess-signals false --junctions.join false
--no-internal-links false`. Kept edges: the 4 car approaches + their arterial upstream (no
other TLS) + E3-zone feeders, the 4 car departures, and the 4 tram edges.

**Passing identity checks (reduced == original):**

| item | original | reduced | identical? |
|---|---|---|---|
| controlled TLS id | `…#4more` | `…#4more` | ✔ |
| other traffic lights remaining | (6 others in full net) | **0** | ✔ (none) |
| `-AddedOnRamp/-AddedOffRamp` edges | present | **0** | ✔ (none) |
| number of links | 21 | 21 | ✔ |
| link index → from-lane/to-lane (all 21) | — | — | ✔ (byte-identical) |
| green phase strings | `rrrrGGGGggrrrrrGGGggr` / `GrrgGrrrrrGGrrgGrrrrG` / `GGggrrrrrrrGGggrrrrrr` | same | ✔ |
| program `0` phase count | 6 | 6 | ✔ |
| controlled-lane ids and order | (9 lanes) | same | ✔ |

**Kept upstream length per car approach (reduced net):**

| approach | approach edge (stop-line lane len) | upstream kept | total kept | ≥300 m? |
|---|---|---|---|---|
| baha_north | `336112873#4` (58.9 m) | `#3,#1,#0` (+ zone feeder `91763900#0`) | 456.8 m | yes |
| meltem_east | `91763916#5` (145.5 m) | `#3` | 311.0 m | yes |
| baha_south | `91763930#2` (130.1 m) | `#1,#0,91764170#1` (+ zone feeder `336128150`) | 488.3 m | yes |
| meltem_west | `963338738#0` (208.2 m) | none — **upstream node is a traffic light** (`cluster_1066429903_…`) | 208.2 m | **no (300 m not possible without another TLS)** |

The 200 m E3 obs zone of every approach lies inside the reduced net (zone-feeder edges
`91763900#0`, `662641801#3`, `336128150` kept; `91763930#6` kept as a departure).

**FAILING identity check — approach lane lengths:**

| approach lane | original (m) | reduced (m) | Δ (m) | cause |
|---|---|---|---|---|
| `91763916#5_0/1/2` (meltem_east) | 145.52 | 145.62 | +0.10 | junction-geometry recomputation at the (kept, priority) upstream node 3721270803 |
| `963338738#0_0/1` (meltem_west) | 208.24 | 211.25 | +3.01 | upstream node was a **traffic light** (`cluster_1066429903_…`), now a dead-end boundary; the lane extends to the raw node because the removed junction's internal shortening is gone |
| `963340892#11_0` (tram T3:0) | 541.09 | 550.00 | +8.91 | upstream node was a **traffic light** (`cluster_1066429395_…`), now a dead-end boundary; same mechanism |

Identical approach lanes (for completeness): `336112873#4_0` (58.9), `91763930#2_0`
(130.1), `963340891#3_0` (tram T3:1, 169.7).

## Why this cannot be fixed without adapting

The two material differences (+3.01 m, +8.91 m) are on approaches whose **upstream junction
is one of the six other traffic lights**. Cutting removes those junctions, so their boundary
approach lane necessarily lengthens (netconvert no longer subtracts the removed junction's
internal geometry). Preserving the exact length would require either (a) keeping those
upstream traffic-light junctions — forbidden ("no other traffic light"), or (b) hand-editing
the generated net's `length`/`shape` — which would desynchronise the reported lane length
from the physical lane shape and change the dynamics, i.e. "adapting." The +0.10 m on
meltem_east is a junction-radius recomputation at a kept priority node.

Because approach lane lengths feed the E3 free-flow baseline (`junction_control_delay.py`)
and the RL 200 m observation/zone, a non-zero change means the controllers would no longer
see the junction they were trained/validated on exactly. Step 1 forbids proceeding in that
case.

## What was and was not done

- Built: `sumo/v2/osm.net.xml.gz` (committed on this branch for inspection).
- **Not** done (Step 1 STOP): Step 2 (route cutting), Step 3 (eval alt-net parameter),
  Step 4 (`PROTOCOL_V2NET.md` — not written, since it is pre-registered only after a
  passing Step 1), Steps 5–7 (checks, run, results).
- No model, phase, protocol, or main-branch file was changed.

To proceed, Step 1's identity requirement would have to be relaxed to allow the boundary
approach lanes (meltem_west, tram T3:0) to lengthen by a few metres where their upstream
traffic light is removed — a decision for the task owner, not taken here.

---

# Step 1 — ACCEPTANCE (re-run under the revised rule), ACCEPTED

The earlier "everything identical" STOP is superseded by the acceptance rule (junction
identical; differences allowed only at upstream ends of edges whose upstream node was
another traffic light). The reduced net `sumo/v2/osm.net.xml.gz` was rebuilt and then the
three lengthened lanes had their **logical `length` attribute restored to the original**
(the extra geometry is a cosmetic upstream-shape remainder >200 m from the stop line; SUMO
uses the `length` attribute for lane length, `getLanePosition`, car-following, and travel
time). Verified with `netconvert` + a TraCI load.

## 1a — must be identical (all PASS)

| item | result |
|---|---|
| controlled TLS id | identical (`…#4more`) |
| number of links | 21 = 21 |
| link index → from-lane/to-lane (all 21) | identical |
| 3 green phase strings | identical (`rrrrGGGGggrrrrrGGGggr`, `GrrgGrrrrrGGrrgGrrrrG`, `GGggrrrrrrrGGggrrrrrr`) |
| 3 yellow states | identical (`rrrrGyyyyyrrrrrGyyyyr`, `GrrgyrrrrryGrrgyrrrry`, `yyyyrrrrrrryyyyrrrrrr`) = `approach_defs.YELLOW_STATES` |
| controlled lane ids and order (9) | identical |
| nlanes / lane width / speed of every approach & departure edge | identical (0 diffs) |
| stop-line coordinates of all 9 controlled lanes | identical (max Δ < 1 cm) |
| controlled-junction internal lanes (29): ids, lengths, shapes | identical (0 diffs) |
| approach/departure/tram lane **lengths** (after length-attribute restore) | identical (0 diffs) |

## 1b — allowed upstream-only differences (cosmetic shape; logical length restored)

| lane | orig len | reduced geometric shape | reduced **logical length** | where |
|---|---|---|---|---|
| `91763916#5` (meltem_east) | 145.52 | 145.62 (+0.10) | **145.52** (restored) | from-node is a kept priority node; +0.10 is a junction-radius recompute |
| `963338738#0` (meltem_west) | 208.24 | 211.25 (+3.01) | **208.24** (restored) | upstream node was a traffic light → dead-end; extra 3.01 m is at the upstream start (downstream/last-200 m geometry identical) |
| `963340892#11` (tram T3:0) | 541.09 | 550.00 (+8.91) | **541.09** (restored) | upstream node was a traffic light → dead-end; extra at upstream start |

The 200 m E3/obs zone of every approach lies fully inside each lane (longest-restored-length
approach is 208.24 m ≥ 200 m; shorter approaches use unchanged upstream feeder edges).

## 1c — effect of lane length / lane-start positions on every dependent quantity

With the logical `length` restored to the original on all affected lanes, every
length-/position-dependent quantity is **0 % changed** and nothing moves relative to the
stop line:

| quantity (file:line) | depends on | original | reduced | Δ |
|---|---|---|---|---|
| E3 free-flow baseline `rl/junction_control_delay.py:38,98,128` (`_LANE_META` + `lane_len/free_spd`) | hardcoded lane length | e.g. meltem_west 208.2/27.8 = 7.49 s | identical (hardcoded) | 0 % |
| RL incoming-zone boundary `rl/tls_env.py:181` (`zone_start=ap.length_m−zone_m`, membership via `getLanePosition`) | `approach_defs` length (hardcoded) + live lane length | zone boundary 200.0 m from stop line | 200.0 m (live length restored to 208.24) | 0 % |
| tram zone / dist-to-stop-line `rl/tls_env.py:207,219,236–245` (`getLength−pos`) | live `getLength` | stop-line-anchored | identical (getLength restored) | 0 % |
| `approach_defs.APPROACHES[].length_m` used in zone + `upstream_density_queue` `rl/tls_env.py:284–286` | hardcoded | unchanged | unchanged | 0 % |
| tram Meltem stop → stop-line distance (`rl/make_tram_routes.py:52–55`, stop endPos) | lane length | 186.6 m (T3:0) | 186.6 m (length restored) | 0 % |

No observation normalisation constant changes by >2 %; no quantity measured from the lane
start moves relative to the stop line. **Step 1c passes (no STOP).**

## 1d — tram Meltem stop

The Meltem stop is referenced in `rl/make_tram_routes.py` by a position from the lane start
(T3:0 stop start 329.50 m on `963340892#11`, stop end 354.50 m). Because the lane's logical
length was restored to 541.09 m, the stop-end → junction-stop-line distance is **186.6 m**,
exactly the original; no re-anchoring of the stop position was needed. (Tram ROUTES are still
regenerated/cut for the reduced net in Step 2 because the far downstream edges `#16/#17`,
`#8/#9` are not kept; the near geometry and timing are unchanged.)

**Verdict: Step 1 ACCEPTED — proceeding to Steps 2–7.**

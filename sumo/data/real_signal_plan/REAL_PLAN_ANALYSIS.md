# Real signal plan: preparatory analysis (branch `real-plan-prep`, READ-ONLY, not merged)

**Status: PROVISIONAL, descriptive only.** This is not a study and was not pre-registered. Nothing
here ranks controllers. The network (`sumo/v2s/`) and the demand (synthetic osmWebWizard turning
shares, uniform arrivals) are still PROVISIONAL (see CLAUDE.md "Demand provenance" / "Network
provenance"). No existing model, controller, network, demand, protocol or result was changed.
Golden (821 / 20.65 / 8.73) PASS at the start and at the end.

Source document: `Tramvayli_Kavsak_Sinyalizasyon_Plani_MELTEM.jpg`, Antalya BB Trafik Şube
Müdürlüğü, CİMER answer 28.10.2026 (see `README.md` in this folder for provenance and the
verbatim transcription).

Scripts (new): `rl/real_plan_prep/{net_mapping,make_real_plan_program,capacity_run,launch_capacity,summarize}.py`.
Outputs: `rl/results/real_plan_prep/`.

---

## 1. Mapping the plan onto the network (STEP 1)

Source: `sumo/v2s/osm.net.xml.gz` TLS `cluster_1066429535_…_#4more`, read with sumolib. The approach
is the position of the lane end relative to the junction centre (1113.98, 966.23); the direction is
SUMO's connection `dir`. Table: `rl/results/real_plan_prep/link_table.csv`.

| link | from lane → to lane | dir | approach | plan group | verified |
|---|---|---|---|---|---|
| 0 | 336112873#4_0 → 91763916#7_0 | r | north | 4 | yes |
| 1 | 336112873#4_0 → 336112873#8_0 | s | north | 4 | yes |
| 2 | 336112873#4_0 → 963338738#3_1 | l | north | 4 | yes |
| 3 | 336112873#4_0 → 91763930#6_0 | t (U-turn) | north | not on plan | yes |
| 4 | 91763916#5_0 → 91763930#6_0 | r | east | 2 | yes |
| 5 | 91763916#5_0 → 91763916#7_0 | s | east | 2 | yes |
| 6 | 91763916#5_1 → 91763916#7_1 | s | east | 2 | yes |
| 7 | 91763916#5_2 → 91763916#7_2 | s | east | 2 | yes |
| 8 | 91763916#5_2 → 336112873#8_0 | l | east | 15 | yes |
| 9 | 91763916#5_2 → 963338738#3_1 | t (U-turn) | east | not on plan | yes |
| 10 | 963340892#11_0 → 963340892#14_0 | s | tram (westbound) | 13 | yes |
| 11 | 91763930#2_0 → 963338738#3_0 | r | south | 3 | yes |
| 12 | 91763930#2_0 → 91763930#6_0 | s | south | 3 | yes |
| 13 | 91763930#2_0 → 91763916#7_2 | l | south | 3 | yes |
| 14 | 91763930#2_0 → 336112873#8_0 | t (U-turn) | south | not on plan | yes |
| 15 | 963338738#0_0 → 336112873#8_0 | r | west | 1 | yes |
| 16 | 963338738#0_0 → 963338738#3_0 | s | west | 1 | yes |
| 17 | 963338738#0_1 → 963338738#3_1 | s | west | 1 | yes |
| 18 | 963338738#0_1 → 91763930#6_0 | l | west | 14 | yes |
| 19 | 963338738#0_1 → 91763916#7_2 | t (U-turn) | west | not on plan | yes |
| 20 | 963340891#3_0 → 963340891#6_0 | s | tram (eastbound) | 13 | yes |

**Result:** the expected mapping holds for all 21 links. Group 4 → 0,1,2; group 2 → 4–7; group 15 → 8;
group 3 → 11–13; group 1 → 15–17; group 14 → 18; tram 13 → 10, 20; U-turns → 3, 9, 14, 19.

**Side finding (now fixed, labels only):** the movement *text labels* in `rl/approach_defs.py`
`LINK_MOVEMENTS` did not match the net's `dir`. For example, link 1 was labelled "U-turn" but is
`s`, and link 3 "right" but is `t`. The (from-edge, to-edge) pairs were correct. The labels were
corrected on this branch. The full old→new table, the consumer grep, and the existing descriptive
outputs that still carry old names are in `rl/results/ERRATA.md` E6. No logic reads the labels except
through `.startswith("tram")`, which is unchanged. Some `Approach.description` strings still give
the wrong travel direction (e.g. `baha_north` "northbound"); they are not changed here, and the
approach names themselves (= location) are correct.

### Orientation (verified with network coordinates)

The net is UTM zone 36 (projected, north-up). Positions below are relative to the junction centre.

- **Tram in the Meltem median, running east–west:** the tram approach edges have headings 272°
  (963340892#11, westbound, centroid +278 m E) and 91° (963340891#3, eastbound, −97 m W). Their
  lateral offsets (y ≈ −5…+4 m) lie between the westbound Meltem car lanes (y ≈ +7…+10 m) and the
  eastbound Meltem car lanes (y ≈ −7…−12 m). → verified.
- **Meltem Camii is north-east:** the repo's OSM extract (`sumo/osm_bbox.osm.xml.gz`, way 91763898,
  `name="Meltem Camii"`, `building=mosque`; polygon in `sumo/osm.poly.xml.gz` in the same projected
  frame) has its centroid at (+45 m E, +34 m N), bearing 53°. This matches the drawing, where
  "MELTEM CAMİ" is in the top-right quadrant. → verified (to the extent that OSM is correct).
- **Approach directions match the drawing (north-up reading):** the east approach (91763916#5,
  heading 270°, north half of Meltem) carries westbound groups 2/15, top-right on the drawing. The
  west approach (963338738#0, heading 90°, south half) carries eastbound groups 1/14, bottom-left.
  Baha north (336112873#4, 188°) is southbound group 4, and Baha south (91763930#2, 7°) is
  northbound group 3. This is right-hand traffic, consistent with the drawing. The drawing has no
  north arrow; the mosque position is what fixes the orientation.

### Lane counts (network, not verified against reality)

| approach | edge | lanes (lane use from connections) | length |
|---|---|---|---|
| north (Baha, southbound) | 336112873#4 | **1** shared: R/S/L/U | 58.9 m |
| east (Meltem, westbound) | 91763916#5 | **3**: L0 R+S, L1 S, L2 S+L+U | 145.5 m |
| south (Baha, northbound) | 91763930#2 | **1** shared: R/S/L/U | 130.1 m |
| west (Meltem, eastbound) | 963338738#0 | **2**: L0 R+S, L1 S+L+U | 208.2 m |
| exits | 91763916#7 / 963338738#3 / 336112873#8 / 91763930#6 | 3 / 2 / 1 / 1 | |

All lane widths are 3.2 m, a netconvert value. The plan drawing is **schematic**. It shows signal
groups and arrows (separate heads for through and left on Meltem), but no lane counts, lane widths
or turn-lane storage lengths. The network lane counts are OSM/netconvert output. Note in particular
that the network has **no exclusive left-turn lane** on either Meltem approach: lefts share the
innermost lane with through traffic and U-turns. **To verify the lane counts:** dated aerial or
satellite imagery (lane markings and arrows per approach, storage length of any left pocket),
street-level imagery or a site visit, the municipality's scaled design/as-built drawing of the
junction (the signal design drawing at scale, including loop-detector positions), and the OSM
`lanes` / `turn:lanes` tags with their sources. The network was not changed.

Pedestrian groups 5–12 are **not modelled**: the v2s net has 0 crossings and 0 walking areas.

## 2. Real-plan TLS program (STEP 2)

`sumo/v2s/tls_real_plan.add.xml` defines programID **`real_plan`** (static, 45 phases, controller-driven
with `setPhase`; not used by any existing study). The greens (21 links, net index order) are:

| phase | groups | state | green links |
|---|---|---|---|
| P1 | 1+14 | `rrrrrrrrrrrrrrrGGGGrr` | 15–18 |
| P2 | 2+15 | `rrrrGGGGGrrrrrrrrrrrr` | 4–8 |
| P3 | 3 | `rrrrrrrrrrrGGGrrrrrrr` | 11–13 |
| P4 | 4 | `GGGrrrrrrrrrrrrrrrrrr` | 0–2 |
| PT | 1+2+13 | `rrrrGGGGrrGrrrrGGGrrG` | 4–7, 10, 15–17, 20 |

- **U-turns 3, 9, 14, 19 are red in every phase.** This is an explicit ASSUMPTION: the plan shows no
  U-turns.
- **Transitions (ASSUMED values, since the plan gives neither):** yellow 3 s, then all-red 3 s,
  between every ordered pair of greens (20 pairs, 40 transition phases). Per link: green in both
  phases → stays `G`; green only in the "from" phase → `y` then `r`; otherwise `r`. Phases 0–11 are
  P1→P2→P3→P4 at maximum greens (the program also runs natively as the fixed-time cycle); PT is index
  12; the other transitions are chained with `next`.
- `sumo/v2s/real_plan_limits.json` records min/max green from the plan: **P1 8–55, P2 8–45, P3 8–30,
  P4 8–30 s; PT on demand, limits NOT given** (null), plus the list of items the plan does not give.

### Static safety check (foes/request table)

Source: the junction request table (sumolib `areFoes`), cross-checked against TraCI
`lane.getInternalFoes` over each link's internal lanes (`rl/results/real_plan_prep/foes.json`). The
two sources disagree on 24 pairs. 20 of these are same-origin-lane pairs (lane sharing, not a
crossing). The other 4 — (0,13), (0,19), (2,11), (9,11) — are flagged by TraCI only. The check uses
the **union** of both sources, excluding same-origin-lane pairs. Results:
`rl/results/real_plan_prep/static_safety.csv`.

| phase | green links | permissive `g` | conflicting pairs green together |
|---|---|---|---|
| P1 | 4 | 0 | **0** |
| P2 | 5 | 0 | **0** |
| P3 | 3 | 0 | **0** |
| P4 | 3 | 0 | **0** |
| PT | 9 | 0 | **0** |
| 40 yellow / all-red transitions | — | 0 | **0**; no `r→y`, no `G→r` without yellow |
| *old generated P0 (Meltem)* | 11 | 4 | *12* (lefts 18/19 vs E-throughs, lefts 8/9 vs W-throughs) |
| *old generated P1 (tram+rights)* | 8 | 2 | *2* (3–4, 14–15) |
| *old generated P2 (Baha)* | 8 | 4 | *6* (incl. 2 TraCI-only) |

The old permissive `g` lefts do not appear in any real-plan phase.

### U-turn demand (impact of the "U-turns red" assumption)

The generated demand (`rl/make_v2_demand.py`, per-movement base × level) gives per hour
(`rl/results/real_plan_prep/uturn_demand.csv`):

| level | vehicles crossing the TLS | U-turns | share | east (link 9) | west (link 19) | north/south |
|---|---|---|---|---|---|---|
| 1x | 446 | 12 | 2.69 % | 11 | 1 | 0 |
| 1.5x | 673 | 18 | 2.67 % | 16 | 2 | 0 |
| 2x | 892 | 24 | 2.69 % | 22 | 2 | 0 |
| 2.5x | 1111 | 30 | 2.70 % | 28 | 2 | 0 |
| 3x | 1338 | 36 | 2.69 % | 33 | 3 | 0 |

The share is small, but **decisive in this network**. Both U-turn links leave from a *shared* lane:
link 9 from east L2 (shared with through 7 and left 8), and link 19 from west L1 (shared with 17 and
18). Teleporting is disabled (`time_to_teleport=-1`). The first U-turn vehicle to reach the stop line
therefore waits forever and blocks that lane. Observed in 1x seed 101/0809: east L2 blocked from
≈410 s, west L1 from ≈610 s, with 19 and 27 halting vehicles behind them at 3600 s, while all other
approach lanes were empty. For this reason STEP 3 also reports a **sensitivity variant** (clearly
not the plan as specified), `sumo/v2s/tls_real_plan_uturn_sens.add.xml`. In it each U-turn is green
only in its own approach's split phase (19 in P1, 9 in P2, 14 in P3, 3 in P4) and red in PT,
because U-turns cross the tram tracks. Its static check also gives 0 conflicting pairs in every
phase and transition (`static_safety_uturn_sens.csv`). Whether U-turns are permitted at the real
junction is **unknown**.

## 3. Capacity check (STEP 3, descriptive, no RL)

**Setup.**
- **Episodes:** validation seeds 101/102 × tram windows 0809/1700 × densities 1x/1.5x/2x/2.5x/3x,
  i.e. 20 episodes per controller, 140 in total.
- **Demand:** generated with `make_v2_demand`; byte-identical to the seed-101/102 files of the
  allred_b/allred_c studies.
- **Common settings:** v2s net, 3600 s, yellow 3 s + all-red 3 s, decisions only in green
  (green_only), overlay `--collision.check-junctions true --collision.action warn`.
- **SUMO options:** identical to sumo-rl's launch (teleport off, max-depart-delay −1).
- **Gridlock:** canonical Definition A, arrived cars < 0.9 × the demand file's vehicle count.
- **Metrics:** car E3 and tram delay from `JunctionControlDelayTracker` with `JCD_FREE_SPD`.

**Controllers (fully specified in `rl/real_plan_prep/capacity_run.py`):**
- **(a) fixed_max:** P1 55 / P2 45 / P3 30 / P4 30, sequence P1→P2→P3→P4. PT is inserted only when
  the existing tram 60 s rule forces it: a tram within 12 m of its stop line, stopped, with ≥ 60 s
  accumulated, after the current green has run ≥ 8 s.
- **(b) fixed_min:** the same, with every green at 8 s.
- **(c) actuated:** every green ≥ 8 s, then extended in 5 s steps while any vehicle is halting on
  the phase's approach lanes, up to the phase max; no phase skipping. PT is called when a tram is
  detected within 12 m of the stop line (any speed), after ≥ 8 s of the current green.
- **PT rule (all three; ASSUMED, the plan gives no PT limits):** ≥ 8 s, ends as soon as no tram is
  within 12 m of a stop line, capped at 30 s. The sequence then continues with the successor of the
  interrupted phase.
- **Reference:** the existing generated 3-phase plan with plain Max-Pressure headlink mg60, run
  through `evaluation.run_episode` exactly as in the study runners (v2s, all_red 3, green_only, same
  overlay).

Tram phases cannot be detected earlier: in every real-plan phase except PT the tram links are red,
so each tram stops.

**Degree of saturation (ESTIMATE, definition in `summarize.py`):** X = D / (S · G), where:
- D = scheduled vehicles on the phase's links, exact from the demand file.
- G = the phase's own green seconds in the episode. PT is not credited, so X for P1/P2 is slightly
  pessimistic.
- S = the saturation discharge rate measured in the simulation (SUMO Krauss), pooled over greens
  that ended with a residual queue. Real-plan values come from the U-turn-sensitivity runs: P1 0.90,
  P2 0.84, P3 0.41, P4 0.41 veh per green-second (P1 from only 28 and P4 from only 16 saturated
  greens). The old plan's P0 value is 0.60 (11 greens). Old P2 (Baha) never ended a green with a
  residual queue in 20 episodes, so its S, and hence its X, cannot be estimated.
- S is **not** a field saturation flow.
- In the primary (U-turns red) runs, X ignores the U-turn lane blocking, so it is a *nominal* value.

### Results (4 episodes per cell; full table: `rl/results/real_plan_prep/capacity_tables.md`, `summary.csv`, `saturation.csv`)

Each cell gives arrived/scheduled (%), gridlock count out of 4, then car E3 (s) and tram delay (s):

| controller | 1x | 1.5x | 2x | 2.5x | 3x |
|---|---|---|---|---|---|
| **(a) fixed_max**, U-turns red | 78.2 %, **4/4**, 253 / 70 | 79.9 %, **4/4** | 77.0 %, **4/4** | 77.7 %, **4/4** | 77.3 %, **4/4**, 181 / 70 |
| **(b) fixed_min**, U-turns red | 79.6 %, **4/4**, 224 / 74 | 80.6 %, **4/4** | 77.6 %, **4/4** | 77.0 %, **4/4** | 72.5 %, **4/4**, 235 / 74 |
| **(c) actuated**, U-turns red | 78.7 %, **4/4**, 244 / 8 | 78.8 %, **4/4** | 73.3 %, **4/4** | 73.0 %, **4/4** | 67.0 %, **4/4**, 228 / 9 |
| (a) fixed_max, U-turn sens. | 96.9 %, 0/4, 56 / 70 | 97.2 %, 0/4, 58 | 97.4 %, 0/4, 61 | 96.9 %, 0/4, 65 | 97.0 %, 0/4, 72 / 70 |
| (b) fixed_min, U-turn sens. | 98.3 %, 0/4, 22 / 74 | 98.4 %, 0/4, 25 | 98.3 %, 0/4, 32 | 97.3 %, 0/4, 51 | 93.6 %, 0/4, 102 / 74 |
| (c) actuated, U-turn sens. | 98.3 %, 0/4, 23 / 12 | 98.2 %, 0/4, 25 | 98.2 %, 0/4, 32 | 97.8 %, 0/4, 42 | 97.5 %, 0/4, 60 / 12 |
| *reference: 3-phase + MP mg60* | 98.6 %, 0/4, 6.7 / 23 | 98.6 %, 0/4, 8.0 / 32 | 98.9 %, 0/4, 9.1 / 67 | 98.7 %, 0/4, 9.6 / 76 | 98.5 %, 0/4, 10.8 / 95 |

Max queue per approach, N/E/S/W (halting vehicles on the approach edge and its 200 m-zone upstream
edges, max over episodes), with the degree of saturation per phase X (P1 W / P2 E / P3 S / P4 N):

| controller | 1x max queue | 3x max queue | X at 3x |
|---|---|---|---|
| fixed_max (U red) | 7/**47**/9/33; east end-backlog 22.5 veh | 26/**59**/22/46; backlog E 146, W 57 | nominal 0.47/0.60/1.00/0.95 |
| fixed_min (U red) | 3/**45**/5/31 | 15/50/22/55 | nominal 0.97/1.05/1.13/1.02 |
| actuated (U red) | 6/**47**/8/32 | 36/55/23/44; backlog N 66, E 146 | nominal 0.49/0.49/1.16/2.09 |
| fixed_max (U sens.) | 7/12/9/10 | 26/27/24/27 | 0.47/0.64/**1.00**/0.95 |
| fixed_min (U sens.) | 3/8/5/7 | 16/**44**/23/20 | 0.97/**1.13**/**1.13**/1.02 |
| actuated (U sens.) | 3/8/5/7 | 16/19/16/21 | 0.99/1.02/1.02/**1.05** |
| MP mg60, 3-phase | 3/3/2/3 | 6/8/7/7 | old P0 0.89; old P2 not estimable |

**Safety in the runs:**
- **Real-plan controllers (all 120 episodes):** 0 collisions (normal and internal lanes), 0 `G→r`
  without yellow, 0 `r→y`, minimum observed green 8 s (excluding greens cut by the 3600 s end).
- **MP reference:** 0 normal-lane collisions; 2 internal-lane collisions at 3x. Its `G→r`-without-
  yellow counts (296–554 link-events per cell) are the documented all-red artifact of the 3-phase
  implementation: continuing links drop to red at all-red onset (FINAL_AUDIT ITEM 3, "expected
  all-red artifacts"). Minimum green is 10 s outside end-of-hour truncations.

**PT service:** actuated ran one PT per tram (10 or 11). In window 1700 the fixed controllers ran
10 PT phases for 11 trams. 10 trams arrived; the 11th was still waiting at 3600 s and enters the
tram delay as an incomplete (flushed) record. The fixed controllers give a tram delay of ≈ 70–74 s
at every density, because a tram can only enter through the 60 s rule.

### Conclusion (STEP 3, descriptive, PROVISIONAL)

- **As specified (U-turns red), the real phase structure does not carry the current demand at any
  density.** All three controllers gridlock in 4/4 episodes already at 1x (arrivals 67–81 %). The
  cause is not phase capacity: the first U-turn vehicle permanently blocks a shared lane. The
  **east approach (Meltem westbound, lane L2, 11 of 12 U-turns at 1x) fails first**, then the west
  approach (lane L1). The nominal X is ≤ 0.33 at 1x for fixed_max.
- **With U-turns served in their own split phase (sensitivity), all three controllers carry the
  demand without gridlock up to 3x** (0/4 at every level; arrivals 93.6–98.4 %). Saturation is
  reached only at 3x. The **Baha approaches (single shared lane, 30 s max green) saturate first**:
  - fixed_max: P3 south, X = 1.00.
  - actuated: P4 north, X = 1.05; at 3x all four phases are ≈ 1.0.
  - fixed_min: the 8 s greens give X ≥ 1 on every phase at 3x, highest P2 east and P3 south (1.13),
    with car E3 102 s and arrivals 93.6 %, the closest to the 90 % gridlock line.
- **Car delay is far higher than the 3-phase reference** (actuated sens. 23 → 60 s vs MP 6.7 → 10.8 s
  E3). This is expected from 4 split phases plus 6 s intergreen per switch with simple controllers,
  but it is **not** a controller comparison: different phase plans, no tuning, PROVISIONAL inputs.
- **Tram delay** is 12–13 s with the stop-line detection PT (actuated), against 70–74 s under the
  60 s rule (fixed) and 23–95 s for MP on the 3-phase plan.

## 4. Real plan vs the generated 3-phase plan: differences

| aspect | real plan (CİMER) | generated plan (netconvert / current env) |
|---|---|---|
| phase structure | 4 vehicle phases, **split by approach** (P1 W, P2 E, P3 S, P4 N) + on-demand tram phase | 3 phases: Meltem E+W together, tram + rights, Baha N+S together |
| tram phase | **PT = 1+2+13: tram together with both Meltem throughs and rights** (links 4–7, 15–17) | tram with Baha rights / U-turn and Meltem rights only (0,3,4,11,14,15); Meltem throughs red |
| left turns | **protected** (14 in P1, 15 in P2; Baha lefts protected within their split phase) | **permissive `g`** (8, 9, 18, 19 in P0; 2, 3, 13, 14 in P2) → 20 conflicting green pairs |
| opposing approaches | never green together | always green together (E with W, N with S) |
| min green | 8 s | 10 s (env `min_green`; decision-counter semantics, ERRATA E3) |
| max green | phase-specific 55/45/30/30 s; PT not given | one design parameter, max_green 40 or 60 s for all phases |
| U-turns | not shown | served permissively (3, 9, 14, 19 as `g`) |
| intergreen | not given (3 + 3 s assumed here; continuing links stay green) | 3 s yellow + 3 s all-red, all links red during all-red (continuing links `G→r`) |
| control logic | "fully adaptive", loop detectors, tram priority on approach | RL / Max-Pressure / actuated(y3) research controllers |
| detectors | magnetic loops, positions not given | 200 m zone counts (RL/MP), program detectors (actuated) |
| pedestrians | groups 5–12 in the phases | not modelled (0 crossings) |
| lanes | schematic, no counts | 1 / 3 / 1 / 2 approach lanes (N/E/S/W), lefts share lanes |

## 5. Verified facts vs assumptions

**Verified (with source):**
- The plan's groups, phase compositions and green ranges, from the CİMER image (re-read on
  2026-12-06).
- The group→link mapping for all 21 links, from the net's connections and geometry.
- The tram runs in the Meltem median, east–west (net coordinates).
- Meltem Camii is north-east (OSM way 91763898 in the repo extract).
- The network has 1/3/1/2 approach lanes. This is a fact about the *model*, not about reality.
- All five real-plan greens and all 40 transitions are conflict-free (request table ∪ TraCI foes).
- U-turns are 2.7 % of crossing demand (generated demand), 92 % of them on the east approach.
- The U-turn lane-blocking mechanism (traced in the simulation).

**Assumptions (not from the plan):**
- yellow 3 s, all-red 3 s
- continuing links stay green through transitions
- U-turns red (primary) or in their own split phase (sensitivity)
- PT min 8 s / cap 30 s / end rule
- tram detection at 12 m from the stop line, and the 60 s rule
- the actuated logic (5 s extension on halting vehicles on the stop-line lane); real detector
  positions are unknown
- no phase skipping
- the saturation-flow estimate comes from SUMO, not from the field

**Still PROVISIONAL inputs:**
- demand (synthetic turning shares, uniform arrivals; no counts received)
- network geometry and lane counts
- tram length 33 m
- pedestrians not modelled

All results above depend on these inputs and must not be used for performance evaluation.

## 6. Run log: discarded first capacity batch

Reconstructed from the working session of 2026-12-06. That batch was never committed, so git
history holds no trace of it; git contains only the final code (commit 8cc81a1).

- **Pilot (discarded):** 4 episodes, 1x / seed 101 / window 0809, one per controller (fixed_max,
  fixed_min, actuated, mp_ref). Run before the `--program` switch existed; used to find the U-turn
  blocking. Outputs deleted before the batches.
- **First full batch (discarded):** 140/140 episodes, all exit code 0, same episode set as the final
  batch. Bug: `Recorder.step` counted a stop-line "crossing" whenever a vehicle left an *individual*
  approach lane, so a lane change on the approach edge (e.g. east L1→L2) was counted as a discharge.
  This affected only the per-phase `discharged` counts, i.e. the saturation-rate S and the X
  estimate. The arrivals, gridlock, car E3, tram delay, queue and backlog code was identical
  in both batches.
- **What was discarded:** `rl/results/real_plan_prep/per_episode/`, `events/`, `logs/` and `pids.txt`
  of the first batch were deleted, without being summarised, before the re-run.
- **Fix and re-run:** a crossing now means leaving the *union* of all car approach lanes, which is
  only possible through the junction. All 140 episodes were re-run from scratch (140/140, exit
  code 0). §3 reports only that run.
- **Not recoverable:** the first batch's numbers (deleted), so how much S/X changed cannot be
  stated. Also not recoverable is its PID file; the PID file of the final run was kept outside the
  repo and is not committed.
- **Later summariser-only change:** `min_green_observed` was recomputed in `summarize.py` from the
  phase logs, excluding greens that reach the 3600 s episode end. No episode was re-run for this.

## 7. Scenario decision (post-analysis)

Decided after the analysis above, so this is **not** part of a pre-registration.

- **The U-turns-red gridlock is a modelling artefact, not a capacity finding.** The demand contains
  U-turn trips (12 / 24 / 36 per hour at 1x / 2x / 3x) while the signal never serves them. With
  teleporting off, the first U-turn vehicle blocks its shared lane (east L2, west L1) for the rest of
  the hour. In reality a U-turn is either prohibited, in which case drivers would not make that trip
  and it should not be in the demand, or allowed, in which case it is served.
- **Main scenario for the study: the U-turn variant** (`sumo/v2s/tls_real_plan_uturn_sens.add.xml`).
  Each U-turn is green only in its own approach's phase (19 in P1, 9 in P2, 14 in P3, 3 in P4) and
  red in PT. Rationale: this matches the common practice of U-turns moving with the approach's
  protected left arrow, and 0 conflicts were verified (§2, `static_safety_uturn_sens.csv`).
- **Sensitivity scenario: U-turns prohibited AND U-turn trips removed from the demand.** The
  generator gives each movement `round(level × base)` vehicles, so the U-turn count per demand file
  is the same for every seed (`rl/results/real_plan_prep/uturn_demand.csv`):

  | level | vehicles in file | U-turn trips removed (east link 9 + west link 19) | remaining |
  |---|---|---|---|
  | 1x | 483 | 12 (11 + 1) | 471 |
  | 1.5x | 731 | 18 (16 + 2) | 713 |
  | 2x | 966 | 24 (22 + 2) | 942 |
  | 2.5x | 1201 | 30 (28 + 2) | 1171 |
  | 3x | 1449 | 36 (33 + 3) | 1413 |

  The north and south approaches have 0 U-turn trips.
- **Still unverified:** whether U-turns are allowed at the real junction. Street-level imagery or a
  site visit would settle it.
- **Known limitations carried into the study:**
  - Pedestrian groups 5–12 are not modelled. Real pedestrian clearance may lengthen minimum greens
    beyond 8 s.
  - Lane counts are unverified. The impact is lower than under the 3-phase plan, because every
    approach has its own phase, so a shared lane cannot block across phases.
  - The 12 m stop-line tram detection used in the capacity check is a placeholder and will be
    replaced by approach detection.
  - 3x is close to saturation: the Baha approaches reach X ≈ 1.0 (§3).

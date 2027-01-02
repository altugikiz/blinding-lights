# Multi-junction environment (EXPLORATORY, PROVISIONAL)

Stage 1 is the two-junction network `sumo/multi/j2`, stage 2 the five-junction network
`sumo/multi/j5` (section at the end). Two junctions: J1 = Meltem Blv. x Baha Sürelsan Cd. (the junction
of the single-junction study) and J2 = Meltem Blv. x Tarık Akıltopu Cd. No RL has been trained here
yet. The single-junction study is not changed.

- `build_net.py`: builds the SUMO network from the committed OSM extract. The roads, the cut, the
  signalised junctions, closed crossings, lane counts and speed limits are listed in `config.json`; netconvert
  guesses nothing. Same input gives the same file.
- `demand.py`: cars = the synthetic 1x demand of the full network cut to this region; trams = the T3
  weekday timetable.
- `env.py`: environment for any number of junctions; junctions, phases and detectors come from the
  network folder. Gives one feature row per junction and phase, a mask and the neighbour list (for a
  GNN later).
- `controllers.py`: random, actuated and max-pressure controllers with identical rules.
- `train.py`: shared DQN without neighbour information; `referee.py` + `referee.json`: paired comparison
  with fixed rules. Plan of the experiment: `PROTOCOL_LOCAL_RL.md` (not run yet).
- `test_multi.py`: 20 tests over both networks (reproducible network, no conflicting greens, yellow / all-red / min / max
  green, determinism, independence of the number of junctions).

Everything that will change when data arrives is in `sumo/multi/<network>/`: `plans.json` (signal plans) and
`demand_base.json` (volumes).

    pip install libsumo==1.27.1 eclipse-sumo==1.27.1     # and set SUMO_HOME
    python rl/multi/build_net.py sumo/multi/j2/config.json
    python rl/multi/demand.py sumo/multi/j2/config.json
    python -m pytest rl/multi/test_multi.py
    python rl/multi/controllers.py sumo/multi/j2 --seeds 101 102 103 104 105 106 107 108

## What is real and what is assumed

| item | status |
|---|---|
| J1 phases, min / max green | municipal plan (CİMER answer, 28.10.2026) |
| J2 phases, min / max green | **assumed**: copy of J1's structure, no plan available. Street View (Sep 2024) shows that the east approach has a left arrow and a straight arrow, both green in one image; this fits the assumed phase P2 and proves nothing about the other phases or the times |
| yellow 3 s, all-red 3 s, limits of the tram phases | assumed (as in the single-junction study) |
| car volumes and turns | synthetic, not counts |
| tram times at Meltem | timetable; dwell 20 s and other stop times are nominal |
| geometry | OSM (22.09.2026 extract) |
| lane counts | checked on 2027-01-02 against the municipal plan drawing, Google satellite and Street View (2024) and Yandex panoramas (2015); source per street in `config.json`, block `lanes`. Seen in Street View 2024 (`verified: true`): the approaches of J2 and its north arm. **Best estimates (`verified: false`)**: Meltem Blv. between and west of the junctions (2 per direction; OSM says 3 westbound, but the carriageway is only about 6.5-7 m wide), Baha Sürelsan (2 next to J1), 2. Cadde, Defterdarlık eastbound, Tarık Akıltopu southbound and the last northbound block. The stop lines of J1 cannot be read in any image (`field_checks/lanes/REPORT.md`). Not checked: 4. Cadde and 8 Caddesi (type defaults). Parked cars are not modelled |
| lane use at the stop lines | assumed: left turns from the left lane, which also serves straight traffic. No lane arrows are visible in the images |
| turns at J2 | all four left turns allowed: Google Maps directions use them and OSM has no restriction. The blue signs on the islands (straight + right) show on which side to pass the island; the same sign type stands on other median ends |
| 4. Cadde across Meltem Blv. | closed for cars. OSM shows a level crossing; Google Maps directions (2027-01-02) take a detour and the satellite image shows a continuous track bed. Not officially confirmed |
| U-turns westbound at J1, eastbound at J2 | allowed, because Google Maps and Yandex Maps directions both use them. Not on the plan of J1, no traffic sign found, not officially confirmed |
| right turns at J2 | slip lanes that give way. There are signal heads at the slip lanes (Street View 2024, dark in the images, with a "give way to pedestrians" sign; OSM node 3721270733); they are not modelled |

## First numbers

Mean delay per scheduled vehicle in s (time loss + waiting to enter), 8 seeds (101-108), 08:00-09:00.
Not comparable with the junction-zone delay of the single-junction study.

| controller | 1x cars | 2x cars | 3x cars | trams (1x / 2x / 3x) |
|---|---|---|---|---|
| random | 44.4 | 70.8 | 187.3 | 24.3 / 24.3 / 24.3 |
| actuated | 24.5 | 33.8 | 42.7 | 25.5 / 26.0 / 24.4 |
| max pressure | 32.1 | 38.2 | 45.1 | 20.8 / 21.6 / 22.1 |

Measured after the lane correction of 2027-01-02. 0 collisions in these 72 episodes. 3x = "3x demand stress test". Controller settings (gap 4 cars, hold 18 s) are tuned on the five-junction
network, not on this one; max pressure without hold is better here at 1x and 2x (21.7 / 28.7 before the
detector fix below). One
simulated hour takes 0.5-1.6 s on one CPU core with actuated or max pressure.

## Five junctions (`sumo/multi/j5`)

The ring around J1 and J2, with today's layout:

| id | junction | signal groups in the model | tram |
|---|---|---|---|
| J1 | Meltem Blv. x Baha Sürelsan Cd. | municipal plan | yes |
| J2 | Meltem Blv. x Tarık Akıltopu Cd. | assumed | yes |
| J3 | Dumlupınar Blv. service roads x Meltem Blv. (main road on the flyover) | assumed | yes |
| J4 | Dumlupınar Blv. x Atatürk / Sakıp Sabancı Blv. (Antalyaspor; east-west through traffic in the underpass) | assumed | no |
| J5 | 100. Yıl / Sakıp Sabancı Blv. x Tarık Akıltopu Cd. (east-west through traffic in the underpass) | assumed | yes |

**Only J1 has a real plan. The phases and green limits of J2-J5 are assumptions**
(`plans.json`, `verified: false`). Flyover, underpasses and ramps are in the network as separate roads
without signals.

| item | status |
|---|---|
| geometry | OSM of 2027-01-02 (`sumo/multi/j5/osm.xml.gz`) |
| turns | the main left turns of J3, J4 and J5 are used by Google Maps directions (2027-01-02); OSM bans the left turns from Tarık Akıltopu Cd. at the surface of J5 (ramps into the underpass instead). List in `config.json`, `layout_checks` |
| lanes at J5 | stop lines of all four approaches seen in Street View 2024, except that the northbound one was seen about 50 m before the stop line; exits are estimates |
| lanes at J4 | no street-level image exists. Three-lane queues seen on the satellite image (left turn from the north, diagonal from the west); the rest OSM |
| lanes at J3 | no street-level image exists. OSM tags and type defaults |
| university gate (west arm of J3) | kept. OSM tags it `access=no`, Google Maps routes through it with a "restricted usage" warning |
| J4 as one signal | simplification: OSM has two signal nodes and cars also wait inside the junction |
| pedestrian signals on the J4 slip roads | not modelled |
| volumes, `demand_base.json` | synthetic, from the same source as j2. Very uneven: J1 474 cars/h at 1x, J4 only 79, J5 121, J3 195. Use the scenarios below instead |
| ramps without a signal | the cars take turns where they join a main road (`zipper` in `config.json`). With plain give-way rules a ramp passed about 250 cars/h and blocked J3. Modelling choice, signs not checked |
| speed on flyover and underpasses | 50 km/h like all other roads; signed limits not known |

### Demand scenarios (`scenarios.py`, PROVISIONAL)

No hourly count and no turning count of these junctions is published. Three roads have a published
daily volume (`sumo/data/traffic_volume_sources.json`, with what the sources leave open):

| road | vehicles/day | source |
|---|---|---|
| Meltem Blv. | 11,016 | municipal noise action plan, EK-5 table 3 |
| Dumlupınar Blv. | 62,736 | same table |
| 100. Yıl / Sakıp Sabancı Blv. | 32,000 | traffic impact analysis of 2013, newspaper report, read only as a search extract (`verified: false`) |

Level 1 = this volume x 0.091 (urban peak-hour share, HCM 2000), half in each direction. General
urban range: 0.07-0.10, that is level 0.77-1.1. The synthetic local trips stay as they are; traffic
between the border roads is scaled until the three roads carry their volume. Where that traffic goes
is unknown, so there are three versions:

| scenario | assumption | cars/h at level 1 | through J1 / J2 / J3 / J4 / J5 |
|---|---|---|---|
| even | in proportion to the lanes of the border roads | 10,650 | 1461 / 2072 / 1777 / 2909 / 1933 |
| west | flows through J3 or J4 start 4 times larger | 9,560 | 1431 / 1485 / 2295 / 4112 / 1296 |
| east | flows through J2 or J5 start 4 times larger | 11,794 | 1431 / 3335 / 1629 / 3033 / 3225 |

Assumed and not measured: directions 50/50, turning shares, route choice, peak-hour share, and that the
published values mean both directions. Heavy vehicles (21-35 % in the noise plan) are not modelled.
A result should hold in all three scenarios before it is called a finding.

    python rl/multi/scenarios.py sumo/multi/j5
    python rl/multi/controllers.py sumo/multi/j5 --demand demand_even.json --levels 0.5 0.7 0.85

Mean car delay in s, development seeds 211-214, tuned controllers:

| scenario | controller | 0.5 | 0.7 | 0.85 |
|---|---|---|---|---|
| even | random | 81.3 | 218.9 | 319.1 |
| even | actuated | 31.7 | 44.2 | 76.0 |
| even | max pressure | 35.2 | 46.1 | 76.8 |
| west | random | 175.0 | 346.6 | 461.3 |
| west | actuated | 38.1 | 60.7 | 146.0 |
| west | max pressure | 41.4 | 101.3 | 274.6 |
| east | random | 156.7 | 406.0 | 540.3 |
| east | actuated | 40.7 | 122.2 | 240.6 |
| east | max pressure | 42.8 | 119.0 | 242.9 |

Trams 31-44 s. Near level 1 the signals are overloaded; with four assumed signal plans this says nothing
about the real junctions. A few collisions per 10 episodes happen at diverges and merges without a
signal near J4, none inside a signal junction.

Detector fix (2027-01-02): the cars of a phase are now counted on all lanes that lead to its stop lines
within 200 m. Before, only the last road piece counted, which is 0.2 m long at the east arm of J5, so the
classical controllers did not see that queue. Numbers of commit 117ce1d and older are not comparable.

### First numbers with `demand_base.json`

Mean delay in s, same seeds and definition as above. Not comparable with j2 (longer trips, more
signals per trip).

| controller | 1x cars | 2x cars | 3x cars | trams (1x / 2x / 3x) |
|---|---|---|---|---|
| random | 56.4 | 90.8 | 244.0 | 42.1 / 42.1 / 42.1 |
| actuated | 29.0 | 39.0 | 51.1 | 37.7 / 44.0 / 39.5 |
| max pressure | 37.2 | 44.0 | 54.0 | 31.9 / 33.0 / 33.9 |

0 collisions in these 72 episodes. J3 is about 90 m wide, so the assumed 3 s all-red may be too short to
clear it; an earlier version of the network had one collision there for this reason.

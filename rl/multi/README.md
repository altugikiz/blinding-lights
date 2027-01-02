# Multi-junction environment (EXPLORATORY, PROVISIONAL)

Stage 1 of the multi-junction work: two junctions, J1 = Meltem Blv. x Baha Sürelsan Cd. (the junction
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
- `test_multi.py`: 8 tests (reproducible network, no conflicting greens, yellow / all-red / min / max
  green, determinism, independence of the number of junctions).

Everything that will change when data arrives is in `sumo/multi/j2/`: `plans.json` (signal plans) and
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
| actuated | 24.0 | 36.2 | 52.0 | 23.0 / 23.3 / 19.5 |
| max pressure | 21.7 | 28.7 | 42.5 | 24.8 / 26.0 / 25.8 |

Measured after the lane correction of 2027-01-02. 0 collisions in these 72 episodes. 3x = "3x demand stress test". The controllers are not tuned. One
simulated hour takes 0.5-1.6 s on one CPU core with actuated or max pressure.

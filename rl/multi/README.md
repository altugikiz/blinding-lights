# Multi-junction environment (EXPLORATORY, PROVISIONAL)

Stage 1 of the multi-junction work: two junctions, J1 = Meltem Blv. x Baha Sürelsan Cd. (the junction
of the single-junction study) and J2 = Meltem Blv. x Tarık Akıltopu Cd. No RL has been trained here
yet. The single-junction study is not changed.

- `build_net.py`: builds the SUMO network from the committed OSM extract. The roads, the cut, the
  signalised junctions, closed crossings and speed limits are listed in `config.json`; netconvert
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
| J2 phases, min / max green | **assumed**: copy of J1's structure, no plan available |
| yellow 3 s, all-red 3 s, limits of the tram phases | assumed (as in the single-junction study) |
| car volumes and turns | synthetic, not counts |
| tram times at Meltem | timetable; dwell 20 s and other stop times are nominal |
| geometry | OSM (22.09.2026 extract); lane counts without an OSM tag are type defaults (`net_report.json`) |
| 4. Cadde across Meltem Blv. | closed for cars. OSM shows a level crossing; Google Maps directions (2027-01-02) take a detour and the satellite image shows a continuous track bed. Not officially confirmed |
| U-turns westbound at J1, eastbound at J2 | allowed, because Google Maps directions use them. Not on the plan of J1 |
| right turns at J2 | slip lanes that give way. OSM has a signal node on the west-to-south slip lane (3721270733); it is not modelled |

## First numbers

Mean delay per scheduled vehicle in s (time loss + waiting to enter), 8 seeds (101-108), 08:00-09:00.
Not comparable with the junction-zone delay of the single-junction study.

| controller | 1x cars | 2x cars | 3x cars | trams (1x / 2x / 3x) |
|---|---|---|---|---|
| random | 44.7 | 72.4 | 196.0 | 24.1 / 24.1 / 24.1 |
| actuated | 24.3 | 38.2 | 59.5 | 23.2 / 23.3 / 19.3 |
| max pressure | 22.0 | 30.0 | 72.6 | 24.6 / 25.5 / 24.3 |

0 collisions in these 72 episodes. 3x = "3x demand stress test". The controllers are not tuned. One
simulated hour takes 0.5-1.6 s on one CPU core with actuated or max pressure.

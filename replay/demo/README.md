# Demo replays — index

Each row is **one deterministic episode**, not a statistical result; percentiles locate
the episode inside its stored test cell (Study D test, or ambulance-final cell) for
context only. Statistical conclusions live in `rl/results/RESULTS.md`.

| scenario | controller | car E3 (s) | tram delay (s) | amb time-loss (s) | amb halt (s) | gridlock | coll | car-E3 pctile | tram pctile | valid | size |
|---|---|---|---|---|---|---|---|---|---|---|---|
| normal_1x | RL | 8.32 | 3.7 |  |  | 0 | 0 | 27.5 | 7.5 | PASS | 406.8 KB |
| dense_2x | RL | 9.29 | 5.4 |  |  | 0 | 0 | 20.0 | 52.5 | PASS | 808.0 KB |
| high_3x | RL | 10.93 | 3.1 |  |  | 0 | 0 | 22.5 | 0.0 | PASS | 1230.6 KB |
| ambulance_2x_off | RL | 9.607 | 4.0 | 39.2 | 27.0 | 0 | 0 | 53.8 | 19.4 | PASS | 812.0 KB |
| ambulance_2x_on | RL | 9.662 | 4.0 | 15.7 | 7.0 | 0 | 0 | 52.5 | 17.5 | PASS | 811.8 KB |
| ambulance_1x_on_baha_north | RL | 8.904 | 4.9 | 14.8 | 8.0 | 0 | 0 | 76.2 | 36.9 | PASS | 410.5 KB |
| ambulance_1x_on_meltem_east | RL | 8.899 | 4.9 | 10.8 | 4.0 | 0 | 0 | 75.6 | 36.9 | PASS | 410.5 KB |
| ambulance_1x_on_baha_south | RL | 8.817 | 4.9 | 7.2 | 0.0 | 0 | 0 | 65.0 | 36.9 | PASS | 409.3 KB |
| ambulance_1x_on_meltem_west | RL | 8.873 | 4.9 | 1.9 | 0.0 | 0 | 0 | 71.9 | 36.9 | PASS | 409.8 KB |
| normal_1x | MPpTSP | 7.05 | 1.88 |  |  | 0 | 0 | 50.0 | 25.0 | PASS | 397.1 KB |
| dense_2x | MPpTSP | 8.64 | 3.18 |  |  | 0 | 0 | 5.0 | 25.0 | PASS | 795.8 KB |
| high_3x | MPpTSP | 10.64 | 5.36 |  |  | 0 | 0 | 7.5 | 62.5 | PASS | 1216.3 KB |
| ambulance_2x_off | MPpTSP | 9.374 | 2.49 | 15.8 | 1.0 | 0 | 0 | 69.4 | 12.5 | PASS | 798.7 KB |
| ambulance_2x_on | MPpTSP | 9.281 | 2.6 | 15.2 | 0.0 | 0 | 0 | 59.4 | 13.1 | PASS | 798.6 KB |
| ambulance_1x_on_baha_north | MPpTSP | 7.501 | 5.18 | 5.7 | 0.0 | 0 | 0 | 75.0 | 93.8 | PASS | 403.0 KB |
| ambulance_1x_on_meltem_east | MPpTSP | 7.513 | 5.18 | 5.3 | 0.0 | 0 | 0 | 76.2 | 93.8 | PASS | 403.3 KB |
| ambulance_1x_on_baha_south | MPpTSP | 7.569 | 5.18 | 7.8 | 0.0 | 0 | 0 | 80.0 | 93.8 | PASS | 403.2 KB |
| ambulance_1x_on_meltem_west | MPpTSP | 7.194 | 4.47 | 1.2 | 0.0 | 0 | 0 | 48.1 | 86.2 | PASS | 401.8 KB |

**Percentile** = share of episodes in the same stored test cell with a value below this
episode's (so a low car-E3 percentile = this episode is among the faster ones in its cell).
Ambulance departure times follow the PROTOCOL_AMBULANCE_FINAL deterministic rule and are
identical for the OFF/ON pair. See `../CONTRACT.md` and `../README.md`.

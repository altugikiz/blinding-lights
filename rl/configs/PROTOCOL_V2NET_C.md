# Junction-only evaluation with CORRECTED speed limits — Pre-registration (branch `v2-junction-only`)

Frozen before the evaluation run. Exploratory, branch only; NOT merged to main. **No
training.** Follows the CLAUDE.md metric policy and provenance rule. Identical to
`PROTOCOL_V2NET_B.md` (controllers, demand generator, levels, seeds, windows, metrics,
paired design) **except the network**, plus the additions below.

## Purpose

Measure the controllers with **sourced speed limits** instead of netconvert defaults. On the
junction-only network the car edges carried netconvert type defaults — 27.78 m/s (100 km/h)
for `highway.primary` (Meltem Bulvarı) and `highway.secondary` (Baha Sürelsan, 8 Caddesi) —
which drove the high-speed stop-line emergency-stop/rear-end collisions seen in the v2net_b
report. The corrected network `sumo/v2s/osm.net.xml.gz` sets those car edges to **50 km/h
(13.89 m/s)**; only the lane `speed` attribute changes (junction, links, phases, lane
counts/widths/lengths/shapes, stop-line coordinates, internal lanes all identical, verified).

## Speed table (edge → old → new → source)

| edges | old | new | source |
|---|---|---|---|
| Meltem Bulvarı: `91763916#3/#5/#7`, `963338738#0/#3` | 100 km/h | **50 km/h** | EK-5 Table 3 (`sumo/data/aadt_noise_action_plan.tsv`: Meltem Bulvarı 50/50) |
| Baha Sürelsan: `336112873#0/#1/#3/#4/#8`, `91763930#0/#1/#2/#6`; 8 Caddesi `91764170#1` | 100 km/h | **50 km/h** | Karayolları Trafik Yönetmeliği Madde 100 — "Otomobil (M1) … Yerleşim Yeri İçinde 50" km/saat (urban streets, no OSM maxspeed tag). URL https://www.mevzuat.gov.tr/MevzuatMetin/yonetmelik/7.5.8182.pdf retrieved 2026-10-08 |
| residential feeders `336128150`, `662641801#3`, `91763900#0` | 50 km/h | 50 km/h | unchanged (netconvert residential default already 50) |
| tram tracks `963340892#11/#14`, `963340891#3/#6` | 50 km/h | 50 km/h | unchanged (tram vType maxSpeed 19.44 m/s > lane; timetable arrivals matched) |

The E3 free-flow baseline (`junction_control_delay.py` `_LANE_META`, hardcoded 27.8 m/s for
the car approach lanes) is overridden PER-NET to 13.89 m/s for the corrected-net evaluation
only (via `run_episode(jcd_free_spd=...)`); the original-net path keeps the hardcoded values,
so the golden test stays bit-identical.

## Controllers (ambulance rule OFF, no ambulances)

- **V2mg40** with tram-service mask — 3 selected models (`V2mg40_s0/s1/s2`), obs v2 29-dim,
  max_green 40, tram_force on — **zero-shot: trained on the full network with the OLD
  (100 km/h) speeds, not retrained.**
- **Max-Pressure** headlink at max green 40 and 60.
- **actuated_y3** and **actuated_y3s**.

## Demand / seeds / windows

- Generated demand (`rl/make_v2_demand.py`), levels **1x, 1.5x, 2x, 2.5x, 3x**; the SAME 50
  files used in v2net_b (`rl/results/v2net_b/demand/gen_<level>_<seed>.rou.xml`); the demand
  routes reference the same edge ids, unaffected by the speed change.
- The **10 stage-2 seeds 42–51**, each as both SUMO and demand seed; both windows (08:00,
  17:00); paired design (same demand file per (seed, window) for all controllers).

## Metrics (CLAUDE.md metric policy)

Primary: car **E3** and **tram delay**. Secondary: total delay + zone/elsewhere/unfinished/
backlog, arrived, insertion backlog, **teleports**, **collisions**, gridlock share (arrived
cars < 90 % of the demand file's scheduled). Means with 95 % CI; paired differences between
controllers over matched (seed, window) with 95 % t-CI (V2mg40 vs Max-Pressure mg60, V2mg40
vs actuated_y3s). Per-link signal-safety count per episode.

## Comparison

**C (corrected speeds) vs B (netconvert-default speeds)** on the junction-only network with
the same generated demand, per controller and level.

## Assumptions / status (PROVISIONAL)

Turning shares synthetic; random arrivals assumed; 3x a stress level (as in B). Corrected
speeds are sourced (EK-5 for Meltem; Karayolları Trafik Yönetmeliği Madde 100 for the urban
default on Baha Sürelsan / 8 Caddesi).

## Outputs

Raw per-episode CSVs under `rl/results/v2net_c/` (gitignored); tracked
`rl/results/v2net_c_summary.csv` and `rl/results/v2net_c_manifest.csv` (demand-file sha256).

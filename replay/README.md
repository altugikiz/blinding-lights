# SUMO → Unity replay package

This folder is a **recording/visualisation layer** over the final reference traffic-signal
simulation (branch `replay-export`, from `main @ 1603349`). It does **not** change any model,
reward, network, demand, controller, ambulance rule, protocol or result — it only *reads* the
simulation and writes it out for Unity playback.

- **Data contract:** [`CONTRACT.md`](CONTRACT.md) (prose) + [`schema/`](schema/) (normative JSON
  Schemas). Contract version **1.0**.
- **Shared network geometry (exported once):** [`network/`](network/) — `network.json`,
  `tls_links.json`, `phases.json`.
- **Demo replays:** [`demo/`](demo/) — one folder per `<scenario>_<controller>`; index in
  [`demo/README.md`](demo/README.md).
- **Validator:** `validate_replay.py` (standalone, no dependencies beyond the Python stdlib).

> **Each replay is one deterministic episode, not a statistical result.** Performance conclusions
> live in `rl/results/RESULTS.md`. A replay is for visualisation and spot-checking only.

## What's in a replay folder
| file | what |
|---|---|
| `manifest.json` | self-describing header: scenario, controller + model sha256, seed, window, density, ambulance on/off + depart, git commit, SUMO version, step length (1 s), decision interval (5 s), time range, coordinate system, and a `files[]` list with sha256 of every file |
| `vehicles.csv.gz` | one row per vehicle per **1 s**: `t, id, type, length_m, width_m, x, y, angle_deg, speed_ms, lane_id, lane_pos_m, edge_id, signals` |
| `signals.csv.gz` | one row per **1 s**: `t, state` (21-char TLS string), `phase` (`0/1/2/yellow/allred`), `seconds_in_state` |
| `events.csv` | discrete events: `t, type, ids, details` |
| `metrics.json` | episode metrics from the existing evaluation code + percentile within its test cell |

## Coordinate mapping (SUMO → Unity)
All `x,y` in the files are **SUMO network coordinates in metres** (`x` = east, `y` = north). The
network sits in the `convBoundary` frame; `manifest.json → coordinate_system` carries `origin`,
`netOffset`, `convBoundary` and `projParameter`.

```
origin  = convBoundary (xmin, ymin) = (889.89, 413.92)   # network metres
unity_x = sumo_x - origin_x
unity_z = sumo_y - origin_y     # SUMO y (north) maps to Unity Z
unity_y = 0                     # flat ground; add elevation later if you have a DEM
```
The whole scene fits in roughly `0..785 (x) × 0..1080 (z)` metres. To recover real-world
longitude/latitude, add `netOffset` back (`UTM = network_xy - netOffset`) and invert
`projParameter` (UTM zone 36N, WGS84).

**Heading:** `angle_deg` is SUMO convention — **0 = north, increasing clockwise** (90 = east). For a
Unity transform whose local +Z points north and which yaws clockwise when viewed from above, set
`transform.eulerAngles.y = angle_deg`. If your rig yaws counter-clockwise, use `-angle_deg`.

## Placing a vehicle: interpolate ALONG the lane, not in a straight line
Lanes curve. Each vehicle row gives `lane_id` and `lane_pos_m` (distance travelled from the start of
that lane). `network.json → lanes[].shape` is the lane centre-line polyline (`[[x,y], …]`, SUMO m).
To get a smooth position/heading:

1. Look up the lane's `shape` by `lane_id`.
2. Walk the polyline accumulating segment lengths until the running total ≥ `lane_pos_m`; the
   vehicle is on that segment at the leftover fraction.
3. Interpolate the point linearly **within that segment**; use the segment direction for heading if
   you prefer geometry over the recorded `angle_deg`.

The recorded `x,y` already is SUMO's own on-lane position, so for most purposes you can use `x,y`
directly; use `lane_id + lane_pos_m + shape` when you want to snap exactly to the lane centre-line
or to animate between the 1 s samples. **Do not** draw a straight line between two 1 s `x,y` samples
across a curve — interpolate along the lane shape instead.

Internal (junction) lanes have ids starting with `:`; their shapes are in `network.json` too (the
network was exported with internal lanes) so vehicles crossing the junction interpolate correctly.

## Traffic-signal heads: map each state character via `tls_links.json`
`signals.csv.gz.state` is a 21-character string. Character *i* is the signal for **link index *i***.
`tls_links.json → links[i]` gives that link's `incoming_lane`, `outgoing_lane`, `via_lane`,
`direction` (`s/l/r/t`) and `stop_line` `[x,y]`. So:

- Place a signal head at each link's `stop_line`.
- Each 1 s, colour head *i* from `state[i]`: `G`/`g` green (protected/permissive), `y` yellow,
  `r` red (see `phases.json → state_char_legend`).
- `phases.json → green_phases` names the three env phases (0 Meltem through, 1 Tram + right turns,
  2 Baha Sürelsan through); `yellow_after` is the yellow shown after each green; `all_red` is the
  3 s all-red clearance between phases. Links 10 and 20 are the two tram movements.

## Events (`events.csv`)
| type | meaning |
|---|---|
| `ambulance_insert` | an ambulance entered the network (its `depart` time) |
| `ambulance_request` | the ambulance was detected within 200 m of the stop line and the priority rule granted it |
| `ambulance_served` | the ambulance's required protected-green phase became active |
| `ambulance_exit` | the ambulance cleared the junction (left the internal lanes) |
| `tram_detected` | a tram appeared on its approach |
| `tram_stopline` | a tram came to a stop at its stop line |
| `tram_served` | the tram departed the stop line (last recorded sample for that tram) |
| `tram_force` | the controller served the tram phase (phase 1) while a tram was waiting at the stop line |
| `collision_warning` | SUMO reported a collision on a normal lane (overlay `--collision.action warn`) |
| `junction_conflict_warning` | SUMO reported a conflict on a junction-internal lane (detection only; see note) |

> `junction_conflict_warning` is a **detection-only** signal from SUMO's junction check; a non-zero
> count reflects the network/phase-plan geometry (it rises with demand for every controller) and is
> **not** a collision. 0 detected collisions does not prove geometric safety. See
> `rl/results/safety_audit/SAFETY_AUDIT.md`.

## Validate a replay
```
# from the replay/ folder, using the project venv (source rl/venv/bin/activate)
python validate_replay.py demo/normal_1x_RL            # uses replay/network/ by default
python validate_replay.py <folder> <network_folder>    # explicit network
```
Checks: JSON Schemas, CSV headers, `manifest.files[]` sha256, 1 s time continuity, signal-string
length = number of TLS links (21), and that every vehicle `lane_id` exists in `network.json`.
Exit 0 = VALID.

## Regenerating
```
source rl/venv/bin/activate
python replay/export_network.py                 # network/*.json
python replay/record_episode.py --controller RL --scenario normal_1x --seed 8001 \
       --window 0809 --density 1x --ambulance none --out replay/demo/normal_1x_RL
python replay/make_demos.py                      # the full fixed demo set + demo/README.md
python replay/noninterference_check.py           # STEP 3: recording is read-only
```

# SUMO → Unity replay data contract

**Contract version: `1.1`** (backward compatible with `1.0`; see [Changelog](#changelog))
Produced from `main @ 1603349` on branch `replay-export` (recording/visualisation layer only — no
model, reward, observation, network, demand, controller, ambulance rule, protocol or result was
changed). JSON Schemas in `replay/schema/` are the normative definition; this file is the prose
guide. Validate any replay folder with `replay/validate_replay.py`.

> **A demo replay is one deterministic episode, not a statistical result.** Percentiles printed in
> a manifest/README locate that single episode inside its test cell for context only. **All
> statistical conclusions live in `rl/results/RESULTS.md`** (and the pre-registered protocols). Do
> not derive performance claims from a replay.

## Final reference configuration recorded
- Network `sumo/v2s/osm.net.xml.gz` (sha256 `535bf6e5…b17126`), `all_red_s=3`,
  `decision_mode="green_only"`, overlay `--collision.check-junctions true --collision.action warn`,
  event logging on.
- Controllers: **RL = `V3bD_w30_mg60_s0`**, **classical = MP+pTSP mg60 D100**.
- Ambulance rule in **action mode** (PROTOCOL_AMBULANCE_FINAL.md): the rule never writes the TLS;
  it overrides the agent/controller action with the ambulance's protected-G phase.
- **SUMO step length = 1 s** (SUMO default; sumo-rl calls `simulationStep()` with no argument). The
  controller **decision interval = 5 s** (`delta_time`), min_green 10 s, yellow 3 s, all-red 3 s,
  max_green 60 s. `vehicles.csv.gz` has one row per vehicle per **1 s** step; `signals.csv.gz` one
  row per **1 s**.

## Coordinate system (units: metres)
SUMO network coordinates are planar metres (UTM zone 36N + a netOffset applied by netconvert):
`network_xy = UTM_xy + netOffset`. For the junction-only net:

| parameter | value |
|---|---|
| `netOffset` | `-291047.40, -4084532.51` |
| `convBoundary` (xmin,ymin,xmax,ymax, network m) | `889.89, 413.92, 1675.17, 1493.68` |
| `origBoundary` (lon/lat) | `30.655062, 36.883802, 30.695814, 36.917021` |
| `projParameter` | `+proj=utm +zone=36 +ellps=WGS84 +datum=WGS84 +units=m +no_defs` |

**SUMO axes:** `x` = east, `y` = north, both metres. Vehicle/junction/lane coordinates in all files
are **SUMO network coordinates** (the `convBoundary` frame).

**Unity mapping** (right-handed, Y up; ground plane = Unity XZ):
```
origin = (convBoundary.xmin, convBoundary.ymin) = (889.89, 413.92)   # network m
unity_x = sumo_x - origin_x
unity_z = sumo_y - origin_y
unity_y = 0                      # flat; add elevation later if needed
```
So the whole scene fits in `0..785.28 (x) × 0..1079.76 (z)` metres. `origin` and `netOffset` are
repeated in every `manifest.json` so a replay is self-describing.

**Angle:** SUMO heading in **degrees, 0 = north, clockwise (90 = east)**. To a Unity Y-rotation
where 0 = +Z (north) and clockwise looking down, use `unity_yaw_deg = sumo_angle` directly; if your
Unity convention is counter-clockwise, negate it. Documented per-file in the schema.

---

## `network/` (exported once by `export_network.py`, shared by all replays)

### `network.json` — see `schema/network.schema.json`
- `lanes[]`: `id`, `edge_id`, `index` (0 = rightmost), `allow` (list of SUMO vClasses permitted;
  empty list means "all but disallowed"), `speed_limit_ms` (m/s), `width_m`, `length_m`,
  `shape` (ordered list of `[x,y]` SUMO points; **interpolate vehicles ALONG this polyline by
  lane position, not by a straight line** — see README), `is_internal` (junction-internal lane).
- `junctions[]`: `id`, `type`, `x`, `y` (centre), `shape` (`[[x,y]…]` polygon).
- `tram_tracks[]`: lane ids carrying `tram` (the T3 tracks).
- `stop_lines[]`: `{lane_id, x, y}` — the downstream end of each TLS-controlled incoming lane.
- **Lane connections are not exported:** `network.json` has no lane-to-lane `connections[]` list
  (only the 21 TLS-controlled movements are listed, in `tls_links.json`). Clients may infer other
  connections geometrically (e.g. from lane shape end/start points).

### `tls_links.json` — see `schema/tls_links.schema.json`
Maps each character position of the TLS state string to one physical signal head.
- `tls_id`, `n_links`, `state_string_length` (**must equal `n_links` = 21**).
- `links[]`: `index` (0-based char position), `incoming_lane`, `outgoing_lane`, `via_lane`
  (junction-internal lane the movement crosses), `direction` (`s` straight, `l` left, `r` right,
  `t` turn-around/U-turn), `stop_line` `[x,y]`.

### `phases.json` — see `schema/phases.schema.json`
- `green_phases`: `{"0":{"state","name"},"1":…,"2":…}` — names: 0 = *Meltem through*,
  1 = *Tram + right turns*, 2 = *Baha Sürelsan through*.
- `yellow_after`: `{"0","1","2"}` the yellow shown **after** each green (pairwise yellow for a
  non-adjacent switch is the standard SUMO rule: a link losing right-of-way shows `y`).
- `all_red`: 21× `r`.
- Char meaning: `G` protected green, `g` permissive green, `y` yellow, `r` red.

---

## Per-replay folder (one episode)

### `manifest.json` — see `schema/manifest.schema.json`
Self-describing header: `contract_version`, `scenario`, `controller` `{name, model_file, sha256}`,
`seed`, `window` `{key, wall_clock_start}`, `density`, `all_red_s`, `decision_mode`,
`ambulance` `{enabled, approach, depart_s}` (approach/depart null if none), `sumo_version`,
`git_commit`, `step_length_s`, `decision_interval_s`, `time_range_s` `[t0,t1]`, `coordinate_system`
(origin, netOffset, projParameter, convBoundary + the unity mapping formula), `metrics_ref`
(`metrics.json`), and `files[]` `{name, sha256, rows?}`. A replay with any file whose sha256 does
not match `files[]` is **invalid**.

### `vehicles.csv.gz` — see `schema/vehicles.schema.json`
One row per vehicle per 1 s step. Columns (header in file):
`t` (sim seconds, int), `id`, `type` (`passenger`|`tram`|`emergency`), `length_m`, `width_m`,
`x`, `y` (SUMO network m; the vehicle's **front bumper** position, as returned by TraCI
`vehicle.getPosition` — `replay/record_episode.py` writes it rounded to 0.01 m; the rear is
`length_m` back along the lane shape), `angle_deg` (SUMO: 0=N, CW), `speed_ms`, `lane_id`, `lane_pos_m`
(distance from lane start along the lane shape), `edge_id`, `signals` (SUMO signals bitmask int,
`-1` if unavailable).

### `signals.csv.gz` — see `schema/signals.schema.json`
One row per 1 s. Columns: `t`, `state` (21-char TLS string), `phase`, `seconds_in_state` (seconds
since this exact `state` began). `phase` values depend on the recorder:

| replays | written by | `phase` values |
|---|---|---|
| final reference configuration (all replays in contract 1.0) | `replay/record_episode.py` | `0`, `1`, `2` (green phases of `phases.json`), `yellow`, `allred` |
| real-plan study (`realplan_*` folders) | `replay/record_realplan.py` | `P1`, `P2`, `P3`, `P4`, `PT` (the real signal plan's green phase names), `yellow` (a `Y:a->b` interval), `allred` (an `AR:a->b` clearance interval) |

For real-plan replays `phases.json` (the 0/1/2 plan) does **not** apply, and during `allred` links
that continue into the next green keep `G`; use the `state` column for the signal heads. Their
`manifest.json` carries a `phase_labels` block describing this.

### `events.csv` — see `schema/events.schema.json`
Columns: `t`, `type`, `ids` (space-separated vehicle/link ids, may be empty), `details` (free text).
`type` ∈ `ambulance_insert, ambulance_request, ambulance_served, ambulance_exit, tram_detected,
tram_stopline, tram_served, tram_force, collision_warning, junction_conflict_warning`.
Meanings in `replay/README.md`.

### `metrics.json` — see `schema/metrics.schema.json`
**Every field is collected LIVE in the recorded episode** by the existing evaluation/safety code
running in that same simulation, or derived from that episode's own outputs (contract rule A1).
**Stored experimental CSV values are never a source of a replay metric** — they appear only in the
`stored_comparison` block for cross-checking.

| field | source (live / derived) | existing code |
|---|---|---|
| `car_e3_s` | live | `evaluation.run_episode` → `JunctionControlDelayTracker` (cars, E3 zone 200 m, free spd 13.89) |
| `tram_delay_s` | live | same tracker (trams) |
| `ambulance.timeloss_zone_s`, `ambulance.halt_zone_s` | live | `ambulance_rule.AmbulanceRule` running in the episode (null if no ambulance) |
| `n_arrived_cars` | live | `run_episode` / ambulance driver arrived count |
| `n_scheduled_cars` | derived | count of `<vehicle>` in this episode's demand route file (Definition A; cars only) |
| `gridlock` | derived | `int(n_arrived_cars < 0.9 × n_scheduled_cars)` |
| `collisions` | live | SUMO `simulation.getCollisions()` on a **normal** lane (overlay `--collision.action warn`) |
| `teleports` | live | SUMO `simulation.getStartingTeleportIDList()` |
| `junction_internal_collision_warnings` | live | `getCollisions()` on an **internal** (`:`) lane, mapped via `safety_audit.build_imap` |
| `notclear_at_green_onset` | live | green→green onset with vehicles still on internal lanes of links that just turned red (`safety_audit.GREEN`) — SAFETY_AUDIT.md definition |
| `notclear_vehicles` | live | summed vehicle count of the above |
| `phase_switches` | live | count of green→green changes |
| `percentile_in_cell` | derived | position of this episode's car_e3 / tram_delay within its stored test cell (context only) |
| `ambulance_paired_improvement_percentile` | derived | A4 — position of the ON−OFF time-loss improvement among the study's paired improvements (ambulance replays) |

`stored_comparison` (block): for each field above, `{stored, replay, tolerance, status}`. **status**
∈ `match` / `mismatch` / `not_available`. Comparison rule (A2): **integer counts and categorical
outcomes** (gridlock, collisions, teleports, arrived, scheduled, warnings, notclear, phase_switches)
→ **exact equality**; **floats** (car_e3, tram_delay, ambulance time-loss/halt) → `|replay − stored|
≤ ½ unit in the last decimal written in the stored CSV` (per-field tolerance). A stored column that
does not exist is `not_available` (never a match — e.g. the ambulance per-episode CSV has no
teleport/internal/notclear/phase_switch columns). **Any `mismatch` fails the export** (non-zero exit).

## Built-in validation (export fails if any trips)
1. **Speed rule (as implemented):** flag a vehicle only if its speed exceeds `lane_speed_limit ×
   the vehicle's own SUMO speedFactor + 1 m/s`. SUMO's default `speedFactor` is a per-vehicle draw
   from `norm(1.0, 0.1)` (clipped) for passenger vehicles, so drivers **routinely exceed the posted
   limit by design** (a vehicle with factor 1.2 legally drives 20 % over). A raw "limit + 1 m/s"
   rule would therefore false-positive on normal traffic; the per-vehicle `speedFactor` (read once,
   constant per vehicle) makes the check catch only gross violations (coordinate/teleport warps).
   **Observed max speed / posted-limit ratio across the 18 demo replays:** passenger **1.366**,
   tram **1.0**, emergency **1.0** (passenger 1.366 ≈ a ~1.37 speedFactor draw, well within the
   distribution; trams and the ambulance never exceed their lane limit).
2. Any phase transition not exactly yellow 3 s then all-red 3 s.
3. Any conflicting green (`signal_safety.check_states` b/c > 0; `a`/`d` are all-red artifacts).
4. Any file not matching its JSON Schema.
5. Any `manifest.json` sha256 mismatch.

## Changelog
- **1.1** (documentation revision, backward compatible — every 1.0 replay is a valid 1.1 replay;
  file formats are unchanged and recorders still write `contract_version: "1.0"` in
  `manifest.json`):
  - `vehicles.csv.gz` `x`,`y` stated to be the front bumper position (TraCI `vehicle.getPosition`).
  - `signals.csv.gz` `phase`: documented the real-plan values `P1`..`P4`, `PT` (written by
    `replay/record_realplan.py`) alongside `0`|`1`|`2`|`yellow`|`allred`; the enum in
    `schema/signals.schema.json` was extended accordingly (superset of 1.0).
  - Stated that lane connections are not exported (no `connections[]` in `network.json`; deferred
    to future work).
  - Line endings: files under `replay/` are stored byte-exact (root `.gitattributes`:
    `replay/** -text`), so the `manifest.json` sha256 values also hold on Windows checkouts.
- **1.0** — initial contract.

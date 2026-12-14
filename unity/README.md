# Unity replay viewer

Minimal Unity project that plays back a SUMO replay folder written to the
[replay data contract v1.0](../replay/CONTRACT.md). It is the base for the later Unity
visualisation work. Vehicles, the tram and the traffic lights are low-poly models; a panel shows the
signal states, the recorded events and the playback controls.

> A replay is **one deterministic episode, not a statistical result** (see
> [`replay/CONTRACT.md`](../replay/CONTRACT.md)). Do not read performance conclusions from it;
> those live in `rl/results/RESULTS.md`.

![Viewer in Play mode: tram crossing in normal_1x_RL](Docs/screenshot-ui-tram.png)

*Play mode, `normal_1x_RL` at t = 424 s.*

![Preview: normal_1x_RL at t = 420 s, tram at the stop line](Docs/screenshot.png)

*`normal_1x_RL` at t = 420 s (a tram is at its stop line, see `events.csv`). Rendered with
`Blinding Lights → Render Preview Screenshot`.*

## Unity version

**Unity 6000.3.9f1** (`ProjectSettings/ProjectVersion.txt`). Built-in render pipeline, no extra
packages. Input: legacy Input Manager (the project default).

## Open the project

1. Clone the repository. The project reads `../replay/` relative to this folder, so keep the
   repository layout (`unity/` next to `replay/`).
2. Unity Hub → **Add** → **Add project from disk** → select the `unity/` folder → open it with
   Unity 6000.3.9f1. The first open rebuilds `Library/` and takes a few minutes.
3. Open `Assets/Scenes/ReplayScene.unity`. The network (lanes, junction outlines, signal heads) is
   saved in the scene, so it is visible in the Scene view before Play.
4. Press **Play**. The default replay is `../replay/demo/normal_1x_RL`; it loads and starts playing.

### Edit mode (without Play)

- **Network in the scene:** the `ReplayPlayer/Network` object holds the lane lines, junction
  outlines, road surface and one traffic light per signal link. It is built from `../replay/network/` by
  **Blinding Lights → Rebuild Network In Scene** (also a button on the `ReplayPlayer` Inspector).
  Run it again if the network export changes; the player checks `net_sha256` and warns if the scene
  is out of date.
- **Vehicle preview:** on the `ReplayPlayer` Inspector, click **Load preview** and drag
  **Time (s)**. Vehicles and signal colours appear in the Scene view at that second. Preview
  objects are never saved into the scene; they are removed before Play, before a script reload and
  when the scene closes (**Clear preview** removes them by hand).
- **Colours:** the placeholder materials are assets in `Assets/Materials/` and can be edited.

## Load a demo

There are two ways to load a demo:

- **In Play mode:** press **L** (or click **Demos**). The list shows every folder under
  `../replay/demo/` that has a `manifest.json`. Choose with ↑ / ↓ and Enter, or click.
- **In the Inspector:** select the `ReplayPlayer` object. Set **Replay Folder** (relative to
  `unity/` or absolute), or click **Browse replay folder…**. In Play mode, click **Reload**.

The **Network Folder** setting points to the shared `../replay/network/`
(`network.json`, `tls_links.json`, `phases.json`).

## Controls

Every playback and interface action has a key and a button. **G** shows this list in the viewer.

| Key | Action |
|---|---|
| Space | Play / pause (at the end: play again). |
| Z / X | Back / forward 1 s. |
| C / V | Back / forward 30 s. |
| B / N | Slower / faster: 1x, 5x, 20x, 60x (simulation seconds per real second). |
| J / K | Previous / next event. |
| L | Demo list (↑ / ↓, Enter, Esc). |
| U / I | Smaller / larger text: 80, 100, 125, 150 % (remembered). |
| H | Hide / show the interface. |
| G | Help. |

The time line can also be clicked and dragged. The camera has two modes; **Tab** switches between them.

| Watch mode (default; cursor free, so the interface works) | Action |
|---|---|
| Left mouse drag | Orbit around the target. |
| Mouse wheel | Zoom. |
| W A S D / arrow keys | Move the target on the ground. |
| 1 / 2 / 3 | Top-down / oblique / street-level view. |
| F | Frame the controlled junction. |
| R | Slow automatic orbit on/off. |
| T | Follow the next tram (press again for the next one); Esc stops following. |

| Free-fly mode (cursor locked, no mouse button needed) | Action |
|---|---|
| Mouse | Look around. |
| W A S D | Fly. |
| E / Q | Up / down. |
| Shift | 4× faster. |
| Esc | Release the cursor; click the Game view to lock it again. |

## What is shown

| Element | Source in the contract | Display |
|---|---|---|
| Roads | `network.json → lanes[].shape`, `junctions[].shape` | Asphalt surface: each lane at `width_m` plus a 0.1 m margin on both sides, junction areas filled. One line per lane: the separator on its left edge, or a faint guide line on junction lanes. |
| Tram tracks | `network.json → tram_tracks` | Lighter bed with rails and an orange centre line. The rail gauge (1.435 m) is drawn, not measured. |
| Vehicles | `vehicles.csv.gz` | Models scaled to exactly `width_m × length_m`; the height follows the width scale. Passenger cars: one of 8 car models, chosen by a fixed hash of the vehicle id, so a vehicle always looks the same. The model and colour of a car carry **no information** (a taxi model is not a recorded taxi). |
| Signals | `signals.csv.gz → state` + `tls_links.json` | One traffic light per link over its `stop_line`, right turn on the right. The lamp is on the lens of the state (red top, yellow middle, green bottom). |
| Road marks | same | Past each stop line, one mark per link. Its **shape** is the state: bar = `r`, diamond = `y`, filled triangle = `G`, hollow triangle = `g`. |
| Signal panel | same + `phases.json` | Phase name, seconds in the state, and shape + word per approach and direction. "Yield" is `g` (permissive green). |
| Time line | `events.csv`, `signals.csv.gz → phase` | Phase band, and markers: `!` warning, `A` ambulance request / green, `T` tram at stop line / served. A number counts several events at one place. J / K reach every event, also those without a marker. |
| Labels | `vehicles.csv.gz` | Over an ambulance, and over the tram that the camera follows. |
| Replay card | `manifest.json` | Scenario, controller, seed, demand, ambulance on/off, vehicles now, sha256 status. |
| Street lamps, ground | none | **Decoration.** The positions do not come from any map. |

## How the contract is applied

- **Coordinates:** `unity_x = x − origin_x`, `unity_z = y − origin_y`, `unity_y = 0`. The origin
  comes from `manifest.json → coordinate_system.origin`
  (code: `Assets/Scripts/Replay/SumoCoordinates.cs`).
- **Heading:** `transform.eulerAngles.y = angle_deg` (SUMO: 0 = north, clockwise). In Unity, a
  positive Y rotation turns +Z (north) towards +X (east), which is clockwise seen from above.
- **Between the 1 s samples** (`ReplayKinematics.cs`): the front point moves along a lane path —
  the lane at second t, every lane passed within the second (short junction lanes are often
  skipped between two samples; up to 3 are searched, lanes count as connected when one ends within
  1 m of where the next starts), and the lane at second t+1. If the vehicle also changed lane, the
  path goes to the neighbouring lane of the same road and the sideways offset is added gradually
  over the second. Only when no path exists does it fall back to a straight line between the two
  recorded `x,y` points.
- **Heading:** taken from the lane path (the chord from 1 m behind the front point to the front
  point), so boxes turn with the curved junction lanes. The recorded `angle_deg` is used only for
  straight-line moves.
- **Lane position scaling:** `lane_pos_m` is scaled by `shape length / length_m` before the shape
  lookup (SUMO's lane geometry factor). Checked offline against every row of `normal_1x_RL` and
  `high_3x_MPpTSP` (88,071 rows): the computed point is at most **0.011 m** from the recorded
  `x,y`. Without the scaling, the error reaches **8.9 m**.
- **Heading check:** the recorded `angle_deg` matches the lane segment direction with this
  convention (median difference 0.03°, `normal_1x_RL`, moving vehicles on normal lanes).
- **Columns** are looked up by header name. Numbers are parsed with the invariant culture, so a
  Turkish OS locale (`,` decimal separator) does not break parsing.
- **Integrity:** every `manifest.json → files[]` entry is checked with SHA-256. If a check fails,
  the replay shows **FAILED** in the panel and an error is logged, because the contract says such
  a replay is invalid. See open question 3 for line endings.

## Code

| File | Purpose |
|---|---|
| `Assets/Scripts/Replay/MiniJson.cs` | Small JSON reader. `JsonUtility` cannot read nested arrays or objects used as dictionaries. |
| `Assets/Scripts/Replay/ReplayModel.cs` | Data types for the network, manifest, vehicles, signals and events. |
| `Assets/Scripts/Replay/ReplayLoader.cs` | Reads `network/` and one replay folder, and checks the SHA-256 values. |
| `Assets/Scripts/Replay/SumoCoordinates.cs` | SUMO → Unity mapping, point-on-lane lookup, distance to a lane. |
| `Assets/Scripts/Replay/ReplayKinematics.cs` | Vehicle position and heading between samples (lane paths, lane changes). |
| `Assets/Scripts/Replay/ReplayNetworkView.cs` | The network saved in the scene (ground, lines, traffic lights, `net_sha256`); shows a signal state. |
| `Assets/Scripts/Replay/ReplayVisuals.cs` | Builds roads, lines, traffic lights and road marks; colours and shapes of the states. |
| `Assets/Scripts/Replay/ReplayModelSet.cs` | Which models and materials are used (`Assets/Models/ReplayModelSet.asset`). Empty fields fall back to boxes. |
| `Assets/Scripts/Replay/VehicleMeshBuilder.cs` | Merges a vehicle model into one mesh of the replay's length and width. |
| `Assets/Scripts/Replay/ReplayPlayer.cs` | Loading, playback time, vehicle pool, edit-mode preview. |
| `Assets/Scripts/Replay/ReplayPlayerControls.cs` | Play, step, speed and event actions. |
| `Assets/Scripts/Replay/ReplayHud.cs` | The interface (UI Toolkit) and its keys; style in `Assets/UI/ReplayHud.uss`. |
| `Assets/Scripts/Replay/JunctionApproaches.cs` | Groups the 21 links into 4 road approaches and 2 tram directions. |
| `Assets/Scripts/Replay/SignalGlyph.cs` | Draws the state shapes in the panel. |
| `Assets/Scripts/Replay/ReplayCameraController.cs` | Watch and free-fly camera modes. |
| `Assets/Editor/ReplaySceneTools.cs` | Menu **Blinding Lights** (build scene, rebuild network, set up models, screenshot), preview clean-up, Inspector. |
| `Assets/Tests/EditMode/ReplayPlaybackTests.cs` | Playback correctness tests (see below). |

## Models

| Model | Source | Licence |
|---|---|---|
| Cars, ambulance, traffic light, street lamp | Kenney Car Kit 3.1 and City Kit Roads 2.2 ([details](Assets/ThirdParty/Kenney/README.md)) | CC0 1.0 |
| Tram | Made for this project by a Blender script ([details](Art/Tram/README.md)). A generic design, **not a replica** of the real T3 tram. | Project |

**Blinding Lights → Set Up Models** sets the import options, creates the materials and fills
`Assets/Models/ReplayModelSet.asset`. To use another model, assign it there (front = +Z).

The runtime scripts are in the `BlindingLights.Replay` assembly (`.asmdef`) so the tests can use them.

Headless commands (from the repository root; adjust the Unity path):

```
"C:\Program Files\Unity\Hub\Editor\6000.3.9f1\Editor\Unity.exe" -batchmode -projectPath unity -executeMethod BlindingLights.Replay.EditorTools.ReplaySceneTools.BuildScene -quit -logFile build.log
"C:\Program Files\Unity\Hub\Editor\6000.3.9f1\Editor\Unity.exe" -batchmode -projectPath unity -executeMethod BlindingLights.Replay.EditorTools.ReplaySceneTools.RenderScreenshot -replayTime 420 -quit -logFile shot.log
```

## Tests

`Assets/Tests/EditMode/ReplayPlaybackTests.cs` (Unity Test Framework 1.6.0) runs every check on every
replay folder under `../replay/demo/`. Run it from **Window → General → Test Runner → EditMode →
Run All**, or headless (Unity must be closed):

```
"C:\Program Files\Unity\Hub\Editor\6000.3.9f1\Editor\Unity.exe" -batchmode -projectPath unity -runTests -testPlatform EditMode -testResults results.xml -logFile tests.log
```

Each test writes its measurements to the test output and to the log (lines starting with
`[ReplayTest]`). Latest result, 28 demo replays (Windows 11, Unity 6000.3.9f1, batchmode, PR #29):
**175 / 175 passed** (the 147 earlier tests and one case per demo of the new phase colour and name
test). Earlier run on 2026-12-13 (Editor): 147 / 147 passed (the 142 earlier tests and 5 new ones
for models and interface). Earlier run on 2026-12-12: 142 / 142 passed. Earlier run on 2026-12-11 with 26 demo replays: 132 / 132 passed; the
measurements in the table below are from that run.

| Test | What it checks | Measured over the 26 demos |
|---|---|---|
| Replay is intact | manifest sha256, every vehicle lane exists in `network.json`, state length 21 | all pass |
| Junction entries | a vehicle that enters a link's junction lane does so on that link's `G`, `g` or `y` | 19,697 entries, **0 on red**, 0 from another road; 5 lane changes on the same road at the stop line |
| Scene network and signal heads | the scene network matches `network.json` (`net_sha256`, 92 lines, 21 heads), each head is at its link's stop line, and during playback head *i* shows character *i* | all pass |
| Path continuity | the drawn front point never jumps; on lane paths it stays on the lane centre-line, including curved junction lanes | max 0.000 m off the lane path; lane changes ≤ 2.24 m (one lane width is 3.2 m) |
| Heading | the box points the way it moves (vehicles faster than 3 m/s) | p99 ≤ 1.0°; inside the junction p99 5.2–7.5° |
| Boxes on the road | passenger box centre (front point moved back half a length) is within half a lane width of its lane | p99 ≤ 0.32 m, max 1.36 m, 0 outside |

| Test added on 2026-12-13 | What it checks |
|---|---|
| Model sizes | every drawn vehicle of `ambulance_2x_on_*` has a model of exactly `length_m × width_m` (± 2 cm), on the ground, and keeps its model |
| States without colour | each of `r y g G` has its own road mark shape and name; red lens on top, green at the bottom |
| Keys | every interface action has exactly one key, none is used by the camera |
| Approach names | 4 road + 2 tram approaches cover all 21 links; the names agree with the approach recorded in the ambulance events (all 4) |
| Event navigation | next / previous visits every event once and in order; steps and speed stay in range |

| Test added in PR #29 | What it checks |
|---|---|
| Phase colour and name (one case per demo) | every phase recorded in the demo (0/1/2 or P1–P4/PT) has a band colour other than the no-data grey and a signal-panel name other than "Phase x" |

Before the lane-path search and the path-based heading were added, the same tests measured a box
heading error of p99 ~31° inside the junction and corner cutting of up to 7.7 m.

## Open questions

These points are not settled by `replay/CONTRACT.md` v1.0. The player does not guess them
silently: each one is a visible setting or a logged message.

1. **Front bumper or vehicle centre?** The contract does not say which point `x, y` and
   `lane_pos_m` refer to. `replay/record_episode.py` records them with TraCI
   `vehicle.getPosition` / `getLanePosition`. The SUMO TraCI documentation describes these as the
   front-bumper position. The offline check confirms that `x,y` is the point at `lane_pos_m` on
   the lane shape. The player therefore moves each box back by half its length
   (`ReplayPlayer → Position Is Front Bumper`, default on). Please confirm and add this to the
   contract.
2. **"Right-handed" wording.** `CONTRACT.md` describes the Unity mapping as "right-handed, Y up".
   Unity's world space is left-handed. The mapping itself is correct (east = +X, north = +Z, the
   map is not mirrored when seen from above). Only the wording looks wrong.
3. **SHA-256 and line endings on Windows.** With `core.autocrlf=true`, git checks out
   `metrics.json` (and `manifest.json`) with CRLF line endings. The SHA-256 of `metrics.json` then
   differs from `manifest.json → files[]`. `python replay/validate_replay.py demo/high_3x_RL`
   reports **INVALID** on such a checkout. The player accepts a file whose hash matches after
   CRLF → LF and logs a warning. A repository-level fix, for example a `.gitattributes` rule that
   keeps `replay/` files byte-exact, is the owner's decision. `replay/` and the root are read-only
   for this issue.
4. **Where the network folder is.** `manifest.json` does not name the network folder. The player
   uses the `Network Folder` setting (default `../replay/network`). `network.json → net_sha256`
   and `manifest.json → provenance.net_sha256` could be compared to make sure the two belong
   together. The player does not do this check yet.
5. **Vehicle height.** The contract has no height column. Model heights are placeholders: cars and the
   ambulance keep their model's width-to-height ratio, the tram is 3.2 m high.
6. **State characters outside `G g y r`.** SUMO also has other state characters (for example `o`,
   `s`, `u`). v1.0 only lists `G g y r`, so any other character is shown grey.
7. **Lane connections from geometry.** `network.json` has no lane-to-lane connection list. The
   player treats lanes as connected when one ends within 1 m of where the next starts. All 26 demos
   pass the path tests with this rule; an explicit `connections[]` list in the contract would make
   it exact.

## Not in scope

The viewer does not include: replicas of real vehicles, buildings, terrain or elevation, a build or
player release, recording, or any change to files outside `unity/`.

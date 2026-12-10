# Unity replay skeleton

Minimal Unity project that plays back a SUMO replay folder written to the
[replay data contract v1.0](../replay/CONTRACT.md). It is the base for the later Unity
visualisation work: lanes are drawn as lines, vehicles as boxes, signals as coloured spheres.

> A replay is **one deterministic episode, not a statistical result** (see
> [`replay/CONTRACT.md`](../replay/CONTRACT.md)). Do not read performance conclusions from it;
> those live in `rl/results/RESULTS.md`.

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
3. Open `Assets/Scenes/ReplayScene.unity` and press **Play**.

The default replay is `../replay/demo/normal_1x_RL`. It loads and starts playing on Play.

## Load a demo

There are two ways to load a demo:

- **In Play mode:** click **Choose demo…** in the top-left panel. It lists every folder under
  `../replay/demo/` that has a `manifest.json`. Click one to load it.
- **In the Inspector:** select the `ReplayPlayer` object. Set **Replay Folder** (relative to
  `unity/` or absolute), or click **Browse replay folder…**. In Play mode, click **Reload**.

The **Network Folder** setting points to the shared `../replay/network/`
(`network.json`, `tls_links.json`, `phases.json`).

## Controls

| Input | Action |
|---|---|
| Play / Pause, 1x 5x 20x 60x | Playback. The speed is simulation seconds per real second. |
| Time slider | Jump to any second of the episode. |
| W A S D / arrow keys | Pan the camera. |
| Mouse wheel | Zoom. |
| Right mouse button drag | Rotate the camera. |
| F | Frame the controlled junction. |

## What is shown

| Element | Source in the contract | Display |
|---|---|---|
| Lanes | `network.json → lanes[].shape` | Flat lines at 80 % of `width_m`. Internal lanes are darker. Tram tracks (`tram_tracks`) are orange. |
| Junctions | `network.json → junctions[].shape` | Thin outline. |
| Vehicles | `vehicles.csv.gz` | Boxes of size `width_m × height × length_m`. Passenger blue, tram orange, emergency red. |
| Signals | `signals.csv.gz → state` + `tls_links.json` | One sphere per link at its `stop_line`. Links that share a stop line are spread across the lane, in link index order. `G` bright green, `g` dark green, `y` yellow, `r` red. |
| Panel | `manifest.json`, `signals.csv.gz`, `events.csv` | Scenario, controller, seed, sha256 status, phase name, vehicle counts and recent events. |

## How the contract is applied

- **Coordinates:** `unity_x = x − origin_x`, `unity_z = y − origin_y`, `unity_y = 0`. The origin
  comes from `manifest.json → coordinate_system.origin`
  (code: `Assets/Scripts/Replay/SumoCoordinates.cs`).
- **Heading:** `transform.eulerAngles.y = angle_deg` (SUMO: 0 = north, clockwise). In Unity, a
  positive Y rotation turns +Z (north) towards +X (east), which is clockwise seen from above.
- **Between the 1 s samples:** on the same lane, the player interpolates `lane_pos_m` and places
  the vehicle on the lane shape. When the vehicle moves to the next lane (the end of one lane
  touches the start of the next), it walks the rest of the first lane and then goes into the
  next. In every other case (lateral lane change, unknown lane), it uses a straight line between
  the two recorded `x,y` points.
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
| `Assets/Scripts/Replay/SumoCoordinates.cs` | SUMO → Unity mapping and point-on-lane lookup. |
| `Assets/Scripts/Replay/ReplayVisuals.cs` | Lane lines, junction outlines, signal heads and colours. |
| `Assets/Scripts/Replay/ReplayPlayer.cs` | Loading, playback time, vehicle pool and signal colours. |
| `Assets/Scripts/Replay/ReplayPlayerGui.cs` | IMGUI panel and time bar. |
| `Assets/Scripts/Replay/ReplayCameraController.cs` | Map camera. |
| `Assets/Editor/ReplaySceneTools.cs` | Menu **Blinding Lights**: build the scene, render the screenshot, and the Inspector folder picker. |

Headless commands (from the repository root; adjust the Unity path):

```
"C:\Program Files\Unity\Hub\Editor\6000.3.9f1\Editor\Unity.exe" -batchmode -projectPath unity -executeMethod BlindingLights.Replay.EditorTools.ReplaySceneTools.BuildScene -quit -logFile build.log
"C:\Program Files\Unity\Hub\Editor\6000.3.9f1\Editor\Unity.exe" -batchmode -projectPath unity -executeMethod BlindingLights.Replay.EditorTools.ReplaySceneTools.RenderScreenshot -replayTime 420 -quit -logFile shot.log
```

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
5. **Vehicle height.** The contract has no height column. The heights are placeholders: passenger
   1.5 m, emergency 2.4 m, tram 3.2 m.
6. **State characters outside `G g y r`.** SUMO also has other state characters (for example `o`,
   `s`, `u`). v1.0 only lists `G g y r`, so any other character is shown grey.
7. **Skipped lanes.** If a vehicle passes a very short internal lane within one 1 s step, the two
   recorded lanes do not touch. The player then uses a straight line for that second.

## Not in scope (skeleton)

The skeleton does not include: real vehicle models, terrain or elevation, a build or player
release, recording, or any change to files outside `unity/`.

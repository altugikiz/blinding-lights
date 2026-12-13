# Tram model (low-poly, procedural)

A low-poly modern tram for the Unity replay viewer, in the flat-colour toy style of the
Kenney Car Kit. `build_tram.py` makes the whole model from code in Blender. It uses no
external assets and downloads nothing.

**This is a generic original design made by script for this project. It is NOT a
replica of the real Antalya T3 tram or of any other real vehicle.** The section
layout, doors, colours and roof equipment are invented for readability.

## Files

| File | Content |
|---|---|
| `build_tram.py` | Generator: builds, exports `tram.fbx` and renders the previews |
| `../../Assets/Models/Tram/tram.fbx` | Export: one mesh object `Tram`, FBX 7.4 binary |
| `preview.png` | 3/4 view from the front |
| `preview_rear.png`, `preview_side.png`, `preview_viewer_distance.png` | Other views; rebuilt by the script, not in git |

## Dimensions

| Size | Value | Source |
|---|---|---|
| Length | 33.0 m | `length_m` of the tram rows in `replay/demo/*/vehicles.csv.gz` |
| Width | 2.4 m | `width_m` of the tram rows in the same files |
| Height | 3.2 m | Placeholder. The replay has no height. Includes the folded pantograph. |

Inner sizes (section lengths, window band, doors, wheels) are design values, not
measurements. Layout front to rear: cab 8.1 m, bellows 0.6 m, module 5.2 m, bellows,
centre module 4.0 m with the pantograph, bellows, module 5.2 m, bellows, cab 8.1 m.
Bogies sit under the two cabs and the centre module.

## Conventions

- Origin: centre of length and width, at ground level. The wheels touch y = 0 (Unity).
- Front: +Z in Unity (-Y in Blender). White headlights and a white roof lamp bar at
  the front; red tail lights and a red roof bar at the rear.
- Scale: 1 unit = 1 m. Root scale 1, no root rotation (`bake_space_transform`).
- Nothing sticks out of the 33.0 x 2.4 x 3.2 m box. Mirrors sit inside the width,
  where the cab tapers.
- About 4,300 triangles, flat (per-face) normals, no UVs, no textures.
- Materials: `Tram_Body` (orange 1.0, 0.6, 0.05, as `ReplayVisuals.TramColor`),
  `Tram_Stripe`, `Tram_Glass`, `Tram_Dark`, `Tram_Headlight`, `Tram_Taillight`.

### Material colours

The FBX `DiffuseColor` fields hold the sRGB display values (for example `Tram_Body` =
1.0, 0.6, 0.05). The Unity project uses Gamma colour space
(`ProjectSettings.asset`: `m_ActiveColorSpace: 0`), so Unity should show these
values as they are. Inside Blender the materials use the linear equivalents, so the
renders show the same colours. Checked in Unity: imported bounds 2.40 x 3.20 x 33.00 m.

## Rebuild

```
blender --background --factory-startup --python build_tram.py
blender --background --factory-startup --python build_tram.py -- --verify
```

The first command rebuilds `tram.fbx` and the previews (add `-- --no-render` to skip
the renders). The second re-imports `tram.fbx` into an empty scene and prints
the bounds, triangle count, material names, lamp positions and the raw FBX axis
settings. Tested with Blender 5.1.2.

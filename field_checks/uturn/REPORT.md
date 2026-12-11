# U-turn check: Meltem Blv × Baha Sürelsan St, Antalya

**Status: UNCLEAR for all four approaches.** No ground-level imagery of the current
layout exists online, so U-turn signs cannot be checked. No site visit is planned; this is reported as a limitation.

**How this was produced:** Claude (AI assistant) checked online imagery remotely on
2026-12-08, at the user's request. **This was not a field visit.** Sources and
observations are in [`notes.txt`](notes.txt). Images are in [`img/`](img/).

**Approaches:**

- **North:** Baha Sürelsan, traffic heading south
- **East:** Meltem, traffic heading west
- **South:** Baha Sürelsan, traffic heading north
- **West:** Meltem, traffic heading east

The T3 tram runs in the middle of Meltem Bulvarı.

| Approach | U-turn (allowed/prohibited/unclear) | Evidence (sign/marking/barrier/none) | Image file | Image date | Note |
|---|---|---|---|---|---|
| North | unclear | Image not readable: sign not visible, marking not readable, barrier not verified | `img/north_gearth3d_2026-05-05.jpg`, `img/junction_topdown_gearth_2026-05-05.jpg` | 2026-05-05 (Google Earth status bar "5/5/2026") | No Street View coverage. Oblique and top-down imagery cannot show sign faces. |
| East | unclear | Image not readable: sign not visible, marking not readable, no barrier visible at this resolution | `img/east_gearth3d_2026-05-05.jpg`, `img/junction_topdown_gearth_2026-05-05.jpg` | 2026-05-05 (Google Earth status bar "5/5/2026") | A U-turn would cross the tram tracks. "No barrier visible" is not proof that U-turns are allowed. |
| South | unclear | Image not readable: sign not visible, marking not readable, barrier not verified | `img/junction_topdown_gearth_2026-05-05.jpg` (arm at bottom edge) | 2026-05-05 (Google Earth status bar "5/5/2026") | No dedicated view of this arm could be captured. |
| West | unclear | Image not readable: sign not visible, marking not readable, no barrier visible at this resolution | `img/west_gearth3d_2026-05-05.jpg`, `img/junction_topdown_gearth_2026-05-05.jpg` | 2026-05-05 (Google Earth status bar "5/5/2026") | A U-turn would cross the tram tracks. "No barrier visible" is not proof that U-turns are allowed. |

## Sources checked

| Source | Result |
|---|---|
| Google Maps Street View | No panorama at this junction. |
| Mapillary | No coverage on Meltem Blv. or Baha Sürelsan Cd. |
| Yandex Maps panorama | Only 2015 available. That imagery predates the tram, so it is not valid for the current layout (`img/meltem_yandex_pano_2015_pre_tram.jpg`, context only). |
| Google Earth web | Dated imagery (2026-05-05). The tram tracks are visible, but sign faces and pavement markings are not readable. |

Related project fact (not new evidence): the official CİMER signal plan shows no
U-turn movement (`sumo/data/real_signal_plan/README.md`: "U-turn movements — not shown
(no group, no arrow)"). Absence from a signal plan does not by itself mean U-turns are
prohibited.

## Next step

No site visit is planned for this project. The U-turn status stays unverified and is
reported in the thesis as a limitation (see the study's sensitivity scenario).

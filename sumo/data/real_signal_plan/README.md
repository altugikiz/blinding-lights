# Real signal plan — Meltem Bulvarı × Baha Sürelsan Caddesi (tram junction)

## Provenance

```yaml
file: Tramvayli_Kavsak_Sinyalizasyon_Plani_MELTEM.jpg
sha256: f754adfbe5c2803a234dcb7761713011c718ffb652747fb51866701090f35e28
size_px: 1698 x 926
source: >
  Antalya Büyükşehir Belediyesi, Trafik Şube Müdürlüğü — answer to our CİMER information
  request (application submitted 01.10.2026, answered 28.10.2026). Image placed in the repo
  by the project owner.
retrieved: 2026-10-28   # date of the CİMER answer
verified: true          # municipal primary document; transcription below re-checked against the image
```

The image is the primary document. The transcription below is the project owner's (copied
word for word). It was compared against the image on 2026-12-06 (branch `real-plan-prep`), and
every group number, phase composition and green range matches.

## Transcription (verbatim)

- Vehicle groups: 1 (west approach, eastbound through, arrow →), 14 (west approach, eastbound left, arrow ↑), 2 (east approach, westbound through, arrow ←), 15 (east approach, westbound left, arrow ↓), 3 (south approach, northbound), 4 (north approach, southbound). Tram group 13 (both directions, tracks in the Meltem median, tram platforms on both sides of the junction). Pedestrian groups 5–12.
- Phases: 1. FAZ = groups 1,7,9,11,12,14, green 8–55 s. 2. FAZ = 2,5,7,8,11,15, green 8–45 s. 3. FAZ = 3,5,7,9,10, green 8–30 s. 4. FAZ = 4,5,6,9,11, green 8–30 s. TRAMVAY FAZI = 1,2,13 (on demand).
- Note on the plan: the junction gives priority to an approaching tram; without a tram, embedded magnetic loop detectors adjust green times within the limits (fully adaptive).
- Not given: yellow/all-red durations, cycle length, detector positions, traffic counts, lane counts (the drawing is schematic).

Original Turkish note on the plan (NOT box): "Bu kavşak, tramvay yaklaştığında geçiş önceliği
tanıyan, tramvay bulunmadığı zamanlarda ise yola gömülü manyetik loop dedektörleri yardımıyla
araç yoğunluğuna göre sinyal sürelerini belirlenen sınırlar içinde dinamik olarak ayarlayan tam
adaptif bir sistemdir."

## What the plan does NOT provide

| item | status |
|---|---|
| yellow duration | not given |
| all-red / intergreen durations | not given |
| cycle length | not given (fully adaptive) |
| tram phase (TRAMVAY FAZI) min/max green | not given ("on demand" only) |
| tram detection points / check-in distance | not given |
| loop-detector positions, extension logic | not given |
| traffic counts / turning movements | not given (the CİMER answer contains no traffic counts) |
| lane counts per approach | not given; the drawing is schematic |
| U-turn movements | not shown (no group, no arrow) |
| pedestrian timings | groups 5–12 shown; no durations |
| north arrow | none on the drawing |

## Files derived from this plan (prepared on branch `real-plan-prep`, merged to `main` at `9d7e2d8`)

- `sumo/v2s/tls_real_plan.add.xml` — programID `real_plan` (PROVISIONAL; assumptions listed in its header). Used by the real-plan study's **sensitivity** scenario, with U-turn trips removed from the demand (`rl/real_plan_study/rp_config.py:32-37` `SCENARIOS["sens"]`; `rl/results/real_plan_study/PREREGISTRATION.md` §2, §5)
- `sumo/v2s/real_plan_limits.json` — per-phase min/max green from the plan
- `sumo/v2s/tls_real_plan_uturn_sens.add.xml` — programID `real_plan_uturn_sens`: U-turns allowed in their own approach's split phase (an assumption; not on the plan). Used by the real-plan study's **main** scenario (`rl/real_plan_study/rp_config.py:32-37` `SCENARIOS["main"]`; PREREGISTRATION §2, §5)
- `sumo/data/real_signal_plan/REAL_PLAN_ANALYSIS.md` — mapping, safety check, capacity check

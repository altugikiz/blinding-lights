# Demand reality check — corridor-level real traffic volume vs. simulated demand

Documentation only. No code/model/network/route/protocol/results changes. Follows the
CLAUDE.md provenance rule: only what a fetched document literally says is recorded as
real; everything else is marked unknown. Repo commit for the simulated numbers: `6adef7e`.

## Task 1 — The real source (municipal road-section daily total)

**Document:** Antalya Büyükşehir Belediyesi, *Antalya İli Gürültü Eylem Planı*,
"EK-5 Seçilen Gürültü Azaltım Senaryolarının Teknik Açıklaması".
**URL:** `https://www.antalya.bel.tr/Content/UserFiles/Files/Ekstra_Sayfalar%2FSe%C3%A7ilen%20G%C3%BCr%C3%BClt%C3%BC%20Azalt%C4%B1m%20Senaryolar%C4%B1n%C4%B1n%20Teknik%20A%C3%A7%C4%B1klamas%C4%B1..pdf`
**Retrieved:** 2026-10-03 · **sha256:** `f70c189c536f192dacd7bf66443f32bd3875f5913e4832268d5e61b007e64731`
(PDF not committed; saved verbatim to `sumo/data/aadt_noise_action_plan.tsv`.)

**Table 3 (Tablo 3, GYA-R03), page 8 — rows saved verbatim** (Turkish "." = thousands
separator, so 11.016 = 11016 veh/day; "Ağır Taşıt Oranı %" is Gündüz/Akşam/Gece):

| area code | road | yıllık ort. günlük trafik | yol uzunluğu (m) | hız hafif/ağır (km/h) | ağır taşıt % (gündüz/akşam/gece) | page |
|---|---|---|---|---|---|---|
| GYA-R03 | Meltem Bulvarı | 11.016 | 930 | 50/50 | 29/35/28 | 8 |
| GYA-R03 | Dumlupınar Bulvarı | 62.736 | 1.020 | 50/50 | 22/27/21 | 8 |

All expected values **confirmed**: Meltem 11.016, 930 m, 50/50, 29/35/28; Dumlupınar 62.736.
No difference found. (Provenance for every value in this table: EK-5 PDF, page 8, sha256
above.)

## Task 2 — Gaps (time-boxed search of antalya.bel.tr and the document family)

For each requested item, the literal quote or "not found":

- **Year the traffic data refers to:** **not found** in any document fetched. (A related
  TÜBİTAK news page gives a 2017 publication date for the earlier 17-province strategic
  noise map, which is a different/earlier project and does not state the reference year of
  the GYA-R03 figures.)
- **How the traffic data was obtained (counts / model / noise-map inputs):** **not found**
  for the GYA-R03 figures. Related context (not a statement about these figures), quoted
  from the TÜBİTAK page: *"MAM Çevre ve Temiz Üretim Enstitüsü (ÇTÜE), Çevre ve Şehircilik
  Bakanlığı koordinatörlüğünde 17 ilin stratejik gürültü haritalarını hazırladı."* and
  *"17 ilin yerleşim alanlarında yer alan karayolu, demiryolu, endüstri ve eğlence
  tesislerini kapsayan stratejik gürültü haritaları tamamlandı."* (Antalya is listed.)
- **One-directional or two-directional daily traffic:** **not found** (the EK-5 states only
  "Yıllık Ortalama Günlük Trafik: Meltem Bulvarı: 11.016" with no direction qualifier).
- **Definition of "ağır taşıt":** **not found** in any fetched document.
- **Which section of Meltem Bulvarı GYA-R03 covers:** **not found** beyond the length —
  the EK-5 states *"Yol Uzunluğu: ... Meltem Bulvarı: 930 (m)"* (a 930 m road length; no
  start/end points or map section given).
- **Hourly or day/evening/night traffic split:** **not found** as a VOLUME split. The only
  period breakdown in the EK-5 is the heavy-vehicle share, *"Ağır Taşıt Oranı %
  (Gündüz/Akşam/Gece): Meltem Bulvarı: 29/35/28"* — percentages, not volumes.
- **Any figure for (İsmail) Baha Sürelsan Caddesi:** **not found** (absent from Table 3 and
  from the survey report).

**URLs fetched / searched (Task 2):**
- `…/Ekstra_Sayfalar%2FSe…Teknik%20A%C3%A7%C4%B1klamas%C4%B1..pdf` (EK-5; fetched + parsed — the source of Table 3)
- `…/Ekstra_Sayfalar/Antalya%20İli%20Gürültü%20Eylem%20Planı%20Anket%20Çalışma%20Raporu..pdf` (survey report; fetched + parsed — no traffic method/year/Meltem/Baha)
- `https://www.antalya.bel.tr/kurumsal/birimler/cevre-sagligi-sube-mudurlugu` (HTTP 500)
- `https://tubitak.gov.tr/tr/haber/tubitak-17-ilin-gurultu-haritasini-cikardi` (fetched — institution quote above)
- antalya.bel.tr site searches for the main plan report / annexes / strategic noise map (only the EK-5 and the survey report were returned)
- probed 4 candidate main-report filenames under `…/Ekstra_Sayfalar/` → all HTTP 404
- `https://www.antalya.bel.tr/Haberler/HaberDetay/4149/...` (strategic-noise-map announcement; project scope only)

## Task 3 — Simulated Meltem Bulvarı cross-section volume vs. the implied real volume

**Method (no new simulation).** For each demand file, count vehicles whose committed route
traverses each Meltem edge (route-contains-edge over the whole 1-hour file → veh/h).
Provenance: route files `sumo/osm.passenger.rou.xml`, `…rush1p5x/2x/2p5x/3x.rou.xml`,
commit `6adef7e`. Eastbound edges: `91763916#5` (EB approach, west of junction),
`91763916#7` (EB departure, east of junction). Westbound edges: `963338738#0` (WB approach,
east of junction), `963338738#3` (WB departure, west of junction).

**Per-edge hourly volume (veh/h):**

| level | 91763916#5 (EB in) | 963338738#0 (WB in) | 91763916#7 (EB out) | 963338738#3 (WB out) |
|---|---|---|---|---|
| 1x | 158 | 147 | 110 | 158 |
| 1.5x | 246 | 216 | 170 | 240 |
| 2x | 316 | 294 | 220 | 316 |
| 2.5x | 404 | 363 | 280 | 398 |
| 3x | 474 | 441 | 330 | 474 |

(Cross-check: `rl/results/demand_saturation.md` reports junction-crossing counts
meltem_east 156/243/312/399/468 and meltem_west 145/213/290/358/435 for 1x→3x; the
route-traversal counts above are 1–2 veh/h higher because they include the few vehicles
that traverse the approach edge without a counted through/turn movement.)

**Cross-section two-way volume (veh/h), each direction and summed:**

| level | east XS: EB(#7) + WB(#0) = sum | west XS: EB(#5) + WB(#3) = sum |
|---|---|---|
| 1x | 110 + 147 = **257** | 158 + 158 = **316** |
| 1.5x | 170 + 216 = **386** | 246 + 240 = **486** |
| 2x | 220 + 294 = **514** | 316 + 316 = **632** |
| 2.5x | 280 + 363 = **643** | 404 + 398 = **802** |
| 3x | 330 + 441 = **771** | 474 + 474 = **948** |

(The east and west cross-sections differ because vehicles turn at the junction; both are
Meltem Bulvarı cross-sections. Provenance: route files, commit `6adef7e`.)

**Implied peak-hour volume from the daily total 11,016.** The peak-hour share is an
**ASSUMPTION range (7%–10%), not a measurement**; no source is cited for it (none was
fetched). Provenance of 11,016: EK-5 page 8.

| assumed peak-hour share | two-directional (= 11016 × s) | one-directional (= 22032 × s) |
|---|---|---|
| 7% | 771 | 1542 |
| 8% | 881 | 1763 |
| 9% | 991 | 1983 |
| 10% | 1102 | 2203 |

**Ratio = simulated two-way hourly volume ÷ implied two-way peak-hour volume** (range over
the 7%–10% assumption; 7% gives the largest implied volume → smallest ratio, 10% the
largest ratio). Two columns: AADT assumed two-directional, then one-directional.

| level | sim two-way (E / W) | ratio, AADT **two-directional** (E; W) | ratio, AADT **one-directional** (E; W) |
|---|---|---|---|
| 1x | 257 / 316 | 0.23–0.33 ; 0.29–0.41 | 0.12–0.17 ; 0.14–0.20 |
| 1.5x | 386 / 486 | 0.35–0.50 ; 0.44–0.63 | 0.18–0.25 ; 0.22–0.32 |
| 2x | 514 / 632 | 0.47–0.67 ; 0.57–0.82 | 0.23–0.33 ; 0.29–0.41 |
| 2.5x | 643 / 802 | 0.58–0.83 ; 0.73–1.04 | 0.29–0.42 ; 0.36–0.52 |
| 3x | 771 / 948 | 0.70–1.00 ; 0.86–1.23 | 0.35–0.50 ; 0.43–0.61 |

**Composition note:** the simulation contains **passenger cars only**, whereas the source
reports **28–35% heavy vehicles** on Meltem Bulvarı (ağır taşıt % 29/35/28 gündüz/akşam/
gece, EK-5 p.8). The simulated volume is therefore a cars-only count and is not directly
comparable to a mixed-traffic AADT.

## Conclusion (where each level falls; what is unknown)

Taking the daily total as **two-directional** and the (assumed) peak hour as 7–10% of it,
the simulated two-way Meltem cross-section volume is:
- **1x:** well below the implied peak hour (≈0.23–0.41×).
- **1.5x:** below (≈0.35–0.63×).
- **2x:** below (≈0.47–0.82×).
- **2.5x:** reaches the lower end only (≈0.58–1.04×; ≥1 only at the west cross-section with a 7% peak share).
- **3x:** around the implied peak hour (≈0.70–1.23×; overlaps 1.0 at the west cross-section).

Taking the daily total as **one-directional**, every simulated level — including 3x — stays
**below** the implied two-way peak hour (≤0.61×).

**Unknown / not established:** whether 11,016 is one- or two-directional; the year of the
traffic data; how it was obtained (counts vs. model); the heavy-vehicle definition; the
exact Meltem section covered; any hourly/period volume split; and any volume for Baha
Sürelsan Caddesi (the junction's N–S street), for which the source gives nothing. The
peak-hour share (7–10%) is an assumption, not a measurement. The comparison is also
cars-only (sim) vs. 28–35%-heavy (source). No demand level was rescaled or relabelled.

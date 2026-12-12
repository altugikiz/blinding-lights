# 2. Problem Definition and Study Area

## The Meltem Bulvarı and Baha Sürelsan Caddesi intersection

The study area is the signalized intersection where Meltem Bulvarı crosses Baha Sürelsan Caddesi in Antalya. Meltem Bulvarı joins the intersection in the east–west direction, and Baha Sürelsan Caddesi in the north–south direction. The T3 tram crosses the intersection in both directions on tracks in the central median of Meltem Bulvarı. The municipal drawing shows the tram platforms on the two sides of the intersection. Phase selection must serve the road approaches and also account for the tram and pedestrian movements.

<!-- source: README.md; sumo/tram_t3_timetable.yaml; sumo/data/real_signal_plan/README.md; sumo/data/real_signal_plan/REAL_PLAN_ANALYSIS.md -->

## Municipal signal plan

The Traffic Branch Directorate of Antalya Metropolitan Municipality (Antalya Büyükşehir Belediyesi Trafik Şube Müdürlüğü) shared the signal plan of the intersection in its CİMER reply dated 28 October 2026. The plan shows the vehicle and pedestrian signal groups, the tram group, and which groups receive green together in each phase. On the east and west Meltem approaches, the through and left-turn movements are shown as separate vehicle groups. The two tram directions are in group 13, and the pedestrian movements are in groups 5–12.

<!-- source: sumo/data/real_signal_plan/README.md; sumo/data/real_signal_plan/Tramvayli_Kavsak_Sinyalizasyon_Plani_MELTEM.jpg -->

The vehicle phases that the plan defines for normal operation are separated by approach. The table below gives, for each phase, the groups that receive green, the vehicle approach that the phase serves, and the green-time limits stated in the plan.

| Phase | Vehicle approach or tram movement served | Green signal groups | Minimum green (s) | Maximum green (s) |
| --- | --- | --- | ---: | ---: |
| Phase 1 | Meltem west approach | 1, 7, 9, 11, 12, 14 | 8 | 55 |
| Phase 2 | Meltem east approach | 2, 5, 7, 8, 11, 15 | 8 | 45 |
| Phase 3 | Baha Sürelsan south approach | 3, 5, 7, 9, 10 | 8 | 30 |
| Phase 4 | Baha Sürelsan north approach | 4, 5, 6, 9, 11 | 8 | 30 |
| Tram phase | Tram and the through groups in both Meltem directions | 1, 2, 13 | Not stated | Not stated |

<!-- source: sumo/data/real_signal_plan/README.md; sumo/data/real_signal_plan/Tramvayli_Kavsak_Sinyalizasyon_Plani_MELTEM.jpg -->

The municipality defines the operation of the intersection as fully adaptive with tram priority. When a tram approaches, it receives right of way, and the tram phase is activated on demand. When no tram is present, magnetic loop detectors embedded in the road adjust the green times within the limits in the table, based on vehicle density. Phase calling and green extension are the basic operations of detector-based signal control [koonce2008timing]. The municipal document does not state the detection points in Antalya or the details of the green-extension rule.

<!-- source: sumo/data/real_signal_plan/README.md -->

## Control problem and model limits

The control problem is to decide which of the allowed phases to apply, and when, under changing vehicle demand and tram approaches. A decision to extend the green of a phase gives more time to the queue that this phase serves, but it can delay service to the other waiting approaches. The timing of tram priority is part of the same sharing of time. For this reason, evaluating DQN, Max-Pressure and actuated control in simulation requires treating vehicle and tram delays together [varaiya2013maxpressure] [diakaki2015transitpriority] [wei2019presslight].

In SUMO, the signal groups of the municipal plan are matched to the related vehicle and tram links in the network. The municipal plan does not give the yellow and all-red clearance times, the green limits of the tram phase, the detector positions, field vehicle counts or the number of lanes on each approach. The pedestrian groups appear in the drawing. The SUMO network used in the preparatory analysis does not model pedestrian crossings. The traffic demand is synthetic. The clearance times, detection logic and demand inputs of the simulation will be recorded as model assumptions in the methodology chapter [alvarezlopez2018sumo].

<!-- source: sumo/data/real_signal_plan/README.md; sumo/data/real_signal_plan/REAL_PLAN_ANALYSIS.md -->

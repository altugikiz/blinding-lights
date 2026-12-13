# UML diagrams

UML 2.5 diagrams of blinding-lights. The `.puml` files are the sources, and the `.svg` files are
rendered from them with PlantUML 1.2026.10 (`brew install plantuml`, then
`plantuml -tsvg docs/uml/*.puml`). Each element is a real file, module, class or branch in the
repository.

| Diagram | Source | Rendered | Shows |
|---|---|---|---|
| Component | [`component.puml`](component.puml) | [`component.svg`](component.svg) | The simulation environment (SUMO 1.27.1, `sumo/v2s/` network, real-plan programs, demand); the control and learning engine (`rl/real_plan_study/rp_*`, `evaluation.py`, Phase C and v3 code, `rl/cloud/` runners); the data layer (replay export and validator, replay folders, results, models, Git); the client (Unity viewer). Two interfaces connect them: TraCI and the replay contract v1.1 |
| Sequence | [`sequence.puml`](sequence.puml) | [`sequence.svg`](sequence.svg) | One evaluation episode recorded as a replay: `replay/record_realplan.py` → `v3_episode.run_spec` → `RPEpisode` 1 s step loop over TraCI → `Scheduler` mask → `RPMaskedDQN.predict` → `Scheduler.apply` → `finish` metrics → replay files → `validate_replay.py` → Unity `ReplayLoader` |
| Deployment | [`deployment.puml`](deployment.puml) | [`deployment.svg`](deployment.svg) | The developer machines (macOS arm64 reference and Windows 11), the Unity editor on Windows, Kaggle CPU sessions and GitHub (`main`, `kaggle-runs`) |
| Activity | [`activity.puml`](activity.puml) | [`activity.svg`](activity.svg) | The pre-registered study pipeline: pre-registration, Phase A, platform check, Phase B with the determinism gate, Phase C, reporting, and the exploratory v3 block |

Sources for the diagram content: `rl/real_plan_study/rp_episode.py`, `rp_scheduler.py`,
`rp_controllers.py`, `rp_detectors.py`, `rl/real_plan_study/v3/v3_episode.py`,
`replay/record_realplan.py`, `replay/CONTRACT.md`, `unity/README.md` "Code", `rl/cloud/README.md`,
`rl/results/real_plan_study/PREREGISTRATION.md` (Amendments 3–5), and
`rl/results/real_plan_study/COMPUTE_ESTIMATE.md` "Amendment 2/3 update" (the Kaggle CPU and the
12 h cap).

# UML diagrams

UML 2.5 diagrams of blinding-lights. The `.puml` files are the sources, and the `.svg` files are
rendered from them with PlantUML 1.2026.10 (`brew install plantuml`, then
`plantuml -tsvg docs/uml/*.puml`). Each element is a real file, module, class or branch in the
repository, and each arrow is backed by the evidence listed below.

| Diagram | Source | Rendered | Shows |
|---|---|---|---|
| Component | [`component.puml`](component.puml) | [`component.svg`](component.svg) | The simulation environment (SUMO 1.27.1, `sumo/v2s/` network, real-plan programs, demand via `rp_demand.py` → `make_v2_demand.py`); the control and learning engine (`rl/real_plan_study/rp_*`, `rp_run`, `evaluation.py`, Phase C and v3 code, `rl/cloud/` runners); the data layer (replay export and validator, replay folders, results, real-plan models, `rl/models/final/`, Git); the client (Unity viewer). Two interfaces connect them: TraCI and the replay contract v1.1 |
| Component overview (slides) | [`component_overview.puml`](component_overview.puml) | [`component_overview.svg`](component_overview.svg) | The same four components and two interfaces without file lists, for a 16:9 slide; only dependencies present in the full component diagram |
| Sequence | [`sequence.puml`](sequence.puml) | [`sequence.svg`](sequence.svg) | One RL evaluation episode recorded as a replay: `replay/record_realplan.py` → `v3_episode.run_spec` → `RPMaskedDQN.load` → `RPEpisode` 1 s step loop over TraCI → `Scheduler` mask → `RPMaskedDQN.predict` → `Scheduler.apply` → `finish` metrics → replay files → schema check → `validate_replay.py` → Unity `ReplayHud` demo list → `ReplayLoader` |
| Deployment | [`deployment.puml`](deployment.puml) | [`deployment.svg`](deployment.svg) | The developer machines (macOS arm64 reference and Windows 11), the Unity editor on Windows, Kaggle CPU sessions and GitHub (`main`, `real-plan-study`, `kaggle-runs`) |
| Activity | [`activity.puml`](activity.puml) | [`activity.svg`](activity.svg) | The pre-registered study pipeline: pre-registration, Phase A, platform check and Amendments 2+3, Phase B v1, Amendment 4, Phase B v2, Phase C, analysis and reporting, and the exploratory v3 block with the demo replays |

## Where the real-plan models live

`rl/models/final/` holds only pre-real-plan models (V1–V4, V3bAR/ARC/D, …); no file under
`rl/real_plan_study/` or `rl/cloud/` references it. It is read by `replay/record_episode.py:644`
(`V3bD_w30_mg60_s0.zip`, final-reference replays). The real-plan models are written by
`rp_train.py` to `--out-dir` (`rp_train.py:235,311`), which the Kaggle runners set to a scratch
directory (`rl/cloud/phase_b_kaggle.py:312-313`, `rl/cloud/v3_kaggle.py:340-342`) and then push:

- Phase B v1 and v2 (the Phase C models): branch `kaggle-runs` only,
  `rl/results/real_plan_study/phase_b/<run>/final.zip` and `phase_b_v2/<run>/final.zip`
  (`phase_b_kaggle.py:84,101,646`). Phase C reads them from `kaggle-runs` as git objects with a
  sha256 check (`rl/cloud/phase_c_kaggle.py:213-220`; `phase_c/jobs.json` `models_source`).
- v3: pushed to `kaggle-runs` under `v3_exploratory/train/<run>/` (`v3_kaggle.py:11-12`) and imported
  to `main` in commit `bb69789`; hashes frozen in `v3_exploratory/eval/MODELS.json`.

## Evidence

Paths are relative to the repository root; `rp_*` files are in `rl/real_plan_study/`.

**Component.** TraCI use: `rp_episode.py:137,148`, `rp_scheduler.py:107-111`,
`rp_detectors.py:31,47-55`, `replay/record_realplan.py:199-201`. SUMO inputs: `rp_config.py:24,131-134`
(`-n` net, `-r` routes, `--additional-files` plan); demand `rp_demand.py:30-37`. Engine imports:
`rp_episode.py:33-34,59-61,159`; `rp_scheduler.py:69`; `rp_run.py:30,49-63`;
`phase_c/pc_episode.py:107,146,162`; `v3/v3_episode.py:112,138,152`; `rp_env.py:56`;
`rp_train.py:59-60`; runners `rl/cloud/phase_c_kaggle.py:62`, `rl/cloud/v3_kaggle.py:76`,
`rl/cloud/platform_check.py:259` (golden). Data layer: `replay/record_realplan.py:70-80,209,270-273,333`;
`replay/export_network.py:118,127,137`; `replay/validate_replay.py:31`;
`phase_c/analyze_phase_c.py:9,395`; `v3/analyze_v3.py:21,621`; pushes
`rl/cloud/phase_b_kaggle.py:215-223`; clone branch `rl/cloud/README.md:33,154`. Client:
`unity/Assets/Scripts/Replay/ReplayLoader.cs:21,124,318-335`; interface `ReplayHud.cs:14,317,353`
(demo list via `ReplayPlayerControls.cs:80`, load via `ReplayPlayer.Load`);
`unity/Assets/Tests/EditMode/ReplayPlaybackTests.cs:23,31`.

**Sequence.** `replay/record_realplan.py:189-211` (spec, model, demand, hook, run_spec),
`:216-261` (metrics, stored comparison, checks), `:270-273,333` (writes), `:334` (schema check);
`v3/v3_episode.py:148-153` (seed, model load), `:113-115` (RPEpisode, start), `:84-104` (loop);
`rp_episode.py:136-143` (start), `:147-152` (1 s loop), `:158-173` (finish);
`rp_scheduler.py:110-113` (start), `:117-133` (tick), `:221-277` (apply). Baselines:
`v3/v3_episode.py:136-142`, `rp_run.py:56-63`. Validator: `replay/validate_replay.py:31-38`.
Unity: `ReplayPlayer.cs:100-106,131-134`, `ReplayLoader.cs:124-154`; demo list: `ReplayHud.cs:31,187`
(L key, Demos (L) button), `ReplayHud.cs:317` → `ReplayPlayerControls.cs:80` →
`ReplayLoader.FindReplayFolders` (`ReplayLoader.cs:158-166`); load: `ReplayHud.cs:348-353` → `ReplayPlayer.Load`.

**Deployment.** macOS arm64 / Python 3.12.12 / golden / pytest: `SETUP.md` lines 3-4, 82-94;
Phase A and Mac references: PREREGISTRATION §10 and Amendment 3, `rl/cloud/v3_kaggle.py:24-30`.
Windows 11 golden and SUMO: `docs/GETTING_STARTED.md` lines 99-101, 151-152; pytest on Windows:
`SETUP.md` lines 280-281; validate_replay on Windows: `SETUP.md` line 77; Unity 6000.3.9f1 on Windows 11:
`unity/ProjectSettings/ProjectVersion.txt`, `docs/REQUIREMENTS.md` lines 116-119. Kaggle CPU / 12 h:
`rl/results/real_plan_study/COMPUTE_ESTIMATE.md` lines 144-146; bootstrap: `rl/cloud/kaggle_bootstrap.sh:16`;
token and clone: `rl/cloud/README.md:26-38,154`. Imports to `main`: commits `32447ac`, `bb69789`.
Unity reads `../replay/...`: `ReplayPlayer.cs:17-21`.

**Activity.** `rl/results/real_plan_study/PREREGISTRATION.md`: header (commit 4134609, golden);
Amendment 2 intro (Phase A contents; Amendments 2+3 committed before Phase B); §10 (one platform);
Amendment 3 and its addendum (Kaggle, determinism gate, CPU check); Amendment 2 d (health check);
Amendment 4 (design v2, committed before v2 code, `phase_b_v2/`); Amendment 5 and §5.7 (v3 order,
seeds 20001-20020, EXPLORATORY). Phase C stages and gate: `rl/cloud/phase_c_kaggle.py:5-23`; v2
health check: `rl/cloud/phase_b_kaggle.py:871`; analysis inputs from `kaggle-runs`:
`phase_c/analyze_phase_c.py:5-9`, commit `32447ac`. Demo replays need the frozen `jobs_v3.json`:
`replay/record_realplan.py:53-67`.

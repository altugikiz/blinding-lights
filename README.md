# blinding-lights

RL-based adaptive traffic signal control for a real intersection in Antalya, Turkey.  
Graduation project — Akdeniz University, Computer Engineering.

## Target Intersection

**Baha Sürelsan Caddesi × Meltem Bulvarı** (Antalya)  
TLS ID: `cluster_1066429535_1066429547_3431898807_3431898808_#4more`  
- 6-phase actuated signal (3 green + 3 yellow), 90 s cycle, 21 controlled links  
- OSM scenario area: ~1 km² around Akdeniz University / Dumlupınar Bulvarı  
- Simulation: SUMO 1.27.1

## Current Status

All selected models are in [`rl/models/final/`](rl/models/final/) (file list with sha256 in its
`README.md`). Everything below runs on a **PROVISIONAL** network and synthetic demand (see
`CLAUDE.md`).

| Goal | Where | Status |
|---|---|---|
| Final reference configuration (all-red 3 s, `green_only` decisions, explicit tram weight) | RL `rl/models/final/V3bD_w30_mg60_s0.zip`; classical MP+pTSP mg60 D100 (`rl/mp_ptsp.py`) | **Done.** Tuned MP+pTSP is not dominated by any RL candidate (RESULTS.md "Study D") |
| Ambulance priority | rule `rl/ambulance_rule.py` (runtime layer, no retraining) | **Done, accepted** for the two controllers above (RESULTS.md "Ambulance rule — final configuration") |
| Earlier stages (stage 1–4, all-red B/C, Study D, baselines) | `rl/models/final/` — `V1`–`V4b`, `V2mg40`, `V3mg*`, `V3bmg*`, `V4mg*`, `V3bAR_*`, `V3bARC_*`, `V3bD_*`, `dqn_domain_random_s1.zip`, `dqn_target_tls_v2_seed0.zip` (87 model files in `final/` in total) | Frozen; kept for traceability. Results before the junction-only network are legacy (RESULTS.md "Read this first") |
| Real-plan study (municipal signal plan, pre-registered) | `rl/real_plan_study/`; v3 models in `rl/results/real_plan_study/v3_exploratory/train/` (`eval/MODELS.json`) | **Done** — see below |
| Unity replay | `replay/` (contract [`replay/CONTRACT.md`](replay/CONTRACT.md)), Unity project in `unity/` | Demo replays in `replay/demo/` |

**Real-plan study.** The pre-registered study re-ran the comparison against the junction's real
signal plan (CİMER answer, `sumo/data/real_signal_plan/`). Its primary result is negative: **no
eligible RL candidate**. Every v2 model gridlocked in validation, so RL did not beat the classical
controllers (a replica of the municipal fully-actuated controller and Max-Pressure); see
[`rl/results/real_plan_study/phase_c/RESULTS_PHASE_C.md`](rl/results/real_plan_study/phase_c/RESULTS_PHASE_C.md).
A follow-up designed after those results were known (v3) is **exploratory only**. It gave
gridlock-free models at 1x/2x, but their car delay was still clearly higher than both classical
controllers, and it cannot change the pre-registered verdict; see
[`rl/results/real_plan_study/v3_exploratory/RESULTS_V3.md`](rl/results/real_plan_study/v3_exploratory/RESULTS_V3.md).

Full experiment history and methodology: [`rl/results/RESULTS.md`](rl/results/RESULTS.md)

Numbered requirements (FR/NFR) and the test traceability matrix: [`docs/REQUIREMENTS.md`](docs/REQUIREMENTS.md)

Design decisions (each with at least two alternatives and the rationale): [`docs/DESIGN_DECISIONS.md`](docs/DESIGN_DECISIONS.md)

UML 2.5 diagrams (component, sequence, deployment, activity): [`docs/uml/`](docs/uml/)

Standards and conventions followed: [`docs/STANDARDS.md`](docs/STANDARDS.md)

## Project Structure

Generated from the tracked files (depth 2). Not expanded: `rl/results/` (866 MB, 227 files + 16
study folders), `replay/demo/` (26 replay folders), the Unity project and caches.

```
blinding-lights/
├── CLAUDE.md                    # project rules: data provenance, metric policy, current state
├── SETUP.md                     # clean-machine setup: clone, Python, SUMO, golden regression
├── README.md
├── .gitattributes               # replay/** -text (no EOL conversion; keeps replay sha256 valid)
├── field_checks/                # lane-count and U-turn checks from street/satellite imagery
│   ├── lanes/
│   └── uturn/
├── replay/                      # SUMO → Unity replay export (see replay/README.md)
│   ├── CONTRACT.md              # data contract (v1.1)
│   ├── schema/                  # JSON Schemas (normative)
│   ├── network/                 # network.json, tls_links.json, phases.json
│   ├── demo/                    # demo replays (one episode each)
│   ├── record_episode.py        # recorder
│   ├── validate_replay.py       # standalone validator
│   └── … 13 more scripts / reports
├── rl/
│   ├── evaluation.py            # evaluation module + golden regression
│   ├── … 114 more .py and 19 .sh scripts (training, evaluation, diagnostics per study)
│   ├── analysis/                # per-study analysis / selection / test scripts
│   ├── cloud/                   # Kaggle runners, kaggle_bootstrap.sh, platform check
│   ├── configs/                 # pre-registered protocols (PROTOCOL_*.md) + train yamls
│   ├── models/                  # final/ (selected models + README), experiments/ (README only)
│   ├── real_plan_prep/          # preparation for the real-signal-plan study
│   ├── real_plan_study/         # real-plan study code (rp_*.py, phase_c/, v3/, diag/)
│   ├── results/                 # RESULTS.md (start here) + per-study result folders
│   ├── requirements-lock.txt    # full pinned environment (use this)
│   └── requirements.txt         # short list (incomplete, see SETUP.md)
├── sumo/
│   ├── osm.*                    # original full OSM network, demand, ambulance routes (legacy)
│   ├── v2/  v2s/                # junction-only network (v2s = corrected 50 km/h, reference)
│   ├── data/                    # real signal plan, AADT figure, T3 timetables (SOURCES.md)
│   ├── tls_actuated_y3*.add.xml # actuated baseline programs
│   ├── tram_t3_timetable.yaml   # T3 tram timetable
│   └── build.bat, run.bat, edgeData.xml, output.add.xml
├── thesis/
│   ├── chapters/
│   └── literature/
└── unity/                       # Unity project (Assets/, Packages/, ProjectSettings/, Docs/)
```

## Getting started

Full, tested instructions with expected output: [`SETUP.md`](SETUP.md). In short (macOS,
tested; Windows/Linux equivalents are listed there and marked "not tested"):

```bash
# 1. Clone (private repo: needs GitHub access + Git Credential Manager or `gh auth login`)
git clone https://github.com/altugikiz/blinding-lights.git && cd blinding-lights

# 2. Python environment (tested with Python 3.12.12)
python3 -m venv rl/venv
source rl/venv/bin/activate          # Windows: rl\venv\Scripts\activate
pip install -r rl/requirements-lock.txt

# 3. SUMO 1.27.1 via pip (or an existing install; then point SUMO_HOME at it)
pip install eclipse-sumo==1.27.1 sumo-data==1.27.1
export SUMO_HOME="$(python -c 'import sumo; print(sumo.SUMO_HOME)')"

# 4. Golden regression (expects arrived 821, tram_delay_mean 20.65, e3_mean 8.73 → GOLDEN: PASS)
python rl/evaluation.py
```

`rl/requirements.txt` alone is not enough for the current code (the golden regression fails with
`No module named 'yaml'`); use the lock file.

## Key Dependencies

| Package | Version | Role |
|---|---|---|
| sumo-rl | 1.4.5 | Gymnasium wrapper for SUMO TLS control |
| gymnasium | 1.3.0 | RL environment interface |
| stable-baselines3 | 2.9.0 | DQN implementation |
| traci | 1.27.1 | SUMO TraCI Python API |
| sumolib | 1.27.1 | SUMO network parsing |

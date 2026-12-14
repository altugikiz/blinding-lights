# Realistic constraints and ethics

This file is the single source for report section 7, "Realistic Constraints and Ethics", and for
the presentation's constraints slide. It covers cost, safety and security, privacy, ethics and
accessibility, plus other documented constraints.

**How to read it.** Every statement cites a repository file (path and section or line), a PR
comment, or a confirmed fact. Confirmed facts are marked **(Confirmed, <date>, <name>)**.
Paths are relative to the repository root. Short names used below: `PREREGISTRATION.md`,
`VERIFICATION.md` and `COMPUTE_ESTIMATE.md` are in `rl/results/real_plan_study/`;
`RESULTS_PHASE_C.md` is in `rl/results/real_plan_study/phase_c/`; `RESULTS_V3.md` is in
`rl/results/real_plan_study/v3_exploratory/`; `ReplayHud.cs`, `ReplayVisuals.cs`,
`SignalGlyph.cs`, `ReplayPlayerControls.cs` and `ReplayCameraController.cs` are in
`unity/Assets/Scripts/Replay/`.

## 1. Cost

**Budget.** The project had zero budget, and only free tools and services were acceptable
(Confirmed, 2026-12-13, Altuğ İkiz).

**Free tooling and compute.**

| Item | What the repo records | Source |
|---|---|---|
| Tooling requirement | Simulation, training and evaluation need only free tooling: SUMO (open source), the Python packages in `rl/requirements-lock.txt`, CPU only (no GPU), and Kaggle's free CPU notebooks for the cloud runs | `docs/REQUIREMENTS.md` NFR-08 (line 66) |
| Compute budget | Measured evaluation episode 9.1 s single process; peak memory 326 MB; RL training median 66.0 min per 200 000-step run (Mac); a Kaggle runner starts a run only if it fits the 12 h session with a margin | `docs/REQUIREMENTS.md` NFR-09 (line 67); `rl/results/real_plan_study/COMPUTE_ESTIMATE.md` §1 |
| Compute platform | Kaggle CPU notebooks (free), chosen over the own MacBook, Azure for Students (sign-up rejected) and Oracle Cloud Always Free | `docs/DESIGN_DECISIONS.md` D-13 (summary line 99; section "D-13 Compute platform") |
| Kaggle session limit | "12 hours execution time for CPU and GPU notebook sessions"; "4 CPU cores", "30 Gigabytes of RAM" (Kaggle documentation, accessed 2026-12-13) | `docs/DESIGN_DECISIONS.md` source key X-KAGGLE (line 75) |
| Effect of the 12 h cap | The runners are built around it: lanes, waves of 4 runs, resumable evaluation | `docs/DESIGN_DECISIONS.md` D-13 "Consequences" |

**Licences of what the project uses.**

| Component | Licence | Source |
|---|---|---|
| SUMO 1.27.1 | EPL-2.0 and GPL-2.0 ("open source … multi-modal traffic simulation package") | `docs/DESIGN_DECISIONS.md` source key X-SUMO (line 58) and D-01 cost row (line 121) |
| Python packages | See the table below | metadata of each installed package |
| Unity editor 6000.3.9f1 | Unity Student licence (free educational licence), confirmed by Abdullah on Windows 11, valid until 2027-01-28 | `docs/REQUIREMENTS.md` NFR-08 (line 66); `unity/ProjectSettings/ProjectVersion.txt` |
| Kenney City Kit Roads 2.2 | Creative Commons Zero (CC0): "You can use this content for personal, educational, and commercial purposes." | `unity/Assets/ThirdParty/Kenney/CityKitRoads/License.txt` |
| Kenney Car Kit 3.1 | Creative Commons Zero (CC0), same wording | `unity/Assets/ThirdParty/Kenney/CarKit/License.txt` |
| Tram model | Generated for this project by the Blender script `unity/Art/Tram/build_tram.py`; it "uses no external assets and downloads nothing" and is "a generic original design … NOT a replica of the real Antalya T3 tram" | `unity/Art/Tram/README.md` (introduction); `unity/README.md` "Models" |

The project's own licence for the tram model is listed as "Project" in `unity/README.md` "Models".
No licence file: all rights are reserved by the team (private repository). Whether to publish the
project under an open licence will be decided by the team and the advisor in Senior Design 2.

**Python package licences.** The 37 pinned packages of `rl/requirements-lock.txt`. Each licence is
the one declared in that package's metadata (`License-Expression`, else `License`, else the
`License ::` classifier) in the reference venv `rl/venv`, read on 2026-12-14. The package
documentation itself was not read.

| Package | Declared licence |
|---|---|
| cffi 2.1.1 | MIT-0 |
| charset-normalizer 3.5.2 | MIT |
| cloudpickle 3.1.2 | BSD-3-Clause |
| cryptography 50.0.2 | Apache-2.0 OR BSD-3-Clause |
| Farama-Notifications 0.0.6 | MIT License (classifier) |
| filelock 4.0.1 | MIT |
| fsspec 2026.9.0 | BSD-3-Clause |
| gymnasium 1.3.0 | MIT License |
| iniconfig 2.3.0 | MIT |
| Jinja2 3.1.6 | BSD License (classifier) |
| MarkupSafe 3.0.3 | BSD-3-Clause |
| mpmath 1.3.0 | BSD |
| networkx 3.7 | BSD-3-Clause |
| numpy 2.5.3 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| packaging 26.3 | Apache-2.0 OR BSD-2-Clause |
| pandas 3.0.6 | BSD 3-Clause License |
| pdfminer.six 20260107 | MIT |
| pdfplumber 0.11.10 | MIT License (classifier) |
| pettingzoo 1.27.0 | MIT License |
| pillow 12.3.0 | MIT-CMU |
| pluggy 1.6.0 | MIT |
| pycparser 3.0 | BSD-3-Clause |
| Pygments 2.21.0 | BSD-2-Clause |
| pypdfium2 5.13.0 | "BSD-3-Clause, Apache-2.0, dependency licenses" |
| pytest 9.1.1 | MIT |
| python-dateutil 2.9.0.post0 | "Dual License" (classifiers: BSD License, Apache Software License) |
| PyYAML 6.0.3 | MIT |
| scipy 1.18.1 | BSD License (classifier; the `License` field holds the full copyright text) |
| setuptools 84.0.0 | MIT |
| six 1.17.0 | MIT |
| stable_baselines3 2.9.0 | MIT |
| sumo-rl 1.4.5 | MIT License |
| sumolib 1.27.1 | EPL-2.0 OR GPL-2.0-or-later |
| sympy 1.14.0 | BSD |
| torch 2.14.0 | Apache-2.0 AND Apache-2.0 WITH LLVM-exception AND BSD-2-Clause AND BSD-3-Clause AND BSL-1.0 AND MIT |
| traci 1.27.1 | EPL-2.0 OR GPL-2.0-or-later |
| typing_extensions 4.16.0 | PSF-2.0 |

`eclipse-sumo` and `sumo-data` (pip installs of SUMO on Windows and Kaggle, `README.md` "Key
dependencies") are not in the lock file, and their package metadata was not read here.

## 2. Safety and security

### 2.1 Simulation only

The system is a simulation study. All controllers run in SUMO and read the simulation only through
the shared detector interface (`rl/results/real_plan_study/VERIFICATION.md` §E). The Unity viewer
"plays recorded simulation episodes" (`README.md`, introduction). The controllers were never
connected to or deployed on a real signal controller; they run only inside SUMO (Confirmed,
2026-12-14, Altuğ İkiz).

### 2.2 Signal-safety checks

| Check | What it tests | Result | Source |
|---|---|---|---|
| Static conflict check (FR-02) | All 45 phase states of each real-plan program (5 greens, 20 yellow, 20 all-red): no pair of conflicting moving links (G, g, y); no per-link transition issue (r→y, missing yellow, wrong all-red) | 0 conflicting states and 0 transition issues in both programs | `rl/results/real_plan_study/VERIFICATION.md` §A; `tests/test_realplan_static.py` (`test_realplan_programs_have_no_conflicting_moving_links`); `docs/REQUIREMENTS.md` FR-02 (line 30) |
| Runtime checks, every second | Conflicting greens, G→r without yellow, r→y, min/max green, PT only on tram detection, collisions, teleports | 0 conflicting greens, 0 missing yellow, 0 r→y and 0 min/max-green violations in all 20 verification episodes (the only exceptions are greens cut by the 3600 s episode end); 0 collisions; 0 teleports | `rl/results/real_plan_study/VERIFICATION.md` §B |
| Transition sequence | Every green-to-green change shows exactly 3 s yellow, then 3 s all-red | 0 bad transitions out of 229–242 per run | `rl/results/real_plan_study/VERIFICATION.md` §D |
| Safety counters, Phase C | Normal-lane collisions, teleports, internal collision warnings, signal-check violations | 0 collisions, 0 teleports and 0 signal-check violations for every controller; 1 internal collision warning each in `v2_eps` and `v2_faithful` (3 840 episodes each) | `rl/results/real_plan_study/phase_c/RESULTS_PHASE_C.md` "Safety and signal checks" |
| Min/max green | Min green 8 s for P1–P4; max green P1 55 / P2 45 / P3 30 / P4 30 s, from the municipal plan | enforced; see the runtime row | `rl/results/real_plan_study/PREREGISTRATION.md` §2 (lines 38–39) |
| Yellow and all-red | 3 s yellow and 3 s all-red. These are **assumptions**: the municipal plan gives no yellow or all-red duration | see the transition row | `rl/results/real_plan_study/PREREGISTRATION.md` §2 (lines 42–43); `sumo/data/real_signal_plan/README.md` "What the plan does NOT provide"; `docs/STANDARDS.md` item 12 |

### 2.3 Results are not fit for deployment

All results are **PROVISIONAL**. Demand (synthetic turning shares, uniform arrivals) and network
geometry and lane counts are unverified. Only the phase structure and green limits are real
(`rl/results/real_plan_study/PREREGISTRATION.md` header, lines 7–10; `README.md` introduction). The municipal plan gives no
yellow or all-red durations, cycle length, detector positions, traffic counts, lane counts or
U-turn movements (`sumo/data/real_signal_plan/README.md` "What the plan does NOT provide"). Results
that depend on synthetic or nominal inputs must be labelled PROVISIONAL (`docs/REQUIREMENTS.md`
NFR-10; `CLAUDE.md` "Data provenance rule").

### 2.4 IT security

- **No network service and no user data.** The system has no end users: no accounts, no
  authentication, no stored user data (Confirmed, 2026-12-13, Altuğ İkiz).
- **Secrets for cloud runs.** Each Kaggle session reads a fine-grained `GITHUB_TOKEN` (Contents
  read/write on this repo) from Kaggle Secrets (`rl/cloud/README.md` "Kaggle notebook cell",
  lines 26–32; `docs/DESIGN_DECISIONS.md` D-13, line 649). In the Phase B, Phase C and v3 notebook
  cells, a git credential helper reads the token from the environment at run time. The token is
  "never in a URL, file, log or `.git/config`" (`rl/cloud/README.md`, lines 137–138; cells at lines
  154, 242, 263, 316, 338, 408, 428; `rl/cloud/phase_b_kaggle.py`, lines 36–37;
  `docs/GETTING_STARTED.md` §7, step 1). The earlier platform-check cell expands the token inside
  the clone URL, and `set-url` removes it from `.git/config` immediately; its `--push` uses the
  credential helper (`rl/cloud/README.md`, lines 33–38).
- **Where cloud results go.** Kaggle runs push to the `kaggle-runs` branch, not to the study branch
  (`docs/GETTING_STARTED.md` §7; `docs/DESIGN_DECISIONS.md` D-13, line 648). Dry runs push to
  separate branches and are refused on `kaggle-runs` (`rl/results/real_plan_study/phase_c/PHASE_C_DRYRUN.md`,
  line 24).
- **Repository protection.** Two branch rulesets are active (GitHub repository settings →
  Rulesets, checked 2026-12-14):
  - `protect-main-and-study` targets `main` and `real-plan-study`: Restrict deletions, Block force
    pushes, and Require a pull request before merging (merges need 1 approving review).
  - `protect-kaggle-runs` targets `kaggle-runs`: Restrict deletions and Block force pushes.

## 3. Privacy

- **No users and no personal data.** The system has no accounts, authentication or stored user
  data (Confirmed, 2026-12-13, Altuğ İkiz).
- **CİMER answer.** The municipal answer is a signal-plan drawing. Its recorded content is vehicle,
  tram and pedestrian signal groups, phases, green ranges and a note on the plan
  (`sumo/data/real_signal_plan/README.md` "Provenance", "Transcription (verbatim)"). That file
  records no personal data. The image contains no personal data (checked by Altuğ, 2026-12-14).
- **Junction imagery.** The lane and U-turn checks used only public map services, from a remote
  check, not a field visit: Google Maps Street View and satellite, Mapillary, Yandex Maps panorama
  (2015), Apple Maps satellite and Google Earth web (imagery date 2026-05-05), all accessed
  2026-12-08. Every source and date is recorded (`field_checks/lanes/notes.txt` "Sources checked",
  lines 11–37; `field_checks/uturn/notes.txt` "Sources checked", lines 16–32; the same tables in
  both `REPORT.md` files). No Google Maps 2D screenshot was kept "(the browser panel showed personal
  search history)" (`field_checks/lanes/notes.txt`, line 17).
- **Tram timetable.** Public ANTALYAKART timetable, with source, retrieval date and verification
  status (`sumo/data/SOURCES.md`).
- **Demand is synthetic.** Demand is generated by `rl/make_v2_demand.py`, not measured counts
  (`README.md` introduction; `CLAUDE.md` "Demand provenance"), so the project holds no real traffic
  records of individuals.

## 4. Ethics

- **Pre-registration.** The real-plan study was frozen and committed alone in commit `4134609`,
  "before any implementation, training, tuning or evaluation run" (`PREREGISTRATION.md`, lines
  3–5). Later changes are dated amendments (Amendments 1–5, a corrigendum and addenda) that state
  when they were made relative to the runs (`PREREGISTRATION.md` "Amendment 1" through "Amendment
  5").
- **Negative primary result reported in full.** The primary verdict is stated first: "no eligible
  RL candidate" (`RESULTS_PHASE_C.md` "Primary-question verdict (stated first)"). The
  pre-registration lists what is reported regardless of outcome (`PREREGISTRATION.md` §11). The
  same negative answer opens `README.md`.
- **Exploratory work labelled as such.** v3 "was designed after the Phase C results were known"
  and "Nothing here can overturn, qualify or re-open the Phase C verdict"
  (`rl/results/real_plan_study/v3_exploratory/RESULTS_V3.md`, lines 1–3).
- **Honest data provenance.** Every real-world value carries a source, retrieval date and
  verification status; missing data stays null; values must not be fabricated (`CLAUDE.md` "Data
  provenance rule"; `docs/REQUIREMENTS.md` NFR-10). Assumptions are listed separately from the
  municipal plan, with a status column for each value (`PREREGISTRATION.md` §2 table: "from plan"
  vs "assumption" vs "limitation").
- **No claim beyond what was measured.** The 3x level is called a "3x demand stress test", not
  rush hour (`README.md` introduction; `CLAUDE.md` "Demand provenance", naming rule). The headline
  table states the asymmetry caveat (RL had a max-red guarantee the baselines did not)
  (`README.md` "Headline numbers"). Demo replays are "one deterministic episode, not a statistical
  result" (`unity/Assets/Scripts/Replay/ReplayHud.cs`, line 35).
- **Use of AI tools.** AI assistants (Anthropic's Claude) were used for coding, documentation and
  writing support. The team reviewed all AI output; every number in the report and the
  presentation comes from files in the repository, and statements that could not be verified are
  marked as such.

## 5. Accessibility

**No accessibility requirement.** `docs/REQUIREMENTS.md` has no FR or NFR on accessibility. The
nearest items are FR-23 ("every playback and interface action shall have its own key", line 51) and
the FR-21 test `SignalStatesAreReadableWithoutColour` (line 266). Neither is stated as an
accessibility requirement.

**Unity viewer.** Colour-blind needs were considered deliberately (Confirmed, 2026-12-13, Abdullah
Sevinç). The code states the same aim: "every action has a key, text scales with the window and
with the user's UI scale, and signal states and events are told by shape and text as well as
colour" (`unity/Assets/Scripts/Replay/ReplayHud.cs`, lines 3–4).

| Feature | Confirmation | Code / docs |
|---|---|---|
| Key and button for every playback and interface action | Confirmed, 2026-12-13, Abdullah Sevinç | Key map `ReplayHud.cs:23-32`; buttons for play, ±1 s, ±30 s (`:247-252`), speeds 1x/5x/20x/60x (`:260`; `ReplayPlayerControls.cs:10`), previous/next event (`:264-265`), text size A− / 100% / A+ (`:271-273`), Demos (L), Help (G), Hide (H) (`:187-189`), Show UI (H) (`:173`); `unity/README.md` "Controls" |
| Signal state by lamp position (red top, green bottom) | Confirmed, 2026-12-13, Abdullah Sevinç | `ReplayVisuals.cs:37-40` (lens positions), `:388-395` (`LampPosition`); `unity/README.md` "What is shown", Signals row |
| Signal state by road-mark shape: bar = red, diamond = yellow, filled triangle = protected green, hollow triangle = permissive green | Confirmed, 2026-12-13, Abdullah Sevinç | `ReplayVisuals.cs:400-401` (`MarkMesh`); panel glyphs `SignalGlyph.cs:56-71`; `unity/README.md` "What is shown", Road marks row |
| Signal state in words in the panel (Go, Yield, Yellow, Stop), with the phase name and seconds in the state | Confirmed, 2026-12-13, Abdullah Sevinç | `ReplayHud.cs:488-495` (`CellText`), `:472` (phase name and seconds), legend `:211-214` |
| Vehicle types differ in model and size: passenger 5 m, ambulance 6.5 m, tram 33 m articulated | Confirmed, 2026-12-13, Abdullah Sevinç | Models scaled to the replay's `length_m × width_m` (`unity/README.md` "What is shown", Vehicles row); replay data: passenger 5.0 m, emergency 6.5 m, tram 33.0 m (`replay/demo/ambulance_2x_on_RL/vehicles.csv.gz`); tram sections and bellows (`unity/Art/Tram/README.md` "Dimensions") |
| "Ambulance" label; tram label only while the camera follows it | Confirmed, 2026-12-13, Abdullah Sevinç | `ReplayHud.cs:636-638` (tram label text "Tram (followed)"); `unity/README.md` "What is shown", Labels row |
| Interface scales with the window; U / I select 80 / 100 / 125 / 150 % text (remembered) | Confirmed, 2026-12-13, Abdullah Sevinç | `ReplayHud.cs:36` (scales), `:90` (saved setting), `:148-156` (`ScaleWithScreenSize`); `unity/README.md` "Controls" |

**Limits** (Confirmed, 2026-12-13, Abdullah Sevinç):

- The viewer was **not tested** with colour-blind users or with a colour-blindness simulation.
- There is **no colour-blind mode**.
- The **time-line phase band is colour only**. The current phase name is shown in the signal panel.
  The band colours are set in `ReplayHud.PhaseColor` (`ReplayHud.cs:629-642`), and the help text
  names them by colour (`:387-390`).
- **Current behaviour since PR #29** (from the code, not part of the 2026-12-13 confirmation):
  every recorded phase has its own band colour and name. The 0/1/2 plan keeps blue (Meltem), orange
  (tram) and violet (Baha Sürelsan). In the real-plan demos
  (`replay/demo/realplan_replica-3-20_main2x_20011_0809`,
  `replay/demo/realplan_v3eps5107_main2x_20011_0809`) P1 is light blue and P2 dark blue (Meltem
  west / east approach), P3 light violet and P4 dark violet (Baha Sürelsan south / north
  approach), PT orange (tram) (`ReplayHud.cs:629-642`); the signal panel names them "P1 · Meltem
  west approach" … "PT · Tram" (`RealPlanPhaseNames`, `ReplayHud.cs:489-496`), and the help text
  describes both plans (`:387-390`). Only seconds without signal data or with an unknown phase are
  grey (`NoPhaseColor`, `:623`), and an unknown green phase is still named "Phase " + its id
  (`:504`). The EditMode test `EveryRecordedPhaseHasAColourAndAName` checks every recorded phase
  of every demo (175/175, PR #29). The on-screen shades have not been checked visually (PR #29
  "Not checked visually in the Editor yet").
- **No WCAG conformance is claimed**, and the viewer is not claimed to be verified colour-blind
  friendly.
- The camera controls (Tab, 1/2/3, F, R, T, WASD, mouse) are keyboard and mouse only
  (`unity/Assets/Scripts/Replay/ReplayCameraController.cs:26`, `:117-123`; `unity/README.md` "Controls"); there are no
  on-screen camera buttons. The confirmed key-and-button statement covers playback and interface
  actions only.

**Results in words and numbers.** The headline results are Markdown tables of numbers with text
labels (`README.md` "Headline numbers"; `RESULTS_PHASE_C.md`; `RESULTS_V3.md`). The two diagnostic
plots `rl/results/real_plan_study/diagnosis/d1_curves_{eps,faithful}.png` were not checked for
colour-only encoding.

## 6. Other constraints

- **Team.** Four students and one supervisor (`README.md` "Team and course"; final report cover
  table):
  - Emirhan Atar — coordination; scenarios; replay integration and demonstration.
  - Hakan Berkiten — rewards; ambulance priority; model tuning.
  - Kemal Altuğ İkiz — SUMO modelling; DQN training; density tests.
  - Abdullah Sevinç — measurements; audits; analysis and documentation.
  - Supervisor: Dr. Alper Özcan.
- **Time.** The time budget is shaped by the 12 h Kaggle sessions and the measured compute
  (section 1). Senior Design 1 (fall 2026; final submission 17 December 2026); the project
  continues in Senior Design 2 until May–June 2027 (Confirmed, 2026-12-14, Altuğ İkiz).
- **Single-junction scope.** One junction: Meltem Bulvarı × Baha Sürelsan Caddesi, crossed by the
  T3 tram (`README.md` introduction). The real-plan study runs on the junction-only network
  `sumo/v2s/` (`PREREGISTRATION.md` §2; `README.md` "Repository structure").
- **Data limits.**
  - No traffic counts or turning movements: the CİMER answer contains none
    (`sumo/data/real_signal_plan/README.md` "What the plan does NOT provide").
  - Lane counts are not verified; none of the four could be read from the online imagery
    (`field_checks/lanes/REPORT.md`, status line).
  - U-turn status is unclear for all four approaches (`field_checks/uturn/REPORT.md`, status line).
    The plan shows no U-turn, so the main scenario allows U-turns as an assumption and the
    sensitivity scenario removes them (`PREREGISTRATION.md` §2, §5).
  - Pedestrians (groups 5–12) are not modelled; the network has 0 crossings (`PREREGISTRATION.md`
    §2, line 46).

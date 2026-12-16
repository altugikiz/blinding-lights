# Requirements and test traceability

Numbered functional (FR) and non-functional (NFR) requirements of blinding-lights, the test or
other method that verifies each one, and the traceability matrix between them.

**Where the requirements come from.** Every requirement restates something the repository already
specifies or implements; the **Source** column names the file and section. No requirement was
added that no code or document supports. The system is a simulation study with a replay viewer:
it has no users, accounts, authentication, API or database, so no requirement covers them. All
numbers are copied from the cited sources. As everywhere in this repository, the network and the
demand are **PROVISIONAL** (`CLAUDE.md`).

**Verification methods.** *Test*: an automated test (pytest, or the Unity EditMode Test Runner).
*Demonstration*: running a harness or the program and checking its result; the recorded result
is cited. *Analysis*: measurements or calculations recorded in the repository. *Inspection*:
reading the named file or setting.

**Automated check of this document.** `tests/test_traceability.py` parses this file and checks:
every ID is unique; every requirement whose method includes *Test* has at least one pytest test
carrying its `@pytest.mark.req(...)` marker or an existing Unity test in the matrix; every marker
refers to an ID defined here; and the matrix and the markers list the same (test, ID) pairs.

## 1. Functional requirements

**Scope.** *Main study* = the real-plan study on `sumo/v2s/` (and the replay/Unity layer that shows it). *Legacy* = items that exist only in the environments before the real-plan study (the final reference configuration and the full `sumo/osm.*` network); they are kept for regression and are not part of the real-plan study.

| ID | Scope | Requirement | Source | Verification |
|---|---|---|---|---|
| FR-01 | Main study | The system shall simulate the Meltem Bulvarı × Baha Sürelsan Caddesi junction with the T3 tram in SUMO 1.27.1 on the junction-only network `sumo/v2s/osm.net.xml.gz` (car speed limits corrected to 50 km/h), the network of the final reference configuration and of the real-plan study. | `CLAUDE.md` "Current state" (valid environment `sumo/v2s/`); `replay/CONTRACT.md` "Final reference configuration recorded"; `README.md` "Target Intersection" | Test |
| FR-02 | Main study | The system shall provide the municipal signal plan as two SUMO programs, main `real_plan_uturn_sens` and sensitivity `real_plan` (`sumo/v2s/tls_real_plan*.add.xml`), with the green phases P1 (links 15–18), P2 (4–8), P3 (11–13), P4 (0–2) (+ one U-turn link each in the main scenario) and PT (links 4–7, 10, 15–17, 20), and no conflicting pair of moving links in any phase or transition state. | `PREREGISTRATION.md` §2; `sumo/data/real_signal_plan/README.md`; `VERIFICATION.md` §A (`rp_verify.py` `static_check`) | Test |
| FR-03 | Main study | Every green of P1–P4 shall last at least 8 s and at most its maximum (P1 55 / P2 45 / P3 30 / P4 30 s). Decisions shall happen only in green: first at second 8, then every 5 s, with the last step shortened so that a green ends exactly at its maximum. | `PREREGISTRATION.md` §2 (table, "Decision schedule"); `sumo/v2s/real_plan_limits.json`; `rl/real_plan_study/rp_config.py` | Test, Demonstration |
| FR-04 | Main study | Every change of green phase shall run yellow 3 s, then all-red 3 s, with no decision during the transition; links green in both phases stay green. | `PREREGISTRATION.md` §2, §4a D11; `replay/CONTRACT.md` "Built-in validation" 2 | Test, Demonstration |
| FR-05 | Main study | A tram shall count as detected only within 100 m of the stop line on either tram approach lane. PT shall be available only while a tram is detected, last at least 8 s, end when no tram is detected and never exceed 30 s; if PT ended at the 30 s cap with a tram still detected, PT stays unavailable until another phase has been served. | `PREREGISTRATION.md` §2, §3, §4a D2 | Test, Demonstration |
| FR-06 | Main study | A tram within 12 m of its stop line, stopped, with at least 60 s accumulated wait shall force PT at the next decision (the only valid action), with precedence over every other rule including the v3 forced-green extension. | `PREREGISTRATION.md` §3 "Common tram backstop"; Amendment 5.2 "Precedence" | Test |
| FR-07 | Main study | The municipal replica baseline shall run P1→P2→P3→P4 cyclically, skip a phase with no vehicle in its 200 m zone, extend a green at each decision point only if a vehicle crossed one of the phase's virtual detectors at d_det within the last g_p seconds (max green absolute), insert PT on tram detection after the 8 s minimum and then return to the interrupted phase. The frozen parameters are g_p = 3 s, d_det = 20 m. | `PREREGISTRATION.md` §4b, §6; `frozen_baselines.yaml` | Test, Demonstration |
| FR-08 | Main study | The system shall provide the fixed-time baseline (P1 55 / P2 45 / P3 30 / P4 30 s, P1→P4, no skipping, PT inserted on detection) and the adapted MP+pTSP baseline (Max-Pressure in headlink mode over the 4 vehicle phases, argmax over valid phases, proactive PT with D = 100 m, frozen mode `headlink`). | `PREREGISTRATION.md` §4c, §4d, §6; `frozen_baselines.yaml` | Demonstration |
| FR-09 | Main study | The max-red rule (a phase overdue beyond R_p = 159 / 169 / 184 / 184 s with demand is forced next) shall be enforced for RL only; for baselines it runs in shadow mode and never changes their actions. | `PREREGISTRATION.md` Amendment 4 B/J; Amendment 5.2 ("Baselines are byte-identical") | Test, Demonstration |
| FR-10 | Main study | The v2 RL controller shall be a masked DQN with Discrete(5) actions {P1, P2, P3, P4, PT}, a 31-feature observation, the action mask of §4a D2, the reward r = (−in − backlog − 29·n_tram)/σ_v2 with σ_v2 = 12.9444, and 200 000 training steps; exploration draws only valid actions. | `PREREGISTRATION.md` §4a, Amendment 4; `V3_PLAN.md` §5.2 "Everything else identical to v2"; `rl/results/real_plan_study/sigma_v2.json` | Test, Demonstration |
| FR-11 | Main study | The v3 RL controller (`forced_green="actuated"`) shall extend a green started by an enforced max-red restriction with the replica's extension test (g_p = 3 s, d_det = 20 m), mask every action except hold during an extension, and return to the ordinary v2 mask at gap-out or max green; flag off shall equal v2. v3 training uses seeds 5101–5116, arm eps, 200 000 steps. | `V3_PLAN.md` §5.2–5.3 (= `PREREGISTRATION.md` Amendment 5) | Test |
| FR-12 | Main study | Seed sets shall be disjoint and enforced in code: validation 101/102; Phase C evaluation 10001–10020 and v3 evaluation 20001–20020, accepted only from the frozen job lists and never in a dry run; Phase C evaluation seeds are never accepted by the v3 code. | `PREREGISTRATION.md` §7; Amendment 5.4; `V3_PLAN.md` Addendum 1 | Test |
| FR-13 | Main study | The Phase C and v3 job lists (`jobs.json`, `jobs_v3.json`) shall be frozen by sha256; a tampered list is refused; the generators reproduce them byte for byte; the Kaggle runners refuse invalid command lines. | `PREREGISTRATION.md` Amendment 4–5; `V3_PLAN.md` Addendum 1; `rl/cloud/README.md` | Test |
| FR-14 | Main study | The evaluation shall measure car delay as junction-zone control delay E3 (200 m zone) and tram delay with the same tracker, with arrivals taken only from the SUMO tripinfo file. | `PREREGISTRATION.md` §8; `CLAUDE.md` "Metric policy"; `rl/evaluation.py` header | Test |
| FR-15 | Main study | An episode shall count as gridlocked iff arrived cars < 0.9 × scheduled cars, where scheduled = the `<vehicle>` count of the episode's demand file (Definition A). | `PREREGISTRATION.md` §8; `replay/CONTRACT.md` `metrics.json`; `replay/SCHEDULED_COUNT_AUDIT.md` | Test |
| FR-16 | Main study | RL candidate selection shall keep only eligible models (not collapsed, 0 validation gridlocks, 0 collisions/teleports), keep the non-dominated ones against eligible RL and the tuned baselines, cut to at most 3 by validation car delay, and flag alternation-like and collapsed models. | `PREREGISTRATION.md` §4a "Eligibility and candidate selection", D10 | Test |
| FR-17 | Main study | The analysis shall test "X dominates Y" as C1 ∧ C2 ∧ C3 (paired car-delay CI upper < +0.5 s, paired tram-delay CI upper < 0, gridlocks X ≤ Y) with paired t intervals at level 1 − 0.05/k, report Clopper–Pearson 95 % intervals, seed robustness and the failure criteria of §11. | `PREREGISTRATION.md` §8, §9, §11 | Test |
| FR-18 | Main study | The v3 analysis shall stop and write nothing if its input is incomplete or inconsistent (missing, duplicate or extra unit, wrong episode count, Phase C or unlisted seed, wrong jobs sha256, tampered file, dry-run output, baseline rows different from Phase C). | `V3_PLAN.md` Addendum 2; `rl/real_plan_study/v3/test_analyze_v3.py` docstring | Test |
| FR-19 | Main study | The replay export shall write one folder per episode as specified by replay contract v1.1 (`manifest.json`, `vehicles.csv.gz`, `signals.csv.gz`, `events.csv`, `metrics.json`), valid against the JSON Schemas, with manifest sha256 values that match, signals every 1 s, a 21-character state string and only lanes that exist in `network.json`. | `replay/CONTRACT.md` (v1.1); `replay/validate_replay.py` | Test |
| FR-20 | Main study | Every `metrics.json` field shall be collected live in the recorded episode; the `stored_comparison` block compares it with the stored study CSV, and any mismatch fails the export. | `replay/CONTRACT.md` `metrics.json` (rules A1, A2) | Test |
| FR-21 | Main study | The Unity viewer shall load `replay/network/` and a replay folder, map SUMO coordinates to Unity (`unity_x = x − origin_x`, `unity_z = y − origin_y`), draw lanes, vehicles and one signal head per link showing that link's state character, move vehicles continuously along their lane shapes with headings that follow the motion, and mark a replay whose sha256 check fails as FAILED. | `replay/CONTRACT.md` "Coordinate system"; `unity/README.md` "What is shown", "How the contract is applied" | Test |
| FR-22 | Main study | In played-back replays a vehicle shall enter a link's junction lane only while that link shows `G`, `g` or `y`. | `unity/README.md` "Tests" (junction entries) | Test |
| FR-23 | Main study | The Unity viewer shall offer play/pause, speeds 1x/5x/20x/60x, previous/next event, a time line that can be clicked and dragged, a demo list listing every folder under `replay/demo/` with a `manifest.json`, and watch and free-fly camera modes; every playback and interface action shall have its own key, not used by the camera. | `unity/README.md` "Load a demo", "Controls"; `unity/Assets/Scripts/Replay/ReplayHud.cs` (`ReplayHud.Keys`) | Test, Demonstration |
| FR-24 | Legacy | The ambulance priority rule (`rl/ambulance_rule.py`, action mode) shall override the controller's action with the ambulance's protected-green phase without ever writing the TLS directly, for V3bD_w30_mg60_s0 and MP+pTSP mg60 D100; a tram request is postponed while an ambulance is served. | `CLAUDE.md` "Ambulance priority rule re-evaluated in the final reference config"; `PROTOCOL_AMBULANCE_FINAL.md` | Demonstration |
| FR-25 | Legacy | The legacy single-junction environment (`rl/tls_env.py`, network `sumo/osm.*`) shall run yellow 3 s at every transition with no G→r without yellow, respect min green 10 s and max green through its action masks, and compute zone pressure equal to sumo-rl's pressure at zone 0 m. | `rl/test_h.py` docstring (A2, C4, D1); `rl/tls_env.py` | Test |

## 2. Non-functional requirements

| ID | Scope | Requirement | Source | Verification |
|---|---|---|---|---|
| NFR-01 | Main study | Simulation and evaluation shall be deterministic: the golden regression (actuated(y3+skip), 1x, seed 42, 08:00–09:00, with trams) shall give arrived 821 (± 0), tram_delay_mean 20.65 s (± 0.05) and e3_mean 8.73 s (± 0.05), and evaluation entry points stop if it fails. | `rl/evaluation.py` `GOLDEN`, `golden_check`; `SETUP.md` §4 | Test |
| NFR-02 | Main study | Before results from a platform are used, that platform shall reproduce the golden regression; simulation and baseline episodes shall be identical across the platforms used (macOS arm64 reference, Kaggle Linux x86_64; Windows checked for the golden run). | `PREREGISTRATION.md` §10, Amendment 3; `SETUP.md` §4; `rl/cloud/README.md` (platform check) | Test, Demonstration |
| NFR-03 | Main study | RL training shall be deterministic on one platform (same seed → identical logs and policy hashes, also after kill-and-resume); all models of a study come from one platform, because Mac and Kaggle training differ at float level. | `PREREGISTRATION.md` Amendment 3; `rl/cloud/KAGGLE_DETERMINISM.md`; `PHASE_B_TESTS.md` | Demonstration |
| NFR-04 | Main study | Frozen artifacts shall be reproducible byte for byte: frozen job lists and reference files match their recorded sha256, and the analysis code reproduces the committed Phase C outputs and selection. | `PREREGISTRATION.md` Amendment 4–5; `V3_PLAN.md` Addenda 1–3 | Test |
| NFR-05 | Main study | Files whose sha256 is recorded shall be stored byte-exact (no line-ending conversion on checkout, e.g. `core.autocrlf=true` on Windows). | `.gitattributes`; `SETUP.md` §1; `replay/CONTRACT.md` changelog 1.1 | Test, Inspection |
| NFR-06 | Main study | Text I/O used by the golden run, the replay exporters and the tests shall be UTF-8 regardless of the OS locale (e.g. cp1254 on a Turkish Windows). | `SETUP.md` §4 "Windows: non-UTF-8 locale" | Demonstration |
| NFR-07 | Main study | Installation on Windows shall be possible despite the 260-character path limit (long paths enabled, or a short clone path such as `C:\bl`). | `SETUP.md` §3 "Windows: long paths" | Inspection |
| NFR-08 | Main study | Simulation, training and evaluation shall need only free tooling: SUMO (open source), Python packages from `rl/requirements-lock.txt`, CPU only (no GPU), and Kaggle's free CPU notebooks for the cloud runs. Unity editor 6000.3.9f1 under a Unity Student licence (free educational licence; confirmed by Abdullah on Windows 11, valid until 2027-01-28); the version is also recorded in `unity/ProjectSettings/ProjectVersion.txt`. | `docs/GLOSSARY.md` (SUMO, Kaggle); `COMPUTE_ESTIMATE.md` §1 (GPU not used); `rl/requirements-lock.txt` | Inspection |
| NFR-09 | Main study | The study shall fit its compute budget: measured evaluation episode 9.1 s single process (12.2–23.0 s with 8 in parallel), peak memory 326 MB, RL training median 66.0 min per 200 000-step run (Mac); a Kaggle runner starts a run only if it fits the 12 h session with a margin. | `COMPUTE_ESTIMATE.md` §1; `rl/cloud/README.md` (12 h budget rule) | Analysis |
| NFR-10 | Main study | Every real-world value shall carry its source, retrieval date and verification status, missing values stay null, and results that depend on synthetic or nominal inputs are labelled PROVISIONAL (3x is the "3x demand stress test"). | `CLAUDE.md` "Data provenance rule", "Demand provenance" | Inspection |

## 3. Test inventory

How to run: `python -m pytest -q` from the repository root, inside `rl/venv` with `SUMO_HOME` set
(`pytest.ini` sets the default paths `rl/real_plan_study`, `rl/test_h.py`, `tests`). Types:
*unit* = one function or class with stubs or synthetic data; *integration* = several modules,
a subprocess, SUMO, committed data or the Unity editor; *end-to-end* = a whole chain from input to
final output.

### 3.1 pytest

| File | Tests | What it verifies | Type |
|---|---|---|---|
| `rl/real_plan_study/phase_c/test_phase_c.py` | 18 | Phase C seed guards, frozen `jobs.json` (hash, tamper, regeneration, structure), runner CLI refusals, candidate selection, paired CI, Clopper–Pearson, C1–C3 + Bonferroni, failure criteria, seed robustness, probe comparison; synthetic data only, no evaluation episode | unit; integration for the CLI, regeneration and `analyze_phase_c.main` runs |
| `rl/real_plan_study/v3/test_analyze_v3.py` | 19 | v3 analysis reproduces the committed Phase C outputs byte for byte, its input guards stop on bad input, forced-green diagnostics on a hand-built fixture, analysis end to end on synthetic data | unit; integration (Phase C reproduction); end-to-end (analysis pipeline only, synthetic data) |
| `rl/real_plan_study/v3/test_v3.py` | 14 | v3 forced actuated green on the scheduler with a fake detector and stubbed TraCI: extension, gap-out, max green, masks, precedence, flag, seed guard | unit |
| `rl/real_plan_study/v3/test_v3_jobs.py` | 13 (9 functions) | frozen `jobs_v3.json` (hash, regeneration, training/eval blocks, model hashes = Phase C, reference hashes), seed guard, runner CLI refusals | unit; integration for the subprocess tests |
| `rl/test_h.py` | 6 | legacy environment on `sumo/osm.*` with SUMO: A2 zone pressure, A4 DQN run, B3 observation layout, C4 masks, D1 1 s transitions, D2 queue visibility. **The functions contain no `assert`**: they print PASS/FAIL and return a bool that pytest ignores, so under pytest they only show that the code runs without an exception (smoke). The real check is `python rl/test_h.py`, whose exit code is the number of failed checks; `tests/test_legacy_env_script.py` runs it and asserts exit code 0. A4 and D2 always return True. Five are `xfail` on Windows (SETUP.md "Known issue (Windows)") | integration (smoke) |
| `tests/test_e2e_realplan.py` | 2 | **main-study end-to-end**: re-records the two committed real-plan demo episodes (replica:3:20 and v3_eps_5107, main 2x, seed 20011, 0809) with `replay/record_realplan.py` on `sumo/v2s/` and compares them with the committed folders (metrics, stored comparison, validator, file contents); skipped if SUMO is not installed; about 20–27 s each | end-to-end |
| `tests/test_e2e_golden.py` | 1 | golden regression through `python rl/evaluation.py` (legacy network); skipped if SUMO is not installed | end-to-end |
| `tests/test_realplan_static.py` | 1 | both real-plan programs, all 45 states each: no two foes moving at once, no transition issue, via the existing `rp_verify.static_check()`; needs `SUMO_HOME` (imports), starts no SUMO | unit (static) |
| `tests/test_legacy_env_script.py` | 1 | `python rl/test_h.py` exits 0 (every printed legacy check PASS); xfail on Windows like `rl/test_h.py` | integration |
| `tests/test_portability.py` | 3 | Windows portability guards (PR #20 review): every input whose sha256 `replay/record_realplan.py` records has a `-text` attribute (`git check-attr`) and an LF/binary blob (`git ls-files --eol`); `rl/make_v2_demand.py` writes no CRLF; a manifest written by the recorder has no backslash in any string and the recorder's `manifest.json`, `metrics.json` and generated demand file have no CRLF (records the replica episode once, about 20 s; skipped without SUMO) | unit; integration (git, recorder run) |
| `tests/test_replay_validation.py` | 115 (4 functions × 28 replay folders + 1 function × the 2 real-plan folders + 1) | `replay/validate_replay.py` on every demo replay, no `stored_comparison` mismatch, gridlock = Definition A, yellow 3 s + all-red 3 s at every transition, real-plan greens within plan limits; recorded data only, no SUMO | integration |
| `tests/test_traceability.py` | 5 | this document against the collected markers and the Unity test file | unit |

### 3.2 Standalone test scripts (not pytest; run with `python`, they print PASS/FAIL)

| Script | What it verifies | Type | Recorded result |
|---|---|---|---|
| `rl/test_h.py` (as a script) | see above; now also run by `tests/test_legacy_env_script.py` | integration | 2026-12-12, macOS: exit 0, every printed check PASS |
| `rl/test_tram_routes.py` | generated T3 Meltem times match the timetable (± 10 s) | unit | PASS (`V3_TESTS.md` "Existing test suite"; re-run 2026-12-12: PASS) |
| `rl/test_v2_mask.py` | the legacy V2 tram-service mask forces only phase 1 after T_max = 60 s | unit | ALL PASSED (same; re-run 2026-12-12: 6/6) |
| `rl/analysis/test_{all_red,green_only,tram_weight,mp_tsp,mp_ptsp,ambulance_final,event_log}.py` | per-study checks of the final configuration (all-red, green_only, tram weight, MP+TSP, MP+pTSP, ambulance rule, event log) with SUMO on validation/training seeds | integration | all PASS (`V3_TESTS.md` "Existing test suite", 2026-12-09) |
| `rl/analysis/{study_d_test,allred_b_test,allred_c_test}.py` | aggregation scripts that rebuild committed result CSVs; not tests | — | not re-run (`V3_TESTS.md`) |
| `rl/real_plan_study/rp_verify.py` | real-plan implementation: static conflict check of both programs (its `static_check()` is now also run by `tests/test_realplan_static.py`), per-second runtime checks of every controller | integration | every check PASS (`VERIFICATION.md`) |
| `rl/real_plan_study/rp_v2_tests.py` | v2 design: σ_v2, max-red scheduler unit tests (22), baseline invariance, determinism, kill-and-resume | unit + integration | all applicable PASS (`PHASE_B_V2_TESTS.md`) |
| `rl/real_plan_study/rp_phase_b_tests.py` | training arms: shape, ε schedule, determinism, kill-and-resume | integration | PASS after the resume fix (`PHASE_B_TESTS.md`) |
| `rl/real_plan_study/v3/v3_tests.py` | v3 tests (a)–(e) with SUMO and training | integration | all PASS (`V3_TESTS.md`) |
| `replay/validate_replay.py` | one replay folder against the contract (also run by `tests/test_replay_validation.py`) | integration | 28/28 VALID (2026-12-12) |
| `rl/evaluation.py` | golden regression (also run by `tests/test_e2e_golden.py`) | end-to-end | GOLDEN: PASS |

### 3.3 Unity EditMode tests

`unity/Assets/Tests/EditMode/ReplayPlaybackTests.cs` (one class, `ReplayPlaybackTests`, Unity Test
Framework 1.6.0). 7 plain tests + 6 tests run once per replay folder under `replay/demo/`, so the
EditMode runner produces 7 + 6 × 28 = **175 cases** on the 28 demo folders. Status: **pass — 175/175
on 28 demo replays, Unity 6000.3.9f1, batchmode, Windows 11** (PR #29: "Unity 6000.3.9f1, Windows 11,
batchmode `-runTests -testPlatform EditMode`: 175/175 passed (the previous 147 + 28 new demo
cases)"). History: 2026-12-13: **147/147** (7 + 5 × 28), Unity 6000.3.9f1 Editor (Test Runner, not
batchmode), Windows 11 (`unity/README.md` "Tests"; PR #24: "EditMode: 147 / 147 passed in the Editor
(142 earlier tests and 5 new ones)"); 2026-12-12, before those 5 tests: **142/142** (2 + 5 × 28) on 28 demo
folders, Unity 6000.3.9f1 batchmode, Windows 11 (Abdullah, PR #20 review; 0 failed, 0 skipped, 46 s);
2026-12-11: 132/132 (2 + 5 × 26) on 26 demo folders. Run: Window → General → Test Runner →
EditMode, or `Unity -batchmode -projectPath unity -runTests -testPlatform EditMode`. *Integration*
tests load the real network, replay files or the scene; the two *unit* tests below use only code
constants.

| Test | Cases | What it verifies |
|---|---|---|
| `DemoFolderIsNotEmpty` | 1 | at least one replay folder exists |
| `SceneNetworkMatchesNetworkJsonAndHeadsShowTheirOwnLink` | 1 | scene network = `network.json` (`net_sha256`, 92 lines, 21 heads); each head at its stop line shows its own link's character |
| `ReplayIsIntactAndEveryVehicleLaneExists` | 1 per folder | manifest sha256, every vehicle lane in `network.json`, state length 21 |
| `VehiclesEnterTheJunctionOnlyOnTheirLinksGreenOrYellow` | 1 per folder | junction entries only on `G`/`g`/`y` |
| `InterpolatedPathIsContinuousAndStaysOnTheLane` | 1 per folder | drawn front point never jumps and stays on the lane path |
| `BoxHeadingFollowsTheDirectionOfMotion` | 1 per folder | box heading follows the motion |
| `PassengerBoxesStayOnTheRoad` | 1 per folder | passenger boxes within half a lane width of their lane |
| `EveryRecordedPhaseHasAColourAndAName` | 1 per folder | integration (added in PR #29): every phase value recorded in the folder (0/1/2 plan and real-plan P1–P4/PT) has a time-line band colour other than the no-data grey (`ReplayHud.PhaseColor` ≠ `ReplayHud.NoPhaseColor`) and a signal-panel name that does not start with "Phase " (`ReplayHud.PhaseLabel`). No requirement covers the phase band or the phase names (FR-21 covers lanes, vehicles and the per-link signal heads; FR-23 the controls), so it has no matrix row |
| `VehicleModelsHaveTheReplaySize` | 1 | integration: in the first `ambulance_2x_on*` demo (scene opened), every drawn vehicle sampled every 20 s has a model (not a box), unscaled, of `length_m` × `width_m` (± 2 cm), on the ground, centred, and keeps its model; passenger, tram and emergency all checked; fixed model-choice hash |
| `SignalStatesAreReadableWithoutColour` | 1 | unit: each of `r y g G` has its own road-mark shape and name; red lamp above yellow above green; no mark for an unknown state |
| `EveryInterfaceActionHasItsOwnKey` | 1 | unit: `ReplayHud.Keys` maps every `HudAction` to a key and no key is a camera key (Tab, WASD, 1–3, F, R, T, Esc, E, Q, Shift, arrows). Physical key presses are not automated (PR #24 "Not verified") |
| `SignalPanelApproachesMatchTheRecordedOnes` | 1 | integration: the signal-panel grouping has 4 road + 2 tram approaches with 6 distinct names covering all 21 links once; the names agree with the approach recorded in every `ambulance_insert` event of the ambulance demos (4 approaches seen). No requirement covers the signal panel, so it has no matrix row |
| `EventNavigationVisitsEveryEvent` | 1 | integration: in the first `ambulance_2x_on*` demo, next/previous event visits every event once and in order; a 30 s step at the end stays at the end; speed 5x → 20x → 60x and stops at 60x |

## 4. Traceability matrix

One row per (requirement, test). Status: *pass* = passed in the run of 2026-12-12 on macOS;
*pass (smoke)* = runs without an exception under pytest, no assertion (see §3.1);
*xfail-on-win32* = expected to fail on Windows only; *skip* = skipped unless its precondition holds;
*manual* = not part of the pytest run (a standalone harness, or reading a file);
*pass (Unity, Windows 11)* = Unity EditMode test, pass — 175/175 on 28 demo replays, Unity 6000.3.9f1, batchmode, Windows 11 (PR #29); earlier 147/147 in the Editor Test Runner (2026-12-13, `unity/README.md` "Tests", PR #24) and 142/142 in batchmode (PR #20 review); not part of the pytest run.

| Requirement | Test / verification | Type | Status |
|---|---|---|---|
| FR-01 | `tests/test_e2e_realplan.py::test_realplan_episode_reproduces_committed_demo` | end-to-end | pass (macOS); skip without SUMO |
| FR-01 | `tests/test_replay_validation.py::test_replay_folder_is_valid` | integration | pass |
| FR-01 | Unity: `ReplayPlaybackTests.SceneNetworkMatchesNetworkJsonAndHeadsShowTheirOwnLink` | integration | pass (Unity, Windows 11) |
| FR-01 | Unity: `ReplayPlaybackTests.ReplayIsIntactAndEveryVehicleLaneExists` | integration | pass (Unity, Windows 11) |
| FR-02 | `tests/test_e2e_realplan.py::test_realplan_episode_reproduces_committed_demo` | end-to-end | pass (macOS); skip without SUMO |
| FR-02 | `tests/test_realplan_static.py::test_realplan_programs_have_no_conflicting_moving_links` | unit (static) | pass; skip without `SUMO_HOME` |
| FR-03 | `tests/test_e2e_realplan.py::test_realplan_episode_reproduces_committed_demo` | end-to-end | pass (macOS); skip without SUMO |
| FR-03 | `rl/real_plan_study/v3/test_v3.py::test_extension_past_min_green_then_gap_out` | unit | pass |
| FR-03 | `rl/real_plan_study/v3/test_v3.py::test_extension_stops_exactly_at_max_green` | unit | pass |
| FR-03 | `tests/test_replay_validation.py::test_realplan_green_durations_within_plan_limits` | integration | pass |
| FR-03 | Verified by: Demonstration — `rp_verify.py` runtime check, every controller × scenario × 1x/3x: 0 min/max-green violations (`VERIFICATION.md` §B) | integration | manual |
| FR-04 | `tests/test_e2e_realplan.py::test_realplan_episode_reproduces_committed_demo` | end-to-end | pass (macOS); skip without SUMO |
| FR-04 | `tests/test_realplan_static.py::test_realplan_programs_have_no_conflicting_moving_links` | unit (static) | pass; skip without `SUMO_HOME` |
| FR-04 | `tests/test_replay_validation.py::test_every_transition_is_yellow_3s_then_allred_3s` | integration | pass |
| FR-04 | Verified by: Demonstration — `rp_verify.py`: 0 G→r without yellow, 0 r→y in every runtime batch episode (`VERIFICATION.md` §B) | integration | manual |
| FR-05 | `tests/test_e2e_realplan.py::test_realplan_episode_reproduces_committed_demo` | end-to-end | pass (macOS); skip without SUMO |
| FR-05 | `tests/test_replay_validation.py::test_realplan_green_durations_within_plan_limits` | integration | pass |
| FR-05 | Verified by: Demonstration — `rp_verify.py`: 0 PT starts without detection, 0 max-green violations (`VERIFICATION.md` §B) | integration | manual |
| FR-06 | `rl/real_plan_study/v3/test_v3.py::test_tram_force_has_precedence_and_ends_forced_green` | unit | pass |
| FR-07 | `tests/test_e2e_realplan.py::test_realplan_episode_reproduces_committed_demo` | end-to-end | pass (macOS); skip without SUMO |
| FR-07 | `rl/real_plan_study/v3/test_v3.py::test_replica_parameters_are_the_frozen_ones` | unit | pass |
| FR-07 | `rl/real_plan_study/v3/test_v3.py::test_extension_past_min_green_then_gap_out` | unit | pass |
| FR-07 | `rl/real_plan_study/v3/test_v3.py::test_no_extension_when_no_detector_demand` | unit | pass |
| FR-07 | Verified by: Demonstration — `rp_verify.py` replica episodes (`VERIFICATION.md` §B); baseline invariance 112/112 (`PHASE_B_V2_TESTS.md`) | integration | manual |
| FR-08 | Verified by: Demonstration — `rp_verify.py` fixed-time and MP+pTSP episodes (`VERIFICATION.md` §B); baselines byte-identical in v3 (`V3_TESTS.md` (d)) | integration | manual |
| FR-09 | `tests/test_e2e_realplan.py::test_realplan_episode_reproduces_committed_demo` | end-to-end | pass (macOS); skip without SUMO |
| FR-09 | `rl/real_plan_study/v3/test_v3.py::test_extension_past_min_green_then_gap_out` | unit | pass |
| FR-09 | `rl/real_plan_study/v3/test_v3.py::test_inert_without_enforcement` | unit | pass |
| FR-09 | `rl/real_plan_study/v3/test_v3.py::test_other_overdue_phase_is_deferred_during_extension` | unit | pass |
| FR-09 | Verified by: Demonstration — `rp_v2_tests.py unit`, 22/22 incl. R = 159/169/184/184 and shadow mode (`PHASE_B_V2_TESTS.md`) | unit | manual |
| FR-10 | `tests/test_e2e_realplan.py::test_realplan_episode_reproduces_committed_demo` | end-to-end | pass (macOS); skip without SUMO |
| FR-10 | `rl/real_plan_study/v3/test_v3.py::test_flag_off_is_the_v2_mask` | unit | pass |
| FR-10 | `rl/real_plan_study/v3/test_v3.py::test_masked_dqn_exploration_draws_only_the_forced_hold` | unit | pass |
| FR-10 | `rl/real_plan_study/v3/test_v3_jobs.py::test_v2_models_are_the_phase_c_ones` | unit | pass |
| FR-10 | Verified by: Demonstration — `rp_v2_tests.py`: σ_v2 = 12.9444, 0 invalid greedy actions with the exact mask (`PHASE_B_V2_TESTS.md`) | integration | manual |
| FR-11 | `tests/test_e2e_realplan.py::test_realplan_episode_reproduces_committed_demo` | end-to-end | pass (macOS); skip without SUMO |
| FR-11 | `rl/real_plan_study/v3/test_analyze_v3.py::test_c_forced_green_diagnostics_known_answers` | unit | pass |
| FR-11 | `rl/real_plan_study/v3/test_v3.py::test_replica_parameters_are_the_frozen_ones` | unit | pass |
| FR-11 | `rl/real_plan_study/v3/test_v3.py::test_extension_past_min_green_then_gap_out` | unit | pass |
| FR-11 | `rl/real_plan_study/v3/test_v3.py::test_extension_stops_exactly_at_max_green` | unit | pass |
| FR-11 | `rl/real_plan_study/v3/test_v3.py::test_no_extension_when_no_detector_demand` | unit | pass |
| FR-11 | `rl/real_plan_study/v3/test_v3.py::test_tram_force_has_precedence_and_ends_forced_green` | unit | pass |
| FR-11 | `rl/real_plan_study/v3/test_v3.py::test_other_overdue_phase_is_deferred_during_extension` | unit | pass |
| FR-11 | `rl/real_plan_study/v3/test_v3.py::test_free_green_is_not_actuated` | unit | pass |
| FR-11 | `rl/real_plan_study/v3/test_v3.py::test_episode_end_closes_forced_green` | unit | pass |
| FR-11 | `rl/real_plan_study/v3/test_v3.py::test_flag_validation` | unit | pass |
| FR-11 | `rl/real_plan_study/v3/test_v3.py::test_masked_dqn_exploration_draws_only_the_forced_hold` | unit | pass |
| FR-11 | `rl/real_plan_study/v3/test_v3_jobs.py::test_training_block` | unit | pass |
| FR-12 | `tests/test_e2e_realplan.py::test_realplan_episode_reproduces_committed_demo` | end-to-end | pass (macOS); skip without SUMO |
| FR-12 | `rl/real_plan_study/phase_c/test_phase_c.py::test_dry_run_refuses_every_seed_at_or_above_10000` | unit | pass |
| FR-12 | `rl/real_plan_study/phase_c/test_phase_c.py::test_non_dry_allows_only_frozen_eval_seeds` | unit | pass |
| FR-12 | `rl/real_plan_study/phase_c/test_phase_c.py::test_runner_session_seeds` | unit | pass |
| FR-12 | `rl/real_plan_study/phase_c/test_phase_c.py::test_child_episode_refuses_eval_seed_in_dry_run` | unit | pass |
| FR-12 | `rl/real_plan_study/v3/test_analyze_v3.py::test_b_phase_c_seed_refused` | unit | pass |
| FR-12 | `rl/real_plan_study/v3/test_analyze_v3.py::test_b_unlisted_eval_seed_refused` | unit | pass |
| FR-12 | `rl/real_plan_study/v3/test_v3.py::test_seed_guard_refuses_phase_c_eval_seeds_always` | unit | pass |
| FR-12 | `rl/real_plan_study/v3/test_v3.py::test_seed_guard_dry_run_refuses_high_seeds` | unit | pass |
| FR-12 | `rl/real_plan_study/v3/test_v3_jobs.py::test_eval_block` | unit | pass |
| FR-12 | `rl/real_plan_study/v3/test_v3_jobs.py::test_non_dry_seed_guard_uses_frozen_list` | unit | pass |
| FR-13 | `rl/real_plan_study/phase_c/test_phase_c.py::test_tampered_jobs_json_is_refused` | unit | pass |
| FR-13 | `rl/real_plan_study/phase_c/test_phase_c.py::test_frozen_jobs_hash_matches_file` | unit | pass |
| FR-13 | `rl/real_plan_study/phase_c/test_phase_c.py::test_runner_cli_refusals` | integration | pass |
| FR-13 | `rl/real_plan_study/phase_c/test_phase_c.py::test_make_jobs_reproduces_frozen_file` | integration | skip (needs `$KAGGLE_RUNS`); pass with it |
| FR-13 | `rl/real_plan_study/phase_c/test_phase_c.py::test_jobs_structure` | unit | pass |
| FR-13 | `rl/real_plan_study/v3/test_v3_jobs.py::test_frozen_hash_matches_file` | unit | pass |
| FR-13 | `rl/real_plan_study/v3/test_v3_jobs.py::test_make_jobs_reproduces_frozen_file` | integration | pass |
| FR-13 | `rl/real_plan_study/v3/test_v3_jobs.py::test_eval_block` | unit | pass |
| FR-13 | `rl/real_plan_study/v3/test_v3_jobs.py::test_v2_models_are_the_phase_c_ones` | unit | pass |
| FR-13 | `rl/real_plan_study/v3/test_v3_jobs.py::test_references_hashed` | unit | pass |
| FR-13 | `rl/real_plan_study/v3/test_v3_jobs.py::test_tampered_jobs_refused` | unit | pass |
| FR-13 | `rl/real_plan_study/v3/test_v3_jobs.py::test_runner_cli_refusals` | integration | pass |
| FR-14 | `tests/test_e2e_realplan.py::test_realplan_episode_reproduces_committed_demo` | end-to-end | pass (macOS); skip without SUMO |
| FR-14 | `tests/test_e2e_golden.py::test_golden_regression_end_to_end` | end-to-end | pass (macOS); skip without SUMO |
| FR-15 | `tests/test_e2e_realplan.py::test_realplan_episode_reproduces_committed_demo` | end-to-end | pass (macOS); skip without SUMO |
| FR-15 | `tests/test_replay_validation.py::test_metrics_gridlock_follows_definition_a` | integration | pass |
| FR-16 | `rl/real_plan_study/phase_c/test_phase_c.py::test_select_eligibility_and_pareto` | unit | pass |
| FR-16 | `rl/real_plan_study/phase_c/test_phase_c.py::test_select_baseline_dominates_and_ties_and_cut` | unit | pass |
| FR-16 | `rl/real_plan_study/phase_c/test_phase_c.py::test_validation_summary_and_alternation` | unit | pass |
| FR-16 | `rl/real_plan_study/phase_c/test_phase_c.py::test_probe_compare_logic` | unit | pass |
| FR-16 | `rl/real_plan_study/v3/test_analyze_v3.py::test_a_phase_c_selection_reproduced_by_reused_rule` | integration | pass |
| FR-16 | `rl/real_plan_study/v3/test_analyze_v3.py::test_end_to_end_with_candidates` | end-to-end (analysis, synthetic data) | pass |
| FR-17 | `rl/real_plan_study/phase_c/test_phase_c.py::test_paired_ci_hand_computed` | unit | pass |
| FR-17 | `rl/real_plan_study/phase_c/test_phase_c.py::test_clopper_pearson_hand_values` | unit | pass |
| FR-17 | `rl/real_plan_study/phase_c/test_phase_c.py::test_conditions_and_bonferroni` | integration | pass |
| FR-17 | `rl/real_plan_study/phase_c/test_phase_c.py::test_failure_criteria_reverse_and_none` | integration | pass |
| FR-17 | `rl/real_plan_study/phase_c/test_phase_c.py::test_seed_robustness_and_missing_units` | integration | pass |
| FR-17 | `rl/real_plan_study/v3/test_analyze_v3.py::test_a_phase_c_outputs_reproduced_byte_for_byte` | integration | pass |
| FR-17 | `rl/real_plan_study/v3/test_analyze_v3.py::test_a_reused_objects_are_phase_c_objects` | unit | pass |
| FR-17 | `rl/real_plan_study/v3/test_analyze_v3.py::test_end_to_end_no_candidate` | end-to-end (analysis, synthetic data) | pass |
| FR-17 | `rl/real_plan_study/v3/test_analyze_v3.py::test_end_to_end_with_candidates` | end-to-end (analysis, synthetic data) | pass |
| FR-18 | `rl/real_plan_study/v3/test_analyze_v3.py::test_b_complete_fixture_passes` | unit | pass |
| FR-18 | `rl/real_plan_study/v3/test_analyze_v3.py::test_b_phase_c_seed_refused` | unit | pass |
| FR-18 | `rl/real_plan_study/v3/test_analyze_v3.py::test_b_unlisted_eval_seed_refused` | unit | pass |
| FR-18 | `rl/real_plan_study/v3/test_analyze_v3.py::test_b_wrong_jobs_sha256` | unit | pass |
| FR-18 | `rl/real_plan_study/v3/test_analyze_v3.py::test_b_wrong_sha256_recorded_in_plan` | unit | pass |
| FR-18 | `rl/real_plan_study/v3/test_analyze_v3.py::test_b_missing_unit` | unit | pass |
| FR-18 | `rl/real_plan_study/v3/test_analyze_v3.py::test_b_duplicate_unit` | unit | pass |
| FR-18 | `rl/real_plan_study/v3/test_analyze_v3.py::test_b_duplicate_episode_within_unit` | unit | pass |
| FR-18 | `rl/real_plan_study/v3/test_analyze_v3.py::test_b_extra_unit` | unit | pass |
| FR-18 | `rl/real_plan_study/v3/test_analyze_v3.py::test_b_wrong_episode_count` | unit | pass |
| FR-18 | `rl/real_plan_study/v3/test_analyze_v3.py::test_b_tampered_file_and_dry_run` | unit | pass |
| FR-18 | `rl/real_plan_study/v3/test_analyze_v3.py::test_b_baseline_mismatch_stops` | unit | pass |
| FR-18 | `rl/real_plan_study/v3/test_analyze_v3.py::test_b_main_aborts_and_writes_nothing` | integration | pass |
| FR-19 | `tests/test_e2e_realplan.py::test_realplan_episode_reproduces_committed_demo` | end-to-end | pass (macOS); skip without SUMO |
| FR-19 | `tests/test_replay_validation.py::test_demo_folders_exist` | integration | pass |
| FR-19 | `tests/test_replay_validation.py::test_replay_folder_is_valid` | integration | pass |
| FR-19 | Unity: `ReplayPlaybackTests.DemoFolderIsNotEmpty` | integration | pass (Unity, Windows 11) |
| FR-19 | Unity: `ReplayPlaybackTests.ReplayIsIntactAndEveryVehicleLaneExists` | integration | pass (Unity, Windows 11) |
| FR-20 | `tests/test_e2e_realplan.py::test_realplan_episode_reproduces_committed_demo` | end-to-end | pass (macOS); skip without SUMO |
| FR-20 | `tests/test_replay_validation.py::test_stored_comparison_has_no_mismatch` | integration | pass |
| FR-21 | Unity: `ReplayPlaybackTests.SceneNetworkMatchesNetworkJsonAndHeadsShowTheirOwnLink` | integration | pass (Unity, Windows 11) |
| FR-21 | Unity: `ReplayPlaybackTests.InterpolatedPathIsContinuousAndStaysOnTheLane` | integration | pass (Unity, Windows 11) |
| FR-21 | Unity: `ReplayPlaybackTests.BoxHeadingFollowsTheDirectionOfMotion` | integration | pass (Unity, Windows 11) |
| FR-21 | Unity: `ReplayPlaybackTests.PassengerBoxesStayOnTheRoad` | integration | pass (Unity, Windows 11) |
| FR-21 | Unity: `ReplayPlaybackTests.ReplayIsIntactAndEveryVehicleLaneExists` | integration | pass (Unity, Windows 11) |
| FR-21 | Unity: `ReplayPlaybackTests.VehicleModelsHaveTheReplaySize` | integration | pass (Unity, Windows 11) |
| FR-21 | Unity: `ReplayPlaybackTests.SignalStatesAreReadableWithoutColour` | unit | pass (Unity, Windows 11) |
| FR-22 | Unity: `ReplayPlaybackTests.VehiclesEnterTheJunctionOnlyOnTheirLinksGreenOrYellow` | integration | pass (Unity, Windows 11) |
| FR-23 | Unity: `ReplayPlaybackTests.EveryInterfaceActionHasItsOwnKey` | unit | pass (Unity, Windows 11); tests the key map only — physical key presses are not automated (PR #24 "Not verified") |
| FR-23 | Unity: `ReplayPlaybackTests.EventNavigationVisitsEveryEvent` | integration | pass (Unity, Windows 11) |
| FR-23 | Verified by: Demonstration — open `unity/`, press Play, use the controls in `unity/README.md` "Controls" (key presses, time line drag, demo list, camera modes) | manual | manual |
| FR-24 | Verified by: Demonstration — `python rl/analysis/test_ambulance_final.py` (all PASS, `V3_TESTS.md`); FINAL_AUDIT ITEM 5, 3/3 coincidence scenarios PASS | integration | manual |
| FR-25 | `tests/test_legacy_env_script.py::test_test_h_script_exits_zero` | integration | pass; xfail-on-win32 |
| FR-25 | `rl/test_h.py::test_a2_zone_pressure_unit` | integration (SUMO, smoke) | pass (smoke); xfail-on-win32 |
| FR-25 | `rl/test_h.py::test_a4_regression` | integration (SUMO, smoke) | pass (smoke); xfail-on-win32 |
| FR-25 | `rl/test_h.py::test_b3_obs_layout` | integration (SUMO, smoke) | pass (smoke) |
| FR-25 | `rl/test_h.py::test_c4_masking` | integration (SUMO, smoke) | pass (smoke); xfail-on-win32 |
| FR-25 | `rl/test_h.py::test_d1_transitions` | integration (SUMO, smoke) | pass (smoke); xfail-on-win32 |
| FR-25 | `rl/test_h.py::test_d2_queue_visibility` | integration (SUMO, smoke) | pass (smoke); xfail-on-win32 |
| NFR-01 | `tests/test_e2e_realplan.py::test_realplan_episode_reproduces_committed_demo` | end-to-end | pass (macOS); skip without SUMO |
| NFR-01 | `tests/test_e2e_golden.py::test_golden_regression_end_to_end` | end-to-end | pass (macOS); skip without SUMO |
| NFR-02 | `tests/test_e2e_golden.py::test_golden_regression_end_to_end` | end-to-end | pass (macOS); skip without SUMO |
| NFR-02 | `tests/test_portability.py::test_recorder_manifest_paths_are_posix` | integration | pass (macOS); skip without SUMO |
| NFR-02 | Verified by: Demonstration — Kaggle platform check: golden, 20 verification and 112 tuning episodes byte-identical to the Mac (`PREREGISTRATION.md` Amendment 3); Windows 11 golden PASS reported in the PR #16 review (`SETUP.md` §4). Windows 11 (PR #20 review, Abdullah): Python 3.12.10 venv from `rl/requirements-lock.txt`, `eclipse-sumo==1.27.1` from pip with `SUMO_HOME=<venv>/Lib/site-packages/sumo`, `core.autocrlf=true`: first run 186 passed, 2 failed, 1 skipped, 6 xfailed (both `test_e2e_realplan.py` cases failed: SUMO started from `PATH`, CRLF in a hashed add-file and in the generated demand file, backslashes in two manifest paths); **re-run after the portability fixes ([PR #20 review comment](https://github.com/altugikiz/blinding-lights/pull/20#issuecomment-7656545723)): `python -m pytest -q` 191 passed, 0 failed, 1 skipped, 6 xfailed** — both `test_e2e_realplan.py` cases and the 3 `test_portability.py` tests pass, with only `SUMO_HOME` set (SUMO not on `PATH`) | end-to-end | manual |
| NFR-03 | Verified by: Demonstration — determinism and kill-and-resume rows of `PHASE_B_TESTS.md` / `PHASE_B_V2_TESTS.md`; `rl/cloud/KAGGLE_DETERMINISM.md` | integration | manual |
| NFR-04 | `tests/test_e2e_realplan.py::test_realplan_episode_reproduces_committed_demo` | end-to-end | pass (macOS); skip without SUMO |
| NFR-04 | `rl/real_plan_study/phase_c/test_phase_c.py::test_frozen_jobs_hash_matches_file` | unit | pass |
| NFR-04 | `rl/real_plan_study/phase_c/test_phase_c.py::test_make_jobs_reproduces_frozen_file` | integration | skip (needs `$KAGGLE_RUNS`); pass with it |
| NFR-04 | `rl/real_plan_study/v3/test_analyze_v3.py::test_a_phase_c_outputs_reproduced_byte_for_byte` | integration | pass |
| NFR-04 | `rl/real_plan_study/v3/test_analyze_v3.py::test_a_phase_c_selection_reproduced_by_reused_rule` | integration | pass |
| NFR-04 | `rl/real_plan_study/v3/test_v3_jobs.py::test_frozen_hash_matches_file` | unit | pass |
| NFR-04 | `rl/real_plan_study/v3/test_v3_jobs.py::test_make_jobs_reproduces_frozen_file` | integration | pass |
| NFR-04 | `rl/real_plan_study/v3/test_v3_jobs.py::test_references_hashed` | unit | pass |
| NFR-05 | `rl/real_plan_study/phase_c/test_phase_c.py::test_frozen_jobs_hash_matches_file` | unit | pass |
| NFR-05 | `rl/real_plan_study/v3/test_v3_jobs.py::test_frozen_hash_matches_file` | unit | pass |
| NFR-05 | `tests/test_portability.py::test_recorder_hashed_inputs_are_not_eol_converted` | unit | pass |
| NFR-05 | `tests/test_portability.py::test_demand_generator_writes_lf_only` | unit | pass |
| NFR-05 | `tests/test_portability.py::test_recorder_manifest_paths_are_posix` | integration | pass (macOS); skip without SUMO |
| NFR-05 | `tests/test_replay_validation.py::test_replay_folder_is_valid` | integration | pass |
| NFR-05 | Unity: `ReplayPlaybackTests.ReplayIsIntactAndEveryVehicleLaneExists` | integration | pass (Unity, Windows 11) |
| NFR-05 | Verified by: Inspection — `.gitattributes` (`-text` on every path with a recorded sha256) | — | manual |
| NFR-06 | Verified by: Demonstration — golden + pytest under `LC_ALL=tr_TR.ISO8859-9` on macOS; golden on Windows cp1254 (`SETUP.md` §4, PR #16); Windows 11 (PR #20 review, Abdullah): Python 3.12.10 venv from `rl/requirements-lock.txt`, `eclipse-sumo==1.27.1` from pip with `SUMO_HOME=<venv>/Lib/site-packages/sumo`, `core.autocrlf=true`: full pytest suite first 186 passed, 2 failed (real-plan e2e, not encoding-related), 1 skipped, 6 xfailed; re-run after the portability fixes ([PR #20 review comment](https://github.com/altugikiz/blinding-lights/pull/20#issuecomment-7656545723)): 191 passed, 0 failed, 1 skipped, 6 xfailed — the locale of the PR #20 runs is not stated in the review | end-to-end | manual |
| NFR-07 | Verified by: Inspection — `SETUP.md` §3 "Windows: long paths" (option 2, short clone path `C:\bl` with long paths disabled, was run on Windows 11 in the PR #16 re-test; option 1 not tested). Evidence: Windows 11 (PR #20 review, Abdullah): Python 3.12.10 venv from `rl/requirements-lock.txt`, `eclipse-sumo==1.27.1` from pip with `SUMO_HOME=<venv>/Lib/site-packages/sumo`, `core.autocrlf=true` — installation per `SETUP.md` Option A succeeded (`pip check` OK) and the suite ran (re-run after the portability fixes, [PR #20 review comment](https://github.com/altugikiz/blinding-lights/pull/20#issuecomment-7656545723): 191 passed, 0 failed, 1 skipped, 6 xfailed); which long-path workaround that machine used is not stated in the PR #20 review | — | manual |
| NFR-08 | Verified by: Inspection — `rl/requirements-lock.txt`, `docs/GLOSSARY.md`, `COMPUTE_ESTIMATE.md` §1 (GPU not used); `unity/ProjectSettings/ProjectVersion.txt` (6000.3.9f1); Unity Student licence confirmed by Abdullah (`unity license list` on Windows 11, PR #20 review, valid until 2027-01-28) | — | manual |
| NFR-09 | Verified by: Analysis — `COMPUTE_ESTIMATE.md` §1 measurements; `rl/cloud/README.md` 12 h budget rule | — | manual |
| NFR-10 | Verified by: Inspection — `CLAUDE.md` rules; PROVISIONAL headers in route files and results | — | manual |

## 5. End-to-end test scenarios

1. **Main study (primary) — `tests/test_e2e_realplan.py::test_realplan_episode_reproduces_committed_demo`**,
   two cases, `[replica]` and `[v3_eps_5107]`. For each committed real-plan demo
   (`replay/demo/realplan_replica-3-20_main2x_20011_0809`, `replay/demo/realplan_v3eps5107_main2x_20011_0809`)
   it reads label, scenario, density, seed and window from the folder's `manifest.json` and runs
   `python replay/record_realplan.py` into pytest's tmp_path. The chain: frozen `jobs_v3.json` unit and
   seed check → model sha256 check (RL) → demand generation → one SUMO episode on `sumo/v2s/` with the
   main real-plan program, driven by the study's own episode code (`v3_episode.run_spec`, as the Kaggle
   runner) → live metrics and the study's per-second signal checks (conflicting green, G→r without
   yellow, r→y) → replay export with its built-in validation (Y3+AR3 transitions, stored comparison).
   The test asserts:
   - exit code 0 and `validate_replay.py` VALID for the produced folder;
   - no `stored_comparison` mismatch, and every field with a stored value is `match` (5 fields have no
     stored column and are `not_available`: notclear ×2, phase_switches, ambulance ×2);
   - metrics equal to the committed demo within its stored_comparison tolerances (± 0.005 s for delays,
     exact for counts): replica 24.21 s / 2.57 s / 944 of 966, v3_eps_5107 50.22 s / 4.17 s / 937 of 966;
   - `events.csv` and `metrics.json` byte-identical to the committed files, and the decompressed
     `vehicles.csv.gz` / `signals.csv.gz` byte-identical; `manifest.json` equal except the recording
     commit and the `.gz` sha256 values (gzip stores the write time in its header);
   - every green within its min/max green (P1–P4 from the plan; PT 8–30 s is a documented assumption,
     not from the plan, `PREREGISTRATION.md` §2).
   Runtime on the reference Mac: 20.0 s (replica) and 27.3 s (v3_eps_5107). Skipped if SUMO is not
   installed. Limit: one (seed, window) at 2x in the main scenario; the sensitivity scenario, 1x/3x and the
   fixed-time and MP+pTSP baselines have no end-to-end test.
2. **Legacy network (second) — `tests/test_e2e_golden.py::test_golden_regression_end_to_end`**. It runs
   the existing entry point `python rl/evaluation.py`: T3 tram routes from the timetable, one SUMO episode
   with the actuated(y3+skip) controller (1x, seed 42, 08:00–09:00, `sumo/osm.net.xml.gz`), arrivals from
   tripinfo, junction-zone delays, comparison with `GOLDEN`. It asserts exit code 0, `GOLDEN: PASS` and
   821 / 20.65 / 8.73 within tolerance, and that `GOLDEN` still holds those values. This is the platform
   gate of `PREREGISTRATION.md` §10. Skipped if SUMO is not installed.
3. **Analysis pipeline — `rl/real_plan_study/v3/test_analyze_v3.py::test_end_to_end_no_candidate` and
   `::test_end_to_end_with_candidates`**: the v3 analysis from a complete synthetic runner output layout
   to its result files. Synthetic data only; no simulation.

## 6. Requirements without a complete automated test

| ID | What is not automated | How it is verified instead |
|---|---|---|
| FR-03, FR-04, FR-05 | live checks are automated for one main-scenario 2x episode per controller (replica, v3) only | `VERIFICATION.md` §B: every controller × scenario × 1x/3x (Demonstration) |
| FR-07 | replica sequence, skipping and PT insertion are exercised only through the one end-to-end episode (no unit test) | Demonstration: `VERIFICATION.md` §B, baseline invariance in `PHASE_B_V2_TESTS.md` |
| FR-08 | fixed-time and MP+pTSP baselines (no automated test) | Demonstration: `VERIFICATION.md` §B; `V3_TESTS.md` (d) baselines byte-identical |
| FR-10 | v2 observation and reward are exercised only through the v3 end-to-end episode | Demonstration: `rp_v2_tests.py` (`PHASE_B_V2_TESTS.md`) |
| FR-21, FR-22, FR-23 | Unity tests run only in the Unity editor, not in pytest | Unity Test Runner: pass — 175/175 on 28 demo replays, Unity 6000.3.9f1, batchmode, Windows 11 (PR #29); earlier runs 147/147 in the Editor (2026-12-13, `unity/README.md` "Tests", PR #24), 142/142 batchmode (PR #20 review) and 132/132 with 26 folders |
| FR-23 | physical key presses, time line drag, demo list and camera modes (the key map, event navigation and speed steps are tested) | Demonstration: open the project and use the controls (`unity/README.md`); PR #24 "Not verified": key presses not automated, actions run in Play mode |
| FR-24 (Legacy) | ambulance rule | Demonstration: `rl/analysis/test_ambulance_final.py`; FINAL_AUDIT ITEM 5 (3/3 coincidence scenarios PASS) |
| NFR-02 | runs on platforms other than macOS | Demonstration: Kaggle platform check (golden, verification and tuning episodes byte-identical, Amendment 3); Windows golden PASS reported in the PR #16 review; full pytest suite on Windows 11 in the PR #20 review: first 186 passed, 2 failed (real-plan end-to-end test), 1 skipped, 6 xfailed; re-run after the portability fixes 191 passed, 0 failed, 1 skipped, 6 xfailed (both real-plan end-to-end cases pass) |
| NFR-03 | training determinism | Demonstration: `PHASE_B_TESTS.md`, `PHASE_B_V2_TESTS.md`, `KAGGLE_DETERMINISM.md` |
| NFR-06 | non-UTF-8 locale | Demonstration: golden and pytest under `LC_ALL=tr_TR.ISO8859-9` on macOS (`SETUP.md` §4); golden on a cp1254 Windows (PR #16); full pytest suite on Windows 11 in the PR #20 review (locale not stated; re-run after the portability fixes: 191 passed, 0 failed, 1 skipped, 6 xfailed) |
| NFR-07, NFR-10 | documentation properties | Inspection |
| NFR-08 | tooling cost | Inspection; Unity editor 6000.3.9f1 under a Unity Student licence (confirmed by Abdullah, PR #20 review) |
| NFR-09 | compute budget | Analysis: `COMPUTE_ESTIMATE.md` |

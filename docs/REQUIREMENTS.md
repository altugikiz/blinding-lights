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

| ID | Requirement | Source | Verification |
|---|---|---|---|
| FR-01 | The system shall simulate the Meltem Bulvarı × Baha Sürelsan Caddesi junction with the T3 tram in SUMO 1.27.1 on the junction-only network `sumo/v2s/osm.net.xml.gz` (car speed limits corrected to 50 km/h), the network of the final reference configuration and of the real-plan study. | `CLAUDE.md` "Current state" (valid environment `sumo/v2s/`); `replay/CONTRACT.md` "Final reference configuration recorded"; `README.md` "Target Intersection" | Test |
| FR-02 | The system shall provide the municipal signal plan as two SUMO programs, main `real_plan_uturn_sens` and sensitivity `real_plan` (`sumo/v2s/tls_real_plan*.add.xml`), with the green phases P1 (links 15–18), P2 (4–8), P3 (11–13), P4 (0–2) (+ one U-turn link each in the main scenario) and PT (links 4–7, 10, 15–17, 20), and no conflicting pair of moving links in any phase or transition state. | `PREREGISTRATION.md` §2; `sumo/data/real_signal_plan/README.md`; `VERIFICATION.md` §A | Demonstration |
| FR-03 | Every green of P1–P4 shall last at least 8 s and at most its maximum (P1 55 / P2 45 / P3 30 / P4 30 s). Decisions shall happen only in green: first at second 8, then every 5 s, with the last step shortened so that a green ends exactly at its maximum. | `PREREGISTRATION.md` §2 (table, "Decision schedule"); `sumo/v2s/real_plan_limits.json`; `rl/real_plan_study/rp_config.py` | Test, Demonstration |
| FR-04 | Every change of green phase shall run yellow 3 s, then all-red 3 s, with no decision during the transition; links green in both phases stay green. | `PREREGISTRATION.md` §2, §4a D11; `replay/CONTRACT.md` "Built-in validation" 2 | Test, Demonstration |
| FR-05 | A tram shall count as detected only within 100 m of the stop line on either tram approach lane. PT shall be available only while a tram is detected, last at least 8 s, end when no tram is detected and never exceed 30 s; if PT ended at the 30 s cap with a tram still detected, PT stays unavailable until another phase has been served. | `PREREGISTRATION.md` §2, §3, §4a D2 | Test, Demonstration |
| FR-06 | A tram within 12 m of its stop line, stopped, with at least 60 s accumulated wait shall force PT at the next decision (the only valid action), with precedence over every other rule including the v3 forced-green extension. | `PREREGISTRATION.md` §3 "Common tram backstop"; Amendment 5.2 "Precedence" | Test |
| FR-07 | The municipal replica baseline shall run P1→P2→P3→P4 cyclically, skip a phase with no vehicle in its 200 m zone, extend a green at each decision point only if a vehicle crossed one of the phase's virtual detectors at d_det within the last g_p seconds (max green absolute), insert PT on tram detection after the 8 s minimum and then return to the interrupted phase. The frozen parameters are g_p = 3 s, d_det = 20 m. | `PREREGISTRATION.md` §4b, §6; `frozen_baselines.yaml` | Test, Demonstration |
| FR-08 | The system shall provide the fixed-time baseline (P1 55 / P2 45 / P3 30 / P4 30 s, P1→P4, no skipping, PT inserted on detection) and the adapted MP+pTSP baseline (Max-Pressure in headlink mode over the 4 vehicle phases, argmax over valid phases, proactive PT with D = 100 m, frozen mode `headlink`). | `PREREGISTRATION.md` §4c, §4d, §6; `frozen_baselines.yaml` | Demonstration |
| FR-09 | The max-red rule (a phase overdue beyond R_p = 159 / 169 / 184 / 184 s with demand is forced next) shall be enforced for RL only; for baselines it runs in shadow mode and never changes their actions. | `PREREGISTRATION.md` Amendment 4 B/J; Amendment 5.2 ("Baselines are byte-identical") | Test, Demonstration |
| FR-10 | The v2 RL controller shall be a masked DQN with Discrete(5) actions {P1, P2, P3, P4, PT}, a 31-feature observation, the action mask of §4a D2, the reward r = (−in − backlog − 29·n_tram)/σ_v2 with σ_v2 = 12.9444, and 200 000 training steps; exploration draws only valid actions. | `PREREGISTRATION.md` §4a, Amendment 4; `V3_PLAN.md` §5.2 "Everything else identical to v2"; `rl/results/real_plan_study/sigma_v2.json` | Test, Demonstration |
| FR-11 | The v3 RL controller (`forced_green="actuated"`) shall extend a green started by an enforced max-red restriction with the replica's extension test (g_p = 3 s, d_det = 20 m), mask every action except hold during an extension, and return to the ordinary v2 mask at gap-out or max green; flag off shall equal v2. v3 training uses seeds 5101–5116, arm eps, 200 000 steps. | `V3_PLAN.md` §5.2–5.3 (= `PREREGISTRATION.md` Amendment 5) | Test |
| FR-12 | Seed sets shall be disjoint and enforced in code: validation 101/102; Phase C evaluation 10001–10020 and v3 evaluation 20001–20020, accepted only from the frozen job lists and never in a dry run; Phase C evaluation seeds are never accepted by the v3 code. | `PREREGISTRATION.md` §7; Amendment 5.4; `V3_PLAN.md` Addendum 1 | Test |
| FR-13 | The Phase C and v3 job lists (`jobs.json`, `jobs_v3.json`) shall be frozen by sha256; a tampered list is refused; the generators reproduce them byte for byte; the Kaggle runners refuse invalid command lines. | `PREREGISTRATION.md` Amendment 4–5; `V3_PLAN.md` Addendum 1; `rl/cloud/README.md` | Test |
| FR-14 | The evaluation shall measure car delay as junction-zone control delay E3 (200 m zone) and tram delay with the same tracker, with arrivals taken only from the SUMO tripinfo file. | `PREREGISTRATION.md` §8; `CLAUDE.md` "Metric policy"; `rl/evaluation.py` header | Test |
| FR-15 | An episode shall count as gridlocked iff arrived cars < 0.9 × scheduled cars, where scheduled = the `<vehicle>` count of the episode's demand file (Definition A). | `PREREGISTRATION.md` §8; `replay/CONTRACT.md` `metrics.json`; `replay/SCHEDULED_COUNT_AUDIT.md` | Test |
| FR-16 | RL candidate selection shall keep only eligible models (not collapsed, 0 validation gridlocks, 0 collisions/teleports), keep the non-dominated ones against eligible RL and the tuned baselines, cut to at most 3 by validation car delay, and flag alternation-like and collapsed models. | `PREREGISTRATION.md` §4a "Eligibility and candidate selection", D10 | Test |
| FR-17 | The analysis shall test "X dominates Y" as C1 ∧ C2 ∧ C3 (paired car-delay CI upper < +0.5 s, paired tram-delay CI upper < 0, gridlocks X ≤ Y) with paired t intervals at level 1 − 0.05/k, report Clopper–Pearson 95 % intervals, seed robustness and the failure criteria of §11. | `PREREGISTRATION.md` §8, §9, §11 | Test |
| FR-18 | The v3 analysis shall stop and write nothing if its input is incomplete or inconsistent (missing, duplicate or extra unit, wrong episode count, Phase C or unlisted seed, wrong jobs sha256, tampered file, dry-run output, baseline rows different from Phase C). | `V3_PLAN.md` Addendum 2; `rl/real_plan_study/v3/test_analyze_v3.py` docstring | Test |
| FR-19 | The replay export shall write one folder per episode as specified by replay contract v1.1 (`manifest.json`, `vehicles.csv.gz`, `signals.csv.gz`, `events.csv`, `metrics.json`), valid against the JSON Schemas, with manifest sha256 values that match, signals every 1 s, a 21-character state string and only lanes that exist in `network.json`. | `replay/CONTRACT.md` (v1.1); `replay/validate_replay.py` | Test |
| FR-20 | Every `metrics.json` field shall be collected live in the recorded episode; the `stored_comparison` block compares it with the stored study CSV, and any mismatch fails the export. | `replay/CONTRACT.md` `metrics.json` (rules A1, A2) | Test |
| FR-21 | The Unity viewer shall load `replay/network/` and a replay folder, map SUMO coordinates to Unity (`unity_x = x − origin_x`, `unity_z = y − origin_y`), draw lanes, vehicles and one signal head per link showing that link's state character, move vehicles continuously along their lane shapes with headings that follow the motion, and mark a replay whose sha256 check fails as FAILED. | `replay/CONTRACT.md` "Coordinate system"; `unity/README.md` "What is shown", "How the contract is applied" | Test |
| FR-22 | In played-back replays a vehicle shall enter a link's junction lane only while that link shows `G`, `g` or `y`. | `unity/README.md` "Tests" (junction entries) | Test |
| FR-23 | The Unity viewer shall offer play/pause, speeds 1x/5x/20x/60x, a time slider, a demo chooser listing every folder under `replay/demo/` with a `manifest.json`, and watch and free-fly camera modes. | `unity/README.md` "Load a demo", "Controls" | Demonstration |
| FR-24 | The ambulance priority rule (`rl/ambulance_rule.py`, action mode) shall override the controller's action with the ambulance's protected-green phase without ever writing the TLS directly, for V3bD_w30_mg60_s0 and MP+pTSP mg60 D100; a tram request is postponed while an ambulance is served. | `CLAUDE.md` "Ambulance priority rule re-evaluated in the final reference config"; `PROTOCOL_AMBULANCE_FINAL.md` | Demonstration |
| FR-25 | The legacy single-junction environment (`rl/tls_env.py`, network `sumo/osm.*`) shall run yellow 3 s at every transition with no G→r without yellow, respect min green 10 s and max green through its action masks, and compute zone pressure equal to sumo-rl's pressure at zone 0 m. | `rl/test_h.py` docstring (A2, C4, D1); `rl/tls_env.py` | Demonstration |

## 2. Non-functional requirements

| ID | Requirement | Source | Verification |
|---|---|---|---|
| NFR-01 | Simulation and evaluation shall be deterministic: the golden regression (actuated(y3+skip), 1x, seed 42, 08:00–09:00, with trams) shall give arrived 821 (± 0), tram_delay_mean 20.65 s (± 0.05) and e3_mean 8.73 s (± 0.05), and evaluation entry points stop if it fails. | `rl/evaluation.py` `GOLDEN`, `golden_check`; `SETUP.md` §4 | Test |
| NFR-02 | Before results from a platform are used, that platform shall reproduce the golden regression; simulation and baseline episodes shall be identical across the platforms used (macOS arm64 reference, Kaggle Linux x86_64; Windows checked for the golden run). | `PREREGISTRATION.md` §10, Amendment 3; `SETUP.md` §4; `rl/cloud/README.md` (platform check) | Test, Demonstration |
| NFR-03 | RL training shall be deterministic on one platform (same seed → identical logs and policy hashes, also after kill-and-resume); all models of a study come from one platform, because Mac and Kaggle training differ at float level. | `PREREGISTRATION.md` Amendment 3; `rl/cloud/KAGGLE_DETERMINISM.md`; `PHASE_B_TESTS.md` | Demonstration |
| NFR-04 | Frozen artifacts shall be reproducible byte for byte: frozen job lists and reference files match their recorded sha256, and the analysis code reproduces the committed Phase C outputs and selection. | `PREREGISTRATION.md` Amendment 4–5; `V3_PLAN.md` Addenda 1–3 | Test |
| NFR-05 | Files whose sha256 is recorded shall be stored byte-exact (no line-ending conversion on checkout, e.g. `core.autocrlf=true` on Windows). | `.gitattributes`; `SETUP.md` §1; `replay/CONTRACT.md` changelog 1.1 | Test, Inspection |
| NFR-06 | Text I/O used by the golden run, the replay exporters and the tests shall be UTF-8 regardless of the OS locale (e.g. cp1254 on a Turkish Windows). | `SETUP.md` §4 "Windows: non-UTF-8 locale" | Demonstration |
| NFR-07 | Installation on Windows shall be possible despite the 260-character path limit (long paths enabled, or a short clone path such as `C:\bl`). | `SETUP.md` §3 "Windows: long paths" | Inspection |
| NFR-08 | Simulation, training and evaluation shall need only free tooling: SUMO (open source), Python packages from `rl/requirements-lock.txt`, CPU only (no GPU), and Kaggle's free CPU notebooks for the cloud runs. | `docs/GLOSSARY.md` (SUMO, Kaggle); `COMPUTE_ESTIMATE.md` §1 (GPU not used); `rl/requirements-lock.txt` | Inspection |
| NFR-09 | The study shall fit its compute budget: measured evaluation episode 9.1 s single process (12.2–23.0 s with 8 in parallel), peak memory 326 MB, RL training median 66.0 min per 200 000-step run (Mac); a Kaggle runner starts a run only if it fits the 12 h session with a margin. | `COMPUTE_ESTIMATE.md` §1; `rl/cloud/README.md` (12 h budget rule) | Analysis |
| NFR-10 | Every real-world value shall carry its source, retrieval date and verification status, missing values stay null, and results that depend on synthetic or nominal inputs are labelled PROVISIONAL (3x is the "3x demand stress test"). | `CLAUDE.md` "Data provenance rule", "Demand provenance" | Inspection |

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
| `rl/test_h.py` | 6 | legacy environment on `sumo/osm.*` with SUMO: A2 zone pressure, A4 DQN run, B3 observation layout, C4 masks, D1 1 s transitions, D2 queue visibility. **The functions contain no `assert`**: they print PASS/FAIL and return a bool that pytest ignores, so under pytest they only show that the code runs without an exception (smoke). The real check is `python rl/test_h.py`, whose exit code is the number of failed checks. A4 and D2 always return True. Five are `xfail` on Windows (SETUP.md "Known issue (Windows)") | integration (smoke) |
| `tests/test_e2e_golden.py` | 1 | golden regression through `python rl/evaluation.py`; skipped if SUMO is not installed | end-to-end |
| `tests/test_replay_validation.py` | 115 (4 functions × 28 replay folders + 1 function × the 2 real-plan folders + 1) | `replay/validate_replay.py` on every demo replay, no `stored_comparison` mismatch, gridlock = Definition A, yellow 3 s + all-red 3 s at every transition, real-plan greens within plan limits; recorded data only, no SUMO | integration |
| `tests/test_traceability.py` | 5 | this document against the collected markers and the Unity test file | unit |

### 3.2 Standalone test scripts (not pytest; run with `python`, they print PASS/FAIL)

| Script | What it verifies | Type | Recorded result |
|---|---|---|---|
| `rl/test_h.py` (as a script) | see above | integration | 2026-12-12, macOS: exit 0, every printed check PASS |
| `rl/test_tram_routes.py` | generated T3 Meltem times match the timetable (± 10 s) | unit | PASS (`V3_TESTS.md` "Existing test suite"; re-run 2026-12-12: PASS) |
| `rl/test_v2_mask.py` | the legacy V2 tram-service mask forces only phase 1 after T_max = 60 s | unit | ALL PASSED (same; re-run 2026-12-12: 6/6) |
| `rl/analysis/test_{all_red,green_only,tram_weight,mp_tsp,mp_ptsp,ambulance_final,event_log}.py` | per-study checks of the final configuration (all-red, green_only, tram weight, MP+TSP, MP+pTSP, ambulance rule, event log) with SUMO on validation/training seeds | integration | all PASS (`V3_TESTS.md` "Existing test suite", 2026-12-09) |
| `rl/analysis/{study_d_test,allred_b_test,allred_c_test}.py` | aggregation scripts that rebuild committed result CSVs; not tests | — | not re-run (`V3_TESTS.md`) |
| `rl/real_plan_study/rp_verify.py` | real-plan implementation: static conflict check of both programs, per-second runtime checks of every controller | integration | every check PASS (`VERIFICATION.md`) |
| `rl/real_plan_study/rp_v2_tests.py` | v2 design: σ_v2, max-red scheduler unit tests (22), baseline invariance, determinism, kill-and-resume | unit + integration | all applicable PASS (`PHASE_B_V2_TESTS.md`) |
| `rl/real_plan_study/rp_phase_b_tests.py` | training arms: shape, ε schedule, determinism, kill-and-resume | integration | PASS after the resume fix (`PHASE_B_TESTS.md`) |
| `rl/real_plan_study/v3/v3_tests.py` | v3 tests (a)–(e) with SUMO and training | integration | all PASS (`V3_TESTS.md`) |
| `replay/validate_replay.py` | one replay folder against the contract (also run by `tests/test_replay_validation.py`) | integration | 28/28 VALID (2026-12-12) |
| `rl/evaluation.py` | golden regression (also run by `tests/test_e2e_golden.py`) | end-to-end | GOLDEN: PASS |

### 3.3 Unity EditMode tests

`unity/Assets/Tests/EditMode/ReplayPlaybackTests.cs` (one class, `ReplayPlaybackTests`, Unity Test
Framework 1.6.0). 2 plain tests + 5 tests run once per replay folder under `replay/demo/`. The
recorded run (2026-12-11, 26 demo folders) was **132 / 132 passed** (2 + 5 × 26; `unity/README.md`
"Tests"). `replay/demo/` now holds 28 folders (the two real-plan replays were added after that
run), so the runner generates 2 + 5 × 28 = 142 cases; they have not been run since. Run: Window →
General → Test Runner → EditMode, or `Unity -batchmode -projectPath unity -runTests -testPlatform
EditMode`. All are integration tests (they load the real network and replay files and the scene).

| Test | Cases | What it verifies |
|---|---|---|
| `DemoFolderIsNotEmpty` | 1 | at least one replay folder exists |
| `SceneNetworkMatchesNetworkJsonAndHeadsShowTheirOwnLink` | 1 | scene network = `network.json` (`net_sha256`, 92 lines, 21 heads); each head at its stop line shows its own link's character |
| `ReplayIsIntactAndEveryVehicleLaneExists` | 1 per folder | manifest sha256, every vehicle lane in `network.json`, state length 21 |
| `VehiclesEnterTheJunctionOnlyOnTheirLinksGreenOrYellow` | 1 per folder | junction entries only on `G`/`g`/`y` |
| `InterpolatedPathIsContinuousAndStaysOnTheLane` | 1 per folder | drawn front point never jumps and stays on the lane path |
| `BoxHeadingFollowsTheDirectionOfMotion` | 1 per folder | box heading follows the motion |
| `PassengerBoxesStayOnTheRoad` | 1 per folder | passenger boxes within half a lane width of their lane |

## 4. Traceability matrix

One row per (requirement, test). Status: *pass* = passed in the run of 2026-12-12 on macOS;
*pass (smoke)* = runs without an exception under pytest, no assertion (see §3.1);
*xfail-on-win32* = expected to fail on Windows only; *skip* = skipped unless its precondition holds;
*manual* = not part of the pytest run (Unity Test Runner, a standalone harness, or reading a file).

| Requirement | Test / verification | Type | Status |
|---|---|---|---|
| FR-01 | `tests/test_replay_validation.py::test_replay_folder_is_valid` | integration | pass |
| FR-01 | Unity: `ReplayPlaybackTests.SceneNetworkMatchesNetworkJsonAndHeadsShowTheirOwnLink` | integration | manual |
| FR-01 | Unity: `ReplayPlaybackTests.ReplayIsIntactAndEveryVehicleLaneExists` | integration | manual |
| FR-02 | Verified by: Demonstration — `rl/real_plan_study/rp_verify.py` static check: 45 states per program, 0 states with a conflicting moving pair, 0 transition issues (`VERIFICATION.md` §A) | integration | manual |
| FR-03 | `rl/real_plan_study/v3/test_v3.py::test_extension_past_min_green_then_gap_out` | unit | pass |
| FR-03 | `rl/real_plan_study/v3/test_v3.py::test_extension_stops_exactly_at_max_green` | unit | pass |
| FR-03 | `tests/test_replay_validation.py::test_realplan_green_durations_within_plan_limits` | integration | pass |
| FR-03 | Verified by: Demonstration — `rp_verify.py` runtime check, every controller × scenario × 1x/3x: 0 min/max-green violations (`VERIFICATION.md` §B) | integration | manual |
| FR-04 | `tests/test_replay_validation.py::test_every_transition_is_yellow_3s_then_allred_3s` | integration | pass |
| FR-04 | Verified by: Demonstration — `rp_verify.py`: 0 G→r without yellow, 0 r→y, 0 per-link transition issues (`VERIFICATION.md` §A, §B); `replay/record_realplan.py` export fails on any transition other than Y3+AR3 | integration | manual |
| FR-05 | `tests/test_replay_validation.py::test_realplan_green_durations_within_plan_limits` | integration | pass |
| FR-05 | Verified by: Demonstration — `rp_verify.py`: 0 PT starts without detection, 0 max-green violations (`VERIFICATION.md` §B) | integration | manual |
| FR-06 | `rl/real_plan_study/v3/test_v3.py::test_tram_force_has_precedence_and_ends_forced_green` | unit | pass |
| FR-07 | `rl/real_plan_study/v3/test_v3.py::test_replica_parameters_are_the_frozen_ones` | unit | pass |
| FR-07 | `rl/real_plan_study/v3/test_v3.py::test_extension_past_min_green_then_gap_out` | unit | pass |
| FR-07 | `rl/real_plan_study/v3/test_v3.py::test_no_extension_when_no_detector_demand` | unit | pass |
| FR-07 | Verified by: Demonstration — `rp_verify.py` replica episodes (`VERIFICATION.md` §B); baseline invariance 112/112 (`PHASE_B_V2_TESTS.md`) | integration | manual |
| FR-08 | Verified by: Demonstration — `rp_verify.py` fixed-time and MP+pTSP episodes (`VERIFICATION.md` §B); baselines byte-identical in v3 (`V3_TESTS.md` (d)) | integration | manual |
| FR-09 | `rl/real_plan_study/v3/test_v3.py::test_extension_past_min_green_then_gap_out` | unit | pass |
| FR-09 | `rl/real_plan_study/v3/test_v3.py::test_inert_without_enforcement` | unit | pass |
| FR-09 | `rl/real_plan_study/v3/test_v3.py::test_other_overdue_phase_is_deferred_during_extension` | unit | pass |
| FR-09 | Verified by: Demonstration — `rp_v2_tests.py unit`, 22/22 incl. R = 159/169/184/184 and shadow mode (`PHASE_B_V2_TESTS.md`) | unit | manual |
| FR-10 | `rl/real_plan_study/v3/test_v3.py::test_flag_off_is_the_v2_mask` | unit | pass |
| FR-10 | `rl/real_plan_study/v3/test_v3.py::test_masked_dqn_exploration_draws_only_the_forced_hold` | unit | pass |
| FR-10 | `rl/real_plan_study/v3/test_v3_jobs.py::test_v2_models_are_the_phase_c_ones` | unit | pass |
| FR-10 | Verified by: Demonstration — `rp_v2_tests.py`: σ_v2 = 12.9444, 0 invalid greedy actions with the exact mask (`PHASE_B_V2_TESTS.md`) | integration | manual |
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
| FR-14 | `tests/test_e2e_golden.py::test_golden_regression_end_to_end` | end-to-end | pass (macOS); skip without SUMO |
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
| FR-19 | `tests/test_replay_validation.py::test_demo_folders_exist` | integration | pass |
| FR-19 | `tests/test_replay_validation.py::test_replay_folder_is_valid` | integration | pass |
| FR-19 | Unity: `ReplayPlaybackTests.DemoFolderIsNotEmpty` | integration | manual |
| FR-19 | Unity: `ReplayPlaybackTests.ReplayIsIntactAndEveryVehicleLaneExists` | integration | manual |
| FR-20 | `tests/test_replay_validation.py::test_stored_comparison_has_no_mismatch` | integration | pass |
| FR-21 | Unity: `ReplayPlaybackTests.SceneNetworkMatchesNetworkJsonAndHeadsShowTheirOwnLink` | integration | manual |
| FR-21 | Unity: `ReplayPlaybackTests.InterpolatedPathIsContinuousAndStaysOnTheLane` | integration | manual |
| FR-21 | Unity: `ReplayPlaybackTests.BoxHeadingFollowsTheDirectionOfMotion` | integration | manual |
| FR-21 | Unity: `ReplayPlaybackTests.PassengerBoxesStayOnTheRoad` | integration | manual |
| FR-21 | Unity: `ReplayPlaybackTests.ReplayIsIntactAndEveryVehicleLaneExists` | integration | manual |
| FR-22 | Unity: `ReplayPlaybackTests.VehiclesEnterTheJunctionOnlyOnTheirLinksGreenOrYellow` | integration | manual |
| FR-23 | Verified by: Demonstration — open `unity/`, press Play, use the controls in `unity/README.md` "Controls" | manual | manual |
| FR-24 | Verified by: Demonstration — `python rl/analysis/test_ambulance_final.py` (all PASS, `V3_TESTS.md`); FINAL_AUDIT ITEM 5, 3/3 coincidence scenarios PASS | integration | manual |
| FR-25 | `rl/test_h.py::test_a2_zone_pressure_unit` | integration (SUMO, smoke) | pass (smoke); xfail-on-win32 |
| FR-25 | `rl/test_h.py::test_a4_regression` | integration (SUMO, smoke) | pass (smoke); xfail-on-win32 |
| FR-25 | `rl/test_h.py::test_b3_obs_layout` | integration (SUMO, smoke) | pass (smoke) |
| FR-25 | `rl/test_h.py::test_c4_masking` | integration (SUMO, smoke) | pass (smoke); xfail-on-win32 |
| FR-25 | `rl/test_h.py::test_d1_transitions` | integration (SUMO, smoke) | pass (smoke); xfail-on-win32 |
| FR-25 | `rl/test_h.py::test_d2_queue_visibility` | integration (SUMO, smoke) | pass (smoke); xfail-on-win32 |
| FR-25 | Verified by: Demonstration — `python rl/test_h.py`, exit code = number of failed checks (2026-12-12 macOS: exit 0) | integration | manual |
| NFR-01 | `tests/test_e2e_golden.py::test_golden_regression_end_to_end` | end-to-end | pass (macOS); skip without SUMO |
| NFR-02 | `tests/test_e2e_golden.py::test_golden_regression_end_to_end` | end-to-end | pass (macOS); skip without SUMO |
| NFR-02 | Verified by: Demonstration — Kaggle platform check: golden, 20 verification and 112 tuning episodes byte-identical to the Mac (`PREREGISTRATION.md` Amendment 3); Windows 11 golden PASS reported in the PR #16 review (`SETUP.md` §4) | end-to-end | manual |
| NFR-03 | Verified by: Demonstration — determinism and kill-and-resume rows of `PHASE_B_TESTS.md` / `PHASE_B_V2_TESTS.md`; `rl/cloud/KAGGLE_DETERMINISM.md` | integration | manual |
| NFR-04 | `rl/real_plan_study/phase_c/test_phase_c.py::test_frozen_jobs_hash_matches_file` | unit | pass |
| NFR-04 | `rl/real_plan_study/phase_c/test_phase_c.py::test_make_jobs_reproduces_frozen_file` | integration | skip (needs `$KAGGLE_RUNS`); pass with it |
| NFR-04 | `rl/real_plan_study/v3/test_analyze_v3.py::test_a_phase_c_outputs_reproduced_byte_for_byte` | integration | pass |
| NFR-04 | `rl/real_plan_study/v3/test_analyze_v3.py::test_a_phase_c_selection_reproduced_by_reused_rule` | integration | pass |
| NFR-04 | `rl/real_plan_study/v3/test_v3_jobs.py::test_frozen_hash_matches_file` | unit | pass |
| NFR-04 | `rl/real_plan_study/v3/test_v3_jobs.py::test_make_jobs_reproduces_frozen_file` | integration | pass |
| NFR-04 | `rl/real_plan_study/v3/test_v3_jobs.py::test_references_hashed` | unit | pass |
| NFR-05 | `rl/real_plan_study/phase_c/test_phase_c.py::test_frozen_jobs_hash_matches_file` | unit | pass |
| NFR-05 | `rl/real_plan_study/v3/test_v3_jobs.py::test_frozen_hash_matches_file` | unit | pass |
| NFR-05 | `tests/test_replay_validation.py::test_replay_folder_is_valid` | integration | pass |
| NFR-05 | Unity: `ReplayPlaybackTests.ReplayIsIntactAndEveryVehicleLaneExists` | integration | manual |
| NFR-05 | Verified by: Inspection — `.gitattributes` (`-text` on every path with a recorded sha256) | — | manual |
| NFR-06 | Verified by: Demonstration — golden + pytest under `LC_ALL=tr_TR.ISO8859-9` on macOS; golden on Windows cp1254 (`SETUP.md` §4, PR #16) | end-to-end | manual |
| NFR-07 | Verified by: Inspection — `SETUP.md` §3 "Windows: long paths" (marked not tested by us) | — | manual |
| NFR-08 | Verified by: Inspection — `rl/requirements-lock.txt`, `docs/GLOSSARY.md`, `COMPUTE_ESTIMATE.md` §1 (GPU not used) | — | manual |
| NFR-09 | Verified by: Analysis — `COMPUTE_ESTIMATE.md` §1 measurements; `rl/cloud/README.md` 12 h budget rule | — | manual |
| NFR-10 | Verified by: Inspection — `CLAUDE.md` rules; PROVISIONAL headers in route files and results | — | manual |

## 5. End-to-end test scenarios

1. **Golden regression — `tests/test_e2e_golden.py::test_golden_regression_end_to_end`** (the
   end-to-end scenario). It runs the existing entry point `python rl/evaluation.py` as a
   subprocess: T3 tram routes are generated from the timetable (`rl/make_tram_routes.py`), one
   SUMO episode runs under TraCI with the actuated(y3+skip) controller (1x demand, seed 42,
   08:00–09:00, `sumo/osm.net.xml.gz`), arrivals come from the tripinfo file and delays from the
   junction-zone tracker, and the result is compared with `GOLDEN`. The test asserts exit code 0,
   `GOLDEN: PASS`, and each printed value within its tolerance of 821 / 20.65 / 8.73; it also
   checks that `GOLDEN` itself still holds these documented values. It is skipped when SUMO is
   not installed. Limit: the golden scenario uses the legacy network and an actuated controller,
   not `sumo/v2s/` or the real-plan controllers.
2. **Analysis pipeline — `rl/real_plan_study/v3/test_analyze_v3.py::test_end_to_end_no_candidate`
   and `::test_end_to_end_with_candidates`**: the v3 analysis from a complete synthetic runner
   output layout to its result files. Synthetic data only; no simulation.

There is no automated end-to-end test that runs a real-plan controller episode on `sumo/v2s/`
(see §6).

## 6. Requirements without a complete automated test

| ID | What is not automated | How it is verified instead |
|---|---|---|
| FR-02 | the conflict check of the two real-plan programs | Demonstration: `rp_verify.py` static check, 45 states per program, 0 conflicts (`VERIFICATION.md` §A) |
| FR-03, FR-04, FR-05 | a check during a live real-plan episode | the tests check unit logic and the recorded replays only; runtime checks of every controller are in `VERIFICATION.md` §B (Demonstration) |
| FR-07 | the replica's sequence, skipping and PT insertion (only the extension rule and the frozen parameters are unit-tested) | Demonstration: `VERIFICATION.md` §B, baseline invariance in `PHASE_B_V2_TESTS.md` |
| FR-08 | fixed-time and MP+pTSP baselines | Demonstration: `VERIFICATION.md` §B; `V3_TESTS.md` (d) baselines byte-identical |
| FR-10 | v2 observation and reward | Demonstration: `rp_v2_tests.py` (`PHASE_B_V2_TESTS.md`) |
| FR-21, FR-22 | Unity tests run only in the Unity editor, not in pytest | Unity Test Runner (manual); last recorded 132/132 with 26 folders |
| FR-23 | Unity controls | Demonstration: open the project and use the controls (`unity/README.md`) |
| FR-24 | ambulance rule | Demonstration: `rl/analysis/test_ambulance_final.py`; FINAL_AUDIT ITEM 5 (3/3 coincidence scenarios PASS) |
| FR-25 | the pytest functions in `rl/test_h.py` have no assertions | Demonstration: `python rl/test_h.py` (exit code = number of failed checks) |
| NFR-02 | runs on platforms other than macOS | Demonstration: Kaggle platform check (golden, verification and tuning episodes byte-identical, Amendment 3); Windows golden PASS reported in the PR #16 review; the pytest end-to-end test has been run on macOS only |
| NFR-03 | training determinism | Demonstration: `PHASE_B_TESTS.md`, `PHASE_B_V2_TESTS.md`, `KAGGLE_DETERMINISM.md` |
| NFR-06 | non-UTF-8 locale | Demonstration: golden and pytest under `LC_ALL=tr_TR.ISO8859-9` on macOS (`SETUP.md` §4); golden on a cp1254 Windows (PR #16) |
| NFR-07, NFR-08, NFR-10 | documentation and tooling properties | Inspection |
| NFR-09 | compute budget | Analysis: `COMPUTE_ESTIMATE.md` |

Not covered by any requirement because the repository does not state it: the licence and cost of
the Unity editor.

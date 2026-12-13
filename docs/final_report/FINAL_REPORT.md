---
title: "Blinding Lights: Adaptive Traffic Signal Control and Emergency/Transit Priority Using Deep Reinforcement Learning"
subtitle: "CSE 491 Senior Design Project — Final Report"
author:
  - "Group 1: Emirhan Atar (20220808607), Hakan Berkiten (20230808004), Kemal Altuğ İkiz (20220808043), Abdullah Sevinç (20220808013)"
  - "Supervisor: Dr. Alper Özcan"
  - "Akdeniz University, Faculty of Engineering, Department of Computer Engineering"
date: "2026–2027 Academic Year, Fall Semester — 17 December 2026"
---

| Field | Information |
|---|---|
| Course | CSE 491 — Senior Design Project |
| Project title | Blinding Lights: Adaptive Traffic Signal Control and Emergency/Transit Priority Using Deep Reinforcement Learning |
| Group no. | 1 |
| Supervisor | Dr. Alper Özcan |
| Repository | <https://github.com/altugikiz/blinding-lights> |
| Submission date | 17 December 2026 |

| # | Name and surname | Student no. | Role / responsibility |
|---|---|---|---|
| 1 | Emirhan Atar | 20220808607 | Coordination; scenarios; replay integration and demonstration |
| 2 | Hakan Berkiten | 20230808004 | Rewards; ambulance priority; model tuning |
| 3 | Kemal Altuğ İkiz | 20220808043 | SUMO modelling; DQN training; density tests |
| 4 | Abdullah Sevinç | 20220808013 | Measurements; audits; analysis and documentation |

*Names, student numbers and roles are copied from the approved proposal and the midterm report.
All results in this report are* **PROVISIONAL** *: the car demand is synthetic and the road
network is generated from OpenStreetMap, not surveyed (Section 7.1).*

# Abstract

Blinding Lights studies one signalized junction in Antalya: Meltem Bulvarı × Baha Sürelsan
Caddesi, which the T3 tram crosses in the median of Meltem Bulvarı. The Antalya Metropolitan
Municipality sent us the junction's signal plan in reply to a CİMER information request
(answered 28 October 2026). The plan defines four vehicle phases with 8–55 s green limits and a
tram phase on demand. The project asks a narrow question: under this real phase plan, can a deep
Q-network (DQN) controller match or beat a replica of the municipal fully actuated controller
with tram priority and an adapted Max-Pressure controller with proactive tram priority (MP+pTSP),
when all controllers receive the same detector information?

The system has four components: a SUMO 1.27.1 simulation of the junction; a Python control and
learning engine with the baseline controllers, a masked DQN agent and runners for free Kaggle CPU
notebooks; a file-based data layer with sha256-checked result files and replay folders defined by
a versioned contract; and a Unity replay viewer. The system has no end users, so it has no
accounts and no authentication.

The study was pre-registered before any run. In the confirmatory stage, every one of the 32
trained RL models of the final design (v2, two training arms × 16 seeds) gridlocked in at least
4 of its 8 validation episodes. No model was eligible,
so the pre-registered RL failure criterion (i), "no eligible RL candidate", was met. The 16 080
evaluation episodes were still run and reported: at 1x demand the replica and MP+pTSP gave mean
junction-zone car delays of 16.99 s and 14.98 s, while the 16 primary-arm models averaged
124.6 s. A later exploratory variant (v3) had no gridlock at 1x and 2x, but its one candidate
did not dominate either baseline in any cell; as an exploratory result it cannot change the
confirmatory verdict. The software is covered by numbered requirements (25 functional,
10 non-functional) traced to tests: unit tests, two end-to-end tests of the simulation chain, a
golden determinism regression and 142 passing Unity EditMode test cases.

# 1. Introduction

## 1.1 Problem and need

At a signalized junction, the green time given to one approach is waiting time for the others.
Fixed timings cannot follow demand that changes by time of day and direction. Detector-based
(actuated) control calls phases and extends greens within set limits [1], [2]. A tram adds a
second objective: a tram that waits at a red loses schedule time, and a green given to the tram
is taken from the other movements. Tram priority must therefore be judged on tram delay and on
the delay of the other vehicles together [3], [4]. Proactive priority, which plans for a tram
before it reaches the stop line, needs an explicit statement of when the controller decides and
with which information [3], [5].

Reinforcement learning (RL) is a frequently proposed alternative. A DQN controller learns from
simulated experience which phase to serve next, and several studies report gains over classical
controllers [8], [9]. Other work warns that seeds, implementation details and evaluation choices
can change such comparisons [10]. A real junction with a real signal plan and a tram line is a
useful test case for this question.

Our study area is the junction of Meltem Bulvarı (east–west) and Baha Sürelsan Caddesi
(north–south) in Antalya, near Akdeniz University. The T3 tram crosses it in both directions on
tracks in the Meltem median. The Traffic Branch Directorate of Antalya Metropolitan Municipality
answered our CİMER information request (submitted 1 October 2026, answered 28 October 2026)
with the junction's signal plan. The plan describes the junction as fully adaptive: an
approaching tram receives right of way through a tram phase on demand, and, without a tram,
loop detectors adjust the greens within the limits in Table 1.

**Table 1.** Municipal phase plan (source: `sumo/data/real_signal_plan/README.md`, transcribed
from the municipal drawing).

| Phase | Served movement | Green signal groups | Min green (s) | Max green (s) |
|---|---|---|---:|---:|
| P1 | Meltem west approach | 1, 7, 9, 11, 12, 14 | 8 | 55 |
| P2 | Meltem east approach | 2, 5, 7, 8, 11, 15 | 8 | 45 |
| P3 | Baha Sürelsan south approach | 3, 5, 7, 9, 10 | 8 | 30 |
| P4 | Baha Sürelsan north approach | 4, 5, 6, 9, 11 | 8 | 30 |
| PT (tram) | Tram and the Meltem through groups | 1, 2, 13 | not given | not given |

The plan does **not** give yellow or all-red durations, the cycle length, tram-phase limits,
detector positions, traffic counts, lane counts or U-turn movements. Every value the simulation
needs for these items is a documented assumption (Section 5.1). Traffic counts were requested
separately and have not been received, so the car demand is synthetic.

The need addressed is therefore an evaluation need. Before anyone could argue for a learning
controller at this junction, it must be shown, under the junction's own phase plan and with no
information advantage, whether such a controller does better than the logic the municipality
already describes. The stakeholders named in the proposal are the supervisor and intelligent
transportation system researchers who need verifiable evidence, reproducible pipelines and a
visual explanation of the controllers' decisions.

## 1.2 Objectives and success criteria

The approved proposal set four groups of success criteria [23]:

- **General traffic:** in paired 3 600 s nominal tests, mean junction-zone car delay (E3, 200 m
  zone) and approach queues at least 15 % better than the actuated baseline, without losing more
  than 5 % of completed trips; at 2x and 3x demand, non-inferior delay (within 10 % or ±0.5 s)
  and zero gridlock episodes.
- **Emergency priority:** at least 60 % lower mean ambulance halting time (aiming for < 1.0 s
  in hard scenarios), with general traffic delay rising by no more than 15 %, over at least
  three training seeds.
- **Public transit:** T3 service preserved without infinite hold, with bounded stop-line waiting
  times.
- **Reproducibility and demonstration:** a clean environment passes `rl/verify_env.py`; every
  reported metric traces to a seed, a model checkpoint and a route configuration; replay files
  reproduce simulation times, trajectories and phase decisions with zero discrepancy.

The midterm report kept these as evaluation targets and stated that the final report would
assess them target by target and report any target that fails. Section 8.1 does this.

After the municipal plan arrived, the central experiment was redefined and pre-registered
(`rl/results/real_plan_study/PREREGISTRATION.md`, commit `4134609`, committed alone before any
implementation, training, tuning or evaluation run). Its question (§1) is:

> Under the real municipal phase plan of the Meltem Bulvarı × Baha Sürelsan junction, can RL
> match or beat (a) a replica of the municipal fully-actuated controller with proactive tram
> priority and (b) the adapted classical baseline MP+pTSP, when all controllers receive the
> same detector information and are judged on the same objective (car delay, tram delay,
> gridlock)?

The pre-registration also fixed, before any result was seen, when RL counts as failed (§11):
(i) no eligible RL candidate; (ii) no candidate passes the dominance test against either baseline
in a primary cell; or (iii) a baseline dominates every candidate at both primary densities.

The engineering objectives of the project are:

1. a reproducible SUMO model of the junction with the municipal phase plan (FR-01–FR-05);
2. baseline controllers and a masked DQN agent that obey the same timing and safety rules
   (FR-06–FR-11);
3. an evaluation pipeline with frozen seeds and job lists, sha256 checks and the pre-registered
   statistics (FR-12–FR-18), runnable on free cloud CPUs with a determinism gate (NFR-01–NFR-04);
4. a replay export with a validated file contract (FR-19, FR-20) and a Unity viewer that plays
   it back (FR-21–FR-23).

## 1.3 Scope

**In scope.** One junction in SUMO; cars and the T3 tram; the municipal phase plan with
documented assumptions; three densities (1x, 2x and the 3x demand stress test); controller
comparison on matched seeds; recorded replays and their playback in Unity.

**Out of scope.** As stated in the proposal: deployment on real signal hardware, live sensor
interfaces, city-wide multi-junction coordination, pedestrian optimization and medical outcome
modelling. Pedestrian groups 5–12 appear in the plan, but the network has no pedestrian crossings,
so pedestrians are not modelled. The system has no end users: there are no user accounts, no
login, no user data, no API and no database (Section 4.1).

## 1.4 Changes since the proposal and the midterm report

The topic, the team and the roles are unchanged. Table 2 lists what changed and why.

**Table 2.** Evolution of the project (sources: proposal [23], midterm report [24], repository files
named in the right column).

| Item | Proposal (Oct 2026) | Midterm (7 Nov 2026) | Final (Dec 2026) |
|---|---|---|---|
| Signal phases | 3 green phases from the SUMO network, 3 s yellow | 3 s yellow + 3 s all-red | Municipal plan: P1–P4 + PT, 8 s min green, plan max greens (`PREREGISTRATION.md` §2) |
| Baselines | SUMO actuated program, Max-Pressure | Actuated, Max-Pressure and its tram-priority variant | Municipal replica (fully actuated, proactive tram priority), MP+pTSP (headlink), fixed-time reference |
| RL agent | DQN, 28–38 features, 3 actions | 29-feature reference, 3 actions | Masked DQN, Discrete(5) {P1, P2, P3, P4, PT}, 31 features (v2); v3 exploratory |
| Ambulances | Priority layer in scope | Final ambulance study, 1 920 episodes | Not part of the real-plan study (`PREREGISTRATION.md` §5); the rule remains in the legacy configuration (FR-24) |
| Viewer | Unity planned | Not started | Unity 6000.3.9f1 viewer; 142/142 EditMode test cases pass |
| Requirements | FR-1–5, NFR-1–3 | FR-1–7, NFR-1–5 | FR-01–25, NFR-01–10 (`docs/REQUIREMENTS.md`) |
| Compute | Developer Mac | Developer Mac | Kaggle CPU notebooks with a determinism gate (D-13, D-14) |

The midterm said that new municipal information would be assessed first and that new runs would
be reported separately, without replacing the archived comparisons. The repository follows this
rule. The studies before the real-plan study are kept unchanged and labelled **Legacy**
(`docs/REQUIREMENTS.md` "Scope"); the midterm's ambulance results belong to them.

## 1.5 Structure of the report

Section 2 reviews related work. Section 3 states the numbered requirements. Section 4 presents
the architecture, the UML diagrams, the design decisions with their alternatives and the
standards used. Section 5 describes the implementation. Section 6 describes the tests, the
traceability matrix and the experimental validation. Section 7 covers realistic constraints and
ethics. Section 8 gives the conclusions, the target-by-target assessment and future work.
Appendix A is the installation guide and Appendix B the user manual.

# 2. Related Work

## 2.1 Deep reinforcement learning for signal control

The deep Q-network (DQN) reuses past transitions through experience replay and uses a separate
target network; these two mechanisms made deep Q-learning stable [13]. IntelliLight applied deep
Q-learning to phase selection in a SUMO intersection and performed better than fixed-time and
other baselines in its synthetic-demand experiments [8]. Genders and Razavi built a deep RL
phase-selection agent for an isolated SUMO intersection [14], which is the same basic set-up as
ours. PressLight uses pressure, computed from the vehicle distribution on inbound and outbound
lanes, as the DQN reward and reported shorter travel times than classical Max-Pressure in its
scenarios [9].

Surveys describe RL-based signal control as an extensively studied field [16], and a systematic
review names deep Q-learning as the most commonly applied RL method for it, with much of the
agent design done by trial and error [17]. The RESCO benchmark compared fixed-time, Max-Pressure,
greedy and several RL controllers in SUMO scenarios with realistic signal layouts; there, a
distributed deep Q-learning approach outperformed earlier state-of-the-art algorithms in many
cases [15]. A known risk of this family is instability: in the experiments of [18], off-policy
methods such as IDQN showed robust early performance and then tended to collapse.

## 2.2 Max-Pressure control

Max-Pressure selects the phase whose movements have the largest pressure, computed from inbound
and outbound queues and the saturation flows. Under its model assumptions it stabilizes a network
for any demand inside the capacity region [6]. Back-pressure control weights local queue
differences by service rates and was shown to reach the network capacity under its model, with
shorter queues than SCATS in simulation [7]. These results explain why a Max-Pressure controller
is a strong, well-founded baseline that needs only local queue data.

## 2.3 Actuated control

The FHWA Traffic Signal Timing Manual describes actuated control: detector calls, minimum and
maximum green, and phase termination by the gap between vehicles [1]. Analytical and Monte Carlo
work on green extension shows that the delay-minimizing critical headway depends on demand [2],
so the extension setting of an actuated controller must be stated together with the demand it
was tuned for. Our municipal replica follows this logic, with its gap and detector-distance
parameters tuned on validation seeds only (Section 5.2).

## 2.4 Public transport and tram signal priority

Diakaki et al. classify public transport priority as reactive, proactive or conditional, and
note that proactive strategies need extra predictions such as dwell time at a stop [3]. Wadjas
and Furth showed in simulation that advanced detection and timing adaptation improved light-rail
travel time and regularity on a Boston corridor [5]. Zhou et al. optimized the tram timetable
and signal priority together and lowered the average person delay compared with either measure
alone [4]. These works support two choices of this project: priority is evaluated on tram delay
and car delay together, and the tram detection distance is part of the controller definition.

## 2.5 Simulation, reproducibility and pre-registration

SUMO models individual vehicles and public transport in one scenario, collects detector data and
allows external signal control [12]. Henderson et al. showed that random seeds, hyperparameters
and implementation details can change measured deep RL performance, so multiple runs and
uncertainty must be reported [10]. Nosek et al. describe pre-registration: recording hypotheses
and the analysis plan before the data are seen, so that confirmatory and exploratory analyses can
be told apart [11].

## 2.6 Position of this project

Table 3 compares the closest work with this project. The contribution is not a new algorithm. It
is a pre-registered, information-matched comparison of a DQN controller with two tuned classical
baselines at a real tram junction under its municipal phase plan, with the negative result
reported in full.

**Table 3.** Related systems and the gap this project addresses.

| System / work | What it does | Difference in this project |
|---|---|---|
| SUMO actuated control [1], [19] | Extends greens by detector gaps within limits | Replaced by a replica of the municipal logic with tuned gap and detector distance and proactive tram priority |
| PressLight [9] | DQN with a pressure reward on arterials | Single junction with a tram phase; RL judged against Max-Pressure with the same information |
| Max-Pressure [6], [7] | Phase choice by queue pressure | Adapted to the plan's four vehicle phases plus proactive tram priority (MP+pTSP) |
| RESCO benchmark [15] | Standard SUMO scenarios, many controllers | Real municipal plan, tram, pre-registered decision rule and failure criteria |
| Tram priority studies [3]–[5] | Reactive and proactive priority logic | The same tram detection (100 m) and 60 s backstop for every controller |

# 3. Requirements

## 3.1 Method

The requirements are kept in `docs/REQUIREMENTS.md`, and this section restates them with the same
IDs. Every requirement restates something that the repository already specifies or implements, and
names its source file. No requirement was added without code or a document behind it. The
statements use "shall" and follow the style of ISO/IEC/IEEE 29148; the project does not claim
conformance with that standard (Section 4.6).

Each requirement has one or more verification methods:

- **Test:** an automated test (pytest or the Unity EditMode Test Runner).
- **Demonstration:** running a harness or the program and checking a recorded result.
- **Analysis:** measurements or calculations recorded in the repository.
- **Inspection:** reading the named file or setting.

The test `tests/test_traceability.py` checks the requirements document automatically. It checks
that every ID is unique, that every requirement verified by *Test* has at least one test, that
every test marker (`@pytest.mark.req(...)`) names a defined ID, and that the matrix and the markers
list the same (test, ID) pairs. Section 6.2 gives the traceability matrix.

**Scope labels.** *Main study* is the real-plan study on the junction-only network `sumo/v2s/`
and the replay and Unity layer that shows it. *Legacy* marks items that exist only in the
environments before the real-plan study. They are kept for regression and are not part of the
real-plan study.

## 3.2 Functional requirements

**Table 4.** Functional requirements (source: `docs/REQUIREMENTS.md` §1; the source files of each
requirement are listed there).

| ID | Scope | Requirement (condensed) | Verification |
|---|---|---|---|
| FR-01 | Main | Simulate the Meltem Bulvarı × Baha Sürelsan Caddesi junction with the T3 tram in SUMO 1.27.1 on the junction-only network `sumo/v2s/osm.net.xml.gz` (car speed limits corrected to 50 km/h). | Test |
| FR-02 | Main | Provide the municipal plan as two SUMO programs, main `real_plan_uturn_sens` and sensitivity `real_plan`, with green phases P1 (links 15–18), P2 (4–8), P3 (11–13), P4 (0–2) (plus one U-turn link each in the main scenario) and PT (links 4–7, 10, 15–17, 20), and no conflicting pair of moving links in any phase or transition state. | Test |
| FR-03 | Main | Every P1–P4 green lasts at least 8 s and at most its maximum (55 / 45 / 30 / 30 s). Decisions happen only in green: first at second 8, then every 5 s; the last step is shortened so that a green ends exactly at its maximum. | Test, Demonstration |
| FR-04 | Main | Every change of green phase runs yellow 3 s, then all-red 3 s, with no decision during the transition; links green in both phases stay green. | Test, Demonstration |
| FR-05 | Main | A tram counts as detected only within 100 m of the stop line. PT is available only while a tram is detected, lasts at least 8 s, ends when no tram is detected and never exceeds 30 s; after a 30 s cap with a tram still detected, PT stays unavailable until another phase has been served. | Test, Demonstration |
| FR-06 | Main | A tram within 12 m of its stop line, stopped, with at least 60 s accumulated wait forces PT at the next decision, with precedence over every other rule, including the v3 forced-green extension. | Test |
| FR-07 | Main | The municipal replica runs P1→P2→P3→P4 cyclically, skips a phase with no vehicle in its 200 m zone, extends a green only if a vehicle crossed a virtual detector at d_det within the last g_p seconds, inserts PT on tram detection after the 8 s minimum and returns to the interrupted phase. Frozen parameters: g_p = 3 s, d_det = 20 m. | Test, Demonstration |
| FR-08 | Main | Provide the fixed-time baseline (P1 55 / P2 45 / P3 30 / P4 30 s, no skipping, PT inserted on detection) and the adapted MP+pTSP baseline (Max-Pressure in headlink mode over the four vehicle phases, proactive PT with D = 100 m). | Demonstration |
| FR-09 | Main | The max-red rule (a phase overdue beyond R_p = 159 / 169 / 184 / 184 s with demand is forced next) is enforced for RL only; for the baselines it runs in shadow mode and never changes their actions. | Test, Demonstration |
| FR-10 | Main | The v2 RL controller is a masked DQN with Discrete(5) actions {P1, P2, P3, P4, PT}, 31 observation features, the pre-registered action mask, reward r = (−in − backlog − 29·n_tram)/σ_v2 with σ_v2 = 12.9444, and 200 000 training steps; exploration draws only valid actions. | Test, Demonstration |
| FR-11 | Main | The v3 controller (`forced_green="actuated"`) extends a green started by an enforced max-red restriction with the replica's extension test, masks every action except hold during the extension and returns to the v2 mask at gap-out or max green; with the flag off it equals v2. Training seeds 5101–5116, arm eps, 200 000 steps. | Test |
| FR-12 | Main | Seed sets are disjoint and enforced in code: validation 101/102, Phase C evaluation 10001–10020, v3 evaluation 20001–20020; evaluation seeds are accepted only from the frozen job lists and never in a dry run. | Test |
| FR-13 | Main | The Phase C and v3 job lists are frozen by sha256; a tampered list is refused; the generators reproduce them byte for byte; the Kaggle runners refuse invalid command lines. | Test |
| FR-14 | Main | Car delay is junction-zone control delay E3 (200 m zone) and tram delay uses the same tracker; arrivals come only from the SUMO tripinfo file. | Test |
| FR-15 | Main | An episode is gridlocked iff arrived cars < 0.9 × scheduled cars, where scheduled = the vehicle count of the episode's demand file (Definition A). | Test |
| FR-16 | Main | RL candidate selection keeps only eligible models (not collapsed, 0 validation gridlocks, 0 collisions and teleports), keeps the non-dominated ones, cuts to at most 3 by validation car delay, and flags alternation-like and collapsed models. | Test |
| FR-17 | Main | "X dominates Y" is tested as C1 ∧ C2 ∧ C3 (paired car-delay CI upper bound < +0.5 s, paired tram-delay CI upper bound < 0, gridlocks of X ≤ Y) with paired t intervals at level 1 − 0.05/k; Clopper–Pearson 95 % intervals, seed robustness and the failure criteria are reported. | Test |
| FR-18 | Main | The v3 analysis stops and writes nothing if its input is incomplete or inconsistent (missing, duplicate or extra unit, wrong episode count, wrong seed, wrong job-list hash, tampered file, dry-run output, baseline rows different from Phase C). | Test |
| FR-19 | Main | The replay export writes one folder per episode as specified by replay contract v1.1 (`manifest.json`, `vehicles.csv.gz`, `signals.csv.gz`, `events.csv`, `metrics.json`), valid against the JSON Schemas, with matching sha256 values, signals every 1 s, a 21-character state string and only lanes that exist in `network.json`. | Test |
| FR-20 | Main | Every `metrics.json` field is collected live in the recorded episode; the `stored_comparison` block compares it with the stored study CSV, and any mismatch fails the export. | Test |
| FR-21 | Main | The Unity viewer loads `replay/network/` and a replay folder, maps SUMO coordinates to Unity (`unity_x = x − origin_x`, `unity_z = y − origin_y`), draws lanes, vehicles and one signal head per link, moves vehicles continuously along their lane shapes with headings that follow the motion, and marks a replay whose sha256 check fails as FAILED. | Test |
| FR-22 | Main | In played-back replays a vehicle enters a link's junction lane only while that link shows `G`, `g` or `y`. | Test |
| FR-23 | Main | The viewer offers play/pause, speeds 1x/5x/20x/60x, a time slider, a demo chooser listing every replay folder under `replay/demo/`, and watch and free-fly camera modes. | Demonstration |
| FR-24 | Legacy | The ambulance priority rule (action mode) overrides the controller's action with the ambulance's protected-green phase without writing the signal directly; a tram request is postponed while an ambulance is served. | Demonstration |
| FR-25 | Legacy | The legacy single-junction environment (`rl/tls_env.py`) runs yellow 3 s at every transition, respects min green 10 s and max green through its masks, and computes zone pressure equal to sumo-rl's pressure at zone 0 m. | Test |

## 3.3 Non-functional requirements

**Table 5.** Non-functional requirements (source: `docs/REQUIREMENTS.md` §2). All are in the main
study scope.

| ID | Requirement (condensed) | Verification |
|---|---|---|
| NFR-01 | Simulation and evaluation are deterministic: the golden regression (actuated(y3+skip), 1x, seed 42, 08:00–09:00, with trams) gives 821 arrivals (± 0), tram delay 20.65 s (± 0.05) and E3 8.73 s (± 0.05); evaluation entry points stop if it fails. | Test |
| NFR-02 | Before results from a platform are used, that platform reproduces the golden regression; simulation and baseline episodes are identical across the platforms used (macOS arm64 reference, Kaggle Linux x86_64; Windows checked for the golden run). | Test, Demonstration |
| NFR-03 | RL training is deterministic on one platform (same seed → identical logs and policy hashes, also after kill-and-resume); all models of a study come from one platform. | Demonstration |
| NFR-04 | Frozen artifacts are reproducible byte for byte: frozen job lists and reference files match their recorded sha256, and the analysis code reproduces the committed Phase C outputs and selection. | Test |
| NFR-05 | Files whose sha256 is recorded are stored byte-exact (no line-ending conversion on checkout). | Test, Inspection |
| NFR-06 | Text I/O of the golden run, the replay exporters and the tests is UTF-8 regardless of the OS locale (for example cp1254 on a Turkish Windows). | Demonstration |
| NFR-07 | Installation on Windows is possible despite the 260-character path limit (long paths enabled, or a short clone path such as `C:\bl`). | Inspection |
| NFR-08 | Only free tooling is needed: SUMO, the Python packages in `rl/requirements-lock.txt`, CPU only, Kaggle's free CPU notebooks, and Unity 6000.3.9f1 under a Unity Student licence. | Inspection |
| NFR-09 | The study fits its compute budget: 9.1 s per evaluation episode in one process (12.2–23.0 s with 8 in parallel), peak memory 326 MB, median 66.0 min per 200 000-step training run (Mac); a Kaggle runner starts a run only if it fits the 12 h session with a margin. | Analysis |
| NFR-10 | Every real-world value carries its source, retrieval date and verification status; missing values stay null; results that depend on synthetic or nominal inputs are labelled PROVISIONAL (3x is the "3x demand stress test"). | Inspection |

## 3.4 Changes from the midterm requirements

The midterm report listed FR-1–FR-7 and NFR-1–NFR-5 [24]. The final list replaces them, because
the real-plan study changed the phases, the baselines and the agent (Table 2). Table 6 shows where
each midterm requirement went. Two planned viewer targets were not carried over as requirements;
the table says so.

**Table 6.** Midterm requirements and their final counterparts.

| Midterm | Midterm requirement (short) | Final counterpart |
|---|---|---|
| FR-1 | Compare actuated, Max-Pressure and DQN under matched demand and seeds | FR-07, FR-08, FR-10, FR-12, FR-17 |
| FR-2 | Phase timing and bounded ambulance/tram priority through valid actions | FR-03–FR-06, FR-09; ambulance: FR-24 (Legacy) |
| FR-3 | Record local delay, queues, arrivals and unfinished traffic with metadata | FR-14, FR-15, FR-19, FR-20 |
| FR-4 | Run 1×–3× demand scenarios and scheduled ambulance arrivals | Densities are part of the study design (Section 5); ambulances: FR-24 (Legacy) |
| FR-5 | Export and validate replay files | FR-19, FR-20 |
| FR-6 | Viewer: load an episode, play/pause, restart and speed controls | FR-21, FR-23 (a time slider; no separate restart control is stated) |
| FR-7 | Viewer: vehicle types, signals and the episode's recorded metrics | FR-21 (vehicles and one signal head per link). A metrics display is not stated in FR-21–FR-23 |
| NFR-1 | Preserve configuration, seed, model and commit identifiers | FR-13, FR-19, NFR-04 |
| NFR-2 | Preserve 3 s yellow and 3 s all-red | FR-04 |
| NFR-3 | Car delay in the 200 m approach zone | FR-14 |
| NFR-4 | Viewer preserves times and placement (planned: ≤ 0.1 m position error) | FR-21, FR-22 (path continuity, lane keeping, junction entry on green). The 0.1 m target is not a final requirement |
| NFR-5 | Viewer rejects invalid files (planned: ≥ 30 frames/s at 1080p) | FR-21 (a replay with a failed sha256 check is marked FAILED). The frame-rate target is not a final requirement and was not measured |

## 3.5 What the requirements do not cover

The system has no end users. There are no accounts, no authentication, no API and no database,
so no requirement covers them (`docs/REQUIREMENTS.md`, introduction). Persistent storage exists in
another form: versioned replay folders, result files, frozen job lists and manifests with sha256
values, all kept in git (Section 4.1, NFR-04, NFR-05). Pedestrians, real signal hardware and
multi-junction coordination are out of scope (Section 1.3).

# 4. Design

## 4.1 Architecture

The system has four components and two interfaces (Figure 1). The diagrams in this section are
UML 2.5 diagrams kept in `docs/uml/`. Their sources are PlantUML files, and every element and arrow
is backed by a file reference listed in `docs/uml/README.md` "Evidence".

1. **Simulation environment.** SUMO 1.27.1 with the junction-only network `sumo/v2s/`, the two
   real-plan signal programs and the generated demand (`rl/real_plan_study/rp_demand.py`, which
   calls `rl/make_v2_demand.py`).
2. **Control and learning engine.** The real-plan study code in `rl/real_plan_study/`: the episode
   loop (`rp_episode.py`), the phase scheduler with the action mask (`rp_scheduler.py`), the
   baselines, the masked DQN, training, the Phase C and v3 evaluation and analysis code, and the
   Kaggle runners in `rl/cloud/`.
3. **Data layer.** The replay recorder and exporter (`replay/record_realplan.py`), the network
   export (`replay/export_network.py`), the validator (`replay/validate_replay.py`), the replay
   folders, the result files, the models, and the git repository with its branches.
4. **Client.** The Unity 6000.3.9f1 replay viewer in `unity/`.

The engine and the replay recorder control SUMO through **TraCI**, SUMO's socket interface for
external clients [12]. The viewer reads only files that follow the **replay contract v1.1**
(`replay/CONTRACT.md`, JSON Schemas in `replay/schema/`). The viewer never talks to SUMO or to the
engine. This keeps the viewer outside every result: a replay is one recorded episode, and the
statistics stay in the result files (D-16).

![Figure 1. UML component diagram: four components and two interfaces (TraCI and replay contract v1.1). Source: docs/uml/component.puml.](../uml/component.svg)

**Figure 1.** Component diagram (`docs/uml/component.svg`). A slide version without file lists is
`docs/uml/component_overview.svg`.

**Persistent storage.** The system keeps its data in versioned files, not in a database. The
stored data are the replay folders (`replay/demo/`), the result CSVs and reports
(`rl/results/`), the frozen job lists and reference manifests with sha256 values, and the trained
models. All of them are kept in git. The Kaggle runners push training and evaluation outputs to the
branch `kaggle-runs`, and the analysis reads them from there with a sha256 check
(`docs/uml/README.md` "Where the real-plan models live"). Files with a recorded sha256 are stored
byte-exact (NFR-05).

**Authentication.** The instructor's requirements ask for authentication where the system has
users. This system has no end users, accounts or personal data (Section 3.5), so authentication is
not applicable. The only credential in the system is a GitHub token. The Kaggle runners keep it in
Kaggle Secrets and use it only at run time to push results (`rl/cloud/README.md`; D-13).

## 4.2 Component responsibilities

**Simulation environment.** It moves the vehicles and the trams second by second and applies the
signal state that the engine sets. It does not decide anything. Its inputs are the network, the
signal programs and the demand file of the episode (`rp_config.py`). The network and the demand are
PROVISIONAL (Section 7.1).

**Control and learning engine.** An episode advances in 1 s steps. At each decision point the
scheduler computes the valid phases from the plan limits, the tram rules and the max-red rule, and
gives the controller a mask (FR-03–FR-06, FR-09). The controller chooses one valid phase. The
scheduler then runs the yellow and all-red transition before the next green (FR-04). The same
scheduler serves every controller, so the replica, MP+pTSP, fixed-time and the RL agent work under
identical timing rules (D-09). At the end of an episode the engine computes the metrics (FR-14,
FR-15). Training uses the same episode core through a Gymnasium wrapper (`rp_env.py`), and
evaluation uses it directly.

**Data layer.** The recorder runs one episode with the study's own episode code
(`v3_episode.run_spec`), collects every metric live, compares it with the stored study CSV and
writes a replay folder (FR-19, FR-20). The validator checks any replay folder on its own and needs
only the Python standard library. Git holds every artifact with its history.

**Client.** The viewer loads the exported network and one replay folder. It checks the manifest
sha256 values, draws the lanes, the vehicles and one signal head per link, and plays the episode
with interpolated vehicle motion (FR-21–FR-23). Passenger cars are blue, trams orange and
emergency vehicles red (`unity/README.md`).

## 4.3 Behaviour

Figure 2 shows one RL evaluation episode recorded as a replay. The recorder loads the model after
a sha256 check, starts SUMO and runs the 1 s step loop. At each decision the scheduler gives the
mask, the masked DQN predicts a valid phase and the scheduler applies it. At the end, the metrics
are computed, the replay files are written and checked against the schemas, the validator runs, and
the Unity `ReplayLoader` can read the folder. The diagram shows a replay recording, not a Kaggle
evaluation run; a Kaggle run uses the same episode code without the replay export.

![Figure 2. UML sequence diagram of one RL evaluation episode recorded as a replay. Source: docs/uml/sequence.puml.](../uml/sequence.svg)

**Figure 2.** Sequence diagram (`docs/uml/sequence.svg`).

Figure 3 shows the pre-registered study pipeline as an activity diagram. The pre-registration came
first, then Phase A, the platform check with Amendments 2 and 3, Phase B v1, Amendment 4, Phase B v2,
Phase C, and the analysis and reporting. The exploratory v3 block and the demo replays follow
Phase C. Sections 5 and 6 describe these steps.

![Figure 3. UML activity diagram of the pre-registered study pipeline. Source: docs/uml/activity.puml.](../uml/activity.svg)

**Figure 3.** Activity diagram (`docs/uml/activity.svg`).

## 4.4 Deployment

Figure 4 shows where each part runs. The macOS arm64 machine is the reference platform for the
golden regression and the pre-registered references. A Windows 11 machine runs the Unity editor and
was used to check the golden run, the test suite and the replay validator. Kaggle CPU sessions run
all Phase B trainings and all Phase C and v3 evaluation episodes. GitHub holds the branches `main`,
`real-plan-study` and `kaggle-runs`.

![Figure 4. UML deployment diagram: developer machines, Kaggle CPU sessions and GitHub. Source: docs/uml/deployment.puml.](../uml/deployment.svg)

**Figure 4.** Deployment diagram (`docs/uml/deployment.svg`).

## 4.5 Design decisions

`docs/DESIGN_DECISIONS.md` records 16 decisions. Each one has the context, the chosen option, at
least two alternatives compared on the same criteria, the rationale, the consequences and the
related requirements. Each alternative carries one of two labels:

- **Considered at the time:** the repository documents the option as considered or tried before
  the decision, or the team lead confirmed it.
- **Retrospective:** the option was not evaluated when the decision was made. It is listed only so
  that the choice can be compared with a reasonable alternative.

Table 7 summarizes the decisions. The full comparison tables are in `docs/DESIGN_DECISIONS.md`.

**Table 7.** Key design decisions (source: `docs/DESIGN_DECISIONS.md`).

| ID | Decision | Chosen | Alternatives (label) | Main reason for the choice |
|---|---|---|---|---|
| D-01 | Traffic simulator | SUMO 1.27.1 via TraCI | CityFlow (considered); PTV Vissim (retrospective) | Tram and public-transport modelling, the TraCI and sumo-rl ecosystem, OSM network import; open source, while Vissim has commercial licences |
| D-02 | RL algorithm | Masked DQN (Stable-Baselines3) | PPO / Maskable PPO (retrospective); A2C (retrospective) | Most common RL method in signal control [17]; off-policy replay suits a CPU-only budget; reused from the final configuration for continuity |
| D-03 | How constraints reach the agent | Action mask inside DQN | Silent action override (considered); reward penalty (considered) | The override corrupted off-policy learning, and a penalty cannot guarantee rules such as max green |
| D-04 | Baselines | Municipal replica + MP+pTSP (headlink) + fixed-time reference | SUMO-generated actuated programs; MP+pTSP `full` mode; reactive MP+TSP (all considered) | The replica is what the study question asks for; MP+pTSP was the best tuned classical controller before; `headlink` was chosen by the pre-registered tuning rule |
| D-05 | Max-red guarantee | RL only; baselines in shadow mode | No guarantee (v1); max-red for every controller (both considered) | RL starved a one-lane approach in Phase B v1 (164/192 health episodes gridlocked); the baselines already have structural guarantees and are frozen |
| D-06 | Green started by max-red (v3) | Actuated with the replica's extension test | 8 s minimum then free control (v2, considered); hold to max green (retrospective) | Reuses a frozen rule and adds no tuned parameter; exploratory only |
| D-07 | RL reward | v2: −in − backlog − 29·n_tram | v1: out − in − 29·n_tram (considered); movement pressure, PressLight style (considered) | Each change answers a diagnosed v1 failure (blocked exits raised `out`; the insertion backlog was invisible) |
| D-08 | Exploration | Masked ε-greedy (`eps` arm) | `faithful` arm (considered); unmasked ε-greedy with replacement (retrospective) | The earlier mask had disabled exploration after warm-up; the ε schedule works only if exploration happens |
| D-09 | Decision timing | Green-only decisions, first at 8 s, then every 5 s | Decisions inside transitions; fixed 5 s steps with a 10-step counter (both considered) | No decision lands in a transition with a stale observation; uses the plan's 8 s minimum |
| D-10 | Statistical rule | Paired t intervals, Bonferroni over candidates, dominance = C1 ∧ C2 ∧ C3 | Unpaired means; one weighted composite score (both retrospective) | Same rule as the earlier studies; every controller runs on the same seeds and windows, so the comparison is paired |
| D-11 | Gridlock definition | Definition A (per-episode demand count, 0.9 rule) | Definition B (considered); arrival fraction only (retrospective) | An audit found A to be the canonical definition of every v2s study; 21 060 stored episodes recomputed, 0 reclassified |
| D-12 | Experimental method | Pre-registration before any run; later work labelled exploratory | Post-hoc design only (considered, used for v3); tuning after test results (retrospective) | Makes clear that the negative primary result was not shaped by the outcome [11] |
| D-13 | Compute platform | Kaggle CPU notebooks (free) | Own MacBook; Azure for Students; Oracle Cloud Always Free (all considered) | Free, available and reproduces the Mac references byte for byte; the MacBook was needed for other work; the Azure sign-up was rejected; Kaggle was simpler than Oracle |
| D-14 | Cross-platform determinism | One platform per study + determinism gate + CPU check per session | Mix Mac and Kaggle models; Kaggle-only torch determinism settings (both considered) | Training differs between Mac and Kaggle at float level; the gate stops a session that would mix results |
| D-15 | Visualisation client | Unity 6000.3.9f1 | SUMO-GUI; web viewer with three.js (both retrospective) | Planned from the start; two team members worked on Unity from the start |
| D-16 | Simulation → viewer link | Recorded replay folders, contract v1.1 (JSON + gzip CSV, JSON Schema, sha256 manifest) | Live TraCI streaming; SUMO FCD output files (both retrospective) | Recording does not change the study; each replay can be validated on its own; the viewer needs no SUMO installation |

Three trade-offs of these decisions matter for the results in Section 6:

- **D-02 and D-03.** SB3's DQN has no masking, so the project maintains its own masked subclass.
  That subclass had bypassed SB3's ε-greedy exploration. This was found in Amendment 2 and
  addressed with the masked ε-greedy arm (D-08). SB3's DQN is the vanilla form, without double, dueling or prioritized
  replay. The real-plan study gave no eligible RL candidate (Section 6), so a different algorithm
  remains an open question; this report makes no claim about how PPO or A2C would have done.
- **D-05.** The max-red guarantee is asymmetric: it restricts the RL but not the baselines. Every
  RL-versus-baseline comparison is read with this in mind.
- **D-04.** The baselines read information that a real loop detector cannot observe, such as the
  movement of the head vehicle and the routes. This is a declared limitation of the study
  (`PREREGISTRATION.md` Amendment 2 a).

## 4.6 Standards and conventions

`docs/STANDARDS.md` lists only the standards that the repository actually follows. *Stated*
entries are declared in the repository. *Observed* entries are not named in the repository, but its
files were checked against them; they are not conformance claims.

**Table 8.** Standards and conventions (source: `docs/STANDARDS.md`).

| # | Standard / convention | Kind | Where it is applied |
|---|---|---|---|
| 1 | UML 2.5 (OMG; current revision 2.5.1) | Stated | Component, sequence, deployment and activity diagrams (`docs/uml/`, rendered with PlantUML 1.2026.10) |
| 2 | Style of ISO/IEC/IEEE 29148 (no conformance claim) | Observed | Numbered "shall" requirements with source and verification method, plus a traceability matrix |
| 3 | SHA-256 (FIPS 180-4) | Stated | Replay manifests, frozen job lists, model hashes, reference manifests |
| 4 | JSON Schema, draft 2020-12 | Stated | Normative definition of every replay file (`replay/schema/`) |
| 5 | JSON (RFC 8259) | Observed | Manifests, metrics, network export, job lists |
| 6a | CSV (RFC 4180) | Observed | Replay tables and most result CSVs (CRLF line ends) |
| 6b | RFC 4180-style CSV with LF line ends | Observed | Analysis outputs, a deliberate deviation so that the files are byte-exact on every OS |
| 7 | gzip (RFC 1952) | Observed | `vehicles.csv.gz`, `signals.csv.gz` |
| 8 | UTF-8 (RFC 3629) | Stated | Text I/O regardless of the OS locale (NFR-06) |
| 9 | Byte-exact storage of hashed files (git `-text`) | Stated | Replays, frozen study files, hashed inputs (NFR-05) |
| 10 | BibTeX | Stated | Literature references (`thesis/literature/references.bib`) |
| 11 | Pre-registration [11] | Stated | Real-plan study and earlier protocols, committed before runs (D-12) |
| 12 | ITE red clearance interval (RP-040B) | Stated | The 3 s all-red was derived earlier with r = (W + L) / v; in the real-plan study yellow 3 s and all-red 3 s are assumptions, because the municipal plan gives neither |
| 13 | UTM projection, zone 36N (via SUMO netconvert) | Stated | Network coordinates and the SUMO → Unity mapping |
| 14 | Requirement IDs FR-nn / NFR-nn and `@pytest.mark.req(...)` markers | Stated | Requirements and tests |
| 15 | Data provenance fields (`value`, `source`, `retrieved`, `verified`) and the PROVISIONAL label | Stated | Every real-world value (NFR-10) |

The repository shows no evidence of a coding style standard (for example PEP 8; there is no linter
configuration), of semantic versioning, or of any security, accessibility or quality-management
standard, so none is claimed. Section 7 discusses security and accessibility as constraints.

# 5. Implementation

This section describes how the system of Section 4 was built and how the final study was set up. The
study is the pre-registered real-plan study (`rl/results/real_plan_study/PREREGISTRATION.md`, frozen
in commit `4134609` before any implementation or run, with five dated amendments). Every design
element below is cited to that file or to the code that implements it. Results are in Section 6.

## 5.1 Simulation environment and the municipal plan

**Network.** All study runs use the junction-only network `sumo/v2s/osm.net.xml.gz` in SUMO 1.27.1
[12]. It was cut from an OpenStreetMap [21] export with netconvert. Car-edge speed limits were corrected
from the netconvert default of 100 km/h to a sourced 50 km/h (Meltem Bulvarı: municipal noise action
plan, EK-5 Table 3; Baha Sürelsan and 8 Caddesi: Karayolları Trafik Yönetmeliği, Madde 100). Lane
counts and geometry were not checked against the real junction, so the network is PROVISIONAL
(Section 7.1). The network has no pedestrian crossings.

**Signal plan.** The municipal plan (Table 1) was transcribed into two SUMO programs. Both were checked
for conflicting greens in every phase and transition (0 conflicting pairs,
`sumo/data/real_signal_plan/REAL_PLAN_ANALYSIS.md` §2):

- **main scenario** (`tls_real_plan_uturn_sens.add.xml`): U-turn links are green with their
  approach phase;
- **sensitivity scenario** (`tls_real_plan.add.xml`): U-turn links stay red, and every trip that uses
  a U-turn link is removed from the demand file (12 / 24 / 36 trips at 1x / 2x / 3x; ledger in
  `rl/results/real_plan_study/demand/uturn_removed.csv`).

The plan gives the phase structure, the 8 s minimum green and the maximum greens. It does not give
the items in Table 9. The study fixed each of them before any run and labels each one as an
assumption.

**Table 9.** Signal plan values that the municipal plan does not give, and the values used
(source: PREREGISTRATION §2).

| Item | Value used | Status |
|---|---|---|
| Yellow | 3 s | Assumption (project value from ITE practice) |
| All-red | 3 s | Assumption (derived earlier with the ITE clearance formula; Table 8, item 12) |
| PT (tram phase) minimum green | 8 s | Assumption (plan: "on demand", no limits) |
| PT end | When no tram is in the 100 m detection zone; cap 30 s | Assumption |
| U-turn links | Green with their approach phase (main) or red (sensitivity) | Assumption, tested both ways |
| Links green in two consecutive phases | Stay green through yellow and all-red | Assumption |
| Phase order | Free for RL and Max-Pressure; fixed P1→P2→P3→P4 for the replica and fixed-time | Design choice (the plan numbers the phases but does not say whether the order is fixed) |
| Pedestrian groups 5–12 | Not modelled | Limitation |

**Decision schedule.** The same scheduler (`rl/real_plan_study/rp_scheduler.py`) serves every
controller. A controller decides only during green. The first decision is at second 8 of a green,
then every 5 s. If the next decision would pass the phase's maximum green, the step is shortened so
that the green ends exactly at its maximum. A switch runs yellow 3 s and all-red 3 s with no
decision. Amendment 1 (c) records a limitation of this choice: a real actuated controller extends in
steps of about 3 s, so the 5 s granularity may slightly handicap the municipal replica. The 5 s step
was kept so that decision timing is identical for all controllers.

**Information parity.** Every controller reads the same raw sensing
(`rl/real_plan_study/rp_detectors.py`, PREREGISTRATION §3):

- **cars:** positions, speeds and halting state on the 7 car approach lanes and their 200 m upstream
  zones;
- **trams:** a tram is detected when it is 100 m or less from its stop line;
- **shared tram backstop:** a tram that has waited 60 s within 12 m of its stop line forces PT at the
  next decision that respects the current minimum green (Amendment 1 b). It is implemented once in
  the scheduler, not in each controller.

Amendment 2 (a) records one limit of this parity: the Max-Pressure baseline reads the next movement
of each lane's head vehicle, and the upstream-zone counts of every controller use vehicle routes. A
real loop detector can observe neither. The RL observation does not contain next-movement
information. This limit is repeated next to every result where it can matter (Section 6).

**Demand.** Car demand comes from `rl/make_v2_demand.py`. For a density level k, each turning
movement gets round(k × base) vehicles. Each vehicle gets an independent departure time drawn
uniformly over the hour from a generator seeded with the demand seed. The same (level, seed) always
gives the same file. The per-movement base counts come from the synthetic osmWebWizard demand, not
from measured counts, and the uniform arrival process is an assumption. The demand is therefore
PROVISIONAL (Section 7.1). Tram trips come from fixed tram route files for two one-hour windows,
08:00–09:00 (key `0809`) and 17:00–18:00 (key `1700`) (`rl/real_plan_study/rp_config.py`). The
weekday T3 Varsak→Müze timetable was taken from the ANTALYAKART timetable page on 2026-09-28
(`sumo/data/SOURCES.md`). The source of the opposite direction is listed there as pending.
[UNVERIFIED: ask Altuğ — how the Müze→Varsak tram times in `sumo/v2/v2.tram.*.rou.xml` were set.]

**Densities.** The study uses 1x, 2x and 3x. 3x is flagged as near saturation, because the Baha
phases reach a volume-to-capacity ratio of about 1.0 there (`REAL_PLAN_ANALYSIS.md` §3). Following
the project's naming rule, 3x is called the "3x demand stress test", never "rush hour", and every 3x
value is reported with its gridlock share. The study has no ambulances.

## 5.2 Baseline controllers and tuning

Three classical controllers were implemented in `rl/real_plan_study/rp_controllers.py`
(PREREGISTRATION §4b–§4d):

- **Municipal replica** (fully actuated, proactive tram priority). It cycles P1→P2→P3→P4. A phase
  with no vehicle in its approach zone is skipped. At each decision the phase is extended if a
  vehicle crossed a virtual point detector at distance d_det upstream of the stop line within the last
  g_p seconds; otherwise it ends. When a tram is detected, PT is inserted at the next decision after
  the 8 s minimum, and the interrupted phase then gets a fresh green. Parameters: g_p and d_det.
- **MP+pTSP adapted.** Max-Pressure [6], [9] chooses the phase with the highest pressure among the
  valid vehicle phases at each decision. The proactive tram rule of the earlier MP+pTSP controller
  selects PT at the first valid decision while a tram is detected. Parameter: pressure mode
  (headlink or full).
- **Fixed-time.** P1 55 s, P2 45 s, P3 30 s, P4 30 s in fixed order, with PT inserted on tram
  detection. It is a lower-bound reference only and is not part of any hypothesis test.

**Tuning.** The two tuned baselines were tuned on validation data only
(`rl/results/real_plan_study/TUNING.md`, script `rp_tune_select.py`). The selection set was
validation seeds 101/102 × windows 0809/1700 × densities 1.5x/2x = 8 episodes per configuration,
main scenario. The grids were 12 replica configurations (g_p ∈ {2, 3, 4, 5} s × d_det ∈ {20, 40, 60}
m) and 2 Max-Pressure configurations (headlink, full). The rule chose the lowest mean car delay among
the configurations with 0 validation gridlocks. No evaluation seed was used. Table 10 shows the
selected configurations next to the best alternative of each grid.

**Table 10.** Baseline tuning on the validation set (8 episodes per configuration; source:
`TUNING.md`, "Selection set").

| Configuration | Car delay (s) | Tram delay (s) | Gridlocks | Selected |
|---|---|---|---|---|
| replica:3:20 (g_p 3 s, d_det 20 m) | 24.39 | 5.18 | 0/8 | yes |
| replica:2:60 (next-best replica) | 24.45 | 5.32 | 0/8 | no |
| mp:headlink | 22.39 | 5.51 | 0/8 | yes |
| mp:full | 23.04 | 5.32 | 0/8 | no |

All 14 configurations had 0 gridlocks, 0 collisions and 0 signal violations on this set. The frozen
values are stored in `frozen_baselines.yaml` and were never changed afterwards. The selected replica
is only 0.06 s better than the next configuration, so the choice among replica settings has little
effect on the comparison. The tuning grids were also run at 1x, 2.5x and 3x on the same validation
seeds; those runs are descriptive and never entered the selection (Amendment 1 g).

PREREGISTRATION §6 states one asymmetry: the baselines used 112 tuning episodes, while each RL run
used 200 000 training steps plus validation. This difference is reported, not equalised.

## 5.3 The reinforcement-learning controller

**Algorithm.** The agent is a masked DQN [13] built on Stable-Baselines3 [20]
(`rl/real_plan_study/rp_masked_dqn.py`, trained by `rp_train.py` through the Gymnasium wrapper
`rp_env.py`). The hyperparameters are those of the earlier final configuration: learning rate 1e-4,
batch 32, replay buffer 50 000, 1 000 warm-up steps, train frequency 4, target update every 500
steps, γ = 0.99, ε from 1.0 to 0.05 over the first 10 % of training. Each run trains for 200 000
steps on 3 600 s episodes, with a checkpoint every 10 000 steps. The model used is the final model of
each run; no intermediate checkpoint or best-seed model is used.

**Actions and mask.** The action is the next phase: Discrete(5) over {P1, P2, P3, P4, PT}. Choosing
the current phase holds it for one decision step. The action mask enforces the plan: before 8 s only
the current phase is valid; at its maximum green the current phase is invalid; PT is valid only while
a tram is detected; after the 60 s tram backstop only PT is valid.

**Observation.** 31 features (PREREGISTRATION §4a D3, scaled by Amendment 4 C):

- [0–4] current phase (one-hot), [5] minimum-green flag, [6] elapsed green / maximum green of the
  current phase;
- [7–20] density and queue on each of the 7 car approach lanes, each divided by the jam capacity of
  the 200 m zone (26.667 vehicles) and clipped at 1;
- [21–24] density and queue in the upstream zones of the two one-lane Baha approaches;
- [25–29] tram features, computed only from trams inside the 100 m detection zone;
- [30] tram stop-line wait / 60 s.

**Reward (design v2).** r = (−in − B − 29 · n_tram) / σ, where `in` is the number of vehicles within
200 m upstream of the stop lines, B is the insertion backlog (cars scheduled but not yet inserted),
n_tram is the number of trams within 200 m, and 29 is the effective tram weight (w = 30, D-05 in
Table 7). σ = 12.9444 is the standard deviation of the raw per-step reward under the fixed-time
controller on five probe episodes (`sigma_v2.json`).

**From design v1 to design v2.** The first design (v1) was trained in Phase B: 2 arms × 16 seeds = 32
models. Its training-health check on validation seeds gridlocked 164 of 192 RL episodes, while the
frozen baselines gridlocked 0 of 18 (Amendment 4 A). The diagnosis
(`rl/results/real_plan_study/diagnosis/DIAGNOSIS.md`) found no code bug but a design flaw: nothing
stopped the agent from starving a one-lane Baha approach, and that starvation locks the network
through a shared exit. Amendment 4 therefore fixed design v2 before any evaluation seed was used:

- **Max-red service guarantee (RL only).** For each vehicle phase p, a red-time threshold R_p is the
  sum of every other phase's maximum green plus the 30 s PT cap, each with 6 s of clearance:
  R_P1 = 159 s, R_P2 = 169 s, R_P3 = R_P4 = 184 s. If p has waited at least R_p and has demand, the
  mask allows only p. The baselines keep their own structural guarantees (fixed cycle or pressure), so
  the rule applies only to the RL. This asymmetry is reported with every comparison.
- **Observation rescaling** to the 200 m zone capacity (above), with no new sensor.
- **Reward v2:** the exit-lane term of v1 was removed, because it rose when vehicles were stuck on a
  blocked exit, and the insertion backlog B was added.
- **Replay target:** the replay buffer stores the executed action and the exact mask of the next
  state, and the target maximises only over valid actions.

A training-only deadlock termination was also proposed. A pre-training test showed that its trigger
never fired in a scripted locked episode, so it was withdrawn before any v2 training (Amendment 4
corrigendum). Amendment 4 G declared v2 the final design: after it, only demonstrable bugs could be
fixed, and Phase C would run on the v2 models whatever their health results.

**Two training arms.** Amendment 2 (b) found that in the earlier code the action mask replaced SB3's
ε-greedy step, so after warm-up the agent never explored (D-08 in Table 7). Two arms were therefore
trained with the same 16 seeds (4101–4116), paired by seed:

- **eps (primary):** with probability ε a uniformly random valid action, otherwise the masked argmax;
- **faithful (secondary):** the earlier behaviour without exploration after warm-up, reported
  descriptively only.

**Exploratory v3.** Phase C ended with no eligible candidate (Section 6). Amendment 5 then defined an
exploratory follow-up, v3, which cannot change the Phase C verdict
(`v3_exploratory/V3_PLAN.md`). It makes one change: a green that the max-red rule forced is
actuated with the replica's own extension test and frozen parameters (g_p 3 s, d_det 20 m), so the
forced phase is held while vehicles keep arriving, up to its maximum green. Everything else is v2.
v3 trained 16 eps-arm models with fresh seeds 5101–5116 and was evaluated on fresh seeds
20001–20020.

## 5.4 Experimental protocol

**Table 11.** Seeds and their roles (PREREGISTRATION §7, Amendments 1 and 5). A seed-novelty script
confirmed before the study that none of the new seeds had been used in any earlier result.

| Role | Seeds | Used for |
|---|---|---|
| Validation | 101, 102 | Baseline tuning, RL eligibility, health checks |
| Evaluation (Phase C) | 10001–10020 × 2 windows (n = 40 per cell) | The confirmatory test only |
| RL training (v1, v2) | 4101–4116 | SB3, torch and SUMO seeds |
| Training demand draws | 1 100 005–1 599 999 | Training episodes (disjoint from earlier studies) |
| σ probe / collapse probe | 1 100 000–1 100 004 / 1 100 005 | Reward scale; collapse check |
| RL training (v3) | 5101–5116 | Exploratory v3 only |
| Evaluation (v3) | 20001–20020 × 2 windows | Exploratory v3 only (Phase C seeds refused) |

**Eligibility and candidates.** An RL model is eligible if it is not collapsed (one executed action in
95 % or more of the probe decisions), has 0 validation gridlocks and 0 validation collisions or
teleports. Candidates are the eligible models that no other model or tuned baseline dominates on
validation car and tram delay; at most 3 are kept (PREREGISTRATION §4a).

**Metrics.** The primary metrics are the junction-zone car control delay (E3) and the tram delay,
measured by the existing `JunctionControlDelayTracker` (`rl/evaluation.py`). An episode is a
gridlock if fewer than 90 % of its scheduled cars arrive. Safety is checked with SUMO's junction
collision check in warn mode (which does not change the dynamics) and with per-link signal checks on
the 1 s state log: no green-to-red without yellow, no two conflicting links green, minimum and
maximum greens respected.

**Hypotheses.** For each candidate c, at main 1x and 2x, H1 tests whether c dominates the replica and
H2 whether c dominates MP+pTSP; H1-reverse and H2-reverse test the opposite. "X dominates Y" requires
three conditions, each reported separately: C1, the paired car-delay difference has a CI upper bound
below +0.5 s; C2, the paired tram-delay difference has a CI upper bound below 0; C3, X has no more
gridlocks than Y. Pairs are (seed, window), n = 40, with a Bonferroni level of 1 − 0.05/k for k
candidates. **Failure criterion (i)** is "no eligible RL candidate". 3x is descriptive.

## 5.5 Execution on Kaggle

Training and evaluation ran on Kaggle CPU notebooks (Amendment 3; D-13 in Table 7). The runners are
in `rl/cloud/`:

- `kaggle_bootstrap.sh` builds a Python 3.12.12 environment from `rl/requirements-lock.txt` with
  eclipse-sumo 1.27.1 and torch 2.14.0 (CPU), and stops on any version mismatch;
- `platform_check.py` showed, before Phase B, that Kaggle reproduces the golden regression, the 20
  verification episodes and the 112 tuning episodes byte for byte, so the Mac-tuned baselines stay
  valid;
- `phase_b_kaggle.py`, `phase_c_kaggle.py` and `v3_kaggle.py` run training and evaluation in sharded,
  resumable lanes; each completed unit pushes its CSVs and a manifest with sha256 values to the
  `kaggle-runs` branch.

RL training is not bit-identical across CPU types: the first float difference appeared after about
1 900 steps. Therefore every session first runs a determinism gate: it checks the CPU model
(`Intel(R) Xeon(R) CPU @ 2.20GHz`, the Phase B training CPU) and, for training, compares two
concurrent smoke runs with the Kaggle reference by log rows and parameter hashes. A session that fails
the gate runs nothing. This happened twice and is reported as a deviation: one Phase B session and the
first Phase C session of lane 0 landed on `AMD EPYC 7B12`, failed the gate before any run, and were
re-run on the Intel CPU. The GitHub token is stored in Kaggle Secrets and is never written to a file
or a log (`rl/cloud/README.md`).

Phase C evaluated 67 controllers (3 baselines, 16 + 16 v2 models and the 32 v1 models, the last
descriptively) in 2 scenarios × 3 densities: 402 units, 16 080 episodes, all on the Intel CPU. The v3
evaluation had 162 units (16 v3 models and the 3 baselines in all 6 cells, plus the 16 v2 eps models
in the 3 main cells for a seed-matched comparison).

## 5.6 Replay export and the Unity viewer

**Recorder.** `replay/record_realplan.py` re-runs one study episode with the unchanged episode core
and writes one replay folder in contract v1.1 (D-14, `replay/CONTRACT.md`):

- `manifest.json`: scenario, controller and model sha256, seed, window, density, versions, coordinate
  system, and the sha256 of every file;
- `vehicles.csv.gz`: one row per vehicle per 1 s step (position of the front bumper, heading, speed,
  lane);
- `signals.csv.gz`: the 21-character signal state and the phase label (P1–P4, PT, yellow, allred)
  per second;
- `events.csv`: tram and safety events, including each firing of the 60 s tram rule;
- `metrics.json`: metrics collected live in the recorded run, with a `stored_comparison` block. Any
  mismatch with the stored study value fails the export.

`replay/validate_replay.py` checks a folder against the JSON schemas, the sha256 values, the
transition rule (yellow 3 s then all-red 3 s) and conflicting greens. Two real-plan demo replays are
committed for the demo (`realplan_replica-3-20_main2x_20011_0809` and
`realplan_v3eps5107_main2x_20011_0809`). A replay is one deterministic episode, not a statistical
result.

**Unity viewer.** The viewer (`unity/`, Unity 6000.3.9f1, built-in render pipeline, no extra
packages) reads the network export once and one replay folder at a time:

- `ReplayLoader.cs` reads the files and checks every sha256; a failed check shows FAILED in the panel;
- `SumoCoordinates.cs` maps SUMO metres to Unity (x → x, y → z, origin from the manifest);
- `ReplayKinematics.cs` moves each vehicle along its lane path between the 1 s samples; checked on
  88 071 rows, the computed point is at most 0.011 m from the recorded position;
- `ReplayPlayer.cs` and `ReplayPlayerGui.cs` give play/pause, speeds 1x–60x, a time slider, a demo
  chooser and a panel with the scenario, controller, phase and recent events;
- `ReplayCameraController.cs` gives a watch mode (orbit, zoom, preset views, follow a tram) and a
  free-fly mode.

Lanes are lines, vehicles are boxes (passenger cars blue, trams orange, emergency vehicles red) and
signals are coloured spheres at the stop lines. Numbers are parsed with the invariant culture, so a
Turkish OS locale does not break parsing. Appendix B describes how to use the viewer.

## 5.7 Code organisation

**Table 12.** Main code locations in the project repository [22].

| Path | Content |
|---|---|
| `rl/real_plan_study/` | Study code: configuration, demand, detectors, scheduler, controllers, episode core, Gymnasium wrapper, masked DQN, training, tuning, verification and v2/v3 tests |
| `rl/cloud/` | Kaggle bootstrap, platform check, Phase B / Phase C / v3 runners, determinism references |
| `rl/evaluation.py` | Shared metric trackers and the golden regression check |
| `rl/results/real_plan_study/` | Pre-registration, tuning, frozen baselines, Phase C and v3 results, manifests |
| `sumo/v2s/`, `sumo/data/` | Network, signal programs, real signal plan and data sources |
| `replay/` | Contract, schemas, recorders, validator, network export, demo replays |
| `unity/` | Unity project: replay scripts, editor tools, EditMode tests |
| `tests/` | pytest suite, including the end-to-end tests (Section 6) |

# 6. Testing and Validation

This section lists the automated tests, the end-to-end scenarios and the requirement→test traceability. The full test inventory and the full matrix are in `docs/REQUIREMENTS.md` §3–§6; this section summarises them.

## 6.1 Test inventory

All pytest tests run with `python -m pytest -q` from the repository root, inside `rl/venv` with `SUMO_HOME` set. A *unit* test checks one function or class with stubs or synthetic data. An *integration* test uses several modules, a subprocess, SUMO, committed data or the Unity editor. An *end-to-end* test runs a whole chain from input to final output.

**Table 13.** Automated test inventory (source: `docs/REQUIREMENTS.md` §3).

| Test file | Tests | What it verifies | Type |
|---|---|---|---|
| `rl/real_plan_study/phase_c/test_phase_c.py` | 18 | seed guards, frozen `jobs.json`, runner refusals, candidate selection, paired CI, Clopper–Pearson, C1–C3 with Bonferroni, failure criteria | unit; integration |
| `rl/real_plan_study/v3/test_analyze_v3.py` | 19 | v3 analysis reproduces Phase C outputs byte for byte; input guards; forced-green diagnostics | unit; integration; end-to-end (analysis only, synthetic data) |
| `rl/real_plan_study/v3/test_v3.py` | 14 | v3 forced actuated green with a fake detector and stubbed TraCI | unit |
| `rl/real_plan_study/v3/test_v3_jobs.py` | 13 | frozen `jobs_v3.json`, seed guard, runner refusals | unit; integration |
| `rl/test_h.py` | 6 | legacy environment checks; smoke only under pytest (no `assert`) | integration (smoke) |
| `tests/test_e2e_realplan.py` | 2 | main-study end-to-end (Section 6.2) | end-to-end |
| `tests/test_e2e_golden.py` | 1 | legacy golden regression | end-to-end |
| `tests/test_realplan_static.py` | 1 | both real-plan programs, 45 states each: no conflicting moving links | unit (static) |
| `tests/test_legacy_env_script.py` | 1 | `python rl/test_h.py` exits 0 | integration |
| `tests/test_portability.py` | 3 | Windows guards: no EOL conversion of hashed inputs, LF-only demand, POSIX manifest paths | unit; integration |
| `tests/test_replay_validation.py` | 115 | every demo replay valid; no `stored_comparison` mismatch; Y3+AR3 transitions; greens within plan limits | integration |
| `tests/test_traceability.py` | 5 | the requirements document against the test markers | unit |
| Unity `ReplayPlaybackTests.cs` | 142 | scene network = `network.json`; replay integrity; junction entries only on green/yellow; interpolated path continuity; heading; boxes on the road | integration |

Standalone harnesses (`rp_verify.py`, `rp_v2_tests.py`, `rp_phase_b_tests.py`, `v3/v3_tests.py`, `rl/test_tram_routes.py`, `rl/test_v2_mask.py`) print PASS/FAIL and are not part of the pytest run. Their recorded results are in `VERIFICATION.md`, `PHASE_B_V2_TESTS.md`, `PHASE_B_TESTS.md` and `V3_TESTS.md`.

**Recorded runs.**

- macOS (reference machine, Altuğ, 2026-12-12): the full pytest suite passed, including both end-to-end tests.
- Windows 11 (PR #20 review, Abdullah): 186 passed, 2 failed, 1 skipped, 6 xfailed. The 2 failures are the two `test_e2e_realplan.py` cases. Causes: SUMO started from `PATH`, CRLF in a hashed file and in the generated demand file, and backslashes in two manifest paths. With `$SUMO_HOME/bin` on `PATH`, the episode itself reproduced the demo exactly. Portability fixes and `tests/test_portability.py` followed; the Windows re-run of the e2e test is **pending**.
- Unity EditMode (Windows 11, Unity 6000.3.9f1 batchmode, PR #20 review): 142/142 passed on 28 demo folders, 0 failed, 0 skipped.
- Five legacy `rl/test_h.py` tests are expected failures (xfail) on Windows only (`SETUP.md`, "Known issue (Windows)").

## 6.2 End-to-end scenarios

**Scenario 1 — main study (primary).** `tests/test_e2e_realplan.py` re-records the two committed real-plan demo episodes (replica:3:20 and v3_eps_5107; main scenario, 2x, seed 20011, window 0809). The chain is: frozen job and seed check → model sha256 check (RL) → demand generation → one SUMO episode on `sumo/v2s/` with the municipal plan, driven by the same episode code as the Kaggle runner → live metrics and per-second signal checks → replay export with built-in validation. The test asserts:

- exit code 0 and `validate_replay.py` VALID;
- no `stored_comparison` mismatch;
- the metrics of the committed demo: replica 24.21 s car delay, 2.57 s tram delay, 944 of 966 arrivals; v3_eps_5107 50.22 s, 4.17 s, 937 of 966;
- `events.csv`, `metrics.json` and the decompressed vehicle and signal files byte-identical to the committed files;
- every green within its minimum and maximum (PT 8–30 s is an assumption, Table 9).

Runtime on the reference Mac: 20.0 s and 27.3 s. Limit: the test covers one seed and window at 2x in the main scenario. The sensitivity scenario, 1x and 3x, and the fixed-time and MP+pTSP baselines have no end-to-end test.

**Scenario 2 — legacy golden regression.** `tests/test_e2e_golden.py` runs `python rl/evaluation.py`: one SUMO episode on the legacy network with the actuated controller (1x, seed 42, 08:00–09:00). It asserts `GOLDEN: PASS` with 821 arrivals, 20.65 s and 8.73 s. This is also the platform gate of the pre-registration (§10).

**Scenario 3 — analysis pipeline.** Two tests in `test_analyze_v3.py` run the v3 analysis from a synthetic runner output to its result files. No simulation runs.

## 6.3 Requirement→test traceability

Table 14 condenses the matrix in `docs/REQUIREMENTS.md` §4 (one row per requirement; the source has one row per requirement–test pair). "e2e" = `test_e2e_realplan.py`; "Demonstration", "Inspection" and "Analysis" follow the verification methods of `docs/STANDARDS.md`.

**Table 14.** Requirement→test traceability (condensed).

| Req. | Automated tests | Other verification |
|---|---|---|
| FR-01 | e2e; `test_replay_validation`; Unity scene/replay tests | — |
| FR-02 | e2e; `test_realplan_static` | — |
| FR-03 | e2e; `test_v3` (gap-out, max green); `test_replay_validation` (green limits) | Demonstration: `rp_verify.py`, 0 min/max-green violations |
| FR-04 | e2e; `test_realplan_static`; `test_replay_validation` (Y3+AR3) | Demonstration: `rp_verify.py`, 0 G→r without yellow |
| FR-05 | e2e; `test_replay_validation` | Demonstration: `rp_verify.py`, 0 PT starts without detection |
| FR-06 | `test_v3` (tram-force precedence) | — |
| FR-07 | e2e; `test_v3` (replica parameters, gap-out) | Demonstration: `rp_verify.py`; baseline invariance 112/112 |
| FR-08 | — | Demonstration: `rp_verify.py`; baselines byte-identical in v3 |
| FR-09 | e2e; `test_v3` (deferral, enforcement) | Demonstration: `rp_v2_tests.py` 22/22 (R = 159/169/184/184) |
| FR-10 | e2e; `test_v3` (mask); `test_v3_jobs` | Demonstration: σ_v2 = 12.9444, 0 invalid greedy actions |
| FR-11 | e2e; 11 tests in `test_v3`, `test_analyze_v3`, `test_v3_jobs` | — |
| FR-12 | e2e; 10 seed-guard tests (Phase C, v3) | — |
| FR-13 | 12 frozen-job tests (hash, tamper, regeneration) | — |
| FR-14 | e2e; golden e2e | — |
| FR-15 | e2e; `test_replay_validation` (gridlock Definition A) | — |
| FR-16 | 6 selection tests (Phase C, v3) | — |
| FR-17 | 9 statistics tests (paired CI, Clopper–Pearson, C1–C3, failure criteria) | — |
| FR-18 | 13 input-guard tests in `test_analyze_v3` | — |
| FR-19 | e2e; `test_replay_validation`; Unity | — |
| FR-20 | e2e; `test_replay_validation` (stored comparison) | — |
| FR-21 | Unity: path, heading, boxes, integrity | — |
| FR-22 | Unity: junction entry only on green/yellow | — |
| FR-23 | — | Demonstration: viewer controls (`unity/README.md`) |
| FR-24 (Legacy) | — | Demonstration: `test_ambulance_final.py`; FINAL_AUDIT item 5 |
| FR-25 (Legacy) | `test_legacy_env_script`; `rl/test_h.py` (smoke; xfail on Windows) | — |
| NFR-01 | e2e; golden e2e | — |
| NFR-02 | golden e2e; `test_portability` | Demonstration: Kaggle byte-identical check; Windows runs (e2e re-run pending) |
| NFR-03 | — | Demonstration: determinism and kill-and-resume tests |
| NFR-04 | e2e; 7 hash and byte-for-byte reproduction tests | — |
| NFR-05 | 6 hash, EOL and replay tests; Unity integrity | Inspection: `.gitattributes` |
| NFR-06 | — | Demonstration: Turkish locale (macOS), cp1254 Windows |
| NFR-07 | — | Inspection: `SETUP.md` |
| NFR-08 | — | Inspection: lock file, Unity version, Student licence |
| NFR-09 | — | Analysis: `COMPUTE_ESTIMATE.md` |
| NFR-10 | — | Inspection: provenance rules, PROVISIONAL headers |

Gaps (`docs/REQUIREMENTS.md` §6): FR-08, FR-23 and FR-24 have no automated test. FR-03–FR-05 are checked live in one 2x episode per controller only. Unity tests run outside pytest. NFR-02 on Windows waits for the e2e re-run.

## 6.4 Validation results

This subsection reports the results of the pre-registered evaluation (Phase C) and of the exploratory v3 study. Demand and network are PROVISIONAL (Section 7.1). The 3x density is a **3x demand stress test**, near saturation; every 3x car delay is reported together with its gridlock share. Sources: `rl/results/real_plan_study/phase_c/RESULTS_PHASE_C.md` and `rl/results/real_plan_study/v3_exploratory/RESULTS_V3.md`.

Two caveats apply to every RL-versus-baseline comparison in this subsection:

- **Max-red asymmetry.** Only the RL mask has the max-red service rule (R_p = 159/169/184/184 s). The baselines keep their own structural guarantees. In v3 the asymmetry is stronger: forced greens use the replica's extension rule, so v3 is partly a hybrid of the agent and the replica's actuation.
- **Information parity.** Near saturation, `mp:headlink` reads the next movement of the head vehicle. The RL observation does not contain this information (Amendment 2a).

### 6.4.1 Phase C: primary-question verdict

**The pre-registered RL failure criterion (i) is met: there is no eligible RL candidate.** The selection used the validation seeds only (101/102). It gave k_eps = 0 for the primary arm and k_faithful = 0 for the secondary arm. Each of the 32 v2 models gridlocked in at least 4 of its 8 validation episodes, so none met the eligibility condition "0 validation gridlocks". No model was collapsed, and no model had a collision or teleport.

Because there is no candidate, the confirmatory tests H1/H1-rev and H2/H2-rev (conditions C1–C3 with Bonferroni level 1 − 0.05/k) were not computed. Failure criteria (ii) and (iii) are not evaluable. As the plan requires, the evaluation stage still ran for all controllers: 402 of 402 units, 16 080 episodes, seeds 10001–10020 × windows 0809/1700, every unit on the required Intel Xeon CPU. These results are descriptive and do not change the verdict.

**Table 15.** Phase C, main scenario: car delay (E3) and tram delay, mean of 40 episodes for baselines; mean over the 16 per-model means for the RL arms (descriptive).

| Density | Controller | Car E3 (s) | Tram delay (s) | Gridlock episodes | Models with 0 gridlocks |
|---|---|---|---|---|---|
| 1x | replica:3:20 | 16.99 | 4.88 | 0/40 | — |
| 1x | mp:headlink | 14.98 | 4.97 | 0/40 | — |
| 1x | fixed-time (reference) | 60.96 | 0.76 | 0/40 | — |
| 1x | v2_eps (primary) | 124.6 | 10.44 | 8/640 | 11/16 |
| 1x | v2_faithful | 136.9 | 18.21 | 10/640 | 9/16 |
| 2x | replica:3:20 | 26.06 | 4.97 | 0/40 | — |
| 2x | mp:headlink | 24.81 | 5.33 | 0/40 | — |
| 2x | fixed-time (reference) | 65.06 | 0.76 | 0/40 | — |
| 2x | v2_eps (primary) | 186.5 | 5.63 | 634/640 | 0/16 |
| 2x | v2_faithful | 178.0 | 22.74 | 637/640 | 0/16 |
| 3x | replica:3:20 | 37.12 | 3.54 | 0/40 | — |
| 3x | mp:headlink | 71.66 | 4.88 | 0/40 | — |
| 3x | fixed-time (reference) | 82.89 | 0.76 | 0/40 | — |
| 3x | v2_eps (primary) | 300.9 | 5.73 | 640/640 | 0/16 |
| 3x | v2_faithful | 364.6 | 23.74 | 640/640 | 0/16 |

For 0/40 the Clopper–Pearson 95 % interval of the gridlock share is [0, 0.088]. The sensitivity scenario gives the same picture (for example, at 2x: replica 25.74 s, mp:headlink 24.00 s, v2_eps 180.2 s with 632/640 gridlocks).

**Reading of Table 15.**

- Both tuned baselines had 0 gridlocks in all 240 episodes each. `mp:headlink` has the lowest car delay at 1x and 2x. At 3x the replica is clearly better (37.12 s versus 71.66 s).
- The v2 RL models have 5–8 times the car delay of the baselines at 1x and gridlock in almost every episode at 2x and 3x. Their tram delay at 2x and 3x is close to the baselines, but this does not compensate for the car delay and the gridlocks.
- Fixed-time has the lowest tram delay (0.76 s) but the highest baseline car delay. It is a reference only.
- **Seed robustness.** No single v2_eps model met C1∧C2∧C3 against either baseline in any of the 40 seed-windows at 1x, 2x or 3x (fraction 0.000 for H1 and H2). The reverse direction holds often: the baseline dominates the model in a median of 84–85 % of seed-windows at 1x and 55–59 % at 2x.

**Safety.** Over all Phase C episodes (240 per baseline, 3 840 per RL arm): 0 normal-lane collisions, 0 teleports and 0 signal-check violations for every controller. Each v2 arm had 1 episode with a junction-internal collision warning. The 60 s tram rule fired in 145 v2_eps and 1 126 v2_faithful episodes and never in a baseline episode. The max-red rule fired about 21 300–22 700 times per arm and cell (16 models × 40 episodes).

### 6.4.2 v3: exploratory results

v3 was designed after the Phase C results were known (Amendment 5). **It is exploratory: no v3 result can overturn or qualify the Phase C verdict, and no v3 result is a confirmatory test.** A positive v3 finding is a hypothesis for a future, separately pre-registered study.

- **Eligibility.** All 16 v3 models were eligible (0 validation gridlocks, no collapse, no collision or teleport). The same Pareto rule as Phase C selected one candidate: **k_v3 = 1, v3_eps_5107** (validation: car E3 46.93 s, tram 5.13 s). Every other model was dominated by another model or by a baseline.
- **Against the baselines (seeds 20001–20020).** v3_eps_5107 dominates neither baseline at any density in either scenario. Its car delay is higher by about 20–25 s at 1x and 2x, and at 3x by 44–59 s (versus replica) and 23–25 s (versus mp:headlink). Its tram delay is not different at 1x and 2x (all confidence intervals include 0). At 3x **the replica dominates v3_eps_5107** in both scenarios (lower car delay, lower tram delay, equal gridlocks).
- **Against v2.** v3 removed most of the v2 gridlocks (Table 16). Car delay fell by 84–197 s, but tram delay rose by 3.7–9.7 s. The v3 models do not reach the baseline car delay.

**Table 16.** v3 (16 models pooled) against v2 and the baselines, main scenario, seeds 20001–20020 × 2 windows.

| Density | v3_eps car E3 (s) | v3_eps tram (s) | v3_eps gridlocks | v2_eps gridlocks | replica car E3 / tram (s) | mp:headlink car E3 / tram (s) |
|---|---|---|---|---|---|---|
| 1x | 36.76 | 14.33 | 0/640 | 2/640 | 17.28 / 4.80 | 15.15 / 4.85 |
| 2x | 48.90 | 15.28 | 0/640 | 631/640 | 26.03 / 4.75 | 24.86 / 5.27 |
| 3x | 92.94 | 13.65 | 91/640 (CP 95 % [0.116, 0.172]) | 640/640 | 37.19 / 3.86 | 73.11 / 5.50 |

The baseline values differ slightly from Table 15 because the seeds differ (20001–20020 versus 10001–10020). v3 safety: 0 collisions, 0 teleports, 0 signal-check violations and 0 internal collision warnings in all v3 evaluation episodes.

**Mechanism (forced-green diagnostics).** At 1x, 99 % of forced greens ended by gap-out and the median forced green was 8 s. At 3x, 57 % ended at maximum green and the median was 30 s. The tram delay accrued during forced greens was not recorded, so it is not estimated.

### 6.4.3 Summary of validation

- The implementation checks passed: 0 safety and signal violations in all Phase C and v3 episodes, determinism gates on Kaggle, and the end-to-end tests of Section 6.2.
- The primary research question has a pre-registered negative answer: no RL candidate was eligible, and the tuned classical baselines (replica:3:20 and mp:headlink) remain the best controllers in this study.
- The exploratory v3 design removed most RL gridlocks at 1x and 2x but did not dominate either baseline.
- These conclusions hold for synthetic, PROVISIONAL demand and an unverified network model. Section 8.1 assesses them against the proposal's success criteria.

# 7. Realistic Constraints and Ethics

This section covers the constraints the project worked under and the ethical questions it raises: provenance of the inputs (7.1), cost (7.2), security (7.3), privacy (7.4), ethics and safety (7.5), accessibility (7.6) and the use of AI tools (7.7). Table 17 at the end gives a summary.

## 7.1 Data provenance: PROVISIONAL network and demand

The project follows a written data-provenance rule (`CLAUDE.md`, "Data provenance rule"; NFR-10). Every real-world value carries its source, retrieval date and verification status. A missing value stays null; it is not replaced by a "typical" value. A result that depends on a synthetic or nominal input is labelled PROVISIONAL and is not presented as a real-world performance figure.

**What is real.**

- **Signal plan.** The phase structure, the 8 s minimum green and the per-phase maximum greens come from the municipal signal plan. Antalya Büyükşehir Belediyesi, Trafik Şube Müdürlüğü, sent it on 28.10.2026 as the answer to our CİMER information request of 01.10.2026 (`sumo/data/real_signal_plan/README.md`, image sha256 recorded). The values the plan does not give (Table 9) are assumptions, fixed before any run.
- **Speed limits.** 50 km/h on the car edges, with a source for each street (Section 5.1).
- **Tram timetable.** Weekday T3 Varsak→Müze times from the ANTALYAKART timetable page, retrieved 2026-09-28 (`sumo/data/SOURCES.md`). For the opposite direction the retrieval date and verification are recorded as pending. [UNVERIFIED: ask Altuğ — source of the Müze→Varsak times.]
- **One corridor figure.** The municipal noise action plan (EK-5, Table 3) gives an annual average daily traffic of 11 016 vehicles/day for a 930 m section of Meltem Bulvarı (`sumo/data/aadt_noise_action_plan.tsv`). It is a daily section total, not hourly, not per approach and without turning movements. It is recorded for context only; no demand level was rescaled with it.

**What is not real.**

- **Network.** The junction-only network was generated from OpenStreetMap with netconvert. The municipal drawing is schematic and gives no lane counts. On 2026-12-08 the modelled lane counts and the U-turn movements were checked remotely against online imagery (Google Earth 3D dated 2026-05-05, Apple Maps, a pre-tram 2015 Yandex panorama; Street View and Mapillary have no coverage). Neither could be verified: lane lines, arrows and sign faces are not readable, and trees cover two stop lines (`field_checks/lanes/REPORT.md`, `field_checks/uturn/REPORT.md`). This was not a site visit, and no site visit is planned. The network is PROVISIONAL, and the U-turn question is handled by the two scenarios of Section 5.1.
- **Car demand.** The per-movement base counts come from synthetic osmWebWizard demand, and the arrival process is uniform random (Section 5.1). They are not measured counts. Traffic counts were requested through CİMER but were not part of the answer. The demand is PROVISIONAL.
- **Density levels.** 2x and 3x are scalings of this synthetic base. Following the naming rule, 3x is called the "3x demand stress test", never "rush hour", and every 3x car delay is reported with its gridlock share.
- **Pedestrians.** Pedestrian groups 5–12 of the plan are not modelled (Table 9).

**Consequence.** All results in Section 6.4 are comparisons between controllers under the same PROVISIONAL inputs. They show how the controllers rank in this model. They do not predict delays at the real junction, and they do not show that any controller would perform the same way on the street. Section 8 repeats this limit next to the conclusions.

## 7.2 Cost

**Budget.** The project had a zero budget and used only free resources.

**Tooling.** The project needs only free tooling (NFR-08):

- SUMO 1.27.1 is open source (Eclipse Public License 2.0).
- The Python packages are pinned in `rl/requirements-lock.txt`. All are open source, and none needs a paid licence.
- Training and evaluation run on CPU only. No GPU was used: the policy is a small multilayer perceptron, and the measured runs report `device=cpu` (`COMPUTE_ESTIMATE.md` §1).
- The cloud runs used Kaggle's free CPU notebooks.
- The Unity editor 6000.3.9f1 runs under a Unity Student licence, a free educational licence valid until 2027-01-28.

**Compute.** Before the study, the compute was estimated from measured runs (`COMPUTE_ESTIMATE.md`; NFR-09). One evaluation episode took 9.1 s on an idle machine and 12.2–23.0 s with 8 in parallel, with a peak memory of 326 MB. One 200 000-step training run took a median of 66.0 min. The pre-registered study was estimated at about 17.7 core-hours, or about 37 core-hours with a 2x margin for reruns and debugging. A Kaggle runner starts a run only if it fits the 12 h session with a margin (`rl/cloud/README.md`). The executed work is described in Section 5.5.

**Data.** The signal plan was obtained through CİMER, the public information-request channel, at no charge.

**Not estimated.** The project did not estimate the cost of a field deployment. A deployment would need integration with the municipal signal controller and its detectors, a safety approval process and field calibration. These are outside the scope of a simulation study (Section 1.3).

## 7.3 Security

The system is offline. It has no server, no network service, no user accounts and no database. Authentication is therefore not applicable (Section 4.1). The relevant risks are integrity of the stored data and handling of the one credential the cloud runs need.

- **Integrity of artifacts.** Frozen job lists, reference files and replay files carry recorded sha256 hashes, and tests check them (NFR-04, NFR-05). `replay/validate_replay.py` checks a replay folder against the JSON schemas and its sha256 values (Section 5.6), and the Unity viewer marks a replay whose sha256 check fails as FAILED (FR-21). A changed or damaged file is therefore detected, not silently used.
- **Credential handling on Kaggle.** The Kaggle runners clone the repository and push results with a fine-grained GitHub token. The token is stored as a Kaggle secret, has only Contents read/write on this repository, and is read at run time by a git credential helper. It is not printed, logged or written to `.git/config` (`rl/cloud/README.md`).
- **Model files.** Trained models are loaded with Stable-Baselines3, which unpickles Python objects. Such files must only be loaded from the project's own repository or archive, never from an unknown source. The project loads only its own models, and model hashes are recorded (Table 8, item 3).
- **Deployment security (not addressed).** A real adaptive signal controller is part of critical infrastructure. Protecting the controller, its detectors and its communication link against tampering is required for any deployment. The project does not address it.

## 7.4 Privacy

The project processes no personal data.

- The car demand is synthetic. Vehicle IDs are generated identifiers, not plates or devices.
- No camera, phone or probe-vehicle data was collected or used.
- The CİMER answer is a technical document about the junction. It contains no personal data, and it was obtained through the legal information-request channel.
- The tram timetable and the noise action plan are public documents.
- The junction images in `field_checks/` are screenshots from public map services, stored with their source and image date. They were used only to check lane counts and U-turns. They remain subject to the terms of those services and are not used for any other purpose.
- The replay files contain only simulated vehicle positions, signal states and events.

A real deployment would change this. Detector data at a public junction can, in combination with other data, reveal the movement patterns of individuals. A deployment would therefore need a data-protection review under KVKK (Law No. 6698), with data minimisation and retention rules. The project does not address this.

## 7.5 Ethics and safety

**Honest reporting.** The main study was pre-registered (Section 5.4). Its hypotheses, selection rules and failure criteria were fixed before the test runs, and the frozen files are hashed. The primary result is negative: no RL candidate was eligible, and failure criterion (i) is met (Section 6.4.1). The report states this result directly and does not change the comparison after seeing the test outcomes, as the midterm report promised [24]. The exploratory v3 study is labelled exploratory and is kept apart from the pre-registered verdict.

**Fair comparison.** All controllers use the same scheduler, the same timing rules and the same raw sensing (information parity, Section 5.1). Two known asymmetries are stated next to the results: the max-red rule of the reward and Amendment 2a (the Max-Pressure baseline and the upstream counts use route information that a real loop detector cannot observe).

**Safety.** A signal controller is safety-critical. The project is simulation only; nothing is applied in the field. In simulation every controller runs the 3 s yellow and 3 s all-red after each green and respects the plan's minimum and maximum greens. Conflicting greens, minimum-green and maximum-green violations are counted automatically in every episode and must be 0. A shared 60 s tram backstop forces the tram phase if a tram has waited 60 s at its stop line (Section 5.1). Phase C and v3 recorded 0 collisions, 0 teleports and 0 signal violations (Section 6.4). These are properties of the simulation model only. They are not evidence of safety at the real junction, and no result in this report supports deploying the controller on a public road.

**Who is affected.** Changing signal timing moves delay between groups of road users. The study measures car delay and tram delay, and the RL reward's tram term and the shared 60 s tram backstop explicitly protect tram service, which carries many passengers per vehicle. It does not measure pedestrian or cyclist delay, because pedestrians are not modelled. A controller that looks good here could still lengthen pedestrian waits at the real junction. Emergency vehicles are not part of the real-plan study; the ambulance priority rule exists only in the Legacy configuration (FR-24).

**Responsible use of the municipal data.** The signal plan is used only for this research. It is stored in the repository with its source and date, and the report does not present the project's model as the municipality's system.

## 7.6 Accessibility

- **Viewer.** The Unity viewer is a research tool for a small team. In the scene, signal heads are coloured spheres and vehicles are coloured boxes with placeholder materials (`unity/README.md`). A text panel gives the same key information in words: the current phase number and name, the seconds in that state, the vehicle counts per type, a colour legend, the recent events and the integrity status ("manifest sha256: FAILED" is written as text, not only shown in red) (`unity/Assets/Scripts/Replay/ReplayPlayerGui.cs`). The state of each individual signal head, however, is shown by colour alone, which is not reliable for users with colour-vision deficiency. The requirements contain no accessibility requirement (for example a colour-blind-safe palette, keyboard-only control or screen-reader support), and none was tested. The colours are editable assets, so a colour-blind-safe palette can be added without changing the replay logic.
- **Junction users.** The plan's pedestrian groups are not modelled, so the study cannot say how the controllers affect pedestrians, including people with reduced mobility who need longer crossing times. Any real use would have to keep the municipal pedestrian timings.
- **Reproducibility as access.** The whole pipeline runs on free tooling and a normal laptop, and Appendix A lists the installation steps. Another student or researcher can therefore rerun the study without paid software or special hardware.

## 7.7 Use of AI tools

AI assistants were used for coding and writing support during the project, including help with code, tests, documentation and the drafting of this report. All numerical results in this report come from the repository's own runs and are traced to files in the repository (Sections 5 and 6). The team reviewed the AI-assisted work, and the project's provenance rule (Section 7.1) applies to it in the same way as to any other contribution.

**Table 17.** Summary of realistic constraints.

| Constraint | How the project handles it | Open point |
|---|---|---|
| Data provenance | Source, date and status for every real-world value; PROVISIONAL label on network and demand (NFR-10) | Measured traffic counts; verified lane geometry; Müze→Varsak timetable source |
| Cost | Zero budget; free tooling, CPU only, Kaggle free notebooks, Unity Student licence (NFR-08); compute estimated before the study (NFR-09) | No field-deployment cost estimate |
| Security | Simulation only, offline system; automatic count of conflicting-green and min/max-green violations (must be 0); sha256 checks on frozen and replay files; scoped token as a Kaggle secret | Controller and detector security in a deployment |
| Privacy | No personal data; synthetic demand; public or officially supplied documents | KVKK review for real detector data |
| Ethics and safety | Pre-registration; negative result reported; information parity with stated exceptions; 0 safety violations in simulation | No pedestrian model; no claim of real-world safety |
| Accessibility | Free, reproducible pipeline; text panel with phase, counts and integrity status; editable viewer colours | Signal heads shown by colour only; no accessibility requirement or test |

# 8. Conclusions and Future Work

## 8.1 Assessment against the proposal's success criteria

Section 1.2 repeated the four groups of success criteria from the proposal [23], and the midterm report [24] promised to assess them one by one. Table 18 does this. The criteria were written before the municipal plan arrived. The general-traffic and transit criteria are therefore assessed on the real-plan study, which is the project's final comparison. In that study the municipal replica (`replica:3:20`, a fully-actuated controller with proactive tram priority) takes the place of the proposal's "actuated baseline". The ambulance criterion can only be assessed on the Legacy studies, because the real-plan study has no ambulances. A Legacy result was produced in an earlier environment with known defects (Section 1.4) and does not carry over to the real plan.

**Table 18.** Proposal success criteria, target by target.

| Criterion (proposal) | Evidence | Result |
|---|---|---|
| 1a. Nominal (1x) car delay and queues ≥ 15 % better than the actuated baseline | Phase C: no eligible RL candidate (failure criterion (i)); the v2_eps models have 124.6 s mean car E3 against 16.99 s for the replica (Table 15). v3_eps (exploratory): 36.76 s against 17.28 s (Table 16). Queue length was not a pre-registered metric of the real-plan study. | **Not met.** RL is worse than the replica, not 15 % better. |
| 1b. Completed trips not more than 5 % lower | Not a pre-registered metric of the real-plan study; arrivals enter only through the gridlock definition (< 90 % of scheduled vehicles). | **Not assessed** as stated. |
| 1c. 2x and 3x: non-inferior delay (within 10 % or ± 0.5 s) and 0 gridlock | v2_eps gridlocks 634/640 at 2x and 640/640 at 3x (Table 15). v3_eps 0/640 at 2x but 91/640 at 3x, and its car delay is 20–25 s higher at 2x and 44–59 s higher at 3x than the replica's. | **Not met.** |
| 2a. Ambulance halt time ≥ 60 % lower (< 1.0 s in hard scenarios) | Legacy only. First ambulance study (full network, 1x and 2x, 8 ambulances/h): halt time 2.8–4.8 s with the rule off, 0.4–0.7 s with it on, for all three controllers, so every reduction is at least 75 % (each value with the rule on is ≤ 0.7 s and each value with it off is ≥ 2.8 s). Final-configuration study (1 920 episodes): ambulance zone time-loss lower by 6.7–10 s; the midterm reported 63.8–67.6 % lower time-loss [24]. The < 1.0 s aim for the hard (red-window) scenarios is not assessed in this report. | **Met in the Legacy environment** for halt time at 1x and 2x; the < 1.0 s aim for hard scenarios is **not assessed**; **not assessed** under the real plan. |
| 2b. General traffic delay rises by no more than 15 % | Legacy: car E3 paired differences within −0.28 to +0.15 s in the first study (except one gridlocked actuated episode at 2x) and ± 0.03 s in the final-configuration study. | **Met** (Legacy). |
| 2c. At least three training seeds | The ambulance rule is a runtime layer, not a trained component. The final-configuration study used one trained RL model (V3bD_w30_mg60_s0) and one classical controller. | **Not met** as stated. |
| 3. T3 service preserved without infinite hold; bounded stop-line waits | A shared 60 s backstop forces the tram phase for every controller (Section 5.1); it fired in 145 v2_eps and 1 126 v2_faithful episodes and never for a baseline. In Phase C every tram arrived in every baseline episode; in 628 of the 7 680 v2 RL episodes (both arms, both scenarios) at least one tram had not arrived by the end of the hour, 408 of them gridlocked episodes (`phase_c/per_episode.csv`). Mean tram delay: 3.5–5.3 s for the baselines, 5.6–23.7 s for v2 and 13.7–15.3 s for v3 (Tables 15, 16). The bound holds by construction; a measured maximum stop-line wait is not reported in the results. | **Met for the baselines.** For RL the wait is bounded by design, but gridlocks kept some trams from arriving. |
| 4a. A clean environment passes `rl/verify_env.py` | `SETUP.md` documents the check ("All checks passed."). Fresh Windows 11 venv: `pytest` 186 passed, 2 failed (the real-plan e2e test; re-run pending after the portability fixes), 1 skipped, 6 xfailed (Section 6.1). [UNVERIFIED: ask Altuğ — recorded `verify_env.py` result on a clean machine.] | **Partly met;** final evidence pending. |
| 4b. Every metric traces to a seed, a checkpoint and a route configuration | Frozen job lists with sha256 (FR-13, NFR-04); per-episode CSVs with unit, controller, training seed, scenario, density, seed and window (`phase_c/per_episode.csv`); replay manifests with commit and file hashes (Sections 5.5, 5.6). | **Met.** |
| 4c. Replays reproduce times, trajectories and phase decisions with zero discrepancy | The recorder fails the export if a metric differs from the stored study value; `tests/test_e2e_realplan.py` reproduces the committed demo replay exactly (macOS pass; Windows: the episode itself matched, the test re-run is pending) (Section 6.2). | **Met** on macOS; Windows re-run pending. |

**Engineering objectives.** The four engineering objectives of Section 1.2 are met. The SUMO model with the municipal phase plan, the baselines and the masked DQN agent, the frozen evaluation pipeline on Kaggle, and the replay export with the Unity viewer all exist and are covered by the tests in Table 14. The gaps of that table (Section 6.3) remain open.

## 8.2 Conclusions

1. **Primary research question.** Under the municipal phase plan, with equal sensing and the same objective, the pre-registered RL design did not match the tuned classical controllers. No RL candidate was eligible, and failure criterion (i) is met. The municipal replica and `mp:headlink` had 0 gridlocks in every Phase C episode and the lowest car delays. At 3x the replica was clearly the best controller.
2. **Exploratory v3.** Changing how forced greens end removed most RL gridlocks at 1x and 2x. The v3 candidate still dominated neither baseline, and at 3x the replica dominated it. This is a hypothesis for a new pre-registered study, not a result.
3. **Method.** Pre-registration, frozen job lists, determinism gates and byte-exact reproduction made a negative result clear and checkable. The project reports it as it is, as the midterm report promised.
4. **Engineering.** The project delivers a reproducible simulation of a real tram junction with its municipal phase plan, a test-covered evaluation pipeline that runs on free cloud CPUs, and a replay format with a Unity viewer.
5. **Validity.** All findings hold for synthetic, PROVISIONAL demand and a network whose lane geometry is not verified (Section 7.1). They rank controllers in this model; they do not predict performance at the real junction.

## 8.3 Future work

- **Real inputs.** Obtain measured traffic counts and turning movements (the CİMER answer did not include them), verify the lane counts and U-turn rules on site, and source the Müze→Varsak timetable. Then repeat the study with the PROVISIONAL label removed.
- **A new pre-registered study for v3.** Test the v3 hypothesis on fresh seeds, with the protocol fixed before any run.
- **Information parity.** Remove the head vehicle's next-movement information from `mp:headlink`, or give the same information to RL, so that Amendment 2a no longer applies. Give the baselines and RL the same service guarantee, so that the max-red asymmetry disappears.
- **Pedestrians.** Model pedestrian groups 5–12 and report pedestrian delay next to car and tram delay.
- **Emergency vehicles.** Re-evaluate the ambulance priority rule under the municipal plan, with several trained models and with halt time in hard scenarios reported.
- **Viewer.** Add colour-independent signal symbols and accessibility requirements with tests; carry over a measured frame-rate requirement.
- **Portability.** Re-run the real-plan end-to-end test on Windows after the portability fixes.
- **Scope extensions.** Coordination with neighbouring junctions and integration with real controller hardware remain outside this project; both need the security and privacy work of Sections 7.3 and 7.4 first.


# References

[1] P. Koonce *et al.*, "Traffic Signal Timing Manual," Federal Highway Administration, Rep. FHWA-HOP-08-024, 2008. [Online]. Available: https://ops.fhwa.dot.gov/publications/fhwahop08024/chapter5.htm

[2] X. B. Wang, K. Yin, and H. Liu, "Vehicle actuated signal performance under general traffic at an isolated intersection," *Transportation Research Part C: Emerging Technologies*, 2018, doi: 10.1016/j.trc.2018.08.002.

[3] C. Diakaki, M. Papageorgiou, V. Dinopoulou, I. Papamichail, and G. Malandraki, "State-of-the-art and -practice review of public transport priority strategies," *IET Intelligent Transport Systems*, 2015. [Online]. Available: https://ietresearch.onlinelibrary.wiley.com/doi/10.1049/iet-its.2014.0112

[4] W. Zhou, Y. Bai, J. Li, Y. Zhou, and T. Li, "Integrated optimization of tram schedule and signal priority at intersections to minimize person delay," *Journal of Advanced Transportation*, 2019.

[5] Y. Wadjas and P. G. Furth, "Transit signal priority along arterials using advanced detection," *Transportation Research Record: Journal of the Transportation Research Board*, 2003.

[6] P. Varaiya, "Max pressure control of a network of signalized intersections," *Transportation Research Part C: Emerging Technologies*, vol. 36, pp. 177–195, 2013, doi: 10.1016/j.trc.2013.08.014.

[7] T. Wongpiromsarn, T. Uthaicharoenpong, Y. Wang, E. Frazzoli, and D. Wang, "Distributed traffic signal control for maximum network throughput," in *Proc. 15th Int. IEEE Conf. Intelligent Transportation Systems (ITSC)*, 2012.

[8] H. Wei, G. Zheng, H. Yao, and Z. Li, "IntelliLight: A reinforcement learning approach for intelligent traffic light control," in *Proc. 24th ACM SIGKDD Int. Conf. Knowledge Discovery & Data Mining*, 2018.

[9] H. Wei, C. Chen, G. Zheng, K. Wu, V. Gayah, K. Xu, and Z. Li, "PressLight: Learning max pressure control to coordinate traffic signals in arterial network," in *Proc. 25th ACM SIGKDD Int. Conf. Knowledge Discovery & Data Mining*, 2019.

[10] P. Henderson, R. Islam, P. Bachman, J. Pineau, D. Precup, and D. Meger, "Deep reinforcement learning that matters," in *Proc. AAAI Conf. Artificial Intelligence*, 2018. [Online]. Available: https://arxiv.org/abs/1709.06560

[11] B. A. Nosek, C. R. Ebersole, A. C. DeHaven, and D. T. Mellor, "The preregistration revolution," *Proceedings of the National Academy of Sciences*, 2018.

[12] P. Alvarez Lopez *et al.*, "Microscopic traffic simulation using SUMO," in *Proc. 21st Int. Conf. Intelligent Transportation Systems (ITSC)*, 2018.

[13] V. Mnih *et al.*, "Human-level control through deep reinforcement learning," *Nature*, vol. 518, no. 7540, pp. 529–533, 2015, doi: 10.1038/nature14236.

[14] W. Genders and S. Razavi, "Using a deep reinforcement learning agent for traffic signal control," arXiv:1611.01142, 2016.

[15] J. Ault and G. Sharon, "Reinforcement learning benchmarks for traffic signal control," in *Proc. Neural Information Processing Systems Track on Datasets and Benchmarks 1 (NeurIPS Datasets and Benchmarks)*, 2021.

[16] A. Haydari and Y. Yilmaz, "Deep reinforcement learning for intelligent transportation systems: A survey," *IEEE Transactions on Intelligent Transportation Systems*, vol. 23, no. 1, pp. 11–32, 2022, doi: 10.1109/TITS.2020.3008612.

[17] C. Schneider, "Deep Q-learning in traffic signal control: A literature review," Delft University of Technology, Faculty of Technology, Policy and Management, n.d. [Online]. Available: https://repository.tudelft.nl/file/File_dd04ad92-3d98-4c41-998e-45c1c3b6fe01

[18] S. Lee, H. Lyu, Y. Gong, Y. Sun, and C. Deng, "MacLight: Multi-scene aggregation convolutional learning for traffic signal control," arXiv:2412.15703, 2024.

[19] Eclipse SUMO, "Traffic Lights," SUMO Documentation. [Online]. Available: https://sumo.dlr.de/docs/Simulation/Traffic_Lights.html (accessed Nov. 6, 2026).

[20] A. Raffin, A. Hill, A. Gleave, A. Kanervisto, M. Ernestus, and N. Dormann, "Stable-Baselines3: Reliable reinforcement learning implementations," *Journal of Machine Learning Research*, vol. 22, no. 268, pp. 1–8, 2021.

[21] OpenStreetMap contributors, "OpenStreetMap." [Online]. Available: https://www.openstreetmap.org/ (accessed Nov. 6, 2026).

[22] Blinding Lights Project Team, "blinding-lights," source code and technical records, GitHub repository. [Online]. Available: https://github.com/altugikiz/blinding-lights

[23] Blinding Lights Project Team, "CSE491 Project Proposal: Blinding Lights," Akdeniz University, Dept. of Computer Engineering, Oct. 2026.

[24] Blinding Lights Project Team, "CSE 491 Midterm Report — Blinding Lights: Adaptive traffic signal control and emergency/transit priority using deep reinforcement learning," Akdeniz University, Dept. of Computer Engineering, Nov. 7, 2026.


# Appendix A: Installation Guide

This guide summarises `SETUP.md` and `unity/README.md` in the repository [22]. Those files give the full commands, the expected outputs and the platform notes. Each step states on which platform it was tested. A step marked "not tested" is the usual equivalent of a tested step; nobody has run it on that platform.

## A.1 Requirements

**Table 19.** Software required by the project.

| Item | Version | Used for | Source of the pin |
|---|---|---|---|
| Git | any recent | Clone the repository | `SETUP.md` §1 |
| Python | 3.12.12 (tested) | Simulation, training, evaluation, replay export | `rl/requirements-lock.txt` header |
| Python packages | 37 pinned packages, for example gymnasium 1.3.0, stable-baselines3 2.9.0, torch 2.14.0, traci and sumolib 1.27.1 | RL, SUMO control, tests | `rl/requirements-lock.txt` |
| Eclipse SUMO | 1.27.1 | Traffic simulation | `SETUP.md` §3 |
| Unity Editor | 6000.3.9f1 | Replay viewer (optional) | `unity/ProjectSettings/ProjectVersion.txt` |

No GPU is needed. The repository is private, so the user needs a GitHub account with access to it.

## A.2 Clone the repository

```bash
git clone https://github.com/altugikiz/blinding-lights.git
cd blinding-lights
```

Git must authenticate over HTTPS, either with Git Credential Manager (part of Git for Windows) or with the GitHub CLI after `gh auth login`. Without credentials, Git stops with `could not read Username for 'https://github.com'`. Tested on macOS.

**Windows line endings.** Many files are checked byte for byte against recorded sha256 values. The root `.gitattributes` marks them `-text`, so Git does not convert their line endings. A clone made before these entries existed must re-create the affected paths once; `SETUP.md` §1 gives the commands for bash and PowerShell. A fresh clone does not need this step.

## A.3 Python environment

Use the lock file, not `rl/requirements.txt`. The short file does not install `yaml`, so the golden regression fails with `ModuleNotFoundError: No module named 'yaml'`.

```bash
python3 -m venv rl/venv
source rl/venv/bin/activate          # Windows: rl\venv\Scripts\activate
pip install -r rl/requirements-lock.txt
```

Tested on macOS arm64 with Python 3.12.12: the install is clean, `pip check` finds no broken requirements and `pip freeze` equals the lock. Linux, Windows and other Python versions are marked "not tested" in `SETUP.md`. On Linux, the default PyPI index may install a CUDA build of torch; the Kaggle bootstrap (`rl/cloud/kaggle_bootstrap.sh`) installs the CPU build instead.

## A.4 SUMO 1.27.1 and SUMO_HOME

Install SUMO through pip and pin both packages. Without the `sumo-data` pin, pip installs a newer `sumo-data`, and on macOS the `sumo` binary then does not start.

```bash
pip install eclipse-sumo==1.27.1 sumo-data==1.27.1
export SUMO_HOME="$(python -c 'import sumo; print(sumo.SUMO_HOME)')"
sumo --version                       # Eclipse SUMO sumo 1.27.1
```

In PowerShell, set the variable with:

```powershell
$env:SUMO_HOME = python -c "import sumo; print(sumo.SUMO_HOME)"
```

The code reads `SUMO_HOME` at import time and stops with `KeyError: 'SUMO_HOME'` if it is not set. `SUMO_HOME` also decides which SUMO binary runs. The setting lasts only for the current terminal; repeat it in every new terminal or add it to the shell profile. A framework install of SUMO on macOS also works; `SETUP.md` §3 gives its `SUMO_HOME` path and reports that the pip build and the framework build gave identical golden results.

**Windows long paths.** The `eclipse-sumo` package contains deeply nested files. On a Windows 11 machine with default settings, the install stopped with an `OSError` and was left partial. Before installing, either enable Win32 long paths (administrator rights, registry value `LongPathsEnabled`, see `SETUP.md` §3) or clone to a short path such as `C:\bl`.

**Windows non-UTF-8 locale.** The code now opens its text files as UTF-8. If an encoding error still appears (for example `UnicodeDecodeError` or SUMO's `invalid byte`), set `$env:PYTHONUTF8 = "1"` for the session and run again.

## A.5 Check the installation

Run the golden regression from the repository root, with the venv active and `SUMO_HOME` set:

```bash
python rl/evaluation.py
```

It runs one fixed episode (actuated(y3+skip), 1x, seed 42, 08:00–09:00, with trams) in about 6 s. The expected end of the output is:

```
  arrived                  821       821      0   PASS
  tram_delay_mean        20.65     20.65   0.05   PASS
  e3_mean                 8.73      8.73   0.05   PASS
  GOLDEN: PASS
```

SUMO progress lines, a `Retrying in 1 seconds` line and one `Vehicle 'veh555' is not known` error line are normal. Optional further checks:

```bash
python rl/verify_env.py                                   # ends with "All checks passed."
python -m pytest -q rl/real_plan_study rl/test_h.py       # 69 passed, 1 skipped
python -m pytest -q                                       # full suite, including tests/
```

On Windows, five legacy tests in `rl/test_h.py` are marked `xfail` because `sumo.exe` crashes under TraCI on the legacy network; the expected result of the second command there is 64 passed, 1 skipped, 5 xfailed. Do not run plain `pytest rl`: several analysis scripts in `rl/analysis/` call `sys.exit` and stop the collection. Section 8.1 (target 4a) discusses this check. [UNVERIFIED: ask Altuğ — recorded `verify_env.py` output on a clean machine.]

## A.6 Unity viewer (optional)

1. Install Unity Hub and the Unity Editor **6000.3.9f1**. The project uses the built-in render pipeline and no extra packages.
2. Keep the repository layout: the viewer reads `../replay/` relative to the `unity/` folder.
3. In Unity Hub, choose **Add → Add project from disk**, select the `unity/` folder and open it with 6000.3.9f1. The first open rebuilds `Library/` and takes a few minutes.
4. Open `Assets/Scenes/ReplayScene.unity` and press **Play**. The default replay `replay/demo/normal_1x_RL` loads and plays.

To run the viewer tests headless (Unity closed; adjust the Unity path):

```
"C:\Program Files\Unity\Hub\Editor\6000.3.9f1\Editor\Unity.exe" -batchmode -projectPath unity -runTests -testPlatform EditMode -testResults results.xml -logFile tests.log
```

On 2026-12-12 this run passed 142 of 142 tests over 28 demo replays (Windows 11, Unity 6000.3.9f1). No standalone player build is provided; the viewer runs inside the Unity Editor.

## A.7 Cloud runs (optional)

The study's training and evaluation ran on free Kaggle CPU notebooks (Section 5.5). `rl/cloud/kaggle_bootstrap.sh` sets up Python 3.12.12, the pinned packages, torch 2.14.0 for CPU and SUMO 1.27.1, and exits with an error on any version mismatch. The notebook needs a fine-grained `GITHUB_TOKEN` stored as a Kaggle secret (Section 7.3). The notebook cells for each stage are in `rl/cloud/README.md`. These runs are needed only to repeat the full study, not to use the results or the viewer.


# Appendix B: User Manual

This manual explains the three tasks a user does with the system: run an evaluation, record a replay and watch it in the Unity viewer. It assumes the installation of Appendix A: the venv `rl/venv` is active, `SUMO_HOME` is set and the commands run from the repository root. All commands come from the repository documentation (`SETUP.md`, `replay/README.md`, `rl/cloud/README.md`, `unity/README.md`).

## B.1 Run an evaluation

**One episode (golden regression).** The quickest evaluation is the golden episode:

```bash
python rl/evaluation.py
```

It runs one fixed episode and compares three metrics with stored values (Appendix A.5). `GOLDEN: PASS` means that the simulator, the packages and the code give the recorded result on this machine. On a mismatch the script raises `AssertionError: GOLDEN regression FAILED` and exits with a non-zero code.

**The full study.** The real-plan study ran on Kaggle CPU notebooks through the runners in `rl/cloud/`: `phase_b_kaggle.py` (training), `phase_c_kaggle.py` (selection and evaluation of 402 units, 16 080 episodes) and `v3_kaggle.py` (the exploratory v3 block). `rl/cloud/README.md` gives one notebook cell for each stage and the order of the stages. Each session first checks the CPU and re-runs reference episodes; if a check fails, the session pushes a report and stops, and the user restarts it. Completed units are skipped when a lane notebook runs again, so an interrupted lane can be resumed. A full repeat takes many core-hours (Section 7.2); a user who only wants the results does not need it.

**Read the results.** The results are committed in the repository:

- `rl/results/real_plan_study/phase_c/RESULTS_PHASE_C.md`: the pre-registered verdict (Section 6.4).
- `rl/results/real_plan_study/v3_exploratory/RESULTS_V3.md`: the exploratory v3 block.
- `rl/results/real_plan_study/phase_c/per_episode.csv`: one row per episode, with unit, label, controller kind, design, arm, training seed, scenario, density, seed, window, arrivals, the gridlock flag and the tram counts. The file holds v1 and v2 rows; filter on `design` before computing statistics.
- `rl/results/RESULTS.md`: the history of all earlier studies (Legacy).

Report 3x car delay together with its gridlock share, and call the 3x level the "3x demand stress test" (Section 7.1).

## B.2 Record a replay

A replay is one deterministic episode, not a statistical result. Use the result files of B.1 for performance conclusions.

**Real-plan episode.** `replay/record_realplan.py` records one evaluation episode from the frozen v3 job list (`jobs_v3.json`), which also contains the baseline controllers:

```bash
python replay/record_realplan.py --label replica-3-20 --scenario main --density 2x \
    --seed 20011 --window 0809 --out replay/demo/realplan_replica-3-20_main2x_20011_0809 \
    --work <scratch dir>
```

`--label` is a controller label of `per_episode.csv`, for example `replica-3-20` or `v3_eps_5107`. `--work` is a scratch folder for the generated demand files. For an RL label the script checks the model's sha256 against `eval/MODELS.json` before it loads the model. It runs the same episode code as the Kaggle runner and writes nothing under `rl/results/`. The two committed real-plan demos were made with this command.

**Earlier configuration.** `replay/record_episode.py` records episodes of the earlier final reference configuration (Legacy), for example:

```bash
python replay/record_episode.py --controller RL --scenario normal_1x --seed 8001 \
       --window 0809 --density 1x --ambulance none --out replay/demo/normal_1x_RL
```

`replay/make_demos.py` re-creates the full fixed set of 26 Legacy demos, and `replay/export_network.py` re-creates the network files in `replay/network/`.

**Validate a replay.** Run the standalone validator on every new folder:

```bash
python replay/validate_replay.py replay/demo/normal_1x_RL
```

It checks the JSON schemas, the CSV headers, the sha256 of every file listed in `manifest.json`, the 1 s time continuity, the length of the signal string (21 links) and that every vehicle lane exists in the network. Exit code 0 means VALID.

## B.3 Watch a replay in the Unity viewer

**Open.** Open `unity/` in Unity 6000.3.9f1, open `Assets/Scenes/ReplayScene.unity` and press **Play** (Appendix A.6). The default replay `normal_1x_RL` starts.

**Choose a replay.** Two ways:

- In Play mode, click **Choose demo…** in the top-left panel. The list shows every folder under `replay/demo/` that has a `manifest.json`. Click a folder to load it.
- In the Inspector, select the `ReplayPlayer` object, set **Replay Folder** (relative to `unity/` or absolute) or click **Browse replay folder…**, then click **Reload** in Play mode.

The repository has 28 demo folders: 26 Legacy demos (normal, dense, high and ambulance cases for the RL model and MP+pTSP) and the 2 real-plan demos `realplan_replica-3-20_main2x_20011_0809` and `realplan_v3eps5107_main2x_20011_0809`. Folder names keep the old scenario keys; `high_3x` is the 3x demand stress test.

**Playback.** Use **Play / Pause**, the speed buttons **1x 5x 20x 60x** (simulation seconds per real second) and the time slider at the bottom of the screen.

**Table 20.** Camera controls of the viewer. **Tab** switches between the two modes; a help box in the top-right corner shows the keys of the current mode.

| Watch mode (default) | Action | Free-fly mode | Action |
|---|---|---|---|
| Left mouse drag | Orbit around the target | Mouse | Look around |
| Mouse wheel | Zoom | W A S D | Fly |
| W A S D / arrow keys | Move the target | E / Q | Up / down |
| 1 / 2 / 3 | Top-down / oblique / street-level view | Shift | 4× faster |
| F | Frame the controlled junction | Esc | Release the cursor |
| R | Slow automatic orbit on/off | | |
| T | Follow the next tram; Esc stops following | | |

**What the screen shows.**

- **Lanes and junctions:** flat lines and thin outlines; tram tracks are orange.
- **Vehicles:** boxes; passenger cars blue, trams orange, emergency vehicles red.
- **Signals:** one sphere per signal link at its stop line. Bright green = `G` (priority green), dark green = `g` (permissive green), yellow = `y`, red = `r`. Any other state character is grey.
- **Panel:** scenario, controller, seed, density, ambulance on/off, contract version and integrity status; the note that a replay is one episode, not a statistical result; the current time; the phase name and the seconds in the current state; the vehicle counts with a colour legend; and the recent events (for example a tram at its stop line).

**Integrity check.** At load time the viewer checks the sha256 of every file in `manifest.json`. If a check fails, the panel shows **FAILED** and an error is written to the Unity console (FR-21). Do not use such a replay; re-create the folder from Git (Appendix A.2) or record it again.

**Edit-mode preview.** Without Play, click **Load preview** on the `ReplayPlayer` Inspector and drag **Time (s)** to see vehicles and signal colours in the Scene view at that second. **Clear preview** removes them; they are never saved into the scene.

## B.4 Troubleshooting

**Table 21.** Common problems and their fixes (from `SETUP.md` and `unity/README.md`).

| Symptom | Cause | Fix |
|---|---|---|
| `KeyError: 'SUMO_HOME'` or `Please declare the environment variable 'SUMO_HOME'` | `SUMO_HOME` not set in this terminal | Set it again (Appendix A.4) |
| `ModuleNotFoundError: No module named 'yaml'` | Packages installed from `rl/requirements.txt` | Install from `rl/requirements-lock.txt` |
| `OSError` during `pip install eclipse-sumo` on Windows | Windows path length limit | Enable long paths or clone to a short path (Appendix A.4) |
| `UnicodeDecodeError`, `'charmap' codec` or SUMO `invalid byte` | Non-UTF-8 Windows locale | `$env:PYTHONUTF8 = "1"` |
| Validator reports INVALID, or the viewer shows FAILED, after a Windows clone | Line endings converted by Git in an old clone | Re-create the hashed paths (`SETUP.md` §1) or make a fresh clone |
| pytest stops with INTERNALERROR | Plain `pytest rl` collects standalone scripts | Run `python -m pytest -q` from the root (uses `pytest.ini`) |
| `sumo` does not start on macOS (`dyld: Library not loaded`) | Newer `sumo-data` installed | Pin `sumo-data==1.27.1` |

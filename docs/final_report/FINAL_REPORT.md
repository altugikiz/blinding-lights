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

The approved proposal set four groups of success criteria [25]:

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

**Table 2.** Evolution of the project (sources: proposal [25], midterm report [26], repository files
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

The midterm report listed FR-1–FR-7 and NFR-1–NFR-5 [26]. The final list replaces them, because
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

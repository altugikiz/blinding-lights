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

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

Blinding Lights studies one signalized junction in Antalya, Meltem Bulvarı × Baha Sürelsan Caddesi,
which the T3 tram crosses in the median of Meltem Bulvarı. The Antalya Metropolitan Municipality sent
us the junction's signal plan in reply to a CİMER information request (answered 28 October 2026): four
vehicle phases with 8–55 s green limits and a tram phase on demand. The project asks: under this real
phase plan, can a deep Q-network (DQN) controller match or outperform a replica of the municipal fully
actuated controller with tram priority and an adapted Max-Pressure controller with proactive tram
priority (MP+pTSP), when all controllers use the same detector interface? Two asymmetries remain and are reported with every comparison: Max-Pressure reads the next movement of the head vehicle, and only the RL has the max-red service rule (Sections 5.1 and 5.3).

The system has four components: a SUMO 1.27.1 simulation of the junction; a Python control and
learning engine with the baselines, a masked DQN agent and runners for free Kaggle CPU notebooks; a
file-based data layer with sha256-checked results and versioned replay folders; and a Unity replay
viewer. The system runs locally and has no user accounts.

The study was pre-registered before any run. Every one of the 32 trained RL models of the final
design gridlocked in at least 4 of its 8 validation episodes, so the pre-registered failure criterion
(i), "no eligible RL candidate", was met. In the 16 080 evaluation episodes, at 1x demand the replica
and MP+pTSP gave mean junction-zone car delays of 16.99 s and 14.98 s; the 16 primary-arm models
averaged 124.6 s. An exploratory variant (v3) had no gridlock at 1x and 2x, but its candidate
dominated neither baseline. The software has 25 functional and 10 non-functional requirements traced
to verification methods (test, demonstration, inspection, analysis), including two end-to-end tests, a golden determinism regression and 175 Unity EditMode test
cases.

# 1. Introduction

## 1.1 Problem and need

At a signalized junction, green time for one approach is waiting time for the others. Actuated
control calls phases and extends greens within set limits from detector data [1], [2]. A tram adds a
second objective: a green given to the tram is taken from the other movements, so tram priority must
be judged on tram delay and car delay together [3], [4]. Proactive priority, which plans for a tram
before it reaches the stop line, needs an explicit statement of when the controller decides and with
which information [3], [5]. Reinforcement learning (RL) is a frequently proposed alternative, and
several studies report gains over classical controllers [8], [9]; other work warns that seeds,
implementation details and evaluation choices can change such comparisons [10].

Our study area is the junction of Meltem Bulvarı (east–west) and Baha Sürelsan Caddesi (north–south)
in Antalya, near Akdeniz University. The T3 tram crosses it in both directions in the Meltem median.
The Traffic Branch Directorate of Antalya Metropolitan Municipality answered our CİMER request
(submitted 1 October, answered 28 October 2026) with the signal plan. It describes the junction as
fully adaptive: an approaching tram gets a tram phase on demand, and otherwise loop detectors adjust
the greens within the limits in Table 1.

**Table 1.** Municipal phase plan (source: `sumo/data/real_signal_plan/README.md`, transcribed
from the municipal drawing).

| Phase | Served movement | Green signal groups | Min green (s) | Max green (s) |
|---|---|---|---:|---:|
| P1 | Meltem west approach | 1, 7, 9, 11, 12, 14 | 8 | 55 |
| P2 | Meltem east approach | 2, 5, 7, 8, 11, 15 | 8 | 45 |
| P3 | Baha Sürelsan south approach | 3, 5, 7, 9, 10 | 8 | 30 |
| P4 | Baha Sürelsan north approach | 4, 5, 6, 9, 11 | 8 | 30 |
| PT (tram) | Tram and the Meltem through groups | 1, 2, 13 | not given | not given |

The plan does **not** give yellow or all-red durations, cycle length, tram-phase limits, detector
positions, traffic counts, lane counts or U-turn movements; these are documented assumptions (Section
5.1). The CİMER answer contained no traffic counts or turning movements, so the car demand is
synthetic.

The study addresses the need for a controlled evaluation: before arguing for a learning controller at this junction, one must
show, under its own phase plan and with a shared detector interface, whether such a controller beats
the logic the municipality already describes. The stakeholders named in the proposal are the
supervisor and intelligent transportation system researchers who need verifiable evidence,
reproducible pipelines and a visual explanation of the controllers' decisions.

## 1.2 Objectives and success criteria

The approved proposal set four groups of success criteria [23]:

- **General traffic:** in paired 3 600 s nominal tests, mean junction-zone car delay (E3, 200 m
  zone) and approach queues at least 15 % better than the actuated baseline, without losing more
  than 5 % of completed trips; at 2x and 3x demand, non-inferior delay (within 10 % or ±0.5 s)
  and zero gridlock episodes.
- **Emergency priority:** at least 60 % lower mean ambulance halting time (aiming for < 1.0 s
  in hard scenarios), with general traffic delay rising by no more than 15 %, over at least
  three training seeds; individual approach queues must remain bounded to prevent directional
  starvation.
- **Public transit:** T3 service preserved without infinite hold, with bounded stop-line waits.
- **Reproducibility and demonstration:** a clean environment passes `rl/verify_env.py`; every
  reported metric traces to a seed, a model checkpoint and a route configuration; replay files
  reproduce simulation times, trajectories and phase decisions with zero discrepancy.

The midterm report stated that the targets need a target-by-target assessment before any final success claim; Section 8.1 gives it. After the municipal
plan arrived, the central experiment was redefined and pre-registered
(`rl/results/real_plan_study/PREREGISTRATION.md`, commit `4134609`, committed alone before any
implementation or run). Its question (§1) is:

> Under the real municipal phase plan of the Meltem Bulvarı × Baha Sürelsan junction, can RL
> match or beat (a) a replica of the municipal fully-actuated controller with proactive tram
> priority and (b) the adapted classical baseline MP+pTSP, when all controllers receive the
> same detector information and are judged on the same objective (car delay, tram delay,
> gridlock)?

The parity is not complete: Max-Pressure reads the next movement of the head vehicle, which the RL
observation lacks, and only the RL has the max-red service rule (Sections 5.1 and 5.3).

RL counts as failed (§11) if (i) no RL candidate is eligible; (ii) no candidate passes the dominance
test against either baseline in a primary cell; or (iii) a baseline dominates every candidate at both
primary densities. The engineering objectives are:

1. a reproducible SUMO model of the junction with the municipal phase plan (FR-01–FR-05);
2. baselines and a masked DQN agent that obey the same timing and safety rules (FR-06–FR-11);
3. an evaluation pipeline with frozen seeds and job lists, sha256 checks and the pre-registered
   statistics (FR-12–FR-18), runnable on free cloud CPUs with a determinism gate (NFR-01–NFR-04);
4. a replay export with a validated file contract (FR-19, FR-20) and a Unity viewer (FR-21–FR-23).

## 1.3 Scope

**In scope.** One junction in SUMO; cars and the T3 tram; the municipal phase plan with documented
assumptions; three densities (1x, 2x and the 3x demand stress test); controller comparison on matched
seeds; recorded replays and their playback in Unity.

**Out of scope** (as in the proposal): real signal hardware, live sensor interfaces, multi-junction
coordination, pedestrian optimization and medical outcome modelling. The network has no pedestrian
crossings, so pedestrian groups 5–12 are not modelled. There are no user accounts, login, user data,
API or database (Section 4.1).

## 1.4 Changes since the proposal and the midterm report

The topic, the team and the roles are unchanged. Table 2 lists what changed.

**Table 2.** Evolution of the project (sources: proposal [23], midterm report [24], repository files
named in the right column). The statements about the midterm report [24] were checked against the
team's copy of the midterm report (submission date 7 Nov 2026).

| Item | Proposal (Oct 2026) | Midterm (7 Nov 2026) | Final (Dec 2026) |
|---|---|---|---|
| Signal phases | 3 green phases from the SUMO network, 3 s yellow | 3 s yellow + 3 s all-red | Municipal plan: P1–P4 + PT, 8 s min green, plan max greens (`PREREGISTRATION.md` §2) |
| Baselines | SUMO actuated program, Max-Pressure | Actuated, Max-Pressure and its tram-priority variant | Municipal replica (fully actuated, proactive tram priority), MP+pTSP (headlink), fixed-time reference |
| RL agent | DQN, 28–38 features; actions = the 3 green phases | 29-feature reference, 3 actions | Masked DQN, Discrete(5) {P1, P2, P3, P4, PT}, 31 features (v2); v3 exploratory |
| Ambulances | Priority layer in scope | Final ambulance study, 1 920 episodes | Not part of the real-plan study (`PREREGISTRATION.md` §5); the rule remains in the legacy configuration (FR-24) |
| Viewer | Unity planned | Not started | Unity 6000.3.9f1 viewer; 175/175 EditMode test cases pass in batchmode (PR #29; earlier 147/147 in the Editor and 142/142 in batchmode) |
| Requirements | FR-1–5, NFR-1–3 | FR-1–7, NFR-1–5 | FR-01–25, NFR-01–10 (`docs/REQUIREMENTS.md`) |
| Compute | Not stated | Developer Mac | Kaggle CPU notebooks with a determinism gate (D-13, D-14) |

As the midterm said, new runs are reported separately and do not replace archived comparisons. The
studies before the real-plan study are kept unchanged and labelled **Legacy** (`docs/REQUIREMENTS.md`
"Scope"); the midterm's ambulance results belong to them.

## 1.5 Structure of the report

Section 2 reviews related work; Section 3 states the requirements; Section 4 presents the
architecture, UML diagrams, design decisions and standards; Section 5 the implementation; Section 6
the tests, traceability and validation; Section 7 realistic constraints and ethics; Section 8 the
conclusions, the target-by-target assessment and future work. Appendix A is the installation guide
and Appendix B the user guide.

# 2. Related Work

## 2.1 Deep reinforcement learning for signal control

The deep Q-network (DQN) made deep Q-learning stable with experience replay and a separate target
network [13]. IntelliLight applied deep Q-learning to phase selection in a SUMO intersection and beat
fixed-time and other baselines on synthetic demand [8]. Genders and Razavi built a deep RL
phase-selection agent for an isolated SUMO intersection [14], the same basic set-up as ours.
PressLight uses pressure as the DQN reward and reported shorter travel times than classical
Max-Pressure in its scenarios [9]. Surveys describe RL signal control as extensively studied [16], and
a systematic review names deep Q-learning as the most common method, with much agent design done by
trial and error [17]. The RESCO benchmark compared fixed-time, Max-Pressure, greedy and RL controllers
in SUMO scenarios with realistic signal layouts; a distributed deep Q-learning approach often beat
earlier algorithms [15]. A known risk is instability: in [18], off-policy methods such as IDQN showed
robust early performance and then tended to collapse.

## 2.2 Max-Pressure control

Max-Pressure selects the phase whose movements have the largest pressure, computed from inbound and
outbound queues and saturation flows; under its model assumptions it stabilizes a network for any
demand inside the capacity region [6]. Back-pressure control reached network capacity under its
model, with shorter queues than SCATS in simulation [7]. Max-Pressure is therefore a strong,
well-founded baseline that needs only local queue data.

## 2.3 Actuated control

The FHWA Traffic Signal Timing Manual describes actuated control: detector calls, minimum and maximum
green, and gap-based phase termination [1]. The delay-minimizing critical headway depends on demand
[2], so an actuated controller's extension setting must be stated with the demand it was tuned for.
Our municipal replica follows this logic, with its parameters tuned on validation seeds only
(Section 5.2).

## 2.4 Public transport and tram signal priority

Diakaki et al. classify public transport priority as reactive, proactive or conditional, and note
that proactive strategies need extra predictions such as dwell time [3]. Wadjas and Furth showed that
advanced detection improved light-rail travel time and regularity on a Boston corridor [5]. Zhou et
al. optimized tram timetable and signal priority together and lowered average person delay [4].
These works support two choices here: priority is evaluated on tram and car delay together, and the
tram detection distance is part of the controller definition.

## 2.5 Simulation, reproducibility and pre-registration

SUMO models individual vehicles and public transport in one scenario and allows external signal
control [12]. Henderson et al. showed that seeds, hyperparameters and implementation details can
change measured deep RL performance, so multiple runs and uncertainty must be reported [10]. Nosek et
al. describe pre-registration: recording hypotheses and the analysis plan before the data are seen,
so that confirmatory and exploratory analyses can be told apart [11].

## 2.6 Position of this project

The contribution is not a new algorithm. It is a pre-registered comparison, with a shared detector interface, of a
DQN controller with two tuned classical baselines at a real tram junction under its municipal phase
plan, with the negative result reported in full (Table 3). Two asymmetries remain (Sections 5.1 and 5.3).

**Table 3.** Related systems and the gap this project addresses.

| System / work | What it does | Difference in this project |
|---|---|---|
| SUMO actuated control [1], [19] | Extends greens by detector gaps within limits | Replaced by a replica of the municipal logic with tuned gap and detector distance and proactive tram priority |
| PressLight [9] | DQN with a pressure reward on arterials | Single junction with a tram phase; RL judged against Max-Pressure with the same detector interface (Max-Pressure also reads the head vehicle's next movement) |
| Max-Pressure [6], [7] | Phase choice by queue pressure | Adapted to the plan's four vehicle phases plus proactive tram priority (MP+pTSP) |
| RESCO benchmark [15] | Standard SUMO scenarios, many controllers | Real municipal plan, tram, pre-registered decision rule and failure criteria |
| Tram priority studies [3]–[5] | Reactive and proactive priority logic | The same tram detection (100 m) and 60 s backstop for every controller |

# 3. Requirements

## 3.1 Method

The requirements are kept in `docs/REQUIREMENTS.md` with the same IDs. Each one restates something
the repository already specifies or implements and names its source file; none was added without
code or a document behind it. The statements use "shall" in the style of ISO/IEC/IEEE 29148, without
a conformance claim (Section 4.6). Verification methods are **Test** (pytest or Unity EditMode),
**Demonstration** (a harness run with a recorded result), **Analysis** (recorded measurements) and
**Inspection** (reading the named file), abbreviated T, D, A and I in Tables 4 and 5. `tests/test_traceability.py` checks that every ID is unique,
that every *Test* requirement has a test, that every `@pytest.mark.req(...)` marker names a defined
ID, and that matrix and markers list the same pairs (matrix: Section 6.3).

**Scope labels.** *Main study* is the real-plan study on `sumo/v2s/` and the replay and Unity layer
that shows it. *Legacy* marks items from the environments before the real-plan study, kept for
regression only.

## 3.2 Functional requirements

**Table 4.** Functional requirements, condensed (source: `docs/REQUIREMENTS.md` §1, with the full
statements and source files).

| ID | Requirement (condensed) | Verif. |
|---|---|---|
| FR-01 | Simulate the junction with the T3 tram in SUMO 1.27.1 on `sumo/v2s/` (car speed limits 50 km/h). | T |
| FR-02 | Provide the plan as two SUMO programs (main with U-turn links, sensitivity without) with P1–P4 and PT, and no conflicting moving links in any state. | T |
| FR-03 | P1–P4 greens last 8 s to their maximum (55/45/30/30 s); decisions only in green, at 8 s then every 5 s, the last step ending exactly at the maximum. | T, D |
| FR-04 | Every phase change runs yellow 3 s then all-red 3 s, with no decision in the transition. | T, D |
| FR-05 | A tram is detected within 100 m; PT only while detected, 8–30 s; after a 30 s cap PT waits until another phase is served. | T, D |
| FR-06 | A tram stopped within 12 m with ≥ 60 s wait forces PT at the next decision, with precedence over every other rule. | T |
| FR-07 | Municipal replica: cyclic P1→P4, skip empty phases, gap-based extension, PT on detection after 8 s; frozen g_p = 3 s, d_det = 20 m. | T, D |
| FR-08 | Fixed-time (55/45/30/30 s, PT on detection) and MP+pTSP (headlink, proactive PT, D = 100 m) baselines. | D |
| FR-09 | Max-red rule (R_p = 159/169/184/184 s) enforced for RL only; shadow mode for baselines. | T, D |
| FR-10 | v2 RL: masked DQN, Discrete(5), 31 features, pre-registered mask, reward (−in − backlog − 29·n_tram)/12.9444, 200 000 steps, valid-only exploration. | T, D |
| FR-11 | v3: a max-red-forced green is extended with the replica's test; with the flag off it equals v2; seeds 5101–5116. | T |
| FR-12 | Disjoint seed sets enforced in code; evaluation seeds only from frozen job lists, never in a dry run. | T |
| FR-13 | Job lists frozen by sha256; tampered lists refused; generators reproduce them byte for byte. | T |
| FR-14 | Car delay = junction-zone control delay E3 (200 m); tram delay from the same tracker; arrivals from tripinfo. | T |
| FR-15 | Gridlock iff arrived cars < 0.9 × the demand file's vehicle count (Definition A). | T |
| FR-16 | Candidate selection: eligible, non-dominated, at most 3 by validation car delay; collapsed models flagged. | T |
| FR-17 | Dominance = C1 ∧ C2 ∧ C3 with paired t intervals at 1 − 0.05/k; Clopper–Pearson, seed robustness and failure criteria reported. | T |
| FR-18 | The v3 analysis writes nothing if its input is incomplete or inconsistent. | T |
| FR-19 | Replay export per contract v1.1, schema-valid, sha256-matched, 1 s signals, only network lanes. | T |
| FR-20 | Every `metrics.json` field is collected live; a mismatch with the study CSV fails the export. | T |
| FR-21 | Viewer loads network and replay, maps SUMO to Unity coordinates, draws lanes, vehicles and signal heads, moves vehicles along lane shapes, marks a failed sha256 check FAILED. | T |
| FR-22 | In playback a vehicle enters a junction lane only on `G`, `g` or `y`. | T |
| FR-23 | Viewer: play/pause, speeds 1x/5x/20x/60x, previous/next event, a time line that can be clicked and dragged, a demo list of every `replay/demo/` folder with a `manifest.json`, watch and free-fly cameras; every playback and interface action has its own key, not used by the camera. | T, D |
| FR-24 (Legacy) | Ambulance priority rule (action mode) overrides the controller's action without writing the signal; trams are postponed while an ambulance is served. | D |
| FR-25 (Legacy) | Legacy environment `rl/tls_env.py`: yellow 3 s, min green 10 s, max green via masks, zone pressure equal to sumo-rl's. | T |

## 3.3 Non-functional requirements

**Table 5.** Non-functional requirements, condensed (source: `docs/REQUIREMENTS.md` §2); all main
study scope.

| ID | Requirement (condensed) | Verif. |
|---|---|---|
| NFR-01 | Deterministic: the golden regression gives 821 arrivals, tram delay 20.65 s and E3 8.73 s; evaluation stops if it fails. | T |
| NFR-02 | A platform reproduces the golden regression before its results are used; episodes are identical across macOS, Kaggle (and Windows for the golden run). | T, D |
| NFR-03 | RL training is deterministic on one platform, also after kill-and-resume; all models of a study come from one platform. | D |
| NFR-04 | Frozen artifacts match their sha256; the analysis reproduces the Phase C outputs byte for byte. | T |
| NFR-05 | Hashed files are stored byte-exact (no line-ending conversion). | T, I |
| NFR-06 | Text I/O is UTF-8 regardless of the OS locale. | D |
| NFR-07 | Windows installation works despite the 260-character path limit. | I |
| NFR-08 | Only free tooling is needed. | I |
| NFR-09 | The study fits its measured compute budget; a Kaggle run starts only if it fits the 12 h session. | A |
| NFR-10 | Every real-world value has source, date and status; synthetic-input results are PROVISIONAL ("3x demand stress test"). | I |

## 3.4 Changes from the midterm requirements

The final list replaces the midterm's FR-1–FR-7 and NFR-1–NFR-5 [24], because the real-plan study
changed the phases, the baselines and the agent (Table 2). The comparison runs (midterm FR-1) map to
FR-07, FR-08, FR-10, FR-12 and FR-17; timing and priority (FR-2) to FR-03–FR-06 and FR-09; metrics
(FR-3) to FR-14, FR-15, FR-19 and FR-20; replay export (FR-5) to FR-19 and FR-20; the viewer (FR-6,
FR-7) to FR-21 and FR-23; identifiers, transitions and the 200 m zone (NFR-1–NFR-3) to FR-13, FR-04,
FR-14 and NFR-04. Ambulances (FR-2, FR-4) remain only as FR-24 (Legacy). Not carried over: a separate
restart control and a metrics display in the viewer, the planned ≤ 0.1 m position error (midterm
NFR-4; FR-21 and FR-22 check path continuity and junction entry instead) and the planned ≥ 30
frames/s at 1080p (NFR-5; not measured).

## 3.5 What the requirements do not cover

The system has no end users, so no requirement covers accounts, authentication, an API or a
database. Persistent storage is versioned files in git (Section 4.1, NFR-04, NFR-05). Pedestrians,
real signal hardware and multi-junction coordination are out of scope (Section 1.3).

# 4. Design

## 4.1 Architecture

The system has four components and two interfaces (Figure 1). The diagrams in this section are
UML 2.5 diagrams kept in `docs/uml/`. Their sources are PlantUML files, and every element and arrow
is backed by a file reference listed in `docs/uml/README.md` "Evidence".

1. **Simulation environment:** SUMO 1.27.1 with `sumo/v2s/`, the two real-plan signal programs
   and the generated demand (`rp_demand.py`, calling `rl/make_v2_demand.py`).
2. **Control and learning engine:** `rl/real_plan_study/` (episode loop `rp_episode.py`, scheduler
   and action mask `rp_scheduler.py`, baselines, masked DQN, training, Phase C and v3 evaluation and
   analysis) and the Kaggle runners in `rl/cloud/`.
3. **Data layer:** replay recorder (`replay/record_realplan.py`), network export
   (`export_network.py`), validator (`validate_replay.py`), replay folders, result files, models and
   the git repository.
4. **Client:** the Unity 6000.3.9f1 replay viewer in `unity/`.

The engine and the recorder control SUMO through **TraCI**, SUMO's socket interface [12]. The viewer
reads only files that follow **replay contract v1.1** (`replay/CONTRACT.md`, `replay/schema/`) and
never talks to SUMO or the engine, so it stays outside every result (D-16).

![Figure 1. UML component diagram: four components and two interfaces (TraCI and replay contract v1.1). Source: docs/uml/component.puml.](../uml/component.svg){width=16cm height=7.45cm}

**Figure 1.** Component diagram (`docs/uml/component.svg`). A slide version without file lists is
`docs/uml/component_overview.svg`.

**Persistent storage.** Data are versioned files in git, not a database: replay folders
(`replay/demo/`), result CSVs and reports (`rl/results/`), frozen job lists and manifests with
sha256 values, and the trained models. The Kaggle runners push outputs to the branch `kaggle-runs`;
the analysis reads them with a sha256 check. Hashed files are stored byte-exact (NFR-05).

**Authentication.** The system has no end users, accounts or personal data (Section 3.5), so
authentication is not applicable. The only credential is a GitHub token kept in Kaggle Secrets and
used only to push results (`rl/cloud/README.md`; D-13).

## 4.2 Component responsibilities

**Simulation environment.** Moves vehicles and trams second by second and applies the signal
state the engine sets; it decides nothing. Inputs: network, signal programs and the episode's demand
file (`rp_config.py`), PROVISIONAL (Section 7.1).

**Control and learning engine.** An episode advances in 1 s steps. At each decision the scheduler
computes the valid phases from the plan limits, tram rules and max-red rule and passes a mask
(FR-03–FR-06, FR-09); the controller picks one valid phase; the scheduler runs yellow and all-red
before the next green (FR-04). The same scheduler serves every controller (D-09). The engine computes
the metrics at episode end (FR-14, FR-15). Training uses the same episode core through a Gymnasium
wrapper (`rp_env.py`); evaluation uses it directly.

**Data layer.** The recorder runs one episode with the study's own episode code
(`v3_episode.run_spec`), collects every metric live, compares it with the stored CSV and writes a
replay folder (FR-19, FR-20). The validator needs only the Python standard library.

**Client.** The viewer loads the network and one replay, checks the sha256 values, draws the roads,
the vehicles and one traffic light per signal link, and plays the episode with interpolated motion
(FR-21–FR-23). Vehicles are low-poly models scaled to the replay's length and width: Kenney CC0 car
models (also the ambulance and the traffic lights) and a tram model generated for the project; a UI
Toolkit panel shows the signal states, the events and the playback controls (`unity/README.md`).

## 4.3 Behaviour

Figure 2 shows one RL evaluation episode recorded as a replay: sha256-checked model load, SUMO
start, the 1 s step loop with mask → masked DQN → phase, then metrics, replay export, schema check
and validator. It shows a replay recording, not a Kaggle run; a Kaggle run uses the same episode code
without the export.

![Figure 2. UML sequence diagram of one RL evaluation episode recorded as a replay. Source: docs/uml/sequence.puml.](../uml/sequence.svg){width=15.84cm height=11cm}

**Figure 2.** Sequence diagram (`docs/uml/sequence.svg`).

Figure 3 shows the pre-registered study pipeline: pre-registration, Phase A, platform check with
Amendments 2 and 3, Phase B v1, Amendment 4, Phase B v2, Phase C, analysis; then the exploratory v3
block and the demo replays.

![Figure 3. UML activity diagram of the pre-registered study pipeline. Source: docs/uml/activity.puml.](../uml/activity.svg){width=7.49cm height=23cm}

**Figure 3.** Activity diagram (`docs/uml/activity.svg`).

## 4.4 Deployment

Figure 4 shows where each part runs: macOS arm64 is the reference platform for the golden
regression and pre-registered references; a Windows 11 machine runs the Unity editor and checked the
golden run, tests and validator; Kaggle CPU sessions run all Phase B training and all Phase C and v3
evaluation; GitHub holds `main`, `real-plan-study` and `kaggle-runs`.

![Figure 4. UML deployment diagram: developer machines, Kaggle CPU sessions and GitHub. Source: docs/uml/deployment.puml.](../uml/deployment.svg){width=16cm height=5.63cm}

**Figure 4.** Deployment diagram (`docs/uml/deployment.svg`).

## 4.5 Design decisions

`docs/DESIGN_DECISIONS.md` records 16 decisions, each with context, the chosen option, at least two
alternatives compared on the same criteria, rationale and consequences. An alternative is labelled
**considered** (documented in the repository as considered or tried before the decision, or confirmed
by a team member, Altuğ İkiz, on 2026-12-13) or **retrospective** (not evaluated then; listed only for
comparison). Table 6 summarizes them.

**Table 6.** Key design decisions (source: `docs/DESIGN_DECISIONS.md`).

| ID | Decision | Chosen | Alternatives (label) | Main reason |
|---|---|---|---|---|
| D-01 | Simulator | SUMO 1.27.1 via TraCI | CityFlow (considered); PTV Vissim (retrospective) | Tram modelling, TraCI/sumo-rl ecosystem, OSM import; open source |
| D-02 | RL algorithm | Masked DQN (Stable-Baselines3) | PPO / Maskable PPO; A2C (both retrospective) | Most common RL method in signal control [17]; off-policy replay suits a CPU budget; continuity |
| D-03 | Constraints to the agent | Action mask inside DQN | Silent override; reward penalty (both considered) | The override corrupted off-policy learning; a penalty cannot guarantee max green |
| D-04 | Baselines | Replica + MP+pTSP (headlink) + fixed-time | Generated actuated programs; MP+pTSP `full`; reactive MP+TSP (considered) | The study question asks for the replica; MP+pTSP was the best earlier controller; `headlink` chosen by the tuning rule |
| D-05 | Max-red guarantee | RL only; baselines in shadow mode | None (v1); for every controller (both considered) | RL starved a one-lane approach in v1 (164/192 gridlocked); baselines have structural guarantees and are frozen |
| D-06 | Green forced by max-red (v3) | Actuated with the replica's test | 8 s then free (v2, considered); hold to max (retrospective) | Reuses a frozen rule, no new parameter; exploratory only |
| D-07 | RL reward | v2: −in − backlog − 29·n_tram | v1 out − in − 29·n_tram; PressLight pressure (both considered) | Each change answers a diagnosed v1 failure |
| D-08 | Exploration | Masked ε-greedy (`eps`) | `faithful` (considered); unmasked ε-greedy (retrospective) | The earlier mask had disabled exploration after warm-up |
| D-09 | Decision timing | Green only, at 8 s then every 5 s | Inside transitions; 10-step counter (both considered) | No decision in a transition with a stale observation |
| D-10 | Statistics | Paired t, Bonferroni, C1 ∧ C2 ∧ C3 | Unpaired means; composite score (both retrospective) | Same seeds and windows for all, so the comparison is paired |
| D-11 | Gridlock definition | Definition A | Definition B (considered); arrival fraction (retrospective) | Canonical in every v2s study; 21 060 episodes recomputed, 0 reclassified |
| D-12 | Method | Pre-registration; later work exploratory | Post-hoc only (considered, used for v3); tuning after test (retrospective) | The negative result was not shaped by the outcome [11] |
| D-13 | Compute | Kaggle CPU notebooks | Own MacBook; Azure for Students; Oracle Always Free (all considered) | Free, available, byte-identical to the Mac references; long runs would block the MacBook (also heat); Azure sign-up rejected |
| D-14 | Determinism | One platform per study + gate + CPU check | Mixed Mac/Kaggle models; torch determinism flags (both considered) | Training differs between platforms at float level |
| D-15 | Viewer | Unity 6000.3.9f1 | SUMO-GUI; three.js web viewer (both retrospective) | Planned from the start; two members worked on Unity |
| D-16 | Simulation → viewer | Recorded replays, contract v1.1 | Live TraCI streaming; SUMO FCD output (both retrospective) | Does not change the study; each replay is validated alone; no SUMO needed in the viewer |

Three trade-offs of these decisions matter for the results in Section 6:

- **D-02 and D-03.** SB3's DQN has no masking, so the project keeps its own masked subclass, which
  had bypassed ε-greedy exploration (found in Amendment 2, addressed by D-08). It is vanilla DQN
  (no double, dueling or prioritized replay). With no eligible RL candidate, a different algorithm
  remains an open question; no claim is made about PPO or A2C.
- **D-05.** The max-red guarantee restricts the RL but not the baselines; every comparison is read
  with this in mind.
- **D-04.** The baselines read information a real loop detector cannot observe (head-vehicle
  movement, routes): a declared limitation (`PREREGISTRATION.md` Amendment 2 a).

## 4.6 Standards and conventions

`docs/STANDARDS.md` lists only standards the repository follows. *Stated* entries are declared in
the repository; *observed* entries are not named there, but the files were checked against them (no
conformance claim).

**Table 7.** Standards and conventions (source: `docs/STANDARDS.md`).

| # | Standard / convention | Kind | Where it is applied |
|---|---|---|---|
| 1 | UML 2.5 (OMG; revision 2.5.1) | Stated | Diagrams in `docs/uml/` (PlantUML 1.2026.10) |
| 2 | Style of ISO/IEC/IEEE 29148 (no conformance claim) | Observed | "Shall" requirements with source, verification method and traceability |
| 3 | SHA-256 (FIPS 180-4) | Stated (SHA-256 named; FIPS 180-4 not) | Replay manifests, job lists, model hashes, reference manifests |
| 4 | JSON Schema 2020-12; JSON (RFC 8259) | Stated; observed | Replay files (`replay/schema/`); manifests, metrics, job lists |
| 5 | CSV (RFC 4180; LF variant for analysis outputs); gzip (RFC 1952) | Observed | Replay tables and result CSVs; LF keeps analysis files byte-exact on every OS |
| 6 | UTF-8 (RFC 3629) | Stated | Text I/O regardless of the OS locale (NFR-06) |
| 7 | Byte-exact storage of hashed files (git `-text`) | Stated | Replays, frozen study files, hashed inputs (NFR-05) |
| 8 | BibTeX | Stated | `thesis/literature/references.bib` |
| 9 | Pre-registration [11] | Stated | Real-plan study and earlier protocols (D-12) |
| 10 | ITE red clearance interval (RP-040B) | Stated | The 3 s all-red was derived earlier with r = (W + L) / v; in the real-plan study yellow 3 s and all-red 3 s are assumptions, because the plan gives neither |
| 11 | UTM zone 36N (via netconvert) | Stated | Network coordinates and the SUMO → Unity mapping |
| 12 | IDs FR-nn / NFR-nn, `@pytest.mark.req(...)` | Stated | Requirements and tests |
| 13 | Provenance fields (`value`, `source`, `retrieved`, `verified`), PROVISIONAL label | Stated | Every real-world value (NFR-10) |

No coding style standard (no linter configuration), semantic versioning, or security,
accessibility or quality-management standard is claimed.

# 5. Implementation

This section describes how the system of Section 4 was built and how the final study was set up. The
study is the pre-registered real-plan study (`rl/results/real_plan_study/PREREGISTRATION.md`, frozen
in commit `4134609` before any implementation or run, with five dated amendments). Results are in
Section 6.

## 5.1 Simulation environment and the municipal plan

**Network.** All study runs use the junction-only network `sumo/v2s/osm.net.xml.gz` in SUMO 1.27.1
[12], cut from an OpenStreetMap [21] export with netconvert. Car-edge speed limits were corrected from
the netconvert default of 100 km/h to a sourced 50 km/h (Meltem Bulvarı: municipal noise action plan,
EK-5 Table 3; Baha Sürelsan and 8 Caddesi: Karayolları Trafik Yönetmeliği, Madde 100). Lane counts and
geometry were not checked against the real junction, so the network is PROVISIONAL (Section 7.1). It
has no pedestrian crossings.

**Signal plan.** The municipal plan (Table 1) was transcribed into two SUMO programs, both with 0
conflicting green pairs in every phase and transition (`sumo/data/real_signal_plan/REAL_PLAN_ANALYSIS.md`
§2). In the **main scenario** (`tls_real_plan_uturn_sens.add.xml`) U-turn links are green with their
approach phase. In the **sensitivity scenario** (`tls_real_plan.add.xml`) they stay red, and every trip
that uses one is removed (12 / 24 / 36 trips at 1x / 2x / 3x; `demand/uturn_removed.csv`). The plan
gives the phase structure, the 8 s minimum green and the maximum greens. The study fixed the items in
Table 8 before any run and labels each one as an assumption.

**Table 8.** Signal plan values that the municipal plan does not give, and the values used
(source: PREREGISTRATION §2).

| Item | Value used | Status |
|---|---|---|
| Yellow | 3 s | Assumption (project value from ITE practice) |
| All-red | 3 s | Assumption (derived earlier with the ITE clearance formula; Table 7, item 10) |
| PT (tram phase) minimum green | 8 s | Assumption (plan: "on demand", no limits) |
| PT end | When no tram is in the 100 m detection zone; cap 30 s | Assumption |
| U-turn links | Green with their approach phase (main) or red (sensitivity) | Assumption, tested both ways |
| Links green in two consecutive phases | Stay green through yellow and all-red | Assumption |
| Phase order | Free for RL and Max-Pressure; fixed P1→P2→P3→P4 for the replica and fixed-time | Design choice (the plan numbers the phases but does not say whether the order is fixed) |
| Pedestrian groups 5–12 | Not modelled | Limitation |

**Decision schedule.** One scheduler (`rl/real_plan_study/rp_scheduler.py`) serves every controller.
A controller decides only during green: first at second 8, then every 5 s, with the last step
shortened so that a green ends exactly at its maximum. A switch runs yellow 3 s and all-red 3 s with
no decision. A real actuated controller extends in steps of about 3 s, so the 5 s step may slightly
handicap the municipal replica (Amendment 1 c); it was kept so that decision timing is identical for
all controllers.

**Information parity.** Every controller reads the same raw sensing (`rp_detectors.py`,
PREREGISTRATION §3): car positions, speeds and halting state on the 7 car approach lanes and their
200 m upstream zones; trams within 100 m of their stop line. A shared tram backstop, implemented once
in the scheduler, forces PT at the next valid decision when a tram has waited 60 s within 12 m of its
stop line (Amendment 1 b). Amendment 2 (a) records one limit of this parity: the Max-Pressure baseline
reads the next movement of each lane's head vehicle, and the upstream-zone counts of every controller
use vehicle routes. A real loop detector can observe neither. The RL observation contains no
next-movement information. This limit is repeated next to every result where it can matter.

**Demand.** Car demand comes from `rl/make_v2_demand.py`. At density level k each turning movement
gets round(k × base) vehicles, each with an independent departure time drawn uniformly over the hour
from a generator seeded with the demand seed. The base counts come from the synthetic osmWebWizard
demand, not from measured counts, and the uniform arrivals are an assumption, so the demand is
PROVISIONAL (Section 7.1). Tram trips come from fixed route files for two windows, 08:00–09:00 (`0809`)
and 17:00–18:00 (`1700`). The weekday T3 timetables of both directions (Varsak→Müze and Müze→Varsak)
were taken from the ANTALYAKART timetable page on 2026-09-28 by a team member (Altuğ İkiz) and are
recorded as verified (`sumo/data/SOURCES.md`).

**Densities.** The study uses 1x, 2x and 3x. At 3x the Baha phases reach a volume-to-capacity ratio of
about 1.0 (`REAL_PLAN_ANALYSIS.md` §3). 3x is called the "3x demand stress test", never "rush hour",
and every 3x value is reported with its gridlock share. The study has no ambulances.

## 5.2 Baseline controllers and tuning

Three classical controllers are in `rl/real_plan_study/rp_controllers.py` (PREREGISTRATION §4b–§4d):

- **Municipal replica** (fully actuated, proactive tram priority): cycles P1→P2→P3→P4 and skips a
  phase with no vehicle in its zone. A phase is extended if a vehicle crossed a virtual point detector
  d_det upstream of the stop line within the last g_p seconds. A detected tram gets PT at the next
  decision after the 8 s minimum; the interrupted phase then gets a fresh green.
- **MP+pTSP adapted:** Max-Pressure [6], [9] picks the valid vehicle phase with the highest pressure
  (mode headlink or full); PT is selected at the first valid decision while a tram is detected.
- **Fixed-time:** P1 55 s, P2 45 s, P3 30 s, P4 30 s, PT inserted on tram detection. Lower-bound
  reference only, not in any hypothesis test.

**Tuning.** The replica (g_p ∈ {2, 3, 4, 5} s × d_det ∈ {20, 40, 60} m) and Max-Pressure (headlink,
full) were tuned on validation seeds 101/102 × both windows × 1.5x/2x = 8 episodes per configuration
(`TUNING.md`, `rp_tune_select.py`). The rule chose the lowest mean car delay among configurations with
0 validation gridlocks. No evaluation seed was used (Table 9).

**Table 9.** Baseline tuning on the validation set (8 episodes per configuration; source:
`TUNING.md`, "Selection set").

| Configuration | Car delay (s) | Tram delay (s) | Gridlocks | Selected |
|---|---|---|---|---|
| replica:3:20 (g_p 3 s, d_det 20 m) | 24.39 | 5.18 | 0/8 | yes |
| replica:2:60 (next-best replica) | 24.45 | 5.32 | 0/8 | no |
| mp:headlink | 22.39 | 5.51 | 0/8 | yes |
| mp:full | 23.04 | 5.32 | 0/8 | no |

All 14 configurations had 0 gridlocks, 0 collisions and 0 signal violations. The frozen values
(`frozen_baselines.yaml`) were never changed. The selected replica is only 0.06 s better than the next,
so the replica setting has little effect on the comparison. Runs at 1x, 2.5x and 3x were descriptive
only (Amendment 1 g). PREREGISTRATION §6 reports one asymmetry: the baselines used 112 tuning
episodes, each RL run 200 000 training steps plus validation.

## 5.3 The reinforcement-learning controller

**Algorithm.** A masked DQN [13] built on Stable-Baselines3 [20] (`rp_masked_dqn.py`, trained by
`rp_train.py` through the Gymnasium wrapper `rp_env.py`), with the earlier final hyperparameters:
learning rate 1e-4, batch 32, buffer 50 000, 1 000 warm-up steps, train frequency 4, target update
500, γ = 0.99, ε 1.0→0.05 over the first 10 %. Each run trains 200 000 steps on 3 600 s episodes; the
final model of each run is used, never a best checkpoint or seed.

**Actions and mask.** Discrete(5) over {P1, P2, P3, P4, PT}; choosing the current phase holds it for
one step. The mask enforces the plan: before 8 s only the current phase is valid; at maximum green it
is invalid; PT is valid only while a tram is detected; after the 60 s backstop only PT is valid.

**Observation.** 31 features (PREREGISTRATION §4a D3, scaled by Amendment 4 C): [0–4] current phase
one-hot, [5] minimum-green flag, [6] elapsed / maximum green; [7–20] density and queue on the 7 car
approach lanes, divided by the 200 m zone jam capacity (26.667 vehicles) and clipped at 1; [21–24] the
upstream zones of the two one-lane Baha approaches; [25–29] tram features inside the 100 m zone; [30]
tram stop-line wait / 60 s.

**Reward (design v2).** r = (−in − B − 29 · n_tram) / σ: `in` counts vehicles within 200 m upstream,
B is the insertion backlog, n_tram counts trams within 200 m, and 29 is the effective tram weight
(w = 30, D-07). σ = 12.9444 is the per-step reward standard deviation under fixed-time on five probe
episodes (`sigma_v2.json`).

**From v1 to v2.** Design v1 (2 arms × 16 seeds, Phase B) gridlocked 164 of 192 validation episodes,
the frozen baselines 0 of 18 (Amendment 4 A). The diagnosis (`diagnosis/DIAGNOSIS.md`) found no code
bug but a design flaw: nothing stopped the agent from starving a one-lane Baha approach, which locks
the network through a shared exit. Amendment 4 fixed design v2 before any evaluation seed was used:

- **Max-red service guarantee (RL only).** If vehicle phase p has demand and has waited R_p (every
  other phase's maximum green plus the 30 s PT cap, each with 6 s clearance: R_P1 = 159 s,
  R_P2 = 169 s, R_P3 = R_P4 = 184 s), the mask allows only p. The baselines keep their own structural
  guarantees, so the rule applies only to the RL. This asymmetry is reported with every comparison.
- **Observation rescaling** to the zone capacity, with no new sensor.
- **Reward v2:** the v1 exit-lane term (it rose when vehicles were stuck on a blocked exit) was
  removed and the backlog B added.
- **Replay target:** the buffer stores the executed action and the next state's mask; the target
  maximises only over valid actions.

A proposed training-only deadlock termination never fired in a scripted locked episode and was
withdrawn before v2 training (Amendment 4 corrigendum). Amendment 4 G declared v2 final: Phase C would
run on the v2 models whatever their health results.

**Two training arms.** Amendment 2 (b) found that the earlier mask replaced SB3's ε-greedy step, so
the agent never explored after warm-up (D-08). Two arms share seeds 4101–4116: **eps** (primary;
random valid action with probability ε) and **faithful** (the earlier behaviour, descriptive only).

**Exploratory v3.** After Phase C found no eligible candidate, Amendment 5 defined v3, which cannot
change the Phase C verdict (`v3_exploratory/V3_PLAN.md`). One change: a green forced by the max-red
rule is actuated with the replica's own extension test and frozen parameters (g_p 3 s, d_det 20 m), up
to its maximum green. v3 trained 16 eps models (seeds 5101–5116), evaluated on fresh seeds
20001–20020.

## 5.4 Experimental protocol

**Table 10.** Seeds and their roles (PREREGISTRATION §7, Amendments 1 and 5). A seed-novelty script
confirmed before any run that the evaluation seeds, the RL training seeds 4101–4116 and the
training-demand range had not been used in any earlier result (PREREGISTRATION Appendix A, Amendment
1 a). The v3 training seeds 5101–5116 had been used before only as Phase B demand-draw seeds, never as
SB3, torch or SUMO seeds (Amendment 5.3).

| Role | Seeds | Used for |
|---|---|---|
| Validation | 101, 102 | Baseline tuning, RL eligibility, health checks |
| Evaluation (Phase C) | 10001–10020 × 2 windows (n = 40 per cell) | The confirmatory test only |
| RL training (v1, v2) | 4101–4116 | SB3, torch and SUMO seeds |
| Training demand draws | 1 100 005–1 599 999 | Training episodes (disjoint from earlier studies) |
| σ probe / collapse probe | 1 100 000–1 100 004 / 1 100 005 | Reward scale; collapse check |
| RL training (v3) | 5101–5116 | Exploratory v3 only |
| Evaluation (v3) | 20001–20020 × 2 windows | Exploratory v3 only (Phase C seeds refused) |

**Eligibility and candidates.** An RL model is eligible if it is not collapsed (one action in ≥ 95 %
of probe decisions) and has 0 validation gridlocks, collisions and teleports. Candidates are eligible
models that nothing dominates on validation car and tram delay; at most 3 (PREREGISTRATION §4a).

**Metrics.** Primary: junction-zone car control delay (E3) and tram delay
(`JunctionControlDelayTracker`, `rl/evaluation.py`). A gridlock is an episode in which fewer than
90 % of scheduled cars arrive. Safety: SUMO's junction collision check in warn mode (no effect on the
dynamics) and per-link checks on the 1 s state log (no green-to-red without yellow, no conflicting
greens, minimum and maximum greens respected).

**Hypotheses.** For each candidate c at main 1x and 2x, H1: c dominates the replica; H2: c dominates
MP+pTSP; H1-reverse and H2-reverse test the opposite. "X dominates Y" needs C1 (paired car-delay CI
upper bound < +0.5 s), C2 (paired tram-delay CI upper bound < 0) and C3 (no more gridlocks), each
reported. Pairs are (seed, window), n = 40, Bonferroni level 1 − 0.05/k. **Failure criterion (i)** is
"no eligible RL candidate". 3x is descriptive.

## 5.5 Execution on Kaggle

Training and evaluation ran on Kaggle CPU notebooks (Amendment 3; D-13) with the runners in
`rl/cloud/`. The bootstrap pins Python 3.12.12, eclipse-sumo 1.27.1 and torch 2.14.0 (CPU) and stops
on any mismatch; `platform_check.py` showed that Kaggle reproduces the golden regression and the 112
tuning episodes byte for byte. The runners work in sharded, resumable lanes and push CSVs with a
sha256 manifest to the `kaggle-runs` branch. RL training is not bit-identical across CPU types, so
every session runs a determinism gate (CPU model `Intel(R) Xeon(R) CPU @ 2.20GHz`, smoke runs against
the reference) and runs nothing if it fails; twice a session landed on `AMD EPYC 7B12` and was re-run
on Intel (a reported deviation). Phase C evaluated 67 controllers (3 baselines, 16 + 16 v2 models, the
32 v1 models descriptively) in 2 scenarios × 3 densities: 402 units, 16 080 episodes. The v3
evaluation had 162 units.

## 5.6 Replay export and the Unity viewer

**Recorder.** `replay/record_realplan.py` re-runs one study episode with the unchanged episode core
and writes a contract v1.1 folder (D-16, `replay/CONTRACT.md`): `manifest.json` (identifiers,
versions, sha256 of every file), `vehicles.csv.gz` and `signals.csv.gz` (1 s steps), `events.csv` and
`metrics.json` (live metrics; a mismatch with the study value fails the export). Two real-plan demos
are committed (`realplan_replica-3-20_main2x_20011_0809`, `realplan_v3eps5107_main2x_20011_0809`). A
replay is one deterministic episode, not a statistical result.

**Unity viewer** (`unity/`, Unity 6000.3.9f1, built-in render pipeline). The scripts are in
`unity/Assets/Scripts/Replay/`. `ReplayLoader.cs` checks every sha256; `SumoCoordinates.cs` maps SUMO
metres to Unity; `ReplayKinematics.cs` moves vehicles along their lane paths (at most 0.011 m from the
recorded position over 88 071 rows); `ReplayPlayer.cs` and `ReplayPlayerControls.cs` handle loading,
playback time, stepping, speed and events; `ReplayCameraController.cs` gives the watch and free-fly
camera modes. Numbers are parsed with the invariant culture, so a Turkish locale does not break
parsing.

- **Models.** Cars, the ambulance, the traffic lights and the street lamps are Kenney Car Kit 3.1 and
  City Kit Roads 2.2 models (CC0 1.0). The tram model was generated for the project by a Blender script
  (`unity/Art/Tram/build_tram.py`); it is a generic design, not a replica of the real T3 tram.
  `VehicleMeshBuilder.cs` scales every model to exactly the replay's `length_m` × `width_m`. A car's
  model and colour are chosen by a fixed hash of its id and carry no information.
- **Signals.** `ReplayVisuals.cs` draws one traffic light per link over its stop line; the lit lamp
  shows the state by position as well as colour (red top, yellow middle, green bottom). Past each
  stop line a road mark shows the state by shape: bar = red `r`, diamond = yellow `y`, filled triangle
  = protected green `G`, hollow triangle = permissive green `g`.
- **Interface.** `ReplayHud.cs` builds the panel with UI Toolkit (style in `Assets/UI/ReplayHud.uss`):
  a replay card (scenario, controller, seed, demand, ambulance on/off, sha256 status), a signal panel
  with the phase name, the seconds in the state and, per approach and direction, a shape and a word
  (Go, Yield, Yellow, Stop), a time line with a phase band and event markers, a demo list and a help
  page. Every playback and interface action has its own key (`ReplayHud.Keys`, none used by the
  camera) and a button; the text scales with the window and in four steps (80–150 %).

Appendix B describes its use.

## 5.7 Code organisation

**Table 11.** Main code locations in the project repository [22].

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

This section summarises the automated tests, the end-to-end scenarios, the requirement→test
traceability and the study results. The full inventory and matrix are in `docs/REQUIREMENTS.md` §3–§6.

## 6.1 Test inventory

All pytest tests run with `python -m pytest -q` from the repository root, inside `rl/venv` with
`SUMO_HOME` set. A *unit* test checks one function or class with stubs or synthetic data; an
*integration* test uses several modules, a subprocess, SUMO, committed data or the Unity editor; an
*end-to-end* test runs a whole chain from input to final output.

**Table 12.** Automated test inventory (source: `docs/REQUIREMENTS.md` §3).

| Test file | Tests | What it verifies | Type |
|---|---|---|---|
| `rl/real_plan_study/phase_c/test_phase_c.py` | 18 | seed guards, frozen `jobs.json`, runner refusals, candidate selection, paired CI, Clopper–Pearson, C1–C3 with Bonferroni, failure criteria | unit; integration |
| `rl/real_plan_study/v3/test_analyze_v3.py` | 19 | v3 analysis reproduces Phase C outputs byte for byte; input guards; forced-green diagnostics | unit; integration; end-to-end (analysis only) |
| `rl/real_plan_study/v3/test_v3.py` | 14 | v3 forced actuated green (fake detector, stubbed TraCI) | unit |
| `rl/real_plan_study/v3/test_v3_jobs.py` | 13 | frozen `jobs_v3.json`, seed guard, runner refusals | unit; integration |
| `rl/test_h.py` | 6 | legacy environment checks (smoke only, no `assert`) | integration (smoke) |
| `tests/test_e2e_realplan.py` | 2 | main-study end-to-end (Section 6.2) | end-to-end |
| `tests/test_e2e_golden.py` | 1 | legacy golden regression | end-to-end |
| `tests/test_realplan_static.py` | 1 | both real-plan programs, 45 states each: no conflicting moving links | unit (static) |
| `tests/test_legacy_env_script.py` | 1 | `python rl/test_h.py` exits 0 | integration |
| `tests/test_portability.py` | 3 | Windows guards: no EOL conversion of hashed inputs, LF-only demand, POSIX manifest paths | unit; integration |
| `tests/test_replay_validation.py` | 115 | every demo replay valid; no `stored_comparison` mismatch; Y3+AR3; greens within plan limits | integration |
| `tests/test_traceability.py` | 5 | the requirements document against the test markers | unit |
| Unity `ReplayPlaybackTests.cs` | 175 (7 + 6 × 28) | 6 tests per demo folder: replay integrity; junction entries only on green/yellow; path continuity; heading; boxes on the road; every recorded phase has its own time-line colour and a signal-panel name (added in PR #29). 7 plain tests: at least one demo folder; scene network = `network.json`; and the 5 added on 2026-12-13: vehicle models have the replay's size; each signal state has its own road-mark shape, name and lamp position; every interface action has its own key, none a camera key; the signal-panel approaches match the recorded ones; next/previous event visits every event in order | unit (2); integration |

Standalone harnesses (`rp_verify.py`, `rp_v2_tests.py`, `rp_phase_b_tests.py`, `v3/v3_tests.py`,
`rl/test_tram_routes.py`, `rl/test_v2_mask.py`) print PASS/FAIL outside pytest; their results are in
`VERIFICATION.md`, `PHASE_B_V2_TESTS.md`, `PHASE_B_TESTS.md` and `V3_TESTS.md`.

**Recorded runs.**

- macOS (reference machine, Altuğ, 2026-12-12): the full pytest suite passed, including both
  end-to-end tests.
- Windows 11 (PR #20 review, Abdullah; Python 3.12.10, `core.autocrlf=true`): first run 186 passed,
  2 failed, 1 skipped, 6 xfailed. The 2 failures were the `test_e2e_realplan.py` cases (SUMO started
  from `PATH`, CRLF in hashed files, backslashes in manifest paths). The re-run after the portability
  fixes gave **191 passed, 0 failed, 1 skipped, 6 xfailed**: both `test_e2e_realplan.py` cases and
  the 3 `test_portability.py` tests pass, with only `SUMO_HOME` set (`docs/REQUIREMENTS.md` NFR-02).
- Unity EditMode (Windows 11, Unity 6000.3.9f1, batchmode, PR #29): **175/175** passed on 28 demo
  folders (the 147 earlier tests and one case per demo of the new test
  `EveryRecordedPhaseHasAColourAndAName`). Earlier runs: 147/147 in the Editor Test Runner
  (2026-12-13, PR #24) and 142/142 in batchmode (2026-12-12, PR #20 review).
- Five legacy `rl/test_h.py` tests are expected failures (xfail) on Windows only (`SETUP.md`).

## 6.2 End-to-end scenarios

**Scenario 1 — main study (primary).** `tests/test_e2e_realplan.py` re-records the two committed
real-plan demos (replica:3:20 and v3_eps_5107; main, 2x, seed 20011, window 0809) through the whole
chain: frozen job and seed check → model sha256 check → demand generation → one SUMO episode with
the Kaggle runner's episode code → live metrics and signal checks → validated replay export. It
asserts a VALID replay, no `stored_comparison` mismatch, the demo metrics (replica 24.21 s car delay,
2.57 s tram delay, 944 of 966 arrivals; v3_eps_5107 50.22 s, 4.17 s, 937 of 966), byte-identical
output files and every green within its limits (PT 8–30 s is an assumption, Table 8). Limit: one
seed and window at 2x, main scenario; other cells and the fixed-time and MP+pTSP baselines have no
end-to-end test.

**Scenario 2 — legacy golden regression.** `tests/test_e2e_golden.py` runs `python rl/evaluation.py`
(legacy network, actuated controller, 1x, seed 42) and asserts `GOLDEN: PASS` with 821 arrivals,
20.65 s and 8.73 s. It is also the platform gate of the pre-registration (§10).

**Scenario 3 — analysis pipeline.** Two tests in `test_analyze_v3.py` run the v3 analysis from a
synthetic runner output to its result files, without simulation.

## 6.3 Requirement→test traceability

Table 13 lists only the requirements with a gap or a verification other than an automated test; the full matrix, one row per requirement and test, is in `docs/REQUIREMENTS.md` §4. "e2e" = `test_e2e_realplan.py`;
"Demonstration", "Inspection" and "Analysis" follow `docs/STANDARDS.md`.

**Table 13.** Requirement→test traceability (requirements with a gap or a non-Test verification; rows with the same evidence are merged).

| Req. | Automated tests | Other verification |
|---|---|---|
| FR-03–FR-05 | e2e; `test_v3`; `test_realplan_static`; `test_replay_validation` (green limits, Y3+AR3) | Demonstration: `rp_verify.py`, 0 min/max-green, G→r and PT-start violations |
| FR-07 | e2e; `test_v3` (replica parameters, gap-out) | Demonstration: `rp_verify.py` replica episodes; baseline invariance 112/112 |
| FR-08 | — | Demonstration: `rp_verify.py` fixed-time and MP+pTSP episodes; baselines byte-identical in v3 |
| FR-09, FR-10 | e2e; `test_v3` (deferral, enforcement, mask); `test_v3_jobs` | Demonstration: `rp_v2_tests.py` 22/22; σ_v2 = 12.9444, 0 invalid greedy actions |
| FR-21, FR-22 | Unity: path, heading, boxes, integrity, model sizes, states readable without colour, junction entry on green/yellow | — |
| FR-23 | Unity: key map (every action its own key), event navigation and speed steps | Demonstration: key presses, time-line drag, demo list, camera modes (`unity/README.md`) |
| FR-24 (Legacy) | — | Demonstration: `test_ambulance_final.py`; FINAL_AUDIT item 5 |
| NFR-02 | golden e2e; `test_portability` | Demonstration: Kaggle byte-identical check; Windows 11 golden PASS (PR #16) and full suite 191 passed, 0 failed (PR #20 re-run) |
| NFR-03 | — | Demonstration: determinism and kill-and-resume tests |
| NFR-05 | 6 hash, EOL and replay tests; Unity integrity | Inspection: `.gitattributes` |
| NFR-06 | — | Demonstration: Turkish locale (macOS), cp1254 Windows |
| NFR-07, NFR-08, NFR-10 | — | Inspection: `SETUP.md`; lock file, Unity version, Student licence; provenance rules, PROVISIONAL headers |
| NFR-09 | — | Analysis: `COMPUTE_ESTIMATE.md` |

Gaps (`docs/REQUIREMENTS.md` §6): FR-08 and FR-24 have no automated test; for FR-23 only the key
map, event navigation and speed steps are tested (physical key presses, time-line drag, demo list and
camera modes are demonstrated); FR-03–FR-05 are checked live in one 2x episode per controller only;
FR-07 and FR-10 are exercised only through the end-to-end episode; Unity tests run outside pytest.

## 6.4 Validation results

Sources: `rl/results/real_plan_study/phase_c/RESULTS_PHASE_C.md` and
`v3_exploratory/RESULTS_V3.md`. Demand and network are PROVISIONAL (Section 7.1). 3x is a **3x demand
stress test**, near saturation; every 3x car delay is reported with its gridlock share. Two caveats
apply to every RL-versus-baseline comparison:

- **Max-red asymmetry.** Only the RL mask has the max-red service rule (R_p = 159/169/184/184 s); the
  baselines keep their own structural guarantees. In v3 the asymmetry is stronger: forced greens use
  the replica's extension rule, so v3 is partly a hybrid of the agent and the replica's actuation.
- **Information parity.** Near saturation, `mp:headlink` reads the next movement of the head vehicle,
  which the RL observation does not contain (Amendment 2a).

### 6.4.1 Phase C: primary-question verdict

**The pre-registered RL failure criterion (i) is met: there is no eligible RL candidate.** Selection
on validation seeds 101/102 gave k_eps = 0 and k_faithful = 0. Each of the 32 v2 models gridlocked in
at least 4 of its 8 validation episodes. No model was collapsed or had a collision or teleport. The
confirmatory tests H1/H2 and their reverses were therefore not computed, and failure criteria (ii) and
(iii) are not evaluable. As the plan requires, the evaluation stage still ran: 402 of 402 units,
16 080 episodes, seeds 10001–10020 × both windows, all on the required Intel Xeon CPU. These results
are descriptive and do not change the verdict.

**Table 14.** Phase C, main scenario: car delay (E3) and tram delay, mean of 40 episodes for baselines;
mean over the 16 per-model means for the RL arms (descriptive).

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

For 0/40 the Clopper–Pearson 95 % interval of the gridlock share is [0, 0.088]. The sensitivity
scenario gives the same picture (2x: replica 25.74 s, mp:headlink 24.00 s, v2_eps 180.2 s with
632/640 gridlocks).

- Both tuned baselines had 0 gridlocks in all 240 episodes each. `mp:headlink` has the lowest car
  delay at 1x and 2x; at 3x the replica is clearly better (37.12 s versus 71.66 s).
- The v2 RL models have about 7–8 times the baseline car delay at 1x (mean 124.6 s against 16.99 s
  and 14.98 s) and gridlock in almost every episode
  at 2x and 3x. Their tram delay at 2x and 3x is close to the baselines, but this does not compensate.
- Fixed-time has the lowest tram delay (0.76 s) but the highest baseline car delay; it is a reference.
- **Seed robustness.** No v2_eps model met C1∧C2∧C3 against either baseline in any of the 40
  seed-windows at any density. The baseline dominates the model in a median of 84–85 % of
  seed-windows at 1x and 55–59 % at 2x.

**Safety.** Over all Phase C episodes: 0 normal-lane collisions, 0 teleports and 0 signal-check
violations for every controller; each v2 arm had 1 episode with a junction-internal collision
warning. The 60 s tram rule fired in 145 v2_eps and 1 126 v2_faithful episodes and never for a
baseline. The max-red rule fired about 21 300–22 700 times per arm and cell.

### 6.4.2 v3: exploratory results

v3 was designed after the Phase C results were known (Amendment 5). **It is exploratory: no v3 result
can overturn or qualify the Phase C verdict, and none is a confirmatory test.** A positive v3 finding
is a hypothesis for a future, separately pre-registered study.

- **Eligibility.** All 16 v3 models were eligible. The Phase C Pareto rule selected one candidate:
  **k_v3 = 1, v3_eps_5107** (validation car E3 46.93 s, tram 5.13 s).
- **Against the baselines (seeds 20001–20020; selected candidate v3_eps_5107).** v3_eps_5107 dominates neither baseline at any density
  in either scenario. Its car delay is higher by 20.0–25.5 s at 1x and 2x, and at 3x by 44–59 s
  (versus replica) and 23–25 s (versus mp:headlink). The 95 % confidence intervals of its tram-delay differences include 0 at 1x and 2x, so no
  tram-delay difference was detected (this does not show equality). At 3x **the replica dominates v3_eps_5107** in both scenarios.
- **Against v2 (16 v3 models pooled against 16 v2 models, main scenario).** v3 removed most v2
  gridlocks (Table 15). Across-model mean car delay fell by 84–197 s, but tram delay
  rose by 3.7–9.7 s. v3 does not reach the baseline car delay.

**Table 15.** v3 (16 models pooled) against v2 and the baselines, main scenario, seeds 20001–20020 ×
2 windows.

| Density | v3_eps car E3 (s) | v3_eps tram (s) | v3_eps gridlocks | v2_eps gridlocks | replica car E3 / tram (s) | mp:headlink car E3 / tram (s) |
|---|---|---|---|---|---|---|
| 1x | 36.76 | 14.33 | 0/640 | 2/640 | 17.28 / 4.80 | 15.15 / 4.85 |
| 2x | 48.90 | 15.28 | 0/640 | 631/640 | 26.03 / 4.75 | 24.86 / 5.27 |
| 3x | 92.94 | 13.65 | 91/640 (CP 95 % [0.116, 0.172]) | 640/640 | 37.19 / 3.86 | 73.11 / 5.50 |

Baseline values differ slightly from Table 14 because the seeds differ. v3 safety: 0 collisions,
teleports, signal-check violations and internal collision warnings. **Forced-green diagnostics:** at
1x, 99 % of forced greens ended by gap-out (median 8 s); at 3x, 57 % ended at maximum green (median
30 s). The tram delay accrued during forced greens was not recorded, so it is not estimated.

### 6.4.3 Summary of validation

- The implementation checks passed: 0 safety and signal violations in all Phase C and v3 episodes,
  determinism gates on Kaggle, and the end-to-end tests of Section 6.2.
- The primary research question has a pre-registered negative answer: no RL candidate was eligible,
  and the tuned classical baselines remain the best controllers in this study.
- The exploratory v3 removed most RL gridlocks at 1x and 2x but did not dominate either baseline.
- These conclusions hold for synthetic, PROVISIONAL demand and an unverified network model.

# 7. Realistic Constraints and Ethics

This section covers data provenance, cost, security, privacy, ethics and safety, accessibility and the
use of AI tools.

## 7.1 Data provenance: PROVISIONAL network and demand

The project follows a written data-provenance rule (`CLAUDE.md`, "Data provenance rule"; NFR-10).
Every real-world value carries its source, retrieval date and verification status. A missing value
stays null and is not replaced by a "typical" value. A result that depends on a synthetic or nominal
input is labelled PROVISIONAL and is not presented as a real-world performance figure.

**What is real.**

- **Signal plan.** Phase structure, 8 s minimum green and per-phase maximum greens come from the
  municipal plan, sent by Antalya Büyükşehir Belediyesi, Trafik Şube Müdürlüğü, on 28.10.2026 in
  answer to our CİMER request of 01.10.2026 (`sumo/data/real_signal_plan/README.md`, image sha256
  recorded). The values it does not give (Table 8) are assumptions fixed before any run.
- **Speed limits.** 50 km/h on the car edges, with a source for each street (Section 5.1).
- **Tram timetable.** Weekday T3 times in both directions (Varsak→Müze and Müze→Varsak) from the
  public ANTALYAKART timetable page, retrieved 2026-09-28 by a team member (Altuğ İkiz), both recorded
  as verified (`sumo/data/SOURCES.md`).
- **One corridor figure.** The municipal noise action plan (EK-5, Table 3) gives 11 016 vehicles/day
  annual average daily traffic for a 930 m section of Meltem Bulvarı
  (`sumo/data/aadt_noise_action_plan.tsv`). It is a daily section total, not hourly, not per approach
  and without turning movements. It is recorded for context only; no demand level was rescaled.

**What is not real.**

- **Network.** Generated from OpenStreetMap with netconvert; the municipal drawing is schematic and
  gives no lane counts. On 2026-12-08 the lane counts and U-turn movements were checked remotely
  against online imagery (Google Earth 3D dated 2026-05-05, Apple Maps, a pre-tram 2015 Yandex
  panorama; Street View and Mapillary have no coverage). Neither could be verified: markings and sign
  faces are not readable, and trees cover two stop lines (`field_checks/lanes/REPORT.md`,
  `field_checks/uturn/REPORT.md`). This was not a site visit, and none is planned. The network is
  PROVISIONAL; the U-turn question is handled by the two scenarios of Section 5.1.
- **Car demand.** Synthetic osmWebWizard base counts with uniform random arrivals, not measured
  counts. The project has no traffic counts or turning movements: the CİMER answer contains none
  (`sumo/data/real_signal_plan/README.md` "What the plan does NOT provide"). The demand is
  PROVISIONAL.
- **Density levels.** 2x and 3x scale this synthetic base. 3x is the "3x demand stress test", never
  "rush hour", and every 3x car delay is reported with its gridlock share.
- **Pedestrians.** Pedestrian groups 5–12 of the plan are not modelled (Table 8).

**Consequence.** All results in Section 6.4 compare controllers under the same PROVISIONAL inputs.
They show how the controllers rank in this model. They do not predict delays at the real junction.

## 7.2 Cost

The project had zero budget, and only free tools and services were acceptable (confirmed by Altuğ
İkiz, 2026-12-13; `docs/CONSTRAINTS.md` §1). It needs only free tooling (NFR-08): SUMO 1.27.1 (EPL-2.0
and GPL-2.0); the 37 open-source Python packages pinned in `rl/requirements-lock.txt` (their declared
licences are listed in `docs/CONSTRAINTS.md` §1); CPU-only training and evaluation (the policy is a
small multilayer perceptron; runs report `device=cpu`, `COMPUTE_ESTIMATE.md` §1); Kaggle's free CPU
notebooks (12 h per session, 4 CPU cores, 30 GB RAM); and Unity 6000.3.9f1 under a free Unity Student
licence valid until 2027-01-28. The viewer's car, ambulance, traffic-light and street-lamp models are
Kenney Car Kit 3.1 and City Kit Roads 2.2 (CC0); the tram model was generated for the project by a
Blender script that uses no external assets. The signal plan was obtained through CİMER at no charge.

**Project licence.** The repository has no licence file: all rights are reserved by the team (private
repository). Whether to publish it under an open licence will be decided by the team and the advisor
in Senior Design 2.

**Compute.** The compute was estimated from measured runs before the study (`COMPUTE_ESTIMATE.md`;
NFR-09): one evaluation episode took 9.1 s idle and 12.2–23.0 s with 8 in parallel (peak 326 MB); one
200 000-step training run took a median of 66.0 min on the Mac. The first estimate (5 training seeds)
was about 17.7 core-hours, about 37 with a 2x margin; it was updated with each amendment, and for
design v2 on Kaggle it projected about 10.5 h of training per lane session and about 6.9 h for Phase
C on three lanes (`COMPUTE_ESTIMATE.md` "Amendment 4 update"). A Kaggle runner starts a run only if it
fits the 12 h session.

**Not estimated.** The cost of a field deployment (integration with the municipal controller and
detectors, safety approval, field calibration) is outside the scope of a simulation study.

## 7.3 Security

The system is offline: no server, network service, user accounts or database, so authentication does
not apply (Section 4.1). The controllers were never connected to or deployed on a real signal
controller; they run only inside SUMO (confirmed by Altuğ İkiz, 2026-12-14; `docs/CONSTRAINTS.md`
§2.1). The relevant risks are data integrity, the one cloud credential and the repository itself.

- **Integrity.** Frozen job lists, reference files and replay files carry recorded sha256 hashes that
  tests check (NFR-04, NFR-05). `validate_replay.py` checks replays against schemas and hashes, and
  the viewer marks a failed check as FAILED (FR-21). A damaged file is detected, not silently used.
- **Credential.** The Kaggle runners push results with a fine-grained GitHub token, stored as a Kaggle
  secret, limited to Contents read/write on this repository. In the Phase B, Phase C and v3 cells a
  git credential helper reads it at run time, and it is never in a URL, file, log or `.git/config`;
  the earlier platform-check cell put it in the clone URL and removed it from `.git/config`
  immediately (`rl/cloud/README.md`; `docs/CONSTRAINTS.md` §2.4). Kaggle runs push only to
  the `kaggle-runs` branch; dry runs are refused there.
- **Repository protection.** Two branch rulesets are active (checked 2026-12-14):
  `protect-main-and-study` on `main` and `real-plan-study` (no deletion, no force push, merges only
  through a pull request with 1 approving review) and `protect-kaggle-runs` on `kaggle-runs` (no
  deletion, no force push).
- **Model files.** Stable-Baselines3 models are unpickled Python objects, so they must only be loaded
  from the project's own repository or archive. The project loads only its own models, with recorded
  hashes (Table 7, item 3).
- **Deployment security (not addressed).** A real signal controller is critical infrastructure; its
  controller, detectors and links would need protection against tampering.

## 7.4 Privacy

The project processes no personal data. The car demand is synthetic and vehicle IDs are generated. No
camera, phone or probe-vehicle data was used. The CİMER answer is a technical document obtained
through the legal channel; the timetable and the noise action plan are public. The images in
`field_checks/` are screenshots from public map services, stored with source and date, used only to
check lane counts and U-turns, and remain subject to those services' terms. Replay files contain only
simulated positions, signal states and events.

A real deployment would change this: detector data at a public junction can, combined with other
data, reveal individual movement patterns. It would need a data-protection review under KVKK (Law
No. 6698), with data minimisation and retention rules. The project does not address this.

## 7.5 Ethics and safety

**Honest reporting.** The main study was pre-registered (Section 5.4); hypotheses, selection rules and
failure criteria were fixed before the test runs, and the frozen files are hashed. The primary result
is negative: no RL candidate was eligible, and failure criterion (i) is met (Section 6.4.1). The report
states this directly and did not change the comparison after seeing the outcomes, as the midterm
report promised [24]. The exploratory v3 study is kept apart from the pre-registered verdict.

**Fair comparison.** All controllers use the same scheduler, timing rules and raw sensing. Two known
asymmetries are stated next to the results: the RL-only max-red rule and Amendment 2a (Max-Pressure
and the upstream counts use route information a real loop detector cannot observe).

**Safety.** The project is simulation only. Every controller runs yellow 3 s and all-red 3 s after
each green and respects the plan's minimum and maximum greens; violations are counted automatically in
every episode and must be 0. A shared 60 s tram backstop forces the tram phase. Phase C and v3
recorded 0 normal-lane collisions, 0 teleports and 0 signal violations; each v2 arm had one episode
with a junction-internal collision warning (Section 6.4). These are properties of the
model only, not evidence of safety at the real junction, and no result here supports deploying the
controller on a public road.

**Who is affected.** Signal timing moves delay between road users. The study measures car and tram
delay; the tram term of the reward and the 60 s backstop protect tram service, which carries many
passengers per vehicle. Pedestrians are not modelled, so a controller that looks good here could still
lengthen pedestrian waits. Emergency vehicles are not in the real-plan study; the ambulance rule
exists only in the Legacy configuration (FR-24).

**Municipal data.** The signal plan is used only for this research, stored with its source and date,
and the project's model is not presented as the municipality's system.

## 7.6 Accessibility

- **No accessibility requirement.** `docs/REQUIREMENTS.md` has no FR or NFR on accessibility. The
  nearest items are FR-23 (every playback and interface action has its own key) and the FR-21 test
  `SignalStatesAreReadableWithoutColour`; neither is stated as an accessibility requirement.
- **Viewer.** Colour-blind needs were considered deliberately (confirmed by Abdullah Sevinç,
  2026-12-13; `docs/CONSTRAINTS.md` §5). Every playback and interface action has a key and a button
  (`ReplayHud.cs`). A signal state is shown by the lamp position (red top, yellow middle, green
  bottom), by the road-mark shape (bar, diamond, filled or hollow triangle) and by a word in the panel
  (Go, Yield, Yellow, Stop), not by colour alone. Vehicle types differ in model and size (car 5 m,
  ambulance 6.5 m, tram 33 m); the ambulance, and the tram the camera follows, carry a text label. The
  interface scales with the window, and U / I select 80, 100, 125 or 150 % text.
- **Limits** (confirmed by Abdullah Sevinç, 2026-12-13). The viewer was **not tested** with
  colour-blind users or with a colour-blindness simulation, and it has **no colour-blind mode**. The
  phase band of the time line is colour only; the current phase name is shown in the signal panel.
  Since PR #29 the real-plan phases have their own colours and names (`ReplayHud.cs`
  `PhaseColor`, `RealPlanPhaseNames`): P1 light blue and P2 dark blue (Meltem west and east
  approach), P3 light violet and P4 dark violet (Baha Sürelsan south and north approach), PT orange
  (tram); the help text describes both plans. Only seconds without signal data or with an unknown
  phase are grey, and an unknown green phase is named "Phase " plus its id. The on-screen shades have not been checked visually (PR #29). The camera
  controls are keyboard and mouse only, without on-screen buttons. **No WCAG conformance is
  claimed**, and the viewer is not claimed to be verified colour-blind friendly.
- **Junction users.** Pedestrians are not modelled, so the study cannot say how the controllers affect
  them, including people with reduced mobility. Any real use would have to keep the municipal
  pedestrian timings.
- **Reproducibility as access.** The pipeline runs on free tooling and a normal laptop (Appendix A).

## 7.7 Use of AI tools

AI assistants (Anthropic's Claude) were used for coding, documentation and writing support. The team
reviewed all AI output; every number in the report and the presentation comes from files in the
repository, and statements that could not be verified are marked as such.

# 8. Conclusions and Future Work

## 8.1 Assessment against the proposal's success criteria

Table 16 assesses the four groups of success criteria of the proposal [23] (Section 1.2) one by one.
The midterm report [24] stated that the targets need a target-by-target assessment before any final
success claim; this section gives it. The general-traffic and transit criteria are assessed on the
real-plan study, the project's final comparison, where the municipal replica (`replica:3:20`, fully
actuated with proactive tram priority) takes the place of the proposal's "actuated baseline". The
ambulance criterion can only be assessed on the Legacy studies, because the real-plan study has no
ambulances; a Legacy result does not carry over to the real plan (Section 1.4).

**Table 16.** Proposal success criteria, target by target.

| Criterion (proposal) | Evidence | Result |
|---|---|---|
| 1a. Nominal (1x) car delay and queues ≥ 15 % better than the actuated baseline | Phase C: no eligible RL candidate (failure criterion (i)); v2_eps 124.6 s mean car E3 against 16.99 s for the replica (Table 14). v3_eps (exploratory): 36.76 s against 17.28 s (Table 15). Maximum queue per approach was pre-registered only as a secondary, descriptive metric (PREREGISTRATION §8); the proposal's 15 % queue target was not assessed. | **Not met.** RL is worse than the replica, not 15 % better. |
| 1b. Completed trips not more than 5 % lower | Not a pre-registered metric; arrivals enter only through the gridlock definition (< 90 % of scheduled vehicles). | **Not assessed** as stated. |
| 1c. 2x and 3x: non-inferior delay (within 10 % or ± 0.5 s) and 0 gridlock | v2_eps gridlocks 634/640 at 2x and 640/640 at 3x (Table 14). v3, 16 models pooled (Table 15; `RESULTS_V3.md` "v3 eps vs baselines", main scenario): gridlocks 0/640 at 2x and 91/640 at 3x; car E3 48.90 s at 2x and 92.94 s at 3x against the replica's 26.03 s and 37.19 s. Selected candidate v3_eps_5107 (`RESULTS_V3.md` C1/C2/C3 tables): 0 gridlocks at every density; car delay higher than the replica's by 20.00–24.34 s at 1x and 2x and by 44.31–59.00 s at 3x (both scenarios). | **Not met.** |
| 2a. Ambulance halt time ≥ 60 % lower (< 1.0 s in hard scenarios) | Legacy only. First study (full network, 1x and 2x, 8 ambulances/h): 2.8–4.8 s with the rule off, 0.4–0.7 s on, for all three controllers, so every reduction is at least 75 %. Final-configuration study (1 920 episodes): ambulance zone time-loss lower by 6.7–10 s; the mean time-loss was 63.8–67.6 % lower (`replay/demo/README.md`). The < 1.0 s aim for hard (red-window) scenarios is not assessed. | **Met in the Legacy environment** for halt time at 1x and 2x; hard-scenario aim **not assessed**; **not assessed** under the real plan. |
| 2b. General traffic delay rises by no more than 15 % | First study (Legacy): car E3 paired differences within −0.03 to +0.15 s in five of six controller × density cells; actuated_y3s at 2x rose from 9.64 s to 12.75 s (+32 %, paired difference +3.11 s, 95 % CI [−3.70, +9.93]), driven by one episode (seed 48: 39.59 s ON vs 9.42 s OFF; cause not established). Final-configuration study: within ± 0.03 s (`rl/results/RESULTS.md`). | **Partly met** (Legacy): exceeded the 15 % limit in the first study (actuated, 2x, all episodes included); met in the final-configuration study. |
| 2c. At least three training seeds | The rule is a runtime layer; the final-configuration study used one trained RL model (V3bD_w30_mg60_s0) and one classical controller. | **Not met** as stated. |
| 2d. Individual approach queues remain bounded to prevent directional starvation | Legacy only. The ambulance studies of 2a record no per-approach queues (`rl/results/ambulance/*_episode.csv`, `rl/results/ambulance_final/per_episode.csv`). The only per-approach queue record is one diagnostic re-run (actuated, 2x, seed 48; `rl/results/ambulance_followup.md` Task 2): peak halting queue 2–5 vehicles per approach with the rule off, 8–39 with it on. | **Not assessed:** no per-approach queue metric or bound was defined or recorded in the ambulance studies. |
| 3. T3 service preserved without infinite hold; bounded stop-line waits | A shared 60 s backstop forces the tram phase for every controller; it fired in 145 v2_eps and 1 126 v2_faithful episodes and never for a baseline. Every tram arrived in every baseline episode; in 628 of the 7 680 v2 RL episodes at least one tram had not arrived by the end of the hour, 408 of them gridlocked (`phase_c/per_episode.csv`). Mean tram delay: 3.5–5.3 s baselines, 5.6–23.7 s v2, 13.7–15.3 s v3. Once a tram has waited 60 s, the rule restricts the next decision to the tram phase (`rl/real_plan_study/rp_scheduler.py`); it does not guarantee that the tram clears the junction. A measured maximum wait is not reported. | **Met for the baselines.** For RL, at the one-hour simulation cutoff 628 of the 7 680 v2 episodes had an unfinished tram trip, 408 of which also met the gridlock criterion. |
| 4a. A clean environment passes `rl/verify_env.py` | Recorded `verify_env.py` runs: Appendix A.4 and `SETUP.md` "Optional checks"; the fixed script passed on Windows 11 (Turkish locale) without `PYTHONUTF8` ([PR #27 comment](https://github.com/altugikiz/blinding-lights/pull/27#issuecomment-7709640135)). The golden run also passed in the Mac environment. | **Partly met:** passed in a fresh clone and fresh environment on the reference Mac and on Windows 11 (the fixed script without `PYTHONUTF8`); no run on a clean machine is recorded. |
| 4b. Every metric traces to a seed, a checkpoint and a route configuration | Frozen job lists with sha256 (FR-13, NFR-04); per-episode CSVs with unit, controller, training seed, scenario, density, seed and window; replay manifests with commit and file hashes (Sections 5.5, 5.6). | **Met.** |
| 4c. Replays reproduce times, trajectories and phase decisions with zero discrepancy | The recorder fails the export on any metric mismatch; `tests/test_e2e_realplan.py` reproduces the committed demo replays exactly (pass on macOS, and on Windows 11 in the PR #20 re-run). | **Met** for the two committed real-plan demos on macOS and Windows 11. |

**Engineering objectives.** The four engineering objectives of Section 1.2 are met: the SUMO model
with the municipal plan, the baselines and the masked DQN agent, the frozen evaluation pipeline on
Kaggle, and the replay export with the Unity viewer exist and are covered by the tests in `docs/REQUIREMENTS.md` §4 (Table 13).
The gaps of Section 6.3 remain open.

## 8.2 Conclusions

1. **Primary research question.** Under the municipal phase plan and a shared detector interface, subject to the
   information and control asymmetries described in Sections 5.1 and 5.3, the pre-registered DQN
   design did not match the tuned classical controllers. No RL
   candidate was eligible, and failure criterion (i) is met. The replica and `mp:headlink` had 0
   gridlocks in every Phase C episode and the lowest car delays; at 3x the replica was clearly best.
2. **Exploratory v3.** Changing how forced greens end removed most RL gridlocks at 1x and 2x (16 v3
   models pooled), but the selected v3 candidate (v3_eps_5107) dominated neither baseline, and at 3x
   the replica dominated it. This exploratory finding needs confirmation in a new, separately
   pre-registered study.
3. **Method.** Pre-registration, frozen job lists, determinism gates and byte-exact reproduction made
   the negative result clear and checkable.
4. **Engineering.** The project delivers a reproducible simulation of a real tram junction with its
   municipal phase plan, a test-covered evaluation pipeline on free cloud CPUs, and a replay format
   with a Unity viewer.
5. **Validity.** All findings hold for synthetic, PROVISIONAL demand and an unverified lane geometry
   (Section 7.1). They rank controllers in this model; they do not predict real-junction performance.

## 8.3 Future work

- **Real inputs.** Obtain measured counts and turning movements, verify lane counts and U-turn rules on
  site, then repeat the study without the PROVISIONAL label.
- **v3.** Test the v3 hypothesis in a new pre-registered study on fresh seeds.
- **Parity.** Remove the next-movement information from `mp:headlink` or give it to RL (Amendment 2a),
  and give all controllers the same service guarantee (max-red asymmetry).
- **Pedestrians.** Model groups 5–12 and report pedestrian delay.
- **Emergency vehicles.** Re-evaluate the ambulance rule under the municipal plan, with several
  trained models and hard-scenario halt times.
- **Viewer.** A phase band readable without
  colour, testing with colour-blind users, accessibility requirements with tests, a measured
  frame-rate requirement.
- **Scope extensions.** Coordination with neighbouring junctions and real controller hardware, after
  the security and privacy work of Sections 7.3 and 7.4.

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

[19] German Aerospace Center (DLR) and others, "Traffic Lights," SUMO Documentation, last edited Oct. 12, 2026. [Online]. Available: https://sumo.dlr.de/docs/Simulation/Traffic_Lights.html (accessed Dec. 14, 2026).

[20] A. Raffin, A. Hill, A. Gleave, A. Kanervisto, M. Ernestus, and N. Dormann, "Stable-Baselines3: Reliable reinforcement learning implementations," *Journal of Machine Learning Research*, vol. 22, no. 268, pp. 1–8, 2021. [Online]. Available: https://jmlr.org/papers/v22/20-1364.html

[21] OpenStreetMap contributors, "OpenStreetMap." [Online]. Available: https://www.openstreetmap.org/ (accessed Dec. 14, 2026).

[22] Blinding Lights Project Team, "blinding-lights," source code and technical records, GitHub repository. [Online]. Available: https://github.com/altugikiz/blinding-lights

[23] Blinding Lights Project Team, "CSE491 Project Proposal: Blinding Lights," Akdeniz University, Dept. of Computer Engineering, Oct. 2026.

[24] Blinding Lights Project Team, "CSE 491 Midterm Report — Blinding Lights: Adaptive traffic signal control and emergency/transit priority using deep reinforcement learning," Akdeniz University, Dept. of Computer Engineering, Nov. 7, 2026.


# Appendix A: Installation Guide

This guide summarises `SETUP.md` and `unity/README.md` in the repository [22], which give the full
commands, expected outputs and platform notes. "Not tested" in `SETUP.md` marks a step nobody has run
on that platform.

## A.1 Requirements

**Table 17.** Software required by the project.

| Item | Version | Used for | Source of the pin |
|---|---|---|---|
| Git | any recent | Clone the repository | `SETUP.md` §1 |
| Python | 3.12.12 (tested) | Simulation, training, evaluation, replay export | `rl/requirements-lock.txt` header |
| Python packages | 37 pinned packages, for example gymnasium 1.3.0, stable-baselines3 2.9.0, torch 2.14.0, traci and sumolib 1.27.1 | RL, SUMO control, tests | `rl/requirements-lock.txt` |
| Eclipse SUMO | 1.27.1 | Traffic simulation | `SETUP.md` §3 |
| Unity Editor | 6000.3.9f1 | Replay viewer (optional) | `unity/ProjectSettings/ProjectVersion.txt` |

No GPU is needed. The repository is private, so a GitHub account with access is needed.

## A.2 Clone and Python environment

```bash
git clone https://github.com/altugikiz/blinding-lights.git
cd blinding-lights
python3 -m venv rl/venv
source rl/venv/bin/activate          # Windows: rl\venv\Scripts\activate
pip install -r rl/requirements-lock.txt
```

Git must authenticate over HTTPS (Git Credential Manager or `gh auth login`). Hashed files are marked
`-text` in `.gitattributes`, so Git does not convert their line endings; an old clone made before
these entries must re-create the affected paths once (`SETUP.md` §1). Use the lock file, not
`rl/requirements.txt`, which lacks `yaml`. Tested on macOS arm64 with Python 3.12.12 (`pip check`
clean, `pip freeze` equals the lock). On Windows 11 the lock-file install was run with Python 3.12.10
in the PR #16 and PR #20 reviews; Linux and other Python versions are "not tested" in `SETUP.md`.

## A.3 SUMO 1.27.1 and SUMO_HOME

Pin both packages; without the `sumo-data` pin, `sumo` does not start on macOS.

```bash
pip install eclipse-sumo==1.27.1 sumo-data==1.27.1
export SUMO_HOME="$(python -c 'import sumo; print(sumo.SUMO_HOME)')"
# PowerShell: $env:SUMO_HOME = python -c "import sumo; print(sumo.SUMO_HOME)"
sumo --version                       # Eclipse SUMO sumo 1.27.1
```

The code stops with `KeyError: 'SUMO_HOME'` if the variable is not set; set it in every new terminal.
On Windows, enable Win32 long paths or clone to a short path such as `C:\bl` before installing (the
default limit left a partial install with an `OSError`), and set `$env:PYTHONUTF8 = "1"` if an
encoding error appears. `SETUP.md` §3 gives the details and the macOS framework install.

## A.4 Check the installation

From the repository root, with the venv active and `SUMO_HOME` set:

```bash
python rl/evaluation.py                                   # ends with "GOLDEN: PASS"
python rl/verify_env.py                                   # ends with "All checks passed."
python -m pytest -q rl/real_plan_study rl/test_h.py       # 69 passed, 1 skipped
python -m pytest -q                                       # full suite, including tests/
```

The golden episode takes about 6 s and must report 821 arrivals, tram delay 20.65 s and E3 8.73 s.
On Windows, five legacy tests in `rl/test_h.py` are `xfail`, so the third command gives 64 passed,
1 skipped, 5 xfailed; the full suite gave 191 passed, 1 skipped, 6 xfailed on Windows 11 (PR #20
review). Do not run plain `pytest rl`: scripts in `rl/analysis/` call `sys.exit`. Recorded
`verify_env.py` results (`SETUP.md` "Optional checks"): "All checks passed." (exit code 0) on
2026-12-13 in a fresh clone and fresh environment on the reference Mac (macOS arm64, Python 3.12.12,
pip SUMO 1.27.1), and in a fresh clone of `main` @ `dd6f2d8` with a fresh venv on Windows 11
(Python 3.12.10, pip SUMO 1.27.1, Turkish locale cp1254; PR #27, 2026-12-14) with `PYTHONUTF8=1`.
Without `PYTHONUTF8` that Windows run failed on a "→" in the script's output; the script now prints
ASCII only and the fixed script (`6b50254`) passed without it ([PR #27 comment](https://github.com/altugikiz/blinding-lights/pull/27#issuecomment-7709640135)). Neither run was on a clean machine.

## A.5 Unity viewer and cloud runs (optional)

Install Unity Hub and Editor **6000.3.9f1** (built-in render pipeline, no extra packages). Keep the
repository layout (the viewer reads `../replay/`). In Unity Hub choose **Add → Add project from
disk**, select `unity/`, open `Assets/Scenes/ReplayScene.unity` and press **Play**; the default replay
`replay/demo/normal_1x_RL` plays. The viewer runs inside the Editor; no player build is provided.
Headless tests (Unity closed):

```
"C:\Program Files\Unity\Hub\Editor\6000.3.9f1\Editor\Unity.exe" -batchmode -projectPath unity -runTests -testPlatform EditMode -testResults results.xml -logFile tests.log
```

On 2026-12-12 this passed 142 of 142 tests over 28 demo replays (Windows 11); after 5 tests were added,
the Editor Test Runner (Window → General → Test Runner → EditMode → Run All) passed 147 of 147 on
2026-12-13 (Windows 11, PR #24); with the per-demo phase colour and name test added, batchmode passed
175 of 175 (Windows 11, PR #29). Repeating the full
study on Kaggle needs `rl/cloud/kaggle_bootstrap.sh`, a fine-grained `GITHUB_TOKEN` as a Kaggle secret
and the notebook cells in `rl/cloud/README.md` (Section 5.5); it is not needed to use the results.

# Appendix B: User Guide

This guide covers the three user tasks: run an evaluation, record a replay and watch it. It assumes
Appendix A (venv active, `SUMO_HOME` set, commands from the repository root).

## B.1 Run an evaluation

**One episode.** `python rl/evaluation.py` runs the golden episode (Appendix A.4). `GOLDEN: PASS`
means simulator, packages and code give the recorded result; a mismatch raises
`AssertionError: GOLDEN regression FAILED`.

**The full study** ran on Kaggle through `rl/cloud/phase_b_kaggle.py` (training),
`phase_c_kaggle.py` (402 units, 16 080 episodes) and `v3_kaggle.py`; `rl/cloud/README.md` gives one
notebook cell per stage. A session that fails its CPU or reference check stops; completed units are
skipped on restart. A user who only wants the results does not need this.

**Read the results.** `rl/results/real_plan_study/phase_c/RESULTS_PHASE_C.md` (verdict),
`v3_exploratory/RESULTS_V3.md` (v3), `phase_c/per_episode.csv` (one row per episode; it holds v1 and
v2 rows, so filter on `design` first) and `rl/results/RESULTS.md` (Legacy history). Report 3x car
delay with its gridlock share and call 3x the "3x demand stress test".

## B.2 Record a replay

A replay is one deterministic episode, not a statistical result. To record a real-plan episode from
the frozen job list `jobs_v3.json` (it also holds the baselines):

```bash
python replay/record_realplan.py --label replica-3-20 --scenario main --density 2x \
    --seed 20011 --window 0809 --out replay/demo/realplan_replica-3-20_main2x_20011_0809 \
    --work <scratch dir>
```

`--label` is a label of `per_episode.csv` (for example `v3_eps_5107`). For an RL label the model
sha256 is checked against `eval/MODELS.json`. Nothing is written under `rl/results/`. Legacy episodes
use `replay/record_episode.py` (for example `--controller RL --scenario normal_1x --seed 8001 --window
0809 --density 1x --ambulance none`); `replay/make_demos.py` re-creates the 26 Legacy demos. Validate
every new folder:

```bash
python replay/validate_replay.py replay/demo/normal_1x_RL      # exit code 0 = VALID
```

It checks schemas, CSV headers, every sha256 in `manifest.json`, 1 s time continuity, the 21-link
signal string and that every lane exists in the network.

## B.3 Watch a replay in the Unity viewer

Open the scene and press **Play** (Appendix A.5). To change the replay, press **L** (or click
**Demos**): the list shows every folder under `replay/demo/` with a `manifest.json`; choose with ↑ / ↓
and Enter, or click. Alternatively, set **Replay Folder** on the `ReplayPlayer` object (or click
**Browse replay folder…**) and click **Reload**. There are 28 demos: 26 Legacy (folder names keep old
keys; `high_3x` is the 3x demand stress test) and the 2 real-plan demos of Section 5.6.

**Table 18.** Playback and interface keys. Every action also has a button; **G** shows the list in
the viewer. The time line can also be clicked and dragged.

| Key | Action | Key | Action |
|---|---|---|---|
| Space | Play / pause (at the end: play again) | J / K | Previous / next event |
| Z / X | Back / forward 1 s | L | Demo list (↑ / ↓, Enter, Esc) |
| C / V | Back / forward 30 s | U / I | Smaller / larger text: 80, 100, 125, 150 % (remembered) |
| B / N | Slower / faster: 1x, 5x, 20x, 60x | H / G | Hide or show the interface / help |

**Table 19.** Camera controls of the viewer. **Tab** switches between the two modes.

| Watch mode (default) | Action | Free-fly mode | Action |
|---|---|---|---|
| Left mouse drag | Orbit around the target | Mouse | Look around |
| Mouse wheel | Zoom | W A S D | Fly |
| W A S D / arrow keys | Move the target | E / Q | Up / down |
| 1 / 2 / 3 | Top-down / oblique / street-level view | Shift | 4× faster |
| F | Frame the controlled junction | Esc | Release the cursor |
| R | Slow automatic orbit on/off | | |
| T | Follow the next tram; Esc stops following | | |

**Screen.** Roads are drawn as asphalt with one line per lane; tram tracks have a lighter bed, rails
and an orange centre line. Vehicles are low-poly models scaled to the replay's length and width (a
car's model and colour carry no information); the tram model is generic, not the real T3. Each signal
link has a traffic light over its stop line, with the lamp on the lens of its state (red top, yellow
middle, green bottom), and a road mark past the stop line whose shape gives the state: bar = `r`,
diamond = `y`, filled triangle = `G`, hollow triangle = `g`. The signal panel shows the phase name,
the seconds in the state, and a shape and a word (Go, Yield, Yellow, Stop) per approach and
direction. The time line shows the phase band and event markers (`!` warning, `A` ambulance, `T`
tram). The replay card shows scenario, controller, seed, demand, ambulance on/off and the sha256
status; labels mark an ambulance and the followed tram. If a sha256 check fails the panel shows
**FAILED** (FR-21); re-create the folder from Git or record it again. Without Play, **Load preview** on
the `ReplayPlayer` Inspector shows a chosen second in the Scene view.

## B.4 Troubleshooting

**Table 20.** Common problems and their fixes (from `SETUP.md` and `unity/README.md`).

| Symptom | Cause | Fix |
|---|---|---|
| `KeyError: 'SUMO_HOME'` | `SUMO_HOME` not set in this terminal | Set it again (Appendix A.3) |
| `No module named 'yaml'` | Installed from `rl/requirements.txt` | Install from `rl/requirements-lock.txt` |
| `OSError` in `pip install eclipse-sumo` (Windows) | Path length limit | Long paths or a short clone path (A.3) |
| `UnicodeDecodeError` or SUMO `invalid byte` | Non-UTF-8 Windows locale | `$env:PYTHONUTF8 = "1"` |
| INVALID or FAILED after a Windows clone | Line endings converted in an old clone | Re-create hashed paths (`SETUP.md` §1) or re-clone |
| pytest INTERNALERROR | Plain `pytest rl` | `python -m pytest -q` from the root |
| macOS `dyld: Library not loaded` | Newer `sumo-data` | Pin `sumo-data==1.27.1` |

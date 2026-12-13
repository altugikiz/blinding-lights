# Design decisions

This document records the key design and technology decisions of blinding-lights. Each one has
the context, the options (the chosen one and at least two alternatives), a comparison table that
uses the same criteria for every option, the decision, the rationale, the consequences, and the
related requirements from [`REQUIREMENTS.md`](REQUIREMENTS.md). The UML diagrams are in
[`uml/`](uml/) and the standards are in [`STANDARDS.md`](STANDARDS.md).

## How to read this document

**Labels.** Every option has one of two labels:

- **Considered at the time.** The repository documents the option as considered or tried before
  the decision (with a file and section), or Altuğ confirmed it (cited as *Confirmed by Altuğ,
  2026-12-13*).
- **Retrospective comparison (for this report).** The option was **not** evaluated when the
  decision was made. It appears here only so that the choice can be compared with a reasonable
  alternative. No statement says or implies that it was considered at the time.

**Sources.** Every statement cites a repository file (path and section), Altuğ's confirmation, or
an official documentation page / a paper in `thesis/literature/references.bib` (BibTeX key). Text
that could not be sourced is marked **[CONFIRM: Altuğ]**. A table cell that says *not checked*
means nobody checked that point for this report, and no value was filled in for it. All external
pages were read on **2026-12-13**.

**Scope.** As everywhere in this repository, the network and the demand are **PROVISIONAL**
(`CLAUDE.md` "Data provenance rule", "Demand provenance", "Network provenance").

### Source keys

Repository files (paths relative to the repository root):

| Key | File |
|---|---|
| PREREG | `rl/results/real_plan_study/PREREGISTRATION.md` |
| V3PLAN | `rl/results/real_plan_study/v3_exploratory/V3_PLAN.md` |
| COMPUTE | `rl/results/real_plan_study/COMPUTE_ESTIMATE.md` |
| TUNING | `rl/results/real_plan_study/TUNING.md` |
| KDET | `rl/cloud/KAGGLE_DETERMINISM.md` |
| CLOUD | `rl/cloud/README.md` |
| RESULTS | `rl/results/RESULTS.md` |
| CONTRACT | `replay/CONTRACT.md` |
| REPLAY | `replay/README.md` |
| SCA | `replay/SCHEDULED_COUNT_AUDIT.md` |
| UNITY | `unity/README.md` |
| GS | `docs/GETTING_STARTED.md` |
| REQ | `docs/REQUIREMENTS.md` |
| LIT | `thesis/literature/LITERATURE_TABLE.md` |
| RPC | `rl/results/real_plan_study/phase_c/RESULTS_PHASE_C.md` |
| RV3 | `rl/results/real_plan_study/v3_exploratory/RESULTS_V3.md` |
| RPA | `sumo/data/real_signal_plan/README.md` |
| CONF | Confirmed by Altuğ, 2026-12-13 |

External sources (official pages, read 2026-12-13):

| Key | Page |
|---|---|
| X-SUMO | Eclipse SUMO home page, <https://eclipse.dev/sumo/> (licence: EPL-2.0 and GPL-2.0; "open source … multi-modal traffic simulation package") |
| X-TRACI | SUMO docs, TraCI, <https://sumo.dlr.de/docs/TraCI/index.html> |
| X-LIBSUMO | SUMO docs, Libsumo, <https://sumo.dlr.de/docs/Libsumo.html> |
| X-GUI | SUMO docs, sumo-gui, <https://sumo.dlr.de/docs/sumo-gui.html> |
| X-FCD | SUMO docs, FCD output, <https://sumo.dlr.de/docs/Simulation/Output/FCDOutput.html> |
| X-PT | SUMO docs, Public Transport, <https://sumo.dlr.de/docs/Simulation/Public_Transport.html> |
| X-CF | CityFlow docs, <https://cityflow.readthedocs.io/en/latest/introduction.html>, <https://cityflow.readthedocs.io/en/latest/roadnet.html>, <https://cityflow.readthedocs.io/en/latest/flow.html> |
| X-CFGH | CityFlow repository, <https://github.com/cityflow-project/CityFlow> (Apache-2.0 licence) |
| X-VISSIM | PTV Vissim, <https://www.ptvgroup.com/en/products/ptv-vissim> and <https://www.ptvgroup.com/en/products/ptv-vissim/pricing> |
| X-SB3TIPS | Stable-Baselines3 docs, "Reinforcement Learning Tips and Tricks", section "Which algorithm should I use?", <https://stable-baselines3.readthedocs.io/en/master/guide/rl_tips.html> |
| X-SB3 | Stable-Baselines3 docs, algorithms table, <https://stable-baselines3.readthedocs.io/en/master/guide/algos.html>; DQN <https://stable-baselines3.readthedocs.io/en/master/modules/dqn.html>; PPO <https://stable-baselines3.readthedocs.io/en/master/modules/ppo.html>; A2C <https://stable-baselines3.readthedocs.io/en/master/modules/a2c.html> |
| X-MPPO | sb3-contrib docs, Maskable PPO, <https://sb3-contrib.readthedocs.io/en/master/modules/ppo_mask.html>; algorithm index <https://sb3-contrib.readthedocs.io/en/master/> |
| X-ORACLE | Oracle Cloud Infrastructure docs, Always Free resources, <https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm> |
| X-AZURE | Azure for Students, <https://azure.microsoft.com/en-us/free/students/> |
| X-UNITY | Unity Student plan, <https://unity.com/products/unity-student> |
| X-UTF | Unity Test Framework package page, <https://docs.unity.com/en-us/engine/current/manual/packages-list/packages-all/pack-core/com-unity-test-framework> |
| X-THREE | three.js home page, <https://threejs.org/> ("JavaScript 3D Library") |
| X-KAGGLE | Kaggle documentation, Notebooks, <https://www.kaggle.com/docs/notebooks>, accessed 2026-12-13 via browser (the page is rendered by JavaScript, so automated fetches see only the title; the text was read in a browser, CONF). Verbatim: "At time of writing, each Notebook editing session is provided with the following resources: 12 hours execution time for CPU and GPU notebook sessions and 9 hours for TPU notebook sessions"; under "CPU Specifications": "4 CPU cores" and "30 Gigabytes of RAM". |

Papers are cited by their BibTeX key in `thesis/literature/references.bib`. The keys added for
D-02 (`mnih2015human`, `genders2016using`, `ault2021resco`, `haydari2022drlits`,
`schneider_dqnreview`, `lee2024maclight`) were read on 2026-12-13 (abstract page, and the full text
for the quoted result sentences of `ault2021resco`, `lee2024maclight`, `genders2016using` and
`schneider_dqnreview`).

## Summary

| ID | Decision | Chosen | Alternatives (label) |
|---|---|---|---|
| D-01 | Traffic simulator | SUMO 1.27.1 | CityFlow (considered at the time); PTV Vissim (retrospective) |
| D-02 | RL algorithm | DQN (Stable-Baselines3), masked | PPO / Maskable PPO (retrospective); A2C (retrospective) |
| D-03 | How action constraints reach the agent | Action mask inside DQN (`MaskedDQN`, `RPMaskedDQN`) | Silent action override (considered at the time); reward penalty (considered at the time) |
| D-04 | Baseline controllers | Municipal replica + MP+pTSP (headlink) + fixed-time reference | SUMO-generated actuated programs (considered at the time); MP+pTSP in `full` mode (considered at the time); reactive MP+TSP (considered at the time) |
| D-05 | Max-red service guarantee | RL only; baselines in shadow mode | No guarantee (v1; considered at the time); max-red for every controller (considered at the time) |
| D-06 | Green started by max-red (v3, exploratory) | Actuated with the replica's extension test | 8 s minimum then free control (v2; considered at the time); hold to max green (retrospective) |
| D-07 | RL reward | v2: −in − backlog − 29·n_tram | v1: out − in − 29·n_tram (considered at the time); movement pressure, PressLight style (considered at the time) |
| D-08 | Exploration during training | Masked ε-greedy (`eps` arm) | Final-configuration behaviour (`faithful` arm; considered at the time); unmasked ε-greedy with invalid actions replaced (retrospective) |
| D-09 | Decision timing | Green-only decisions, first at 8 s then every 5 s | Legacy timing (decisions inside transitions; considered at the time); fixed 5 s steps with a 10-step min-green counter (considered at the time) |
| D-10 | Statistical decision rule | Paired t intervals, Bonferroni over candidates, dominance = C1 ∧ C2 ∧ C3 | Unpaired comparison of means (retrospective); one weighted composite score (retrospective) |
| D-11 | Gridlock definition | Definition A (per-episode demand-file count, 0.9 rule) | Definition B (fixed count per density, 0.7 rule or > 300 in network; considered at the time); arrival fraction only, no flag (retrospective) |
| D-12 | Experimental method | Pre-registration before any run; post-hoc work labelled exploratory | Post-hoc design labelled exploratory as the only method (considered at the time, used for v3); tuning after seeing test results (retrospective) |
| D-13 | Compute platform | Kaggle CPU notebooks (free) | Own MacBook; Azure for Students; Oracle Cloud Always Free (all considered at the time) |
| D-14 | Cross-platform determinism policy | One platform per study + determinism gate + CPU check per session | Mix Mac and Kaggle models (considered at the time); Kaggle-only torch determinism settings (considered at the time, documented fallback) |
| D-15 | Visualisation client | Unity 6000.3.9f1 | SUMO-GUI (retrospective); web viewer with three.js (retrospective) |
| D-16 | Simulation → viewer data link and format | Recorded replay folders per contract v1.1 (JSON + gzip CSV, JSON Schema, sha256 manifest) | Live TraCI streaming to the viewer (retrospective); SUMO FCD output files (retrospective) |

---

## D-01 Traffic simulator

**Context.** The study simulates the Meltem Bulvarı × Baha Sürelsan Caddesi junction **with the
T3 tram**, under the real municipal signal plan, with external controllers that choose phases
(REQ FR-01, FR-02, FR-05). Only free tooling is used (REQ NFR-08).

**Options.**

- **SUMO** (chosen). *Considered at the time* (CONF).
- **CityFlow.** *Considered at the time* (CONF).
- **PTV Vissim.** *Retrospective comparison (for this report).* Only CityFlow was evaluated
  besides SUMO at the time; Vissim was not (CONF).

| Criterion | SUMO | CityFlow | PTV Vissim |
|---|---|---|---|
| Cost / licence | Open source, EPL-2.0 and GPL-2.0 (X-SUMO) | Open source, Apache-2.0 (X-CFGH) | Commercial licence modes; pricing on request; a student version exists (X-VISSIM) |
| Tram / public transport | Documented: buses, trams, trains; stops as `<busStop>`/`<trainStop>` (X-PT) | The roadnet and flow formats document roads, lanes, intersections, traffic lights and vehicles; none mentions buses, trams, rail or stops (X-CF) | "Simulate bus and tram operations and test signal priority" (X-VISSIM) |
| External signal control | TraCI: TCP client/server, retrieve values and manipulate objects "on-line" (X-TRACI) | Traffic lights defined per intersection with `lightphases` (X-CF roadnet); described as a "multi-agent reinforcement learning environment" (X-CF) | not checked |
| Use in the cited literature | IntelliLight was evaluated in a SUMO simulation (LIT, `wei2018intellilight`); `alvarezlopez2018sumo` describes SUMO's public-transport modelling and external signal control (LIT) | not in `references.bib` | not in `references.bib` |
| Import of the real network from OpenStreetMap | Used: netconvert builds the network from the OSM extract `sumo/osm_bbox.osm.xml.gz` (`sumo/osm.netccfg` `osm-files`); demand from osmWebWizard (`sumo/osm.passenger.trips.xml` header) | not checked | not checked |
| Reproducible install | Pinned `eclipse-sumo==1.27.1` from pip (`README.md` "Getting started"); golden regression checks it (REQ NFR-01) | not checked | not checked |

**Decision.** SUMO 1.27.1, controlled from Python through TraCI (`rl/real_plan_study/rp_episode.py`
`RPEpisode.start`, `traci.start`).

**Rationale.** SUMO was chosen over CityFlow for three reasons (CONF):

- **(a) Tram / public-transport modelling.** The T3 tram is part of the problem (REQ FR-01, FR-05,
  FR-06). SUMO documents trams with stops (X-PT); the CityFlow format pages read for this report do
  not mention public transport (X-CF).
- **(b) The sumo-rl + TraCI ecosystem.** TraCI lets an external Python client retrieve values and
  manipulate objects "on-line" (X-TRACI). The project pins `traci==1.27.1` and `sumo-rl==1.4.5`
  (`rl/requirements-lock.txt`), and sumo-rl's `SumoEnvironment` is used by the earlier studies and
  the replay recorder (e.g. `replay/record_episode.py`, `rl/ambulance_hard.py`).
- **(c) Importing the real Antalya network from OpenStreetMap.** The network was generated by
  netconvert from an OSM extract and the demand by osmWebWizard (`sumo/osm.netccfg`;
  `sumo/osm.passenger.trips.xml` header; `CLAUDE.md` "Network provenance"). The import is
  PROVISIONAL, not a verified road model (`CLAUDE.md` "Network provenance").

In addition, SUMO is open source (X-SUMO), so it fits the free-tooling requirement (REQ NFR-08);
Vissim is sold under commercial licences (X-VISSIM).

**Consequences / trade-offs.**

- TraCI is a socket protocol, and the SUMO docs state that it slows the simulation down (X-TRACI).
  The measured cost is 9.1 s per evaluation episode on one Mac process (COMPUTE §1).
- The OSM-generated network is PROVISIONAL (`CLAUDE.md` "Network provenance").

**Related requirements.** FR-01, FR-02, FR-04, FR-05, NFR-01, NFR-08.

---

## D-02 RL algorithm

**Context.** The agent picks the next green phase from a discrete set (Discrete(5) in the real-plan
study, PREREG §4a D1) under an action mask (PREREG §4a D2).

**What the repository records.** DQN is present from the first experiments (git log: `427705a`
"DQN v2: pressure reward + min_green=10, baseline comparison", 2026-09-22). Maskable PPO is
mentioned once, in RESULTS "G4 — MaxGreenEnforcer behaviour and recommendation" ("With MaskablePPO
or DQN's masking wrapper, the agent selects from valid actions"): it is mentioned as a masking
option, not evaluated. A2C does not appear in the repository. Both alternatives below are therefore
retrospective.

**Options.**

- **DQN** (Stable-Baselines3 `DQN`, subclassed as `MaskedDQN` in `rl/masked_dqn.py` and
  `RPMaskedDQN` in `rl/real_plan_study/rp_masked_dqn.py`) (chosen).
- **PPO / Maskable PPO.** *Retrospective comparison (for this report).*
- **A2C.** *Retrospective comparison (for this report).*

| Criterion | DQN | PPO / Maskable PPO | A2C |
|---|---|---|---|
| Discrete action space | Yes; Box no (X-SB3 DQN) | Yes (X-SB3 PPO); Maskable PPO: Discrete yes (X-MPPO) | Yes (X-SB3 A2C) |
| Learning style | Replay buffer and target network (X-SB3 DQN); listed with "off-policy algorithms" (X-SB3 algos) | Combines ideas from A2C (multiple workers) and TRPO (X-SB3 PPO) | Uses multiple workers "to avoid the use of a replay buffer" (X-SB3 A2C) |
| Action masking available | Not in SB3 core; the project adds it in `MaskedDQN.predict` and in the target (`rl/masked_dqn.py` docstring); sb3-contrib lists no masked DQN (X-MPPO index) | Maskable PPO in sb3-contrib: "invalid action masking" for PPO (X-MPPO) | not in the sb3-contrib index (X-MPPO index) |
| Use in the cited literature | IntelliLight (deep Q-learning) and PressLight (DQN) (LIT); DQN agent in SUMO at an isolated intersection (`genders2016using`); "most commonly applied RL method" in TSC (`schneider_dqnreview`); IDQN in RESCO (`ault2021resco`) | IPPO in RESCO (`ault2021resco`) and in MacLight's comparison (`lee2024maclight`) | FMA2C in RESCO builds on advantage actor-critic agents (`ault2021resco`) |
| Training stability reported in the cited literature | Off-policy IDQN and CoLight: "robust initial performance", then "tend to collapse shortly thereafter" (`lee2024maclight`) | IPPO: stable policy improvement across all scenarios (`lee2024maclight`) | not checked |
| Continuity with earlier project results | All earlier studies and the final configuration use `MaskedDQN` (PREREG §4a "Reused from the final configuration") | none | none |

**Decision.** DQN with action masking, SB3 `MlpPolicy` default architecture and the hyperparameters
of the final configuration (PREREG §4a).

**Rationale.**

- **Initial literature review.** DQN-based controllers were already in the project's initial
  literature review: IntelliLight, a deep Q-learning controller evaluated in SUMO, and PressLight,
  a DQN with a pressure-based reward (LIT, `wei2018intellilight`, `wei2019presslight`).
- **The most common RL method in traffic signal control.** A systematic review of deep Q-learning
  for traffic signal control calls it "the most commonly applied RL method" in this field
  (`schneider_dqnreview`, abstract), and a survey of deep RL for intelligent transportation states
  that (deep) RL-based traffic signal control applications "have been studied extensively in the
  literature" (`haydari2022drlits`, abstract).
- **An established setup that matches ours.** A deep RL agent trained in SUMO to control one
  isolated intersection is an established setup (`genders2016using`), and it is the setup of this
  study: one junction, simulated in SUMO (D-01).
- **Competitive in a public benchmark.** RESCO compares fixed-time, max-pressure and greedy
  baselines with IDQN, IPPO, MPLight and FMA2C in SUMO scenarios. When more realistic signal
  layouts and advanced sensing are assumed, "a distributed deep-Q learning approach is shown to
  outperform previously reported state-of-the-art algorithms in many cases" (`ault2021resco`).
- **Reuse of past transitions on a CPU-only budget.** DQN is off-policy: it stores past
  transitions and reuses them through experience replay, and it uses a separate target network for
  stability (`mnih2015human`; X-SB3 DQN). For discrete actions in a single process, the
  Stable-Baselines3 documentation states that "DQN with extensions (double DQN, prioritized
  replay, …) are the recommended algorithms" and that "DQN is usually slower to train (regarding
  wall clock time) but is the most sample efficient (because of its replay buffer)" (X-SB3TIPS).
  This matters because training runs on free, CPU-only Kaggle notebooks within a fixed budget
  (REQ NFR-08, NFR-09). This is documented library guidance, not a result measured in this
  project. Two limits apply: the same page names slower wall-clock training as the cost, and for
  multiprocessed training it suggests trying PPO or A2C instead (X-SB3TIPS); and the project uses
  SB3's vanilla DQN without the extensions the recommendation names (see the consequences below).
- **Fit with the project design.** The actions are discrete phases (Discrete(5), PREREG §4a D1),
  which SB3's DQN supports (X-SB3 DQN); invalid actions are masked inside DQN (REQ FR-10; D-03);
  and the pre-registration fixes one algorithm in advance (PREREG §4a; D-12).
- **Continuity.** For the real-plan study, DQN was **reused from the final configuration** so that
  the study changes only what the real plan requires (PREREG §4a "Reused from the final
  configuration (cite)").

**Consequences / trade-offs.**

- SB3's DQN has no masking, so the project maintains its own masked subclass (`rl/masked_dqn.py`,
  `rl/real_plan_study/rp_masked_dqn.py`). That subclass bypassed SB3's ε-greedy, which was found
  later (PREREG Amendment 2 b; see D-08).
- SB3's DQN is "vanilla" without Double/Dueling/Prioritized replay (X-SB3 DQN); the project does
  not add them.
- **Known risk: early performance, later collapse.** MacLight reports that off-policy methods
  such as IDQN and CoLight, "while exhibiting robust initial performance, tend to collapse shortly
  thereafter" (`lee2024maclight`). The project has its own documented RL failures: in the earlier
  all-red Study B, 7/10 models collapsed to a constant phase (`CLAUDE.md` "All-red retraining study
  (B)"); in Phase C, every one of the 32 v2 models gridlocked in at least 4 of its 8 validation
  episodes (none was collapsed), so there was no eligible RL candidate (RPC "Primary-question
  verdict"); the exploratory v3 models were gridlock-free in validation but their car delay stayed
  above both classical controllers (RV3 "Eligibility and candidates"; `README.md` "Real-plan
  study"). These are recorded as a known risk of the chosen method; this document does not claim
  that the DQN family caused them.
- The real-plan study gave **no eligible RL candidate** (`README.md` "Real-plan study"), so a
  different algorithm remains an open question for future work. This document makes no claim about
  how PPO or A2C would have done.

**Related requirements.** FR-10, FR-11, FR-16, NFR-03, NFR-08, NFR-09.

---

## D-03 How action constraints reach the agent

**Context.** Minimum and maximum green, tram service and max-red must restrict which phase the
agent may choose (REQ FR-03, FR-05, FR-06, FR-09).

**Options.** All three are discussed in RESULTS "G4 — MaxGreenEnforcer behaviour and
recommendation".

- **Action mask inside DQN** (chosen). *Considered at the time* (RESULTS G4 "Recommendation:
  action masking + time_in_phase in observation").
- **Silent action override** (`MaxGreenEnforcer` with `enforce_max_green=True`: the environment
  replaces the chosen action). *Considered at the time* (RESULTS G4; `rl/env_config.py`
  `enforce_max_green`).
- **Reward penalty** for staying in the current phase. *Considered at the time* (RESULTS G4
  "Implementation note": "apply the mask as a reward penalty … to incentivise switching").

| Criterion | Action mask | Silent override | Reward penalty |
|---|---|---|---|
| Stored transition matches the executed action | Yes: the replay buffer stores the executed action and the exact next-state mask (PREREG Amendment 4 B, v2) | No: "the reward belongs to action B … systematic corruption in off-policy learning" (RESULTS G4) | Yes; the agent's action executes (RESULTS G4) |
| Constraint guaranteed | Yes: invalid Q set to −inf before argmax (`rl/masked_dqn.py` docstring) | Yes, by override (RESULTS G4) | No, only an incentive (RESULTS G4) |
| Library change needed | Subclass of SB3 DQN (`rl/masked_dqn.py`) | None (environment-side) | None (RESULTS G4) |

**Decision.** Masking in the agent: `MaskedDQN` (final configuration) and `RPMaskedDQN` with the
scheduler's exact mask (`rl/real_plan_study/rp_scheduler.py` `Scheduler.mask`; PREREG §4a D2,
Amendment 4 B).

**Rationale.** RESULTS G4 shows that the override corrupts off-policy learning and that a penalty
cannot guarantee safety rules such as max green; the mask keeps every transition consistent and
enforces the rule.

**Consequences / trade-offs.** Max-red depends on r_p, which is not in the observation, so from v2
on the mask comes from the scheduler, not from the observation (PREREG Amendment 4 B,
"Consequences for the RL implementation").

**Related requirements.** FR-03, FR-05, FR-06, FR-09, FR-10, FR-11.

---

## D-04 Baseline controllers

**Context.** The study question is whether RL can match or beat a replica of the municipal
controller and the adapted classical baseline, with the same information and the same objective
(PREREG §1).

**Options.**

- **Chosen set:** municipal replica (fully actuated, proactive tram priority, PREREG §4b);
  MP+pTSP adapted in `headlink` mode (PREREG §4c); fixed-time as a lower-bound reference only
  (PREREG §4d).
- **SUMO-generated actuated programs** (`actuated(y3)`, `actuated(y3+skip)`). *Considered at the
  time*: they were baselines in the earlier studies (`CLAUDE.md` "Current state", "Controllers
  compared").
- **MP+pTSP in `full` mode.** *Considered at the time*: part of the pre-registered tuning grid
  (PREREG §6; TUNING "Selection set").
- **Reactive MP+TSP.** *Considered at the time*: compared in the TSP study (`CLAUDE.md` "TSP control
  experiment").

| Criterion | Chosen set | SUMO actuated programs | MP+pTSP `full` | Reactive MP+TSP |
|---|---|---|---|---|
| Follows the real municipal plan | Replica: P1→P4 sequence, skip, gap-out, PT insertion (PREREG §4b) | No; programs generated by netconvert, "not real signal plans" (`CLAUDE.md` "Network provenance") | Same phase limits as the chosen MP (PREREG §4c) | No real-plan version; PREREG §4 lists no such controller |
| Validation result (8 episodes) | replica:3:20 car 24.39 s / tram 5.18 s; mp:headlink car 22.39 s / tram 5.51 s; 0 gridlocks (TUNING) | not run in this study | car 23.04 s / tram 5.32 s, 0 gridlocks; not selected (TUNING) | not run in this study |
| Tram priority | Replica and MP: proactive at D = 100 m (PREREG §4b, §4c) | not checked | proactive, D = 100 m (PREREG §4c) | Reactive; earlier result: MP+pTSP lower tram delay than MP+TSP everywhere (`CLAUDE.md` "Proactive-TSP experiment", H2) |

**Decision.** The chosen set, with frozen parameters `replica:3:20` and `mp:headlink`
(`rl/results/real_plan_study/frozen_baselines.yaml`).

**Rationale.**

- The replica is the comparison the study question asks for (PREREG §1).
- MP+pTSP was the best tuned classical controller of the final configuration ("Tuned MP+pTSP is not
  dominated by any RL candidate", `README.md` "Current Status").
- `headlink` vs `full` was decided by the pre-registered rule (lowest validation car delay among
  0-gridlock configurations; PREREG §6, TUNING).
- Fixed-time is not part of any hypothesis test and serves as the σ reference policy (PREREG §4d).

**Consequences / trade-offs.** The baselines read information a real loop detector cannot observe
(head vehicle's movement, routes). This is declared as a limitation (PREREG Amendment 2 a).

**Related requirements.** FR-07, FR-08, FR-16, FR-17.

---

## D-05 Max-red service guarantee

**Context.** In Phase B v1, 164/192 RL health episodes gridlocked, against 0/18 for the baselines.
The diagnosis found that nothing stopped the RL from starving a one-lane Baha approach
(PREREG Amendment 4 A).

**Options.** All three are documented in PREREG Amendment 4 A–B.

- **Max-red for the RL only; baselines in shadow mode** (chosen). *Considered at the time.*
- **No guarantee** (the v1 design). *Considered at the time* (it was v1).
- **Max-red for every controller.** *Considered at the time*: a read-only shadow pre-check was run
  before the amendment (Amendment 4 A "Pre-check that shaped item B").

| Criterion | RL only | None (v1) | All controllers |
|---|---|---|---|
| Gives the RL a service guarantee | Yes (Amendment 4 B) | No; v1 RL 164/192 gridlocked (Amendment 4 A) | Yes |
| Changes the frozen baselines | No; byte-identical, verified (Amendment 4 B, J; REQ FR-09) | No | Yes: actions differ in 6/6 fixed-time, 10/14 mp:headlink, 2/14 replica:3:20 episodes (Amendment 4 A) |
| Symmetric between controllers | No; declared limitation (Amendment 4 B "Limitation") | Yes | Yes |

**Decision.** Max-red with R_p = 159/169/184/184 s restricts the RL's action set only; it never
writes the signal and adds no information (PREREG Amendment 4 B).

**Rationale.** Each baseline already has a structural guarantee (cycle, sequence or pressure), and
applying the rule to them would have changed the frozen baselines; "The user therefore decided that
max-red restricts the RL only" (PREREG Amendment 4 A).

**Consequences / trade-offs.** The guarantee is asymmetric, and every RL-vs-baseline comparison is
reported with that caveat (PREREG Amendment 4 B).

**Related requirements.** FR-09.

---

## D-06 Green started by max-red (v3, exploratory)

**Context.** After Phase C, the author's reading was that a phase forced by max-red gets only the
8 s minimum, so the queue does not clear (V3PLAN 5.1). v3 is **exploratory** and cannot change the
Phase C verdict (V3PLAN Amendment 5 status).

**Options.**

- **Actuated forced green** using the replica's extension test (g_p = 3 s, d_det = 20 m) (chosen
  for v3). *Considered at the time* (V3PLAN 5.2).
- **v2 behaviour:** the ordinary mask returns at the first decision point (8 s). *Considered at the
  time* (V3PLAN 5.2 "v2 (unchanged reference)").
- **Hold the forced phase to its max green.** *Retrospective comparison (for this report).*

| Criterion | Actuated (v3) | v2 (8 s then free) | Hold to max green |
|---|---|---|---|
| New parameters | None; same code and frozen parameters as `replica:3:20` (V3PLAN 5.2 item 2) | None | None; max greens 55/45/30/30 s from the plan (PREREG §2) |
| Green length after forcing | Until gap-out or max green (V3PLAN 5.2 items 3–4) | 8 s minimum, then the agent decides (V3PLAN 5.2) | Always max green (by definition of this option) |
| Test result | Gridlock-free models at 1x/2x; car delay still clearly higher than both classical controllers (`README.md` "Real-plan study") | Phase C: no eligible RL candidate (`README.md` "Real-plan study") | not evaluated |

**Decision.** v3 = v2 with the single change "actuated forced green" behind the flag
`forced_green="actuated"` (`rl/real_plan_study/rp_episode.py` `RPEpisode`; REQ FR-11).

**Rationale.** The change reuses a rule that already exists and is frozen, so it adds no tuned
parameter (V3PLAN 5.2 item 2). For the third option (hold to max green), which is retrospective, no
rationale is recorded.

**Consequences / trade-offs.** Designed after the results were known, so it is hypothesis-generating
only (V3PLAN Amendment 5).

**Related requirements.** FR-06, FR-11.

---

## D-07 RL reward

**Context.** The v1 diagnosis found that the exit-lane `out` term rose when vehicles were stuck on
a blocked exit, and that the insertion backlog was invisible (PREREG Amendment 4 A, D).

**Options.**

- **v2 reward** r = [−in − B − (w−1)·n_tram]/σ_v2, w = 30 (chosen). *Considered at the time*
  (PREREG Amendment 4 D).
- **v1 reward** r = [out − in − (w−1)·n_tram]/σ (final configuration). *Considered at the time*
  (PREREG §4a; Amendment 4 D).
- **Movement-pressure reward (PressLight style).** *Considered at the time*: planned as stage 5 and
  halted at the pre-registered scale gate (`CLAUDE.md` "Stage 5"; `wei2019presslight`).

| Criterion | v2 | v1 | Movement pressure |
|---|---|---|---|
| Rises when the exit is blocked | No; `out` term removed (Amendment 4 D) | Yes (Amendment 4 A, D4 finding 3) | not evaluated (stage halted) |
| Sees the insertion backlog | Yes, term B (Amendment 4 D) | No (Amendment 4 A) | No (definition in `CLAUDE.md` "Stage 5") |
| Tram weight | Explicit, w = 30 (Amendment 4 D) | Explicit, w = 30 (PREREG §4a) | not defined |
| Status | Used in v2 and v3 (REQ FR-10) | Used in v1, retained for description (Amendment 4 A) | Halted: σ5 = 0.2667 ≤ 1 (`CLAUDE.md` "Stage 5") |

**Decision.** v2 reward with σ_v2 = 12.9444 (REQ FR-10), plus a rescaled observation (same
information, new scale; PREREG Amendment 4 C).

**Rationale.** Each change answers a diagnosed v1 failure mode (PREREG Amendment 4 A, D).

**Consequences / trade-offs.** v2 is declared the final design, with no iteration on validation
results (PREREG Amendment 4 G).

**Related requirements.** FR-10.

---

## D-08 Exploration during training

**Context.** The final configuration's mask overrode SB3's ε-greedy, so after the 1 000 warm-up
steps the agent never explored (PREREG Amendment 2 b).

**Options.**

- **Masked ε-greedy, `eps` arm** (chosen, primary). *Considered at the time* (PREREG Amendment 2 b).
- **Final-configuration behaviour, `faithful` arm** (secondary, descriptive). *Considered at the
  time* (PREREG Amendment 2 b).
- **Unmasked ε-greedy with invalid actions replaced by the environment** for the whole run.
  *Retrospective comparison (for this report)*; the repository uses this only for the warm-up
  (PREREG Amendment 2 b).

| Criterion | `eps` | `faithful` | Unmasked ε-greedy |
|---|---|---|---|
| Explores after warm-up | Yes, uniform over valid actions with probability ε (Amendment 2 b) | No (Amendment 2 b) | Yes |
| Stored action = executed action | Yes (Amendment 4 B) | Yes (Amendment 4 B) | Only if the replacement is stored; this is the D-03 override problem (RESULTS G4) |
| Same as earlier studies | No | Yes, exact (Amendment 2 b) | No |
| Phase C outcome | k_eps = 0 (V3PLAN Amendment 5 status) | k_faithful = 0 (same) | not evaluated |

**Decision.** Both arms trained with the same 16 seeds; decisions use the primary `eps` arm only;
v3 trains the `eps` arm only (PREREG Amendment 2 b; V3PLAN 5.3).

**Rationale.** The pre-registered schedule (ε 1.0→0.05) only has an effect if exploration actually
happens; `faithful` keeps continuity with the final configuration (PREREG Amendment 2 b).

**Consequences / trade-offs.** Twice the training compute (32 runs; COMPUTE "Amendment 2/3 update").

**Related requirements.** FR-10, FR-11.

---

## D-09 Decision timing

**Context.** With yellow 3 s + all-red 3 s = 6 s > 5 s decision step, legacy decisions landed
inside the all-red interval with a stale observation (`rl/configs/PROTOCOL_ALLRED_C.md`
"Motivation").

**Options.**

- **Green-only decisions, first at 8 s of green, then every 5 s, last step shortened to end at
  max green** (chosen, real-plan study). *Considered at the time* (PREREG §2 "Decision schedule").
- **Legacy timing** (decisions may fall inside a transition). *Considered at the time*
  (Study B; `PROTOCOL_ALLRED_C.md`).
- **Fixed 5 s steps with a min-green counter of 10 decision units** (final configuration).
  *Considered at the time* (PREREG §2 "Deviation"; `rl/results/ERRATA.md` E3 as cited there).

| Criterion | Real-plan schedule | Legacy | Final-config fixed 5 s |
|---|---|---|---|
| Decision inside a transition | Never (PREREG §2) | ~12–33 % of decisions inside all-red (`PROTOCOL_ALLRED_C.md` "Motivation") | Never (green_only, `CLAUDE.md` "Study C") |
| Minimum green in true seconds | 8 s (PREREG §2) | Median ~9 s, 68–89 % < 10 s (`CLAUDE.md` "Errata" E3) | ~10 s median (`CLAUDE.md` "Errata" E3) |
| Ends exactly at the plan's max green | Yes (PREREG §2) | not checked | not checked |
| RL trainability observed | (see D-02 consequences) | Study B: 7/10 collapsed (`CLAUDE.md` "All-red retraining study (B)") | Study C: 0/10 collapsed (`CLAUDE.md` "Study C") |

**Decision.** The real-plan schedule, identical for every controller (PREREG §2; REQ FR-03, FR-04).

**Rationale.** It keeps green_only semantics and uses the real plan's minimum green of 8 s
(PREREG §2 table "min green P1–P4 | 8 s | from plan").

**Consequences / trade-offs.** It is a deviation from the final configuration and is listed as one
(PREREG §2).

**Related requirements.** FR-03, FR-04.

---

## D-10 Statistical decision rule

**Context.** RL candidates are compared with tuned baselines on car delay, tram delay and gridlock
(PREREG §9).

**Options.**

- **Paired t intervals by (seed, window), Bonferroni level 1 − 0.05/k over candidates, "X dominates
  Y" = C1 ∧ C2 ∧ C3 reported separately** (chosen). *Considered at the time* (PREREG §9; taken over
  from `rl/configs/PROTOCOL_ALLRED_B.md` and `rl/analysis/study_d_test.py`).
- **Unpaired comparison of the two controllers' means.** *Retrospective comparison (for this
  report).*
- **One weighted composite score of car and tram delay.** *Retrospective comparison (for this
  report).*

| Criterion | Chosen | Unpaired | Composite score |
|---|---|---|---|
| Uses the pairing by seed and window | Yes, n = 40 (PREREG §9) | No (by definition) | depends on the test used |
| Keeps car and tram delay as separate conditions | Yes, C1 and C2 (PREREG §9) | can | No (by definition) |
| Needs a car/tram weight | No | No | Yes (by definition) |
| Multiplicity control | Bonferroni over candidates; no further correction across densities, stated next to every claim (PREREG §9) | not defined | not defined |

**Decision.** The chosen rule, with Clopper–Pearson 95 % intervals for safety counts and seed
robustness (PREREG §8, §9; REQ FR-17).

**Rationale.**

- It is the rule of the earlier studies, reused for comparability (PREREG §9 "exactly as the final
  configuration").
- **Paired design.** Every controller is evaluated on the same seeds and windows: evaluation seeds
  10001–10020 × windows 0809/1700, n = 40 per cell (PREREG §7), used for the v2 models of both arms
  and the frozen baselines (PREREG Amendment 4 I); the comparison is paired by (seed, window)
  (PREREG §9 "Pairing").
- **Composite score.** Not recorded. (The study's interpretation rule reports partial outcomes per
  condition "without an overall winner", PREREG §11.)

**Consequences / trade-offs.** No correction across densities or comparison directions
(PREREG §9).

**Related requirements.** FR-16, FR-17.

---

## D-11 Gridlock definition

**Context.** Gridlock enters eligibility (0 validation gridlocks) and condition C3 (PREREG §4a, §9).

**Options.** Definitions A and B are both in the code (SCA "Definitions of 'scheduled cars' in the
codebase").

- **Definition A:** gridlock iff arrived cars < 0.9 × the `<vehicle>` count of the episode's
  demand file (chosen). *Considered at the time* (SCA).
- **Definition B:** fixed count per density (844/1688/2532), gridlock iff arrived < 0.7 × that
  count or more than 300 vehicles in the network (`rl/evaluation.py`). *Considered at the time*
  (SCA; the basis of the legacy stage-1/2 gridlock).
- **Arrival fraction only, no binary flag.** *Retrospective comparison (for this report).*

| Criterion | A | B | Fraction only |
|---|---|---|---|
| Matches the episode's own demand | Yes, per-seed count (SCA) | No, constant per density (SCA) | Yes (`arrived_frac` is already in the episode row, `rl/real_plan_study/rp_episode.py` `finish`) |
| Usable as a count for C3 and eligibility | Yes (PREREG §8, §9) | Yes | No (by definition) |
| Used by the v2s studies | All eight; 21 060 episodes recomputed, 0 reclassified (`CLAUDE.md` "Unity replay package"; SCA "Verdict") | Overwritten by A in every v2s driver (SCA) | — |

**Decision.** Definition A (PREREG §8; REQ FR-15).

**Rationale.** The audit found it to be the canonical definition of every v2s study (SCA "Verdict").

**Consequences / trade-offs.** `rl/evaluation.py` still returns Definition B; the replay recorder
once used it by mistake and was fixed to A (SCA).

**Related requirements.** FR-15.

---

## D-12 Experimental method

**Context.** Earlier deep-RL work shows that seeds and implementation details can change measured
results (`henderson2018reproducibility`); pre-registration separates planned confirmatory analyses
from exploratory ones (`nosek2018preregistration`).

**Options.**

- **Pre-registration** committed alone before any implementation, training or evaluation, with
  dated amendments before the runs they affect (chosen). *Considered at the time* (PREREG header,
  commit `4134609`).
- **Post-hoc design labelled exploratory.** *Considered at the time*: used for v3, which "cannot
  overturn, qualify or re-open the Phase C verdict" (V3PLAN Amendment 5).
- **Tuning or changing the design after seeing test results.** *Retrospective comparison (for this
  report)*; PREREG §9 forbids it ("No reruns, parameter changes or model changes after seeing test
  results").

| Criterion | Pre-registration | Post-hoc, exploratory | Post-hoc tuning |
|---|---|---|---|
| Can support a confirmatory claim | Yes (PREREG §9) | No (V3PLAN Amendment 5) | No (`nosek2018preregistration`) |
| Protects the test seeds | Disjoint seed sets enforced in code (REQ FR-12) | Own seed set 20001–20020 (V3PLAN 5.4) | No |
| Freezes inputs | Job lists frozen by sha256 (REQ FR-13) | `jobs_v3.json` frozen (V3PLAN Addendum 1) | No |
| Effort | Every change needs an amendment (PREREG Amendments 1–5) | Same, labelled exploratory | Low |

**Decision.** Pre-registration for the confirmatory study; any later idea runs as a labelled
exploratory follow-up.

**Rationale.** The study reports a negative primary result ("no eligible RL candidate",
`README.md` "Real-plan study"), and pre-registration makes it clear that this result was not shaped
by the outcome (`nosek2018preregistration`; PREREG §11 "Reported regardless of outcome").

**Consequences / trade-offs.** Five amendments were needed (PREREG); v3's better gridlock result
cannot change the verdict (`README.md` "Real-plan study").

**Related requirements.** FR-12, FR-13, FR-16, FR-17, FR-18, NFR-04.

---

## D-13 Compute platform

**Context.** Phase B needed 32 training runs of 200 000 steps and Phase C thousands of evaluation
episodes (COMPUTE "Amendment 2/3 update", "Amendment 4 update"). Only free options were acceptable
(REQ NFR-08).

**Options.** All four were considered at the time (CONF).

- **Kaggle CPU notebooks** (chosen). *Considered at the time* (CONF).
- **Altuğ's own MacBook.** *Considered at the time* (CONF).
- **Azure for Students.** *Considered at the time* (CONF).
- **Oracle Cloud Always Free.** *Considered at the time* (CONF).

| Criterion | Kaggle | Own MacBook | Azure for Students | Oracle Always Free |
|---|---|---|---|---|
| Cost | Free (REQ NFR-08) | Owned machine (CONF) | $100 credit for 12 months, no credit card (X-AZURE) | Always Free tier (X-ORACLE) |
| Available to the project | Yes, used (CLOUD) | Yes (CONF) | No: sign-up rejected (CONF) | Not chosen: "Kaggle was much simpler to use and its free resources were sufficient." (CONF) |
| CPU resources | Intel Xeon @ 2.20 GHz, 4 logical CPUs, measured (COMPUTE "Amendment 2/3 update"); documented: "4 CPU cores", "30 Gigabytes of RAM" (X-KAGGLE) | Reference Mac of COMPUTE = Altuğ's MacBook Air M4, 16 GB (CONF): 10 cores, training median 66.0 min per run (COMPUTE §1) | not checked | Ampere A1: 1 500 OCPU hours and 9 000 GB hours per month (equivalent to 2 OCPUs and 12 GB); AMD micro: 1/8 OCPU, 1 GB (X-ORACLE) |
| Session / runtime limit | "12 hours execution time for CPU and GPU notebook sessions" (X-KAGGLE); the runners are planned around the 12 h session (COMPUTE "Amendment 2/3 update") | none | not checked | Idle Always Free instances may be reclaimed (X-ORACLE) |
| Effect on Altuğ's own machine | none; runs remotely | Training runs take hours and block the machine Altuğ also uses for his part-time job; heat was also a concern (CONF) | none; would run remotely | none; would run remotely |
| Reproduces the Mac reference | Golden, 20 verification and 112 selection episodes byte-identical; RL training differs at float level (PREREG Amendment 3) | Reference platform (PREREG §10) | not tested | not tested |

**Decision.** Kaggle CPU notebooks for all Phase B trainings, the health check and all Phase C and
v3 episodes (PREREG Amendment 3; CLOUD).

**Rationale.**

- It is free and was available (REQ NFR-08; CLOUD).
- It reproduces every non-training reference of the Mac byte for byte (PREREG Amendment 3).
- The MacBook was excluded because training runs take hours and the same machine is used for
  Altuğ's part-time job; heat was also a concern (CONF). Azure for
  Students was not available because the sign-up was rejected (CONF). Oracle Cloud Always Free was
  not chosen because "Kaggle was much simpler to use and its free resources were sufficient" (CONF).

**Consequences / trade-offs.**

- The 12 h session cap shapes the runners: lanes, waves of 4 runs, resumable evaluation, and no
  cross-session resume of training (COMPUTE "Amendment 2/3 update"; PREREG Amendment 3; CLOUD).
- Results are pushed to the `kaggle-runs` branch (GS §7).
- A GitHub token is kept in Kaggle Secrets and used only at run time (CLOUD "Kaggle notebook cell").

**Related requirements.** NFR-02, NFR-03, NFR-08, NFR-09.

---

## D-14 Cross-platform determinism policy

**Context.** RL training on Kaggle differs from the Mac at float level once gradient updates start
(PREREG Amendment 3).

**Options.**

- **One platform per study, a determinism gate at every lane session, and a CPU check** (chosen).
  *Considered at the time* (PREREG Amendment 3, Amendment 3 addendum; KDET "Decision").
- **Mixing Mac and Kaggle models in one study.** *Considered at the time* and excluded (PREREG §10,
  Amendment 3).
- **Kaggle-only torch determinism settings** (`OMP_NUM_THREADS=1`,
  `torch.use_deterministic_algorithms(True)`, …). *Considered at the time* as a documented fallback,
  not implemented (KDET "Decision").

| Criterion | Chosen | Mix platforms | Kaggle-only settings |
|---|---|---|---|
| Models comparable within a study | Yes (PREREG Amendment 3) | No: first difference at ≈ 1 900 steps, max \|Δ parameter\| 1.4e-1 after 10 000 steps (PREREG Amendment 3) | Yes on Kaggle |
| Changes Mac behaviour / golden | No (KDET "Decision") | No | No (opt-in, Kaggle only) |
| Detects a different host CPU | Yes: an AMD EPYC session was rejected by the gate (PREREG Amendment 3 addendum) | No | not by itself |
| Extra cost | ≈ 0.18–0.2 h gate per session (COMPUTE "Amendment 2/3 update", "Amendment 4 update") | none | new Kaggle reference needed (KDET) |

**Decision.** The chosen policy; Kaggle was found SELF_DETERMINISTIC without extra settings
(KDET; PREREG Amendment 3).

**Rationale.** It keeps every model of a study on one platform and stops a session that would mix
results, without changing the Mac reference (KDET "Decision").

**Consequences / trade-offs.** Sessions on a CPU other than `Intel(R) Xeon(R) CPU @ 2.20GHz` run
nothing and are restarted (PREREG Amendment 3 addendum).

**Related requirements.** NFR-01, NFR-02, NFR-03, NFR-04.

---

## D-15 Visualisation client

**Context.** The simulation results are shown in a 3D viewer for the team and the report
(`unity/README.md`). Unity was planned from the start, and the team structure had two members on Unity from the
start (CONF).

**Options.**

- **Unity 6000.3.9f1** (chosen). Planned from the start; no alternative to Unity was evaluated at the
  time (CONF).
- **SUMO-GUI.** *Retrospective comparison (for this report).*
- **Web viewer with three.js.** *Retrospective comparison (for this report).*

| Criterion | Unity | SUMO-GUI | three.js web viewer |
|---|---|---|---|
| Cost | Student plan free for eligible students (X-UNITY); used under a Unity Student licence (REQ NFR-08) | Part of SUMO, open source (X-SUMO) | not checked |
| Needs SUMO on the viewing machine | Reads `network/` and replay folders from `../replay/`; the steps in UNITY "Open the project" install no SUMO | Yes: input is a SUMO configuration file (X-GUI) | No (would read the same files) |
| Automated tests | Unity Test Framework EditMode tests (X-UTF); 147/147 pass in the Editor (REQ §3.3; earlier 142/142 in batchmode) | not checked | not checked |
| 3D scene | Yes (UNITY "What is shown") | not checked | "JavaScript 3D Library" (X-THREE) |

**Decision.** Unity, reading the replay contract (D-16).

**Rationale.** Planned from the start (CONF). The two alternatives in the table are retrospective;
no comparison was made at the time, and two team members worked on Unity from the start (CONF).

**Consequences / trade-offs.**

- A second language and toolchain (C#, Unity editor) next to Python (UNITY "Code").
- The editor version is pinned (`unity/ProjectSettings/ProjectVersion.txt`).
- `JsonUtility` cannot read nested arrays, so a small JSON reader was written
  (UNITY "Code", `MiniJson.cs`).

**Related requirements.** FR-21, FR-22, FR-23, NFR-08.

---

## D-16 Simulation → viewer data link and format

**Context.** The viewer must show exactly what a recorded evaluation episode did, without changing
any result (REPLAY: "does **not** change any model, reward, network, demand, controller, ambulance
rule, protocol or result").

**Options.**

- **Recorded replay folders per contract v1.1** (chosen): `manifest.json` with sha256 of every
  file, `vehicles.csv.gz`, `signals.csv.gz`, `events.csv`, `metrics.json`, JSON Schemas
  (CONTRACT).
- **Live TraCI streaming from a running SUMO to the viewer.** *Retrospective comparison (for this
  report).*
- **SUMO's own FCD output files.** *Retrospective comparison (for this report).*

| Criterion | Replay folders | Live TraCI | FCD output |
|---|---|---|---|
| Effect on study results | None: read-only hook, checked ON vs OFF (`replay/noninterference_check.py` docstring; `replay/record_realplan.py` docstring) | not checked | not checked |
| SUMO needed while viewing | The viewer reads files only; UNITY "Open the project" lists no SUMO step | Yes: the client connects to a running SUMO server (X-TRACI) | No |
| Content | Vehicles every 1 s, 21-character signal state every 1 s, events, live metrics (CONTRACT) | Any value TraCI can retrieve (X-TRACI) | Location, speed and other attributes of every vehicle (and person) each step (X-FCD); the page lists no signal-state attribute (X-FCD) |
| Integrity check | sha256 per file, schema validation, standalone validator (CONTRACT "Built-in validation"; REQ FR-19) | none built in | not checked |
| Metrics tied to the stored study results | `stored_comparison`; a mismatch fails the export (REQ FR-20) | No | No |

**Decision.** Recorded replay folders; JSON for metadata, gzip-compressed CSV for the per-second
tables, JSON Schema draft 2020-12 as the normative definition (CONTRACT; `replay/schema/*.json`
`$schema`).

**Rationale.**

- Recording does not change the study (`replay/noninterference_check.py`).
- Every replay can be checked on its own with `validate_replay.py`, which needs only the Python standard library (REPLAY, introduction).
- The viewer only reads files, and the setup steps in UNITY "Open the project" include no SUMO install.
- A replay is "one deterministic episode, not a statistical result" (CONTRACT), so the viewer never
  needs a live simulation.
- Why CSV + gzip was chosen over other table formats: reason not recorded (CONTRACT describes the
  files but gives no reason for the format).

**Consequences / trade-offs.**

- Replays are static: the viewer cannot change the control while it plays (UNITY "Not in scope").
- Files under `replay/` must be stored byte-exact (`.gitattributes` `replay/** -text`; REQ NFR-05).
- Lane connections are not exported (CONTRACT changelog 1.1).

**Related requirements.** FR-19, FR-20, FR-21, NFR-05, NFR-06.

---

## Choices not recorded as deliberate decisions

These were checked and left out because the repository shows no deliberate choice between options:

- **TraCI vs libsumo.** The code uses `traci` (e.g. `rl/real_plan_study/rp_episode.py`). No
  file, document or commit message mentions libsumo. For reference, the SUMO docs list libsumo
  limits: no GUI on Windows and no multiple clients (X-LIBSUMO).
- **Python packages** (`gymnasium`, `sumo-rl`, `torch`). They are pinned in
  `rl/requirements-lock.txt`, but no comparison is documented.

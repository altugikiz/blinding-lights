# Glossary

Terms and abbreviations used in the project, in alphabetical order. The source of each
definition is given in parentheses. For setup and running, see
[`GETTING_STARTED.md`](GETTING_STARTED.md).

Source abbreviations: **CL** = `CLAUDE.md`, **RS** = `rl/results/RESULTS.md`,
**PR** = `rl/results/real_plan_study/PREREGISTRATION.md`, **KG** = `rl/cloud/README.md`,
**RP** = `replay/README.md`, **RM** = `README.md`.

---

**1x / 1.5x / 2x / 2.5x / 3x (density)** — The multiplier of traffic demand relative to the base
demand; 1x is the base demand, 3x is three times it. The demand is synthetic, not measured
counts; this is why the 3x scenario is called the "3x demand stress test", never "rush hour".
(CL "Demand provenance")

**Actuated** — A signal program that extends or shortens green time based on detected vehicle
demand. The project uses the SUMO programs `y3` (3 s yellow) and `y3s` / "y3+skip" (skips the
"Tram + right turns" phase when there is no demand) as baseline controllers.
(RS; header comment of `sumo/tls_actuated_y3_skip.add.xml`)

**All-red** — The safety interval after yellow and before the next green, in which all
directions are red. In the project's final reference configuration, every yellow is followed
by 3 s of all-red. (CL "Final reference configuration")

**Amendment** — A formal, dated change to a pre-registered study plan, added before the runs it
affects. The real plan study has Amendments 1–5; each states clearly what it changes and what
it does not change. (PR "Amendment 1" … "Amendment 5")

**Arm: eps / faithful** — The two training arms in Phase B. `eps`: the primary arm, with masked
ε-greedy exploration; `faithful`: the secondary arm, which keeps the behaviour of the final
configuration unchanged. (PR Amendment 2)

**Checkpoint** — A model file saved at fixed step intervals during training. In the real plan
study one is saved every 10 000 steps. (PR §4a)

**CİMER (Cumhurbaşkanlığı İletişim Merkezi, Presidential Communication Centre)** — The channel
citizens use to send requests to Turkish public institutions. The junction's real signal plan
was requested through this channel, and Antalya Büyükşehir Belediyesi answered on 28.10.2026;
traffic counts are not in the answer. (CL "Data provenance rule")

**Collapse / D10 collapse probe** — A model choosing the same action in almost every state.
Probe: on a fixed scenario, if ≥ 95% of the unmasked argmax decisions are one action, the model
counts as "collapsed". (PR D10; CL "Stage 3b")

**Determinism gate** — The check on Kaggle, before training starts, that the smoke command run
twice gives results equal to each other and to the reference. If it fails, the session stops
without training. (KG "Phase B on Kaggle")

**DQN (Deep Q-Network)** — An RL algorithm that estimates the expected long-term reward (Q
value) of each action with a neural network. The project uses SB3's DQN as the mask-aware
`MaskedDQN` (`rl/masked_dqn.py`). (PR §4a)

**E3 (junction-zone car delay)** — The delay cars experience in the 200 m zone around the
junction. The primary metrics for comparing controllers are E3 and tram delay; network-wide
total delay is secondary. (CL "Metric policy"; RS "E3 — Robust 200 m zone delay")

**ε-greedy (epsilon-greedy)** — An exploration method: with probability ε a random action is
chosen, otherwise the best known action. In the project, ε decays from 1.0 to 0.05 over the
first 10% of training. (PR §4a, Amendment 2)

**Exploratory / confirmatory** — Confirmatory analysis tests a pre-registered hypothesis.
Exploratory analysis is designed after the results are seen and only generates new hypotheses;
this is why v3 is marked "exploratory". (PR Amendment 5)

**Fixed-time** — A signal controller that runs the phases in a fixed order with fixed
durations. In the real plan study it is used only as a lower-bound reference. (PR §4d)

**Golden regression** — One recorded scenario (actuated y3+skip, 1x, seed 42, 08:00–09:00, with
trams) is run again and the result is compared with the recorded values. It catches code
changes that break earlier results; the records refer to it as "821 / 20.65 / 8.73".
(RS "L3"; PR §10)

**Green_only (decision timing)** — A decision mode in which no decision ever falls inside a
yellow or all-red transition; on a phase change the whole transition runs and control returns
at the first green second. It is part of the final reference configuration.
(CL "All-red Study C", "Final reference configuration")

**Gridlock** — Traffic jams at the junction and does not clear. In the project, an episode
counts as a "gridlock episode" if the number of arrived vehicles is below 90% of the vehicles
scheduled at that density; 3x E3 is always reported together with the gridlock share.
(CL "Metric policy")

**Headlink** — A way of assigning queues to phases in Max-Pressure: each lane's queue is
counted once, for the phase that serves the link of that lane's front vehicle. The old
"shared" count gave the queues of shared lanes to the wrong phase.
(RS, `rl/pressure.py` `compute_phase_pressure(mode="headlink")`)

**Kaggle** — A cloud platform that offers free CPU/GPU notebooks. Training and evaluation for
the real plan study run on Kaggle CPU notebooks, which push their results to the `kaggle-runs`
branch. (KG)

**Lane (Kaggle lane)** — One of the parallel parts the Kaggle job list is split into; each lane
runs in a separate notebook session. Not to be confused with a road lane in SUMO. (KG)

**Mask / action mask** — The set of rules that blocks actions the RL agent cannot choose at
that moment; for example, changing phase before the minimum green has passed, or choosing PT
when there is no tram. (PR D1)

**Max green / min green** — The longest and shortest time a phase can stay green. In the real
plan, min green is 8 s for P1–P4; max green is P1 55 / P2 45 / P3 30 / P4 30 s.
(PR §2 table)

**Max-Pressure (MP)** — A classical adaptive control method that, at each decision, chooses the
phase with the highest "pressure" (incoming queue minus outgoing queue). The project has the
`headlink` and `full` (PressLight Definition 5.3) variants.
(CL "Single-junction RL experiments CLOSED"; RS)

**Max-red (maximum-red guarantee)** — A service guarantee added to the RL in the v2 design of
the real plan study: if the time a phase has been red (r_p) exceeds the limit (R_p), the agent
must choose that phase. It only restricts the RL's action set; it does not write to the signal
directly. (PR Amendment 4 B)

**MP-full** — The full form of Max-Pressure according to PressLight Definition 5.3. It gave low
tram delay, but its car E3 was higher than headlink MP's.
(CL "Single-junction RL experiments CLOSED")

**Municipal replica** — A fully actuated controller that imitates the municipality's real signal
plan: fixed P1→P2→P3→P4 order, skipping empty phases, extension with gap-out, and proactive tram
priority. (PR §4b)

**P1–P4 and PT (phases)** — The vehicle phases P1, P2, P3, P4 in the real signal plan (one phase
per approach arm) and the tram phase PT. PT can be chosen only when a tram is detected.
(PR §2 table, D1)

**Phase A / B / C (study phases)** — The phases of the real plan study: A is validation, tuning
and smoke training; B is training on Kaggle; C is evaluation on the evaluation seeds. (PR; KG)

**Pre-registration** — Writing the hypotheses, metrics and decision rules before any run and
committing them on their own. The aim is to prevent changing the rules after seeing the
results. (PR title)

**PROVISIONAL** — The label put on results that depend on an unverified or nominal value; these
results cannot be used for performance evaluation. The project's demand and network geometry
are currently PROVISIONAL.
(CL "Data provenance rule", "Demand provenance", "Network provenance")

**pTSP (proactive TSP)** — A TSP variant that requests priority while the tram is still
approaching (at a given distance D). MP+pTSP gives Max-Pressure the same tram distance
information the RL sees, plus proactive priority. (CL "Proactive-TSP experiment")

**Replay (Unity recording)** — One deterministic simulation episode written to a file so that it
can be played in Unity. It is not a statistical result; it is for visualisation only. (RP)

**Replay buffer** — The memory in which DQN stores past experiences (state, action, reward, next
state) and samples them at random during training. In the project its size is 50 000. It has
nothing to do with the Unity "replay". (PR §4a, Amendment 4)

**Reward scale σ** — The constant the training reward is divided by: the standard deviation of
the raw per-step reward under a reference policy. Scaling the reward is meant to make training
stable. (PR D5; CL "Stage 3b")

**RL (Reinforcement Learning)** — A machine learning method in which an agent learns to make
decisions from the reward it gets by interacting with an environment. In the project, the agent
chooses the junction's next phase. (RM; PR D1)

**SB3 (Stable-Baselines3)** — A library of ready-made RL algorithms based on PyTorch; the
project's DQN implementation comes from it (`stable_baselines3==2.9.0`).
(RM "Key Dependencies"; `rl/requirements-lock.txt`)

**Seed** — The starting value of the random number generator; the same seed gives the same
result. The project keeps training, validation (101/102) and evaluation seeds separate;
evaluation seeds are not used before selection. (PR D8, "Validation set"; KG)

**SUMO (Simulation of Urban MObility)** — An open-source microscopic traffic simulator. The
project uses version 1.27.1. (RM)

**Teleport** — SUMO removing a vehicle from the network and moving it further along its route;
in the project, the one example is a teleport done to resolve a collision. Collision and
teleport counts are reported separately in the results. (CL "Collision/teleport diagnosis")

**TLS (Traffic Light System)** — The signal controller of a junction in SUMO. The target
junction's TLS controls 21 links. (RM "Target Intersection")

**TraCI (Traffic Control Interface)** — The interface that lets external programs such as Python
read and control a running SUMO simulation step by step. Its version must match the SUMO version
(1.27.1). (RM; `rl/requirements-lock.txt`)

**Tram weight w** — The weight given to trams in the RL reward; the effective weight is w − 1.
At w = 1 trams contributed nothing to the reward; the final configuration uses w = 30.
(CL "Study D", "Errata"; PR §4a)

**TSP (Transit Signal Priority)** — A rule that gives public transport vehicles such as trams
priority at the signal. In the project, reactive TSP forces the tram phase after a tram has
waited 60 s at the stop line. (CL "TSP control experiment")

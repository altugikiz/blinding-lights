# Literature table

## Deep reinforcement learning

| Ref | Method | Setting | Key finding | Relevance to our study |
| --- | --- | --- | --- | --- |
| [wei2018intellilight](https://faculty.ist.psu.edu/jessieli/Publications/2018-KDD-IntelliLight.pdf) | Deep Q-learning that observes the traffic state and the signal phase and evaluates keeping or changing the current phase. | SUMO intersection simulation fed with synthetic demand and with vehicle arrivals derived from camera data in Jinan. | In the synthetic-demand experiments, the model performed better than fixed-time and other baseline controllers. | Gives an example of how traffic observations can become DQN inputs and phase decisions. |
| [wei2019presslight](https://faculty.ist.psu.edu/jessieli/Publications/2019-KDD-presslight.pdf) | DQN whose reward function uses the pressure derived from the vehicle distribution on inbound and outbound lanes. | Simulations built with synthetic arterial scenarios and with traffic-flow data from arterials in the USA and China. | In the scenarios studied, the pressure-based DQN gave shorter average travel times than the baseline methods, including classic Max-Pressure. | For the DQN and Max-Pressure comparison, shows how pressure is used both in a decision rule and in a learning reward. |
| [mnih2015human](https://doi.org/10.1038/nature14236) | Deep Q-network (DQN): off-policy deep Q-learning that reuses past transitions through experience replay and uses a separate target network. | — | Experience replay and a target network make deep Q-learning stable. | Defines the algorithm family our MaskedDQN / RPMaskedDQN builds on (Stable-Baselines3 DQN). |
| [genders2016using](https://arxiv.org/abs/1611.01142) | Deep reinforcement learning agent that selects signal phases. | Traffic microsimulator SUMO, isolated intersection. | Builds an adaptive traffic signal control agent with deep RL in SUMO. | Same basic setup as ours: a DQN-type agent trained in SUMO on one isolated intersection. |
| [ault2021resco](https://datasets-benchmarks-proceedings.neurips.cc/paper/2021/hash/f0935e4cd5920aa6c7c996a5ee53a70f-Abstract-round1.html) | RESCO benchmark: SUMO scenarios with baselines (fixed-time, max-pressure, greedy) and RL controllers (IDQN, IPPO, MPLight, FMA2C). | SUMO scenarios with realistic signal layouts. | With more realistic signal layouts and advanced sensing, a distributed deep-Q learning approach outperformed previously reported state-of-the-art algorithms in many cases. | Supports DQN-type agents as a competitive choice against Max-Pressure-family and policy-gradient controllers. |
| [haydari2022drlits](https://doi.org/10.1109/TITS.2020.3008612) | Survey of deep RL applications in intelligent transportation systems. | Literature survey. | Traffic signal control applications based on (deep) RL have been studied extensively in the literature. | Places RL-based signal control at one junction in an extensively studied field. |
| [schneider_dqnreview](https://repository.tudelft.nl/file/File_dd04ad92-3d98-4c41-998e-45c1c3b6fe01) | Systematic literature review of deep Q-learning traffic signal controllers (environment, state, action, reward and evaluation choices). | Literature review. | Describes deep Q-learning as the most commonly applied RL method for traffic signal control; much agent design is trial-and-error. | Supports DQN as the mainstream RL choice for traffic signal control. |
| [lee2024maclight](https://arxiv.org/abs/2412.15703) | On-policy traffic signal controller compared with IPPO, IDQN, CoLight and DuaLight. | Traffic simulation scenarios with several seeds. | Off-policy methods such as IDQN and CoLight showed robust initial performance but tended to collapse shortly thereafter. | Names a known risk of DQN-family controllers (early performance, later collapse). |

## Max-Pressure signal control

| Ref | Method | Setting | Key finding | Relevance to our study |
| --- | --- | --- | --- | --- |
| [varaiya2013maxpressure](https://doi.org/10.1016/j.trc.2013.08.014) | Phase selection by a pressure computed from the inbound and outbound queues and the saturation flows of turning movements. | Stochastic point-queue model of a network of signalized intersections, with numerical examples. | Under the model's assumptions, Max-Pressure can stabilize the network for demand inside the capacity region. | Defines the phase-selection rule and the theoretical assumptions behind the Max-Pressure controller at Meltem. |
| [wongpiromsarn2012backpressure](https://dspace.mit.edu/entities/publication/9eee1fa6-5c01-4d53-9ea9-7288482a51cc) | Distributed back-pressure control that weights local inbound–outbound queue differences by service rates. | Theoretical model of a signalized road network and a simulation comparison with SCATS. | The method was proven to reach the network flow capacity under the model, and the simulation showed shorter queues than SCATS. | Helps explain which local queue data the controllers of the Max-Pressure family need for their phase decisions. |

## Public transport and tram signal priority

| Ref | Method | Setting | Key finding | Relevance to our study |
| --- | --- | --- | --- | --- |
| [diakaki2015transitpriority](https://ietresearch.onlinelibrary.wiley.com/doi/10.1049/iet-its.2014.0112) | Literature review that classifies public transport priority methods as reactive, proactive, conditional and by other operational properties. | Public transport priority research, simulations and field applications. | Proactive strategies can plan earlier for the arriving vehicle and need additional predictions, such as the dwell time at a stop. | Sets the distinction between priority based on approach detection and strategies that use an earlier arrival prediction for the T3 tram. |
| [wadjas2003advanced](https://www1.coe.neu.edu/~pfurth/Furth%20papers/2003%20transit-signal%20arterial%20advanced%20detection.pdf) | Proactive priority that predicts the arrival window of the light-rail vehicle in advance and adapts phase lengths and cycle time. | Simulation of the Huntington Avenue light-rail corridor in Boston. | In simulation, advanced detection and timing adaptation improved the travel time and the service regularity of light-rail vehicles. | Shows how predicting an arrival window before the signal decision can be applied to the T3 crossing at Meltem. |
| [zhou2019trampriority](https://pdfs.semanticscholar.org/11e6/04511e37813fd0ba77b26711a4f43ce13840.pdf) | Joint optimization of the tram timetable with conditional early green, green extension and phase insertion decisions. | Numerical example and a case study based on a tram line in Ningbo, China. | In the examples studied, joint optimization lowered the average person delay compared with timetable optimization alone and signal priority alone. | Justifies treating the delays of tram and road users together when tram priority is evaluated. |

## Actuated signal control

| Ref | Method | Setting | Key finding | Relevance to our study |
| --- | --- | --- | --- | --- |
| [koonce2008timing](https://ops.fhwa.dot.gov/publications/fhwahop08024/chapter5.htm) | Technical manual for detector calls, minimum and maximum green, and phase termination by the gap between vehicles. | Basic timing chapter of the FHWA manual for signalized intersections. | Actuated control calls phases by detector demand and extends the green time according to predefined timing parameters. | Sets which detector and green-time parameters describe the actuated control used in the Meltem comparison. |
| [wang2018actuated](https://doi.org/10.1016/j.trc.2018.08.002) | Analytical queueing models and a Monte Carlo comparison that study green extension triggered by an advance detector. | Model of an isolated two-phase intersection where two one-way streets cross. | In the model studied, the critical vehicle headway that minimizes delay became shorter as traffic demand increased. | Justifies documenting the green-extension setting and the demand scenarios together when an actuated controller is defined for Meltem. |

## SUMO, reproducibility and preregistration

| Ref | Method | Setting | Key finding | Relevance to our study |
| --- | --- | --- | --- | --- |
| [alvarezlopez2018sumo](https://elib.dlr.de/127994/) | Presentation of SUMO's tools for network and demand preparation, intermodal vehicle modelling, external control and model validation. | Microsimulation scenarios, including the Bologna and Acosta examples. | SUMO supports modelling individual vehicles and public transport in the same scenario, collecting detector data and controlling signals externally. | Supports representing the Meltem network, the tram routes and the controllers in one common microsimulation environment. |
| [henderson2018reproducibility](https://arxiv.org/abs/1709.06560) | Experimental methodology study that examines differences in random seeds, hyperparameters and implementations in deep RL benchmarks. | Standard continuous-control benchmark environments for deep RL. | Because seed and implementation choices can change measured performance, multiple runs and uncertainty reporting affect how a comparison is interpreted. | Gives a methodological basis for reporting seeds and repetitions in the comparison of DQN with classic controllers. |
| [nosek2018preregistration](https://pmc.ncbi.nlm.nih.gov/articles/PMC5856500/) | Methodology paper on the function and the conditions of registering the hypotheses and the analysis plan before the results are seen. | Preregistration practice through examples from different research fields. | Time-stamped preregistration makes visible the distinction between planned confirmatory analyses and exploratory analyses developed after the data are seen. | Gives a basis for documenting the controller selection, scenarios and metrics of the intersection experiments before evaluation. |

## Software and data

| Ref | Method | Setting | Key finding | Relevance to our study |
| --- | --- | --- | --- | --- |
| [sumo_trafficlights](https://sumo.dlr.de/docs/Simulation/Traffic_Lights.html) | Documentation of SUMO's traffic light programs: &lt;tlLogic&gt; and &lt;phase&gt; attributes, signal states, and the 'actuated' type with detectors, coordination and phase skipping. | — | — | Reference for SUMO's own actuated traffic-light control, compared in the report with the replica of the municipal logic (Table 3 of the final report). |
| [raffin2021sb3](https://jmlr.org/papers/v22/20-1364.html) | Open-source Python implementations of deep RL algorithms with a consistent interface. | — | The implementations have been benchmarked against reference codebases, and automated unit tests cover 95% of the code. | The masked DQN controller is built on Stable-Baselines3. |
| [openstreetmap](https://www.openstreetmap.org/) | Open map data licensed under the Open Data Commons Open Database License (ODbL) by the OpenStreetMap Foundation. | — | — | The SUMO network was cut from an OpenStreetMap export with netconvert. |

## Missing fields

- `mnih2015human`: setting left empty (not needed for the citation in `docs/DESIGN_DECISIONS.md` D-02).
- `schneider_dqnreview`: year and document type are not stated on the first page of the PDF; left empty.
- `sumo_trafficlights`: no publication year on the page (it shows "last edited on: 12 October 2026" and "Copyright © 2001-2026 German Aerospace Center (DLR) and others"); year left empty, setting and key finding not applicable.
- `raffin2021sb3`: setting not applicable (software paper).
- `openstreetmap`: no publication year (continuously edited database); year left empty, setting and key finding not applicable.

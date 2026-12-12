# Literature table

## Deep reinforcement learning

| Ref | Method | Setting | Key finding | Relevance to our study |
| --- | --- | --- | --- | --- |
| [wei2018intellilight](https://faculty.ist.psu.edu/jessieli/Publications/2018-KDD-IntelliLight.pdf) | Deep Q-learning that observes the traffic state and the signal phase and evaluates keeping or changing the current phase. | SUMO intersection simulation fed with synthetic demand and with vehicle arrivals derived from camera data in Jinan. | In the synthetic-demand experiments, the model performed better than fixed-time and other baseline controllers. | Gives an example of how traffic observations can become DQN inputs and phase decisions. |
| [wei2019presslight](https://faculty.ist.psu.edu/jessieli/Publications/2019-KDD-presslight.pdf) | DQN whose reward function uses the pressure derived from the vehicle distribution on inbound and outbound lanes. | Simulations built with synthetic arterial scenarios and with traffic-flow data from arterials in the USA and China. | In the scenarios studied, the pressure-based DQN gave shorter average travel times than the baseline methods, including classic Max-Pressure. | For the DQN and Max-Pressure comparison, shows how pressure is used both in a decision rule and in a learning reward. |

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

## Missing fields

No missing fields.

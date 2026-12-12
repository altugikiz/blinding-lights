# 1. Introduction

## Urban traffic and tram intersections

At a signalized intersection, the green time given to one approach also sets how long the other approaches wait. When vehicle arrivals change with the time of day and the approach direction, fixed timings can let a queue build on one arm while the green given to another arm goes unused. Detector-based control can call a phase or extend the green within set limits, based on vehicle detections. In this way, signal timings can adapt to changing demand [koonce2008timing] [wang2018actuated].

At tram intersections, the regularity of public transport adds to this sharing of time. A tram that waits at a signal can lose time on its trip. Giving the tram a green by extending the current phase, starting the next phase early or inserting a priority phase can change the time given to the other movements. For this reason, tram priority must be evaluated by looking at the tram delay together with the delay and queues of the other vehicles [diakaki2015transitpriority] [zhou2019trampriority].

Active signal priority responds to a priority request when the vehicle approaches. In proactive applications, the request comes earlier and the phase timing is adjusted in advance from the predicted arrival. When a stop lies between the detection point and the intersection, the dwell time at the stop also affects this prediction. To tell priority strategies apart, it is necessary to state clearly when the controller makes a decision and with which information [diakaki2015transitpriority] [wadjas2003advanced].

## Adaptive control and reinforcement learning

Detector-based actuated control decides through vehicle calls and green-extension rules. Max-Pressure uses queue information on the inbound and outbound sides to give each movement a pressure value, and it compares the allowed phases by these values. These two approaches give different points of comparison when a learning controller is evaluated [koonce2008timing] [varaiya2013maxpressure] [wongpiromsarn2012backpressure].

In reinforcement learning (RL), the controller selects an action from the traffic state it observes and improves its policy from the reward that follows the action. A deep Q-network (DQN) estimates the expected return of discrete actions, for example keeping the current green or switching to another allowed phase. The promise of this approach is that it learns from simulation experience which action to select in different queue and tram-approach states. The learned behaviour depends on the observations given to the controller, on the reward and on the scenarios it meets in training [wei2018intellilight] [wei2019presslight] [henderson2018reproducibility].

## Research question and scope

The study focuses on the tram intersection where Meltem Bulvarı crosses Baha Sürelsan Caddesi in Antalya. The intersection is modelled in the SUMO microsimulation. The signal plan received from the municipality through CİMER gives the basis for defining the phases and the green limits. The scope of the comparison is the simulation model of this intersection [alvarezlopez2018sumo].

<!-- source: README.md; sumo/data/real_signal_plan/README.md; sumo/data/real_signal_plan/REAL_PLAN_ANALYSIS.md -->

The research question of the thesis is as follows. **Can DQN-based reinforcement learning perform better than Max-Pressure and actuated controllers at the Meltem tram intersection under comparable traffic and signal conditions?** This question requires evaluating the delay of road vehicles and of the tram together. Queues and the number of served vehicles are used to examine service differences that average delay alone cannot explain. Stating in advance which scenarios, random seeds and metrics the comparison uses makes the differences between controllers easier to interpret and the experiment easier to repeat [henderson2018reproducibility] [nosek2018preregistration].

## Structure of the thesis

This chapter defines the motivation and the question of the research. The next chapter describes the physical layout of the intersection, the tram crossing and the municipal signal plan. The literature chapter covers learning and rule-based controllers, public transport priority and experiment design in microsimulation. The methodology chapter defines the SUMO model, the decision rules of the controllers, the traffic scenarios and the evaluation metrics. The experimental results and their interpretation within the limits of the study are presented in the later chapters.

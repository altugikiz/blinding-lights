# blinding-lights

RL-based adaptive traffic signal control for a real intersection in Antalya, Turkey.  
Graduation project — Akdeniz University, Computer Engineering.

## Target Intersection

**Baha Sürelsan Caddesi × Meltem Bulvarı** (Antalya)  
TLS ID: `cluster_1066429535_1066429547_3431898807_3431898808_#4more`  
- 6-phase actuated signal (3 green + 3 yellow), 90 s cycle, 21 controlled links  
- OSM scenario area: ~1 km² around Akdeniz University / Dumlupınar Bulvarı  
- Simulation: SUMO 1.27.1

## Current Status

| Goal | Model | Status |
|---|---|---|
| General traffic control (1x–3x density) | `rl/models/dqn_domain_random_s1.zip` | **Ready** — domain-randomized DQN, passes all generalization criteria |
| Ambulance priority | — | **In progress** — observation-extended DQN reduces ambulance halt 10×, but traffic balance is seed-dependent (1/3 seeds pass); no official model yet |

Full experiment history and methodology: [`rl/results/RESULTS.md`](rl/results/RESULTS.md)

## Project Structure

```
blinding-lights/
├── sumo/                        # SUMO network and route files
│   ├── osm.net.xml.gz           # road network
│   ├── osm.passenger.rou.xml    # baseline passenger traffic
│   ├── osm.passenger.rush*.xml  # density variants (1.5x–3x)
│   ├── osm.ambulance*.rou.xml   # ambulance scenario files
│   └── osm.sumocfg              # SUMO configuration
├── rl/
│   ├── models/                  # official trained models
│   │   ├── dqn_domain_random_s1.zip   ← current official (general traffic)
│   │   ├── dqn_target_tls_v2_seed0.zip
│   │   └── experiments/         # rejected / partial-success models (see README inside)
│   ├── results/
│   │   ├── RESULTS.md           # full experiment log ← start here
│   │   └── *.csv                # per-experiment metrics
│   ├── train_domain_random.py   # domain-randomized DQN training (official model)
│   ├── train_ambulance_obs.py   # ambulance-aware observation extension
│   ├── dropout_policy.py        # custom dropout DQN policy
│   ├── baseline.py              # actuated baseline evaluation
│   ├── verify_env.py            # environment smoke test
│   └── requirements.txt
└── README.md
```

## Setup

**Requirements:** Python 3.10+, SUMO 1.27.1 (`SUMO_HOME` and `PATH` must be set).

```bash
# 1. Create and activate the virtual environment
python3 -m venv rl/venv
source rl/venv/bin/activate          # Windows: rl\venv\Scripts\activate

# 2. Install dependencies
pip install -r rl/requirements.txt

# 3. Verify the environment
python rl/verify_env.py
```

Expected output ends with `All checks passed.`

## Key Dependencies

| Package | Version | Role |
|---|---|---|
| sumo-rl | 1.4.5 | Gymnasium wrapper for SUMO TLS control |
| gymnasium | 1.3.0 | RL environment interface |
| stable-baselines3 | 2.9.0 | DQN implementation |
| traci | 1.27.1 | SUMO TraCI Python API |
| sumolib | 1.27.1 | SUMO network parsing |

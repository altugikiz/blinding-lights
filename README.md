# blinding-lights

RL-based adaptive traffic signal control for a real intersection in Antalya, Turkey.  
Graduation project — Akdeniz University, Computer Engineering.

## Overview

This project trains a reinforcement learning agent to control traffic signals at a real-world intersection in Antalya using [SUMO](https://eclipse.dev/sumo/) (Simulation of Urban MObility) as the environment and [sumo-rl](https://github.com/LucasAlegre/sumo-rl) as the Gymnasium wrapper.  
A Unity visualization layer is planned for presentation purposes.

## Target Intersection

**Baha Sürelsan Caddesi × Meltem Bulvarı** (Antalya)  
TLS ID: `cluster_1066429535_1066429547_3431898807_3431898808_#4more`  
- 6-phase actuated signal (3 green + 3 yellow), 90 s cycle, 21 controlled links  
- OSM scenario area: ~1 km² around Akdeniz University / Dumlupınar Bulvarı  
- Simulation generated with SUMO 1.27.1 `osmWebWizard`

## Project Structure

```
blinding-lights/
├── sumo/               # SUMO network and scenario files
│   ├── osm.net.xml.gz  # road network
│   ├── osm.sumocfg     # SUMO configuration
│   └── ...
├── rl/
│   ├── verify_env.py   # environment smoke test
│   ├── requirements.txt
│   └── venv/           # Python virtual environment (gitignored)
└── README.md
```

## Setup

**Requirements:** Python 3.10+, SUMO 1.27.1 (with `SUMO_HOME` and `PATH` set).

```bash
# 1. Create and activate the virtual environment
python3 -m venv rl/venv
source rl/venv/bin/activate          # Windows: rl\venv\Scripts\activate

# 2. Install dependencies
pip install -r rl/requirements.txt

# 3. Verify the environment
python3 rl/verify_env.py
```

Expected output ends with `All checks passed.`

## Key Dependencies

| Package | Version | Role |
|---|---|---|
| sumo-rl | 1.4.5 | Gymnasium wrapper for SUMO TLS control |
| gymnasium | 1.3.0 | RL environment interface |
| stable-baselines3 | 2.9.0 | PPO / DQN / A2C algorithms |
| traci | 1.27.1 | SUMO TraCI Python API |
| sumolib | 1.27.1 | SUMO network parsing |

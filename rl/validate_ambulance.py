"""
Adım B validation script.

Checks for a given model (seed):
  1. Phase distribution (normal traffic, deterministic) — flag if any phase >60%.
  2. Validation ambulance set (4 scenarios, timing UNSEEN during training/hard-eval).
  3. Normal traffic mean wait (regression check).

Usage:
  python validate_ambulance.py --seed 0          # loads dqn_ambulance_aware_s0.zip
  python validate_ambulance.py --seed 1
  python validate_ambulance.py --seed 2
"""

import argparse, os, sys, xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
import gymnasium as gym
from gymnasium import spaces
from stable_baselines3 import DQN
from sumo_rl import SumoEnvironment

sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))

REPO_ROOT   = Path(__file__).parent.parent
NET_FILE    = REPO_ROOT / "sumo" / "osm.net.xml.gz"
ROUTE_FILE  = REPO_ROOT / "sumo" / "osm.passenger.rou.xml"
VAL_FILE    = REPO_ROOT / "sumo" / "osm.ambulance_val.rou.xml"
RESULTS_DIR = Path(__file__).parent / "results"
MODELS_DIR  = Path(__file__).parent / "models"

TARGET_TLS  = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
SIM_SECONDS = 3600
DELTA_TIME  = 5
DETECT_DIST = 150.0

APPROACH_INDICES = {
    "91763916#5":  list(range(4, 10)),
    "963338738#0": list(range(15, 20)),
    "336112873#4": list(range(0, 4)),
    "91763930#2":  list(range(11, 15)),
}
APPROACH_ORDER = ["91763916#5", "963338738#0", "336112873#4", "91763930#2"]

VAL_SCENARIOS = [
    {"vid": "val_east_741",   "direction": "EAST",  "depart_t": 741,  "red_dur_s": 19},
    {"vid": "val_south_1533", "direction": "SOUTH", "depart_t": 1533, "red_dur_s": 19},
    {"vid": "val_west_2398",  "direction": "WEST",  "depart_t": 2398, "red_dur_s": 25},
    {"vid": "val_north_3049", "direction": "NORTH", "depart_t": 3049, "red_dur_s": 21},
]


def ambulance_reward(ts) -> float:
    pressure = ts.get_pressure()
    amb_bonus = 0.0
    try:
        state = ts.sumo.trafficlight.getRedYellowGreenState(ts.id)
        for vid in ts.sumo.vehicle.getIDList():
            if ts.sumo.vehicle.getVehicleClass(vid) != "emergency":
                continue
            lane = ts.sumo.vehicle.getLaneID(vid)
            edge = "_".join(lane.split("_")[:-1])
            if edge not in APPROACH_INDICES:
                continue
            lane_len = ts.sumo.lane.getLength(lane)
            lane_pos = ts.sumo.vehicle.getLanePosition(vid)
            if (lane_len - lane_pos) > DETECT_DIST:
                continue
            indices = APPROACH_INDICES[edge]
            approach_green = any(state[i] in "Gg" for i in indices)
            amb_bonus += 5.0 if approach_green else -5.0
    except Exception:
        pass
    return pressure + amb_bonus


class AmbulanceObsWrapper(gym.ObservationWrapper):
    def __init__(self, env):
        super().__init__(env)
        n = len(APPROACH_ORDER)
        orig = env.observation_space
        self.observation_space = spaces.Box(
            low=np.concatenate([orig.low, np.zeros(n, dtype=np.float32)]),
            high=np.concatenate([orig.high, np.ones(n, dtype=np.float32)]),
            dtype=np.float32,
        )

    def observation(self, obs):
        flags = np.zeros(len(APPROACH_ORDER), dtype=np.float32)
        try:
            sumo = self.env.sumo
            for vid in sumo.vehicle.getIDList():
                if sumo.vehicle.getVehicleClass(vid) != "emergency":
                    continue
                lane = sumo.vehicle.getLaneID(vid)
                edge = "_".join(lane.split("_")[:-1])
                if edge not in APPROACH_ORDER:
                    continue
                lane_len = sumo.lane.getLength(lane)
                lane_pos = sumo.vehicle.getLanePosition(vid)
                if (lane_len - lane_pos) <= DETECT_DIST:
                    flags[APPROACH_ORDER.index(edge)] = 1.0
        except Exception:
            pass
        return np.concatenate([obs, flags]).astype(np.float32)


def make_env(with_ambulances=False, route_override=None, tripinfo=None):
    if route_override:
        route = f"{ROUTE_FILE},{route_override}"
    elif with_ambulances:
        route = f"{ROUTE_FILE},{VAL_FILE}"
    else:
        route = str(ROUTE_FILE)
    env = SumoEnvironment(
        net_file=str(NET_FILE), route_file=route,
        use_gui=False, num_seconds=SIM_SECONDS, delta_time=DELTA_TIME,
        single_agent=True, fixed_ts=False, reward_fn=ambulance_reward,
        min_green=10, sumo_warnings=False,
        add_system_info=True, add_per_agent_info=False,
        additional_sumo_cmd=f"--tripinfo-output {tripinfo}" if tripinfo else None,
    )
    env.ts_ids = [TARGET_TLS]
    env.observations = {TARGET_TLS: None}
    env.rewards = {TARGET_TLS: None}
    return AmbulanceObsWrapper(env)


# ---------------------------------------------------------------------------
# Check 1: phase distribution
# ---------------------------------------------------------------------------

def check_phase_distribution(model: DQN) -> dict:
    env = make_env(with_ambulances=False)
    obs, _ = env.reset()
    phase_counts: Counter = Counter()
    done = False
    while not done:
        action, _ = model.predict(obs, deterministic=True)
        obs, _, term, trunc, _ = env.step(int(action))
        ph = env.env.sumo.trafficlight.getPhase(TARGET_TLS)
        phase_counts[ph] += 1
        done = term or trunc
    env.close()
    total = sum(phase_counts.values())
    dist = {ph: round(cnt / total * 100, 1) for ph, cnt in sorted(phase_counts.items())}
    return dist


# ---------------------------------------------------------------------------
# Check 2: normal traffic metrics
# ---------------------------------------------------------------------------

def check_normal_traffic(model: DQN) -> dict:
    tipf = "/tmp/val_normal_tripinfo.xml"
    env = make_env(with_ambulances=False, tripinfo=tipf)
    obs, _ = env.reset()
    ts = env.env.traffic_signals[TARGET_TLS]
    waits, queues, speeds = [], [], []
    done = False
    while not done:
        action, _ = model.predict(obs, deterministic=True)
        obs, _, term, trunc, _ = env.step(int(action))
        waits.append(sum(ts.get_accumulated_waiting_time_per_lane()) / max(len(ts.lanes), 1))
        queues.append(ts.get_total_queued())
        speeds.append(ts.get_average_speed())
        done = term or trunc
    env.close()
    completed = 0
    try:
        for _ in ET.parse(tipf).getroot().findall("tripinfo"):
            completed += 1
    except Exception:
        pass
    return {
        "mean_wait_s":     round(float(np.mean(waits)), 2),
        "max_wait_s":      round(float(np.max(waits)), 2),
        "mean_queue_veh":  round(float(np.mean(queues)), 2),
        "mean_speed_norm": round(float(np.mean(speeds)), 3),
        "trips_completed": completed,
    }


# ---------------------------------------------------------------------------
# Check 3: validation ambulance scenarios
# ---------------------------------------------------------------------------

def check_val_ambulances(model: DQN) -> list[dict]:
    tipf = "/tmp/val_amb_tripinfo.xml"
    env  = make_env(with_ambulances=True, tripinfo=tipf)
    obs, _ = env.reset()
    approach_lanes = env.env.traffic_signals[TARGET_TLS].lanes

    state = {s["vid"]: {"seen": False, "done": False,
                         "halt_steps": 0, "halt_total_s": 0.0} for s in VAL_SCENARIOS}
    done_sim = False
    while not done_sim:
        action, _ = model.predict(obs, deterministic=True)
        obs, _, term, trunc, _ = env.step(int(action))
        active = set(env.env.sumo.vehicle.getIDList())
        for s in VAL_SCENARIOS:
            vid = s["vid"]; st = state[vid]
            if st["done"]: continue
            if vid in active:
                if not st["seen"]: st["seen"] = True
                lane  = env.env.sumo.vehicle.getLaneID(vid)
                wait  = env.env.sumo.vehicle.getWaitingTime(vid)
                on_ap = any(lane.startswith(al) for al in approach_lanes)
                if on_ap and wait > 0:
                    st["halt_steps"]   += 1
                    st["halt_total_s"] += wait
            elif st["seen"]:
                st["done"] = True
        done_sim = term or trunc
    env.close()

    # Also run actuated for same scenarios (once, shared across seeds)
    rows = []
    for s in VAL_SCENARIOS:
        st = state[s["vid"]]
        rows.append({
            "vid": s["vid"], "direction": s["direction"],
            "depart_t": s["depart_t"], "red_dur_s": s["red_dur_s"],
            "halt_total_s": round(st["halt_total_s"], 1),
            "halt_steps": st["halt_steps"],
        })
    return rows


# ---------------------------------------------------------------------------
# Actuated baseline for val set (run once)
# ---------------------------------------------------------------------------

def actuated_val_baseline() -> list[dict]:
    tipf = "/tmp/val_act_tripinfo.xml"
    route = f"{ROUTE_FILE},{VAL_FILE}"
    env_raw = SumoEnvironment(
        net_file=str(NET_FILE), route_file=route,
        use_gui=False, num_seconds=SIM_SECONDS, delta_time=DELTA_TIME,
        single_agent=True, fixed_ts=True, reward_fn="pressure",
        min_green=10, sumo_warnings=False, add_system_info=False,
        add_per_agent_info=False,
        additional_sumo_cmd=f"--tripinfo-output {tipf}",
    )
    env_raw.ts_ids = [TARGET_TLS]
    env_raw.observations = {TARGET_TLS: None}
    env_raw.rewards = {TARGET_TLS: None}
    obs, _ = env_raw.reset()
    approach_lanes = env_raw.traffic_signals[TARGET_TLS].lanes
    state = {s["vid"]: {"seen": False, "done": False,
                         "halt_steps": 0, "halt_total_s": 0.0} for s in VAL_SCENARIOS}
    done = False
    while not done:
        obs, _, term, trunc, _ = env_raw.step(action=None)
        active = set(env_raw.sumo.vehicle.getIDList())
        for s in VAL_SCENARIOS:
            vid = s["vid"]; st = state[vid]
            if st["done"]: continue
            if vid in active:
                if not st["seen"]: st["seen"] = True
                lane  = env_raw.sumo.vehicle.getLaneID(vid)
                wait  = env_raw.sumo.vehicle.getWaitingTime(vid)
                on_ap = any(lane.startswith(al) for al in approach_lanes)
                if on_ap and wait > 0:
                    st["halt_steps"]   += 1
                    st["halt_total_s"] += wait
            elif st["seen"]:
                st["done"] = True
        done = term or trunc
    env_raw.close()
    rows = []
    for s in VAL_SCENARIOS:
        st = state[s["vid"]]
        rows.append({"vid": s["vid"], "direction": s["direction"],
                     "halt_total_s": round(st["halt_total_s"], 1)})
    return rows


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    seed = args.seed

    model_path = MODELS_DIR / f"dqn_ambulance_aware_s{seed}.zip"
    if not model_path.exists():
        # fallback for seed 0 original name
        model_path = MODELS_DIR / "dqn_ambulance_aware.zip"
    print(f"\n=== Validating seed {seed}: {model_path.name} ===")
    model = DQN.load(str(model_path))

    print("\n[1] Phase distribution (normal traffic, deterministic)...")
    dist = check_phase_distribution(model)
    max_phase_pct = max(dist.values())
    locked = max_phase_pct > 60
    for ph, pct in dist.items():
        flag = " ← LOCKED" if pct > 60 else ""
        print(f"   Phase {ph}: {pct:5.1f}%{flag}")
    print(f"   → {'PHASE LOCK DETECTED' if locked else 'OK — no phase lock (all <60%)'}")

    print("\n[2] Normal traffic metrics...")
    nm = check_normal_traffic(model)
    print(f"   mean_wait={nm['mean_wait_s']}s  max_wait={nm['max_wait_s']}s  "
          f"queue={nm['mean_queue_veh']}  speed={nm['mean_speed_norm']}  "
          f"trips={nm['trips_completed']}")

    print("\n[3] Validation ambulance set (unseen timing)...")
    val_rows = check_val_ambulances(model)
    for r in val_rows:
        print(f"   {r['direction']:6s} t={r['depart_t']}  "
              f"halt={r['halt_total_s']:.1f}s  (red_dur={r['red_dur_s']}s)")
    val_mean = sum(r["halt_total_s"] for r in val_rows) / len(val_rows)
    print(f"   val mean halt: {val_mean:.2f}s")

    # Save per-seed results
    out = {
        "seed": seed,
        "phase_dist": str(dist),
        "phase_locked": locked,
        "normal_mean_wait": nm["mean_wait_s"],
        "normal_max_wait": nm["max_wait_s"],
        "normal_queue": nm["mean_queue_veh"],
        "normal_speed": nm["mean_speed_norm"],
        "normal_trips": nm["trips_completed"],
        "val_mean_halt": round(val_mean, 2),
        "val_max_halt": max(r["halt_total_s"] for r in val_rows),
        **{f"val_{r['direction'].lower()}_halt": r["halt_total_s"] for r in val_rows},
    }
    return out


if __name__ == "__main__":
    result = main()
    print(f"\nSummary: {result}")

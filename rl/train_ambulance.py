"""
Adım B: Ambulance-aware DQN training.

Changes from v2 (train_dqn.py):
  1. Custom reward = pressure + λ·ambulance_term
       - λ = 15  (15× pressure scale → strong but not destabilising signal)
       - ambulance within 150m of junction on approach lane:
           • approach currently GREEN → +λ (reinforce; keep green)
           • approach currently RED   → −λ (penalise; agent should switch)
  2. Extended observation space: original sumo-rl obs + 4 binary flags
       [amb_east, amb_south, amb_west, amb_north]
       so the DQN can condition its policy on ambulance presence/direction.
  3. Training route file: passenger + ambulance_hard (bluelight=false)
       → 8 ambulances per episode, guaranteed to arrive during red windows.

Hyperparameters: identical to v2 (lr=1e-3, buffer=50k, 100k steps, seed=0).

Outputs:
  rl/models/dqn_ambulance_aware.zip
  rl/results/ambulance_aware_train_log.csv
  rl/results/ambulance_aware_eval_normal.csv   — no ambulances (traffic regression check)
  rl/results/ambulance_aware_eval_hard.csv     — hard scenarios (primary comparison)
  rl/results/ambulance_aware_summary.csv       — comparison table vs actuated / DQN unaware
"""

import os, sys, xml.etree.ElementTree as ET
from pathlib import Path

import gymnasium as gym
import numpy as np
import pandas as pd
from gymnasium import spaces
from stable_baselines3 import DQN
from stable_baselines3.common.callbacks import BaseCallback
from sumo_rl import SumoEnvironment

REPO_ROOT   = Path(__file__).parent.parent
NET_FILE    = REPO_ROOT / "sumo" / "osm.net.xml.gz"
ROUTE_FILE  = REPO_ROOT / "sumo" / "osm.passenger.rou.xml"
HARD_FILE   = REPO_ROOT / "sumo" / "osm.ambulance_hard.rou.xml"
TRAIN_AMB   = REPO_ROOT / "sumo" / "osm.ambulance_train.rou.xml"
RESULTS_DIR = Path(__file__).parent / "results"
MODELS_DIR  = Path(__file__).parent / "models"

TARGET_TLS  = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
SIM_SECONDS = 3600
DELTA_TIME  = 5
TRAIN_STEPS = 100_000
LAMBDA_AMB  = 5.0
DETECT_DIST = 150.0     # metres — "STOP distance" from junction

# TLS state-string indices per approach edge (from probe in ambulance_hard.py)
APPROACH_INDICES: dict[str, list[int]] = {
    "91763916#5":  list(range(4, 10)),    # EAST
    "963338738#0": list(range(15, 20)),   # SOUTH / SOUTH2
    "336112873#4": list(range(0, 4)),     # WEST
    "91763930#2":  list(range(11, 15)),   # NORTH
}
# Ordered list for binary flag vector (fixed position in obs)
APPROACH_ORDER = ["91763916#5", "963338738#0", "336112873#4", "91763930#2"]


# ---------------------------------------------------------------------------
# Custom reward
# ---------------------------------------------------------------------------

def ambulance_reward(ts) -> float:
    """pressure + λ·ambulance_priority_term."""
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
            # Ambulance within DETECT_DIST on a controlled approach
            indices = APPROACH_INDICES[edge]
            approach_green = any(state[i] in "Gg" for i in indices)
            if approach_green:
                amb_bonus += LAMBDA_AMB     # reinforce: this phase serves ambulance
            else:
                amb_bonus -= LAMBDA_AMB     # penalise: agent should switch
    except Exception:
        pass
    return pressure + amb_bonus


# ---------------------------------------------------------------------------
# Observation wrapper — appends 4 binary ambulance presence flags
# ---------------------------------------------------------------------------

class AmbulanceObsWrapper(gym.ObservationWrapper):
    """
    Appends N_APPROACHES binary flags to the observation vector:
      flag[i] = 1 if an emergency vehicle is within DETECT_DIST metres
                of the junction on approach APPROACH_ORDER[i], else 0.
    """

    def __init__(self, env: gym.Env) -> None:
        super().__init__(env)
        n = len(APPROACH_ORDER)
        orig = env.observation_space
        self.observation_space = spaces.Box(
            low=np.concatenate([orig.low, np.zeros(n, dtype=np.float32)]),
            high=np.concatenate([orig.high, np.ones(n, dtype=np.float32)]),
            dtype=np.float32,
        )

    def observation(self, obs: np.ndarray) -> np.ndarray:
        flags = self._ambulance_flags()
        return np.concatenate([obs, flags]).astype(np.float32)

    def _ambulance_flags(self) -> np.ndarray:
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
        return flags


# ---------------------------------------------------------------------------
# Environment factory
# ---------------------------------------------------------------------------

def make_base_env(
    with_ambulances: bool = True,
    fixed_ts: bool = False,
    tripinfo_path: str | None = None,
    route_override: str | None = None,
) -> SumoEnvironment:
    if route_override:
        route = f"{ROUTE_FILE},{route_override}"
    elif with_ambulances:
        route = f"{ROUTE_FILE},{HARD_FILE}"
    else:
        route = str(ROUTE_FILE)
    env = SumoEnvironment(
        net_file=str(NET_FILE),
        route_file=route,
        use_gui=False,
        num_seconds=SIM_SECONDS,
        delta_time=DELTA_TIME,
        single_agent=True,
        fixed_ts=fixed_ts,
        reward_fn=ambulance_reward,
        min_green=10,
        sumo_warnings=False,
        add_system_info=True,
        add_per_agent_info=False,
        additional_sumo_cmd=f"--tripinfo-output {tripinfo_path}" if tripinfo_path else None,
    )
    env.ts_ids       = [TARGET_TLS]
    env.observations = {TARGET_TLS: None}
    env.rewards      = {TARGET_TLS: None}
    return env


def make_train_env() -> AmbulanceObsWrapper:
    return AmbulanceObsWrapper(make_base_env(with_ambulances=True, route_override=str(TRAIN_AMB)))


# ---------------------------------------------------------------------------
# Training callback
# ---------------------------------------------------------------------------

class EpisodeLogCallback(BaseCallback):
    def __init__(self) -> None:
        super().__init__()
        self._ep_rewards: list[float] = []
        self._cur_ep: float = 0.0
        self.rows: list[dict] = []

    def _on_step(self) -> bool:
        r = self.locals.get("rewards", [0])[0]
        self._cur_ep += r
        d = self.locals.get("dones", [False])[0]
        if d:
            ep = len(self.rows) + 1
            self.rows.append({"episode": ep, "timestep": self.num_timesteps,
                              "ep_reward": round(self._cur_ep, 2)})
            if ep % 10 == 0:
                last10 = [r["ep_reward"] for r in self.rows[-10:]]
                print(f"  ep {ep:4d}  steps {self.num_timesteps:6d}  "
                      f"mean-10 {sum(last10)/len(last10):+.1f}")
            self._cur_ep = 0.0
        return True


# ---------------------------------------------------------------------------
# Eval helpers
# ---------------------------------------------------------------------------

def eval_normal_traffic(model: DQN) -> dict:
    """Run without ambulances; collect standard traffic metrics."""
    tripinfo = "/tmp/amb_aware_normal_tripinfo.xml"
    env = AmbulanceObsWrapper(make_base_env(with_ambulances=False, tripinfo_path=tripinfo))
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

    # Trip completion
    completed = 0
    try:
        for _ in ET.parse(tripinfo).getroot().findall("tripinfo"):
            completed += 1
    except Exception:
        pass

    return {
        "mean_wait_s":    round(float(np.mean(waits)), 2),
        "max_wait_s":     round(float(np.max(waits)), 2),
        "mean_queue_veh": round(float(np.mean(queues)), 2),
        "max_queue_veh":  round(float(np.max(queues)), 2),
        "mean_speed_norm":round(float(np.mean(speeds)), 3),
        "trips_completed": completed,
    }


def run_hard_eval(model: DQN, scenarios: list[dict]) -> list[dict]:
    """Run hard scenarios with ambulance-aware model, track halt times."""
    tripinfo = "/tmp/amb_aware_hard_tripinfo.xml"
    env = AmbulanceObsWrapper(make_base_env(with_ambulances=True, tripinfo_path=tripinfo))
    obs, _ = env.reset()
    approach_lanes = env.env.traffic_signals[TARGET_TLS].lanes

    state = {s["vid"]: {
        "seen": False, "done": False,
        "halt_steps": 0, "halt_total_s": 0.0, "max_acc_wait": 0.0,
    } for s in scenarios}

    done_sim = False
    while not done_sim:
        action, _ = model.predict(obs, deterministic=True)
        obs, _, term, trunc, _ = env.step(int(action))
        sim_t  = env.env.sim_step
        active = set(env.env.sumo.vehicle.getIDList())
        for s in scenarios:
            vid = s["vid"]
            st  = state[vid]
            if st["done"]:
                continue
            if vid in active:
                if not st["seen"]:
                    st["seen"] = True
                lane     = env.env.sumo.vehicle.getLaneID(vid)
                wait     = env.env.sumo.vehicle.getWaitingTime(vid)
                acc_wait = env.env.sumo.vehicle.getAccumulatedWaitingTime(vid)
                on_app   = any(lane.startswith(al) for al in approach_lanes)
                if on_app and wait > 0:
                    st["halt_steps"]   += 1
                    st["halt_total_s"] += wait
                st["max_acc_wait"] = max(st["max_acc_wait"], acc_wait)
            elif st["seen"]:
                st["done"] = True
        done_sim = term or trunc
    env.close()

    trip_durs: dict[str, float] = {}
    try:
        for trip in ET.parse(tripinfo).getroot().findall("tripinfo"):
            trip_durs[trip.get("id")] = float(trip.get("duration", 0))
    except Exception:
        pass

    rows = []
    for s in scenarios:
        vid = s["vid"]
        st  = state[vid]
        rows.append({
            "scenario_id":    vid,
            "label":          s["label"],
            "direction":      s["direction"],
            "depart_t":       s["depart_t"],
            "red_dur_s":      s["red_dur_s"],
            "condition":      "dqn_ambulance_aware",
            "completed":      st["done"],
            "halt_steps":     st["halt_steps"],
            "halt_total_s":   round(st["halt_total_s"], 1),
            "max_acc_wait_s": round(st["max_acc_wait"], 1),
            "trip_duration_s": round(trip_durs[vid], 1) if vid in trip_durs else None,
        })
    return rows


# ---------------------------------------------------------------------------
# Results table
# ---------------------------------------------------------------------------

SCENARIO_ORDER = [
    "amb_h5_north_t150", "amb_h1_west_t150",
    "amb_h4_east_t484",  "amb_h8_south_t486",
    "amb_h6_north_t561", "amb_h2_west_t561",
    "amb_h3_east_t888",  "amb_h7_south_t890",
]

def print_comparison(hard_df: pd.DataFrame, normal_metrics: dict) -> None:
    # Load earlier baselines
    try:
        base_df = pd.read_csv(RESULTS_DIR / "ambulance_hard.csv")
        act = base_df[base_df.condition == "actuated"].set_index("scenario_id")
        dqn_unaware = base_df[base_df.condition == "dqn_seed0"].set_index("scenario_id")
        dqn_aware = hard_df.set_index("scenario_id")
        has_baseline = True
    except Exception:
        has_baseline = False

    print("\n" + "=" * 100)
    print("ADIM B — AMBULANCE COMPARISON: actuated | DQN unaware | DQN ambulance-aware")
    print("Hard scenarios (preemption OFF, bluelight=false), halt_total_s on approach lanes")
    print("=" * 100)
    if has_baseline:
        print(f"{'Label':<32} {'RedDur':>6} | "
              f"{'Actuated':>8} | "
              f"{'DQN-unaware':>11} | "
              f"{'DQN-aware':>9} | "
              f"{'vs Act':>7} {'vs Unaware':>10}")
        print("-" * 100)
        total_act = total_unaware = total_aware = 0.0
        for vid in SCENARIO_ORDER:
            try:
                ar  = act.loc[vid]
                du  = dqn_unaware.loc[vid]
                da  = dqn_aware.loc[vid]
                vs_act    = da.halt_total_s - ar.halt_total_s
                vs_unaware = da.halt_total_s - du.halt_total_s
                total_act     += ar.halt_total_s
                total_unaware += du.halt_total_s
                total_aware   += da.halt_total_s
                print(f"  {ar.label:<30} {ar.red_dur_s:>6.0f} | "
                      f"{ar.halt_total_s:>8.1f} | "
                      f"{du.halt_total_s:>11.1f} | "
                      f"{da.halt_total_s:>9.1f} | "
                      f"{vs_act:>+7.1f} {vs_unaware:>+10.1f}")
            except KeyError:
                pass
        n = len(SCENARIO_ORDER)
        print("-" * 100)
        print(f"  {'MEAN':<30} {'':>6} | "
              f"{total_act/n:>8.1f} | "
              f"{total_unaware/n:>11.1f} | "
              f"{total_aware/n:>9.1f} | "
              f"{(total_aware-total_act)/n:>+7.1f} {(total_aware-total_unaware)/n:>+10.1f}")
    print("=" * 100)

    print("\n--- Normal traffic (no ambulances): regression check ---")
    print(f"  Mean wait     : {normal_metrics['mean_wait_s']} s")
    print(f"  Max wait      : {normal_metrics['max_wait_s']} s")
    print(f"  Mean queue    : {normal_metrics['mean_queue_veh']} veh")
    print(f"  Mean speed    : {normal_metrics['mean_speed_norm']} (norm)")
    print(f"  Trips / 844   : {normal_metrics['trips_completed']}")
    print()
    print("  Compare to DQN v2 seed0 (from RESULTS.md):")
    print("    mean_wait=14.67s  max_wait=166s  mean_queue=0.15  speed=0.71  trips=814")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    seed = args.seed

    print("=" * 60)
    print("Adım B: Ambulance-aware DQN training")
    print(f"  LAMBDA_AMB = {LAMBDA_AMB}  DETECT_DIST = {DETECT_DIST}m")
    print(f"  Obs extension: +4 binary ambulance flags")
    print(f"  Training: passenger + TRAIN ambulance routes (4 amb, 1/dir, bluelight=false)")
    print(f"  Timesteps: {TRAIN_STEPS:,}  Seed: {seed}")
    print("=" * 60)

    # --- Train ---
    print("\n[1/4] Training...")
    env = make_train_env()
    model = DQN(
        "MlpPolicy", env,
        learning_rate=1e-3,
        buffer_size=50_000,
        learning_starts=1_000,
        batch_size=64,
        gamma=0.99,
        train_freq=4,
        target_update_interval=500,
        exploration_fraction=0.2,
        exploration_final_eps=0.05,
        seed=seed,
        verbose=0,
    )
    cb = EpisodeLogCallback()
    model.learn(total_timesteps=TRAIN_STEPS, callback=cb)
    env.close()

    model_path = MODELS_DIR / f"dqn_ambulance_aware_s{seed}.zip"
    model.save(str(model_path))
    pd.DataFrame(cb.rows).to_csv(
        RESULTS_DIR / f"ambulance_aware_train_log_s{seed}.csv", index=False
    )
    print(f"\n  Model saved → {model_path}")

    # --- Reload for eval ---
    model = DQN.load(str(model_path))

    # --- Normal traffic eval ---
    print("\n[2/4] Evaluating normal traffic (no ambulances)...")
    normal = eval_normal_traffic(model)
    print(f"  mean_wait={normal['mean_wait_s']}s  "
          f"queue={normal['mean_queue_veh']}  "
          f"speed={normal['mean_speed_norm']}  "
          f"trips={normal['trips_completed']}")
    pd.DataFrame([normal]).to_csv(
        RESULTS_DIR / "ambulance_aware_eval_normal.csv", index=False
    )

    # --- Hard scenario eval ---
    print("\n[3/4] Evaluating hard ambulance scenarios...")
    hard_csv = pd.read_csv(RESULTS_DIR / "ambulance_hard.csv")
    act_rows  = hard_csv[hard_csv.condition == "actuated"]
    scenarios = [
        {
            "vid":       row.scenario_id,
            "label":     row.label,
            "direction": row.direction,
            "depart_t":  row.depart_t,
            "red_dur_s": row.red_dur_s,
        }
        for _, row in act_rows.iterrows()
    ]
    hard_rows = run_hard_eval(model, scenarios)
    hard_df   = pd.DataFrame(hard_rows)
    hard_df.to_csv(RESULTS_DIR / "ambulance_aware_eval_hard.csv", index=False)
    for r in hard_rows:
        print(f"  {r['label']:<38} halt={r['halt_total_s']:.1f}s  "
              f"trip={r['trip_duration_s']}s")

    # --- Summary CSV ---
    print("\n[4/4] Building comparison table...")
    print_comparison(hard_df, normal)

    # Merge all three conditions into one summary CSV
    base_df = pd.read_csv(RESULTS_DIR / "ambulance_hard.csv")
    full = pd.concat([base_df, hard_df], ignore_index=True)
    full.to_csv(RESULTS_DIR / "ambulance_aware_summary.csv", index=False)
    print(f"\nSaved: {RESULTS_DIR / 'ambulance_aware_summary.csv'}")


if __name__ == "__main__":
    main()

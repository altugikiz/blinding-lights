"""
Adım B (two-stage): Fine-tune v2 model with ambulance reward.

Stage 1 (pre-trained): dqn_target_tls_v2_seed0.zip — balanced phase dist, good traffic.
Stage 2 (fine-tune):   50k additional steps with:
  - ambulance reward (pressure + λ=5)
  - shuffled ambulance timing (WEST/NORTH first → balanced phase signal)
  - extended obs space (22-dim → 26-dim via zero-padding of ambulance flags)

Weight transfer: first Linear layer weight [64,22] → [64,26], new 4 cols = 0.
The agent starts knowing traffic policy; ambulance flag dims start ignored,
then gradually gain weight as ambulance reward shapes learning.

Usage:
  python finetune_ambulance.py --seed 0   # fine-tuning seed (v2 weights fixed)
  python finetune_ambulance.py --seed 1
  python finetune_ambulance.py --seed 2

Outputs:
  rl/models/dqn_ambulance_ft_s{seed}.zip
  rl/results/ambulance_ft_train_log_s{seed}.csv
"""

import argparse, os, sys, xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import gymnasium as gym
from gymnasium import spaces
from stable_baselines3 import DQN
from stable_baselines3.common.callbacks import BaseCallback
from sumo_rl import SumoEnvironment

sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))

REPO_ROOT    = Path(__file__).parent.parent
NET_FILE     = REPO_ROOT / "sumo" / "osm.net.xml.gz"
ROUTE_FILE   = REPO_ROOT / "sumo" / "osm.passenger.rou.xml"
FINETUNE_AMB = REPO_ROOT / "sumo" / "osm.ambulance_finetune.rou.xml"
HARD_FILE    = REPO_ROOT / "sumo" / "osm.ambulance_hard.rou.xml"
VAL_FILE     = REPO_ROOT / "sumo" / "osm.ambulance_val.rou.xml"
RESULTS_DIR  = Path(__file__).parent / "results"
MODELS_DIR   = Path(__file__).parent / "models"
V2_MODEL     = MODELS_DIR / "dqn_target_tls_v2_seed0.zip"

TARGET_TLS   = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
SIM_SECONDS  = 3600
DELTA_TIME   = 5
FINETUNE_STEPS = 50_000
LAMBDA_AMB   = 5.0
DETECT_DIST  = 150.0

APPROACH_INDICES = {
    "91763916#5":  list(range(4, 10)),
    "963338738#0": list(range(15, 20)),
    "336112873#4": list(range(0, 4)),
    "91763930#2":  list(range(11, 15)),
}
APPROACH_ORDER = ["91763916#5", "963338738#0", "336112873#4", "91763930#2"]

HARD_SCENARIOS = [
    {"vid": "amb_h5_north_t150", "direction": "NORTH", "depart_t": 150,  "red_dur_s": 26},
    {"vid": "amb_h1_west_t150",  "direction": "WEST",  "depart_t": 151,  "red_dur_s": 26},
    {"vid": "amb_h4_east_t484",  "direction": "EAST",  "depart_t": 485,  "red_dur_s": 22},
    {"vid": "amb_h8_south_t486", "direction": "SOUTH", "depart_t": 487,  "red_dur_s": 22},
    {"vid": "amb_h6_north_t561", "direction": "NORTH", "depart_t": 561,  "red_dur_s": 25},
    {"vid": "amb_h2_west_t561",  "direction": "WEST",  "depart_t": 562,  "red_dur_s": 25},
    {"vid": "amb_h3_east_t888",  "direction": "EAST",  "depart_t": 889,  "red_dur_s": 23},
    {"vid": "amb_h7_south_t890", "direction": "SOUTH", "depart_t": 891,  "red_dur_s": 23},
]

VAL_SCENARIOS = [
    {"vid": "val_east_741",   "direction": "EAST",  "depart_t": 741,  "red_dur_s": 19},
    {"vid": "val_south_1533", "direction": "SOUTH", "depart_t": 1533, "red_dur_s": 19},
    {"vid": "val_west_2398",  "direction": "WEST",  "depart_t": 2398, "red_dur_s": 25},
    {"vid": "val_north_3049", "direction": "NORTH", "depart_t": 3049, "red_dur_s": 21},
]


# ---------------------------------------------------------------------------
# Reward + observation wrapper (identical to validate_ambulance.py)
# ---------------------------------------------------------------------------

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
            ll = ts.sumo.lane.getLength(lane)
            lp = ts.sumo.vehicle.getLanePosition(vid)
            if (ll - lp) > DETECT_DIST:
                continue
            indices = APPROACH_INDICES[edge]
            green = any(state[i] in "Gg" for i in indices)
            amb_bonus += LAMBDA_AMB if green else -LAMBDA_AMB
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
                ll = sumo.lane.getLength(lane)
                lp = sumo.vehicle.getLanePosition(vid)
                if (ll - lp) <= DETECT_DIST:
                    flags[APPROACH_ORDER.index(edge)] = 1.0
        except Exception:
            pass
        return np.concatenate([obs, flags]).astype(np.float32)


# ---------------------------------------------------------------------------
# Weight transfer: copy v2 [64,22] first layer → new [64,26] (zero-pad)
# ---------------------------------------------------------------------------

def transfer_v2_weights(src_model: DQN, dst_model: DQN) -> None:
    """Copy all v2 weights; zero-pad first layer input dims 22→26."""
    src_sd = src_model.q_net.state_dict()
    dst_sd = dst_model.q_net.state_dict()

    for key in dst_sd:
        if key not in src_sd:
            continue
        src_t = src_sd[key]
        dst_t = dst_sd[key]
        if src_t.shape == dst_t.shape:
            dst_sd[key] = src_t.clone()
        elif key == "q_net.0.weight":
            # [64,22] → [64,26]: copy first 22 cols, zero last 4
            new_w = torch.zeros_like(dst_t)
            new_w[:, :src_t.shape[1]] = src_t
            dst_sd[key] = new_w
        # biases and other layers keep dst init if shapes differ (shouldn't happen)

    dst_model.q_net.load_state_dict(dst_sd)

    # Mirror to target network
    src_tsd = src_model.q_net_target.state_dict()
    dst_tsd = dst_model.q_net_target.state_dict()
    for key in dst_tsd:
        if key not in src_tsd:
            continue
        src_t = src_tsd[key]
        dst_t = dst_tsd[key]
        if src_t.shape == dst_t.shape:
            dst_tsd[key] = src_t.clone()
        elif key == "q_net.0.weight":
            new_w = torch.zeros_like(dst_t)
            new_w[:, :src_t.shape[1]] = src_t
            dst_tsd[key] = new_w
    dst_model.q_net_target.load_state_dict(dst_tsd)
    print("  Weight transfer complete (q_net + q_net_target).")


# ---------------------------------------------------------------------------
# Environment factory
# ---------------------------------------------------------------------------

def make_env(amb_file=None, fixed_ts=False, tripinfo=None):
    route = f"{ROUTE_FILE},{amb_file}" if amb_file else str(ROUTE_FILE)
    env = SumoEnvironment(
        net_file=str(NET_FILE), route_file=route,
        use_gui=False, num_seconds=SIM_SECONDS, delta_time=DELTA_TIME,
        single_agent=True, fixed_ts=fixed_ts,
        reward_fn=ambulance_reward, min_green=10,
        sumo_warnings=False, add_system_info=True, add_per_agent_info=False,
        additional_sumo_cmd=f"--tripinfo-output {tripinfo}" if tripinfo else None,
    )
    env.ts_ids = [TARGET_TLS]
    env.observations = {TARGET_TLS: None}
    env.rewards = {TARGET_TLS: None}
    return AmbulanceObsWrapper(env)


# ---------------------------------------------------------------------------
# Callbacks
# ---------------------------------------------------------------------------

class EpisodeLogCallback(BaseCallback):
    def __init__(self):
        super().__init__()
        self._cur = 0.0
        self.rows = []

    def _on_step(self):
        self._cur += self.locals.get("rewards", [0])[0]
        if self.locals.get("dones", [False])[0]:
            ep = len(self.rows) + 1
            self.rows.append({"episode": ep, "timestep": self.num_timesteps,
                              "ep_reward": round(self._cur, 2)})
            if ep % 5 == 0:
                last5 = [r["ep_reward"] for r in self.rows[-5:]]
                print(f"  ep {ep:3d}  steps {self.num_timesteps:6d}  "
                      f"mean-5 {sum(last5)/len(last5):+.1f}")
            self._cur = 0.0
        return True


# ---------------------------------------------------------------------------
# Eval helpers
# ---------------------------------------------------------------------------

def eval_phase_dist(model):
    from collections import Counter
    env = make_env()
    obs, _ = env.reset()
    cnt = Counter()
    done = False
    while not done:
        a, _ = model.predict(obs, deterministic=True)
        obs, _, term, trunc, _ = env.step(int(a))
        cnt[env.env.sumo.trafficlight.getPhase(TARGET_TLS)] += 1
        done = term or trunc
    env.close()
    total = sum(cnt.values())
    dist = {ph: round(v/total*100, 1) for ph, v in sorted(cnt.items())}
    return dist


def eval_normal_traffic(model):
    tipf = "/tmp/ft_normal_tripinfo.xml"
    env = make_env(tripinfo=tipf)
    obs, _ = env.reset()
    ts = env.env.traffic_signals[TARGET_TLS]
    waits, queues, speeds = [], [], []
    done = False
    while not done:
        a, _ = model.predict(obs, deterministic=True)
        obs, _, term, trunc, _ = env.step(int(a))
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


def eval_ambulances(model, scenarios, amb_file):
    tipf = "/tmp/ft_amb_tripinfo.xml"
    env = make_env(amb_file=str(amb_file), tripinfo=tipf)
    obs, _ = env.reset()
    app_lanes = env.env.traffic_signals[TARGET_TLS].lanes
    state = {s["vid"]: {"seen": False, "done": False,
                         "halt_steps": 0, "halt_total_s": 0.0} for s in scenarios}
    done_sim = False
    while not done_sim:
        a, _ = model.predict(obs, deterministic=True)
        obs, _, term, trunc, _ = env.step(int(a))
        active = set(env.env.sumo.vehicle.getIDList())
        for s in scenarios:
            vid = s["vid"]; st = state[vid]
            if st["done"]: continue
            if vid in active:
                if not st["seen"]: st["seen"] = True
                lane = env.env.sumo.vehicle.getLaneID(vid)
                wait = env.env.sumo.vehicle.getWaitingTime(vid)
                on_ap = any(lane.startswith(al) for al in app_lanes)
                if on_ap and wait > 0:
                    st["halt_steps"]   += 1
                    st["halt_total_s"] += wait
            elif st["seen"]:
                st["done"] = True
        done_sim = term or trunc
    env.close()
    rows = []
    for s in scenarios:
        st = state[s["vid"]]
        rows.append({"vid": s["vid"], "direction": s["direction"],
                     "depart_t": s["depart_t"], "red_dur_s": s["red_dur_s"],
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

    print("=" * 65)
    print(f"Adım B two-stage fine-tune  |  λ={LAMBDA_AMB}  seed={seed}")
    print(f"  Stage 1: v2 weights (dqn_target_tls_v2_seed0.zip)")
    print(f"  Stage 2: {FINETUNE_STEPS:,} additional steps, shuffled ambulances")
    print("=" * 65)

    # --- Build env & new model ---
    env = make_env(amb_file=str(FINETUNE_AMB))
    model = DQN(
        "MlpPolicy", env,
        learning_rate=1e-3,
        buffer_size=50_000,
        learning_starts=500,       # short: weights already trained
        batch_size=64,
        gamma=0.99,
        train_freq=4,
        target_update_interval=500,
        exploration_fraction=0.1,  # less exploration: policy already good
        exploration_final_eps=0.02,
        seed=seed,
        verbose=0,
    )

    # --- Transfer v2 weights ---
    print("\n[1/5] Transferring v2 weights...")
    v2 = DQN.load(str(V2_MODEL))
    transfer_v2_weights(v2, model)
    del v2

    # --- Fine-tune ---
    print(f"\n[2/5] Fine-tuning {FINETUNE_STEPS:,} steps...")
    cb = EpisodeLogCallback()
    model.learn(total_timesteps=FINETUNE_STEPS, callback=cb,
                reset_num_timesteps=True)
    env.close()

    model_path = MODELS_DIR / f"dqn_ambulance_ft_s{seed}.zip"
    model.save(str(model_path))
    pd.DataFrame(cb.rows).to_csv(
        RESULTS_DIR / f"ambulance_ft_train_log_s{seed}.csv", index=False)
    print(f"  Saved → {model_path}")
    if cb.rows:
        f5  = [r["ep_reward"] for r in cb.rows[:5]]
        l5  = [r["ep_reward"] for r in cb.rows[-5:]]
        print(f"  Reward: first-5 mean={sum(f5)/len(f5):+.1f}  "
              f"last-5 mean={sum(l5)/len(l5):+.1f}")

    # --- Check 1: Phase distribution ---
    print("\n[3/5] Phase distribution (normal traffic, deterministic)...")
    model = DQN.load(str(model_path))
    dist = eval_phase_dist(model)
    locked = any(v > 60 for v in dist.values())
    for ph, pct in dist.items():
        flag = " ← LOCKED" if pct > 60 else ""
        print(f"   Phase {ph}: {pct:5.1f}%{flag}")
    print(f"   → {'PHASE LOCK DETECTED' if locked else 'OK — no phase lock'}")

    # --- Check 2: Normal traffic ---
    print("\n[4/5] Normal traffic metrics...")
    nm = eval_normal_traffic(model)
    print(f"   mean_wait={nm['mean_wait_s']}s  max_wait={nm['max_wait_s']}s  "
          f"queue={nm['mean_queue_veh']}  speed={nm['mean_speed_norm']}  "
          f"trips={nm['trips_completed']}")
    suspicious = nm["mean_wait_s"] < 5.0
    print(f"   → {'SUSPICIOUS (< 5s, check for phase lock)' if suspicious else 'plausible'}")

    # --- Check 3: Validation ambulance set ---
    print("\n[5/5] Validation ambulances (unseen timing)...")
    val_rows = eval_ambulances(model, VAL_SCENARIOS, VAL_FILE)
    for r in val_rows:
        print(f"   {r['direction']:6s} t={r['depart_t']}  "
              f"halt={r['halt_total_s']:.1f}s  (red {r['red_dur_s']}s)")
    val_mean = sum(r["halt_total_s"] for r in val_rows) / len(val_rows)
    val_max  = max(r["halt_total_s"] for r in val_rows)
    print(f"   val mean={val_mean:.2f}s  max={val_max:.1f}s")

    # --- Check 4: Hard scenario set ---
    print("\n[+]  Hard scenarios (original eval set)...")
    hard_rows = eval_ambulances(model, HARD_SCENARIOS, HARD_FILE)
    for r in hard_rows:
        print(f"   {r['direction']:6s} t={r['depart_t']}  "
              f"halt={r['halt_total_s']:.1f}s  (red {r['red_dur_s']}s)")
    hard_mean = sum(r["halt_total_s"] for r in hard_rows) / len(hard_rows)
    hard_max  = max(r["halt_total_s"] for r in hard_rows)
    print(f"   hard mean={hard_mean:.2f}s  max={hard_max:.1f}s")

    # --- Save results ---
    result = {
        "seed": seed,
        "phase_locked": locked,
        "phase_dist": str(dist),
        "normal_mean_wait": nm["mean_wait_s"],
        "normal_max_wait": nm["max_wait_s"],
        "normal_queue": nm["mean_queue_veh"],
        "normal_speed": nm["mean_speed_norm"],
        "normal_trips": nm["trips_completed"],
        "val_mean_halt": round(val_mean, 2),
        "val_max_halt": round(val_max, 1),
        "hard_mean_halt": round(hard_mean, 2),
        "hard_max_halt": round(hard_max, 1),
        **{f"val_{r['direction'].lower()}_halt":  r["halt_total_s"] for r in val_rows},
        **{f"hard_{r['direction'].lower()}_{r['depart_t']}_halt": r["halt_total_s"]
           for r in hard_rows},
    }
    pd.DataFrame([result]).to_csv(
        RESULTS_DIR / f"ambulance_ft_result_s{seed}.csv", index=False)
    print(f"\n  Results saved → ambulance_ft_result_s{seed}.csv")
    print(f"\nRAW SUMMARY seed={seed}:")
    print(f"  phase_locked={locked}  dist={dist}")
    print(f"  normal_mean_wait={nm['mean_wait_s']}s")
    print(f"  val_mean={val_mean:.2f}s val_max={val_max:.1f}s")
    print(f"  hard_mean={hard_mean:.2f}s hard_max={hard_max:.1f}s")


if __name__ == "__main__":
    main()

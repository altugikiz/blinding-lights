"""
Ambulance-aware fine-tuning with manual forced-phase-switch mechanism.

Approach (CVLight-style):
  - Start from v2 weights (dqn_target_tls_v2_seed0.zip, balanced phase dist)
  - Add ambulance reward (pressure + λ=5)
  - ForcedSwitchWrapper: if current phase held >= 40 sim-seconds, force (phase+1) % N
  - 50k timesteps per seed

Validation includes per-direction wait times to detect fake mean_wait improvements
caused by Phase-0 asymmetry (EAST/SOUTH favoured, WEST/NORTH starved).

Usage:
  python finetune_forced_switch.py --seed 0
  python finetune_forced_switch.py --seed 1 --eval-only   # skip training, load existing model
"""

import argparse
import os
import sys
from pathlib import Path

import numpy as np
import gymnasium as gym
from gymnasium import spaces
import torch
from stable_baselines3 import DQN
from sumo_rl import SumoEnvironment

sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))

REPO_ROOT    = Path(__file__).parent.parent
NET_FILE     = REPO_ROOT / "sumo" / "osm.net.xml.gz"
ROUTE_FILE   = REPO_ROOT / "sumo" / "osm.passenger.rou.xml"
TRAIN_AMB    = REPO_ROOT / "sumo" / "osm.ambulance_finetune.rou.xml"
VAL_FILE     = REPO_ROOT / "sumo" / "osm.ambulance_val.rou.xml"
HARD_FILE    = REPO_ROOT / "sumo" / "osm.ambulance_hard.rou.xml"
MODELS_DIR   = Path(__file__).parent / "models"
RESULTS_DIR  = Path(__file__).parent / "results"
V2_MODEL     = MODELS_DIR / "dqn_target_tls_v2_seed0.zip"

TARGET_TLS      = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
SIM_SECONDS     = 3600
DELTA_TIME      = 5
LAMBDA_AMB      = 5.0
DETECT_DIST     = 150.0
FORCED_SWITCH_S = 40
FINETUNE_STEPS  = 50_000

APPROACH_INDICES = {
    "91763916#5":  list(range(4, 10)),
    "963338738#0": list(range(15, 20)),
    "336112873#4": list(range(0, 4)),
    "91763930#2":  list(range(11, 15)),
}
APPROACH_ORDER = ["91763916#5", "963338738#0", "336112873#4", "91763930#2"]

APPROACH_TO_DIR = {
    "91763916#5":  "EAST",
    "963338738#0": "SOUTH",
    "336112873#4": "WEST",
    "91763930#2":  "NORTH",
}

HARD_SCENARIOS = [
    {"vid": "amb_h5_north_t150",  "direction": "NORTH", "depart_t": 150,  "red_dur_s": 26},
    {"vid": "amb_h1_west_t150",   "direction": "WEST",  "depart_t": 151,  "red_dur_s": 26},
    {"vid": "amb_h4_east_t484",   "direction": "EAST",  "depart_t": 485,  "red_dur_s": 22},
    {"vid": "amb_h8_south_t486",  "direction": "SOUTH", "depart_t": 487,  "red_dur_s": 22},
    {"vid": "amb_h6_north_t561",  "direction": "NORTH", "depart_t": 561,  "red_dur_s": 25},
    {"vid": "amb_h2_west_t561",   "direction": "WEST",  "depart_t": 562,  "red_dur_s": 25},
    {"vid": "amb_h3_east_t888",   "direction": "EAST",  "depart_t": 889,  "red_dur_s": 23},
    {"vid": "amb_h7_south_t890",  "direction": "SOUTH", "depart_t": 891,  "red_dur_s": 23},
]

VAL_SCENARIOS = [
    {"vid": "val_east_741",   "direction": "EAST",  "depart_t": 741,  "red_dur_s": 19},
    {"vid": "val_south_1533", "direction": "SOUTH", "depart_t": 1533, "red_dur_s": 19},
    {"vid": "val_west_2398",  "direction": "WEST",  "depart_t": 2398, "red_dur_s": 25},
    {"vid": "val_north_3049", "direction": "NORTH", "depart_t": 3049, "red_dur_s": 21},
]


# ---------------------------------------------------------------------------
# Reward
# ---------------------------------------------------------------------------

def ambulance_reward(ts) -> float:
    pressure = ts.get_pressure()
    bonus = 0.0
    try:
        state = ts.sumo.trafficlight.getRedYellowGreenState(ts.id)
        for vid in ts.sumo.vehicle.getIDList():
            if ts.sumo.vehicle.getVehicleClass(vid) != "emergency":
                continue
            lane = ts.sumo.vehicle.getLaneID(vid)
            edge = lane.rsplit("_", 1)[0]
            if edge not in APPROACH_INDICES:
                continue
            lane_len = ts.sumo.lane.getLength(lane)
            if (lane_len - ts.sumo.vehicle.getLanePosition(vid)) > DETECT_DIST:
                continue
            green = any(state[i] in "Gg" for i in APPROACH_INDICES[edge])
            bonus += LAMBDA_AMB if green else -LAMBDA_AMB
    except Exception:
        pass
    return pressure + bonus


# ---------------------------------------------------------------------------
# Observation wrapper (22 → 26 dim)
# ---------------------------------------------------------------------------

class AmbulanceObsWrapper(gym.ObservationWrapper):
    def __init__(self, env):
        super().__init__(env)
        orig = env.observation_space
        n = len(APPROACH_ORDER)
        self.observation_space = spaces.Box(
            low=np.concatenate([orig.low,  np.zeros(n, dtype=np.float32)]),
            high=np.concatenate([orig.high, np.ones(n,  dtype=np.float32)]),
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
                edge = lane.rsplit("_", 1)[0]
                if edge not in APPROACH_ORDER:
                    continue
                if (sumo.lane.getLength(lane) - sumo.vehicle.getLanePosition(vid)) <= DETECT_DIST:
                    flags[APPROACH_ORDER.index(edge)] = 1.0
        except Exception:
            pass
        return np.concatenate([obs, flags]).astype(np.float32)


# ---------------------------------------------------------------------------
# Forced-switch wrapper
# ---------------------------------------------------------------------------

class ForcedSwitchWrapper(gym.Wrapper):
    """
    If current green phase held >= forced_switch_s simulation seconds,
    override agent's action with (green_phase + 1) % num_green_phases.
    _total_overrides never resets so it survives SB3's between-episode reset() calls.
    """

    def __init__(self, env, forced_switch_s: int = FORCED_SWITCH_S):
        super().__init__(env)
        self.forced_switch_s = forced_switch_s
        self._total_overrides = 0
        self._episode_overrides = 0

    def step(self, action):
        try:
            ts = self.env.env.traffic_signals[TARGET_TLS]
            if ts.time_since_last_phase_change >= self.forced_switch_s:
                forced = int((ts.green_phase + 1) % ts.num_green_phases)
                if forced != int(action):
                    self._total_overrides += 1
                    self._episode_overrides += 1
                action = forced
        except Exception:
            pass
        return self.env.step(action)

    def reset(self, **kwargs):
        self._episode_overrides = 0
        return self.env.reset(**kwargs)


# ---------------------------------------------------------------------------
# Environment factories
# ---------------------------------------------------------------------------

def make_base_env(with_ambulances=False, route_override=None):
    route = str(ROUTE_FILE)
    if route_override:
        route = f"{route},{route_override}"
    elif with_ambulances:
        route = f"{route},{TRAIN_AMB}"
    env = SumoEnvironment(
        net_file=str(NET_FILE), route_file=route,
        use_gui=False, num_seconds=SIM_SECONDS, delta_time=DELTA_TIME,
        single_agent=True, fixed_ts=False, reward_fn=ambulance_reward,
        min_green=10, sumo_warnings=False,
        add_system_info=True, add_per_agent_info=False,
    )
    env.ts_ids = [TARGET_TLS]
    env.observations = {TARGET_TLS: None}
    env.rewards = {TARGET_TLS: None}
    return env


def make_train_env():
    return ForcedSwitchWrapper(AmbulanceObsWrapper(make_base_env(with_ambulances=True)))


def make_eval_env(with_ambulances=False, route_override=None):
    return AmbulanceObsWrapper(make_base_env(with_ambulances, route_override))


# ---------------------------------------------------------------------------
# Weight transfer: v2 22-dim → 26-dim
# ---------------------------------------------------------------------------

def transfer_v2_weights(v2_model: DQN, dst_model: DQN):
    src_sd = v2_model.policy.state_dict()
    dst_sd = dst_model.policy.state_dict()
    new_sd = {}
    for key in dst_sd:
        if key not in src_sd:
            new_sd[key] = dst_sd[key]
            continue
        src_t, dst_t = src_sd[key], dst_sd[key]
        if src_t.shape == dst_t.shape:
            new_sd[key] = src_t.clone()
        elif (src_t.dim() == 2 and dst_t.shape[0] == src_t.shape[0]
              and dst_t.shape[1] > src_t.shape[1]):
            new_w = torch.zeros_like(dst_t)
            new_w[:, :src_t.shape[1]] = src_t
            new_sd[key] = new_w
        else:
            new_sd[key] = dst_sd[key]
    dst_model.policy.load_state_dict(new_sd)
    dst_model.policy.set_training_mode(False)
    for p_on, p_tgt in zip(dst_model.policy.q_net.parameters(),
                            dst_model.policy.q_net_target.parameters()):
        p_tgt.data.copy_(p_on.data)
    dst_model.policy.set_training_mode(True)
    print("  Weight transfer complete.")


# ---------------------------------------------------------------------------
# Validation: phase distribution
# ---------------------------------------------------------------------------

def _phase_dist_episode(model, env, ts_getter):
    from collections import Counter
    obs, _ = env.reset()
    counts: Counter = Counter()
    overrides_before = getattr(env, '_total_overrides', 0)
    done = False
    while not done:
        action, _ = model.predict(obs, deterministic=True)
        obs, _, term, trunc, _ = env.step(int(action))
        try:
            counts[ts_getter().green_phase] += 1
        except Exception:
            pass
        done = term or trunc
    overrides = getattr(env, '_total_overrides', 0) - overrides_before
    env.close()
    total = sum(counts.values())
    return {ph: round(cnt/total*100, 1) for ph, cnt in sorted(counts.items())}, overrides


def check_phase_dist_free(model):
    env = make_eval_env()
    ts_getter = lambda: env.env.traffic_signals[TARGET_TLS]
    return _phase_dist_episode(model, env, ts_getter)


def check_phase_dist_forced(model):
    amb = make_eval_env()
    fs = ForcedSwitchWrapper(amb)
    ts_getter = lambda: amb.env.traffic_signals[TARGET_TLS]
    return _phase_dist_episode(model, fs, ts_getter)


# ---------------------------------------------------------------------------
# Validation: normal traffic with per-direction waiting times
# ---------------------------------------------------------------------------

def check_normal_traffic(model: DQN) -> dict:
    env = make_eval_env()
    obs, _ = env.reset()
    ts = env.env.traffic_signals[TARGET_TLS]

    # Build per-lane → direction map once after reset
    lane_to_dir = {}
    for lane in ts.lanes:
        edge = lane.rsplit("_", 1)[0]
        lane_to_dir[lane] = APPROACH_TO_DIR.get(edge, None)

    all_waits = []
    dir_waits = {d: [] for d in ["EAST", "SOUTH", "WEST", "NORTH"]}
    queues, speeds = [], []
    trips = 0
    done = False

    while not done:
        action, _ = model.predict(obs, deterministic=True)
        obs, _, term, trunc, _ = env.step(int(action))

        lane_wait_list = ts.get_accumulated_waiting_time_per_lane()
        lane_w_map = dict(zip(ts.lanes, lane_wait_list))

        # Overall mean (all lanes)
        all_waits.append(np.mean(lane_wait_list) if lane_wait_list else 0.0)

        # Per-direction mean
        for d in ["EAST", "SOUTH", "WEST", "NORTH"]:
            vals = [w for lane, w in lane_w_map.items() if lane_to_dir.get(lane) == d]
            dir_waits[d].append(np.mean(vals) if vals else 0.0)

        queues.append(ts.get_total_queued())
        speeds.append(ts.get_average_speed())
        trips += env.env.sumo.simulation.getArrivedNumber()
        done = term or trunc

    env.close()

    dir_mean = {d: round(float(np.mean(dir_waits[d])), 2) for d in dir_waits}
    ew_ratio = None
    if dir_mean["EAST"] > 0 or dir_mean["SOUTH"] > 0:
        es_avg = (dir_mean["EAST"] + dir_mean["SOUTH"]) / 2
        wn_avg = (dir_mean["WEST"] + dir_mean["NORTH"]) / 2
        ew_ratio = round(wn_avg / es_avg, 1) if es_avg > 0 else None

    return {
        "mean_wait_s":   round(float(np.mean(all_waits)), 2),
        "max_wait_s":    round(float(np.max(all_waits)), 2),
        "mean_queue":    round(float(np.mean(queues)), 2),
        "mean_speed":    round(float(np.mean(speeds)), 3),
        "trips":         trips,
        "dir_mean_wait": dir_mean,
        "wn_es_ratio":   ew_ratio,  # WEST+NORTH mean / EAST+SOUTH mean (>1 = WN slower)
    }


# ---------------------------------------------------------------------------
# Validation: ambulance scenarios (generic)
# ---------------------------------------------------------------------------

def _run_amb_scenarios(model: DQN, route_file: str, scenarios: list) -> list:
    env = make_eval_env(with_ambulances=True, route_override=route_file)
    obs, _ = env.reset()
    approach_lanes = env.env.traffic_signals[TARGET_TLS].lanes
    state = {s["vid"]: {"seen": False, "done": False, "halt_total_s": 0.0}
             for s in scenarios}
    done_sim = False
    while not done_sim:
        action, _ = model.predict(obs, deterministic=True)
        obs, _, term, trunc, _ = env.step(int(action))
        active = set(env.env.sumo.vehicle.getIDList())
        for s in scenarios:
            vid = s["vid"]; st = state[vid]
            if st["done"]: continue
            if vid in active:
                st["seen"] = True
                lane = env.env.sumo.vehicle.getLaneID(vid)
                wait = env.env.sumo.vehicle.getWaitingTime(vid)
                if any(lane.startswith(al) for al in approach_lanes) and wait > 0:
                    st["halt_total_s"] += wait
            elif st["seen"]:
                st["done"] = True
        done_sim = term or trunc
    env.close()
    return [{**s, "halt_total_s": round(state[s["vid"]]["halt_total_s"], 1)}
            for s in scenarios]


def check_val_ambulances(model):
    return _run_amb_scenarios(model, str(VAL_FILE), VAL_SCENARIOS)


def check_hard_ambulances(model):
    return _run_amb_scenarios(model, str(HARD_FILE), HARD_SCENARIOS)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--eval-only", action="store_true",
                        help="Skip training; load existing model for this seed")
    args = parser.parse_args()
    seed = args.seed

    print(f"\n=== Forced-Switch Fine-Tune — seed {seed} ===")
    print(f"  FORCED_SWITCH_S={FORCED_SWITCH_S}s  LAMBDA_AMB={LAMBDA_AMB}  "
          f"STEPS={FINETUNE_STEPS}  eval_only={args.eval_only}")

    save_path = MODELS_DIR / f"dqn_ambulance_fs_s{seed}.zip"

    if args.eval_only:
        print(f"\n[skip training] Loading {save_path.name}...")
        dst_model = DQN.load(str(save_path))
        override_count = "N/A (eval-only)"
    else:
        train_env = make_train_env()
        dst_model = DQN(
            "MlpPolicy", train_env,
            learning_rate=1e-4, buffer_size=50_000, learning_starts=500,
            batch_size=64, gamma=0.99, train_freq=1,
            target_update_interval=500,
            exploration_fraction=0.1, exploration_final_eps=0.02,
            verbose=0, seed=seed,
        )
        print("\n[0] Transferring v2 weights...")
        v2 = DQN.load(str(V2_MODEL))
        transfer_v2_weights(v2, dst_model)
        del v2

        print(f"\n[1] Fine-tuning {FINETUNE_STEPS} steps...")
        dst_model.learn(total_timesteps=FINETUNE_STEPS, reset_num_timesteps=True)
        override_count = train_env._total_overrides
        print(f"    Forced-switch overrides during training: {override_count}")
        train_env.close()
        dst_model.save(str(save_path))
        print(f"    Saved → {save_path.name}")

    # --- Phase distribution ---
    print("\n[2a] Phase dist — policy only (no forced switch)...")
    dist_free, _ = check_phase_dist_free(dst_model)
    locked_free = max(dist_free.values()) > 60.0
    for ph, pct in dist_free.items():
        print(f"   Phase {ph}: {pct:5.1f}%" + (" ← LOCKED" if pct > 60 else ""))
    print(f"   → {'PHASE LOCK' if locked_free else 'OK'}")

    print("\n[2b] Phase dist — with forced switch (deployed)...")
    dist_forced, fs_overrides = check_phase_dist_forced(dst_model)
    locked_forced = max(dist_forced.values()) > 60.0
    for ph, pct in dist_forced.items():
        print(f"   Phase {ph}: {pct:5.1f}%" + (" ← LOCKED" if pct > 60 else ""))
    print(f"   → {'PHASE LOCK' if locked_forced else 'OK'}  "
          f"(overrides this episode: {fs_overrides})")

    # --- Normal traffic with per-direction ---
    print("\n[3] Normal traffic metrics (per-direction wait check)...")
    nm = check_normal_traffic(dst_model)
    suspicious = nm["mean_wait_s"] < 5.0
    print(f"   overall:  mean_wait={nm['mean_wait_s']}s  max_wait={nm['max_wait_s']}s  "
          f"queue={nm['mean_queue']}  speed={nm['mean_speed']}  trips={nm['trips']}"
          + ("  ← SUSPICIOUS" if suspicious else ""))
    dw = nm["dir_mean_wait"]
    print(f"   EAST:  {dw['EAST']:6.2f}s")
    print(f"   SOUTH: {dw['SOUTH']:6.2f}s")
    print(f"   WEST:  {dw['WEST']:6.2f}s")
    print(f"   NORTH: {dw['NORTH']:6.2f}s")
    es = (dw['EAST'] + dw['SOUTH']) / 2
    wn = (dw['WEST'] + dw['NORTH']) / 2
    ratio = nm["wn_es_ratio"]
    asym = ratio is not None and ratio > 2.0
    print(f"   EAST+SOUTH mean: {es:.2f}s  |  WEST+NORTH mean: {wn:.2f}s  "
          f"| WN/ES ratio: {ratio}"
          + ("  ← ASYMMETRY (WN >2× ES)" if asym else ""))

    # --- Validation ambulances ---
    print("\n[4] Validation ambulances (unseen timing)...")
    val_rows = check_val_ambulances(dst_model)
    for r in val_rows:
        print(f"   {r['direction']:6s} t={r['depart_t']}  halt={r['halt_total_s']:.1f}s")
    val_mean = np.mean([r["halt_total_s"] for r in val_rows])
    val_max  = max(r["halt_total_s"] for r in val_rows)
    print(f"   val mean={val_mean:.2f}s  max={val_max:.1f}s")

    # --- Hard ambulances ---
    print("\n[5] Hard ambulances (guaranteed red window)...")
    hard_rows = check_hard_ambulances(dst_model)
    for r in hard_rows:
        print(f"   {r['direction']:6s} t={r['depart_t']}  halt={r['halt_total_s']:.1f}s  "
              f"(red {r['red_dur_s']}s)")
    hard_mean = np.mean([r["halt_total_s"] for r in hard_rows])
    hard_max  = max(r["halt_total_s"] for r in hard_rows)
    print(f"   hard mean={hard_mean:.2f}s  max={hard_max:.1f}s")

    # --- Save ---
    import csv
    csv_path = RESULTS_DIR / f"ambulance_fs_result_s{seed}.csv"
    with open(csv_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["seed", "locked_free", "dist_free", "locked_forced",
                    "mean_wait", "max_wait", "queue", "speed", "trips",
                    "east_wait", "south_wait", "west_wait", "north_wait", "wn_es_ratio",
                    "val_mean", "val_max", "hard_mean", "hard_max", "overrides"])
        w.writerow([seed, locked_free, str(dist_free), locked_forced,
                    nm["mean_wait_s"], nm["max_wait_s"], nm["mean_queue"], nm["mean_speed"],
                    nm["trips"], dw["EAST"], dw["SOUTH"], dw["WEST"], dw["NORTH"], ratio,
                    round(val_mean, 2), val_max,
                    round(hard_mean, 2), hard_max, override_count])
    print(f"\n  Results saved → {csv_path.name}")

    print(f"\nRAW SUMMARY seed={seed}:")
    print(f"  dist_free={dist_free}  locked_free={locked_free}")
    print(f"  dist_forced={dist_forced}  locked_forced={locked_forced}")
    print(f"  mean_wait={nm['mean_wait_s']}s  suspicious={suspicious}")
    print(f"  EAST={dw['EAST']}s SOUTH={dw['SOUTH']}s WEST={dw['WEST']}s NORTH={dw['NORTH']}s")
    print(f"  WN/ES ratio={ratio}  asymmetry={asym}")
    print(f"  val_mean={val_mean:.2f}s  hard_mean={hard_mean:.2f}s")
    print(f"  overrides={override_count}")


if __name__ == "__main__":
    main()

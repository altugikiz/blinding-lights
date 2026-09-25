"""
Ambulance-aware observation extension experiment.

Extends the default sumo-rl observation space with 6 ambulance features:
  - ambulance_present  (0/1)
  - ambulance_dist_norm (0=at junction, 1=far/none; normalized over 150m)
  - direction_onehot   [EAST, SOUTH, WEST, NORTH] (4 dims, all-zero if absent)

Training:
  - Warm-start from dqn_target_tls_v2_seed0.zip (weight padding for 6 new dims)
  - ForcedSwitchWrapper (>=40s phase hold → forced switch)
  - Reward: pressure + λ_amb * ambulance_bonus  (λ=3)
  - 2 seeds × 100k timesteps

Eval criteria:
  - WN/ES ratio: 0.5 – 2.0
  - Hard-scenario mean ambulance halt < 10.8s (actuated baseline)
"""

import os
import sys
from pathlib import Path

import numpy as np
import torch
import gymnasium as gym
from gymnasium import spaces
from stable_baselines3 import DQN
from stable_baselines3.common.callbacks import BaseCallback
from sumo_rl import SumoEnvironment
from sumo_rl.environment.observations import ObservationFunction

sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))

REPO_ROOT   = Path(__file__).parent.parent
NET_FILE    = REPO_ROOT / "sumo" / "osm.net.xml.gz"
ROUTE_FILE  = REPO_ROOT / "sumo" / "osm.passenger.rou.xml"
TRAIN_AMB   = REPO_ROOT / "sumo" / "osm.ambulance_finetune.rou.xml"
HARD_FILE   = REPO_ROOT / "sumo" / "osm.ambulance_hard.rou.xml"
MODELS_DIR  = Path(__file__).parent / "models"
RESULTS_DIR = Path(__file__).parent / "results"
V2_MODEL    = MODELS_DIR / "dqn_target_tls_v2_seed0.zip"

RESULTS_DIR.mkdir(exist_ok=True)

TARGET_TLS      = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
SIM_SECONDS     = 3600
DELTA_TIME      = 5
TRAIN_STEPS     = 100_000
LAMBDA_AMB      = 3.0
DETECT_DIST     = 150.0
FORCED_SWITCH_S = 40

APPROACH_TO_DIR = {
    "91763916#5":  "EAST",
    "963338738#0": "SOUTH",
    "336112873#4": "WEST",
    "91763930#2":  "NORTH",
}
DIRECTIONS = ["EAST", "SOUTH", "WEST", "NORTH"]
DIR_TO_IDX = {d: i for i, d in enumerate(DIRECTIONS)}

APPROACH_INDICES = {
    "91763916#5":  list(range(4, 10)),
    "963338738#0": list(range(15, 20)),
    "336112873#4": list(range(0, 4)),
    "91763930#2":  list(range(11, 15)),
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


# ---------------------------------------------------------------------------
# Custom observation function
# ---------------------------------------------------------------------------

class AmbulanceObservationFunction(ObservationFunction):
    """
    Extends DefaultObservationFunction with 6 ambulance features appended:
      [amb_present, amb_dist_norm, east_flag, south_flag, west_flag, north_flag]
    All values in [0, 1].
    """

    AMB_EXTRA_DIMS = 6

    def _get_ambulance_features(self):
        """Return (amb_present, dist_norm, dir_onehot[4])."""
        amb_present = 0.0
        dist_norm = 1.0  # 1.0 = far/absent, 0.0 = at junction
        dir_onehot = [0.0, 0.0, 0.0, 0.0]
        try:
            sumo = self.ts.sumo
            closest_dist = float("inf")
            for vid in sumo.vehicle.getIDList():
                if sumo.vehicle.getVehicleClass(vid) != "emergency":
                    continue
                lane = sumo.vehicle.getLaneID(vid)
                edge = lane.rsplit("_", 1)[0]
                if edge not in APPROACH_TO_DIR:
                    continue
                lane_len = sumo.lane.getLength(lane)
                pos = sumo.vehicle.getLanePosition(vid)
                dist = lane_len - pos  # distance to end of lane (junction)
                if dist > DETECT_DIST:
                    continue
                amb_present = 1.0
                if dist < closest_dist:
                    closest_dist = dist
                    dist_norm = dist / DETECT_DIST
                    direction = APPROACH_TO_DIR[edge]
                    dir_onehot = [0.0, 0.0, 0.0, 0.0]
                    dir_onehot[DIR_TO_IDX[direction]] = 1.0
        except Exception:
            pass
        return amb_present, dist_norm, dir_onehot

    def __call__(self) -> np.ndarray:
        phase_id = [1 if self.ts.green_phase == i else 0
                    for i in range(self.ts.num_green_phases)]
        min_green = [0 if self.ts.time_since_last_phase_change
                     < self.ts.min_green + self.ts.yellow_time else 1]
        density = self.ts.get_lanes_density()
        queue = self.ts.get_lanes_queue()
        amb_present, dist_norm, dir_onehot = self._get_ambulance_features()
        return np.array(
            phase_id + min_green + density + queue +
            [amb_present, dist_norm] + dir_onehot,
            dtype=np.float32,
        )

    def observation_space(self) -> spaces.Box:
        n = (self.ts.num_green_phases + 1 + 2 * len(self.ts.lanes)
             + self.AMB_EXTRA_DIMS)
        return spaces.Box(
            low=np.zeros(n, dtype=np.float32),
            high=np.ones(n, dtype=np.float32),
        )


# ---------------------------------------------------------------------------
# Reward: pressure + ambulance bonus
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
            pos = ts.sumo.vehicle.getLanePosition(vid)
            if (lane_len - pos) > DETECT_DIST:
                continue
            green = any(state[i] in "Gg" for i in APPROACH_INDICES[edge])
            bonus += LAMBDA_AMB if green else -LAMBDA_AMB
    except Exception:
        pass
    return pressure + bonus


# ---------------------------------------------------------------------------
# Forced-switch wrapper
# ---------------------------------------------------------------------------

class ForcedSwitchWrapper(gym.Wrapper):
    def __init__(self, env, forced_switch_s: int = FORCED_SWITCH_S):
        super().__init__(env)
        self.forced_switch_s = forced_switch_s
        self._total_overrides = 0

    def step(self, action):
        try:
            ts = self.env.traffic_signals[TARGET_TLS]
            if ts.time_since_last_phase_change >= self.forced_switch_s:
                forced = int((ts.green_phase + 1) % ts.num_green_phases)
                if forced != int(action):
                    self._total_overrides += 1
                action = forced
        except Exception:
            pass
        return self.env.step(action)

    def reset(self, **kwargs):
        return self.env.reset(**kwargs)


# ---------------------------------------------------------------------------
# Environment factories
# ---------------------------------------------------------------------------

def make_base_env(route_suffix=None, sumo_seed=None) -> SumoEnvironment:
    route = str(ROUTE_FILE)
    if route_suffix:
        route = f"{route},{route_suffix}"
    kwargs = dict(
        net_file=str(NET_FILE), route_file=route,
        use_gui=False, num_seconds=SIM_SECONDS, delta_time=DELTA_TIME,
        single_agent=True, fixed_ts=False,
        reward_fn=ambulance_reward,
        observation_class=AmbulanceObservationFunction,
        min_green=10, sumo_warnings=False,
        add_system_info=True, add_per_agent_info=False,
    )
    if sumo_seed is not None:
        kwargs["sumo_seed"] = sumo_seed
    env = SumoEnvironment(**kwargs)
    env.ts_ids = [TARGET_TLS]
    env.observations = {TARGET_TLS: None}
    env.rewards = {TARGET_TLS: None}
    return env


def make_train_env(seed: int) -> ForcedSwitchWrapper:
    return ForcedSwitchWrapper(
        make_base_env(route_suffix=str(TRAIN_AMB), sumo_seed=seed)
    )


def make_eval_env(route_suffix=None) -> SumoEnvironment:
    return make_base_env(route_suffix=route_suffix, sumo_seed=42)


# ---------------------------------------------------------------------------
# Weight transfer: v2 (base dims) → ambulance obs (base + 6 dims)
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
            # First linear layer: pad new input dims with zeros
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
# Training callback
# ---------------------------------------------------------------------------

class EpisodeLogger(BaseCallback):
    def __init__(self):
        super().__init__()
        self._ep_reward = 0.0
        self._episodes = []

    def _on_step(self) -> bool:
        self._ep_reward += float(self.locals["rewards"][0])
        if self.locals["dones"][0]:
            self._episodes.append({"episode": len(self._episodes) + 1,
                                    "timestep": self.num_timesteps,
                                    "ep_reward": round(self._ep_reward, 2)})
            if len(self._episodes) % 20 == 0:
                last20 = [e["ep_reward"] for e in self._episodes[-20:]]
                print(f"  ep {len(self._episodes):4d} | t={self.num_timesteps:7d} | "
                      f"last-20 mean={np.mean(last20):8.1f}  std={np.std(last20):6.1f}")
            self._ep_reward = 0.0
        return True

    def last20_std(self) -> float:
        if len(self._episodes) < 20:
            return float("nan")
        return float(np.std([e["ep_reward"] for e in self._episodes[-20:]]))


# ---------------------------------------------------------------------------
# Evaluation helpers
# ---------------------------------------------------------------------------

def eval_phase_dist(model: DQN) -> dict:
    env = make_eval_env()
    obs, _ = env.reset()
    ts = env.traffic_signals[TARGET_TLS]
    phase_counts = {}
    done = False
    while not done:
        action, _ = model.predict(obs, deterministic=True)
        obs, _, term, trunc, _ = env.step(int(action))
        p = ts.green_phase
        phase_counts[p] = phase_counts.get(p, 0) + 1
        done = term or trunc
    env.close()
    total = sum(phase_counts.values())
    return {p: round(100 * c / total, 1) for p, c in sorted(phase_counts.items())}


def eval_normal_traffic(model: DQN) -> dict:
    env = make_eval_env()
    obs, _ = env.reset()
    ts = env.traffic_signals[TARGET_TLS]

    lane_to_dir = {}
    for lane in ts.lanes:
        edge = lane.rsplit("_", 1)[0]
        lane_to_dir[lane] = APPROACH_TO_DIR.get(edge)

    all_waits = []
    dir_waits = {d: [] for d in DIRECTIONS}
    queues, speeds = [], []
    trips = 0
    done = False

    while not done:
        action, _ = model.predict(obs, deterministic=True)
        obs, _, term, trunc, _ = env.step(int(action))

        lane_wait_list = ts.get_accumulated_waiting_time_per_lane()
        lane_w_map = dict(zip(ts.lanes, lane_wait_list))
        all_waits.append(np.mean(lane_wait_list) if lane_wait_list else 0.0)

        for d in DIRECTIONS:
            vals = [w for lane, w in lane_w_map.items() if lane_to_dir.get(lane) == d]
            dir_waits[d].append(np.mean(vals) if vals else 0.0)

        queues.append(ts.get_total_queued())
        speeds.append(ts.get_average_speed())
        trips += env.sumo.simulation.getArrivedNumber()
        done = term or trunc

    env.close()
    dir_mean = {d: round(float(np.mean(dir_waits[d])), 2) for d in DIRECTIONS}
    es = (dir_mean["EAST"] + dir_mean["SOUTH"]) / 2
    wn = (dir_mean["WEST"] + dir_mean["NORTH"]) / 2
    ratio = round(wn / es, 2) if es > 0 else None

    return {
        "mean_wait_s":   round(float(np.mean(all_waits)), 2),
        "max_wait_s":    round(float(np.max(all_waits)), 2),
        "mean_queue":    round(float(np.mean(queues)), 2),
        "mean_speed":    round(float(np.mean(speeds)), 3),
        "trips":         trips,
        "dir_mean_wait": dir_mean,
        "wn_es_ratio":   ratio,
    }


def eval_hard_ambulances(model: DQN) -> list:
    env = make_eval_env(route_suffix=str(HARD_FILE))
    obs, _ = env.reset()
    approach_lanes = env.traffic_signals[TARGET_TLS].lanes
    state = {s["vid"]: {"seen": False, "done": False, "halt_total_s": 0.0}
             for s in HARD_SCENARIOS}
    done_sim = False
    while not done_sim:
        action, _ = model.predict(obs, deterministic=True)
        obs, _, term, trunc, _ = env.step(int(action))
        active = set(env.sumo.vehicle.getIDList())
        for s in HARD_SCENARIOS:
            vid = s["vid"]
            st = state[vid]
            if st["done"]:
                continue
            if vid in active:
                st["seen"] = True
                lane = env.sumo.vehicle.getLaneID(vid)
                wait = env.sumo.vehicle.getWaitingTime(vid)
                if any(lane.startswith(al) for al in approach_lanes) and wait > 0:
                    st["halt_total_s"] += wait
            elif st["seen"]:
                st["done"] = True
        done_sim = term or trunc
    env.close()
    return [{**s, "halt_total_s": round(state[s["vid"]]["halt_total_s"], 1)}
            for s in HARD_SCENARIOS]


# ---------------------------------------------------------------------------
# Train + eval one seed
# ---------------------------------------------------------------------------

def run_seed(seed: int):
    print(f"\n{'='*60}")
    print(f"SEED {seed}  |  AmbulanceObsFunction  λ={LAMBDA_AMB}  steps={TRAIN_STEPS}")
    print(f"{'='*60}")

    train_env = make_train_env(seed)
    model = DQN(
        "MlpPolicy", train_env,
        learning_rate=1e-3,
        buffer_size=50_000, batch_size=64, learning_starts=1_000,
        exploration_fraction=0.2, exploration_final_eps=0.05,
        target_update_interval=500,
        verbose=0, seed=seed,
    )

    print("\n[0] Transferring v2 weights...")
    v2 = DQN.load(str(V2_MODEL))
    transfer_v2_weights(v2, model)
    del v2

    print(f"\n[1] Training {TRAIN_STEPS} steps...")
    ep_cb = EpisodeLogger()
    model.learn(total_timesteps=TRAIN_STEPS, callback=ep_cb, reset_num_timesteps=True)
    overrides = train_env._total_overrides
    train_env.close()
    print(f"    Forced-switch overrides: {overrides}")
    print(f"    Last-20 reward std: {ep_cb.last20_std():.1f}")

    save_path = MODELS_DIR / f"dqn_amb_obs_s{seed}.zip"
    model.save(str(save_path))
    print(f"    Saved → {save_path.name}")

    # --- Phase distribution ---
    print("\n[2] Phase distribution (no forced switch, eval seed 42)...")
    phase_pct = eval_phase_dist(model)
    phase_locked = any(v > 60.0 for v in phase_pct.values())
    for ph, pct in phase_pct.items():
        print(f"   Phase {ph}: {pct:5.1f}%" + (" ← LOCKED" if pct > 60 else ""))
    print(f"   → {'PHASE LOCK' if phase_locked else 'OK'}")

    # --- Normal traffic / WN/ES ---
    print("\n[3] Normal traffic + per-direction wait...")
    nm = eval_normal_traffic(model)
    dw = nm["dir_mean_wait"]
    ratio = nm["wn_es_ratio"]
    ratio_ok = ratio is not None and 0.5 <= ratio <= 2.0
    print(f"   mean_wait={nm['mean_wait_s']}s  max={nm['max_wait_s']}s  "
          f"queue={nm['mean_queue']}  speed={nm['mean_speed']}  trips={nm['trips']}")
    print(f"   EAST:  {dw['EAST']:6.2f}s")
    print(f"   SOUTH: {dw['SOUTH']:6.2f}s")
    print(f"   WEST:  {dw['WEST']:6.2f}s")
    print(f"   NORTH: {dw['NORTH']:6.2f}s")
    es = (dw['EAST'] + dw['SOUTH']) / 2
    wn = (dw['WEST'] + dw['NORTH']) / 2
    print(f"   ES mean: {es:.2f}s  WN mean: {wn:.2f}s  WN/ES ratio: {ratio}"
          + ("  ✓ OK" if ratio_ok else "  ✗ FAIL (out of [0.5, 2.0])"))

    # --- Hard ambulances ---
    print("\n[4] Hard-scenario ambulance halt times...")
    hard_rows = eval_hard_ambulances(model)
    for r in hard_rows:
        print(f"   {r['direction']:6s} t={r['depart_t']}  "
              f"halt={r['halt_total_s']:.1f}s  (red {r['red_dur_s']}s)")
    hard_mean = float(np.mean([r["halt_total_s"] for r in hard_rows]))
    hard_max  = float(max(r["halt_total_s"] for r in hard_rows))
    halt_ok = hard_mean < 10.8
    print(f"   hard mean={hard_mean:.2f}s  max={hard_max:.1f}s"
          + ("  ✓ OK (< 10.8s actuated)" if halt_ok else "  ✗ FAIL (>= 10.8s actuated)"))

    # --- CSV ---
    import csv
    csv_path = RESULTS_DIR / f"amb_obs_result_s{seed}.csv"
    with open(csv_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["seed", "phase_locked", "phase_dist",
                    "mean_wait_s", "max_wait_s", "trips",
                    "east_wait", "south_wait", "west_wait", "north_wait",
                    "wn_es_ratio", "ratio_ok",
                    "hard_mean_halt", "hard_max_halt", "halt_ok",
                    "overrides", "last20_std"])
        w.writerow([seed, phase_locked, str(phase_pct),
                    nm["mean_wait_s"], nm["max_wait_s"], nm["trips"],
                    dw["EAST"], dw["SOUTH"], dw["WEST"], dw["NORTH"],
                    ratio, ratio_ok,
                    round(hard_mean, 2), hard_max, halt_ok,
                    overrides, round(ep_cb.last20_std(), 1)])
    print(f"\n   Results → {csv_path.name}")

    return {
        "seed": seed, "phase_locked": phase_locked, "phase_pct": phase_pct,
        "nm": nm, "ratio": ratio, "ratio_ok": ratio_ok,
        "hard_mean": round(hard_mean, 2), "hard_max": hard_max, "halt_ok": halt_ok,
        "overrides": overrides,
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    results = []
    for seed in [0, 1]:
        r = run_seed(seed)
        results.append(r)

    print(f"\n{'='*70}")
    print("AMBULANCE OBS SUMMARY")
    print(f"{'='*70}")
    print(f"{'Seed':>5} {'PhLock':>7} {'WN/ES':>7} {'RatioOK':>8} "
          f"{'HardMean':>9} {'HaltOK':>7} {'Overrides':>10}")
    print("-" * 70)
    for r in results:
        ratio_str = f"{r['ratio']}" if r['ratio'] is not None else "N/A"
        print(f"{r['seed']:>5} {str(r['phase_locked']):>7} {ratio_str:>7} "
              f"{str(r['ratio_ok']):>8} {r['hard_mean']:>9.2f}s "
              f"{str(r['halt_ok']):>7} {r['overrides']:>10}")

    print(f"\nCriteria:")
    print(f"  WN/ES ratio: 0.5 – 2.0")
    print(f"  Hard-scenario mean halt < 10.8s (actuated baseline)")

    passes = sum(1 for r in results if r["ratio_ok"] and r["halt_ok"] and not r["phase_locked"])
    print(f"\n  Seeds passing all criteria: {passes}/{len(results)}")


if __name__ == "__main__":
    main()

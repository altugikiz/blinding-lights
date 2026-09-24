"""
Domain-randomized DQN training for rush-hour generalization.

Strategy
--------
Each episode randomly selects one of 5 traffic densities (1x / 1.5x / 2x / 2.5x / 3x).
Route file is swapped by mutating env._route before SumoEnvironment.reset() calls
_start_simulation(), which reads self._route fresh each time.

Warm-start: v2_seed0 weights are loaded; only the replay buffer starts empty.
Training: 200k timesteps, seed 0.

Eval: deterministic policy run at 1x / 2x / 3x after training.
"""

import os
import random
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import gymnasium as gym
import numpy as np
import pandas as pd
from stable_baselines3 import DQN
from stable_baselines3.common.callbacks import BaseCallback
from sumo_rl import SumoEnvironment

REPO_ROOT = Path(__file__).parent.parent
SUMO_DIR = REPO_ROOT / "sumo"
NET_FILE = SUMO_DIR / "osm.net.xml.gz"

ROUTE_FILES = {
    "1x":   SUMO_DIR / "osm.passenger.rou.xml",
    "1p5x": SUMO_DIR / "osm.passenger.rush1p5x.rou.xml",
    "2x":   SUMO_DIR / "osm.passenger.rush2x.rou.xml",
    "2p5x": SUMO_DIR / "osm.passenger.rush2p5x.rou.xml",
    "3x":   SUMO_DIR / "osm.passenger.rush3x.rou.xml",
}
DENSITY_KEYS = list(ROUTE_FILES.keys())

V2_MODEL = Path(__file__).parent / "models" / "dqn_target_tls_v2_seed0.zip"
DR_MODEL_OUT = Path(__file__).parent / "models" / "dqn_domain_random_s0.zip"
RESULTS_DIR = Path(__file__).parent / "results"
RESULTS_DIR.mkdir(exist_ok=True)
TRAIN_LOG = RESULTS_DIR / "domain_random_train_log.csv"
EVAL_CSV = RESULTS_DIR / "domain_random_eval.csv"

TARGET_TLS = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
SIM_SECONDS = 3600
DELTA_TIME = 5
TRAIN_STEPS = 200_000
SEED = 0


# ---------------------------------------------------------------------------
# Domain-randomization wrapper
# ---------------------------------------------------------------------------

class DomainRandomWrapper(gym.Wrapper):
    """Randomly picks a density level before each episode."""

    def __init__(self, env: SumoEnvironment, route_files: dict, seed: int = 0):
        super().__init__(env)
        self._route_files = route_files
        self._density_keys = list(route_files.keys())
        self._rng = random.Random(seed)
        self._episode_density: str = self._density_keys[0]
        self._density_counts: dict = {k: 0 for k in self._density_keys}

    def reset(self, **kwargs):
        # Pick density BEFORE reset so _start_simulation reads the new route
        self._episode_density = self._rng.choice(self._density_keys)
        self._density_counts[self._episode_density] += 1
        self.env._route = str(self._route_files[self._episode_density])
        return self.env.reset(**kwargs)

    def step(self, action):
        return self.env.step(action)


# ---------------------------------------------------------------------------
# Environment factory
# ---------------------------------------------------------------------------

def make_train_env(seed: int = SEED) -> DomainRandomWrapper:
    base_env = SumoEnvironment(
        net_file=str(NET_FILE),
        route_file=str(ROUTE_FILES["1x"]),   # placeholder; overwritten in reset()
        use_gui=False,
        num_seconds=SIM_SECONDS,
        delta_time=DELTA_TIME,
        single_agent=True,
        fixed_ts=False,
        sumo_warnings=False,
        add_system_info=True,
        add_per_agent_info=False,
        sumo_seed=seed,
        reward_fn="pressure",
        min_green=10,
    )
    base_env.ts_ids = [TARGET_TLS]
    base_env.observations = {TARGET_TLS: None}
    base_env.rewards = {TARGET_TLS: None}

    # SB3 expects a single-agent gym env; sumo-rl wraps itself
    wrapped = gym.wrappers.FlattenObservation(base_env) if False else base_env
    return DomainRandomWrapper(wrapped, ROUTE_FILES, seed=seed)


def make_eval_env(route_key: str) -> SumoEnvironment:
    env = SumoEnvironment(
        net_file=str(NET_FILE),
        route_file=str(ROUTE_FILES[route_key]),
        use_gui=False,
        num_seconds=SIM_SECONDS,
        delta_time=DELTA_TIME,
        single_agent=True,
        fixed_ts=False,
        sumo_warnings=False,
        add_system_info=True,
        add_per_agent_info=False,
        sumo_seed=42,
        reward_fn="pressure",
        min_green=10,
    )
    env.ts_ids = [TARGET_TLS]
    env.observations = {TARGET_TLS: None}
    env.rewards = {TARGET_TLS: None}
    return env


def make_actuated_env(route_key: str) -> SumoEnvironment:
    env = SumoEnvironment(
        net_file=str(NET_FILE),
        route_file=str(ROUTE_FILES[route_key]),
        use_gui=False,
        num_seconds=SIM_SECONDS,
        delta_time=DELTA_TIME,
        single_agent=True,
        fixed_ts=True,
        sumo_warnings=False,
        add_system_info=True,
        add_per_agent_info=False,
        sumo_seed=42,
    )
    env.ts_ids = [TARGET_TLS]
    env.observations = {TARGET_TLS: None}
    env.rewards = {TARGET_TLS: None}
    return env


# ---------------------------------------------------------------------------
# Training callback
# ---------------------------------------------------------------------------

class EpisodeLogger(BaseCallback):
    def __init__(self):
        super().__init__()
        self._ep_reward = 0.0
        self._ep_steps = 0
        self._episodes: list = []

    def _on_step(self) -> bool:
        self._ep_reward += float(self.locals["rewards"][0])
        self._ep_steps += 1
        if self.locals["dones"][0]:
            self._episodes.append({
                "episode": len(self._episodes) + 1,
                "timestep": self.num_timesteps,
                "ep_reward": round(self._ep_reward, 2),
                "ep_steps": self._ep_steps,
            })
            if len(self._episodes) % 20 == 0:
                last20 = self._episodes[-20:]
                mean_r = np.mean([e["ep_reward"] for e in last20])
                print(f"  ep {len(self._episodes):4d} | "
                      f"t={self.num_timesteps:7d} | "
                      f"last-20 mean reward={mean_r:8.1f}")
            self._ep_reward = 0.0
            self._ep_steps = 0
        return True

    def save_log(self, path: Path):
        pd.DataFrame(self._episodes).to_csv(path, index=False)


# ---------------------------------------------------------------------------
# Eval
# ---------------------------------------------------------------------------

def _tripinfo_path(label: str) -> Path:
    return RESULTS_DIR / f"tripinfo_dr_{label}.xml"


def count_trips(label: str) -> int:
    path = _tripinfo_path(label)
    if not path.exists():
        return -1
    return len(ET.parse(path).findall("tripinfo"))


def run_eval(model: DQN, route_key: str, mode: str) -> dict:
    label = f"{route_key}_{mode}"
    tripinfo = str(_tripinfo_path(label))

    if mode == "dqn":
        env = make_eval_env(route_key)
    else:
        env = make_actuated_env(route_key)

    # Inject tripinfo output via additional_sumo_cmd isn't available after init;
    # patch _start_simulation sumo_cmd by monkey-patching additional_sumo_cmd
    env.additional_sumo_cmd = f"--tripinfo-output {tripinfo}"

    obs, _ = env.reset()
    ts = env.traffic_signals[TARGET_TLS]

    waits, queues, speeds = [], [], []
    done = False
    while not done:
        if mode == "dqn":
            action, _ = model.predict(obs, deterministic=True)
            obs, _, term, trunc, info = env.step(int(action))
        else:
            obs, _, term, trunc, info = env.step(action=None)
        waits.append(info.get("system_mean_waiting_time", 0.0))
        queues.append(ts.get_total_queued())
        speeds.append(ts.get_average_speed())
        done = term or trunc
    env.close()

    trips = count_trips(label)
    n_veh = {"1x": 844, "2x": 1688, "3x": 2532}

    return {
        "density": route_key,
        "mode": mode,
        "n_vehicles": n_veh.get(route_key, "?"),
        "mean_wait_s": round(float(np.mean(waits)), 2),
        "max_wait_s": round(float(np.max(waits)), 2),
        "mean_queue": round(float(np.mean(queues)), 2),
        "mean_speed_norm": round(float(np.mean(speeds)), 3),
        "trips_completed": trips,
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    print("=" * 65)
    print("DOMAIN RANDOMIZATION TRAINING")
    print(f"  Warm-start : {V2_MODEL.name}")
    print(f"  Timesteps  : {TRAIN_STEPS:,}")
    print(f"  Seed       : {SEED}")
    print(f"  Densities  : {DENSITY_KEYS}")
    print("=" * 65)

    # 1. Build training env
    print("\n[1/3] Building training environment ...")
    train_env = make_train_env(SEED)

    # 2. Load v2 model, swap env
    print("[2/3] Loading v2 warm-start weights ...")
    model = DQN.load(str(V2_MODEL), env=train_env)
    model.set_env(train_env)
    # Keep same hyperparams as v2; SB3 DQN.load preserves policy net weights
    model.learning_rate = 1e-4
    model.batch_size = 32
    model.exploration_fraction = 0.1
    model.exploration_final_eps = 0.05

    # 3. Train
    print(f"[3/3] Training for {TRAIN_STEPS:,} timesteps ...\n")
    cb = EpisodeLogger()
    model.learn(total_timesteps=TRAIN_STEPS, callback=cb, reset_num_timesteps=True)

    model.save(str(DR_MODEL_OUT))
    cb.save_log(TRAIN_LOG)
    print(f"\n  Model saved : {DR_MODEL_OUT}")
    print(f"  Train log   : {TRAIN_LOG}")

    # Density distribution during training
    dr_wrapper = train_env   # is the DomainRandomWrapper
    print("\n  Episode density distribution during training:")
    for k, cnt in dr_wrapper._density_counts.items():
        print(f"    {k}: {cnt} episodes")

    train_env.close()

    # 4. Eval
    print("\n" + "=" * 65)
    print("EVALUATION  (deterministic, no training)")
    print("=" * 65)

    eval_densities = ["1x", "2x", "3x"]
    rows = []
    for dk in eval_densities:
        for mode in ["actuated", "dqn"]:
            print(f"  running {dk} | {mode} ...")
            r = run_eval(model, dk, mode)
            rows.append(r)
            print(f"    mean_wait={r['mean_wait_s']}s  max={r['max_wait_s']}s  "
                  f"queue={r['mean_queue']}  speed={r['mean_speed_norm']}  trips={r['trips_completed']}")

    df = pd.DataFrame(rows)
    df.to_csv(EVAL_CSV, index=False)

    # 5. Print table + criteria check
    print("\n" + "=" * 65)
    print("RESULTS vs SUCCESS CRITERIA")
    print("=" * 65)

    # Reference values from rush_hour_test.csv (v2 normal/2x baseline)
    REF = {
        "1x":  {"mean_wait_s": 4.69, "mean_queue": 0.06,  "mean_speed_norm": 0.762},
        "2x":  {"mean_wait_s": 5.12, "mean_queue": 0.28,  "mean_speed_norm": 0.637},
    }

    print(f"\n{'Density':<8} {'Mode':<10} {'mean_wait':>10} {'max_wait':>10} "
          f"{'queue':>7} {'speed':>7} {'trips':>7}")
    print("-" * 65)
    for _, row in df.iterrows():
        print(f"{row['density']:<8} {row['mode']:<10} "
              f"{row['mean_wait_s']:>9.2f}s "
              f"{row['max_wait_s']:>9.2f}s "
              f"{row['mean_queue']:>7.2f} "
              f"{row['mean_speed_norm']:>7.3f} "
              f"{row['trips_completed']:>7}")

    dqn_rows = {r["density"]: r for r in rows if r["mode"] == "dqn"}

    print("\n--- SUCCESS CRITERIA ---")

    # Criterion 1
    mw_3x = dqn_rows["3x"]["mean_wait_s"]
    c1 = mw_3x < 20.0
    print(f"[{'PASS' if c1 else 'FAIL'}] 3x mean_wait < 20s : {mw_3x}s (threshold 20s)")

    # Criterion 2
    trips_3x = dqn_rows["3x"]["trips_completed"]
    c2 = trips_3x > 2200   # "belirgin yüksek" from 1992 baseline, toward 2400
    print(f"[{'PASS' if c2 else 'FAIL'}] 3x trips > 2200  : {trips_3x} (baseline 1992, target ~2400)")

    # Criterion 3a: 1x not worse
    mw_1x = dqn_rows["1x"]["mean_wait_s"]
    ref_mw_1x = REF["1x"]["mean_wait_s"]
    c3a = mw_1x <= ref_mw_1x * 1.15   # 15% tolerance
    print(f"[{'PASS' if c3a else 'FAIL'}] 1x mean_wait not worse: {mw_1x}s "
          f"(ref {ref_mw_1x}s, tolerance ×1.15 = {ref_mw_1x*1.15:.2f}s)")

    # Criterion 3b: 2x not worse
    mw_2x = dqn_rows["2x"]["mean_wait_s"]
    ref_mw_2x = REF["2x"]["mean_wait_s"]
    c3b = mw_2x <= ref_mw_2x * 1.15
    print(f"[{'PASS' if c3b else 'FAIL'}] 2x mean_wait not worse: {mw_2x}s "
          f"(ref {ref_mw_2x}s, tolerance ×1.15 = {ref_mw_2x*1.15:.2f}s)")

    overall = all([c1, c2, c3a, c3b])
    print(f"\nOVERALL: {'ALL CRITERIA MET' if overall else 'CRITERIA NOT MET'}")
    print(f"  CSV: {EVAL_CSV}")


if __name__ == "__main__":
    main()

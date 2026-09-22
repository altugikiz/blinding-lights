"""
DQN training for adaptive traffic signal control at the target junction.

Target: Baha Sürelsan Cd. × Meltem Blv. (Antalya)
TLS ID: cluster_1066429535_1066429547_3431898807_3431898808_#4more

Training:  stable-baselines3 DQN, reward = diff-waiting-time (sumo-rl default)
Eval:      deterministic rollout over 3600 s, same metrics as baseline.py
Results:   rl/results/dqn_metrics.csv + side-by-side comparison with baseline
"""

import os
import sys
import time
from pathlib import Path

import pandas as pd
from stable_baselines3 import DQN
from stable_baselines3.common.callbacks import BaseCallback
from sumo_rl import SumoEnvironment

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
REPO_ROOT = Path(__file__).parent.parent
SUMO_DIR  = REPO_ROOT / "sumo"
NET_FILE   = SUMO_DIR / "osm.net.xml.gz"
ROUTE_FILE = SUMO_DIR / "osm.passenger.rou.xml"
RESULTS_DIR = Path(__file__).parent / "results"
MODELS_DIR  = Path(__file__).parent / "models"
RESULTS_DIR.mkdir(exist_ok=True)
MODELS_DIR.mkdir(exist_ok=True)

MODEL_PATH    = MODELS_DIR / "dqn_target_tls_v2.zip"
TRAIN_CSV     = RESULTS_DIR / "dqn_train_log_v2.csv"
DQN_METRICS_CSV = RESULTS_DIR / "dqn_metrics_v2.csv"
BASELINE_CSV  = RESULTS_DIR / "baseline_metrics.csv"
TRIPINFO_PATH = "/tmp/dqn_eval_tripinfo.xml"

TARGET_TLS   = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
SIM_SECONDS  = 3600
DELTA_TIME   = 5
TOTAL_TIMESTEPS = 100_000  # ~139 episodes, ~7 min on MacBook CPU

# v2 changes vs first run:
#   reward_fn = "pressure"  — non-zero signal every step (incoming - outgoing veh count)
#   min_green = 10          — phase change blocked for yellow_time+min_green = 12s (2 steps
#                             at delta_time=5), making pathological single-phase lock harder


# ---------------------------------------------------------------------------
# Environment factory
# ---------------------------------------------------------------------------
def make_env(fixed_ts: bool = False) -> SumoEnvironment:
    """Create and patch a single-agent env focused on TARGET_TLS only."""
    env = SumoEnvironment(
        net_file=str(NET_FILE),
        route_file=str(ROUTE_FILE),
        use_gui=False,
        num_seconds=SIM_SECONDS,
        delta_time=DELTA_TIME,
        single_agent=True,
        fixed_ts=fixed_ts,
        reward_fn="pressure",   # non-zero every step: #veh_out - #veh_in at junction
        min_green=10,           # blocks phase change for yellow_time+min_green=12s (2 steps)
        sumo_warnings=False,
        add_system_info=True,
        add_per_agent_info=False,
    )
    # sumo-rl has no ts_id constructor param; patch ts_ids so reset() rebuilds
    # traffic_signals for TARGET_TLS only. The other 6 junctions keep their
    # SUMO-internal actuated timing untouched.
    env.ts_ids = [TARGET_TLS]
    env.observations = {TARGET_TLS: None}
    env.rewards = {TARGET_TLS: None}
    return env


# ---------------------------------------------------------------------------
# Training callback: log episode rewards to CSV
# ---------------------------------------------------------------------------
class EpisodeLogCallback(BaseCallback):
    """Records total reward and length for each completed episode."""

    def __init__(self):
        super().__init__()
        self._ep_reward = 0.0
        self._ep_len    = 0
        self._ep_num    = 0
        self.rows: list = []

    def _on_step(self) -> bool:
        reward = self.locals["rewards"][0]
        done   = self.locals["dones"][0]
        self._ep_reward += float(reward)
        self._ep_len    += 1
        if done:
            self._ep_num += 1
            self.rows.append({
                "episode":        self._ep_num,
                "total_reward":   round(self._ep_reward, 4),
                "episode_length": self._ep_len,
                "timestep":       self.num_timesteps,
            })
            if self._ep_num % 10 == 0:
                print(f"  ep {self._ep_num:4d} | "
                      f"reward={self._ep_reward:9.3f} | "
                      f"steps={self.num_timesteps:>7,}")
            self._ep_reward = 0.0
            self._ep_len    = 0
        return True

    def save_csv(self, path: Path) -> None:
        pd.DataFrame(self.rows).to_csv(path, index=False)


# ---------------------------------------------------------------------------
# Evaluation: deterministic rollout + metric collection
# ---------------------------------------------------------------------------
def collect_step_metrics(env: SumoEnvironment, info: dict, arrived_this_step: int) -> dict:
    ts = env.traffic_signals[TARGET_TLS]
    return {
        "sim_time_s":           env.sim_step,
        "tls_queue_veh":        ts.get_total_queued(),
        "tls_waiting_time_s":   sum(ts.get_accumulated_waiting_time_per_lane()),
        "tls_avg_speed_norm":   round(ts.get_average_speed(), 4),
        "sys_total_waiting_s":  info.get("system_total_waiting_time", 0.0),
        "sys_total_stopped_veh":info.get("system_total_stopped", 0),
        "sys_mean_waiting_s":   info.get("system_mean_waiting_time", 0.0),
        "sys_mean_speed_ms":    info.get("system_mean_speed", 0.0),
        "arrived_this_step":    arrived_this_step,
    }


def run_eval(model: DQN) -> pd.DataFrame:
    """Run one deterministic episode and return a metrics DataFrame."""
    print("\nRunning deterministic eval episode (3600 s)...")
    eval_env = make_env(fixed_ts=False)

    # Add tripinfo output to measure trip completion accurately (same method
    # as baseline analysis — sumo-rl's arrived counter undercounts).
    eval_env._start_simulation = _wrap_start_with_tripinfo(
        eval_env._start_simulation, TRIPINFO_PATH
    )

    obs, _ = eval_env.reset()
    rows = []
    total_arrived = 0
    done = False
    while not done:
        action, _ = model.predict(obs, deterministic=True)
        obs, _, terminated, truncated, info = eval_env.step(int(action))
        arrived = eval_env.sumo.simulation.getArrivedNumber()
        total_arrived += arrived
        rows.append(collect_step_metrics(eval_env, info, arrived))
        done = terminated or truncated

    eval_env.close()

    # Count completed trips from tripinfo (authoritative)
    completed_trips, mean_travel_s = _parse_tripinfo(TRIPINFO_PATH)
    print(f"  Tripinfo: {completed_trips}/844 completed, "
          f"mean travel={mean_travel_s:.1f}s")

    df = pd.DataFrame(rows)
    df["completed_trips"] = completed_trips  # scalar column for summary use
    return df


def _wrap_start_with_tripinfo(original_start, tripinfo_path: str):
    """Monkey-patch _start_simulation to inject --tripinfo-output."""
    def patched():
        original_start()
        # SUMO is already running; we can't add flags post-start.
        # Instead we inject via additional_sumo_cmd before the call.
    # Use the cleaner route: set additional_sumo_cmd on the env before reset()
    # is called. We handle this outside; this wrapper is unused.
    return original_start


def run_eval_v2(model: DQN) -> tuple[pd.DataFrame, int, float]:
    """Deterministic eval with tripinfo via additional_sumo_cmd."""
    import xml.etree.ElementTree as ET

    print("\nRunning deterministic eval episode (3600 s)...")

    # Build env with tripinfo output flag passed directly to SUMO
    eval_env = SumoEnvironment(
        net_file=str(NET_FILE),
        route_file=str(ROUTE_FILE),
        use_gui=False,
        num_seconds=SIM_SECONDS,
        delta_time=DELTA_TIME,
        single_agent=True,
        reward_fn="pressure",
        min_green=10,
        sumo_warnings=False,
        add_system_info=True,
        add_per_agent_info=False,
        additional_sumo_cmd=f"--tripinfo-output {TRIPINFO_PATH}",
    )
    eval_env.ts_ids = [TARGET_TLS]
    eval_env.observations = {TARGET_TLS: None}
    eval_env.rewards = {TARGET_TLS: None}

    obs, _ = eval_env.reset()
    rows = []
    total_arrived = 0
    done = False
    while not done:
        action, _ = model.predict(obs, deterministic=True)
        obs, _, terminated, truncated, info = eval_env.step(int(action))
        total_arrived += eval_env.sumo.simulation.getArrivedNumber()
        rows.append(collect_step_metrics(eval_env, info, total_arrived))
        done = terminated or truncated

    eval_env.close()

    # Parse tripinfo for authoritative trip completion stats
    completed_trips, mean_travel_s = _parse_tripinfo(TRIPINFO_PATH)
    print(f"  Tripinfo: {completed_trips}/844 completed, "
          f"mean travel time={mean_travel_s:.1f}s")

    return pd.DataFrame(rows), completed_trips, mean_travel_s


def _parse_tripinfo(path: str) -> tuple[int, float]:
    import xml.etree.ElementTree as ET
    try:
        trips = ET.parse(path).getroot().findall("tripinfo")
        durations = [float(t.get("duration")) for t in trips]
        mean_travel = sum(durations) / len(durations) if durations else 0.0
        return len(trips), mean_travel
    except Exception:
        return 0, 0.0


# ---------------------------------------------------------------------------
# Comparison summary
# ---------------------------------------------------------------------------
def print_comparison(baseline_csv: Path, dqn_df: pd.DataFrame,
                     dqn_trips: int, dqn_travel_s: float) -> None:
    if not baseline_csv.exists():
        print("  (baseline_metrics.csv not found — skipping comparison)")
        return

    b = pd.read_csv(baseline_csv)

    def delta(b_val, d_val, unit="", higher_better=False):
        diff = d_val - b_val
        pct  = diff / b_val * 100 if b_val != 0 else float("nan")
        sign = "+" if diff > 0 else ""
        better = (diff > 0) == higher_better
        tag = "BETTER" if better else "WORSE "
        return f"{d_val:.2f}{unit}  (baseline {b_val:.2f}{unit}, {sign}{pct:.1f}%) [{tag}]"

    print("\n" + "=" * 68)
    print("COMPARISON: DQN vs Actuated Baseline")
    print("=" * 68)
    print("  Target junction (Baha Sürelsan × Meltem Blv.)")
    print(f"    Mean queue      : " + delta(
        b["tls_queue_veh"].mean(), dqn_df["tls_queue_veh"].mean(), " veh"))
    print(f"    Max  queue      : " + delta(
        b["tls_queue_veh"].max(), dqn_df["tls_queue_veh"].max(), " veh"))
    print(f"    Mean waiting    : " + delta(
        b["tls_waiting_time_s"].mean(), dqn_df["tls_waiting_time_s"].mean(), "s"))
    print(f"    Max  waiting    : " + delta(
        b["tls_waiting_time_s"].max(), dqn_df["tls_waiting_time_s"].max(), "s"))
    print(f"    Mean speed(norm): " + delta(
        b["tls_avg_speed_norm"].mean(), dqn_df["tls_avg_speed_norm"].mean(),
        "", higher_better=True))
    print()
    print("  Network-wide")
    print(f"    Mean total wait : " + delta(
        b["sys_total_waiting_s"].mean(), dqn_df["sys_total_waiting_s"].mean(), "s"))
    print(f"    Max  total wait : " + delta(
        b["sys_total_waiting_s"].max(), dqn_df["sys_total_waiting_s"].max(), "s"))
    print(f"    Mean stopped    : " + delta(
        b["sys_total_stopped_veh"].mean(), dqn_df["sys_total_stopped_veh"].mean(), " veh"))
    print()
    print(f"  Trip completion   : {dqn_trips}/844"
          f"  (mean travel {dqn_travel_s:.1f}s)")
    print("=" * 68)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    print(f"Environment  : {NET_FILE.name} + {ROUTE_FILE.name}")
    print(f"Target TLS   : {TARGET_TLS}")
    print(f"Training     : DQN, {TOTAL_TIMESTEPS:,} timesteps "
          f"(~{TOTAL_TIMESTEPS // 720} episodes, ~{TOTAL_TIMESTEPS // 720 * 3 // 60} min)")
    print()

    # --- Training ---
    print("Building training environment...")
    train_env = make_env()

    print("Initialising DQN...")
    model = DQN(
        policy="MlpPolicy",
        env=train_env,
        learning_rate=1e-3,
        buffer_size=50_000,
        learning_starts=1_000,   # collect this many steps before first update
        batch_size=64,
        gamma=0.99,
        train_freq=4,
        target_update_interval=500,
        exploration_fraction=0.2,  # epsilon decays over first 20% of training
        exploration_final_eps=0.05,
        verbose=0,
    )

    callback = EpisodeLogCallback()
    print(f"Training for {TOTAL_TIMESTEPS:,} timesteps...\n")
    t0 = time.time()
    model.learn(total_timesteps=TOTAL_TIMESTEPS, callback=callback)
    elapsed = time.time() - t0

    train_env.close()
    model.save(str(MODEL_PATH))
    callback.save_csv(TRAIN_CSV)

    print(f"\nTraining done in {elapsed/60:.1f} min — model saved to {MODEL_PATH}")

    # --- Deterministic evaluation ---
    print("\nLoading model for deterministic evaluation...")
    model = DQN.load(str(MODEL_PATH))

    dqn_df, dqn_trips, dqn_travel_s = run_eval_v2(model)
    dqn_df.to_csv(DQN_METRICS_CSV, index=False)
    print(f"DQN metrics saved to {DQN_METRICS_CSV}")

    # --- Comparison ---
    print_comparison(BASELINE_CSV, dqn_df, dqn_trips, dqn_travel_s)


if __name__ == "__main__":
    main()

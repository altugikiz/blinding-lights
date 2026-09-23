"""
Shared helpers for DQN training and evaluation scripts.
All v2 settings: pressure reward, min_green=10, delta_time=5.
"""

import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd
from stable_baselines3 import DQN
from stable_baselines3.common.callbacks import BaseCallback
from sumo_rl import SumoEnvironment

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
REPO_ROOT   = Path(__file__).parent.parent
NET_FILE    = REPO_ROOT / "sumo" / "osm.net.xml.gz"
ROUTE_FILE  = REPO_ROOT / "sumo" / "osm.passenger.rou.xml"
RESULTS_DIR = Path(__file__).parent / "results"
MODELS_DIR  = Path(__file__).parent / "models"
RESULTS_DIR.mkdir(exist_ok=True)
MODELS_DIR.mkdir(exist_ok=True)

TARGET_TLS  = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
SIM_SECONDS = 3600
DELTA_TIME  = 5


# ---------------------------------------------------------------------------
# Environment factory (v2 settings)
# ---------------------------------------------------------------------------
def make_env(fixed_ts: bool = False,
             tripinfo_path: str | None = None) -> SumoEnvironment:
    """Single-agent env restricted to TARGET_TLS with v2 reward/min_green."""
    extra = f"--tripinfo-output {tripinfo_path}" if tripinfo_path else None
    env = SumoEnvironment(
        net_file=str(NET_FILE),
        route_file=str(ROUTE_FILE),
        use_gui=False,
        num_seconds=SIM_SECONDS,
        delta_time=DELTA_TIME,
        single_agent=True,
        fixed_ts=fixed_ts,
        reward_fn="pressure",
        min_green=10,
        sumo_warnings=False,
        add_system_info=True,
        add_per_agent_info=False,
        additional_sumo_cmd=extra,
    )
    # Restrict to TARGET_TLS; other 6 junctions keep SUMO actuated timing.
    env.ts_ids = [TARGET_TLS]
    env.observations = {TARGET_TLS: None}
    env.rewards      = {TARGET_TLS: None}
    return env


# ---------------------------------------------------------------------------
# DQN factory (identical hyperparams across all experiments)
# ---------------------------------------------------------------------------
def make_dqn(env: SumoEnvironment, seed: int = 0) -> DQN:
    return DQN(
        policy="MlpPolicy",
        env=env,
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


# ---------------------------------------------------------------------------
# Training callback
# ---------------------------------------------------------------------------
class EpisodeLogCallback(BaseCallback):
    """Logs total reward and length for every completed episode."""

    def __init__(self):
        super().__init__()
        self._ep_reward = 0.0
        self._ep_len    = 0
        self._ep_num    = 0
        self.rows: list = []

    def _on_step(self) -> bool:
        self._ep_reward += float(self.locals["rewards"][0])
        self._ep_len    += 1
        if self.locals["dones"][0]:
            self._ep_num += 1
            self.rows.append({
                "episode":        self._ep_num,
                "total_reward":   round(self._ep_reward, 4),
                "episode_length": self._ep_len,
                "timestep":       self.num_timesteps,
            })
            if self._ep_num % 20 == 0:
                print(f"  ep {self._ep_num:4d} | "
                      f"reward={self._ep_reward:9.2f} | "
                      f"steps={self.num_timesteps:>8,}")
            self._ep_reward = 0.0
            self._ep_len    = 0
        return True

    def save_csv(self, path: Path) -> None:
        pd.DataFrame(self.rows).to_csv(path, index=False)


# ---------------------------------------------------------------------------
# Evaluation helpers
# ---------------------------------------------------------------------------
def _collect_step(env: SumoEnvironment, info: dict) -> dict:
    ts = env.traffic_signals[TARGET_TLS]
    return {
        "sim_time_s":            env.sim_step,
        "tls_queue_veh":         ts.get_total_queued(),
        "tls_waiting_time_s":    sum(ts.get_accumulated_waiting_time_per_lane()),
        "tls_avg_speed_norm":    round(ts.get_average_speed(), 4),
        "sys_total_waiting_s":   info.get("system_total_waiting_time", 0.0),
        "sys_total_stopped_veh": info.get("system_total_stopped", 0),
        "sys_mean_speed_ms":     info.get("system_mean_speed", 0.0),
    }


def _parse_tripinfo(path: str) -> tuple[int, float]:
    try:
        trips     = ET.parse(path).getroot().findall("tripinfo")
        durations = [float(t.get("duration")) for t in trips]
        return len(trips), (sum(durations) / len(durations) if durations else 0.0)
    except Exception:
        return 0, 0.0


def run_eval(model: DQN,
             tripinfo_path: str = "/tmp/dqn_eval_tripinfo.xml",
             label: str = "") -> dict:
    """
    One deterministic 3600 s episode.
    Returns a summary dict plus the raw per-step DataFrame under key 'df'.
    """
    tag = f" [{label}]" if label else ""
    print(f"  Deterministic eval{tag}...")
    eval_env = make_env(tripinfo_path=tripinfo_path)
    obs, _ = eval_env.reset()

    rows, done = [], False
    while not done:
        action, _ = model.predict(obs, deterministic=True)
        obs, _, term, trunc, info = eval_env.step(int(action))
        rows.append(_collect_step(eval_env, info))
        done = term or trunc

    # Collect phase distribution from final episode
    phase_counts = {i: 0 for i in range(
        eval_env.traffic_signals[TARGET_TLS].num_green_phases)}
    eval_env.close()

    # Re-run briefly just for phase distribution (cheapest approach: re-predict
    # on a fresh env and record requested actions — no full 3600 s needed).
    phase_env = make_env()
    obs2, _ = phase_env.reset()
    actions = []
    done2 = False
    while not done2:
        a, _ = model.predict(obs2, deterministic=True)
        obs2, _, t2, tr2, _ = phase_env.step(int(a))
        actions.append(int(a))
        done2 = t2 or tr2
    phase_env.close()

    from collections import Counter
    cnt = Counter(actions)
    total_steps = len(actions)
    phase_pct = {f"phase_{k}_pct": round(v / total_steps * 100, 1)
                 for k, v in sorted(cnt.items())}

    completed, mean_travel = _parse_tripinfo(tripinfo_path)
    df = pd.DataFrame(rows)

    summary = {
        "tls_mean_queue":    round(df["tls_queue_veh"].mean(), 3),
        "tls_max_queue":     int(df["tls_queue_veh"].max()),
        "tls_mean_waiting_s": round(df["tls_waiting_time_s"].mean(), 2),
        "tls_max_waiting_s":  round(df["tls_waiting_time_s"].max(), 2),
        "tls_mean_speed":    round(df["tls_avg_speed_norm"].mean(), 4),
        "sys_mean_waiting_s": round(df["sys_total_waiting_s"].mean(), 2),
        "completed_trips":   completed,
        "mean_travel_s":     round(mean_travel, 1),
        **phase_pct,
        "df": df,
    }
    print(f"    queue {summary['tls_mean_queue']:.2f} veh | "
          f"wait {summary['tls_mean_waiting_s']:.1f}s | "
          f"trips {completed}/844 | "
          f"phases " + " / ".join(
              f"F{k}={v:.0f}%" for k, v in sorted(cnt.items(),
              key=lambda x: -x[1])[:3]))
    return summary

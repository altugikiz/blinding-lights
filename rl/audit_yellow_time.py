"""
Yellow-time fairness audit.

Measures actual TLS phase-transition behaviour for three controller types:
  dqn      — DQN model via sumo-rl (yellow_time=2, delta_time=5, min_green=10)
  actuated  — SUMO's built-in actuated controller (fixed_ts=True in sumo-rl)
  fixed     — SUMO's native fixed-time program  (fixed_ts=True, use_gui=False)

Route densities: 1x (osm.passenger.rou.xml) and 3x (osm.passenger.rush3x.rou.xml)
Seeds: 42, 43, 44 (sumo_seed parameter)
Duration: 3600 s

Metrics collected per run:
  phase_switches_per_hour     — number of green→yellow transitions
  total_yellow_s              — total seconds in any yellow state
  mean_green_s / min_green_s  — green phase durations (per-link)
  yellow_pct                  — total_yellow_s / 3600 * 100
"""

import os, sys, csv, types
from pathlib import Path
from collections import defaultdict
import numpy as np

sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
from stable_baselines3 import DQN
from sumo_rl import SumoEnvironment

REPO_ROOT    = Path(__file__).parent.parent
NET_FILE     = str(REPO_ROOT / "sumo" / "osm.net.xml.gz")
PASS_ROUTE   = str(REPO_ROOT / "sumo" / "osm.passenger.rou.xml")
RUSH3X_ROUTE = str(REPO_ROOT / "sumo" / "osm.passenger.rush3x.rou.xml")
MODELS_DIR   = Path(__file__).parent / "models"
RESULTS_DIR  = Path(__file__).parent / "results"
RESULTS_DIR.mkdir(exist_ok=True)

MODEL_PATH = MODELS_DIR / "dqn_domain_random_s1.zip"
TARGET_TLS = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
SIM_SECONDS = 3600
SEEDS       = [42, 43, 44]

DENSITY_ROUTES = {
    "1x": PASS_ROUTE,
    "3x": RUSH3X_ROUTE,
}


# ---------------------------------------------------------------------------

def _build_env(route_file: str, num_seconds: int, fixed_ts: bool,
               sumo_seed: int) -> SumoEnvironment:
    env = SumoEnvironment(
        net_file=NET_FILE,
        route_file=route_file,
        use_gui=False, num_seconds=num_seconds, delta_time=5,
        single_agent=True, fixed_ts=fixed_ts, reward_fn="pressure",
        min_green=10, sumo_warnings=False,
        add_system_info=True, add_per_agent_info=False,
        sumo_seed=sumo_seed,
    )
    env.ts_ids = [TARGET_TLS]
    env.observations = {TARGET_TLS: None}
    env.rewards = {TARGET_TLS: None}
    return env


def _measure_run(route_file: str, fixed_ts: bool, sumo_seed: int,
                 model=None) -> dict:
    """
    Run 3600 s and collect TLS-state samples every simulation second.
    Returns dict with aggregate metrics.
    """
    states_by_second = {}

    env = _build_env(route_file, num_seconds=SIM_SECONDS, fixed_ts=fixed_ts,
                     sumo_seed=sumo_seed)

    orig_step = env._sumo_step.__func__

    def patched_step(self):
        orig_step(self)
        t = int(self.sumo.simulation.getTime())
        states_by_second[t] = self.sumo.trafficlight.getRedYellowGreenState(TARGET_TLS)

    env._sumo_step = types.MethodType(patched_step, env)

    obs, _ = env.reset()

    done = False
    while not done:
        if fixed_ts or model is None:
            action = 0  # ignored by sumo-rl when fixed_ts=True
        else:
            action, _ = model.predict(obs, deterministic=True)
            action = int(action)
        obs, _, term, trunc, _ = env.step(action)
        done = term or trunc

    env.close()

    # ---- process sampled states ----
    times = sorted(states_by_second)
    if not times:
        return {}

    n_links = len(states_by_second[times[0]])

    # Per-second classification: each second is 'green', 'yellow', or 'red'
    second_class = {}
    for t in times:
        s = states_by_second[t]
        sl = s.lower()
        if "y" in sl:
            second_class[t] = "yellow"
        elif "g" in sl:
            second_class[t] = "green"
        else:
            second_class[t] = "red"

    total_yellow = sum(1 for c in second_class.values() if c == "yellow")

    # Count transitions: green → yellow  (proxy for phase switches)
    switches = 0
    for i in range(1, len(times)):
        t0, t1 = times[i - 1], times[i]
        if t1 - t0 == 1:
            if second_class[t0] == "green" and second_class[t1] == "yellow":
                switches += 1

    # Continuous yellow-phase durations (per full consecutive window)
    yellow_durations = []
    in_yellow = False
    yellow_start = None
    for t in times:
        if second_class[t] == "yellow" and not in_yellow:
            in_yellow = True
            yellow_start = t
        elif second_class[t] != "yellow" and in_yellow:
            yellow_durations.append(t - yellow_start)
            in_yellow = False
    if in_yellow and yellow_start is not None:
        yellow_durations.append(times[-1] - yellow_start)

    # Continuous green-phase durations
    green_durations = []
    in_green = False
    green_start = None
    for t in times:
        if second_class[t] == "green" and not in_green:
            in_green = True
            green_start = t
        elif second_class[t] != "green" and in_green:
            green_durations.append(t - green_start)
            in_green = False
    if in_green and green_start is not None:
        green_durations.append(times[-1] - green_start)

    actual_seconds = len(times)
    yellow_pct = total_yellow / max(1, actual_seconds) * 100

    return {
        "actual_sim_s":          actual_seconds,
        "phase_switches":        switches,
        "phase_switches_per_h":  round(switches / max(1, actual_seconds) * 3600),
        "total_yellow_s":        total_yellow,
        "yellow_pct":            round(yellow_pct, 2),
        "yellow_dur_mean":       round(float(np.mean(yellow_durations)), 2) if yellow_durations else 0,
        "yellow_dur_max":        max(yellow_durations) if yellow_durations else 0,
        "green_dur_mean":        round(float(np.mean(green_durations)), 2) if green_durations else 0,
        "green_dur_min":         min(green_durations) if green_durations else 0,
        "green_dur_max":         max(green_durations) if green_durations else 0,
        "n_yellow_phases":       len(yellow_durations),
    }


# ---------------------------------------------------------------------------

def main():
    model = DQN.load(str(MODEL_PATH))
    print(f"Model loaded: {MODEL_PATH.name}")

    rows = []

    for density, route_file in DENSITY_ROUTES.items():
        for ctrl, fixed_ts, use_model in [
            ("dqn",      False, True),
            ("actuated", True,  False),
        ]:
            for seed in SEEDS:
                tag = f"{ctrl}/{density}/seed{seed}"
                print(f"  Running {tag}...")
                m = model if use_model else None
                metrics = _measure_run(route_file, fixed_ts=fixed_ts,
                                       sumo_seed=seed, model=m)
                if not metrics:
                    print(f"    WARNING: no data collected for {tag}")
                    continue
                row = {"controller": ctrl, "density": density, "seed": seed}
                row.update(metrics)
                rows.append(row)
                print(f"    switches/h={row['phase_switches_per_h']:4d}  "
                      f"yellow%={row['yellow_pct']:5.2f}%  "
                      f"yellow_dur_mean={row['yellow_dur_mean']:.1f}s  "
                      f"green_dur_mean={row['green_dur_mean']:.0f}s")

    # ---- aggregate table ----
    print("\n" + "=" * 76)
    print("YELLOW-TIME FAIRNESS AUDIT  —  dqn_domain_random_s1")
    print("=" * 76)

    header = f"{'Ctrl':<10} {'Density':<7} {'Switches/h':>11} {'Yellow%':>8} "
    header += f"{'yDur_mean':>10} {'yDur_max':>9} {'gDur_mean':>10} {'gDur_min':>9}"
    print(header)
    print("-" * 76)

    for ctrl in ["dqn", "actuated"]:
        for density in ["1x", "3x"]:
            subset = [r for r in rows if r["controller"] == ctrl and r["density"] == density]
            if not subset:
                continue
            sw_mean = np.mean([r["phase_switches_per_h"] for r in subset])
            yp_mean = np.mean([r["yellow_pct"] for r in subset])
            yd_mean = np.mean([r["yellow_dur_mean"] for r in subset])
            yd_max  = np.mean([r["yellow_dur_max"] for r in subset])
            gd_mean = np.mean([r["green_dur_mean"] for r in subset])
            gd_min  = np.mean([r["green_dur_min"] for r in subset])
            print(f"{ctrl:<10} {density:<7} {sw_mean:>11.0f} {yp_mean:>8.2f}% "
                  f"{yd_mean:>9.1f}s {yd_max:>8.1f}s {gd_mean:>9.1f}s {gd_min:>8.1f}s")

    # ---- CSV ----
    csv_path = RESULTS_DIR / "yellow_time_audit.csv"
    if rows:
        with open(csv_path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
    print(f"\nCSV: {csv_path}  ({len(rows)} rows)")


if __name__ == "__main__":
    main()

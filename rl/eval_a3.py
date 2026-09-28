"""
A3 — 10-seed comparison: DQN(y3) vs actuated(y3+skip).

Loads existing seeds 42-46 from equal_yellow_eval.csv, runs 5 new seeds
(47-51) for only the two controllers of interest, then reports:
  - per-seed values
  - mean ± std per controller per density
  - paired difference with 95% CI
  - paired t-test and Wilcoxon p-values
"""

import os, sys, types, tempfile, csv, xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np
from scipy import stats as spstats

sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
from stable_baselines3 import DQN
from sumo_rl import SumoEnvironment

REPO_ROOT   = Path(__file__).parent.parent
NET_FILE    = str(REPO_ROOT / "sumo" / "osm.net.xml.gz")
ADD_Y3      = str(REPO_ROOT / "sumo" / "tls_actuated_y3.add.xml")
ADD_Y3S     = str(REPO_ROOT / "sumo" / "tls_actuated_y3_skip.add.xml")
PASS_ROUTE  = str(REPO_ROOT / "sumo" / "osm.passenger.rou.xml")
PASS_3X     = str(REPO_ROOT / "sumo" / "osm.passenger.rush3x.rou.xml")
PASS_2X     = str(REPO_ROOT / "sumo" / "osm.passenger.rush2x.rou.xml")
MODEL_PATH  = str(Path(__file__).parent / "models" / "dqn_domain_random_s1.zip")
CSV_PATH    = Path(__file__).parent / "results" / "equal_yellow_eval.csv"
TARGET_TLS  = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
SIM_SECONDS = 3600

DENSITY_ROUTES = {"1x": PASS_ROUTE, "2x": PASS_2X, "3x": PASS_3X}

CONTROLLERS = {
    "dqn_y3":     {"fixed_ts": False, "yellow_time": 3, "add_file": None},
    "act_y3skip": {"fixed_ts": True,  "yellow_time": 3, "add_file": ADD_Y3S},
}

NEW_SEEDS = [47, 48, 49, 50, 51]
ALL_SEEDS = list(range(42, 52))


def _build_env(route_file, fixed_ts, yellow_time, sumo_seed, trip_file, add_file=None):
    extra = f"--tripinfo-output {trip_file}"
    if add_file:
        extra += f" --additional-files {add_file}"
    env = SumoEnvironment(
        net_file=NET_FILE, route_file=route_file,
        use_gui=False, num_seconds=SIM_SECONDS, delta_time=5,
        single_agent=True, fixed_ts=fixed_ts, reward_fn="pressure",
        min_green=10, sumo_warnings=False,
        add_system_info=True, add_per_agent_info=False,
        sumo_seed=sumo_seed, yellow_time=yellow_time,
        additional_sumo_cmd=extra,
    )
    env.ts_ids = [TARGET_TLS]
    env.observations = {TARGET_TLS: None}
    env.rewards = {TARGET_TLS: None}
    return env


def run_one(ctrl_cfg, route_file, sumo_seed, model):
    with tempfile.NamedTemporaryFile(suffix=".xml", delete=False) as tf:
        trip_file = tf.name

    env = _build_env(
        route_file,
        ctrl_cfg["fixed_ts"],
        ctrl_cfg["yellow_time"],
        sumo_seed,
        trip_file,
        ctrl_cfg["add_file"],
    )
    obs, _ = env.reset()
    done = False
    while not done:
        if ctrl_cfg["fixed_ts"] or model is None:
            action = 0
        else:
            action, _ = model.predict(obs, deterministic=True)
            action = int(action)
        obs, _, term, trunc, _ = env.step(action)
        done = term or trunc
    env.close()

    waits = []
    try:
        tree = ET.parse(trip_file)
        for trip in tree.getroot().iter("tripinfo"):
            try:
                waits.append(float(trip.attrib["waitingTime"]))
            except (KeyError, ValueError):
                pass
    except Exception:
        pass
    try:
        os.unlink(trip_file)
    except OSError:
        pass

    return round(float(np.mean(waits)) if waits else float("nan"), 3)


def load_existing():
    """Return {(ctrl_csv_name, density, seed): mean_wait_s}."""
    data = {}
    # act_y3s and act_y3skip are the same controller (different naming in older vs newer runs)
    ctrl_map = {"dqn_y3": "dqn_y3", "act_y3skip": "act_y3skip", "act_y3s": "act_y3skip"}
    if not CSV_PATH.exists():
        return data
    with open(CSV_PATH) as f:
        reader = csv.DictReader(f)
        for row in reader:
            ctrl = row["ctrl"]
            if ctrl in ctrl_map:
                key = (ctrl_map[ctrl], row["density"], int(row["seed"]))
                try:
                    val = float(row["mean_wait_s"])
                    data[key] = val
                except (ValueError, KeyError):
                    pass
    return data


def main():
    model = DQN.load(MODEL_PATH) if Path(MODEL_PATH).exists() else None
    if model is None:
        print(f"ERROR: model not found at {MODEL_PATH}")
        sys.exit(1)

    existing = load_existing()
    print(f"Loaded {len(existing)} existing rows from CSV for dqn_y3/act_y3skip")

    new_rows = {}
    for seed in NEW_SEEDS:
        for density, route in DENSITY_ROUTES.items():
            for ctrl, cfg in CONTROLLERS.items():
                key = (ctrl, density, seed)
                if key in existing:
                    continue
                m = model if not cfg["fixed_ts"] else None
                print(f"  {ctrl}/{density}/seed{seed}...", end=" ", flush=True)
                val = run_one(cfg, route, seed, m)
                new_rows[key] = val
                print(f"{val:.2f}s")

    # Combine
    all_data = {**existing, **new_rows}

    print("\n" + "=" * 72)
    print("A3  —  DQN(y3) vs act(y3+skip): 10 seeds 42-51, tripinfo waitingTime")
    print("=" * 72)

    for density in ["1x", "2x", "3x"]:
        dqn_vals = [all_data.get(("dqn_y3",    density, s)) for s in ALL_SEEDS]
        act_vals = [all_data.get(("act_y3skip", density, s)) for s in ALL_SEEDS]
        dqn_ok = [v for v in dqn_vals if v is not None and not np.isnan(v)]
        act_ok = [v for v in act_vals if v is not None and not np.isnan(v)]

        print(f"\n  Density {density}:")
        print(f"  {'seed':<6} {'DQN(y3)':>10} {'act(y3+skip)':>14} {'diff':>8}")
        for i, seed in enumerate(ALL_SEEDS):
            d = dqn_vals[i]
            a = act_vals[i]
            diff = (d - a) if (d is not None and a is not None) else float("nan")
            ds = f"{d:.2f}" if d is not None else "N/A"
            as_ = f"{a:.2f}" if a is not None else "N/A"
            di = f"{diff:+.2f}" if not np.isnan(diff) else "N/A"
            print(f"  {seed:<6} {ds:>10} {as_:>14} {di:>8}")

        if len(dqn_ok) >= 2 and len(act_ok) >= 2:
            n = min(len(dqn_ok), len(act_ok))
            dqn_a = np.array(dqn_ok[:n])
            act_a = np.array(act_ok[:n])
            diffs = dqn_a - act_a
            mean_d = np.mean(diffs)
            se = np.std(diffs, ddof=1) / np.sqrt(n)
            ci_lo, ci_hi = mean_d - 1.96 * se, mean_d + 1.96 * se
            t_stat, t_p = spstats.ttest_rel(dqn_a, act_a)
            w_stat, w_p = spstats.wilcoxon(diffs) if n >= 10 else (float("nan"), float("nan"))
            print(f"\n  DQN(y3):     mean={np.mean(dqn_a):.2f} ± {np.std(dqn_a, ddof=1):.2f}s")
            print(f"  act(y3+skip): mean={np.mean(act_a):.2f} ± {np.std(act_a, ddof=1):.2f}s")
            print(f"  diff (DQN−act): {mean_d:+.2f}s  95% CI [{ci_lo:+.2f}, {ci_hi:+.2f}]")
            print(f"  t-test p={t_p:.4f}  Wilcoxon p={w_p:.4f}  (n={n})")

    # Save new rows to CSV
    if new_rows:
        append_to_csv(new_rows)
        print(f"\nAppended {len(new_rows)} new rows to {CSV_PATH}")


def append_to_csv(new_rows):
    """Append new run rows to the existing CSV."""
    fieldnames = ["ctrl", "density", "seed", "program_id",
                  "mean_wait_s", "mean_timeloss_s", "throughput",
                  "yellow_pct", "switches_per_h", "yellow_dur_mean"]
    program_map = {"dqn_y3": "online", "act_y3skip": "y3s"}
    if not CSV_PATH.exists():
        return
    with open(CSV_PATH, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        for (ctrl, density, seed), val in sorted(new_rows.items()):
            writer.writerow({
                "ctrl": ctrl, "density": density, "seed": seed,
                "program_id": program_map.get(ctrl, ""),
                "mean_wait_s": val, "mean_timeloss_s": "",
                "throughput": "", "yellow_pct": "", "switches_per_h": "",
                "yellow_dur_mean": "",
            })


if __name__ == "__main__":
    main()

"""
C2 — Re-run A3 with junction control delay (C1) as primary metric.

Three controllers: DQN(y3), act(y3), act(y3+skip)
Densities: 1x / 2x / 3x
Seeds: 42–51  (10 seeds)

Reports per-seed junction control delay (cars), paired t-test and Wilcoxon:
  - DQN(y3) vs act(y3+skip)   [primary comparison]
  - DQN(y3) vs act(y3)        [additional context]

Secondary columns (tripinfo waitingTime, junction-step tls_waiting_time) are
also collected and printed for reference.
"""

import os, sys, types, tempfile, csv, xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np
from scipy import stats as spstats

sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
from stable_baselines3 import DQN
from sumo_rl import SumoEnvironment

from junction_control_delay import JunctionControlDelayTracker

REPO_ROOT   = Path(__file__).parent.parent
NET_FILE    = str(REPO_ROOT / "sumo" / "osm.net.xml.gz")
ADD_Y3      = str(REPO_ROOT / "sumo" / "tls_actuated_y3.add.xml")
ADD_Y3S     = str(REPO_ROOT / "sumo" / "tls_actuated_y3_skip.add.xml")
PASS_ROUTE  = str(REPO_ROOT / "sumo" / "osm.passenger.rou.xml")
PASS_2X     = str(REPO_ROOT / "sumo" / "osm.passenger.rush2x.rou.xml")
PASS_3X     = str(REPO_ROOT / "sumo" / "osm.passenger.rush3x.rou.xml")
MODEL_PATH  = str(Path(__file__).parent / "models" / "dqn_domain_random_s1.zip")
CSV_OUT     = Path(__file__).parent / "results" / "c2_junction_control_delay.csv"
TARGET_TLS  = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
SIM_SECONDS = 3600

DENSITY_ROUTES = {"1x": PASS_ROUTE, "2x": PASS_2X, "3x": PASS_3X}

CONTROLLERS = {
    "dqn_y3":    {"fixed_ts": False, "yellow_time": 3, "add_file": None},
    "act_y3":    {"fixed_ts": True,  "yellow_time": 3, "add_file": ADD_Y3},
    "act_y3skip":{"fixed_ts": True,  "yellow_time": 3, "add_file": ADD_Y3S},
}

ALL_SEEDS = list(range(42, 52))


def _build_env(cfg, route_file, sumo_seed, trip_file):
    extra = f"--tripinfo-output {trip_file}"
    if cfg["add_file"]:
        extra += f" --additional-files {cfg['add_file']}"
    env = SumoEnvironment(
        net_file=NET_FILE, route_file=route_file,
        use_gui=False, num_seconds=SIM_SECONDS, delta_time=5,
        single_agent=True, fixed_ts=cfg["fixed_ts"], reward_fn="pressure",
        min_green=10, sumo_warnings=False,
        add_system_info=True, add_per_agent_info=False,
        sumo_seed=sumo_seed, yellow_time=cfg["yellow_time"],
        additional_sumo_cmd=extra,
    )
    env.ts_ids = [TARGET_TLS]
    env.observations = {TARGET_TLS: None}
    env.rewards = {TARGET_TLS: None}
    return env


def run_one(ctrl, cfg, route_file, sumo_seed, model) -> dict:
    with tempfile.NamedTemporaryFile(suffix=".xml", delete=False) as tf:
        trip_file = tf.name

    env = _build_env(cfg, route_file, sumo_seed, trip_file)

    tracker = None
    jct_step_waits = []

    orig = env._sumo_step.__func__

    def patched_step(self):
        orig(self)
        t = float(self.sumo.simulation.getTime())
        if tracker is not None:
            tracker.step(t)

    env._sumo_step = types.MethodType(patched_step, env)

    obs, _ = env.reset()
    tracker = JunctionControlDelayTracker(env.sumo)
    done = False
    while not done:
        if cfg["fixed_ts"] or model is None:
            action = 0
        else:
            action, _ = model.predict(obs, deterministic=True)
            action = int(action)
        obs, reward, term, trunc, info = env.step(action)
        # junction-step metric: sum of system waiting time per step
        jct_step_waits.append(float(info.get("system_mean_waiting_time", 0.0)))
        done = term or trunc
    env.close()

    # C1: junction control delay (primary)
    summary = tracker.summary()
    cars  = summary["cars"]
    trams = summary["trams"]

    # Secondary: tripinfo per-vehicle waitingTime
    trip_waits = []
    try:
        tree = ET.parse(trip_file)
        for trip in tree.getroot().iter("tripinfo"):
            try:
                trip_waits.append(float(trip.attrib["waitingTime"]))
            except (KeyError, ValueError):
                pass
    except Exception:
        pass
    try:
        os.unlink(trip_file)
    except OSError:
        pass

    return {
        "ctrl": ctrl, "seed": sumo_seed,
        # C1 primary
        "jcd_cars_mean":    cars["mean"],
        "jcd_cars_median":  cars["median"],
        "jcd_cars_p95":     cars["p95"],
        "jcd_cars_pct_stop":cars["pct_stopped"],
        "jcd_cars_n":       cars["n"],
        "jcd_trams_mean":   trams["mean"],
        "jcd_trams_n":      trams["n"],
        # secondary
        "tripinfo_wait_mean": round(float(np.mean(trip_waits)) if trip_waits else float("nan"), 3),
        "jct_step_mean":      round(float(np.mean(jct_step_waits)) if jct_step_waits else float("nan"), 3),
    }


def _ci_and_test(a: np.ndarray, b: np.ndarray):
    diffs = a - b
    n = len(diffs)
    mean_d = float(np.mean(diffs))
    se = float(np.std(diffs, ddof=1) / np.sqrt(n))
    ci_lo, ci_hi = mean_d - 1.96 * se, mean_d + 1.96 * se
    _, t_p = spstats.ttest_rel(a, b)
    if n >= 10:
        _, w_p = spstats.wilcoxon(diffs)
    else:
        w_p = float("nan")
    return mean_d, ci_lo, ci_hi, t_p, w_p


def main():
    model = DQN.load(MODEL_PATH) if Path(MODEL_PATH).exists() else None
    if model is None:
        print(f"ERROR: model not found: {MODEL_PATH}")
        sys.exit(1)

    # Check for existing CSV to avoid re-running
    existing: dict[tuple, dict] = {}
    if CSV_OUT.exists():
        with open(CSV_OUT) as f:
            for row in csv.DictReader(f):
                key = (row["ctrl"], row["density"], int(row["seed"]))
                existing[key] = row
        print(f"Loaded {len(existing)} existing rows from {CSV_OUT.name}")

    new_rows = {}
    for density, route in DENSITY_ROUTES.items():
        for ctrl, cfg in CONTROLLERS.items():
            for seed in ALL_SEEDS:
                key = (ctrl, density, seed)
                if key in existing:
                    continue
                m = model if not cfg["fixed_ts"] else None
                print(f"  {ctrl}/{density}/seed{seed}...", end=" ", flush=True)
                r = run_one(ctrl, cfg, route, seed, m)
                r["density"] = density
                new_rows[key] = r
                print(f"jcd_car={r['jcd_cars_mean']:.1f}s  "
                      f"trip={r['tripinfo_wait_mean']:.1f}s  "
                      f"jct_step={r['jct_step_mean']:.1f}s")

    # Merge
    all_data: dict[tuple, dict] = {}
    for key, row in existing.items():
        all_data[key] = {
            "ctrl": row["ctrl"], "density": row["density"], "seed": int(row["seed"]),
            "jcd_cars_mean": float(row["jcd_cars_mean"]),
            "jcd_cars_median": float(row.get("jcd_cars_median", "nan")),
            "jcd_cars_p95": float(row.get("jcd_cars_p95", "nan")),
            "jcd_cars_pct_stop": float(row.get("jcd_cars_pct_stop", "nan")),
            "jcd_cars_n": int(float(row.get("jcd_cars_n", 0))),
            "jcd_trams_mean": float(row.get("jcd_trams_mean", "nan")),
            "tripinfo_wait_mean": float(row.get("tripinfo_wait_mean", "nan")),
            "jct_step_mean": float(row.get("jct_step_mean", "nan")),
        }
    for key, r in new_rows.items():
        all_data[key] = r

    # Print results table
    print("\n" + "=" * 80)
    print("C2 — Junction Control Delay (cars) · 10 seeds · equal yellow (y3)")
    print("     Primary: mean jcd_cars (C1)  |  secondary: tripinfo · jct-step")
    print("=" * 80)

    for density in ["1x", "2x", "3x"]:
        dqn   = np.array([all_data.get(("dqn_y3",    density, s), {}).get("jcd_cars_mean", float("nan")) for s in ALL_SEEDS])
        act   = np.array([all_data.get(("act_y3",    density, s), {}).get("jcd_cars_mean", float("nan")) for s in ALL_SEEDS])
        actsk = np.array([all_data.get(("act_y3skip", density, s), {}).get("jcd_cars_mean", float("nan")) for s in ALL_SEEDS])

        print(f"\n  Density {density}:")
        print(f"  {'seed':<6} {'DQN(y3)':>10} {'act(y3)':>10} {'act(y3+sk)':>12} {'DQN-actsk':>11} {'DQN-act':>9}")
        for i, s in enumerate(ALL_SEEDS):
            d, a, ask = dqn[i], act[i], actsk[i]
            ds   = f"{d:.2f}" if not np.isnan(d) else "N/A"
            as_  = f"{a:.2f}" if not np.isnan(a) else "N/A"
            asks = f"{ask:.2f}" if not np.isnan(ask) else "N/A"
            diff1 = f"{d-ask:+.2f}" if not (np.isnan(d) or np.isnan(ask)) else "N/A"
            diff2 = f"{d-a:+.2f}"   if not (np.isnan(d) or np.isnan(a))   else "N/A"
            print(f"  {s:<6} {ds:>10} {as_:>10} {asks:>12} {diff1:>11} {diff2:>9}")

        ok_d   = dqn[~np.isnan(dqn)]
        ok_a   = act[~np.isnan(act)]
        ok_ask = actsk[~np.isnan(actsk)]

        print()
        for vals, label in [(ok_d, "DQN(y3)"), (ok_a, "act(y3)"), (ok_ask, "act(y3+skip)")]:
            if len(vals) >= 2:
                print(f"  {label:<14}: mean={np.mean(vals):.2f} ± {np.std(vals, ddof=1):.2f}s  (n={len(vals)})")

        # DQN vs act+skip
        n = min(len(ok_d), len(ok_ask))
        if n >= 2:
            md, lo, hi, tp, wp = _ci_and_test(ok_d[:n], ok_ask[:n])
            print(f"  DQN − act+skip: {md:+.2f}s  95%CI [{lo:+.2f}, {hi:+.2f}]  "
                  f"t-test p={tp:.4f}  Wilcoxon p={wp:.4f}")

        n2 = min(len(ok_d), len(ok_a))
        if n2 >= 2:
            md2, lo2, hi2, tp2, wp2 = _ci_and_test(ok_d[:n2], ok_a[:n2])
            print(f"  DQN − act(y3):  {md2:+.2f}s  95%CI [{lo2:+.2f}, {hi2:+.2f}]  "
                  f"t-test p={tp2:.4f}  Wilcoxon p={wp2:.4f}")

    # Secondary columns
    print("\n" + "-" * 80)
    print("  Secondary: tripinfo waitingTime and junction-step mean waiting time")
    print("-" * 80)
    for density in ["1x"]:
        print(f"\n  Density {density}:")
        for ctrl in ["dqn_y3", "act_y3", "act_y3skip"]:
            trip_vals = [all_data.get((ctrl, density, s), {}).get("tripinfo_wait_mean", float("nan")) for s in ALL_SEEDS]
            jct_vals  = [all_data.get((ctrl, density, s), {}).get("jct_step_mean", float("nan")) for s in ALL_SEEDS]
            ok_t = [v for v in trip_vals if not np.isnan(v)]
            ok_j = [v for v in jct_vals  if not np.isnan(v)]
            ts = f"{np.mean(ok_t):.2f}" if ok_t else "N/A"
            js = f"{np.mean(ok_j):.2f}" if ok_j else "N/A"
            print(f"  {ctrl:<14}: tripinfo={ts}s  jct-step={js}s")

    # Save new rows
    if new_rows:
        _write_csv(new_rows)
        print(f"\nSaved {len(new_rows)} rows → {CSV_OUT}")


def _write_csv(rows: dict):
    fieldnames = [
        "ctrl", "density", "seed",
        "jcd_cars_mean", "jcd_cars_median", "jcd_cars_p95", "jcd_cars_pct_stop",
        "jcd_cars_n", "jcd_trams_mean",
        "tripinfo_wait_mean", "jct_step_mean",
    ]
    write_header = not CSV_OUT.exists()
    with open(CSV_OUT, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        if write_header:
            w.writeheader()
        for r in sorted(rows.values(), key=lambda r: (r["ctrl"], r["density"], r["seed"])):
            w.writerow(r)


if __name__ == "__main__":
    main()

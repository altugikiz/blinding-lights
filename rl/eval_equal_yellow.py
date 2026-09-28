"""
Equal-yellow evaluation matrix.

Compares DQN (y2, y3) against actuated (native y6, y3, y3+skip) across
1x / 2x / 3x density, 5 seeds, 3600 s.

Metrics:
  tripinfo  — mean_wait_s, mean_timeloss_s, throughput (completed trips)
  tls       — yellow_pct, switches_per_h

Controllers:
  dqn_y2    — dqn_domain_random_s1, yellow_time=2  (trained default)
  dqn_y3    — same model, yellow_time=3  (OOD for yellow, same weights)
  act_y6    — SUMO actuated, native program '0', yellow=6 s
  act_y3    — SUMO actuated, tls_actuated_y3.add.xml, yellow=3 s
  act_y3s   — SUMO actuated, tls_actuated_y3_skip.add.xml, yellow=3 s + skip

Route files:
  1x  osm.passenger.rou.xml
  2x  osm.passenger.rush2x.rou.xml
  3x  osm.passenger.rush3x.rou.xml

Seeds: 42–46, 3600 s each.
"""

import os, sys, csv, types, tempfile, xml.etree.ElementTree as ET
from pathlib import Path
from collections import defaultdict
import numpy as np

sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
from stable_baselines3 import DQN
from sumo_rl import SumoEnvironment

REPO_ROOT   = Path(__file__).parent.parent
NET_FILE    = str(REPO_ROOT / "sumo" / "osm.net.xml.gz")
SUMO_DIR    = REPO_ROOT / "sumo"
MODELS_DIR  = Path(__file__).parent / "models"
RESULTS_DIR = Path(__file__).parent / "results"
RESULTS_DIR.mkdir(exist_ok=True)

MODEL_PATH = MODELS_DIR / "dqn_domain_random_s1.zip"
TARGET_TLS = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
SIM_SECONDS = 3600
SEEDS = [42, 43, 44, 45, 46]

ROUTE_FILES = {
    "1x": str(SUMO_DIR / "osm.passenger.rou.xml"),
    "2x": str(SUMO_DIR / "osm.passenger.rush2x.rou.xml"),
    "3x": str(SUMO_DIR / "osm.passenger.rush3x.rou.xml"),
}

ADD_FILES = {
    "act_y3":  str(SUMO_DIR / "tls_actuated_y3.add.xml"),
    "act_y3s": str(SUMO_DIR / "tls_actuated_y3_skip.add.xml"),
}

# Controller spec: (fixed_ts, yellow_time, add_file_key or None)
CONTROLLERS = {
    "dqn_y2":  (False, 2, None),
    "dqn_y3":  (False, 3, None),
    "act_y6":  (True,  2, None),   # yellow_time ignored for fixed_ts; native y6
    "act_y3":  (True,  2, "act_y3"),
    "act_y3s": (True,  2, "act_y3s"),
}


# ---------------------------------------------------------------------------

def _build_env(route_file: str, fixed_ts: bool, yellow_time: int,
               sumo_seed: int, trip_file: str,
               add_file: str | None = None) -> SumoEnvironment:
    extra = f"--tripinfo-output {trip_file}"
    if add_file:
        extra += f" --additional-files {add_file}"
    env = SumoEnvironment(
        net_file=NET_FILE,
        route_file=route_file,
        use_gui=False, num_seconds=SIM_SECONDS, delta_time=5,
        single_agent=True, fixed_ts=fixed_ts, reward_fn="pressure",
        min_green=10, sumo_warnings=False,
        add_system_info=True, add_per_agent_info=False,
        sumo_seed=sumo_seed,
        yellow_time=yellow_time,
        additional_sumo_cmd=extra,
    )
    env.ts_ids = [TARGET_TLS]
    env.observations = {TARGET_TLS: None}
    env.rewards = {TARGET_TLS: None}
    return env


def _parse_tripinfo(trip_file: str) -> dict:
    try:
        tree = ET.parse(trip_file)
    except Exception:
        return {"mean_wait_s": float("nan"), "mean_timeloss_s": float("nan"),
                "throughput": 0}
    waits, losses = [], []
    for trip in tree.getroot().iter("tripinfo"):
        try:
            waits.append(float(trip.attrib["waitingTime"]))
            losses.append(float(trip.attrib["timeLoss"]))
        except (KeyError, ValueError):
            pass
    return {
        "mean_wait_s":     round(float(np.mean(waits)),  2) if waits  else float("nan"),
        "mean_timeloss_s": round(float(np.mean(losses)), 2) if losses else float("nan"),
        "throughput":      len(waits),
    }


def run_one(ctrl_name: str, route_file: str, sumo_seed: int, model=None) -> dict:
    fixed_ts, yellow_time, add_key = CONTROLLERS[ctrl_name]
    add_file = ADD_FILES.get(add_key) if add_key else None

    states_ts: dict[int, str] = {}

    with tempfile.NamedTemporaryFile(suffix=".xml", delete=False) as tf:
        trip_file = tf.name

    env = _build_env(route_file, fixed_ts=fixed_ts, yellow_time=yellow_time,
                     sumo_seed=sumo_seed, trip_file=trip_file, add_file=add_file)

    orig = env._sumo_step.__func__

    def patch(self, _s=states_ts):
        orig(self)
        t = int(self.sumo.simulation.getTime())
        _s[t] = self.sumo.trafficlight.getRedYellowGreenState(TARGET_TLS)

    env._sumo_step = types.MethodType(patch, env)

    obs, _ = env.reset()

    # Verify program installed correctly (first step only)
    prog_id = None
    done = False
    steps = 0
    while not done:
        if fixed_ts or model is None:
            action = 0
        else:
            action, _ = model.predict(obs, deterministic=True)
            action = int(action)
        obs, _, term, trunc, _ = env.step(action)
        done = term or trunc
        if steps == 0:
            prog_id = env.sumo.trafficlight.getProgram(TARGET_TLS)
        steps += 1

    env.close()

    # TLS metrics
    times = sorted(states_ts)
    sc = {}
    for t in times:
        sl = states_ts[t].lower()
        sc[t] = "yellow" if "y" in sl else ("green" if "g" in sl else "red")

    total_y = sum(1 for c in sc.values() if c == "yellow")
    switches = 0
    for i in range(1, len(times)):
        t0, t1 = times[i-1], times[i]
        if t1 - t0 == 1 and sc[t0] == "green" and sc[t1] == "yellow":
            switches += 1
    actual_s = len(times)
    yellow_pct = total_y / max(1, actual_s) * 100
    sw_per_h = round(switches / max(1, actual_s) * 3600)

    # Yellow duration
    ydurs = []
    in_y, y0 = False, None
    for t in times:
        if sc[t] == "yellow" and not in_y:
            in_y, y0 = True, t
        elif sc[t] != "yellow" and in_y:
            ydurs.append(t - y0)
            in_y = False
    y_mean = round(float(np.mean(ydurs)), 1) if ydurs else 0.0

    trip_metrics = _parse_tripinfo(trip_file)
    try:
        os.unlink(trip_file)
    except OSError:
        pass

    return {
        "ctrl":             ctrl_name,
        "density":          None,        # filled by caller
        "seed":             sumo_seed,
        "program_id":       prog_id,
        "mean_wait_s":      trip_metrics["mean_wait_s"],
        "mean_timeloss_s":  trip_metrics["mean_timeloss_s"],
        "throughput":       trip_metrics["throughput"],
        "yellow_pct":       round(yellow_pct, 2),
        "switches_per_h":   sw_per_h,
        "yellow_dur_mean":  y_mean,
    }


# ---------------------------------------------------------------------------

def main():
    model = DQN.load(str(MODEL_PATH))
    print(f"Model: {MODEL_PATH.name}")

    # Quick verify: check XML files exist
    for k, p in ADD_FILES.items():
        if not Path(p).exists():
            raise FileNotFoundError(f"Missing: {p}")
    print("Additional files: OK\n")

    all_rows = []
    ctrls_list = list(CONTROLLERS.keys())
    densities  = list(ROUTE_FILES.keys())

    total_runs = len(ctrls_list) * len(densities) * len(SEEDS)
    run_n = 0

    for density in densities:
        route_file = ROUTE_FILES[density]
        for ctrl in ctrls_list:
            fixed_ts = CONTROLLERS[ctrl][0]
            for seed in SEEDS:
                run_n += 1
                tag = f"{ctrl}/{density}/s{seed}"
                print(f"  [{run_n}/{total_runs}] {tag} ...", end=" ", flush=True)
                m = None if fixed_ts else model
                row = run_one(ctrl, route_file, seed, model=m)
                row["density"] = density
                all_rows.append(row)
                print(f"wait={row['mean_wait_s']:.2f}s  loss={row['mean_timeloss_s']:.1f}s  "
                      f"trips={row['throughput']}  y%={row['yellow_pct']:.1f}  "
                      f"prog={row['program_id']}")

    # ---- tables ----
    print_tables(all_rows)

    # ---- CSV ----
    csv_path = RESULTS_DIR / "equal_yellow_eval.csv"
    if all_rows:
        cols = ["ctrl","density","seed","program_id","mean_wait_s","mean_timeloss_s",
                "throughput","yellow_pct","switches_per_h","yellow_dur_mean"]
        with open(csv_path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            for r in all_rows:
                w.writerow({c: r[c] for c in cols})
    print(f"\nCSV: {csv_path.name}  ({len(all_rows)} rows)")


def _mean(rows, key):
    vals = [r[key] for r in rows if r[key] == r[key]]  # NaN filter
    return float(np.mean(vals)) if vals else float("nan")


def print_tables(rows):
    ctrls    = list(CONTROLLERS.keys())
    densities = ["1x", "2x", "3x"]

    for density in densities:
        print(f"\n{'='*84}")
        print(f"DENSITY {density}  (mean over {len(SEEDS)} seeds)")
        print(f"{'='*84}")
        print(f"{'Ctrl':<10} {'wait_s':>7} {'loss_s':>7} {'trips':>6} "
              f"{'yellow%':>8} {'sw/h':>6} {'y_dur':>6}  {'prog'}")
        print("-" * 84)
        for ctrl in ctrls:
            subset = [r for r in rows if r["ctrl"] == ctrl and r["density"] == density]
            if not subset:
                continue
            wait  = _mean(subset, "mean_wait_s")
            loss  = _mean(subset, "mean_timeloss_s")
            trips = _mean(subset, "throughput")
            ypct  = _mean(subset, "yellow_pct")
            sw    = _mean(subset, "switches_per_h")
            ydur  = _mean(subset, "yellow_dur_mean")
            prog  = subset[0]["program_id"] or "?"
            print(f"{ctrl:<10} {wait:>7.2f} {loss:>7.1f} {trips:>6.0f} "
                  f"{ypct:>7.1f}% {sw:>6.0f} {ydur:>5.1f}s  {prog}")

        # DQN improvement over actuated variants
        dqn_ref = [r for r in rows if r["ctrl"] == "dqn_y3" and r["density"] == density]
        if dqn_ref:
            dqn_wait = _mean(dqn_ref, "mean_wait_s")
            print(f"\n  DQN(y3) vs actuated variants — % improvement in mean_wait:")
            for act_ctrl in ["act_y6", "act_y3", "act_y3s"]:
                act = [r for r in rows if r["ctrl"] == act_ctrl and r["density"] == density]
                if not act:
                    continue
                act_wait = _mean(act, "mean_wait_s")
                if act_wait > 0:
                    improvement = (act_wait - dqn_wait) / act_wait * 100
                    print(f"    DQN(y3) vs {act_ctrl:<8}: {improvement:+.1f}%  "
                          f"(dqn={dqn_wait:.2f}s  act={act_wait:.2f}s)")


if __name__ == "__main__":
    main()

"""
A1/A2 — Reconcile the -63% headline with the ~10% equal-yellow result.

Three separate factors can explain the gap:
  (1) Different metrics: junction-step accumulated wait (baseline.py) vs
      per-vehicle tripinfo waitingTime (equal_yellow_eval.py).
  (2) Different models: dqn_target_tls_v2_seed0 vs dqn_domain_random_s1.
  (3) Yellow-time confound: actuated 6s vs DQN 2s.

This script computes BOTH metrics for BOTH models at 1x density across
seeds 42-46, so all three factors can be cleanly separated.
"""

import os, sys, types, tempfile, xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np

sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
from stable_baselines3 import DQN
from sumo_rl import SumoEnvironment

REPO_ROOT    = Path(__file__).parent.parent
NET_FILE     = str(REPO_ROOT / "sumo" / "osm.net.xml.gz")
PASS_ROUTE   = str(REPO_ROOT / "sumo" / "osm.passenger.rou.xml")
MODELS_DIR   = Path(__file__).parent / "models"
TARGET_TLS   = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
SIM_SECONDS  = 3600
SEEDS        = [42, 43, 44, 45, 46]

MODELS = {
    "act_y6":         (True,  "dqn_domain_random_s1.zip", 2, None),   # model unused
    "dqn_y2_dr_s1":   (False, "dqn_domain_random_s1.zip", 2, None),
    "dqn_y2_v2_s0":   (False, "dqn_target_tls_v2_seed0.zip", 2, None),
}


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


def run_one(ctrl, fixed_ts, model, yellow_time, sumo_seed):
    with tempfile.NamedTemporaryFile(suffix=".xml", delete=False) as tf:
        trip_file = tf.name

    env = _build_env(PASS_ROUTE, fixed_ts, yellow_time, sumo_seed, trip_file)
    ts_wait_steps = []

    orig = env._sumo_step.__func__
    def patch(self, _s=ts_wait_steps):
        orig(self)
    env._sumo_step = types.MethodType(patch, env)

    obs, _ = env.reset()
    ts = env.traffic_signals[TARGET_TLS]
    done = False
    step = 0
    while not done:
        if fixed_ts or model is None:
            action = 0
        else:
            action, _ = model.predict(obs, deterministic=True)
            action = int(action)
        obs, _, term, trunc, _ = env.step(action)
        done = term or trunc
        # junction-step metric: sum of accumulated waiting times per lane
        lane_waits = ts.get_accumulated_waiting_time_per_lane()
        ts_wait_steps.append(sum(lane_waits))
        step += 1

    env.close()

    # Metric 1: junction-step (matches baseline.py)
    jct_mean = float(np.mean(ts_wait_steps)) if ts_wait_steps else float("nan")

    # Metric 2: tripinfo per-vehicle mean waitingTime (matches equal_yellow_eval.py)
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

    trip_mean = float(np.mean(waits)) if waits else float("nan")
    return {"ctrl": ctrl, "seed": sumo_seed, "jct_step_s": round(jct_mean, 2),
            "tripinfo_wait_s": round(trip_mean, 2), "n_vehicles": len(waits)}


def main():
    models_loaded = {}
    for ctrl, (fixed_ts, mname, yt, _) in MODELS.items():
        if not fixed_ts:
            mp = MODELS_DIR / mname
            if mp.exists():
                models_loaded[ctrl] = DQN.load(str(mp))
            else:
                print(f"WARNING: {mname} not found — skipping {ctrl}")
                models_loaded[ctrl] = None
        else:
            models_loaded[ctrl] = None

    rows = []
    for seed in SEEDS:
        for ctrl, (fixed_ts, mname, yt, _) in MODELS.items():
            m = models_loaded.get(ctrl)
            if not fixed_ts and m is None:
                continue
            print(f"  {ctrl}/seed{seed}...", end=" ", flush=True)
            r = run_one(ctrl, fixed_ts, m, yt, seed)
            rows.append(r)
            print(f"jct={r['jct_step_s']:.2f}s  trip={r['tripinfo_wait_s']:.2f}s")

    print("\n" + "=" * 70)
    print("METRIC RECONCILIATION  —  1x density, seeds 42-46")
    print("=" * 70)
    print(f"\n{'Controller':<18} {'jct_step (s)':>14} {'tripinfo_wait (s)':>18}")
    print("-" * 54)
    for ctrl in MODELS:
        subset = [r for r in rows if r["ctrl"] == ctrl]
        if not subset:
            continue
        jct_m = np.mean([r["jct_step_s"]   for r in subset])
        trp_m = np.mean([r["tripinfo_wait_s"] for r in subset])
        print(f"  {ctrl:<16} {jct_m:>14.2f} {trp_m:>18.2f}")

    # Compute % improvements
    print("\n  % improvement (DQN over actuated_y6, per metric):")
    act_jct = np.mean([r["jct_step_s"]   for r in rows if r["ctrl"] == "act_y6"])
    act_trp = np.mean([r["tripinfo_wait_s"] for r in rows if r["ctrl"] == "act_y6"])
    for ctrl in ["dqn_y2_dr_s1", "dqn_y2_v2_s0"]:
        subset = [r for r in rows if r["ctrl"] == ctrl]
        if not subset:
            continue
        dqn_jct = np.mean([r["jct_step_s"]   for r in subset])
        dqn_trp = np.mean([r["tripinfo_wait_s"] for r in subset])
        imp_jct = (act_jct - dqn_jct) / act_jct * 100
        imp_trp = (act_trp - dqn_trp) / act_trp * 100
        print(f"    {ctrl}: jct_step={imp_jct:+.1f}%  tripinfo={imp_trp:+.1f}%")

    print(f"\n  Reference -63%: DQN_v2_seed0 vs baseline actuated, jct_step metric")
    print(f"  RESULTS.md: baseline=39.51s  DQN=14.67s  (different seed/script)")


if __name__ == "__main__":
    main()

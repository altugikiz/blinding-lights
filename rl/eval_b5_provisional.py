"""
B5 — PROVISIONAL pipeline check: 3 controllers × 3 seeds × 3600s.

Route files: passenger + T3 tram (from osm_pt.rou.xml — 10-min headway,
not real timetable; PROVISIONAL).

Logs per-second observation entries for the two tram approach lanes.
Reports:
  - Tram vehicles: departed/arrived/teleported/collision counts
  - Per-tram tripinfo: waitingTime
  - "Tram + right turns" phase green share per controller
  - Per-second tram-lane density/queue from sumo-rl observation vector
"""

import os, sys, types, tempfile, xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np

sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
from stable_baselines3 import DQN
from sumo_rl import SumoEnvironment

REPO_ROOT   = Path(__file__).parent.parent
NET_FILE    = str(REPO_ROOT / "sumo" / "osm.net.xml.gz")
ADD_Y3      = str(REPO_ROOT / "sumo" / "tls_actuated_y3.add.xml")
ADD_Y3S     = str(REPO_ROOT / "sumo" / "tls_actuated_y3_skip.add.xml")
ADD_STOPS   = str(REPO_ROOT / "sumo" / "osm_stops.add.xml")
PASS_ROUTE  = str(REPO_ROOT / "sumo" / "osm.passenger.rou.xml")
TRAM_ROUTE  = str(REPO_ROOT / "sumo" / "osm_pt.rou.xml")  # PROVISIONAL 10-min headway
MODEL_PATH  = str(Path(__file__).parent / "models" / "dqn_domain_random_s1.zip")
TARGET_TLS  = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
SIM_SECS    = 3600
SEEDS       = [42, 43, 44]

TRAM_PHASE  = "GrrgGrrrrrGGrrgGrrrrG"
TRAM_LANES  = ["963340892#11_0", "963340891#3_0"]

# sumo-rl observation: [phase_one_hot(3), density_per_lane(9), queue_per_lane(9)] = 22 dims
# Controlled lanes (sorted): 336112873#4_0, 91763916#5_0, 91763916#5_1, 91763916#5_2,
#   963340892#11_0 (T3:0, idx 4), 91763930#2_0, 963338738#0_0, 963338738#0_1, 963340891#3_0 (T3:1, idx 8)
# density obs offset = 3 + lane_idx; queue obs offset = 3 + 9 + lane_idx
OBS_TRAM_DENSITY = [3 + 4, 3 + 8]   # density for T3:0 (lane idx 4) and T3:1 (lane idx 8)
OBS_TRAM_QUEUE   = [3 + 9 + 4, 3 + 9 + 8]  # queue for T3:0 and T3:1

CONTROLLERS = {
    "dqn_y3":    {"fixed_ts": False, "yellow_time": 3, "add_file": ADD_STOPS},
    "act_y3":    {"fixed_ts": True,  "yellow_time": 3, "add_file": f"{ADD_STOPS},{ADD_Y3}"},
    "act_y3skip":{"fixed_ts": True,  "yellow_time": 3, "add_file": f"{ADD_STOPS},{ADD_Y3S}"},
}


def _build_env(cfg, sumo_seed, trip_file):
    extra = f"--tripinfo-output {trip_file}"
    if cfg["add_file"]:
        extra += f" --additional-files {cfg['add_file']}"
    env = SumoEnvironment(
        net_file=NET_FILE,
        route_file=f"{PASS_ROUTE},{TRAM_ROUTE}",
        use_gui=False, num_seconds=SIM_SECS, delta_time=5,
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


def run_one(ctrl, cfg, sumo_seed, model):
    with tempfile.NamedTemporaryFile(suffix=".xml", delete=False) as tf:
        trip_file = tf.name

    env = _build_env(cfg, sumo_seed, trip_file)

    tls_states_by_s  = {}   # {second: tls_state}
    obs_by_s         = {}   # {second: obs_array}

    orig = env._sumo_step.__func__
    def patch(self):
        orig(self)
        t = int(self.sumo.simulation.getTime())
        st = self.sumo.trafficlight.getRedYellowGreenState(TARGET_TLS)
        tls_states_by_s[t] = st

    env._sumo_step = types.MethodType(patch, env)
    obs, _ = env.reset()
    done = False
    step = 0
    while not done:
        obs_by_s[step * 5] = obs  # delta_time=5
        if cfg["fixed_ts"] or model is None:
            action = 0
        else:
            action, _ = model.predict(obs, deterministic=True)
            action = int(action)
        obs, _, term, trunc, _ = env.step(action)
        done = term or trunc
        step += 1
    env.close()

    # Parse tripinfo
    tram_waits = []
    n_tram_depart = 0
    n_tram_arrive = 0
    n_tram_teleport = 0
    try:
        tree = ET.parse(trip_file)
        for trip in tree.getroot().iter("tripinfo"):
            vid = trip.attrib.get("id", "")
            if "tram" in trip.attrib.get("vType", "").lower() or "tram" in vid.lower() or "pt_" in vid:
                wt = float(trip.attrib.get("waitingTime", 0))
                tram_waits.append(wt)
                n_tram_arrive += 1
            n_tram_teleport += int(trip.attrib.get("rerouteNo", 0))
    except Exception as e:
        print(f"    tripinfo parse error: {e}")
    try:
        os.unlink(trip_file)
    except OSError:
        pass

    # Phase green share
    total_s = len(tls_states_by_s)
    tram_green_s = sum(1 for s in tls_states_by_s.values() if s == TRAM_PHASE)
    tram_green_pct = 100 * tram_green_s / total_s if total_s > 0 else 0

    # Per-second obs density/queue for tram lanes
    tram_density_10 = []
    tram_density_20 = []
    tram_queue_10   = []
    tram_queue_20   = []
    for t, o in sorted(obs_by_s.items()):
        try:
            tram_density_10.append(float(o[OBS_TRAM_DENSITY[0]]))
            tram_density_20.append(float(o[OBS_TRAM_DENSITY[1]]))
            tram_queue_10.append(float(o[OBS_TRAM_QUEUE[0]]))
            tram_queue_20.append(float(o[OBS_TRAM_QUEUE[1]]))
        except (IndexError, TypeError):
            pass

    return {
        "ctrl": ctrl, "seed": sumo_seed,
        "n_tram_arrive": n_tram_arrive,
        "n_tram_teleport": n_tram_teleport,
        "tram_wait_mean_s": round(np.mean(tram_waits), 2) if tram_waits else float("nan"),
        "tram_wait_max_s":  round(max(tram_waits), 2)    if tram_waits else float("nan"),
        "tram_green_pct":   round(tram_green_pct, 1),
        "density_t30_mean": round(np.mean(tram_density_10), 4) if tram_density_10 else float("nan"),
        "density_t31_mean": round(np.mean(tram_density_20), 4) if tram_density_20 else float("nan"),
        "queue_t30_mean":   round(np.mean(tram_queue_10), 4)   if tram_queue_10   else float("nan"),
        "queue_t31_mean":   round(np.mean(tram_queue_20), 4)   if tram_queue_20   else float("nan"),
    }


def main():
    print("*** B5 PROVISIONAL pipeline check — tram routes from osm_pt.rou.xml")
    print("    (10-min headway, NOT from real T3 timetable)")
    print("    Results are for pipeline verification only.\n")

    model = DQN.load(MODEL_PATH) if Path(MODEL_PATH).exists() else None
    if model is None:
        print(f"ERROR: model not found: {MODEL_PATH}")
        sys.exit(1)

    rows = []
    for seed in SEEDS:
        for ctrl, cfg in CONTROLLERS.items():
            m = model if not cfg["fixed_ts"] else None
            print(f"  {ctrl}/seed{seed}...", end=" ", flush=True)
            r = run_one(ctrl, cfg, seed, m)
            rows.append(r)
            print(f"trams_arrived={r['n_tram_arrive']}  "
                  f"tram_wait={r['tram_wait_mean_s']:.1f}s  "
                  f"tram_green={r['tram_green_pct']:.1f}%")

    print("\n" + "=" * 80)
    print("B5 PROVISIONAL SUMMARY — 3 seeds × 3 controllers")
    print("=" * 80)
    hdr = (f"{'Ctrl':<12} {'Seed':<6} {'Trams':>6} {'Wait(s)':>8} "
           f"{'MaxWait':>8} {'GreenPct':>9} "
           f"{'Dens T3:0':>10} {'Dens T3:1':>10} "
           f"{'Queue T3:0':>11} {'Queue T3:1':>11}")
    print(hdr)
    print("-" * 90)
    for r in rows:
        print(f"{r['ctrl']:<12} {r['seed']:<6} {r['n_tram_arrive']:>6} "
              f"{r['tram_wait_mean_s']:>8.1f} {r['tram_wait_max_s']:>8.1f} "
              f"{r['tram_green_pct']:>9.1f}% "
              f"{r['density_t30_mean']:>10.4f} {r['density_t31_mean']:>10.4f} "
              f"{r['queue_t30_mean']:>11.4f} {r['queue_t31_mean']:>11.4f}")

    print("\n  Tram lanes in observation vector:")
    print(f"    T3:0 (963340892#11_0): density obs idx={OBS_TRAM_DENSITY[0]}, queue idx={OBS_TRAM_QUEUE[0]}")
    print(f"    T3:1 (963340891#3_0):  density obs idx={OBS_TRAM_DENSITY[1]}, queue idx={OBS_TRAM_QUEUE[1]}")
    print(f"\n  *** PROVISIONAL — all tram numbers are pipeline check only ***")


if __name__ == "__main__":
    main()

"""
Verify that the SUMO + sumo-rl environment is correctly set up.
Checks: SUMO_HOME, traci import, and a short SumoEnvironment episode.
"""

import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).parent.parent
SUMO_DIR = REPO_ROOT / "sumo"
NET_FILE = SUMO_DIR / "osm.net.xml.gz"
ROUTE_FILE = SUMO_DIR / "osm.passenger.trips.xml"

# Target intersection: Baha Sürelsan Cd. × Meltem Blv.
TARGET_TLS = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"


def check_sumo_home():
    sumo_home = os.environ.get("SUMO_HOME")
    if not sumo_home:
        print("FAIL  SUMO_HOME is not set")
        sys.exit(1)
    if not Path(sumo_home).is_dir():
        print(f"FAIL  SUMO_HOME={sumo_home} does not exist")
        sys.exit(1)
    print(f"OK    SUMO_HOME = {sumo_home}")


def check_traci():
    try:
        import traci  # noqa: F401
        print("OK    traci imported successfully")
    except ImportError as e:
        print(f"FAIL  traci import error: {e}")
        sys.exit(1)


def check_sumolib():
    try:
        import sumolib
        net = sumolib.net.readNet(str(NET_FILE))
        tls_ids = [tl.getID() for tl in net.getTrafficLights()]
        print(f"OK    sumolib read network - {len(tls_ids)} traffic light(s) found")
        if TARGET_TLS in tls_ids:
            print(f"OK    Target TLS present: {TARGET_TLS}")
        else:
            print(f"WARN  Target TLS not found; available: {tls_ids}")
    except Exception as e:
        print(f"FAIL  sumolib error: {e}")
        sys.exit(1)


def check_scenario_files():
    for f in [NET_FILE, ROUTE_FILE]:
        if not f.exists():
            print(f"FAIL  Missing file: {f}")
            sys.exit(1)
    print(f"OK    Scenario files exist ({NET_FILE.name}, {ROUTE_FILE.name})")


def check_sumo_env():
    try:
        from sumo_rl import SumoEnvironment
    except ImportError as e:
        print(f"FAIL  sumo_rl import error: {e}")
        sys.exit(1)

    # SumoEnvironment.__init__ has no ts_ids filter parameter (25 params, none for TLS selection).
    # single_agent=True blindly uses ts_ids[0] from TraCI — which is NOT our target.
    # Fix: construct normally, then overwrite self.ts_ids before reset(). reset() rebuilds
    # traffic_signals from self.ts_ids, so only TARGET_TLS gets a TrafficSignal object.
    # _run_steps iterates self.ts_ids (now length 1), so the other 6 junctions keep their
    # SUMO-internal actuated timing untouched. single_agent=True then uses ts_ids[0] = TARGET_TLS.
    print("      Creating SumoEnvironment (no GUI, single agent, 600 s)...")
    try:
        env = SumoEnvironment(
            net_file=str(NET_FILE),
            route_file=str(ROUTE_FILE),
            use_gui=False,
            num_seconds=600,
            delta_time=5,
            single_agent=True,
            sumo_warnings=False,
        )
    except Exception as e:
        print(f"FAIL  SumoEnvironment creation error: {e}")
        sys.exit(1)

    print(f"      ts_ids[0] before patch: {env.ts_ids[0]}")
    if env.ts_ids[0] == TARGET_TLS:
        print("      (already correct - no patch needed)")
    else:
        # Restrict env to only the target TLS before the first reset()
        env.ts_ids = [TARGET_TLS]
        env.observations = {TARGET_TLS: None}
        env.rewards = {TARGET_TLS: None}
        print(f"      ts_ids patched -> [{TARGET_TLS}]")

    print("      Resetting environment...")
    try:
        obs, info = env.reset()
    except Exception as e:
        print(f"FAIL  env.reset() error: {e}")
        env.close()
        sys.exit(1)

    # Confirm traffic_signals was rebuilt for only our target
    managed = list(env.traffic_signals.keys())
    print(f"      traffic_signals after reset: {managed}")
    if managed != [TARGET_TLS]:
        print(f"FAIL  Expected only TARGET_TLS in traffic_signals, got: {managed}")
        env.close()
        sys.exit(1)

    print(f"      Observation shape: {obs.shape}")

    print("      Stepping environment (20 steps)...")
    nonzero_rewards = 0
    try:
        for step in range(20):
            action = env.action_space.sample()
            obs, reward, terminated, truncated, info = env.step(action)
            print(f"        step {step+1:2d}: reward={reward:7.4f}  "
                  f"system_waiting={info.get('system_total_waiting_time', 0):.1f}s")
            if reward != 0.0:
                nonzero_rewards += 1
            if terminated or truncated:
                print("        (episode ended)")
                break
    except Exception as e:
        print(f"FAIL  env.step() error: {e}")
        env.close()
        sys.exit(1)

    env.close()

    if nonzero_rewards > 0:
        print(f"OK    SumoEnvironment: non-zero reward seen {nonzero_rewards} time(s) - reward signal is live")
    else:
        print("WARN  All rewards were 0 - traffic may not have reached the junction in 600 s")
    print("OK    SumoEnvironment ran and closed successfully")


if __name__ == "__main__":
    print("=== blinding-lights environment verification ===\n")
    check_sumo_home()
    check_traci()
    check_sumolib()
    check_scenario_files()
    check_sumo_env()
    print("\nAll checks passed.")

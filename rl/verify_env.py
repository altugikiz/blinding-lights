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
        print(f"OK    sumolib read network — {len(tls_ids)} traffic light(s) found")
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

    print("      Creating SumoEnvironment (no GUI, single agent)...")
    try:
        env = SumoEnvironment(
            net_file=str(NET_FILE),
            route_file=str(ROUTE_FILE),
            use_gui=False,
            num_seconds=60,          # short episode for verification
            delta_time=5,
            single_agent=True,
            sumo_warnings=False,
        )
    except Exception as e:
        print(f"FAIL  SumoEnvironment creation error: {e}")
        sys.exit(1)

    print("      Resetting environment...")
    try:
        obs, info = env.reset()
    except Exception as e:
        print(f"FAIL  env.reset() error: {e}")
        env.close()
        sys.exit(1)

    print(f"      Observation shape: {obs.shape if hasattr(obs, 'shape') else type(obs)}")

    print("      Stepping environment (5 steps)...")
    try:
        for step in range(5):
            action = env.action_space.sample()
            obs, reward, terminated, truncated, info = env.step(action)
            print(f"        step {step+1}: reward={reward:.4f}, terminated={terminated}")
            if terminated or truncated:
                break
    except Exception as e:
        print(f"FAIL  env.step() error: {e}")
        env.close()
        sys.exit(1)

    env.close()
    print("OK    SumoEnvironment ran and closed successfully")


if __name__ == "__main__":
    print("=== blinding-lights environment verification ===\n")
    check_sumo_home()
    check_traci()
    check_sumolib()
    check_scenario_files()
    check_sumo_env()
    print("\nAll checks passed.")

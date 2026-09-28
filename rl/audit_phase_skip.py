"""
A4 — Per-hour serve/skip count for "Tram + right turns" phase under y3s.

Monitors the TLS state each simulation second. A cycle is classified as
"served" when the state GrrgGrrrrrGGrrgGrrrrG appears, and "skipped" when
it is bypassed via the skip-path yellow (rrrryyyyyyrrrrryyyyyr → directly
into GGggrrrrrrrGGggrrrrrr without GrrgGrrrrrGGrrgGrrrrG).

Also records per-second halting vehicle counts on the two tram approach
lanes and the right-turn vehicle links when the phase IS served.
"""

import os, sys, types
from pathlib import Path
import numpy as np

sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
from sumo_rl import SumoEnvironment

REPO_ROOT  = Path(__file__).parent.parent
NET_FILE   = str(REPO_ROOT / "sumo" / "osm.net.xml.gz")
ADD_Y3S    = str(REPO_ROOT / "sumo" / "tls_actuated_y3_skip.add.xml")
PASS_ROUTE = str(REPO_ROOT / "sumo" / "osm.passenger.rou.xml")
TARGET_TLS = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
SIM_SECS   = 3600
SEEDS      = [42, 43, 44]
DENSITIES  = {"1x": PASS_ROUTE}

TRAM_PHASE  = "GrrgGrrrrrGGrrgGrrrrG"
SKIP_YELLOW = "rrrryyyyyyrrrrryyyyyr"

# Tram approach lanes (link 10 = T3:0, link 20 = T3:1)
TRAM_LANES = ["963340892#11_0", "963340891#3_0"]


def run_one(route_file, sumo_seed):
    env = SumoEnvironment(
        net_file=NET_FILE, route_file=route_file,
        use_gui=False, num_seconds=SIM_SECS, delta_time=5,
        single_agent=True, fixed_ts=True, reward_fn="pressure",
        min_green=10, sumo_warnings=False,
        add_system_info=True, add_per_agent_info=False,
        sumo_seed=sumo_seed, yellow_time=3,
        additional_sumo_cmd=f"--additional-files {ADD_Y3S}",
    )
    env.ts_ids = [TARGET_TLS]
    env.observations = {TARGET_TLS: None}
    env.rewards = {TARGET_TLS: None}

    tls_states   = []
    tram_halting = {l: [] for l in TRAM_LANES}

    orig = env._sumo_step.__func__
    def patch(self):
        orig(self)
        st = self.sumo.trafficlight.getRedYellowGreenState(TARGET_TLS)
        tls_states.append(st)
        for lane in TRAM_LANES:
            try:
                h = self.sumo.lane.getLastStepHaltingNumber(lane)
            except Exception:
                h = 0
            tram_halting[lane].append(h)

    env._sumo_step = types.MethodType(patch, env)
    obs, _ = env.reset()
    done = False
    while not done:
        obs, _, term, trunc, _ = env.step(0)
        done = term or trunc
    env.close()

    return tls_states, tram_halting


def analyse(tls_states, tram_halting):
    # Detect serve/skip transitions:
    # A "cycle" starts when we leave the Meltem-through phase.
    # served:  next distinctive green = TRAM_PHASE
    # skipped: next distinctive state is SKIP_YELLOW (then Baha Surelsan)

    prev = None
    served_count = 0
    skipped_count = 0
    tram_halting_when_served = {l: [] for l in TRAM_LANES}

    i = 0
    n = len(tls_states)
    while i < n:
        st = tls_states[i]
        if st == TRAM_PHASE:
            served_count += 1
            for lane in TRAM_LANES:
                tram_halting_when_served[lane].append(tram_halting[lane][i])
        elif st == SKIP_YELLOW and prev != TRAM_PHASE:
            skipped_count += 1
        prev = st
        i += 1

    return served_count, skipped_count, tram_halting_when_served


def main():
    print("A4 — Tram+right-turns phase serve vs skip under act(y3+skip)\n")
    print(f"{'Density':<8} {'Seed':<6} {'Served/h':>10} {'Skipped/h':>11} "
          f"{'Skip%':>7} {'T3:0 halt (mean)':>18} {'T3:1 halt (mean)':>18}")
    print("-" * 82)

    all_served, all_skipped = [], []
    all_t30, all_t31 = [], []

    for density, route in DENSITIES.items():
        for seed in SEEDS:
            tls_states, tram_halting = run_one(route, seed)
            served, skipped, halt_served = analyse(tls_states, tram_halting)
            # served/skipped are counts per phase entry, not unique cycles.
            # Divide by hours (SIM_SECS / 3600) to get /h.
            h = SIM_SECS / 3600
            skip_pct = 100 * skipped / (served + skipped) if (served + skipped) > 0 else 0

            t30_mean = np.mean(halt_served[TRAM_LANES[0]]) if halt_served[TRAM_LANES[0]] else float("nan")
            t31_mean = np.mean(halt_served[TRAM_LANES[1]]) if halt_served[TRAM_LANES[1]] else float("nan")

            print(f"{density:<8} {seed:<6} {served/h:>10.1f} {skipped/h:>11.1f} "
                  f"{skip_pct:>7.1f}% {t30_mean:>18.2f} {t31_mean:>18.2f}")

            all_served.append(served)
            all_skipped.append(skipped)
            all_t30.extend(halt_served[TRAM_LANES[0]])
            all_t31.extend(halt_served[TRAM_LANES[1]])

    total = sum(all_served) + sum(all_skipped)
    if total > 0:
        h = SIM_SECS / 3600 * len(SEEDS) * len(DENSITIES)
        print("-" * 82)
        print(f"{'Mean':<15} {sum(all_served)/h:>10.1f} {sum(all_skipped)/h:>11.1f} "
              f"{100*sum(all_skipped)/total:>7.1f}% "
              f"{np.mean(all_t30) if all_t30 else float('nan'):>18.2f} "
              f"{np.mean(all_t31) if all_t31 else float('nan'):>18.2f}")
    print(f"\n  Tram lane IDs:")
    print(f"    T3:0 (Müze→Varsak) approach: {TRAM_LANES[0]}")
    print(f"    T3:1 (Varsak→Müze) approach: {TRAM_LANES[1]}")
    print(f"  Halt = halting vehicles (speed < 0.1 m/s)")
    print(f"  Tram NOT present in passenger-only routes (values ≈ 0 expected)")


if __name__ == "__main__":
    main()

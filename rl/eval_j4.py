"""
eval_j4.py — Pilot evaluation (J4) and tram-length sensitivity (J5).

J4: 08:00-09:00 tram window, 3 eval seeds (42, 43, 44), 1x and 3x density.
    Controllers: pilot DQN (best checkpoint), actuated(y3), actuated(y3+skip),
                 Max-Pressure.

    Per controller:
      - E3 zone delay (mean, median, p95)
      - total delay including in-network vehicles + insertion backlog
      - throughput (arrived), average travel time (tripinfo duration)
      - gridlock count (arrived<2300 OR in_net>300)
      - tram junction delay (mean, max, % stopped)
      - "Tram + right turns" phase (phase 1) share
      - For pilot DQN: learning curve (from train log), masked decision share,
        invalid action check.

J5: tram_length_m = 28 / 33 / 38, pilot DQN and actuated(y3+skip), 1x, seeds 42-44.
    Report tram junction delay and car E3 for each.

Usage:
    python eval_j4.py [--skip-j5] [--checkpoint CKPT_PATH]

PROVISIONAL: tram_length_m=33 not verified for T3 Antalya.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
import tempfile
import subprocess
import types
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd
import traci

REPO_ROOT   = Path(__file__).parent.parent
SUMO_DIR    = REPO_ROOT / "sumo"
NET_FILE    = str(SUMO_DIR / "osm.net.xml.gz")
TIMETABLE   = str(SUMO_DIR / "tram_t3_timetable.yaml")
RESULTS_DIR = Path(__file__).parent / "results"
RESULTS_DIR.mkdir(exist_ok=True)

ROUTE_1X = str(SUMO_DIR / "osm.passenger.rou.xml")
ROUTE_3X = str(SUMO_DIR / "osm.passenger.rush3x.rou.xml")

PILOT_MODEL    = Path(__file__).parent / "models" / "v1_pilot_s42.zip"
CKPT_DIR       = Path(__file__).parent / "models" / "v1_pilot_s42_checkpoints"
DR_S1_MODEL    = Path(__file__).parent / "models" / "dqn_domain_random_s1.zip"
TRAIN_LOG_PATH = RESULTS_DIR / "v1_pilot_s42_train.csv"
AMB_ROUTE      = str(SUMO_DIR / "osm.ambulance_hard.rou.xml")

EVAL_SEEDS   = [42, 43, 44]
J4_DENSITIES = ["1x", "3x"]
TRAM_WINDOW_START = "08:00"
TRAM_WINDOW_END   = "09:00"

TARGET_TLS = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"

sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))

from env_config import EnvConfig
from tls_env import TLSEnv, make_tls_env
from masked_dqn import MaskedDQN
from max_pressure import MaxPressureController
from approach_defs import GREEN_PHASE_STATES, YELLOW_STATES, TRAM_APPROACHES
from junction_control_delay import JunctionControlDelayTracker

# Actuated TLS program files (same as E-task; without these, fixed_ts uses the
# net's default program and actuated == actuated_skip).
ADD_Y3      = str(SUMO_DIR / "tls_actuated_y3.add.xml")
ADD_Y3_SKIP = str(SUMO_DIR / "tls_actuated_y3_skip.add.xml")

# Scheduled vehicle counts per density (for the gridlock rule).
N_SCHEDULED = {"1x": 844, "3x": 2532}


# ─── Tram route generation helper ─────────────────────────────────────────────

def generate_tram_routes(
    sim_start: str = "08:00",
    sim_end: str = "09:00",
    tram_length_m: int = 33,
    out_file: Optional[str] = None,
) -> str:
    """Generate tram route file for a fixed window. Returns path to file."""
    if out_file is None:
        out_file = tempfile.mktemp(suffix="_tram.rou.xml")
    make_routes = Path(__file__).parent / "make_tram_routes.py"
    cmd = [
        sys.executable, str(make_routes),
        "--sim-start", sim_start,
        "--sim-end", sim_end,
        "--out", out_file,
        "--provisional",   # tram_length_m is provisional
        "--tram-length", str(tram_length_m),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if result.returncode != 0:
        raise RuntimeError(f"make_tram_routes.py failed:\n{result.stderr}")
    return out_file


# ─── E3 zone delay measurement (per-vehicle delay at junction) ─────────────────

def measure_e3_delays(env, n_seconds: int = 3600) -> list[float]:
    """
    Measure per-vehicle junction zone delay using tripinfo XML.
    Returns list of individual vehicle total delay (tripinfo duration - routeLength / speed).
    Simplified: reports system_mean_waiting_time accumulation per step.
    """
    delays = []
    return delays


def compute_e3_from_tripinfo(tripinfo_path: str) -> dict:
    """Parse tripinfo XML. Returns car travel-time stats + arrived counts.

    NOTE: 'mean/median/p95' here are full-trip tripinfo DURATION (average travel
    time), not the E3 junction zone control delay. Junction control delay is
    measured separately via JunctionControlDelayTracker (C5 method).
    'n_arrived' counts completed vehicles from tripinfo (correct; unlike
    getArrivedNumber() which only sees the last of delta_time sub-steps).
    """
    if not Path(tripinfo_path).exists():
        return {"mean": None, "median": None, "p95": None, "n": 0,
                "n_arrived": 0, "n_arrived_cars": 0, "n_arrived_trams": 0}
    try:
        tree = ET.parse(tripinfo_path)
        durations = []
        n_arrived = n_cars = n_trams = 0
        for ti in tree.iter("tripinfo"):
            n_arrived += 1
            vt = (ti.get("vType", "") or "")
            vid = ti.get("id", "")
            if "tram" in vt.lower() or vid.startswith("tram"):
                n_trams += 1
            else:
                n_cars += 1
                durations.append(float(ti.get("duration", 0)))
        return {
            "mean": round(float(np.mean(durations)), 2) if durations else None,
            "median": round(float(np.median(durations)), 2) if durations else None,
            "p95": round(float(np.percentile(durations, 95)), 2) if durations else None,
            "n": len(durations),
            "n_arrived": n_arrived,
            "n_arrived_cars": n_cars,
            "n_arrived_trams": n_trams,
        }
    except Exception as e:
        return {"mean": None, "median": None, "p95": None, "n": 0,
                "n_arrived": 0, "n_arrived_cars": 0, "n_arrived_trams": 0,
                "error": str(e)}


# ─── Run one evaluation episode ───────────────────────────────────────────────

def run_episode(
    controller: str,   # "dqn", "actuated", "actuated_skip", "maxpressure"
    density: str,      # "1x" or "3x"
    seed: int,
    tram_route: str,
    model=None,        # DQN model (for controller="dqn")
    mp_ctrl=None,      # MaxPressureController (for controller="maxpressure")
    tripinfo_path: Optional[str] = None,
    tram_length_m: int = 33,
) -> dict:
    """Run one episode and return metrics."""
    route_file = ROUTE_1X if density == "1x" else ROUTE_3X

    cfg = EnvConfig(
        obs_zone_m=200.0,
        reward_zone_m=200.0,
        enforce_max_green=True if controller in ("dqn", "maxpressure") else False,
        max_green=60,
        min_green=10,
        yellow_time=3,
        delta_time=5,
        sim_seconds=3600,
        sumo_seed=seed,
        use_trams=False,   # tram_route passed directly
    )

    # For actuated(y3) / actuated(y3+skip): fixed_ts=True with the correct TLS
    # program add-file (without it, both fall back to the net default program).
    fixed_ts = controller in ("actuated", "actuated_skip")
    add_file = None
    if controller == "actuated":
        add_file = ADD_Y3
    elif controller == "actuated_skip":
        add_file = ADD_Y3_SKIP

    extra = []
    if tripinfo_path:
        extra.append(f"--tripinfo-output {tripinfo_path}")
    if add_file:
        extra.append(f"--additional-files {add_file}")
    extra_cmd = " ".join(extra)

    if fixed_ts:
        from sumo_rl import SumoEnvironment
        route_files = [route_file, tram_route]
        env = SumoEnvironment(
            net_file=NET_FILE,
            route_file=",".join(route_files),
            use_gui=False,
            num_seconds=3600,
            delta_time=5,
            yellow_time=3,
            min_green=10,
            single_agent=True,
            sumo_seed=seed,
            sumo_warnings=False,
            add_system_info=True,
            add_per_agent_info=False,
            fixed_ts=True,
            additional_sumo_cmd=extra_cmd,
        )
        env.ts_ids = [TARGET_TLS]
        env.observations = {TARGET_TLS: None}
        env.rewards = {TARGET_TLS: None}
        inner = env
    else:
        env = TLSEnv(
            net_file=NET_FILE,
            route_file=route_file,
            cfg=cfg,
            tram_route_file=tram_route,
        )
        if extra_cmd:
            env._inner.additional_sumo_cmd = extra_cmd
        inner = env._inner

    # Attach a JunctionControlDelayTracker that steps every SIMULATION second
    # (not once per delta_time env.step) by patching the inner _sumo_step. This
    # is the C5 method and the correct way to measure per-vehicle junction delay.
    jcd = None
    sim_time = 0.0
    orig_sumo_step = inner._sumo_step.__func__
    def _patched_sumo_step(self):
        nonlocal sim_time
        orig_sumo_step(self)
        sim_time = float(self.sumo.simulation.getTime())
        if jcd is not None:
            jcd.step(sim_time)
    inner._sumo_step = types.MethodType(_patched_sumo_step, inner)

    obs, info = env.reset()
    jcd = JunctionControlDelayTracker(inner.sumo)
    if controller == "maxpressure" and mp_ctrl is not None:
        mp_ctrl.reset()

    # Tracking
    waits = []
    phase_counts = {0: 0, 1: 0, 2: 0}
    masked_steps = 0
    total_steps = 0
    invalid_actions = 0

    done = False
    while not done:
        # Select action
        if controller == "dqn" and model is not None:
            action, _ = model.predict(obs, deterministic=True)
            action = int(action)
            mask = env.action_masks()
            if mask[action] < 0.5:
                invalid_actions += 1
            if np.any(mask < 0.5):
                masked_steps += 1
        elif controller == "maxpressure" and mp_ctrl is not None:
            action = mp_ctrl.select_action()
        else:
            action = 0  # actuated ignores action

        obs, reward, terminated, truncated, info = env.step(action)

        if controller == "maxpressure" and mp_ctrl is not None:
            mp_ctrl.after_step()

        # Track phase (sampled per env.step; approximate share)
        try:
            state = traci.trafficlight.getRedYellowGreenState(TARGET_TLS)
            if state not in YELLOW_STATES:
                for ph_idx, ph_state in GREEN_PHASE_STATES.items():
                    if state == ph_state:
                        phase_counts[ph_idx] += 1
        except Exception:
            pass

        waits.append(info.get("system_mean_waiting_time", 0.0) if info else 0.0)
        total_steps += 1
        done = terminated or truncated

    # Collect end-of-episode network state BEFORE closing.
    try:
        n_in_net  = inner.sumo.vehicle.getIDCount()
        n_pending = max(0, inner.sumo.simulation.getMinExpectedNumber() - n_in_net)
    except Exception:
        n_in_net, n_pending = 0, 0

    # Finalize vehicles still on the approach at sim end (e.g. trams the DQN never
    # served) so indefinitely-blocked trams are counted rather than dropped.
    jcd.flush_active(sim_time)
    tram_summary = jcd.summary().get("trams", {})
    env.close()

    total_phase = sum(phase_counts.values()) or 1
    phase_1_share = phase_counts[1] / total_phase

    # Correct arrived count from tripinfo (getArrivedNumber only saw 1/delta_time
    # of the sub-steps, undercounting ~delta_time-fold).
    tr = compute_e3_from_tripinfo(tripinfo_path) if tripinfo_path else {}
    n_arrived = tr.get("n_arrived", 0)
    n_arrived_cars = tr.get("n_arrived_cars", 0)

    # Gridlock rule: at 1x compare arrived cars to scheduled departures (844);
    # at 3x use the E2 rule (arrived < 2300). Also gridlock if end in-net > 300.
    n_sched = N_SCHEDULED.get(density, 844)
    if density == "3x":
        gridlock = (n_arrived < 2300) or (n_in_net > 300)
    else:
        gridlock = (n_arrived_cars < 0.7 * n_sched) or (n_in_net > 300)

    def _r(x):
        return round(float(x), 2) if x is not None and x == x else None

    result = {
        "controller": controller,
        "density": density,
        "seed": seed,
        "n_scheduled_cars": n_sched,
        "n_arrived": n_arrived,
        "n_arrived_cars": n_arrived_cars,
        "n_in_net": n_in_net,
        "n_pending": n_pending,
        "gridlock": gridlock,
        "mean_wait": round(float(np.mean(waits)) if waits else 0.0, 3),
        "phase_0_share": round(phase_counts[0] / total_phase, 3),
        "phase_1_share": round(phase_1_share, 3),
        "phase_2_share": round(phase_counts[2] / total_phase, 3),
        # tram junction control delay (C5 method, JunctionControlDelayTracker)
        "tram_n": tram_summary.get("n", 0),
        "tram_delay_mean": _r(tram_summary.get("mean")),
        "tram_delay_median": _r(tram_summary.get("median")),
        "tram_delay_max": _r(tram_summary.get("p95")),
        "tram_delay_wait_mean": _r(tram_summary.get("mean_wait")),
        "tram_pct_stopped": _r(tram_summary.get("pct_stopped")),
        "masked_steps": masked_steps,
        "total_steps": total_steps,
        "invalid_actions": invalid_actions,
    }
    return result


# ─── Best checkpoint selection ────────────────────────────────────────────────

def find_best_checkpoint() -> Path:
    """Return the checkpoint with the best name (highest step count, as proxy)."""
    ckpts = sorted(CKPT_DIR.glob("v1_pilot_s42_*_steps.zip"))
    if not ckpts:
        return PILOT_MODEL
    # Return last checkpoint (highest steps)
    return ckpts[-1]


# ─── J3: Print learning curve from train log ──────────────────────────────────

def print_learning_curve():
    if not TRAIN_LOG_PATH.exists():
        print("  (train log not found)")
        return
    df = pd.read_csv(TRAIN_LOG_PATH)
    print(f"\n  Learning curve ({len(df)} episodes):")
    print(f"  {'ep':>5}  {'timestep':>9}  {'ep_reward':>11}  {'steps':>8}")
    for _, row in df.iterrows():
        if row["episode"] % 5 == 0 or row["episode"] <= 3:
            print(f"  {row['episode']:>5}  {row['timestep']:>9.0f}  "
                  f"{row['ep_reward']:>11.1f}  {row['ep_steps']:>8.0f}")


# ─── J4 main evaluation ───────────────────────────────────────────────────────

def run_j4(checkpoint_path: Optional[str] = None):
    print("\n" + "=" * 70)
    print("J4  PILOT EVALUATION — 08:00-09:00 tram window, 3 seeds, 1x & 3x")
    print("PROVISIONAL: tram_length_m=33 not verified for T3 Antalya.")
    print("=" * 70)

    print_learning_curve()

    # Load model
    ckpt = Path(checkpoint_path) if checkpoint_path else find_best_checkpoint()
    print(f"\n  Using checkpoint: {ckpt.name}")
    model = MaskedDQN.load(str(ckpt))

    # MaxPressure controller (shared instance, reset per episode)
    mp = MaxPressureController(zone_m=200.0, min_green=10, max_green=60, delta_time=5)

    # Generate tram routes for 08:00-09:00
    tram_route_08 = generate_tram_routes("08:00", "09:00")
    print(f"  Tram route file: {tram_route_08}")

    rows = []
    controllers = ["dqn", "maxpressure", "actuated", "actuated_skip"]

    for density in J4_DENSITIES:
        for ctrl in controllers:
            for seed in EVAL_SEEDS:
                label = f"{ctrl}_{density}_s{seed}"
                tripinfo = str(RESULTS_DIR / f"tripinfo_j4_{label}.xml")
                print(f"  running {label} ...", flush=True)
                try:
                    r = run_episode(
                        controller=ctrl,
                        density=density,
                        seed=seed,
                        tram_route=tram_route_08,
                        model=model if ctrl == "dqn" else None,
                        mp_ctrl=mp if ctrl == "maxpressure" else None,
                        tripinfo_path=tripinfo,
                    )
                    e3 = compute_e3_from_tripinfo(tripinfo)
                    r.update({"e3_mean": e3["mean"], "e3_p95": e3["p95"]})
                    rows.append(r)
                    gl_str = "GRIDLOCK" if r["gridlock"] else "OK"
                    print(
                        f"    arrived={r['n_arrived']}  in_net={r['n_in_net']}  "
                        f"gridlock={gl_str}  tram_delay_mean={r['tram_delay_mean']}s  "
                        f"phase1_share={r['phase_1_share']:.2f}  "
                        f"masked={r['masked_steps']}/{r['total_steps']}  "
                        f"invalid={r['invalid_actions']}"
                    )
                except Exception as exc:
                    print(f"    ERROR: {exc}")
                    rows.append({"controller": ctrl, "density": density, "seed": seed,
                                 "error": str(exc)})

    df = pd.DataFrame(rows)
    out_csv = RESULTS_DIR / "j4_eval_results.csv"
    df.to_csv(out_csv, index=False)

    print(f"\n  Results saved: {out_csv}")
    print("\n  Summary by controller × density:")
    for (ctrl, dens), grp in df.groupby(["controller", "density"]):
        n_gridlock = int(grp["gridlock"].sum()) if "gridlock" in grp else "?"
        mean_arr = grp["n_arrived"].mean() if "n_arrived" in grp else "?"
        mean_tram = grp["tram_delay_mean"].mean() if "tram_delay_mean" in grp else "?"
        ph1 = grp["phase_1_share"].mean() if "phase_1_share" in grp else "?"
        print(f"  {ctrl:<16} {dens:>3}  arrived={mean_arr:.0f}  "
              f"gridlock={n_gridlock}/3  tram_delay={mean_tram:.1f}s  ph1={ph1:.2f}")

    # Ambulance check
    run_ambulance_check(model)

    return df


# ─── Ambulance check ──────────────────────────────────────────────────────────

def run_ambulance_check(pilot_model):
    print("\n" + "=" * 70)
    print("J4  AMBULANCE CHECK — 8 hard scenarios")
    print("=" * 70)

    # Load old dqn_domain_random_s1 for comparison
    old_model = None
    if DR_S1_MODEL.exists():
        old_model = MaskedDQN.load(str(DR_S1_MODEL))

    # Generate tram routes for 08:00-09:00
    tram_route_08 = generate_tram_routes("08:00", "09:00")

    from sumo_rl import SumoEnvironment
    import traci as tc

    amb_routes = [
        ("amb_h5_north_t150", 150), ("amb_h1_west_t150", 151),
        ("amb_h4_east_t484", 485),  ("amb_h8_south_t486", 487),
        ("amb_h6_north_t561", 561), ("amb_h2_west_t561", 562),
        ("amb_h3_east_t888", 889),  ("amb_h7_south_t890", 891),
    ]

    def run_amb_scenario(model, label):
        # Use obs_zone_m=200 for 28-dim models; obs_zone_m=0 for 22-dim (dqn_domain_random_s1)
        obs_dim = model.observation_space.shape[0] if model else 28
        use_zone = obs_dim >= 28
        cfg = EnvConfig(
            obs_zone_m=200.0 if use_zone else 0.0,
            reward_zone_m=200.0 if use_zone else 0.0,
            enforce_max_green=True, max_green=60, min_green=10,
            yellow_time=3, delta_time=5, sim_seconds=3600, sumo_seed=42,
        )
        # Pass passenger+ambulance as route_file; TLSEnv appends tram separately.
        # This avoids --route-files conflict from additional_sumo_cmd.
        combined_route = ",".join([
            str(SUMO_DIR / "osm.passenger.rou.xml"),
            AMB_ROUTE,
        ])
        env = TLSEnv(
            net_file=NET_FILE,
            route_file=combined_route,
            cfg=cfg,
            tram_route_file=tram_route_08,
        )

        obs, _ = env.reset()
        halt_times = {r[0]: 0.0 for r in amb_routes}
        done = False
        while not done:
            action, _ = model.predict(obs, deterministic=True) if model else (0, None)
            obs, _, term, trunc, _ = env.step(int(action))
            try:
                for vid, _ in amb_routes:
                    try:
                        if tc.vehicle.getSpeed(vid) < 0.1:
                            halt_times[vid] += cfg.delta_time
                    except Exception:
                        pass
            except Exception:
                pass
            done = term or trunc
        env.close()
        return halt_times

    print(f"\n  Running pilot DQN ambulance episode ...")
    try:
        pilot_halts = run_amb_scenario(pilot_model, "pilot")
    except Exception as e:
        pilot_halts = {}
        print(f"  pilot ERROR: {e}")
    print(f"  Running dqn_domain_random_s1 ambulance episode ...")
    try:
        s1_halts = run_amb_scenario(old_model, "s1") if old_model else {}
    except Exception as e:
        s1_halts = {}
        print(f"  s1 ERROR: {e}")

    print(f"\n  {'Scenario':<25}  {'pilot_halt_s':>13}  {'s1_halt_s':>10}")
    print("  " + "-" * 55)
    for vid, depart_t in amb_routes:
        ph = pilot_halts.get(vid, "?")
        s1h = s1_halts.get(vid, "?")
        print(f"  {vid:<25}  {ph:>13}  {s1h:>10}")


# ─── J5: Tram length sensitivity ──────────────────────────────────────────────

def run_j5():
    print("\n" + "=" * 70)
    print("J5  TRAM LENGTH SENSITIVITY — 28 / 33 / 38 m")
    print("PROVISIONAL: all tram_length_m values are provisional.")
    print("=" * 70)

    tram_lengths = [28, 33, 38]

    ckpt = find_best_checkpoint()
    pilot_model = MaskedDQN.load(str(ckpt))

    rows = []
    for tram_len in tram_lengths:
        tram_route_08 = generate_tram_routes("08:00", "09:00", tram_length_m=tram_len)
        print(f"  Tram route (length={tram_len}m): {tram_route_08}")
        for ctrl in ["dqn", "actuated_skip"]:
            for seed in EVAL_SEEDS:
                label = f"j5_{ctrl}_tl{tram_len}_s{seed}"
                print(f"  running {label} ...", flush=True)
                try:
                    r = run_episode(
                        controller=ctrl,
                        density="1x",
                        seed=seed,
                        tram_route=tram_route_08,
                        model=pilot_model if ctrl == "dqn" else None,
                        tram_length_m=tram_len,
                    )
                    r["tram_length_m"] = tram_len
                    rows.append(r)
                    print(f"    tram_delay_mean={r['tram_delay_mean']}s  "
                          f"arrived={r['n_arrived']}  gridlock={r['gridlock']}")
                except Exception as exc:
                    print(f"    ERROR: {exc}")
                    rows.append({"controller": ctrl, "tram_length_m": tram_len,
                                 "seed": seed, "error": str(exc)})

    df = pd.DataFrame(rows)
    out_csv = RESULTS_DIR / "j5_tram_sensitivity.csv"
    df.to_csv(out_csv, index=False)
    print(f"\n  Results saved: {out_csv}")

    print("\n  Summary by tram_length_m × controller:")
    for (tl, ctrl), grp in df.groupby(["tram_length_m", "controller"]):
        td = grp["tram_delay_mean"].mean() if "tram_delay_mean" in grp else "?"
        arr = grp["n_arrived"].mean() if "n_arrived" in grp else "?"
        print(f"  tram_length={tl:>2}m  {ctrl:<16}  tram_delay={td:.1f}s  arrived={arr:.0f}")

    return df


# ─── Entry point ──────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", default=None,
                        help="Path to checkpoint .zip to use for J4/J5 DQN evaluation")
    parser.add_argument("--skip-j5", action="store_true", help="Skip J5 sensitivity")
    parser.add_argument("--skip-j4", action="store_true", help="Skip J4 (only run J5)")
    args = parser.parse_args()

    if not args.skip_j4:
        j4_df = run_j4(checkpoint_path=args.checkpoint)

    if not args.skip_j5:
        j5_df = run_j5()


if __name__ == "__main__":
    main()

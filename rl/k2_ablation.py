"""
k2_ablation.py — Locate the J4 tram-delay / gridlock regression.

Ablation, actuated(y3+skip), 1x, seed 42, 3600 s, one change at a time:
  a) exactly the E-task setup (no trams)            -> must reproduce E-task numbers
  b) a + old C5 tram routes (sumo/tram_t3_routes.rou.xml)
  c) a + new local tram routes (make_tram_routes.py, default window)
  d) c + explicit 08:00-09:00 timetable window mapping
  e) d run through TLSEnv (new wrapper) instead of the old eval path

Metrics per step (all measured the SAME correct way for a-d):
  arrived    = number of <tripinfo> entries (vehicles that completed)
  in_net     = getIDCount() at end
  backlog    = getMinExpectedNumber() - in_net
  e3         = tripinfo duration stats (mean/p95) for cars
  tram_delay = JunctionControlDelayTracker control_delay for trams (C5 method)

Step e additionally reports the ORIGINAL (buggy) eval_j4.run_episode metrics
alongside the corrected ones, to expose the counting artifacts.

DO NOT train. tram_length_m=33 PROVISIONAL.
"""
from __future__ import annotations
import os, sys, tempfile, types, subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np

REPO_ROOT = Path(__file__).parent.parent
SUMO_DIR  = REPO_ROOT / "sumo"
NET_FILE  = str(SUMO_DIR / "osm.net.xml.gz")
ROUTE_1X  = str(SUMO_DIR / "osm.passenger.rou.xml")
OLD_TRAM  = str(SUMO_DIR / "tram_t3_routes.rou.xml")
ADD_Y3S   = str(SUMO_DIR / "tls_actuated_y3_skip.add.xml")
TARGET_TLS = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
SIM_SECS = 3600
SEED = 42

sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
from sumo_rl import SumoEnvironment
from junction_control_delay import JunctionControlDelayTracker


def _tripinfo_stats(trip_file):
    """arrived count and car E3 (duration) stats from tripinfo."""
    car_dur, tram_ct = [], 0
    try:
        tree = ET.parse(trip_file)
    except Exception:
        return {"arrived": 0, "e3_mean": None, "e3_p95": None, "cars": 0, "trams": 0}
    n = 0
    for ti in tree.getroot().iter("tripinfo"):
        n += 1
        vt = ti.get("vType", "") or ""
        vid = ti.get("id", "")
        if "tram" in vt.lower() or vid.startswith("tram"):
            tram_ct += 1
        else:
            car_dur.append(float(ti.get("duration", 0)))
    return {
        "arrived": n,
        "e3_mean": round(float(np.mean(car_dur)), 2) if car_dur else None,
        "e3_p95": round(float(np.percentile(car_dur, 95)), 2) if car_dur else None,
        "cars": len(car_dur),
        "trams": tram_ct,
    }


def run_estyle(route_file, use_add=True, label=""):
    """E-task-style actuated(y3+skip) run with correct tripinfo counting + JCD tram delay."""
    trip_file = tempfile.mktemp(suffix=".xml")
    extra = f"--tripinfo-output {trip_file}"
    if use_add:
        extra += f" --additional-files {ADD_Y3S}"
    env = SumoEnvironment(
        net_file=NET_FILE, route_file=route_file,
        use_gui=False, num_seconds=SIM_SECS, delta_time=5,
        single_agent=True, fixed_ts=True, reward_fn="pressure",
        min_green=10, sumo_warnings=False,
        add_system_info=True, add_per_agent_info=False,
        sumo_seed=SEED, yellow_time=3,
        additional_sumo_cmd=extra,
    )
    env.ts_ids = [TARGET_TLS]
    env.observations = {TARGET_TLS: None}
    env.rewards = {TARGET_TLS: None}

    jcd = None
    t_now = 0.0
    orig = env._sumo_step.__func__
    def patched(self):
        nonlocal t_now
        orig(self)
        t_now = float(self.sumo.simulation.getTime())
        if jcd is not None:
            jcd.step(t_now)
    env._sumo_step = types.MethodType(patched, env)

    obs, _ = env.reset()
    jcd = JunctionControlDelayTracker(env.sumo)
    done = False
    while not done:
        obs, _, term, trunc, _ = env.step(0)
        done = term or trunc
    n_in_net = env.sumo.vehicle.getIDCount()
    backlog = max(0, env.sumo.simulation.getMinExpectedNumber() - n_in_net)
    env.close()

    tj = jcd.summary()
    tr = _tripinfo_stats(trip_file)
    try: os.unlink(trip_file)
    except OSError: pass
    tram = tj.get("trams", {})
    return {
        "label": label, "arrived": tr["arrived"], "cars": tr["cars"], "trams_arr": tr["trams"],
        "in_net": n_in_net, "backlog": backlog,
        "e3_mean": tr["e3_mean"], "e3_p95": tr["e3_p95"],
        "tram_cd_mean": tram.get("mean"), "tram_cd_max": tram.get("max"),
        "tram_wait_mean": tram.get("wait_mean"), "tram_n": tram.get("n"),
    }


def gen_new_tram(sim_start="08:00", sim_end="09:00"):
    out = tempfile.mktemp(suffix="_tram.rou.xml")
    cmd = [sys.executable, str(Path(__file__).parent / "make_tram_routes.py"),
           "--sim-start", sim_start, "--sim-end", sim_end,
           "--out-file", out, "--provisional", "--tram-length", "33"]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError(r.stderr)
    return out


def main():
    print("=" * 78)
    print("K2 ABLATION — actuated(y3+skip), 1x, seed 42, 3600 s")
    print("E-task reference (results/e_results.csv): arrived=816 in_net=28 e3_mean=6.27 e3_p95=17.8")
    print("C5 reference: tram junction control delay ~12 s")
    print("PROVISIONAL: tram_length_m=33 not verified for T3 Antalya.")
    print("=" * 78)

    rows = []

    print("\n[a] E-task setup, no trams, WITH add-file (known-good path) ...", flush=True)
    rows.append(run_estyle(ROUTE_1X, use_add=True, label="a) E-task, no trams"))

    print("[b] a + old C5 tram routes ...", flush=True)
    rows.append(run_estyle(f"{ROUTE_1X},{OLD_TRAM}", use_add=True, label="b) +old C5 trams"))

    print("[c] a + new local tram routes (default window) ...", flush=True)
    new_default = gen_new_tram()
    rows.append(run_estyle(f"{ROUTE_1X},{new_default}", use_add=True, label="c) +new trams(default)"))

    print("[d] c + explicit 08:00-09:00 window ...", flush=True)
    new_0809 = gen_new_tram("08:00", "09:00")
    rows.append(run_estyle(f"{ROUTE_1X},{new_0809}", use_add=True, label="d) +new trams(08-09)"))

    # also: same as d but WITHOUT the add-file (what J4 actually did for actuated)
    print("[d'] d but WITHOUT add-file (net default program, = what J4 used) ...", flush=True)
    rows.append(run_estyle(f"{ROUTE_1X},{new_0809}", use_add=False, label="d') no add-file (J4 prog)"))

    print("\n" + "=" * 78)
    print("K2 RESULTS (arrived/e3 from tripinfo; tram delay = JCD control_delay, C5 method)")
    print("=" * 78)
    hdr = f"{'step':<26} {'arr':>5} {'cars':>5} {'trm':>4} {'net':>4} {'bklg':>5} {'e3_mean':>8} {'e3_p95':>7} {'tram_cd_mean':>13} {'tram_cd_max':>12} {'tram_n':>7}"
    print(hdr)
    print("-" * len(hdr))
    for r in rows:
        print(f"{r['label']:<26} {r['arrived']:>5} {r['cars']:>5} {r['trams_arr']:>4} "
              f"{r['in_net']:>4} {r['backlog']:>5} {str(r['e3_mean']):>8} {str(r['e3_p95']):>7} "
              f"{str(r['tram_cd_mean']):>13} {str(r['tram_cd_max']):>12} {str(r['tram_n']):>7}")

    print("\n[e] step d through TLSEnv/eval_j4.run_episode (FIXED wrapper) ...", flush=True)
    from eval_j4 import run_episode
    tri = str(Path(__file__).parent / "results" / "tripinfo_k2e.xml")
    e = run_episode(controller="actuated_skip", density="1x", seed=SEED,
                    tram_route=new_0809, tripinfo_path=tri)
    print("\n  --- e) eval_j4.run_episode (FIXED) metrics ---")
    print(f"    n_arrived (tripinfo)              = {e['n_arrived']}  (cars={e['n_arrived_cars']})")
    print(f"    n_in_net                          = {e['n_in_net']}")
    print(f"    n_pending                         = {e['n_pending']}")
    print(f"    gridlock flag                     = {e['gridlock']}")
    print(f"    tram_delay_mean (JCD control)     = {e['tram_delay_mean']}")
    print(f"    tram_delay_median                 = {e['tram_delay_median']}")
    print(f"    tram_delay_p95                    = {e['tram_delay_max']}")
    print(f"    tram_delay_wait_mean              = {e['tram_delay_wait_mean']}")
    print(f"    tram_n                            = {e['tram_n']}")
    print("    (expected ~ a-d: arrived~820, tram JCD ~20 s, gridlock=False)")


if __name__ == "__main__":
    main()

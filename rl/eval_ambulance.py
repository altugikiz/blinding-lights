"""
eval_ambulance.py — ambulance-priority evaluation harness (one episode per call).

Runs ONE (controller, density, rule on/off, seed[, RL model]) episode, applies the
shared AmbulanceRule as a layer, and writes a per-ambulance CSV and a one-line episode
CSV. Leaves rl/evaluation.py (and its golden test) and all existing metrics untouched:
car E3 and tram delay are computed here with the same JunctionControlDelayTracker that
evaluation.run_episode uses, excluding ambulance vehicles from the car-E3 pool.

Controllers (ambulance rule OFF and ON):
  V2mg40           RL MaskedDQN with tram-service mask (models/final/V2mg40_s{0,1,2}),
                   obs v2 29-dim, max_green 40, tram_force on   [mode="action"]
  maxpressure_mg60 Max-Pressure headlink, max_green 60          [mode="action"]
  actuated_y3s     SUMO actuated y3+skip program (fixed_ts)      [mode="tls"]
"""
from __future__ import annotations
import argparse
import os
import sys
import csv
import types
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))

import evaluation as ev                       # shared; NOT modified
from env_config import EnvConfig
from tls_env import TLSEnv
from masked_dqn import MaskedDQN
from max_pressure import MaxPressureController
from sumo_rl import SumoEnvironment
from junction_control_delay import JunctionControlDelayTracker
from approach_defs import TARGET_TLS, GREEN_PHASE_STATES
from signal_safety import check_states

_GREENS = set(GREEN_PHASE_STATES.values())
_MIN_GREEN = {"actuated_y3s": 5}   # y3s tram-phase minDur; RL/MP masked envs use 10
from ambulance_rule import AmbulanceRule
import make_ambulance_routes as mar

RL_MODELS = {
    "V2mg40_s0": "models/final/V2mg40_s0_ck_190000_steps.zip",
    "V2mg40_s1": "models/final/V2mg40_s1_ck_190000_steps.zip",
    "V2mg40_s2": "models/final/V2mg40_s2_ck_10000_steps.zip",
}
REPO = Path(__file__).resolve().parents[1]


def _car_e3_tram(jcd):
    """Car E3 (mean control delay, excluding trams AND ambulances) and tram delay."""
    res = jcd.results()
    cars = [r["control_delay_s"] for r in res
            if not r["is_tram"] and not r["vid"].startswith("amb_")]
    trams = [r["control_delay_s"] for r in res if r["is_tram"]]
    cmean = sum(cars) / len(cars) if cars else float("nan")
    tmean = sum(trams) / len(trams) if trams else float("nan")
    return round(cmean, 3), round(tmean, 3), len(cars), len(trams)


def run_episode(controller, density, rule_on, seed, D, H, model_label=None,
                window=("08:00", "09:00"), sim_seconds=3600, n_amb=8,
                state_log=None):
    amb_file = f"/tmp/amb_{controller}_{density}_{seed}_{n_amb}.rou.xml"
    mar.generate(seed, amb_file, n=n_amb)
    tram = ev.generate_tram_routes(*window)
    route = ev.ROUTE_BY_DENSITY[density]

    mode = "tls" if controller == "actuated_y3s" else "action"
    rule = AmbulanceRule(D=D, H=H, mode=mode, enabled=rule_on)
    jcd = {"t": None}
    _states = []   # per-second (t, ryg) for the per-link signal-safety check

    get_tram_waiting = lambda: False

    if controller == "actuated_y3s":
        extra = f"--additional-files {ev.ADD_Y3_SKIP}"
        env = SumoEnvironment(
            net_file=ev.NET_FILE, route_file=f"{route},{amb_file},{tram}",
            use_gui=False, num_seconds=sim_seconds, delta_time=5, yellow_time=3,
            min_green=10, single_agent=True, sumo_seed=seed, sumo_warnings=False,
            add_system_info=False, add_per_agent_info=False, fixed_ts=True,
            additional_sumo_cmd=extra)
        env.ts_ids = [TARGET_TLS]; env.observations = {TARGET_TLS: None}
        env.rewards = {TARGET_TLS: None}
        inner = env
        model = None; mp = None
    elif controller == "maxpressure_mg60":
        cfg = EnvConfig(obs_zone_m=200.0, reward_zone_m=200.0, enforce_max_green=True,
                        max_green=60, min_green=10, yellow_time=3, delta_time=5,
                        sim_seconds=sim_seconds, sumo_seed=seed, use_trams=False,
                        tram_service_mask=False)
        env = TLSEnv(net_file=ev.NET_FILE, route_file=f"{route},{amb_file}", cfg=cfg,
                     tram_route_file=tram)
        inner = env._inner
        mp = MaxPressureController(zone_m=200.0, min_green=10, max_green=60,
                                   delta_time=5, mode="headlink")
        model = None
    elif controller == "V2mg40":
        mpath = str(REPO / "rl" / RL_MODELS[model_label])
        model = MaskedDQN.load(mpath)
        cfg = EnvConfig(obs_zone_m=200.0, reward_zone_m=200.0, enforce_max_green=True,
                        max_green=40, min_green=10, yellow_time=3, delta_time=5,
                        sim_seconds=sim_seconds, sumo_seed=seed, use_trams=False,
                        tram_service_mask=True, tram_t_max=60.0)
        env = TLSEnv(net_file=ev.NET_FILE, route_file=f"{route},{amb_file}", cfg=cfg,
                     tram_route_file=tram)
        inner = env._inner
        mp = None
        get_tram_waiting = lambda: (getattr(env, "_tram_max_wait_s", 0.0) >= 60.0)
    else:
        raise ValueError(controller)

    # per-second hook: step JCD + rule (and drive TLS for actuated)
    orig = inner._sumo_step.__func__

    def patched(self):
        orig(self)
        t = float(self.sumo.simulation.getTime())
        if jcd["t"] is None:
            jcd["obj"] = JunctionControlDelayTracker(self.sumo)
        jcd["t"] = t
        jcd["obj"].step(t)
        rule.observe(self.sumo, t, tram_waiting=get_tram_waiting())
        if mode == "tls":
            rule.actuated_apply(self.sumo, t)
        # record the signal state every sim second (passive; for the per-link safety
        # check recorded in every episode, and for the optional caller state_log)
        try:
            ryg = self.sumo.trafficlight.getRedYellowGreenState(TARGET_TLS)
            _states.append((int(t), ryg))
            if state_log is not None:
                state_log.append((t, ryg))
        except Exception:
            pass
    inner._sumo_step = types.MethodType(patched, inner)

    obs = env.reset()
    if isinstance(obs, tuple):
        obs, _ = obs
    # ensure program is active for actuated
    if controller == "actuated_y3s":
        ev.verify_program(inner.sumo, "y3s")

    if mp is not None:
        mp.reset()

    done = False
    while not done:
        if controller == "V2mg40":
            action, _ = model.predict(obs, deterministic=True, apply_tram_force=True)
            action = int(action)
        elif controller == "maxpressure_mg60":
            action = mp.select_action()
        else:
            action = 0
        if rule_on and mode == "action":
            fp = rule.current_forced_phase()
            if fp is not None:
                action = int(fp)
        step = env.step(action)
        obs = step[0]
        done = step[2] or step[3]
        if mp is not None:
            mp.after_step()

    t_end = jcd["t"] if jcd["t"] is not None else sim_seconds
    jcd["obj"].flush_active(t_end)
    rule.finalize_timeloss(inner.sumo)
    car_e3, tram_delay, n_cars, n_trams = _car_e3_tram(jcd["obj"])
    amb_rows = rule.amb_rows()
    interv = rule.intervention()
    env.close()
    for f in (amb_file, tram):
        try:
            os.unlink(f)
        except OSError:
            pass

    # ambulance episode-level metrics: averaged over ambulances that reached the zone
    reached = [r for r in amb_rows if r["reached_zone"]]
    halts = [r["halt_s_zone"] for r in reached]
    tlos = [r["timeloss_zone"] for r in reached]
    n_passed = sum(1 for r in amb_rows if r["cleared"])
    amb_halt_mean = (sum(halts) / len(halts)) if halts else float("nan")
    amb_tl_mean = (sum(tlos) / len(tlos)) if tlos else float("nan")

    safety = check_states(_states, _MIN_GREEN.get(controller, 10), _GREENS)

    episode = {
        "controller": controller, "model": model_label or "", "density": density,
        "rule": "on" if rule_on else "off", "seed": seed, "D": D, "H": H,
        "amb_halt_mean": round(amb_halt_mean, 3) if halts else "",
        "amb_timeloss_mean": round(amb_tl_mean, 3) if tlos else "",
        "n_amb_reached": len(reached), "n_amb_passed": n_passed,
        "car_e3": car_e3, "tram_delay": tram_delay, "n_cars": n_cars,
        "n_trams": n_trams, **interv,
        "safety_a": safety["counts"]["a"], "safety_b": safety["counts"]["b"],
        "safety_c": safety["counts"]["c"], "safety_d": safety["counts"]["d"],
        "safety_total": safety["total"],
    }
    return episode, amb_rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--controller", required=True)
    ap.add_argument("--model-label", default=None)
    ap.add_argument("--density", required=True)
    ap.add_argument("--rule", required=True, choices=["on", "off"])
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--D", type=float, default=200.0)
    ap.add_argument("--H", type=float, default=1e9)   # 1e9 ≈ no limit (pilot 1a)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--tag", required=True)
    args = ap.parse_args()

    H = None if args.H >= 1e8 else args.H
    episode, amb_rows = run_episode(
        args.controller, args.density, args.rule == "on", args.seed, args.D, H,
        model_label=args.model_label)

    outd = Path(args.out_dir); outd.mkdir(parents=True, exist_ok=True)
    epath = outd / f"{args.tag}_episode.csv"
    with open(epath, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(episode.keys()))
        w.writeheader(); w.writerow(episode)
    apath = outd / f"{args.tag}_amb.csv"
    with open(apath, "w", newline="") as f:
        cols = ["controller", "model", "density", "rule", "seed", "D", "H"] + \
               list(amb_rows[0].keys()) if amb_rows else []
        if amb_rows:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            for r in amb_rows:
                w.writerow({"controller": args.controller, "model": args.model_label or "",
                            "density": args.density, "rule": args.rule, "seed": args.seed,
                            "D": args.D, "H": H, **r})
    print(f"[{args.tag}] halt={episode['amb_halt_mean']} e3={episode['car_e3']} "
          f"tram={episode['tram_delay']} granted={episode['n_granted']} "
          f"expired={episode['n_expired']} passed={episode['n_amb_passed']}")


if __name__ == "__main__":
    main()

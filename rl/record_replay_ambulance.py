"""
record_replay_ambulance.py — ambulance-priority replays for the viz (rule ON).

Reuses the rl/record_replay_final.py setup (snapshot, integrity checks, geometry) and
layers the shared AmbulanceRule (rl/ambulance_rule.py, D=200 m, H=15 s) above each
controller. Records the EXISTING HAND-TIMED demonstration scenario
sumo/osm.ambulance_hard.rou.xml (it contains ambulances on UNSUPPORTED movements —
NORTH = baha_south straight, SOUTH = meltem_west left — for which the rule does NOT act;
this is recorded in the metadata). Does not overwrite existing replays: writes
replay_ambulance_preempt_<controller>.json.

No training; models/network unchanged. PROVISIONAL network + ambulance params.
"""
from __future__ import annotations
import os, sys, json, types
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))

import evaluation as ev
from env_config import EnvConfig
from tls_env import TLSEnv
from masked_dqn import MaskedDQN
from max_pressure import MaxPressureController
from sumo_rl import SumoEnvironment
from ambulance_rule import AmbulanceRule, classify_movement
from approach_defs import TARGET_TLS
import record_replay_final as rrf

REPO = Path(__file__).resolve().parents[1]
PASS_ROUTE = str(REPO / "sumo" / "osm.passenger.rou.xml")
AMB_HARD = str(REPO / "sumo" / "osm.ambulance_hard.rou.xml")
ADD_Y3_SKIP = str(REPO / "sumo" / "tls_actuated_y3_skip.add.xml")
OUT = REPO / "rl" / "results" / "replays_final"
D_DETECT, H_HOLD = 200.0, 15.0
REC_START, REC_END, SIM_END = 440, 560, 570   # covers amb_h4_east@485 (supported)

# hand-timed ambulance movement support (Step 0) for metadata
HARD_IDS = ["amb_h5_north_t150","amb_h1_west_t150","amb_h4_east_t484","amb_h8_south_t486",
            "amb_h6_north_t561","amb_h2_west_t561","amb_h3_east_t888","amb_h7_south_t890"]
HARD_ROUTES = {
    "amb_h5_north_t150": ["336128150","91763930#2","91763916#7"],
    "amb_h1_west_t150":  ["336112873#1","336112873#3","336112873#4","91763916#7"],
    "amb_h4_east_t484":  ["91763916#2","91763916#3","91763916#5","91763916#7"],
    "amb_h8_south_t486": ["91761580#1","91761580#3","963338738#0","91763916#7"],
    "amb_h6_north_t561": ["336128150","91763930#2","91763916#7"],
    "amb_h2_west_t561":  ["336112873#1","336112873#3","336112873#4","91763916#7"],
    "amb_h3_east_t888":  ["91763916#2","91763916#3","91763916#5","91763916#7"],
    "amb_h7_south_t890": ["91761580#1","91761580#3","963338738#0","91763916#7"],
}


def support_table():
    out = {}
    for vid, edges in HARD_ROUTES.items():
        _, _, _, req, sup = classify_movement(edges)
        out[vid] = {"supported": sup, "required_phase": req}
    return out


def run(controller):
    mode = "tls" if controller == "actuated_y3s" else "action"
    tram = ev.generate_tram_routes("08:00", "09:00")
    rule = AmbulanceRule(D=D_DETECT, H=H_HOLD, mode=mode, enabled=True)
    frames = []
    model = mp = None
    get_tram_waiting = lambda: False

    if controller == "actuated_y3s":
        env = SumoEnvironment(net_file=rrf.NET_FILE,
                              route_file=f"{PASS_ROUTE},{AMB_HARD},{tram}",
                              use_gui=False, num_seconds=SIM_END, delta_time=5,
                              yellow_time=3, min_green=10, single_agent=True,
                              sumo_seed=42, sumo_warnings=False, add_system_info=False,
                              add_per_agent_info=False, fixed_ts=True,
                              additional_sumo_cmd=f"--additional-files {ADD_Y3_SKIP}")
        env.ts_ids = [TARGET_TLS]; env.observations = {TARGET_TLS: None}
        env.rewards = {TARGET_TLS: None}
        inner = env
    else:
        tsm = (controller == "v2mg40")
        mg = 40
        cfg = EnvConfig(obs_zone_m=200.0, reward_zone_m=200.0, enforce_max_green=True,
                        max_green=mg, min_green=10, yellow_time=3, delta_time=5,
                        sim_seconds=SIM_END, sumo_seed=42, use_trams=False,
                        tram_service_mask=tsm, tram_t_max=60.0)
        env = TLSEnv(net_file=rrf.NET_FILE, route_file=f"{PASS_ROUTE},{AMB_HARD}",
                     cfg=cfg, tram_route_file=tram)
        inner = env._inner
        if controller == "v2mg40":
            model = MaskedDQN.load(str(REPO / "rl" / "models" / "final" /
                                       "V2mg40_s0_ck_190000_steps.zip"))
            get_tram_waiting = lambda: (getattr(env, "_tram_max_wait_s", 0.0) >= 60.0)
        else:
            mp = MaxPressureController(zone_m=200.0, min_green=10, max_green=mg,
                                       delta_time=5, mode="headlink")

    orig = inner._sumo_step.__func__

    def patched(self):
        orig(self)
        t = int(self.sumo.simulation.getTime())
        rule.observe(self.sumo, float(t), tram_waiting=get_tram_waiting())
        if mode == "tls":
            rule.actuated_apply(self.sumo, float(t))
        if REC_START <= t <= REC_END:
            frames.append(rrf._snapshot(self.sumo, t))
    inner._sumo_step = types.MethodType(patched, inner)

    obs, _ = env.reset()
    ev.verify_program(inner.sumo, "y3s" if controller == "actuated_y3s" else None)
    ts = inner.traffic_signals[TARGET_TLS]
    prog_id = inner.sumo.trafficlight.getProgram(TARGET_TLS)
    try:
        all_phases = list(ts.all_phases); min_green = ts.min_green; yellow_time = ts.yellow_time
    except AttributeError:
        logics = inner.sumo.trafficlight.getAllProgramLogics(TARGET_TLS)
        active = next((L for L in logics if L.programID == prog_id), logics[-1])
        all_phases = list(active.phases); yellow_time = 3
        gm = [ph.minDur for ph in all_phases if "y" not in ph.state.lower()
              and any(c in "Gg" for c in ph.state) and getattr(ph, "minDur", 0)]
        min_green = int(min(gm)) if gm else 10
    if mp is not None:
        mp.reset()
    done = False
    while not done:
        if controller == "v2mg40":
            action, _ = model.predict(obs, deterministic=True, apply_tram_force=True)
            action = int(action)
        elif controller == "maxpressure":
            action = mp.select_action()
        else:
            action = 0
        if mode == "action":
            fp = rule.current_forced_phase()
            if fp is not None:
                action = int(fp)
        obs, _, term, trunc, _ = env.step(action)
        if mp is not None:
            mp.after_step()
        done = term or trunc
    env.close()
    try: os.unlink(tram)
    except OSError: pass

    # integrity: emergency-forced non-cyclic yellows are valid; extend 'known' with
    # any recorded yellow (contains 'y') so check (d) does not flag valid transitions.
    all_known = {ph.state for ph in all_phases}
    extra = [type("P", (), {"state": fr["traffic_light_state"], "minDur": 0, "duration": 0})()
             for fr in frames if "y" in fr["traffic_light_state"]
             and fr["traffic_light_state"] not in all_known]
    rrf._integrity(frames, all_phases + extra, min_green, f"ambulance_preempt/{controller}")

    sup = support_table()
    meta = {"controller": controller, "scenario": "ambulance_preempt",
            "scenario_note": "HAND-TIMED demonstration scenario "
                             "(sumo/osm.ambulance_hard.rou.xml); not a seeded/measured "
                             "frequency.",
            "ambulance_rule": {"enabled": True, "D_m": D_DETECT, "H_s": H_HOLD,
                               "note": "rule acts only for supported movements (protected "
                                       "'G'); unsupported movements are left to the "
                                       "underlying controller"},
            "ambulance_support": sup,
            "max_green": 40 if controller != "actuated_y3s" else 60,
            "yellow_time": yellow_time, "min_green": min_green,
            "record_start": REC_START, "record_end": REC_END,
            "provisional": "network (ramps.guess artifact) + ambulance params PROVISIONAL"}
    outp = OUT / f"replay_ambulance_preempt_{controller}.json"
    outp.write_text(json.dumps({"meta": meta, "frames": frames}, separators=(",", ":")))
    print(f"  saved {outp.name} ({outp.stat().st_size//1024} KB, {len(frames)} frames)")


def main():
    ev.golden_check(verbose=False)
    for c in ("v2mg40", "maxpressure", "actuated_y3s"):
        run(c)
    print("DONE")


if __name__ == "__main__":
    main()

"""
record_replay_final.py — final replays for the web/Unity viz (frozen after stage 2).

Recorded through the env path with trams; the (a)-(d) TLS integrity checks from
record_replay.py must PASS for every scenario. Controllers:
  V2mg40 (best seed by validation = s0, WITH mask, max_green=40)
  Max-Pressure (headlink, max_green=40)
  actuated(y3+skip)
Scenarios (WITH trams, 08:00-09:00 tram window unless noted):
  normal_1x  : 1x, first 600 s
  rush_3x    : 3x, first 600 s
  ambulance  : 1x + osm.ambulance_hard.rou.xml, same window as before (t=425-545, amb h4 @485)

JSON per frame vehicle: id,x,y,angle,type in {normal,emergency,tram},length(m).
Meta adds: controller, max_green, yellow_time, tram_length_m (PROVISIONAL flag).
Also re-exports replay_geometry.json WITH the two tram edges.

Output: rl/results/replays_final/. PROVISIONAL: tram_length_m=33 not verified.
"""
from __future__ import annotations
import os, sys, json, types
from pathlib import Path
import numpy as np

sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import sumolib
from stable_baselines3 import DQN
from sumo_rl import SumoEnvironment

import evaluation as ev
from env_config import EnvConfig
from tls_env import TLSEnv
from masked_dqn import MaskedDQN
from max_pressure import MaxPressureController

REPO_ROOT = Path(__file__).parent.parent
NET_FILE  = str(REPO_ROOT / "sumo" / "osm.net.xml.gz")
PASS_ROUTE = str(REPO_ROOT / "sumo" / "osm.passenger.rou.xml")
RUSH3X_ROUTE = str(REPO_ROOT / "sumo" / "osm.passenger.rush3x.rou.xml")
AMB_ROUTE = str(REPO_ROOT / "sumo" / "osm.ambulance_hard.rou.xml")
ADD_Y3_SKIP = str(REPO_ROOT / "sumo" / "tls_actuated_y3_skip.add.xml")
OUT = Path(__file__).parent / "results" / "replays_final"
OUT.mkdir(parents=True, exist_ok=True)
TARGET_TLS = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
CONTROLLED_LANES = ["336112873#4_0","91763916#5_0","91763916#5_1","91763916#5_2",
                    "963340892#11_0","91763930#2_0","963338738#0_0","963338738#0_1","963340891#3_0"]
JX, JY = 1113.98, 966.23
BBOX_HALF = 175.0
V2MG40_BEST = str(Path(__file__).parent / "models" / "stage2" / "V2mg40_s0" / "ck_190000_steps.zip")
TRAM_LEN_M = 33   # PROVISIONAL


def _vtype_class(vtype: str, vid: str) -> str:
    t = (vtype or "").lower()
    if "tram" in t or vid.startswith("tram"):
        return "tram"
    if "ambulance" in t or "emergency" in t or vid.startswith("amb"):
        return "emergency"
    return "normal"


def _snapshot(sumo, t: int) -> dict:
    veh = []
    for vid in sumo.vehicle.getIDList():
        x, y = sumo.vehicle.getPosition(vid)
        if abs(x - JX) > BBOX_HALF or abs(y - JY) > BBOX_HALF:
            continue
        vtype = sumo.vehicle.getTypeID(vid)
        veh.append({"id": vid, "x": round(x, 1), "y": round(y, 1),
                    "angle": round(sumo.vehicle.getAngle(vid), 1),
                    "type": _vtype_class(vtype, vid),
                    "length": round(sumo.vehicle.getLength(vid), 1)})
    return {"simulation_time": t, "traffic_light_state": sumo.trafficlight.getRedYellowGreenState(TARGET_TLS),
            "vehicles": veh}


def _integrity(frames, all_phases, min_green, label):
    known = {ph.state for ph in all_phases}
    va, vb, vc, vd = [], [], [], []
    gstart = {}   # pos -> (green_start_time, is_boundary)
    t0 = frames[0]["simulation_time"] if frames else 0
    for i, fr in enumerate(frames):
        s = fr["traffic_light_state"]; t = fr["simulation_time"]
        if s not in known:
            vd.append(t)
        if i > 0:
            sp = frames[i-1]["traffic_light_state"]; tp = frames[i-1]["simulation_time"]
            if t - tp == 1:
                for pos, (cp, pp) in enumerate(zip(s, sp)):
                    if pp in "Gg" and cp == "r": va.append((t, pos))
                    if pp == "r" and cp in "yY": vc.append((t, pos))
        for pos, c in enumerate(s):
            if c in "Gg":
                # is_boundary: green already on at the first recorded frame -> its true
                # onset is before recording started, so its duration is unmeasurable here.
                gstart.setdefault(pos, (t, t == t0))
            elif pos in gstart:
                gs, is_boundary = gstart.pop(pos)
                dur = t - gs
                if dur < min_green and not is_boundary:
                    vb.append((t, pos, dur))
    viol = {"a_Gr_without_y": va, "b_green_lt_min": vb, "c_y_on_red": vc, "d_unknown_state": vd}
    status = "PASS" if not any(viol.values()) else "FAIL"
    n_tram = sum(1 for fr in frames for v in fr["vehicles"] if v["type"] == "tram")
    n_amb = sum(1 for fr in frames for v in fr["vehicles"] if v["type"] == "emergency")
    print(f"  [{label}] {len(frames)} frames | tram_appear={n_tram} emergency_appear={n_amb} | checks={status}", flush=True)
    if any(viol.values()):
        for k, vs in viol.items():
            if vs: print(f"    !! {k}: {len(vs)} first={vs[0]}")
        raise RuntimeError(f"[{label}] integrity FAILED")
    return status


def run_scenario(controller, route_files, tram_route, rec_start, rec_end, sim_end, label):
    max_green = 40 if controller in ("v2mg40", "maxpressure") else 60
    frames = []
    model = None; mp_ctrl = None
    if controller == "actuated_y3s":
        env = SumoEnvironment(net_file=NET_FILE, route_file=",".join(route_files + [tram_route]),
                              use_gui=False, num_seconds=sim_end, delta_time=5, yellow_time=3,
                              min_green=10, single_agent=True, sumo_seed=42, sumo_warnings=False,
                              add_system_info=True, add_per_agent_info=False, fixed_ts=True,
                              additional_sumo_cmd=f"--additional-files {ADD_Y3_SKIP}")
        env.ts_ids = [TARGET_TLS]; env.observations = {TARGET_TLS: None}; env.rewards = {TARGET_TLS: None}
        inner = env
    else:
        tsm = (controller == "v2mg40")
        cfg = EnvConfig(obs_zone_m=200.0, reward_zone_m=200.0, enforce_max_green=True,
                        max_green=max_green, min_green=10, yellow_time=3, delta_time=5,
                        sim_seconds=sim_end, sumo_seed=42, use_trams=False,
                        tram_service_mask=tsm, tram_t_max=60.0)
        env = TLSEnv(net_file=NET_FILE, route_file=",".join(route_files), cfg=cfg, tram_route_file=tram_route)
        inner = env._inner
        if controller == "v2mg40":
            model = MaskedDQN.load(V2MG40_BEST)
        else:
            mp_ctrl = MaxPressureController(zone_m=200.0, min_green=10, max_green=max_green, delta_time=5, mode="headlink")

    orig = inner._sumo_step.__func__
    def patched(self):
        orig(self)
        t = int(self.sumo.simulation.getTime())
        if rec_start <= t <= rec_end:
            frames.append(_snapshot(self.sumo, t))
    inner._sumo_step = types.MethodType(patched, inner)

    obs, _ = env.reset()
    ev.verify_program(inner.sumo, "y3s" if controller == "actuated_y3s" else None)
    ts = inner.traffic_signals[TARGET_TLS]
    prog_id = inner.sumo.trafficlight.getProgram(TARGET_TLS)
    # Phase states for integrity check (d): from sumo-rl's TrafficSignal when available
    # (DQN/MP control), else from the active TLS program logic (fixed_ts actuated).
    try:
        all_phases = list(ts.all_phases); min_green = ts.min_green; yellow_time = ts.yellow_time
    except AttributeError:
        logics = inner.sumo.trafficlight.getAllProgramLogics(TARGET_TLS)
        active = next((L for L in logics if L.programID == prog_id), logics[-1])
        all_phases = list(active.phases); yellow_time = 3
        # For a fixed actuated program, check (b)'s minimum-green threshold is the
        # program's OWN guarantee = the smallest minDur among green phases (y3s tram
        # phase has minDur=5, below the RL env's min_green=10), not the RL value.
        green_mindurs = [ph.minDur for ph in all_phases
                         if ("y" not in ph.state.lower()) and any(c in "Gg" for c in ph.state)
                         and getattr(ph, "minDur", 0)]
        min_green = int(min(green_mindurs)) if green_mindurs else 10
    if mp_ctrl is not None:
        mp_ctrl.reset()
    done = False
    while not done:
        if controller == "v2mg40":
            action, _ = model.predict(obs, deterministic=True, apply_tram_force=True)
            action = int(action)
        elif controller == "maxpressure":
            action = mp_ctrl.select_action()
        else:
            action = 0
        obs, _, term, trunc, _ = env.step(action)
        if mp_ctrl is not None:
            mp_ctrl.after_step()
        done = term or trunc
    env.close()

    _integrity(frames, all_phases, min_green, f"{label}/{controller}")
    meta = {"controller": controller, "max_green": max_green, "yellow_time": yellow_time,
            "min_green": min_green, "delta_time": 5, "program_id": prog_id,
            "tram_length_m": TRAM_LEN_M, "tram_length_provisional": True,
            "record_start": rec_start, "record_end": rec_end, "snapshot_interval_s": 1,
            "scenario": label, "routes": route_files, "tram_route": "generated_08:00-09:00"}
    return frames, meta


def extract_geometry():
    net = sumolib.net.readNet(NET_FILE, withPrograms=True, withInternal=True)
    APPROACH = ["91763916#5","963338738#0","336112873#4","91763930#2","963340891#3","963340892#11"]
    DEPART   = ["91763916#7","963338738#3","336112873#8","91763930#6","963340891#6","963340892#14"]
    TRAM_EDGES = ["963340892#11","963340892#14","963340892#16","963340892#17",
                  "963340891#3","963340891#6","963340891#8","963340891#9"]
    def eg(eid, role):
        try: e = net.getEdge(eid)
        except Exception: return None
        return {"edge_id": eid, "role": role,
                "lanes": [{"lane_id": l.getID(), "shape": [[round(x,1),round(y,1)] for x,y in l.getShape()]} for l in e.getLanes()]}
    edges = [g for eid in APPROACH if (g:=eg(eid,"approach"))]
    edges += [g for eid in DEPART if (g:=eg(eid,"departure"))]
    seen = {e["edge_id"] for e in edges}
    edges += [g for eid in TRAM_EDGES if eid not in seen and (g:=eg(eid,"tram"))]
    tls = net.getTLS(TARGET_TLS)
    link_lane_map = [{"link_index": int(li), "from_lane": fl.getID(), "to_lane": tl.getID()}
                     for fl, tl, li in sorted(tls.getConnections(), key=lambda c: c[2])]
    stop_lines = {lid: [round(net.getLane(lid).getShape()[-1][0],1), round(net.getLane(lid).getShape()[-1][1],1)]
                  for lid in CONTROLLED_LANES}
    return {"junction_id": TARGET_TLS, "junction_x": round(JX,2), "junction_y": round(JY,2),
            "bbox_half": BBOX_HALF, "edges": edges, "controlled_lanes": CONTROLLED_LANES,
            "link_lane_map": link_lane_map, "stop_line_positions": stop_lines,
            "tram_edges": TRAM_EDGES}


def main():
    ev.golden_check(verbose=True)
    print("\n[geometry] with tram edges ...", flush=True)
    geom = extract_geometry()
    gp = OUT / "replay_geometry.json"
    gp.write_text(json.dumps(geom, indent=2))
    print(f"  saved {gp.name} ({gp.stat().st_size//1024} KB; edges={len(geom['edges'])}, tram_edges={len(geom['tram_edges'])})")

    tram = ev.generate_tram_routes("08:00", "09:00")
    SCEN = [
        ("normal_1x", [PASS_ROUTE], 1, 600, 605),
        ("rush_3x",   [RUSH3X_ROUTE], 1, 600, 605),
        ("ambulance", [PASS_ROUTE, AMB_ROUTE], 425, 545, 555),
    ]
    for controller in ["v2mg40", "maxpressure", "actuated_y3s"]:
        for label, routes, rs, re, se in SCEN:
            outp = OUT / f"replay_{label}_{controller}.json"
            if outp.exists():
                print(f"    skip {outp.name} (exists)", flush=True); continue
            frames, meta = run_scenario(controller, routes, tram, rs, re, se, label)
            outp.write_text(json.dumps({"meta": meta, "frames": frames}, separators=(",", ":")))
            print(f"    saved {outp.name} ({outp.stat().st_size//1024} KB)", flush=True)
    try: os.unlink(tram)
    except OSError: pass
    print("\nDONE. PROVISIONAL: tram_length_m=33 not verified for T3 Antalya.")


if __name__ == "__main__":
    main()

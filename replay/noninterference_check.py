"""
noninterference_check.py (branch replay-export) — STEP 3. For 3 episodes (RL and MP+pTSP, incl. one
with an ambulance) run the existing evaluation driver with the recording hook OFF and ON and confirm
car E3, tram delay, arrived counts, gridlock, collisions and ambulance time-loss are identical ON vs
OFF, and identical to the stored per-episode result (Study D test / ambulance study). STOP (exit 1)
on any mismatch. Read-only.
"""
from __future__ import annotations
import os, sys, json
from pathlib import Path
REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO/"rl"))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import pandas as pd
import evaluation as ev
import eval_v2net as E2
from eval_v2net_c import V2SNET, JCD_FREE_SPD
from masked_dqn import MaskedDQN
from mp_ptsp import MPPTSPController
from sumo_rl import SumoEnvironment
import make_v2_demand
import eval_ambulance_final as AF

OVERLAY = "--collision.check-junctions true --collision.action warn"
RLMODEL = REPO/"rl"/"models"/"final"/"V3bD_w30_mg60_s0.zip"
LEVELNUM = {"1x": 1.0, "2x": 2.0, "3x": 3.0}
TMP = Path(os.environ.get("REPLAY_TMP", "/tmp/replay_work")); TMP.mkdir(parents=True, exist_ok=True)


def demand(dens, seed):
    out = TMP/"replay_demand"; out.mkdir(parents=True, exist_ok=True)
    f = out/f"gen_{LEVELNUM[dens]}_{seed}.rou.xml"
    if not f.exists():
        make_v2_demand.generate(LEVELNUM[dens], seed, str(f))
    return str(f)


class Rec:
    def __init__(self):
        self.teleports = set(); self.collisions = 0; self.n = 0
    def record(self, sumo):
        self.n += 1
        try:
            for v in sumo.simulation.getStartingTeleportIDList():
                self.teleports.add(v)
            self.collisions += len(sumo.simulation.getCollisions())
        except Exception:
            pass


def run_non_amb(controller, dens, seed, window):
    route = demand(dens, seed); tram = E2.TRAM[window]
    common = dict(net_file_override=V2SNET, route_file_override=route, jcd_free_spd=JCD_FREE_SPD,
                  all_red_s=3, decision_mode="green_only", extra_sumo_args=OVERLAY)
    if controller == "RL":
        mdl = MaskedDQN.load(str(RLMODEL))
        r = ev.run_episode("dqn", dens, seed, tram, model=mdl, tram_service_mask=True,
                           tram_t_max=60.0, max_green=60, tram_force=True, obs_outgoing=False, **common)
    else:
        mp = MPPTSPController(200.0, 10, 60, 5, mode="headlink", D=100.0)
        r = ev.run_episode("maxpressure", dens, seed, tram, mp_ctrl=mp, tram_service_mask=False,
                           max_green=60, tram_force=False, **common)
    import xml.etree.ElementTree as ET
    n_sched = len(ET.parse(demand(dens, seed)).getroot().findall("vehicle"))
    return {"car_e3": r["e3_mean"], "tram_delay": r["tram_delay_mean"],
            "n_arrived_cars": int(r["n_arrived_cars"]),
            "gridlock": int(r["n_arrived_cars"] < 0.9 * n_sched),
            "amb_timeloss": None}


def run_amb(controller, dens, seed, window, approach):
    tmp = TMP/"ni_amb_tmp"
    for sub in ("", "per_episode", "demand", "amb", "events"):
        (tmp/sub).mkdir(parents=True, exist_ok=True)
    AF.OUTD = tmp
    ctrl = "V3bD_w30_mg60_s0" if controller == "RL" else "MPpTSP"
    row, gi, amb_rows = AF.run_one(ctrl, dens, True, seed, window, approach)
    return {"car_e3": float(row["car_e3"]), "tram_delay": float(row["tram_delay"]),
            "n_arrived_cars": int(row["n_cars"]), "gridlock": int(row["gridlock"]),
            "amb_timeloss": float(row["amb_timeloss_zone"])}


def with_hook(fn, *args):
    rec = Rec(); orig = SumoEnvironment._sumo_step
    def rec_step(self):
        orig(self); s = getattr(self, "sumo", None)
        if s is not None:
            rec.record(s)
    SumoEnvironment._sumo_step = rec_step
    try:
        m = fn(*args)
    finally:
        SumoEnvironment._sumo_step = orig
    return m, rec


EPISODES = [
    dict(name="RL 1x 8001 (no amb)", fn="non", controller="RL", dens="1x", seed=8001, window="0809",
         stored="study_d/test/per_episode/V3bD_w30_mg60_s0_1x_8001_0809_episode.csv"),
    dict(name="MPpTSP 2x 8001 (no amb)", fn="non", controller="MPpTSP", dens="2x", seed=8001, window="0809",
         stored="study_d/test/per_episode/ptsp_mg60_D100_2x_8001_0809_episode.csv"),
    dict(name="RL 2x 9021 baha_north (amb on)", fn="amb", controller="RL", dens="2x", seed=9021,
         window="0809", approach="baha_north",
         stored="ambulance_final/per_episode/V3bD_w30_mg60_s0_2x_on_9021_0809_baha_north.csv"),
]


def main():
    all_ok = True
    report = []
    for ep in EPISODES:
        if ep["fn"] == "non":
            off = run_non_amb(ep["controller"], ep["dens"], ep["seed"], ep["window"])
            on, rec = with_hook(run_non_amb, ep["controller"], ep["dens"], ep["seed"], ep["window"])
        else:
            off = run_amb(ep["controller"], ep["dens"], ep["seed"], ep["window"], ep["approach"])
            on, rec = with_hook(run_amb, ep["controller"], ep["dens"], ep["seed"], ep["window"], ep["approach"])
        st = pd.read_csv(REPO/"rl"/"results"/ep["stored"]).iloc[0].to_dict()
        # ON vs OFF
        on_off = all(abs((on[k] or 0) - (off[k] or 0)) < 1e-9 if isinstance(on[k], float) else on[k] == off[k]
                     for k in ("car_e3", "tram_delay", "n_arrived_cars", "gridlock", "amb_timeloss"))
        # vs stored
        def close(a, b):
            return abs(float(a) - float(b)) < 1e-4
        vs_stored = (close(on["car_e3"], st["car_e3"]) and close(on["tram_delay"], st["tram_delay"]))
        vs_stored = vs_stored and (int(st.get("n_arrived_cars", st.get("n_cars", -1))) == on["n_arrived_cars"])
        vs_stored = vs_stored and (int(st["gridlock"]) == on["gridlock"])
        if on["amb_timeloss"] is not None and "amb_timeloss_zone" in st:
            vs_stored = vs_stored and close(on["amb_timeloss"], st["amb_timeloss_zone"])
        # collisions/teleports (recorder ON) vs stored
        st_coll = int(st.get("collisions", st.get("coll", 0)))
        st_tele = int(st.get("teleports", 0)) if "teleports" in st else None
        coll_ok = (rec.collisions == st_coll)
        tele_ok = (st_tele is None) or (len(rec.teleports) == st_tele)
        ok = on_off and vs_stored and coll_ok and tele_ok
        all_ok = all_ok and ok
        report.append({"episode": ep["name"], "ON": on, "OFF": off, "stored_car_e3": float(st["car_e3"]),
                       "stored_tram": float(st["tram_delay"]),
                       "rec_collisions": rec.collisions, "stored_collisions": st_coll,
                       "rec_teleports": len(rec.teleports), "stored_teleports": st_tele,
                       "ON==OFF": on_off, "==stored": vs_stored, "coll_ok": coll_ok, "tele_ok": tele_ok,
                       "PASS": ok})
    print(json.dumps(report, indent=1, default=str))
    (TMP/"noninterference.json").write_text(json.dumps(report, indent=1, default=str), encoding="utf-8", newline="\n")
    print("\nSTEP 3 NON-INTERFERENCE:", "PASS" if all_ok else "FAIL")
    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()

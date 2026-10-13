"""
safety_audit.py (branch safety-log) — STEP 2 hidden-conflict sensitivity audit (measurement
only; exploratory, no hypothesis verdicts). For each controller x density x seed x window on the
PTSP test demand (seeds 3001-3020, both windows, densities 1x/2x/3x), runs with detection-only
SUMO options `--collision.check-junctions true --collision.action warn` and captures:
  (a) junction-internal collision warnings (collisions on ':' lanes): per episode count + the
      involved link pair (from the internal-lane -> link map), and whether >=1 occurred;
  (b) "junction not cleared at green onset": at every green-phase onset, the number of vehicles
      still on internal lanes of links that were green in the previous phase and are red in the
      new phase.
Writes rl/results/safety_audit/audit_per_episode.csv and audit_summary.csv. Read-only w.r.t.
existing results.  NOTE: `--collision.action warn` suppresses the collision-resolution teleport,
so the 2 episodes that teleported under the experiments (mg40 2014/1700) are not re-perturbed
here (dynamics identity verified separately on a 0-teleport episode).
"""
from __future__ import annotations
import os, sys, types, csv, itertools
from collections import Counter
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import traci
import evaluation as ev, eval_v2net as E2
from eval_v2net_c import V2SNET, JCD_FREE_SPD
from masked_dqn import MaskedDQN
from max_pressure import MaxPressureController
from mp_tsp import MPTSPController
from mp_ptsp import MPPTSPController
from sumo_rl import SumoEnvironment
from approach_defs import TARGET_TLS, GREEN_PHASE_STATES, LINK_MOVEMENTS
import eval_ptsp as EP

REPO = Path(__file__).resolve().parents[2]
OUTD = REPO/"rl"/"results"/"safety_audit"; OUTD.mkdir(parents=True, exist_ok=True)
AUDIT = "--collision.check-junctions true --collision.action warn"
GREEN = {p: [k for k in range(len(s)) if s[k] in "Gg"] for p, s in GREEN_PHASE_STATES.items()}

def build_imap(sumo):
    links = sumo.trafficlight.getControlledLinks(TARGET_TLS); imap = {}
    for k, grp in enumerate(links):
        if not grp: continue
        stack = [grp[0][2]]; seen = set()
        while stack:
            ln = stack.pop()
            if ln in seen or not ln.startswith(":"): continue
            seen.add(ln); imap[ln] = k
            try:
                for nx in sumo.lane.getLinks(ln):
                    if nx[0].startswith(":"): stack.append(nx[0])
                    if len(nx) > 4 and nx[4] and nx[4].startswith(":"): stack.append(nx[4])
            except Exception: pass
    return imap

def make_ctrl(label):
    mg = 60 if "mg60" in label else 40
    if label == "V3bmg60_s0": return ("rl", 60, "V3bmg60_s0_ck_200000.zip")
    if label == "ptsp_mg60_D50": return ("ctrl", 60, MPPTSPController(200.0,10,60,5,mode="headlink",D=50.0))
    if label == "mptsp_mg60":    return ("ctrl", 60, MPTSPController(200.0,10,60,5,mode="headlink"))
    if label == "maxpressure_mg40": return ("ctrl", 40, MaxPressureController(200.0,10,40,5,mode="headlink"))
    if label == "maxpressure_mg60": return ("ctrl", 60, MaxPressureController(200.0,10,60,5,mode="headlink"))
    raise ValueError(label)

def run(label, density, seed, window):
    kind, mg, obj = make_ctrl(label)
    route = EP.demand_file(density, seed)
    rec = {"imap": None, "internal_coll": [], "last_green": None, "notclear_onsets": 0, "notclear_veh": 0}
    orig = SumoEnvironment._sumo_step
    def _p(self):
        orig(self); s = getattr(self, "sumo", None)
        if s is None: return
        try:
            if rec["imap"] is None: rec["imap"] = build_imap(s)
            imap = rec["imap"]
            st = s.trafficlight.getRedYellowGreenState(TARGET_TLS)
            cur = next((p for p, g in GREEN_PHASE_STATES.items() if st == g), None)
            # internal collisions
            for c in s.simulation.getCollisions():
                lane = getattr(c, "lane", "")
                if lane.startswith(":"):
                    def kof(vid):
                        try: return imap.get(s.vehicle.getLaneID(vid))
                        except Exception: return None
                    ka = kof(getattr(c,"collider","")); kb = kof(getattr(c,"victim",""))
                    if ka is None: ka = imap.get(lane)
                    rec["internal_coll"].append((ka, kb))
            # green onset: current is a green phase, different from the last green phase
            if cur is not None and rec["last_green"] is not None and cur != rec["last_green"]:
                red_now = set(GREEN[rec["last_green"]]) - set(GREEN[cur])  # links that turned red
                if red_now:
                    n = 0
                    for ln, k in imap.items():
                        if k in red_now:
                            try: n += s.lane.getLastStepVehicleNumber(ln)
                            except Exception: pass
                    if n > 0:
                        rec["notclear_onsets"] += 1; rec["notclear_veh"] += n
            if cur is not None: rec["last_green"] = cur
        except Exception: pass
    SumoEnvironment._sumo_step = _p
    try:
        common = dict(net_file_override=V2SNET, route_file_override=route, jcd_free_spd=JCD_FREE_SPD,
                      extra_sumo_args=AUDIT)
        if kind == "rl":
            m = MaskedDQN.load(str(REPO/"rl"/"models"/"final"/obj))
            outg = int(m.observation_space.shape[0]) > 29
            ev.run_episode("dqn", density, seed, E2.TRAM[window], model=m, tram_service_mask=True,
                           tram_t_max=60.0, max_green=mg, tram_force=True, obs_outgoing=outg, **common)
        else:
            ev.run_episode("maxpressure", density, seed, E2.TRAM[window], mp_ctrl=obj,
                           tram_service_mask=False, max_green=mg, tram_force=False, **common)
    finally:
        SumoEnvironment._sumo_step = orig
    pairs = Counter(tuple(sorted((a if a is not None else -1, b if b is not None else -1)))
                    for a, b in rec["internal_coll"])
    return {"label": label, "density": density, "seed": seed, "window": window,
            "internal_collisions": len(rec["internal_coll"]),
            "link_pairs": ";".join(f"{a}-{b}x{n}" for (a,b),n in pairs.items()),
            "notclear_onsets": rec["notclear_onsets"], "notclear_vehicles": rec["notclear_veh"]}

def main():
    ctrls = ["V3bmg60_s0","ptsp_mg60_D50","mptsp_mg60","maxpressure_mg40","maxpressure_mg60"]
    dens = ["1x","2x","3x"]; rows = []
    for L in ctrls:
        for D in dens:
            for seed in range(3001, 3021):
                for w in ["0809","1700"]:
                    rows.append(run(L, D, seed, w))
    import pandas as pd
    df = pd.DataFrame(rows); df.to_csv(OUTD/"audit_per_episode.csv", index=False)
    agg = []
    for L in ctrls:
        for D in dens:
            g = df[(df.label==L)&(df.density==D)]
            pairs = Counter()
            for s in g.link_pairs:
                for tok in (s.split(";") if s else []):
                    lp,_,n = tok.partition("x"); pairs[lp]+=int(n) if n else 1
            agg.append({"controller":L,"density":D,"n_episodes":len(g),
                        "eps_with_internal_coll":int((g.internal_collisions>0).sum()),
                        "total_internal_coll":int(g.internal_collisions.sum()),
                        "link_pairs":";".join(f"{k}:{v}" for k,v in pairs.most_common()),
                        "eps_with_notcleared":int((g.notclear_onsets>0).sum()),
                        "total_notclear_onsets":int(g.notclear_onsets.sum()),
                        "total_notclear_vehicles":int(g.notclear_vehicles.sum())})
    pd.DataFrame(agg).to_csv(OUTD/"audit_summary.csv", index=False)
    print("DONE", len(df), "episodes")
    for a in agg:
        print(f"  {a['controller']:16} {a['density']:3} intColl eps={a['eps_with_internal_coll']:2} tot={a['total_internal_coll']:3} | "
              f"notCleared eps={a['eps_with_notcleared']:2} onsets={a['total_notclear_onsets']:3} veh={a['total_notclear_vehicles']:4} | pairs={a['link_pairs']}")

if __name__ == "__main__":
    main()

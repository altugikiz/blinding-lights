"""
tsp_gridlock.py (branch tsp-diag) — D3 read-only: cause of each gridlocked TSP episode.
Re-runs ONLY the gridlocked episodes from rl/results/tsp/per_episode.csv (all controllers),
same settings as PROTOCOL_TSP.md, with per-second instrumentation (monkeypatch of
SumoEnvironment._sumo_step, shared files untouched). For each: which approach/lane spilled
back first (earliest sustained saturation: halting ≥ 90% of the approach's car-lane capacity
for ≥ 30 s), its onset time, and whether a FORCED tram phase (phase 1 forced by wait ≥ 60 s)
started within the 120 s preceding that onset. Determinism: the car E3 of each re-run must
match per_episode.csv. Writes rl/results/tsp_diag/gridlock_causes.csv.
"""
from __future__ import annotations
import os, sys, types
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))

import numpy as np, pandas as pd
import evaluation as ev
import eval_v2net as E2
from eval_v2net_c import V2SNET, JCD_FREE_SPD
from masked_dqn import MaskedDQN
from max_pressure import MaxPressureController
from mp_tsp import MPTSPController, T_MAX
from sumo_rl import SumoEnvironment
from approach_defs import TARGET_TLS, GREEN_PHASE_STATES, APPROACHES
from tls_env import ZoneFeatureComputer
import eval_tsp as ET

REPO = Path(__file__).resolve().parents[2]
DELTA = 5; PHASE1 = GREEN_PHASE_STATES[1]; MIN_GAP = 2.5
WIN_INT = {809: "0809", 1700: "1700"}
HAS_RULE = {"mptsp_mg40", "mptsp_mg60", "mptspfull_mg40", "mptspfull_mg60"}

def _ctor(label, mg):
    if label.startswith("mptspfull"): return MPTSPController(200.0,10,mg,5,mode="full")
    if label.startswith("mptsp"):     return MPTSPController(200.0,10,mg,5,mode="headlink")
    if label.startswith("mpfull"):    return MaxPressureController(200.0,10,mg,5,mode="full")
    if label.startswith("maxpressure"):return MaxPressureController(200.0,10,mg,5,mode="headlink")
    return None


def run(label, density, seed, window):
    mg = 60 if "mg60" in label else 40
    route = ET.demand_file(density, seed)
    rec = {"halt": {a: {} for a in APPROACHES}, "state": {}, "decwait": {}}
    zf = {"obj": None, "ws": {}}
    orig = SumoEnvironment._sumo_step
    def _p(self):
        orig(self)
        s = getattr(self, "sumo", None)
        if s is None: return
        try:
            t = int(s.simulation.getTime())
            if zf["obj"] is None: zf["obj"]=ZoneFeatureComputer(s); zf["obj"].initialize()
            rec["state"][t] = s.trafficlight.getRedYellowGreenState(TARGET_TLS)
            if t % DELTA == 0:
                rec["decwait"][t] = zf["obj"].tram_max_stopline_wait(zf["ws"], DELTA)
            for a, ap in APPROACHES.items():
                h = sum(s.lane.getLastStepHaltingNumber(l) for l in ap.lanes)
                rec["halt"][a][t] = h
        except Exception: pass
    SumoEnvironment._sumo_step = _p
    try:
        common = dict(net_file_override=V2SNET, route_file_override=route, jcd_free_spd=JCD_FREE_SPD)
        if label == "V3bmg60_s0":
            m = MaskedDQN.load(str(REPO/"rl"/"models"/"final"/"V3bmg60_s0_ck_200000.zip"))
            r = ev.run_episode("dqn", density, seed, E2.TRAM[window], model=m, tram_service_mask=True,
                               tram_t_max=60.0, max_green=mg, tram_force=True, obs_outgoing=True, **common)
        else:
            mp = _ctor(label, mg)
            r = ev.run_episode("maxpressure", density, seed, E2.TRAM[window], mp_ctrl=mp,
                               tram_service_mask=False, max_green=mg, tram_force=False, **common)
    finally:
        SumoEnvironment._sumo_step = orig
    # per-approach car-lane capacity (200 m zone proxy: sum lane_len/(MIN_GAP+5))
    cap = {a: max(1.0, sum(min(ap.length_m,200.0)/(MIN_GAP+5.0) for _ in ap.lanes)) for a,ap in APPROACHES.items()}
    secs = sorted(rec["state"])
    onset = {}
    for a in APPROACHES:
        h = rec["halt"][a]; thr = 0.9*cap[a]; run0=None; on=None
        for t in secs:
            if h.get(t,0) >= thr:
                run0 = t if run0 is None else run0
                if t-run0 >= 30: on=run0; break
            else:
                run0=None
        onset[a]=on
    first = min((a for a in onset if onset[a] is not None), key=lambda a: onset[a], default=None)
    first_t = onset[first] if first else None
    # forced phase-1 start within 120 s before onset
    p1_starts=[]; prev=None
    for t in secs:
        st=rec["state"][t]
        if st==PHASE1 and prev!=PHASE1: p1_starts.append(t)
        prev=st
    def wait_at(t):
        c=[d for d in sorted(rec["decwait"]) if d<=t]; return rec["decwait"][c[-1]] if c else 0.0
    forced_before=False; forced_t=None
    if first_t is not None and label in HAS_RULE:
        for t0 in p1_starts:
            if first_t-120 <= t0 <= first_t and wait_at(t0) >= T_MAX:
                forced_before=True; forced_t=t0; break
    return r, dict(first_spillback_approach=first, onset_s=first_t,
                   forced_tram_before_120s=("yes" if forced_before else ("no" if label in HAS_RULE else "n/a(no rule)")),
                   forced_tram_t=forced_t, n_arrived_cars=r["n_arrived_cars"])


def main():
    pe = pd.concat([pd.read_csv(f) for f in (REPO/"rl"/"results"/"tsp"/"per_episode").glob("*_episode.csv")],
                   ignore_index=True)
    gl = pe[pe.gridlock==1]
    refk = {(r.label,r.density,int(r.seed),int(r.window)): float(r.car_e3) for r in pe.itertuples()}
    rows=[]; mism=0
    for e in gl.itertuples():
        w = WIN_INT[int(e.window)]
        r, d = run(e.label, e.density, int(e.seed), w)
        ok = abs(refk[(e.label,e.density,int(e.seed),int(e.window))] - r["e3_mean"]) < 1e-6
        if not ok: mism+=1
        rows.append(dict(label=e.label,density=e.density,seed=int(e.seed),window=int(e.window),
                         start_window=w, car_e3=r["e3_mean"], det_match=int(ok), **d))
        print(f"{e.label:15} {e.density:5} s{int(e.seed)}/{int(e.window):4} "
              f"spill={d['first_spillback_approach']}@{d['onset_s']} forced_tram_before={d['forced_tram_before_120s']} match={ok}")
    outd=REPO/"rl"/"results"/"tsp_diag"; outd.mkdir(parents=True,exist_ok=True)
    pd.DataFrame(rows).to_csv(outd/"gridlock_causes.csv",index=False)
    print(f"\nDETERMINISM: {len(rows)-mism}/{len(rows)} match per_episode car E3")
    print(f"forced tram phase within 120s before spillback: "
          f"{sum(1 for r in rows if r['forced_tram_before_120s']=='yes')}/"
          f"{sum(1 for r in rows if r['forced_tram_before_120s'] in ('yes','no'))} rule-controllers")


if __name__ == "__main__":
    main()

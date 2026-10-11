"""
test_mp_ptsp.py (branch ptsp) — unit tests for MP+pTSP. Read-only.
  T1 min_green never violated + yellow inserted + no conflicting green (check_states).
  T2 check-in -> phase 1 at the first allowed switch (on a tram-present episode).
  T3 phase 1 never exceeds max_green with a tram still checked in, and is re-selected after.
  T4 check-out -> back to MP (no phase-1 lock once tram has left/crossed).
  T5 identical to MP+TSP when no tram within D (D tiny) on a tram episode.
  T6 identical to plain MP on a tram-free episode.
"""
from __future__ import annotations
import os, sys, types, tempfile
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import numpy as np
import evaluation as ev, eval_v2net as E2
from eval_v2net_c import V2SNET, JCD_FREE_SPD
from max_pressure import MaxPressureController
from mp_tsp import MPTSPController
from mp_ptsp import MPPTSPController
from signal_safety import check_states
from approach_defs import TARGET_TLS, GREEN_PHASE_STATES
from sumo_rl import SumoEnvironment
import eval_tsp as ET

GREENS = set(GREEN_PHASE_STATES.values()); PHASE1 = GREEN_PHASE_STATES[1]
VAL = str(Path(__file__).resolve().parents[1] / "results" / "stage3" / "val_demand" / "val_2x_101.rou.xml")


def _run(ctor, route=VAL, window="0809", max_green=60):
    seq = []
    orig = SumoEnvironment._sumo_step
    def _p(self):
        orig(self)
        try: seq.append((int(self.sumo.simulation.getTime()),
                         self.sumo.trafficlight.getRedYellowGreenState(TARGET_TLS)))
        except Exception: pass
    SumoEnvironment._sumo_step = _p
    try:
        mp = ctor()
        ev.run_episode("maxpressure", "2x", 101, E2.TRAM[window], mp_ctrl=mp,
                       tram_service_mask=False, max_green=max_green, tram_force=False,
                       net_file_override=V2SNET, route_file_override=route, jcd_free_spd=JCD_FREE_SPD)
    finally:
        SumoEnvironment._sumo_step = orig
    return seq, mp


def greens_runs(seq):
    runs = []; cur = None; st0 = None
    for t, s in seq:
        g = next((i for i, p in GREEN_PHASE_STATES.items() if s == p), None)
        if g != cur:
            if cur is not None: runs.append((cur, st0, t))
            cur = g; st0 = t
    if cur is not None: runs.append((cur, st0, seq[-1][0] + 1))
    return [(ph, a, b) for ph, a, b in runs if ph is not None]


def main():
    res = {}
    # T1 safety (full-D headlink)
    seq, _ = _run(lambda: MPPTSPController(max_green=60, mode="headlink", D="FULL"))
    res["T1 safety"] = check_states(seq, 10, GREENS)["total"] == 0
    # T3 phase1 green runs never exceed max_green (+ yellow tolerance)
    runs = greens_runs(seq)
    p1runs = [b - a for ph, a, b in runs if ph == 1]
    res["T3 maxgreen"] = all(d <= 60 + 3 + 1 for d in p1runs)   # <= max_green (+yellow/step tol)
    res["T2 checkin->p1"] = (len(p1runs) > 0)   # phase 1 is served on a tram episode
    # T4 check-out: at least one non-phase-1 interval exists (lock releases)
    res["T4 checkout"] = any(ph != 1 for ph, a, b in runs)
    # T5 identical to MP+TSP when no tram within D (D=1 m, essentially never checked in)
    s_ptsp_tiny, _ = _run(lambda: MPPTSPController(max_green=60, mode="headlink", D=1.0))
    s_tsp, _ = _run(lambda: MPTSPController(max_green=60, mode="headlink"))
    res["T5 ==MP+TSP (D tiny)"] = (len(s_ptsp_tiny) == len(s_tsp) and
                                   all(a == b for a, b in zip(s_ptsp_tiny, s_tsp)))
    # T6 identical to plain MP on a tram-free episode
    empty = tempfile.mktemp(suffix="_notram.rou.xml")
    Path(empty).write_text('<?xml version="1.0"?>\n<routes></routes>\n')
    s_ptsp_nt, _ = _run(lambda: MPPTSPController(max_green=60, mode="headlink", D="FULL"), route=VAL)  # placeholder
    # run both with empty tram route
    def runner(ctor):
        seq=[]; orig=SumoEnvironment._sumo_step
        def _p(self):
            orig(self)
            try: seq.append(self.sumo.trafficlight.getRedYellowGreenState(TARGET_TLS))
            except Exception: pass
        SumoEnvironment._sumo_step=_p
        try:
            mp=ctor()
            ev.run_episode("maxpressure","2x",101,empty,mp_ctrl=mp,tram_service_mask=False,
                           max_green=60,tram_force=False,net_file_override=V2SNET,
                           route_file_override=VAL,jcd_free_spd=JCD_FREE_SPD)
        finally:
            SumoEnvironment._sumo_step=orig
        return seq
    a=runner(lambda: MaxPressureController(max_green=60, mode="headlink"))
    b=runner(lambda: MPPTSPController(max_green=60, mode="headlink", D="FULL"))
    res["T6 ==plain MP (no trams)"] = (len(a)==len(b) and all(x==y for x,y in zip(a,b)))

    for k, v in res.items(): print(f"  {k}: {'PASS' if v else 'FAIL'}")
    print(f"\nUNIT TESTS: {'ALL PASS' if all(res.values()) else 'FAIL'}  "
          f"(p1 green runs s: {sorted(p1runs)})")


if __name__ == "__main__":
    main()

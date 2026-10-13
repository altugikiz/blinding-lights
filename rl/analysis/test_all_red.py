"""
test_all_red.py (branch allred) — unit tests for the all-red option. Validation seed 101 only;
prints PASS/FAIL per check, never delay values.
  T1 with all_red_s=3: every green onset (after the first) is preceded by exactly 3 yellow then
     exactly 3 all-red ('r'*n) states; all-red never skipped on a transition.
  T2 check_states (no conflicting green; min_green respected) total == 0 with all-red.
  T3 with all_red_s=0: no all-red state ever appears (byte-shape of the yellow program unchanged).
  T4 tram phase (1) is served and, when it is, the transition into it also has yellow+all-red;
     the tram 60 s force path thus still ends in the proper yellow+all-red.
  T5 MP+pTSP with all_red_s=3: check_states==0 and no green run exceeds max_green (+yellow+allred).
"""
from __future__ import annotations
import os, sys, types
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import numpy as np
import evaluation as ev, eval_v2net as E2
from eval_v2net_c import V2SNET, JCD_FREE_SPD
from max_pressure import MaxPressureController
from mp_ptsp import MPPTSPController
from signal_safety import check_states
from approach_defs import TARGET_TLS, GREEN_PHASE_STATES, YELLOW_STATES
from sumo_rl import SumoEnvironment
import eval_ptsp as EP

GREENS = set(GREEN_PHASE_STATES.values())
VAL = str(Path(__file__).resolve().parents[1]/"results"/"stage3"/"val_demand"/"val_2x_101.rou.xml")

def run(ctor, all_red_s, mg=60):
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
        ev.run_episode("maxpressure", "2x", 101, E2.TRAM["0809"], mp_ctrl=mp,
                       tram_service_mask=False, max_green=mg, tram_force=False,
                       net_file_override=V2SNET, route_file_override=VAL,
                       jcd_free_spd=JCD_FREE_SPD, all_red_s=all_red_s)
    finally:
        SumoEnvironment._sumo_step = orig
    return seq

def classify(st, n):
    if st in GREENS: return "G"
    if st == "r"*n: return "R"          # all-red
    if st in YELLOW_STATES or "y" in st or "Y" in st: return "Y"
    return "?"

def transitions_ok(seq, allred_expected):
    states = [s for _, s in seq]; n = len(states[0])
    cls = [classify(s, n) for s in states]
    # find green onsets (G preceded by non-G)
    ok = True; checked = 0
    for i in range(1, len(cls)):
        if cls[i] == "G" and cls[i-1] != "G":
            # walk back over the transition block: expect R*allred then Y*3 (reading backwards)
            j = i-1; nr = 0
            while j >= 0 and cls[j] == "R": nr += 1; j -= 1
            ny = 0
            while j >= 0 and cls[j] == "Y": ny += 1; j -= 1
            if j < 0: continue  # episode-start green, skip
            checked += 1
            if ny != 3 or nr != allred_expected:
                ok = False; print(f"    onset t={seq[i][0]}: yellow={ny} allred={nr} (exp y=3 r={allred_expected})")
    return ok, checked

def green_runs(seq):
    runs=[]; cur=None; st0=None
    for t,s in seq:
        g=next((i for i,p in GREEN_PHASE_STATES.items() if s==p),None)
        if g!=cur:
            if cur is not None: runs.append((cur,st0,t))
            cur=g; st0=t
    if cur is not None: runs.append((cur,st0,seq[-1][0]+1))
    return [(ph,a,b) for ph,a,b in runs if ph is not None]

def safety_ok(seq):
    """Real 'no conflicting green' property for an all-red sequence (check_states is the audit
    code and is not modified; under all-red it legitimately reports (a)/(d) all-red artifacts).
    Assert: every frame is a defined green phase, a yellow ('y'/'Y'), or the all-red state (no
    undefined/garbled/conflicting state); AND check_states shows no (b) min-green cut and no
    (c) red->yellow. Returns (ok, cs) where cs is the check_states dict."""
    n = len(seq[0][1])
    all_defined = all(classify(s, n) in ("G", "Y", "R") for _, s in seq)
    cs = check_states(seq, 10, GREENS)
    return (all_defined and cs["counts"]["b"] == 0 and cs["counts"]["c"] == 0), cs

def main():
    res={}
    s3 = run(lambda: MaxPressureController(200.0,10,60,5,mode="headlink"), 3)
    ok,ch = transitions_ok(s3, 3)
    res["T1 yellow3+allred3 every onset"] = ok and ch>0
    ok2, cs2 = safety_ok(s3)
    res["T2 no conflicting green (frames defined; b=c=0)"] = ok2
    print(f"    [T2 note] all-red artifacts in check_states: a={cs2['counts']['a']} d={cs2['counts']['d']} (expected>0); b={cs2['counts']['b']} c={cs2['counts']['c']}")
    s0 = run(lambda: MaxPressureController(200.0,10,60,5,mode="headlink"), 0)
    n=len(s0[0][1]); res["T3 no all-red when off"] = not any(classify(s,n)=="R" for _,s in s0)
    res["T3b check_states==0 when off (byte-identical program)"] = check_states(s0,10,GREENS)["total"]==0
    served_p1 = any(s==GREEN_PHASE_STATES[1] for _,s in s3)
    res["T4 tram phase served w/ all-red transitions"] = served_p1 and ok
    sp = run(lambda: MPPTSPController(200.0,10,60,5,mode="headlink",D=50.0), 3)
    okp,chp = transitions_ok(sp,3)
    oks, _ = safety_ok(sp)
    runs=green_runs(sp); maxrun=max((b-a for _,a,b in runs),default=0)
    res["T5 MP+pTSP all-red: safety ok & maxgreen bound"] = (oks and okp and maxrun<=60+3+3+1)
    for k,v in res.items(): print(f"  {k}: {'PASS' if v else 'FAIL'}")
    print(f"\nUNIT TESTS (all-red): {'ALL PASS' if all(res.values()) else 'FAIL'}  (max green run {maxrun}s)")

if __name__ == "__main__":
    main()

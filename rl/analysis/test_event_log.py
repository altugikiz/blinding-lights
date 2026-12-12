"""
test_event_log.py (branch safety-log) — unit test for the collision/teleport event log.
Builds a tiny test-only network + route that forces a rear-end collision (follower with
emergencyDecel too low to stop behind a halted leader), runs SUMO with the SAME options as
run_episode (default collision.action=teleport, time-to-teleport=-1), captures events with the
SAME field-extraction code as evaluation.run_episode, writes an events CSV, and asserts exactly
one collision event row with the expected fields populated. Read-only w.r.t. the repo (writes
only to a tmp dir).
"""
from __future__ import annotations
import os, sys, csv, tempfile, subprocess
from pathlib import Path
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import traci
from sumo_bin import sumo_binary      # $SUMO_HOME/bin/<tool>, PATH only if SUMO_HOME is unset

TMP = Path(tempfile.mkdtemp(prefix="evt_test_"))
NOD = TMP/"n.nod.xml"; EDG = TMP/"n.edg.xml"; NET = TMP/"n.net.xml"; ROU = TMP/"n.rou.xml"
NOD.write_text('<nodes><node id="A" x="0" y="0"/><node id="B" x="300" y="0"/>'
               '<node id="D" x="600" y="0"/></nodes>')
EDG.write_text('<edges><edge id="AB" from="A" to="B" numLanes="1" speed="30"/>'
               '<edge id="BD" from="B" to="D" numLanes="1" speed="30"/></edges>')
subprocess.run([sumo_binary("netconvert"),"-n",str(NOD),"-e",str(EDG),"-o",str(NET)],
               check=True, capture_output=True)
# Deterministic rear-end collision: a stopped leader at 100 m, and a follower inserted ON TOP
# of it (same departPos, insertionChecks="none") -> immediate overlap -> one collision event.
ROU.write_text(
 '<routes>'
 '<route id="r" edges="AB BD"/>'
 '<vehicle id="leader" route="r" depart="0" departSpeed="0" departPos="100">'
 '  <stop lane="AB_0" startPos="98" endPos="102" duration="1000"/></vehicle>'
 '<vehicle id="foll1" route="r" depart="1" departSpeed="0" departPos="100" insertionChecks="none"/>'
 '</routes>')

COLL_OUT = TMP/"coll.xml"; ERRLOG = TMP/"sumo.log"; EVENTS = TMP/"events.csv"
cmd = [sumo_binary("sumo"),"-n",str(NET),"-r",str(ROU),"--no-step-log","true",
       "--time-to-teleport","-1",                 # same as sumo-rl (jam teleport off)
       "--collision-output",str(COLL_OUT),"--error-log",str(ERRLOG)]
# NOTE: collision.action left at its default (teleport), matching the project runs.
traci.start(cmd)
events=[]
def _vget(fn,vid,d=""):
    try: return fn(vid)
    except Exception: return d
t=0
while traci.simulation.getMinExpectedNumber()>0 and t<400:
    traci.simulationStep(); t=int(traci.simulation.getTime())
    for c in traci.simulation.getCollisions():
        events.append({"time":t,"event":"collision","collider":getattr(c,"collider",""),
            "victim":getattr(c,"victim",""),
            "collider_type":_vget(traci.vehicle.getTypeID,getattr(c,"collider","")),
            "victim_type":_vget(traci.vehicle.getTypeID,getattr(c,"victim","")),
            "lane":getattr(c,"lane",""),"pos":getattr(c,"pos",""),
            "collider_speed":_vget(traci.vehicle.getSpeed,getattr(c,"collider","")),
            "victim_speed":_vget(traci.vehicle.getSpeed,getattr(c,"victim","")),
            "collision_type":getattr(c,"type",getattr(c,"collisionType",""))})
    for vid in traci.simulation.getStartingTeleportIDList():
        events.append({"time":t,"event":"teleport_start","collider":vid,"victim":"",
            "collider_type":_vget(traci.vehicle.getTypeID,vid),"victim_type":"",
            "lane":_vget(traci.vehicle.getLaneID,vid),"pos":_vget(traci.vehicle.getLanePosition,vid),
            "collider_speed":_vget(traci.vehicle.getSpeed,vid),"victim_speed":"","collision_type":""})
traci.close()
cols=["time","event","collider","victim","collider_type","victim_type","lane","pos",
      "collider_speed","victim_speed","collision_type"]
with open(EVENTS,"w",newline="") as f:
    w=csv.DictWriter(f,fieldnames=cols); w.writeheader(); w.writerows(events)

coll=[e for e in events if e["event"]=="collision"]
print(f"events captured: {len(events)} ({len(coll)} collision, {len(events)-len(coll)} teleport_start)")
for e in coll: print("  collision:",{k:e[k] for k in ["time","collider","victim","lane","collision_type"]})
ok = (len(coll)==1 and coll[0]["collider"] and coll[0]["victim"] and coll[0]["lane"])
# also assert the events CSV was written with the header + rows
csv_ok = EVENTS.exists() and sum(1 for _ in open(EVENTS))==len(events)+1
print(f"collision rows == 1 with fields populated: {len(coll)==1 and bool(coll[0]['collider']) and bool(coll[0]['victim']) and bool(coll[0]['lane'])}")
print(f"events CSV written correctly: {csv_ok}")
print("UNIT TEST:", "PASS" if (ok and csv_ok) else "FAIL")
sys.exit(0 if (ok and csv_ok) else 1)

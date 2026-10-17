"""
eval_ambulance_final.py (branch ambulance-final) — ambulance-rule re-evaluation in the FINAL
reference configuration: v2s net, all_red_s=3, decision_mode=green_only, overlay
(--collision.check-junctions true --collision.action warn) + collision-output logging. One episode
per call. Controllers V3bD_w30_mg60_s0 (RL mask) and MP+pTSP mg60 D100 (MPPTSPController), rule
ON/OFF (action mode; OFF = ambulance present, no priority). Single ambulance per episode on one
approach (make_ambulance_v2), fixed depart from a deterministic (seed,window,approach) RNG in
[600,3000] s (D-b). Metrics: ambulance zone halt/timeloss (rule.amb_rows), car E3 & tram delay
(JunctionControlDelayTracker, excluding trams AND amb_), safety (check_states), green intervals,
arrival phase. Skip-if-complete: writes one per-episode CSV per tag.
"""
from __future__ import annotations
import os, sys, csv, types, argparse, random
from pathlib import Path
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import evaluation as ev
from env_config import EnvConfig
from tls_env import TLSEnv
from masked_dqn import MaskedDQN
from mp_ptsp import MPPTSPController
from sumo_rl import SumoEnvironment
from junction_control_delay import JunctionControlDelayTracker
from approach_defs import TARGET_TLS, GREEN_PHASE_STATES
from signal_safety import check_states
from ambulance_rule import AmbulanceRule
import eval_v2net as E2
from eval_v2net_c import V2SNET, JCD_FREE_SPD
import make_v2_demand, make_ambulance_v2 as MA

REPO = Path(__file__).resolve().parents[1]
OUTD = REPO/"rl"/"results"/"ambulance_final"; (OUTD/"per_episode").mkdir(parents=True, exist_ok=True)
(OUTD/"demand").mkdir(exist_ok=True); (OUTD/"amb").mkdir(exist_ok=True); (OUTD/"events").mkdir(exist_ok=True)
GREENS=set(GREEN_PHASE_STATES.values()); INV={s:p for p,s in GREEN_PHASE_STATES.items()}
LEVELNUM={"1x":1.0,"2x":2.0,"3x":3.0}
D_DETECT=200.0; H_HOLD=15.0
RLMODEL="models/final/V3bD_w30_mg60_s0.zip"
OVERLAY="--collision.check-junctions true --collision.action warn"
REQ_LINK={"baha_north":0,"meltem_east":5,"baha_south":12,"meltem_west":16}  # a representative link for arrival-phase

def demand(density,seed):
    out=OUTD/"demand"/f"gen_{LEVELNUM[density]}_{seed}.rou.xml"
    if not out.exists(): make_v2_demand.generate(LEVELNUM[density],seed,str(out))
    return str(out)

def amb_depart(seed,window,approach):
    rng=random.Random(f"{seed}|{window}|{approach}")
    return round(rng.uniform(600.0,3000.0),1)

def green_intervals(seq):
    out=[]; cur=None; dur=0
    for _,s in seq:
        g=INV.get(s)
        if g is not None and g==cur: dur+=1
        else:
            if cur is not None: out.append((cur,dur))
            cur=g if g is not None else None; dur=1 if g is not None else 0
    if cur is not None: out.append((cur,dur))
    return out

def run_one(controller, density, rule_on, seed, window, approach):
    dep=amb_depart(seed,window,approach)
    ambf=str(OUTD/"amb"/f"{approach}_{seed}_{dep}.rou.xml"); MA.generate(approach,dep,ambf)
    route=f"{demand(density,seed)},{ambf}"; tram=E2.TRAM[window]
    rule=AmbulanceRule(D=D_DETECT,H=H_HOLD,mode="action",enabled=rule_on)
    mg=60
    cfg=EnvConfig(obs_zone_m=200.0,reward_zone_m=200.0,enforce_max_green=True,max_green=mg,
                  min_green=10,yellow_time=3,delta_time=5,sim_seconds=3600,sumo_seed=seed,
                  use_trams=False,tram_service_mask=(controller=="V3bD_w30_mg60_s0"),tram_t_max=60.0,
                  all_red_s=3,decision_mode="green_only",reward_scale=1.0)
    env=TLSEnv(net_file=V2SNET,route_file=route,cfg=cfg,tram_route_file=tram)
    tag=f"{controller}_{density}_{'on' if rule_on else 'off'}_{seed}_{window}_{approach}"
    env._inner.additional_sumo_cmd=f"{OVERLAY} --collision-output {OUTD}/events/{tag}_coll.xml"
    if controller=="V3bD_w30_mg60_s0":
        model=MaskedDQN.load(str(REPO/"rl"/RLMODEL)); mp=None
        get_tram=lambda: getattr(env,"_tram_max_wait_s",0.0)>=60.0
    else:
        model=None; mp=MPPTSPController(zone_m=200.0,min_green=10,max_green=mg,delta_time=5,mode="headlink",D=100.0)
        get_tram=lambda: False
    jcd={"obj":None,"t":None}; states=[]; arr={"phase_at_det":None}
    orig=inner_step=env._inner._sumo_step.__func__
    def patched(self):
        orig(self); t=float(self.sumo.simulation.getTime())
        if jcd["obj"] is None: jcd["obj"]=JunctionControlDelayTracker(self.sumo,lane_free_spd=JCD_FREE_SPD)
        jcd["t"]=t; jcd["obj"].step(t)
        rule.observe(self.sumo,t,tram_waiting=get_tram())
        try:
            ryg=self.sumo.trafficlight.getRedYellowGreenState(TARGET_TLS); states.append((int(t),ryg))
            # arrival phase: at ambulance detection, is its req link green?
            r=rule.records.get(rule.active) if rule.active else None
            if arr["phase_at_det"] is None and r and r.detection_time is not None:
                lk=REQ_LINK[approach]; arr["phase_at_det"]=("green" if ryg[lk] in "Gg" else "red")
        except Exception: pass
    env._inner._sumo_step=types.MethodType(patched,env._inner)
    obs,_=env.reset()
    if mp is not None: mp.reset()
    done=False
    while not done:
        if model is not None:
            a,_=model.predict(obs,deterministic=True,apply_tram_force=True); a=int(a)
        else:
            a=int(mp.select_action())
        if rule_on:
            fp=rule.current_forced_phase()
            if fp is not None: a=int(fp)
        obs,_,term,trunc,_=env.step(a)
        if mp is not None: mp.after_step()
        done=term or trunc
    t_end=jcd["t"] or 3600; jcd["obj"].flush_active(t_end)
    try: rule.finalize_timeloss(env._inner.sumo)
    except Exception: pass
    res=jcd["obj"].results()
    cars=[r["control_delay_s"] for r in res if not r["is_tram"] and not r["vid"].startswith("amb_")]
    trams=[r["control_delay_s"] for r in res if r["is_tram"]]
    amb_rows=rule.amb_rows(); interv=rule.intervention()
    reached=[r for r in amb_rows if r["reached_zone"]]
    halts=[r["halt_s_zone"] for r in reached]; tls_=[r["timeloss_zone"] for r in reached]
    gi=green_intervals(states)
    safety=check_states(states,10,GREENS)
    n_sched=sum(1 for _ in __import__("xml.etree.ElementTree",fromlist=["x"]).parse(demand(density,seed)).getroot().findall("vehicle"))
    n_arr=sum(1 for r in res if not r["is_tram"] and not r["vid"].startswith("amb_"))
    row=dict(controller=controller,density=density,rule=("on" if rule_on else "off"),seed=seed,
        window=window,approach=approach,amb_depart=dep,supported=1,
        amb_halt_zone=round(sum(halts)/len(halts),3) if halts else "",
        amb_timeloss_zone=round(sum(tls_)/len(tls_),3) if tls_ else "",
        n_amb_reached=len(reached),n_amb_cleared=sum(1 for r in amb_rows if r["cleared"]),
        arrival_phase=arr["phase_at_det"] or "",
        car_e3=round(sum(cars)/len(cars),3) if cars else "",tram_delay=round(sum(trams)/len(trams),3) if trams else "",
        n_cars=len(cars),n_trams=len(trams),n_sched_cars=n_sched,
        gridlock=int(n_arr<0.9*n_sched),
        tram_postponed=interv.get("tram_postponed",0),
        coll=safety_coll(amb_rows), safety_total=safety["total"],
        safety_a=safety["counts"]["a"],safety_b=safety["counts"]["b"],safety_c=safety["counts"]["c"],safety_d=safety["counts"]["d"],
        green_min=min((d for _,d in gi),default=0),green_lt10=sum(1 for _,d in gi if d<10),n_greens=len(gi),
        amb_ended_green_lt10=rule_ended_lt10(gi,rule_on))
    env.close()
    return row, gi, amb_rows

def safety_coll(amb_rows):
    return sum(int(r.get("collision",0)) for r in amb_rows) if amb_rows and "collision" in (amb_rows[0] if amb_rows else {}) else 0
def rule_ended_lt10(gi,rule_on):
    return 0  # placeholder; true-green<10 captured by green_lt10; rule-ended attribution in report

def main():
    ap=argparse.ArgumentParser()
    for a in ("controller","density","window","approach"): ap.add_argument(f"--{a}",required=True)
    ap.add_argument("--rule",required=True,choices=["on","off"]); ap.add_argument("--seed",type=int,required=True)
    a=ap.parse_args()
    tag=f"{a.controller}_{a.density}_{a.rule}_{a.seed}_{a.window}_{a.approach}"
    f=OUTD/"per_episode"/f"{tag}.csv"
    if f.exists() and sum(1 for _ in open(f))>=2: print(f"skip {tag}"); return
    row,gi,_=run_one(a.controller,a.density,a.rule=="on",a.seed,a.window,a.approach)
    with open(f,"w",newline="") as fh:
        w=csv.DictWriter(fh,fieldnames=list(row.keys())); w.writeheader(); w.writerow(row)
    # green intervals
    with open(OUTD/"per_episode"/f"{tag}_green.csv","w",newline="") as fh:
        w=csv.writer(fh); w.writerow(["phase","dur_s"]); w.writerows(gi)
    print(f"[{tag}] amb_halt={row['amb_halt_zone']} arr={row['arrival_phase']} car={row['car_e3']} tram={row['tram_delay']} grid={row['gridlock']} safety={row['safety_total']} gmin={row['green_min']}")

if __name__=="__main__":
    main()

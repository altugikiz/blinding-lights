"""
ambulance_final_agg.py (branch ambulance-final) — aggregate STEP 3 per-episode CSVs into
summary.csv, paired_diffs.csv (A1 pooled + per-approach), safety.csv, green_timing.csv,
arrival_phase.csv. Applies PROTOCOL_AMBULANCE_FINAL (A1 primary 1x/2x, 3x descriptive; safety
acceptance). Paired on (seed,window,approach).
"""
from __future__ import annotations
import glob
from pathlib import Path
import numpy as np, pandas as pd, scipy.stats as st

OUTD=Path(__file__).resolve().parents[2]/"rl"/"results"/"ambulance_final"
PE=OUTD/"per_episode"
CTRLS=["V3bD_w30_mg60_s0","MPpTSP"]; DENS=["1x","2x","3x"]; APS=["baha_north","meltem_east","baha_south","meltem_west"]

def cp(k,n,a=0.05):
    lo=0.0 if k==0 else st.beta.ppf(a/2,k,n-k+1); hi=1.0 if k==n else st.beta.ppf(1-a/2,k+1,n-k)
    return round(lo,4),round(hi,4)

def load():
    fs=[f for f in glob.glob(str(PE/"*.csv")) if not f.endswith("_green.csv")]
    df=pd.concat([pd.read_csv(f) for f in fs],ignore_index=True)
    df.to_csv(OUTD/"per_episode.csv",index=False); return df

def paired(df,ctrl,dens,col,approaches):
    on=df[(df.controller==ctrl)&(df.density==dens)&(df.rule=="on")&(df.approach.isin(approaches))].set_index(["seed","window","approach"])[col]
    off=df[(df.controller==ctrl)&(df.density==dens)&(df.rule=="off")&(df.approach.isin(approaches))].set_index(["seed","window","approach"])[col]
    j=pd.concat([on,off],axis=1,join="inner").dropna(); j.columns=["on","off"]
    d=(j.on-j.off).values; n=len(d)
    if n<2: return None
    m=d.mean(); h=st.t.ppf(0.975,n-1)*d.std(ddof=1)/np.sqrt(n)
    return round(m,3),round(m-h,3),round(m+h,3),n

def main():
    df=load()
    # coerce numeric
    for c in ["amb_timeloss_zone","amb_halt_zone","car_e3","tram_delay","green_min","green_lt10","tram_postponed"]:
        df[c]=pd.to_numeric(df[c],errors="coerce")
    print("episodes:",len(df));
    cells=df.groupby(["controller","density","rule"]).size()
    print("cells (expect 160 each):"); print(cells.to_string())

    # A1: ambulance zone time-loss ON-OFF, pooled over 4 supported approaches + per approach
    rows=[]
    for ctrl in CTRLS:
        for dens in DENS:
            pooled=paired(df,ctrl,dens,"amb_timeloss_zone",APS)
            if pooled: rows.append(dict(controller=ctrl,density=dens,scope="pooled4",metric="amb_timeloss_zone",
                diff=pooled[0],lo=pooled[1],hi=pooled[2],n=pooled[3],A1_pass=bool(pooled[2]<0)))
            for ap in APS:
                pr=paired(df,ctrl,dens,"amb_timeloss_zone",[ap])
                if pr: rows.append(dict(controller=ctrl,density=dens,scope=ap,metric="amb_timeloss_zone",
                    diff=pr[0],lo=pr[1],hi=pr[2],n=pr[3],A1_pass=bool(pr[2]<0)))
            # secondary paired: halt, car_e3, tram_delay
            for col in ("amb_halt_zone","car_e3","tram_delay"):
                pr=paired(df,ctrl,dens,col,APS)
                if pr: rows.append(dict(controller=ctrl,density=dens,scope="pooled4",metric=col,
                    diff=pr[0],lo=pr[1],hi=pr[2],n=pr[3],A1_pass=""))
    pd.DataFrame(rows).to_csv(OUTD/"paired_diffs.csv",index=False)

    # summary per controller x density x rule
    srows=[]
    for ctrl in CTRLS:
        for dens in DENS:
            for rule in ("on","off"):
                g=df[(df.controller==ctrl)&(df.density==dens)&(df.rule==rule)]
                k=int((g.gridlock>0).sum()); n=len(g); lo,hi=cp(k,n)
                srows.append(dict(controller=ctrl,density=dens,rule=rule,n=n,
                    amb_timeloss_zone=round(g.amb_timeloss_zone.mean(),3),amb_halt_zone=round(g.amb_halt_zone.mean(),3),
                    car_e3=round(g.car_e3.mean(),3),tram_delay=round(g.tram_delay.mean(),3),
                    tram_postponed=int(g.tram_postponed.sum()),
                    gridlock=k,grid_cp_lo=lo,grid_cp_hi=hi))
    pd.DataFrame(srows).to_csv(OUTD/"summary.csv",index=False)

    # safety: b,c,amb-collision,green<10 ; counts + CP
    sf=[]
    for ctrl in CTRLS:
        for dens in DENS:
            for rule in ("on","off"):
                g=df[(df.controller==ctrl)&(df.density==dens)&(df.rule==rule)]; n=len(g)
                kb=int((g.safety_b>0).sum()); kc=int((g.safety_c>0).sum())
                kcoll=int((g.coll>0).sum()); kg=int((g.green_lt10>0).sum())
                sf.append(dict(controller=ctrl,density=dens,rule=rule,n=n,
                    eps_min_green_cut=kb,eps_red_to_yellow=kc,eps_amb_collision=kcoll,
                    eps_green_lt10=kg, green_lt10_cp=cp(kg,n),
                    int_coll_total=int(g.filter(like='coll').sum().sum()) if 'coll' in g else 0))
    pd.DataFrame(sf).to_csv(OUTD/"safety.csv",index=False)

    # green timing ON vs OFF (from per-episode green_min/green_lt10; detailed from _green files)
    gt=[]
    for ctrl in CTRLS:
        for dens in DENS:
            for rule in ("on","off"):
                g=df[(df.controller==ctrl)&(df.density==dens)&(df.rule==rule)]
                gt.append(dict(controller=ctrl,density=dens,rule=rule,
                    green_min=int(g.green_min.min()),green_lt10_total=int(g.green_lt10.sum()),
                    n_greens_total=int(g.get("n_greens",pd.Series([0])).sum())))
    pd.DataFrame(gt).to_csv(OUTD/"green_timing.csv",index=False)

    # arrival phase red/green
    ar=[]
    for ctrl in CTRLS:
        for dens in DENS:
            for rule in ("on","off"):
                g=df[(df.controller==ctrl)&(df.density==dens)&(df.rule==rule)]
                red=int((g.arrival_phase=="red").sum()); grn=int((g.arrival_phase=="green").sum())
                ar.append(dict(controller=ctrl,density=dens,rule=rule,n=len(g),arrival_red=red,arrival_green=grn))
    pd.DataFrame(ar).to_csv(OUTD/"arrival_phase.csv",index=False)
    print("wrote summary/paired_diffs/safety/green_timing/arrival_phase.csv")

if __name__=="__main__":
    main()

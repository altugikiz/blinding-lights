"""
allred_c_test.py (branch allred-retrain) — PROTOCOL_ALLRED_B Step E/F test aggregation.
Builds per_episode.csv, summary.csv (Clopper-Pearson 95% gridlock CI), paired_diffs.csv,
seed_robustness.csv and safety.csv. k=0 candidates (selection.csv) => primary H1/H1-reverse/H2
have no RL candidate; the seed-robustness table covers all 10 retrained models (descriptive),
and H3 reports all retrained vs zero-shot. Bonferroni level = 1-0.05/k, but k=0 -> plain 95%.
"""
from __future__ import annotations
import glob
from pathlib import Path
import numpy as np, pandas as pd, scipy.stats as st

REPO = Path(__file__).resolve().parents[2]
TD = REPO/"rl"/"results"/"allred_c"/"test"/"per_episode"
OUTD = REPO/"rl"/"results"/"allred_c"
RL10 = [f"V3bARC_mg{mg}_s{s}" for mg in (60,40) for s in range(5)]
DENS = ["1x","1.5x","2x","2.5x","3x"]
PRIMARY = ["1.5x","2x","2.5x"]
import pandas as _pd
_sel=_pd.read_csv(OUTD/"selection.csv").iloc[0]
PTSP = {"mg40":f"ptsp_mg40_{_sel.selected_D_mg40}","mg60":f"ptsp_mg60_{_sel.selected_D_mg60}"}
MPTSP = {"mg40":"mptsp_mg40","mg60":"mptsp_mg60"}

def cp(k,n,a=0.05):
    lo = 0.0 if k==0 else st.beta.ppf(a/2,k,n-k+1)
    hi = 1.0 if k==n else st.beta.ppf(1-a/2,k+1,n-k)
    return round(lo,4),round(hi,4)

def load():
    df = pd.concat([pd.read_csv(f) for f in glob.glob(str(TD/"*_episode.csv"))], ignore_index=True)
    df.to_csv(OUTD/"per_episode.csv", index=False); return df

def paired(df,A,B,D,col,level=0.95):
    a=df[(df.label==A)&(df.density==D)].set_index(["seed","window"])[col]
    b=df[(df.label==B)&(df.density==D)].set_index(["seed","window"])[col]
    j=pd.concat([a,b],axis=1,join="inner"); j.columns=["a","b"]; d=(j.a-j.b).values; n=len(d)
    m=d.mean(); h=st.t.ppf(1-(1-level)/2,n-1)*d.std(ddof=1)/np.sqrt(n) if n>1 else float("nan")
    return m,m-h,m+h,n

def summary(df):
    out=[]
    for L in sorted(df.label.unique()):
        for D in DENS:
            g=df[(df.label==L)&(df.density==D)]; k=int(g.gridlock.sum()); n=len(g)
            ng=g[g.gridlock==0]; lo,hi=cp(k,n)
            out.append({"controller":L,"density":D,"n":n,
                "car_e3":round(g.car_e3.mean(),3),
                "car_e3_nogrid":round(ng.car_e3.mean(),3) if len(ng) else float("nan"),
                "tram_delay":round(g.tram_delay.mean(),3),
                "gridlock":k,"grid_cp_lo":lo,"grid_cp_hi":hi,
                "collisions":int(g.collisions.sum()),"teleports":int(g.teleports.sum()),
                "internal_coll_eps":int((g.internal_collisions>0).sum()),
                "internal_coll_total":int(g.internal_collisions.sum()),
                "notclear_onsets":int(g.notclear_onsets.sum()),
                "notclear_vehicles":int(g.notclear_vehicles.sum()),
                "switches_mean":round(g.phase_switches.mean(),1),
                "total_delay_s":round(g.total_delay_s.mean(),1),
                "a_zone":round(g.a_zone.mean(),1),"b_else":round(g.b_else.mean(),1),
                "c_unfin":round(g.c_unfin.mean(),1),"d_bklg":round(g.d_bklg.mean(),1)})
    s=pd.DataFrame(out); s.to_csv(OUTD/"summary.csv",index=False); return s

def conditions(df,RL,CL,D,level):
    ce=paired(df,RL,CL,D,"car_e3",level); tr=paired(df,RL,CL,D,"tram_delay",level)
    gRL=int(df[(df.label==RL)&(df.density==D)].gridlock.sum())
    gCL=int(df[(df.label==CL)&(df.density==D)].gridlock.sum())
    c1=ce[2]<0.5; c2=tr[2]<0.0; c3=gRL<=gCL
    return dict(car=round(ce[0],3),car_lo=round(ce[1],3),car_hi=round(ce[2],3),
                tram=round(tr[0],2),tram_lo=round(tr[1],2),tram_hi=round(tr[2],2),
                gRL=gRL,gCL=gCL,C1=bool(c1),C2=bool(c2),C3=bool(c3),dom=bool(c1 and c2 and c3))

def paired_diffs(df,k):
    level = 1-0.05/k if k>0 else 0.95
    rows=[]
    # all 10 retrained vs selected MP+pTSP (H1/H1-rev) and MP+TSP (H2), per mg of the classical,
    # at primary densities; plus H3 vs zero-shot. (k=0 -> descriptive, plain 95%.)
    for RL in RL10:
        mg = "mg60" if "mg60" in RL else "mg40"
        for D in PRIMARY:
            cp_ = conditions(df,RL,PTSP[mg],D,level)
            ct_ = conditions(df,RL,MPTSP[mg],D,level)
            # H1: RL dominates pTSP ; H1-reverse: pTSP dominates RL ; H2: RL dominates MP+TSP
            rev = conditions(df,PTSP[mg],RL,D,level)
            rows.append({"RL":RL,"mg":mg,"density":D,
                "H1_vs":PTSP[mg],"H1_car":cp_["car"],"H1_car_hi":cp_["car_hi"],"H1_C1":cp_["C1"],
                "H1_tram":cp_["tram"],"H1_tram_hi":cp_["tram_hi"],"H1_C2":cp_["C2"],"H1_C3":cp_["C3"],"H1_dom":cp_["dom"],
                "H1rev_dom":rev["dom"],"H1rev_C1":rev["C1"],"H1rev_C2":rev["C2"],"H1rev_C3":rev["C3"],
                "H2_vs":MPTSP[mg],"H2_car":ct_["car"],"H2_car_hi":ct_["car_hi"],"H2_C1":ct_["C1"],
                "H2_tram":ct_["tram"],"H2_tram_hi":ct_["tram_hi"],"H2_C2":ct_["C2"],"H2_C3":ct_["C3"],"H2_dom":ct_["dom"]})
    p=pd.DataFrame(rows); p.to_csv(OUTD/"paired_diffs.csv",index=False); return p,level

def h3(df,level):
    rows=[]
    for RL in RL10:
        for D in DENS:
            ce=paired(df,RL,"V3bmg60_s0",D,"car_e3",level); tr=paired(df,RL,"V3bmg60_s0",D,"tram_delay",level)
            rows.append({"RL":RL,"density":D,"car_diff":round(ce[0],3),"car_lo":round(ce[1],3),
                "car_hi":round(ce[2],3),"tram_diff":round(tr[0],2),"tram_lo":round(tr[1],2),"tram_hi":round(tr[2],2)})
    pd.DataFrame(rows).to_csv(OUTD/"h3_vs_zeroshot.csv",index=False)

def seed_robustness(df):
    # per retrained model x density: per-seed(+window) C1/C2/C3 and overall outcome vs pTSP & MP+TSP
    rows=[]
    for RL in RL10:
        mg="mg60" if "mg60" in RL else "mg40"
        for D in DENS:
            for opp_name,opp in (("pTSP",PTSP[mg]),("MPTSP",MPTSP[mg])):
                a=df[(df.label==RL)&(df.density==D)].set_index(["seed","window"])
                b=df[(df.label==opp)&(df.density==D)].set_index(["seed","window"])
                idx=a.index.intersection(b.index); win=0; tot=0
                for i in idx:
                    tot+=1
                    c1=(a.loc[i,"car_e3"]-b.loc[i,"car_e3"])<0.5
                    c2=(a.loc[i,"tram_delay"]-b.loc[i,"tram_delay"])<0.0
                    c3=int(a.loc[i,"gridlock"])<=int(b.loc[i,"gridlock"])
                    if c1 and c2 and c3: win+=1
                rows.append({"RL":RL,"density":D,"vs":opp_name,"n_seed":tot,
                             "dominates_frac":round(win/tot,3) if tot else 0.0})
    pd.DataFrame(rows).to_csv(OUTD/"seed_robustness.csv",index=False)

def safety(df):
    out=[]
    for L in sorted(df.label.unique()):
        for D in DENS:
            g=df[(df.label==L)&(df.density==D)]; n=len(g)
            kc=int((g.collisions>0).sum()); kt=int((g.teleports>0).sum())
            out.append({"controller":L,"density":D,"n":n,
                "int_coll_eps":int((g.internal_collisions>0).sum()),"int_coll_total":int(g.internal_collisions.sum()),
                "notclear_onsets":int(g.notclear_onsets.sum()),"notclear_vehicles":int(g.notclear_vehicles.sum()),
                "collisions":int(g.collisions.sum()),"coll_eps":kc,"coll_cp_lo":cp(kc,n)[0],"coll_cp_hi":cp(kc,n)[1],
                "teleports":int(g.teleports.sum()),"tele_eps":kt,
                "switches_mean":round(g.phase_switches.mean(),1)})
    pd.DataFrame(out).to_csv(OUTD/"safety.csv",index=False)

if __name__=="__main__":
    df=load(); print("episodes:",len(df))
    print(df.groupby(["label","density"]).size().unstack(fill_value=0).to_string())
    sel=pd.read_csv(OUTD/"selection.csv"); k=int(sel.candidate.sum())
    summary(df); p,level=paired_diffs(df,k); h3(df,level); seed_robustness(df); safety(df)
    print(f"\nk={k} candidates; CI level={level}")
    print("wrote summary/paired_diffs/h3_vs_zeroshot/seed_robustness/safety .csv")

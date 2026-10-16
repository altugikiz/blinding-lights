"""
study_d_test.py (branch study-d) — Study D STEP E/F test aggregation. Builds per_episode.csv,
summary.csv (Clopper-Pearson gridlock CI), paired_diffs.csv (primary H1/H1-reverse/H2 for each
candidate vs selected MP+pTSP and MP+TSP of the candidate's mg, C1/C2/C3 separate, Bonferroni
1-0.05/k), h3.csv (each candidate vs zero-shot V3bmg60_s0 and vs V3bARC_mg60_s3),
seed_robustness.csv (all 30 grouped by w), h4_test.csv, safety.csv. Candidates + selected D read
from selection.csv.
"""
from __future__ import annotations
import glob
from pathlib import Path
import numpy as np, pandas as pd, scipy.stats as st

REPO=Path(__file__).resolve().parents[2]
TD=REPO/"rl"/"results"/"study_d"/"test"/"per_episode"; OUTD=REPO/"rl"/"results"/"study_d"
RL30=[f"V3bD_w{w}_mg{mg}_s{s}" for w in (10,30,100) for mg in (60,40) for s in range(5)]
DENS=["1x","1.5x","2x","2.5x","3x"]; PRIMARY=["1.5x","2x","2.5x"]
SEL=pd.read_csv(OUTD/"selection.csv")
CANDS=list(SEL[SEL.candidate==1].controller)
K=len(CANDS); LEVEL=1-0.05/max(K,1)
sel0=SEL.iloc[0]
PTSP={"mg40":f"ptsp_mg40_{sel0.selected_D_mg40}","mg60":f"ptsp_mg60_{sel0.selected_D_mg60}"}
MPTSP={"mg40":"mptsp_mg40","mg60":"mptsp_mg60"}
WOF={m:int(SEL[SEL.controller==m].w.iloc[0]) if m in set(SEL.controller) else -1 for m in RL30}

def cp(k,n,a=0.05):
    lo=0.0 if k==0 else st.beta.ppf(a/2,k,n-k+1); hi=1.0 if k==n else st.beta.ppf(1-a/2,k+1,n-k)
    return round(lo,4),round(hi,4)
def load():
    df=pd.concat([pd.read_csv(f) for f in glob.glob(str(TD/"*_episode.csv"))],ignore_index=True)
    df.to_csv(OUTD/"per_episode.csv",index=False); return df
def paired(df,A,B,D,col,level=LEVEL):
    a=df[(df.label==A)&(df.density==D)].set_index(["seed","window"])[col]
    b=df[(df.label==B)&(df.density==D)].set_index(["seed","window"])[col]
    j=pd.concat([a,b],axis=1,join="inner"); j.columns=["a","b"]; d=(j.a-j.b).values; n=len(d)
    m=d.mean(); h=st.t.ppf(1-(1-level)/2,n-1)*d.std(ddof=1)/np.sqrt(n) if n>1 else float("nan")
    return m,m-h,m+h,n
def cond(df,RL,CL,D):
    ce=paired(df,RL,CL,D,"car_e3"); tr=paired(df,RL,CL,D,"tram_delay")
    gRL=int(df[(df.label==RL)&(df.density==D)].gridlock.sum()); gCL=int(df[(df.label==CL)&(df.density==D)].gridlock.sum())
    c1=ce[2]<0.5; c2=tr[2]<0.0; c3=gRL<=gCL
    return dict(car=round(ce[0],3),car_hi=round(ce[2],3),C1=bool(c1),tram=round(tr[0],2),tram_hi=round(tr[2],2),
                C2=bool(c2),gRL=gRL,gCL=gCL,C3=bool(c3),dom=bool(c1 and c2 and c3))

def summary(df):
    out=[]
    for L in sorted(df.label.unique()):
        for D in DENS:
            g=df[(df.label==L)&(df.density==D)]; k=int(g.gridlock.sum()); n=len(g); ng=g[g.gridlock==0]
            lo,hi=cp(k,n)
            out.append({"controller":L,"density":D,"n":n,"car_e3":round(g.car_e3.mean(),3),
                "car_e3_nogrid":round(ng.car_e3.mean(),3) if len(ng) else float("nan"),
                "tram_delay":round(g.tram_delay.mean(),3),"gridlock":k,"grid_cp_lo":lo,"grid_cp_hi":hi,
                "collisions":int(g.collisions.sum()),"teleports":int(g.teleports.sum()),
                "int_coll_eps":int((g.internal_collisions>0).sum()),"notclear_veh":int(g.notclear_vehicles.sum()),
                "switches_mean":round(g.phase_switches.mean(),1),"total_delay_s":round(g.total_delay_s.mean(),1),
                "a_zone":round(g.a_zone.mean(),1),"b_else":round(g.b_else.mean(),1),
                "c_unfin":round(g.c_unfin.mean(),1),"d_bklg":round(g.d_bklg.mean(),1)})
    s=pd.DataFrame(out); s.to_csv(OUTD/"summary.csv",index=False); return s

def paired_diffs(df):
    rows=[]
    for RL in CANDS:
        mg="mg60" if "mg60" in RL else "mg40"
        for D in PRIMARY:
            h1=cond(df,RL,PTSP[mg],D); rev=cond(df,PTSP[mg],RL,D); h2=cond(df,RL,MPTSP[mg],D)
            rows.append({"candidate":RL,"w":WOF[RL],"mg":mg,"density":D,
                "H1_vs":PTSP[mg],"H1_car":h1["car"],"H1_car_hi":h1["car_hi"],"H1_C1":h1["C1"],
                "H1_tram":h1["tram"],"H1_tram_hi":h1["tram_hi"],"H1_C2":h1["C2"],"H1_C3":h1["C3"],"H1_dom":h1["dom"],
                "H1rev_dom":rev["dom"],"H1rev_C1":rev["C1"],"H1rev_C2":rev["C2"],"H1rev_C3":rev["C3"],
                "H2_vs":MPTSP[mg],"H2_car":h2["car"],"H2_car_hi":h2["car_hi"],"H2_C1":h2["C1"],
                "H2_tram":h2["tram"],"H2_tram_hi":h2["tram_hi"],"H2_C2":h2["C2"],"H2_C3":h2["C3"],"H2_dom":h2["dom"]})
    pd.DataFrame(rows).to_csv(OUTD/"paired_diffs.csv",index=False); return pd.DataFrame(rows)

def h3(df):
    rows=[]
    for RL in CANDS:
        for ref in ("V3bmg60_s0","V3bARC_mg60_s3"):
            for D in DENS:
                ce=paired(df,RL,ref,D,"car_e3"); tr=paired(df,RL,ref,D,"tram_delay")
                rows.append({"candidate":RL,"vs":ref,"density":D,"car_diff":round(ce[0],3),
                    "car_lo":round(ce[1],3),"car_hi":round(ce[2],3),"tram_diff":round(tr[0],2),
                    "tram_lo":round(tr[1],2),"tram_hi":round(tr[2],2)})
    pd.DataFrame(rows).to_csv(OUTD/"h3.csv",index=False)

def seed_robustness(df):
    rows=[]
    for RL in RL30:
        mg="mg60" if "mg60" in RL else "mg40"; w=WOF[RL]
        for D in DENS:
            for nm,opp in (("pTSP",PTSP[mg]),("MPTSP",MPTSP[mg])):
                a=df[(df.label==RL)&(df.density==D)].set_index(["seed","window"])
                b=df[(df.label==opp)&(df.density==D)].set_index(["seed","window"])
                idx=a.index.intersection(b.index); win=0
                for i in idx:
                    c1=(a.loc[i,"car_e3"]-b.loc[i,"car_e3"])<0.5; c2=(a.loc[i,"tram_delay"]-b.loc[i,"tram_delay"])<0.0
                    c3=int(a.loc[i,"gridlock"])<=int(b.loc[i,"gridlock"])
                    if c1 and c2 and c3: win+=1
                rows.append({"RL":RL,"w":w,"mg":mg,"density":D,"vs":nm,"n":len(idx),"dominates_frac":round(win/len(idx),3) if len(idx) else 0.0})
    pd.DataFrame(rows).to_csv(OUTD/"seed_robustness.csv",index=False)

def h4_test(df):
    rows=[]
    for w in (10,30,100):
        for mg in (60,40):
            plain=df[(df.label==f"maxpressure_mg{mg}")].tram_delay.mean()
            mods=[f"V3bD_w{w}_mg{mg}_s{s}" for s in range(5)]
            below=sum(1 for m in mods if df[df.label==m].tram_delay.mean()<plain)
            rows.append({"w":w,"mg":mg,"plain_mp_tram":round(plain,2),"n":5,"n_learn":below,"share":round(below/5,3)})
    pd.DataFrame(rows).to_csv(OUTD/"h4_test.csv",index=False)

def safety(df):
    out=[]
    for L in sorted(df.label.unique()):
        for D in DENS:
            g=df[(df.label==L)&(df.density==D)]; n=len(g); kc=int((g.collisions>0).sum())
            out.append({"controller":L,"density":D,"n":n,"int_coll_eps":int((g.internal_collisions>0).sum()),
                "notclear_veh":int(g.notclear_vehicles.sum()),"collisions":int(g.collisions.sum()),
                "coll_cp_lo":cp(kc,n)[0],"coll_cp_hi":cp(kc,n)[1],"teleports":int(g.teleports.sum()),
                "switches_mean":round(g.phase_switches.mean(),1)})
    pd.DataFrame(out).to_csv(OUTD/"safety.csv",index=False)

if __name__=="__main__":
    df=load(); print("episodes:",len(df),"| cells!=40:",int((df.groupby(['label','density']).size()!=40).sum()))
    summary(df); p=paired_diffs(df); h3(df); seed_robustness(df); h4_test(df); safety(df)
    print(f"k={K} candidates {CANDS}; CI level={LEVEL:.5f}; selected D {PTSP}")
    print("wrote summary/paired_diffs/h3/seed_robustness/h4_test/safety .csv")


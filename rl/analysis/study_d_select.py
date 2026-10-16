"""
study_d_select.py (branch study-d) — Study D STEP D validation aggregation, D-selection,
eligibility, candidate selection (among the 30 V3bD models), and H4. Applies PROTOCOL_STUDY_D +
its addendum + the carried-over C/B rules. Writes selection.csv, d_selection.csv, h4.csv.
"""
from __future__ import annotations
import glob
from pathlib import Path
import numpy as np, pandas as pd

REPO = Path(__file__).resolve().parents[2]
VAL = REPO/"rl"/"results"/"study_d"/"val"/"per_episode"
OUTD = REPO/"rl"/"results"/"study_d"
RL30 = [f"V3bD_w{w}_mg{mg}_s{s}" for w in (10,30,100) for mg in (60,40) for s in range(5)]
REFS = ["V3bARC_mg60_s3","V3bmg60_s0"]
DIAG = pd.read_csv(OUTD/"diagnostics.csv").set_index("model")

def load():
    df=pd.concat([pd.read_csv(f) for f in glob.glob(str(VAL/"*_episode.csv"))],ignore_index=True)
    return df

def agg(df,label):
    g=df[df.label==label]
    return dict(n=len(g),car_e3=round(g.car_e3.mean(),4),tram=round(g.tram_delay.mean(),4),
                gridlocks=int(g.gridlock.sum()),collisions=int(g.collisions.sum()),teleports=int(g.teleports.sum()))

def main():
    df=load(); assert len(df)==336, f"expected 336, got {len(df)}"
    labels=sorted(df.label.unique()); A={L:agg(df,L) for L in labels}
    Dord={"D50":0,"D100":1,"FULL":2}; selD={}; dtab=[]
    for mg in ("mg40","mg60"):
        plain=A[f"maxpressure_{mg}"]["car_e3"]
        cands=[(d,A[f"ptsp_{mg}_{d}"]) for d in ("D50","D100","FULL")]
        for d,a in cands: dtab.append({"mg":mg,"D":d,"car_e3":a["car_e3"],"tram":a["tram"],"qualifies":int(a["car_e3"]<=plain+0.5)})
        qual=[(d,a) for d,a in cands if a["car_e3"]<=plain+0.5]
        selD[mg]=(sorted(qual,key=lambda x:(x[1]["tram"],x[1]["car_e3"],Dord[x[0]]))[0][0] if qual
                  else sorted(cands,key=lambda x:(x[1]["car_e3"],Dord[x[0]]))[0][0])
    for r in dtab: r["selected"]=int(r["D"]==selD[r["mg"]])
    base=[f"ptsp_mg40_{selD['mg40']}",f"ptsp_mg60_{selD['mg60']}","mptsp_mg40","mptsp_mg60","maxpressure_mg40","maxpressure_mg60"]
    # eligibility + rows
    rows=[]
    for L in labels:
        a=A[L]; is_rl=L.startswith("V3bD") or L in REFS
        is_cand_pool = L in RL30
        collapsed=int(DIAG.loc[L,"collapsed"]) if L in DIAG.index else 0
        altf=int(DIAG.loc[L,"alternation_like"]) if L in DIAG.index else 0
        w=int(DIAG.loc[L,"w"]) if L in DIAG.index else -1
        mg=int(DIAG.loc[L,"mg"]) if L in DIAG.index else (60 if "mg60" in L else (40 if "mg40" in L else -1))
        eligible=int(is_cand_pool and collapsed==0 and a["gridlocks"]==0 and a["collisions"]==0 and a["teleports"]==0)
        rows.append({"controller":L,"is_rl":int(is_rl),"w":w,"mg":mg,"val_car_e3":a["car_e3"],"val_tram":a["tram"],
                     "val_gridlocks":a["gridlocks"],"val_collisions":a["collisions"],"val_teleports":a["teleports"],
                     "collapsed":collapsed,"alternation_like":altf,"eligible":eligible})
    S=pd.DataFrame(rows)
    comp=[A[L] for L in S[S.eligible==1].controller]+[A[b] for b in base]
    def dom(x):
        for y in comp:
            if y["car_e3"]<=x["car_e3"] and y["tram"]<=x["tram"] and (y["car_e3"]<x["car_e3"] or y["tram"]<x["tram"]): return True
        return False
    S["non_dominated"]=0; S["candidate"]=0
    nd=[L for L in S[S.eligible==1].controller if not dom(A[L])]
    S.loc[S.controller.isin(nd),"non_dominated"]=1
    cand=nd
    if len(cand)>3: cand=sorted(cand,key=lambda L:(A[L]["car_e3"],A[L]["tram"],L))[:3]
    S.loc[S.controller.isin(cand),"candidate"]=1
    S["selected_D_mg40"]=selD["mg40"]; S["selected_D_mg60"]=selD["mg60"]
    S.to_csv(OUTD/"selection.csv",index=False); pd.DataFrame(dtab).to_csv(OUTD/"d_selection.csv",index=False)
    # H4: per w, share of 10 models whose val tram < plain MP of SAME mg (strict). Also per w x mg.
    h4=[]
    for w in (10,30,100):
        for mg in (60,40):
            plain=A[f"maxpressure_mg{mg}"]["tram"]
            mods=[f"V3bD_w{w}_mg{mg}_s{s}" for s in range(5)]
            below=sum(1 for m in mods if A[m]["tram"]<plain)
            h4.append({"w":w,"mg":mg,"plain_mp_tram":round(plain,2),"n":5,"n_learn_tram":below,"share":round(below/5,3)})
        # pooled per w (of 10)
        tot=sum(1 for mg in (60,40) for s in range(5) if A[f"V3bD_w{w}_mg{mg}_s{s}"]["tram"]<A[f"maxpressure_mg{mg}"]["tram"])
        h4.append({"w":w,"mg":"both","plain_mp_tram":None,"n":10,"n_learn_tram":tot,"share":round(tot/10,3)})
    pd.DataFrame(h4).to_csv(OUTD/"h4.csv",index=False)
    k=len(cand); lvl=1-0.05/max(k,1)
    print("=== D-selection ==="); print(pd.DataFrame(dtab).to_string(index=False)); print("selected D:",selD)
    print(f"\neligible RL: {int(S[S.is_rl==1].eligible.sum())}/30 ; non-dominated: {nd}")
    print(f"CANDIDATES (k={k}): {cand}")
    print(f"Bonferroni level = 1-0.05/{k} = {lvl:.5f}" if k>0 else "no eligible RL candidate")
    for c in cand: print(f"  candidate {c}: w={int(S[S.controller==c].w.iloc[0])} val_car={A[c]['car_e3']} val_tram={A[c]['tram']}")
    print("\n=== H4 (validation): share learning tram service ===")
    print(pd.read_csv(OUTD/"h4.csv").to_string(index=False) if False else pd.DataFrame(h4).to_string(index=False))

if __name__=="__main__":
    main()

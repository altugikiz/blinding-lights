"""
allred_c_select.py (branch allred-retrain) — PROTOCOL_ALLRED_B Step D validation aggregation,
D-selection, eligibility, non-dominance candidate selection. Applies the protocol + addendum
exactly. Writes rl/results/allred_c/selection.csv and prints k + Bonferroni level.
"""
from __future__ import annotations
import glob
from pathlib import Path
import numpy as np, pandas as pd

REPO = Path(__file__).resolve().parents[2]
VAL = REPO/"rl"/"results"/"allred_c"/"val"/"per_episode"
OUTD = REPO/"rl"/"results"/"allred_c"
RL10 = [f"V3bARC_mg{mg}_s{s}" for mg in (60,40) for s in range(5)]
DIAG = pd.read_csv(OUTD/"diagnostics.csv").set_index("model")

def load():
    df = pd.concat([pd.read_csv(f) for f in glob.glob(str(VAL/"*_episode.csv"))], ignore_index=True)
    return df

def agg(df, label):
    g = df[df.label==label]
    return dict(n=len(g), car_e3=round(g.car_e3.mean(),4), tram=round(g.tram_delay.mean(),4),
                gridlocks=int(g.gridlock.sum()), collisions=int(g.collisions.sum()),
                teleports=int(g.teleports.sum()))

def main():
    df = load()
    assert len(df)==168, f"expected 168 val episodes, got {len(df)}"
    labels = sorted(df.label.unique())
    A = {L: agg(df,L) for L in labels}

    # D-selection per mg (PTSP rule, addendum §6): qualify if car_e3 <= plainMP.car_e3 + 0.5;
    # among qualifying pick lowest tram; tie -> lower car_e3 -> smaller D. Else lowest car_e3.
    Dorder = {"D50":0,"D100":1,"FULL":2}
    selected_D = {}; dtable=[]
    for mg in ("mg40","mg60"):
        plain = A[f"maxpressure_{mg}"]["car_e3"]
        cands = [(d, A[f"ptsp_{mg}_{d}"]) for d in ("D50","D100","FULL")]
        for d,a in cands:
            dtable.append({"mg":mg,"D":d,"car_e3":a["car_e3"],"tram":a["tram"],
                           "qualifies":int(a["car_e3"]<=plain+0.5)})
        qual = [(d,a) for d,a in cands if a["car_e3"]<=plain+0.5]
        if qual:
            sel = sorted(qual, key=lambda x:(x[1]["tram"], x[1]["car_e3"], Dorder[x[0]]))[0][0]
        else:
            sel = sorted(cands, key=lambda x:(x[1]["car_e3"], Dorder[x[0]]))[0][0]
        selected_D[mg]=sel
    for row in dtable: row["selected"]=int(row["D"]==selected_D[row["mg"]])

    # baseline non-dominance set (addendum §2): selected-D MP+pTSP per mg + MP+TSP + plain MP
    base_labels = [f"ptsp_mg40_{selected_D['mg40']}", f"ptsp_mg60_{selected_D['mg60']}",
                   "mptsp_mg40","mptsp_mg60","maxpressure_mg40","maxpressure_mg60"]

    # RL eligibility
    rows=[]
    for L in labels:
        a=A[L]; is_rl = L.startswith("V3bARC") or L=="V3bmg60_s0"
        collapsed = int(DIAG.loc[L,"collapsed"]) if (is_rl and L in DIAG.index) else 0
        altflag = int(DIAG.loc[L,"alternation_like"]) if (is_rl and L in DIAG.index) else 0
        eligible = int(is_rl and L in RL10 and collapsed==0 and a["gridlocks"]==0
                       and a["collisions"]==0 and a["teleports"]==0)
        rows.append({"controller":L,"is_rl":int(is_rl),"val_car_e3":a["car_e3"],"val_tram":a["tram"],
                     "val_gridlocks":a["gridlocks"],"val_collisions":a["collisions"],
                     "val_teleports":a["teleports"],"collapsed":collapsed,"alternation_like":altflag,
                     "eligible":eligible})
    S = pd.DataFrame(rows)

    # candidate = eligible RL non-dominated vs all eligible RL and the baseline set
    comp = [A[L] for L in S[S.eligible==1].controller] + [A[b] for b in base_labels]
    def dominated(x):
        for y in comp:
            if y["car_e3"]<=x["car_e3"] and y["tram"]<=x["tram"] and (y["car_e3"]<x["car_e3"] or y["tram"]<x["tram"]):
                return True
        return False
    S["non_dominated"]=0; S["candidate"]=0
    elig = S[S.eligible==1].copy()
    nd = [L for L in elig.controller if not dominated(A[L])]
    S.loc[S.controller.isin(nd),"non_dominated"]=1
    cand = nd
    if len(cand)>3:
        cand = sorted(cand, key=lambda L:(A[L]["car_e3"], A[L]["tram"], L))[:3]
    S.loc[S.controller.isin(cand),"candidate"]=1
    S["selected_D_mg40"]=selected_D["mg40"]; S["selected_D_mg60"]=selected_D["mg60"]
    S.to_csv(OUTD/"selection.csv", index=False)
    pd.DataFrame(dtable).to_csv(OUTD/"d_selection.csv", index=False)

    k=len(cand); lvl = 1-0.05/max(k,1)
    print("=== D-selection ==="); print(pd.DataFrame(dtable).to_string(index=False))
    print(f"\nselected D: mg40={selected_D['mg40']} mg60={selected_D['mg60']}")
    print("\n=== eligibility / candidates ===")
    print(S[S.is_rl==1][["controller","val_car_e3","val_tram","val_gridlocks","val_collisions",
          "val_teleports","collapsed","alternation_like","eligible","non_dominated","candidate"]].to_string(index=False))
    print("\n=== baselines (val) ===")
    print(S[S.is_rl==0][["controller","val_car_e3","val_tram","val_gridlocks"]].to_string(index=False))
    print(f"\nCANDIDATES (k={k}): {cand}")
    print(f"Bonferroni CI level = 1 - 0.05/{k} = {lvl:.5f}" if k>0 else "no eligible RL candidate")

if __name__=="__main__":
    main()

"""
aggregate_allred.py (branch allred) — build the 5 PROTOCOL_ALLRED outputs from the per-episode
CSVs, and compute the pre-registered S1 (C1/C2/C3) at 1.5x and 2x.
Outputs: rl/results/allred/{per_episode.csv, summary.csv, paired_diffs.csv, safety.csv, switches.csv}
"""
from __future__ import annotations
import glob, math
from pathlib import Path
import numpy as np, pandas as pd
import scipy.stats as st

REPO = Path(__file__).resolve().parents[2]
AD = REPO/"rl"/"results"/"allred"
PE = AD/"per_episode"
CTRLS = ["V3bmg60_s0", "ptsp_mg60_D50", "mptsp_mg60", "maxpressure_mg60"]
DENS = ["1x", "1.5x", "2x", "2.5x"]

def cp(k, n, a=0.05):
    lo = 0.0 if k == 0 else st.beta.ppf(a/2, k, n-k+1)
    hi = 1.0 if k == n else st.beta.ppf(1-a/2, k+1, n-k)
    return lo, hi

def load():
    rows = [pd.read_csv(f) for f in sorted(glob.glob(str(PE/"*_episode.csv")))]
    df = pd.concat(rows, ignore_index=True)
    df.to_csv(AD/"per_episode.csv", index=False)
    return df

def paired(df, A, B, D, col):
    a = df[(df.label==A)&(df.density==D)].set_index(["seed","window"])[col]
    b = df[(df.label==B)&(df.density==D)].set_index(["seed","window"])[col]
    j = pd.concat([a, b], axis=1, join="inner"); j.columns = ["a","b"]
    d = (j.a - j.b).values; n = len(d); m = d.mean()
    h = st.t.ppf(0.975, n-1)*d.std(ddof=1)/np.sqrt(n) if n > 1 else float("nan")
    return m, m-h, m+h, n

def summary(df):
    out = []
    for L in CTRLS:
        for D in DENS:
            g = df[(df.label==L)&(df.density==D)]
            ng = g[g.gridlock==0]; k = int(g.gridlock.sum()); n = len(g)
            lo, hi = cp(k, n)
            out.append({"controller":L,"density":D,"n":n,
                        "car_e3":round(g.car_e3.mean(),3),
                        "car_e3_nogrid":round(ng.car_e3.mean(),3) if len(ng) else float("nan"),
                        "tram_delay":round(g.tram_delay.mean(),3),
                        "gridlock":k,"grid_cp_low":round(lo,4),"grid_cp_high":round(hi,4),
                        "internal_coll_eps":int((g.internal_collisions>0).sum()),
                        "internal_coll_total":int(g.internal_collisions.sum()),
                        "notclear_onsets":int(g.notclear_onsets.sum()),
                        "notclear_vehicles":int(g.notclear_vehicles.sum()),
                        "switches_mean":round(g.phase_switches.mean(),1)})
    s = pd.DataFrame(out); s.to_csv(AD/"summary.csv", index=False); return s

def paired_diffs(df):
    # S1(a): V3bmg60_s0 vs MP+TSP mg60 ; S1(b): MP+pTSP mg60 vs V3bmg60_s0
    rows = []
    PAIRS = [("S1a_RL_vs_MPTSP","V3bmg60_s0","mptsp_mg60"),
             ("S1b_MPpTSP_vs_RL","ptsp_mg60_D50","V3bmg60_s0")]
    for tag, A, B in PAIRS:
        for D in DENS:
            ce = paired(df, A, B, D, "car_e3")
            tr = paired(df, A, B, D, "tram_delay")
            gA = int(df[(df.label==A)&(df.density==D)].gridlock.sum())
            gB = int(df[(df.label==B)&(df.density==D)].gridlock.sum())
            c1 = ce[2] < 0.5           # car-E3 paired CI upper < +0.5
            c2 = tr[2] < 0.0           # tram paired CI upper < 0
            c3 = gA <= gB              # gridlock A <= B
            rows.append({"pair":tag,"A":A,"B":B,"density":D,
                         "car_e3_diff":round(ce[0],3),"car_e3_lo":round(ce[1],3),"car_e3_hi":round(ce[2],3),
                         "tram_diff":round(tr[0],3),"tram_lo":round(tr[1],3),"tram_hi":round(tr[2],3),
                         "gridA":gA,"gridB":gB,"n_pairs":ce[3],
                         "C1":bool(c1),"C2":bool(c2),"C3":bool(c3),"dominates":bool(c1 and c2 and c3)})
    p = pd.DataFrame(rows); p.to_csv(AD/"paired_diffs.csv", index=False); return p

def safety(df):
    out = []
    for L in CTRLS:
        for D in DENS:
            g = df[(df.label==L)&(df.density==D)]
            out.append({"controller":L,"density":D,"n":len(g),
                        "allred_internal_coll_eps":int((g.internal_collisions>0).sum()),
                        "allred_internal_coll_total":int(g.internal_collisions.sum()),
                        "allred_notclear_onsets":int(g.notclear_onsets.sum()),
                        "allred_notclear_vehicles":int(g.notclear_vehicles.sum())})
    s = pd.DataFrame(out); s.to_csv(AD/"safety.csv", index=False); return s

def switches(df):
    out = []
    for L in CTRLS:
        for D in DENS:
            g = df[(df.label==L)&(df.density==D)]
            out.append({"controller":L,"density":D,"n":len(g),
                        "switches_mean":round(g.phase_switches.mean(),2),
                        "switches_sd":round(g.phase_switches.std(ddof=1),2),
                        "switches_min":int(g.phase_switches.min()),"switches_max":int(g.phase_switches.max())})
    s = pd.DataFrame(out); s.to_csv(AD/"switches.csv", index=False); return s

if __name__ == "__main__":
    df = load()
    print("episodes:", len(df), "| per cell:")
    print(df.groupby(["label","density"]).size().unstack(fill_value=0).to_string())
    summary(df); safety(df); switches(df); p = paired_diffs(df)
    print("\n=== S1 (1.5x & 2x) ===")
    for _, r in p[p.density.isin(["1.5x","2x"])].iterrows():
        print(f"  {r.pair} {r.density}: car_e3 {r.car_e3_diff:+.3f} [{r.car_e3_lo:+.3f},{r.car_e3_hi:+.3f}] C1={r.C1} | "
              f"tram {r.tram_diff:+.2f} [{r.tram_lo:+.2f},{r.tram_hi:+.2f}] C2={r.C2} | grid {r.gridA}<={r.gridB} C3={r.C3} | dominates={r.dominates}")
    print("\nwrote per_episode/summary/paired_diffs/safety/switches .csv to", AD)

"""v2_report.py — stage-2 final-eval car/delay tables, paired tests, pareto_stage2.csv."""
from __future__ import annotations
from pathlib import Path
import glob
import numpy as np
import pandas as pd
from scipy import stats

V2 = "results/v2s2"
# variant family (mask-mode aware) from label
def fam(label):
    for base in ["V2mg40", "V4a", "V4b"]:
        if label.startswith(base + "_s") and label.endswith("_mask"):
            return base + "_mask"
        if label.startswith(base + "_s") and label.endswith("_nomask"):
            return base + "_nomask"
    if label.startswith("V2s1_s"):
        return "V2s1"
    return label  # baselines


def load():
    df = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f"{V2}/*.csv"))], ignore_index=True)
    df["gridlock"] = df["gridlock"].astype(str).str.lower().isin(["true", "1"])
    for c in ["e3_mean","e3_median","e3_p95","total_delay_s","a_zone","b_else","c_unfin",
              "d_bklg","n_arrived","n_in_net","tram_delay_mean"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["group"] = df["label"].map(fam)
    df["delay_per_veh"] = df["total_delay_s"] / (df["n_arrived"] + df["n_in_net"])
    return df

CTRL_ORDER = ["V2mg40_mask","V4a_mask","V4b_mask","V2mg40_nomask","V4a_nomask","V4b_nomask",
              "V2s1","maxpressure_mg40","maxpressure_mg60","actuated_y3","actuated_y3s","dqn_domain_random_s1"]
WIN = {809:"08:00", 1700:"17:00"}


def ci95(a):
    a=np.asarray(a,float); a=a[~np.isnan(a)]; n=len(a)
    if n<2: return (np.nan,np.nan,np.nan,n)
    m=a.mean(); se=a.std(ddof=1)/np.sqrt(n); t=stats.t.ppf(0.975,n-1)
    return (m,m-t*se,m+t*se,n)


def s2_car(df):
    print("="*120)
    print("V2  CAR METRICS per density x window (variant-aggregated over training seeds); grid=gridlocks/10 eval seeds")
    print("    delay/veh=total/(arr+in_net); S3 decomp a=zone b=else c=unfin d=bklg (episode-mean s)")
    print("="*120)
    for dens in ["1x","2x","3x"]:
        for wc,wn in WIN.items():
            sub=df[(df.density==dens)&(df.window==wc)]
            print(f"\n-- {dens}  {wn} --")
            print(f"  {'controller':<22}{'arr':>6}{'grid':>5}{'E3_mn':>7}{'E3_p95':>7}{'dly/veh':>8}{'a':>7}{'b':>8}{'c':>8}{'d':>7}")
            for c in CTRL_ORDER:
                g=sub[sub.group==c]
                if not len(g): continue
                gg=g.groupby("seed").agg(arr=("n_arrived","mean"),grid=("gridlock","mean"),
                    e3=("e3_mean","mean"),e3p=("e3_p95","mean"),dpv=("delay_per_veh","mean"),
                    a=("a_zone","mean"),b=("b_else","mean"),cc=("c_unfin","mean"),d=("d_bklg","mean"))
                print(f"  {c:<22}{gg.arr.mean():>6.0f}{gg.grid.mean()*10:>5.1f}{gg.e3.mean():>7.2f}{gg.e3p.mean():>7.1f}"
                      f"{gg.dpv.mean():>8.1f}{gg.a.mean():>7.0f}{gg.b.mean():>8.0f}{gg.cc.mean():>8.0f}{gg.d.mean():>7.0f}")


def paired(df, a_ctrl, b_ctrl, metric):
    a=df[df.group==a_ctrl].groupby(["density","window","seed"])[metric].mean()
    b=df[df.group==b_ctrl].groupby(["density","window","seed"])[metric].mean()
    m=pd.concat([a,b],axis=1,keys=["a","b"]).dropna()
    if len(m)<2:
        print(f"    {a_ctrl:<16} vs {b_ctrl:<18} {metric:<14} n<2"); return
    d=(m.a-m.b).values; mm,lo,hi,n=ci95(d); _,p=stats.ttest_rel(m.a.values,m.b.values)
    print(f"    {a_ctrl:<16} vs {b_ctrl:<18} {metric:<14} n={n:>3} meanA={m.a.mean():>8.2f} meanB={m.b.mean():>8.2f} diff={mm:>8.2f} CI=[{lo:>7.2f},{hi:>7.2f}] p={p:.3g}")


def s2_paired(df):
    print("\n"+"="*120)
    print("V2  PAIRED DIFFERENCES (paired by density,window,eval seed; variant avg over training seeds; neg=A lower/better)")
    print("="*120)
    for metric in ["e3_mean","delay_per_veh"]:
        print(f"\n  [{metric}]  V4a/V4b vs V2mg40 (SAME mask mode):")
        for mode in ["mask","nomask"]:
            paired(df,f"V4a_{mode}",f"V2mg40_{mode}",metric)
            paired(df,f"V4b_{mode}",f"V2mg40_{mode}",metric)
        print(f"  [{metric}]  each vs Max-Pressure(mg40) and vs actuated(y3+skip):")
        for v in ["V2mg40_mask","V4a_mask","V4b_mask","V2mg40_nomask","V4a_nomask","V4b_nomask"]:
            paired(df,v,"maxpressure_mg40",metric)
        for v in ["V2mg40_mask","V4a_mask","V4b_mask","V2mg40_nomask","V4a_nomask","V4b_nomask"]:
            paired(df,v,"actuated_y3s",metric)


def pareto(df):
    rows=[]
    for c in CTRL_ORDER:
        for dens in ["1x","2x","3x"]:
            g=df[(df.group==c)&(df.density==dens)]
            if not len(g): continue
            e=ci95(g.e3_mean); dv=ci95(g.delay_per_veh); tr=ci95(g.tram_delay_mean)
            rows.append({"controller":c,"density":dens,"n":e[3],
                "car_e3_mean":round(e[0],2),"car_e3_lo":round(e[1],2),"car_e3_hi":round(e[2],2),
                "total_delay_per_veh_mean":round(dv[0],2),"total_delay_per_veh_lo":round(dv[1],2),"total_delay_per_veh_hi":round(dv[2],2),
                "tram_delay_mean":round(tr[0],2),"tram_delay_lo":round(tr[1],2),"tram_delay_hi":round(tr[2],2)})
    out=pd.DataFrame(rows); out.to_csv("results/pareto_stage2.csv",index=False)
    print("\n"+"="*100); print("V2  pareto_stage2.csv"); print("="*100)
    print(out.to_string(index=False))


def main():
    df=load()
    s2_car(df); s2_paired(df); pareto(df)


if __name__=="__main__":
    main()

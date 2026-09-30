"""
s2_s4_report.py — S2 (per density x window breakdown + paired tests) and
S4 (pareto_stage1.csv) from the Q2 episode CSVs.
"""
from __future__ import annotations
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats

Q2 = Path("results/q2")
VARIANT_OF = {**{f"V1_s{s}": "V1" for s in (0, 1, 2)},
              **{f"V2_s{s}": "V2" for s in (0, 1, 2)},
              **{f"V3_s{s}": "V3" for s in (0, 1)}}
CTRL_ORDER = ["V1", "V2", "V3", "dqn_domain_random_s1", "maxpressure",
              "actuated_y3", "actuated_y3s"]
WIN = {809: "08:00", 1700: "17:00"}


def load():
    df = pd.concat([pd.read_csv(f) for f in sorted(Q2.glob("*.csv"))], ignore_index=True)
    df["gridlock"] = df["gridlock"].astype(str).str.lower().isin(["true", "1"])
    num = ["e3_mean", "total_delay_s", "tram_delay_mean", "tram_delay_max",
           "n_arrived", "n_in_net", "backlog", "phase_0_share", "phase_1_share",
           "phase_2_share"]
    for c in num:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["group"] = df["label"].map(lambda l: VARIANT_OF.get(l, l))
    df["delay_per_veh"] = df["total_delay_s"] / (df["n_arrived"] + df["n_in_net"])
    return df


def ci95(a):
    a = np.asarray(a, float); a = a[~np.isnan(a)]; n = len(a)
    if n < 2:
        return (np.nan, np.nan, np.nan, n)
    m = a.mean(); se = a.std(ddof=1) / np.sqrt(n); t = stats.t.ppf(0.975, n - 1)
    return (m, m - t * se, m + t * se, n)


def paired(dfg, base, metric):
    # dfg already restricted to one density+window; group already variant-aggregated per eval seed
    v = dfg.groupby("seed")[metric].mean()
    b = dfg_base = None
    return v


def s2(df):
    print("=" * 132)
    print("S2  Q2 BREAKDOWN per density x window, per controller (variant-aggregated over training seeds)")
    print("    delay/veh = total_delay_s / (arrived+in_net); grid = gridlocks per 10 eval seeds")
    print("=" * 132)
    for dens in ["1x", "2x", "3x"]:
        for wcode, wname in WIN.items():
            sub = df[(df.density == dens) & (df.window == wcode)]
            print(f"\n── density {dens}  window {wname} ──")
            print(f"  {'controller':<22}{'n':>4}{'arr':>6}{'grid/10':>8}{'E3_mn':>7}"
                  f"{'delay/veh':>10}{'tramMn':>8}{'tramMx':>8}{'ph0':>5}{'ph1':>5}{'ph2':>5}")
            for c in CTRL_ORDER:
                g = sub[sub.group == c]
                if not len(g):
                    continue
                # per eval-seed aggregate (variant averaged over training seeds within seed)
                gg = g.groupby("seed").agg(arr=("n_arrived", "mean"),
                                           grid=("gridlock", "mean"),
                                           e3=("e3_mean", "mean"),
                                           dpv=("delay_per_veh", "mean"),
                                           tmn=("tram_delay_mean", "mean"),
                                           tmx=("tram_delay_max", "mean"),
                                           ph0=("phase_0_share", "mean"),
                                           ph1=("phase_1_share", "mean"),
                                           ph2=("phase_2_share", "mean"))
                print(f"  {c:<22}{len(gg):>4}{gg.arr.mean():>6.0f}{gg.grid.mean()*10:>8.1f}"
                      f"{gg.e3.mean():>7.2f}{gg.dpv.mean():>10.1f}{gg.tmn.mean():>8.1f}"
                      f"{gg.tmx.mean():>8.1f}{gg.ph0.mean():>5.2f}{gg.ph1.mean():>5.2f}"
                      f"{gg.ph2.mean():>5.2f}")
            # paired diffs in this cell
            print(f"  paired diff (variant avg over train seeds, paired by eval seed; neg=variant better):")
            for base in ["maxpressure", "actuated_y3s"]:
                bser = sub[sub.group == base].groupby("seed")["e3_mean"].mean()
                bd = sub[sub.group == base].groupby("seed")["delay_per_veh"].mean()
                for variant in ["V1", "V2", "V3"]:
                    for metric, bs in [("E3", bser), ("delay/veh", bd)]:
                        col = "e3_mean" if metric == "E3" else "delay_per_veh"
                        vser = sub[sub.group == variant].groupby("seed")[col].mean()
                        m = pd.concat([vser, bs], axis=1, keys=["v", "b"]).dropna()
                        if len(m) < 2:
                            continue
                        d = (m.v - m.b).values
                        mm, lo, hi, n = ci95(d)
                        _, p = stats.ttest_rel(m.v.values, m.b.values)
                        print(f"     {variant} vs {base:<13} {metric:<9} "
                              f"diff={mm:>8.2f} CI=[{lo:>7.2f},{hi:>7.2f}] p={p:.3g} (n={n})")


def s4(df):
    print("\n" + "=" * 100)
    print("S4  pareto_stage1.csv  (per controller x density; mean +/- 95% CI; n)")
    print("=" * 100)
    rows = []
    for c in CTRL_ORDER:
        for dens in ["1x", "2x", "3x"]:
            g = df[(df.group == c) & (df.density == dens)]
            if not len(g):
                continue
            e3 = ci95(g.e3_mean); dpv = ci95(g.delay_per_veh); tr = ci95(g.tram_delay_mean)
            rows.append({"controller": c, "density": dens, "n": e3[3],
                         "car_e3_mean": round(e3[0], 2), "car_e3_lo": round(e3[1], 2),
                         "car_e3_hi": round(e3[2], 2),
                         "total_delay_per_veh_mean": round(dpv[0], 2),
                         "total_delay_per_veh_lo": round(dpv[1], 2),
                         "total_delay_per_veh_hi": round(dpv[2], 2),
                         "tram_delay_mean": round(tr[0], 2), "tram_delay_lo": round(tr[1], 2),
                         "tram_delay_hi": round(tr[2], 2)})
    out = pd.DataFrame(rows)
    out.to_csv("results/pareto_stage1.csv", index=False)
    print(out.to_string(index=False))


def main():
    df = load()
    s2(df)
    s4(df)


if __name__ == "__main__":
    main()

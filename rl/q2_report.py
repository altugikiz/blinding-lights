"""
q2_report.py — aggregate Q2 final-evaluation results + paired tests (PROTOCOL.md).
"""
from __future__ import annotations
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats

Q2 = Path("results/q2")
VARIANT_OF = {  # label -> variant family
    **{f"V1_s{s}": "V1" for s in (0, 1, 2)},
    **{f"V2_s{s}": "V2" for s in (0, 1, 2)},
    **{f"V3_s{s}": "V3" for s in (0, 1)},
}


def load():
    df = pd.concat([pd.read_csv(f) for f in sorted(Q2.glob("*.csv"))], ignore_index=True)
    df["gridlock"] = df["gridlock"].astype(str).str.lower().isin(["true", "1"])
    for c in ["e3_mean", "e3_median", "e3_p95", "total_delay_s", "travel_mean",
              "tram_delay_mean", "tram_delay_max", "tram_pct_stopped",
              "phase_0_share", "phase_1_share", "phase_2_share"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def agg_block(df, keycols, title):
    print("\n" + "=" * 140)
    print(title)
    print("=" * 140)
    hdr = (f"{'group':<24}{'dens':>4}{'n':>4}{'arr':>6}{'grid':>6}{'E3_mn':>7}{'E3_md':>7}"
           f"{'E3_p95':>7}{'totDelay':>10}{'travel':>7}{'tramMn':>8}{'tramMx':>8}"
           f"{'tram%st':>8}{'ph0':>5}{'ph1':>5}{'ph2':>5}")
    print(hdr); print("-" * len(hdr))
    for key, g in df.groupby(keycols):
        name = key if isinstance(key, str) else key[0]
        for dens in ["1x", "2x", "3x"]:
            gd = g[g.density == dens]
            if not len(gd):
                continue
            print(f"{str(name):<24}{dens:>4}{len(gd):>4}{gd.n_arrived.mean():>6.0f}"
                  f"{int(gd.gridlock.sum()):>6}{gd.e3_mean.mean():>7.2f}{gd.e3_median.mean():>7.2f}"
                  f"{gd.e3_p95.mean():>7.1f}{gd.total_delay_s.mean():>10.0f}{gd.travel_mean.mean():>7.1f}"
                  f"{gd.tram_delay_mean.mean():>8.1f}{gd.tram_delay_max.mean():>8.1f}"
                  f"{gd.tram_pct_stopped.mean():>8.1f}{gd.phase_0_share.mean():>5.2f}"
                  f"{gd.phase_1_share.mean():>5.2f}{gd.phase_2_share.mean():>5.2f}")


def paired(df, variant, baseline_label, metric):
    # aggregate variant over training seeds -> mean per (density,window,seed); pair with baseline
    v = df[df.label.map(lambda l: VARIANT_OF.get(l) == variant)]
    vg = v.groupby(["density", "window", "seed"])[metric].mean().reset_index()
    b = df[df.label == baseline_label].groupby(["density", "window", "seed"])[metric].mean().reset_index()
    m = vg.merge(b, on=["density", "window", "seed"], suffixes=("_v", "_b")).dropna()
    a = m[f"{metric}_v"].values; c = m[f"{metric}_b"].values
    d = a - c; n = len(d)
    if n < 2:
        print(f"    {variant:<4} vs {baseline_label:<14} {metric:<14} n={n} (insufficient)")
        return
    md = d.mean(); se = d.std(ddof=1) / np.sqrt(n)
    tcrit = stats.t.ppf(0.975, n - 1)
    lo, hi = md - tcrit * se, md + tcrit * se
    _, p = stats.ttest_rel(a, c)
    print(f"    {variant:<4} vs {baseline_label:<14} {metric:<14} n={n:>3} "
          f"meanV={a.mean():>9.2f} meanB={c.mean():>9.2f} diff={md:>9.2f} "
          f"95%CI=[{lo:>8.2f},{hi:>8.2f}] p={p:.3g}")


def main():
    df = load()
    print(f"loaded {len(df)} episodes from {df.label.nunique()} controllers, "
          f"windows={sorted(df.window.unique())}")

    agg_block(df, ["label"],
              "Q2.A  PER CONTROLLER (per training seed) x density  (pooled over seeds 42-51 & both windows; n=20 each; grid=count/20)")

    # variant-aggregated: relabel
    df2 = df.copy()
    df2["group"] = df2["label"].map(lambda l: VARIANT_OF.get(l, l))
    agg_block(df2, ["group"],
              "Q2.B  VARIANT-AGGREGATED (V1/V2/V3 over training seeds) + baselines x density")

    print("\n" + "=" * 140)
    print("Q2.C  PAIRED DIFFERENCES (paired by density,window,eval seed; variant averaged over training seeds; "
          "negative diff = variant lower/better)")
    print("=" * 140)
    for metric in ["e3_mean", "total_delay_s", "tram_delay_mean"]:
        for variant in ["V1", "V2", "V3"]:
            paired(df, variant, "maxpressure", metric)
        for variant in ["V1", "V2", "V3"]:
            paired(df, variant, "actuated_y3s", metric)
        print()


if __name__ == "__main__":
    main()

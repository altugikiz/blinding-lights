"""
q1_select.py — checkpoint selection per PROTOCOL.md.

Among checkpoints with ZERO gridlocks across the 6 validation episodes (1x/2x/3x x
seeds 101/102, 08:00-09:00), pick the one with the LOWEST mean car E3. Tram delay is
NOT a selection criterion (reported as an outcome only). If a run has no zero-gridlock
checkpoint, it is reported and NOT selected.

Writes results/q1_selection.csv and prints the Q1 table.
"""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
import pandas as pd

Q1 = Path("results/q1")


def main():
    frames = [pd.read_csv(f) for f in sorted(Q1.glob("*.csv"))]
    df = pd.concat(frames, ignore_index=True)
    df["gridlock"] = df["gridlock"].astype(str).str.lower().isin(["true", "1"])

    sel_rows = []
    print("=" * 118)
    print("Q1  CHECKPOINT SELECTION (zero-gridlock checkpoints; lowest mean car E3). "
          "Validation 1x/2x/3x x seeds 101/102, 08:00-09:00.")
    print("=" * 118)
    for (V, S), g in df.groupby(["variant", "run_seed"]):
        # per checkpoint: gridlock count (of 6), mean E3, per-density E3, tram, ph1
        per_ck = []
        for steps, gk in g.groupby("steps"):
            n_grid = int(gk["gridlock"].sum())
            per_ck.append({
                "steps": steps, "n_grid": n_grid,
                "e3_mean": gk["e3_mean"].astype(float).mean(),
                "e3_1x": gk[gk.density == "1x"]["e3_mean"].astype(float).mean(),
                "e3_2x": gk[gk.density == "2x"]["e3_mean"].astype(float).mean(),
                "e3_3x": gk[gk.density == "3x"]["e3_mean"].astype(float).mean(),
                "tram": gk["tram_delay_mean"].astype(float).mean(),
                "tram_max": gk["tram_delay_max"].astype(float).max(),
                "tram_pct": gk["tram_pct_stopped"].astype(float).mean(),
                "ph1": gk["phase_1_share"].astype(float).mean(),
            })
        pdf = pd.DataFrame(per_ck).sort_values("steps")
        zero = pdf[pdf["n_grid"] == 0]
        print(f"\n── {V}_s{S} ──  ({len(zero)}/{len(pdf)} checkpoints are zero-gridlock)")
        if zero.empty:
            print("   NO zero-gridlock checkpoint -> NOT selected.")
            sel_rows.append({"variant": V, "run_seed": S, "selected_steps": None,
                             "note": "no zero-gridlock checkpoint"})
            # still show the least-gridlocked checkpoints for context
            show = pdf.sort_values(["n_grid", "e3_mean"]).head(5)
            print(f"   {'steps':>7}{'grid/6':>7}{'E3_mn':>7}{'E3_1x':>7}{'E3_2x':>7}{'E3_3x':>7}{'tram':>8}{'ph1':>6}")
            for _, r in show.iterrows():
                print(f"   {int(r.steps):>7}{int(r.n_grid):>7}{r.e3_mean:>7.2f}{r.e3_1x:>7.2f}"
                      f"{r.e3_2x:>7.2f}{r.e3_3x:>7.2f}{r.tram:>8.1f}{r.ph1:>6.2f}")
            continue
        best = zero.sort_values("e3_mean").iloc[0]
        sel_rows.append({"variant": V, "run_seed": S, "selected_steps": int(best.steps),
                         "e3_mean": round(float(best.e3_mean), 2),
                         "e3_1x": round(float(best.e3_1x), 2),
                         "e3_2x": round(float(best.e3_2x), 2),
                         "e3_3x": round(float(best.e3_3x), 2),
                         "val_tram_mean": round(float(best.tram), 1),
                         "val_tram_max": round(float(best.tram_max), 1),
                         "val_tram_pct": round(float(best.tram_pct), 1),
                         "val_ph1": round(float(best.ph1), 3),
                         "note": "selected"})
        print(f"   SELECTED steps={int(best.steps)}  mean car E3={best.e3_mean:.2f} s")
        print(f"   {'steps':>7}{'grid/6':>7}{'E3_mn':>7}{'E3_1x':>7}{'E3_2x':>7}{'E3_3x':>7}"
              f"{'tramCD':>8}{'tramMx':>8}{'tram%st':>8}{'ph1':>6}")
        for _, r in zero.sort_values("e3_mean").head(6).iterrows():
            tag = " <=" if int(r.steps) == int(best.steps) else ""
            print(f"   {int(r.steps):>7}{int(r.n_grid):>7}{r.e3_mean:>7.2f}{r.e3_1x:>7.2f}"
                  f"{r.e3_2x:>7.2f}{r.e3_3x:>7.2f}{r.tram:>8.1f}{r.tram_max:>8.1f}"
                  f"{r.tram_pct:>8.1f}{r.ph1:>6.2f}{tag}")

    sdf = pd.DataFrame(sel_rows)
    sdf.to_csv("results/q1_selection.csv", index=False)
    print("\n" + "=" * 118)
    print("Q1 SELECTION SUMMARY (E3 = validation car junction control delay; "
          "tram delay & ph1 = OUTCOMES, not selection criteria)")
    print("=" * 118)
    print(sdf.to_string(index=False))
    Path("results/q1_selection.json").write_text(json.dumps(sel_rows, indent=2))


if __name__ == "__main__":
    main()

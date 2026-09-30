"""
v1_select.py — stage-2 checkpoint selection per PROTOCOL_STAGE2.md (== PROTOCOL.md Q1).
Among checkpoints with ZERO gridlocks across the 6 validation episodes (1x/2x/3x x
101/102, WITH mask, max_green=40), pick the lowest mean car E3. Tram delay/ph1 are
outcomes only. If no zero-gridlock checkpoint, do not select.
Writes results/v1_selection.csv.
"""
from __future__ import annotations
import json
from pathlib import Path
import pandas as pd

V1 = Path("results/v1")


def main():
    df = pd.concat([pd.read_csv(f) for f in sorted(V1.glob("*.csv"))], ignore_index=True)
    df["gridlock"] = df["gridlock"].astype(str).str.lower().isin(["true", "1"])
    sel = []
    print("=" * 120)
    print("V1  STAGE-2 CHECKPOINT SELECTION (zero-gridlock, lowest mean car E3; "
          "validation 1x/2x/3x x seeds 101/102, 08:00-09:00, WITH mask, max_green=40)")
    print("=" * 120)
    for (V, S), g in df.groupby(["variant", "run_seed"]):
        per = []
        for steps, gk in g.groupby("steps"):
            per.append({"steps": steps, "n_grid": int(gk["gridlock"].sum()),
                        "e3": gk["e3_mean"].astype(float).mean(),
                        "e1": gk[gk.density=="1x"]["e3_mean"].astype(float).mean(),
                        "e2": gk[gk.density=="2x"]["e3_mean"].astype(float).mean(),
                        "e3d": gk[gk.density=="3x"]["e3_mean"].astype(float).mean(),
                        "tram": gk["tram_delay_mean"].astype(float).mean(),
                        "tram_max": gk["tram_delay_max"].astype(float).max(),
                        "tram_pct": gk["tram_pct_stopped"].astype(float).mean(),
                        "ph1": gk["phase_1_share"].astype(float).mean()})
        pdf = pd.DataFrame(per).sort_values("steps")
        zero = pdf[pdf.n_grid == 0]
        print(f"\n-- {V}_s{S} --  ({len(zero)}/{len(pdf)} zero-gridlock)")
        if zero.empty:
            print("   NO zero-gridlock checkpoint -> NOT selected.")
            show = pdf.sort_values(["n_grid", "e3"]).head(5)
            print(f"   {'steps':>7}{'grid/6':>7}{'E3':>7}{'E3_1x':>7}{'E3_2x':>7}{'E3_3x':>7}{'tram':>8}{'ph1':>6}")
            for _, r in show.iterrows():
                print(f"   {int(r.steps):>7}{int(r.n_grid):>7}{r.e3:>7.2f}{r.e1:>7.2f}{r.e2:>7.2f}{r.e3d:>7.2f}{r.tram:>8.1f}{r.ph1:>6.2f}")
            sel.append({"variant": V, "run_seed": S, "selected_steps": None, "note": "no zero-gridlock checkpoint"})
            continue
        best = zero.sort_values("e3").iloc[0]
        sel.append({"variant": V, "run_seed": S, "selected_steps": int(best.steps),
                    "e3_mean": round(float(best.e3),2), "e3_1x": round(float(best.e1),2),
                    "e3_2x": round(float(best.e2),2), "e3_3x": round(float(best.e3d),2),
                    "val_tram_mean": round(float(best.tram),1), "val_tram_max": round(float(best.tram_max),1),
                    "val_tram_pct": round(float(best.tram_pct),1), "val_ph1": round(float(best.ph1),3),
                    "note": "selected"})
        print(f"   SELECTED steps={int(best.steps)}  mean car E3={best.e3:.2f} s")
        print(f"   {'steps':>7}{'grid/6':>7}{'E3':>7}{'E3_1x':>7}{'E3_2x':>7}{'E3_3x':>7}{'tramCD':>8}{'tramMx':>8}{'tram%st':>8}{'ph1':>6}")
        for _, r in zero.sort_values("e3").head(6).iterrows():
            tag=" <=" if int(r.steps)==int(best.steps) else ""
            print(f"   {int(r.steps):>7}{int(r.n_grid):>7}{r.e3:>7.2f}{r.e1:>7.2f}{r.e2:>7.2f}{r.e3d:>7.2f}{r.tram:>8.1f}{r.tram_max:>8.1f}{r.tram_pct:>8.1f}{r.ph1:>6.2f}{tag}")
    sdf = pd.DataFrame(sel)
    sdf.to_csv("results/v1_selection.csv", index=False)
    Path("results/v1_selection.json").write_text(json.dumps(sel, indent=2))
    print("\n" + "=" * 120)
    print("V1 SELECTION SUMMARY (E3 = validation car junction control delay; tram/ph1 = outcomes)")
    print("=" * 120)
    print(sdf.to_string(index=False))


if __name__ == "__main__":
    main()

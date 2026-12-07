"""
d1_curves.py — D1: learning curves of the 32 Phase B runs from their training logs
(train_log.csv, action_log.csv, summary.json; health_models.csv for the health flags).

Outputs (diagnosis dir): d1_summary.csv, d1_curves_eps.png, d1_curves_faithful.png.
Insertion backlog is NOT in the training logs (not logged); nothing is inferred for it.

Classification (stated before looking at the per-run table; thresholds are diagnostic choices):
  rolling gridlock rate over 40 consecutive training episodes (all levels 1x–3x pooled);
  "post" = episodes ending after 20 000 steps (eps arm: ε has reached 0.05);
  g_best = min post rolling rate, g_last = gridlock rate of the last 25 % of episodes.
  OK                    g_last <= 0.25 and 0 health-check gridlocks
  LEARNED_BUT_BRITTLE   g_last <= 0.25 and >= 1 health-check gridlock
  LEARNED_THEN_DEGRADED g_best <= 0.25 and g_last > 0.25
  NEVER_LEARNED         g_best > 0.25
Usage: python d1_curves.py <phase_b_dir> <out_dir>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np                            # noqa: E402
import pandas as pd                           # noqa: E402
from PIL import Image, ImageDraw, ImageFont   # noqa: E402

W = 40
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]   # categorical slots 1-5
RUN_INK, MED_INK, TXT2 = "#c7c7c7", "#257de0", "#666666"


def load(pb: Path, run: str) -> pd.DataFrame:
    t = pd.read_csv(pb / run / "train_log.csv")
    a = pd.read_csv(pb / run / "action_log.csv").drop(columns=["n_steps"])
    t = t.merge(a, on=["episode", "num_timesteps"])
    t["arr_frac"] = t.n_arrived_cars / t.n_scheduled_cars
    t["r_per_step"] = t.ep_reward_scaled / t.n_steps
    t["eps"] = t.eps_sum / t.n_steps
    for i in range(5):
        t[f"sh{i}"] = t[f"a{i}"] / t.n_steps
    return t


def classify(t, health_grid):
    roll = t.gridlock.rolling(W, min_periods=W).mean()
    post = roll[t.num_timesteps > 20_000].dropna()
    g_best = float(post.min()) if len(post) else float("nan")
    g_last = float(t.gridlock.iloc[-len(t) // 4:].mean())
    if g_last <= 0.25:
        c = "OK" if health_grid == 0 else "LEARNED_BUT_BRITTLE"
    elif g_best <= 0.25:
        c = "LEARNED_THEN_DEGRADED"
    else:
        c = "NEVER_LEARNED"
    return c, g_best, g_last


def main():
    pb, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    hm = pd.read_csv(pb / "health" / "health_models.csv").set_index("name")
    rows, data = [], {}
    for arm in ("eps", "faithful"):
        for s in range(4101, 4117):
            run = f"{arm}_{s}"
            t = load(pb, run)
            data[run] = t
            sm = json.load(open(pb / run / "summary.json"))
            h = hm.loc[run]
            c, gb, gl = classify(t, int(h.gridlocks))
            q = len(t) // 4
            last, first = t.iloc[-q:], t.iloc[:q]
            rows.append({
                "run": run, "arm": arm, "seed": s, "class": c, "episodes": len(t),
                "g_explore_le20k": round(t[t.num_timesteps <= 20_000].gridlock.mean(), 3),
                "g_best_post_roll40": round(gb, 3), "g_last_quarter": round(gl, 3),
                "g_last_quarter_1x": round(last[last.level == 1.0].gridlock.mean(), 3),
                "car_e3_first_q": round(first.car_e3.mean(), 1), "car_e3_last_q": round(last.car_e3.mean(), 1),
                "tram_last_q": round(last.tram_delay.mean(), 1),
                "arr_frac_last_q": round(last.arr_frac.mean(), 3),
                "r_per_step_first_q": round(first.r_per_step.mean(), 3),
                "r_per_step_last_q": round(last.r_per_step.mean(), 3),
                "steps_per_ep_last_q": round(last.n_steps.mean(), 1),
                "td_loss_last_q": round(pd.to_numeric(last.td_loss, errors="coerce").mean(), 3),
                **{f"share_{p}_last_q": round(last[f"a{i}"].sum() / last.n_steps.sum(), 3)
                   for i, p in enumerate(["P1", "P2", "P3", "P4", "PT"])},
                "invalid_after_warmup_eps": sm.get("invalid_actions_after_warmup_episodes"),
                "collapsed_ckpts": sm.get("collapsed_checkpoints"),
                "health_gridlocks": int(h.gridlocks), "health_car_e3": h.car_e3_mean,
                "health_collapsed": int(h.collapsed), "health_never_pt": int(h.never_pt_when_detected),
            })
    df = pd.DataFrame(rows)
    df.to_csv(out / "d1_summary.csv", index=False)
    print(df.groupby(["arm", "class"]).size())

    plot_arms(data, out)


def _font(sz):
    for f in ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Helvetica.ttc"):
        try:
            return ImageFont.truetype(f, sz)
        except OSError:
            pass
    return ImageFont.load_default()


def _hex(c):
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


def plot_arms(data, out):
    """PIL line charts (matplotlib is not in rl/venv; no installs allowed)."""
    panels = [("r_per_step", "return per decision (scaled)"), ("car_e3", "car E3 delay [s]"),
              ("tram_delay", "tram delay [s]"), ("arr_frac", "arrived / scheduled cars"),
              ("gridlock", "gridlock rate"), ("td_loss", "TD loss (last update)"),
              ("eps", "epsilon (mean over episode)"), ("shares", "action shares (arm mean)")]
    grid = np.linspace(0, 200_000, 101)
    PW, PH, M = 420, 300, 56
    f9, f11, f13 = _font(11), _font(13), _font(16)
    for arm in ("eps", "faithful"):
        runs = [f"{arm}_{s}" for s in range(4101, 4117)]
        img = Image.new("RGB", (4 * PW, 2 * PH + 40), "white")
        d = ImageDraw.Draw(img)
        d.text((10, 8), f"Phase B training curves, arm '{arm}': grey = one run (rolling {W} episodes), "
               "blue = median of 16 runs; x = training timesteps 0-200k; levels 1x-3x mixed",
               fill=_hex("#191919"), font=f13)
        for n, (k, title) in enumerate(panels):
            ox, oy = (n % 4) * PW, 40 + (n // 4) * PH
            x0, x1, y0, y1 = ox + M, ox + PW - 14, oy + 26, oy + PH - 34
            d.text((ox + M, oy + 4), title, fill=_hex("#191919"), font=f11)
            if k == "shares":
                acc = np.zeros((5, len(grid)))
                for r in runs:
                    t = data[r]
                    for i in range(5):
                        acc[i] += np.interp(grid, t.num_timesteps, t[f"sh{i}"].rolling(W, min_periods=1).mean())
                acc /= len(runs)
                lo, hi = 0.0, 1.0
                cum = np.zeros(len(grid))
                for i in range(5):
                    top = cum + acc[i]
                    pts = [(x0 + (x1 - x0) * g / 200_000, y1 - (y1 - y0) * v) for g, v in zip(grid, top)]
                    pts += [(x0 + (x1 - x0) * g / 200_000, y1 - (y1 - y0) * v) for g, v in zip(grid[::-1], cum[::-1])]
                    d.polygon(pts, fill=_hex(SERIES[i]), outline="white")
                    cum = top
                labels = ["P1 Meltem W", "P2 Meltem E", "P3 Baha S", "P4 Baha N", "PT"]
                for i, lab in enumerate(labels):
                    lx = x0 + 4 + i * 70
                    d.rectangle([lx, y1 + 18, lx + 9, y1 + 27], fill=_hex(SERIES[i]))
                    d.text((lx + 12, y1 + 16), lab, fill=_hex(TXT2), font=_font(9))
            else:
                curves, raw = [], []
                for r in runs:
                    t = data[r]
                    y = pd.to_numeric(t[k], errors="coerce")
                    y = (y.rolling(W, min_periods=1).mean() if k != "eps" else y).ffill().bfill()
                    raw.append((t.num_timesteps.values, y.values))
                    curves.append(np.interp(grid, t.num_timesteps, y))
                allv = np.concatenate([v for _, v in raw])
                lo, hi = float(np.nanpercentile(allv, 1)), float(np.nanpercentile(allv, 99))
                if k in ("gridlock", "arr_frac", "eps"):
                    lo, hi = 0.0, 1.0
                hi = hi if hi > lo else lo + 1
                sx = lambda g: x0 + (x1 - x0) * g / 200_000
                sy = lambda v: y1 - (y1 - y0) * (min(max(v, lo), hi) - lo) / (hi - lo)
                for xs, ys in raw:
                    d.line([(sx(a), sy(b)) for a, b in zip(xs, ys)], fill=_hex(RUN_INK), width=1)
                med = np.median(curves, axis=0)
                d.line([(sx(a), sy(b)) for a, b in zip(grid, med)], fill=_hex(MED_INK), width=3)
            for j in range(3):
                v = lo + (hi - lo) * j / 2
                yy = y1 - (y1 - y0) * j / 2
                d.line([(x0, yy), (x1, yy)], fill=(235, 235, 235), width=1)
                d.text((ox + 4, yy - 7), f"{v:.3g}", fill=_hex(TXT2), font=f9)
            d.line([(x0, y1), (x1, y1)], fill=_hex(TXT2), width=1)
            if k != "shares":
                for g in (0, 100_000, 200_000):
                    d.text((x0 + (x1 - x0) * g / 200_000 - 12, y1 + 4), f"{g // 1000}k", fill=_hex(TXT2), font=f9)
        img.save(out / f"d1_curves_{arm}.png", optimize=True)


if __name__ == "__main__":
    main()

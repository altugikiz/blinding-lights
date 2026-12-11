"""
make_demos.py (branch replay-export) — STEP 4. Produce the fixed demo replay set (no substitution)
by invoking record_episode.py per episode, then validate each folder and build replay/demo/README.md.
Episodes are fixed here in advance. Resumable (skips a folder that already validates).

Per controller (RL, MPpTSP):
  normal_1x, dense_2x, high_3x : Study D test seed 8001, first window (0809).
  ambulance_2x_off, ambulance_2x_on : ambulance-final seed 9021, first window (0809), baha_north,
      protocol departure rule (identical ON/OFF).
  ambulance_1x_on_<approach> for baha_north, meltem_east, baha_south, meltem_west :
      seed 9021, first window (0809), protocol departure rule.
"""
from __future__ import annotations
import os, sys, json, subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
HERE = REPO/"replay"
DEMO = HERE/"demo"; DEMO.mkdir(parents=True, exist_ok=True)
RES = REPO/"rl"/"results"
PY = sys.executable
ENV = dict(os.environ, REPLAY_TMP=os.environ.get("REPLAY_TMP", "/tmp/replay_work"))

WINDOW = "0809"  # first window of PROTOCOL_STUDY_D.md / ambulance-final
CTRL_STUDYD = {"RL": "V3bD_w30_mg60_s0", "MPpTSP": "ptsp_mg60_D100"}
CTRL_AMB = {"RL": "V3bD_w30_mg60_s0", "MPpTSP": "MPpTSP"}
APPROACHES = ["baha_north", "meltem_east", "baha_south", "meltem_west"]


def studyd_cell(ctrl, dens):
    return RES/"study_d"/"test"/"per_episode"/f"{CTRL_STUDYD[ctrl]}_{dens}_8001_{WINDOW}_episode.csv"


def amb_cell(ctrl, dens, rule, approach):
    return RES/"ambulance_final"/"per_episode"/f"{CTRL_AMB[ctrl]}_{dens}_{rule}_9021_{WINDOW}_{approach}.csv"


def episodes():
    eps = []
    for ctrl in ("RL", "MPpTSP"):
        for scen, dens in (("normal_1x", "1x"), ("dense_2x", "2x"), ("high_3x", "3x")):
            eps.append(dict(scenario=scen, controller=ctrl, seed=8001, density=dens,
                            ambulance="none", approach=None, stored=studyd_cell(ctrl, dens)))
        for rule in ("off", "on"):
            eps.append(dict(scenario=f"ambulance_2x_{rule}", controller=ctrl, seed=9021, density="2x",
                            ambulance=rule, approach="baha_north", stored=amb_cell(ctrl, "2x", rule, "baha_north")))
        for ap in APPROACHES:
            eps.append(dict(scenario=f"ambulance_1x_on_{ap}", controller=ctrl, seed=9021, density="1x",
                            ambulance="on", approach=ap, stored=amb_cell(ctrl, "1x", "on", ap)))
    return eps


def folder(ep):
    return DEMO/f"{ep['scenario']}_{ep['controller']}"


def dir_size(p):
    return sum(f.stat().st_size for f in Path(p).rglob("*") if f.is_file())


def run_one(ep):
    out = folder(ep)
    cmd = [PY, str(HERE/"record_episode.py"),
           "--controller", ep["controller"], "--scenario", ep["scenario"],
           "--seed", str(ep["seed"]), "--window", WINDOW, "--density", ep["density"],
           "--ambulance", ep["ambulance"], "--out", str(out)]
    if ep["approach"]:
        cmd += ["--approach", ep["approach"]]
    if ep["stored"].exists():
        cmd += ["--stored-cell", str(ep["stored"])]
    r = subprocess.run(cmd, env=ENV, capture_output=True, text=True)
    rec_ok = (r.returncode == 0)
    # standalone validate
    v = subprocess.run([PY, str(HERE/"validate_replay.py"), str(out)], env=ENV, capture_output=True, text=True)
    valid = (v.returncode == 0)
    if not rec_ok:
        tail = "\n".join(l for l in r.stdout.splitlines() if l.strip().startswith('"problems"') or "FAIL" in l)
        print(f"  !! record FAIL {out.name}: rc={r.returncode}\n{r.stdout[-800:]}")
    return rec_ok, valid


def main():
    eps = episodes()
    rows = []
    for ep in eps:
        out = folder(ep)
        # resume: skip if already valid
        if (out/"manifest.json").exists():
            v = subprocess.run([PY, str(HERE/"validate_replay.py"), str(out)], env=ENV, capture_output=True, text=True)
            if v.returncode == 0:
                print(f"skip (valid) {out.name}")
            else:
                print(f"re-run (invalid) {out.name}")
                run_one(ep)
        else:
            print(f"record {out.name} ...", flush=True)
            run_one(ep)
        # collect
        m = json.load(open(out/"metrics.json", encoding="utf-8")) if (out/"metrics.json").exists() else {}
        man = json.load(open(out/"manifest.json", encoding="utf-8")) if (out/"manifest.json").exists() else {}
        v = subprocess.run([PY, str(HERE/"validate_replay.py"), str(out)], env=ENV, capture_output=True, text=True)
        pct = m.get("percentile_in_cell") or {}
        amb = m.get("ambulance") or {}
        a4 = m.get("ambulance_paired_improvement_percentile") or {}
        sc = m.get("stored_comparison") or {}
        sc_counts = {k: sum(1 for x in sc.values() if x["status"] == k) for k in ("match", "not_available", "mismatch")}
        rows.append({
            "scenario": ep["scenario"], "controller": ep["controller"],
            "car_e3_s": m.get("car_e3_s"), "tram_delay_s": m.get("tram_delay_s"),
            "amb_timeloss_s": amb.get("timeloss_zone_s"), "amb_halt_s": amb.get("halt_zone_s"),
            "gridlock": m.get("gridlock"), "collisions": m.get("collisions"),
            "teleports": m.get("teleports"),
            "internal_warn": m.get("junction_internal_collision_warnings"),
            "notclear": m.get("notclear_at_green_onset"),
            "pct_car_e3": pct.get("car_e3"), "pct_tram": pct.get("tram_delay"),
            "a4_tl_pctile": a4.get("absolute_timeloss_percentile_in_cell"),
            "a4_improve_s": a4.get("paired_on_off_improvement_s"),
            "a4_improve_pct_pool": a4.get("improvement_percentile_pooled_over_approaches"),
            "a4_improve_pct_app": a4.get("improvement_percentile_same_approach"),
            "depart_s": (man.get("ambulance") or {}).get("depart_s"),
            "valid": "PASS" if v.returncode == 0 else "FAIL",
            "sc_match": sc_counts["match"], "sc_na": sc_counts["not_available"], "sc_mismatch": sc_counts["mismatch"],
            "size_kb": round(dir_size(out)/1024, 1),
        })
    (DEMO/"demos_index.json").write_text(json.dumps(rows, indent=1), encoding="utf-8", newline="\n")
    speed = speed_ratio_summary()
    write_readme(rows, speed)
    total = dir_size(DEMO) + dir_size(HERE/"network")
    print(f"\nTotal replay size (demo + network): {total/1024/1024:.1f} MB over {len(rows)} replays")
    print("speed ratio per class (max speed/limit):", speed)
    nfail = sum(1 for r in rows if r["valid"] != "PASS")
    nmis = sum(r["sc_mismatch"] for r in rows)
    print(f"stored_comparison across all replays: match={sum(r['sc_match'] for r in rows)} "
          f"not_available={sum(r['sc_na'] for r in rows)} mismatch={nmis}")
    print("ALL VALID" if nfail == 0 else f"{nfail} INVALID")
    if nmis:
        print(f"WARNING: {nmis} stored_comparison mismatches")


def speed_ratio_summary():
    """Max (speed / lane speed-limit) per vehicle class across all demo vehicles.csv.gz."""
    import gzip, csv as _csv
    net = json.load(open(HERE/"network"/"network.json", encoding="utf-8"))
    lim = {l["id"]: l["speed_limit_ms"] for l in net["lanes"]}
    mx = {}
    for f in DEMO.glob("*/vehicles.csv.gz"):
        with gzip.open(f, "rt", newline="", encoding="utf-8") as fh:
            for row in _csv.DictReader(fh):
                L = lim.get(row["lane_id"])
                if not L or float(L) <= 0:
                    continue
                r = float(row["speed_ms"]) / float(L)
                c = row["type"]
                if r > mx.get(c, 0):
                    mx[c] = round(r, 3)
    return mx


def _study_reduction():
    """Study ambulance zone time-loss OFF->ON reduction % per controller x {1x,2x}, from the
    pre-registered summary.csv (so the note cites the study, not the demo)."""
    import pandas as pd
    s = pd.read_csv(REPO/"rl"/"results"/"ambulance_final"/"summary.csv")
    out = {}
    for ctrl in ("V3bD_w30_mg60_s0", "MPpTSP"):
        for d in ("1x", "2x"):
            off = s[(s.controller == ctrl) & (s.density == d) & (s["rule"] == "off")]["amb_timeloss_zone"]
            on = s[(s.controller == ctrl) & (s.density == d) & (s["rule"] == "on")]["amb_timeloss_zone"]
            if len(off) and len(on):
                o, n = float(off.iloc[0]), float(on.iloc[0])
                out[f"{ctrl}|{d}"] = (o, n, round(100 * (o - n) / o, 1))
    return out


def write_readme(rows, speed):
    def f(x):
        return "" if x is None else x
    red = _study_reduction()
    lines = ["# Demo replays — index", "",
             "> **A single fixed demo episode does not reflect the study result.** Each row below is",
             "> **one deterministic episode**; percentiles locate it inside its stored test cell for",
             "> context only. The pre-registered statistical conclusions live in",
             "> `rl/results/RESULTS.md` and `rl/results/ambulance_final/`.", "",
             "## All replays",
             "| scenario | controller | car E3 (s) | tram (s) | amb time-loss (s) | amb halt (s) | gridlock | coll | tele | int.warn | notclr | car-E3 %ile | tram %ile | valid | stored cmp (m/na/mm) | size |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(
            f"| {r['scenario']} | {r['controller']} | {f(r['car_e3_s'])} | {f(r['tram_delay_s'])} | "
            f"{f(r['amb_timeloss_s'])} | {f(r['amb_halt_s'])} | {f(r['gridlock'])} | {f(r['collisions'])} | "
            f"{f(r['teleports'])} | {f(r['internal_warn'])} | {f(r['notclear'])} | "
            f"{f(r['pct_car_e3'])} | {f(r['pct_tram'])} | {r['valid']} | "
            f"{r['sc_match']}/{r['sc_na']}/{r['sc_mismatch']} | {r['size_kb']} KB |")

    # Ambulance A4 percentiles
    lines += ["", "## Ambulance demos — A4 percentiles",
              "Absolute time-loss percentile is within the matching controller × density × rule cell.",
              "Paired ON−OFF improvement (s) = stored OFF − demo ON time-loss for this exact",
              "(seed, window, approach); its percentile is among the study's paired improvements.", "",
              "| scenario | controller | amb time-loss (s) | abs. %ile in cell | ON−OFF improve (s) | improve %ile (pooled) | improve %ile (approach) |",
              "|---|---|---|---|---|---|---|"]
    for r in rows:
        if r["amb_timeloss_s"] is None:
            continue
        lines.append(f"| {r['scenario']} | {r['controller']} | {f(r['amb_timeloss_s'])} | "
                     f"{f(r['a4_tl_pctile'])} | {f(r['a4_improve_s'])} | {f(r['a4_improve_pct_pool'])} | "
                     f"{f(r['a4_improve_pct_app'])} |")

    # single demo vs study note (numbers from files)
    def demo_tl(scn, ctrl):
        m = next((x for x in rows if x["scenario"] == scn and x["controller"] == ctrl), None)
        return m["amb_timeloss_s"] if m else None
    rl1 = red.get("V3bD_w30_mg60_s0|1x"); rl2 = red.get("V3bD_w30_mg60_s0|2x")
    mp1 = red.get("MPpTSP|1x"); mp2 = red.get("MPpTSP|2x")
    rl_off = demo_tl("ambulance_2x_off", "RL"); rl_on = demo_tl("ambulance_2x_on", "RL")
    mp_off = demo_tl("ambulance_2x_off", "MPpTSP"); mp_on = demo_tl("ambulance_2x_on", "MPpTSP")
    lines += ["", "## The demo is one episode, not the study result",
              f"In the **pre-registered study** (`rl/results/ambulance_final/summary.csv`) **both** controllers",
              f"reduce ambulance zone time-loss by about **64–68%** at 1x/2x: RL "
              f"{rl1[0]:.2f}→{rl1[1]:.2f} s (−{rl1[2]}%) at 1x, {rl2[0]:.2f}→{rl2[1]:.2f} s (−{rl2[2]}%) at 2x; "
              f"MP+pTSP {mp1[0]:.2f}→{mp1[1]:.2f} s (−{mp1[2]}%) at 1x, {mp2[0]:.2f}→{mp2[1]:.2f} s (−{mp2[2]}%) at 2x.",
              f"In **this single 2x demo episode** (seed 9021, window 0809, baha_north) the reduction is "
              f"atypical: MP+pTSP {mp_off}→{mp_on} s (small), RL {rl_off}→{rl_on} s (large). A single episode "
              f"is not the paired study mean — see the A4 percentiles above for where this episode sits."]

    # speed ratio
    lines += ["", "## Observed max speed / lane-limit ratio per vehicle class (all demos)",
              "| class | max speed/limit |", "|---|---|"]
    for c in sorted(speed):
        lines.append(f"| {c} | {speed[c]} |")
    lines += ["",
              "SUMO's default `speedFactor` (passenger `norm(1.0, 0.1)`) lets drivers exceed the posted",
              "limit by design; the recorder's speed check uses lane limit × the vehicle's own",
              "`speedFactor` + 1 m/s (see `../CONTRACT.md`). Ambulance departs follow PROTOCOL_AMBULANCE_FINAL",
              "and are identical for the OFF/ON pair. See `../README.md` and `../CONTRACT.md`."]
    (DEMO/"README.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()

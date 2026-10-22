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
        m = json.load(open(out/"metrics.json")) if (out/"metrics.json").exists() else {}
        man = json.load(open(out/"manifest.json")) if (out/"manifest.json").exists() else {}
        v = subprocess.run([PY, str(HERE/"validate_replay.py"), str(out)], env=ENV, capture_output=True, text=True)
        pct = m.get("percentile_in_cell") or {}
        amb = m.get("ambulance") or {}
        rows.append({
            "scenario": ep["scenario"], "controller": ep["controller"],
            "car_e3_s": m.get("car_e3_s"), "tram_delay_s": m.get("tram_delay_s"),
            "amb_timeloss_s": amb.get("timeloss_zone_s"), "amb_halt_s": amb.get("halt_zone_s"),
            "gridlock": m.get("gridlock"), "collisions": m.get("collisions"),
            "pct_car_e3": pct.get("car_e3"), "pct_tram": pct.get("tram_delay"),
            "depart_s": (man.get("ambulance") or {}).get("depart_s"),
            "valid": "PASS" if v.returncode == 0 else "FAIL",
            "size_kb": round(dir_size(out)/1024, 1),
        })
    (DEMO/"demos_index.json").write_text(json.dumps(rows, indent=1))
    write_readme(rows)
    total = dir_size(DEMO) + dir_size(HERE/"network")
    print(f"\nTotal replay size (demo + network): {total/1024/1024:.1f} MB over {len(rows)} replays")
    nfail = sum(1 for r in rows if r["valid"] != "PASS")
    print("ALL VALID" if nfail == 0 else f"{nfail} INVALID")


def write_readme(rows):
    lines = ["# Demo replays — index", "",
             "Each row is **one deterministic episode**, not a statistical result; percentiles locate",
             "the episode inside its stored test cell (Study D test, or ambulance-final cell) for",
             "context only. Statistical conclusions live in `rl/results/RESULTS.md`.", "",
             "| scenario | controller | car E3 (s) | tram delay (s) | amb time-loss (s) | amb halt (s) | gridlock | coll | car-E3 pctile | tram pctile | valid | size |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        def f(x):
            return "" if x is None else x
        lines.append(f"| {r['scenario']} | {r['controller']} | {f(r['car_e3_s'])} | {f(r['tram_delay_s'])} | "
                     f"{f(r['amb_timeloss_s'])} | {f(r['amb_halt_s'])} | {f(r['gridlock'])} | {f(r['collisions'])} | "
                     f"{f(r['pct_car_e3'])} | {f(r['pct_tram'])} | {r['valid']} | {r['size_kb']} KB |")
    lines += ["",
              "**Percentile** = share of episodes in the same stored test cell with a value below this",
              "episode's (so a low car-E3 percentile = this episode is among the faster ones in its cell).",
              "Ambulance departure times follow the PROTOCOL_AMBULANCE_FINAL deterministic rule and are",
              "identical for the OFF/ON pair. See `../CONTRACT.md` and `../README.md`."]
    (DEMO/"README.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()

"""
make_representative.py (branch replay-export) — STEP 1. Record the rule-selected representative
ambulance episodes (OFF and ON) for each controller into 4 NEW demo folders, using the existing
recorder, then inject the representative-selection provenance into each manifest. Reads
replay/demo/representative_selection.json (produced by select_representative.py). Does not modify
the 18 existing demo folders.
"""
from __future__ import annotations
import os, sys, json, hashlib, subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
HERE = REPO/"replay"
DEMO = HERE/"demo"
PE = REPO/"rl"/"results"/"ambulance_final"/"per_episode"
PY = sys.executable
ENV = dict(os.environ, REPLAY_TMP=os.environ.get("REPLAY_TMP", "/tmp/replay_rep"))
SHORT = {"V3bD_w30_mg60_s0": "RL", "MPpTSP": "MPpTSP"}
LABEL = "representative episode selected by median paired improvement (not random)"


def main():
    sel = json.load(open(DEMO/"representative_selection.json", encoding="utf-8"))
    rule_text = sel["selection_rule"]
    results = []
    for ctrl, info in sel["controllers"].items():
        short = SHORT[ctrl]
        s = info["selected"]
        seed, window, approach = s["seed"], s["window"], s["approach"]
        for rule in ("off", "on"):
            out = DEMO/f"ambulance_2x_representative_{rule}_{short}"
            stored = PE/f"{ctrl}_2x_{rule}_{seed}_{window}_{approach}.csv"
            cmd = [PY, str(HERE/"record_episode.py"), "--controller", short,
                   "--scenario", f"ambulance_2x_representative_{rule}", "--seed", str(seed),
                   "--window", window, "--density", "2x", "--ambulance", rule,
                   "--approach", approach, "--out", str(out)]
            if stored.exists():
                cmd += ["--stored-cell", str(stored)]
            r = subprocess.run(cmd, env=ENV, capture_output=True, text=True)
            rec_ok = (r.returncode == 0)
            if not rec_ok:
                print(f"!! record FAILED {out.name}: rc={r.returncode}\n{r.stdout[-1500:]}")
            # inject representative provenance into the manifest (additive; does not touch the
            # hashed data files vehicles/signals/events/metrics)
            man_path = out/"manifest.json"
            if man_path.exists():
                man = json.load(open(man_path, encoding="utf-8"))
                man["representative_selection"] = {
                    "label": LABEL,
                    "selection_rule": rule_text,
                    "controller": ctrl,
                    "median_improvement_s": info["median_improvement_s"],
                    "selected_improvement_s": s["improvement_s"],
                    "selected_pair": {"seed": seed, "window": window, "approach": approach},
                    "tie_break_used": info["tie_break_used"],
                }
                man_path.write_text(json.dumps(man, indent=1), encoding="utf-8", newline="\n")
            # validate
            v = subprocess.run([PY, str(HERE/"validate_replay.py"), str(out)], env=ENV, capture_output=True, text=True)
            m = json.load(open(out/"metrics.json", encoding="utf-8")) if (out/"metrics.json").exists() else {}
            sc = m.get("stored_comparison") or {}
            scc = {k: sum(1 for x in sc.values() if x["status"] == k) for k in ("match", "not_available", "mismatch")}
            a4 = m.get("ambulance_paired_improvement_percentile") or {}
            results.append({"folder": out.name, "rec_ok": rec_ok, "valid": v.returncode == 0,
                            "sc": scc, "amb_timeloss_s": (m.get("ambulance") or {}).get("timeloss_zone_s"),
                            "a4_tl_pctile": a4.get("absolute_timeloss_percentile_in_cell"),
                            "a4_improve_s": a4.get("paired_on_off_improvement_s"),
                            "a4_improve_pct_pool": a4.get("improvement_percentile_pooled_over_approaches"),
                            "a4_improve_pct_app": a4.get("improvement_percentile_same_approach")})
            print(f"[{out.name}] rec_ok={rec_ok} valid={v.returncode==0} sc={scc} "
                  f"tl={results[-1]['amb_timeloss_s']} a4_impr={results[-1]['a4_improve_s']}")
    (DEMO/"representative_index.json").write_text(json.dumps(results, indent=1), encoding="utf-8", newline="\n")
    nmis = sum(x["sc"]["mismatch"] for x in results)
    nfail = sum(1 for x in results if not (x["rec_ok"] and x["valid"]))
    print(f"\n{len(results)} folders; validation fails={nfail}; stored mismatches={nmis}")


if __name__ == "__main__":
    main()

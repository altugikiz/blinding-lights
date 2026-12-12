"""
audit_item6_trace.py (branch final-audit) — ITEM 6: reproducibility/traceability.

Recomputes headline numbers cited in RESULTS.md (Study C, Study D, Ambulance-final sections) and
CLAUDE.md "Current state" directly from the result CSVs, and compares each to the documented text
value (tolerance: last reported digit). Prints a table: number | source file/column/filter |
documented | recomputed | MATCH/MISMATCH. Also emits the MANIFEST inputs (sha256 of final models,
net, tram, demand generator; seed blocks + pre-registration commit-time-before-first-result check).

Read-only. Writes results/final_audit/item6_trace.json and item6_manifest.json.
"""
from __future__ import annotations
import os, sys, json, glob, hashlib, subprocess
from pathlib import Path
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
RL = REPO/"rl"; RES = RL/"results"; OUTD = RES/"final_audit"; OUTD.mkdir(parents=True, exist_ok=True)


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def git(*args):
    return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True).stdout.strip()


# ───────────────────────── traceability ─────────────────────────
CHECKS = []


def add(label, source, documented, recomputed, tol):
    try:
        ok = abs(float(documented) - float(recomputed)) <= tol
    except (TypeError, ValueError):
        ok = (str(documented) == str(recomputed))
    CHECKS.append({"number": label, "source": source, "documented": documented,
                   "recomputed": recomputed, "tol": tol, "status": "MATCH" if ok else "MISMATCH"})


def trace():
    # ---------- Ambulance-final ----------
    pdf = pd.read_csv(RES/"ambulance_final"/"paired_diffs.csv")
    summ = pd.read_csv(RES/"ambulance_final"/"summary.csv")

    def pd_diff(ctrl, dens, metric="amb_timeloss_zone", scope="pooled4", col="diff"):
        r = pdf[(pdf.controller == ctrl) & (pdf.density == dens) & (pdf.scope == scope) & (pdf.metric == metric)]
        return round(float(r[col].iloc[0]), 3)

    def sm(ctrl, dens, rule, col):
        r = summ[(summ.controller == ctrl) & (summ.density == dens) & (summ["rule"] == rule)]
        return float(r[col].iloc[0])

    add("Amb A1 V3bD 1x diff (s)", "ambulance_final/paired_diffs.csv pooled4 amb_timeloss_zone",
        -7.20, pd_diff("V3bD_w30_mg60_s0", "1x"), 0.01)
    add("Amb A1 V3bD 2x diff (s)", "ambulance_final/paired_diffs.csv pooled4 amb_timeloss_zone",
        -7.89, pd_diff("V3bD_w30_mg60_s0", "2x"), 0.01)
    add("Amb A1 MP+pTSP 1x diff (s)", "ambulance_final/paired_diffs.csv pooled4 amb_timeloss_zone",
        -6.67, pd_diff("MPpTSP", "1x"), 0.01)
    add("Amb A1 MP+pTSP 2x diff (s)", "ambulance_final/paired_diffs.csv pooled4 amb_timeloss_zone",
        -8.09, pd_diff("MPpTSP", "2x"), 0.01)
    add("Amb A1 MP+pTSP 3x diff (s)", "ambulance_final/paired_diffs.csv pooled4 amb_timeloss_zone",
        -10.13, pd_diff("MPpTSP", "3x"), 0.01)
    # limitations table (RESULTS.md Ambulance limitations §4)
    add("Amb V3bD 1x zone timeloss OFF (s)", "ambulance_final/summary.csv", 10.64, sm("V3bD_w30_mg60_s0", "1x", "off", "amb_timeloss_zone"), 0.01)
    add("Amb V3bD 1x zone timeloss ON (s)", "ambulance_final/summary.csv", 3.44, round(sm("V3bD_w30_mg60_s0", "1x", "on", "amb_timeloss_zone"), 2), 0.01)
    add("Amb MP+pTSP 3x zone timeloss OFF (s)", "ambulance_final/summary.csv", 15.76, round(sm("MPpTSP", "3x", "off", "amb_timeloss_zone"), 2), 0.01)
    add("Amb V3bD 1x halt OFF (s)", "ambulance_final/summary.csv", 5.93, round(sm("V3bD_w30_mg60_s0", "1x", "off", "amb_halt_zone"), 2), 0.01)
    add("Amb V3bD 1x halt ON (s)", "ambulance_final/summary.csv", 0.47, round(sm("V3bD_w30_mg60_s0", "1x", "on", "amb_halt_zone"), 2), 0.01)
    # car E3 paired diff within +-0.03 ; tram <= +0.15
    ce = round(float(pdf[(pdf.scope == "pooled4") & (pdf.metric == "car_e3")]["diff"].abs().max()), 3)
    CHECKS.append({"number": "Amb car E3 |paired diff| max (claim <=0.03)",
                   "source": "ambulance_final/paired_diffs.csv pooled4 car_e3",
                   "documented": "<=0.03", "recomputed": ce, "tol": "bound",
                   "status": "MATCH" if ce <= 0.03 else "MISMATCH"})
    tr = round(float(pdf[(pdf.scope == "pooled4") & (pdf.metric == "tram_delay")]["diff"].max()), 3)
    CHECKS.append({"number": "Amb tram paired diff max (claim <=0.15)",
                   "source": "ambulance_final/paired_diffs.csv pooled4 tram_delay",
                   "documented": "<=0.15", "recomputed": tr, "tol": "bound",
                   "status": "MATCH" if tr <= 0.15 else "MISMATCH"})
    # tram_postponed sum = 0 over 1920
    pe = pd.concat([pd.read_csv(f) for f in glob.glob(str(RES/"ambulance_final"/"per_episode"/"*.csv")) if not f.endswith("_green.csv")], ignore_index=True)
    add("Amb tram_postponed sum (=0)", "ambulance_final/per_episode/*.csv tram_postponed", 0, int(pe["tram_postponed"].sum()), 0)
    add("Amb total episodes (1920)", "ambulance_final/per_episode/*.csv", 1920, len(pe), 0)
    add("Amb ambulance collisions sum (=0)", "ambulance_final/per_episode/*.csv coll", 0, int(pe["coll"].sum()), 0)

    # ---------- Study D ----------
    sig = pd.read_csv(RES/"study_d"/"sigma_w.csv").set_index("tram_weight")
    add("Study D sigma_10", "study_d/sigma_w.csv", 5.6238, float(sig.loc[10, "sigma_w"]), 1e-4)
    add("Study D sigma_30", "study_d/sigma_w.csv", 13.3839, float(sig.loc[30, "sigma_w"]), 1e-4)
    add("Study D sigma_100", "study_d/sigma_w.csv", 43.1059, float(sig.loc[100, "sigma_w"]), 1e-4)
    sel = pd.read_csv(RES/"study_d"/"selection.csv")
    add("Study D n eligible RL (29/30)", "study_d/selection.csv eligible sum (RL only)", 29,
        int(sel[sel.controller.str.startswith("V3bD_w")].eligible.sum()), 0)
    add("Study D k candidates (3)", "study_d/selection.csv candidate sum", 3, int(sel.candidate.sum()), 0)
    add("Study D selected D mg40", "study_d/selection.csv", "D50", str(sel.selected_D_mg40.iloc[0]), 0)
    add("Study D selected D mg60", "study_d/selection.csv", "D100", str(sel.selected_D_mg60.iloc[0]), 0)
    h4 = pd.read_csv(RES/"study_d"/"h4_test.csv")
    add("Study D H4 w30 mg60 share (1.0)", "study_d/h4_test.csv", 1.0, float(h4[(h4.w == 30) & (h4.mg == 60)].share.iloc[0]), 1e-6)
    add("Study D H4 w30 mg40 share (1.0)", "study_d/h4_test.csv", 1.0, float(h4[(h4.w == 30) & (h4.mg == 40)].share.iloc[0]), 1e-6)
    add("Study D H4 w100 mg60 share (1.0)", "study_d/h4_test.csv", 1.0, float(h4[(h4.w == 100) & (h4.mg == 60)].share.iloc[0]), 1e-6)
    sdt = pd.read_csv(RES/"study_d"/"summary.csv")

    def sdtram(ctrl, dens):
        return round(float(sdt[(sdt.controller == ctrl) & (sdt.density == dens)].tram_delay.iloc[0]), 2)
    add("Study D cand w10 tram 2x (~18)", "study_d/summary.csv", 18.08, sdtram("V3bD_w10_mg60_s0", "2x"), 0.05)
    add("Study D cand w30 tram 2x (~5)", "study_d/summary.csv", 5.29, sdtram("V3bD_w30_mg60_s0", "2x"), 0.05)
    add("Study D cand w100 tram 2x (~3)", "study_d/summary.csv", 3.33, sdtram("V3bD_w100_mg60_s3", "2x"), 0.05)
    sdpe = pd.concat([pd.read_csv(f) for f in glob.glob(str(RES/"study_d"/"test"/"per_episode"/"*_episode.csv"))], ignore_index=True)
    add("Study D test collisions sum (ERRATA E5: 10)", "study_d/test/per_episode/*.csv collisions", 10, int(sdpe["collisions"].sum()), 0)
    add("Study D test teleports sum (0)", "study_d/test/per_episode/*.csv teleports", 0, int(sdpe["teleports"].sum()), 0)
    add("Study D test episodes (7600)", "study_d/test/per_episode/*.csv", 7600, len(sdpe), 0)

    # ---------- Study C (allred_c) ----------
    csum = pd.read_csv(RES/"allred_c"/"summary.csv")
    cpe = pd.concat([pd.read_csv(f) for f in glob.glob(str(RES/"allred_c"/"per_episode.csv"))], ignore_index=True)
    add("Study C test episodes (3400)", "allred_c/per_episode.csv", 3400, len(cpe), 0)
    add("Study C collisions sum (0)", "allred_c/per_episode.csv collisions", 0, int(cpe["collisions"].sum()), 0)
    add("Study C teleports sum (0)", "allred_c/per_episode.csv teleports", 0, int(cpe["teleports"].sum()), 0)
    # candidate V3bARC_mg60_s3 RL tram in 68-73 band; MP+pTSP tram 3-8 band
    rl_tram_1x = round(float(csum[(csum.controller == "V3bARC_mg60_s3") & (csum.density == "1x")].tram_delay.iloc[0]), 1)
    # RESULTS.md: "RL tram ~68-73 s via the 60 s mask" (approximate band). 1x is the low end.
    CHECKS.append({"number": "Study C RL cand tram 1x (claim ~68-73 s)", "source": "allred_c/summary.csv",
                   "documented": "~68-73", "recomputed": rl_tram_1x, "tol": "band[67.5,73.5]",
                   "status": "MATCH" if 67.5 <= rl_tram_1x <= 73.5 else "MISMATCH"})


# ───────────────────────── manifest ─────────────────────────
def manifest():
    m = {}
    m["final_commit"] = git("rev-parse", "HEAD")
    m["branch"] = git("rev-parse", "--abbrev-ref", "HEAD")
    sys.path.insert(0, str(RL))
    from sumo_bin import sumo_binary      # $SUMO_HOME/bin/sumo, PATH only if SUMO_HOME is unset
    m["sumo_version"] = subprocess.run([sumo_binary("sumo"), "--version"], capture_output=True,
                                       text=True).stdout.splitlines()[0]
    m["python"] = sys.version.split()[0]
    # final controllers' models
    models = {
        "V3bD_w30_mg60_s0.zip": "cc9ce77bc9a8006f0e626a6ab3a33af0ff29c14ca7ab53f24bf0d5c9bd04d0c2",
        "V3bmg60_s0_ck_200000.zip": "7a42656b8b5a92d5bb31511005969c83a0d116a001615e0d5b1931455e572c4e",
    }
    m["model_sha256"] = {}
    for f, expect in models.items():
        p = RL/"models"/"final"/f
        got = sha256(p) if p.exists() else None
        m["model_sha256"][f] = {"got": got, "expect_README": expect, "match": got == expect}
    # net, tram, demand generator
    net = REPO/"sumo"/"v2s"/"osm.net.xml.gz"
    m["net_sha256"] = {"path": str(net.relative_to(REPO)), "sha256": sha256(net)}
    m["tram_sha256"] = {w: sha256(REPO/"sumo"/"v2"/f"v2.tram.{w}.rou.xml") for w in ("0809", "1700")}
    m["demand_generator_sha256"] = {"path": "rl/make_v2_demand.py", "sha256": sha256(RL/"make_v2_demand.py")}
    m["ambulance_generator_sha256"] = {"path": "rl/make_ambulance_v2.py", "sha256": sha256(RL/"make_ambulance_v2.py")}
    # seed blocks + pre-registration commit-time-before-first-result
    studies = {
        "StudyC/allred_c": {"protocol": "rl/configs/PROTOCOL_ALLRED_C.md", "seeds": "test 7001-7020 (val 101/102)",
                            "result_glob": "rl/results/allred_c/per_episode.csv"},
        "StudyD/study_d": {"protocol": "rl/configs/PROTOCOL_STUDY_D.md", "seeds": "test 8001-8020 (val 101/102)",
                           "result_glob": "rl/results/study_d/test/per_episode/*.csv"},
        "Ambulance-final": {"protocol": "rl/configs/PROTOCOL_AMBULANCE_FINAL.md", "seeds": "test 9021-9040",
                            "result_glob": "rl/results/ambulance_final/per_episode/*.csv"},
    }
    m["studies"] = {}
    for name, s in studies.items():
        proto = REPO/s["protocol"]
        # pre-registration commit time = first commit that added the protocol file
        ptime = git("log", "--diff-filter=A", "--format=%ct", "--", s["protocol"])
        ptime = int(ptime.splitlines()[-1]) if ptime else None
        files = sorted(glob.glob(str(REPO/s["result_glob"])))
        earliest = min((os.path.getmtime(f) for f in files), default=None)
        m["studies"][name] = {
            "protocol": s["protocol"], "seeds": s["seeds"],
            "protocol_add_commit_ctime": ptime,
            "earliest_result_mtime": earliest,
            "prereg_before_first_result": (ptime is not None and earliest is not None and ptime < earliest),
            "note": "filesystem mtime is weak evidence; git commit order is authoritative (see RESULTS.md).",
        }
    return m


def main():
    trace()
    mism = [c for c in CHECKS if c["status"] == "MISMATCH"]
    rep = {"n_checks": len(CHECKS), "n_match": sum(1 for c in CHECKS if c["status"] == "MATCH"),
           "n_mismatch": len(mism), "checks": CHECKS}
    with open(OUTD/"item6_trace.json", "w") as f:
        json.dump(rep, f, indent=2)
    m = manifest()
    with open(OUTD/"item6_manifest.json", "w") as f:
        json.dump(m, f, indent=2)
    print(f"TRACEABILITY: {rep['n_match']}/{rep['n_checks']} MATCH, {rep['n_mismatch']} MISMATCH")
    for c in CHECKS:
        print(f"  [{c['status']}] {c['number']}: doc={c['documented']} recomputed={c['recomputed']}")
    print("\nMANIFEST model sha256 match:", {k: v["match"] for k, v in m["model_sha256"].items()})
    for name, s in m["studies"].items():
        print(f"  prereg_before_first_result[{name}] = {s['prereg_before_first_result']}")


if __name__ == "__main__":
    main()

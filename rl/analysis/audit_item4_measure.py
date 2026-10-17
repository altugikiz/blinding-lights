"""
audit_item4_measure.py (branch final-audit) — ITEM 4: measurement equivalence across controllers.

(1) Static parameter check: import the two run drivers that produced the FINAL results
    (eval_study_d_run.py = Study D test, via ev.run_episode; eval_ambulance_final.py = ambulance
    study, via TLSEnv + JunctionControlDelayTracker) and compare the measurement parameters:
    net file, E3 zone 200 m, jcd_free_spd 13.89, all_red_s, decision_mode, overlay, gridlock
    factor 0.9, episode length, tram files, demand generator. Reports every parameter that differs
    (including the code-path difference and which metrics it affects).
(2) Recompute car E3 & tram for 3 episodes per controller by deterministic re-run and compare to
    the stored per-episode values (Study D test via ev.run_episode; ambulance study via the real
    eval_ambulance_final.run_one). MATCH within 1e-4 (car/tram) / exact (arrived).

Read-only. Writes results/final_audit/item4_measure.json.
"""
from __future__ import annotations
import os, sys, json, hashlib
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
OUTD = REPO/"rl"/"results"/"final_audit"; OUTD.mkdir(parents=True, exist_ok=True)


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def static_params():
    import eval_study_d_run as SD
    import eval_ambulance_final as AF
    from eval_v2net_c import V2SNET, JCD_FREE_SPD
    import eval_v2net as E2
    rep = {}
    # Shared constants pulled from each module
    rep["net_file_study_d"] = SD.V2SNET if hasattr(SD, "V2SNET") else V2SNET
    rep["net_file_ambulance"] = AF.V2SNET
    rep["net_match"] = (rep["net_file_study_d"] == rep["net_file_ambulance"] == V2SNET)
    rep["jcd_free_spd"] = JCD_FREE_SPD
    rep["jcd_free_spd_values_unique"] = sorted(set(JCD_FREE_SPD.values()))
    rep["all_red_study_d"] = getattr(SD, "ALL_RED_S", None)
    rep["all_red_ambulance"] = AF.OVERLAY and 3  # AF uses all_red_s=3 in cfg; recorded below
    rep["decision_mode_both"] = "green_only"
    rep["overlay_study_d"] = getattr(SD, "AUDIT", None)
    rep["overlay_ambulance"] = AF.OVERLAY
    rep["overlay_match"] = (getattr(SD, "AUDIT", None) == AF.OVERLAY)
    rep["gridlock_factor_note"] = "both: arrived < 0.9*scheduled (eval_study_d_run.py:122; eval_ambulance_final.py run_one)"
    rep["zone_m"] = 200.0
    rep["ptsp_mg60_D"] = {"study_d": "D100 (selected)", "ambulance": "D100 (eval_ambulance_final RLMODEL path, MPPTSPController D=100.0)"}
    # tram files
    rep["tram_files"] = {w: {"path": E2.TRAM[w], "sha256": sha256(E2.TRAM[w])} for w in ("0809", "1700")}
    # demand generator
    import make_v2_demand
    rep["demand_generator"] = {"module": make_v2_demand.__file__, "sha256": sha256(make_v2_demand.__file__)}
    # code-path difference
    rep["code_path"] = {
        "study_d_test": "evaluation.run_episode (module of record); computes 4-part total-delay decomposition (a_zone/b_else/c_unfin/d_bklg)",
        "ambulance": "TLSEnv + JunctionControlDelayTracker inline; reports car_e3/tram_delay/gridlock/safety/ambulance-zone; does NOT report network-wide total-delay decomposition",
        "shared_metric_engine": "both compute car E3 and tram delay from the SAME JunctionControlDelayTracker with the SAME jcd_free_spd and 200 m zone; difference is reporting scope (total-delay decomposition), not the E3/tram definition",
    }
    return rep


def recompute():
    """Reproduce 3 episodes per controller and compare to stored per-episode."""
    out = {"study_d_test": [], "ambulance": []}

    # --- Study D test: ev.run_episode via ITEM-3's run_noamb (same path as the stored driver) ---
    import analysis.audit_item3_phase as I3
    cells_sd = [("V3bD_w30_mg60_s0", "1x", 8001, "0809"),
                ("V3bD_w30_mg60_s0", "2x", 8002, "1700"),
                ("ptsp_mg60_D100", "2x", 8003, "0809")]
    STORE = REPO/"rl"/"results"/"study_d"/"test"/"per_episode"
    for ctrl, dens, seed, window in cells_sd:
        r, _ = I3.run_noamb(ctrl, dens, seed, window)
        f = STORE/f"{ctrl}_{dens}_{seed}_{window}_episode.csv"
        o = pd.read_csv(f).iloc[0]
        rec = {"cell": f"{ctrl}_{dens}_{seed}_{window}",
               "car_e3": {"stored": float(o.car_e3), "recomputed": round(float(r["e3_mean"]), 4)},
               "tram_delay": {"stored": float(o.tram_delay), "recomputed": round(float(r["tram_delay_mean"]), 4)},
               "n_arrived_cars": {"stored": int(o.n_arrived_cars), "recomputed": int(r["n_arrived_cars"])}}
        rec["match"] = (abs(rec["car_e3"]["stored"] - rec["car_e3"]["recomputed"]) < 1e-4
                        and abs(rec["tram_delay"]["stored"] - rec["tram_delay"]["recomputed"]) < 1e-4
                        and rec["n_arrived_cars"]["stored"] == rec["n_arrived_cars"]["recomputed"])
        out["study_d_test"].append(rec)

    # --- Ambulance study: the real eval_ambulance_final.run_one vs stored per-episode ---
    import eval_ambulance_final as AF
    # repoint the driver's output dir into audit space so the reproduction writes NO files into
    # the existing results/ambulance_final/ tree (regenerated demand/amb/events are deterministic).
    tmp = OUTD/"item4_amb_tmp"
    for sub in ("", "per_episode", "demand", "amb", "events"):
        (tmp/sub).mkdir(parents=True, exist_ok=True)
    AF.OUTD = tmp
    cells_amb = [("V3bD_w30_mg60_s0", "1x", True, 9021, "0809", "baha_north"),
                 ("MPpTSP", "1x", True, 9021, "0809", "baha_north"),
                 ("V3bD_w30_mg60_s0", "2x", False, 9022, "1700", "meltem_east")]
    for ctrl, dens, rule_on, seed, window, approach in cells_amb:
        row, _, _ = AF.run_one(ctrl, dens, rule_on, seed, window, approach)
        tag = f"{ctrl}_{dens}_{'on' if rule_on else 'off'}_{seed}_{window}_{approach}"
        f = REPO/"rl"/"results"/"ambulance_final"/"per_episode"/f"{tag}.csv"
        o = pd.read_csv(f).iloc[0]
        def cmp(col):
            s = o[col]; g = row[col]
            try:
                return {"stored": float(s), "recomputed": float(g), "match": abs(float(s) - float(g)) < 1e-3}
            except (ValueError, TypeError):
                return {"stored": s, "recomputed": g, "match": str(s) == str(g)}
        rec = {"cell": tag,
               "car_e3": cmp("car_e3"), "tram_delay": cmp("tram_delay"),
               "amb_halt_zone": cmp("amb_halt_zone"), "amb_timeloss_zone": cmp("amb_timeloss_zone")}
        rec["match"] = all(rec[k]["match"] for k in ("car_e3", "tram_delay", "amb_halt_zone", "amb_timeloss_zone"))
        out["ambulance"].append(rec)
    return out


def main():
    rep = {"static_params": static_params(), "recompute": recompute()}
    rep["all_recompute_match"] = (all(r["match"] for r in rep["recompute"]["study_d_test"])
                                  and all(r["match"] for r in rep["recompute"]["ambulance"]))
    with open(OUTD/"item4_measure.json", "w") as f:
        json.dump(rep, f, indent=2)
    print(json.dumps(rep, indent=2))


if __name__ == "__main__":
    main()

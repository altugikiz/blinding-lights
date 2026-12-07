"""
rp_health.py — training-health episode and flag definitions (PREREGISTRATION Amendment 2 d for
v1, Amendment 4 H for v2). Diagnostic only: never used for selection, eligibility or exclusion.

rl_episode(model, density, seed, window, design):
  one greedy episode of a trained model with the scheduler's exact mask (as Phase C), recording
  per decision the raw (unmasked) argmax and the EXECUTED action. With design="v2" max-red is
  enforced (the RL mask of Amendment 4 B) and the row carries the max-red firing counts.
baseline_episode(spec, density, seed, window, design):
  rp_run.run_one; with design="v2" the row carries the shadow (would-be) max-red counts.
model_flags(rows, design):
  v1: collapsed = one action is the RAW argmax in >= 95 % of decisions (D10 rule);
  v2: collapsed = one EXECUTED action in >= 95 % of decisions (Amendment 4 H); the raw share is
      still reported. Never PT, force firings, gridlocks, max-red firings per phase.
Validation seeds only (evaluation seeds 10001-10020 are refused).
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np                       # noqa: E402

import rp_config as C                    # noqa: E402
import rp_demand                         # noqa: E402
from rp_episode import RPEpisode         # noqa: E402

EVAL_SEEDS = set(range(10001, 10021))
ROW_KEYS = ("car_e3", "tram_delay", "gridlock", "force_firings", "n_arrived_cars",
            "n_scheduled_cars", "coll_normal", "coll_internal", "teleports")
V2_KEYS = ("maxred_firings", "maxred_firings_P1", "maxred_firings_P2", "maxred_firings_P3",
           "maxred_firings_P4", "maxred_shadow_points", "maxred_shadow_differs",
           "maxred_shadow_P1", "maxred_shadow_P2", "maxred_shadow_P3", "maxred_shadow_P4",
           "backlog_end")


def rl_episode(model, density: str, seed: int, window: str = "0809", design: str = "v1",
               scenario: str = "main", record_obs: bool = False):
    import torch as th
    if seed in EVAL_SEEDS:
        raise RuntimeError("evaluation seed refused")
    dem = rp_demand.demand_file(scenario, density, seed)
    ep = RPEpisode(scenario, [dem, str(C.TRAM_FILES[window])], sumo_seed=seed, demand_file=dem,
                   design=design, maxred_enforce=(design == "v2"))
    ep.start()
    raw, ex = np.zeros(5, int), np.zeros(5, int)
    pt_valid = pt_chosen = 0
    obs_log = []
    while ep.advance():
        m = ep.sched.mask()
        st = ep.sched.state()
        obs = ep.det.rl_observation(st["cur"], st["elapsed"])
        if record_obs:
            obs_log.append(ep.det.count_features_raw())
        with th.no_grad():
            q = model.q_net(th.tensor(obs[None], dtype=th.float32))[0].numpy()
        raw[int(q.argmax())] += 1
        act, _ = model.predict(obs, deterministic=True, action_mask=m)
        act = int(act)
        ex[act] += 1
        unforced = m[C.PT] > 0.5 and ep.det.tram_max_wait() < C.TRAM_FORCE_S
        pt_valid += int(unforced)
        pt_chosen += int(unforced and act == C.PT)
        ep.sched.apply(act, ep.t)
    row = ep.finish()
    out = {**{k: row.get(k) for k in ROW_KEYS},
           **{f"raw_a{i}": int(raw[i]) for i in range(5)},
           **{f"exec_a{i}": int(ex[i]) for i in range(5)},
           "pt_valid_unforced": pt_valid, "pt_chosen_unforced": pt_chosen}
    if design == "v2":
        out.update({k: row.get(k) for k in V2_KEYS})
    return (out, obs_log) if record_obs else out


def baseline_episode(spec: str, density: str, seed: int, window: str = "0809",
                     design: str = "v1", scenario: str = "main"):
    from rp_run import run_one
    row, _, _, _ = run_one(spec, scenario, density, seed, window, design=design)
    out = {k: row.get(k) for k in ROW_KEYS}
    if design == "v2":
        out.update({k: row.get(k) for k in V2_KEYS})
    return out


def model_flags(rows: list[dict], design: str = "v1") -> dict:
    """Per-model flags over its health episodes."""
    raw = [sum(int(r[f"raw_a{i}"]) for r in rows) for i in range(5)]
    n = max(1, sum(raw))
    raw_top = max(raw) / n
    f = {"raw_top_share": round(raw_top, 4)}
    if design == "v2":
        ex = [sum(int(r[f"exec_a{i}"]) for r in rows) for i in range(5)]
        ex_top = max(ex) / max(1, sum(ex))
        f.update(exec_top_share=round(ex_top, 4), collapsed=int(ex_top >= 0.95),
                 **{f"exec_share_{C.PHASES[i]}": round(ex[i] / max(1, sum(ex)), 4) for i in range(5)},
                 maxred_firings=sum(int(r["maxred_firings"]) for r in rows),
                 **{f"maxred_firings_{p}": sum(int(r[f"maxred_firings_{p}"]) for r in rows)
                    for p in C.PHASES[:4]})
    else:
        f["collapsed"] = int(raw_top >= 0.95)
    pv = sum(int(r["pt_valid_unforced"]) for r in rows)
    pc = sum(int(r["pt_chosen_unforced"]) for r in rows)
    f.update(pt_valid_unforced=pv, pt_chosen_unforced=pc,
             never_pt_when_detected=int(pv > 0 and pc == 0))
    return f

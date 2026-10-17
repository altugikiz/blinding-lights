# FINAL_AUDIT — MANIFEST (branch `final-audit`, read-only audit)

Reproducibility/traceability manifest for the final reference version before the Unity handoff.
No model, reward, observation, network, demand, controller, protocol or existing result file was
changed. All audit outputs live under `rl/results/final_audit/`.

## Environment
| item | value |
|---|---|
| commit under audit | `4059048` (main HEAD at branch point: "Ambulance final: merge + limitations") |
| audit branch | `final-audit` (not merged) |
| SUMO | Eclipse SUMO 1.27.1 |
| Python | 3.12.12 (`rl/venv`) |
| OS / arch | macOS 26.6.2 (Darwin 25.6.0), arm64 (Apple Silicon) |
| venv | `rl/venv`, isolated (`include-system-site-packages = false`); full freeze in `venv_pip_freeze.txt` |

**Environment note (packages installed outside the venv).** A previous session ran `pip install`
in the pyenv **base** interpreter `/Users/altugikiz/.pyenv/versions/3.12.12` (the venv's `home`),
installing `sumo-rl 1.4.5, PyYAML 6.0.3, stable_baselines3 2.9.0, torch 2.14.1, gymnasium 1.3.0,
traci 1.27.1, sumolib 1.27.1`. Because `rl/venv` is isolated, **those packages are invisible to the
venv** and did not affect any audit or golden run. The only version difference venv-vs-base is
**torch 2.14.0 (venv) vs 2.14.1 (base)**; all other versions are identical. `pip list --user` is
empty (the base install is in base `site-packages`, not a user install). This audit used `rl/venv`
exclusively. No package was installed, upgraded or removed during this audit.

## Final reference configuration under audit
`sumo/v2s/` net (50 km/h sourced), `all_red_s=3`, `decision_mode="green_only"`, overlay
`--collision.check-junctions true --collision.action warn`. Final RL model
`V3bD_w30_mg60_s0` (tram weight 30); final classical **MP+pTSP mg60 D100**; ambulance rule
(action mode) accepted for both.

## Artifact sha256
| artifact | sha256 | status |
|---|---|---|
| `rl/models/final/V3bD_w30_mg60_s0.zip` | `cc9ce77bc9a8006f0e626a6ab3a33af0ff29c14ca7ab53f24bf0d5c9bd04d0c2` | MATCHES README line 93 |
| `rl/models/final/V3bmg60_s0_ck_200000.zip` (zero-shot ref) | `7a42656b8b5a92d5bb31511005969c83a0d116a001615e0d5b1931455e572c4e` | MATCHES README |
| `sumo/v2s/osm.net.xml.gz` | `535bf6e53a20f9c4…` | recorded |
| `sumo/v2/v2.tram.0809.rou.xml` | `890029991fba3089…` | recorded |
| `sumo/v2/v2.tram.1700.rou.xml` | `a693993fc4f2c1c5…` | recorded |
| `rl/make_v2_demand.py` (demand generator) | `977c9cd623517da3…` | recorded |
| `rl/make_ambulance_v2.py` (ambulance generator) | recorded in `item6_manifest.json` | recorded |

(Full 64-char digests in `item6_manifest.json`.)

## Seed blocks + pre-registration ordering
Each study's protocol-adding commit precedes its earliest result file (git commit time vs result
mtime). Git commit order is authoritative; mtime is corroborating.

| study | protocol | seed block | prereg commit < first result? |
|---|---|---|---|
| Study C (`allred_c`) | `PROTOCOL_ALLRED_C.md` (+ addendum) | test 7001–7020 (val 101/102) | ✅ |
| Study D (`study_d`) | `PROTOCOL_STUDY_D.md` (+ addendum) | test 8001–8020 (val 101/102) | ✅ |
| Ambulance-final | `PROTOCOL_AMBULANCE_FINAL.md` (+ STEP-0) | test 9021–9040 (9001–9020 rejected: pilot-used) | ✅ |

Machine-readable detail: `item6_manifest.json`.

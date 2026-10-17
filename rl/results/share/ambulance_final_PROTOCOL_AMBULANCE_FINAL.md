# Ambulance priority rule — final-configuration re-evaluation (pre-registration, branch `ambulance-final`)

Frozen and committed **before any 9021–9040 run**. Branch only; **not merged.** No change to any
existing model, result, or earlier protocol. Golden (821/20.65/8.73, all_red_s=0) PASS. Evidence:
`rl/results/ambulance_final/AMBULANCE_AUDIT_STEP0.md` (STEP 0 audit), `rl/eval_ambulance_final.py`,
`rl/make_ambulance_v2.py`, `rl/analysis/test_ambulance_final.py`.

## Configuration
Final reference config: v2s net, **all_red_s=3, decision_mode=green_only**, safety overlay
`--collision.check-junctions true --collision.action warn` + `--collision-output` on every run.
Rule parameters unchanged: **D=200 m, H=15 s**, **action mode** (`current_forced_phase()` override;
the rule never writes the TLS, so every transition uses the env's yellow 3 s + all-red 3 s +
green_only + 10 s min-green). **The actuated "tls" path (own yellow, no all-red) is NOT used and is
unsafe under the reference configuration (no all-red); excluded.**

## D-a — approach → movement → required phase (verified STEP 0/T2)
| approach | ambulance route (v2s) | movement (link, through) | link state per phase (0/1/2) | required phase | status |
|---|---|---|---|---|---|
| baha_north | `336112873#3 336112873#4 91763916#7` | link 0, straight | r / G / G | **2** (through tie-break) | supported |
| meltem_east | `91763916#3 91763916#5 91763916#7` | links 5,6,7, straight | G / r / r | **0** | supported |
| baha_south | `91763930#1 91763930#2 91763930#6` | link 12, **through** | r / r / G | **2** | supported |
| meltem_west | `963338738#0 963338738#3` | links 16,17, **through** | G / r / r | **0** | supported |

Per D-a, baha_south and meltem_west are routed through their **protected-G through movement**
(the permissive-only turn onto `91763916#7` is not used), so **all four approaches are supported**;
`classify_movement` maps them with no change to `ambulance_rule.py`. A1 is pooled over all four.

## D-b — ambulance departure (NOT tuned to red)
One ambulance per episode. Departure time drawn **uniformly from [600, 3000] s** by a deterministic
RNG seeded on `(seed, window, approach)` (`eval_ambulance_final.amb_depart`). Rule ON and OFF use
the **identical** departure time and demand. The share of ambulances arriving on **red vs green**
for their required phase (at detection) is reported (`arrival_phase.csv`), ON and OFF.

## D-c — precedence (ambulance > tram 60 s force)
Accepted as documented (STEP 0 (d)): while a request is active the ambulance phase is forced
regardless of the tram wait; the tram is **postponed and counted** (`tram_postponed`). Reported per
controller × density: number of tram postponements caused by the rule, and the change in tram delay
(ON − OFF, paired 95% CI).

## D-d — seeds
**9021–9040** (verified unused across protocols, configs, demand files and result CSV seed columns;
the default 9001–9020 was rejected because PROTOCOL_AMBULANCE used 9001/9003/9007 as pilot seeds).
Both windows 0809 and 1700.

## Controllers & design
Controllers: **V3bD_w30_mg60_s0** (RL, mask) and **MP+pTSP mg60 D100** (`MPPTSPController`), each
**rule ON vs OFF** (OFF = ambulance present, no priority). Densities **1x and 2x primary, 3x
descriptive**. n = **160** per controller × density × rule state (20 seeds × 2 windows × 4
approaches). Paired by (seed, window, approach, demand, ambulance depart).

## Primary hypothesis A1 (per controller × density, 1x/2x)
Ambulance **junction-zone delay** (time in the 200 m zone minus free-flow time, i.e. zone time-loss)
is **lower with the rule ON than OFF**: paired (ON − OFF) **95% CI upper bound < 0**, **pooled over
the four supported approaches**; **per-approach results reported separately and never pooled when
one is a null result**. Also reported, no claim: ambulance halt time in zone, stops, detection→green
time, per-approach breakdown; car E3 and tram delay change (paired 95% CI); gridlock with
Clopper–Pearson 95% CI.

## Safety acceptance criteria (rule ON) — each a FAIL regardless of delay
1. any transition without yellow 3 s + all-red 3 s; 2. any conflicting green (check_states b or c
> 0; the all-red state produces expected a/d artifacts that are **not** failures); 3. any collision
involving the ambulance; 4. any rule-ended green < 10 s true green. All safety events for ON and OFF
(including non-ambulance collisions and junction-internal warnings) are reported with counts and
Clopper–Pearson CIs (`safety.csv`).

## True-green distribution
min, p5, median, share < 10 s for rule ON vs OFF (`green_timing.csv`).

## Interpretation rules (fixed now)
- The rule is **accepted** for a controller **iff A1 passes at 1x AND 2x AND no safety criterion
  fails**; otherwise report exactly which condition failed. 3x is descriptive only.
- B–D results are **not affected** by this study.

## Outputs
`rl/results/ambulance_final/{per_episode.csv, summary.csv, paired_diffs.csv, safety.csv,
green_timing.csv, arrival_phase.csv}`; RESULTS.md "Ambulance rule — final configuration"; CLAUDE.md
Current state; `rl/results/share/ambulance_final_*`.

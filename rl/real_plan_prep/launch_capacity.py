"""
launch_capacity.py (branch real-plan-prep) — runs every STEP-3 episode, 8 in parallel.
Child PIDs are appended to rl/results/real_plan_prep/pids.txt; completion is checked by counting
per-episode CSVs against the known total (no pgrep polling; CLAUDE.md background-job rule).

Episodes: validation seeds 101/102 x windows 0809/1700 x densities 1x..3x (20 per controller):
  primary program   : fixed_max, fixed_min, actuated            (60)
  U-turn sensitivity: fixed_max_us, fixed_min_us, actuated_us   (60)
  reference         : mp_ref (existing 3-phase plan, MP mg60)   (20)
"""
import subprocess, sys, itertools
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
RES = HERE.parents[1] / "rl" / "results" / "real_plan_prep"
DENS = ["1x", "1.5x", "2x", "2.5x", "3x"]; SEEDS = [101, 102]; WINS = ["0809", "1700"]


def jobs():
    for (c, p) in [("fixed_max", "primary"), ("fixed_min", "primary"), ("actuated", "primary"),
                   ("fixed_max", "uturn_sens"), ("fixed_min", "uturn_sens"),
                   ("actuated", "uturn_sens"), ("mp_ref", "primary")]:
        for d, s, w in itertools.product(DENS, SEEDS, WINS):
            yield [sys.executable, str(HERE / "capacity_run.py"), "--ctrl", c, "--density", d,
                   "--seed", str(s), "--window", w, "--program", p]


def run(cmd):
    (RES / "logs").mkdir(parents=True, exist_ok=True)
    tag = "_".join(cmd[3::2])
    with open(RES / "logs" / f"{tag}.log", "w") as log:
        pr = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, cwd=str(HERE))
        with open(RES / "pids.txt", "a") as f:
            f.write(f"{pr.pid} {tag}\n")
        return pr.wait()


def main():
    J = list(jobs())
    with ThreadPoolExecutor(8) as ex:
        rcs = list(ex.map(run, J))
    n = len([p for p in (RES / "per_episode").glob("*.csv") if not p.name.endswith("_phases.csv")])
    print(f"jobs={len(J)} nonzero_rc={sum(1 for r in rcs if r)} per_episode_csv={n}/{len(J)}")


if __name__ == "__main__":
    main()

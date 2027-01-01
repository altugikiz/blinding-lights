"""run_ablation.py - one-factor-at-a-time ablation around the simplified setup (EXPLORATORY).

    python simple/run_ablation.py --out DIR --workers 2 [--steps 60000] [--seeds 1 2 3]
Finished runs (model.pt present) are skipped, so the command can be repeated after a stop.
"""
import argparse
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ARMS = {
    "simple": [],
    # the setup of the final test: simplified + max-red rule during training and evaluation
    "final": ["--forced", "1"],
    "v3": ["--preset", "v3"],
    # one factor put back to its v3 value
    "back_tram": ["--tram-rule", "0"],
    "back_snapshot": ["--integral", "0"],
    "back_gamma99": ["--gamma", "0.99"],
    "back_lr1e-4": ["--lr", "1e-4"],
    "back_update4": ["--train-every", "4"],
    "back_mask": ["--forced", "1"],
    # one factor of the v3 setup replaced
    "v3_tramrule": ["--preset", "v3", "--tram-rule", "1"],
    "v3_optim": ["--preset", "v3", "--lr", "5e-4", "--train-every", "1", "--batch", "64"],
    "v3_lr": ["--preset", "v3", "--lr", "5e-4"],
    "v3_updates": ["--preset", "v3", "--train-every", "1"],
    "v3_gamma95": ["--preset", "v3", "--gamma", "0.95"],
    # sensitivity of the simplified setup
    "gamma90": ["--gamma", "0.9"],
    "gamma98": ["--gamma", "0.98"],
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--steps", type=int, default=60_000)
    ap.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
    ap.add_argument("--arms", nargs="+", default=list(ARMS))
    a = ap.parse_args()

    def run(job):
        arm, s = job
        d = os.path.join(a.out, f"{arm}_s{s}")
        if os.path.exists(os.path.join(d, "model.pt")):
            return
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "log.txt"), "w") as f:
            subprocess.run([sys.executable, os.path.join(HERE, "s_dqn.py"), "--out", d, "--seed",
                            str(s), "--steps", str(a.steps), "--eval-every", str(a.steps // 6),
                            *ARMS[arm]], stdout=f, stderr=f, check=False)

    with ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(run, [(m, s) for s in a.seeds for m in a.arms]))


if __name__ == "__main__":
    main()

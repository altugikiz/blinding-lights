"""confirm_sb3.py - the project's own v3 training code (rp_train.py, SB3), unchanged except for the
optimiser settings (EXPLORATORY).

    python simple/confirm_sb3.py OUT_DIR SEED STEPS LR TRAIN_FREQ BATCH
Trains with rp_train.main() (design v2, forced green actuated, arm eps), then prints the greedy
result on validation seed 101 with the v3 evaluation mask.
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import s_env as E                                   # noqa: E402  (libsumo first)
import rp_train                                     # noqa: E402

if __name__ == "__main__":
    out, seed, steps, lr, freq, batch = sys.argv[1:7]
    rp_train.HYPER.update(learning_rate=float(lr), train_freq=int(freq), batch_size=int(batch))
    sys.argv = ["rp_train.py", "--seed", seed, "--steps", steps, "--ckpt-interval", steps,
                "--out-dir", out, "--arm", "eps", "--design", "v2", "--forced-green", "actuated"]
    rp_train.main()
    m = rp_train.RPMaskedDQN.load(os.path.join(out, "final.zip"))
    pol = lambda o, k, st, det: m.predict(o, deterministic=True, action_mask=k)[0]   # noqa: E731
    for d in ("1x", "2x", "3x"):
        r = E.evaluate(pol, d, 101, "0809", tram_rule=False, forced=True)
        print("RESULT", d, r["car_e3"], r["tram_delay"], r["gridlock"], flush=True)

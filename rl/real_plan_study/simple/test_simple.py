"""Tests of the simplified setup (pytest; validation/dev seeds only, no training)."""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def _py(code):
    """Each check runs in its own process: libsumo allows one simulation per process."""
    r = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {HERE!r})\n" + code],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-3000:]
    return r.stdout


def test_libsumo_reproduces_committed_validation_episodes():
    out = _py("import s_env, rp_run\n"
              "for c in ('replica:3:20', 'mp:headlink'):\n"
              "    r = rp_run.run_one(c, 'main', '1.5x', 101, '0809', design='v2')[0]\n"
              "    print('R', r['car_e3'], r['tram_delay'], r['n_arrived_cars'], r['total_delay_s'])\n")
    assert [x for x in out.splitlines() if x.startswith("R ")] == \
        ["R 22.5 4.01 715 17548.0", "R 19.31 4.36 715 15211.2"]


def test_test_seeds_are_refused():
    _py("import s_env\n"
        "for s in (10001, 20020, 30001):\n"
        "    try: s_env.evaluate(None, '1x', s, '0809')\n"
        "    except RuntimeError: continue\n"
        "    raise SystemExit('not refused')\n")


def test_reward_is_the_time_integral_and_tram_phase_is_never_offered():
    _py("import s_env, numpy as np\n"
        "e = s_env.SimpleEnv(seed=1)\n"
        "o, m, _ = e.reset(); rng = np.random.default_rng(0); T = 0; end = False\n"
        "while not end:\n"
        "    assert m.shape == (4,) and m.sum() >= 1 and o.shape == (31,)\n"
        "    o, r, end, m, dt = e.step(rng.choice(np.flatnonzero(m > .5)))\n"
        "    assert r <= 0 and dt >= 1 and e._sec == dt; T += dt\n"
        "assert 3500 < T <= 3600\n")


def test_env_is_deterministic():
    code = ("import s_env, numpy as np\n"
            "e = s_env.SimpleEnv(seed=3); o, m, _ = e.reset(); rng = np.random.default_rng(0); R = 0\n"
            "for _ in range(150):\n"
            "    o, r, d, m, dt = e.step(rng.choice(np.flatnonzero(m > .5))); R += r\n"
            "print('R', R, o.sum())\n")
    a, b = _py(code), _py(code)
    assert a.splitlines()[-1] == b.splitlines()[-1]

"""Run: python -m pytest rl/multi/test_multi.py   (needs libsumo, eclipse-sumo, sumolib, SUMO_HOME)"""
import gzip
import itertools
import json
import os
import shutil
import subprocess
import sys

import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import controllers as C  # noqa: E402
import env as E  # noqa: E402

J2 = os.path.join(HERE, "..", "..", "sumo", "multi", "j2")
J5 = os.path.join(HERE, "..", "..", "sumo", "multi", "j5")


@pytest.fixture(scope="module", params=[J2, J5], ids=["j2", "j5"])
def env(request):
    e = E.Env(request.param)
    yield e
    e.close()


@pytest.mark.parametrize("folder", [J2, J5], ids=["j2", "j5"])
def test_network_file_is_what_the_script_builds(tmp_path, folder):
    shutil.copy(os.path.join(folder, "config.json"), tmp_path)
    subprocess.run([sys.executable, os.path.join(HERE, "build_net.py"),
                    str(tmp_path / "config.json")], check=True, capture_output=True)
    read = lambda p: gzip.open(p, "rt", encoding="utf-8").read()  # noqa: E731
    assert read(tmp_path / "net.net.xml.gz") == read(os.path.join(folder, "net.net.xml.gz"))


def test_no_conflicting_greens(env):
    for j in env.nw.ids:
        node, links = env.nw.net.getNode(j), env.nw.links[j]
        idx = [node.getLinkIndex([c for c in x["from"].getOutgoing()
                                  if c.getToLane() == x["to"]][0]) for x in links]
        for p in env.nw.phases[j]:
            for a, b in itertools.combinations(p["green"], 2):
                if links[a]["from"] != links[b]["from"]:
                    assert not node.areFoes(idx[a], idx[b]), (j, p["name"], a, b)


@pytest.mark.parametrize("name", ["random", "actuated", "max_pressure"])
def test_signal_rules(env, name):
    """Every green within the plan's limits; 3 s yellow + 3 s all-red; never red -> yellow."""
    nw = env.nw
    log = {j: [] for j in nw.ids}
    write = E.Signal.write

    def spy(self, *a, **k):
        write(self, *a, **k)
        log[self.j].append((env.t if env.open else 0, self.state))

    E.Signal.write = spy
    try:
        env.reset(3, 7)
        env_t, done, pol = 0, False, C.CONTROLLERS[name](7)
        tick = E.Signal.tick
        sec = {"t": 0}

        def tick2(self):
            if self.j == nw.ids[0]:
                sec["t"] += 1
            before = len(log[self.j])
            tick(self)
            for k in range(before, len(log[self.j])):
                log[self.j][k] = (sec["t"], log[self.j][k][1])
        E.Signal.tick = tick2
        for j in nw.ids:
            log[j] = [(0, log[j][-1][1])]
        while not done:
            act = pol(env)
            n = {j: len(log[j]) for j in nw.ids}
            _, _, done, _ = env.step(act)
            for j in nw.ids:
                if len(log[j]) > n[j] and "y" in log[j][n[j]][1]:
                    log[j][n[j]] = (sec["t"] - E.DT, log[j][n[j]][1])
    finally:
        E.Signal.write, E.Signal.tick = write, tick
        env.close_sim()
    for j in nw.ids:
        state = {"".join("G" if k in p["green"] else "r" for k in range(len(nw.links[j]))): p
                 for p in nw.phases[j]}
        seen = 0
        for (t0, s0), (t1, s1) in zip(log[j], log[j][1:]):
            assert not any(a == "r" and b == "y" for a, b in zip(s0, s1))
            assert not any(a == "G" and b == "r" for a, b in zip(s0, s1))
            if "y" in s0:
                assert t1 - t0 == nw.yellow
            elif s0 in state and "y" in s1:
                seen += 1
                assert state[s0]["min"] <= t1 - t0 <= state[s0]["max"], (j, state[s0]["name"])
        assert seen > 20


def test_same_seed_same_result(env):
    a, b = (C.run(env, C.actuated, 2, 5) for _ in range(2))
    assert a == b


def test_forbidden_action_is_refused(env):
    env.reset(1, 1)
    with pytest.raises(ValueError):
        env.step([1] * env.J)                             # minimum green of the first phase
    env.close_sim()


def test_code_does_not_depend_on_the_number_of_junctions(tmp_path):
    shutil.copytree(J2, tmp_path / "one")
    p = tmp_path / "one" / "config.json"
    cfg = json.loads(p.read_text(encoding="utf-8"))
    cfg["junctions"] = cfg["junctions"][:1]
    p.write_text(json.dumps(cfg), encoding="utf-8")
    e = E.Env(tmp_path / "one")
    obs, mask = e.reset(1, 1)
    assert obs.shape == (1, e.K, e.F) and e.adj == []
    for _ in range(50):
        obs, r, _, mask = e.step(C.actuated(e))
    assert r.shape == (1,) and np.isfinite(obs).all()
    e.close()


@pytest.mark.parametrize("name", ["even", "west", "east"])
def test_scenarios_meet_the_published_volumes(tmp_path, name):
    import scenarios
    for f in ("config.json", "scenarios.json", "demand_base.json", "net.net.xml.gz"):
        shutil.copy(os.path.join(J5, f), tmp_path)
    scenarios.build(tmp_path)
    new = (tmp_path / f"demand_{name}.json").read_text(encoding="utf-8")
    with open(os.path.join(J5, f"demand_{name}.json"), encoding="utf-8") as f:
        assert new == f.read()                                     # committed file is reproducible
    d = json.loads(new)
    assert d["status"] == "PROVISIONAL" and d["verified"] is False
    for k, target in d["section_target"].items():
        for got, want in zip(d["section_volume"][k], target):
            assert abs(got - want) <= 0.01 * want
    assert min(d["junction_load"].values()) > 1000                 # every junction gets traffic


def test_referee_decides_as_written():
    import referee as R
    seeds, rng = R.CFG["dev_seeds"], np.random.default_rng(0)
    delay = {"random": 200, "actuated": 50, "max_pressure": 60, "a": 40, "b": 56}
    tram = {"random": 40, "actuated": 40, "max_pressure": 30, "a": 38, "b": 38}
    rows = [{"controller": c, "scenario": s, "level": lv, "seed": q, "unfinished": 0,
             "collisions": 0, "collisions_signal": 0, "car_delay": delay[c] + rng.normal(0, .1),
             "tram_delay": tram[c] + rng.normal(0, .1)}
            for c in delay for s in R.CFG["scenarios"]
            for lv in R.CFG["primary_levels"] + R.CFG["descriptive_levels"] for q in seeds]
    v = json.loads(json.dumps(R.judge(rows, ["a", "b"], seeds)))   # mean of the runs: 48, trams 38
    assert v["better_than_random"]
    assert v["cars better than actuated in all primary cells"]
    assert v["trams no worse than actuated in all primary cells"]
    assert not v["trams no worse than max_pressure in all primary cells"]        # +8 s
    assert v["comparisons"]["even 0.5 vs actuated"]["runs_with_lower_mean"] == 1
    assert not R.judge(rows, ["b"], seeds)["cars better than actuated in all primary cells"]


def test_training_runs_and_model_loads(tmp_path):
    import train
    cfg = {**train.DEFAULT, "seed": 1, "scenarios": ["even"], "levels": [0.2], "episodes": 1,
           "warmup": 100}
    train.train(J5, tmp_path / "r", cfg)
    e = E.Env(J5, demand="demand_even.json")
    assert C.run(e, train.load(tmp_path / "r"), 0.2, 3)["cars"] > 1000
    with pytest.raises(FileExistsError):
        train.train(J5, tmp_path / "r", cfg)
    e.close()

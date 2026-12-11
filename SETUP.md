# Setup on a clean machine

Every command below was either run on the reference machine (**macOS 27.2, Apple Silicon arm64,
Python 3.12.12**, 2026-12-11) and the result recorded, or is marked **not tested on <OS>**.
Windows and Linux commands are the usual equivalents of the tested macOS commands and have
**not** been run.

## 1. Clone (main branch)

The repository is **private**. You need a GitHub account that has been given access, and Git must
be able to authenticate over HTTPS: either Git Credential Manager (installed with Git for Windows)
or the GitHub CLI after `gh auth login`.

```bash
git clone https://github.com/altugikiz/blinding-lights.git
cd blinding-lights
```

- Tested on macOS (credentials from `gh auth login` / the macOS keychain): the clone checks out
  `main`. The download is about 180 MB (pack size).
- Without credentials, Git stops with `could not read Username for 'https://github.com'`.
- Windows with Git Credential Manager: **not tested on Windows**.

**Windows: line endings.** The root `.gitattributes` marks `replay/**` as `-text`, so Git never
converts line endings there. That matters because every replay folder is checked byte-for-byte
against the sha256 values in its `manifest.json`. With `core.autocrlf=true` (the Git for Windows
default) and no `.gitattributes`, all 26 demo folders fail validation (tested on macOS with
`core.autocrlf=true`). If your clone was made **before** `.gitattributes` existed, pulling is not
enough, because files Git has already converted are not rewritten. Re-create the folder once:

```bash
git pull
rm -rf replay            # PowerShell: Remove-Item -Recurse -Force replay
git restore replay       # or: git checkout -- replay
```

Tested on macOS with `core.autocrlf=true`: 26/26 INVALID after `git pull` alone, 26/26 VALID
after the two extra commands. The PowerShell `Remove-Item` line is **not tested on Windows**.
Note that this deletes any untracked files you added under `replay/`.

## 2. Python environment

Use **`rl/requirements-lock.txt`**. It is a full `pip freeze` (37 packages) of the reference Mac
venv (Python 3.12.12, macOS arm64). It contains only plain `name==version` pins: no `+cpu` wheels
and no index URLs. The PyTorch CPU index is added separately by `rl/cloud/kaggle_bootstrap.sh`
for Kaggle; it is not part of the lock.

```bash
python3 -m venv rl/venv              # tested with Python 3.12.12
source rl/venv/bin/activate          # Windows: rl\venv\Scripts\activate
pip install -r rl/requirements-lock.txt
```

- macOS arm64, fresh venv: installs cleanly, `pip check` reports no broken requirements,
  `pip freeze` is identical to the lock, golden PASS, pytest 69 passed / 1 skipped.
- Other Python versions: **not tested**.
- Linux: **not tested** here. `torch==2.14.0` from the default PyPI index may be a CUDA build on
  Linux. The only Linux route in the repo is `bash rl/cloud/kaggle_bootstrap.sh` (Kaggle, Linux
  x86_64, CPU), which installs torch from `https://download.pytorch.org/whl/cpu` (see
  `rl/cloud/README.md`). It was not re-run for this document.
- Windows: **not tested on Windows**.

**`rl/requirements.txt` is not enough for the current code.** It lists only sumo-rl, gymnasium,
stable-baselines3, traci and sumolib. In a fresh venv with only that file, the golden regression
fails with `ModuleNotFoundError: No module named 'yaml'` (`rl/make_tram_routes.py` imports it).
The code also imports scipy, pytest and (one diagnostic script) pillow, which that file does not
install. pandas, torch and numpy do get installed as dependencies, but unpinned (a fresh install
on 2026-12-11 gave torch 2.15.0, not the 2.14.0 the results were made with). The lock file pins
all of them.

## 3. SUMO 1.27.1

The code needs **`SUMO_HOME`** to be set in the environment, whichever SUMO you install
(checked here):

- `rl/evaluation.py`, `rl/tls_env.py` and many scripts read `os.environ["SUMO_HOME"]` at import.
  If it is unset, they stop with `KeyError: 'SUMO_HOME'`. sumo-rl raises
  `ImportError: Please declare the environment variable 'SUMO_HOME'`.
- The simulator binary is found by `sumolib.checkBinary("sumo")`, which uses
  `$SUMO_HOME/bin/sumo` first. **`SUMO_HOME` therefore decides which SUMO runs**, whatever is on
  `PATH`.
- The pip package sets `SUMO_HOME` only inside a Python process that runs `import sumo`, and only
  if it is not already set. That happens too late for the scripts above, so export it yourself.

### Option A: pip (tested on macOS arm64)

Pin **both** packages. `eclipse-sumo==1.27.1` only requires `sumo-data>=1.27.1`, so pip installs
the newest `sumo-data` (1.29.0 on 2026-12-11). With that version the `sumo` binary does not start
on macOS (`dyld: Library not loaded: …/sumo_data/.libs/libproj.25.9.8.1.dylib`).

```bash
pip install eclipse-sumo==1.27.1 sumo-data==1.27.1
export SUMO_HOME="$(python -c 'import sumo; print(sumo.SUMO_HOME)')"   # inside the activated venv
sumo --version                                                         # Eclipse SUMO sumo 1.27.1
```

Windows PowerShell (**not tested on Windows**):

```powershell
pip install eclipse-sumo==1.27.1 sumo-data==1.27.1
$env:SUMO_HOME = python -c "import sumo; print(sumo.SUMO_HOME)"
```

Linux: the same `pip` and `export` lines as macOS (**not tested on Linux**). Whether the
`sumo-data` pin is also needed on Linux/Windows was not tested; pin it anyway.

The `export` / `$env:` lines last only for the current terminal. Repeat them in every new
terminal or add them to your shell profile.

### Option B: macOS framework install

This is the reference Mac's setup (`rl/requirements-lock.txt` header). Installing the framework
itself was not re-tested. With it installed:

```bash
export SUMO_HOME="/Library/Frameworks/EclipseSUMO.framework/Versions/Current/EclipseSUMO/share/sumo"
"$SUMO_HOME/bin/sumo" --version        # Eclipse SUMO sumo 1.27.1
```

Windows/Linux official installers: **not tested**. If you use one, set `SUMO_HOME` to the
directory that contains `bin/sumo` (`bin\sumo.exe` on Windows) and `tools/`.

### pip SUMO vs framework SUMO gives identical results (macOS arm64)

Using the same venv, the golden episode was run once with each SUMO (framework removed from
`PATH` for the pip run). All 38 scalar fields of the episode, including the three golden values,
were **identical** to each other and to the committed reference
`rl/cloud/reference/golden_full.json`.

## 4. Golden regression

The script is `rl/evaluation.py` (`golden_check(force=True)` when run directly). It works from the
repository root or from `rl/` (both tested), with the venv activated and `SUMO_HOME` set:

```bash
python rl/evaluation.py          # from the repo root
# or: cd rl && python evaluation.py
```

It runs one fixed episode: actuated(y3+skip), density 1x, seed 42, 08:00–09:00, with trams.
It takes about 6 s here. Expected end of output:

```
── GOLDEN regression: actuated(y3+skip), 1x, seed 42, 08:00-09:00, w/ trams ──
  metric                   got    golden    tol   status
  arrived                  821       821      0   PASS
  tram_delay_mean        20.65     20.65   0.05   PASS
  e3_mean                 8.73      8.73   0.05   PASS
  GOLDEN: PASS
```

Checked values (`GOLDEN` in `rl/evaluation.py`): `arrived` = 821 (exact), `tram_delay_mean` =
20.65 s ± 0.05, `e3_mean` = 8.73 s ± 0.05. On a mismatch it raises
`AssertionError: GOLDEN regression FAILED` and exits non-zero. A passing run also prints SUMO
`Step #…` progress, `Retrying in 1 seconds` and one
`Error: Answered with error to command 0xa4: Vehicle 'veh555' is not known.` line. These are
normal.

Optional checks:

```bash
python rl/verify_env.py                                   # ends with "All checks passed."
python -m pytest -q rl/real_plan_study rl/test_h.py       # 69 passed, 1 skipped
```

The skipped test needs `$KAGGLE_RUNS` (a checkout of the `kaggle-runs` branch). Do **not** run
plain `pytest rl`: several `rl/analysis/test_*.py` files are standalone scripts that call
`sys.exit`, so pytest collection stops with an INTERNALERROR.

Replay files can be checked with (all 26 demo folders VALID):

```bash
python replay/validate_replay.py replay/demo/normal_1x_RL
```

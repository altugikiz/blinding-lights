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

**Windows: line endings.** Many files are checked byte-for-byte against recorded sha256 values
(replay manifests, `jobs.json` / `jobs_v3.json`, the real-plan-study plans and episode files,
`rl/cloud/reference/`). The root `.gitattributes` marks them `-text`, so Git never converts their
line endings: `replay/**`, `rl/results/real_plan_study/**`, `rl/cloud/reference/**`,
`sumo/v2/v2.tram.0809.rou.xml`, `sumo/v2/v2.tram.1700.rou.xml`, `rl/make_v2_demand.py`,
`rl/make_ambulance_v2.py`, and (since the PR #20 review) `sumo/v2s/*.add.xml` and
`sumo/v2s/osm.net.xml.gz`, whose sha256 the real-plan replay recorder writes into its manifest.
Files the code generates at run time (demand files, replay `manifest.json` / `metrics.json`) are
written with LF line endings on every OS. With `core.autocrlf=true` (the Git for Windows default) and without
these entries, all 26 demo folders fail validation and 20 tests in `rl/real_plan_study` fail
(tested on macOS with `core.autocrlf=true`).

If your clone was made **before** these `.gitattributes` entries existed, pulling is not enough,
because files Git has already converted are not rewritten. Re-create those paths once (or make a
fresh clone):

```bash
git pull
rm -rf replay rl/results/real_plan_study rl/cloud/reference \
  sumo/v2/v2.tram.0809.rou.xml sumo/v2/v2.tram.1700.rou.xml \
  rl/make_v2_demand.py rl/make_ambulance_v2.py
git restore replay rl/results/real_plan_study rl/cloud/reference \
  sumo/v2/v2.tram.0809.rou.xml sumo/v2/v2.tram.1700.rou.xml \
  rl/make_v2_demand.py rl/make_ambulance_v2.py
```

PowerShell (**not tested on Windows**):

```powershell
git pull
$p = "replay", "rl/results/real_plan_study", "rl/cloud/reference",
     "sumo/v2/v2.tram.0809.rou.xml", "sumo/v2/v2.tram.1700.rou.xml",
     "rl/make_v2_demand.py", "rl/make_ambulance_v2.py"
Remove-Item -Recurse -Force $p
git restore $p
```

Alternatively, with no uncommitted changes, re-check out every file under the current
`.gitattributes` (this discards local edits):

```bash
git pull
git rm --cached -r -q . && git reset --hard
```

Tested on macOS with `core.autocrlf=true` (2026-12-12): in a clone made at `bb1f37d`,
`sumo/v2s/tls_real_plan_uturn_sens.add.xml` stayed `w/crlf` after checking out the PR #20 fixes, and
was `w/lf` with the committed sha256 after these two lines.

Tested on macOS with `core.autocrlf=true`, starting from a clone of the previous commit: after
`git pull` alone, 30 hashed files still had CRLF; after the `rm`/`git restore` lines, none did and
`python -m pytest -q rl/real_plan_study rl/test_h.py` gave 69 passed, 1 skipped. The earlier
replay-only version of this step (`Remove-Item -Recurse -Force replay` + `git restore replay`)
was reported working on Windows 11 in the PR #16 review (26/26 VALID). Note that these commands
delete any untracked files you added under those paths.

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
- The project's own SUMO launches (the real-plan study's `rp_config.sumo_cmd`, the replay
  recorders' `sumo --version`, `rl/real_plan_prep/` and `rl/analysis/test_event_log.py`) use
  `rl/sumo_bin.py`: `$SUMO_HOME/bin/sumo` (`sumo.exe` on Windows), and `PATH` only if `SUMO_HOME`
  is unset. **`$SUMO_HOME/bin` does not need to be on `PATH`.** (Before the PR #20 fixes the
  real-plan study started `sumo` from `PATH`, so on Windows with only `SUMO_HOME` set
  `tests/test_e2e_realplan.py` failed with `FileNotFoundError: [WinError 2]`.)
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

**Windows: long paths.** `eclipse-sumo` contains deeply nested files (for example
`sumo\tools\contributed\hybridPY\examples\scripts\tripdata_analysis_input_output_examples\output_files\…`).
On a Windows 11 machine with default settings, `pip install eclipse-sumo` stopped with
`OSError: [Errno 2] No such file or directory: …average_route_length_person_door_door.png` and the
hint `This error might have occurred since this system does not have Windows Long Path support
enabled` (reported in the PR #16 review). The install was left **partial**: `bin\sumo.exe` existed
but the package was not complete, and `sumo` was not on `PATH`. Do one of the following **before**
installing; both are **not tested by us**:

1. **Enable Win32 long paths** (needs administrator rights). Per Microsoft's documentation
   *"Maximum Path Length Limitation"* (Win32 apps, Microsoft Learn), set the registry value
   `LongPathsEnabled` (`REG_DWORD`) to `1` under
   `HKEY_LOCAL_MACHINE\SYSTEM\CurrentControlSet\Control\FileSystem`, or enable the Group Policy
   `Computer Configuration > Administrative Templates > System > Filesystem > Enable Win32 long paths`.
   The command given there, run in an elevated PowerShell:

   ```powershell
   New-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem" `
   -Name "LongPathsEnabled" -Value 1 -PropertyType DWORD -Force
   ```

   That page says a reboot might be required; the Python documentation (*Using Python on
   Windows*, "Removing the MAX_PATH limitation") describes the same setting and says to reboot.
   If an earlier install was partial, reinstall afterwards:
   `pip install --force-reinstall --no-deps eclipse-sumo==1.27.1 sumo-data==1.27.1`.
2. **Clone to a short path**, for example `C:\bl`, so that the venv (`C:\bl\rl\venv\…`) and the
   files inside it stay under the 260-character limit. Estimate only: in the macOS SUMO 1.27.1
   install the longest file under `tools/` is 157 characters long, which gives about 194
   characters under `C:\bl\rl\venv\Lib\site-packages\sumo\`. Whether the Windows wheel has the same
   layout was not checked.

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

**Windows: non-UTF-8 locale.** On a Windows 11 machine with a Turkish locale (code page cp1254),
the golden run failed before this fix: SUMO stopped with `Error: invalid byte … of a 1-byte
sequence`, then `FatalTraCIError: Connection closed by SUMO` (PR #16 review). The cause is text
files read and written in the locale encoding instead of UTF-8. The code now opens these files
with `encoding="utf-8"`. This was checked on macOS by running under a non-UTF-8 locale
(`LC_ALL=tr_TR.ISO8859-9`): golden and pytest failed before the change and pass after it. It is
**not yet re-tested on Windows**. If you still see an encoding error (`UnicodeDecodeError`,
`UnicodeEncodeError`, `'charmap' codec`, or SUMO's `invalid byte`), switch Python to UTF-8 mode
for the terminal session and run again:

```powershell
$env:PYTHONUTF8 = "1"
```

With this setting, the PR #16 review reported GOLDEN: PASS (821 / 20.65 / 8.73) on that machine
before the code change.

Optional checks:

```bash
python rl/verify_env.py                                   # ends with "All checks passed."
python -m pytest -q rl/real_plan_study rl/test_h.py       # 69 passed, 1 skipped
```

The skipped test needs `$KAGGLE_RUNS` (a checkout of the `kaggle-runs` branch). Do **not** run
plain `pytest rl`: several `rl/analysis/test_*.py` files are standalone scripts that call
`sys.exit`, so pytest collection stops with an INTERNALERROR.

**Known issue (Windows).** On Windows 11 with eclipse-sumo 1.27.1 from pip (complete install),
five legacy tests in `rl/test_h.py` (`test_a2_zone_pressure_unit`, `test_a4_regression`,
`test_c4_masking`, `test_d1_transitions`, `test_d2_queue_visibility`) fail with
`FatalTraCIError: Connection closed by SUMO` (PR #16 review). All five run SUMO under TraCI on
the legacy full network `sumo/osm.net.xml.gz` with `sumo/osm.passenger*.rou.xml`. Evidence
reported there:

- The Windows event log shows `sumo.exe` itself crashing (APPCRASH, exception `0xc0000005`, access
  violation, faulting module `sumo.exe`). SUMO writes nothing to `--error-log`.
- A minimal script with the same settings as `test_a2` (plain `sumo_rl.SumoEnvironment`, seed 42,
  `delta_time=5`, action 0 every step) crashes at step 30. The same network and routes run to the
  end without TraCI (`sumo -n … -r … -e 300`).
- On the same machine, golden PASS (it also runs under TraCI on `sumo/osm.net.xml.gz`, with a
  different controller and tram routes), and all `rl/real_plan_study` tests pass. Those tests do
  not run a SUMO episode on the final network `sumo/v2s`, so `sumo/v2s` itself has **not** been
  run under TraCI on Windows.

These five tests are marked `xfail` on Windows only (`sys.platform == "win32"`, `strict=False`),
so on Windows the expected pytest result is **64 passed, 1 skipped, 5 xfailed**. They run
normally on macOS and Linux. The cause was not diagnosed.

Replay files can be checked with (all 26 demo folders VALID):

```bash
python replay/validate_replay.py replay/demo/normal_1x_RL
```

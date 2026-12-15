# Packaging and console commands Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the project installable with hatchling and expose the `STDF-Viewer` and `stdf-viewer` console commands, with uv as the documented first-class flow and `requirements.txt` removed.

**Architecture:** Hatchling ships the hyphenated top-level script, a small underscore-named import shim, and the `deps` package in one wheel. The shim loads `STDF-Viewer.py` beside itself and calls the existing `run()`. `STDF-Viewer.py` uses Qt's app-data location when it is not next to a `pyproject.toml`, so non-editable installs do not write into site-packages. Both READMEs are updated in the same change.

**Tech Stack:** Python 3.13, hatchling + hatch-vcs, uv, pytest, PyQt5.

**Spec:** `docs/superpowers/specs/2026-12-15-packaging-console-scripts-design.md`

## Global Constraints

- Python 3.13+ (`requires-python = ">=3.13"`); uv is the only toolchain. `uv.lock` is committed and `uv lock --check` must pass after every `pyproject.toml` change.
- Do not rename `STDF-Viewer.py` (fork merge constraint).
- Non-goals stay untouched: publishing `rust_stdf_helper` to PyPI, versioning, the PyInstaller specs, the release workflow.
- Entry points are exactly `STDF-Viewer = "stdf_viewer:main"` and `stdf-viewer = "stdf_viewer:main"`.
- Wheel config is exactly `only-include = ["STDF-Viewer.py", "stdf_viewer.py", "deps", "fonts"]` and `exclude = ["deps/cystdf", "deps/rust_stdf_helper"]`.
- The repository already has `[build-system]` (hatchling + hatch-vcs), `[tool.hatch.version]`, `[tool.hatch.build.hooks.vcs]`, and a wheel block whose `only-include` is `["deps/_version.py"]`: extend these, never duplicate or remove the version hook.
- `requirements.txt` is deleted; `pyproject.toml` + `uv.lock` are the dependency sources.
- README.md and README_CN.md are both updated in this change.
- Existing uncommitted edits in the working tree (README.md Build section, the pyproject author block, the makefile `lint-fix` target) stay in place; do not revert them.
- Commits follow `prefix(ng): …`.

## Review Focus

1. A wheel or editable install invoked from an unrelated working directory must load `STDF-Viewer.py` beside the shim, not from the current directory. Pinned by Task 1, `test_the_shim_loads_the_dashed_script_next_to_it_from_any_directory`.
2. A non-editable install has no `pyproject.toml` beside `STDF-Viewer.py`; config, logs, databases and user fonts must go to `QStandardPaths.AppDataLocation`, never into site-packages. Pinned by Task 2, `test_a_non_editable_install_uses_qt_app_data_location`.
3. A checkout run (including an editable install) must keep config and logs in the checkout, unchanged from today. Pinned by Task 2, `test_a_checkout_keeps_config_and_logs_in_the_checkout`.
4. Both command spellings must resolve to `stdf_viewer:main`, and `main` must call the dashed script's `run()`. Pinned by Task 1's entry-point and delegation tests plus its offscreen launch check.
5. The wheel must contain the shim, dashed script, `deps/` (including the generated `deps/_version.py`) and bundled `fonts/`, and must omit `deps/cystdf` and `deps/rust_stdf_helper`. Pinned by Task 1's wheel-config test and wheel inspection step.

---

### Task 1: Package the app and expose both console commands

**Files:**
- Modify: `pyproject.toml` (add `[project.scripts]`; replace the bottom `[tool.hatch.build.targets.wheel]` block; keep the existing build-system/version/VCS-hook blocks)
- Create: `stdf_viewer.py`
- Test: `tests/test_packaging.py`
- Update: `uv.lock` (only if `uv lock` changes it)

**Interfaces:**
- Consumes: `run()` in `STDF-Viewer.py` (existing, no signature change).
- Produces: top-level module `stdf_viewer` with `_load_main() -> ModuleType` and `main() -> None`; console commands `STDF-Viewer` and `stdf-viewer`.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_packaging.py`:

```python
"""Packaging and console-script entry points (packaging design 2026-12-15)."""

import tomllib
import types
from pathlib import Path

import stdf_viewer

ROOT = Path(__file__).resolve().parent.parent
CONFIG = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def test_both_command_spellings_point_at_the_shim():
    assert CONFIG["project"]["scripts"] == {
        "STDF-Viewer": "stdf_viewer:main",
        "stdf-viewer": "stdf_viewer:main",
    }


def test_the_wheel_ships_the_dashed_script_shim_and_deps():
    wheel = CONFIG["tool"]["hatch"]["build"]["targets"]["wheel"]
    assert wheel["only-include"] == ["STDF-Viewer.py", "stdf_viewer.py", "deps", "fonts"]
    assert wheel["exclude"] == ["deps/cystdf", "deps/rust_stdf_helper"]


def test_hatchling_and_hatch_vcs_stay_in_charge_of_the_build():
    assert CONFIG["build-system"] == {
        "requires": ["hatchling", "hatch-vcs"],
        "build-backend": "hatchling.build",
    }


def test_main_calls_run_on_the_dashed_script(monkeypatch):
    calls = []
    fake = types.SimpleNamespace(run=lambda: calls.append("run"))
    monkeypatch.setattr(stdf_viewer, "_load_main", lambda: fake)
    stdf_viewer.main()
    assert calls == ["run"]


def test_the_shim_loads_the_dashed_script_next_to_it_from_any_directory(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    module = stdf_viewer._load_main()
    assert Path(module.__file__).resolve() == (ROOT / "STDF-Viewer.py").resolve()
    assert callable(module.run)
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest tests/test_packaging.py -v`
Expected: collection FAILS with `ModuleNotFoundError: No module named 'stdf_viewer'`.

- [ ] **Step 3: Implement `stdf_viewer.py`**

Create `stdf_viewer.py` with `_load_main() -> ModuleType`: resolve `Path(__file__).resolve().with_name("STDF-Viewer.py")`, create a spec with `importlib.util.spec_from_file_location("stdf_viewer_app", script)`, execute it with a fresh module object, and return the module. `main() -> None` calls `_load_main().run()`. Include a short module docstring noting the dashed script cannot be named in a PEP 621 entry point.

- [ ] **Step 4: Extend `pyproject.toml`**

Add after `[project]`/dependencies:

```toml
[project.scripts]
STDF-Viewer = "stdf_viewer:main"
stdf-viewer = "stdf_viewer:main"
```

Replace only the existing `[tool.hatch.build.targets.wheel]` table and its stale "never published" comment at the end of the file with:

```toml
[tool.hatch.build.targets.wheel]
only-include = ["STDF-Viewer.py", "stdf_viewer.py", "deps", "fonts"]
exclude = ["deps/cystdf", "deps/rust_stdf_helper"]
```

Keep `[build-system]`, `[tool.hatch.version]`, and `[tool.hatch.build.hooks.vcs]` unchanged.

- [ ] **Step 5: Run the tests and resync the project**

Run: `uv lock && uv lock --check && uv sync --locked --dev`
Expected: exit 0.

Run: `uv run pytest tests/test_packaging.py -v`
Expected: all 5 tests PASS.

- [ ] **Step 6: Verify the import, wheel contents, and real GUI start**

Run: `uv run python -c "import stdf_viewer; print(stdf_viewer.main)"`
Expected: `<function main at …>`.

Run: `uv build --wheel`, then inspect the newest wheel:

```shell
uv run python -c "import glob, os, zipfile; w=max(glob.glob('dist/*.whl'), key=os.path.getmtime); n=zipfile.ZipFile(w).namelist(); assert {'STDF-Viewer.py', 'stdf_viewer.py', 'deps/__init__.py', 'deps/_version.py', 'fonts/JetBrainsMono-Regular.ttf', 'fonts/LXGWWenKaiMono-Regular-subset.ttf'} <= set(n); assert not any(x.startswith('deps/cystdf/') or x.startswith('deps/rust_stdf_helper/') for x in n); print(w, len(n))"
```

Expected: exit 0; the wheel contains the dashed script, shim and `deps`, and neither excluded tree.

Run the console command offscreen and confirm it stays up:

```shell
uv run python -c "import os, shutil, subprocess, time; exe=shutil.which('STDF-Viewer'); assert exe; p=subprocess.Popen([exe], env={**os.environ, 'QT_QPA_PLATFORM': 'offscreen'}); time.sleep(5); assert p.poll() is None, f'exited with {p.returncode}'; p.terminate(); p.wait(timeout=10); print('console script stayed up 5 s')"
```

Expected: `console script stayed up 5 s`, no traceback.

- [ ] **Step 7: Commit**

```bash
git add pyproject.toml stdf_viewer.py tests/test_packaging.py uv.lock
git commit -m "build(ng): package the app and add STDF-Viewer console commands"
```

### Task 2: Keep app data outside a non-editable install

**Files:**
- Modify: `STDF-Viewer.py` lines 92-95 (`else` branch that sets `resourceFolder` and `appDataFolder`)
- Test: `tests/test_app_data_folder.py`

**Interfaces:**
- Consumes: existing `sys.resourceFolder`, `sys.appDataFolder`, `sys.CONFIG_PATH` lines below the branch.
- Produces: unchanged names; `sys.appDataFolder` is the directory holding `STDF-Viewer.py` when it contains `pyproject.toml`, otherwise `QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.StandardLocation.AppDataLocation)`. Frozen branch unchanged.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_app_data_folder.py`:

```python
"""Where config, logs, fonts and databases go in a checkout and in a wheel install."""

import importlib.util
from pathlib import Path

from PyQt5 import QtCore

ROOT = Path(__file__).resolve().parent.parent
MAIN_SCRIPT = ROOT / "STDF-Viewer.py"


def _load_copy(tmp_path: Path):
    copy = tmp_path / "STDF-Viewer.py"
    copy.write_text(MAIN_SCRIPT.read_text(encoding="utf-8"), encoding="utf-8")
    spec = importlib.util.spec_from_file_location("stdf_viewer_installed_copy", copy)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_checkout_keeps_config_and_logs_in_the_checkout(main_window_module):
    assert Path(main_window_module.sys.resourceFolder) == ROOT
    assert Path(main_window_module.sys.appDataFolder) == ROOT
    assert Path(main_window_module.sys.CONFIG_PATH) == ROOT / "STDF-Viewer.config"


def test_a_non_editable_install_uses_qt_app_data_location(tmp_path, monkeypatch):
    appdata = tmp_path / "appdata"
    appdata.mkdir()
    seen = []

    def fake_writable_location(location):
        seen.append(location)
        return str(appdata)

    monkeypatch.setattr(
        QtCore.QStandardPaths,
        "writableLocation",
        staticmethod(fake_writable_location),
    )
    module = _load_copy(tmp_path)

    assert seen == [QtCore.QStandardPaths.StandardLocation.AppDataLocation]
    assert Path(module.sys.resourceFolder) == tmp_path
    assert Path(module.sys.appDataFolder) == appdata
    assert Path(module.sys.CONFIG_PATH) == appdata / "STDF-Viewer.config"
    assert (appdata / "logs").is_dir()
```

- [ ] **Step 2: Run the tests to verify the new behavior fails**

Run: `uv run pytest tests/test_app_data_folder.py -v`
Expected: checkout test PASSES; `test_a_non_editable_install_uses_qt_app_data_location` FAILS because `appDataFolder` is `tmp_path` and Qt's location was never queried.

- [ ] **Step 3: Implement the source-tree check in `STDF-Viewer.py`**

In the `else` branch around lines 92-95, keep `resourceFolder = os.path.dirname(os.path.abspath(__file__))` and set `appDataFolder`: if `os.path.isfile(os.path.join(resourceFolder, "pyproject.toml"))`, use `resourceFolder`; otherwise use:

```python
QtCore.QStandardPaths.writableLocation(
    QtCore.QStandardPaths.StandardLocation.AppDataLocation)
```

Add a short `# fork(falbany):` comment explaining that an installed wheel has no `pyproject.toml` beside the script, so config/logs/databases/fonts belong in the user's app-data folder. Leave the frozen branch and the `sys.*` assignments / `init_logger` lines untouched.

- [ ] **Step 4: Run the tests and full suite**

Run: `uv run pytest tests/test_app_data_folder.py -v`
Expected: both tests PASS.

Run: `uv run pytest -q`
Expected: entire suite PASS (existing tests plus new ones).

- [ ] **Step 5: Commit**

```bash
git add STDF-Viewer.py tests/test_app_data_folder.py
git commit -m "fix(ng): store app data outside the source tree when installed"
```

### Task 3: Document uv-first installation and delete requirements.txt

**Files:**
- Modify: `README.md` (Table of Content Build entries; Build section)
- Modify: `README_CN.md` (目录 编译 entries; 编译 section)
- Delete: `requirements.txt`
- Update: `uv.lock` (regenerate with `uv lock`; expected unchanged)

**Interfaces:**
- Consumes: command names from Task 1 (`STDF-Viewer`, `stdf-viewer`), install behavior from Task 2.
- Produces: documentation only.

- [ ] **Step 1: Update `README.md`**

In the Build section:

- Change the Python prerequisite from `3.11+` to `3.13+`; keep Rust and the `patchelf` note.
- Under `### Using \`uv\``, document: install uv; `uv sync`; `uv run STDF-Viewer` for a checkout; `uv tool install --editable .` then `STDF-Viewer` for a global command.
- Replace `### Manual` with `### pip and pipx` containing, in order:
  - note that pip ignores `[tool.uv.sources]`, so the helper is installed first;
  - pip commands: `pip install ./deps/rust_stdf_helper`, then `pip install .`;
  - pipx commands: `python -m pip wheel ./deps/rust_stdf_helper -w dist`, then `pipx install . --pip-args="--find-links dist"`.
- Add `### Bundle` with `uv run pyinstaller build_tools/<os>.spec` (and that `<os>` is `windows`, `linux` or `macos`).
- Update the Table of Content Build entries: replace `Manual` with `pip and pipx` and `Bundle`.
- No `requirements.txt` or manual `maturin` commands remain anywhere in the Build section.

- [ ] **Step 2: Update `README_CN.md` to match**

In the 编译 section:

- Add the same prerequisites: Python `3.13+`, Rust, and the patchelf note in Chinese.
- Keep `### 使用 \`uv\`` with the same four command blocks: `uv sync`, `uv run STDF-Viewer`, `uv tool install --editable .`, `STDF-Viewer`.
- Replace `### 手动` with `### pip 与 pipx` containing the same pip and pipx command blocks as the English README, with the helper-prerequisite note translated.
- Add `### 打包` with the same `uv run pyinstaller build_tools/<os>.spec` command.
- Update the 目录 编译 entries: replace `手动` with `pip 与 pipx` and `打包`.

- [ ] **Step 3: Delete `requirements.txt` and verify the lock and docs**

Run: `git rm requirements.txt && uv lock && uv lock --check && uv sync --locked --dev`
Expected: exit 0; `uv.lock` is valid (a diff, if any, comes from the build config, not dependencies).

Run: `rg -n "requirements\\.txt|maturin|python STDF-Viewer\\.py" README.md README_CN.md`
Expected: no matches.

- [ ] **Step 4: Run full verification and the installed-command smoke test**

Run: `uv run pytest -q`
Expected: entire suite PASS.

Install the editable tool into scratch dirs, launch the installed command from another directory offscreen, then uninstall it:

```shell
repo=$PWD
scratch=$(mktemp -d)
UV_TOOL_DIR="$scratch/tool" UV_TOOL_BIN_DIR="$scratch/bin" uv tool install --editable .
(cd "$scratch" && QT_QPA_PLATFORM=offscreen uv --directory "$repo" run python scripts/frozen_check.py start "$scratch/bin/STDF-Viewer" --seconds 5)
UV_TOOL_DIR="$scratch/tool" UV_TOOL_BIN_DIR="$scratch/bin" uv tool uninstall STDF-Viewer
```

Expected: `… was still running after 5 seconds` and a successful uninstall (on Windows the launcher is `$scratch/bin/STDF-Viewer.exe`).

- [ ] **Step 5: Commit**

```bash
git add README.md README_CN.md uv.lock
git rm requirements.txt
git commit -m "docs(ng): document uv-first install and drop requirements.txt"
```

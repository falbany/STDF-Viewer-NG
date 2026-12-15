# Packaging and console commands — design

Date: 2026-12-15
Status: awaiting approval

## Intent

`README.md` still teaches `pip install -r requirements.txt` plus a manual
`maturin` build, and `pyproject.toml` is not packaged, so no `STDF-Viewer`
command exists. This change makes `pyproject.toml` the only dependency source,
makes the project installable, and exposes `STDF-Viewer` / `stdf-viewer` in
every shell.

## Goals

- `[project.scripts]` with both spellings, backed by hatchling.
- `uv sync` installs the project editable; `uv tool install --editable .`
  puts the command on `PATH` for every shell.
- `README.md` and `README_CN.md` describe a uv-first flow; pip and pipx are
  documented as alternatives.
- `requirements.txt` is deleted; `pyproject.toml` + `uv.lock` are the sources.

## Non-goals

- Publishing `rust_stdf_helper` to PyPI.
- Changing versioning, the PyInstaller specs, or the release workflow.
- Renaming `STDF-Viewer.py` (fork merge constraint).

## Constraints found

1. uv treats a project without `[build-system]` as virtual and skips
   `[project.scripts]` (verified with a throwaway project).
2. PEP 621 entry points need an importable module name; `STDF-Viewer.py` has a
   hyphen (verified: validation rejects `STDF-Viewer:run`).
3. pip ignores `[tool.uv.sources]`, and `rust_stdf_helper` is not on PyPI
   (verified 404), so `pip install .` needs the helper installed or its wheel
   available first.
4. A non-editable install puts `STDF-Viewer.py` in site-packages, so today's
   `appDataFolder = resourceFolder` would write config/logs into the install
   environment.

## Approach

Hatchling, because it can ship arbitrary top-level files (`only-include`),
including the hyphenated script, with one small config block.

`pyproject.toml` additions:

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project.scripts]
STDF-Viewer = "stdf_viewer:main"
stdf-viewer = "stdf_viewer:main"

[tool.hatch.build.targets.wheel]
only-include = ["STDF-Viewer.py", "stdf_viewer.py", "deps", "fonts"]
exclude = ["deps/cystdf", "deps/rust_stdf_helper"]
```

`stdf_viewer.py` (new, ~8 lines) imports `STDF-Viewer` with `importlib` and
calls the existing `run()`. Verified in a throwaway project: editable install
resolves `__file__` to the checkout, the wheel includes the dashed module and
`deps/`, and both scripts run from another directory.

`STDF-Viewer.py` gets one fork-marked addition: when the script is not in a
source tree (no `pyproject.toml` next to it), `appDataFolder` becomes
`QStandardPaths.AppDataLocation`, like frozen builds. Checkout behavior is
unchanged.

README / README_CN Build sections become:

- Run from a checkout: `uv sync`, `uv run STDF-Viewer`.
- Install globally: `uv tool install --editable .`.
- pip: `pip install ./deps/rust_stdf_helper`, then `pip install .`.
- pipx: `python -m pip wheel ./deps/rust_stdf_helper -w dist`, then
  `pipx install . --pip-args="--find-links dist"`.
- Bundle: `uv run pyinstaller build_tools/<os>.spec`.
- Prerequisite is Python 3.13+ (matches `requires-python`).

`requirements.txt` is deleted; `uv.lock` is regenerated with `uv lock`.

## Verification

- `uv lock --check`, then `uv sync`.
- `uv run python -c "import stdf_viewer; print(stdf_viewer.main)"`.
- `uv build --wheel` and inspect the wheel (dashed module, `deps/`, no
  `deps/cystdf`, no `deps/rust_stdf_helper`).
- `uv run pytest`.
- `uv tool install --editable .` with `UV_TOOL_DIR` / `UV_TOOL_BIN_DIR` in a
  temp directory, run the command from another directory, then uninstall.
- Launch the app offscreen (`QT_QPA_PLATFORM=offscreen`) to confirm the
  console script starts the real GUI.

## Calls made here (overrule any)

- Keep the `deps` package and bundled `fonts/` in the wheel so a non-editable
  install is coherent; exclude the legacy Cython tree and the Rust crate.
- Use `stdf_viewer` (underscore) as the importable shim name.
- Update README_CN in the same change.
- Document pip/pipx with the helper prerequisite instead of publishing the
  helper.

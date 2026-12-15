"""The guards a build leg runs on its packaged STDF-Viewer-NG before keeping its installer.

Usage::

    python scripts/frozen_check.py modules <frozen executable>
    python scripts/frozen_check.py start <executable> [--seconds N]
    python scripts/frozen_check.py bundle <build directory>

``modules`` fails unless every name in ``REQUIRED_MODULES`` is inside the PyInstaller
executable. ``start`` launches the app offscreen and fails if it exits early.
``bundle`` fails unless those modules and the libraries a Briefcase app loads
first import from the bundle, or something that must not ship is still in it.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

REQUIRED_MODULES: tuple[str, ...] = (
    "deps.exporter.generator",
    "deps.temperature",
    "deps.dut_supersede",
    "deps._version",
    "PIL.Image",
    "xlsxwriter",
)

# What a Briefcase bundle must hold besides the modules above: the compiled
# extension, and what the stub loads with the app itself.
BUNDLE_MODULES: tuple[str, ...] = REQUIRED_MODULES + (
    "numpy",
    "PyQt5.QtCore",
    "pydantic",
    "pyqtgraph",
    "rust_stdf_helper",
    "stdf_viewer",
    "tomlkit",
)
# Removed from the app sources by cleanup_paths in pyproject.toml
PRUNED_PATHS: tuple[str, ...] = ("deps/cystdf", "deps/rust_stdf_helper")

_QUOTED_NAME = re.compile(r"'([A-Za-z_][\w.]*)'")
_STOP_TIMEOUT = 10.0
# Prints a JSON object: each module that does not import from one of the given
# roots, and why. Run with -S (no site-packages) and -P (the current directory
# is not on the path), so that nothing outside the bundle is importable.
_IMPORT_PROBE = """\
import importlib, json, os, sys
roots = [root + os.sep for root in sys.argv[1].split(os.pathsep)]
failed = {}
for name in sys.argv[2:]:
    try:
        origin = getattr(importlib.import_module(name), "__file__", "") or ""
        if not any(origin.startswith(root) for root in roots):
            failed[name] = f"loaded from {origin or 'nowhere'}"
    except Exception as error:
        failed[name] = f"{type(error).__name__}: {error}"
print(json.dumps(failed))
"""
_USAGE = (
    "usage: frozen_check.py modules <frozen executable>"
    " | start <executable> [--seconds N] | bundle <build directory>"
)


class FrozenCheckError(RuntimeError):
    """A guard failed."""


def moduleNames(archiveListing: str) -> set[str]:
    """The quoted module names in PyInstaller's archive listing."""
    return set(_QUOTED_NAME.findall(archiveListing))


def missingModules(
    archiveListing: str, required: tuple[str, ...] = REQUIRED_MODULES
) -> tuple[str, ...]:
    """The required modules that are not in the listing, sorted."""
    inside = moduleNames(archiveListing)
    return tuple(sorted(name for name in required if name not in inside))


def frozenModuleListing(executable: str | Path) -> str:
    """PyInstaller's recursive archive listing of a frozen executable."""
    command = [
        sys.executable,
        "-m",
        "PyInstaller.utils.cliutils.archive_viewer",
        "-l",
        "-r",
        str(executable),
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=False)
    except OSError as error:
        raise FrozenCheckError(f"cannot list {executable}: {error}") from error
    if result.returncode != 0:
        raise FrozenCheckError(f"cannot list {executable}: {result.stderr.strip()}")
    return result.stdout


def _stop(process: subprocess.Popen[str]) -> None:
    """End a process that is still running, waiting for it to be gone."""
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.communicate(timeout=_STOP_TIMEOUT)
    except subprocess.TimeoutExpired:
        process.kill()
        process.communicate()


def startOnce(command: list[str], seconds: float = 15.0, env: dict[str, str] | None = None) -> None:
    """Run ``command`` for ``seconds``; fail if it exits before then."""
    environment = {**os.environ, "QT_QPA_PLATFORM": "offscreen", **(env or {})}
    try:
        process = subprocess.Popen(
            command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=environment
        )
    except OSError as error:
        raise FrozenCheckError(f"cannot start {command[0]}: {error}") from error
    try:
        time.sleep(seconds)
        if process.poll() is not None:
            output = process.communicate(timeout=_STOP_TIMEOUT)[0] or ""
            if process.returncode >= 0:
                how = f"exit code {process.returncode}"
            else:
                how = f"signal {-process.returncode}"
            raise FrozenCheckError(
                f"{command[0]} exited with {how} within {seconds:g} seconds:\n{output.strip()}"
            )
    finally:
        _stop(process)
    print(f"{command[0]} was still running after {seconds:g} seconds")


def _runModules(executable: str) -> int:
    try:
        missing = missingModules(frozenModuleListing(executable))
    except FrozenCheckError as error:
        print(f"::error::{error}")
        return 1
    for name in missing:
        print(f"::error::module missing from the frozen app: {name}")
    if missing:
        return 1
    print(f"{len(REQUIRED_MODULES)} modules found inside {executable}")
    return 0


def findBundle(root: str | Path) -> tuple[Path, Path]:
    """The app sources and the app packages of the Briefcase bundle under ``root``.

    Briefcase names the folder of the packages ``app_packages`` on every
    platform, next to the app sources in ``app``; where that pair sits is decided
    by the platform's template, so it is looked for instead of being assumed.
    """
    holders = sorted(
        {
            parent.parent
            for parent in Path(root).resolve().rglob("app_packages")
            if (parent.parent / "app").is_dir()
        }
    )
    if len(holders) != 1:
        found = f"found {len(holders)}" if holders else "found none"
        raise FrozenCheckError(f"expected one Briefcase bundle under {root}, {found}")
    return holders[0] / "app", holders[0] / "app_packages"


def bundledModuleFailures(
    appDir: str | Path, appPackagesDir: str | Path, required: tuple[str, ...] = BUNDLE_MODULES
) -> dict[str, str]:
    """The modules of ``required`` that do not import from the bundle, each with why."""
    folders = [str(appPackagesDir), str(appDir)]
    command = [
        sys.executable,
        "-S",
        "-P",
        "-c",
        _IMPORT_PROBE,
        os.pathsep.join(folders),
        *required,
    ]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
            # importing must not leave .pyc files in the bundle
            env={**os.environ, "PYTHONPATH": os.pathsep.join(folders), "PYTHONDONTWRITEBYTECODE": "1"},
        )
    except OSError as error:
        raise FrozenCheckError(f"cannot import from {appPackagesDir}: {error}") from error
    if result.returncode != 0:
        raise FrozenCheckError(f"cannot import from {appPackagesDir}: {result.stderr.strip()}")
    return json.loads(result.stdout)


def _runBundle(argv: list[str]) -> int:
    appDir, appPackagesDir = findBundle(argv[0])
    failures = bundledModuleFailures(appDir, appPackagesDir)
    leftover = [path for path in PRUNED_PATHS if (appDir / path).exists()]
    for name, reason in sorted(failures.items()):
        print(f"::error::module does not import from the bundle: {name} ({reason})")
    for path in leftover:
        print(f"::error::shipped although cleanup_paths must remove it: app/{path}")
    if failures or leftover:
        return 1
    print(f"{len(BUNDLE_MODULES)} modules import from {appPackagesDir}")
    return 0


def _runStart(argv: list[str]) -> int:
    seconds = 15.0
    options = argv[1:]
    if options[:1] == ["--seconds"]:
        if len(options) != 2:
            return _usage()
        try:
            seconds = float(options[1])
        except ValueError:
            return _usage()
    elif options:
        return _usage()
    try:
        startOnce([argv[0]], seconds=seconds)
    except FrozenCheckError as error:
        print(f"::error::{error}")
        return 1
    return 0


def _usage() -> int:
    print(_USAGE)
    return 2


def main(argv: list[str]) -> int:
    """Run one guard from the command line; 0 passed, 1 failed, 2 not understood."""
    if len(argv) >= 2 and argv[0] == "modules":
        return _runModules(argv[1])
    if len(argv) >= 2 and argv[0] == "start":
        return _runStart(argv[1:])
    if len(argv) == 2 and argv[0] == "bundle":
        try:
            return _runBundle(argv[1:])
        except FrozenCheckError as error:
            print(f"::error::{error}")
            return 1
    return _usage()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

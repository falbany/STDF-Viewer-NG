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
    assert wheel["only-include"] == ["STDF-Viewer.py", "stdf_viewer", "deps", "fonts"]
    assert wheel["exclude"] == ["deps/rust_stdf_helper"]
    assert (ROOT / "stdf_viewer" / "__main__.py").is_file()  # a package: what Briefcase needs


def test_the_deprecated_cython_loader_is_gone():
    assert not (ROOT / "deps" / "cystdf").exists()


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

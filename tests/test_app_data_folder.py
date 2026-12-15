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

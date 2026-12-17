"""Tests for issue #22 — light/dark theme selection.

Covers the theme module (`deps/theme.py`): the Material dark palette,
apply/restore, the per-platform Auto resolution, the saved-theme helper and
the chart-background invariance. Later tasks append the config field, the
Settings combo, the startup wiring, the frame cleanup and the changelog.

Spec: docs/superpowers/specs/2026-12-17-theme-selection-design.md
"""

import os
import sys
import tomllib
import types
from pathlib import Path

import pytest
import tomlkit

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5 import QtGui, QtWidgets

from deps.SharedSrc import SettingParams

from deps.theme import (
    ACCENT,
    DARK_BASE,
    DARK_BUTTON,
    DARK_DISABLED,
    DARK_TEXT,
    DARK_WINDOW,
    THEME_MODES,
    apply_saved_theme,
    apply_theme,
    build_dark_palette,
    resolve_system_mode,
)


@pytest.fixture()
def qapp():
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    return app


# ---------------------------------------------------------------------------
# Palette
# ---------------------------------------------------------------------------


class TestDarkPalette:
    def test_material_dark_colors(self, qapp):
        p = build_dark_palette()
        assert p.color(QtGui.QPalette.Window).name() == "#121212"
        assert p.color(QtGui.QPalette.Base).name() == "#1e1e1e"
        assert p.color(QtGui.QPalette.Button).name() == "#2c2c2c"
        assert p.color(QtGui.QPalette.WindowText).name() == "#e1e1e1"
        assert p.color(QtGui.QPalette.Text).name() == "#e1e1e1"
        assert p.color(QtGui.QPalette.Highlight).name() == "#009deb"
        assert p.color(QtGui.QPalette.HighlightedText).name() == "#ffffff"
        assert p.color(QtGui.QPalette.Disabled, QtGui.QPalette.WindowText).name() == "#7a7a7a"

    def test_constants_match_the_spec(self):
        assert THEME_MODES == ("Light", "Dark", "Auto")
        assert DARK_WINDOW == "#121212"
        assert DARK_BASE == "#1E1E1E"
        assert DARK_BUTTON == "#2C2C2C"
        assert DARK_TEXT == "#E1E1E1"
        assert DARK_DISABLED == "#7A7A7A"
        assert ACCENT == "#009DEB"

    def test_bevel_roles_are_not_light_theme_leftovers(self, qapp):
        # the default QPalette() keeps the style's light Mid/Light/Shadow
        # roles, which draw glaring white outlines around dark widgets
        p = build_dark_palette()
        for role in (QtGui.QPalette.Mid, QtGui.QPalette.Midlight,
                     QtGui.QPalette.Dark, QtGui.QPalette.Light,
                     QtGui.QPalette.Shadow):
            assert p.color(role).lightness() < 128


# ---------------------------------------------------------------------------
# apply_theme
# ---------------------------------------------------------------------------


class TestApplyTheme:
    def test_dark_applies_dark_palette(self, qapp):
        apply_theme(qapp, "Dark")
        assert qapp.palette().color(QtGui.QPalette.Window).name() == "#121212"
        apply_theme(qapp, "Light")  # restore for the tests that follow

    def test_light_restores_standard_palette(self, qapp):
        standard = qapp.style().standardPalette()
        apply_theme(qapp, "Dark")
        apply_theme(qapp, "Light")
        assert qapp.palette().color(QtGui.QPalette.Window) == standard.color(QtGui.QPalette.Window)

    def test_unknown_mode_restores_light(self, qapp):
        standard = qapp.style().standardPalette()
        apply_theme(qapp, "Dark")
        apply_theme(qapp, "Neon")
        assert qapp.palette().color(QtGui.QPalette.Window) == standard.color(QtGui.QPalette.Window)


# ---------------------------------------------------------------------------
# resolve_system_mode (Auto)
# ---------------------------------------------------------------------------


class _FakeKey:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def Close(self):
        pass


class _FakeWinreg:
    HKEY_CURRENT_USER = 0
    value = 1  # AppsUseLightTheme = 1 → light

    def OpenKey(self, *args, **kwargs):
        return _FakeKey()

    def QueryValueEx(self, key, name):
        return (self.value, 4)  # REG_DWORD


class TestResolveSystemMode:
    def test_windows_registry_dark(self, monkeypatch):
        import deps.theme as theme_mod

        monkeypatch.setattr(sys, "platform", "win32")
        dark = _FakeWinreg()
        dark.value = 0  # AppsUseLightTheme = 0 → dark
        monkeypatch.setattr(theme_mod, "winreg", dark, raising=False)
        assert resolve_system_mode() == "Dark"

    def test_windows_registry_light(self, monkeypatch):
        import deps.theme as theme_mod

        monkeypatch.setattr(sys, "platform", "win32")
        monkeypatch.setattr(theme_mod, "winreg", _FakeWinreg(), raising=False)
        assert resolve_system_mode() == "Light"

    def test_macos_defaults(self, monkeypatch):
        import deps.theme as theme_mod

        monkeypatch.setattr(sys, "platform", "darwin")
        monkeypatch.setattr(
            theme_mod.subprocess, "run",
            lambda cmd, **kw: types.SimpleNamespace(returncode=0, stdout="Dark\n"),
        )
        assert resolve_system_mode() == "Dark"
        monkeypatch.setattr(
            theme_mod.subprocess, "run",
            lambda cmd, **kw: types.SimpleNamespace(returncode=1, stdout=""),
        )
        assert resolve_system_mode() == "Light"

    def test_linux_gsettings(self, monkeypatch):
        import deps.theme as theme_mod

        monkeypatch.setattr(sys, "platform", "linux")
        monkeypatch.setattr(
            theme_mod.subprocess, "run",
            lambda cmd, **kw: types.SimpleNamespace(returncode=0, stdout="'prefer-dark'\n"),
        )
        assert resolve_system_mode() == "Dark"
        monkeypatch.setattr(
            theme_mod.subprocess, "run",
            lambda cmd, **kw: types.SimpleNamespace(returncode=0, stdout="'prefer-light'\n"),
        )
        assert resolve_system_mode() == "Light"

    def test_query_failure_falls_back_to_light(self, monkeypatch):
        import deps.theme as theme_mod

        class Boom:
            HKEY_CURRENT_USER = 0

            def OpenKey(self, *args, **kwargs):
                raise OSError("registry locked")

        monkeypatch.setattr(sys, "platform", "win32")
        monkeypatch.setattr(theme_mod, "winreg", Boom, raising=False)
        assert resolve_system_mode() == "Light"
        monkeypatch.setattr(sys, "platform", "sunos")
        assert resolve_system_mode() == "Light"


# ---------------------------------------------------------------------------
# apply_saved_theme
# ---------------------------------------------------------------------------


class TestApplySavedTheme:
    def test_auto_resolves_system_mode(self, qapp, monkeypatch):
        import deps.theme as theme_mod

        monkeypatch.setattr(
            theme_mod, "getSetting",
            lambda: types.SimpleNamespace(gen=types.SimpleNamespace(theme="Auto")),
        )
        monkeypatch.setattr(theme_mod, "resolve_system_mode", lambda: "Dark")
        apply_saved_theme(qapp)
        assert qapp.palette().color(QtGui.QPalette.Window).name() == "#121212"
        apply_theme(qapp, "Light")  # restore

    def test_explicit_dark_skips_resolution(self, qapp, monkeypatch):
        import deps.theme as theme_mod

        monkeypatch.setattr(
            theme_mod, "getSetting",
            lambda: types.SimpleNamespace(gen=types.SimpleNamespace(theme="Dark")),
        )

        def boom():
            raise AssertionError("resolve_system_mode must not be called")

        monkeypatch.setattr(theme_mod, "resolve_system_mode", boom)
        apply_saved_theme(qapp)
        assert qapp.palette().color(QtGui.QPalette.Window).name() == "#121212"
        apply_theme(qapp, "Light")  # restore

    def test_light_keeps_light(self, qapp, monkeypatch):
        import deps.theme as theme_mod

        standard = qapp.style().standardPalette()
        monkeypatch.setattr(
            theme_mod, "getSetting",
            lambda: types.SimpleNamespace(gen=types.SimpleNamespace(theme="Light")),
        )
        monkeypatch.setattr(
            theme_mod, "resolve_system_mode",
            lambda: (_ for _ in ()).throw(AssertionError("must not resolve")),
        )
        apply_saved_theme(qapp)
        assert qapp.palette().color(QtGui.QPalette.Window) == standard.color(QtGui.QPalette.Window)


# ---------------------------------------------------------------------------
# Config field (GeneralConfig.theme)
# ---------------------------------------------------------------------------


class TestConfigTheme:
    def test_default_is_light(self):
        assert SettingParams().gen.theme == "Light"

    def test_round_trip_through_toml(self, tmp_path):
        settings = SettingParams()
        settings.gen.theme = "Dark"
        path = tmp_path / "config.toml"
        with open(path, "w", encoding="utf-8") as f:
            tomlkit.dump(settings.model_dump(by_alias=True), f)
        with open(path, "rb") as f:
            reloaded = SettingParams.model_validate(tomllib.load(f))
        assert reloaded.gen.theme == "Dark"
        # tomlkit writes the bare key when it needs no quoting
        assert 'Theme = "Dark"' in path.read_text(encoding="utf-8")

    def test_invalid_value_falls_back_to_light(self):
        assert SettingParams.model_validate({"General": {"Theme": "Neon"}}).gen.theme == "Light"
        assert SettingParams.model_validate({"General": {"Theme": ""}}).gen.theme == "Light"


# ---------------------------------------------------------------------------
# Settings dialog — Theme combo + live apply
# ---------------------------------------------------------------------------


class TestSettingsThemeCombo:
    def _dialog(self, qapp):
        from deps.uic_stdSettings import stdfSettings

        return stdfSettings()

    def test_combo_offers_the_three_modes(self, qapp):
        dlg = self._dialog(qapp)
        combo = dlg.settingsUI.themeComboBox
        assert [combo.itemText(i) for i in range(combo.count())] == ["Light", "Dark", "Auto"]

    def test_init_populates_from_saved_theme(self, qapp, monkeypatch):
        import deps.uic_stdSettings as mod

        saved = SettingParams()  # real model — initWithParentParams
        saved.gen.theme = "Dark"  # reads every gen/trend/histo field
        monkeypatch.setattr(mod, "getSetting", lambda: saved)
        dlg = self._dialog(qapp)
        dlg.initWithParentParams()
        assert dlg.settingsUI.themeComboBox.currentText() == "Dark"

    def test_get_user_settings_reads_the_combo(self, qapp, monkeypatch):
        import deps.uic_stdSettings as mod

        monkeypatch.setattr(mod, "getSetting", lambda: SettingParams())
        dlg = self._dialog(qapp)
        dlg.initWithParentParams()  # populate the widgets, as the real flow does
        dlg.settingsUI.themeComboBox.setCurrentIndex(2)  # Auto
        assert dlg.getUserSettings().gen.theme == "Auto"


class TestApplySettingsThemeHook:
    def test_theme_change_applies_immediately(self, qapp, monkeypatch):
        import deps.uic_stdSettings as mod

        calls = []
        monkeypatch.setattr(mod, "apply_saved_theme", lambda app: calls.append(app))
        orig = SettingParams()  # theme defaults to "Light"
        monkeypatch.setattr(mod, "getSetting", lambda: orig)
        dlg = mod.stdfSettings()
        dlg.initWithParentParams()  # populate the widgets, as the real flow does
        dlg.settingsUI.themeComboBox.setCurrentIndex(1)  # Dark
        dlg.parent = types.SimpleNamespace(
            ui=types.SimpleNamespace(
                tabControl=types.SimpleNamespace(currentIndex=lambda: 0)),
            updateTabContent=lambda: None,
            updateStatTableContent=lambda: None,
            refreshTestList=lambda: None,
            clearTestItemBG=lambda: None,
            changeLanguage=lambda: None,
            onPartIdTempRegexChanged=lambda: None)
        dlg.applySettings()
        assert len(calls) == 1

    def test_no_theme_change_does_not_apply(self, qapp, monkeypatch):
        import deps.uic_stdSettings as mod

        calls = []
        monkeypatch.setattr(mod, "apply_saved_theme", lambda app: calls.append(app))
        monkeypatch.setattr(mod, "getSetting", lambda: SettingParams())
        dlg = mod.stdfSettings()
        dlg.initWithParentParams()  # combo stays on its Light default
        dlg.parent = types.SimpleNamespace(
            ui=types.SimpleNamespace(
                tabControl=types.SimpleNamespace(currentIndex=lambda: 0)),
            updateTabContent=lambda: None,
            updateStatTableContent=lambda: None,
            refreshTestList=lambda: None,
            clearTestItemBG=lambda: None,
            changeLanguage=lambda: None,
            onPartIdTempRegexChanged=lambda: None)
        dlg.applySettings()
        assert calls == []


# ---------------------------------------------------------------------------
# Charts stay light
# ---------------------------------------------------------------------------


class TestChartsStayLight:
    def test_pyqtgraph_background_stays_white_after_dark_apply(self, qapp):
        import deps.ChartWidgets  # noqa: F401 — sets the global pg options on import

        import pyqtgraph as pg

        apply_theme(qapp, "Dark")
        assert pg.getConfigOption("background") == "w"
        apply_theme(qapp, "Light")  # restore


# ---------------------------------------------------------------------------
# Startup wiring (source contract — run() cannot be executed in tests)
# ---------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parent.parent


class TestStartupWiring:
    def test_run_applies_the_saved_theme_after_fusion(self):
        source = (ROOT / "STDF-Viewer.py").read_text(encoding="utf-8")
        assert "apply_saved_theme(app)" in source
        fusion = source.index("app.setStyle('Fusion')")
        apply = source.index("apply_saved_theme(app)")
        assert fusion < apply  # theme applied once the style is set

    def test_run_loads_the_config_before_applying_the_theme(self):
        # the saved theme needs the config loaded first — MyWindow.__init__
        # loads it later, so run() must load it itself (idempotent re-read)
        source = (ROOT / "STDF-Viewer.py").read_text(encoding="utf-8")
        run_body = source.split("def run():")[1]
        assert run_body.index("loadConfigFile()") < run_body.index("apply_saved_theme(app)")


# ---------------------------------------------------------------------------
# Settings frame dark-mode cleanup
# ---------------------------------------------------------------------------


class TestSettingsFrameDarkCleanup:
    def test_frame_qss_has_no_hardcoded_light_gray(self, qapp):
        from deps.uic_stdSettings import stdfSettings

        dlg = stdfSettings()
        qss = dlg.settingsUI.frame.styleSheet()
        assert "#BEBDBF" not in qss
        assert "#009DEB" in qss  # the checked/pressed accent survives

    def test_precision_slider_uses_palette_roles(self, qapp):
        from deps.uic_stdSettings import stdfSettings

        dlg = stdfSettings()
        qss = dlg.settingsUI.precisionSlider.styleSheet()
        assert "rgb(173, 173, 173)" not in qss
        assert "palette(mid)" in qss
        assert "palette(button)" in qss


# ---------------------------------------------------------------------------
# Live switching must restyle the already-built main window (issue #22)
# ---------------------------------------------------------------------------


class TestRuntimeThemeSwitch:
    def test_existing_main_window_follows_the_theme(self, qapp):
        # the generated MainWindow carries a root stylesheet (scrollbars,
        # list item height); QApplication.setPalette alone does not reach
        # widgets polished by that stylesheet, which produced the patchwork
        # Light/Dark screen after a Settings theme switch
        from deps.ui.stdfViewer_MainWindows import Ui_MainWindow

        apply_theme(qapp, "Light")
        win = QtWidgets.QMainWindow()
        ui = Ui_MainWindow()
        ui.setupUi(win)
        win.show()
        qapp.processEvents()
        try:
            apply_theme(qapp, "Dark")
            qapp.processEvents()
            assert ui.centralwidget.palette().color(QtGui.QPalette.Window).name() == "#121212"
            assert ui.dataTable.palette().color(QtGui.QPalette.Base).name() == "#1e1e1e"
            # the white chart canvases are untouched by the re-polish
            assert ui.scrollArea_trend.styleSheet() == "background-color: white"
        finally:
            apply_theme(qapp, "Light")
            qapp.processEvents()
            win.deleteLater()
        standard = qapp.style().standardPalette()
        assert ui.centralwidget.palette().color(QtGui.QPalette.Window) == standard.color(QtGui.QPalette.Window)


# ---------------------------------------------------------------------------
# Hardcoded light QSS cleanup: infoBox tabs, merge dialog, exporter buttons
# ---------------------------------------------------------------------------


class TestInfoBoxDarkCleanup:
    def test_toolbox_style_has_no_hardcoded_light_gray(self, qapp):
        from deps.theme import style_toolbox

        box = QtWidgets.QToolBox()
        style_toolbox(box)
        qss = box.styleSheet()
        assert "#BEBDBF" not in qss.upper()
        assert "#009DEB" in qss.upper()
        assert "palette(button)" in qss
        assert "palette(button-text)" in qss

    def test_main_window_styles_the_info_box(self):
        source = (ROOT / "STDF-Viewer.py").read_text(encoding="utf-8")
        assert "style_toolbox(self.ui.infoBox)" in source


class TestMergeDialogDarkCleanup:
    def test_merge_dialog_qss_has_no_hardcoded_light_gray(self, qapp):
        from deps.uic_stdMerge import MergePanel

        dlg = MergePanel(None)
        try:
            qss = dlg.styleSheet()
            assert "#BEBDBF" not in qss.upper()
            assert "#009DEB" in qss.upper()
            assert "palette(button)" in qss
            assert "palette(button-text)" in qss
        finally:
            dlg.deleteLater()


class TestExporterButtonsDarkCleanup:
    def _exporter(self, qapp):
        from deps.uic_stdExporter import stdfExporter

        parent = QtWidgets.QWidget()
        parent.data_interface = None
        return parent, stdfExporter(parent)

    def test_navigation_buttons_use_palette_roles(self, qapp):
        parent, exporter = self._exporter(qapp)
        try:
            for btn in (exporter.exportUI.previousBtn, exporter.exportUI.nextBtn):
                qss = btn.styleSheet()
                assert "rgb(120, 120, 120)" not in qss
                assert "palette(button)" in qss
                assert "palette(button-text)" in qss
        finally:
            exporter.deleteLater()
            parent.deleteLater()

    def test_next_button_returns_to_palette_aware_style(self, qapp):
        from deps.uic_stdExporter import ReportSelection

        parent, exporter = self._exporter(qapp)
        try:
            exporter.getSelectedContents = lambda: [ReportSelection.Trend]
            exporter.exportUI.stackedWidget.setCurrentIndex(0)
            exporter.changeBtnStyle()
            assert "palette(button)" in exporter.exportUI.nextBtn.styleSheet()
            # the green Confirm action is an intentional accent and stays
            exporter.getSelectedContents = lambda: [ReportSelection.FileInfo]
            exporter.changeBtnStyle()
            assert "rgb(0, 120, 0)" in exporter.exportUI.nextBtn.styleSheet()
        finally:
            exporter.deleteLater()
            parent.deleteLater()


# ---------------------------------------------------------------------------
# Changelog
# ---------------------------------------------------------------------------


class TestChangelog:
    def test_unreleased_records_the_theme_selection(self):
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        unreleased = changelog.split("## [0.0.1]")[0]
        assert "theme" in unreleased.lower()
        assert "Light" in unreleased and "Dark" in unreleased and "Auto" in unreleased
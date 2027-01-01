"""Tests for issue #22 — light/dark theme selection.

Covers the theme module (`deps/theme.py`): the Material dark palette,
apply/restore, the per-platform Auto resolution, the saved-theme helper and
the chart-background invariance. Later tasks append the config field, the
Settings combo, the startup wiring, the frame cleanup and the changelog.

Spec: docs/superpowers/specs/2026-12-17-theme-selection-design.md
"""

import os
import re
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
    DARK_TOOLTIP_BASE,
    DARK_TOOLTIP_TEXT,
    DARK_WINDOW,
    HIGHLIGHT,
    LIGHT_BASE,
    LIGHT_BUTTON,
    LIGHT_TEXT,
    LIGHT_TOOLTIP_BASE,
    LIGHT_TOOLTIP_TEXT,
    LIGHT_WINDOW,
    THEME_MODES,
    apply_saved_theme,
    apply_theme,
    build_app_stylesheet,
    build_dark_palette,
    build_light_palette,
    resolve_system_mode,
    style_main_window,
)


@pytest.fixture()
def qapp():
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    return app


@pytest.fixture(autouse=True)
def _restore_app_theme():
    """Leave no app stylesheet/palette behind for the other test modules."""
    yield
    app = QtWidgets.QApplication.instance()
    if app is not None:
        app.setStyleSheet("")
        app.setPalette(app.style().standardPalette())


def _linear(channel: int) -> float:
    value = channel / 255.0
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4


def _contrast(a: QtGui.QColor, b: QtGui.QColor) -> float:
    la = 0.2126 * _linear(a.red()) + 0.7152 * _linear(a.green()) + 0.0722 * _linear(a.blue())
    lb = 0.2126 * _linear(b.red()) + 0.7152 * _linear(b.green()) + 0.0722 * _linear(b.blue())
    lighter, darker = max(la, lb), min(la, lb)
    return (lighter + 0.05) / (darker + 0.05)


# ---------------------------------------------------------------------------
# Palette
# ---------------------------------------------------------------------------


class TestDarkPalette:
    def test_modern_dark_colors(self, qapp):
        p = build_dark_palette()
        assert p.color(QtGui.QPalette.Window).name() == "#11151b"
        assert p.color(QtGui.QPalette.Base).name() == "#1a2029"
        assert p.color(QtGui.QPalette.Button).name() == "#232b36"
        assert p.color(QtGui.QPalette.WindowText).name() == "#e7ecf3"
        assert p.color(QtGui.QPalette.Text).name() == "#e7ecf3"
        assert p.color(QtGui.QPalette.Highlight).name() == "#0077b6"
        assert p.color(QtGui.QPalette.HighlightedText).name() == "#ffffff"
        assert p.color(QtGui.QPalette.Disabled, QtGui.QPalette.WindowText).name() == "#7c8797"
        assert p.color(QtGui.QPalette.PlaceholderText).name() == "#8a94a6"

    def test_constants_match_the_theme(self):
        assert THEME_MODES == ("Light", "Dark", "Auto")
        assert DARK_WINDOW == "#11151B"
        assert DARK_BASE == "#1A2029"
        assert DARK_BUTTON == "#232B36"
        assert DARK_TEXT == "#E7ECF3"
        assert DARK_DISABLED == "#7C8797"
        assert ACCENT == "#009DEB"
        assert HIGHLIGHT == "#0077B6"
        assert LIGHT_TOOLTIP_BASE == "#1F2937"
        assert LIGHT_TOOLTIP_TEXT == "#F8FAFC"
        assert DARK_TOOLTIP_BASE == "#232B36"
        assert DARK_TOOLTIP_TEXT == "#E7ECF3"

    def test_bevel_roles_are_not_light_theme_leftovers(self, qapp):
        # the default QPalette() keeps the style's light Mid/Light/Shadow
        # roles, which draw glaring white outlines around dark widgets
        p = build_dark_palette()
        for role in (QtGui.QPalette.Mid, QtGui.QPalette.Midlight,
                     QtGui.QPalette.Dark, QtGui.QPalette.Light,
                     QtGui.QPalette.Shadow):
            assert p.color(role).lightness() < 128


class TestLightPalette:
    def test_modern_light_colors(self, qapp):
        p = build_light_palette()
        assert p.color(QtGui.QPalette.Window).name() == LIGHT_WINDOW.lower()
        assert p.color(QtGui.QPalette.Base).name() == LIGHT_BASE.lower()
        assert p.color(QtGui.QPalette.Button).name() == LIGHT_BUTTON.lower()
        assert p.color(QtGui.QPalette.WindowText).name() == LIGHT_TEXT.lower()
        assert p.color(QtGui.QPalette.Text).name() == LIGHT_TEXT.lower()
        assert p.color(QtGui.QPalette.Highlight).name() == HIGHLIGHT.lower()
        assert p.color(QtGui.QPalette.HighlightedText).name() == "#ffffff"
        assert p.color(QtGui.QPalette.ToolTipBase).name() == "#1f2937"
        assert p.color(QtGui.QPalette.ToolTipText).name() == "#f8fafc"
        assert p.color(QtGui.QPalette.PlaceholderText).name() == "#7c8797"

    def test_constants_match_the_theme(self):
        assert LIGHT_WINDOW == "#F3F5F9"
        assert LIGHT_BASE == "#FFFFFF"
        assert LIGHT_BUTTON == "#FFFFFF"
        assert LIGHT_TEXT == "#1B2430"


class TestPaletteReadability:
    @pytest.mark.parametrize(
        "builder", [build_light_palette, build_dark_palette], ids=["light", "dark"])
    def test_text_pairs_meet_wcag_aa_contrast(self, qapp, builder):
        p = builder()
        pairs = [
            (QtGui.QPalette.Text, QtGui.QPalette.Base),
            (QtGui.QPalette.WindowText, QtGui.QPalette.Window),
            (QtGui.QPalette.ButtonText, QtGui.QPalette.Button),
            (QtGui.QPalette.HighlightedText, QtGui.QPalette.Highlight),
            (QtGui.QPalette.ToolTipText, QtGui.QPalette.ToolTipBase),
        ]
        for fg_role, bg_role in pairs:
            ratio = _contrast(p.color(fg_role), p.color(bg_role))
            assert ratio >= 4.5, (fg_role, bg_role, round(ratio, 2))

    @pytest.mark.parametrize(
        "builder", [build_light_palette, build_dark_palette], ids=["light", "dark"])
    def test_borders_are_distinguishable_from_surfaces(self, qapp, builder):
        p = builder()
        assert _contrast(p.color(QtGui.QPalette.Mid), p.color(QtGui.QPalette.Base)) >= 1.4
        assert _contrast(p.color(QtGui.QPalette.Midlight), p.color(QtGui.QPalette.Button)) >= 1.05


# ---------------------------------------------------------------------------
# apply_theme
# ---------------------------------------------------------------------------


class TestApplyTheme:
    def test_dark_applies_dark_palette(self, qapp):
        apply_theme(qapp, "Dark")
        assert qapp.palette().color(QtGui.QPalette.Window).name() == "#11151b"
        apply_theme(qapp, "Light")  # restore for the tests that follow

    def test_light_applies_light_palette(self, qapp):
        apply_theme(qapp, "Dark")
        apply_theme(qapp, "Light")
        assert qapp.palette().color(QtGui.QPalette.Window).name() == "#f3f5f9"
        assert qapp.palette().color(QtGui.QPalette.Base).name() == "#ffffff"
        assert qapp.palette().color(QtGui.QPalette.Text).name() == "#1b2430"

    def test_unknown_mode_restores_light(self, qapp):
        apply_theme(qapp, "Dark")
        apply_theme(qapp, "Neon")
        assert qapp.palette().color(QtGui.QPalette.Window).name() == "#f3f5f9"

    def test_dark_installs_a_modern_app_stylesheet(self, qapp):
        apply_theme(qapp, "Dark")
        qss = qapp.styleSheet()
        for selector in (
            "QPushButton", "QLineEdit", "QComboBox", "QTableView",
            "QListView", "QHeaderView::section", "QTabBar::tab",
            "QTabWidget::pane", "QToolBox::tab", "QGroupBox", "QToolBar",
            "QMenu", "QScrollBar:vertical", "QStatusBar", "QToolTip",
        ):
            assert selector in qss
        assert "palette(highlight)" in qss
        assert "palette(button)" in qss
        assert "border-radius: 6px" in qss
        assert "QTabBar::tab:selected" in qss
        assert "QToolBox::tab:selected" in qss

    def test_build_app_stylesheet_is_palette_driven(self, qapp):
        qss = build_app_stylesheet()
        assert "#BEBDBF" not in qss.upper()
        assert "palette(window)" in qss
        assert "palette(base)" in qss
        assert "palette(midlight)" in qss

    def test_stylesheet_restyles_a_plain_widget_on_live_switch(self, qapp):
        # a widget with NO widget-level stylesheet must follow the app
        # stylesheet when the palette switches Light -> Dark
        button = QtWidgets.QPushButton("Sample")
        button.resize(140, 36)
        button.show()
        qapp.processEvents()
        try:
            apply_theme(qapp, "Light")
            qapp.processEvents()
            light = button.grab().toImage().pixelColor(10, button.height() // 2)
            apply_theme(qapp, "Dark")
            qapp.processEvents()
            dark = button.grab().toImage().pixelColor(10, button.height() // 2)
            assert light.lightness() > 200
            assert dark.lightness() < 90
        finally:
            button.deleteLater()


# ---------------------------------------------------------------------------
# Tooltip colors on Qt 5 stylesheets (user report 2026-12-23)
# ---------------------------------------------------------------------------


_TOOLTIP_PROBE_CORNERS = ((5, 5), (74, 5), (5, 34), (74, 34))


def _tooltip_rule(qss: str) -> str:
    """The QToolTip rule carried by an emitted app stylesheet."""
    match = re.search(r"QToolTip\s*\{[^}]*\}", qss)
    assert match is not None, "the emitted stylesheet must carry a QToolTip rule"
    return match.group(0)


def _probe_tooltip_base(qapp, mode: str) -> QtGui.QColor:
    """Render the emitted QToolTip rule on an 80x40 offscreen QLabel probe.

    The rule is re-targeted to the probe surface (selector swap) so its
    declarations render on a grabbable label; corner pixels sample the box
    fill — center sampling hits text glyphs. The declarations resolve
    through the same stylesheet palette() path a real tooltip uses.
    """
    apply_theme(qapp, mode)
    rule = _tooltip_rule(build_app_stylesheet(mode))
    label = QtWidgets.QLabel("Sample tooltip")
    label.setStyleSheet(rule.replace("QToolTip", "QLabel"))
    label.resize(80, 40)
    label.show()
    qapp.processEvents()
    try:
        image = label.grab().toImage()
        corners = [image.pixelColor(x, y) for x, y in _TOOLTIP_PROBE_CORNERS]
    finally:
        label.deleteLater()
    for corner in corners[1:]:
        assert corner == corners[0], f"tooltip fill is not uniform: {corners}"
    return corners[0]


class TestTooltipStylesheetColors:
    """Qt 5.15's stylesheet engine does not support the
    palette(tool-tip-base)/palette(tool-tip-text) roles: both silently
    resolve to palette(window), which painted near-white text on a
    near-white box in every tooltip. The emitted rule must carry the active
    theme's literal tooltip colors (the light theme deliberately uses a
    dark tooltip)."""

    @pytest.mark.parametrize(
        "mode, base, text",
        [("Light", LIGHT_TOOLTIP_BASE, LIGHT_TOOLTIP_TEXT),
         ("Dark", DARK_TOOLTIP_BASE, DARK_TOOLTIP_TEXT)],
        ids=["light", "dark"])
    def test_emitted_qss_carries_the_literal_theme_tooltip_colors(self, mode, base, text):
        qss = build_app_stylesheet(mode)
        assert "tool-tip-" not in qss  # the unsupported roles must not return
        rule = _tooltip_rule(qss)
        assert base in rule
        assert text in rule

    @pytest.mark.parametrize(
        "mode, base",
        [("Light", LIGHT_TOOLTIP_BASE), ("Dark", DARK_TOOLTIP_BASE)],
        ids=["light", "dark"])
    def test_tooltip_rule_renders_the_theme_tooltip_base(self, qapp, mode, base):
        corner = _probe_tooltip_base(qapp, mode)
        assert corner.name() == QtGui.QColor(base).name()
        # the reported failure mode: both roles leaked palette(window)
        assert corner != qapp.palette().color(QtGui.QPalette.Window)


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
        assert qapp.palette().color(QtGui.QPalette.Window).name() == "#11151b"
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
        assert qapp.palette().color(QtGui.QPalette.Window).name() == "#11151b"
        apply_theme(qapp, "Light")  # restore

    def test_light_keeps_light(self, qapp, monkeypatch):
        import deps.theme as theme_mod

        monkeypatch.setattr(
            theme_mod, "getSetting",
            lambda: types.SimpleNamespace(gen=types.SimpleNamespace(theme="Light")),
        )
        monkeypatch.setattr(
            theme_mod, "resolve_system_mode",
            lambda: (_ for _ in ()).throw(AssertionError("must not resolve")),
        )
        apply_saved_theme(qapp)
        assert qapp.palette().color(QtGui.QPalette.Window).name() == "#f3f5f9"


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
        from deps.ui.dialogs.uic_stdSettings import stdfSettings

        return stdfSettings()

    def test_combo_offers_the_three_modes(self, qapp):
        dlg = self._dialog(qapp)
        combo = dlg.settingsUI.themeComboBox
        assert [combo.itemText(i) for i in range(combo.count())] == ["Light", "Dark", "Auto"]

    def test_init_populates_from_saved_theme(self, qapp, monkeypatch):
        import deps.ui.dialogs.uic_stdSettings as mod

        saved = SettingParams()  # real model — initWithParentParams
        saved.gen.theme = "Dark"  # reads every gen/trend/histo field
        monkeypatch.setattr(mod, "getSetting", lambda: saved)
        dlg = self._dialog(qapp)
        dlg.initWithParentParams()
        assert dlg.settingsUI.themeComboBox.currentText() == "Dark"

    def test_get_user_settings_reads_the_combo(self, qapp, monkeypatch):
        import deps.ui.dialogs.uic_stdSettings as mod

        monkeypatch.setattr(mod, "getSetting", lambda: SettingParams())
        dlg = self._dialog(qapp)
        dlg.initWithParentParams()  # populate the widgets, as the real flow does
        dlg.settingsUI.themeComboBox.setCurrentIndex(2)  # Auto
        assert dlg.getUserSettings().gen.theme == "Auto"


class TestApplySettingsThemeHook:
    def test_theme_change_applies_immediately(self, qapp, monkeypatch):
        import deps.ui.dialogs.uic_stdSettings as mod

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
        import deps.ui.dialogs.uic_stdSettings as mod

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
        import pyqtgraph as pg

        import deps.ChartWidgets  # noqa: F401 — sets the global pg options on import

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
        fusion = source.index('app.setStyle("Fusion")')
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
        from deps.ui.dialogs.uic_stdSettings import stdfSettings

        dlg = stdfSettings()
        qss = dlg.settingsUI.frame.styleSheet()
        assert "#BEBDBF" not in qss
        assert "palette(highlight)" in qss  # the checked/pressed accent is themed
        assert "palette(midlight)" in qss   # hover state
        assert "palette(button-text)" in qss

    def test_precision_slider_uses_palette_roles(self, qapp):
        from deps.ui.dialogs.uic_stdSettings import stdfSettings

        dlg = stdfSettings()
        qss = dlg.settingsUI.precisionSlider.styleSheet()
        assert "rgb(173, 173, 173)" not in qss
        assert "palette(mid)" in qss
        assert "palette(button)" in qss

    def test_settings_action_buttons_use_modern_styles(self, qapp):
        from deps.ui.dialogs.uic_stdSettings import stdfSettings

        dlg = stdfSettings()
        cancel = dlg.settingsUI.Cancel.styleSheet()
        confirm = dlg.settingsUI.Confirm.styleSheet()
        assert "rgb(120, 120, 120)" not in cancel
        assert "palette(button)" in cancel
        assert "#1F883D" in confirm  # modern accessible green accent
        assert "border-radius: 6px" in confirm


# ---------------------------------------------------------------------------
# Live switching must restyle the already-built main window (issue #22)
# ---------------------------------------------------------------------------


class TestRuntimeThemeSwitch:
    def test_existing_main_window_follows_the_theme(self, qapp):
        # the generated MainWindow carries a root stylesheet (scrollbars,
        # list item height); QApplication.setPalette alone does not reach
        # widgets polished by that stylesheet, which produced the patchwork
        # Light/Dark screen after a Settings theme switch
        from deps.ui.forms.stdfViewer_MainWindows import Ui_MainWindow

        apply_theme(qapp, "Light")
        win = QtWidgets.QMainWindow()
        ui = Ui_MainWindow()
        ui.setupUi(win)
        win.show()
        qapp.processEvents()
        try:
            apply_theme(qapp, "Dark")
            qapp.processEvents()
            assert ui.centralwidget.palette().color(QtGui.QPalette.Window).name() == "#11151b"
            assert ui.dataTable.palette().color(QtGui.QPalette.Base).name() == "#1a2029"
            # the white chart canvases are untouched by the re-polish
            assert ui.scrollArea_trend.styleSheet() == "background-color: white"
        finally:
            apply_theme(qapp, "Light")
            qapp.processEvents()
            win.deleteLater()
        assert ui.centralwidget.palette().color(QtGui.QPalette.Window).name() == "#f3f5f9"

    def test_main_window_applies_modern_scrollbars_and_row_height(self, qapp):

        win = QtWidgets.QMainWindow()
        win.setStyleSheet("QListView::item { height: 20px; }")
        style_main_window(win)
        qss = win.styleSheet()
        assert "height: 24px" in qss
        assert "QScrollBar:vertical" in qss
        assert "palette(mid)" in qss
        assert "border-radius: 5px" in qss

    def test_main_window_source_styles_tabs_and_window(self):
        source = (ROOT / "STDF-Viewer.py").read_text(encoding="utf-8")
        assert "style_main_window(self)" in source
        # issue #69 removed the inner site_head_selection tab widget, so only
        # the main tabControl is rounded at runtime now
        assert source.count("setTabShape(QtWidgets.QTabWidget.Rounded)") >= 1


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
        assert "palette(button)" in qss
        assert "palette(button-text)" in qss
        assert "palette(highlight)" in qss
        assert "palette(highlighted-text)" in qss
        assert "palette(midlight)" in qss
        assert "border-radius: 6px" in qss

    def test_main_window_styles_the_info_box(self):
        source = (ROOT / "STDF-Viewer.py").read_text(encoding="utf-8")
        assert "style_toolbox(self.ui.infoBox)" in source


class TestMergeDialogDarkCleanup:
    def test_merge_dialog_qss_has_no_hardcoded_light_gray(self, qapp):
        from deps.ui.dialogs.uic_stdMerge import MergePanel

        dlg = MergePanel(None)
        try:
            qss = dlg.styleSheet()
            assert "#BEBDBF" not in qss.upper()
            assert "palette(button)" in qss
            assert "palette(highlight)" in qss
            assert "border-radius: 6px" in qss
            # confirm/cancel carry their own generated stylesheets; the fork
            # overrides them with the modern primary/neutral palette styles
            assert "#1F883D" in dlg.mergeUI.confirm.styleSheet()
            assert "palette(button)" in dlg.mergeUI.cancel.styleSheet()
        finally:
            dlg.deleteLater()


class TestExporterButtonsDarkCleanup:
    """issue #102: the wizard's Previous/Next are gone — the single page
    keeps the #22 contract with a primary Confirm and a neutral Cancel."""

    def _exporter(self, qapp):
        from deps.ui.dialogs.uic_stdExporter import stdfExporter

        parent = QtWidgets.QWidget()
        parent.data_interface = None
        return parent, stdfExporter(parent)

    def test_confirm_uses_the_green_accent(self, qapp):
        parent, exporter = self._exporter(qapp)
        try:
            qss = exporter.exportUI.confirmBtn.styleSheet()
            assert "#1F883D" in qss
            assert "border-radius: 6px" in qss
        finally:
            exporter.deleteLater()
            parent.deleteLater()

    def test_cancel_uses_palette_roles(self, qapp):
        parent, exporter = self._exporter(qapp)
        try:
            qss = exporter.exportUI.cancelBtn.styleSheet()
            assert "rgb(120, 120, 120)" not in qss
            assert "palette(button)" in qss
            assert "palette(button-text)" in qss
            assert "palette(midlight)" in qss  # hover
            assert "border-radius: 6px" in qss
        finally:
            exporter.deleteLater()
            parent.deleteLater()

    def test_live_theme_switch_restyles_dialog_and_wafer_pills(self, qapp):
        """The dialog stylesheet and the pills' own stylesheets both carry
        theme-token literals, so a live switch must re-resolve both."""
        from deps.SharedSrc import getSetting
        from deps.dut_supersede import ResultMode, SupersedeMode
        from deps.theme import EXPORT_SURFACES
        from deps.ui.dialogs.uic_stdExporter import stdfExporter

        parent = QtWidgets.QWidget()
        parent.data_interface = None
        for name, value in (
            ("getCheckedFiles", lambda: [0]),
            ("getCheckedSites", lambda: [-1]),
            ("getCheckedHeads", lambda: [0]),
            ("getCheckedTemperatures", lambda: None),
            ("getSupersedeMode", lambda: SupersedeMode.DEFAULT),
            ("getResultMode", lambda: ResultMode.ALL),
            ("isExcludeAborted", lambda: False),
            ("isMatchWaferXY", lambda: False),
        ):
            setattr(parent, name, value)
        old_theme = getSetting().gen.theme
        try:
            getSetting().gen.theme = "Dark"
            apply_theme(qapp, "Dark")
            exporter = stdfExporter(parent)
            exporter.refreshUI(["1000\t0\tX"], ["-\tSTACK"])
            pill = next(iter(exporter.waferChipDict().values()))
            assert EXPORT_SURFACES["Dark"]["card"] in exporter.styleSheet()
            assert EXPORT_SURFACES["Dark"]["pill"] in pill.styleSheet()

            getSetting().gen.theme = "Light"
            apply_theme(qapp, "Light")
            assert EXPORT_SURFACES["Light"]["card"] in exporter.styleSheet()
            assert EXPORT_SURFACES["Light"]["pill"] in pill.styleSheet()
            exporter.deleteLater()
        finally:
            getSetting().gen.theme = old_theme
            parent.deleteLater()


class TestDialogButtonsModernStyles:
    def test_converter_buttons_use_modern_styles(self, qapp):
        from deps.ui.dialogs.uic_stdConverter import StdfConverter

        dlg = StdfConverter(None)
        try:
            assert "#1F883D" in dlg.convertUI.start.styleSheet()
            assert "palette(button)" in dlg.convertUI.cancel.styleSheet()
            assert "rgb(120, 120, 120)" not in dlg.convertUI.cancel.styleSheet()
        finally:
            dlg.deleteLater()

    def test_dut_data_buttons_use_modern_styles(self, qapp):
        from deps.ui.dialogs.uic_stdDutData import DutDataDisplayer

        parent = QtWidgets.QWidget()
        dlg = DutDataDisplayer(parent)
        try:
            assert "palette(button)" in dlg.UI.close.styleSheet()
            assert "rgb(120, 120, 120)" not in dlg.UI.close.styleSheet()
        finally:
            dlg.deleteLater()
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


# ---------------------------------------------------------------------------
# Interaction colors and chart pens read theme tokens (issue #52)
# ---------------------------------------------------------------------------


class TestInteractionColorTokens:
    def test_selection_tint_is_derived_from_the_accent(self):
        from deps.theme import PICK_HIGHLIGHT, PICK_SELECTION, SELECTION_TINT

        assert SELECTION_TINT == ACCENT
        assert PICK_SELECTION == "#CC0000"
        assert PICK_HIGHLIGHT == "#111111"

    def test_table_list_delegate_mixes_toward_the_selection_tint(self, qapp):
        from deps.customizedQtClass import StyleDelegateForTable_List
        from deps.theme import SELECTION_TINT

        delegate = StyleDelegateForTable_List(QtWidgets.QWidget())
        assert delegate.highlightColor.name() == QtGui.QColor(SELECTION_TINT).name()
        # the old, unthemed blue must be gone
        assert delegate.highlightColor.name() != "#0096ff"


class TestChartColorTokens:
    def test_chart_pen_tokens_cover_the_semantic_lines(self):
        from deps.theme import CHART_PENS

        assert CHART_PENS == {
            "mean": {"color": "orange", "width": 1},
            "median": {"color": "k", "width": 1},
            "low_limit": {"color": "#0000ff", "width": 3.5},
            "high_limit": {"color": "#ff0000", "width": 3.5},
            "low_spec": {"color": "#000080", "width": 3.5},
            "high_spec": {"color": "#8b0000", "width": 3.5},
        }

    def test_trend_chart_pens_read_the_tokens(self, qapp):
        from deps.ChartWidgets import TrendChart
        from deps.theme import CHART_PENS

        chart = TrendChart()
        try:
            for attr, token in (
                ("meanPen", "mean"),
                ("medianPen", "median"),
                ("lolimitPen", "low_limit"),
                ("hilimitPen", "high_limit"),
                ("lospecPen", "low_spec"),
                ("hispecPen", "high_spec"),
            ):
                pen = getattr(chart, attr)
                spec = CHART_PENS[token]
                assert pen.color().name() == QtGui.QColor(spec["color"]).name()
                assert pen.widthF() == spec["width"]
        finally:
            chart.deleteLater()


class TestPickModeColorTokens:
    def test_trend_points_use_the_pick_tokens(self, qapp):
        from deps.ChartWidgets import TrendViewBox
        from deps.theme import PICK_HIGHLIGHT, PICK_SELECTION

        box = TrendViewBox()
        assert box.hlpoints.opts["brush"].color().name() == QtGui.QColor(PICK_HIGHLIGHT).name()
        assert box.slpoints.opts["brush"].color().name() == QtGui.QColor(PICK_SELECTION).name()

    def test_wafer_points_use_the_pick_tokens(self, qapp):
        from deps.ChartWidgets import WaferViewBox
        from deps.theme import PICK_HIGHLIGHT, PICK_SELECTION

        box = WaferViewBox()
        assert box.hlpoints.opts["brush"].color().name() == QtGui.QColor(PICK_HIGHLIGHT).name()
        assert box.slpoints.opts["brush"].color().name() == QtGui.QColor(PICK_SELECTION).name()

    def test_bar_overlays_use_the_pick_tokens(self, qapp):
        from deps.ChartWidgets import SVBarViewBox
        from deps.theme import PICK_HIGHLIGHT, PICK_SELECTION

        box = SVBarViewBox()
        assert box.hlbars.opts["pen"] == PICK_HIGHLIGHT
        assert box.hlbars.opts["brush"] == PICK_HIGHLIGHT
        assert box.slbars.opts["pen"] == {"color": PICK_SELECTION, "width": 5}


class TestStatsTableQSS:
    """issue #70: the dataTable-scoped rules (transparent zebra, hairline
    grid, small muted uppercase-ready header, toolbar strip) exist in BOTH
    themes while the global header rule stays untouched for every other
    table."""

    @pytest.mark.parametrize("mode", ["Dark", "Light"])
    def test_scoped_rules_present_both_modes(self, mode):
        qss = build_app_stylesheet(mode)
        assert "QTableView#dataTable { alternate-background-color: transparent;" in qss
        # user ruling round 3: the CONTAINER loses its frame — the table keeps
        # its own global QTableView border + radius as the single frame
        assert "QGroupBox#groupBox_stats { border: none;" in qss
        assert "QTableView#dataTable { border: none;" not in qss
        assert "QTableView#dataTable QHeaderView::section {" in qss
        assert (
            "QWidget#stats_rail { background-color: palette(button);"
            " border: 1px solid palette(mid); border-radius: 8px; }" in qss
        )
        assert (
            "QLabel#stats_rail_count { color: palette(text);"
            " background-color: palette(button); border: 1px solid palette(mid);"
            " border-radius: 8px; }" in qss
        )
        assert "QWidget#stats_rail QToolButton {" in qss

    def test_global_header_rule_unchanged(self):
        qss = build_app_stylesheet("Dark")
        # the global section rule keeps its original look (other tables)
        assert (
            "QHeaderView::section { background-color: palette(button);"
            " color: palette(text); border: none;"
            " border-right: 1px solid palette(mid); border-bottom: 1px solid palette(mid);"
            " padding: 5px 8px; }"
        ) in qss

    def test_stats_header_contrast_and_toolbar_density(self):
        """User ruling: the stats header text is NOT muted grey — it carries
        palette(text) at semibold; the toolbar strip is tighter."""
        qss = build_app_stylesheet("Dark")
        assert "QTableView#dataTable QHeaderView::section {"
        assert 'font-size: 11px; color: palette(text); font-weight: 600;' in qss
        assert (
            "QLabel#stats_rail_count { color: palette(text);"
            " background-color: palette(button); border: 1px solid palette(mid);"
            " border-radius: 8px; }" in qss
        )
        assert "QWidget#stats_rail QToolButton { background: transparent;" in qss

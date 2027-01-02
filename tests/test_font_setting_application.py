"""The Settings font choice must reach EVERY widget — the list views included.

``MyWindow.changeLanguage`` propagates ``gen.font`` app-wide, but the
historical pass skipped ``QListView`` widgets (a 2021 artifact from when the
font followed the *language* and the lists carried a hard-coded designer
font). That left the four selection lists — the Filters-panel ``TestList`` /
``WaferList`` and both Export-dialog test lists (``_StretchyListView``
subclasses) — on the old family after a Settings change, and the Export
dialog's form-level ``setFont`` only ran once at construction (the dialog is
created a single time in ``MyWindow.__init__`` and re-shown).

The fix routes the pass through ``_apply_app_font``, which exempts nothing.
These tests pin the propagation on real widgets, the ``changeLanguage``
wiring, and the Settings-dialog trigger (a font-only change calls
``changeLanguage``).
"""

import os
import types
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5 import QtGui, QtWidgets

from deps.SharedSrc import SettingParams, tab
from deps.ui.forms.stdfViewer_MainWindows import Ui_MainWindow
from deps.ui.forms.stdfViewer_exportUI import Ui_exportUI

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def qapp():
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    return app


class _ParentStub:
    """The window-side hooks ``applySettings`` calls, per the
    test_display_settings.py pattern — every method is a call counter."""

    def __init__(self, current_tab: int):
        self.ui = types.SimpleNamespace(
            tabControl=types.SimpleNamespace(currentIndex=lambda: current_tab)
        )
        self.calls = {
            "updateTabContent": 0,
            "updateStatTableContent": 0,
            "refreshTestList": 0,
            "clearTestItemBG": 0,
            "changeLanguage": 0,
            "onPartIdTempRegexChanged": 0,
        }

    def updateTabContent(self):
        self.calls["updateTabContent"] += 1

    def updateStatTableContent(self):
        self.calls["updateStatTableContent"] += 1

    def refreshTestList(self):
        self.calls["refreshTestList"] += 1

    def clearTestItemBG(self):
        self.calls["clearTestItemBG"] += 1

    def changeLanguage(self):
        self.calls["changeLanguage"] += 1

    def onPartIdTempRegexChanged(self):
        self.calls["onPartIdTempRegexChanged"] += 1


class TestApplyAppFontReachesEveryWidget:
    def test_all_four_selection_lists_take_the_chosen_font(
        self, main_window_module, qapp
    ):
        win = QtWidgets.QMainWindow()
        ui = Ui_MainWindow()
        ui.setupUi(win)
        # the Export dialog's form on a HIDDEN host — production creates the
        # dialog once in __init__ and re-shows it, so its lists must follow
        # the setting while the dialog is never shown
        dlg = QtWidgets.QWidget()
        export_ui = Ui_exportUI()
        export_ui.setupUi(dlg)
        toolbar_action = QtWidgets.QAction("font probe", win)
        ui.toolBar.addAction(toolbar_action)
        try:
            holder = SimpleNamespace(ui=ui)
            main_window_module.MyWindow._apply_app_font(
                holder, QtGui.QFont("Roboto")
            )
            # premise: these are exactly the widget classes the historical
            # QListView skip used to exempt
            lists = (
                ui.TestList,
                ui.WaferList,
                export_ui.TestList,
                export_ui.ExportTestList,
            )
            for view in lists:
                assert isinstance(view, QtWidgets.QListView)
                assert view.font().family() == "Roboto"
            # the hidden Export-dialog host really was hidden when updated
            assert not dlg.isVisible()
            # the app default and the toolbar actions follow too (the
            # pre-existing half of the contract, now in the helper)
            assert qapp.font().family() == "Roboto"
            assert toolbar_action.font().family() == "Roboto"
        finally:
            dlg.deleteLater()
            win.deleteLater()

    def test_a_later_choice_overrides_the_previous_one(
        self, main_window_module, qapp
    ):
        win = QtWidgets.QMainWindow()
        ui = Ui_MainWindow()
        ui.setupUi(win)
        try:
            holder = SimpleNamespace(ui=ui)
            main_window_module.MyWindow._apply_app_font(
                holder, QtGui.QFont("Roboto")
            )
            main_window_module.MyWindow._apply_app_font(
                holder, QtGui.QFont("Open Sans")
            )
            assert ui.TestList.font().family() == "Open Sans"
            assert ui.WaferList.font().family() == "Open Sans"
        finally:
            win.deleteLater()


class TestChangeLanguageWiring:
    def test_change_language_routes_the_font_through_the_helper(self):
        source = (ROOT / "STDF-Viewer.py").read_text(encoding="utf-8")
        lang_body = source.split("def changeLanguage(self):", 1)[1].split(
            "def openNewFile", 1
        )[0]
        assert "self._apply_app_font(newfont)" in lang_body
        # the 2021 QListView skip expression must not come back into the body
        assert "isinstance(w, QtWidgets.QListView)" not in lang_body


class TestSettingsFontChangeTrigger:
    """The Settings dialog half of the chain: ``applySettings`` must call
    ``changeLanguage`` when the font combo is the ONLY thing that changed
    (and must not when nothing changed)."""

    def _prepare(self, monkeypatch, qapp):
        import deps.ui.dialogs.uic_stdSettings as mod

        # the test process never runs loadFonts(); pin a two-entry list so
        # the combo is deterministic across platforms
        monkeypatch.setattr(
            mod, "getLoadedFontNames", lambda: ["JetBrains Mono", "Roboto"]
        )
        orig = SettingParams()
        monkeypatch.setattr(mod, "getSetting", lambda: orig)
        dlg = mod.stdfSettings()
        dlg.initWithParentParams()
        parent = _ParentStub(tab.Info)
        dlg.parent = parent
        return dlg, parent

    def test_font_change_calls_change_language(self, qapp, monkeypatch):
        dlg, parent = self._prepare(monkeypatch, qapp)
        try:
            assert dlg.settingsUI.fontComboBox.currentText() == "JetBrains Mono"
            dlg.settingsUI.fontComboBox.setCurrentText("Roboto")
            dlg.applySettings()
            assert parent.calls["changeLanguage"] == 1
        finally:
            dlg.deleteLater()

    def test_no_font_change_does_not_call_change_language(self, qapp, monkeypatch):
        dlg, parent = self._prepare(monkeypatch, qapp)
        try:
            dlg.applySettings()
            assert parent.calls["changeLanguage"] == 0
        finally:
            dlg.deleteLater()
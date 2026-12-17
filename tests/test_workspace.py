"""Tests for NG #1 — dockable sidebar and Test Statistics panels.

Spec: docs/superpowers/specs/2026-12-17-dockable-workspace-design.md
"""

import base64
import os
import tomllib
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
import tomlkit
from PyQt5 import QtCore, QtGui, QtTest, QtWidgets

import deps.workspace as workspace_mod
from deps.SharedSrc import SettingParams
from deps.ui.stdfViewer_MainWindows import Ui_MainWindow
from deps.workspace import (
    DEFAULT_SIDEBAR_WIDTH,
    DEFAULT_STATS_HEIGHT,
    FILTERS_SHORTCUT,
    RESET_LAYOUT_SHORTCUT,
    SELECTION_DOCK_OBJECT_NAME,
    STATS_DOCK_OBJECT_NAME,
    STATS_SHORTCUT,
    Workspace,
    decode_layout_state,
    encode_layout_state,
    install_workspace,
    restore_layout_state,
)


@pytest.fixture()
def qapp():
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    return app


def _native(sequence):
    return QtGui.QKeySequence(sequence).toString(QtGui.QKeySequence.NativeText)


def _make_window():
    window = QtWidgets.QMainWindow()
    ui = Ui_MainWindow()
    ui.setupUi(window)
    window.ui = ui
    return window, ui


@pytest.fixture()
def workspace_window(qapp):
    window, ui = _make_window()
    workspace = install_workspace(window)
    window.resize(1440, 847)
    window.show()
    qapp.processEvents()
    yield window, ui, workspace
    window.close()


class TestDocks:
    def test_wraps_sidebar_and_stats_and_keeps_widget_references(self, workspace_window):
        window, ui, workspace = workspace_window
        assert isinstance(workspace.selection_dock, QtWidgets.QDockWidget)
        assert workspace.selection_dock.objectName() == SELECTION_DOCK_OBJECT_NAME
        assert workspace.selection_dock.widget() is ui.Selection_splitter
        assert isinstance(workspace.stats_dock, QtWidgets.QDockWidget)
        assert workspace.stats_dock.objectName() == STATS_DOCK_OBJECT_NAME
        assert workspace.stats_dock.widget() is ui.groupBox_stats
        assert window.centralWidget() is ui.tabControl
        assert ui.tabControl.count() == 7
        assert ui.tabControl.currentIndex() == 0

    def test_stats_title_is_shown_once_on_the_dock(self, workspace_window):
        _, ui, workspace = workspace_window
        assert workspace.stats_dock.windowTitle() == "Test Statistics"
        assert ui.groupBox_stats.title() == ""

    def test_default_layout_and_features(self, workspace_window):
        window, _, workspace = workspace_window
        assert window.dockWidgetArea(workspace.selection_dock) == QtCore.Qt.LeftDockWidgetArea
        assert window.dockWidgetArea(workspace.stats_dock) == QtCore.Qt.BottomDockWidgetArea
        assert window.corner(QtCore.Qt.BottomLeftCorner) == QtCore.Qt.LeftDockWidgetArea
        for dock in (workspace.selection_dock, workspace.stats_dock):
            assert dock.features() & QtWidgets.QDockWidget.DockWidgetClosable
            assert dock.features() & QtWidgets.QDockWidget.DockWidgetMovable
            assert dock.features() & QtWidgets.QDockWidget.DockWidgetFloatable
            assert dock.allowedAreas() == QtCore.Qt.AllDockWidgetAreas
            assert dock.isVisible()
        assert 0 < workspace.selection_dock.width() <= window.width() // 2
        assert 0 < workspace.stats_dock.height() <= window.height() // 2


class TestViewMenu:
    def test_view_menu_actions_toggle_panels(self, workspace_window, qapp):
        window, _, workspace = workspace_window
        assert workspace.view_menu.title() == "View"
        assert workspace.view_button.parent() is window.ui.toolBar
        assert workspace.view_button.menu() is workspace.view_menu
        assert workspace.view_button.text() == "View"
        assert workspace.view_button.toolTip()
        assert workspace.view_menu.toolTipsVisible()
        assert not workspace.view_button.icon().isNull()
        assert "menu-indicator" in workspace.view_button.styleSheet()
        assert workspace.view_button.isVisible()
        assert workspace.selection_dock.windowTitle() == "Filters"
        assert workspace.selection_action.text() == "Filters"
        assert workspace.selection_action.isCheckable()
        assert workspace.stats_action.isCheckable()
        assert not workspace.reset_action.isCheckable()
        for action, shortcut in (
            (workspace.selection_action, FILTERS_SHORTCUT),
            (workspace.stats_action, STATS_SHORTCUT),
            (workspace.reset_action, RESET_LAYOUT_SHORTCUT),
        ):
            assert action.shortcut().toString() == shortcut
            assert not action.icon().isNull()
            assert _native(shortcut) in action.toolTip()
            assert action in window.actions()
        assert _native(FILTERS_SHORTCUT) in workspace.view_button.toolTip()
        assert _native(STATS_SHORTCUT) in workspace.view_button.toolTip()
        assert _native(RESET_LAYOUT_SHORTCUT) in workspace.view_button.toolTip()
        assert workspace.selection_action.isChecked()
        assert workspace.stats_action.isChecked()
        workspace.selection_action.trigger()
        qapp.processEvents()
        assert not workspace.selection_dock.isVisible()
        assert not workspace.selection_action.isChecked()
        workspace.selection_action.trigger()
        qapp.processEvents()
        assert workspace.selection_dock.isVisible()
        assert workspace.selection_action.isChecked()

    def test_shortcuts_toggle_and_reset_panels(self, workspace_window, qapp):
        window, _, workspace = workspace_window
        modifiers = QtCore.Qt.ControlModifier | QtCore.Qt.ShiftModifier
        QtTest.QTest.keyClick(window, QtCore.Qt.Key_F, modifiers)
        qapp.processEvents()
        assert not workspace.selection_dock.isVisible()
        QtTest.QTest.keyClick(window, QtCore.Qt.Key_T, modifiers)
        qapp.processEvents()
        assert not workspace.stats_dock.isVisible()
        QtTest.QTest.keyClick(window, QtCore.Qt.Key_R, modifiers)
        qapp.processEvents()
        assert workspace.selection_dock.isVisible()
        assert workspace.stats_dock.isVisible()

    def test_closing_dock_unchecks_action(self, workspace_window, qapp):
        window, _, workspace = workspace_window
        workspace.stats_dock.close()
        qapp.processEvents()
        assert not workspace.stats_action.isChecked()
        workspace.stats_action.trigger()
        qapp.processEvents()
        assert workspace.stats_dock.isVisible()
        assert workspace.stats_action.isChecked()

    def test_reset_layout_recovers_hidden_and_floating_panels(self, workspace_window, qapp):
        window, _, workspace = workspace_window
        workspace.selection_dock.hide()
        workspace.stats_dock.setFloating(True)
        workspace.stats_dock.move(5000, 5000)
        qapp.processEvents()
        workspace.reset_action.trigger()
        qapp.processEvents()
        assert not workspace.stats_dock.isFloating()
        assert window.dockWidgetArea(workspace.selection_dock) == QtCore.Qt.LeftDockWidgetArea
        assert window.dockWidgetArea(workspace.stats_dock) == QtCore.Qt.BottomDockWidgetArea
        assert workspace.selection_dock.isVisible()
        assert workspace.stats_dock.isVisible()
        assert workspace.selection_action.isChecked()
        assert workspace.stats_action.isChecked()

    def test_retranslate_updates_menu_and_dock_titles(self, workspace_window, monkeypatch):
        window, ui, workspace = workspace_window
        monkeypatch.setattr(window, "tr", lambda text: f"T:{text}")
        ui.groupBox_stats.setTitle("T:Test Statistics")
        workspace.retranslate()
        assert workspace.view_menu.title() == "T:View"
        assert workspace.view_button.text() == "T:View"
        assert "T:Show or hide panels" in workspace.view_button.toolTip()
        assert f"T:Filters: {_native(FILTERS_SHORTCUT)}" in workspace.view_button.toolTip()
        assert workspace.selection_dock.windowTitle() == "T:Filters"
        assert workspace.selection_action.text() == "T:Filters"
        assert workspace.stats_dock.windowTitle() == "T:Test Statistics"
        assert workspace.stats_action.text() == "T:Test Statistics"
        assert ui.groupBox_stats.title() == ""
        assert workspace.reset_action.text() == "T:Reset Layout"
        assert workspace.selection_action.toolTip() == (
            f"T:Show or hide the Filters panel ({_native(FILTERS_SHORTCUT)})"
        )
        assert workspace.stats_action.toolTip() == (
            f"T:Show or hide the Test Statistics panel ({_native(STATS_SHORTCUT)})"
        )
        assert workspace.reset_action.toolTip() == (
            f"T:Restore the default panel layout ({_native(RESET_LAYOUT_SHORTCUT)})"
        )
        workspace.retranslate()  # repeated call must not lose the title
        assert workspace.stats_dock.windowTitle() == "T:Test Statistics"
        assert ui.groupBox_stats.title() == ""


class TestWorkspaceConfig:
    def test_default_layout_state_is_empty(self):
        assert SettingParams().workspace.layout_state == ""

    def test_round_trip_through_toml(self, tmp_path):
        settings = SettingParams()
        settings.workspace.layout_state = "abc123"
        path = tmp_path / "config.toml"
        with open(path, "w", encoding="utf-8") as f:
            tomlkit.dump(settings.model_dump(by_alias=True), f)
        with open(path, "rb") as f:
            reloaded = SettingParams.model_validate(tomllib.load(f))
        assert reloaded.workspace.layout_state == "abc123"
        assert "Workspace" in path.read_text(encoding="utf-8")

    def test_old_config_without_workspace_uses_default(self):
        reloaded = SettingParams.model_validate({"General": {"Language": "English"}})
        assert reloaded.workspace.layout_state == ""

    def test_invalid_layout_state_falls_back_to_empty(self):
        for bad in (123, [], {}, None, True):
            parsed = SettingParams.model_validate({"Workspace": {"Layout State": bad}})
            assert parsed.workspace.layout_state == ""

    def test_update_config_preserves_layout_state(self):
        orig = SettingParams()
        orig.workspace.layout_state = "saved"
        orig.updateConfig(SettingParams())
        assert orig.workspace.layout_state == "saved"


class TestLayoutStateEncoding:
    def test_encode_decode_round_trip(self, workspace_window):
        window, _, _ = workspace_window
        encoded = encode_layout_state(window)
        assert isinstance(encoded, str) and encoded
        assert decode_layout_state(encoded) == window.saveState()

    def test_empty_and_invalid_state_return_none(self):
        assert decode_layout_state("") is None
        assert decode_layout_state("not-base64!!!") is None

    def test_restore_does_not_touch_tab_state(self, workspace_window, qapp):
        window, ui, _ = workspace_window
        state = encode_layout_state(window)
        ui.tabControl.setCurrentIndex(3)
        assert restore_layout_state(window, state)
        qapp.processEvents()
        assert ui.tabControl.currentIndex() == 3


class TestWorkspacePersistence:
    def _install(self, qapp, monkeypatch, settings):
        monkeypatch.setattr(workspace_mod, "getSetting", lambda: settings)
        window, ui = _make_window()
        workspace = install_workspace(window)
        window.resize(1440, 847)
        window.show()
        qapp.processEvents()
        return window, ui, workspace

    def test_install_restores_saved_layout(self, qapp, monkeypatch):
        settings = SettingParams()
        window, ui, workspace = self._install(qapp, monkeypatch, settings)
        ui.tabControl.setCurrentIndex(2)
        workspace.selection_dock.hide()
        workspace.stats_dock.setFloating(True)
        qapp.processEvents()
        settings.workspace.layout_state = encode_layout_state(window)
        window.close()

        window2, ui2, workspace2 = self._install(qapp, monkeypatch, settings)
        assert ui2.tabControl.currentIndex() == 0  # tab state is not persisted
        assert workspace2.selection_dock.isHidden()
        assert not workspace2.selection_action.isChecked()
        assert workspace2.stats_dock.isFloating()
        workspace2.selection_action.trigger()  # hidden panel stays reachable
        qapp.processEvents()
        assert workspace2.selection_dock.isVisible()
        window2.close()

    @pytest.mark.parametrize(
        "bad_state",
        ["not-base64!!!", base64.b64encode(b"garbage").decode("ascii")],
    )
    def test_invalid_saved_state_falls_back_to_default_layout(
        self, qapp, monkeypatch, bad_state
    ):
        settings = SettingParams()
        settings.workspace.layout_state = bad_state
        window, _, workspace = self._install(qapp, monkeypatch, settings)
        assert window.dockWidgetArea(workspace.selection_dock) == QtCore.Qt.LeftDockWidgetArea
        assert window.dockWidgetArea(workspace.stats_dock) == QtCore.Qt.BottomDockWidgetArea
        assert workspace.selection_dock.isVisible()
        assert workspace.stats_dock.isVisible()
        window.close()

    def test_save_layout_writes_config_state(self, qapp, monkeypatch):
        settings = SettingParams()
        window, _, workspace = self._install(qapp, monkeypatch, settings)
        workspace.stats_dock.hide()
        workspace.save_layout()
        assert decode_layout_state(settings.workspace.layout_state) is not None
        window.close()

    def test_save_layout_failure_keeps_previous_state(self, qapp, monkeypatch):
        settings = SettingParams()
        _, _, workspace = self._install(qapp, monkeypatch, settings)
        settings.workspace.layout_state = "previous"

        def boom(_window):
            raise RuntimeError("window already deleted")

        monkeypatch.setattr(workspace_mod, "encode_layout_state", boom)
        workspace.save_layout()
        assert settings.workspace.layout_state == "previous"

    def test_reset_layout_clears_saved_state(self, qapp, monkeypatch):
        settings = SettingParams()
        window, _, workspace = self._install(qapp, monkeypatch, settings)
        workspace.save_layout()
        assert settings.workspace.layout_state
        workspace.reset_layout()
        assert settings.workspace.layout_state == ""
        window.close()


ROOT = Path(__file__).resolve().parent.parent


class TestMainWindowWiring:
    def _source(self):
        return (ROOT / "STDF-Viewer.py").read_text(encoding="utf-8")

    def test_workspace_installed_after_config_and_before_language(self):
        source = self._source()
        init_body = source.split("def __init__(self):", 1)[1].split(
            "def checkNewVersion", 1
        )[0]
        install = "self.workspace = install_workspace(self)"
        assert install in init_body
        assert init_body.index("loadConfigFile()") < init_body.index(install)
        assert init_body.index(install) < init_body.index("self.changeLanguage()")

    def test_change_language_retranslates_workspace(self):
        source = self._source()
        lang_body = source.split("def changeLanguage(self):", 1)[1].split(
            "def openNewFile", 1
        )[0]
        assert lang_body.index("self.ui.retranslateUi(self)") < lang_body.index(
            "self.workspace.retranslate()"
        )

    def test_exit_saves_layout_before_dumping_config(self):
        source = self._source()
        exit_body = source.split("def onExit(self):", 1)[1].split(
            "def getDataInterface", 1
        )[0]
        assert exit_body.index("self.workspace.save_layout()") < exit_body.index(
            "dumpConfigFile()"
        )


class TestChangelog:
    def test_unreleased_records_the_dockable_sidebar_and_stats(self):
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        unreleased = changelog.split("## [0.0.1]")[0]
        assert "dockable" in unreleased.lower()
        assert "Test Statistics" in unreleased

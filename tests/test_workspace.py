"""Tests for NG #1 — dockable sidebar and Test Statistics panels.

Spec: docs/superpowers/specs/2026-12-17-dockable-workspace-design.md
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt5 import QtCore, QtWidgets

from deps.SharedSrc import SettingParams
from deps.ui.stdfViewer_MainWindows import Ui_MainWindow
from deps.workspace import (
    DEFAULT_SIDEBAR_WIDTH,
    DEFAULT_STATS_HEIGHT,
    SELECTION_DOCK_OBJECT_NAME,
    STATS_DOCK_OBJECT_NAME,
    Workspace,
    install_workspace,
)


@pytest.fixture()
def qapp():
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    return app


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
        assert window.menuBar().actions()[0].menu() is workspace.view_menu
        assert workspace.selection_action.isCheckable()
        assert workspace.stats_action.isCheckable()
        assert not workspace.reset_action.isCheckable()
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
        assert workspace.selection_dock.windowTitle() == "T:Selection"
        assert workspace.selection_action.text() == "T:Selection"
        assert workspace.stats_dock.windowTitle() == "T:Test Statistics"
        assert workspace.stats_action.text() == "T:Test Statistics"
        assert workspace.reset_action.text() == "T:Reset Layout"

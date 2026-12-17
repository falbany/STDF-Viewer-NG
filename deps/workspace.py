"""Dockable sidebar and Test Statistics workspace (NG #1).

fork(falbany): NG#1 — the selection sidebar and Test Statistics table are
wrapped in ``QDockWidget``s while the seven data-view tabs stay in the
central ``tabControl``. No generated UI file is edited.

Spec: docs/superpowers/specs/2026-12-17-dockable-workspace-design.md
"""

from __future__ import annotations

from PyQt5 import QtCore, QtWidgets

SELECTION_DOCK_OBJECT_NAME = "dockSelection"
STATS_DOCK_OBJECT_NAME = "dockTestStatistics"
DEFAULT_SIDEBAR_WIDTH = 340
DEFAULT_STATS_HEIGHT = 166


class Workspace:
    """Builds and manages the main window's dockable panels."""

    def __init__(self, window: QtWidgets.QMainWindow):
        self.window = window
        ui = window.ui

        self.selection_dock = QtWidgets.QDockWidget(window.tr("Selection"), window)
        self.selection_dock.setObjectName(SELECTION_DOCK_OBJECT_NAME)
        self.stats_dock = QtWidgets.QDockWidget(ui.groupBox_stats.title(), window)
        self.stats_dock.setObjectName(STATS_DOCK_OBJECT_NAME)

        features = (
            QtWidgets.QDockWidget.DockWidgetClosable
            | QtWidgets.QDockWidget.DockWidgetMovable
            | QtWidgets.QDockWidget.DockWidgetFloatable
        )
        for dock in (self.selection_dock, self.stats_dock):
            dock.setFeatures(features)
            dock.setAllowedAreas(QtCore.Qt.AllDockWidgetAreas)

        # Reparent the panels into their docks before replacing the central
        # widget: setCentralWidget deletes the old splitters container.
        self.selection_dock.setWidget(ui.Selection_splitter)
        self.stats_dock.setWidget(ui.groupBox_stats)

        ui.tabControl.setParent(None)
        window.setCentralWidget(ui.tabControl)

        self._build_view_menu()
        self._apply_default_layout()

    def _build_view_menu(self) -> None:
        window = self.window
        self.view_menu = window.menuBar().addMenu(window.tr("View"))

        self.selection_action = QtWidgets.QAction(window.tr("Selection"), window)
        self.selection_action.setCheckable(True)
        self.stats_action = QtWidgets.QAction(self.stats_dock.windowTitle(), window)
        self.stats_action.setCheckable(True)

        for action, dock in (
            (self.selection_action, self.selection_dock),
            (self.stats_action, self.stats_dock),
        ):
            action.triggered.connect(dock.setVisible)
            dock.visibilityChanged.connect(action.setChecked)

        self.reset_action = QtWidgets.QAction(window.tr("Reset Layout"), window)
        self.reset_action.triggered.connect(self.reset_layout)

        self.view_menu.addAction(self.selection_action)
        self.view_menu.addAction(self.stats_action)
        self.view_menu.addSeparator()
        self.view_menu.addAction(self.reset_action)

    def _sync_actions(self) -> None:
        self.selection_action.setChecked(not self.selection_dock.isHidden())
        self.stats_action.setChecked(not self.stats_dock.isHidden())

    def _apply_default_layout(self) -> None:
        window = self.window
        window.addDockWidget(QtCore.Qt.LeftDockWidgetArea, self.selection_dock)
        window.addDockWidget(QtCore.Qt.BottomDockWidgetArea, self.stats_dock)
        window.setCorner(QtCore.Qt.BottomLeftCorner, QtCore.Qt.LeftDockWidgetArea)

        window.resizeDocks(
            [self.selection_dock], [DEFAULT_SIDEBAR_WIDTH], QtCore.Qt.Horizontal
        )
        window.resizeDocks(
            [self.stats_dock], [DEFAULT_STATS_HEIGHT], QtCore.Qt.Vertical
        )
        self.selection_dock.show()
        self.stats_dock.show()
        self._sync_actions()

    def reset_layout(self) -> None:
        """Restore the default dock areas and visibility."""
        for dock in (self.selection_dock, self.stats_dock):
            dock.setFloating(False)
        self._apply_default_layout()

    def retranslate(self) -> None:
        """Refresh menu and dock labels after a language change."""
        window = self.window
        self.view_menu.setTitle(window.tr("View"))
        selection_title = window.tr("Selection")
        self.selection_dock.setWindowTitle(selection_title)
        self.selection_action.setText(selection_title)
        stats_title = window.ui.groupBox_stats.title()
        self.stats_dock.setWindowTitle(stats_title)
        self.stats_action.setText(stats_title)
        self.reset_action.setText(window.tr("Reset Layout"))


def install_workspace(window: QtWidgets.QMainWindow) -> Workspace:
    """Create the dock workspace for ``window``."""
    return Workspace(window)

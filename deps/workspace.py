"""Dockable sidebar and Test Statistics workspace (NG #1).

fork(falbany): NG#1 — the selection sidebar and Test Statistics table are
wrapped in ``QDockWidget``s while the seven data-view tabs stay in the
central ``tabControl``. No generated UI file is edited.

Spec: docs/superpowers/specs/2026-12-17-dockable-workspace-design.md
"""

from __future__ import annotations

import base64
import binascii

from PyQt5 import QtCore, QtWidgets

from deps.SharedSrc import convert2QIcon, getSetting

SELECTION_DOCK_OBJECT_NAME = "dockSelection"
STATS_DOCK_OBJECT_NAME = "dockTestStatistics"
DEFAULT_SIDEBAR_WIDTH = 340
DEFAULT_STATS_HEIGHT = 166

_VIEW_ICON_SVG = b"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
<rect x="4" y="8" width="56" height="48" rx="8" fill="none" stroke="#009DEB" stroke-width="4"/>
<rect x="10" y="16" width="16" height="32" rx="3" fill="#009DEB"/>
<rect x="30" y="16" width="24" height="16" rx="3" fill="#8BA3BD"/>
<rect x="30" y="36" width="24" height="12" rx="3" fill="#26D97A"/>
</svg>"""


def encode_layout_state(window: QtWidgets.QMainWindow) -> str:
    """Encode the window's dock layout state as base64 text."""
    state = window.saveState()
    if state.isEmpty():
        return ""
    return base64.b64encode(bytes(state)).decode("ascii")


def decode_layout_state(state: str) -> QtCore.QByteArray | None:
    """Decode saved layout text; return None for empty or corrupt values."""
    if not state:
        return None
    try:
        data = base64.b64decode(state.encode("ascii"), validate=True)
    except (ValueError, UnicodeEncodeError, binascii.Error):
        return None
    return QtCore.QByteArray(data)


def restore_layout_state(window: QtWidgets.QMainWindow, state: str) -> bool:
    """Restore saved dock layout state; return False if unusable."""
    decoded = decode_layout_state(state)
    if decoded is None:
        return False
    return bool(window.restoreState(decoded))


class Workspace:
    """Builds and manages the main window's dockable panels."""

    def __init__(self, window: QtWidgets.QMainWindow):
        self.window = window
        ui = window.ui

        self._selection_title = window.tr("Filters")
        self.selection_dock = QtWidgets.QDockWidget(self._selection_title, window)
        self.selection_dock.setObjectName(SELECTION_DOCK_OBJECT_NAME)
        self._stats_title = ui.groupBox_stats.title() or "Test Statistics"
        self.stats_dock = QtWidgets.QDockWidget(self._stats_title, window)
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
        # The dock title bar already names the panel; showing the group box
        # title too would repeat "Test Statistics" immediately below it.
        ui.groupBox_stats.setTitle("")

        ui.tabControl.setParent(None)
        window.setCentralWidget(ui.tabControl)

        self._build_view_menu()
        saved_state = getSetting().workspace.layout_state
        if restore_layout_state(window, saved_state):
            self._sync_actions()
        else:
            self._apply_default_layout()

    def _build_view_menu(self) -> None:
        window = self.window
        self.view_menu = QtWidgets.QMenu(window.tr("View"), window)

        self.selection_action = QtWidgets.QAction(self._selection_title, window)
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

        # Expose the panel toggles as a drop-down button in the header bar
        # instead of a separate menu bar entry.
        self.view_button = QtWidgets.QToolButton(window)
        self.view_button.setObjectName("viewButton")
        self.view_button.setText(window.tr("View"))
        self.view_button.setIcon(convert2QIcon(_VIEW_ICON_SVG))
        # Match the Utility button: icon + text, no drop-down arrow.
        self.view_button.setMenu(self.view_menu)
        self.view_button.setStyleSheet("QToolButton::menu-indicator{image:none}")
        self.view_button.setPopupMode(
            QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup
        )
        self.view_button.setToolButtonStyle(
            QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )
        self.view_toolbar_action = window.ui.toolBar.addWidget(self.view_button)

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
        getSetting().workspace.layout_state = ""
        for dock in (self.selection_dock, self.stats_dock):
            dock.setFloating(False)
        self._apply_default_layout()

    def save_layout(self) -> None:
        """Capture the current dock layout into the settings; never raise."""
        try:
            encoded = encode_layout_state(self.window)
        except Exception:
            return
        if encoded:
            getSetting().workspace.layout_state = encoded

    def retranslate(self) -> None:
        """Refresh menu and dock labels after a language change."""
        window = self.window
        self.view_menu.setTitle(window.tr("View"))
        self.view_button.setText(window.tr("View"))
        self._selection_title = window.tr("Filters")
        self.selection_dock.setWindowTitle(self._selection_title)
        self.selection_action.setText(self._selection_title)
        # ui.retranslateUi() writes the new translated title into the group
        # box first; move it to the dock title bar and clear the duplicate.
        stats_title = window.ui.groupBox_stats.title() or self._stats_title
        self._stats_title = stats_title
        self.stats_dock.setWindowTitle(stats_title)
        self.stats_action.setText(stats_title)
        window.ui.groupBox_stats.setTitle("")
        self.reset_action.setText(window.tr("Reset Layout"))


def install_workspace(window: QtWidgets.QMainWindow) -> Workspace:
    """Create the dock workspace for ``window``."""
    return Workspace(window)

"""Light/Dark theme selection (issue #22).

fork(falbany): the application runs the Fusion style, so a dark theme is a
dark ``QPalette`` applied app-wide (every dialog inherits it) — no QSS
rewrite. The dark colors are Material Design–inspired (the QML Qt Quick
Controls Material style is not available to this QtWidgets app). pyqtgraph
charts keep their own white background: nothing here touches
``pg.setConfigOptions``.

``Auto`` mode resolves the OS theme at startup and whenever the user
applies Settings (live re-theming on an OS change is a non-goal). Qt 5.15
has no ``colorScheme`` API, so the resolution is platform-specific:
Windows registry, macOS ``defaults``, Linux ``gsettings``. Any failure
falls back to ``Light`` — theming must never break startup.

Spec: docs/superpowers/specs/2026-12-17-theme-selection-design.md
"""

from __future__ import annotations

import subprocess
import sys

from PyQt5 import QtGui

from deps.SharedSrc import getSetting

try:  # Windows-only stdlib module; tests inject a fake via monkeypatch
    import winreg
except ImportError:  # pragma: no cover — non-Windows platforms
    winreg = None


THEME_MODES = ("Light", "Dark", "Auto")

# Material-inspired dark palette (spec: Global Constraints)
DARK_WINDOW = "#121212"
DARK_BASE = "#1E1E1E"
DARK_BUTTON = "#2C2C2C"
DARK_TEXT = "#E1E1E1"
DARK_DISABLED = "#7A7A7A"
ACCENT = "#009DEB"  # the application's existing blue, kept as the highlight
DARK_LINK = "#4FC3F7"
DARK_HIGHLIGHTED_TEXT = "#FFFFFF"
# bevel/border roles: QPalette() starts from the style's light palette, so
# unset roles (white Light, light-gray Mid) draw glaring outlines in dark mode
DARK_MID = "#3A3A3A"
DARK_MIDLIGHT = "#444444"
DARK_DARK = "#1A1A1A"
DARK_LIGHT = "#555555"
DARK_SHADOW = "#0A0A0A"

# Palette-aware replacements for hardcoded light QSS in the generated UI
# (the generated files stay untouched; the fork code applies these).
TOOLBOX_TAB_QSS = (
    "QToolBox::tab { background: palette(button); border-radius: 3px;"
    " color: palette(button-text); }"
    " QToolBox::tab:selected { color: white; background: #009DEB; }"
)
MERGE_DIALOG_QSS = (
    TOOLBOX_TAB_QSS +
    " QPushButton { color: palette(button-text);"
    " background-color: palette(button); height: 25px; border-radius: 5px; }"
    " QPushButton:pressed { color: white; background-color: #009DEB;"
    " border: 1px solid #009DEB; }"
)
NEUTRAL_BUTTON_QSS = (
    "QPushButton { color: palette(button-text);"
    " background-color: palette(button);"
    " border: 1px solid palette(mid); border-radius: 5px; }"
    " QPushButton:pressed { color: white; background-color: #009DEB;"
    " border: 1px solid #009DEB; }"
)


def build_dark_palette() -> QtGui.QPalette:
    """The Material-inspired dark palette, applied app-wide by ``apply_theme``."""
    palette = QtGui.QPalette()
    palette.setColor(QtGui.QPalette.Window, QtGui.QColor(DARK_WINDOW))
    palette.setColor(QtGui.QPalette.Base, QtGui.QColor(DARK_BASE))
    palette.setColor(QtGui.QPalette.AlternateBase, QtGui.QColor(DARK_BASE))
    palette.setColor(QtGui.QPalette.Button, QtGui.QColor(DARK_BUTTON))
    palette.setColor(QtGui.QPalette.ToolTipBase, QtGui.QColor(DARK_BUTTON))
    palette.setColor(QtGui.QPalette.Mid, QtGui.QColor(DARK_MID))
    palette.setColor(QtGui.QPalette.Midlight, QtGui.QColor(DARK_MIDLIGHT))
    palette.setColor(QtGui.QPalette.Dark, QtGui.QColor(DARK_DARK))
    palette.setColor(QtGui.QPalette.Light, QtGui.QColor(DARK_LIGHT))
    palette.setColor(QtGui.QPalette.Shadow, QtGui.QColor(DARK_SHADOW))
    for role in (QtGui.QPalette.WindowText, QtGui.QPalette.Text,
                 QtGui.QPalette.ButtonText, QtGui.QPalette.ToolTipText):
        palette.setColor(role, QtGui.QColor(DARK_TEXT))
        # PyQt5's 3-arg overload is setColor(ColorGroup, ColorRole, color)
        palette.setColor(QtGui.QPalette.Disabled, role, QtGui.QColor(DARK_DISABLED))
    palette.setColor(QtGui.QPalette.Highlight, QtGui.QColor(ACCENT))
    palette.setColor(QtGui.QPalette.HighlightedText, QtGui.QColor(DARK_HIGHLIGHTED_TEXT))
    palette.setColor(QtGui.QPalette.Link, QtGui.QColor(DARK_LINK))
    return palette


def _refresh_stylesheet_widgets(app) -> None:
    """Re-polish widgets whose style comes from a stylesheet.

    ``QApplication.setPalette`` alone does not reach widgets polished by a
    stylesheet: ``QStyleSheetStyle`` caches palette references, and any
    stylesheet-set ancestor (the main window sets one for its scrollbars)
    blocks the application palette change for its whole subtree. Re-setting
    the same stylesheet forces Qt to re-resolve ``palette(...)`` roles against
    the new application palette, so a live theme switch restyles the existing
    window and its already-created dialogs.
    """
    for widget in app.allWidgets():
        qss = widget.styleSheet()
        if qss:
            widget.setStyleSheet(qss)


def apply_theme(app, mode: str) -> None:
    """Install the dark palette, or restore the style's standard palette.

    Any mode other than ``"Dark"`` (``"Light"``, or a corrupt value) ends
    with the standard palette, so switching back never leaves a stale
    dark palette behind.
    """
    if mode == "Dark":
        app.setPalette(build_dark_palette())
    else:
        app.setPalette(app.style().standardPalette())
    _refresh_stylesheet_widgets(app)


def style_toolbox(toolbox) -> None:
    """Palette-aware QToolBox tab style (generated UI hardcodes light gray)."""
    toolbox.setStyleSheet(TOOLBOX_TAB_QSS)


def style_merge_dialog(dialog) -> None:
    """Palette-aware merge dialog tab/button styles (generated QSS is light-only)."""
    dialog.setStyleSheet(MERGE_DIALOG_QSS)


def style_neutral_button(button) -> None:
    """Palette-aware neutral button style for the exporter navigation."""
    button.setStyleSheet(NEUTRAL_BUTTON_QSS)


def _windows_mode() -> str:
    if winreg is None:  # pragma: no cover — only on non-Windows with win32 forced
        return "Light"
    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
    ) as key:
        value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
    return "Light" if value else "Dark"


def _macos_mode() -> str:
    result = subprocess.run(
        ["defaults", "read", "-g", "AppleInterfaceStyle"],
        capture_output=True, text=True, timeout=5,
    )
    if result.returncode == 0 and "Dark" in result.stdout:
        return "Dark"
    return "Light"


def _linux_mode() -> str:
    result = subprocess.run(
        ["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"],
        capture_output=True, text=True, timeout=5,
    )
    if result.returncode == 0 and "prefer-dark" in result.stdout:
        return "Dark"
    return "Light"


def resolve_system_mode() -> str:
    """The OS theme as ``"Dark"`` or ``"Light"``; never raises."""
    try:
        if sys.platform == "win32":
            return _windows_mode()
        if sys.platform == "darwin":
            return _macos_mode()
        if sys.platform.startswith("linux"):
            return _linux_mode()
    except Exception:
        return "Light"
    return "Light"


def apply_saved_theme(app) -> None:
    """Apply the persisted theme (``gen.theme``); ``Auto`` resolves the OS."""
    mode = getSetting().gen.theme
    if mode == "Auto":
        mode = resolve_system_mode()
    apply_theme(app, mode)
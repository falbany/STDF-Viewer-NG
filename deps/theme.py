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


def build_dark_palette() -> QtGui.QPalette:
    """The Material-inspired dark palette, applied app-wide by ``apply_theme``."""
    palette = QtGui.QPalette()
    palette.setColor(QtGui.QPalette.Window, QtGui.QColor(DARK_WINDOW))
    palette.setColor(QtGui.QPalette.Base, QtGui.QColor(DARK_BASE))
    palette.setColor(QtGui.QPalette.AlternateBase, QtGui.QColor(DARK_BASE))
    palette.setColor(QtGui.QPalette.Button, QtGui.QColor(DARK_BUTTON))
    palette.setColor(QtGui.QPalette.ToolTipBase, QtGui.QColor(DARK_BUTTON))
    for role in (QtGui.QPalette.WindowText, QtGui.QPalette.Text,
                 QtGui.QPalette.ButtonText, QtGui.QPalette.ToolTipText):
        palette.setColor(role, QtGui.QColor(DARK_TEXT))
        # PyQt5's 3-arg overload is setColor(ColorGroup, ColorRole, color)
        palette.setColor(QtGui.QPalette.Disabled, role, QtGui.QColor(DARK_DISABLED))
    palette.setColor(QtGui.QPalette.Highlight, QtGui.QColor(ACCENT))
    palette.setColor(QtGui.QPalette.HighlightedText, QtGui.QColor(DARK_HIGHLIGHTED_TEXT))
    palette.setColor(QtGui.QPalette.Link, QtGui.QColor(DARK_LINK))
    return palette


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
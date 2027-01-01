"""Light/Dark theme selection (issue #22).

fork(falbany): the application runs the Fusion style, so themes are built from
a full ``QPalette`` plus one application stylesheet applied app-wide. Every
dialog inherits both. The stylesheet is palette()-driven except the QToolTip
rule, which carries the active theme's literal colors: Qt 5's stylesheet
engine cannot resolve the ``palette(tool-tip-*)`` roles (see
``TOOLTIP_QSS_TEMPLATE``). pyqtgraph charts keep their own white background:
nothing here touches ``pg.setConfigOptions``.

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

# Brand accent (tab underline, focus detail) and the slightly deeper blue used
# for selected surfaces so white text keeps WCAG AA contrast (>= 4.5).
ACCENT = "#009DEB"
HIGHLIGHT = "#0077B6"
HIGHLIGHTED_TEXT = "#FFFFFF"

# Interaction colors (issue #52): the table/list selection delegate mixes row
# colors toward SELECTION_TINT, so it shares the app accent blue. Pick-mode
# chart overlays use their own tokens; the dark-chart work re-maps them here.
SELECTION_TINT = ACCENT
PICK_SELECTION = "#CC0000"
PICK_HIGHLIGHT = "#111111"

# Cp/Cpk chip tints (issue #70): (bg rgba tuple, text hex) per theme, drawn
# as translucent pills over palette(base) so both themes stay legible. The
# bands live in customizedQtClass.band_for_value (threshold-aware).
CHIP_COLORS = {
    "Dark": {
        "ok": ((52, 199, 89, 41), "#7DDFA0"),
        "warn": ((254, 123, 0, 43), "#FFA04D"),
        "bad": ((204, 0, 0, 66), "#FF7B7B"),
    },
    "Light": {
        "ok": ((52, 199, 89, 38), "#1E7F3C"),
        "warn": ((254, 123, 0, 41), "#A85700"),
        "bad": ((204, 0, 0, 33), "#B01020"),
    },
}

# Semantic chart pens (issue #52): trend mean/median and limit/spec lines.
# Colors are semantic and stay fixed across the app's UI themes.
CHART_PENS = {
    "mean": {"color": "orange", "width": 1},
    "median": {"color": "k", "width": 1},
    "low_limit": {"color": "#0000ff", "width": 3.5},
    "high_limit": {"color": "#ff0000", "width": 3.5},
    "low_spec": {"color": "#000080", "width": 3.5},
    "high_spec": {"color": "#8b0000", "width": 3.5},
}

# Modern light palette: slate-tinted surfaces, dark slate text, visible borders
LIGHT_WINDOW = "#F3F5F9"
LIGHT_BASE = "#FFFFFF"
LIGHT_ALTERNATE_BASE = "#F8FAFC"
LIGHT_BUTTON = "#FFFFFF"
LIGHT_TEXT = "#1B2430"
LIGHT_DISABLED = "#98A2B3"
LIGHT_PLACEHOLDER = "#7C8797"
LIGHT_MID = "#CBD5E1"
LIGHT_MIDLIGHT = "#E9EEF5"
LIGHT_DARK = "#A9B5C3"
LIGHT_LIGHT = "#FFFFFF"
LIGHT_SHADOW = "#8B98A8"
LIGHT_LINK = HIGHLIGHT
LIGHT_TOOLTIP_BASE = "#1F2937"
LIGHT_TOOLTIP_TEXT = "#F8FAFC"

# Modern dark palette: Material-inspired charcoal with blue-slate borders
DARK_WINDOW = "#11151B"
DARK_BASE = "#1A2029"
DARK_ALTERNATE_BASE = "#1F2630"
DARK_BUTTON = "#232B36"
DARK_TEXT = "#E7ECF3"
DARK_DISABLED = "#7C8797"
DARK_PLACEHOLDER = "#8A94A6"
DARK_MID = "#3E4856"
DARK_MIDLIGHT = "#2B3440"
DARK_DARK = "#0C1015"
DARK_LIGHT = "#4A5563"
DARK_SHADOW = "#05080C"
DARK_LINK = "#4FC3F7"
DARK_TOOLTIP_BASE = "#232B36"
DARK_TOOLTIP_TEXT = "#E7ECF3"

# ---------------------------------------------------------------------------
# Palette-driven QSS pieces (shared by the app stylesheet and widget overrides)
# ---------------------------------------------------------------------------

SCROLLBAR_QSS = (
    "QScrollBar:vertical { background: transparent; width: 10px; margin: 0; }"
    "QScrollBar:horizontal { background: transparent; height: 10px; margin: 0; }"
    "QScrollBar::handle:vertical, QScrollBar::handle:horizontal {"
    " background: palette(mid); border-radius: 5px;"
    " min-height: 40px; min-width: 40px; }"
    "QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover {"
    " background: palette(highlight); }"
    "QScrollBar::add-line, QScrollBar::sub-line {"
    " background: none; border: none; width: 0; height: 0; }"
    "QScrollBar::add-page, QScrollBar::sub-page { background: none; }"
)

# fork(falbany): issue #22 — the QToolBox tab button height is fixed by the
# style at font-metrics height + 8px, so a 7px vertical padding (+ 1px border
# each side) left a content area 8px SHORTER than the text and clipped the
# bottom of the glyphs on real font rendering. A 2px vertical padding keeps
# the content area at fm + 2px, so the full text fits at every font size.
TOOLBOX_TAB_QSS = (
    "QToolBox::tab { background: palette(button); color: palette(button-text);"
    " border: 1px solid palette(mid); border-radius: 6px;"
    " padding: 2px 10px; margin: 2px 0; }"
    " QToolBox::tab:selected { background: palette(highlight);"
    " color: palette(highlighted-text); border-color: palette(highlight); }"
    " QToolBox::tab:hover:!selected { background: palette(midlight); }"
)

NEUTRAL_BUTTON_QSS = (
    "QPushButton { color: palette(button-text); background-color: palette(button);"
    " border: 1px solid palette(mid); border-radius: 6px; padding: 5px 14px; }"
    " QPushButton:hover { background-color: palette(midlight); }"
    " QPushButton:pressed { background-color: palette(mid); }"
)

PRIMARY_BUTTON_QSS = (
    "QPushButton { color: white; background-color: #1F883D;"
    " border: 1px solid #1F883D; border-radius: 6px; padding: 5px 14px; }"
    " QPushButton:hover { background-color: #1A7F37; border-color: #1A7F37; }"
    " QPushButton:pressed { background-color: #166B2E; border-color: #166B2E; }"
)

# Palette-aware replacements for hardcoded light QSS in the generated UI
# (the generated files stay untouched; the fork code applies these).
MERGE_DIALOG_QSS = TOOLBOX_TAB_QSS

# fork(falbany): Qt 5.15's stylesheet engine does not support the
# ``palette(tool-tip-base)`` / ``palette(tool-tip-text)`` roles — both
# silently resolve to ``palette(window)``, which painted near-white text on
# a near-white box in every tooltip (user report 2026-12-23, offscreen
# render probe). The rule is filled in by ``build_app_stylesheet`` with the
# ACTIVE theme's literal tooltip colors — the light theme deliberately uses
# a dark tooltip — while every other rule stays palette()-driven.
TOOLTIP_QSS_TEMPLATE = (
    "QToolTip { color: %(tooltip_text)s; background-color: %(tooltip_base)s;"
    " border: 1px solid palette(mid); border-radius: 6px; padding: 5px 8px; }"
)

APP_QSS = (
    "QWidget { selection-background-color: palette(highlight);"
    " selection-color: palette(highlighted-text); }"
    "QPushButton { color: palette(button-text); background-color: palette(button);"
    " border: 1px solid palette(mid); border-radius: 6px; padding: 4px 12px; }"
    "QPushButton:hover { background-color: palette(midlight); }"
    "QPushButton:pressed { background-color: palette(mid); }"
    "QLineEdit, QComboBox, QAbstractSpinBox, QTextEdit, QPlainTextEdit {"
    " color: palette(text); background-color: palette(base);"
    " border: 1px solid palette(mid); border-radius: 6px; padding: 3px 8px;"
    " selection-background-color: palette(highlight);"
    " selection-color: palette(highlighted-text); }"
    "QLineEdit:focus, QComboBox:focus, QAbstractSpinBox:focus,"
    " QTextEdit:focus, QPlainTextEdit:focus {"
    " border: 1px solid palette(highlight); }"
    "QComboBox QAbstractItemView { background-color: palette(base);"
    " color: palette(text); border: 1px solid palette(mid);"
    " selection-background-color: palette(highlight);"
    " selection-color: palette(highlighted-text); outline: 0; }"
    "QTableView, QListView, QTreeView { background-color: palette(base);"
    " alternate-background-color: palette(alternate-base);"
    " border: 1px solid palette(mid); border-radius: 8px;"
    " selection-background-color: palette(highlight);"
    " selection-color: palette(highlighted-text); outline: 0; }"
    "QHeaderView::section { background-color: palette(button);"
    " color: palette(text); border: none;"
    " border-right: 1px solid palette(mid); border-bottom: 1px solid palette(mid);"
    " padding: 5px 8px; }"
    # issue #70: the stats table reads flat — no zebra, a small muted
    # header, and its own toolbar strip. Row hairlines are delegate-painted
    # (the grid is off; Qt has no horizontal-only grid pen). Scoped to the
    # objectNames so every other table keeps the global look above.
    # user ruling (round 3): the CONTAINER loses its frame, not the table —
    # the group box goes frameless/transparent so the table's own global
    # QTableView border + radius is the single frame
    "QGroupBox#groupBox_stats { border: none; background-color: transparent;"
    " margin-top: 0px; }"
    "QTableView#dataTable { alternate-background-color: transparent; }"
    # user ruling: the stats header carries full text contrast (not the
    # muted mid) at semibold — WCAG-friendly in both themes
    "QTableView#dataTable QHeaderView::section {"
    " font-size: 11px; color: palette(text); font-weight: 600; padding: 6px 10px; }"
    # issue #70 (E ruling): the controls live in a vertical rail INSIDE the
    # table's viewport — button-colour backing so rows scroll under it
    "QWidget#stats_rail { background-color: palette(button);"
    " border: 1px solid palette(mid); border-radius: 8px; }"
    "QLabel#stats_rail_count { color: palette(text);"
    " background-color: palette(button); border: 1px solid palette(mid);"
    " border-radius: 8px; }"
    "QWidget#stats_rail QToolButton { background: transparent;"
    " border: 1px solid transparent; border-radius: 6px; padding: 2px; }"
    "QWidget#stats_rail QToolButton:hover { background-color: palette(midlight);"
    " border-color: palette(mid); }"
    "QWidget#stats_rail QToolButton:pressed { background-color: palette(mid); }"
    "QWidget#stats_rail QToolButton:disabled { color: palette(mid); }"
    "QTableCornerButton::section { background-color: palette(button); border: none; }"
    "QTabWidget::pane { border: 1px solid palette(mid); border-radius: 8px;"
    " top: -1px; background-color: palette(base); }"
    "QTabBar::tab { background: transparent; color: palette(window-text);"
    " border: none; border-bottom: 2px solid transparent;"
    " padding: 7px 14px; margin-right: 2px; }"
    "QTabBar::tab:selected { color: palette(text); border-bottom: 2px solid #009DEB; }"
    "QTabBar::tab:hover:!selected { background: palette(midlight);"
    " border-top-left-radius: 6px; border-top-right-radius: 6px; }"
    "QTabBar::tab:disabled { color: palette(mid); }"
    "QGroupBox { border: 1px solid palette(mid); border-radius: 8px;"
    " margin-top: 1em; background-color: palette(window); }"
    "QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top left;"
    " left: 10px; padding: 0 4px; color: palette(text); }"
    "QToolBar { background-color: palette(window); border: none;"
    " border-bottom: 1px solid palette(mid); spacing: 4px; padding: 4px 8px; }"
    "QToolBar QToolButton { background: transparent; color: palette(button-text);"
    " border: 1px solid transparent; border-radius: 6px; padding: 4px 8px; }"
    "QToolBar QToolButton:hover { background-color: palette(midlight);"
    " border-color: palette(mid); }"
    "QToolBar QToolButton:pressed { background-color: palette(mid); }"
    "QMenu { background-color: palette(base); color: palette(text);"
    " border: 1px solid palette(mid); border-radius: 8px; padding: 4px; }"
    "QMenu::item { padding: 6px 20px 6px 14px; border-radius: 4px; }"
    "QMenu::item:selected { background-color: palette(highlight);"
    " color: palette(highlighted-text); }"
    "QMenu::separator { height: 1px; background: palette(mid); margin: 4px 8px; }"
    "QStatusBar { background-color: palette(window);"
    " border-top: 1px solid palette(mid); color: palette(window-text); }"
    "QStatusBar::item { border: none; }"
    "QProgressBar { background-color: palette(base); color: palette(text);"
    " border: 1px solid palette(mid); border-radius: 5px; text-align: center; }"
    "QProgressBar::chunk { background-color: palette(highlight); border-radius: 4px; }"
    "QSlider::groove:horizontal { border: none; height: 6px;"
    " background: palette(mid); border-radius: 3px; margin: 2px 0; }"
    "QSlider::handle:horizontal { background: palette(button);"
    " border: 1px solid palette(dark); width: 16px; margin: -5px 0;"
    " border-radius: 8px; }"
    "QSlider::handle:horizontal:hover { background: palette(midlight);"
    " border-color: palette(highlight); }"
    "QSplitter::handle { background: transparent; }"
    "QSplitter::handle:hover { background: palette(highlight); }" + TOOLBOX_TAB_QSS + SCROLLBAR_QSS
)

# Appended to the generated MainWindow root stylesheet (which overrides the
# app stylesheet for scrollbars and list rows on its subtree).
MAIN_WINDOW_QSS = "QListView::item { height: 24px; }" + SCROLLBAR_QSS


def _build_palette(
    *,
    window,
    base,
    alternate_base,
    button,
    text,
    disabled,
    placeholder,
    mid,
    midlight,
    dark,
    light,
    shadow,
    link,
    tooltip_base,
    tooltip_text,
) -> QtGui.QPalette:
    palette = QtGui.QPalette()
    palette.setColor(QtGui.QPalette.Window, QtGui.QColor(window))
    palette.setColor(QtGui.QPalette.Base, QtGui.QColor(base))
    palette.setColor(QtGui.QPalette.AlternateBase, QtGui.QColor(alternate_base))
    palette.setColor(QtGui.QPalette.Button, QtGui.QColor(button))
    palette.setColor(QtGui.QPalette.ToolTipBase, QtGui.QColor(tooltip_base))
    palette.setColor(QtGui.QPalette.ToolTipText, QtGui.QColor(tooltip_text))
    palette.setColor(QtGui.QPalette.Mid, QtGui.QColor(mid))
    palette.setColor(QtGui.QPalette.Midlight, QtGui.QColor(midlight))
    palette.setColor(QtGui.QPalette.Dark, QtGui.QColor(dark))
    palette.setColor(QtGui.QPalette.Light, QtGui.QColor(light))
    palette.setColor(QtGui.QPalette.Shadow, QtGui.QColor(shadow))
    for role in (QtGui.QPalette.WindowText, QtGui.QPalette.Text, QtGui.QPalette.ButtonText):
        palette.setColor(role, QtGui.QColor(text))
        # PyQt5's 3-arg overload is setColor(ColorGroup, ColorRole, color)
        palette.setColor(QtGui.QPalette.Disabled, role, QtGui.QColor(disabled))
    palette.setColor(QtGui.QPalette.PlaceholderText, QtGui.QColor(placeholder))
    palette.setColor(QtGui.QPalette.Highlight, QtGui.QColor(HIGHLIGHT))
    palette.setColor(QtGui.QPalette.HighlightedText, QtGui.QColor(HIGHLIGHTED_TEXT))
    palette.setColor(QtGui.QPalette.Link, QtGui.QColor(link))
    palette.setColor(QtGui.QPalette.LinkVisited, QtGui.QColor(link))
    return palette


def build_light_palette() -> QtGui.QPalette:
    """Modern light palette (slate surfaces, accessible selection blue)."""
    return _build_palette(
        window=LIGHT_WINDOW,
        base=LIGHT_BASE,
        alternate_base=LIGHT_ALTERNATE_BASE,
        button=LIGHT_BUTTON,
        text=LIGHT_TEXT,
        disabled=LIGHT_DISABLED,
        placeholder=LIGHT_PLACEHOLDER,
        mid=LIGHT_MID,
        midlight=LIGHT_MIDLIGHT,
        dark=LIGHT_DARK,
        light=LIGHT_LIGHT,
        shadow=LIGHT_SHADOW,
        link=LIGHT_LINK,
        tooltip_base=LIGHT_TOOLTIP_BASE,
        tooltip_text=LIGHT_TOOLTIP_TEXT,
    )


def build_dark_palette() -> QtGui.QPalette:
    """The Material-inspired dark palette, applied app-wide by ``apply_theme``."""
    return _build_palette(
        window=DARK_WINDOW,
        base=DARK_BASE,
        alternate_base=DARK_ALTERNATE_BASE,
        button=DARK_BUTTON,
        text=DARK_TEXT,
        disabled=DARK_DISABLED,
        placeholder=DARK_PLACEHOLDER,
        mid=DARK_MID,
        midlight=DARK_MIDLIGHT,
        dark=DARK_DARK,
        light=DARK_LIGHT,
        shadow=DARK_SHADOW,
        link=DARK_LINK,
        tooltip_base=DARK_TOOLTIP_BASE,
        tooltip_text=DARK_TOOLTIP_TEXT,
    )


def build_app_stylesheet(mode: str = "Light") -> str:
    """The application stylesheet for ``mode``: palette-driven rules plus
    the active theme's literal tooltip colors (Qt 5 stylesheets cannot
    resolve the tool-tip palette roles — see ``TOOLTIP_QSS_TEMPLATE``)."""
    if mode == "Dark":
        tooltip_qss = TOOLTIP_QSS_TEMPLATE % {
            "tooltip_text": DARK_TOOLTIP_TEXT, "tooltip_base": DARK_TOOLTIP_BASE}
    else:  # "Light", or a corrupt value — same fallback as ``apply_theme``
        tooltip_qss = TOOLTIP_QSS_TEMPLATE % {
            "tooltip_text": LIGHT_TOOLTIP_TEXT, "tooltip_base": LIGHT_TOOLTIP_BASE}
    return tooltip_qss + APP_QSS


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
        if widget.objectName() == "exportUI":
            # the Export dialog carries per-mode surface tokens: re-resolve
            # the dialog stylesheet, then its children's own mode styles
            # (wafer pills, accent buttons)
            style_export_dialog(widget)
            restyle = getattr(widget, "refreshThemeSurfaces", None)
            if restyle is not None:
                restyle()
            continue
        qss = widget.styleSheet()
        if qss:
            widget.setStyleSheet(qss)


def apply_theme(app, mode: str) -> None:
    """Install the dark palette, or the modern light palette.

    Any mode other than ``"Dark"`` (``"Light"``, or a corrupt value) ends
    with the light palette, so switching back never leaves a stale dark
    palette behind.
    """
    if mode == "Dark":
        app.setPalette(build_dark_palette())
    else:
        app.setPalette(build_light_palette())
    qss = build_app_stylesheet(mode)
    if app.styleSheet() == qss:
        # force Qt to re-polish every widget against the new palette
        app.setStyleSheet("")
    app.setStyleSheet(qss)
    _refresh_stylesheet_widgets(app)


def style_toolbox(toolbox) -> None:
    """Palette-aware QToolBox tab style (generated UI hardcodes light gray)."""
    toolbox.setStyleSheet(TOOLBOX_TAB_QSS)


def style_merge_dialog(dialog) -> None:
    """Palette-aware merge dialog tab style (generated QSS is light-only)."""
    dialog.setStyleSheet(MERGE_DIALOG_QSS)


def style_neutral_button(button) -> None:
    """Palette-aware neutral button style for navigation/cancel actions."""
    button.setStyleSheet(NEUTRAL_BUTTON_QSS)


def style_primary_button(button) -> None:
    """Modern accessible green style for confirm/start actions."""
    button.setStyleSheet(PRIMARY_BUTTON_QSS)


def style_main_window(window) -> None:
    """Append modern scrollbar / list-row rules to the generated root QSS."""
    window.setStyleSheet(window.styleSheet() + MAIN_WINDOW_QSS)


def style_chart_tabs(window) -> None:
    """Replace the generated chart-tab scroll areas' hardcoded white with
    palette-driven rules (issue #71, live-use fix 2026-12-29).

    The generated form pins ``background-color: white`` on the six chart
    scroll areas (``scrollArea_trend`` & siblings). A widget-level
    stylesheet beats every ancestor rule, so even with the themed empty
    state in place the empty chart field stayed glaring white in dark
    mode — the widget-level pin must be replaced on the widgets
    themselves. The generated form stays untouched (fork convention, the
    same pattern as ``style_toolbox``): the replacement happens here at
    runtime, ``palette(window)``-driven so
    ``_refresh_stylesheet_widgets`` re-resolves it on a live theme
    switch. Charts keep their own canvases (pg ``background='w'`` until
    issue #51); this themes the page around them and, with it, the
    ``ChartEmptyState`` surface.
    """
    for entry in getattr(window, "tab_dict", {}).values():
        scroll = entry.get("scroll") if isinstance(entry, dict) else None
        if scroll is None:
            continue
        # fork(falbany) issue #71: the mockup's chart panel — rounded 8px
        # corners over a palette(window) surface with a palette(mid)
        # hairline. Qt paints a QAbstractScrollArea's own QSS background
        # as a SQUARE viewport palette fill (it would square off the
        # corners), so the frame is borderless and the VIEWPORT (a plain
        # widget — QSS clips its background to its own radius) carries the
        # single 1px hairline + surface; a border on both layers read as
        # one bold doubled line (live-use fix 2026-12-29). Scrollbars opt
        # out (app QSS styles the handle). Charts keep their own opaque
        # white canvases (user ruling 2026-12-29: white as before — square
        # canvas corners are white-on-white inside the panel; issue #51
        # covers making the canvases theme-aware).
        scroll.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
            " QScrollArea > QWidget { background: palette(window);"
            " border: 1px solid palette(mid); border-radius: 7px; }"
            " QScrollArea > QScrollBar { background: transparent; border: none; }"
        )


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
        capture_output=True,
        text=True,
        timeout=5,
    )
    if result.returncode == 0 and "Dark" in result.stdout:
        return "Dark"
    return "Light"


def _linux_mode() -> str:
    result = subprocess.run(
        ["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"],
        capture_output=True,
        text=True,
        timeout=5,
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


def chip_palette() -> dict:
    """The active Cp/Cpk chip tint set (issue #70): ``{"ok": (bg, text), …}``
    for the resolved theme mode. ``Auto`` resolves the OS like
    ``apply_saved_theme``; a corrupt value falls back to Light like
    everywhere else."""
    mode = getSetting().gen.theme
    if mode not in ("Light", "Dark"):
        mode = resolve_system_mode()
    return {
        band: (QtGui.QColor(*bg_rgba), QtGui.QColor(text_hex))
        for band, (bg_rgba, text_hex) in CHIP_COLORS[mode].items()
    }


def apply_saved_theme(app) -> None:
    """Apply the persisted theme (``gen.theme``); ``Auto`` resolves the OS."""
    mode = getSetting().gen.theme
    if mode == "Auto":
        mode = resolve_system_mode()
    apply_theme(app, mode)


# Export dialog surface tokens (issue #102, mockup-faithful): per-theme
# literal tones — palette() roles alone cannot express the mockup's
# card-on-canvas layering (window < card < well) in both themes.
EXPORT_SURFACES = {
    "Dark": {
        "canvas": DARK_WINDOW,       # dialog background
        "card": "#1A2029",           # section cards
        "well": "#11151B",           # lists / inputs inside a card
        "border": DARK_MID,
        "text": DARK_TEXT,
        "muted": DARK_DISABLED,          # captions: >= 4.5:1 on card
        "pill": "#232B36",
        "pill_border": DARK_MID,
        "accent": ACCENT,
        "accent_text": DARK_TEXT,
        "mode": "#1478D4",           # the strip's active-mode chips
    },
    "Light": {
        "canvas": LIGHT_WINDOW,
        "card": "#FFFFFF",
        "well": "#F3F5F9",
        "border": LIGHT_SHADOW,
        "text": LIGHT_TEXT,
        "muted": LIGHT_DISABLED,          # captions: >= 4.5:1 on white
        "pill": "#F3F5F9",
        "pill_border": LIGHT_MID,
        "accent": ACCENT,
        "accent_text": LIGHT_TEXT,
        "mode": "#1478D4",
    },
}


def resolve_theme_mode() -> str:
    """The ACTIVE theme mode ("Light" | "Dark") — `Auto` resolves the OS
    like `apply_saved_theme`; a corrupt value falls back to Light."""
    mode = getSetting().gen.theme
    if mode not in ("Light", "Dark"):
        mode = resolve_system_mode()
    return mode


def export_dialog_qss(mode: str) -> str:
    """The Export dialog's stylesheet for `mode` (issue #102 mockup):
    flat section cards with their titles OUTSIDE the frame (no underline
    through the label), frameless inner wells, pill chips, 4.5:1+ text."""
    s = EXPORT_SURFACES["Dark" if mode == "Dark" else "Light"]
    return f"""
QDialog#exportUI {{
    background: {s["canvas"]};
}}
/* the scroll chrome stays transparent WITHOUT a whole-subtree widget
   stylesheet: setting `background: transparent` on contentPage/contentScroll
   cascaded to every descendant and wiped the card/list/pill backgrounds
   (the lists lost their wells, the chips their fill/radius) */
QScrollArea#contentScroll {{
    background: transparent;
    border: none;
}}
QScrollArea#contentScroll > QWidget > QWidget#contentPage {{
    background: transparent;
}}
/* ---- section cards: flat, 1px border ---- */
QFrame#exportCard {{
    background: {s["card"]};
    border: 1px solid {s["border"]};
    border-radius: 10px;
}}
/* a disabled section (e.g. WAFERS with no wafer data / Wafer Map off)
   visibly recedes from the active cards */
QFrame#exportCard:disabled {{
    background: {s["well"]};
    border: 1px solid {s["border"]};
    border-radius: 10px;
}}
QLabel#exportCardTitle {{
    color: {s["muted"]};
    font-size: 11px;
    font-weight: bold;
    letter-spacing: 1px;
}}
QLabel#exportCardHint {{
    color: {s["muted"]};
    font-size: 11px;
}}
/* ---- input / list wells: subtle inset on the card, 1px hairline ---- */
QLineEdit, QPlainTextEdit {{
    background: {s["well"]};
    border: 1px solid {s["border"]};
    border-radius: 8px;
    color: {s["text"]};
    selection-background-color: {s["mode"]};
    selection-color: #FFFFFF;
}}
QListView#TestList, QListView#ExportTestList {{
    background: {s["well"]};
    border: 1px solid {s["border"]};
    border-radius: 8px;
    padding: 4px;
    color: {s["text"]};
    selection-background-color: {s["mode"]};
    selection-color: #FFFFFF;
    outline: none;
}}
QListView#TestList::item, QListView#ExportTestList::item {{
    padding: 2px 6px;
}}
/* ---- current-view strip (built by CurrentViewStrip, same tokens) ---- */
QWidget#currentViewStrip {{
    background: {s["card"]};
    border: 1px solid {s["border"]};
    border-radius: 10px;
}}
QWidget#currentViewStrip QLabel#stripHeader {{
    color: {s["muted"]};
    font-size: 11px;
    font-weight: bold;
    letter-spacing: 1px;
}}
QWidget#currentViewStrip QLabel#stripCaption {{
    color: {s["muted"]};
    font-size: 11px;
}}
/* pills: height comes from CurrentViewStrip (>= 24px) so radius 12px
   always stays below half the height — a larger radius makes Qt 5 fall
   back to square corners */
QLabel#stripChip {{
    background: {s["pill"]};
    color: {s["text"]};
    border: 1px solid {s["pill_border"]};
    border-radius: 12px;
    padding: 0px 12px;
    font-size: 11px;
}}
QLabel#stripChip[class="mode"] {{
    background: {s["mode"]};
    color: #FFFFFF;
    border: 1px solid {s["mode"]};
}}
/* ---- compact buttons: pick, clear, browse, All/None ---- */
QPushButton#Addbutton, QPushButton#AddAllbutton, QPushButton#Removebutton,
QPushButton#RemoveAllbutton, QPushButton#waferAll, QPushButton#waferNone,
QPushButton#contentAll, QPushButton#contentNone,
QToolButton#Clear, QToolButton#toolButton {{
    background: {s["pill"]};
    color: {s["text"]};
    border: 1px solid {s["pill_border"]};
    border-radius: 8px;
    padding: 4px 12px;
}}
QPushButton#Addbutton:hover, QPushButton#AddAllbutton:hover,
QPushButton#Removebutton:hover, QPushButton#RemoveAllbutton:hover,
QPushButton#waferAll:hover, QPushButton#waferNone:hover,
QPushButton#contentAll:hover, QPushButton#contentNone:hover,
QToolButton#Clear:hover, QToolButton#toolButton:hover {{
    border: 1px solid {s["mode"]};
}}
/* unavailable controls (Modern-only options with Modern format off, or
   the wafer controls with the section inactive): visibly muted, not only
   blocked — no hover accent either */
QPushButton#Addbutton:disabled, QPushButton#AddAllbutton:disabled,
QPushButton#Removebutton:disabled, QPushButton#RemoveAllbutton:disabled,
QPushButton#waferAll:disabled, QPushButton#waferNone:disabled,
QPushButton#contentAll:disabled, QPushButton#contentNone:disabled,
QToolButton#Clear:disabled, QToolButton#toolButton:disabled {{
    background: transparent;
    color: {s["muted"]};
    border: 1px solid {s["border"]};
}}
/* checkboxes: Qt's NATIVE indicator (a drawn check mark that follows the
   palette). A custom ::indicator rule without an :checked image renders a
   blank square — that hid every sheet label in the first render. */
QCheckBox {{
    color: {s["text"]};
    spacing: 8px;
}}
QCheckBox:disabled {{
    color: {s["muted"]};
}}
QCheckBox::indicator {{
    width: 16px;
    height: 16px;
}}
/* the two list sub-groups ("Available" / "Export list · N selected"):
   their titles sit ABOVE the well, never over the rows */
QGroupBox {{
    border: none;
    background: transparent;
    margin-top: 0px;
    padding-top: 4px;
    font-weight: bold;
    color: {s["text"]};
}}
QGroupBox:disabled {{
    color: {s["muted"]};
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 0px;
    padding: 2px 0px 4px 0px;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: {s["pill_border"]};
    border-radius: 5px;
    min-height: 24px;
}}
QScrollBar::add-line, QScrollBar::sub-line {{
    height: 0;
}}
QScrollBar::add-page, QScrollBar::sub-page {{
    background: none;
}}
QToolTip {{
    color: {s["text"]};
    background: {s["pill"]};
    border: 1px solid {s["border"]};
}}
"""


def style_export_dialog(dialog) -> None:
    """Theme-aware styling for the single-page Export dialog (issue #102,
    mockup-faithful): flat cards, wells, pills. Re-running after a theme
    switch re-resolves the tokens for the new mode."""
    dialog.setStyleSheet(export_dialog_qss(resolve_theme_mode()))

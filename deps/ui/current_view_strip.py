#
# current_view_strip.py - STDF Viewer
#
# Author: falbany
# Created Date: Dec 30 2026
# -----
# Last Modified: Dec 30 2026
# Modified By: falbany
# -----
# Copyright (c) 2026 falbany
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
#
"""CurrentViewStrip — the read-only "Exporting — current view" chip bar (#102).

One reusable widget for every dialog in the Export menu (Excel Report now;
STDF File #90 and Device States #24 later): it *displays* the DUT-level
export contract instead of only documenting it. Gray pill chips = the
population actually in view (the DUTs the charts render); accent pill
chips = active modes (only when active). Nothing here is editable — the
caption points at the Filters panel as the single place to change it.

Styling lives in the host dialog's stylesheet
(``theme.export_dialog_qss`` — palette tokens per theme mode): the card,
the pills and the caption re-resolve on a live theme switch because the
host re-applies its stylesheet; this widget carries no private QSS.

Contract (design doc, "Reusable widget: the current-view strip"):
- One input: `set_summary(dict)` with `{"population": [str], "modes": [str]}`.
- Tests and wafers are NEVER strip chips (dialog-local per export).
- Refresh on show: dialogs are created once and re-shown, so callers must
  call `set_summary` again on every open (`summarize_window_state` builds
  the dict from any object exposing the Filters-panel getters).
"""

from PyQt5 import QtCore, QtWidgets

from deps.dut_supersede import ResultMode, SupersedeMode

STRIP_CAPTION = "Follows the Filters panel — change filters in the main window"
STRIP_HEADER = "EXPORTING — CURRENT VIEW (DUTs)"


def _format_index_selection(label: str, values: list[int], all_sentinel: int = -1) -> str:
    """`[-1]` → "All sites"; `[0,1,2,3]` → "Sites 0-3"; `[0,3]` → "Sites 0, 3";
    `[]` → "Sites: none"."""
    noun = label.lower()
    if not values:
        return f"{label}: none"
    if values == [all_sentinel]:
        return f"All {noun}"
    sorted_vals = sorted(values)
    if len(sorted_vals) == 1:
        return f"{label} {sorted_vals[0]}"
    consecutive = all(b - a == 1 for a, b in zip(sorted_vals, sorted_vals[1:], strict=False))
    if consecutive:
        return f"{label} {sorted_vals[0]}-{sorted_vals[-1]}"
    return f"{label} " + ", ".join(str(v) for v in sorted_vals)


def summarize_window_state(win) -> dict:
    """Build the strip's summary dict from any object exposing the
    Filters-panel getters (`getCheckedFiles/Sites/Heads/Temperatures`,
    `getSupersedeMode`, `getResultMode`, `isExcludeAborted`).

    Population chips: files, sites, heads, temperatures (omitted when the
    temperature selection is inactive, i.e. the getter returns `None`).
    Mode chips, fixed order, only when active: Latest Only · Pass only /
    Fail only · Exclude Aborted. KEEP_ALL supersede renders no chip (it is
    a bookkeeping mode, not a visible filter). Temperatures keep the
    getter's order — it owns the sort semantics (temperature_sort_key).
    """
    population = []

    files = win.getCheckedFiles()
    population.append(f"{len(files)} files" if files else "Files: none")

    population.append(_format_index_selection("Sites", win.getCheckedSites()))

    heads = win.getCheckedHeads()
    population.append(
        f"{len(heads)} head" if len(heads) == 1 else _format_index_selection("Heads", heads)
    )

    temps = win.getCheckedTemperatures()
    if temps is not None:
        population.append("Temps: " + ", ".join(str(t) for t in temps))

    modes = []
    if win.getSupersedeMode() == SupersedeMode.LATEST_ONLY:
        modes.append("Latest Only")
    if win.getResultMode() == ResultMode.PASS_ONLY:
        modes.append("Pass only")
    elif win.getResultMode() == ResultMode.FAIL_ONLY:
        modes.append("Fail only")
    if win.isExcludeAborted():
        modes.append("Exclude Aborted")

    return {"population": population, "modes": modes}


class CurrentViewStrip(QtWidgets.QWidget):
    """The read-only chip bar. Refresh via `set_summary` on every dialog
    open — the dialogs are created once and re-shown."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("currentViewStrip")
        self.setToolTip(
            "Read-only snapshot of the DUTs in the current view.\n"
            "Change the selection or filters in the main window —\n"
            "the export mirrors the same state."
        )
        # a plain-QWidget subclass ignores QSS background/border unless it
        # paints the styled background itself — this IS the strip card
        self.setAttribute(QtCore.Qt.WA_StyledBackground, True)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(5)

        self.header = QtWidgets.QLabel(STRIP_HEADER, self)
        self.header.setObjectName("stripHeader")
        layout.addWidget(self.header)

        self.chipRow = QtWidgets.QWidget(self)
        self.chipRow.setObjectName("stripChips")
        self.chipLayout = QtWidgets.QHBoxLayout(self.chipRow)
        self.chipLayout.setContentsMargins(0, 0, 0, 0)
        self.chipLayout.setSpacing(6)
        layout.addWidget(self.chipRow)

        self.caption = QtWidgets.QLabel(STRIP_CAPTION, self)
        self.caption.setObjectName("stripCaption")
        layout.addWidget(self.caption)

    def set_summary(self, summary: dict):
        """Render one gray pill per population chip and one accent pill per
        mode chip, replacing any previous chips."""
        while self.chipLayout.count():
            item = self.chipLayout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                # detach from the parent first so the widget leaves
                # findChildren() immediately (deleteLater alone lingers)
                widget.setParent(None)
                widget.deleteLater()

        # population chips left, active modes pushed to the right
        for text in summary.get("population", []):
            self.chipLayout.addWidget(self._make_chip(text, "population"))
        self.chipLayout.addStretch(1)
        for text in summary.get("modes", []):
            self.chipLayout.addWidget(self._make_chip(text, "mode"))

    def _make_chip(self, text: str, kind: str) -> QtWidgets.QLabel:
        """One pill label, styled by the host dialog's stylesheet through
        its dynamic `class` property. The repolish is required because Qt
        evaluates property selectors before `setProperty` runs — without
        it a `[class="mode"]` rule never matches and mode chips render as
        plain outlined pills."""
        chip = QtWidgets.QLabel(text, self.chipRow)
        chip.setObjectName("stripChip")
        chip.setProperty("class", kind)
        # fixed pill height: border-radius 12px needs at least 24px of
        # height, otherwise Qt 5 draws square corners (live-use report)
        chip.setMinimumHeight(24)
        chip.setAlignment(QtCore.Qt.AlignCenter)
        chip.style().unpolish(chip)
        chip.style().polish(chip)
        return chip

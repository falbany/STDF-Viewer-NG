#
# customQtClass.py - STDF Viewer
#
# Author: noonchen - chennoon233@foxmail.com
# Created Date: May 26th 2021
# -----
# Last Modified: Sat Oct 10 2026
# Modified By: noonchen
# -----
# Copyright (c) 2021 noonchen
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


import contextlib
import re
from enum import IntEnum

import numpy as np
from PyQt5 import QtCore, QtGui, QtSql, QtWidgets
from PyQt5.QtCore import QAbstractProxyModel, QModelIndex, QSortFilterProxyModel, Qt
from PyQt5.QtWidgets import QStyledItemDelegate

from deps.dut_supersede import resolve_superseded_flag_text
from deps.SharedSrc import (
    FAIL_DUT_COLOR,
    OVRD_DUT_COLOR,
    REC,
    UNKN_DUT_COLOR,
    WHITE_COLOR,
    dut_flag_parser,
    getProperFontColor,
    getSetting,
    isPass,
    mirDict,
    mirFieldNames,
    return_state_parser,
    test_flag_parser,
)
from deps.temperature import format_temperature_label  # fork(falbany) issue #30
from deps.theme import (
    SELECTION_TINT,  # fork(falbany): issue #52 — themed selection highlight
    chip_palette,  # fork(falbany): issue #70 — Cp/Cpk chip tints
)

_EMPTY_INDEX = QModelIndex()


class StyleDelegateForTable_List(QStyledItemDelegate):
    """
    Customize highlight style for ListView & TableView
    """

    def __init__(self, parent):
        super().__init__()
        self.parentWidget = parent
        self.highlightColor = QtGui.QColor(SELECTION_TINT)  # fork(falbany): issue #52

    def applySelectionMix(self, option: QtWidgets.QStyleOptionViewItem, index):
        """issue #70: the selected+active highlight-mix block, split out so
        the stats-table subclasses reuse it before their custom paints."""
        if (
            option.state & QtWidgets.QStyle.StateFlag.State_Selected
            and option.state & QtWidgets.QStyle.StateFlag.State_Active
        ):
            # get foreground color
            fg = self.getColor(index, isBG=False)
            # get background color
            bg = self.getColor(index, isBG=True)
            # set highlight color
            if fg:
                # if fg is None, do not set color
                option.palette.setColor(
                    QtGui.QPalette.ColorRole.HighlightedText, self.mixColors(fg)
                )
            option.palette.setColor(QtGui.QPalette.ColorRole.Highlight, self.mixColors(bg))

    def paint(self, painter, option: QtWidgets.QStyleOptionViewItem, index):
        # this line causes text color flicking
        # self.initStyleOption(option, index)
        self.applySelectionMix(option, index)
        QStyledItemDelegate.paint(self, painter, option, index)

    def getColor(self, index: QModelIndex, isBG=True):
        model = self.parentWidget.model()
        dataRole = Qt.ItemDataRole.BackgroundRole if isBG else Qt.ItemDataRole.ForegroundRole

        # TableView
        if isinstance(self.parentWidget, QtWidgets.QTableView):
            if isinstance(
                model, (QSortFilterProxyModel, FlippedProxyModel, NormalProxyModel)
            ):  # dut data table
                # proxy model
                sourceIndex = model.mapToSource(index)
                return model.sourceModel().data(sourceIndex, dataRole)

            elif isinstance(
                model, (TestDataTableModel, TestStatisticTableModel, BinWaferTableModel)
            ):  # bin/wafer table
                # abstract table model
                return model.data(index, dataRole)

        # ListView
        if isinstance(self.parentWidget, QtWidgets.QListView) and isinstance(
            model, QSortFilterProxyModel
        ):
            # all of listView uses proxyModel
            sourceIndex = model.mapToSource(index)
            return model.sourceModel().data(sourceIndex, dataRole)

        return None

    def mixColors(self, src) -> QtGui.QColor:
        if isinstance(src, QtGui.QColor):
            r = int(src.red() * 0.7 + self.highlightColor.red() * 0.3)
            g = int(src.green() * 0.7 + self.highlightColor.green() * 0.3)
            b = int(src.blue() * 0.7 + self.highlightColor.blue() * 0.3)
            return QtGui.QColor(r, g, b)
        else:
            return self.highlightColor


def band_for_value(text, threshold: float) -> "str | None":
    """issue #70: the Cp/Cpk chip band for one rendered cell value.

    ``"bad"`` below min(1.0, threshold) — a lenient ``cpk_thrsh`` is never
    overridden by the hard 1.0 ceiling; ``"warn"`` below the threshold;
    ``"ok"`` otherwise. ``"N/A"``/``"∞"``/unparsable values get no chip."""
    f = _parse_float_or_none(str(text)) if text is not None else None
    if f is None:
        return None
    if f < min(1.0, threshold):
        return "bad"
    if f < threshold:
        return "warn"
    return "ok"


def _paintCellBackdrop(delegate, painter, option, index) -> QtWidgets.QStyleOptionViewItem:
    """issue #70 shared recipe: mix the selection highlight, then draw the
    item background/chrome WITHOUT text, returning the prepared option for
    custom foreground painting."""
    delegate.applySelectionMix(option, index)
    opt = QtWidgets.QStyleOptionViewItem(option)
    delegate.initStyleOption(opt, index)
    opt.text = ""
    style = opt.widget.style() if opt.widget else QtWidgets.QApplication.style()
    style.drawControl(
        QtWidgets.QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget
    )
    return opt


def paint_row_separator(painter, option: QtWidgets.QStyleOptionViewItem) -> None:
    """issue #70: the stats table's 1 px bottom hairline, palette(mid).

    Qt has no horizontal-only grid pen (``setGridStyle`` styles BOTH grid
    directions), so the grid is off and every stats delegate draws its own
    row line — the gridline approach shipped in the first cut crashed
    startup on the non-existent ``Qt.PenStyle.Underline``."""
    painter.save()
    painter.setPen(QtGui.QPen(option.palette.color(QtGui.QPalette.ColorRole.Mid), 1))
    painter.drawLine(
        option.rect.left(), option.rect.bottom(), option.rect.right(), option.rect.bottom()
    )
    painter.restore()


class StatsRowDelegate(StyleDelegateForTable_List):
    """issue #70: dataTable's default delegate — the shared selection
    behaviour, text paint, then the row hairline (review wave I-3: ONLY in
    identity mode — the bwmodel tabs keep their default grid, per the
    anti-goal that they never regress). Only dataTable gets this class; the
    four other views keep the plain base."""

    def paint(self, painter, option: QtWidgets.QStyleOptionViewItem, index):
        self.applySelectionMix(option, index)
        QStyledItemDelegate.paint(self, painter, option, index)
        if getattr(index.model(), "has_identity", False):
            paint_row_separator(painter, option)


class StatsIdentityDelegate(StyleDelegateForTable_List):
    """issue #70: the two-line identity cell of the synthesized Test column.

    Line 1 (``num · name``) semibold in palette(text); line 2 (the muted
    ``Head 1 · All Sites · File 0`` segments from IDENTITY_LINE2_ROLE) one
    step smaller in palette(mid). Both lines are SIZED FROM THE ROW: pixel
    fonts derived from the rect height (user report — point-size fonts at
    large app-font settings overflowed the 34 px row and collided with the
    next row), the layout is vertically centred, and the paint is clipped
    to the cell."""

    def paint(self, painter, option: QtWidgets.QStyleOptionViewItem, index):
        opt = _paintCellBackdrop(self, painter, option, index)
        line1 = index.data(Qt.ItemDataRole.DisplayRole) or ""
        line2 = index.data(IDENTITY_LINE2_ROLE) or ""

        inner = opt.rect.height() - 2
        # user ruling: line 1 read far larger than body text — keep it at
        # body scale with a clearly smaller muted second line
        line1_px = max(9, round(inner * 0.44))
        line2_px = max(7, round(inner * 0.28))
        font1 = QtGui.QFont(opt.font)
        font1.setPixelSize(line1_px)
        font1.setWeight(QtGui.QFont.DemiBold)
        small = QtGui.QFont(opt.font)
        small.setPixelSize(line2_px)
        fm1 = QtGui.QFontMetrics(font1)
        fm2 = QtGui.QFontMetrics(small)

        elide = Qt.TextElideMode.ElideRight
        rect = opt.rect.adjusted(8, 0, -8, 0)
        text1 = fm1.elidedText(line1, elide, rect.width())
        text2 = fm2.elidedText(line2, elide, rect.width())

        painter.save()
        painter.setClipRect(opt.rect)
        top = opt.rect.top() + (opt.rect.height() - line1_px - 2 - line2_px) // 2
        painter.setFont(font1)
        painter.setPen(opt.palette.color(QtGui.QPalette.ColorRole.Text))
        painter.drawText(rect.left(), top + fm1.ascent(), text1)
        painter.setFont(small)
        # polish round: palette(mid) sat too close to the row background —
        # the palette's Disabled text ink is one step brighter in the dark
        # theme and darker (more contrast) in the light theme
        painter.setPen(
            opt.palette.color(
                QtGui.QPalette.ColorGroup.Disabled,
                QtGui.QPalette.ColorRole.Text,
            )
        )
        painter.drawText(rect.left(), top + line1_px + 2 + fm2.ascent(), text2)
        painter.restore()
        paint_row_separator(painter, option)


class StatsCpkDelegate(StyleDelegateForTable_List):
    """issue #70: the Cp/Cpk value rendered as a tinted pill that always
    prints its number. Bands come from band_for_value; colours from
    theme.chip_palette() (None threshold → the live ``cpk_thrsh`` setting
    at paint time). ``N/A``/``∞`` fall back to the plain base paint."""

    INSET = 6
    PAD_X = 9

    def __init__(self, parent, threshold: "float | None" = None):
        super().__init__(parent)
        self.threshold = threshold

    def setThreshold(self, threshold: float):
        self.threshold = threshold

    @staticmethod
    def _chip_text(text: "str | None") -> str:
        """Uniform chip precision (issue #70 polish): never fewer than 2
        decimals — "2" renders "2.00" — while a higher-precision float
        format is preserved verbatim."""
        f = _parse_float_or_none(str(text)) if text is not None else None
        if f is None:
            return str(text)
        decimals = len(str(text).partition(".")[2])
        return f"{f:.{max(decimals, 2)}f}"

    def paint(self, painter, option: QtWidgets.QStyleOptionViewItem, index):
        value = self._chip_text(index.data(Qt.ItemDataRole.DisplayRole))
        thr = self.threshold if self.threshold is not None else getSetting().gen.cpk_thrsh
        band = band_for_value(value, thr)
        if band is None:
            QStyledItemDelegate.paint(self, painter, option, index)
            paint_row_separator(painter, option)
            return

        opt = _paintCellBackdrop(self, painter, option, index)
        fm = QtGui.QFontMetrics(opt.font)
        pill_h = fm.height() + 2
        pill_w = fm.horizontalAdvance(value) + 2 * self.PAD_X
        rect = opt.rect
        pill = QtCore.QRect(
            rect.right() - self.INSET - pill_w,
            rect.center().y() - pill_h // 2,
            pill_w,
            pill_h,
        )
        bg, fg = chip_palette()[band]
        painter.save()
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(bg)
        painter.drawRoundedRect(pill, pill_h // 2, pill_h // 2)
        painter.setPen(fg)
        painter.setFont(opt.font)
        painter.drawText(pill, Qt.AlignmentFlag.AlignCenter, value)
        painter.restore()
        paint_row_separator(painter, option)


def getHS(text: str):
    seglist = text.split(" ")
    head, site = [int(ele) for ele in seglist if ele.isdigit()]
    return head << 8 | site


class DutTableColIndex(IntEnum):
    DutIndex = 0
    FileID = 1
    PartID = 2
    PartText = 3
    HeadSite = 4
    TestCount = 5
    TestTime = 6
    HBIN = 7
    SBIN = 8
    WaferID = 9
    XYCOORD = 10
    DutFlag = 11
    Temperature = 12  # fork(falbany) issue #30: model-inserted, split-only


class FileFilterProxyModel(QSortFilterProxyModel):
    """
    Filter the rows of a model by the file id stored in one of its columns.
    """

    def __init__(self, parent=None, fileIdColumn: int = 0):
        super().__init__(parent)
        self.fileIdColumn = fileIdColumn
        # None means no file filter, an empty set matches nothing
        self.fileFilterSet: set | None = None

    def setSelectedFiles(self, selFiles: list | None):
        """
        set file filter.
        ``None`` means no file filter, show all rows;
        empty set means no rows will match.
        """
        self.fileFilterSet = None if selFiles is None else set(selFiles)
        self.invalidateFilter()

    def filterAcceptsRow(self, source_row: int, source_parent: QtCore.QModelIndex) -> bool:
        if self.fileFilterSet is not None:
            fidIndex = self.sourceModel().index(source_row, self.fileIdColumn, source_parent)
            fid = int(self.sourceModel().data(fidIndex, Qt.ItemDataRole.DisplayRole))
            if fid not in self.fileFilterSet:
                return False

        return True


class DutSortFilter(FileFilterProxyModel):
    def __init__(self, parent=None):
        super().__init__(parent, fileIdColumn=DutTableColIndex.FileID)
        self.hsFilterString = QtCore.QRegularExpression(r".*")
        self.excludedDuts: dict[int, set[int]] | None = None

    def lessThan(self, left: QModelIndex, right: QModelIndex) -> bool:
        if left.column() == right.column():
            # get text in the cell
            textLeft = self.sourceModel().data(left, Qt.ItemDataRole.DisplayRole)
            textRight = self.sourceModel().data(right, Qt.ItemDataRole.DisplayRole)
            try:
                match left.column():
                    case DutTableColIndex.FileID | DutTableColIndex.PartID:
                        # sort file id || part id
                        return int(textLeft) < int(textRight)

                    case DutTableColIndex.HeadSite:
                        # sort head - site
                        return getHS(textLeft) < getHS(textRight)

                    case DutTableColIndex.TestCount:
                        # sort test count
                        return int(textLeft) < int(textRight)

                    case DutTableColIndex.TestTime:
                        # sort test time
                        return int(textLeft.strip("ms")) < int(textRight.strip("ms"))

                    case DutTableColIndex.HBIN | DutTableColIndex.SBIN:
                        # sort hbin / sbin
                        return int(textLeft.split(" ")[-1]) < int(textRight.split(" ")[-1])

                    case DutTableColIndex.Temperature:
                        # fork(falbany) issue #30: numeric sort of the raw
                        # °C values; blanks (unresolved) fall through to
                        # the default string compare below
                        return float(textLeft) < float(textRight)

            except ValueError:
                # use default string compare
                pass

        return super().lessThan(left, right)

    def updateHeadsSites(self, selHeads: list, selSites: list):
        if len(selHeads) != 0 and len(selSites) != 0:
            headNums = "|".join([str(i) for i in selHeads])

            if -1 in selSites:
                self.hsFilterString.setPattern(
                    rf"\b[A-Za-z]+\s({headNums})\s-\s[A-Za-z]+\s[0-9]+\b"
                )
            else:
                siteNums = "|".join([str(i) for i in selSites])
                self.hsFilterString.setPattern(
                    rf"\b[A-Za-z]+\s({headNums})\s-\s[A-Za-z]+\s({siteNums})\b"
                )
        else:
            # https://stackoverflow.com/a/56074681/10490375
            # do not match anything
            self.hsFilterString.setPattern("$-")

        self.invalidateFilter()

    def setExcludedDuts(self, excluded_duts: dict[int, set[int]] | None):
        """
        Hide superseded `(fid, dutIndex)` rows when Latest Only is enabled;
        ``None`` disables the exclusion filter.
        """
        self.excludedDuts = excluded_duts
        self.invalidateFilter()

    def filterAcceptsRow(self, source_row: int, source_parent: QtCore.QModelIndex) -> bool:
        hsIndex = self.sourceModel().index(source_row, DutTableColIndex.HeadSite, source_parent)

        hsMatched = self.hsFilterString.match(
            self.sourceModel().data(hsIndex, Qt.ItemDataRole.DisplayRole)
        ).hasMatch()

        if not hsMatched:
            return False

        if self.excludedDuts:
            fidIndex = self.sourceModel().index(source_row, DutTableColIndex.FileID, source_parent)
            dutIndex = self.sourceModel().index(
                source_row, DutTableColIndex.DutIndex, source_parent
            )
            fid = int(self.sourceModel().data(fidIndex, Qt.ItemDataRole.DisplayRole))
            dut = int(self.sourceModel().data(dutIndex, Qt.ItemDataRole.DisplayRole))
            if dut in self.excludedDuts.get(fid, ()):
                return False

        return super().filterAcceptsRow(source_row, source_parent)


class FlippedProxyModel(QAbstractProxyModel):
    """
    For transposing tableView display, modified from:
    https://www.howtobuildsoftware.com/index.php/how-do/bgJv/pyqt-pyside-qsqltablemodel-qsqldatabase-qsqlrelationaltablemodel-with-qsqlrelationaldelegate-not-working-behind-qabstractproxymodel
    """

    def __init__(self, parent=None):
        super().__init__(parent)

    def mapFromSource(self, index):
        return self.createIndex(index.column(), index.row())

    def mapToSource(self, index):
        return self.sourceModel().index(index.column(), index.row(), QModelIndex())

    def columnCount(self, parent=_EMPTY_INDEX):
        return self.sourceModel().rowCount(parent)

    def rowCount(self, parent=_EMPTY_INDEX):
        return self.sourceModel().columnCount(parent)

    def index(self, row, column, parent=_EMPTY_INDEX):
        return self.createIndex(row, column)

    def parent(self, index):
        return QModelIndex()

    def data(self, index, role):
        return self.sourceModel().data(self.mapToSource(index), role)

    def item(self, row, column) -> QtGui.QStandardItem:
        return self.sourceModel().item(column, row)

    def headerData(self, section, orientation, role):
        if orientation == Qt.Horizontal:
            return self.sourceModel().headerData(section, Qt.Vertical, role)
        if orientation == Qt.Vertical:
            return self.sourceModel().headerData(section, Qt.Horizontal, role)


# For normal tableView display
class NormalProxyModel(FlippedProxyModel):
    def __init__(self, parent=None):
        super().__init__(parent)

    def mapFromSource(self, index):
        return self.createIndex(index.row(), index.column())

    def mapToSource(self, index):
        return self.sourceModel().index(index.row(), index.column(), QModelIndex())

    def columnCount(self, parent=_EMPTY_INDEX):
        return self.sourceModel().columnCount(parent)

    def rowCount(self, parent=_EMPTY_INDEX):
        return self.sourceModel().rowCount(parent)

    def headerData(self, section, orientation, role):
        return self.sourceModel().headerData(section, orientation, role)


class ColorSqlQueryModel(QtSql.QSqlQueryModel):
    def __init__(self, parent) -> None:
        super().__init__(parent)
        self.keepAllSuperseded: bool = False
        # fork(falbany) issue #30: model-inserted Temperature column
        # (split-only). The resolver maps (fid, part_id) -> °C; the cache
        # keys on (fid, part_id) since Part IDs repeat heavily in
        # re-measured files. The DUT Flag column index is EXPLICIT (not
        # columnCount()-1) because the inserted column breaks that
        # assumption.
        self.temperatureEnabled: bool = False
        self.temperatureResolver = None
        self._temperatureCache: dict[tuple[int, str], str] = {}

    def setKeepAllSuperseded(self, enabled: bool) -> None:
        if self.keepAllSuperseded == enabled:
            return
        self.keepAllSuperseded = enabled
        rows = self.rowCount()
        cols = self.columnCount()
        if rows > 0 and cols > 0:
            self.dataChanged.emit(self.index(0, 0), self.index(rows - 1, cols - 1))

    def setTemperatureEnabled(self, enabled: bool) -> None:
        """Show/hide the model-inserted Temperature column (issue #30).
        `setQuery` resets the model, so the column is re-inserted there."""
        self.temperatureEnabled = enabled

    def setTemperatureResolver(self, resolver) -> None:
        """Install `(fid, part_id) -> float °C | None` (issue #30)."""
        self.temperatureResolver = resolver

    def resetTemperatureCache(self) -> None:
        """Drop the per-(fid, part_id) resolution cache — required on a
        live custom-regex change so the column re-resolves."""
        self._temperatureCache.clear()

    def setQuery(self, *args) -> None:
        super().setQuery(*args)
        if self.temperatureEnabled:
            # append the virtual Temperature column after every reset
            self.insertColumn(int(DutTableColIndex.Temperature))

    def headerData(
        self,
        section: int,
        orientation: QtCore.Qt.Orientation,
        role: int = QtCore.Qt.ItemDataRole.DisplayRole,
    ):
        if (
            self.temperatureEnabled
            and orientation == QtCore.Qt.Orientation.Horizontal
            and section == int(DutTableColIndex.Temperature)
            and role == QtCore.Qt.ItemDataRole.DisplayRole
        ):
            return "Temperature"
        return super().headerData(section, orientation, role)

    def _temperatureDisplay(self, index: QtCore.QModelIndex):
        """The raw numeric °C of one row (blank when unresolved), cached
        per (fid, part_id) — matches the exporter's Temperature metadata
        row semantics."""
        fidIndex = super().index(index.row(), int(DutTableColIndex.FileID))
        pidIndex = super().index(index.row(), int(DutTableColIndex.PartID))
        fid = super().data(fidIndex, QtCore.Qt.ItemDataRole.DisplayRole)
        pid = super().data(pidIndex, QtCore.Qt.ItemDataRole.DisplayRole)
        key = (int(fid) if fid is not None else -1, str(pid) if pid is not None else "")
        cached = self._temperatureCache.get(key)
        if cached is not None:
            return cached
        resolved = ""
        if self.temperatureResolver is not None:
            temp = self.temperatureResolver(key[0], pid)
            if temp is not None:
                resolved = format_temperature_label(float(temp))
        self._temperatureCache[key] = resolved
        return resolved

    def data(self, index: QtCore.QModelIndex, role: int):
        if role == QtCore.Qt.ItemDataRole.TextAlignmentRole:
            # change default aligment to center
            return QtCore.Qt.AlignmentFlag.AlignCenter

        # fork(falbany) issue #30: the virtual Temperature column resolves
        # its own display and never carries the flag coloring below
        if self.temperatureEnabled and index.column() == int(DutTableColIndex.Temperature):
            if role == QtCore.Qt.ItemDataRole.DisplayRole:
                return self._temperatureDisplay(index)
            return None

        if (
            self.keepAllSuperseded
            and role == QtCore.Qt.ItemDataRole.DisplayRole
            and index.column() == int(DutTableColIndex.DutFlag)
        ):
            raw = super().data(index, role)
            return resolve_superseded_flag_text(raw)

        if (
            role == QtCore.Qt.ItemDataRole.ForegroundRole
            or role == QtCore.Qt.ItemDataRole.BackgroundColorRole
            or role == QtCore.Qt.ItemDataRole.ToolTipRole
        ):
            # set row background, font color and tooltips according to flag status

            # get dut flag string from the (explicit) DUT Flag column —
            # NOT columnCount()-1: the Temperature column is appended
            # after it when the split is active (issue #30)
            dutFlagIndex = super().index(index.row(), int(DutTableColIndex.DutFlag))
            dutFlag = super().data(dutFlagIndex, QtCore.Qt.ItemDataRole.DisplayRole)
            if self.keepAllSuperseded:
                dutFlag = resolve_superseded_flag_text(dutFlag)
            if isinstance(dutFlag, str):
                if role == QtCore.Qt.ItemDataRole.ForegroundRole:
                    if dutFlag.startswith("Fail") or dutFlag.startswith("Supersede"):
                        # set to font color to white
                        return QtGui.QColor(WHITE_COLOR)

                elif role == QtCore.Qt.ItemDataRole.BackgroundColorRole:
                    # mark fail row as red
                    if dutFlag.startswith("Fail"):
                        return QtGui.QColor(FAIL_DUT_COLOR)
                    # mark superseded row as gray
                    elif dutFlag.startswith("Supersede"):
                        return QtGui.QColor(OVRD_DUT_COLOR)
                    # mark unknown as orange
                    elif dutFlag.startswith("Unknown"):
                        return QtGui.QColor(UNKN_DUT_COLOR)

                elif role == QtCore.Qt.ItemDataRole.ToolTipRole:
                    if not dutFlag.startswith("Pass"):
                        # get flag number
                        flag_str = dutFlag.split("-")[-1]
                        tip = dut_flag_parser(flag_str)
                        if dutFlag.startswith("Supersede"):
                            tip = "This dut is replaced by other dut\n" + tip
                        return tip

                else:
                    pass
        # return original data otherwise
        return super().data(index, role)


class DatalogSqlQueryModel(QtSql.QSqlQueryModel):
    def __init__(self, parent, fontsize: int) -> None:
        super().__init__(parent)
        self.defaultFont = QtGui.QFont()
        self.defaultFont.setPointSize(fontsize)

    def data(self, index: QtCore.QModelIndex, role: int):
        if role == QtCore.Qt.ItemDataRole.TextAlignmentRole:
            if index.column() == 2:
                # left align `Value` column for better display
                return QtCore.Qt.AlignmentFlag.AlignLeft
            else:
                # change default aligment to center
                return QtCore.Qt.AlignmentFlag.AlignCenter

        if role == QtCore.Qt.ItemDataRole.FontRole:
            # set default font and size
            return self.defaultFont

        # return original data otherwise
        return super().data(index, role)


class TestDataTableModel(QtCore.QAbstractTableModel):
    """
    Model for TestDataTable and DutDataTable
    """

    def __init__(self):
        super().__init__()
        self.testData = {}
        self.testInfo = {}
        self.dutIndMap = {}
        self.dutInfoMap = {}
        self.hheader_base = []
        self.vheader_base = []
        self.testLists = []
        self.vheader_ext = []
        self.font = QtGui.QFont()
        self.floatFormat = "%f"

    def setTestData(self, testData: dict):
        self.testData = testData

    def setTestInfo(self, testInfo: dict):
        self.testInfo = testInfo

    def setDutIndexMap(self, dutIndMap: dict):
        self.dutIndMap = dutIndMap

    def setDutInfoMap(self, dutInfo: dict):
        self.dutInfoMap = dutInfo

    def setHHeaderBase(self, hheaderBase: list):
        self.hheader_base = hheaderBase

    def setVHeaderBase(self, vheaderBase: list):
        self.vheader_base = vheaderBase

    def setTestLists(self, testLists: list):
        self.testLists = testLists

    def setVHeaderExt(self, vheader_ext: list):
        self.vheader_ext = vheader_ext

    def setFont(self, font: QtGui.QFont):
        self.font = font

    def setFloatFormat(self, floatFormat: str):
        self.floatFormat = floatFormat

    def data(self, index: QModelIndex, role: int):
        """
        divide table into 4 sections
        blank    | test info (limit/unit)
        ------------------------------
        dut info | test data
        """
        blankW = len(self.hheader_base)
        blankH = len(self.vheader_base)
        row, col = index.row(), index.column()

        try:
            if row < blankH:
                if col < blankW:
                    # upper left corner contains no info
                    return None
                else:
                    # upper right corner contains test info
                    return self.dataOfTestInfo(index, role)
            else:
                if col < blankW:
                    # lower left contains dut info
                    return self.dataOfDutInfo(index, role)
                else:
                    # lower right contains test data
                    return self.dataOfTestData(index, role)

        except (IndexError, KeyError):
            pass

        return None

    def dataOfTestInfo(self, index: QModelIndex, role: int):
        match role:
            case Qt.ItemDataRole.DisplayRole:
                testIndex = index.column() - len(self.hheader_base)
                infoTuple = self.testInfo[self.testLists[testIndex]]

                match index.row():
                    case 0:
                        # test number
                        return f"{infoTuple[1]:d}"
                    case 1:
                        # high limit
                        hl = infoTuple[2]
                        return "N/A" if np.isnan(hl) else self.floatFormat % hl
                    case 2:
                        # low limit
                        ll = infoTuple[3]
                        return "N/A" if np.isnan(ll) else self.floatFormat % ll
                    case 3:
                        # unit
                        return infoTuple[4]

            case Qt.ItemDataRole.BackgroundRole:
                return QtGui.QColor("#0F80FF7F")

            case Qt.ItemDataRole.TextAlignmentRole:
                return Qt.AlignmentFlag.AlignCenter

        return None

    def dataOfDutInfo(self, index: QModelIndex, role: int):
        fileStr, dutIndStr = self.vheader_ext[index.row() - len(self.vheader_base)].split(" ")
        fid = int(fileStr.strip("File"))
        dutIndex = int(dutIndStr.strip("#"))
        # dut info can be 3-element or 10-element
        # depending on which table is using this model
        dutInfoTup = self.dutInfoMap[fid][dutIndex]
        # flag string is always the last element
        flagStr = dutInfoTup[-1]
        isDutFail = flagStr.startswith("Fail")
        isDutRplc = flagStr.startswith("Supersede")
        isDutUnkn = flagStr.startswith("Unknown")

        match role:
            case Qt.ItemDataRole.DisplayRole:
                return dutInfoTup[index.column()]

            case Qt.ItemDataRole.ForegroundRole:
                if isDutFail or isDutRplc:
                    # set to font color to white
                    return QtGui.QColor(WHITE_COLOR)

            case Qt.ItemDataRole.BackgroundRole:
                if isDutFail:
                    # mark fail row as red
                    return QtGui.QColor(FAIL_DUT_COLOR)
                elif isDutRplc:
                    # mark superseded row as gray
                    return QtGui.QColor(OVRD_DUT_COLOR)
                elif isDutUnkn:
                    # mark unknown as orange
                    return QtGui.QColor(UNKN_DUT_COLOR)

            case Qt.ItemDataRole.FontRole:
                return self.font

            case Qt.ItemDataRole.TextAlignmentRole:
                return Qt.AlignmentFlag.AlignCenter

            case Qt.ItemDataRole.ToolTipRole:
                if isDutFail or isDutRplc or isDutUnkn:
                    # get flag number
                    numStr = flagStr.split("-")[-1]
                    tip = dut_flag_parser(numStr)
                    if isDutRplc:
                        tip = "This dut is replaced by other dut\n" + tip
                    return tip
        return None

    def dataOfTestData(self, index: QModelIndex, role: int):
        # get test data indexes
        test_index = index.column() - len(self.hheader_base)
        fileStr, dutIndStr = self.vheader_ext[index.row() - len(self.vheader_base)].split(" ")
        fid = int(fileStr.strip("File"))
        dutIndex = int(dutIndStr.strip("#"))
        # dict is empty if current fid doesn't contains `self.testLists[test_index]`
        data_test_file: dict = self.testData[self.testLists[test_index]][fid]
        data_ind = self.dutIndMap[fid].get(dutIndex, -1)
        emptyTest = len(data_test_file) == 0

        match role:
            case Qt.ItemDataRole.DisplayRole:
                if data_ind == -1 or emptyTest:
                    # test not exist in current file
                    return "Not Tested"

                dataList = data_test_file["dataList"]
                flagList = data_test_file["flagList"]
                data = dataList[data_ind] if data_ind < len(dataList) else np.nan
                match data_test_file["SUB_CODE"]:
                    case REC.FTR:
                        return (
                            "Not Tested"
                            if np.isnan(data) or data < 0
                            else f"Test Flag: {int(data)}"
                        )

                    case REC.PTR:
                        return "Not Tested" if np.isnan(data) else self.floatFormat % data

                    case REC.MPR:
                        # MPR
                        if dataList.size == 0:
                            # No PMR related and no test data in MPR, use test flag instead
                            flag = flagList[data_ind]
                            return "Not Tested" if flag < 0 else f"Test Flag: {flag}"
                        else:
                            return "Not Tested" if np.isnan(data) else self.floatFormat % data

            case Qt.ItemDataRole.ForegroundRole:
                # only if failed
                if (
                    data_ind != -1
                    and not emptyTest
                    and not isPass(data_test_file["flagList"][data_ind])
                ):
                    return QtGui.QColor(WHITE_COLOR)

            case Qt.ItemDataRole.BackgroundRole:
                # only if failed
                if (
                    data_ind != -1
                    and not emptyTest
                    and not isPass(data_test_file["flagList"][data_ind])
                ):
                    return QtGui.QColor(FAIL_DUT_COLOR)

            case Qt.ItemDataRole.TextAlignmentRole:
                return Qt.AlignmentFlag.AlignCenter

            case Qt.ItemDataRole.ToolTipRole:
                if data_ind == -1 or emptyTest:
                    return None

                flag = data_test_file["flagList"][data_ind]
                flagTip = test_flag_parser(flag)

                if data_test_file["SUB_CODE"] == REC.MPR:
                    RTNStat = data_test_file["stateList"][data_ind]
                    statTip = return_state_parser(RTNStat)
                    return "\n".join([t for t in [statTip, flagTip] if t])
                else:
                    return flagTip
        return None

    def flags(self, index: QModelIndex) -> Qt.ItemFlags:
        if index.row() >= len(self.vheader_base):
            # dut info + data section
            return Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled
        elif index.column() >= len(self.hheader_base):
            # test info section
            return Qt.ItemFlag.ItemIsEnabled
        else:
            return Qt.ItemFlag.NoItemFlags

    def rowCount(self, parent=None) -> int:
        return len(self.vheader_base) + len(self.vheader_ext)

    def columnCount(self, parent=None) -> int:
        # test names use as column header
        return len(self.hheader_base) + len(self.testLists)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = ...):
        if role != Qt.ItemDataRole.DisplayRole:
            return None

        try:

            def addPadding(s):
                return f"  {s}  "

            if orientation == Qt.Orientation.Horizontal:
                if section < len(self.hheader_base):
                    return addPadding(self.hheader_base[section])
                else:
                    # get test name index by minus base length
                    test_index = section - len(self.hheader_base)
                    test_name = self.testInfo[self.testLists[test_index]][0]
                    return addPadding(test_name)

            if orientation == Qt.Orientation.Vertical:
                if section < len(self.vheader_base):
                    return self.vheader_base[section]
                else:
                    ext_index = section - len(self.vheader_base)
                    return self.vheader_ext[ext_index]

        except (IndexError, KeyError):
            return ""


# ===========================================================================
# issue #70 — Test Statistics table additions
#
# Everything between this banner and ``class MergeTableModel`` belongs to the
# stats-table refresh: identity/label parsing (``parse_identity``,
# ``split_bw_label``, ``prettify_segments``), the stats model extensions
# (identity column 0, sort, alignment), the row separator, and the two
# delegates (``StatsIdentityDelegate``, ``StatsCpkDelegate``). When fixing
# or extending the table, start here; the runtime wiring lives in
# deps/panel/stats_panel.py + deps/panel/stats_toolbar.py.
# ===========================================================================


def split_bw_label(label: str) -> "tuple[str, str]":
    """Split a bwmodel vertical-header label into (line1, line2) for the
    identity column (v2 ruling, issue #70). Bin labels give the bin family
    on line 1 and the prettified scope on line 2; wafer labels prefix
    "Wafer"; correlation pairs split at " \u00d7 "."""
    if " \u00d7 " in label:
        before, after = label.split(" \u00d7 ", 1)
        return before, "\u00d7 " + after
    parts = [seg for seg in label.split(" / ") if seg]
    for i, seg in enumerate(parts):
        if seg.startswith(("Hardware Bin", "Software Bin")):
            rest = parts[:i] + parts[i + 1:]
            return seg, " \u00b7 ".join(prettify_segments(rest))
    for i, seg in enumerate(parts):
        if seg.startswith("#"):
            rest = parts[:i] + parts[i + 1:]
            return f"Wafer {seg}", " \u00b7 ".join(prettify_segments(rest))
    return label, ""


def parse_identity(label: str) -> "tuple[int, list[str]] | None":
    """Parse a stats-table vertical-header label into (test_num, segments).

    issue #70: the labels getTestStatistics builds are strictly
    ``"test_num / HeadN / All Sites|SiteN[ / FileN][ / temp]"`` — every
    segment is app-generated, so splitting on ``" / "`` is safe. Match only
    that shape; anything else (correlation, bin/wafer labels) returns None
    and the model stays in legacy single-line mode."""
    parts = label.split(" / ")
    if len(parts) < 2:
        return None
    if not parts[0].isdigit() or not parts[1].startswith("Head"):
        return None
    return int(parts[0]), parts[1:]


_PRETTIFY_WORDY = re.compile(r"^([A-Za-z]+)(\d+)$")


def prettify_segments(segments: "list[str]") -> "list[str]":
    """Head1 -> Head 1, Site3 -> Site 3, File0 -> File 0; other segments
    (All Sites, temperature labels) verbatim."""
    out = []
    for seg in segments:
        m = _PRETTIFY_WORDY.match(seg)
        out.append(f"{m.group(1)} {m.group(2)}" if m else seg)
    return out


# issue #70: per-row identity line 2 (the muted "Head 1 · All Sites · File 0"
# segment of the synthesized Test column) travels under this custom role.
IDENTITY_LINE2_ROLE = Qt.ItemDataRole.UserRole + 1


def _parse_float_or_none(text: str) -> "float | None":
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def _sort_pairs(content: list, identity: list, view_column: int, numeric_cols: set, has_identity: bool):
    """(key, original_index) pairs for one sort pass (issue #70).

    Identity column 0 keys on (test_num, name, segments); a data column keys
    per VALUE — parsable floats sort numerically as (0, float) and anything
    else ("N/A", "∞", empty) as (1, 0.0) so non-numbers pin last in BOTH
    directions; unparsable columns degrade to case-insensitive text."""
    n = len(content)
    if has_identity and view_column == 0:
        pairs = []
        for i in range(n):
            ident = identity[i]
            name = content[i][0].lower() if content[i] else ""
            if ident is None:
                pairs.append(((-1, name, ""), i))
            else:
                num, rest = ident
                pairs.append(((num, name, " / ".join(rest)), i))
        return pairs

    data_col = view_column - 1 if has_identity else view_column
    pairs = []
    for i in range(n):
        row = content[i]
        val = row[data_col] if 0 <= data_col < len(row) else ""
        f = _parse_float_or_none(val)
        if f is not None:
            pairs.append(((0, f, ""), i))
        else:
            pairs.append(((1, 0.0, str(val).lower()), i))
    return pairs


class TestStatisticTableModel(QtCore.QAbstractTableModel):
    """
    content: 2D list of strings, contains data like test num, cpk, etc.

    issue #70: when the vertical-header labels match the stats shape, the
    model enters identity mode — it synthesizes column 0 (the two-line
    "num · name" Test cell) in front of the data columns, so the view gains
    one column. BinWaferTableModel inherits but its labels never parse, so
    it stays legacy-shaped; ``uppercase_headers`` is False there so the
    Correlate headers ("Pearson r", …) keep their case.
    """

    uppercase_headers = True
    identity_label_in_hheader = False  # the "Test" label is synthesized here

    def __init__(self):
        super().__init__()
        self.content = []
        self.hheader = []
        self.vheader = []
        self._identity = []
        self.colLen = 0
        self.indexOfFail = 0
        self._numericCols: set = set()

    def setContent(self, content: list):
        self.content = content

    def setNumericColumns(self, cols: set):
        """issue #70: data-column indexes (from HHeader.index) whose cells
        right-align and sort numerically."""
        self._numericCols = set(cols)

    def sort(self, column: int, order: Qt.SortOrder):
        """issue #70: in-model sort — rows, their identity tuples and the
        raw vertical-header labels permute in tandem. Non-numeric cells pin
        last in both directions (descending reverses only the numeric
        prefix). Resets the model, so the view's selection clears."""
        if len(self.content) < 2:
            return
        self.beginResetModel()
        pairs = _sort_pairs(self.content, self._identity, column, self._numericCols, self.has_identity)
        pairs.sort(key=lambda pair: pair[0])  # stable: ties keep original order
        perm = [i for _, i in pairs]
        if order == Qt.SortOrder.DescendingOrder:
            if self.has_identity and column == 0:
                # the identity column has no pinned tail — reverse everything
                perm.reverse()
            else:
                numeric_count = 0
                for key, _ in pairs:
                    if key[0] == 0:
                        numeric_count += 1
                    else:
                        break
                if numeric_count == 0:
                    # pure text column — no pinned tail, reverse everything
                    perm.reverse()
                else:
                    # mixed numeric column — non-parsables stay pinned last
                    perm[:numeric_count] = reversed(perm[:numeric_count])
        self.content = [self.content[i] for i in perm]
        self._identity = [self._identity[i] for i in perm]
        self.vheader = [self.vheader[i] for i in perm]
        self.endResetModel()

    def setFailIndex(self, failInd: int):
        # issue #70: low-Cpk cell colouring retired — the Cp/Cpk chip
        # delegate owns that signal now; only the Fail-Num cell stays
        # model-coloured.
        self.indexOfFail = failInd

    def setColumnCount(self, colLen: int):
        self.colLen = colLen

    def setHHeader(self, hheader: list):
        self.hheader = hheader

    def setVHeader(self, vheader: list):
        self.vheader = vheader
        self._identity = [parse_identity(label) for label in vheader]

    @property
    def has_identity(self) -> bool:
        return any(ident is not None for ident in self._identity)

    def _dataCol(self, column: int) -> int:
        """Map a view column to a content column (identity mode shifts by 1)."""
        return column - 1 if self.has_identity else column

    def data(self, index: QModelIndex, role: int):
        identity_col = self.has_identity and index.column() == 0
        ident = self._identity[index.row()] if identity_col else None
        dataString = ""
        try:
            if identity_col:
                if ident is None:
                    dataString = self.vheader[index.row()]
                else:
                    dataString = self.content[index.row()][0]
            else:
                dataString: str = self.content[index.row()][self._dataCol(index.column())]
        except (IndexError, KeyError):
            return None

        if role == Qt.ItemDataRole.DisplayRole:
            if identity_col and ident is not None:
                return f"{ident[0]} · {dataString}"
            return dataString

        if role == IDENTITY_LINE2_ROLE:
            if identity_col and ident is not None:
                return " · ".join(prettify_segments(ident[1]))
            return None

        if role == Qt.ItemDataRole.ToolTipRole:
            if identity_col:
                return self.vheader[index.row()]
            return None

        if role == Qt.ItemDataRole.TextAlignmentRole:
            # issue #70: numbers right-align to their decimal point, text
            # left-aligns; the identity cell is text. Plain ints — PyQt5
            # wraps OR-ed AlignmentFlag pairs in a Qt.Alignment that some
            # consumers compare as ints.
            if (
                not (self.has_identity and index.column() == 0)
                and self._dataCol(index.column()) in self._numericCols
            ):
                return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        if role == Qt.ItemDataRole.BackgroundRole and (
            not identity_col
            and self._dataCol(index.column()) == self.indexOfFail
            and dataString != "0"
        ):
            return QtGui.QColor(FAIL_DUT_COLOR)

        if role == Qt.ItemDataRole.ForegroundRole and (
            not identity_col
            and self._dataCol(index.column()) == self.indexOfFail
            and dataString != "0"
        ):
            return QtGui.QColor(WHITE_COLOR)

        return None

    def flags(self, index: QModelIndex) -> Qt.ItemFlags:
        try:
            if self.has_identity and index.column() == 0:
                _ = self.content[index.row()]
            else:
                _ = self.content[index.row()][self._dataCol(index.column())]
            return Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled
        except (IndexError, KeyError):
            return Qt.ItemFlag.NoItemFlags

    def rowCount(self, parent=None) -> int:
        return len(self.content)

    def columnCount(self, parent=None) -> int:
        return self.colLen + 1 if self.has_identity else self.colLen

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = ...):
        if role == Qt.ItemDataRole.ToolTipRole:
            if orientation == Qt.Orientation.Vertical:
                try:
                    return self.vheader[section]
                except IndexError:
                    return None
            return None

        if role == Qt.ItemDataRole.TextAlignmentRole:
            # issue #70: header labels sit over their column's edge; stats
            # model only (bwmodel keeps the view default).
            if orientation == Qt.Orientation.Horizontal and self.uppercase_headers:
                if self.has_identity and section == 0:
                    return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                data_col = section - 1 if self.has_identity else section
                if data_col in self._numericCols:
                    return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            return None

        if role != Qt.ItemDataRole.DisplayRole:
            return None

        if orientation == Qt.Orientation.Vertical:
            try:
                return self.vheader[section]
            except IndexError:
                return ""

        if self.has_identity:
            if section == 0:
                text = "Test"
                return text.upper() if self.uppercase_headers else text
            offset = 1
        else:
            offset = 0
        try:
            text = self.hheader[section - offset]
        except IndexError:
            return ""
        return text.upper() if self.uppercase_headers else text


class BinWaferTableModel(TestStatisticTableModel):
    """
    content: 2D list of tuple ("Display String", bin_number, isHBIN),
            if bin_num is -1, indicating it's not related to HBIN or SBIN,
            use default background color,
            otherwise use HBIN or SBIN color stored in color_dict.
    """

    uppercase_headers = False  # Correlate/bin/wafer headers keep their case
    identity_label_in_hheader = True  # hheader[0] IS the identity label (bwmodel)
    _header_tips: "list[str]" = []

    def __init__(self):
        super().__init__()
        self.hbin_color = {}
        self.sbin_color = {}
        self._bw_identity = []

    def setVHeader(self, vheader: list):
        # v2 ruling (issue #70): bwmodel labels split into their own
        # two-line identity shapes (bin family / wafer id / pair halves)
        super().setVHeader(vheader)
        self._bw_identity = [split_bw_label(label) for label in vheader]

    @property
    def has_identity(self) -> bool:
        return bool(self.vheader) and any(line1 for line1, _ in self._bw_identity)

    def setHeaderTips(self, tips: "list[str]"):
        """Per-header-column tooltips (bin names for the Bin N columns)."""
        self._header_tips = list(tips)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = ...):
        if (
            orientation == Qt.Orientation.Horizontal
            and self.has_identity
            and role == Qt.ItemDataRole.DisplayRole
        ):
            # identity mode: hheader[0] labels the identity column itself
            try:
                return self.hheader[section]
            except IndexError:
                return ""
        if (
            orientation == Qt.Orientation.Horizontal
            and role == Qt.ItemDataRole.ToolTipRole
            and self._header_tips
        ):
            try:
                return self._header_tips[section] or None
            except IndexError:
                return None
        return super().headerData(section, orientation, role)

    def setColorDict(self, hbin_color: dict, sbin_color: dict):
        self.hbin_color = hbin_color
        self.sbin_color = sbin_color

    def data(self, index: QModelIndex, role: int):
        data_col = index.column() - 1 if self.has_identity else index.column()
        if self.has_identity and index.column() == 0:
            ident = self._bw_identity[index.row()] if index.row() < len(self._bw_identity) else None
            raw = self.vheader[index.row()] if index.row() < len(self.vheader) else ""
            if role == Qt.ItemDataRole.DisplayRole:
                return ident[0] if ident else raw
            if role == IDENTITY_LINE2_ROLE:
                return ident[1] if ident else None  # already joined
            if role == Qt.ItemDataRole.ToolTipRole:
                return raw
            if role == Qt.ItemDataRole.TextAlignmentRole:
                return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            return None
        try:
            item: tuple = self.content[index.row()][data_col]
        except IndexError:
            return None
        # unpack
        dataString, bin_num, isHbin = item

        if role == Qt.ItemDataRole.DisplayRole:
            return dataString

        if role == Qt.ItemDataRole.TextAlignmentRole:
            # v2 ruling: values right-align under their headers
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        if role == Qt.ItemDataRole.BackgroundRole and bin_num != -1:
            color_dict = self.hbin_color if isHbin else self.sbin_color
            return QtGui.QColor(color_dict[bin_num])

        if role == Qt.ItemDataRole.ForegroundRole and bin_num != -1:
            color_dict = self.hbin_color if isHbin else self.sbin_color
            background = QtGui.QColor(color_dict[bin_num])
            return getProperFontColor(background)

        return None


class MergeTableModel(QtCore.QAbstractTableModel):
    """
    For displaying STDF MIR records in merge panel
    Contents: dict of MIR records
    """

    def __init__(self):
        super().__init__()
        self.contents = []

    def addFiles(self, data):
        if isinstance(data, dict):
            self.contents.append(data)
        elif isinstance(data, list):
            self.contents.extend(data)
        else:
            raise TypeError("expect dict or list")

    def removeFile(self, index: int):
        with contextlib.suppress(IndexError):
            self.contents.pop(index)

    def moveFile(self, srcIndex: int, up: bool):
        if srcIndex == 0 and up:
            return
        if srcIndex == len(self.contents) - 1 and not up:
            return
        desIndex = srcIndex - 1 if up else srcIndex + 1
        src = self.contents[srcIndex]
        des = self.contents[desIndex]
        # switch
        self.contents[srcIndex] = des
        self.contents[desIndex] = src

    def getFilePaths(self) -> list:
        paths = []
        for row in range(self.rowCount()):
            paths.append(self.data(self.index(row, 0), Qt.ItemDataRole.DisplayRole))
        return paths

    def data(self, index: QModelIndex, role: int = ...):
        if role == Qt.ItemDataRole.DisplayRole:
            row = index.row()
            col = index.column()
            try:
                fileInfoDict = self.contents[row]
                if col == 0:
                    data = fileInfoDict["Path"]
                else:
                    data = fileInfoDict.get(mirFieldNames[col], None)
            except IndexError:
                data = None
            return data

        if role == Qt.ItemDataRole.TextAlignmentRole:
            return Qt.AlignmentFlag.AlignCenter

        return None

    def rowCount(self, parent=None) -> int:
        return len(self.contents)

    def columnCount(self, parent=None) -> int:
        return len(mirFieldNames)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = ...):
        if role != Qt.ItemDataRole.DisplayRole or self.rowCount() == 0:
            return None

        if orientation == Qt.Orientation.Horizontal:
            # change first element to file path
            header = "File Path" if section == 0 else mirDict[mirFieldNames[section]]
        else:
            header = section

        return header


class FlowLayout(QtWidgets.QLayout):
    """A layout that lays its children out left-to-right and WRAPS them at
    the available width (the classic Qt example, PyQt5 form). The Export
    dialog's wafer pills use it (issue #102): many pills grow the card
    DOWNWARD, never the dialog sideways — the bug the fixed-width chip
    grid had."""

    def __init__(self, parent=None, margin=-1, h_spacing=6, v_spacing=6):
        super().__init__(parent)
        if parent is not None:
            self.setContentsMargins(margin, margin, margin, margin)
        self._h_spacing = h_spacing
        self._v_spacing = v_spacing
        self._items = []

    def __del__(self):
        while self._items:
            self.takeAt(0)

    def addItem(self, item):  # noqa: N802 (Qt API)
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, index):  # noqa: N802 (Qt API)
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index):  # noqa: N802 (Qt API)
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self):  # noqa: N802 (Qt API)
        return QtCore.Qt.Orientations(0)

    def hasHeightForWidth(self):  # noqa: N802 (Qt API)
        return True

    def heightForWidth(self, width):  # noqa: N802 (Qt API)
        return self._do_layout(QtCore.QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect):  # noqa: N802 (Qt API)
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self):  # noqa: N802 (Qt API)
        return self.minimumSize()

    def minimumSize(self):  # noqa: N802 (Qt API)
        size = QtCore.QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        size += QtCore.QSize(margins.left() + margins.right(), margins.top() + margins.bottom())
        return size

    def _do_layout(self, rect, test_only):
        margins = self.contentsMargins()
        effective = rect.adjusted(margins.left(), margins.top(), -margins.right(), -margins.bottom())
        x, y, line_height = effective.x(), effective.y(), 0
        for item in self._items:
            hint = item.sizeHint()
            next_x = x + hint.width() + self._h_spacing
            if next_x - self._h_spacing > effective.right() + 1 and line_height > 0:
                x = effective.x()
                y = y + line_height + self._v_spacing
                next_x = x + hint.width() + self._h_spacing
                line_height = 0
            if not test_only:
                item.setGeometry(QtCore.QRect(QtCore.QPoint(x, y), hint))
            x = next_x
            line_height = max(line_height, hint.height())
        return y + line_height - rect.y() + margins.bottom()


class AnchoredComboBox(QtWidgets.QComboBox):
    """QComboBox whose popup opens with its TOP-LEFT corner pinned to the
    field's top-left corner and is clamped to stay inside the top-level
    window (issue #54: the Test B picker sits in the correlation tab
    header — the default placement dropped a tall list out of the window)."""

    def showPopup(self):
        super().showPopup()
        popup = self.view().window()
        anchor = self.mapToGlobal(QtCore.QPoint(0, 0))
        win = self.window().geometry()
        # anchor the top-left to the field and cap the popup to the room
        # remaining inside the main window below/right of the anchor —
        # both requirements hold at once: exact anchoring, no overflow
        width = max(min(popup.width(), win.right() + 1 - anchor.x(), win.width()), 1)
        height = max(min(popup.height(), win.bottom() + 1 - anchor.y(), win.height()), 1)
        popup.resize(width, height)
        x = max(win.left(), min(anchor.x(), win.right() - width + 1))
        y = max(win.top(), min(anchor.y(), win.bottom() - height + 1))
        popup.move(x, y)


class SelectionListDelegate(StyleDelegateForTable_List):
    """
    Selection affordance for the two filter lists (issue #69).

    Opt-in delegate set only on ``TestList`` and ``WaferList`` — the four
    other views sharing :class:`StyleDelegateForTable_List` keep the plain
    base class. Selected (and view-active) rows get a 3 px accent bar at the
    row's left edge, so the selection survives desaturated highlight fills.
    On the wafer list only, unselected rows paint the trailing file-id
    segment of the tab-separated row text at reduced alpha; test rows are
    never re-segmented (design spec "Selection affordance").

    Spec: docs/superpowers/specs/2026-12-21-filters-panel-sections-design.md
    """

    ACCENT_BAR_WIDTH = 3
    DIMMED_ALPHA = 0.45

    # PyQt5 scoped enums: astroid cannot introspect them (verified false
    # positives, same family as the base delegate above). Scoped to this
    # class only.
    # pylint: disable=no-member

    def __init__(self, view: QtWidgets.QWidget) -> None:  # pylint: disable=useless-parent-delegation
        """Store the parent view exactly like the base delegate."""
        # brief-pinned constructor signature; the delegation is the whole body
        super().__init__(view)

    @staticmethod
    def split_row_text(text: str) -> list[str]:
        """The tab-separated segments of a row's display text."""
        return text.split("\t")

    def paint(self, painter, option: QtWidgets.QStyleOptionViewItem, index) -> None:
        """Base paint, plus the accent bar on selected view-active rows."""
        selected = bool(option.state & QtWidgets.QStyle.StateFlag.State_Selected)

        if self.parentWidget.objectName() == "WaferList" and not selected:
            self._paint_dimmed_file_id(painter, option, index)
            return

        QStyledItemDelegate.paint(self, painter, option, index)
        if selected and option.state & QtWidgets.QStyle.StateFlag.State_Active:
            # on top of the base paint, at the row's left edge
            accent_bar = QtCore.QRect(
                option.rect.left(),
                option.rect.top(),
                self.ACCENT_BAR_WIDTH,
                option.rect.height(),
            )
            painter.fillRect(accent_bar, QtGui.QColor(SELECTION_TINT))

    def _paint_dimmed_file_id(self, painter, option: QtWidgets.QStyleOptionViewItem, index) -> None:
        """Draw an unselected wafer row with the file-id segment dimmed."""
        opt = QtWidgets.QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        segments = self.split_row_text(opt.text or "")
        if len(segments) < 2:
            # no tab-separated file-id segment to dim: default painting
            QStyledItemDelegate.paint(self, painter, option, index)
            return

        widget = opt.widget
        style = widget.style() if widget else QtWidgets.QApplication.style()
        # the text rect must be computed BEFORE the text is cleared
        text_rect = style.subElementRect(
            QtWidgets.QStyle.SubElement.SE_ItemViewItemText, opt, widget
        )
        # row background/decoration without the (tab-expanded) text
        opt.text = ""
        style.drawPrimitive(
            QtWidgets.QStyle.PrimitiveElement.PE_PanelItemViewItem, opt, painter, widget
        )

        color = self._row_text_color(opt, index)
        dimmed = QtGui.QColor(color)
        dimmed.setAlpha(int(round(255 * self.DIMMED_ALPHA)))
        metrics = opt.fontMetrics
        available = text_rect.width()
        total_chars = sum(len(segment) for segment in segments) or 1

        painter.save()
        painter.setFont(opt.font)
        x = text_rect.left()
        for i, segment in enumerate(segments):
            # proportional share of the available width, elided independently
            share = int(available * len(segment) / total_chars)
            elided = metrics.elidedText(segment, Qt.TextElideMode.ElideRight, share)
            segment_rect = QtCore.QRect(x, text_rect.top(), share, text_rect.height())
            painter.setPen(dimmed if i == len(segments) - 1 else color)
            painter.drawText(
                segment_rect,
                int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                elided,
            )
            x += share
        painter.restore()

    def _row_text_color(self, opt: QtWidgets.QStyleOptionViewItem, index) -> QtGui.QColor:
        """The row's full-opacity text color (model foreground else palette)."""
        fg = index.data(Qt.ItemDataRole.ForegroundRole)
        if isinstance(fg, QtGui.QBrush):
            return QtGui.QColor(fg.color())
        if isinstance(fg, QtGui.QColor):
            return QtGui.QColor(fg)
        return opt.palette.color(QtGui.QPalette.ColorRole.Text)


__all__ = [
    "AnchoredComboBox",
    "StyleDelegateForTable_List",
    "SelectionListDelegate",
    "DutSortFilter",
    "FileFilterProxyModel",
    "FlippedProxyModel",
    "NormalProxyModel",
    "ColorSqlQueryModel",
    "DatalogSqlQueryModel",
    "TestDataTableModel",
    "TestStatisticTableModel",
    "BinWaferTableModel",
    "MergeTableModel",
    "DutTableColIndex",
]

#
# uic_stdExporter.py - STDF Viewer
#
# Author: noonchen - chennoon233@foxmail.com
# Created Date: December 11th 2020
# -----
# Last Modified: Sun Aug 30 2026
# Modified By: noonchen
# -----
# Copyright (c) 2020 noonchen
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


import io
import logging
import os
import re
from itertools import product

import numpy as np

# pyqt5
from PyQt5 import QtCore, QtWidgets
from PyQt5.QtCore import QTranslator
from PyQt5.QtCore import pyqtSignal as Signal
from PyQt5.QtCore import pyqtSlot as Slot
from PyQt5.QtWidgets import QAbstractItemView, QFileDialog, QMessageBox
from xlsxwriter import Workbook
from xlsxwriter.worksheet import Worksheet

from deps.dut_supersede import ResultMode, SupersedeMode
from deps.exporter.dedup import compute_fid_ranks
from deps.exporter.selection import ReportSelection, dataChannel
from deps.SharedSrc import (
    FAIL_DUT_COLOR,
    LOG_NAME,
    MERGED_LABEL_SUFFIX,
    MERGED_WAFER_INDEX,
    OVRD_DUT_COLOR,
    REC,
    UNKN_DUT_COLOR,
    dumpConfigFile,
    get_png_size,
    getSetting,
    hasWritableOutputDirectory,
    isPass,
    parseTestString,
    showCompleteMessage,
    tab,
    waferListWithMerged,
)
from deps.theme import (  # fork(falbany): issue #22
    EXPORT_SURFACES,
    resolve_theme_mode,
    style_export_dialog,
    style_neutral_button,
    style_primary_button,
)
from deps.ui.current_view_strip import CurrentViewStrip, summarize_window_state
from deps.ui.forms.stdfViewer_exportUI import Ui_exportUI
from deps.ui.forms.stdfViewer_loadingUI import Ui_loadingUI

# pyside2
# from PySide2 import QtCore, QtWidgets
# from PySide2.QtWidgets import QAbstractItemView, QFileDialog
# from PySide2.QtCore import Signal, Slot, QTranslator
# from deps.ui.forms.stdfViewer_exportUI_side2 import Ui_exportUI
# from deps.ui.forms.stdfViewer_loadingUI_side2 import Ui_loadingUI
# pyside6
# from PySide6 import QtCore, QtWidgets
# from PySide6.QtWidgets import QAbstractItemView, QFileDialog
# from PySide6.QtCore import Signal, Slot, QTranslator
# from deps.ui.forms.stdfViewer_exportUI_side6 import Ui_exportUI
# from deps.ui.forms.stdfViewer_loadingUI_side6 import Ui_loadingUI


logger = logging.getLogger(LOG_NAME)


class sv:
    """static variables"""

    # file info
    finfoRow = 0
    finfoCol = 0
    # GDR/DTR
    drRow = 0
    drCol = 0

    trendRow = 0
    histoRow = 0
    binRow = 0
    statRow = 0
    # dut summary
    dutRow = 0
    dutCol = 0

    waferRow = 0

    @staticmethod
    def init_variables():
        # file info
        sv.finfoRow = 0
        sv.finfoCol = 0
        # GDR/DTR
        sv.drRow = 0
        sv.drCol = 0

        sv.trendRow = 0
        sv.histoRow = 0
        sv.binRow = 0
        sv.statRow = 0
        # dut summary
        sv.dutRow = 0
        sv.dutCol = 0

        sv.waferRow = 0


def ceil(n):
    return int(-1 * n // 1 * -1)


def write_row_col(sheet: Worksheet, row: int, col: int, dataL: list, cellFormat, writeRow: bool):
    # if cellFormat is a list, assign cellFormat to the corresponding data,
    # else assign the same cellFormat to all data
    broadcast = not isinstance(cellFormat, list)
    if not broadcast and len(dataL) != len(cellFormat):
        raise ValueError("The length of data and formats should be the same")

    for i, data in enumerate(dataL):
        if writeRow:
            # row not changed, col increases with i
            tmpRow = row
            tmpCol = col + i
        else:
            # row increases with i, col not changed
            tmpRow = row + i
            tmpCol = col

        # write as number in default, otherwise as string
        try:
            sheet.write_number(
                tmpRow, tmpCol, float(data), cellFormat if broadcast else cellFormat[i]
            )
        except (TypeError, ValueError):
            sheet.write_string(tmpRow, tmpCol, data, cellFormat if broadcast else cellFormat[i])


def getMaxLength(lenList: list[int], dataList: list[str]) -> list[int]:
    return [max(w, len(d)) for w, d in zip(lenList, dataList, strict=False)]


class signals(QtCore.QObject):
    # get message
    msgSignal = Signal(str)
    # get progress
    progressBarSignal = Signal(int)
    # get close signal
    closeSignal = Signal(bool)
    # signals from report generation thread for requesting data

    # testTuple, head, sites, fids, chartType
    retrieveImageSignal = Signal(tuple, int, list, list, tab)

    # heads, sites, fids, chartType, {testTupleS} or {isHBIN}
    retrieveDataListSignal = Signal(list, list, list, tab, dict)

    # True, FileInfo table; False: DTR table; and the selected file ids
    retrieveTableDataSignal = Signal(bool, list)

    # selected heads, selected sites, selected files, testTuples
    retrieveDutSummarySignal = Signal(list, list, list, list)

    # fork(falbany): light dutInfo-only fetch (re-measure filter, stat-only)
    retrieveDutInfoSignal = Signal(list, list, list)

    # fork(falbany): supersede ordering — File_Info timestamps + SubFid counts
    retrieveFileDatesSignal = Signal(list)

    # fork(falbany): issue #210 — the live manually-excluded DUT set for
    # the export (fid list -> {fid: {dutIndex}})
    retrieveManualExclusionsSignal = Signal(list)

    # fork(falbany): issue #30 — the export dialog's checked temperature
    # groups (list of float | None; None marks the unresolved `T?` group)
    retrieveTemperatureSelectionSignal = Signal()


class reportGenerator(QtCore.QObject):
    def __init__(
        self,
        signals: signals,
        mutex: QtCore.QMutex,
        conditionWait: QtCore.QWaitCondition,
        reportInfo: tuple,
        channel: dataChannel,
    ):
        super().__init__()
        self.forceQuit = False
        self.mutex = mutex
        self.condWait = conditionWait
        self.loopCount = 0
        self.sheetDict = {}
        (
            self.selectedContents,
            self.testTuples,
            self.selectedFiles,
            self.selectedHeads,
            self.selectedSites,
            self.reportPath,
            self.waferTuples,
            self.totalLoopCnt,
            # issue #102: the window's live DUT-filter state at Confirm time
            # (engine-side reads must not touch settings — see report_core)
            self.dutFlags,
        ) = reportInfo
        # for sharing data from gui thread
        self.channel = channel
        # signals for updating progress bar dialog
        self.msgSignal = signals.msgSignal
        self.progressBarSignal = signals.progressBarSignal
        self.closeSignal = signals.closeSignal
        # signals for data communication
        self.retrieveImageSignal = signals.retrieveImageSignal
        self.retrieveDataListSignal = signals.retrieveDataListSignal
        self.retrieveTableDataSignal = signals.retrieveTableDataSignal
        self.retrieveDutSummarySignal = signals.retrieveDutSummarySignal
        # fork(falbany): retrieveDutInfoSignal was emitted by waitForDutInfo
        # but never bound here (latent production crash on the stat-only
        # fetch path) — bound alongside the supersede-ordering signal
        self.retrieveDutInfoSignal = signals.retrieveDutInfoSignal
        self.retrieveFileDatesSignal = signals.retrieveFileDatesSignal
        # fork(falbany): issue #210 manual-exclusion fetch
        self.retrieveManualExclusionsSignal = signals.retrieveManualExclusionsSignal
        # fork(falbany): issue #30 temperature-selection fetch
        self.retrieveTemperatureSelectionSignal = signals.retrieveTemperatureSelectionSignal

    def waitForImage(
        self, testTuple: tuple, head: int, sites: list[int], fids: list[int], chartType: tab
    ) -> io.BytesIO:
        # pause thread until the data is received from gui thread
        self.mutex.lock()
        self.retrieveImageSignal.emit(testTuple, head, sites, fids, chartType)
        self.condWait.wait(self.mutex)  # self.mutex is unlocked here
        self.mutex.unlock()
        # by the time the thread is waked, the data is already published in imageChannel in mainthread
        return self.channel.imageChannel

    def waitForDataList(
        self, heads: list[int], sites: list[int], fids: list[int], chartType: tab, kargs: dict
    ) -> list:
        # pause thread until the data is received from gui thread
        self.mutex.lock()
        self.retrieveDataListSignal.emit(heads, sites, fids, chartType, kargs)
        self.condWait.wait(self.mutex)
        self.mutex.unlock()
        # same as waitForImage
        return self.channel.dataListChannel

    def waitForTableData(self, isFileInfo: bool) -> list[str]:
        self.mutex.lock()
        self.retrieveTableDataSignal.emit(isFileInfo, self.selectedFiles)
        self.condWait.wait(self.mutex)
        self.mutex.unlock()
        return self.channel.dataListChannel

    def waitForDutSummary(
        self,
        selectedHeads: list[int],
        selectedSites: list[int],
        selectedFiles: list[int],
        testTuples: list,
    ):
        self.mutex.lock()
        self.retrieveDutSummarySignal.emit(selectedHeads, selectedSites, selectedFiles, testTuples)
        self.condWait.wait(self.mutex)
        self.mutex.unlock()
        return self.channel.dataListChannel

    def waitForDutInfo(
        self, selectedHeads: list[int], selectedSites: list[int], selectedFiles: list[int]
    ) -> dict:
        # fork(falbany): re-measure filter — light dutInfo-only fetch
        # (stat-only exports; Part ID + DUT Flag suffice for the drop-set)
        self.mutex.lock()
        self.retrieveDutInfoSignal.emit(selectedHeads, selectedSites, selectedFiles)
        self.condWait.wait(self.mutex)
        self.mutex.unlock()
        return self.channel.dataListChannel

    def waitForFileDates(self, fids: list[int]) -> dict:
        # fork(falbany): supersede ordering — per-Fid SubFid counts + STDF
        # timestamps (merge mode ranks by fid, open mode by timestamps)
        self.mutex.lock()
        self.retrieveFileDatesSignal.emit(fids)
        self.condWait.wait(self.mutex)
        self.mutex.unlock()
        return self.channel.dataListChannel

    def waitForManualExclusions(self, fids: list[int]) -> dict:
        """fork(falbany): issue #210 — the live manually-excluded DUT set
        restricted to the export selection, fetched from the GUI thread."""
        self.mutex.lock()
        self.retrieveManualExclusionsSignal.emit(fids)
        self.condWait.wait(self.mutex)
        self.mutex.unlock()
        return self.channel.dataListChannel

    def waitForTemperatureSelection(self) -> list:
        """fork(falbany): issue #30 — the export dialog's checked
        temperature groups (list of float | None) or None when the
        selection is inactive, fetched from the GUI thread."""
        self.mutex.lock()
        self.retrieveTemperatureSelectionSignal.emit()
        self.condWait.wait(self.mutex)
        self.mutex.unlock()
        return self.channel.dataListChannel

    def _fid_ranks(self) -> dict:
        # fork(falbany): supersede ranks — merge mode orders by fid, open
        # mode by STDF timestamps; ONE fetch per export, shared by DUT
        # Summary and the wafer merge (cache reset in report_core)
        cached = getattr(self, "_fid_ranks_cache", None)
        if cached is None:
            cached = compute_fid_ranks(self.waitForFileDates(self.selectedFiles))
            self._fid_ranks_cache = cached
        return cached

    def sendProgress(self):
        self.progressBarSignal.emit(int(10000 * self.loopCount / self.totalLoopCnt))

    def writeFileInfo(self):
        InfoSheet = self.sheetDict.get(ReportSelection.FileInfo, None)
        if InfoSheet is None:
            return

        headerLabels = [self.tr("Property Name"), self.tr("Value")]
        maxColWidth = [len(s) for s in headerLabels]

        InfoSheet.write_row(sv.finfoRow, sv.finfoCol, headerLabels, self.centerStyle)
        sv.finfoRow += 1
        # get file info table
        dataTable = self.waitForTableData(isFileInfo=True)

        for dataRow in dataTable:
            if self.forceQuit:
                return
            write_row_col(
                InfoSheet, sv.finfoRow, sv.finfoCol, dataRow, self.centerStyle, writeRow=True
            )
            maxColWidth = getMaxLength(maxColWidth, dataRow)
            sv.finfoRow += 1

        self.loopCount += 1
        self.sendProgress()
        _ = [InfoSheet.set_column(col, col, width * 1.1) for col, width in enumerate(maxColWidth)]

    def writeGDR_DTR(self):
        GDR_DTR_Sheet = self.sheetDict.get(ReportSelection.GDR_DTR, None)
        if GDR_DTR_Sheet is None:
            return

        headerLabels = [self.tr("Record Type"), self.tr("Value"), self.tr("Approx. Location")]
        maxColWidth = [len(s) for s in headerLabels]

        GDR_DTR_Sheet.write_row(sv.drRow, sv.drCol, headerLabels, self.centerStyle)
        sv.drRow += 1
        dataTable = self.waitForTableData(isFileInfo=False)

        for dataRow in dataTable:
            if self.forceQuit:
                return
            # remove \n that added besides values
            dataRow = [ele.strip("\n") for ele in dataRow]
            write_row_col(
                GDR_DTR_Sheet, sv.drRow, sv.drCol, dataRow, self.centerStyle, writeRow=True
            )
            maxColWidth = getMaxLength(maxColWidth, dataRow)
            sv.drRow += 1

        self.loopCount += 1
        self.sendProgress()
        _ = [
            GDR_DTR_Sheet.set_column(col, col, width * 1.1) for col, width in enumerate(maxColWidth)
        ]

    def writeDUT_Summary(self):
        DutSheet = self.sheetDict.get(ReportSelection.DUT, None)
        if DutSheet is None:
            return

        # keep in sync with `getFullDUTInfoFromDutArray` (plus the leading
        # "#DUT index" cell the rows are written with)
        headerLabelList = [
            [
                "",
                self.tr("File ID"),
                self.tr("Part ID"),
                self.tr("Part Text"),
                self.tr("Test Head - Site"),
                self.tr("Tests Executed"),
                self.tr("Test Time"),
                self.tr("Hardware Bin"),
                self.tr("Software Bin"),
                self.tr("Wafer ID"),
                "(X, Y)",
                self.tr("DUT Flag"),
            ],
            [self.tr("Test Number")],
            [self.tr("Upper Limit")],
            [self.tr("Lower Limit")],
            [self.tr("Unit")],
        ]
        maxColWidth = [len(s) for s in headerLabelList[0]]
        maxColWidth[0] = max([len(row[0]) for row in headerLabelList])

        # write headers
        for h in headerLabelList:
            DutSheet.write_row(sv.dutRow, sv.dutCol, h, self.centerStyle)
            sv.dutRow += 1
        # write DUT info
        # a complex dict structure
        # key: Data, value:     testTuple -> {fid, testDataDict}
        # key: TestInfo, value: testTuple -> testInfoDict
        # key: dut2ind, value:  fid -> {dutIndex -> dataIndex}
        # key: dutInfo, value:  fid -> {dutIndex -> dutSummary}
        summaryTable = self.waitForDutSummary(
            self.selectedHeads, self.selectedSites, self.selectedFiles, self.testTuples
        )
        # use a list to determine the dut order
        order = []
        for fid in sorted(summaryTable["dutInfo"].keys()):
            for dutIndex in sorted(summaryTable["dutInfo"][fid].keys()):
                order.append((fid, dutIndex))

        # write dut summary row by row
        for ind, (fid, dutIndex) in enumerate(order):
            if self.forceQuit:
                return

            dataRow = summaryTable["dutInfo"][fid][dutIndex]
            # convert all elements to str
            dataRow = [f"#{ind + 1}"] + [d if isinstance(d, str) else str(d) for d in dataRow]
            # choose style by dut flag
            dutFlag: str = dataRow[-1]
            if dutFlag.startswith("P"):
                cellStyle = self.centerStyle
            elif dutFlag.startswith("F"):
                cellStyle = self.failedStyle
            elif dutFlag.startswith("Super"):
                cellStyle = self.overrideStyle
            else:
                cellStyle = self.unknownStyle
            write_row_col(DutSheet, sv.dutRow, sv.dutCol, dataRow, cellStyle, writeRow=True)
            maxColWidth = getMaxLength(maxColWidth, dataRow)
            sv.dutRow += 1

        self.loopCount += 1
        self.sendProgress()
        _ = [DutSheet.set_column(col, col, width * 1.1) for col, width in enumerate(maxColWidth)]
        # set current col to the last empty column
        sv.dutCol = len(headerLabelList[0])

        # write test data col by col
        for testTuple in self.testTuples:
            testInfo = summaryTable["TestInfo"][testTuple]
            testData = summaryTable["Data"][testTuple]
            recHeader = REC.PTR
            dataList = []
            flagList = []
            for fid, dutIndex in order:
                try:
                    recHeader = testData[fid]["SUB_CODE"]
                    dataIndex = summaryTable["dut2ind"][fid][dutIndex]
                    dataList.append(testData[fid]["dataList"][dataIndex])
                    flagList.append(testData[fid]["flagList"][dataIndex])
                except (IndexError, KeyError):
                    dataList.append(np.nan)
                    flagList.append(-1)

            write_row_col(
                DutSheet,
                0,
                sv.dutCol,
                *self.stringifyDutSummaryTestData(testInfo, recHeader, dataList, flagList),
                writeRow=False,
            )
            sv.dutCol += 1
            self.loopCount += 1
            self.sendProgress()

    def stringifyDutSummaryTestData(
        self, testInfo: list, recHeader: int, dataList: list, flagList: list
    ):
        floatFormat = getSetting().getFloatFormat()
        dataRow = []
        cellFormats = []
        # only convert high low limits in `testInfo`
        testInfo[2:4] = [
            "N/A" if lim is None or np.isnan(lim) else floatFormat % lim for lim in testInfo[2:4]
        ]
        dataRow.extend(testInfo)
        cellFormats.extend([self.centerStyle for _ in enumerate(testInfo)])
        # convert dataList
        for data, flag in zip(dataList, flagList, strict=False):
            if recHeader == REC.FTR:
                dataRow.append("-" if np.isnan(data) or data < 0 else f"Test Flag: {data}")
            else:
                dataRow.append("-" if np.isnan(data) else floatFormat % data)
            cellFormats.append(self.centerStyle if isPass(flag) else self.failedStyle)

        return dataRow, cellFormats

    def writeBinChart(self):
        BinSheet = self.sheetDict.get(ReportSelection.Bin, None)
        if BinSheet is None:
            return

        maxColWidth = []

        def getMaxSeg(s):
            return max([len(seg) for seg in s.split("\n")])

        for head, site in product(self.selectedHeads, self.selectedSites):
            if self.forceQuit:
                return
            # get bin image from GUI thread and insert to the sheet
            image_io = self.waitForImage(
                testTuple=(0, 0, ""),
                head=head,
                sites=[site],
                fids=self.selectedFiles,
                chartType=tab.Bin,
            )
            image_width, image_height = get_png_size(image_io)

            # rescale the width of the image to 12 inches
            bin_scale = 12 / (image_width / 72)  # inches = pixel / dpi
            BinSheet.insert_image(
                sv.binRow,
                0,
                "",
                {"x_scale": bin_scale, "y_scale": bin_scale, "image_data": image_io},
            )
            sv.binRow += ceil((image_height / 72) * bin_scale / 0.21)

            # get hard bin list
            dataTable_HB = self.waitForDataList(
                [head], [site], self.selectedFiles, tab.Bin, {"isHBIN": True}
            )
            for dataList_HB in dataTable_HB:
                BinSheet.write_row(sv.binRow, 0, dataList_HB, self.txWrapStyle)
                sv.binRow += 1
            # get soft bin list
            dataTable_SB = self.waitForDataList(
                [head], [site], self.selectedFiles, tab.Bin, {"isHBIN": False}
            )
            for dataList_SB in dataTable_SB:
                BinSheet.write_row(sv.binRow, 0, dataList_SB, self.txWrapStyle)
                sv.binRow += 1
            sv.binRow += 3

            for dataL in dataTable_HB + dataTable_SB:
                maxColWidth = [
                    getMaxSeg(s)
                    if maxColWidth[col : col + 1] == [] or getMaxSeg(s) > maxColWidth[col]
                    else maxColWidth[col]
                    for col, s in enumerate(dataL)
                ]

        self.loopCount += 1
        self.sendProgress()
        _ = [BinSheet.set_column(col, col, width * 1.1) for col, width in enumerate(maxColWidth)]

    def writeWaferMap(self):
        WaferSheet = self.sheetDict.get(ReportSelection.Wafer, None)
        if WaferSheet is None:
            return

        for wafer in self.waferTuples:
            if self.forceQuit:
                return
            # wafer map is already associated with head
            image_io = self.waitForImage(
                wafer, 0, self.selectedSites, self.selectedFiles, tab.Wafer
            )
            image_width, image_height = get_png_size(image_io)
            # rescale the width of the image to 12 inches
            wafer_scale = 12 / (image_width / 72)  # inches = pixel / dpi
            WaferSheet.insert_image(
                sv.waferRow,
                0,
                "",
                {"x_scale": wafer_scale, "y_scale": wafer_scale, "image_data": image_io},
            )
            sv.waferRow += ceil((image_height / 72) * wafer_scale / 0.21) + 2
            # add wafer info
            dataTable = self.waitForDataList(
                [], self.selectedSites, self.selectedFiles, tab.Wafer, {"testTuples": [wafer]}
            )
            for dataList in dataTable:
                WaferSheet.write_row(sv.waferRow, 0, dataList, self.txWrapStyle)
                sv.waferRow += 1
            # gap between images
            sv.waferRow += 3
            self.loopCount += 1
            self.sendProgress()

    def writeTrendPlot(self, testTuple: tuple, head: int, site: int):
        TrendSheet: Worksheet = self.sheetDict.get(ReportSelection.Trend, None)
        if TrendSheet is None:
            return

        # get image and stat from main thread
        image_io = self.waitForImage(testTuple, head, [site], self.selectedFiles, tab.Trend)
        image_width, image_height = get_png_size(image_io)
        # rescale the width of the image to 12 inches
        trend_scale = 12 / (image_width / 72)  # inches = pixel / dpi
        dataTable = self.waitForDataList(
            [head], [site], self.selectedFiles, tab.Trend, {"testTuples": [testTuple]}
        )
        # insert into the work sheet
        TrendSheet.insert_image(
            sv.trendRow,
            0,
            "",
            {"x_scale": trend_scale, "y_scale": trend_scale, "image_data": image_io},
        )
        sv.trendRow += ceil((image_height / 72) * trend_scale / 0.21)

        for dataList in dataTable:
            write_row_col(TrendSheet, sv.trendRow, 0, dataList, self.centerStyle, writeRow=True)
            sv.trendRow += 1
        sv.trendRow += 2

        self.loopCount += 1
        self.sendProgress()

    def writeHistogram(self, testTuple: tuple, head: int, site: int):
        HistoSheet: Worksheet = self.sheetDict.get(ReportSelection.Histo, None)
        if HistoSheet is None:
            return

        image_io = self.waitForImage(testTuple, head, [site], self.selectedFiles, tab.Histo)
        dataTable = self.waitForDataList(
            [head], [site], self.selectedFiles, tab.Histo, {"testTuples": [testTuple]}
        )

        image_width, image_height = get_png_size(image_io)
        # rescale the width of the image to 12 inches
        histo_scale = 12 / (image_width / 72)  # inches = pixel / dpi
        HistoSheet.insert_image(
            sv.histoRow,
            0,
            "",
            {"x_scale": histo_scale, "y_scale": histo_scale, "image_data": image_io},
        )
        sv.histoRow += ceil((image_height / 72) * histo_scale / 0.21)

        for dataList in dataTable:
            write_row_col(HistoSheet, sv.histoRow, 0, dataList, self.centerStyle, writeRow=True)
            sv.histoRow += 1
        sv.histoRow += 2

        self.loopCount += 1
        self.sendProgress()

    def writeStatistic(self, testTuples: list, heads: list[int], sites: list[int]):
        # Sheet for statistics of test items, e.g. cpk, mean, etc.
        StatSheet: Worksheet = self.sheetDict.get(ReportSelection.Stat, None)
        if StatSheet is None:
            return

        dataTable = self.waitForDataList(
            heads, sites, self.selectedFiles, tab.Trend, {"testTuples": testTuples}
        )
        for dataRow in dataTable:
            if self.forceQuit:
                return

            write_row_col(StatSheet, sv.statRow, 0, dataRow, self.centerStyle, writeRow=True)
            sv.statRow += 1
            self.loopCount += 1
            self.sendProgress()

    @Slot()
    def generate_report(self):
        try:
            with open(self.reportPath, "ab+"):
                pass

            self.report_core()
        except Exception as e:
            self.msgSignal.emit("Error@@@" + repr(e))
            self.closeSignal.emit(True)
            return

    def report_core(self):
        with Workbook(self.reportPath) as wb:
            self.centerStyle = wb.add_format({"align": "center", "valign": "vjustify"})
            self.failedStyle = wb.add_format(
                {"align": "center", "valign": "vjustify", "bg_color": FAIL_DUT_COLOR, "bold": True}
            )
            self.overrideStyle = wb.add_format(
                {"align": "center", "valign": "vjustify", "bg_color": OVRD_DUT_COLOR, "bold": True}
            )
            self.unknownStyle = wb.add_format(
                {"align": "center", "valign": "vjustify", "bg_color": UNKN_DUT_COLOR, "bold": True}
            )
            # style with newline
            self.txWrapStyle = wb.add_format({"align": "center", "valign": "vjustify"})
            self.txWrapStyle.set_text_wrap()

            # 1. create sheets for each selected contents, create a dict to store the sheet object.
            # 2. write the contents that don't relay on the test numbers: file header, bin, wafer, dut summary (dut info part)
            # 3. loop thru test numbers, write dut summary (test data part).
            # 4. loop thru site & head to get images
            self.sheetDict = {}
            self.loopCount = 0
            sv.init_variables()

            for cont in [
                ReportSelection.FileInfo,
                ReportSelection.DUT,
                ReportSelection.GDR_DTR,
                ReportSelection.Stat,
                ReportSelection.Trend,
                ReportSelection.Histo,
                ReportSelection.Bin,
                ReportSelection.Wafer,
                ReportSelection.PPQQ,
                ReportSelection.Correlation,
            ]:
                # sheet order in the xlsx is fixed
                if cont == ReportSelection.FileInfo:
                    sheetName = self.tr("File Info")
                elif cont == ReportSelection.DUT:
                    sheetName = self.tr("DUT Summary")
                elif cont == ReportSelection.GDR_DTR:
                    sheetName = self.tr("GDR & DTR Summary")
                elif cont == ReportSelection.Stat:
                    sheetName = self.tr("Test Statistics")
                elif cont == ReportSelection.Trend:
                    sheetName = self.tr("Trend Chart")
                elif cont == ReportSelection.Histo:
                    sheetName = self.tr("Histogram")
                elif cont == ReportSelection.Bin:
                    sheetName = self.tr("Bin Chart")
                elif cont == ReportSelection.Wafer:
                    sheetName = self.tr("Wafer Map")
                elif cont == ReportSelection.PPQQ:
                    sheetName = self.tr("Normal Validation")
                else:
                    sheetName = self.tr("Correlation")
                if cont in self.selectedContents:
                    self.sheetDict[cont] = wb.add_worksheet(sheetName)

            # ** write contents independent of test numbers
            # file info
            self.writeFileInfo()
            if self.forceQuit:
                return
            # GDR & DTR Summary
            self.writeGDR_DTR()
            if self.forceQuit:
                return
            # dut summary
            self.writeDUT_Summary()
            if self.forceQuit:
                return

            # bin sheet
            self.writeBinChart()
            if self.forceQuit:
                return
            # wafer sheet
            self.writeWaferMap()
            if self.forceQuit:
                return

            # ** write contents related to test numbers
            self.writeStatistic(self.testTuples, self.selectedHeads, self.selectedSites)
            if self.forceQuit:
                return

            for testTuple in self.testTuples:
                for head, site in product(self.selectedHeads, self.selectedSites):
                    if self.forceQuit:
                        return

                    self.writeTrendPlot(testTuple, head, site)
                    self.writeHistogram(testTuple, head, site)

                # we can safely modify these constants without if statement checking
                sv.trendRow += 2  # add gap between different test items
                sv.histoRow += 2  # add gap between different test items

        self.closeSignal.emit(True)


class progressDisplayer(QtWidgets.QDialog):
    """a instance in GUI thread that passes data to generater thread"""

    def __init__(self, parent):
        super().__init__(parent)
        self.UI = Ui_loadingUI()
        self.UI.setupUi(self)
        # ref to top UI
        self.mainUI = parent.mainUI
        self.closeEventByThread = False
        self.errorOccured = False
        # thread sync
        self.mutex = QtCore.QMutex()
        self.condWait = QtCore.QWaitCondition()
        self.workThread = QtCore.QThread(parent=self)
        # for sharing data between threads
        self.channel = dataChannel()

        self.setWindowTitle(self.tr("Generating XLSX report..."))
        self.UI.progressBar.setMaximum(10000)
        self.signals = signals()
        self.signals.msgSignal.connect(self.showMsg)
        self.signals.progressBarSignal.connect(self.updateProgressBar)
        self.signals.closeSignal.connect(self.closeExporter)
        self.signals.retrieveImageSignal.connect(self.getImageFromParentMethod)
        self.signals.retrieveDataListSignal.connect(self.getDataListFromParentMethod)
        self.signals.retrieveTableDataSignal.connect(self.getTableDataFromParent)
        self.signals.retrieveDutSummarySignal.connect(self.getDutSummaryFromParent)
        self.signals.retrieveDutInfoSignal.connect(
            self.getDutInfoFromParent
        )  # fork(falbany): re-measure filter
        self.signals.retrieveFileDatesSignal.connect(
            self.getFileDatesFromParent
        )  # fork(falbany): supersede ordering
        self.signals.retrieveManualExclusionsSignal.connect(
            self.getManualExclusionsFromParent
        )  # fork(falbany): issue #210 manual exclusions
        self.signals.retrieveTemperatureSelectionSignal.connect(
            self.getTemperatureSelectionFromParent
        )  # fork(falbany): issue #30 filter-only parity

    # fork(falbany): pluggable report generator
    def setReportInfo(self, reportInfo: tuple, generator_class=reportGenerator):
        self.rg = generator_class(self.signals, self.mutex, self.condWait, reportInfo, self.channel)
        self.rg.moveToThread(self.workThread)
        self.workThread.started.connect(self.rg.generate_report)

    def start(self):
        self.workThread.start()
        self.exec_()

    def clean(self):
        del self.rg
        self.channel.imageChannel = None
        self.channel.dataListChannel = None

    def closeEvent(self, event):
        if self.closeEventByThread:
            self.clean()
            event.accept()
        else:
            # close by clicking X
            close = QMessageBox.question(
                self,
                self.tr("QUIT"),
                self.tr("Report is not finished,\nwanna terminate the process?"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                defaultButton=QMessageBox.StandardButton.No,
            )
            if close == QMessageBox.StandardButton.Yes:
                # if user clicked yes, temrinate thread and close window
                self.rg.forceQuit = True
                self.workThread.quit()
                # self.thread.wait()
                self.clean()
                event.accept()
            else:
                event.ignore()

    @Slot(str)
    def showMsg(self, msg: str):
        msgType, msgContent = msg.split("@@@")
        if msgType == "Error":
            self.errorOccured = True
            QMessageBox.critical(self, msgType, msgContent)
            logger.critical(msgContent)
        elif msgType == "Warning":
            QMessageBox.warning(self, msgType, msgContent)
            logger.warning(msgContent)
        else:
            logger.info(msgContent)

    @Slot(int)
    def updateProgressBar(self, num):
        self.UI.progressBar.setValue(num)
        self.UI.progressBar.setFormat(self.tr("Writing: %.02f%%") % (num / 100))

    @Slot(bool)
    def closeExporter(self, closeUI):
        self.closeEventByThread = closeUI
        if closeUI:
            # gracefully quit thread before close export ui
            self.workThread.quit()
            self.workThread.wait()
            self.close()

    @Slot(tuple, int, list, list, tab)
    def getImageFromParentMethod(
        self, testTuple: tuple, head: int, sites: list, fids: list, chartType: tab
    ):
        """
        Lessons:
        1. Never access GUI objects from another thread, it will raise a segfault which is nearly not debuggable.
        2. use signal to transfer the data back to the thread might not be a great practice when the thread needs
        the data immediately, because the executaion of slot is not determinable. Use a shared class instead.
        3. the mutex.lock() is used for preventing wakeAll() is called before wait().
        """
        self.channel.imageChannel = self.mainUI.getImageBytesForReport(
            testTuple, head, sites, fids, chartType
        )
        self.mutex.lock()  # wait the mutex to unlock once the thread paused
        self.condWait.wakeAll()
        self.mutex.unlock()

    @Slot(list, list, list, tab, dict)
    def getDataListFromParentMethod(
        self, heads: list, sites: list, fids: list, chartType: tab, kargs: dict
    ):
        self.channel.dataListChannel = self.mainUI.getTestStatisticForReport(
            heads, sites, fids, chartType, kargs
        )
        self.mutex.lock()  # wait the mutex to unlock once the thread paused
        self.condWait.wakeAll()
        self.mutex.unlock()

    @Slot(bool, list)
    def getTableDataFromParent(self, isFileInfo: bool, fids: list):
        if isFileInfo:
            self.channel.dataListChannel = self.mainUI.getFileInfoForReport(fids)
        else:
            self.channel.dataListChannel = self.mainUI.getDatalogForReport(fids)
        self.mutex.lock()
        self.condWait.wakeAll()
        self.mutex.unlock()

    @Slot(list, list, list, list)
    def getDutSummaryFromParent(
        self, selectedHeads: list, seletedSites: list, selectedFiles: list, testTuples: list
    ):
        self.channel.dataListChannel = self.mainUI.getDUTSummaryForReport(
            selectedHeads, seletedSites, selectedFiles, testTuples
        )
        self.mutex.lock()  # wait the mutex to unlock once the thread paused
        self.condWait.wakeAll()
        self.mutex.unlock()

    @Slot(list, list, list)
    def getDutInfoFromParent(self, selectedHeads: list, selectedSites: list, selectedFiles: list):
        # fork(falbany): re-measure filter — light dutInfo-only fetch
        self.channel.dataListChannel = self.mainUI.getDutInfoForReport(
            selectedHeads, selectedSites, selectedFiles
        )
        self.mutex.lock()  # wait the mutex to unlock once the thread paused
        self.condWait.wakeAll()
        self.mutex.unlock()

    @Slot(list)
    def getFileDatesFromParent(self, fids: list):
        # fork(falbany): supersede ordering — File_Info timestamps + SubFid counts
        self.channel.dataListChannel = self.mainUI.getFileDatesForReport(fids)
        self.mutex.lock()  # wait the mutex to unlock once the thread paused
        self.condWait.wakeAll()
        self.mutex.unlock()

    def getManualExclusionsFromParent(self, fids: list):
        """fork(falbany): issue #210 — GUI-thread fetch of the manual set."""
        self.channel.dataListChannel = self.mainUI.getManualExclusionsForReport(fids)
        self.mutex.lock()  # wait the mutex to unlock once the thread paused
        self.condWait.wakeAll()
        self.mutex.unlock()

    def getTemperatureSelectionFromParent(self):
        """fork(falbany): issue #30 — GUI-thread fetch of the checked
        temperature groups. Routes through the main window's
        `getTemperatureSelectionForReport()` like every sibling handler
        (issue #102: that bridge reads the window's live checkbox getter —
        the exporter dialog's own temperature UI is retired)."""
        self.channel.dataListChannel = self.mainUI.getTemperatureSelectionForReport()
        self.mutex.lock()  # wait the mutex to unlock once the thread paused
        self.condWait.wakeAll()
        self.mutex.unlock()


def refreshLayoutHints(widget: QtWidgets.QWidget):
    """
    Make every layout below widget recompute its size hints. A widget that is
    not on screen keeps stale layout caches at each nesting level (grid, group
    box, row) after its children change — checkboxes added, font changed.
    """
    for child in widget.findChildren(QtWidgets.QWidget):
        child.updateGeometry()
    for layout in widget.findChildren(QtWidgets.QLayout):
        layout.invalidate()


class _WaferPill(QtWidgets.QToolButton):
    """A checkable pill (issue #102 mockup), styled by its OWN stylesheet
    rather than a property selector on the dialog: Qt evaluates property
    selectors at the widget's construction polish, which runs inside the
    QToolButton constructor — before any Python-level `setProperty` — so a
    `[waferPill="true"]` rule on the dialog never matched (the pills
    rendered as default buttons). Building the rule here, from the same
    theme tokens, sidesteps the timing problem and still follows the live
    theme switch (style_export_dialog re-polishes every pill)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)

    def applyPillStyle(self, surfaces: dict) -> None:  # noqa: N802 (Qt API)
        """(Re)apply the pill's stylesheet from `EXPORT_SURFACES` tokens."""
        self.setStyleSheet(_wafer_pill_qss(surfaces))

    def setChecked(self, checked: bool):  # noqa: N802 (Qt API)
        super().setChecked(checked)
        # :checked lives on the style — re-resolve for the new state
        self.style().unpolish(self)
        self.style().polish(self)


def _wafer_pill_qss(s: dict) -> str:
    return f"""
    QToolButton {{
        background: {s["pill"]};
        color: {s["text"]};
        border: 1px solid {s["pill_border"]};
        border-radius: 13px;
        padding: 4px 12px;
        font-size: 11px;
    }}
    QToolButton:hover {{
        border: 1px solid {s["mode"]};
    }}
    QToolButton:checked {{
        background: {s["accent"]};
        color: {s["accent_text"]};
        border: 1px solid {s["accent"]};
    }}
    QToolButton:disabled {{
        background: {s["well"]};
        color: {s["muted"]};
        border: 1px solid {s["border"]};
    }}
    """


class stdfExporter(QtWidgets.QDialog):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.exportUI = Ui_exportUI()
        self.exportUI.setupUi(self)
        # issue #102: the read-only current-view strip — the DUT-level
        # contract made visible; refreshed on every open (showUI)
        self.wafer_cb_dict = {}
        self.strip = CurrentViewStrip()
        self.exportUI.stripLayout.addWidget(self.strip)
        # keep the whole dialog within the screen no matter how long the
        # test lists are (issue #202's cap, kept for the single page)
        self.applyScreenBounds()
        self.mainUI = parent
        self.translatorUI = QTranslator(self)
        self.translatorCode = QTranslator(self)
        self.AllTestItems = tuple()
        self.AllWaferItems = tuple()
        self.remainTestItems = []
        self.exportTestItems = []
        self.initTestListBox()
        # init search-related UI
        self.exportUI.SearchBox.textChanged.connect(self.searchInBox)
        self.exportUI.Clear.clicked.connect(self.exportUI.SearchBox.clear)
        # bind func to buttons
        self.exportUI.Addbutton.clicked.connect(self.onAdd)
        self.exportUI.AddAllbutton.clicked.connect(self.onAddAll)
        self.exportUI.Removebutton.clicked.connect(self.onRM)
        self.exportUI.RemoveAllbutton.clicked.connect(self.onRMAll)
        self.exportUI.contentAll.clicked.connect(lambda: self.toggleContents(True))
        self.exportUI.contentNone.clicked.connect(lambda: self.toggleContents(False))

        self.exportUI.toolButton.clicked.connect(self.outFileDialog)
        self.exportUI.confirmBtn.clicked.connect(self._confirmClicked)
        self.exportUI.cancelBtn.clicked.connect(self.close)
        # fork(falbany): issue #22 — modern confirm/cancel accents
        style_primary_button(self.exportUI.confirmBtn)
        style_neutral_button(self.exportUI.cancelBtn)

        # fork(falbany): modern exporter toggle
        self.exportUI.ModernReport_cb.setChecked(getSetting().gen.modern_export)
        self.exportUI.ModernReport_cb.toggled.connect(self.onModernToggled)
        gen_cfg = getSetting().gen
        self.exportUI.SplitTemperature_cb.setChecked(gen_cfg.split_temperature)
        self.exportUI.SplitTemperature_cb.toggled.connect(self.onSplitTemperatureToggled)
        # fork(falbany): Wafer Heat Map toggle (modern-only)
        # Wafer Heat Map: requested by the Stacked Wafer Map pill (single
        # source of truth) — the hidden alias starts unchecked and follows
        # the pill; the persisted setting no longer drives the sheet
        self.exportUI.WaferHeatMap_cb.setChecked(False)
        # fork(falbany): Test Correlation Map toggle (modern-only)
        self.exportUI.TestCorrelation_cb.setChecked(getSetting().gen.test_correlation)
        self.exportUI.TestCorrelation_cb.toggled.connect(self.onTestCorrelationToggled)
        # fork(falbany): Report Overview toggle (modern-only)
        self.exportUI.Overview_cb.setChecked(getSetting().gen.report_overview)
        self.exportUI.Overview_cb.toggled.connect(self.onOverviewToggled)
        self._sync_option_checkboxes()
        # wafer chip quick toggles (dialog-local selection, issue #102)
        self.exportUI.waferAll.clicked.connect(lambda: self.toggleWafers(True))
        self.exportUI.waferNone.clicked.connect(lambda: self.toggleWafers(False))
        # live-use: the wafer section is active only with wafers in the data
        # AND the Wafer Map sheet selected (user ruling)
        self.exportUI.Wafer_cb.toggled.connect(self._updateWaferGroupEnabled)
        # disable not implemented
        self.exportUI.PPQQ_cb.setHidden(True)
        self.exportUI.Correlation_cb.setHidden(True)
        # issue #102: wafer chips read as pills (mockup language)
        style_export_dialog(self)
        # the wafer section is hidden until the loaded data supplies wafers
        self._updateWaferGroupEnabled()

    def reapplyTheme(self) -> None:
        """Re-resolve every theme-token surface for the ACTIVE mode: the
        dialog stylesheet plus the children's own per-mode stylesheets."""
        style_export_dialog(self)
        self.refreshThemeSurfaces()

    def refreshThemeSurfaces(self) -> None:
        """Re-apply the per-mode styles the dialog's children carry in their
        own stylesheets (wafer pills and the confirm/cancel accents) — called
        on a live theme switch after the dialog stylesheet is re-resolved."""
        surfaces = EXPORT_SURFACES[resolve_theme_mode()]
        for pill in self.wafer_cb_dict.values():
            pill.applyPillStyle(surfaces)
        style_primary_button(self.exportUI.confirmBtn)
        style_neutral_button(self.exportUI.cancelBtn)

    def onModernToggled(self, checked: bool):
        # fork(falbany): persist modern exporter toggle
        getSetting().gen.modern_export = checked
        dumpConfigFile()
        self._sync_option_checkboxes()  # fork(falbany): options live only under Modern Report

    def onSplitTemperatureToggled(self, checked: bool):
        # fork(falbany): persist split temperature toggle
        getSetting().gen.split_temperature = checked
        dumpConfigFile()

    def onWaferHeatMapToggled(self, checked: bool):
        # fork(falbany): persist Wafer Heat Map toggle
        getSetting().gen.wafer_heat_map = checked
        dumpConfigFile()

    def onTestCorrelationToggled(self, checked: bool):
        # fork(falbany): persist Test Correlation Map toggle
        getSetting().gen.test_correlation = checked
        dumpConfigFile()

    def onOverviewToggled(self, checked: bool):
        # fork(falbany): persist Report Overview toggle
        getSetting().gen.report_overview = checked
        dumpConfigFile()

    def _modernEnabled(self) -> bool:
        """Whether the Modern report format is active — every Modern-only
        option is usable only then."""
        return self.exportUI.ModernReport_cb.isChecked()

    def _sync_option_checkboxes(self):
        # fork(falbany): these options are Modern-only — disabled with it
        # (issue #102: the DUT-selection surface is gone — window-fed now).
        # The disabled QSS rules dim every one of them so the unavailable
        # state is visible, not only blocked.
        enabled = self._modernEnabled()
        self.exportUI.SplitTemperature_cb.setEnabled(enabled)
        self.exportUI.WaferHeatMap_cb.setEnabled(enabled)
        self.exportUI.TestCorrelation_cb.setEnabled(enabled)
        self.exportUI.Overview_cb.setEnabled(
            enabled
        )  # fork(falbany): Report Overview is Modern-only too
        # the Stacked Wafer Map pill feeds the modern-only heat map sheet
        for witem, pill in self.wafer_cb_dict.items():
            if parseTestString(witem, True)[0] == -1:
                pill.setEnabled(enabled)

    def applyScreenBounds(self):
        """
        Cap the dialog to the available screen geometry, so it can never grow
        taller/wider than the screen no matter how long the test lists are —
        the dialog's own scroll areas scroll instead (issue #202's cap,
        kept for the single page).
        """
        screen = self.screen()
        if screen is None:
            screen = QtWidgets.QApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            self.setMaximumSize(max(avail.width() - 40, 400), max(avail.height() - 40, 300))

    def showEvent(self, event):
        # re-apply the screen bounds in case the dialog is shown on another
        # screen than the one it was created on
        self.applyScreenBounds()
        super().showEvent(event)
        # Qt 5 quirk: the dialog is parented to the main window, whose
        # root stylesheet contains `QScrollArea > QWidget > QWidget {
        # background: transparent; }`. A dialog stylesheet set at
        # construction can lose to that ancestor rule on the first polish,
        # wiping card/list/pill backgrounds until the stylesheet is set
        # again. Re-resolve once the dialog is actually being shown.
        self.reapplyTheme()

    def showUI(self):
        # used to determine the source of close event
        self.closeEventByThread = False
        self._prefillOutPath()
        # issue #102 (review finding): the wafer chips must mirror the
        # window's CURRENT file selection on every open — the user may have
        # re-filtered files since this dialog's lists were seeded
        self._rebuildWaferChips()
        # the strip mirrors the window's live DUT-level state on every open
        # — the dialogs are created once and re-shown
        self.strip.set_summary(summarize_window_state(self.mainUI))
        self._updateWaferGroupEnabled()
        self.exec_()

    def _prefillOutPath(self):
        """#50 hygiene: first open prefills <LOT>_report.xlsx in the recent
        folder (a typed path is never clobbered)."""
        if self.exportUI.plainTextEdit.toPlainText():
            return
        lot = ""
        di = self.mainUI.data_interface
        try:
            info = di.DatabaseFetcher.getFileInfo() if di is not None else {}
            lot = str((info.get("LOT_ID") or ("",))[0])
        except Exception:
            logger.warning("Output-path prefill: no file info", exc_info=True)
        name = f"{lot}_report.xlsx" if lot else "report.xlsx"
        folder = getSetting().gen.recent_dir or ""
        self.exportUI.plainTextEdit.setPlainText(os.path.join(folder, name))

    def _hasWaferData(self) -> bool:
        """True when the current wafer universe has at least one real wafer
        (the stacked entry alone is not wafer data)."""
        return bool(self.AllWaferItems) and any(
            not witem.startswith("-\t") for witem in self.AllWaferItems
        )

    def _waferSelectionActive(self) -> bool:
        """The wafer selection contributes to the export only when wafer
        data exists and the Wafer Map sheet is checked."""
        return self._hasWaferData() and self.exportUI.Wafer_cb.isChecked()

    def _updateWaferGroupEnabled(self):
        """The wafer section is shown only when the data has wafers, and
        active only when the Wafer Map sheet is checked. Both the card and
        its All/None header controls follow the section state."""
        has_wafers = self._hasWaferData()
        section = self.exportUI.wafersSection
        section.setVisible(has_wafers)
        section.setEnabled(has_wafers and self.exportUI.Wafer_cb.isChecked())

    def onAdd(self):
        """Move the selected AVAILABLE tests to the export list (a test
        lives in exactly one list — the partition the mockup shows)."""
        selectedIndex = self.selModel_remain.selection().indexes()

        if selectedIndex:
            items = [i.data() for i in selectedIndex]
            self.remainTestItems = [item for item in self.remainTestItems if item not in items]
            self.exportTestItems = self.exportTestItems + items

        # re-apply a non-empty search to BOTH refreshed lists after the move
        self.searchInBox()

    def onAddAll(self):
        self.exportTestItems = list(self.AllTestItems)
        self.remainTestItems = []
        self.searchInBox()

    def onRM(self):
        """Move the selected EXPORT tests back to the available list."""
        selectedIndex = self.selModel_export.selection().indexes()

        if selectedIndex:
            items = [i.data() for i in selectedIndex]
            self.exportTestItems = [
                item for item in self.exportTestItems if item not in items
            ]
            self.remainTestItems = self.remainTestItems + items
        self.searchInBox()

    def onRMAll(self):
        self.remainTestItems = list(self.AllTestItems)
        self.exportTestItems = []
        self.searchInBox()

    def outFileDialog(self):
        outPath = QFileDialog.getSaveFileName(
            self,
            caption=self.tr("Save Report As"),
            directory=getSetting().gen.recent_dir,
            filter=self.tr("Excel file (*.xlsx)"),
        )
        if outPath[0]:
            self.exportUI.plainTextEdit.setPlainText(outPath[0])

    def searchInBox(self):
        """Filter BOTH test lists with the current regex (case-insensitive).

        The underlying ``remainTestItems`` / ``exportTestItems`` partitions
        stay intact; only the displayed models are filtered, so moves under
        an active search move the visible matching rows and refresh both
        lists through this same method. An invalid regex shows all items.
        """
        text = self.exportUI.SearchBox.text()
        if text:
            try:
                pattern = re.compile(text, re.IGNORECASE)
            except re.error:
                pattern = None
        else:
            pattern = None
        if pattern is None:
            remain = list(self.remainTestItems)
            export = list(self.exportTestItems)
        else:
            remain = [item for item in self.remainTestItems if pattern.search(item)]
            export = [item for item in self.exportTestItems if pattern.search(item)]
        self.updateTestLists(remainList=remain, exportList=export)

    def updateTestLists(self, remainList=None, exportList=None):
        if remainList is not None:
            self.slm_remain.setStringList(remainList)
        if exportList is not None:
            self.slm_export.setStringList(exportList)
        # live counts reflect the partition totals (not the filtered rows)
        self.exportUI.test_selection.setTitle(
            self.tr("Available · %d") % len(self.remainTestItems)
        )
        self.exportUI.exportTest.setTitle(
            self.tr("Export list · %d selected") % len(self.exportTestItems)
        )

    def initTestListBox(self):
        self.slm_remain = QtCore.QStringListModel()
        self.exportUI.TestList.setModel(self.slm_remain)
        self.exportUI.TestList.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.exportUI.TestList.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.exportUI.TestList.doubleClicked.connect(self.onAdd)
        self.selModel_remain = self.exportUI.TestList.selectionModel()

        self.slm_export = QtCore.QStringListModel()
        self.exportUI.ExportTestList.setModel(self.slm_export)
        self.exportUI.ExportTestList.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.exportUI.ExportTestList.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.exportUI.ExportTestList.doubleClicked.connect(self.onRM)
        self.selModel_export = self.exportUI.ExportTestList.selectionModel()

    def refreshUI(self, completeTestList: list, completeWaferList: list):
        """Called by the main UI after loading a database (#102): seeds the
        test picker (export defaults to ALL tests) and stores the wafer
        universe. The DUT-level filters need no seeding — they are read
        live from the window at Confirm time."""
        # issue #102 ruled contract: tests default to ALL — the old dialog
        # defaulted to none and demanded a selection. True dual-list
        # partition (user ruling 2026-12-31): a test lives in exactly one
        # list; Search filters BOTH lists.
        self.AllTestItems = tuple(completeTestList)  # immutable
        self.exportTestItems = list(completeTestList)  # default = all
        self.remainTestItems = []
        self.searchInBox()
        self._completeWaferList = list(completeWaferList)
        self._rebuildWaferChips()

    def _rebuildWaferChips(self):
        """(Re)build the wafer chips from the window's CURRENT file
        selection (issue #102 review fix): the wafers of the checked files,
        plus one (Merged) entry per WAFER_ID spanning 2+ of them (issue #20
        rules; the same set the window's Wafer tab shows). All checked.
        The self-wrapping list bounds the dialog's width — many wafers
        never grow the window sideways."""
        checked_files = set(self.mainUI.getCheckedFiles())
        self.AllWaferItems = tuple(
            waferListWithMerged(getattr(self, "_completeWaferList", []), checked_files)
        )
        # clear the flow layout of the previous pills
        while self.exportUI.waferFlow.count():
            item = self.exportUI.waferFlow.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        self.wafer_cb_dict = {}
        for witem in self.AllWaferItems:
            wafer_idx, fid, name = parseTestString(witem, True)
            pill = _WaferPill(self.exportUI.wafersGroupBox)
            pill.setText(name)
            if wafer_idx == -1:
                pill.setToolTip(
                    "Stacked Wafer Map: overlay every selected wafer into one\n"
                    "heat map. Requires the Modern report format."
                )
            elif wafer_idx == MERGED_WAFER_INDEX:
                pill.setToolTip(
                    "Merged view: combine the files sharing this WAFER_ID\n"
                    "into one wafer map. Uncheck to export only per-file maps."
                )
            else:
                pill.setToolTip(
                    f"Wafer {name} from File {fid}: include it in the Wafer Map export."
                )
            pill.applyPillStyle(EXPORT_SURFACES[resolve_theme_mode()])
            pill.setChecked(True)
            pill.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            pill.toggled.connect(self._onWaferPillToggled)
            self.exportUI.waferFlow.addWidget(pill)
            self.wafer_cb_dict[witem] = pill
        # the pills are (re)built checked: sync the heat-map alias now —
        # it only updated on a user toggle before, so the DEFAULT stacked
        # request never registered (live-use: the sheet never exported)
        self.exportUI.WaferHeatMap_cb.setChecked(self._stackedPillChecked())
        self._sync_option_checkboxes()
        self._updateWaferGroupEnabled()

    def toggleWafers(self, on: bool):
        """All/None quick toggles for the wafer pills (issue #102)."""
        for pill in self.wafer_cb_dict.values():
            pill.setChecked(on)

    def toggleContents(self, on: bool):
        """All/None quick toggles for the available Report Content options
        (disabled Modern-only options keep their state)."""
        for cb in (
            self.exportUI.FileInfo_cb,
            self.exportUI.DUT_cb,
            self.exportUI.Trend_cb,
            self.exportUI.Histo_cb,
            self.exportUI.Bin_cb,
            self.exportUI.Wafer_cb,
            self.exportUI.Stat_cb,
            self.exportUI.GDR_DTR_cb,
            self.exportUI.TestCorrelation_cb,
            self.exportUI.Overview_cb,
        ):
            if cb.isEnabled():
                cb.setChecked(on)

    def _stackedPillChecked(self) -> bool:
        for witem, pill in self.wafer_cb_dict.items():
            if parseTestString(witem, True)[0] == -1:
                return pill.isChecked()
        return False

    def _onWaferPillToggled(self, _checked: bool):
        """The Stacked Wafer Map pill IS the Wafer Heat Map sheet request
        (single source of truth, user ruling 2026-12-31): keep the hidden
        engine alias in sync so `getSelectedContents` reports the section
        exactly when the stacked pill is checked."""
        self.exportUI.WaferHeatMap_cb.setChecked(self._stackedPillChecked())

    def waferChipDict(self) -> dict:
        """The live wafer pills (QToolButtons), keyed by their wafer-list
        item."""
        return dict(self.wafer_cb_dict)

    def getWaferSelection(self) -> dict:
        """The checked chips, WYSIWYG (issue #102 live-use: WHAT I CHECK IS
        WHAT IS EXPORTED — a (Merged) chip and its per-file chips are
        independent selections).

        - `stacked`: the Stacked Wafer Map chip feeds the stacked sheet
          (the Wafer Heat Map mixin owns that fetch/sheet).
        - `checked_tuples`: the explicitly checked per-file chips — the
          ONLY tuples that write per-file sheets.
        - `fetch_tuples`: `checked_tuples` + the per-file tuples UNDER
          checked (Merged) chips — everything the engine must fetch (the
          merged sheet synthesizes from its group's payloads).
        """
        selection = {
            "stacked": False,
            "checked_tuples": [],
            "fetch_tuples": [],
            "merged_requested": False,
        }
        # a hidden/disabled wafer section (no wafer data or Wafer Map
        # unchecked) contributes no selection at all — including the stacked
        # heat-map request
        if not self._waferSelectionActive():
            return selection
        # the stacked heat-map request is Modern-only (its pill is disabled
        # when Modern report format is off), so it never contributes then
        selection["stacked"] = self._stackedPillChecked() and self._modernEnabled()
        checked: list = []
        fetch: list = []
        for witem, pill in self.wafer_cb_dict.items():
            if not pill.isChecked():
                continue
            idx, fid, name = parseTestString(witem, True)
            if idx == -1:
                continue
            elif idx == MERGED_WAFER_INDEX:
                selection["merged_requested"] = True
                base = name[: -len(MERGED_LABEL_SUFFIX)]
                for other in self.AllWaferItems:
                    o_idx, o_fid, o_name = parseTestString(other, True)
                    if o_idx >= 0 and o_name == base:
                        fetch.append((o_idx, o_fid, o_name))
            else:
                checked.append((idx, fid, name))
                fetch.append((idx, fid, name))
        # order-preserving dedupe (a merged chip + its real chips overlap)
        selection["checked_tuples"] = list(dict.fromkeys(checked))
        selection["fetch_tuples"] = list(dict.fromkeys(fetch))
        return selection

    def mergedWaferRequested(self) -> bool:
        """Whether a (Merged) chip is checked — the generator synthesizes
        the merged map even outside Latest Only mode (live-use fix: the
        chip is first-class now)."""
        return bool(self.getWaferSelection()["merged_requested"])

    def getSelectedContents(self):
        selectedContents = []
        modern = self._modernEnabled()
        if self.exportUI.Trend_cb.isChecked():
            selectedContents.append(ReportSelection.Trend)
        if self.exportUI.Histo_cb.isChecked():
            selectedContents.append(ReportSelection.Histo)
        if self.exportUI.Bin_cb.isChecked():
            selectedContents.append(ReportSelection.Bin)
        if self.exportUI.Stat_cb.isChecked():
            selectedContents.append(ReportSelection.Stat)
        if self.exportUI.DUT_cb.isChecked():
            selectedContents.append(ReportSelection.DUT)
        if self.exportUI.FileInfo_cb.isChecked():
            selectedContents.append(ReportSelection.FileInfo)
        if self.exportUI.Wafer_cb.isChecked():
            selectedContents.append(ReportSelection.Wafer)
        # fork(falbany): modern-only — the classic exporter never sees this
        # member; the stacked pill only contributes while the wafer section
        # is active (data has wafers AND Wafer Map is checked) and the
        # Modern format is selected
        if (
            modern
            and self.exportUI.WaferHeatMap_cb.isChecked()
            and self._waferSelectionActive()
        ):
            selectedContents.append(ReportSelection.WaferHeatMap)
        # fork(falbany): modern-only — the classic exporter never sees this member
        if modern and self.exportUI.TestCorrelation_cb.isChecked():
            selectedContents.append(ReportSelection.TestCorrelation)
        # fork(falbany): modern-only — the classic exporter never sees this member
        if modern and self.exportUI.Overview_cb.isChecked():
            selectedContents.append(ReportSelection.Overview)
        if self.exportUI.GDR_DTR_cb.isChecked():
            selectedContents.append(ReportSelection.GDR_DTR)
        if self.exportUI.PPQQ_cb.isChecked():
            selectedContents.append(ReportSelection.PPQQ)
        if self.exportUI.Correlation_cb.isChecked():
            selectedContents.append(ReportSelection.Correlation)

        return selectedContents

    def getExportTestTuples(self):
        return [parseTestString(item) for item in self.exportTestItems]

    def getOutPath(self):
        path_out = self.exportUI.plainTextEdit.toPlainText()

        return path_out if hasWritableOutputDirectory(path_out) else None

    def _confirmClicked(self):
        """The single-page validations (issue #102): path, non-empty
        content selection, and — only when a chart sheet is selected — at
        least one test. The old file/head/site-empty check is gone: that
        state is not expressible anymore (the filters are window-fed), and
        an empty window view legitimately exports an empty report."""
        if self.getOutPath() is None:
            QMessageBox.warning(
                self,
                self.tr("Warning"),
                self.tr("Output directory is invalid, not writable or not existed\n"),
            )
            return

        selectedContents = self.getSelectedContents()
        if len(selectedContents) == 0:
            QMessageBox.warning(
                self, self.tr("Warning"), self.tr("Select at least one report content\n")
            )
            return

        testCount = len(self.getExportTestTuples())
        chart_sheets = {
            ReportSelection.Trend,
            ReportSelection.Histo,
            ReportSelection.Stat,
            ReportSelection.PPQQ,
            # fork(falbany): the map is built from these tests
            ReportSelection.TestCorrelation,
        }
        if testCount == 0 and len(set(selectedContents) & chart_sheets) > 0:
            QMessageBox.warning(
                self,
                self.tr("Warning"),
                self.tr(
                    "At least one test item should be selected when Trend/Histo/Statistic/NormalValidation/Test Correlation is checked\n"
                ),
            )
            return

        self.start()

    def start(self):
        selectedContents = self.getSelectedContents()
        reportPath = self.getOutPath()
        wafer_selection = self.getWaferSelection()
        waferTuples = list(wafer_selection["fetch_tuples"])
        # the Stacked chip feeds the heat-map sheet — its own sheet gate
        # decides whether that tuple rides (WYSIWYG: unchecked chip = no
        # stacked data in the export)
        if wafer_selection["stacked"]:
            waferTuples.append((-1, -1, "STACK"))
        merged_requested = wafer_selection["merged_requested"]
        # issue #102: snapshot the window's live DUT-filter state at Confirm
        # time. The progress dialog is modal, so this state cannot change
        # mid-export; the engine consumes the dict instead of reading
        # settings (which the dialog's duplicate DUT panel used to write).
        supersede_mode = self.mainUI.getSupersedeMode()
        dut_flags = {
            "hide_remeasured": supersede_mode == SupersedeMode.LATEST_ONLY,
            "keep_all_runs": supersede_mode == SupersedeMode.KEEP_ALL,
            "match_wafer_xy": self.mainUI.isMatchWaferXY(),
            "result_filter": {
                ResultMode.ALL: "all",
                ResultMode.PASS_ONLY: "pass_only",
                ResultMode.FAIL_ONLY: "fail_only",
            }[self.mainUI.getResultMode()],
            "exclude_aborted": self.mainUI.isExcludeAborted(),
            "manual_exclusions": True,
            "merged_wafers_requested": merged_requested,
            "explicit_wafer_tuples": tuple(wafer_selection["checked_tuples"]),
        }
        # the DUT-level filters are the WINDOW's live state at Confirm time
        # (the modal progress keeps it stable through export)
        selectedFiles = self.mainUI.getCheckedFiles()
        selectedHeads = self.mainUI.getCheckedHeads()
        selectedSites = self.mainUI.getCheckedSites()
        testTuples = self.getExportTestTuples()

        # determine the max value of progress bar
        totalLoopCnt = 0
        if ReportSelection.Trend in selectedContents:
            totalLoopCnt += len(testTuples) * len(selectedSites) * len(selectedHeads)
        if ReportSelection.Histo in selectedContents:
            totalLoopCnt += len(testTuples) * len(selectedSites) * len(selectedHeads)
        # fork(falbany): classic Stat ticks only — in Modern mode Stat_cb
        # drives the Test Statistics matrix, whose 1+N ticks hook #5 below
        # adds (unguarded, the term double-counted the Modern denominator)
        if ReportSelection.Stat in selectedContents and not getSetting().gen.modern_export:
            totalLoopCnt += (
                len(testTuples) * len(selectedSites) * len(selectedHeads) * len(selectedFiles)
            )
        if ReportSelection.Bin in selectedContents:
            totalLoopCnt += len(selectedSites) * len(selectedHeads)
        if ReportSelection.FileInfo in selectedContents:
            totalLoopCnt += 1
        if ReportSelection.DUT in selectedContents and not getSetting().gen.modern_export:
            totalLoopCnt += 1 + len(testTuples)  # dut info part + test part
        # fork(falbany): hook #5 — modern DUT-block denominator (1 context
        # fetch tick + one tick per test per selected sheet; Stat_cb drives
        # the Test Statistics matrix in Modern mode only, so the classic
        # Stat sheet never counts here). Also fixes the pre-existing
        # ride-along overshoot (the per-DUT sheet's ticks were never counted).
        if getSetting().gen.modern_export and (
            ReportSelection.DUT in selectedContents
            or ReportSelection.Stat in selectedContents
            # fork(falbany): the Test Correlation Map rides the same DUT
            # block (context tick counted, its sheets are tickless)
            or ReportSelection.TestCorrelation in selectedContents
        ):
            from deps.exporter.progress import dut_block_loop_count  # lazy, like wafer_merge below

            totalLoopCnt += dut_block_loop_count(
                test_count=len(testTuples),
                stat_selected=ReportSelection.Stat in selectedContents,
                dut_selected=ReportSelection.DUT in selectedContents,
                correlation_selected=ReportSelection.TestCorrelation in selectedContents,
            )
        if ReportSelection.Wafer in selectedContents:
            if getSetting().gen.modern_export:
                # fork(falbany): the stacked tuple's tick moved to the Wafer
                # Heat Map denominator below — the modern Wafer Map writes
                # real tuples + merged groups only (issue #13); merged-only
                # IDs suppress their per-file sheet (issue #102 live-use)
                explicit = {
                    tuple(w) for w in dut_flags.get("explicit_wafer_tuples") or ()
                }
                totalLoopCnt += sum(
                    1
                    for w in waferTuples
                    if w[0] != -1 and (not explicit or tuple(w) in explicit)
                )
            else:
                totalLoopCnt += len(waferTuples)
            if dut_flags["hide_remeasured"] or dut_flags.get("merged_wafers_requested"):
                # 2026-11-13 wafer merge: one extra (Merged) sheet per
                # real wafer ID spanning 2+ tuples (one progress tick each);
                # issue #102 live-use: a checked (Merged) chip requests the
                # merged sheet in any mode
                from deps.exporter.wafer_merge import (
                    merged_wafer_groups,
                )  # lazy, like the generator import below

                totalLoopCnt += len(merged_wafer_groups(waferTuples))
        # fork(falbany): Wafer Heat Map denominator (issue #13) — one sheet,
        # one tick, only when a stacked tuple exists; classic never counts it
        if (
            getSetting().gen.modern_export
            and ReportSelection.WaferHeatMap in selectedContents
            and any(w[0] == -1 for w in waferTuples)
        ):
            totalLoopCnt += 1
        if ReportSelection.GDR_DTR in selectedContents:
            totalLoopCnt += 1

        # fork(falbany): select report generator
        if getSetting().gen.modern_export:
            from deps.exporter.generator import (
                ModernReportGenerator,
            )  # lazy: avoids hard dep at import time

            gen_class = ModernReportGenerator
        else:
            gen_class = reportGenerator
        self.pd = progressDisplayer(parent=self)
        rinfo = (
            selectedContents,
            testTuples,
            selectedFiles,
            selectedHeads,
            selectedSites,
            reportPath,
            waferTuples,
            totalLoopCnt,
            dut_flags,
        )
        self.pd.setReportInfo(rinfo, generator_class=gen_class)
        # self.pd.getDutSummaryFromParent([1], [-1], [0, 1], {})
        # print(self.pd.channel.dataListChannel)
        self.pd.start()
        if self.pd.errorOccured:
            # error occured
            title = self.tr("Error occurred")
            msg = self.tr("Something's wrong when exporting, you can still check the report in:")
        elif self.pd.closeEventByThread:
            # end normally
            title = self.tr("Export completed!")
            msg = self.tr("Report path:")
        else:
            # aborted
            title = self.tr("Process Aborted!")
            msg = self.tr("Partial report is saved in:")

        showCompleteMessage(
            self.tr,
            reportPath,
            title,
            f"{msg}\n\n{reportPath}\n",
            QMessageBox.Icon.Information,
        )

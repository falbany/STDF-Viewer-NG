"""LoaderMixin — the load pipeline: file loading, session restore, status polling, abandoned-load handling (window split, issue #81).

File-level pylint policy (ruled 2026-12-28): the methods here moved verbatim
from MyWindow and carry its structural findings; the decomposition pass
(genPlot/onSelect/stats) retires these disables.
"""
# pylint: disable=too-many-public-methods,too-many-branches,too-many-statements,missing-function-docstring

import logging
import os
import sys
import traceback

from PyQt5 import QtCore, QtSql
from PyQt5.QtCore import pyqtSlot as Slot
from PyQt5.QtWidgets import QApplication, QMessageBox

from deps.DataInterface import DataInterface
from deps.SharedSrc import (
    LOG_NAME,
    SIMPLE_PROBE,
    setSettingDefaultColor,
    setSettingDefaultSymbol,
    tab,
)

logger = logging.getLogger(LOG_NAME)


class LoaderMixin:
    """The load pipeline, moved verbatim from MyWindow (issue #81): starting
    the StdfLoader, handing the loaded DataInterface to the UI, the index-
    build status polling, and the abandoned-load rollback. Reads host state
    MyWindow still owns (loader, ui, signals, db_dut, data_interface and the
    _fileLoading/_abandoned/_preDB/_dbProduced/_pendingMergedLoad/
    _closeOnFinish load-state flags)."""

    def callFileLoader(self, paths: list[list[str]], is_merged: bool = False):
        """
        Open input STDF files groups
        """
        if paths:
            self._pendingMergedLoad = is_merged
            # fork(falbany) issue #71: name the batch on the chip before
            # the parse starts — the bare percentage never said WHAT was
            # loading. Multi-file groups count every file; a single file
            # shows its basename instead. The chip guard is independent
            # of the zone: the facade rides ui.loaderProgress either way.
            chip = getattr(self.ui, "loaderProgress", None)
            setPhase = getattr(chip, "set_phase", None)
            if setPhase is not None:
                fileCount = sum(len(group) for group in paths)
                if fileCount == 1:
                    setPhase(self.tr("Loading {0}…").format(os.path.basename(paths[0][0])))
                else:
                    setPhase(self.tr("Loading {0} files…").format(fileCount))
            self.loader.loadFile(paths)

    def restorePreviousSession(self):
        """
        looking for database of previous loaded
        stdf files
        """
        dbFolder = os.path.join(sys.appDataFolder, "logs")  # pylint: disable=no-member
        dbs = [f for f in os.listdir(dbFolder) if f.endswith(".db")]
        if dbs:
            dbPath = os.path.join(dbFolder, dbs[0])
            self.loadDatabase(dbPath)

    def loadDatabase(self, dbPath: str):
        self._pendingMergedLoad = None
        di = DataInterface()
        di.dbPath = dbPath
        self.signals.dataInterfaceSignal.emit(di)

    @Slot(object)
    def updateData(self, newDI: DataInterface):
        if newDI is not None:
            # a cancelled load arrives as None, only a real one counts
            self._dbProduced = True
            # clear old images & tables
            self.clearAllContents()
            # close old data interface first
            if self.data_interface is not None:
                self.data_interface.close()
            # close dut summary database if opened
            if self.db_dut.isOpen():
                self.db_dut.close()

            # working on the new object
            self.data_interface = newDI
            self.data_interface.loadDatabase()
            # open new dut summary database
            self.db_dut.setDatabaseName(self.data_interface.dbPath)
            # the fetcher may build query indexes in the background, so let the
            # Qt connection wait out a commit instead of failing
            # access db using read-only mode
            self.db_dut.setConnectOptions("QSQLITE_OPEN_READONLY;QSQLITE_BUSY_TIMEOUT=5000")
            if not self.db_dut.open():
                raise RuntimeError(f"Database cannot be opened by Qt: {self.data_interface.dbPath}")
            # QtSql is a second SQLite version in this process, it cannot see F_GETLK
            # in Rust fetcher, so it will attach to the WAL index and resets it on first
            # statement, leading to SIGBUS if index building thread is running on macOS/Linux.
            #
            # Add a simple query before starting index build thread avoids the issue.
            QtSql.QSqlQuery(SIMPLE_PROBE, self.db_dut)
            # fork(falbany): issue #208 merge mode + exact WaferIndex lookup
            # read via already-open QtSql connection before index build starts
            self.data_interface.setMergeMode(self._pendingMergedLoad)
            if self.data_interface.containsWafer:
                self.data_interface.setWaferIndexMap(self._readWaferIndexMap())
            # index build thread must be started after QtSql's first statement
            self.data_interface.DatabaseFetcher.startIndexBuild()

            # report the background index build in the status bar
            self.startIndexStatusPolling()

            # disable/enable wafer tab
            self.ui.tabControl.setTabEnabled(tab.Wafer, self.data_interface.containsWafer)
            self._syncDutSelectionWidgets()

            # update listView
            self.completeTestList = self.data_interface.completeTestList
            self.completeWaferList = self.data_interface.completeWaferList
            self.refreshTestList()
            # rebuild the file/head/site checkboxes for the new database
            self.availableSites = self.data_interface.availableSites
            self.availableHeads = self.data_interface.availableHeads
            self.refreshFileCheckbox()
            self.refreshTemperatureCheckbox()
            self.refreshHeadCheckbox()
            self.refreshSiteCheckbox()
            # fork(falbany) issue #71: the left status zone now carries the
            # persistent counts (same numbers the File Info header shows);
            # guarded so holders/tests without the zone are untouched
            zone = getattr(self, "statusZone", None)
            if zone is not None:
                zone.set_load_state("ready")
                zone.set_counts(
                    self.data_interface.num_files,
                    len(self.completeTestList),
                    len(self.availableSites),
                )
            # update UI
            setSettingDefaultColor(
                self.availableSites, self.data_interface.SBIN_dict, self.data_interface.HBIN_dict
            )
            setSettingDefaultSymbol(self.data_interface.num_files)
            # remove existing color btns
            self.settingUI.removeColorBtns()
            self.settingUI.initColorBtns(
                self.availableSites, self.data_interface.SBIN_dict, self.data_interface.HBIN_dict
            )
            self.settingUI.removeSymbolBtns()
            self.settingUI.initSymbolBtns(self.data_interface.num_files)
            self.exporter.refreshUI(self.completeTestList, self.completeWaferList)
            self.connectCheckbox()
            self.updateFileHeader()
            self.updateDutSummaryTable()
            self.updateGDR_DTR_Table()
            self.onSelect()
            # fork(falbany): issue #69 — after a full load the badges reflect
            # the new populations (idempotent; onSelect refreshes them too)
            self._updateSectionCounts()

    @Slot(str, bool, bool, bool)
    def updateStatus(self, new_msg, info=False, warning=False, error=False, duration=0):
        # duration 0 keeps the message, like it always did
        self.statusBar().showMessage(new_msg, duration)
        if info:
            QMessageBox.information(self, self.tr("Info"), new_msg)
        elif warning:
            QMessageBox.warning(self, self.tr("Warning"), new_msg)
            logger.warning(new_msg)
        elif error:
            QMessageBox.critical(self, self.tr("Error"), new_msg)
            # sys.exit()
        QApplication.processEvents()

    @Slot(str, int)
    def updateLoadStatus(self, new_msg, duration: int):
        """Status bar messages of the loader, the caller sets how long they stay"""
        self.updateStatus(new_msg, duration=duration)

    def startIndexStatusPolling(self):
        """Report the background index build (started by updateData)."""
        if not hasattr(self, "indexStatusTimer"):
            self.indexStatusTimer = QtCore.QTimer(self)
            self.indexStatusTimer.setInterval(400)
            self.indexStatusTimer.timeout.connect(self.pollIndexStatus)
        self.indexStatusTimer.start()

    def pollIndexStatus(self):
        if self.data_interface is None or not self.data_interface.dbConnected:
            self.indexStatusTimer.stop()
            return
        state, elapsed_ms = self.data_interface.DatabaseFetcher.indexBuildState()
        INDEX_DONE = 2
        INDEX_NONE = 3
        # report the duration once it is done
        if state in (INDEX_DONE, INDEX_NONE):
            self.indexStatusTimer.stop()
            if state == INDEX_DONE:
                self.statusBar().showMessage(
                    self.tr("Database index ready, building for {0} sec").format(
                        round(elapsed_ms / 1000, 1)
                    ),
                    4000,
                )

    @Slot()
    def onLoaderFinished(self):
        """The loader thread is done, stopped early or finished normally."""
        self._fileLoading = False
        if self._closeOnFinish:
            # a build that was stopped never reaches the "database is ready" path
            self.close()

    @Slot(int)
    def onLoaderProgress(self, num: int):
        self.ui.loaderProgress.setValue(min(num, 10000))
        self.ui.loaderProgress.setFormat("%.2f%%" % (num / 100.0))  # pylint: disable=consider-using-f-string
        self.ui.loaderProgress.show()

    @Slot()
    def onTerminateLoad(self):
        if not self._fileLoading:
            # fork(falbany) issue #46: Stop also cancels a running chart build
            if getattr(self, "_chartBuildActive", False):
                self._stopChartBuild()
            return
        if not self.loader.askAbandon():
            return
        if not self._fileLoading:
            # load complete while user gives up,
            # discard the completed db.
            self.loader.abandon()
            self.onLoadEnd()
            return
        # prevent repeated button triggers
        self.ui.stopLoadButton.setEnabled(False)
        self.loader.abandon()

    def onLoadState(self, loading: bool):
        """Lock certain functionalities during new file loading"""
        # fork(falbany) issue #71: the status-zone dot tracks the load
        # lifecycle (guarded — holders without a statusZone gate as before)
        zone = getattr(self, "statusZone", None)
        if loading:
            # fork(falbany) issue #46: a load replaces the charts being built
            self._cancelChartBuild()
            self._dbProduced = False
            self._abandoned = False
            # the database to go back to when the load is abandoned
            self._preDB = (
                self.data_interface.dbPath
                if self.data_interface is not None and self.data_interface.dbConnected
                else ""
            )
            if zone is not None:
                zone.set_load_state("loading")
        self._fileLoading = loading
        self.ui.tabControl.setTabEnabled(tab.Info, True)
        for index in range(self.ui.tabControl.count()):
            if index == tab.Wafer:
                # the file decides this one, unlocking it here overrides updateData
                continue
            if index != tab.Info:
                self.ui.tabControl.setTabEnabled(index, not loading)
        # File Info stays visible, the other pages cannot be opened
        for index in range(self.ui.infoBox.count()):
            if index != 0:
                self.ui.infoBox.setItemEnabled(index, not loading)
        if loading:
            self.ui.tabControl.setCurrentIndex(tab.Info)
            self.ui.infoBox.setCurrentIndex(0)
            self.ui.stopLoadButton.setEnabled(True)
            self.ui.stopLoadButton.show()
        # selection acts on the loaded database
        self.ui.Selection_stackedWidget.setEnabled(not loading)
        # disable actions during loading to prevent race conditions
        for action in (
            "actionOpen",
            "actionMerge",
            "actionFailMarker",
            "actionExport",
            "actionLoad_Session",
            "actionSave_Session",
        ):
            getattr(self.ui, action).setEnabled(not loading)
        if not loading:
            # fork(falbany) issue #71: the dot goes green only for a
            # database that actually connected; an abandoned/failed load
            # drops back to the gray idle state
            if zone is not None:
                connected = bool(
                    self.data_interface is not None and self.data_interface.dbConnected
                )
                zone.set_load_state("ready" if connected else "idle")
            self.onLoadEnd()

    def markAbandoned(self):
        # called by the loader when the user gives up on the running load
        self._abandoned = True

    def onLoadEnd(self):  # pylint: disable=inconsistent-return-statements
        """The load is over, restore"""
        self.ui.loaderProgress.hide()
        self.ui.stopLoadButton.hide()
        current = self.data_interface.dbPath if self.data_interface is not None else ""
        if self._abandoned:
            if self._preDB and current and current != self._preDB:
                # new database already in place, restore the old one
                return self.loadDatabase(self._preDB)
            if not current and self._preDB:
                # the load was abandoned before any database arrived, nothing to put back
                return
            if not self._preDB:
                # nothing was opened before, so the header read is all there is
                # and the abandoned file must not be left on screen
                return self.clearAbandonedLoad()
        if not self._dbProduced:
            if self.data_interface is not None and self.data_interface.dbConnected:
                self.updateFileHeader()
            else:
                self.applyFileInfoRows([])

    def clearAbandonedLoad(self):
        """Drop the header of an abandoned load"""
        self.clearAllContents()
        if self.data_interface is not None:
            self.data_interface.close()
            self.data_interface = None
        if self.db_dut.isOpen():
            self.db_dut.close()
        self.applyFileInfoRows([])

    def onException(self, errorType, errorValue, tb):
        logger.error("Uncaught Error occurred", exc_info=(errorType, errorValue, tb))
        errMsg = traceback.format_exception(errorType, errorValue, tb, limit=0)
        self.updateStatus("\n".join(errMsg), False, False, True)

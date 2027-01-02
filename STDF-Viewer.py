#
# STDF Viewer.py - STDF Viewer
#
# Author: noonchen - chennoon233@foxmail.com
# Created Date: December 13th 2020
# -----
# Last Modified: Sat Oct 10 2026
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


import atexit
import contextlib
import logging
import os
import shutil
import sys

import rust_stdf_helper
from PyQt5 import QtCore, QtGui, QtSql, QtWidgets
from PyQt5.QtCore import Qt, QTranslator
from PyQt5.QtCore import pyqtSignal as Signal
from PyQt5.QtWidgets import QApplication, QFileDialog, QMessageBox

from deps.app_version import (
    currentVersion,
    isNewer,
    latestRelease,
)  # fork(falbany): NG#3 — the git tag is the version's only source
from deps.DataInterface import DataInterface
from deps.dut_selection import DutSelectionMixin
from deps.loader import LoaderMixin
from deps.panel.charts_tabs import ChartsTabsMixin
from deps.panel.data_tables import DataTablesMixin
from deps.panel.filters_panel import SEARCH_FOCUS_SHORTCUT, FiltersPanelMixin
from deps.panel.stats_panel import StatsPanelMixin
from deps.reporting import ReportingMixin
from deps.SharedSrc import (
    FILE_FILTER,
    LOG_NAME,
    dumpConfigFile,
    getIcon,
    getSetting,
    init_logger,
    isMac,
    loadConfigFile,
    loadFonts,
    runInQThread,
    tab,
    translate_const_dicts,
    updateRecentFolder,
)
from deps.StdLoader import StdfLoader
from deps.theme import (
    apply_saved_theme,
    style_chart_tabs,
    style_main_window,
    style_toolbox,
)  # fork(falbany): issue #22 — light/dark theme selection
from deps.ui.dialogs.uic_stdConverter import StdfConverter
from deps.ui.dialogs.uic_stdDebug import stdDebugPanel
from deps.ui.dialogs.uic_stdDutData import DutDataDisplayer
from deps.ui.dialogs.uic_stdExporter import stdfExporter
from deps.ui.dialogs.uic_stdFailMarker import FailMarker
from deps.ui.dialogs.uic_stdMerge import MergePanel
from deps.ui.dialogs.uic_stdSettings import stdfSettings

# pyqt5
from deps.ui.forms.stdfViewer_MainWindows import Ui_MainWindow
from deps.ui.status_zone import install_status_feedback
from deps.ui.transSrc import transDict
from deps.ViewerInstance import ViewerInstance
from deps.workspace import (
    install_workspace,
)  # fork(falbany): NG#1 — dockable sidebar and Test Statistics

# pyside2
# from deps.ui.forms.stdfViewer_MainWindows_side2 import Ui_MainWindow
# from PySide2 import QtCore, QtWidgets, QtGui
# from PySide2.QtWidgets import QApplication, QFileDialog, QAbstractItemView, QMessageBox
# from PySide2.QtCore import Qt, QTranslator, Signal, Slot
# pyside6
# from deps.ui.forms.stdfViewer_MainWindows_side6 import Ui_MainWindow
# from PySide6 import QtCore, QtWidgets, QtGui
# from PySide6.QtWidgets import QApplication, QFileDialog, QAbstractItemView, QMessageBox
# from PySide6.QtCore import Qt, QTranslator, Signal, Slot

# high dpi support
QApplication.setHighDpiScaleFactorRoundingPolicy(
    QtCore.Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
)

# application name is required to use
# `StandardLocation.AppDataLocation`
QtCore.QCoreApplication.setApplicationName("STDF-Viewer")

Version = f"V{currentVersion()}"

if getattr(sys, "frozen", False):
    resourceFolder = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(sys.executable)))
    # following files are put to AppDataLocation when FROZEN:
    # - STDF-Viewer.config
    # - Logs
    # - Databases
    # - User-added fonts
    appDataFolder = QtCore.QStandardPaths.writableLocation(
        QtCore.QStandardPaths.StandardLocation.AppDataLocation
    )
else:
    # dev env, use .py source folder to load/save everything
    resourceFolder = os.path.dirname(os.path.abspath(__file__))
    # fork(falbany): an installed wheel has no pyproject.toml next to this
    # script, so config/logs/databases/fonts belong in the user's app-data folder
    if os.path.isfile(os.path.join(resourceFolder, "pyproject.toml")):
        appDataFolder = resourceFolder
    else:
        appDataFolder = QtCore.QStandardPaths.writableLocation(
            QtCore.QStandardPaths.StandardLocation.AppDataLocation
        )

sys.resourceFolder = resourceFolder
sys.appDataFolder = appDataFolder
sys.CONFIG_PATH = os.path.join(appDataFolder, "STDF-Viewer.config")

# logger
init_logger(appDataFolder)
logger = logging.getLogger(LOG_NAME)


class signals4MainUI(QtCore.QObject):
    dataInterfaceSignal = Signal(object)  # get `DataInterface` from loader
    statusSignal = Signal(str, bool, bool, bool)  # status bar
    loadStatusSignal = Signal(str, int)  # status bar, loader messages with a timeout
    showDutDataSignal_TrendHisto = Signal(list)  # trend & histo
    showDutDataSignal_Bin = Signal(list)  # bin chart
    showDutDataSignal_Wafer = Signal(list)  # wafer
    excludeDutDataSignal_TrendHisto = Signal(list)  # manual exclusion, trend & histo
    excludeDutDataSignal_Wafer = Signal(list)  # manual exclusion, wafer
    metadataSignal = Signal(object)  # File Info read before the database


class StdfApplication(QApplication):
    """
    QApplication subclass for handling
    stdf file open requests and drag-and-drop events.
    """

    filesOpenSignal = Signal(list)

    def __init__(self, argv):
        super().__init__(argv)
        self._openRequests = []
        self._dropTargets = []
        # a copy of sys.argv for macOS, because command line args
        # are converted to QFileOpenEvent on macOS, the list is
        # for filtering unwanted QFileOpenEvent.
        self._cliPaths = {os.path.realpath(p) for p in sys.argv} if isMac else set()
        # function to determine if the app can accept dropped files,
        # updated by `MyWindow`.
        self.canAcceptDrop = lambda: True

    def acceptDropsOn(self, *widgets):
        """
        Handle the files dropped on the given widgets.
        """
        for widget in widgets:
            widget.setAcceptDrops(True)
            widget.installEventFilter(self)
        self._dropTargets.extend(widgets)

    def event(self, e):
        if e.type() == QtCore.QEvent.Type.FileOpen:
            # only macOS has this event
            path = e.url().toLocalFile() or e.file()
            # macOS AppKit converts cli args as file open requests,
            # ignore any request whose path belongs to cli so that:
            # 1. non-stdf path (such as *.py) will not be triggered.
            # 2. avoid duplicate trigger.
            # 3. real finder file event is unaffected.
            if path and os.path.realpath(path) not in self._cliPaths:
                self._openRequests.append(path)
                # ensure all files are appended before calling `_openRequestedFiles`
                QtCore.QTimer.singleShot(0, self._openRequestedFiles)
            return True
        return super().event(e)

    def _openRequestedFiles(self):
        if self._openRequests:
            paths, self._openRequests = self._openRequests, []
            self.filesOpenSignal.emit(paths)

    def eventFilter(self, widget, event):
        # modified from https://stackoverflow.com/questions/18001944/pyqt-drop-event-without-subclassing
        if widget not in self._dropTargets:
            return False

        if event.type() == QtCore.QEvent.Type.DragEnter:
            if event.mimeData().hasUrls():
                # the drop event only follows once this one is accepted
                event.accept()
                return True
            event.ignore()
            return False

        if event.type() == QtCore.QEvent.Type.Drop and event.mimeData().hasUrls():
            if not self.canAcceptDrop():
                # a load is in progress, ignore any dropped files
                event.ignore()
            else:
                event.accept()
                self.filesOpenSignal.emit([url.toLocalFile() for url in event.mimeData().urls()])
            return True

        return False


class MyWindow(FiltersPanelMixin, ChartsTabsMixin, StatsPanelMixin, DataTablesMixin, DutSelectionMixin, LoaderMixin, ReportingMixin, QtWidgets.QMainWindow):
    # number of checkboxes per row in
    # file/head/site selection grids
    CHECKBOX_PER_ROW = 4
    # visible rows in the File Selection scroll area before it scrolls
    MAX_VISIBLE_FILE_ROWS = 4
    # fork(falbany) issue #46: time budget of one chart-build timer slice
    CHART_BUILD_SLICE_MS = 40

    def __init__(self):
        super().__init__()
        self.ui = Ui_MainWindow()
        self.ui.setupUi(self)
        # fork(falbany): issue #22 — the generated infoBox tabs hardcode a
        # light-gray background that glares in dark mode; palette-aware tabs
        style_toolbox(self.ui.infoBox)
        # fork(falbany): issue #22 — modern scrollbars/rows + rounded tabs
        style_main_window(self)
        self.ui.tabControl.setTabShape(QtWidgets.QTabWidget.Rounded)
        # whether the load currently running (or the last one) got a database
        self._dbProduced = False
        # whether a load is running right now
        self._fileLoading = False
        # the database to go back to when a load is abandoned
        self._preDB = ""
        # whether the user gave up on the load that is running
        self._abandoned = False
        # the window asked to close while a load was running
        self._closeOnFinish = False
        sys.excepthook = self.onException
        # load fonts and config file
        loadFonts()
        loadConfigFile()
        # fork(falbany): NG#1 — docks must exist before changeLanguage
        self.workspace = install_workspace(self)
        # fork(falbany) issue #71: swap the form's status bar for the P7
        # feedback bar — permanent context zones + the load-progress chip
        # (rebinds ui.loaderProgress; rescues stopLoadButton first)
        install_status_feedback(self)
        # data_interface for processing requests by GUI
        # and reading data from database
        self.data_interface = None
        # database for dut summary and GDR/DTR table
        self.db_dut = QtSql.QSqlDatabase.addDatabase("QSQLITE")
        # used for detecting tab changes
        self.preTab = None
        # used for detecting selection changes
        self.selectionTracker = {}
        # fork(falbany) issue #46: chunked chart build state (see updateTabContent)
        self._chartBuildGen = 0
        self._chartBuildActive = False
        self._chartBuildQueue = []
        self._chartBuildLayout = None
        self._chartBuildCtx = None
        self._chartBuildTotal = 0
        self._chartBuildBuilt = 0
        # issue #54: one (label, CorrStats) row per built correlation pair
        self._correlationStatsRows = []
        # dict to store site/head checkbox objects
        self.site_cb_dict = {}
        self.head_cb_dict = {}
        # dict to store the file id checkbox objects
        self.file_cb_dict = {}
        # full File Info rows of the loaded database, the table shows a filtered view
        self.fileMetaData = []
        # fork(falbany): bound the Files section height and scroll its grid
        # when a huge amount of files is loaded
        self._buildFileSelectionScrollUI()
        # hide the Files section until multiple files are loaded
        self.ui.section_files.hide()
        # fork(falbany) issue #69: the section stays collapsed on the default
        # first-load path — remember its capped visible-rows budget and apply
        # it only once the user expands it (refreshFileCheckbox skips the
        # size steal while the section is collapsed)
        self._filesPreferredHeight = 0
        self.ui.section_files.collapsedChanged.connect(self._onFilesSectionCollapsed)
        # fork(falbany) issue #30: alias the Temperatures section the UI file
        # builds empty (issue #69); hidden until >= 2 temperature groups resolve
        self._buildTemperatureSelectionUI()
        self.temp_cb_dict = {}
        self.temperature_selection.hide()
        # issue #54: Correlate tab picker bar (single "B" combo + overlay
        # toggles); the TestList itself stays active and drives the "A" side
        self._buildCorrelationPickerUI()
        self.correlationTestBCombo.currentTextChanged.connect(self._onCorrelationPickerChanged)
        self.correlationIdentityCb.toggled.connect(self._onCorrelationPickerChanged)
        self.correlationFitCb.toggled.connect(self._onCorrelationPickerChanged)
        # track widgets whose click signal has already been connected
        self._connectedCbs = set()
        # fork(falbany): issue #208 track whether pending load came from MergePanel
        self._pendingMergedLoad: bool | None = None
        self.translatorUI = QTranslator(self)
        self.translatorCode = QTranslator(self)
        # init and connect signals
        self.signals = signals4MainUI()
        self.signals.dataInterfaceSignal.connect(self.updateData)
        self.signals.statusSignal.connect(self.updateStatus)
        self.signals.loadStatusSignal.connect(self.updateLoadStatus)
        self.signals.metadataSignal.connect(self.showEarlyFileInfo)
        self.signals.showDutDataSignal_TrendHisto.connect(self.onReadDutData_TrendHisto)
        self.signals.showDutDataSignal_Bin.connect(self.onReadDutData_Bin)
        self.signals.showDutDataSignal_Wafer.connect(self.onReadDutData_Wafer)
        self.signals.excludeDutDataSignal_TrendHisto.connect(self.onExcludeDuts_TrendHisto)
        self.signals.excludeDutDataSignal_Wafer.connect(self.onExcludeDuts_Wafer)
        # init loader
        self.loader = StdfLoader(self.signals, self)
        self.loader.signals.closeSignal.connect(self.onLoaderFinished)
        self.loader.signals.progressBarSignal.connect(self.onLoaderProgress)
        # sub windows
        self.mergePanel = MergePanel(self)
        self.failmarker = FailMarker(self)
        self.exporter = stdfExporter(self)
        self.settingUI = stdfSettings(self)
        self.dutDataDisplayer = DutDataDisplayer(self)
        self.debugPanel = stdDebugPanel(self)
        # update icons for actions and widgets
        self.updateIcons()
        self.init_TestList()
        self.init_DataTable()
        self.connectCheckbox()
        # enable drop file
        self.enableDragDrop()
        # init actions
        self.ui.actionOpen.triggered.connect(self.openNewFile)
        self.ui.actionMerge.triggered.connect(self.onMerge)
        self.ui.actionLoad_Session.triggered.connect(self.onLoadSession)
        self.ui.actionSave_Session.triggered.connect(self.onSaveSession)
        self.ui.actionFailMarker.triggered.connect(self.onFailMarker)
        self.ui.actionExport.triggered.connect(self.onExportReport)
        self.ui.actionSettings.triggered.connect(self.onSettings)
        self.ui.actionAbout.triggered.connect(self.onAbout)
        self.ui.actionReadDutData_DS.triggered.connect(self.onReadDutData_DS)
        self.ui.actionExcludeDut_DS.triggered.connect(self.onExcludeDut_DS)
        self.ui.actionReadDutData_TS.triggered.connect(self.onReadDutData_TS)
        self.ui.actionFetchDuts.triggered.connect(lambda: self.onFetchAllRows(self.ui.dutInfoTable))
        self.ui.actionFetchDatalog.triggered.connect(
            lambda: self.onFetchAllRows(self.ui.datalogTable)
        )
        self.ui.actionAddFont.triggered.connect(self.onAddFont)
        self.ui.actionToXLSX.triggered.connect(self.onToXLSX)
        # init search-related UI
        # fork(falbany): issue #69 — inline search row: the field drives the
        # proxy filter AND the live n-of-m count; a standard-style magnifier
        # leads, a title-bar close icon clears inline; Ctrl+F (rendered ⌘F
        # on macOS) re-shows the dock, expands Tests and focuses the field
        self.ui.SearchBox.setPlaceholderText(self.tr("Search tests…"))
        self.ui.SearchBox.textChanged.connect(self.proxyModel_list.setFilterWildcard)
        self.ui.SearchBox.textChanged.connect(self._updateSearchCount)
        style = QApplication.style()
        self.ui.SearchBox.addAction(
            style.standardIcon(QtWidgets.QStyle.StandardPixmap.SP_FileDialogContentsView),  # pylint: disable=no-member
            QtWidgets.QLineEdit.LeadingPosition,
        )
        clearAction = self.ui.SearchBox.addAction(
            style.standardIcon(QtWidgets.QStyle.StandardPixmap.SP_TitleBarCloseButton),  # pylint: disable=no-member
            QtWidgets.QLineEdit.TrailingPosition,
        )
        clearAction.triggered.connect(self.ui.SearchBox.clear)
        self._searchFocusAction = QtWidgets.QAction(self)
        self._searchFocusAction.setShortcut(QtGui.QKeySequence(SEARCH_FOCUS_SHORTCUT))
        # NativeText renders ⌘F on macOS / Ctrl+F elsewhere (the Workspace
        # _shortcut_label precedent)
        nativeShortcut = QtGui.QKeySequence(SEARCH_FOCUS_SHORTCUT).toString(
            QtGui.QKeySequence.NativeText
        )
        self._searchFocusAction.setToolTip(f"{self.tr('Focus the test search')} ({nativeShortcut})")
        self.addAction(self._searchFocusAction)
        self._searchFocusAction.triggered.connect(self._focusTestSearch)
        # manage tab layout
        self.tab_dict = {
            tab.Trend: {"scroll": self.ui.scrollArea_trend, "layout": self.ui.verticalLayout_trend},
            tab.Histo: {"scroll": self.ui.scrollArea_histo, "layout": self.ui.verticalLayout_histo},
            tab.PPQQ: {"scroll": self.ui.scrollArea_ppqq, "layout": self.ui.verticalLayout_ppqq},
            tab.Bin: {"scroll": self.ui.scrollArea_bin, "layout": self.ui.verticalLayout_bin},
            tab.Wafer: {"scroll": self.ui.scrollArea_wafer, "layout": self.ui.verticalLayout_wafer},
            tab.Correlate: {
                "scroll": self.ui.scrollArea_correlation,
                "layout": self.ui.verticalLayout_correlation,
            },
        }
        # fork(falbany) issue #71: the generated form pins white on these
        # scroll areas — palette-driven replacement so the empty state (and
        # the whole chart page) follows the theme instead of glaring in dark
        style_chart_tabs(self)
        # init callback for UI component
        self.ui.tabControl.currentChanged.connect(self.onSelect)
        self.ui.infoBox.currentChanged.connect(self.updateTestDataTable)
        # set drop down menu for session action
        self.utilityMenu = QtWidgets.QMenu()
        self.utilityMenu.addActions(
            [
                self.ui.actionLoad_Session,
                self.ui.actionSave_Session,
                self.ui.actionAddFont,
                self.ui.actionToXLSX,
            ]
        )
        self.utilityBtn = QtWidgets.QToolButton()
        self.utilityBtn.setText(self.tr("Utility"))
        self.utilityBtn.setMenu(self.utilityMenu)
        self.utilityBtn.setIcon(getIcon("Tools"))
        self.utilityBtn.setStyleSheet("QToolButton::menu-indicator{image:none}")
        self.utilityBtn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.utilityBtn.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        self.ui.toolBar.addWidget(self.utilityBtn)
        # add a toolbar action at the right side
        self.spaceWidgetTB = QtWidgets.QWidget()
        self.spaceWidgetTB.setSizePolicy(
            QtWidgets.QSizePolicy(
                QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding
            )
        )
        self.ui.toolBar.addWidget(self.spaceWidgetTB)
        self.ui.toolBar.addAction(self.ui.actionAbout)
        # the dialog stays hidden, so the progress bar uses its configuration
        self.ui.loaderProgress.hide()
        self.ui.stopLoadButton.hide()
        self.ui.stopLoadButton.clicked.connect(self.onTerminateLoad)
        # disable wafer tab in default
        self.ui.tabControl.setTabEnabled(tab.Wafer, False)
        # clean up before exiting
        atexit.register(self.onExit)
        # set language after initing subwindow & reading config
        self.changeLanguage()
        self.restorePreviousSession()
        # hide unfinished feature
        self.ui.tabControl.setTabVisible(tab.PPQQ, False)
        # issue #54: the Correlate tab ships for real
        self._setCorrelationTabVisible(True)

    def checkNewVersion(self):
        try:
            # fork(falbany): NG#3 — asks NG; None while no release is published
            latest = latestRelease()
            if latest is None or not isNewer(latest.tag, Version):
                msgBox = QMessageBox(self)
                msgBox.setWindowFlag(Qt.WindowType.FramelessWindowHint)
                msgBox.setTextFormat(Qt.TextFormat.RichText)
                msgBox.setText(self.tr("You're using the latest version."))
                msgBox.exec_()
                return
            # show dialog for updating
            msgBox = QMessageBox(self)
            msgBox.setWindowFlag(Qt.WindowType.FramelessWindowHint)
            msgBox.setTextFormat(Qt.TextFormat.RichText)
            msgBox.setText(
                f"<span style='font-size:15px'>"
                f"{self.tr('{0} is available!').format(latest.tag)}&nbsp;&nbsp;"
                f"<a href='{latest.url}'>{self.tr('→Go to download page←')}</a></span>"
            )
            msgBox.setInformativeText(self.tr("Change List:") + "\n\n" + latest.notes)
            msgBox.addButton(self.tr("Maybe later"), QMessageBox.ButtonRole.NoRole)
            msgBox.exec_()

        except Exception as e:
            # tell user cannot connect to the internet
            msgBox = QMessageBox(self)
            msgBox.setWindowFlag(Qt.WindowType.FramelessWindowHint)
            msgBox.setText(self.tr("Cannot connect to Github"))
            msgBox.setInformativeText(repr(e))
            msgBox.exec_()

    def showDebugPanel(self):
        self.debugPanel.showUI()

    def _apply_app_font(self, newfont: QtGui.QFont) -> None:
        """fork(falbany): apply the Settings font choice to the WHOLE app —
        the QApplication default, every existing widget and the toolbar
        actions. The historical pass skipped ``QListView`` widgets (a 2021
        artifact from when the font followed the *language* and the lists
        carried a hard-coded designer font), which left the selection lists
        — the Filters-panel ``TestList``/``WaferList`` and both Export-dialog
        test lists — on the old family after a Settings change. No widget is
        exempt anymore; the list row geometry is QSS-pinned and
        font-independent. Called from :meth:`changeLanguage` (startup and
        every language/font change in Settings)."""
        _app = QApplication.instance()
        if _app is None:  # pragma: no cover — the app exists by construction
            return
        _app.setFont(newfont)
        for w in _app.allWidgets():
            w.setFont(newfont)
        # actions are not listed in allWidgets — iterate separately
        for action in self.ui.toolBar.actions():
            action.setFont(newfont)

    def changeLanguage(self):
        _app = QApplication.instance()
        # load language files based on the setting
        settings = getSetting()
        curLang = settings.gen.language
        font = settings.gen.font
        if curLang == "English":
            self.translatorUI.loadFromData(transDict["English"])
            self.translatorCode.loadFromData(transDict["English"])
            self.loader.translator.loadFromData(transDict["English"])
            self.failmarker.translator.loadFromData(transDict["English"])
            self.exporter.translatorUI.loadFromData(transDict["English"])
            self.exporter.translatorCode.loadFromData(transDict["English"])
            self.settingUI.translator.loadFromData(transDict["English"])
            self.dutDataDisplayer.translator.loadFromData(transDict["English"])
            self.debugPanel.translator.loadFromData(transDict["English"])
            self.debugPanel.translator_code.loadFromData(transDict["English"])

        elif curLang == "简体中文":
            self.translatorUI.loadFromData(transDict["MainUI_zh_CN"])
            self.translatorCode.loadFromData(transDict["MainCode_zh_CN"])
            self.loader.translator.loadFromData(transDict["loadingUI_zh_CN"])
            self.failmarker.translator.loadFromData(transDict["failmarkerCode_zh_CN"])
            self.exporter.translatorUI.loadFromData(transDict["exportUI_zh_CN"])
            self.exporter.translatorCode.loadFromData(transDict["exportCode_zh_CN"])
            self.settingUI.translator.loadFromData(transDict["settingUI_zh_CN"])
            self.dutDataDisplayer.translator.loadFromData(transDict["dutDataUI_zh_CN"])
            self.debugPanel.translator.loadFromData(transDict["debugUI_zh_CN"])
            self.debugPanel.translator_code.loadFromData(transDict["debugCode_zh_CN"])

        # fork(falbany): the Settings font now reaches EVERY widget — the
        # QListViews (the selection lists) included; see _apply_app_font
        newfont = QtGui.QFont(font)
        self._apply_app_font(newfont)
        # retranslate UIs
        # mainUI
        _app.installTranslator(self.translatorUI)
        self.ui.retranslateUi(self)
        self.workspace.retranslate()  # fork(falbany): NG#1 — retranslate dock titles and View menu
        # fork(falbany): issue #69 — the Filters panel's own strings (sections,
        # sub-labels, search placeholder) are code-built, so retranslateUi
        # never reaches them; re-set them right after the dock titles
        self._retranslateFiltersPanel()
        # fork(falbany): issue #70 — the stats toolbar's strings are code-built too
        self.stats_toolbar_ctl.retranslate()
        # loader
        _app.installTranslator(self.loader.translator)
        # exporter
        _app.installTranslator(self.exporter.translatorUI)
        self.exporter.exportUI.retranslateUi(self.exporter)
        # settingUI
        _app.installTranslator(self.settingUI.translator)
        self.settingUI.settingsUI.retranslateUi(self.settingUI)
        # dutTableUI
        _app.installTranslator(self.dutDataDisplayer.translator)
        self.dutDataDisplayer.UI.retranslateUi(self.dutDataDisplayer)
        # debugUI
        _app.installTranslator(self.debugPanel.translator)
        self.debugPanel.dbgUI.retranslateUi(self.debugPanel)
        # failmarker
        _app.installTranslator(self.failmarker.translator)
        # exporterCode
        _app.installTranslator(self.exporter.translatorCode)
        # mainCode
        _app.installTranslator(self.translatorCode)
        # debugCode
        _app.installTranslator(self.debugPanel.translator_code)
        # update flag dictionarys
        translate_const_dicts(self.tr)
        # need to rewrite file info table after changing language
        self.updateFileHeader()

    def openNewFile(self, files: list[str]):
        """
        Open input STDF files in compare mode,
        prompting the user to select files if none are provided.
        """
        if not files:
            files, _ = QFileDialog.getOpenFileNames(
                self,
                caption=self.tr("Select STDF Files To Open"),
                directory=getSetting().gen.recent_dir,
                filter=self.tr(FILE_FILTER),
            )
        else:
            files = [f for f in map(os.path.normpath, files) if os.path.isfile(f)]

        if files:
            # store folder path
            updateRecentFolder(files[0])
            self.callFileLoader([[f] for f in files])

    def onMerge(self):
        self.mergePanel.showUI()

    def onLoadSession(self):
        p, _ = QFileDialog.getOpenFileName(
            self,
            caption=self.tr("Select a STDF-Viewer session"),
            directory=getSetting().gen.recent_dir,
            filter=self.tr("Database (*.db)"),
        )
        if p:
            isvalid, msg = rust_stdf_helper.validate_session(p)
            if isvalid:
                self.loadDatabase(p)
            else:
                QMessageBox.warning(
                    self,
                    self.tr("Warning"),
                    self.tr("This session cannot be loaded: \n{}\n\n{}").format(p, msg),
                )

    def onSaveSession(self):
        if self.data_interface is not None:
            dbPath = self.data_interface.dbPath
            # the WAL is part of the session while it is open, count it too
            dbSize = os.stat(dbPath).st_size
            walPath = dbPath + "-wal"
            if os.path.exists(walPath):
                dbSize += os.stat(walPath).st_size
            dbSize /= 2**20
            # show confirm message if size is > 50M
            if dbSize >= 50:
                msg = QMessageBox.information(
                    None,
                    self.tr("Notice"),
                    self.tr("Current session size is {}, proceed?").format(f"{dbSize:.2f} MB"),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if msg == QMessageBox.StandardButton.No:
                    return
            outPath, _ = QFileDialog.getSaveFileName(
                None, caption=self.tr("Save Session As"), filter=self.tr("Database (*.db)")
            )
            if outPath:

                def saveSessionTask(pIn: str, pOut: str):
                    # SQLite online backup: consistent even while the database
                    # is open and background indexing is still running
                    rust_stdf_helper.save_session(pIn, pOut)

                # tmp is only used for preventing thread being deleted before finished
                self.tmp = runInQThread(
                    saveSessionTask,
                    (dbPath, outPath),
                    self.tr("Saving session"),
                    self.signals.statusSignal,
                )
        else:
            # no data is found, show a warning dialog
            QMessageBox.warning(self, self.tr("Warning"), self.tr("No file is loaded."))

    def onFailMarker(self):
        if self.data_interface is not None:
            self.failmarker.start()
        else:
            # no data is found, show a warning dialog
            QMessageBox.warning(self, self.tr("Warning"), self.tr("No file is loaded."))

    def onExportReport(self):
        if self.data_interface is not None:
            self.exporter.showUI()
            # we have to de-select test_num(s) after exporting
            # the selected test nums may not be prepared anymore
            self.ui.TestList.clearSelection()
        else:
            # no data is found, show a warning dialog
            QMessageBox.warning(self, self.tr("Warning"), self.tr("No file is loaded."))

    def onSettings(self):
        self.settingUI.showUI()

    def onAbout(self):
        msgBox = QMessageBox(self)
        msgBox.setWindowTitle(self.tr("About"))
        msgBox.setTextFormat(Qt.TextFormat.RichText)
        msgBox.setText(
            "<span style='color:#930DF2;font-size:20px'>STDF Viewer NG</span>"
            f"<br>{self.tr('Version')}: {Version}"
            f"<br>{self.tr('Maintainer')}: Florent Albany (falbany)"
            f"<br>{self.tr('Email')}: florent.albany@gmail.com"
            f"<br>{self.tr('Original author')}: Noon Chen (noonchen)<br>"
        )

        msgBox.setInformativeText(
            f"{self.tr('For instructions, please refer to the ReadMe in the repo')}:"
            "<br><a href='https://github.com/falbany/STDF-Viewer-NG'>STDF-Viewer-NG</a>"
            f"<br><br>{self.tr('Original project')}:"
            "<br><a href='https://github.com/noonchen/STDF-Viewer'>noonchen/STDF-Viewer</a>"
            "<br><br><span style='font-size:10px'>"
            f"{self.tr('Disclaimer: This free app is licensed under GPL 3.0, you may use it free of charge but WITHOUT ANY WARRANTY, it might contians bugs so use it at your own risk.')}"
            "</span>"
        )
        appIcon = getIcon("App").pixmap(250, 250)
        appIcon.setDevicePixelRatio(2.0)
        msgBox.setIconPixmap(appIcon)
        dbgBtn = msgBox.addButton(self.tr("Debug"), QMessageBox.ButtonRole.ResetRole)  # leftmost
        ckupdateBtn = msgBox.addButton(
            self.tr("Check For Updates"), QMessageBox.ButtonRole.ApplyRole
        )  # middle
        msgBox.addButton(self.tr("OK"), QMessageBox.ButtonRole.NoRole)  # rightmost
        msgBox.exec_()
        if msgBox.clickedButton() == dbgBtn:
            self.showDebugPanel()
        elif msgBox.clickedButton() == ckupdateBtn:
            self.checkNewVersion()
        else:
            msgBox.close()

    def onAddFont(self):
        p, _ = QFileDialog.getOpenFileName(
            self,
            caption=self.tr("Select a .ttf font file"),
            directory=getSetting().gen.recent_dir,
            filter=self.tr("TTF Font (*.ttf)"),
        )
        if not p:
            return

        if QtGui.QFontDatabase.addApplicationFont(p) < 0:
            QMessageBox.warning(
                self, self.tr("Warning"), self.tr("This font cannot be loaded:\n{}").format(p)
            )
        else:
            # a user font belongs to the writable data folder, not to the bundle
            fontFolder = os.path.join(sys.appDataFolder, "fonts")
            os.makedirs(fontFolder, exist_ok=True)
            shutil.copy(src=p, dst=fontFolder, follow_symlinks=True)
            # manually refresh font list
            loadFonts()
            self.settingUI.refreshFontList()
            QMessageBox.information(
                self,
                self.tr("Completed"),
                self.tr("Load successfully, change font in settings to take effect"),
            )

    def onToXLSX(self):
        cv = StdfConverter(self)
        cv.setupConverter(
            self.tr("STDF to XLSX Converter"),
            self.tr("XLSX Path Selection"),
            ".xlsx",
            rust_stdf_helper.stdf_to_xlsx,
        )
        cv.showUI()

    def onExit(self):
        """
        Clean up before closing app
        """
        # Close the Rust fetcher before QtSql.
        if self.data_interface:
            currentDB = self.data_interface.dbPath
            self.data_interface.close()
        else:
            currentDB = "???"
        self.db_dut.close()
        # No connection holds the database now,
        # fold the WAL back into the db file.
        if currentDB != "???" and os.path.isfile(currentDB):
            try:
                rust_stdf_helper.checkpoint_truncate(currentDB)
            except Exception:
                logger.warning("Could not checkpoint the WAL of %s", currentDB, exc_info=True)
        # save settings to file
        self.workspace.save_layout()  # fork(falbany): NG#1 — capture dock layout before saving config
        dumpConfigFile()
        # clean generated databases; keep the current one and any sidecar left
        # behind when the checkpoint above failed
        dbFolder = os.path.join(sys.appDataFolder, "logs")
        currentName = os.path.basename(currentDB)
        for f in os.listdir(dbFolder):
            # keep the current database and any sidecar of it
            if f == currentName or f.startswith(currentName + "-"):
                continue
            # an interrupted run can leave -journal/-wal/-shm behind, collect them too
            if f.endswith((".db", ".db-journal", ".db-wal", ".db-shm")):
                with contextlib.suppress(OSError):
                    os.remove(os.path.join(dbFolder, f))

    def getDataInterface(self) -> DataInterface:
        return self.data_interface

    def bringGuiToFront(self):
        """
        Show and raise the window, for a later launch that handed files over.
        """
        self.show()
        if self.isMinimized():
            self.setWindowState(
                self.windowState() & ~Qt.WindowState.WindowMinimized | Qt.WindowState.WindowActive
            )
        self.raise_()
        self.activateWindow()

    def enableDragDrop(self):
        # dropped files are handled by the application, like the ones the OS opens
        _app = QApplication.instance()
        if isinstance(_app, StdfApplication):
            _app.canAcceptDrop = lambda: not self._fileLoading
            _app.acceptDropsOn(self.ui.TestList, self.ui.tabControl, self.ui.dataTable)

    def updateIcons(self):
        self.ui.actionOpen.setIcon(getIcon("Open"))
        self.ui.actionMerge.setIcon(getIcon("Merge"))
        self.ui.actionFailMarker.setIcon(getIcon("FailMarker"))
        self.ui.actionExport.setIcon(getIcon("Export"))
        self.ui.actionSettings.setIcon(getIcon("Settings"))
        self.ui.actionLoad_Session.setIcon(getIcon("LoadSession"))
        self.ui.actionSave_Session.setIcon(getIcon("SaveSession"))
        self.ui.actionAbout.setIcon(getIcon("About"))
        self.ui.actionAddFont.setIcon(getIcon("AddFont"))
        self.ui.actionToXLSX.setIcon(getIcon("Convert"))
        self.ui.toolBar.setIconSize(QtCore.QSize(20, 20))
        stopIcon = self.style().standardIcon(QtWidgets.QStyle.StandardPixmap.SP_MediaStop)
        self.ui.stopLoadButton.setIcon(stopIcon)

        self.ui.tabControl.setTabIcon(tab.Info, getIcon("tab_info"))
        self.ui.tabControl.setTabIcon(tab.Trend, getIcon("tab_trend"))
        self.ui.tabControl.setTabIcon(tab.Histo, getIcon("tab_hist"))
        self.ui.tabControl.setTabIcon(tab.PPQQ, getIcon("tab_ppqq"))
        self.ui.tabControl.setTabIcon(tab.Bin, getIcon("tab_bin"))
        self.ui.tabControl.setTabIcon(tab.Wafer, getIcon("tab_wafer"))
        self.ui.tabControl.setTabIcon(tab.Correlate, getIcon("tab_correlation"))

    def closeEvent(self, event):
        # closing during a load used to quit and drop the half built database
        if self._fileLoading:
            if self.loader.askAbandon():
                if not self._fileLoading:
                    # same as `onTerminateLoad`
                    self.loader.abandon()
                    self.onLoadEnd()
                    super().closeEvent(event)
                    return
                # closed in onLoaderFinished, leaving now would kill the thread
                self._closeOnFinish = True
                self.loader.abandon()
            event.ignore()
            return
        super().closeEvent(event)


# application entry point
def run():
    os.environ["QT_AUTO_SCREEN_SCALE_FACTOR"] = "1"
    app = StdfApplication([])
    pathFromArgs = [item for item in sys.argv[1:] if os.path.isfile(item)]

    # only a single STDF-Viwer process should be running
    instance = ViewerInstance()
    if not instance.tryClaim():
        # already owned, pass files to owner and exit
        instance.passFilesToOwner(pathFromArgs)
        sys.exit(0)

    app.setStyle("Fusion")
    # fork(falbany): issue #22 — load the config first so the saved theme
    # applies at startup (MyWindow.__init__ loads it again later; idempotent)
    loadConfigFile()
    apply_saved_theme(app)
    app.setAttribute(Qt.ApplicationAttribute.AA_UseHighDpiPixmaps)
    app.setWindowIcon(getIcon("App"))
    window = MyWindow()
    window.show()
    if pathFromArgs:
        window.openNewFile(pathFromArgs)
    app.filesOpenSignal.connect(window.openNewFile)
    instance.filesReceived.connect(window.openNewFile)
    instance.activateRequested.connect(window.bringGuiToFront)
    sys.exit(app.exec_())


if __name__ == "__main__":
    run()

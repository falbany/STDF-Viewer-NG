#
# stdfViewer_exportUI.py - STDF Viewer
#
# Author: noonchen - chennoon233@foxmail.com
# Created Date: Dec 12 2022
# -----
# Last Modified: Dec 30 2026
# Modified By: falbany
# -----
# Copyright (c) 2022 noonchen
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
"""The Export dialog form — the approved SINGLE PAGE (issue #102).

One page, no wizard: the current-view strip host, the dialog-local test
picker (moved verbatim from the old testPage), the wafer chip grid
(dialog-local, replaces the old file-derived wafer set), the report
content sheet grid, the output path and the Confirm/Cancel buttons. The
duplicated File/Head/Site grids and DUT Selection/Result groups are gone —
DUT-level filters are window-fed (docs/superpowers/specs/
2026-12-29-export-menu-design.md). This "generated" form is hand-edited
in this repo (no .ui sources), like its predecessor.
"""

from PyQt5 import QtCore, QtWidgets


class Ui_exportUI:
    def setupUi(self, exportUI):
        exportUI.setObjectName("exportUI")
        exportUI.resize(760, 640)

        self.contentPage = QtWidgets.QWidget(exportUI)
        self.contentPage.setObjectName("contentPage")
        self.verticalLayout_2 = QtWidgets.QVBoxLayout(self.contentPage)
        self.verticalLayout_2.setObjectName("verticalLayout_2")

        # ---- current-view strip host (issue #102: the CurrentViewStrip is
        # inserted here by stdfExporter.__init__ and refreshed on show)
        self.stripHost = QtWidgets.QWidget(self.contentPage)
        self.stripHost.setObjectName("stripHost")
        self.stripLayout = QtWidgets.QVBoxLayout(self.stripHost)
        self.stripLayout.setContentsMargins(0, 0, 0, 0)
        self.stripLayout.setObjectName("stripLayout")
        self.verticalLayout_2.addWidget(self.stripHost)

        # ---- tests picker (dialog-local, defaults to all) — widgets moved
        # verbatim from the old testPage, same object names
        self.testsGroupBox = QtWidgets.QGroupBox(self.contentPage)
        self.testsGroupBox.setObjectName("testsGroupBox")
        self.testsGroupBox.setTitle("Tests")
        self.verticalLayout_tests = QtWidgets.QVBoxLayout(self.testsGroupBox)
        self.verticalLayout_tests.setObjectName("verticalLayout_tests")

        self.horizontalLayout_search = QtWidgets.QHBoxLayout()
        self.horizontalLayout_search.setObjectName("horizontalLayout_search")
        self.Search = QtWidgets.QLabel(self.testsGroupBox)
        self.Search.setObjectName("Search")
        self.horizontalLayout_search.addWidget(self.Search)
        self.SearchBox = QtWidgets.QLineEdit(self.testsGroupBox)
        self.SearchBox.setObjectName("SearchBox")
        self.horizontalLayout_search.addWidget(self.SearchBox)
        self.Clear = QtWidgets.QToolButton(self.testsGroupBox)
        self.Clear.setObjectName("Clear")
        self.Clear.setText("✕")
        self.horizontalLayout_search.addWidget(self.Clear)
        self.verticalLayout_tests.addLayout(self.horizontalLayout_search)

        self.horizontalLayout_box = QtWidgets.QHBoxLayout()
        self.horizontalLayout_box.setObjectName("horizontalLayout_box")
        self.test_selection = QtWidgets.QGroupBox(self.testsGroupBox)
        self.test_selection.setObjectName("test_selection")
        self.test_selection.setTitle("Available Tests")
        self.verticalLayout_5 = QtWidgets.QVBoxLayout(self.test_selection)
        self.verticalLayout_5.setObjectName("verticalLayout_5")
        self.TestList = QtWidgets.QListView(self.test_selection)
        self.TestList.setObjectName("TestList")
        self.verticalLayout_5.addWidget(self.TestList)
        self.horizontalLayout_box.addWidget(self.test_selection)

        self.verticalLayout_pickbuttons = QtWidgets.QVBoxLayout()
        self.verticalLayout_pickbuttons.setObjectName("verticalLayout_pickbuttons")
        self.Addbutton = QtWidgets.QPushButton(self.testsGroupBox)
        self.Addbutton.setObjectName("Addbutton")
        self.Addbutton.setText(" > ")
        self.verticalLayout_pickbuttons.addWidget(self.Addbutton)
        self.AddAllbutton = QtWidgets.QPushButton(self.testsGroupBox)
        self.AddAllbutton.setObjectName("AddAllbutton")
        self.AddAllbutton.setText(">>")
        self.verticalLayout_pickbuttons.addWidget(self.AddAllbutton)
        self.Removebutton = QtWidgets.QPushButton(self.testsGroupBox)
        self.Removebutton.setObjectName("Removebutton")
        self.Removebutton.setText(" < ")
        self.verticalLayout_pickbuttons.addWidget(self.Removebutton)
        self.RemoveAllbutton = QtWidgets.QPushButton(self.testsGroupBox)
        self.RemoveAllbutton.setObjectName("RemoveAllbutton")
        self.RemoveAllbutton.setText("<<")
        self.verticalLayout_pickbuttons.addWidget(self.RemoveAllbutton)
        self.horizontalLayout_box.addLayout(self.verticalLayout_pickbuttons)

        self.exportTest = QtWidgets.QGroupBox(self.testsGroupBox)
        self.exportTest.setObjectName("exportTest")
        self.exportTest.setTitle("Export Tests")
        self.verticalLayout_6 = QtWidgets.QVBoxLayout(self.exportTest)
        self.verticalLayout_6.setObjectName("verticalLayout_6")
        self.ExportTestList = QtWidgets.QListView(self.exportTest)
        self.ExportTestList.setObjectName("ExportTestList")
        self.verticalLayout_6.addWidget(self.ExportTestList)
        self.horizontalLayout_box.addWidget(self.exportTest)

        self.verticalLayout_tests.addLayout(self.horizontalLayout_box)
        self.verticalLayout_2.addWidget(self.testsGroupBox)

        # ---- wafer chips (dialog-local; the grid is populated by
        # stdfExporter.refreshUI from waferListWithMerged, issue #102)
        self.wafersGroupBox = QtWidgets.QGroupBox(self.contentPage)
        self.wafersGroupBox.setObjectName("wafersGroupBox")
        self.wafersGroupBox.setTitle("Wafers")
        self.horizontalLayout_wafer = QtWidgets.QHBoxLayout(self.wafersGroupBox)
        self.horizontalLayout_wafer.setContentsMargins(10, 5, 10, 5)
        self.horizontalLayout_wafer.setSpacing(20)
        self.horizontalLayout_wafer.setObjectName("horizontalLayout_wafer")
        self.gridLayout_wafer = QtWidgets.QGridLayout()
        self.gridLayout_wafer.setSizeConstraint(QtWidgets.QLayout.SetFixedSize)
        self.gridLayout_wafer.setSpacing(12)
        self.gridLayout_wafer.setObjectName("gridLayout_wafer")
        self.horizontalLayout_wafer.addLayout(self.gridLayout_wafer)
        spacer_wafer = QtWidgets.QSpacerItem(
            40, 10, QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Minimum
        )
        self.horizontalLayout_wafer.addItem(spacer_wafer)
        self.waferAll = QtWidgets.QPushButton(self.wafersGroupBox)
        self.waferAll.setObjectName("waferAll")
        self.waferAll.setText("All")
        self.horizontalLayout_wafer.addWidget(self.waferAll)
        self.waferNone = QtWidgets.QPushButton(self.wafersGroupBox)
        self.waferNone.setObjectName("waferNone")
        self.waferNone.setText("None")
        self.horizontalLayout_wafer.addWidget(self.waferNone)
        self.verticalLayout_2.addWidget(self.wafersGroupBox)

        # ---- report content sheet grid (unchanged widgets)
        self.content_selection = QtWidgets.QGroupBox(self.contentPage)
        self.content_selection.setObjectName("content_selection")
        self.content_selection.setTitle("Report Content Selection")
        self.gridLayout_2 = QtWidgets.QGridLayout(self.content_selection)
        self.gridLayout_2.setObjectName("gridLayout_2")
        self.FileInfo_cb = QtWidgets.QCheckBox(self.content_selection)
        self.FileInfo_cb.setObjectName("FileInfo_cb")
        self.gridLayout_2.addWidget(self.FileInfo_cb, 0, 0, 1, 1)
        self.DUT_cb = QtWidgets.QCheckBox(self.content_selection)
        self.DUT_cb.setObjectName("DUT_cb")
        self.gridLayout_2.addWidget(self.DUT_cb, 0, 1, 1, 1)
        self.Trend_cb = QtWidgets.QCheckBox(self.content_selection)
        self.Trend_cb.setObjectName("Trend_cb")
        self.gridLayout_2.addWidget(self.Trend_cb, 0, 2, 1, 1)
        self.Histo_cb = QtWidgets.QCheckBox(self.content_selection)
        self.Histo_cb.setObjectName("Histo_cb")
        self.gridLayout_2.addWidget(self.Histo_cb, 0, 3, 1, 1)
        self.Bin_cb = QtWidgets.QCheckBox(self.content_selection)
        self.Bin_cb.setObjectName("Bin_cb")
        self.gridLayout_2.addWidget(self.Bin_cb, 1, 0, 1, 1)
        self.Wafer_cb = QtWidgets.QCheckBox(self.content_selection)
        self.Wafer_cb.setObjectName("Wafer_cb")
        self.gridLayout_2.addWidget(self.Wafer_cb, 1, 1, 1, 1)
        self.Stat_cb = QtWidgets.QCheckBox(self.content_selection)
        self.Stat_cb.setObjectName("Stat_cb")
        self.gridLayout_2.addWidget(self.Stat_cb, 1, 2, 1, 1)
        self.GDR_DTR_cb = QtWidgets.QCheckBox(self.content_selection)
        self.GDR_DTR_cb.setObjectName("GDR_DTR_cb")
        self.gridLayout_2.addWidget(self.GDR_DTR_cb, 1, 3, 1, 1)
        self.WaferHeatMap_cb = QtWidgets.QCheckBox(self.content_selection)
        self.WaferHeatMap_cb.setObjectName("WaferHeatMap_cb")
        self.gridLayout_2.addWidget(self.WaferHeatMap_cb, 2, 0, 1, 1)
        self.TestCorrelation_cb = QtWidgets.QCheckBox(self.content_selection)
        self.TestCorrelation_cb.setObjectName("TestCorrelation_cb")
        self.gridLayout_2.addWidget(self.TestCorrelation_cb, 2, 1, 1, 1)
        self.Overview_cb = QtWidgets.QCheckBox(self.content_selection)
        self.Overview_cb.setObjectName("Overview_cb")
        self.gridLayout_2.addWidget(self.Overview_cb, 2, 2, 1, 1)
        # not implemented — kept last so the hidden cells collapse (issue
        # #102: the visible sheet grid stays compact, mockup order)
        self.PPQQ_cb = QtWidgets.QCheckBox(self.content_selection)
        self.PPQQ_cb.setObjectName("PPQQ_cb")
        self.gridLayout_2.addWidget(self.PPQQ_cb, 3, 0, 1, 1)
        self.Correlation_cb = QtWidgets.QCheckBox(self.content_selection)
        self.Correlation_cb.setObjectName("Correlation_cb")
        self.gridLayout_2.addWidget(self.Correlation_cb, 3, 1, 1, 1)
        self.verticalLayout_2.addWidget(self.content_selection)

        # ---- output path (unchanged widgets)
        self.exportPath_selection = QtWidgets.QGroupBox(self.contentPage)
        self.exportPath_selection.setObjectName("exportPath_selection")
        self.exportPath_selection.setTitle("Export Path Selection")
        self.horizontalLayout_3 = QtWidgets.QHBoxLayout(self.exportPath_selection)
        self.horizontalLayout_3.setObjectName("horizontalLayout_3")
        self.plainTextEdit = QtWidgets.QPlainTextEdit(self.exportPath_selection)
        self.plainTextEdit.setFixedHeight(32)
        self.plainTextEdit.setObjectName("plainTextEdit")
        self.horizontalLayout_3.addWidget(self.plainTextEdit)
        self.toolButton = QtWidgets.QToolButton(self.exportPath_selection)
        self.toolButton.setObjectName("toolButton")
        self.toolButton.setText("...")
        self.horizontalLayout_3.addWidget(self.toolButton)
        self.verticalLayout_2.addWidget(self.exportPath_selection)

        # ---- options row (issue #102: Split Temperature lives here — its
        # old home, the deleted temperature group, is window-fed now)
        self.horizontalLayout_options = QtWidgets.QHBoxLayout()
        self.horizontalLayout_options.setObjectName("horizontalLayout_options")
        self.ModernReport_cb = QtWidgets.QCheckBox(self.contentPage)
        self.ModernReport_cb.setObjectName("ModernReport_cb")
        self.horizontalLayout_options.addWidget(self.ModernReport_cb)
        self.SplitTemperature_cb = QtWidgets.QCheckBox(self.contentPage)
        self.SplitTemperature_cb.setObjectName("SplitTemperature_cb")
        self.SplitTemperature_cb.setText("Split Temperature")
        self.SplitTemperature_cb.setToolTip(
            "Split the Test Statistics into extra sheets, one per\n"
            "resolved temperature (T25°C, T85°C, …). Applies when\n"
            "several temperatures resolve; otherwise the report\n"
            "keeps a single sheet."
        )
        self.SplitTemperature_cb.setAttribute(QtCore.Qt.WA_AlwaysShowToolTips, True)
        self.horizontalLayout_options.addWidget(self.SplitTemperature_cb)
        spacer_options = QtWidgets.QSpacerItem(
            40, 10, QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Minimum
        )
        self.horizontalLayout_options.addItem(spacer_options)
        self.verticalLayout_2.addLayout(self.horizontalLayout_options)

        # ---- Confirm / Cancel
        self.horizontalLayout_buttons = QtWidgets.QHBoxLayout()
        self.horizontalLayout_buttons.setObjectName("horizontalLayout_buttons")
        spacer_buttons = QtWidgets.QSpacerItem(
            40, 10, QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Minimum
        )
        self.horizontalLayout_buttons.addItem(spacer_buttons)
        self.confirmBtn = QtWidgets.QPushButton(self.contentPage)
        self.confirmBtn.setObjectName("confirmBtn")
        self.confirmBtn.setText("Confirm")
        self.confirmBtn.setDefault(True)
        self.horizontalLayout_buttons.addWidget(self.confirmBtn)
        self.cancelBtn = QtWidgets.QPushButton(self.contentPage)
        self.cancelBtn.setObjectName("cancelBtn")
        self.cancelBtn.setText("Cancel")
        self.horizontalLayout_buttons.addWidget(self.cancelBtn)
        self.verticalLayout_2.addLayout(self.horizontalLayout_buttons)

        # English defaults; MyWindow.changeLanguage re-translates via the
        # dialog's translator as before
        self.FileInfo_cb.setChecked(True)  # the old form's working default
        self.DUT_cb.setChecked(True)
        self.Addbutton.setToolTip("Add")
        self.AddAllbutton.setToolTip("Add all")
        self.Removebutton.setToolTip("Remove")
        self.RemoveAllbutton.setToolTip("Remove all")
        self.Search.setText("Search: ")
        self.toolButton.setText("...")
        self.FileInfo_cb.setText("File Info")
        self.DUT_cb.setText("DUT Summary")
        self.Trend_cb.setText("Trend Chart")
        self.Histo_cb.setText("Histogram")
        self.Bin_cb.setText("Bin Chart")
        self.Wafer_cb.setText("Wafer Map")
        self.Stat_cb.setText("Test Statistics")
        self.GDR_DTR_cb.setText("GDR DTR Summary")
        self.PPQQ_cb.setText("Normal Validation")
        self.Correlation_cb.setText("Correlation")
        self.WaferHeatMap_cb.setText("Wafer Heat Map")
        self.TestCorrelation_cb.setText("Test Correlation")
        self.Overview_cb.setText("Report Overview")

        # issue #102 review fix: the single page scrolls when the wafer
        # chip grid outgrows the screen (issue #202's guarantee kept) —
        # the layout minimum must never exceed the dialog's screen cap
        self.contentScroll = QtWidgets.QScrollArea(exportUI)
        self.contentScroll.setWidgetResizable(True)
        self.contentScroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.contentScroll.setObjectName("contentScroll")
        self.contentScroll.setWidget(self.contentPage)
        _layout = QtWidgets.QVBoxLayout(exportUI)
        _layout.setContentsMargins(12, 12, 12, 12)
        _layout.setObjectName("verticalLayout_main")
        _layout.addWidget(self.contentScroll)

        self.retranslateUi(exportUI)
        QtCore.QMetaObject.connectSlotsByName(exportUI)

    def retranslateUi(self, exportUI):
        _translate = QtCore.QCoreApplication.translate
        exportUI.setWindowTitle(_translate("exportUI", "Export Excel Report"))
        self.ModernReport_cb.setText(_translate("exportUI", "Modern report format"))

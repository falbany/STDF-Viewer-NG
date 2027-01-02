#
# stdfViewer_exportUI.py - STDF Viewer
#
# Author: noonchen - chennoon233@foxmail.com
# Created Date: Dec 12 2022
# -----
# Last Modified: Dec 31 2026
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

Mockup-faithful layout: a canvas of flat SECTION CARDS, each with its
title as a small bold caps label ABOVE the card (never on its border —
the group-box-title-through-the-frame look the first cut had). Inside a
card: frameless rounded wells for the lists and inputs. The wafer
selection is a wrapping row of checkable PILL buttons (accent-filled when
checked), the current-view strip is the reusable `CurrentViewStrip`.

Section order (user ruling): current view · tests · wafers · report
content · export path, with the options + Cancel/Confirm pinned in a
footer. Every object name the dialog and the tests rely on is kept.
This "generated" form is hand-edited in this repo (no .ui sources).
"""

from PyQt5 import QtCore, QtGui, QtWidgets

from deps.customizedQtClass import FlowLayout
from deps.SharedSrc import getSetting

# the mockup's 8-pt rhythm
_CARD_SPACING = 14
_CARD_PADDING = 12


class _StretchyListView(QtWidgets.QListView):
    """List well that expands with spare height and shrinks to its minimum.

    QAbstractScrollArea's default size hint is ~190 px tall. The wafer pill
    row uses a height-for-width layout, which makes the page's layout
    height-for-width too, and that calculation feeds every child's size
    hint into the page's minimum height — pinning the test lists at their
    full default height and forcing the whole page to scroll even when the
    dialog has room to shrink the lists instead. Reporting the configured
    minimum height as the vertical size hint lets the layout's stretch
    factors hand the lists all available height, down to the minimum,
    before the outer scroll area starts scrolling.
    """

    def sizeHint(self):  # noqa: N802 (Qt API)
        hint = super().sizeHint()
        return QtCore.QSize(
            hint.width(), max(self.minimumHeight(), self.minimumSizeHint().height())
        )


def _card(parent, title: str, object_name: str, hint: str = ""):
    """One section: an inline header row (title + optional hint, with room
    for trailing controls on the right) above a bordered `QFrame#exportCard`.
    Returns `(container, card_frame, card_layout, header_layout)`.
    The card frame carries `object_name` so callers keep addressing the
    section by its historical name (enable/disable, geometry queries)."""
    container = QtWidgets.QWidget(parent)
    container.setObjectName(f"{object_name}_section")
    outer = QtWidgets.QVBoxLayout(container)
    outer.setContentsMargins(0, 0, 0, 0)
    outer.setSpacing(8)

    header = QtWidgets.QHBoxLayout()
    header.setContentsMargins(0, 0, 0, 0)
    header.setSpacing(12)
    title_label = QtWidgets.QLabel(title, container)
    title_label.setObjectName("exportCardTitle")
    header.addWidget(title_label, 0, QtCore.Qt.AlignVCenter)
    if hint:
        hint_label = QtWidgets.QLabel(hint, container)
        hint_label.setObjectName("exportCardHint")
        header.addWidget(hint_label, 0, QtCore.Qt.AlignVCenter)
    header.addStretch(1)
    outer.addLayout(header)

    card = QtWidgets.QFrame(container)
    card.setObjectName("exportCard")
    card.setProperty("section", object_name)
    layout = QtWidgets.QVBoxLayout(card)
    layout.setContentsMargins(_CARD_PADDING, _CARD_PADDING, _CARD_PADDING, _CARD_PADDING)
    layout.setSpacing(8)
    # stretch 1 lets a container that is given extra height (the TESTS
    # section) hand it all to the card instead of leaving a gap
    outer.addWidget(card, 1)
    return container, card, layout, header


class Ui_exportUI:
    def setupUi(self, exportUI):
        exportUI.setObjectName("exportUI")
        exportUI.resize(880, 1080)

        # ---------- the scrolling canvas ----------
        self.contentPage = QtWidgets.QWidget(exportUI)
        self.contentPage.setObjectName("contentPage")
        self.verticalLayout_2 = QtWidgets.QVBoxLayout(self.contentPage)
        self.verticalLayout_2.setContentsMargins(0, 0, 6, 0)
        self.verticalLayout_2.setSpacing(_CARD_SPACING)
        self.verticalLayout_2.setObjectName("verticalLayout_2")

        # ---- current-view strip (the CurrentViewStrip widget is inserted
        # by stdfExporter.__init__ and refreshed on show)
        self.stripHost = QtWidgets.QWidget(self.contentPage)
        self.stripHost.setObjectName("stripHost")
        self.stripLayout = QtWidgets.QVBoxLayout(self.stripHost)
        self.stripLayout.setContentsMargins(0, 0, 0, 0)
        self.stripLayout.setObjectName("stripLayout")
        self.verticalLayout_2.addWidget(self.stripHost)

        # ---- TESTS: search + the dual-list picker in one card
        tests_container, self.testsGroupBox, tests_layout, _tests_header = _card(
            self.contentPage, "TESTS", "testsGroupBox", "Per-export choice · defaults to all"
        )
        # the test lists are the flexible part of the page: they absorb
        # spare height when the dialog grows (and shrink to their minimum
        # before the outer scroll area kicks in)
        self.verticalLayout_2.addWidget(tests_container, 1)
        self.verticalLayout_tests = tests_layout

        self.horizontalLayout_search = QtWidgets.QHBoxLayout()
        self.horizontalLayout_search.setObjectName("horizontalLayout_search")
        self.horizontalLayout_search.setSpacing(8)
        self.Search = QtWidgets.QLabel(self.testsGroupBox)
        self.Search.setObjectName("Search")
        self.horizontalLayout_search.addWidget(self.Search)
        self.SearchBox = QtWidgets.QLineEdit(self.testsGroupBox)
        self.SearchBox.setObjectName("SearchBox")
        self.SearchBox.setPlaceholderText("search…")
        self.SearchBox.setClearButtonEnabled(True)
        self.SearchBox.setToolTip(
            "Filter both the Available and Export lists by test number,\n"
            "test name or any column text. Case-insensitive regular\n"
            "expression; an invalid pattern shows all tests."
        )
        self.horizontalLayout_search.addWidget(self.SearchBox, 1)
        self.Clear = QtWidgets.QToolButton(self.testsGroupBox)
        self.Clear.setObjectName("Clear")
        self.Clear.setText("✕")
        self.Clear.setToolTip("Clear the search and show every test again")
        self.horizontalLayout_search.addWidget(self.Clear)
        tests_layout.addLayout(self.horizontalLayout_search)

        self.horizontalLayout_box = QtWidgets.QHBoxLayout()
        self.horizontalLayout_box.setObjectName("horizontalLayout_box")
        self.horizontalLayout_box.setSpacing(10)
        self.test_selection = QtWidgets.QGroupBox(self.testsGroupBox)
        self.test_selection.setObjectName("test_selection")
        self.test_selection.setTitle("Available · 0")
        self.test_selection.setSizePolicy(
            QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Expanding
        )
        self.verticalLayout_5 = QtWidgets.QVBoxLayout(self.test_selection)
        self.verticalLayout_5.setContentsMargins(0, 22, 0, 0)
        self.verticalLayout_5.setSpacing(4)
        self.verticalLayout_5.setObjectName("verticalLayout_5")
        self.TestList = _StretchyListView(self.test_selection)
        self.TestList.setObjectName("TestList")
        self.TestList.setToolTip(
            "Available tests: not yet in the export. Select one or more\n"
            "(Ctrl/Shift-click for multiple) and press > — or double-click\n"
            "a row — to add them to the Export list."
        )
        self.test_selection.setToolTip(self.TestList.toolTip())
        # the Settings font choice (same source as the main window's test
        # list): columns align like the mockup when the family is monospaced;
        # changeLanguage keeps this list in sync on every later change
        self.TestList.setFont(QtGui.QFont(getSetting().gen.font))
        self.TestList.setMinimumHeight(96)
        self.TestList.setSizePolicy(
            QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding
        )
        self.verticalLayout_5.addWidget(self.TestList, 1)
        self.horizontalLayout_box.addWidget(self.test_selection, 1)

        self.verticalLayout_pickbuttons = QtWidgets.QVBoxLayout()
        # the list wells start 26 px below their group-box top (22 px layout
        # top margin + 4 px styled group-box padding); offset the centred
        # button stack by the same amount so it centres on the wells
        self.verticalLayout_pickbuttons.setContentsMargins(0, 26, 0, 0)
        self.verticalLayout_pickbuttons.setSpacing(6)
        self.verticalLayout_pickbuttons.setObjectName("verticalLayout_pickbuttons")
        self.verticalLayout_pickbuttons.addStretch(1)
        self.Addbutton = QtWidgets.QPushButton(self.testsGroupBox)
        self.Addbutton.setObjectName("Addbutton")
        self.Addbutton.setText(" > ")
        self.Addbutton.setToolTip(
            "Add selected Available tests to the Export list.\n"
            "Double-clicking a test in Available adds it too."
        )
        self.verticalLayout_pickbuttons.addWidget(self.Addbutton)
        self.AddAllbutton = QtWidgets.QPushButton(self.testsGroupBox)
        self.AddAllbutton.setObjectName("AddAllbutton")
        self.AddAllbutton.setText(">>")
        self.AddAllbutton.setToolTip("Add every Available test to the Export list")
        self.verticalLayout_pickbuttons.addWidget(self.AddAllbutton)
        self.Removebutton = QtWidgets.QPushButton(self.testsGroupBox)
        self.Removebutton.setObjectName("Removebutton")
        self.Removebutton.setText(" < ")
        self.Removebutton.setToolTip(
            "Remove selected tests from the Export list and return them\n"
            "to Available. Double-clicking an Export row removes it too."
        )
        self.verticalLayout_pickbuttons.addWidget(self.Removebutton)
        self.RemoveAllbutton = QtWidgets.QPushButton(self.testsGroupBox)
        self.RemoveAllbutton.setObjectName("RemoveAllbutton")
        self.RemoveAllbutton.setText("<<")
        self.RemoveAllbutton.setToolTip(
            "Remove every test from the Export list and return them to Available"
        )
        self.verticalLayout_pickbuttons.addWidget(self.RemoveAllbutton)
        self.verticalLayout_pickbuttons.addStretch(1)
        self.horizontalLayout_box.addLayout(self.verticalLayout_pickbuttons)

        self.exportTest = QtWidgets.QGroupBox(self.testsGroupBox)
        self.exportTest.setObjectName("exportTest")
        self.exportTest.setTitle("Export list · 0 selected")
        self.exportTest.setSizePolicy(
            QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Expanding
        )
        self.verticalLayout_6 = QtWidgets.QVBoxLayout(self.exportTest)
        self.verticalLayout_6.setContentsMargins(0, 22, 0, 0)
        self.verticalLayout_6.setSpacing(4)
        self.verticalLayout_6.setObjectName("verticalLayout_6")
        self.ExportTestList = _StretchyListView(self.exportTest)
        self.ExportTestList.setObjectName("ExportTestList")
        self.ExportTestList.setToolTip(
            "Export list: tests included in the report. Select one or more\n"
            "(Ctrl/Shift-click for multiple) and press < — or double-click\n"
            "a row — to return them to Available."
        )
        self.exportTest.setToolTip(self.ExportTestList.toolTip())
        self.ExportTestList.setFont(QtGui.QFont(getSetting().gen.font))
        self.ExportTestList.setMinimumHeight(96)
        self.ExportTestList.setSizePolicy(
            QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding
        )
        self.verticalLayout_6.addWidget(self.ExportTestList, 1)
        self.horizontalLayout_box.addWidget(self.exportTest, 1)
        tests_layout.addLayout(self.horizontalLayout_box, 1)

        # ---- WAFERS: the pill row (above Report Content), All / None
        # inline with the section title on the right (mockup)
        wafers_container, self.wafersGroupBox, wafers_layout, wafers_header = _card(
            self.contentPage, "WAFERS", "wafersGroupBox", "Per-export choice · defaults to all"
        )
        self.wafersSection = wafers_container
        self.wafersSection.setToolTip(
            "Wafers included in the Wafer Map and Stacked Wafer Map sheets.\n"
            "Shown only when the loaded files contain wafer data; disabled\n"
            "while Wafer Map is unchecked."
        )
        self.verticalLayout_2.addWidget(wafers_container)
        self.waferFlowContainer = QtWidgets.QWidget(self.wafersGroupBox)
        self.waferFlowContainer.setObjectName("waferFlowContainer")
        self.waferFlow = FlowLayout(self.waferFlowContainer)
        self.waferFlow.setContentsMargins(0, 0, 0, 0)
        self.waferFlow.setSpacing(6)
        wafers_layout.addWidget(self.waferFlowContainer)
        self.waferAll = QtWidgets.QPushButton(wafers_container)
        self.waferAll.setObjectName("waferAll")
        self.waferAll.setText("All")
        self.waferAll.setToolTip("Check every wafer in the list")
        wafers_header.addWidget(self.waferAll, 0, QtCore.Qt.AlignVCenter)
        self.waferNone = QtWidgets.QPushButton(wafers_container)
        self.waferNone.setObjectName("waferNone")
        self.waferNone.setText("None")
        self.waferNone.setToolTip("Uncheck every wafer in the list")
        wafers_header.addWidget(self.waferNone, 0, QtCore.Qt.AlignVCenter)

        # ---- REPORT CONTENT: the sheet grid (4 columns), All / None
        # inline with the section title on the right (same pattern as WAFERS)
        content_container, self.content_selection, content_layout, content_header = _card(
            self.contentPage, "REPORT CONTENT", "content_selection"
        )
        self.contentSection = content_container
        self.verticalLayout_2.addWidget(content_container)
        self.contentAll = QtWidgets.QPushButton(content_container)
        self.contentAll.setObjectName("contentAll")
        self.contentAll.setText("All")
        self.contentAll.setToolTip("Check every available report content")
        content_header.addWidget(self.contentAll, 0, QtCore.Qt.AlignVCenter)
        self.contentNone = QtWidgets.QPushButton(content_container)
        self.contentNone.setObjectName("contentNone")
        self.contentNone.setText("None")
        self.contentNone.setToolTip("Uncheck every available report content")
        content_header.addWidget(self.contentNone, 0, QtCore.Qt.AlignVCenter)
        self.gridLayout_2 = QtWidgets.QGridLayout()
        self.gridLayout_2.setHorizontalSpacing(24)
        self.gridLayout_2.setVerticalSpacing(10)
        self.gridLayout_2.setObjectName("gridLayout_2")
        content_layout.addLayout(self.gridLayout_2)
        grid = self.gridLayout_2
        self.FileInfo_cb = QtWidgets.QCheckBox(self.content_selection)
        self.FileInfo_cb.setObjectName("FileInfo_cb")
        grid.addWidget(self.FileInfo_cb, 0, 0, 1, 1)
        self.DUT_cb = QtWidgets.QCheckBox(self.content_selection)
        self.DUT_cb.setObjectName("DUT_cb")
        grid.addWidget(self.DUT_cb, 0, 1, 1, 1)
        self.Trend_cb = QtWidgets.QCheckBox(self.content_selection)
        self.Trend_cb.setObjectName("Trend_cb")
        grid.addWidget(self.Trend_cb, 0, 2, 1, 1)
        self.Histo_cb = QtWidgets.QCheckBox(self.content_selection)
        self.Histo_cb.setObjectName("Histo_cb")
        grid.addWidget(self.Histo_cb, 0, 3, 1, 1)
        self.Bin_cb = QtWidgets.QCheckBox(self.content_selection)
        self.Bin_cb.setObjectName("Bin_cb")
        grid.addWidget(self.Bin_cb, 1, 0, 1, 1)
        self.Wafer_cb = QtWidgets.QCheckBox(self.content_selection)
        self.Wafer_cb.setObjectName("Wafer_cb")
        grid.addWidget(self.Wafer_cb, 1, 1, 1, 1)
        self.Stat_cb = QtWidgets.QCheckBox(self.content_selection)
        self.Stat_cb.setObjectName("Stat_cb")
        grid.addWidget(self.Stat_cb, 1, 2, 1, 1)
        self.GDR_DTR_cb = QtWidgets.QCheckBox(self.content_selection)
        self.GDR_DTR_cb.setObjectName("GDR_DTR_cb")
        grid.addWidget(self.GDR_DTR_cb, 1, 3, 1, 1)
        self.TestCorrelation_cb = QtWidgets.QCheckBox(self.content_selection)
        self.TestCorrelation_cb.setObjectName("TestCorrelation_cb")
        grid.addWidget(self.TestCorrelation_cb, 2, 0, 1, 1)
        self.Overview_cb = QtWidgets.QCheckBox(self.content_selection)
        self.Overview_cb.setObjectName("Overview_cb")
        grid.addWidget(self.Overview_cb, 2, 1, 1, 1)
        # not implemented — kept last so the hidden cells collapse
        self.PPQQ_cb = QtWidgets.QCheckBox(self.content_selection)
        self.PPQQ_cb.setObjectName("PPQQ_cb")
        grid.addWidget(self.PPQQ_cb, 3, 0, 1, 1)
        self.Correlation_cb = QtWidgets.QCheckBox(self.content_selection)
        self.Correlation_cb.setObjectName("Correlation_cb")
        grid.addWidget(self.Correlation_cb, 3, 1, 1, 1)

        # The Wafer Heat Map sheet is requested by the "Stacked Wafer Map"
        # pill in the WAFERS card (user ruling 2026-12-31: ONE source of
        # truth — this Report Content checkbox was the root cause of the
        # sheet silently never exporting). The attribute survives as a
        # HIDDEN alias the dialog keeps in sync with the pill, so the
        # selection plumbing (`getSelectedContents`) stays untouched.
        self.WaferHeatMap_cb = QtWidgets.QCheckBox(self.contentPage)
        self.WaferHeatMap_cb.setObjectName("WaferHeatMap_cb")
        self.WaferHeatMap_cb.setChecked(False)
        self.WaferHeatMap_cb.hide()

        # ---- OUTPUT FILE
        path_container, self.exportPath_selection, path_layout, _path_header = _card(
            self.contentPage, "OUTPUT FILE", "exportPath_selection"
        )
        self.verticalLayout_2.addWidget(path_container)
        self.horizontalLayout_3 = QtWidgets.QHBoxLayout()
        self.horizontalLayout_3.setSpacing(8)
        self.horizontalLayout_3.setObjectName("horizontalLayout_3")
        self.plainTextEdit = QtWidgets.QPlainTextEdit(self.exportPath_selection)
        self.plainTextEdit.setFixedHeight(34)
        # single-line path field: no vertical scrollbar (it otherwise shows
        # a stray handle because the document margin exceeds the viewport)
        self.plainTextEdit.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.plainTextEdit.setObjectName("plainTextEdit")
        self.plainTextEdit.setToolTip(
            "Output path for the Excel report. Type a path or use Browse…."
        )
        self.horizontalLayout_3.addWidget(self.plainTextEdit, 1)
        self.toolButton = QtWidgets.QToolButton(self.exportPath_selection)
        self.toolButton.setObjectName("toolButton")
        self.toolButton.setText("Browse…")
        self.toolButton.setToolTip("Choose where to save the Excel report")
        self.horizontalLayout_3.addWidget(self.toolButton)
        path_layout.addLayout(self.horizontalLayout_3)

        self.contentScroll = QtWidgets.QScrollArea(exportUI)
        self.contentScroll.setWidgetResizable(True)
        self.contentScroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.contentScroll.setObjectName("contentScroll")
        self.contentScroll.setWidget(self.contentPage)

        # ---------- footer: options inline with the actions ----------
        self.footerWidget = QtWidgets.QWidget(exportUI)
        self.footerWidget.setObjectName("footerWidget")
        self.footerLayout = QtWidgets.QHBoxLayout(self.footerWidget)
        self.footerLayout.setContentsMargins(0, 8, 0, 0)
        self.footerLayout.setSpacing(12)
        self.footerLayout.setObjectName("footerLayout")
        self.ModernReport_cb = QtWidgets.QCheckBox(self.footerWidget)
        self.ModernReport_cb.setObjectName("ModernReport_cb")
        self.ModernReport_cb.setToolTip(
            "Use the Modern report format with extra sheets and options.\n"
            "Uncheck for the classic report; Modern-only options are disabled."
        )
        self.footerLayout.addWidget(self.ModernReport_cb)
        self.SplitTemperature_cb = QtWidgets.QCheckBox(self.footerWidget)
        self.SplitTemperature_cb.setObjectName("SplitTemperature_cb")
        self.SplitTemperature_cb.setText("Split Temperature")
        self.SplitTemperature_cb.setToolTip(
            "Split the Test Statistics into extra sheets, one per\n"
            "resolved temperature (T25°C, T85°C, …). Applies when\n"
            "several temperatures resolve; otherwise the report\n"
            "keeps a single sheet.\n"
            "Modern report format only."
        )
        self.SplitTemperature_cb.setAttribute(QtCore.Qt.WA_AlwaysShowToolTips, True)
        self.footerLayout.addWidget(self.SplitTemperature_cb)
        self.footerLayout.addStretch(1)
        self.cancelBtn = QtWidgets.QPushButton(self.footerWidget)
        self.cancelBtn.setObjectName("cancelBtn")
        self.cancelBtn.setText("Cancel")
        self.cancelBtn.setToolTip("Close the dialog without exporting")
        self.cancelBtn.setMinimumSize(132, 38)
        self.footerLayout.addWidget(self.cancelBtn)
        self.confirmBtn = QtWidgets.QPushButton(self.footerWidget)
        self.confirmBtn.setObjectName("confirmBtn")
        self.confirmBtn.setText("Confirm")
        self.confirmBtn.setToolTip("Validate the selection and generate the Excel report")
        self.confirmBtn.setDefault(True)
        self.confirmBtn.setMinimumSize(160, 38)
        self.footerLayout.addWidget(self.confirmBtn)

        _layout = QtWidgets.QVBoxLayout(exportUI)
        _layout.setContentsMargins(16, 16, 16, 14)
        _layout.setSpacing(0)
        _layout.setObjectName("verticalLayout_main")
        _layout.addWidget(self.contentScroll)
        _layout.addWidget(self.footerWidget)

        # English defaults; MyWindow.changeLanguage re-translates via the
        # dialog's translator as before
        self.Search.setText("Search: ")
        self.FileInfo_cb.setText("File Info")
        self.FileInfo_cb.setToolTip(
            "Add the File Info sheet: STDF header details\n"
            "for each exported file (lot, device, setup)."
        )
        self.DUT_cb.setText("DUT Summary")
        self.DUT_cb.setToolTip(
            "Add the DUT Summary sheet: one row per die/part\n"
            "with its part information and test results."
        )
        self.Trend_cb.setText("Trend Chart")
        self.Trend_cb.setToolTip(
            "Add Trend Charts: each selected test's measurements\nacross DUTs."
        )
        self.Histo_cb.setText("Histogram")
        self.Histo_cb.setToolTip(
            "Add Histograms: the measurement distribution for\n"
            "each selected test."
        )
        self.Bin_cb.setText("Bin Chart")
        self.Bin_cb.setToolTip(
            "Add Bin Charts: pass/fail and bin breakdowns\nper file and site."
        )
        self.Wafer_cb.setText("Wafer Map")
        self.Wafer_cb.setToolTip(
            "Add Wafer Maps for the selected wafers.\n"
            "Unchecking disables the Wafers section above."
        )
        self.Stat_cb.setText("Test Statistics")
        self.Stat_cb.setToolTip(
            "Add Test Statistics: per-test summary statistics\n"
            "and capability indices (Cp/Cpk)."
        )
        self.GDR_DTR_cb.setText("GDR DTR Summary")
        self.GDR_DTR_cb.setToolTip(
            "Add the GDR/DTR Summary: good-die and defective-die\nbreakdowns."
        )
        self.PPQQ_cb.setText("Normal Validation")
        self.Correlation_cb.setText("Correlation")
        self.TestCorrelation_cb.setText("Test Correlation")
        self.TestCorrelation_cb.setToolTip(
            "Add Test Correlation maps: compare test results across DUTs.\n"
            "Modern report format only."
        )
        self.Overview_cb.setText("Report Overview")
        self.Overview_cb.setToolTip(
            "Add the Report Overview sheet: highlights and summary charts.\n"
            "Modern report format only."
        )
        # the old form's working default
        self.FileInfo_cb.setChecked(True)
        self.DUT_cb.setChecked(True)
        self.PPQQ_cb.setHidden(True)      # not implemented
        self.Correlation_cb.setHidden(True)

        self.retranslateUi(exportUI)
        QtCore.QMetaObject.connectSlotsByName(exportUI)

    def retranslateUi(self, exportUI):
        _translate = QtCore.QCoreApplication.translate
        exportUI.setWindowTitle(_translate("exportUI", "Export Excel Report"))
        self.ModernReport_cb.setText(_translate("exportUI", "Modern report format"))

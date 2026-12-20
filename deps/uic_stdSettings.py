#
# uic_stdSettings.py - STDF Viewer
#
# Author: noonchen - chennoon233@foxmail.com
# Created Date: August 11th 2020
# -----
# Last Modified: Tue Oct 07 2025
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


# pyqt5
from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import QTranslator
from rust_stdf_helper import TestIDType

from deps.SharedSrc import (
    SettingParams,
    deleteWidget,
    getIcon,
    getLoadedFontNames,
    getSetting,
    isMac,
    rHEX,
    rSymbol,
    symbolChar,
    symbolChar2Name,
    symbolName,
    tab,
)

from .theme import (
    apply_saved_theme,
    style_neutral_button,
    style_primary_button,
)  # fork(falbany): issue #22 — live theme apply + modern buttons
from .ui.stdfViewer_settingsUI import Ui_Setting

# pyside2
# from PySide2 import QtWidgets, QtGui
# from PySide2.QtCore import QTranslator
# from .ui.stdfViewer_settingsUI_side2 import Ui_Setting
# pyside6
# from PySide6 import QtWidgets, QtGui
# from PySide6.QtCore import QTranslator
# from .ui.stdfViewer_settingsUI_side6 import Ui_Setting


indexDic_sigma = {0: "", 1: "3", 2: "3, 6", 3: "3, 6, 9"}
indexDic_sigma_reverse = {v: k for k, v in indexDic_sigma.items()}

indexDic_notation = {0: "G", 1: "F", 2: "E"}
indexDic_notation_reverse = {v: k for k, v in indexDic_notation.items()}

indexDic_lang = {0: "English", 1: "简体中文"}
indexDic_lang_reverse = {v: k for k, v in indexDic_lang.items()}

indexDic_sortby = {0: "Original", 1: "Number", 2: "Name"}
indexDic_sortby_reverse = {v: k for k, v in indexDic_sortby.items()}

indexDic_ppqqMode = {0: "X: Original; Y: Theoretical", 1: "X: Theoretical; Y: Original"}
indexDic_ppqqMode_reverse = {v: k for k, v in indexDic_ppqqMode.items()}

indexDic_testIdfy = {
    TestIDType.TestNumberAndName: "Number + Name",
    TestIDType.TestNumberOnly: "Number Only",
}
indexDic_testIdfy_reverse = {v: k for k, v in indexDic_testIdfy.items()}

indexDic_theme = {0: "Light", 1: "Dark", 2: "Auto"}  # fork(falbany): issue #22
indexDic_theme_reverse = {v: k for k, v in indexDic_theme.items()}

indexDic_vertBar = {0: "Horizontal", 1: "Vertical"}  # fork(falbany): issue #48
indexDic_hideInf = {0: "Hide", 1: "Clamp to range"}  # fork(falbany): issue #48


def refreshLayoutHints(widget: QtWidgets.QWidget):
    """
    Make every layout below widget recompute its size hints. A widget that is
    not on screen keeps stale layout caches at each nesting level after its
    children or fonts change.
    """
    for child in widget.findChildren(QtWidgets.QWidget):
        child.updateGeometry()
    for layout in widget.findChildren(QtWidgets.QLayout):
        layout.invalidate()


class colorBtn(QtWidgets.QWidget):
    def __init__(self, parent=None, name="", num=None):
        super().__init__(parent=parent)
        self.name = name
        self.num = num
        self.setObjectName(self.name)
        self.hLayout = QtWidgets.QHBoxLayout(self)
        self.hLayout.setSpacing(5)
        fontsize = 12 if isMac else 10
        squaresize = 25 if isMac else 20
        # label
        self.label = QtWidgets.QLabel(self)
        self.label.setText(self.name)
        self.label.setStyleSheet(f"font: {fontsize}pt")
        self.hLayout.addWidget(self.label)
        # color square
        self.square = QtWidgets.QWidget(self)
        self.square.setFixedSize(squaresize, squaresize)
        self.square.setStyleSheet("border:1px solid #000000;")
        self.hLayout.addWidget(self.square)
        self.square.mouseReleaseEvent = self.showPalette
        # spacer to avoid label from leaving button when resizing
        spacerItem = QtWidgets.QSpacerItem(
            0, 0, QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding
        )
        self.hLayout.addItem(spacerItem)

    def setColor(self, qcolor: QtGui.QColor):
        self.square.setStyleSheet(
            f"border:1px solid #000000; background-color:{str(qcolor.name())};"
        )

    def getHEXColor(self):
        qcolor = self.square.palette().button().color()
        return str(qcolor.name())

    def setName(self, name):
        self.name = name
        self.label.setText(self.name)

    def setNum(self, num):
        self.num = num

    def showPalette(self, event):
        currentColor = self.square.palette().button().color()
        color = QtWidgets.QColorDialog.getColor(parent=self, initial=currentColor)
        if color.isValid():
            self.setColor(color)
        else:
            self.setColor(currentColor)


class SymbolBtn(QtWidgets.QWidget):
    def __init__(self, parent, name: str, fid: int):
        super().__init__(parent=parent)
        self.name = name
        self.fid = fid
        self.setObjectName(self.name)
        self.hLayout = QtWidgets.QHBoxLayout(self)
        self.hLayout.setSpacing(5)
        # label
        self.label = QtWidgets.QLabel(self)
        self.label.setText(self.name)
        self.label.setStyleSheet(f"font: {12 if isMac else 10}pt")
        self.hLayout.addWidget(self.label)
        # combobox
        self.cb = QtWidgets.QComboBox(self)
        self.cb.setStyleSheet(f"font: {20 if isMac else 18}pt")
        self.cb.setFixedSize(50, 30)
        self.cb.addItems(symbolChar)
        # self.cb.setStyleSheet("QComboBox::drop-down {border-width: 0px;}\
        #     QComboBox::down-arrow {image: url(noimg); border-width: 0px;}")
        self.hLayout.addWidget(self.cb)
        # spacer to avoid label from leaving button when resizing
        spacerItem = QtWidgets.QSpacerItem(
            0, 0, QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding
        )
        self.hLayout.addItem(spacerItem)

    def getSymbolName(self) -> str:
        return symbolChar2Name[self.cb.currentText()]

    def setSymbolName(self, s: str):
        ind = symbolName.index(s)
        self.cb.setCurrentText(symbolChar[ind])


class stdfSettings(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent = parent
        self.translator = QTranslator(self)
        self.settingsUI = Ui_Setting()
        self.settingsUI.setupUi(self)
        self.settingsUI.Confirm.clicked.connect(self.applySettings)
        self.settingsUI.Cancel.clicked.connect(self.close)
        self.settingsUI.lineEdit_binCount.setValidator(QtGui.QIntValidator(1, 1000, self))
        self.settingsUI.lineEdit_cpk.setValidator(QtGui.QDoubleValidator(self))
        # populate font names
        self.settingsUI.fontComboBox.addItems(getLoadedFontNames())
        # link buttons to stack widget
        self.settingsUI.generalBtn.clicked.connect(
            lambda: self.settingsUI.stackedWidget.setCurrentIndex(0)
        )
        self.settingsUI.trendBtn.clicked.connect(
            lambda: self.settingsUI.stackedWidget.setCurrentIndex(1)
        )
        self.settingsUI.histoBtn.clicked.connect(
            lambda: self.settingsUI.stackedWidget.setCurrentIndex(2)
        )
        self.settingsUI.ppqqBtn.clicked.connect(
            lambda: self.settingsUI.stackedWidget.setCurrentIndex(3)
        )
        self.settingsUI.colorBtn.clicked.connect(
            lambda: self.settingsUI.stackedWidget.setCurrentIndex(4)
        )
        # set icon for buttons
        self.settingsUI.generalBtn.setIcon(getIcon("tab_info"))
        self.settingsUI.trendBtn.setIcon(getIcon("tab_trend"))
        self.settingsUI.histoBtn.setIcon(getIcon("tab_hist"))
        self.settingsUI.ppqqBtn.setIcon(getIcon("tab_ppqq"))
        self.settingsUI.colorBtn.setIcon(getIcon("ColorPalette"))
        # hide not implemented functions
        self.settingsUI.showBoxp_histo.setHidden(True)
        self.settingsUI.showBpOutlier_histo.setHidden(True)
        # fork(falbany) issue #30: custom Part-ID temperature regex row in
        # the General page — created here (not in the generated UI file)
        # and placed in the next free grid row (6) below the symbol group
        self.settingsUI.label_partIdTempRegex = QtWidgets.QLabel(
            self.settingsUI.scrollAreaWidgetContents_3
        )
        self.settingsUI.label_partIdTempRegex.setObjectName("label_partIdTempRegex")
        self.settingsUI.label_partIdTempRegex.setText("Part-ID Temp. Regex")
        self.settingsUI.gridLayout.addWidget(self.settingsUI.label_partIdTempRegex, 6, 0, 1, 1)
        self.settingsUI.lineEdit_partIdTempRegex = QtWidgets.QLineEdit(
            self.settingsUI.scrollAreaWidgetContents_3
        )
        self.settingsUI.lineEdit_partIdTempRegex.setObjectName("lineEdit_partIdTempRegex")
        self.settingsUI.lineEdit_partIdTempRegex.setPlaceholderText(
            "_T(?P<temp>[+-]?\\d+(?:\\.\\d+)?)\\s*(?P<unit>[CK])?"
        )
        self.settingsUI.lineEdit_partIdTempRegex.setToolTip(
            "Custom Part-ID temperature tag pattern (empty = built-in grammar).\n"
            "Must provide a 'temp' named group; an optional 'unit' group is\n"
            "honored (K converts to °C). Applied live: temperatures,\n"
            "the Temperature Selection checkboxes and every view re-resolve.\n"
            "Example: SN0001_T25.5C is covered by the built-in grammar."
        )
        self.settingsUI.gridLayout.addWidget(self.settingsUI.lineEdit_partIdTempRegex, 6, 1, 1, 3)
        # fork(falbany): issue #22 — theme selection on the General page,
        # created here (not in the generated UI file) in the next free row (7)
        self.settingsUI.label_theme = QtWidgets.QLabel(self.settingsUI.scrollAreaWidgetContents_3)
        self.settingsUI.label_theme.setObjectName("label_theme")
        self.settingsUI.label_theme.setText("Theme")
        self.settingsUI.themeComboBox = QtWidgets.QComboBox(
            self.settingsUI.scrollAreaWidgetContents_3
        )
        self.settingsUI.themeComboBox.setObjectName("themeComboBox")
        self.settingsUI.themeComboBox.addItems(list(indexDic_theme.values()))
        self.settingsUI.themeComboBox.setToolTip(
            "Application theme.\n"
            "Auto follows the OS theme (resolved at startup and when\n"
            "Settings are applied). Charts keep their light background\n"
            "in every theme."
        )
        self.settingsUI.gridLayout.addWidget(self.settingsUI.label_theme, 7, 0, 1, 1)
        self.settingsUI.gridLayout.addWidget(self.settingsUI.themeComboBox, 7, 1, 1, 1)
        # fork(falbany): issue #48 — Infinite Values on the General page,
        # created here (not in the generated UI file) in the next free row (8)
        self.settingsUI.label_hideInf = QtWidgets.QLabel(self.settingsUI.scrollAreaWidgetContents_3)
        self.settingsUI.label_hideInf.setObjectName("label_hideInf")
        self.settingsUI.label_hideInf.setText("Infinite Values")
        self.settingsUI.hideInfComboBox = QtWidgets.QComboBox(
            self.settingsUI.scrollAreaWidgetContents_3
        )
        self.settingsUI.hideInfComboBox.setObjectName("hideInfComboBox")
        self.settingsUI.hideInfComboBox.addItems(list(indexDic_hideInf.values()))
        self.settingsUI.hideInfComboBox.setToolTip(
            "How ±Infinite test values are displayed.\n"
            "Hide omits them; Clamp to range plots them at the\n"
            "float32 maximum/minimum."
        )
        self.settingsUI.gridLayout.addWidget(self.settingsUI.label_hideInf, 8, 0, 1, 1)
        self.settingsUI.gridLayout.addWidget(self.settingsUI.hideInfComboBox, 8, 1, 1, 1)
        # fork(falbany): issue #48 — Bar Graph Orientation lives on the
        # Histo Plot page (near Show Histo Bars), created here (not in the
        # generated UI file) in an empty grid row between the boxplot and
        # histogram-bar rows
        self.settingsUI.label_vertBar = QtWidgets.QLabel(self.settingsUI.scrollAreaWidgetContents_2)
        self.settingsUI.label_vertBar.setObjectName("label_vertBar")
        self.settingsUI.label_vertBar.setText("Bar Graph Orientation")
        self.settingsUI.vertBarComboBox = QtWidgets.QComboBox(
            self.settingsUI.scrollAreaWidgetContents_2
        )
        self.settingsUI.vertBarComboBox.setObjectName("vertBarComboBox")
        self.settingsUI.vertBarComboBox.addItems(list(indexDic_vertBar.values()))
        self.settingsUI.vertBarComboBox.setToolTip(
            "Bar orientation for Histogram and Bin charts.\n"
            "Horizontal keeps the value axis on the left;\n"
            "Vertical rotates the bars with the value axis on the bottom."
        )
        self.settingsUI.gridLayout_3.addWidget(self.settingsUI.label_vertBar, 10, 0, 1, 1)
        self.settingsUI.gridLayout_3.addWidget(self.settingsUI.vertBarComboBox, 10, 1, 1, 1)
        # fork(falbany): issue #22 — palette-aware nav buttons. The generated
        # UI hardcodes a light-gray (#BEBDBF) background that would glare in
        # dark mode; the normal state now follows the active palette and the
        # checked/pressed state keeps the app's blue accent.
        self.settingsUI.frame.setStyleSheet(
            "QPushButton { color: palette(button-text); background-color: transparent;"
            " border-radius: 6px; padding-left: 10px; padding-right: 10px; }"
            " QPushButton:hover { background-color: palette(midlight); }"
            " QPushButton:pressed, QPushButton:checked {"
            " color: palette(highlighted-text); background-color: palette(highlight);"
            " border: 1px solid palette(highlight); }"
        )
        # fork(falbany): issue #22 — modern confirm/cancel actions
        style_primary_button(self.settingsUI.Confirm)
        style_neutral_button(self.settingsUI.Cancel)
        # fork(falbany): issue #22 — the generated precision slider hardcodes a
        # light-gray groove/handle; use palette roles so it follows the theme.
        self.settingsUI.precisionSlider.setStyleSheet(
            "QSlider::groove:horizontal { border: 0px; height: 6px;"
            " background: palette(mid); margin: 2px 0; }"
            " QSlider::handle:horizontal { background: palette(button);"
            " border: 1px solid palette(dark); width: 18px; margin: -2px 0;"
            " border-radius: 3px; }"
        )
        # fork(falbany): keep the dialog on screen and open it large enough
        # that the standard settings pages need no scrollbars
        self.applyScreenBounds()
        self.fitToContent()

    def applyScreenBounds(self):
        """
        Cap the dialog to the available screen geometry so it never opens
        taller/wider than the screen. Pages that cannot fit then scroll
        inside their own scroll areas.
        """
        screen = self.screen()
        if screen is None:
            screen = QtWidgets.QApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            self.setMaximumSize(
                max(avail.width() - 40, self.minimumWidth()),
                max(avail.height() - 40, self.minimumHeight()),
            )

    def fitToContent(self):
        """
        Resize the dialog to fit its standard pages (General, Trend, Histo
        Plot and P-P/Q-Q) without scrollbars, bounded by the screen cap from
        applyScreenBounds(). The Color page is an unbounded palette list and
        keeps its scroll area. Where the content cannot fit the screen, the
        affected page scrolls instead of clipping controls.
        """
        refreshLayoutHints(self)
        ui = self.settingsUI
        # the room around the pages: dialog margins, sidebar and button row
        chrome = self.sizeHint() - ui.stackedWidget.sizeHint()
        pages = (
            (ui.General, ui.scrollAreaWidgetContents_3),
            (ui.Trend, ui.scrollAreaWidgetContents),
            (ui.Histo, ui.scrollAreaWidgetContents_2),
            (ui.PPQQ, ui.scrollAreaWidgetContents_5),
        )
        need = QtCore.QSize(0, 0)
        for page, contents in pages:
            margins = page.layout().contentsMargins()
            hint = contents.minimumSizeHint()
            need = need.expandedTo(
                QtCore.QSize(
                    hint.width() + margins.left() + margins.right(),
                    hint.height() + margins.top() + margins.bottom(),
                )
            )
        need += chrome
        size = need.boundedTo(self.maximumSize())
        size = size.expandedTo(self.minimumSize())
        self.resize(size)

    def initWithParentParams(self):
        settings = getSetting()
        # trend
        self.settingsUI.showHL_trend.setChecked(settings.trend.show_hilim)
        self.settingsUI.showLL_trend.setChecked(settings.trend.show_lolim)
        self.settingsUI.showHSpec_trend.setChecked(settings.trend.show_hispec)
        self.settingsUI.showLSpec_trend.setChecked(settings.trend.show_lospec)
        self.settingsUI.showMedian_trend.setChecked(settings.trend.show_median)
        self.settingsUI.showMean_trend.setChecked(settings.trend.show_mean)
        # histo
        self.settingsUI.showHL_histo.setChecked(settings.histo.show_hilim)
        self.settingsUI.showLL_histo.setChecked(settings.histo.show_lolim)
        self.settingsUI.showHSpec_histo.setChecked(settings.histo.show_hispec)
        self.settingsUI.showLSpec_histo.setChecked(settings.histo.show_lospec)
        self.settingsUI.showMedian_histo.setChecked(settings.histo.show_median)
        self.settingsUI.showMean_histo.setChecked(settings.histo.show_mean)
        self.settingsUI.showBoxp_histo.setChecked(settings.histo.show_boxp)
        self.settingsUI.showBpOutlier_histo.setChecked(settings.histo.show_boxpol)
        self.settingsUI.showBar_histo.setChecked(settings.histo.show_histobars)
        self.settingsUI.lineEdit_binCount.setText(str(settings.histo.bin_count))
        self.settingsUI.sigmaCombobox.setCurrentIndex(
            indexDic_sigma_reverse.get(settings.histo.sigma_lines, 0)
        )
        # PPQQ
        self.settingsUI.showRefLine.setChecked(settings.ppqq.show_ref)
        self.settingsUI.axisModeCombobox.setCurrentIndex(
            indexDic_ppqqMode_reverse.get(settings.ppqq.axis_mode, 0)
        )
        # general
        self.settingsUI.langCombobox.setCurrentIndex(
            indexDic_lang_reverse.get(settings.gen.language, 0)
        )
        self.settingsUI.fontComboBox.setCurrentText(settings.gen.font)
        self.settingsUI.notationCombobox.setCurrentIndex(
            indexDic_notation_reverse.get(settings.gen.data_notation, 0)
        )
        self.settingsUI.precisionSlider.setValue(settings.gen.data_precision)
        self.settingsUI.checkCpkcomboBox.setCurrentIndex(0 if settings.gen.check_cpk else 1)
        cpk = self.settingsUI.lineEdit_cpk
        cpk.setText(str(settings.gen.cpk_thrsh).replace(".", cpk.validator().locale().decimalPoint()))
        self.settingsUI.sortTestListComboBox.setCurrentIndex(
            indexDic_sortby_reverse.get(settings.gen.sort_tlist, 0)
        )
        self.settingsUI.testIDTypecomboBox.setCurrentIndex(
            indexDic_testIdfy_reverse.get(settings.gen.id_type, 0)
        )
        # fork(falbany) issue #30: custom Part-ID temperature regex
        self.settingsUI.lineEdit_partIdTempRegex.setText(settings.gen.part_id_temp_regex)
        # fork(falbany): issue #22 — theme selection
        self.settingsUI.themeComboBox.setCurrentIndex(
            indexDic_theme_reverse.get(settings.gen.theme, 0)
        )
        # fork(falbany): issue #48 — display preferences
        self.settingsUI.vertBarComboBox.setCurrentIndex(1 if settings.gen.vert_bar else 0)
        self.settingsUI.hideInfComboBox.setCurrentIndex(0 if settings.gen.hide_inf else 1)
        # file symbol
        fsLayout = self.settingsUI.gridLayout_file_symbol
        for i in range(fsLayout.count()):
            fsBox: SymbolBtn = fsLayout.itemAt(i).widget()
            fsBox.setSymbolName(settings.gen.file_symbols.get(i, rSymbol()))
        # color
        for orig_dict, layout in [
            (settings.color.site_colors, self.settingsUI.gridLayout_site_color),
            (settings.color.sbin_colors, self.settingsUI.gridLayout_sbin_color),
            (settings.color.hbin_colors, self.settingsUI.gridLayout_hbin_color),
        ]:
            for i in range(layout.count()):
                cB = layout.itemAt(i).widget()
                orig_color = orig_dict.get(cB.num, rHEX())
                cB.setColor(QtGui.QColor(orig_color))

    def getUserSettings(self) -> SettingParams:
        """
        Read widgets value and create a new `SettingParams`
        """
        userSettings = SettingParams()
        # trend
        userSettings.trend.show_hilim = self.settingsUI.showHL_trend.isChecked()
        userSettings.trend.show_lolim = self.settingsUI.showLL_trend.isChecked()
        userSettings.trend.show_hispec = self.settingsUI.showHSpec_trend.isChecked()
        userSettings.trend.show_lospec = self.settingsUI.showLSpec_trend.isChecked()
        userSettings.trend.show_median = self.settingsUI.showMedian_trend.isChecked()
        userSettings.trend.show_mean = self.settingsUI.showMean_trend.isChecked()
        # histo
        userSettings.histo.show_hilim = self.settingsUI.showHL_histo.isChecked()
        userSettings.histo.show_lolim = self.settingsUI.showLL_histo.isChecked()
        userSettings.histo.show_hispec = self.settingsUI.showHSpec_histo.isChecked()
        userSettings.histo.show_lospec = self.settingsUI.showLSpec_histo.isChecked()
        userSettings.histo.show_median = self.settingsUI.showMedian_histo.isChecked()
        userSettings.histo.show_mean = self.settingsUI.showMean_histo.isChecked()
        userSettings.histo.show_boxp = self.settingsUI.showBoxp_histo.isChecked()
        userSettings.histo.show_boxpol = self.settingsUI.showBpOutlier_histo.isChecked()
        userSettings.histo.show_histobars = self.settingsUI.showBar_histo.isChecked()
        # Qt permits intermediate input (including an empty field) while editing.
        bins = self.settingsUI.lineEdit_binCount
        count, valid = bins.validator().locale().toInt(bins.text())
        userSettings.histo.bin_count = (
            count if valid and bins.hasAcceptableInput() else getSetting().histo.bin_count
        )
        userSettings.histo.sigma_lines = indexDic_sigma[
            self.settingsUI.sigmaCombobox.currentIndex()
        ]
        # PPQQ
        userSettings.ppqq.show_ref = self.settingsUI.showRefLine.isChecked()
        userSettings.ppqq.axis_mode = indexDic_ppqqMode[
            self.settingsUI.axisModeCombobox.currentIndex()
        ]
        # General
        userSettings.gen.language = indexDic_lang[self.settingsUI.langCombobox.currentIndex()]
        userSettings.gen.font = self.settingsUI.fontComboBox.currentText()
        userSettings.gen.data_notation = indexDic_notation[
            self.settingsUI.notationCombobox.currentIndex()
        ]
        userSettings.gen.data_precision = self.settingsUI.precisionSlider.value()
        userSettings.gen.check_cpk = self.settingsUI.checkCpkcomboBox.currentIndex() == 0
        cpk = self.settingsUI.lineEdit_cpk
        threshold, valid = cpk.validator().locale().toDouble(cpk.text())
        userSettings.gen.cpk_thrsh = (
            threshold if valid and cpk.hasAcceptableInput() else getSetting().gen.cpk_thrsh
        )
        userSettings.gen.sort_tlist = indexDic_sortby[
            self.settingsUI.sortTestListComboBox.currentIndex()
        ]
        userSettings.gen.id_type = indexDic_testIdfy[
            self.settingsUI.testIDTypecomboBox.currentIndex()
        ]
        # fork(falbany) issue #30: custom Part-ID temperature regex
        userSettings.gen.part_id_temp_regex = (
            self.settingsUI.lineEdit_partIdTempRegex.text().strip()
        )
        # fork(falbany): issue #22 — theme selection
        userSettings.gen.theme = indexDic_theme[self.settingsUI.themeComboBox.currentIndex()]
        # fork(falbany): issue #48 — display preferences
        userSettings.gen.vert_bar = self.settingsUI.vertBarComboBox.currentIndex() == 1
        userSettings.gen.hide_inf = self.settingsUI.hideInfComboBox.currentIndex() == 0
        # file symbol
        fsLayout = self.settingsUI.gridLayout_file_symbol
        for i in range(fsLayout.count()):
            fsBox = fsLayout.itemAt(i).widget()
            fid = fsBox.fid
            userSettings.gen.file_symbols[fid] = fsBox.getSymbolName()
        # color
        for colorDict, layout in [
            (userSettings.color.site_colors, self.settingsUI.gridLayout_site_color),
            (userSettings.color.sbin_colors, self.settingsUI.gridLayout_sbin_color),
            (userSettings.color.hbin_colors, self.settingsUI.gridLayout_hbin_color),
        ]:
            if layout:
                for i in range(layout.count()):
                    cB = layout.itemAt(i).widget()
                    num = cB.num
                    hexColor = cB.getHEXColor()
                    colorDict[num] = hexColor

        return userSettings

    def applySettings(self):
        if self.parent:
            origSettings = getSetting()
            userSettings = self.getUserSettings()
            currentTab = self.parent.ui.tabControl.currentIndex()

            refreshTab = False
            refreshTable = False
            refreshList = False
            clearListBG = False
            retranslate = False
            regexChanged = False
            themeChanged = False  # fork(falbany): issue #22
            if (origSettings.trend != userSettings.trend) and (currentTab == tab.Trend):
                refreshTab = True
            if (origSettings.histo != userSettings.histo) and (currentTab == tab.Histo):
                refreshTab = True
            if (origSettings.gen.file_symbols != userSettings.gen.file_symbols) and (
                currentTab in [tab.Trend, tab.PPQQ]
            ):
                refreshTab = True
            if (
                origSettings.gen.language != userSettings.gen.language
                or origSettings.gen.font != userSettings.gen.font
            ):
                retranslate = True
            if origSettings.gen.sort_tlist != userSettings.gen.sort_tlist:
                refreshList = True
            # fork(falbany) issue #30: the custom Part-ID temperature regex
            # applies LIVE — re-resolve every DUT's temperature, re-discover
            # the groups, rebuild the Temperature Selection checkboxes and
            # refresh every view (user ruling 9)
            if origSettings.gen.part_id_temp_regex != userSettings.gen.part_id_temp_regex:
                regexChanged = True
            # fork(falbany): issue #22 — the theme applies LIVE, app-wide
            if origSettings.gen.theme != userSettings.gen.theme:
                themeChanged = True
            # fork(falbany): issue #48 — orientation redraws the bar charts,
            # Inf-value handling changes every test-data view
            if origSettings.gen.vert_bar != userSettings.gen.vert_bar and currentTab in (
                tab.Trend,
                tab.Histo,
                tab.Bin,
            ):
                refreshTab = True
            if origSettings.gen.hide_inf != userSettings.gen.hide_inf and currentTab in (
                tab.Info,
                tab.Trend,
                tab.Histo,
                tab.PPQQ,
                tab.Correlate,
            ):
                refreshTab = True
            if currentTab != tab.Bin:
                refreshTable = True
                # if cpk threshold changed, clear listView backgrounds
                if (
                    origSettings.gen.check_cpk != userSettings.gen.check_cpk
                    or origSettings.gen.cpk_thrsh != userSettings.gen.cpk_thrsh
                ):
                    clearListBG = True
            if origSettings.color != userSettings.color:
                refreshTab = True
                refreshTable = True

            # update global settings before updating UI
            origSettings.updateConfig(userSettings)

            # TODO replace with signals
            if refreshTab:
                self.parent.updateTabContent()
            if refreshTable:
                self.parent.updateStatTableContent()
            if refreshList:
                self.parent.refreshTestList()
            if clearListBG:
                self.parent.clearTestItemBG()
            if retranslate:
                self.parent.changeLanguage()
            if regexChanged:
                self.parent.onPartIdTempRegexChanged()
            # fork(falbany): issue #22 — app-global, so no parent method here
            if themeChanged:
                apply_saved_theme(QtWidgets.QApplication.instance())
        QtWidgets.QApplication.processEvents()
        self.close()

    def closeEvent(self, event):
        event.accept()

    def removeColorBtns(self):
        for layout in [
            self.settingsUI.gridLayout_site_color,
            self.settingsUI.gridLayout_sbin_color,
            self.settingsUI.gridLayout_hbin_color,
        ]:
            cBList = []
            for i in range(layout.count()):
                cB = layout.itemAt(i).widget()
                # layout.removeWidget(cB)
                cBList.append(cB)
            deleteWidget(cBList)

    def initColorBtns(self, availableSites: set, SBIN_dict: dict, HBIN_dict: dict):
        # site color picker
        site_color_group = self.settingsUI.site_groupBox
        site_gridLayout = self.settingsUI.gridLayout_site_color
        for i, siteNum in enumerate([-1] + [i for i in availableSites]):
            siteName = f"Site {siteNum:<2}" if siteNum != -1 else "All Site"
            cB = colorBtn(parent=site_color_group, name=siteName, num=siteNum)
            row = i // 3
            col = i % 3
            site_gridLayout.addWidget(cB, row, col)

        # sbin color picker
        sbin_color_group = self.settingsUI.sbin_groupBox
        sbin_gridLayout = self.settingsUI.gridLayout_sbin_color
        for i, sbin in enumerate([i for i in sorted(SBIN_dict.keys())]):
            binName = f"SBIN {sbin:<2}"
            cB = colorBtn(parent=sbin_color_group, name=binName, num=sbin)
            row = i // 3
            col = i % 3
            sbin_gridLayout.addWidget(cB, row, col)

        # hbin color picker
        hbin_color_group = self.settingsUI.hbin_groupBox
        hbin_gridLayout = self.settingsUI.gridLayout_hbin_color
        for i, hbin in enumerate([i for i in sorted(HBIN_dict.keys())]):
            binName = f"HBIN {hbin:<2}"
            cB = colorBtn(parent=hbin_color_group, name=binName, num=hbin)
            row = i // 3
            col = i % 3
            hbin_gridLayout.addWidget(cB, row, col)

    def removeSymbolBtns(self):
        layout = self.settingsUI.gridLayout_file_symbol
        fsList = []
        for i in range(layout.count()):
            fsBox = layout.itemAt(i).widget()
            # layout.removeWidget(fsBox)
            fsList.append(fsBox)
        deleteWidget(fsList)

    def initSymbolBtns(self, num_files: int):
        symbolGroup = self.settingsUI.symbol_groupBox
        symbolLayout = self.settingsUI.gridLayout_file_symbol
        for i in range(num_files):
            name = f"File {i:<2}"
            cB = SymbolBtn(parent=symbolGroup, name=name, fid=i)
            row = i // 3
            col = i % 3
            symbolLayout.addWidget(cB, row, col)

    def refreshFontList(self):
        self.settingsUI.fontComboBox.clear()
        self.settingsUI.fontComboBox.addItems(getLoadedFontNames())

    def showUI(self):
        if self.parent:
            self.initWithParentParams()
            currentTab = self.parent.ui.tabControl.currentIndex()
            if currentTab == tab.Info:
                self.settingsUI.generalBtn.click()

            elif currentTab == tab.Trend:
                self.settingsUI.trendBtn.click()

            elif currentTab == tab.Histo:
                self.settingsUI.histoBtn.click()

            else:
                self.settingsUI.colorBtn.click()

        # fork(falbany): refit on each open so loaded files (Point Style) and
        # a changed language/font never open the dialog with a scrollbar when
        # the content fits the screen
        self.applyScreenBounds()
        self.fitToContent()
        self.exec_()

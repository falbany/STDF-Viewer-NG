"""Offscreen Qt tests for the Settings dialog default size.

The generated Ui_Setting opens at 655x348, which is smaller than the General
page content once the dynamic settings rows (issues #22, #30, #48) and the
file point-style buttons are laid out, so the page opens with horizontal and
vertical scrollbars. Following the Report Generator dialog pattern (issue
#202), the dialog is capped to the available screen and fits its standard
pages inside that cap when constructed and opened.
"""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5 import QtGui, QtWidgets


@pytest.fixture()
def qapp():
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    return app


@pytest.fixture()
def dialog(qapp):
    import deps.uic_stdSettings as mod

    dlg = mod.stdfSettings()
    yield dlg
    dlg.deleteLater()


def _pages(ui):
    return (
        ("General", ui.generalBtn, ui.tablescrollArea, ui.scrollAreaWidgetContents_3),
        ("Trend", ui.trendBtn, ui.trendscrollArea, ui.scrollAreaWidgetContents),
        ("Histo", ui.histoBtn, ui.histoscrollArea, ui.scrollAreaWidgetContents_2),
        ("PPQQ", ui.ppqqBtn, ui.ppqqscrollArea, ui.scrollAreaWidgetContents_5),
    )


def _assert_pages_have_no_scrollbars(ui):
    for name, btn, area, content in _pages(ui):
        btn.click()
        QtWidgets.QApplication.processEvents()
        assert area.viewport().width() >= content.width(), name
        assert area.viewport().height() >= content.height(), name
        assert not area.horizontalScrollBar().isVisible(), name
        assert not area.verticalScrollBar().isVisible(), name


class TestScreenBounds:
    def test_maximum_size_is_capped_to_available_screen(self, qapp, dialog):
        avail = qapp.primaryScreen().availableGeometry()
        assert dialog.maximumWidth() <= avail.width()
        assert dialog.maximumHeight() <= avail.height()
        assert dialog.maximumWidth() >= dialog.minimumWidth()
        assert dialog.maximumHeight() >= dialog.minimumHeight()

    def test_default_size_is_inside_the_screen_cap(self, qapp, dialog):
        assert dialog.width() <= dialog.maximumWidth()
        assert dialog.height() <= dialog.maximumHeight()


class TestFitToContent:
    def _fit_for_large_screen(self, dialog, monkeypatch):
        # The offscreen test screen is 800x600 and its 12pt default font makes
        # pages wider than a real 1920px screen; raise the cap as if on a
        # large screen so the content fit itself is exercised.
        def large_bounds():
            dialog.setMaximumSize(3000, 3000)

        monkeypatch.setattr(dialog, "applyScreenBounds", large_bounds)
        large_bounds()

    def test_constructor_default_size_fits_without_scrollbars(
        self, qapp, monkeypatch
    ):
        import deps.uic_stdSettings as mod

        monkeypatch.setattr(
            mod.stdfSettings, "applyScreenBounds",
            lambda self: self.setMaximumSize(3000, 3000),
        )
        dlg = mod.stdfSettings()
        try:
            dlg.show()
            qapp.processEvents()
            _assert_pages_have_no_scrollbars(dlg.settingsUI)
        finally:
            dlg.hide()
            dlg.deleteLater()

    def test_standard_pages_fit_without_scrollbars_with_files(
        self, qapp, dialog, monkeypatch
    ):
        self._fit_for_large_screen(dialog, monkeypatch)
        dialog.initSymbolBtns(3)
        dialog.fitToContent()
        dialog.show()
        qapp.processEvents()
        try:
            _assert_pages_have_no_scrollbars(dialog.settingsUI)
        finally:
            dialog.hide()

    def test_showui_refits_when_more_files_are_loaded(
        self, qapp, dialog, monkeypatch
    ):
        self._fit_for_large_screen(dialog, monkeypatch)
        monkeypatch.setattr(dialog, "exec_", lambda: None)

        dialog.initSymbolBtns(1)
        dialog.showUI()
        small_height = dialog.height()

        dialog.removeSymbolBtns()
        dialog.initSymbolBtns(9)
        dialog.showUI()
        assert dialog.height() > small_height

        dialog.show()
        qapp.processEvents()
        try:
            _assert_pages_have_no_scrollbars(dialog.settingsUI)
        finally:
            dialog.hide()

    def test_fit_after_font_change_keeps_pages_without_scrollbars(
        self, qapp, dialog, monkeypatch
    ):
        self._fit_for_large_screen(dialog, monkeypatch)
        monkeypatch.setattr(dialog, "exec_", lambda: None)
        dialog.initSymbolBtns(3)
        dialog.showUI()

        bigger = QtGui.QFont(dialog.font())
        bigger.setPointSize(bigger.pointSize() + 3)
        for widget in dialog.findChildren(QtWidgets.QWidget):
            widget.setFont(bigger)
        dialog.showUI()

        dialog.show()
        qapp.processEvents()
        try:
            _assert_pages_have_no_scrollbars(dialog.settingsUI)
        finally:
            dialog.hide()


def test_histogram_boxplot_controls(dialog):
    ui = dialog.settingsUI
    assert not ui.showBoxp_histo.isHidden()
    assert not ui.showBpOutlier_histo.isHidden()
    ui.showBpOutlier_histo.setChecked(True)
    ui.showBoxp_histo.setChecked(False)
    assert not ui.showBpOutlier_histo.isEnabled()
    ui.showBoxp_histo.setChecked(True)
    assert ui.showBpOutlier_histo.isEnabled()
    assert ui.showBpOutlier_histo.isChecked()

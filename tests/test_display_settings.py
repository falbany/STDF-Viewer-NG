"""Tests for issue #48 — Histo Plot page control for bar orientation and
General-page control for Infinite-value handling.

`gen.vert_bar` ("Vertical BarGraph") and `gen.hide_inf` ("Hide Infinite
Value") already have working behavior; the Settings dialog only lacked the
widgets. These tests cover the Histo Plot orientation row, the General
Infinite Values row, their config bindings and the live refresh triggered
when they change.
"""

import os
import types

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5 import QtWidgets

from deps.SharedSrc import SettingParams, tab


@pytest.fixture()
def qapp():
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    return app


def _child_texts(combo: QtWidgets.QComboBox) -> list[str]:
    return [combo.itemText(i) for i in range(combo.count())]


class TestConfigAliases:
    def test_aliases_map_to_the_existing_fields(self):
        settings = SettingParams.model_validate({
            "General": {
                "Vertical BarGraph": True,
                "Hide Infinite Value": False,
            }
        })
        assert settings.gen.vert_bar is True
        assert settings.gen.hide_inf is False

    def test_defaults_match_the_combo_defaults(self):
        settings = SettingParams()
        assert settings.gen.vert_bar is False
        assert settings.gen.hide_inf is True


class TestDisplaySettingsWidgets:
    def _dialog(self):
        from deps.uic_stdSettings import stdfSettings

        return stdfSettings()

    def test_orientation_row_lives_on_the_histo_page(self, qapp):
        dlg = self._dialog()
        try:
            ui = dlg.settingsUI
            label = ui.label_vertBar
            combo = ui.vertBarComboBox
            assert label.text() == "Bar Graph Orientation"
            assert _child_texts(combo) == ["Horizontal", "Vertical"]
            # The orientation control belongs to the Histo Plot page, not General
            assert ui.gridLayout_3.indexOf(label) != -1
            assert ui.gridLayout_3.indexOf(combo) != -1
            assert ui.gridLayout.indexOf(label) == -1
            assert ui.gridLayout.indexOf(combo) == -1
            assert ui.Histo.isAncestorOf(label)
            assert ui.Histo.isAncestorOf(combo)
        finally:
            dlg.deleteLater()

    def test_infinite_values_row_lives_on_the_general_page(self, qapp):
        dlg = self._dialog()
        try:
            ui = dlg.settingsUI
            label = ui.label_hideInf
            combo = ui.hideInfComboBox
            assert label.text() == "Infinite Values"
            assert _child_texts(combo) == ["Hide", "Clamp to range"]
            assert ui.gridLayout.indexOf(label) != -1
            assert ui.gridLayout.indexOf(combo) != -1
            assert ui.gridLayout_3.indexOf(label) == -1
            assert ui.gridLayout_3.indexOf(combo) == -1
            assert ui.scrollAreaWidgetContents_3.isAncestorOf(label)
            assert ui.scrollAreaWidgetContents_3.isAncestorOf(combo)
        finally:
            dlg.deleteLater()

    def test_tab_buttons_show_the_row_on_its_page(self, qapp):
        dlg = self._dialog()
        try:
            dlg.show()
            dlg.settingsUI.histoBtn.click()
            qapp.processEvents()
            assert dlg.settingsUI.stackedWidget.currentWidget() is dlg.settingsUI.Histo
            assert dlg.settingsUI.vertBarComboBox.isVisible()
            dlg.settingsUI.generalBtn.click()
            qapp.processEvents()
            assert not dlg.settingsUI.vertBarComboBox.isVisible()
            assert dlg.settingsUI.hideInfComboBox.isVisible()
        finally:
            dlg.deleteLater()


class TestDisplaySettingsBindings:
    def _dialog(self):
        from deps.uic_stdSettings import stdfSettings

        return stdfSettings()

    def test_init_populates_orientation_and_inf_combos(self, qapp, monkeypatch):
        import deps.uic_stdSettings as mod

        saved = SettingParams()
        saved.gen.vert_bar = True
        saved.gen.hide_inf = False
        monkeypatch.setattr(mod, "getSetting", lambda: saved)
        dlg = self._dialog()
        try:
            dlg.initWithParentParams()
            assert dlg.settingsUI.vertBarComboBox.currentText() == "Vertical"
            assert dlg.settingsUI.hideInfComboBox.currentText() == "Clamp to range"
        finally:
            dlg.deleteLater()

    def test_get_user_settings_reads_vertical_and_clamp(self, qapp, monkeypatch):
        import deps.uic_stdSettings as mod

        monkeypatch.setattr(mod, "getSetting", lambda: SettingParams())
        dlg = self._dialog()
        try:
            dlg.initWithParentParams()
            dlg.settingsUI.vertBarComboBox.setCurrentIndex(1)  # Vertical
            dlg.settingsUI.hideInfComboBox.setCurrentIndex(1)  # Clamp to range
            user = dlg.getUserSettings()
            assert user.gen.vert_bar is True
            assert user.gen.hide_inf is False
        finally:
            dlg.deleteLater()

    def test_get_user_settings_defaults_read_horizontal_and_hide(
        self, qapp, monkeypatch
    ):
        import deps.uic_stdSettings as mod

        monkeypatch.setattr(mod, "getSetting", lambda: SettingParams())
        dlg = self._dialog()
        try:
            dlg.initWithParentParams()
            user = dlg.getUserSettings()
            assert user.gen.vert_bar is False
            assert user.gen.hide_inf is True
        finally:
            dlg.deleteLater()


class _ParentStub:
    def __init__(self, current_tab: int):
        self.ui = types.SimpleNamespace(
            tabControl=types.SimpleNamespace(currentIndex=lambda: current_tab)
        )
        self.calls = {
            "updateTabContent": 0,
            "updateStatTableContent": 0,
            "refreshTestList": 0,
            "clearTestItemBG": 0,
            "changeLanguage": 0,
            "onPartIdTempRegexChanged": 0,
        }

    def updateTabContent(self):
        self.calls["updateTabContent"] += 1

    def updateStatTableContent(self):
        self.calls["updateStatTableContent"] += 1

    def refreshTestList(self):
        self.calls["refreshTestList"] += 1

    def clearTestItemBG(self):
        self.calls["clearTestItemBG"] += 1

    def changeLanguage(self):
        self.calls["changeLanguage"] += 1

    def onPartIdTempRegexChanged(self):
        self.calls["onPartIdTempRegexChanged"] += 1


class TestApplySettingsLiveRefresh:
    def _prepare(self, monkeypatch, current_tab: int):
        import deps.uic_stdSettings as mod

        orig = SettingParams()
        monkeypatch.setattr(mod, "getSetting", lambda: orig)
        dlg = mod.stdfSettings()
        dlg.initWithParentParams()
        parent = _ParentStub(current_tab)
        dlg.parent = parent
        return dlg, parent, orig

    @pytest.mark.parametrize(
        ("cpk", "bins", "expected_cpk", "expected_bins"),
        [
            ("", "24", 1.33, 24),
            ("1.5", "", 1.5, 37),
            ("-", "0", 1.33, 37),
            ("1e", "1001", 1.33, 37),
            ("0", "1000", 0.0, 1000),
        ],
    )
    def test_apply_preserves_only_invalid_numeric_settings(
        self, qapp, monkeypatch, cpk, bins, expected_cpk, expected_bins
    ):
        from PyQt5.QtCore import QLocale

        dlg, _, orig = self._prepare(monkeypatch, tab.Info)
        orig.gen.cpk_thrsh = 1.33
        orig.histo.bin_count = 37
        dlg.settingsUI.lineEdit_cpk.validator().setLocale(QLocale.c())
        dlg.settingsUI.lineEdit_cpk.setText(cpk)
        dlg.settingsUI.lineEdit_binCount.setText(bins)
        dlg.applySettings()

        assert orig.gen.cpk_thrsh == expected_cpk
        assert orig.histo.bin_count == expected_bins

    def test_cpk_round_trips_with_decimal_comma(self, qapp, monkeypatch):
        from PyQt5.QtCore import QLocale

        dlg, _, orig = self._prepare(monkeypatch, tab.Info)
        orig.gen.cpk_thrsh = 1.234
        field = dlg.settingsUI.lineEdit_cpk
        field.validator().setLocale(QLocale("de_DE"))
        dlg.initWithParentParams()
        assert field.text() == "1,234"
        assert dlg.getUserSettings().gen.cpk_thrsh == 1.234
        field.setText("1,5")
        dlg.applySettings()
        assert orig.gen.cpk_thrsh == 1.5

    @pytest.mark.parametrize("current_tab", [tab.Trend, tab.Histo, tab.Bin])
    def test_orientation_change_refreshes_chart_tabs(
        self, qapp, monkeypatch, current_tab
    ):
        dlg, parent, orig = self._prepare(monkeypatch, current_tab)
        dlg.settingsUI.vertBarComboBox.setCurrentIndex(1)  # Vertical
        dlg.applySettings()
        assert orig.gen.vert_bar is True
        assert parent.calls["updateTabContent"] == 1

    def test_orientation_change_does_not_refresh_non_chart_tab(
        self, qapp, monkeypatch
    ):
        dlg, parent, orig = self._prepare(monkeypatch, tab.Info)
        dlg.settingsUI.vertBarComboBox.setCurrentIndex(1)
        dlg.applySettings()
        assert orig.gen.vert_bar is True
        assert parent.calls["updateTabContent"] == 0

    @pytest.mark.parametrize("current_tab", [tab.Info, tab.Trend, tab.Histo, tab.PPQQ])
    def test_inf_value_change_refreshes_data_tabs_and_stats(
        self, qapp, monkeypatch, current_tab
    ):
        dlg, parent, orig = self._prepare(monkeypatch, current_tab)
        dlg.settingsUI.hideInfComboBox.setCurrentIndex(1)  # Clamp to range
        dlg.applySettings()
        assert orig.gen.hide_inf is False
        assert parent.calls["updateTabContent"] == 1
        assert parent.calls["updateStatTableContent"] == 1

    def test_unchanged_display_settings_do_not_refresh_tab(self, qapp, monkeypatch):
        dlg, parent, orig = self._prepare(monkeypatch, tab.Histo)
        dlg.applySettings()
        assert orig.gen.vert_bar is False
        assert orig.gen.hide_inf is True
        assert parent.calls["updateTabContent"] == 0

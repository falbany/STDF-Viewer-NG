"""#102 — the DUT-level export filters read the window's LIVE state.

`ReportingMixin` used to read persisted settings (`gen.hide_remeasured`,
`gen.result_filter`, …) and reach into the exporter dialog for temperatures.
Under the WYSIWYG contract the export mirrors the Filters panel at Confirm
time: supersede/result/aborted come from the live radio getters,
temperatures from the live checkbox getter, and manual exclusions apply
whenever the manual set is non-empty (the window's charts have no toggle).
"""

from types import SimpleNamespace
from unittest.mock import MagicMock

from deps.dut_supersede import ResultMode, SupersedeMode
from deps.reporting import ReportingMixin

import pytest


class _Host(ReportingMixin):
    """Mixin on a stub exposing exactly the window getters the mixin reads."""

    def __init__(self, **getter_overrides):
        getters = dict(
            getSupersedeMode=lambda: SupersedeMode.DEFAULT,
            getResultMode=lambda: ResultMode.ALL,
            isExcludeAborted=lambda: False,
            isMatchWaferXY=lambda: False,
            getCheckedTemperatures=lambda: None,
        )
        getters.update(getter_overrides)
        for name, fn in getters.items():
            setattr(self, name, fn)
        self.data_interface = MagicMock()


def _di_with(exclusions):
    di = MagicMock()
    for name, value in exclusions.items():
        getattr(di, name).return_value = value
    return di


class TestSupersedeFromLiveRadio:
    def test_latest_only_radio_drives_latest_exclusion(self):
        di = _di_with({"getLatestOnlyExclusions": {0: {1, 2}}})
        host = _Host(
            getSupersedeMode=lambda: SupersedeMode.LATEST_ONLY,
            isMatchWaferXY=lambda: True,
        )
        host.data_interface = di
        host.data_interface.modern = True
        # modern_export gate: the mixin reads getSetting() for it; keep on
        out = host._exportLatestExclusion([0])
        assert out == {0: {1, 2}}
        di.getLatestOnlyExclusions.assert_called_once_with([0], match_wafer_xy=True)

    def test_default_mode_produces_no_latest_exclusion(self):
        host = _Host(getSupersedeMode=lambda: SupersedeMode.DEFAULT)
        assert host._exportLatestExclusion([0]) is None

    def test_keep_all_radio_drives_keep_all_flag(self):
        host = _Host(getSupersedeMode=lambda: SupersedeMode.KEEP_ALL)
        assert host._exportKeepAll() is True

    def test_default_mode_is_not_keep_all(self):
        host = _Host(getSupersedeMode=lambda: SupersedeMode.DEFAULT)
        assert host._exportKeepAll() is False


class TestResultFromLiveRadio:
    def test_fail_only_radio_drives_result_exclusions(self):
        di = _di_with({"getResultExclusions": {1: {5}}})
        host = _Host(
            getResultMode=lambda: ResultMode.FAIL_ONLY,
            isExcludeAborted=lambda: True,
        )
        host.data_interface = di
        out = host._exportResultExclusion([1])
        assert out == {1: {5}}
        di.getResultExclusions.assert_called_once_with(
            [1], include_superseded=False, result_mode=ResultMode.FAIL_ONLY, exclude_aborted=True
        )

    def test_result_mode_reads_radio_not_settings(self):
        host = _Host(getResultMode=lambda: ResultMode.PASS_ONLY)
        assert host._exportResultMode() is ResultMode.PASS_ONLY

    def test_all_and_no_abort_produces_no_exclusion(self):
        host = _Host()
        assert host._exportResultExclusion([0]) is None


class TestManualExclusionsAlwaysOn:
    def test_manual_exclusions_apply_even_with_legacy_toggle_off(self, monkeypatch):
        # the window's charts apply manual exclusions unconditionally;
        # the export must too — even when the retired settings toggle says off
        from deps.SharedSrc import getSetting

        monkeypatch.setattr(getSetting().gen, "export_manual_exclusions", False)
        di = _di_with({"getManualDutExclusions": {2: {9}}})
        host = _Host()
        host.data_interface = di
        assert host._exportManualExclusions([2]) == {2: {9}}
        di.getManualDutExclusions.assert_called_once_with([2])

    def test_empty_manual_set_is_none(self):
        di = _di_with({"getManualDutExclusions": {}})
        host = _Host()
        host.data_interface = di
        assert host._exportManualExclusions([0]) is None


class TestTemperaturesFromLiveCheckboxes:
    def test_temperature_exclusion_uses_checked_temps(self):
        di = _di_with({"getTemperatureExclusions": {3: {4}}})
        host = _Host(getCheckedTemperatures=lambda: ["-40C", "25C"])
        host.data_interface = di
        host.data_interface.hasTemperatureSplit.return_value = True
        assert host._exportTemperatureExclusion([3]) == {3: {4}}
        di.getTemperatureExclusions.assert_called_once_with([3], ["-40C", "25C"])

    def test_temperature_selection_for_report_reads_checkbox_getter(self):
        host = _Host(getCheckedTemperatures=lambda: ["25C"])
        assert host.getTemperatureSelectionForReport() == ["25C"]

    def test_inactive_temps_yield_none_exclusion(self):
        host = _Host(getCheckedTemperatures=lambda: None)
        host.data_interface = MagicMock()
        host.data_interface.hasTemperatureSplit.return_value = True
        assert host._exportTemperatureExclusion([0]) is None


@pytest.fixture(autouse=True)
def _modern_on(monkeypatch):
    """The `modern_export` gate stays (classic exports keep today's behavior);
    force it on so these tests exercise the filter paths."""
    from deps.SharedSrc import getSetting

    monkeypatch.setattr(getSetting().gen, "modern_export", True)

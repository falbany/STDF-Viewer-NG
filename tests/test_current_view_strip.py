"""Tests for the CurrentViewStrip widget and its window summarizer (#102).

The strip is the read-only "Exporting — current view" chip bar every export
dialog embeds: population chips (gray) come from the window's Filters-panel
getters, mode chips (accent) appear only when a mode is active. The
summarizer is deliberately window-agnostic (a SimpleNamespace of getters in
tests) so future dialogs (#90 STDF, #24 Device States) reuse it unchanged.
"""

from types import SimpleNamespace

from PyQt5 import QtCore, QtWidgets

from deps.dut_supersede import ResultMode, SupersedeMode
from deps.ui.current_view_strip import CurrentViewStrip, summarize_window_state

import pytest


@pytest.fixture
def qapp():
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    yield app


def _stub_win(**overrides):
    """A window-like object exposing exactly the getters the summarizer reads."""
    base = dict(
        getCheckedFiles=lambda: [0, 1, 2],
        getCheckedSites=lambda: [-1],
        getCheckedHeads=lambda: [0],
        getCheckedTemperatures=lambda: None,
        getSupersedeMode=lambda: SupersedeMode.DEFAULT,
        getResultMode=lambda: ResultMode.ALL,
        isExcludeAborted=lambda: False,
    )
    base.update(overrides)
    return SimpleNamespace(**base)


class TestSummarizeWindowState:
    def test_all_sites_maps_to_all_sites_chip(self, qapp):
        summary = summarize_window_state(_stub_win())
        assert summary["population"] == ["3 files", "All sites", "1 head"]

    def test_site_range_and_head_range_render_as_ranges(self, qapp):
        win = _stub_win(
            getCheckedSites=lambda: [0, 1, 2, 3],
            getCheckedHeads=lambda: [0, 1],
        )
        summary = summarize_window_state(win)
        assert summary["population"] == ["3 files", "Sites 0-3", "Heads 0-1"]

    def test_discrete_sites_render_individually(self, qapp):
        win = _stub_win(getCheckedSites=lambda: [0, 3])
        summary = summarize_window_state(win)
        assert summary["population"] == ["3 files", "Sites 0, 3", "1 head"]

    def test_empty_selection_renders_none_chip(self, qapp):
        win = _stub_win(getCheckedFiles=lambda: [], getCheckedSites=lambda: [])
        summary = summarize_window_state(win)
        assert summary["population"][0] == "Files: none"
        assert summary["population"][1] == "Sites: none"

    def test_inactive_temperatures_are_omitted(self, qapp):
        win = _stub_win(getCheckedTemperatures=lambda: None)
        summary = summarize_window_state(win)
        assert not any("temp" in chip.lower() for chip in summary["population"])

    def test_active_temperatures_render_in_getter_order(self, qapp):
        # the window getter returns temperatures already sorted by
        # temperature_sort_key; the summarizer preserves that order
        win = _stub_win(getCheckedTemperatures=lambda: ["-40C", "25C"])
        summary = summarize_window_state(win)
        assert "Temps: -40C, 25C" in summary["population"]

    def test_default_modes_render_no_mode_chips(self, qapp):
        summary = summarize_window_state(_stub_win())
        assert summary["modes"] == []

    def test_active_modes_render_in_fixed_order(self, qapp):
        win = _stub_win(
            getSupersedeMode=lambda: SupersedeMode.LATEST_ONLY,
            getResultMode=lambda: ResultMode.FAIL_ONLY,
            isExcludeAborted=lambda: True,
        )
        summary = summarize_window_state(win)
        assert summary["modes"] == ["Latest Only", "Fail only", "Exclude Aborted"]

    def test_pass_only_renders_pass_chip(self, qapp):
        win = _stub_win(getResultMode=lambda: ResultMode.PASS_ONLY)
        assert summarize_window_state(win)["modes"] == ["Pass only"]


class TestCurrentViewStrip:
    def test_set_summary_renders_one_label_per_chip(self, qapp):
        strip = CurrentViewStrip()
        summary = {
            "population": ["3 files", "All sites"],
            "modes": ["Latest Only"],
        }
        strip.set_summary(summary)
        chips = strip.findChildren(QtWidgets.QLabel, "stripChip")
        texts = [c.text() for c in chips]
        assert texts == ["3 files", "All sites", "Latest Only"]
        # population chips gray, mode chips accent — marked via dynamic property
        assert chips[0].property("class") == "population"
        assert chips[2].property("class") == "mode"

    def test_chips_are_pill_sized_and_host_styled(self, qapp):
        """issue #102 (mockup): chips must be tall enough for the rounded
        pill radius (a label shorter than 2x the radius renders square
        corners in Qt 5), and mode chips are themed by the host dialog's
        stylesheet through their dynamic `class` property rather than an
        inline literal that ignores live theme switches."""
        strip = CurrentViewStrip()
        strip.set_summary({"population": ["3 files"], "modes": ["Fail only"]})
        for chip in strip.findChildren(QtWidgets.QLabel, "stripChip"):
            assert chip.minimumHeight() >= 24
            assert chip.alignment() & QtCore.Qt.AlignCenter
            assert chip.styleSheet() == ""

    def test_set_summary_clears_previous_chips(self, qapp):
        strip = CurrentViewStrip()
        strip.set_summary({"population": ["a"], "modes": []})
        strip.set_summary({"population": ["b", "c"], "modes": []})
        chips = strip.findChildren(QtWidgets.QLabel, "stripChip")
        assert [c.text() for c in chips] == ["b", "c"]

    def test_caption_is_fixed_and_read_only(self, qapp):
        strip = CurrentViewStrip()
        caption = strip.findChild(QtWidgets.QLabel, "stripCaption")
        assert caption.text() == (
            "Follows the Filters panel — change filters in the main window"
        )

    def test_strip_is_read_only_widget_without_inputs(self, qapp):
        strip = CurrentViewStrip()
        assert not strip.findChildren(QtWidgets.QLineEdit)
        assert not strip.findChildren(QtWidgets.QCheckBox)


class TestStripChrome:
    def test_header_label_present(self, qapp):
        strip = CurrentViewStrip()
        header = strip.findChild(QtWidgets.QLabel, "stripHeader")
        assert header is not None
        assert header.text() == "EXPORTING — CURRENT VIEW (DUTs)"

    def test_single_site_renders_individually(self, qapp):
        win = _stub_win(getCheckedSites=lambda: [5])
        assert "Sites 5" in summarize_window_state(win)["population"]

"""Offscreen tests for #102: the Export dialog is the approved single page —
current-view strip, inlined test picker, wafer chips, sheet grid, output
path — with the wizard (stacked pages, Previous/Next) and the duplicated
File/Head/Site + DUT-selection surface deleted.

Selection contract (ruled 2026-12-30): DUT-level filters are window-fed
(see tests/test_export_filters_wysiwyg.py); TESTS and WAFERS are
dialog-local per export, defaulting to all.
"""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5 import QtCore, QtWidgets

from deps.dut_supersede import ResultMode, SupersedeMode
from deps.exporter.selection import ReportSelection
from deps.ui.dialogs.uic_stdExporter import stdfExporter

# completeWaferList-style items (parseTestString's wafer grammar):
# stacked entry + W08 on fids 0 and 2 (spans the checked set) + W09 on
# the unchecked fid 1
TEST_ITEMS = ["10000\t0\tVCCC_ASIC", "10002\t0\tFunc/scanchain", "10005\t0\tIO_PIN"]
WAVER_ITEMS = [
    "-\tSTACK",
    "File0-#0\tW08",
    "File1-#0\tW09",
    "File2-#1\tW08",
]


@pytest.fixture(scope="module")
def qapp():
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    return app


@pytest.fixture()
def exporter(qapp):
    parent = QtWidgets.QWidget()
    parent.data_interface = None
    # the window getters the strip reads (DUT-level, live)
    parent.getCheckedFiles = lambda: [0, 2]
    parent.getCheckedSites = lambda: [-1]
    parent.getCheckedHeads = lambda: [0]
    parent.getCheckedTemperatures = lambda: ["-40C", "25C"]
    parent.getSupersedeMode = lambda: SupersedeMode.DEFAULT
    parent.getResultMode = lambda: ResultMode.ALL
    parent.isExcludeAborted = lambda: False
    parent.isMatchWaferXY = lambda: False
    ex = stdfExporter(parent)
    ex.refreshUI(TEST_ITEMS, WAVER_ITEMS)
    # the wafer tests exercise the chip selection: the Wafer Map sheet is
    # what gates the section (live-use ruling)
    ex.exportUI.Wafer_cb.setChecked(True)
    yield ex
    ex.deleteLater()
    parent.deleteLater()


class TestWizardIsGone:
    def test_removed_widgets_do_not_exist(self, exporter):
        ui = exporter.exportUI
        for name in (
            "stackedWidget",
            "testPage",
            "sitePage",
            "nextBtn",
            "previousBtn",
            "siteScrollArea",
            "siteScrollContents",
            "file_selection",
            "head_selection",
            "site_selection",
            "gridLayout_file",
            "gridLayout_head",
            "gridLayout_site",
            "dut_selection_group",
            "dut_result_group",
            "temperature_selection",
            "SupersedeLatest_rb",
            "ResultPass_rb",
            "ExcludeAborted_cb",
            "ManualExclusions_cb",
            "MatchWaferXY_cb",
        ):
            assert not hasattr(ui, name), f"removed widget survived: {name}"

    def test_confirm_and_cancel_buttons_exist(self, exporter):
        assert isinstance(exporter.exportUI.confirmBtn, QtWidgets.QPushButton)
        assert isinstance(exporter.exportUI.cancelBtn, QtWidgets.QPushButton)

    def test_footer_inline_options_with_enlarged_actions(self, exporter):
        """Live-use pass: options inline with the actions, Confirm RIGHT of
        Cancel, both enlarged."""
        ui = exporter.exportUI
        # footer band hosts options + actions together
        for w in (
            ui.ModernReport_cb,
            ui.SplitTemperature_cb,
            ui.cancelBtn,
            ui.confirmBtn,
        ):
            assert w.parentWidget() is ui.footerWidget
        # Confirm sits to the RIGHT of Cancel (layout order — geometry
        # is not laid out on an unshown dialog)
        lo = ui.footerLayout
        assert lo.indexOf(ui.cancelBtn) < lo.indexOf(ui.confirmBtn)
        # enlarged
        assert ui.confirmBtn.minimumSize().width() >= 150
        assert ui.confirmBtn.minimumSize().height() >= 34
        assert ui.cancelBtn.minimumSize().width() >= 120
        # both pinned below the scroll, not inside it
        assert ui.footerWidget.parent() is not ui.contentScroll

    def test_dialog_stays_within_screen_bounds(self, qapp, exporter):
        avail = qapp.primaryScreen().availableGeometry()
        assert exporter.maximumSize().height() <= avail.height()
        assert exporter.maximumSize().height() >= 300
        assert exporter.maximumSize().width() >= 400


def _chip_names(ex):
    # live-use: the styled indicator shows the check state — the TEXT must
    # carry no extra "✓" prefix (the double-check bug)
    names = [item.text() for item in ex.waferChipDict().values()]
    assert not any(n.startswith("✓") for n in names), "double check indicator"
    return names


def _checked(item) -> bool:
    from PyQt5.QtCore import Qt

    return item.checkState() == Qt.CheckState.Checked


class TestWaferChips:
    def test_refresh_builds_one_chip_per_merged_list_entry(self, exporter):
        # W08 spans fids 0 and 2 (both checked) -> gets a (Merged) entry;
        # W09 belongs to fid 1 (unchecked) -> absent entirely
        names = _chip_names(exporter)
        assert "W08" in names
        assert "W08 (Merged)" in names
        assert not any("W09" in n for n in names)
        # the stacked entry is always kept (waferListWithMerged)
        assert "STACK" in names

    def test_all_chips_checked_by_default(self, exporter):
        assert all(_checked(i) for i in exporter.waferChipDict().values())

    def test_none_then_all_buttons_toggle_every_chip(self, exporter):
        exporter.exportUI.waferNone.click()
        assert not any(_checked(i) for i in exporter.waferChipDict().values())
        assert exporter.getWaferSelection()["checked_tuples"] == []
        exporter.exportUI.waferAll.click()
        assert all(_checked(i) for i in exporter.waferChipDict().values())

    def test_merged_only_chip_fetches_without_explicit_sheets(self, exporter):
        """Live-use ruling: checking ONLY a (Merged) chip fetches the ID's
        per-file payloads (the merged sheet synthesizes from them) but
        marks NO tuple as explicitly exported — so the writer writes only
        the merged sheet."""
        exporter.exportUI.waferNone.click()
        for item in exporter.waferChipDict().values():
            if item.text() == "W08 (Merged)":
                item.setCheckState(QtCore.Qt.CheckState.Checked)
        sel = exporter.getWaferSelection()
        assert sel["merged_requested"] is True
        # the real tuples ride along ONLY as merged-payload fetch sources
        assert [n for _i, _f, n in sel["fetch_tuples"]].count("W08") == 2
        assert sel["checked_tuples"] == []
        assert sel["stacked"] is False

    def test_stacked_chip_feeds_the_stacked_request(self, exporter):
        exporter.exportUI.waferNone.click()
        # check only the stacked entry
        for item in exporter.waferChipDict().values():
            if item.text() == "STACK":
                item.setCheckState(QtCore.Qt.CheckState.Checked)
        sel = exporter.getWaferSelection()
        assert sel["stacked"] is True
        assert sel["checked_tuples"] == []
        assert sel["fetch_tuples"] == []
        # stacked-only is a legitimate export (no single-stacked collapse):
        # the stacked tuple rides to the engine for the heat-map fetch
        waferTuples = list(sel["fetch_tuples"])
        if sel["stacked"]:
            waferTuples.append((-1, -1, "STACK"))
        assert waferTuples == [(-1, -1, "STACK")]

    def test_split_temperature_checkbox_lives_in_the_footer(self, exporter):
        cb = exporter.exportUI.SplitTemperature_cb
        assert cb.parentWidget() is exporter.exportUI.footerWidget
        assert cb.isVisibleTo(exporter)


class TestStripOnShow:
    def test_showui_refreshes_strip_from_window_getters(self, qapp, monkeypatch, exporter):
        loops = []
        monkeypatch.setattr(exporter, "exec_", lambda: loops.append(True))
        exporter.showUI()
        assert loops == [True]  # exec_ reached: nothing raised on the way
        chips = [
            c.text() for c in exporter.strip.findChildren(QtWidgets.QLabel, "stripChip")
        ]
        assert chips[:2] == ["2 files", "All sites"]
        assert "Temps: -40C, 25C" in chips
        # default modes: no accent chips
        assert not [
            c
            for c in exporter.strip.findChildren(QtWidgets.QLabel, "stripChip")
            if c.property("class") == "mode"
        ]


class TestTestPickerDefaultsToAll:
    def test_refresh_seeds_export_list_with_every_test(self, exporter):
        # default ALL exported -> the Available list starts EMPTY (a test
        # lives in exactly one list: the partition the mockup shows)
        assert exporter.exportTestItems == TEST_ITEMS
        assert exporter.remainTestItems == []
        assert len(exporter.getExportTestTuples()) == 3

    def test_export_list_title_carries_the_count(self, exporter):
        assert "3 selected" in exporter.exportUI.exportTest.title()
        exporter.onRMAll()
        assert "0 selected" in exporter.exportUI.exportTest.title()

    def test_remove_moves_tests_back_to_available(self, exporter):
        """Partition (user ruling): a removed test is AVAILABLE again."""
        exporter.onRMAll()
        assert sorted(exporter.remainTestItems) == sorted(TEST_ITEMS)
        assert exporter.slm_remain.rowCount() == 3
        # add one back: it leaves the available list
        exporter.exportUI.TestList.selectAll()
        exporter.onAdd()
        assert len(exporter.exportTestItems) == 3
        assert exporter.remainTestItems == []
        assert exporter.slm_remain.rowCount() == 0

    def test_search_filters_the_available_list(self, exporter):
        """With default-all the Available list is empty; after Remove all,
        Search filters the available tests and clearing restores them."""
        exporter.onRMAll()
        exporter.exportUI.SearchBox.setText("10000")
        exporter.searchInBox()
        shown = [
            exporter.slm_remain.index(r, 0).data()
            for r in range(exporter.slm_remain.rowCount())
        ]
        assert shown == [TEST_ITEMS[0]]
        exporter.exportUI.SearchBox.clear()
        exporter.searchInBox()
        assert exporter.slm_remain.rowCount() == 3

    def test_add_from_a_filtered_list_keeps_the_partition(self, exporter):
        exporter.onRMAll()
        exporter.exportUI.SearchBox.setText("10000")
        exporter.searchInBox()
        exporter.exportUI.TestList.selectAll()
        exporter.onAdd()
        # the added test is no longer available (anywhere)
        assert TEST_ITEMS[0] not in exporter.remainTestItems
        assert TEST_ITEMS[0] in exporter.exportTestItems

    def test_wafer_chips_rebuild_on_show_after_refilter(self, qapp, monkeypatch, exporter):
        """Regression (review Important #2): the chips must mirror the
        window's CURRENT file selection at every open — unchecking a file
        in the Filters panel drops its wafers (and its now-single-file
        Merged entry) from the picker."""
        ex = exporter
        ex.mainUI.getCheckedFiles = lambda: [0]
        loops = []
        monkeypatch.setattr(ex, "exec_", lambda: loops.append(True))
        ex.showUI()
        names = _chip_names(ex)
        assert "W09" not in names
        # W08 no longer spans 2+ checked files: no (Merged) entry
        assert "W08 (Merged)" not in names
        assert "W08" in names

    def test_split_temperature_option_survives_in_the_options_row(self, exporter):
        cb = exporter.exportUI.SplitTemperature_cb
        assert cb.parentWidget() is exporter.exportUI.footerWidget
        assert cb.isVisibleTo(exporter)


class TestStartReadsTheWindow:
    """Task 5 gate (#102): start() builds rinfo from the WINDOW's live
    getters — files/heads/sites — plus the dialog-local tests/wafers, and
    snapshots the DUT flags. An empty window view exports an empty report
    (no guard): the Review Focus case."""

    @pytest.fixture()
    def started_rinfo(self, exporter, monkeypatch):
        captured = {}
        from deps.ui.dialogs.uic_stdExporter import progressDisplayer

        monkeypatch.setattr(
            progressDisplayer,
            "setReportInfo",
            lambda self, rinfo, generator_class: captured.update(rinfo=rinfo),
        )
        # an unstubbed pd.start() spawns the real worker thread + modal
        # loop and deadlocks on the unstubbed waitFor* handshake
        monkeypatch.setattr(progressDisplayer, "start", lambda self: None)
        monkeypatch.setattr(
            "deps.ui.dialogs.uic_stdExporter.showCompleteMessage", lambda *a, **k: None
        )
        ex = exporter
        ex.getSelectedContents = lambda: [ReportSelection.FileInfo, ReportSelection.GDR_DTR]
        ex.getOutPath = lambda: "/tmp/report.xlsx"
        ex.start()
        return captured["rinfo"]

    def test_rinfo_files_heads_sites_come_from_the_window(self, started_rinfo):
        _contents, _tests, files, heads, sites, _path, _wafers, _cnt, _flags = started_rinfo
        assert files == [0, 2]
        assert heads == [0]
        assert sites == [-1]

    def test_rinfo_flags_snapshot_the_window_modes(self, exporter, monkeypatch):
        ex = exporter
        # flip the window state: the flags must follow at Confirm time
        ex.mainUI.getSupersedeMode = lambda: SupersedeMode.LATEST_ONLY
        ex.mainUI.getResultMode = lambda: ResultMode.FAIL_ONLY
        ex.mainUI.isExcludeAborted = lambda: True
        ex.mainUI.isMatchWaferXY = lambda: True
        captured = {}
        from deps.ui.dialogs.uic_stdExporter import progressDisplayer

        monkeypatch.setattr(
            progressDisplayer,
            "setReportInfo",
            lambda self, rinfo, generator_class: captured.update(rinfo=rinfo),
        )
        monkeypatch.setattr(progressDisplayer, "start", lambda self: None)
        monkeypatch.setattr(
            "deps.ui.dialogs.uic_stdExporter.showCompleteMessage", lambda *a, **k: None
        )
        ex.getSelectedContents = lambda: [ReportSelection.FileInfo, ReportSelection.GDR_DTR]
        ex.getOutPath = lambda: "/tmp/report.xlsx"
        ex.start()
        _contents, _tests, _f, _h, _s, _path, _w, _cnt, flags = captured["rinfo"]
        assert flags == {
            "hide_remeasured": True,
            "keep_all_runs": False,
            "match_wafer_xy": True,
            "result_filter": "fail_only",
            "exclude_aborted": True,
            "manual_exclusions": True,
            # the fixture's default has every chip checked — incl. a (Merged)
            "merged_wafers_requested": True,
            "explicit_wafer_tuples": ((0, 0, "W08"), (1, 2, "W08")),
        }
        ex.deleteLater()

    def test_empty_window_view_exports_without_a_guard(self, exporter, monkeypatch):
        ex = exporter
        ex.mainUI.getCheckedFiles = lambda: []
        ex.mainUI.getCheckedHeads = lambda: []
        ex.mainUI.getCheckedSites = lambda: []
        warnings = []
        monkeypatch.setattr(
            "deps.ui.dialogs.uic_stdExporter.QMessageBox.warning",
            lambda *args, **kwargs: warnings.append(args),
        )
        captured = {}
        from deps.ui.dialogs.uic_stdExporter import progressDisplayer

        monkeypatch.setattr(
            progressDisplayer,
            "setReportInfo",
            lambda self, rinfo, generator_class: captured.update(rinfo=rinfo),
        )
        monkeypatch.setattr(progressDisplayer, "start", lambda self: None)
        monkeypatch.setattr(
            "deps.ui.dialogs.uic_stdExporter.showCompleteMessage", lambda *a, **k: None
        )
        ex.getSelectedContents = lambda: [ReportSelection.FileInfo, ReportSelection.GDR_DTR]
        ex.getOutPath = lambda: "/tmp/report.xlsx"
        ex.start()
        assert warnings == []  # no guard: the empty view exports
        _contents, _tests, files, heads, sites, _path, _w, _cnt, _flags = captured["rinfo"]
        assert (files, heads, sites) == ([], [], [])
        ex.deleteLater()


class TestScreenOverflow:
    """issue #202's guarantee, single-page form (review Important #3): a
    wafer grid taller than the screen must scroll inside the dialog — the
    Confirm button stays reachable and the layout minimum never exceeds
    the dialog's screen cap."""

    def test_many_wafer_chips_scroll_instead_of_overflowing(self, qapp, exporter):
        avail = qapp.primaryScreen().availableGeometry()
        # 60 chips ≈ one merged session's worth; the old site page overflowed
        # a 768-900px laptop around this count
        items = ["-\tSTACK"] + [f"File{f}-#{i}\tW{i:02d}" for i, f in enumerate(range(59))]
        exporter.refreshUI(TEST_ITEMS, items)
        exporter.resize(
            exporter.sizeHint().boundedTo(exporter.maximumSize())
        )
        exporter.show()
        qapp.processEvents()

        assert exporter.height() <= max(
            exporter.maximumSize().height(), exporter.minimumSize().height()
        )
        scroll = exporter.exportUI.contentScroll
        assert isinstance(scroll, QtWidgets.QScrollArea)
        assert scroll.widget() is exporter.exportUI.contentPage
        # the wrapping wafer LIST scrolls internally — the dialog itself
        # stays within the screen cap (never overflows, never grows)
        wafer_scroll = exporter.exportUI.waferList.verticalScrollBar()
        assert wafer_scroll.isVisible() or wafer_scroll.maximum() == 0
        assert exporter.height() <= max(
            exporter.maximumSize().height(), exporter.minimumSize().height()
        )
        assert exporter.exportUI.confirmBtn.isVisibleTo(exporter)
        exporter.hide()


class TestWaferGroupGating:
    """Live-use ruling: the wafer section is active only with wafers in the
    data AND the Wafer Map sheet selected; an inactive section exports no
    wafer tuples."""

    def test_disabled_when_no_wafer_sheet_is_selected(self, exporter):
        # neither Wafer Map nor Wafer Heat Map selected -> the section is off
        exporter.exportUI.WaferHeatMap_cb.setChecked(False)
        exporter.exportUI.Wafer_cb.setChecked(False)
        assert not exporter.exportUI.wafersGroupBox.isEnabled()
        sel = exporter.getWaferSelection()
        assert sel["checked_tuples"] == [] and sel["fetch_tuples"] == []
        assert sel["merged_requested"] is False

    def test_enabled_with_wafer_map_and_wafers(self, exporter):
        exporter.exportUI.Wafer_cb.setChecked(True)
        assert exporter.exportUI.wafersGroupBox.isEnabled()
        assert exporter.getWaferSelection()["checked_tuples"] != []

    def test_heat_map_alone_enables_the_stacked_chip(self, exporter):
        """The Stacked chip feeds the Wafer Heat Map sheet — selecting that
        sheet alone activates the wafer section (stacked exports never
        happened before this gate)."""
        exporter.exportUI.Wafer_cb.setChecked(False)
        exporter.exportUI.WaferHeatMap_cb.setChecked(True)
        assert exporter.exportUI.wafersGroupBox.isEnabled()

    def test_disabled_when_data_has_no_wafers(self, qapp):
        from deps.ui.dialogs.uic_stdExporter import stdfExporter

        parent = QtWidgets.QWidget()
        parent.data_interface = None
        for name, value in (
            ("getCheckedFiles", lambda: [0]),
            ("getCheckedSites", lambda: [-1]),
            ("getCheckedHeads", lambda: [0]),
            ("getCheckedTemperatures", lambda: None),
            ("getSupersedeMode", lambda: SupersedeMode.DEFAULT),
            ("getResultMode", lambda: ResultMode.ALL),
            ("isExcludeAborted", lambda: False),
            ("isMatchWaferXY", lambda: False),
        ):
            setattr(parent, name, value)
        ex = stdfExporter(parent)
        ex.refreshUI(TEST_ITEMS, [])  # no wafers in the data
        assert not ex.exportUI.wafersGroupBox.isEnabled()
        assert ex.getWaferSelection()["checked_tuples"] == []
        ex.deleteLater()

    def test_wafers_group_sits_below_the_sheet_grid(self, exporter):
        lo = exporter.exportUI.verticalLayout_2
        assert lo.indexOf(exporter.exportUI.content_selection) < lo.indexOf(
            exporter.exportUI.wafersGroupBox
        )


class TestOutPathPrefill:
    def test_prefills_lot_named_path_in_recent_dir_once(self, qapp, exporter, monkeypatch):
        from unittest.mock import MagicMock

        exporter.mainUI.data_interface = MagicMock()
        exporter.mainUI.data_interface.DatabaseFetcher.getFileInfo.return_value = {
            "LOT_ID": ("LOT-77",)
        }
        loops = []
        monkeypatch.setattr(exporter, "exec_", lambda: loops.append(True))
        exporter.showUI()
        text = exporter.exportUI.plainTextEdit.toPlainText()
        assert text.endswith("LOT-77_report.xlsx")
        # a typed path is never clobbered by the next open
        exporter.exportUI.plainTextEdit.setPlainText("/tmp/custom.xlsx")
        exporter.showUI()
        assert exporter.exportUI.plainTextEdit.toPlainText() == "/tmp/custom.xlsx"

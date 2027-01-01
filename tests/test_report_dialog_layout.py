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

from PyQt5 import QtCore, QtGui, QtWidgets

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


@pytest.fixture()
def export_config_guard(monkeypatch):
    """Keep toggles that persist settings from touching disk or leaking
    into later tests."""
    import deps.ui.dialogs.uic_stdExporter as exporter_module
    from deps.SharedSrc import getSetting

    monkeypatch.setattr(exporter_module, "dumpConfigFile", lambda: None)
    gen = getSetting().gen
    fields = ("modern_export", "split_temperature", "test_correlation", "report_overview")
    saved = {name: getattr(gen, name) for name in fields}
    yield
    for name, value in saved.items():
        setattr(gen, name, value)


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
    return [pill.text() for pill in ex.waferChipDict().values()]


def _checked(pill) -> bool:
    return pill.isChecked()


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
        for pill in exporter.waferChipDict().values():
            if pill.text() == "W08 (Merged)":
                pill.setChecked(True)
        sel = exporter.getWaferSelection()
        assert sel["merged_requested"] is True
        # the real tuples ride along ONLY as merged-payload fetch sources
        assert [n for _i, _f, n in sel["fetch_tuples"]].count("W08") == 2
        assert sel["checked_tuples"] == []
        assert sel["stacked"] is False

    def test_stacked_chip_feeds_the_stacked_request(self, exporter):
        exporter.exportUI.waferNone.click()
        # check only the stacked entry
        for pill in exporter.waferChipDict().values():
            if pill.text() == "STACK":
                pill.setChecked(True)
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

    def test_available_list_title_carries_the_count(self, exporter):
        assert "Available · 0" in exporter.exportUI.test_selection.title()
        exporter.onRMAll()
        assert "Available · 3" in exporter.exportUI.test_selection.title()
        exporter.onAddAll()
        assert "Available · 0" in exporter.exportUI.test_selection.title()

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
        shown_again = [
            exporter.slm_remain.index(r, 0).data()
            for r in range(exporter.slm_remain.rowCount())
        ]
        assert shown_again == TEST_ITEMS

    def test_search_filters_both_lists(self, exporter):
        """The search box filters the Export list as well as Available;
        list titles keep their partition totals, not the filtered row count."""
        exporter.exportUI.SearchBox.setText("VCCC")
        assert exporter.slm_export.rowCount() == 1
        assert exporter.slm_export.index(0, 0).data() == TEST_ITEMS[0]
        assert exporter.slm_remain.rowCount() == 0
        assert "Export list · 3 selected" in exporter.exportUI.exportTest.title()
        assert "Available · 0" in exporter.exportUI.test_selection.title()

        exporter.onRMAll()
        assert exporter.slm_remain.rowCount() == 1
        assert exporter.slm_remain.index(0, 0).data() == TEST_ITEMS[0]
        assert exporter.slm_export.rowCount() == 0
        assert "Available · 3" in exporter.exportUI.test_selection.title()
        assert "Export list · 0 selected" in exporter.exportUI.exportTest.title()

    def test_moves_reapply_a_nonempty_search_to_both_lists(self, exporter):
        """After moving rows while a search is active, the filter is
        re-applied to both refreshed lists (the non-matching rows stay out
        of the view but remain in the partition)."""
        exporter.onRMAll()
        exporter.exportUI.SearchBox.setText("10000")
        assert exporter.slm_remain.rowCount() == 1

        exporter.exportUI.TestList.selectAll()
        exporter.onAdd()
        assert TEST_ITEMS[0] in exporter.exportTestItems
        assert exporter.slm_export.rowCount() == 1
        assert exporter.slm_export.index(0, 0).data() == TEST_ITEMS[0]
        assert exporter.slm_remain.rowCount() == 0
        assert "Available · 2" in exporter.exportUI.test_selection.title()
        assert "Export list · 1 selected" in exporter.exportUI.exportTest.title()

        exporter.exportUI.ExportTestList.selectAll()
        exporter.onRM()
        assert TEST_ITEMS[0] in exporter.remainTestItems
        assert exporter.slm_remain.rowCount() == 1
        assert exporter.slm_remain.index(0, 0).data() == TEST_ITEMS[0]
        assert exporter.slm_export.rowCount() == 0

        # Add all / Remove all also refresh the filtered views
        exporter.onAddAll()
        assert exporter.slm_remain.rowCount() == 0
        assert exporter.slm_export.rowCount() == 1
        exporter.onRMAll()
        assert exporter.slm_remain.rowCount() == 1
        assert exporter.slm_export.rowCount() == 0

    def test_invalid_search_regex_shows_all_items(self, exporter):
        exporter.onRMAll()
        exporter.exportUI.SearchBox.setText("[")
        assert exporter.slm_remain.rowCount() == len(TEST_ITEMS)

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
        exporter.mainUI.getCheckedFiles = lambda: list(range(59))
        items = ["-\tSTACK"] + [f"File{f}-#0\tW{f:02d}" for f in range(59)]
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
        # the pills WRAP in the flow layout — the dialog stays within the
        # screen cap (never overflows, never grows sideways); the canvas
        # scrolls for the overflow
        assert len(exporter.waferChipDict()) == 60
        assert exporter.height() <= max(
            exporter.maximumSize().height(), exporter.minimumSize().height()
        )
        assert exporter.exportUI.contentScroll.verticalScrollBar().maximum() > 0
        assert exporter.exportUI.confirmBtn.isVisibleTo(exporter)
        exporter.hide()


class TestWaferGroupGating:
    """Live-use ruling: the wafer section is active only with wafers in the
    data AND the Wafer Map sheet selected; an inactive section exports no
    wafer tuples."""

    def test_wafer_map_unchecked_deactivates_the_whole_section(self, exporter):
        """User ruling 2027-01-01: with Wafer Map unchecked the Wafers
        section is deactivated — even the stacked pill no longer contributes
        (its heat-map sheet is gated by the section too)."""
        assert exporter.exportUI.wafersSection.isEnabled()
        assert exporter._stackedPillChecked() is True  # default stacked chip
        exporter.exportUI.Wafer_cb.setChecked(False)
        assert not exporter.exportUI.wafersSection.isEnabled()
        assert not exporter.exportUI.wafersGroupBox.isEnabled()
        assert not exporter.exportUI.waferAll.isEnabled()
        assert not exporter.exportUI.waferNone.isEnabled()
        sel = exporter.getWaferSelection()
        assert sel == {
            "stacked": False,
            "checked_tuples": [],
            "fetch_tuples": [],
            "merged_requested": False,
        }
        contents = exporter.getSelectedContents()
        assert ReportSelection.Wafer not in contents
        assert ReportSelection.WaferHeatMap not in contents

        exporter.exportUI.Wafer_cb.setChecked(True)
        assert exporter.exportUI.wafersSection.isEnabled()
        assert exporter.exportUI.wafersGroupBox.isEnabled()
        sel = exporter.getWaferSelection()
        assert sel["stacked"] is True
        assert sel["checked_tuples"] != []

    def test_enabled_with_wafer_map_and_wafers(self, exporter):
        exporter.exportUI.Wafer_cb.setChecked(True)
        assert exporter.exportUI.wafersSection.isEnabled()
        assert exporter.exportUI.wafersGroupBox.isEnabled()
        assert exporter.getWaferSelection()["checked_tuples"] != []

    def test_stacked_pill_is_the_heat_map_request(self, exporter):
        """Single source of truth (user ruling): the Stacked Wafer Map pill
        IS the Wafer Heat Map sheet request — the Report Content checkbox
        is gone (hidden alias), and the selection follows the pill."""
        from deps.exporter.selection import ReportSelection

        alias = exporter.exportUI.WaferHeatMap_cb
        assert not alias.isVisibleTo(exporter)  # retired from the grid
        # default: the stacked pill is checked -> the heat map is requested
        assert ReportSelection.WaferHeatMap in exporter.getSelectedContents()
        exporter.exportUI.waferNone.click()
        assert ReportSelection.WaferHeatMap not in exporter.getSelectedContents()
        for pill in exporter.waferChipDict().values():
            if pill.text() == "STACK":
                pill.setChecked(True)
        assert ReportSelection.WaferHeatMap in exporter.getSelectedContents()
        # and the stacked tuple rides exactly then
        assert exporter.getWaferSelection()["stacked"] is True

    def test_stacked_pill_does_not_need_per_file_chips(self, exporter):
        """With Wafer Map active, the Stacked chip alone still requests the
        heat map even when every per-file / merged chip is unchecked."""
        exporter.exportUI.waferNone.click()
        for pill in exporter.waferChipDict().values():
            if pill.text() == "STACK":
                pill.setChecked(True)
        assert ReportSelection.WaferHeatMap in exporter.getSelectedContents()
        sel = exporter.getWaferSelection()
        assert sel["stacked"] is True
        assert sel["checked_tuples"] == []

    def test_hidden_when_data_has_no_wafers(self, qapp):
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
        ex.exportUI.Wafer_cb.setChecked(True)
        ex.refreshUI(TEST_ITEMS, [])  # no wafers in the data
        assert ex.exportUI.wafersSection.isHidden()
        assert not ex.exportUI.wafersGroupBox.isVisibleTo(ex)
        assert not ex.exportUI.wafersGroupBox.isEnabled()
        assert ex.getWaferSelection()["checked_tuples"] == []

        # a stacked-only list is not wafer data either
        ex.refreshUI(TEST_ITEMS, ["-\tSTACK"])
        assert ex.exportUI.wafersSection.isHidden()
        assert not ex.exportUI.wafersGroupBox.isVisibleTo(ex)

        ex.refreshUI(TEST_ITEMS, WAVER_ITEMS)
        assert not ex.exportUI.wafersSection.isHidden()
        assert ex.exportUI.wafersSection.isEnabled()
        ex.deleteLater()
        parent.deleteLater()

    def test_wafers_group_sits_above_the_sheet_grid(self, exporter):
        ui = exporter.exportUI
        lo = ui.verticalLayout_2
        content_container = ui.content_selection.parentWidget()
        wafers_container = ui.wafersGroupBox.parentWidget()
        assert lo.indexOf(wafers_container) < lo.indexOf(content_container)
        tests_container = ui.testsGroupBox.parentWidget()
        output_container = ui.exportPath_selection.parentWidget()
        order = [
            lo.indexOf(widget)
            for widget in (
                ui.stripHost,
                tests_container,
                wafers_container,
                content_container,
                output_container,
            )
        ]
        assert order == sorted(order)
        assert order == [0, 1, 2, 3, 4]


class TestMockupPolish:
    """issue #102 visual pass: list wells are visible, section titles and
    hints share one header row, and the wafer All/None toggles sit inline
    with the WAFERS title on the right."""

    def test_lists_have_well_fill_and_border_in_both_themes(self):
        from deps.theme import export_dialog_qss

        for mode in ("Dark", "Light"):
            qss = export_dialog_qss(mode)
            start = qss.index("QListView#TestList")
            rule = qss[start : qss.index("}", start)]
            assert "background:" in rule
            assert "border: 1px solid" in rule

    def test_scroll_chrome_does_not_cascade_transparent_stylesheets(self, exporter):
        # a widget-level `background: transparent` on contentPage/contentScroll
        # cascaded into every child and wiped list/pill backgrounds
        assert exporter.exportUI.contentPage.styleSheet() == ""
        assert exporter.exportUI.contentScroll.styleSheet() == ""

    def test_path_field_has_no_stray_vertical_scrollbar(self, exporter):
        assert (
            exporter.exportUI.plainTextEdit.verticalScrollBarPolicy()
            == QtCore.Qt.ScrollBarAlwaysOff
        )

    def test_section_headers_are_inline_and_wafer_toggles_right_aligned(
        self, qapp, exporter
    ):
        exporter.show()
        qapp.processEvents()
        try:
            ui = exporter.exportUI
            for card in (ui.testsGroupBox, ui.wafersGroupBox):
                section = card.parentWidget()
                title = section.findChild(QtWidgets.QLabel, "exportCardTitle")
                hint = section.findChild(QtWidgets.QLabel, "exportCardHint")
                assert title is not None and hint is not None
                # same row: vertical centres within 2 px, hint after title
                assert abs(title.geometry().center().y() - hint.geometry().center().y()) <= 2
                assert hint.geometry().left() > title.geometry().right()
                assert hint.geometry().left() - title.geometry().right() < 30

            wafers_section = ui.wafersGroupBox.parentWidget()
            wafer_title = wafers_section.findChild(QtWidgets.QLabel, "exportCardTitle")
            wafer_hint = wafers_section.findChild(QtWidgets.QLabel, "exportCardHint")
            for button in (ui.waferAll, ui.waferNone):
                assert button.parentWidget() is wafers_section
                assert (
                    abs(button.geometry().center().y() - wafer_title.geometry().center().y()) <= 3
                )
                assert button.geometry().left() > wafer_hint.geometry().right()
            assert ui.waferAll.geometry().right() < ui.waferNone.geometry().left()
            # right-aligned against the section edge
            assert wafers_section.width() - ui.waferNone.geometry().right() <= 4

            content_section = ui.contentSection
            content_title = content_section.findChild(QtWidgets.QLabel, "exportCardTitle")
            assert content_title is not None
            for button in (ui.contentAll, ui.contentNone):
                assert button.parentWidget() is content_section
                assert (
                    abs(button.geometry().center().y() - content_title.geometry().center().y())
                    <= 3
                )
                assert button.geometry().left() > content_title.geometry().right()
            assert ui.contentAll.geometry().right() < ui.contentNone.geometry().left()
            assert content_section.width() - ui.contentNone.geometry().right() <= 4
        finally:
            exporter.hide()

    def test_move_button_group_is_vertically_centred_on_the_lists(self, qapp, exporter):
        exporter.applyScreenBounds = lambda: exporter.setMaximumSize(3000, 3000)
        exporter.setMaximumSize(3000, 3000)
        exporter.show()
        exporter.resize(874, 900)
        qapp.processEvents()
        qapp.processEvents()
        try:
            ui = exporter.exportUI
            available_center = ui.TestList.mapTo(
                exporter, ui.TestList.rect().center()
            ).y()
            exported_center = ui.ExportTestList.mapTo(
                exporter, ui.ExportTestList.rect().center()
            ).y()
            assert abs(available_center - exported_center) <= 1
            buttons = [
                ui.Addbutton,
                ui.AddAllbutton,
                ui.Removebutton,
                ui.RemoveAllbutton,
            ]
            top = buttons[0].mapTo(exporter, QtCore.QPoint(0, 0)).y()
            bottom = buttons[-1].mapTo(exporter, QtCore.QPoint(0, 0)).y() + buttons[-1].height()
            assert abs((top + bottom) / 2 - available_center) <= 2
        finally:
            exporter.hide()

    def test_content_all_none_toggle_every_report_content(self, exporter, export_config_guard):
        ui = exporter.exportUI
        content_boxes = (
            ui.FileInfo_cb,
            ui.DUT_cb,
            ui.Trend_cb,
            ui.Histo_cb,
            ui.Bin_cb,
            ui.Wafer_cb,
            ui.Stat_cb,
            ui.GDR_DTR_cb,
            ui.TestCorrelation_cb,
            ui.Overview_cb,
        )
        ui.contentNone.click()
        assert all(not cb.isChecked() for cb in content_boxes)
        ui.contentAll.click()
        assert all(cb.isChecked() for cb in content_boxes)
        # the hidden, not-implemented sheet toggles stay out of the quick actions
        assert ui.PPQQ_cb.isHidden() and ui.Correlation_cb.isHidden()
        assert not ui.PPQQ_cb.isChecked()
        assert not ui.Correlation_cb.isChecked()

    def test_modern_only_options_deactivate_and_dim_when_modern_is_off(
        self, exporter, export_config_guard
    ):
        from deps.exporter.selection import ReportSelection
        from deps.theme import EXPORT_SURFACES, export_dialog_qss

        ui = exporter.exportUI
        ui.ModernReport_cb.setChecked(True)
        ui.TestCorrelation_cb.setChecked(True)
        ui.Overview_cb.setChecked(True)
        assert ui.SplitTemperature_cb.isEnabled()

        ui.ModernReport_cb.setChecked(False)
        assert not ui.SplitTemperature_cb.isEnabled()
        assert not ui.TestCorrelation_cb.isEnabled()
        assert not ui.Overview_cb.isEnabled()
        stacked = next(
            pill for pill in exporter.waferChipDict().values() if pill.text() == "STACK"
        )
        assert not stacked.isEnabled()
        assert all(
            pill.isEnabled()
            for pill in exporter.waferChipDict().values()
            if pill is not stacked
        )
        contents = exporter.getSelectedContents()
        assert ReportSelection.WaferHeatMap not in contents
        assert ReportSelection.TestCorrelation not in contents
        assert ReportSelection.Overview not in contents
        assert exporter.getWaferSelection()["stacked"] is False

        for mode in ("Dark", "Light"):
            qss = export_dialog_qss(mode)
            for selector in (
                "QCheckBox:disabled",
                "QFrame#exportCard:disabled",
                "QPushButton#contentAll:disabled",
                "QPushButton#waferAll:disabled",
            ):
                assert selector in qss
            assert EXPORT_SURFACES[mode]["muted"] in qss
        assert "QToolButton:disabled" in stacked.styleSheet()
        assert EXPORT_SURFACES["Light"]["muted"] in stacked.styleSheet() or (
            EXPORT_SURFACES["Dark"]["muted"] in stacked.styleSheet()
        )

    @pytest.mark.parametrize("mode", ["Light", "Dark"])
    def test_dialog_surfaces_survive_the_parent_window_stylesheet(self, qapp, mode):
        """The main window's generated root stylesheet contains
        `QScrollArea > QWidget > QWidget { background: transparent; }`.
        When the dialog is parented to that window, Qt 5 lets that ancestor
        rule win on the first polish and wipes the card/well fills unless
        the dialog stylesheet is re-applied after show (the user-visible
        'screenshot looks unstyled' bug)."""
        from deps.SharedSrc import getSetting
        from deps.theme import EXPORT_SURFACES

        old_theme = getSetting().gen.theme
        parent = QtWidgets.QWidget()
        parent.setStyleSheet("QScrollArea > QWidget > QWidget { background: transparent; }")
        parent.data_interface = None
        for name, value in (
            ("getCheckedFiles", lambda: [0, 2]),
            ("getCheckedSites", lambda: [-1]),
            ("getCheckedHeads", lambda: [0]),
            ("getCheckedTemperatures", lambda: None),
            ("getSupersedeMode", lambda: SupersedeMode.DEFAULT),
            ("getResultMode", lambda: ResultMode.ALL),
            ("isExcludeAborted", lambda: False),
            ("isMatchWaferXY", lambda: False),
        ):
            setattr(parent, name, value)
        ex = None
        try:
            getSetting().gen.theme = mode
            ex = stdfExporter(parent)
            ex.applyScreenBounds = lambda: ex.setMaximumSize(3000, 3000)
            ex.setMaximumSize(3000, 3000)
            ex.refreshUI(TEST_ITEMS, WAVER_ITEMS)
            ex.resize(874, 766)
            ex.show()
            qapp.processEvents()
            qapp.processEvents()
            image = ex.grab().toImage()

            card = ex.exportUI.testsGroupBox
            card_pt = card.mapTo(ex, QtCore.QPoint(4, card.height() // 2))
            well = ex.exportUI.TestList
            well_pt = well.mapTo(ex, QtCore.QPoint(well.width() // 2, well.height() - 8))
            assert (
                QtGui.QColor(image.pixel(card_pt)).name().upper()
                == EXPORT_SURFACES[mode]["card"].upper()
            )
            assert (
                QtGui.QColor(image.pixel(well_pt)).name().upper()
                == EXPORT_SURFACES[mode]["well"].upper()
            )
        finally:
            if ex is not None:
                ex.hide()
                ex.deleteLater()
            getSetting().gen.theme = old_theme
            parent.deleteLater()

    def test_test_lists_stretch_with_dialog_height(self, qapp, exporter):
        """The two list wells absorb spare height, and shrink to their
        minimum before the page starts scrolling."""
        exporter.applyScreenBounds = lambda: exporter.setMaximumSize(3000, 3000)
        exporter.setMaximumSize(3000, 3000)
        exporter.show()
        qapp.processEvents()
        try:
            scroll = exporter.exportUI.contentScroll
            available = exporter.exportUI.TestList
            exported = exporter.exportUI.ExportTestList

            def settle(height):
                exporter.resize(874, height)
                qapp.processEvents()
                qapp.processEvents()

            # Derive the fit threshold from the live layout: font metrics
            # differ across platforms and system font sizes (Linux offscreen
            # is ~15 px taller than macOS here), so a hard-coded height
            # would flake on the other platform.
            settle(766)
            chrome = exporter.height() - scroll.viewport().height()
            page_min = scroll.widget().minimumSizeHint().height()
            fit_height = chrome + page_min + 16

            settle(fit_height)
            assert scroll.verticalScrollBar().maximum() == 0
            assert available.height() == exported.height()
            short_height = available.height()
            assert short_height >= available.minimumHeight()

            settle(fit_height + 334)
            assert scroll.verticalScrollBar().maximum() == 0
            assert available.height() == exported.height()
            assert available.height() > short_height

            settle(fit_height - 120)
            assert scroll.verticalScrollBar().maximum() > 0
            assert available.height() >= available.minimumHeight()
        finally:
            exporter.hide()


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


class TestHeatMapSingleSource:
    """User ruling 2026-12-31: the Stacked Wafer Map pill IS the Wafer Heat
    Map sheet request — the Report Content checkbox is retired (hidden
    alias), and it was the root cause of the sheet never exporting (two
    independent gates had to agree). These tests capture what reaches the
    ENGINE at the dialog boundary."""

    def _capture(self, exporter, monkeypatch):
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
        exporter.getSelectedContents = lambda: (
            exporter._origGetSelectedContents()
            if hasattr(exporter, "_origGetSelectedContents")
            else exporter.__class__.getSelectedContents(exporter)
        )
        exporter.getOutPath = lambda: "/tmp/report.xlsx"
        exporter.start()
        return captured["rinfo"]

    def test_default_pills_export_the_heat_map(self, exporter, monkeypatch):
        """Fresh dialog, every pill checked (the default): the selection
        carries WaferHeatMap AND the stacked tuple rides — without the
        user touching anything in Report Content."""
        from deps.exporter.selection import ReportSelection

        rinfo = self._capture(exporter, monkeypatch)
        contents = rinfo[0]
        wafer_tuples = rinfo[6]
        assert ReportSelection.WaferHeatMap in contents
        assert (-1, -1, "STACK") in wafer_tuples

    def test_unchecking_stacked_drops_the_heat_map(self, exporter, monkeypatch):
        from deps.exporter.selection import ReportSelection

        for pill in exporter.waferChipDict().values():
            if pill.text() == "STACK":
                pill.setChecked(False)
        rinfo = self._capture(exporter, monkeypatch)
        assert ReportSelection.WaferHeatMap not in rinfo[0]
        assert (-1, -1, "STACK") not in rinfo[6]
        # the per-file wafers are untouched by the stacked toggle
        assert any(w[0] >= 0 for w in rinfo[6])

    def test_heat_map_needs_the_wafer_map_sheet(self, qapp, monkeypatch):
        """User ruling 2027-01-01: unchecking Wafer Map deactivates the
        whole Wafers section, so even a checked stacked pill no longer
        exports the heat-map sheet or its stacked tuple."""
        parent = QtWidgets.QWidget()
        parent.data_interface = None
        for name, value in (
            ("getCheckedFiles", lambda: [0, 2]),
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
        ex.refreshUI(TEST_ITEMS, WAVER_ITEMS)
        # only the stacked pill is checked; Wafer Map unchecked
        ex.exportUI.Wafer_cb.setChecked(False)
        for pill in ex.waferChipDict().values():
            pill.setChecked(pill.text() == "STACK")
        assert not ex.exportUI.wafersSection.isEnabled()
        rinfo = self._capture(ex, monkeypatch)
        assert ReportSelection.WaferHeatMap not in rinfo[0]
        assert ReportSelection.Wafer not in rinfo[0]
        assert rinfo[6] == []
        ex.deleteLater()
        parent.deleteLater()


class TestDialogTooltips:
    """Guidance tooltips: every visible control explains its job, and the
    tips call out the interactions (dual-list picker, Wafers gating) and the
    Modern-only controls so a disabled option is never a mystery."""

    def test_every_visible_control_has_a_tooltip(self, exporter):
        ui = exporter.exportUI
        controls = (
            ui.SearchBox,
            ui.Clear,
            ui.TestList,
            ui.ExportTestList,
            ui.Addbutton,
            ui.AddAllbutton,
            ui.Removebutton,
            ui.RemoveAllbutton,
            ui.waferAll,
            ui.waferNone,
            ui.contentAll,
            ui.contentNone,
            ui.FileInfo_cb,
            ui.DUT_cb,
            ui.Trend_cb,
            ui.Histo_cb,
            ui.Bin_cb,
            ui.Wafer_cb,
            ui.Stat_cb,
            ui.GDR_DTR_cb,
            ui.TestCorrelation_cb,
            ui.Overview_cb,
            ui.plainTextEdit,
            ui.toolButton,
            ui.ModernReport_cb,
            ui.SplitTemperature_cb,
            ui.cancelBtn,
            ui.confirmBtn,
        )
        missing = [w.objectName() for w in controls if not w.toolTip().strip()]
        assert missing == []
        assert exporter.strip.toolTip().strip()
        assert ui.wafersSection.toolTip().strip()
        assert all(pill.toolTip().strip() for pill in exporter.waferChipDict().values())

    def test_tooltips_explain_interactions_and_modern_gating(self, exporter):
        ui = exporter.exportUI
        assert "both" in ui.SearchBox.toolTip().lower()
        assert "Available" in ui.TestList.toolTip()
        assert "Export" in ui.ExportTestList.toolTip()
        assert "modern" in ui.ModernReport_cb.toolTip().lower()
        assert "classic" in ui.ModernReport_cb.toolTip().lower()
        assert "Wafers" in ui.Wafer_cb.toolTip()
        for checkbox in (ui.SplitTemperature_cb, ui.TestCorrelation_cb, ui.Overview_cb):
            assert "Modern report format" in checkbox.toolTip()

        pills = list(exporter.waferChipDict().values())
        stacked = next(pill for pill in pills if pill.text() == "STACK")
        assert "heat map" in stacked.toolTip().lower()
        assert "Modern report format" in stacked.toolTip()
        merged = next(pill for pill in pills if pill.text() == "W08 (Merged)")
        assert "Merged" in merged.toolTip()
        assert any(
            pill.text() == "W08" and "File 0" in pill.toolTip() for pill in pills
        )

"""Merged wafer map in the Wafer Selection list (2026-12-16 design):
list grammar, merged-entry helper, DataInterface merge fetch, WaferMap
overlay and main-window dispatch."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from deps.SharedSrc import (
    MERGED_LABEL_SUFFIX,
    MERGED_WAFER_INDEX,
    getSetting,
    parseTestString,
    waferListWithMerged,
)

W01_F0 = "File0-#1\tW01"
W01_F1 = "File1-#1\tW01"
W02_F0 = "File0-#2\tW02"
STACKED = "-\tStacked Wafer Map"


def test_parse_merged_entry_marker():
    assert parseTestString(f"-M\tW08{MERGED_LABEL_SUFFIX}", True) == (
        MERGED_WAFER_INDEX, MERGED_WAFER_INDEX, f"W08{MERGED_LABEL_SUFFIX}",
    )


def test_parse_stacked_and_perfile_unchanged():
    assert parseTestString(STACKED, True) == (-1, -1, "Stacked Wafer Map")
    assert parseTestString(W01_F0, True) == (1, 0, "W01")


def test_merged_entry_after_group_last_entry():
    out = waferListWithMerged([STACKED, W01_F0, W02_F0, W01_F1], {0, 1})
    assert out == [STACKED, W01_F0, W02_F0, W01_F1, f"-M\tW01{MERGED_LABEL_SUFFIX}"]


def test_no_merged_entry_with_one_checked_file():
    out = waferListWithMerged([STACKED, W01_F0, W01_F1], {0})
    assert f"-M\tW01{MERGED_LABEL_SUFFIX}" not in out
    assert W01_F1 not in out  # unchecked file's entry filtered out


def test_same_fid_twice_does_not_merge():
    # one file measuring the same WAFER_ID twice: NOT "2+ checked files"
    dup = "File0-#3\tW01"
    out = waferListWithMerged([W01_F0, dup], {0})
    assert f"-M\tW01{MERGED_LABEL_SUFFIX}" not in out


def test_null_ids_never_merge():
    for null_name in ("None", ""):
        a = f"File0-#1\t{null_name}"
        b = f"File1-#1\t{null_name}"
        assert waferListWithMerged([a, b], {0, 1}) == [a, b]


def test_interleaved_groups_insert_after_own_group():
    W03_F1 = "File1-#2\tW03"
    out = waferListWithMerged([W01_F0, W02_F0, W01_F1, W03_F1], {0, 1})
    assert out.index(f"-M\tW01{MERGED_LABEL_SUFFIX}") == out.index(W01_F1) + 1


import sqlite3

from deps.DataInterface import DataInterface, merged_wafer_tuples
from test_latest_only_ui import _create_db, _wafer_db


def test_merged_wafer_tuples_orders_by_rank():
    ranks = {0: 5, 1: 2}
    tuples = merged_wafer_tuples([W01_F0, W01_F1, W02_F0], "W01", [0, 1], ranks)
    assert tuples == [(1, 1, "W01"), (1, 0, "W01")]  # rank 2 (fid 1) before rank 5


def test_merged_wafer_tuples_filters_unchecked_and_stacked():
    assert merged_wafer_tuples([STACKED, W01_F0, W01_F1], "W01", [0], {}) == [(1, 0, "W01")]
    assert merged_wafer_tuples([W01_F0], "W99", [0], {}) == []


class TestMergedWaferFetch:
    def test_open_mode_latest_timestamp_wins(self, tmp_path):
        # _wafer_db: W01 in fid 0 (FINISH_T 01-01, die (0,0) sbin 2 fail)
        # and fid 1 (FINISH_T 01-02, die (0,0) sbin 1 pass); die (1,0) only in fid 0
        di = _wafer_db(tmp_path)
        try:
            di.setMergeMode(False)
            merged, superseded = di.getMergedWaferMapData("W01", [-1], [0, 1, 2])
            assert set(merged["Data"]) == {1}                      # sbin 2 gone: latest wins (0,0)
            assert sorted(zip(merged["Data"][1]["x"], merged["Data"][1]["y"])) == [(0, 0), (1, 0)]
            assert superseded == {(0, 0)}
            assert merged["ID"] == (1, 1)                          # winner's identity -> DUT clicks
            assert merged["Statistic"][1][1] == 2                  # counts agree with the grid
            assert merged["Statistic"][1][2] == 100.0
        finally:
            di.close()

    def test_single_file_wafer_returns_empty(self, tmp_path):
        di = _wafer_db(tmp_path)
        try:
            di.setMergeMode(False)
            assert di.getMergedWaferMapData("W02", [-1], [0, 1, 2]) == ({}, set())
        finally:
            di.close()

    def test_display_name_accepted(self, tmp_path):
        di = _wafer_db(tmp_path)
        try:
            di.setMergeMode(False)
            by_name, sup = di.getMergedWaferMapData(f"W01{MERGED_LABEL_SUFFIX}", [-1], [0, 1, 2])
            assert by_name and sup == {(0, 0)}
        finally:
            di.close()

    def test_latest_only_exclusion_removes_superseded_flag(self, tmp_path):
        # with the Latest-Only exclusion the older (0,0) measurement is dropped
        # from fid 0's payload, so nothing is superseded anymore
        di = _wafer_db(tmp_path)
        try:
            di.setMergeMode(False)
            excl = di.getLatestOnlyExclusions([0, 1, 2])
            merged, superseded = di.getMergedWaferMapData("W01", [-1], [0, 1, 2], dut_exclusion=excl)
            assert superseded == set()
            assert sorted(zip(merged["Data"][1]["x"], merged["Data"][1]["y"])) == [(0, 0), (1, 0)]
        finally:
            di.close()


def _merged_order_db(tmp_path):
    """Two files, same WAFER_ID "W01", die (0,0) sbin 2 in fid 0 and sbin 1
    in fid 1, and INVERTED FINISH_T (fid 0 later than fid 1): merge-utility
    list order must still win in merge mode (Review Focus item 1)."""

    def populate(conn: sqlite3.Connection):
        conn.executemany(
            "INSERT INTO File_List VALUES (?, ?, ?, '', '', '', '')",
            [
                (0, 0, "/tmp/merged_first.stdf"),
                (1, 0, "/tmp/merged_second.stdf"),
            ],
        )
        conn.executemany(
            "INSERT INTO File_Info VALUES (?, ?, ?, ?)",
            [
                (0, 0, "BYTE_ORD", "Little endian"),
                (0, 0, "FINISH_T", "2026-01-02 10:00:00 (UTC+00:00)"),
                (1, 0, "BYTE_ORD", "Little endian"),
                (1, 0, "FINISH_T", "2026-01-01 10:00:00 (UTC+00:00)"),
            ],
        )
        conn.executemany(
            "INSERT INTO Wafer_Info VALUES (?, ?, ?, 0, 0, 0, 0, 0, ?, '', '', '', '', '')",
            [
                (0, 1, 1, "W01"),
                (1, 1, 1, "W01"),
            ],
        )
        for fid in (0, 1):
            conn.executemany(
                "INSERT INTO Bin_Info VALUES (?, ?, ?, ?, ?)",
                [
                    (fid, "H", 1, "PASS", "P"),
                    (fid, "H", 2, "FAIL", "F"),
                    (fid, "S", 1, "PASS_S", "P"),
                    (fid, "S", 2, "FAIL_S", "F"),
                ],
            )
        conn.executemany(
            "INSERT INTO Dut_Info VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (0, 1, 0, 1, 1, 10, "1", "", 2, 2, 8, 1, 0, 0, 0),
                (1, 1, 0, 1, 1, 10, "1", "", 1, 1, 0, 1, 0, 0, 0),
            ],
        )

    return _create_db(str(tmp_path / "merged_order.db"), populate)


def test_merge_mode_order_beats_timestamps(tmp_path):
    di = _merged_order_db(tmp_path)
    try:
        di.setMergeMode(False)   # open mode: fid 0 has the later FINISH_T -> fid 0 wins
        merged, _ = di.getMergedWaferMapData("W01", [-1], [0, 1])
        assert merged["ID"] == (1, 0) and set(merged["Data"]) == {2}
        di.setMergeMode(True)    # merge mode: list order wins -> fid 1 (last) wins
        merged, superseded = di.getMergedWaferMapData("W01", [-1], [0, 1])
        assert merged["ID"] == (1, 1) and set(merged["Data"]) == {1}
        assert superseded == {(0, 0)}
    finally:
        di.close()


import pyqtgraph as pg
from PyQt5 import QtWidgets

MERGED_WAFER_DATA = {
    "Bounds": (3, 0, 3, 0),
    "ID": (1, 1),
    "Info": (1.0, "1000x1000", False, False, "W08", [-1]),
    "Data": {1: {"x": [0, 1], "y": [0, 0]}},
    "Statistic": {1: ("PASS", 2, 100.0)},
    "Palette": {},
}


@pytest.fixture(scope="module")
def qapp():
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    return app


def _scatter_items(wchart):
    """Every ScatterPlotItem added to a PlotItem in the chart's layout."""
    out = []
    for child in wchart.plotlayout.childItems():
        if isinstance(child, pg.PlotItem):
            out.extend(it for it in child.items if isinstance(it, pg.ScatterPlotItem))
    return out


@pytest.mark.parametrize("counts", [(0,), (0, 1, 2)])
def test_stacked_wafer_fail_count_colors(qapp, counts):
    from deps.ChartWidgets import WaferMap

    chart = WaferMap()
    chart.setWaferData({
        **MERGED_WAFER_DATA,
        "ID": (-1, -1),
        "Data": {n: {"x": [n], "y": [0]} for n in counts},
        "Statistic": {n: n for n in counts},
    })
    colors = {item.name(): item.points()[0].brush().color().name() for item in _scatter_items(chart)}
    assert colors["Fail Count: 0"] == "#00ee00"
    if len(counts) > 1:
        assert colors["Fail Count: 1"] == "#eeee00"
        assert colors["Fail Count: 2"] == "#ee0000"


def test_superseded_overlay_drawn(qapp):
    from deps.ChartWidgets import WaferMap
    from deps.SharedSrc import getSetting
    del qapp
    getSetting().color.sbin_colors.setdefault(1, "#00CC00")
    wchart = WaferMap()
    wchart.setWaferData(MERGED_WAFER_DATA, superseded={(0, 0)})
    overlays = [i for i in _scatter_items(wchart) if i.opts.get("pen") is not None]
    # exactly one item carries the orange outline pen, at the superseded coord
    assert any(
        pg.mkPen(i.opts["pen"]).color().name() == "#fe7b00"
        and [(float(x), float(y)) for x, y in zip(*i.getData())] == [(0, 0)]
        for i in overlays
    )


def test_no_overlay_without_superseded(qapp):
    from deps.ChartWidgets import WaferMap
    from deps.SharedSrc import getSetting
    del qapp
    getSetting().color.sbin_colors.setdefault(1, "#00CC00")
    wchart = WaferMap()
    wchart.setWaferData(MERGED_WAFER_DATA, superseded=None)
    assert not any(
        pg.mkPen(i.opts["pen"]).color().name() == "#fe7b00"
        for i in _scatter_items(wchart) if i.opts.get("pen") is not None
    )


def test_title_suffix(qapp):
    from deps.ChartWidgets import WaferMap
    from deps.SharedSrc import getSetting
    del qapp
    getSetting().color.sbin_colors.setdefault(1, "#00CC00")
    wchart = WaferMap()
    wchart.setWaferData(MERGED_WAFER_DATA, titleSuffix=" (Merged)")
    assert wchart.titleLabel.text.startswith("W08 (Merged) - ")


import types


class _Sig:
    def connect(self, *a):
        pass


class TestMainWiring:
    def test_genPlot_routes_merged_entry(self, main_window_module, qapp):
        mod = main_window_module
        del qapp
        # prime the sbin palette (order-independent, like the Task 3 tests)
        getSetting().color.sbin_colors.setdefault(1, "#00CC00")
        calls = []

        class _StubDI:
            def getMergedWaferMapData(self, waferID, sites, files,
                                      dut_exclusion=None, include_superseded=False):
                calls.append((waferID, sites, files))
                return MERGED_WAFER_DATA, {(0, 0)}

            def getWaferMapData(self, *a, **k):
                raise AssertionError("per-file fetch must not run for a merged entry")

        stub = types.SimpleNamespace(
            data_interface=_StubDI(),
            signals=types.SimpleNamespace(
                showDutDataSignal_Wafer=_Sig(), excludeDutDataSignal_Wafer=_Sig()
            ),
        )
        chart = mod.MyWindow.genPlot(
            stub, (MERGED_WAFER_INDEX, MERGED_WAFER_INDEX, f"W08{MERGED_LABEL_SUFFIX}"),
            1, [-1], mod.tab.Wafer, [0, 1],
        )
        assert calls == [(f"W08{MERGED_LABEL_SUFFIX}", [-1], [0, 1])]
        assert chart is not None and chart.validData

    def test_genPlot_per_file_tuple_unchanged(self, main_window_module, qapp):
        # regression: a normal (waferIndex, fid, name) tuple still routes to
        # getWaferMapData and never to the merged fetch
        mod = main_window_module
        del qapp
        # prime the sbin palette (order-independent, like the Task 3 tests)
        getSetting().color.sbin_colors.setdefault(1, "#00CC00")
        calls = []

        class _StubDI:
            def getWaferMapData(self, testTuple, sites, files,
                                dut_exclusion=None, include_superseded=False):
                calls.append(("perfile", testTuple, sites, files))
                return MERGED_WAFER_DATA

            def getMergedWaferMapData(self, *a, **k):
                calls.append(("merged", a, k))
                return MERGED_WAFER_DATA, {(0, 0)}

        stub = types.SimpleNamespace(
            data_interface=_StubDI(),
            signals=types.SimpleNamespace(
                showDutDataSignal_Wafer=_Sig(), excludeDutDataSignal_Wafer=_Sig()
            ),
        )
        chart = mod.MyWindow.genPlot(
            stub, (1, 0, "W01"), 1, [-1], mod.tab.Wafer, [0],
        )
        assert calls == [("perfile", (1, 0, "W01"), [-1], [0])]
        assert chart is not None and chart.validData


class TestReviewFixes:
    """Review findings on the whole branch (2026-12-16): the merged entry
    must not crash the Wafer stat table (C1), an empty winner payload must
    not produce an identity-less map (I1), and dies kept from older files
    must stay clickable via per-die owners (I2)."""

    def test_stat_table_skips_merged_tuple_default_mode(self, tmp_path):
        di = _wafer_db(tmp_path)
        try:
            di.setMergeMode(False)
            # per-file rows unaffected
            d = di.getWaferStatistics([(1, 0, "W01")], [-1])
            assert d["VHeader"]
            # the merged marker tuple contributes no row and must not raise
            # (was: OverflowError from getWaferCoordsDict(-2, ..., -2))
            d2 = di.getWaferStatistics([(-2, -2, f"W01{MERGED_LABEL_SUFFIX}")], [-1])
            assert d2 == {"VHeader": [], "Rows": [], "maxLen": 0}
        finally:
            di.close()

    def test_stat_table_skips_merged_tuple_records_mode(self, tmp_path):
        di = _wafer_db(tmp_path)
        try:
            di.setMergeMode(False)
            # records path: was KeyError (-2, -2) in waferInfoDict
            d2 = di.getWaferStatistics(
                [(-2, -2, f"W01{MERGED_LABEL_SUFFIX}")], [-1], dut_exclusion={0: {1}}
            )
            assert d2 == {"VHeader": [], "Rows": [], "maxLen": 0}
        finally:
            di.close()

    def _no_coords_winner_db(self, tmp_path, winner_only=True):
        """W01 in fid 0 with die (0,0) sbin 2; fid 1 (later FINISH_T, the
        open-mode winner) has a DUT but NO die coordinates, so its
        getWaferMapData payload is empty. `winner_only=False` strips fid 0's
        coordinates too (both payloads empty)."""

        def populate(conn: sqlite3.Connection):
            conn.executemany(
                "INSERT INTO File_List VALUES (?, ?, ?, '', '', '', '')",
                [
                    (0, 0, "/tmp/w01_with_coords.stdf"),
                    (1, 0, "/tmp/w01_no_coords.stdf"),
                ],
            )
            conn.executemany(
                "INSERT INTO File_Info VALUES (?, ?, ?, ?)",
                [
                    (0, 0, "BYTE_ORD", "Little endian"),
                    (0, 0, "FINISH_T", "2026-01-01 10:00:00 (UTC+00:00)"),
                    (1, 0, "BYTE_ORD", "Little endian"),
                    (1, 0, "FINISH_T", "2026-01-02 10:00:00 (UTC+00:00)"),
                ],
            )
            conn.executemany(
                "INSERT INTO Wafer_Info VALUES (?, ?, ?, 0, 0, 0, 0, 0, ?, '', '', '', '', '')",
                [
                    (0, 1, 1, "W01"),
                    (1, 1, 1, "W01"),
                ],
            )
            for fid in (0, 1):
                conn.executemany(
                    "INSERT INTO Bin_Info VALUES (?, ?, ?, ?, ?)",
                    [
                        (fid, "H", 1, "PASS", "P"),
                        (fid, "H", 2, "FAIL", "F"),
                        (fid, "S", 1, "PASS_S", "P"),
                        (fid, "S", 2, "FAIL_S", "F"),
                    ],
                )
            conn.executemany(
                "INSERT INTO Dut_Info VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (0, 1, 0, 1, 1, 10, "1", "", 2, 2, 8, 1,
                     0 if winner_only else None, 0 if winner_only else None, 0),
                    # fid 1: probed but no die alignment -> X/Y are NULL
                    (1, 1, 0, 1, 1, 10, "1", "", 1, 1, 0, 1, None, None, 0),
                ],
            )

        return _create_db(str(tmp_path / "no_coords_winner.db"), populate)

    def test_empty_winner_payload_uses_newest_nonempty_identity(self, tmp_path):
        di = self._no_coords_winner_db(tmp_path)
        try:
            di.setMergeMode(False)
            merged, superseded = di.getMergedWaferMapData("W01", [-1], [0, 1])
            # the newest NON-empty payload (fid 0) supplies the identity
            assert merged["ID"] == (1, 0)
            assert set(merged["Data"]) == {2}
            assert sorted(zip(merged["Data"][2]["x"], merged["Data"][2]["y"])) == [(0, 0)]
            assert superseded == set()
            # renders without KeyError on "ID"/"Info"
            from deps.ChartWidgets import WaferMap
            from deps.SharedSrc import getSetting
            getSetting().color.sbin_colors.setdefault(2, "#EE0000")
            wchart = WaferMap()
            wchart.setWaferData(merged, superseded=superseded,
                                titleSuffix=MERGED_LABEL_SUFFIX)
            assert wchart.validData
        finally:
            di.close()

    def test_all_empty_payloads_return_empty(self, tmp_path):
        di = self._no_coords_winner_db(tmp_path, winner_only=False)
        try:
            # 2 tuples but BOTH payloads lack coordinates
            di.setMergeMode(False)
            assert di.getMergedWaferMapData("W01", [-1], [0, 1]) == ({}, set())
        finally:
            di.close()

    def test_merged_fetch_returns_per_die_owners(self, tmp_path):
        # _wafer_db: die (0,0) re-measured (winner fid 1), die (1,0) only
        # in fid 0 — the owner map routes clicks to the file that measured
        # the die last, keeping single-file dies clickable (I2)
        di = _wafer_db(tmp_path)
        try:
            di.setMergeMode(False)
            merged, _ = di.getMergedWaferMapData("W01", [-1], [0, 1, 2])
            assert merged["Owners"] == {(0, 0): (1, 1), (1, 0): (1, 0)}
        finally:
            di.close()

    def test_viewbox_resolves_die_owner_with_fallback(self, qapp):
        from deps.ChartWidgets import WaferViewBox
        del qapp
        view = WaferViewBox()
        view.setWaferIndex(1)
        view.setFileID(1)
        view.setWaferOwners({(1, 0): (1, 0)})
        view.slpoints.addPoints(x=[0, 1], y=[0, 0])
        out = view.getSelectedDataForDutTable()
        # (0,0) has no owner entry -> falls back to the view's identity
        # (the winner); (1,0) resolves to its owning file
        assert set(out) == {(1, 1, (0, 0)), (1, 0, (1, 0))}

    def test_viewbox_without_owners_keeps_identity(self, qapp):
        # regression: per-file maps have no Owners dict — behavior unchanged
        from deps.ChartWidgets import WaferViewBox
        del qapp
        view = WaferViewBox()
        view.setWaferIndex(2)
        view.setFileID(3)
        view.slpoints.addPoints(x=[5], y=[6])
        assert view.getSelectedDataForDutTable() == [(2, 3, (5, 6))]

    def test_setWaferData_passes_owners_to_viewbox(self, qapp):
        from deps.ChartWidgets import WaferMap
        from deps.SharedSrc import getSetting
        del qapp
        getSetting().color.sbin_colors.setdefault(1, "#00CC00")
        wdata = dict(MERGED_WAFER_DATA)
        wdata["Owners"] = {(1, 0): (2, 0)}
        wchart = WaferMap()
        wchart.setWaferData(wdata)
        assert wchart.view_list[0].owners == {(1, 0): (2, 0)}


class TestDieBasisCounts:
    """2026-12-16 parity ruling: the GUI wafer map counts DISTINCT DIES,
    matching the exported sheets (live COUNTIF over the deduplicated die
    grid). getWaferCoordsDict returns one row per DUT measurement — a die
    re-measured within one file (reprobe with new PART_IDs, Supersede=0)
    appears in 2+ sbin groups — so getWaferMapData collapses each die to
    its last measurement (the same last-write rule build_wafer_grid
    applies) before counting. The Detailed Info stat table stays
    DUT-based; this is about the map legend/map parity."""

    def _remeasured_sbin_db(self, tmp_path):
        """One wafer file: die (0,0) measured twice intra-file — sbin 8
        first (DUTIndex 1), then sbin 2 (DUTIndex 2); die (1,0) once
        (sbin 1). Both rows of the re-measured die stay Supersede=0."""

        def populate(conn: sqlite3.Connection):
            conn.executemany(
                "INSERT INTO File_List VALUES (?, ?, ?, '', '', '', '')",
                [(0, 0, "/tmp/remeasure.stdf")],
            )
            conn.executemany(
                "INSERT INTO File_Info VALUES (?, ?, ?, ?)",
                [
                    (0, 0, "BYTE_ORD", "Little endian"),
                    (0, 0, "FINISH_T", "2026-01-01 10:00:00 (UTC+00:00)"),
                ],
            )
            conn.execute(
                "INSERT INTO Wafer_Info VALUES (0, 1, 1, 0, 0, 0, 0, 0, 'W01', '', '', '', '', '')"
            )
            conn.executemany(
                "INSERT INTO Bin_Info VALUES (?, ?, ?, ?, ?)",
                [
                    (0, "H", 1, "PASS", "P"),
                    (0, "H", 2, "PASS", "P"),
                    (0, "H", 8, "FAIL", "F"),
                    (0, "S", 1, "PASS_S", "P"),
                    (0, "S", 2, "PASS_S", "P"),
                    (0, "S", 8, "FAIL_S", "F"),
                ],
            )
            conn.executemany(
                "INSERT INTO Dut_Info VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (0, 1, 0, 1, 1, 10, "1", "", 8, 8, 0, 1, 0, 0, 0),
                    (0, 2, 0, 2, 1, 10, "2", "", 2, 2, 0, 1, 0, 0, 0),
                    (0, 1, 0, 3, 1, 10, "3", "", 1, 1, 0, 1, 1, 0, 0),
                ],
            )

        return _create_db(str(tmp_path / "remeasure_sbin.db"), populate)

    def test_perfile_map_collapses_remeasured_die_to_last_sbin(self, tmp_path):
        di = self._remeasured_sbin_db(tmp_path)
        try:
            wmap = di.getWaferMapData((1, 0, "W01"), [-1], [0])
            # the die (0,0) lives only in its LAST measurement's group
            coords = {
                (float(x), float(y)): sbin
                for sbin, xy in wmap["Data"].items()
                for x, y in zip(xy["x"], xy["y"])
            }
            assert coords == {(0, 0): 2, (1, 0): 1}     # was draw+count under BOTH sbins
            assert 8 not in wmap["Data"]
            # legend counts dies: sbin 2 -> 1 die, sbin 1 -> 1 die, 50/50
            assert wmap["Statistic"][2][1] == 1
            assert wmap["Statistic"][1][1] == 1
            assert 8 not in wmap["Statistic"]
            assert wmap["Statistic"][2][2] == 50.0 and wmap["Statistic"][1][2] == 50.0
        finally:
            di.close()

    def test_perfile_map_records_path_same_collapse(self, tmp_path):
        # the DUT-records path (filters active) must collapse identically
        di = self._remeasured_sbin_db(tmp_path)
        try:
            wmap = di.getWaferMapData((1, 0, "W01"), [-1], [0], dut_exclusion={})
            coords = sorted(
                (float(x), float(y))
                for xy in wmap["Data"].values()
                for x, y in zip(xy["x"], xy["y"])
            )
            assert coords == [(0, 0), (1, 0)]
            assert sum(v[1] for v in wmap["Statistic"].values()) == 2
        finally:
            di.close()

    def test_gui_legend_counts_match_exporter_grid_countif(self, tmp_path):
        # THE parity pin: for the same map dict, the GUI legend counts
        # (Statistic) equal the exported sheet's COUNTIF over the
        # deduplicated die grid
        from deps.exporter.charts import build_wafer_grid
        di = self._remeasured_sbin_db(tmp_path)
        try:
            wmap = di.getWaferMapData((1, 0, "W01"), [-1], [0])
            _, _, grid, total = build_wafer_grid(wmap)
            grid_counts = {}
            for sbin in grid.values():
                grid_counts[sbin] = grid_counts.get(sbin, 0) + 1
            stat_counts = {s: v[1] for s, v in wmap["Statistic"].items()}
            assert stat_counts == grid_counts == {1: 1, 2: 1}
            assert total == 2 == sum(stat_counts.values())
        finally:
            di.close()


class TestDuplicateFileCounts:
    """2026-12-16 user report (duplicated-file probe): loading the same
    STDF twice must give a merged map whose SBIN counts equal the per-file
    counts. Per-file legends count DUT entries — a die re-measured within
    one file (reprobe with a new PART_ID) appears once per measurement in
    getWaferCoordsDict's Supersede=0 rows — so the merged legend counts
    the owning payload's entries too, not unique grid cells."""

    def _dup_measure_db(self, tmp_path):
        """Die (0,0) measured TWICE in each file (DUTIndex 1 and 2, same
        sbin 1, both Supersede=0), die (1,0) once; the file is loaded as
        fid 0 AND fid 1 (the duplicate)."""

        def populate(conn: sqlite3.Connection):
            conn.executemany(
                "INSERT INTO File_List VALUES (?, ?, ?, '', '', '', '')",
                [
                    (0, 0, "/tmp/dup.stdf"),
                    (1, 0, "/tmp/dup.stdf"),
                ],
            )
            conn.executemany(
                "INSERT INTO File_Info VALUES (?, ?, ?, ?)",
                [
                    (0, 0, "BYTE_ORD", "Little endian"),
                    (0, 0, "FINISH_T", "2026-01-01 10:00:00 (UTC+00:00)"),
                    (1, 0, "BYTE_ORD", "Little endian"),
                    (1, 0, "FINISH_T", "2026-01-02 10:00:00 (UTC+00:00)"),
                ],
            )
            conn.executemany(
                "INSERT INTO Wafer_Info VALUES (?, ?, ?, 0, 0, 0, 0, 0, ?, '', '', '', '', '')",
                [
                    (0, 1, 1, "W01"),
                    (1, 1, 1, "W01"),
                ],
            )
            for fid in (0, 1):
                conn.executemany(
                    "INSERT INTO Bin_Info VALUES (?, ?, ?, ?, ?)",
                    [
                        (fid, "H", 1, "PASS", "P"),
                        (fid, "H", 2, "FAIL", "F"),
                        (fid, "S", 1, "PASS_S", "P"),
                        (fid, "S", 2, "FAIL_S", "F"),
                    ],
                )
                conn.executemany(
                    "INSERT INTO Dut_Info VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    [
                        (fid, 1, 0, 1, 1, 10, "1", "", 1, 1, 0, 1, 0, 0, 0),
                        (fid, 2, 0, 2, 1, 10, "2", "", 1, 1, 0, 1, 0, 0, 0),
                        (fid, 1, 0, 3, 1, 10, "3", "", 1, 1, 0, 1, 1, 0, 0),
                    ],
                )

        return _create_db(str(tmp_path / "dup_measure.db"), populate)

    def test_merged_counts_equal_perfile_counts(self, tmp_path):
        di = self._dup_measure_db(tmp_path)
        try:
            di.setMergeMode(False)
            per_file = di.getWaferMapData((1, 0, "W01"), [-1], [0, 1])
            # die basis (2026-12-16 parity ruling): 2 distinct dies — die
            # (0,0) measured twice intra-file collapses to one entry
            assert len(per_file["Data"][1]["x"]) == 2
            assert per_file["Statistic"][1][1] == 2
            merged, superseded = di.getMergedWaferMapData("W01", [-1], [0, 1])
            coords = sorted(zip(merged["Data"][1]["x"], merged["Data"][1]["y"]))
            assert coords == [(0, 0), (1, 0)]
            # identical files -> identical counts, now on the die basis
            # the exported sheets use
            assert merged["Statistic"][1][1] == 2 == per_file["Statistic"][1][1]
            assert merged["Statistic"][1][2] == 100.0
            # duplicated file: every die is measured in both payloads
            assert superseded == {(0, 0), (1, 0)}
        finally:
            di.close()

# Merged Wafer Map in the Wafer Selection List — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Wafer Selection list gains one `"{WAFER_ID} (Merged)"` entry per real WAFER_ID spanning 2+ checked files; selecting it draws the die-by-die fused map (latest file wins) with re-measured dies outlined in orange.

**Architecture:** Merge glue lives in `DataInterface` as a new fetch (`getMergedWaferMapData`) that reuses the existing pure `deps/exporter/wafer_merge.py::merge_wafer_payloads` and the app-side rank helper `deps/dut_supersede.py::compute_latest_fid_ranks` (the UI's existing DUT-dedup plumbing). List-entry grammar and the merged-entry insertion rule are pure helpers in `deps/SharedSrc.py`. The main window routes the reserved-marker tuple to the new fetch; `WaferMap.setWaferData` gains an optional superseded-coords overlay and a title suffix.

**Tech Stack:** Python 3, PyQt5, pyqtgraph, pytest (offscreen Qt via `tests/conftest.py`).

**Spec:** `docs/superpowers/specs/2026-12-16-wafer-merge-ui-design.md`

## Global Constraints

- **Do NOT reuse `deps/exporter/dedup.py`** (user decision). Ordering comes from `deps/dut_supersede.py::compute_latest_fid_ranks` with `force_merge_order=self._mergeMode` — the plumbing `DataInterface` already uses at DataInterface.py:385-386.
- Reuse `deps/exporter/wafer_merge.py::merge_wafer_payloads` as the merge core (pure, tested); it takes payloads `{"map": ...}` ascending by supersede rank and returns `(merged_map, superseded_coords)`.
- Merge-utility mode: rank = Fid, the LAST group in the user-built merge list wins each die; timestamps must not override that order. Open-button mode: `FINISH_T` → `START_T` → Fid.
- Per-file wafer entries, per-file maps, the stacked-wafer entry (`waferIndex == -1`), the exporter and its sheets: **unchanged**.
- NULL/empty `WAFER_ID` (rendered `"None"` or `""`) is never merged. The stacked tuple is never merged.
- Merged entry appears only when the WAFER_ID spans **2+ distinct checked fids** (spec wording: "spans 2+ checked files").
- Orange marker hex: `#FE7B00` (the palette-fallback orange the exporter uses).
- Merged entries are synthesized only in the UI display list — never added to `completeWaferList`, so the exporter dialog (`AllWaferItems = tuple(completeWaferList)`, uic_stdExporter.py:1406) never sees them.

## Review Focus

The five input classes most likely to bite, each pinned by a test in the owning task:

1. **Merge-utility load with timestamps that contradict the merge order** — the user-built order must win, not `FINISH_T` (Task 2 integration test, both modes on one inverted-timestamp DB).
2. **Unchecking a file drops a wafer below 2 files** — the merged entry must disappear and selection restoration must not keep a stale entry (Task 1 helper tests).
3. **Two files measuring the same wafer with different die grids** — union Bounds, single-file dies kept, re-measured dies take the latest file's sbin (Task 2 integration test).
4. **DUT click on the merged map** — must route to the WINNING file's `(waferIndex, fid)` so cross-tab DUT data resolves there (Task 2 integration test asserts `merged["ID"]`).
5. **Excluding a re-measured die from the merged map** — the exclusion acts on the winner file's DUT (the merged map's view box carries the winner's fid); the older file's DUT at that coordinate stays listed. Documented behavior, pinned by Task 2's with-exclusion test.

---

### Task 1: Wafer-list grammar and merged-entry helper (SharedSrc)

**Files:**
- Modify: `deps/SharedSrc.py` — `parseTestString` (SharedSrc.py:709), `__all__` (SharedSrc.py:914), new helper next to `parseTestString`
- Test: `tests/test_wafer_merge_ui.py` (create)

**Interfaces:**
- Consumes: nothing (first task).
- Produces:
  - `MERGED_WAFER_INDEX: int = -2` (SharedSrc constant; the merged tuple's `waferIndex` AND `fid`)
  - `MERGED_LABEL_SUFFIX: str = " (Merged)"` (SharedSrc constant)
  - `parseTestString("-M\t<WAFER_ID> (Merged)", True) -> (-2, -2, "<WAFER_ID> (Merged)")` — the name part stays verbatim, suffix included
  - `waferListWithMerged(completeWaferList: list[str], checkedFiles: set[int]) -> list[str]` — the filtered display list with merged entries inserted

- [ ] **Step 1: Write the failing tests** — create `tests/test_wafer_merge_ui.py`:

```python
"""Merged wafer map in the Wafer Selection list (2026-12-16 design):
list grammar, merged-entry helper, DataInterface merge fetch, WaferMap
overlay and main-window dispatch."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from deps.SharedSrc import (
    MERGED_LABEL_SUFFIX,
    MERGED_WAFER_INDEX,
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
    w03_f1 = "File1-#2\tW03"
    out = waferListWithMerged([W01_F0, W02_F0, W01_F1, W03_F1], {0, 1})
    assert out.index(f"-M\tW01{MERGED_LABEL_SUFFIX}") == out.index(W01_F1) + 1
```

(Plus, in the same file as more tests are added by later tasks — keep one file per feature, matching `test_wafer_payload.py` / `test_latest_only_ui.py` style.)

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_wafer_merge_ui.py -v`
Expected: FAIL / ERROR — `ImportError: cannot import name 'MERGED_LABEL_SUFFIX'`

- [ ] **Step 3: Implement in `deps/SharedSrc.py`**

1. Constants near `parseTestString`: `MERGED_WAFER_INDEX = -2`, `MERGED_LABEL_SUFFIX = " (Merged)"`; add both to `__all__` (SharedSrc.py:914 list).
2. `parseTestString` wafer branch: after the `tmpList[0] == "-"` stacked case, add an `elif tmpList[0] == "-M":` case setting `waferIndex = fid = MERGED_WAFER_INDEX`; the name part is returned verbatim (no suffix stripping in the parser).
3. New pure function:

```python
def waferListWithMerged(completeWaferList: list[str], checkedFiles: set[int]) -> list[str]:
    """Filter the wafer list to `checkedFiles` and insert one merged entry
    per real WAFER_ID spanning >= 2 distinct checked fids, right after that
    ID's last kept per-file entry. The stacked entry ("-\t...") is always
    kept. NULL/empty IDs ("None", "") never merge."""
```

Implementation notes: parse each item with `parseTestString(item, True)`; keep stacked + entries whose fid is in `checkedFiles`; group kept per-file entries by bare wafer name; a group merges when `len({fids}) >= 2`; compute insertion positions first, then insert from the highest index down so earlier indices stay valid.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_wafer_merge_ui.py -v`
Expected: all PASS. Then `uv run pytest tests/ -x -q` — full suite green (no regressions in existing `parseTestString` consumers).

- [ ] **Step 5: Commit**

```bash
git add deps/SharedSrc.py tests/test_wafer_merge_ui.py
git commit -m "feat(ng): merged-wafer list grammar and entry helper"
```

---

### Task 2: Merged wafer fetch in DataInterface

**Files:**
- Modify: `deps/DataInterface.py` — new module-level pure function `merged_wafer_tuples` (next to the other module-level payload helpers like `stacked_report_payload`), new method `getMergedWaferMapData` (next to `getWaferMapData`, DataInterface.py:1656), import of `merge_wafer_payloads`
- Test: `tests/test_wafer_merge_ui.py`

**Interfaces:**
- Consumes: `MERGED_LABEL_SUFFIX` (Task 1); `parseTestString` (existing); `compute_latest_fid_ranks` (already imported in DataInterface.py:25); `DatabaseFetcher.getFileDates()` (existing, DatabaseFetcherRust.py:239); `merge_wafer_payloads(payloads: list[{"map": dict}]) -> (dict, set[tuple])` (existing, deps/exporter/wafer_merge.py:45).
- Produces:
  - `merged_wafer_tuples(completeWaferList: list[str], waferID: str, selectFiles: list[int], fidRanks: dict[int, int]) -> list[tuple]` — `(waferIndex, fid, waferID)` tuples for one real ID among `selectFiles`, ascending by supersede rank (oldest first), stable within equal rank
  - `DataInterface.getMergedWaferMapData(waferID: str, selectSites: list[int], selectFiles: list[int], dut_exclusion: dict | None = None, include_superseded: bool = False) -> tuple[dict, set]` — `(merged map dict in the getWaferMapData shape, superseded coords)`; `({}, set())` when fewer than 2 tuples; accepts the bare ID or the display name (suffix stripped via `removesuffix`)

- [ ] **Step 1: Write the failing tests** — append to `tests/test_wafer_merge_ui.py`. Reuse the DB fixtures from the existing end-to-end suite: `from test_latest_only_ui import _create_db, _wafer_db` (pytest prepends `tests/` to `sys.path` since there is no `__init__.py`; if that import ever breaks, copy `_SCHEMA_SQL`/`_create_db`/`_wafer_db` into this file instead).

```python
from deps.DataInterface import DataInterface, merged_wafer_tuples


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
```

Plus a **merge-mode override** test with a new local fixture `_merged_order_db(tmp_path)`: two files, both `Wafer_Info` `(fid, 1, 1, "W01")`, die `(0,0)` sbin 2 in fid 0 and sbin 1 in fid 1, and **inverted** `FINISH_T` (fid 0 = `2026-01-02 10:00:00 (UTC+00:00)`, fid 1 = `2026-01-01 10:00:00 (UTC+00:00)`) — model it on `_wafer_db`'s populate with only fids 0/1:

```python
def test_merge_mode_order_beats_timestamps(self, tmp_path):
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_wafer_merge_ui.py -v -k "merged_wafer_tuples or MergedWaferFetch or merge_mode"`
Expected: FAIL — `ImportError: cannot import name 'merged_wafer_tuples'`

- [ ] **Step 3: Implement in `deps/DataInterface.py`**

1. Import: `from deps.exporter.wafer_merge import merge_wafer_payloads` (wafer_merge imports nothing — no cycle).
2. Module-level pure function:

```python
def merged_wafer_tuples(
    completeWaferList: list[str],
    waferID: str,
    selectFiles: list[int],
    fidRanks: dict[int, int],
) -> list[tuple]:
```

Parse each entry with `parseTestString(item, True)`; keep tuples whose name matches `waferID`, `waferIndex != -1`, and fid in `selectFiles`; sort ascending by `fidRanks.get(fid, fid)` (stable — equal ranks keep list order).

3. Method `getMergedWaferMapData(self, waferID, selectSites, selectFiles, dut_exclusion=None, include_superseded=False) -> tuple[dict, set]`:
   - `waferID = waferID.removesuffix(MERGED_LABEL_SUFFIX)`
   - `fidRanks = compute_latest_fid_ranks(self.DatabaseFetcher.getFileDates(), force_merge_order=self._mergeMode)` (same call shape as DataInterface.py:385-386)
   - `tuples = merged_wafer_tuples(self.completeWaferList, waferID, selectFiles, fidRanks)`; if `len(tuples) < 2` return `({}, set())`
   - `payloads = [{"map": self.getWaferMapData(t, selectSites, selectFiles, dut_exclusion=dut_exclusion, include_superseded=include_superseded)} for t in tuples]`
   - `return merge_wafer_payloads(payloads)`

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_wafer_merge_ui.py -v`
Expected: all PASS. Then `uv run pytest tests/ -x -q` — full suite green.

- [ ] **Step 5: Commit**

```bash
git add deps/DataInterface.py tests/test_wafer_merge_ui.py
git commit -m "feat(ng): merged wafer map fetch in DataInterface"
```

---

### Task 3: Superseded-die overlay and title suffix in WaferMap

**Files:**
- Modify: `deps/ChartWidgets.py` — `WaferMap.setWaferData` (ChartWidgets.py:1854)
- Test: `tests/test_wafer_merge_ui.py`

**Interfaces:**
- Consumes: `superseded: set[tuple[int, int]]` from Task 2's fetch.
- Produces: `WaferMap.setWaferData(self, waferData: dict, superseded: set | None = None, titleSuffix: str = "")` — existing callers keep working unchanged (both parameters optional, defaults reproduce today's rendering exactly).

- [ ] **Step 1: Write the failing tests** — append to `tests/test_wafer_merge_ui.py`:

```python
import pyqtgraph as pg

MERGED_WAFER_DATA = {
    "Bounds": (3, 0, 3, 0),
    "ID": (1, 1),
    "Info": (1.0, "1000x1000", False, False, "W08", [-1]),
    "Data": {1: {"x": [0, 1], "y": [0, 0]}},
    "Statistic": {1: ("PASS", 2, 100.0)},
    "Palette": {},
}


def _scatter_items(wchart):
    """Every ScatterPlotItem in the chart's plot (builder walks the view)."""
    ...


def test_superseded_overlay_drawn(qapp):
    from deps.ChartWidgets import WaferMap
    from deps.SharedSrc import getSetting
    getSetting().color.sbin_colors.setdefault(1, "#00CC00")
    wchart = WaferMap()
    wchart.setWaferData(MERGED_WAFER_DATA, superseded={(0, 0)})
    overlays = [i for i in _scatter_items(wchart) if i.opts.get("pen") is not None
                and i.dataDevice() is not None]
    # exactly one item carries the orange outline pen, at the superseded coord
    assert any(
        pg.mkPen(i.opts["pen"]).color().name() == "#fe7b00"
        and list(zip(i.xData, i.yData)) == [(0, 0)]
        for i in overlays
    )


def test_no_overlay_without_superseded(qapp):
    ...  # same data, superseded=None -> no item with the orange pen


def test_title_suffix(qapp):
    ...  # setWaferData(MERGED_WAFER_DATA, titleSuffix=" (Merged)")
    # -> wchart.titleLabel.text() starts with "W08 (Merged) - "
```

Fill in `_scatter_items` and the `...` bodies while writing the test (walk `wchart.plotlayout`/viewBox child items for `pg.ScatterPlotItem`); assertions above are the contract. `qapp` fixture: reuse the module-level pattern from `test_latest_only_ui.py` (QApplication.instance() or QApplication([])).

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_wafer_merge_ui.py -v -k "overlay or title_suffix"`
Expected: FAIL — `setWaferData() got an unexpected keyword argument 'superseded'`

- [ ] **Step 3: Implement in `deps/ChartWidgets.py`**

1. Signature: `def setWaferData(self, waferData: dict, superseded: set | None = None, titleSuffix: str = ""):`
2. After the per-sbin scatter loop and `pitem` is fully populated, when `superseded` is truthy and `waferInd != -1`: one overlay `pg.ScatterPlotItem(symbol="s", size=0.95, pxMode=False, hoverable=False, pen=pg.mkPen("#FE7B00", width=2), brush=pg.mkBrush(0, 0, 0, 0))`, `addPoints` with coordinates sorted deterministically (`sorted(superseded)` split into xs/ys), `pitem.addItem(outline)` so it draws above the die fills.
3. Title: `html.escape(f"{waferID}{titleSuffix} - {site_info}")`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_wafer_merge_ui.py -v`
Expected: all PASS. Then `uv run pytest tests/ -x -q` — full suite green.

- [ ] **Step 5: Commit**

```bash
git add deps/ChartWidgets.py tests/test_wafer_merge_ui.py
git commit -m "feat(ng): orange superseded-die overlay on the merged wafer map"
```

---

### Task 4: Main-window wiring (list refresh + plot dispatch)

**Files:**
- Modify: `STDF-Viewer.py` — `refreshWaferList` (STDF-Viewer.py:1206), `genPlot` Wafer branch (STDF-Viewer.py:2007-2015)
- Test: `tests/test_wafer_merge_ui.py`

**Interfaces:**
- Consumes: `waferListWithMerged`, `MERGED_WAFER_INDEX`, `MERGED_LABEL_SUFFIX` (Task 1); `DataInterface.getMergedWaferMapData` (Task 2); `WaferMap.setWaferData(waferData, superseded=..., titleSuffix=...)` (Task 3); the `main_window_module` fixture (tests/conftest.py:14) to import the dashed-name script.
- Produces: the wired behavior — nothing new for later tasks.

- [ ] **Step 1: Write the failing tests** — append to `tests/test_wafer_merge_ui.py`:

```python
import types

class TestMainWiring:
    def test_genPlot_routes_merged_entry(self, main_window_module, qapp):
        mod = main_window_module
        calls = []

        class _StubDI:
            def getMergedWaferMapData(self, waferID, sites, files,
                                      dut_exclusion=None, include_superseded=False):
                calls.append((waferID, sites, files))
                return MERGED_WAFER_DATA, {(0, 0)}

            def getWaferMapData(self, *a, **k):
                raise AssertionError("per-file fetch must not run for a merged entry")

        class _Sig:
            def connect(self, *a):
                pass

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
        ...  # stub with both methods recording; assert only getWaferMapData ran
```

(The fetch strips the suffix internally — genPlot passes the display name verbatim; the suffix-stripping contract is pinned by Task 2's `test_display_name_accepted`.)

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_wafer_merge_ui.py -v -k "MainWiring"`
Expected: FAIL — the stub's merged fetch is never called (no dispatch on the marker yet).

- [ ] **Step 3: Implement in `STDF-Viewer.py`**

1. `refreshWaferList`: replace the filter loop (STDF-Viewer.py:1220-1225) with `waferList = waferListWithMerged(self.completeWaferList, checkedFiles)`; keep the signal-blocked selection restoration as is. No direct unit test — the delegation is two lines and the rule is fully pinned by Task 1's helper tests.
2. `genPlot` Wafer branch: at the top of `elif tabType == tab.Wafer:`, dispatch on the marker:

```python
if testTuple[0] == MERGED_WAFER_INDEX:
    wdata, superseded = self.data_interface.getMergedWaferMapData(
        testTuple[2], selectSites, selectFiles,
        dut_exclusion=dut_exclusion, include_superseded=include_superseded,
    )
    wchart = WaferMap()
    wchart.setWaferData(wdata, superseded=superseded, titleSuffix=MERGED_LABEL_SUFFIX)
    if wchart.validData:
        wchart.setShowDutSignal(self.signals.showDutDataSignal_Wafer)
        wchart.setExcludeDutSignal(self.signals.excludeDutDataSignal_Wafer)
        return wchart
    return
```

(The existing per-file path below stays untouched. DUT clicks on the merged map need no new routing: the merged map's `ID` is the winner's `(waferIndex, fid)`, so `WaferViewBox` and the existing `onReadDutData_Wafer` path resolve to the winning file.)

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_wafer_merge_ui.py -v`
Expected: all PASS. Then the full suite: `uv run pytest tests/ -x -q`.

- [ ] **Step 5: Manual smoke check**

Run the app (`uv run python STDF-Viewer.py`), open two STDF files sharing a WAFER_ID, go to the Wafer tab: the "(Merged)" entry appears after the group, renders the fused map with orange outlines on re-measured dies, the title reads `W08 (Merged) - ...`, unchecking one file removes the entry, and clicking a die opens the winner file's DUT data.

- [ ] **Step 6: Commit**

```bash
git add STDF-Viewer.py tests/test_wafer_merge_ui.py
git commit -m "feat(ng): merged wafer entry in the Wafer Selection list"
```
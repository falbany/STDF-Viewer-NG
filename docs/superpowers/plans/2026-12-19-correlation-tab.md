# Correlation Tab Implementation Plan (issue #54)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Finish the hidden Correlate tab: TestList drives the "A" tests, one combo picks "B", one scatter chart per pair with Pearson/Spearman/OLS stats and working pick-mode.

**Architecture:** Pure numpy math module (`deps/correlation.py`) consumed by a `CorrelationChart`/`CorrelationViewBox` pair added to `deps/ChartWidgets.py` beside TrendChart; `STDF-Viewer.py` grows a picker bar, a chart-factory branch, and a stats-model branch. B-side data is fetched once per (head, batch) and cached in the chunked-build ctx; every pair joins per-DUT against it.

**Tech Stack:** Python 3.13, PyQt5, pyqtgraph 0.13.7, numpy ≥ 2.3, pytest.

**Spec:** `docs/superpowers/specs/2026-12-19-correlation-tab-design.md`

## Global Constraints

- No new third-party dependencies (no scipy — Spearman is numpy-only, average ranks).
- Ruff on `deps/**/*.py`: line-length 100, target py313. `STDF-Viewer.py` follows surrounding style.
- All user-visible strings wrapped in `self.tr(...)` / `tr(...)`.
- Chart-build must stay chunked (`_startChartBuild` timer slices); `tests/test_chart_build_batching.py` stays green.
- B is fetched ONCE per (head, batch) — never once per pair (spec anti-goal).
- Line numbers below are anchors from main @ the branch point; identifiers are authoritative.
- Tests run with `uv run pytest ...`; Qt tests run offscreen via `tests/conftest.py` (`QT_QPA_PLATFORM=offscreen`, `main_window_module` fixture). For chart/viewBox tests follow the QApplication setup used in `tests/test_wafer_merge_ui.py`.

## Review Focus

- Two DUTs share a scatter coordinate (quantized/discrete tests): selection must resolve to **all** DUTs at that coordinate, not one — pinned in Task 2.
- Degenerate stats render as `nan` in the stats table instead of the em-dash `—` (constant test, n < 2) — pinned in Task 6.
- B fetched once per batch: a 5-pair selection must issue 1 B fetch, not 5 — pinned in Task 5.
- Empty B combo or zero A tests selected → no charts, no crash, no bogus stats row — pinned in Task 4/5.
- Large A selection (dozens of pairs) must not freeze the GUI — batching preserved — pinned in Task 5.

---

### Task 1: Pure math module `deps/correlation.py`

**Files:**
- Create: `deps/correlation.py`
- Test: `tests/test_correlation_math.py`

**Interfaces:**
- Consumes: numpy only. No Qt imports.
- Produces (later tasks rely on these exact signatures):
  - `@dataclass(frozen=True) class CorrStats: n: int; pearson: float; spearman: float; slope: float; intercept: float` — coefficients NaN when undefined.
  - `correlation_stats(a: np.ndarray, b: np.ndarray) -> CorrStats` — inputs assumed finite and equal-length (fetchers already filtered NaN).
  - `align_on_dut(a_duts, a_vals, b_duts, b_vals) -> tuple[np.ndarray, np.ndarray, np.ndarray]` — returns `(a, b, duts)` over the DUT-index intersection, **ascending dut order**.

- [ ] **Step 1: Write the failing tests** in `tests/test_correlation_math.py`:

```python
import numpy as np
import pytest
from deps.correlation import align_on_dut, correlation_stats

def test_perfect_positive():
    s = correlation_stats(np.array([1.0, 2, 3, 4]), np.array([2.0, 4, 6, 8]))
    assert (s.n, s.pearson, s.spearman, s.slope, s.intercept) == (4, 1.0, 1.0, 2.0, 0.0)

def test_perfect_negative():
    s = correlation_stats(np.array([1.0, 2, 3]), np.array([6.0, 4, 2]))
    assert s.pearson == pytest.approx(-1.0) and s.slope == pytest.approx(-2.0) and s.intercept == pytest.approx(8.0)

def test_monotonic_nonlinear_r_below_rho():
    s = correlation_stats(np.array([1.0, 2, 3, 4]), np.array([1.0, 8, 27, 64]))
    assert s.spearman == pytest.approx(1.0) and s.pearson == pytest.approx(0.9513, abs=1e-3)

def test_ties_use_average_ranks():
    s = correlation_stats(np.array([1.0, 1, 2]), np.array([3.0, 4, 5]))
    assert s.spearman == pytest.approx(0.8660, abs=1e-3)

def test_zero_variance_is_degenerate():
    s = correlation_stats(np.array([5.0, 5, 5]), np.array([1.0, 2, 3]))
    assert s.n == 3
    assert all(np.isnan(getattr(s, f)) for f in ("pearson", "spearman", "slope", "intercept"))

def test_single_dut_is_degenerate():
    s = correlation_stats(np.array([1.0]), np.array([2.0]))
    assert s.n == 1 and np.isnan(s.pearson) and np.isnan(s.slope)

def test_align_keeps_ascending_dut_order():
    a, b, d = align_on_dut(np.array([3, 1, 2]), np.array([30.0, 10, 20]),
                           np.array([2, 5, 1]), np.array([200.0, 500, 100]))
    assert d.tolist() == [1, 2] and a.tolist() == [10.0, 20.0] and b.tolist() == [100.0, 200.0]

def test_align_disjoint_is_empty():
    a, b, d = align_on_dut(np.array([1]), np.array([1.0]), np.array([2]), np.array([2.0]))
    assert d.size == 0 and a.size == 0 and b.size == 0
```

- [ ] **Step 2: Run to verify failure** — `uv run pytest tests/test_correlation_math.py -v` → FAIL (module missing).
- [ ] **Step 3: Implement** the module: `correlation_stats` via means/Σdxdy/Σdx² (Pearson = Σdxdy/√(Σdx²·Σdy²)); Spearman = Pearson over `_average_ranks` (argsort-of-argsort, tie groups get their mean rank); degenerate guard: `n < 2` or zero variance in either vector → NaN coefficients, `n` still reported. `align_on_dut` via `np.intersect1d(..., return_indices=True)`.
- [ ] **Step 4: Run to verify pass** — same command, all PASS.
- [ ] **Step 5: Commit** — `git add deps/correlation.py tests/test_correlation_math.py && git commit -m "feat(ng): correlation math module (r, rho, OLS, DUT align)"`

### Task 2: `CorrelationViewBox` — pick-mode via coordinate→DUT map

**Files:**
- Modify: `deps/ChartWidgets.py` (add class after `WaferViewBox`, ~line 988)
- Test: `tests/test_correlation_tab.py` (new; QApplication setup copied from `tests/test_wafer_merge_ui.py`)

**Interfaces:**
- Consumes: `TrendViewBox` (`deps/ChartWidgets.py:685`) — inherits `hlpoints`/`slpoints`/`selectItemsWithin`/drag machinery.
- Produces:
  - `class CorrelationViewBox(TrendViewBox)` with `setDutAtMap(self, mapping: dict[tuple[float, float], list[int]]) -> None` and overridden `getSelectedDataForDutTable(self) -> list[tuple[int, int]]` returning `(fid, dutIndex)` pairs, expanding **all** DUTs per matched coordinate (fid via inherited `self.fileID`).

- [ ] **Step 1: Write the failing test** in `tests/test_correlation_tab.py`:

```python
def test_pick_resolves_all_duts_at_shared_coordinate(qtbot):
    from deps.ChartWidgets import CorrelationViewBox
    v = CorrelationViewBox()
    v.setFileID(3)
    # two DUTs share the (1.5, 512.0) coordinate (quantized test)
    v.setDutAtMap({(1.5, 512.0): [17, 42], (2.0, 530.0): [7]})
    v.slpoints.addPoints(pos=[(1.5, 512.0), (2.0, 530.0)])
    assert sorted(v.getSelectedDataForDutTable()) == [(3, 7), (3, 17), (3, 42)]

def test_pick_unknown_coordinate_yields_nothing(qtbot):
    from deps.ChartWidgets import CorrelationViewBox
    v = CorrelationViewBox(); v.setFileID(0)
    v.setDutAtMap({(1.0, 1.0): [1]})
    v.slpoints.addPoints(pos=[(9.9, 9.9)])
    assert v.getSelectedDataForDutTable() == []
```

- [ ] **Step 2: Run to verify failure** — `uv run pytest tests/test_correlation_tab.py -v` → FAIL (class missing).
- [ ] **Step 3: Implement** `CorrelationViewBox`: store the map in `setDutAtMap`; override `getSelectedDataForDutTable` to read `self.slpoints.getData()`, look up each `(x, y)` in the map (exact float tuples — points come from the same arrays that built the map), expand each list, dedupe via a set, return `[(self.fileID, dut), ...]`.
- [ ] **Step 4: Run to verify pass**; also `uv run pytest tests/test_wafer_merge_ui.py tests/test_chart_build_batching.py -v` stays green.
- [ ] **Step 5: Commit** — `git commit -am "feat(ng): CorrelationViewBox coordinate-based pick-mode"`

### Task 3: `CorrelationChart` — scatter panels, lines, hover

**Files:**
- Modify: `deps/ChartWidgets.py` (add class near `WaferMap`, ~line 1962)
- Test: `tests/test_correlation_tab.py`

**Interfaces:**
- Consumes: `GraphicViewWithMenu` (`deps/ChartWidgets.py:252`, `800, 400` ctor), `ClickableText` file labels (`TrendChart.addFileLabel` precedent), `CHART_PENS` palette, per-site palette as used by `TrendChart.draw`.
- Produces:
  - `class CorrelationChart(GraphicViewWithMenu)` with:
    - `setData(self, dataDict: dict)` where `dataDict = {"testA": (num, pmr, name), "testB": (num, pmr, name), "head": int, "showHead": bool, "data": {fid: {site: (aVals, bVals, dutIdxs)}}}`
    - `setFileNames(self, names: list)`, `setLineToggles(self, identity: bool, fit: bool)` — both called by the factory **before** `setData` (scatter is always site-colored; the color-by switch was dropped in the spec ruling)
    - `validData: bool` (False when no panel has points)
    - Per-panel view is `CorrelationViewBox` with `setFileID(fid)` and `setDutAtMap(...)` built from the exact drawn arrays.
  - Hover: per-point `data` string `f"DUT {d} · Site {s}\nA = {fmt_a} · B = {fmt_b}"` with `tip="{data}"`, values via `ss.getSetting().getFloatFormat()` — same `hoverable=True, hoverSymbol="+"` mechanism as the Trend scatter (`deps/ChartWidgets.py:1198`).

- [ ] **Step 1: Write the failing tests** in `tests/test_correlation_tab.py`:

```python
def _chart_data(**overrides):
    d = {
        "testA": (1, 0, "Cont_VDD"), "testB": (7, 0, "Freq_Core"),
        "head": 0, "showHead": False,
        "data": {0: {0: (np.array([1.0, 2.0, 3.0]), np.array([2.0, 4.0, 6.0]),
                           np.array([10, 11, 12]))}},
    }
    d.update(overrides)
    return d

def test_chart_builds_one_viewbox_per_file(qtbot):
    c = CorrelationChart(); c.setFileNames(["a.stdf", "b.stdf"])
    c.setData(_chart_data(data={0: {0: (np.array([1.0, 2.0]), np.array([2.0, 4.0]), np.array([1, 2]))},
                                1: {0: (np.array([1.5, 2.5]), np.array([3.0, 5.0]), np.array([5, 6]))}}))
    assert c.validData and len(c.view_list) == 2

def test_degenerate_pair_hides_fit_line(qtbot):
    c = CorrelationChart(); c.setFileNames(["a.stdf"])
    c.setLineToggles(identity=True, fit=True)
    c.setData(_chart_data(data={0: {0: (np.array([1.0, 2, 3]), np.array([5.0, 5, 5]), np.array([1, 2, 3]))}}))
    # validData True (points exist), fit line item absent/hidden
    assert c.validData

def test_identity_toggle_hides_line(qtbot):
    c = CorrelationChart(); c.setFileNames(["a.stdf"])
    c.setLineToggles(identity=False, fit=True)
    c.setData(_chart_data())
    assert not any(getattr(it, "_is_corr_identity", False) for it in c.view_list[0].addedItems)
```

(When writing the chart, tag the identity line item `_is_corr_identity = True` so the toggle is testable.)

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Implement** the chart following `TrendChart` structure: title `tr("{numA} {nameA} × {numB} {nameB}")` + `f" — Head {head}"` only when `showHead`; one panel per fid (sorted), per-site scatter colored by the site palette; identity line y = x and OLS fit line drawn as **`pg.InfiniteLine`** (angle/pos form) — never `PlotDataItem`, or `TrendViewBox._getSelectedPoints` (`deps/ChartWidgets.py:712`) sweeps the lines' vertices into every rubber-band selection (builder-check finding); tag the identity item `_is_corr_identity = True`; identity spans the axis range when toggled on, fit only when coefficients are finite; axis labels = test names; per-panel `CorrelationViewBox` receives the coord→DUT-list map built while adding points (accumulate lists across sites of the same fid).
- [ ] **Step 4: Run to verify pass** + existing suite green.
- [ ] **Step 5: Commit** — `git commit -am "feat(ng): CorrelationChart scatter panels with identity/fit overlays"`

### Task 4: Picker bar + tab enablement in `STDF-Viewer.py`

**Files:**
- Modify: `STDF-Viewer.py` (`:447` visibility, `:1812` list-disable check, `:2041` fake-selTests line, new `_buildCorrelationPickerUI` following the `_buildTemperatureSelectionUI` pattern; picker row inserted into `correlation_tab` above the scroll area)
- Test: `tests/test_correlation_tab.py`

**Interfaces:**
- Produces on `MyWindow`:
  - `self.correlationTestBCombo: QComboBox` — items = the same test strings fed to the TestList (sorted per the `sort_tlist` setting, `refreshTestList` precedent at `:1963`), repopulated on `refreshTestList`.
  - `self.correlationIdentityCb`, `self.correlationFitCb: QCheckBox` (default checked).
  - `_onCorrelationPickerChanged(self)` — any picker change while `tab.Correlate` is current and `data_interface` exists → the same rebuild path the site checkboxes use.
- Semantics: B tuple = `parseTestString(self.correlationTestBCombo.currentText())` when non-empty, else `None`.

- [ ] **Step 1: Write the failing tests** (use the `main_window_module` fixture; instantiate `MyWindow` the way `test_wafer_merge_ui.py` does):

```python
def test_correlate_tab_visible_and_list_enabled(main_window_module):
    w = make_window(main_window_module)   # local helper, same shape as wafer tests
    w.ui.tabControl.setCurrentIndex(5)    # Correlate
    assert w.ui.tabControl.isTabVisible(5)
    assert w.ui.TestList.isEnabled()
    assert w.correlationTestBCombo is not None and w.correlationIdentityCb.isChecked()
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Implement** — `_buildCorrelationPickerUI()` (labels `tr("Test B (Y):")`, `tr("y = x line")`, `tr("fit line")`); flip `:447` to `setTabVisible(tab.Correlate, True)`; remove `tab.Correlate` from the disable check at `:1812` (Bin stays) and from the fake-selTests line at `:2041` (Bin stays); connect picker signals to `_onCorrelationPickerChanged`; combo repopulation hook inside `refreshTestList`.
- [ ] **Step 4: Run to verify pass** + full suite green.
- [ ] **Step 5: Commit** — `git commit -am "feat(ng): correlation picker bar and tab enablement"`

### Task 5: Build-batch integration — factory branch + B cache

**Files:**
- Modify: `STDF-Viewer.py` — chart-factory dispatch (the `elif tabType == tab.Bin:` block, ~`:2359`; add the Correlate branch) and the batch ctx in the `updateTabContent` path holding `selTests` (`:2041`), plus `clearCurrentTab` reset of stats rows.
- Test: `tests/test_correlation_tab.py`

**Interfaces:**
- Consumes: `DataInterface.getTrendChartData(testTuple, head, selectSites, selectFiles, dut_exclusion, include_superseded)` (returns `Data[fid][site]` with `dataList`/`dutList`), `deps.correlation.align_on_dut` / `correlation_stats`, Task 3 chart API.
- Produces:
  - ctx keys: `"_corrB": bTuple | None`, `"_corrBCache": dict[int, dict]` (head → B's getTrendChartData result; lazy).
  - Factory branch behavior per `(aTuple, head)` work item: fetch A; fetch B once per head into the cache; join per `(fid, site)` with `align_on_dut`; build `CorrelationChart`; `validData` → `setShowDutSignal(self.signals.showDutDataSignal_TrendHisto)` / `setExcludeDutSignal(self.signals.excludeDutDataSignal_TrendHisto)` (same `(fid, dutIndex)` payload shape as Trend) and append one stats row to `self._correlationStatsRows` (Task 6 consumes).
  - `self._correlationStatsRows: list[tuple[str, CorrStats]]` reset in `clearCurrentTab(tab.Correlate)` and at batch start.

- [ ] **Step 1: Write the failing tests** — with a stubbed `data_interface` whose `getTrendChartData` counts calls per testTuple:

```python
def test_b_fetched_once_for_many_pairs(main_window_module, monkeypatch): ...
    # 3 A tests × B: assert getTrendChartData called once for the B tuple, 3× for A tuples
def test_no_a_selection_builds_nothing(main_window_module): ...
    # combo set, zero tests selected → no chart objects, no exception
def test_stats_rows_appended_per_pair(main_window_module): ...
    # after build: len(w._correlationStatsRows) == 3, each CorrStats
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Implement** — factory `elif tabType == tab.Correlate:` branch exactly per the Produces contract; `updateTabContent` Correlate path sets `selTests = self.getSelectedTests()`, seeds `ctx` keys and resets `_correlationStatsRows`; skip the work item when `ctx["_corrB"]` is `None`; per-pair stats from `correlation_stats(a, b)` with pair label `f"{numA} {nameA} × {numB} {nameB}"` (+ `f" · H{head}"` when multiple heads).
- [ ] **Step 4: Run to verify pass**; `tests/test_chart_build_batching.py` stays green (chunking untouched).
- [ ] **Step 5: Commit** — `git commit -am "feat(ng): correlation chart build with cached B fetch"`

### Task 6: Stats rows into `BinWaferTableModel`

**Files:**
- Modify: `STDF-Viewer.py` — `updateStatTableContent` Correlate branch replacing the `#TODO` at `:2218-2220`; call the refresh from the batch-completion hook (the site that clears `_chartBuildActive`, see `tests/test_chart_build_batching.py` for observable behavior).
- Test: `tests/test_correlation_tab.py`

**Interfaces:**
- Consumes: `self.bwmodel` API as the Bin branch uses it (`setContent(rows)`, `setColumnCount`, `setHHeader`, `setVHeader`, `setColorDict`, `layoutChanged.emit`) — rows are tuples `("text", -1, False)`.
- Produces: table columns `["n", "Pearson r", "Spearman ρ", "slope", "intercept"]`; one row per pair; VHeader = pair labels; NaN coefficients render as `"—"`; n as plain int; floats via `ss.getSetting().getFloatFormat()`.

- [ ] **Step 1: Write the failing test:**

```python
def test_stats_row_formats_degenerate_as_emdash(main_window_module):
    w = make_window(main_window_module)
    w._correlationStatsRows = [("1 Cont_VDD × 7 Freq_Core",
                                CorrStats(n=5, pearson=float("nan"), spearman=0.9,
                                          slope=0.31, intercept=-2.7))]
    w.updateStatTableContent(tab.Correlate)
    # row 0: "5", "—", "0.9", "0.31", "-2.7" — read back via bwmodel.content
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Implement** the branch (guard: empty rows → clear table, skip model swap) and the batch-completion refresh call.
- [ ] **Step 4: Run to verify pass** + full suite.
- [ ] **Step 5: Commit** — `git commit -am "feat(ng): correlation stats rows in the statistics table"`

# Correlation Tab — Design Spec (issue #54)

Date: 2026-12-19 · Status: draft for approval · Reference board: Excalidraw
"Correlation tab design — issue #54" (245-element UI mock; layout below is
authoritative, the board is a visualization).

## Intent and why

The `Correlate` tab is a built-but-hidden view: the tab exists with an icon
(`STDF-Viewer.py:982`), is registered in `tab_dict` (`STDF-Viewer.py:399`),
and its stats branch is a `#TODO` stub (`STDF-Viewer.py:2218-2220`). Users
who want to know "does this DC value track that AC value?" — final test vs
wafer sort, bench vs handler, DC vs AC — currently export to Excel and build
a scatter by hand, every time.

This spec finishes the tab: an interactive two-test value scatter with
Pearson/Spearman coefficients, an OLS overlay, and the standard pick-mode.
It pairs values **within one run** (same file, head, site); cross-run
studies are the documented follow-up above. It complements (does not
replace) the exporter's Test Correlation Map
(`deps/exporter/worksheets/test_correlation.py`), which answers the
*co-failure* screening question over all tests; this view answers the
*value-tracking* drill-down for chosen pairs, interactively.

## Goals

- Select many "A" tests at once and compare each against one "B" test:
  one chart per A test (A1×B, A2×B, A3×B …), riding the existing chunked
  chart-build queue.
- Per pair: matched-DUT scatter (X = A value, Y = B value), one panel per
  file inside each chart, Trend-style.
- Stats row per pair: n, Pearson r, Spearman ρ, OLS slope, OLS intercept —
  in the bottom statistics table, replacing the `#TODO` stub.
- A = B (same test picked in both slots) works as the **self-consistency
  view**: with the same-run join every DUT pairs with itself, so the panel
  is the y = x diagonal with r ≡ 1 — a sanity check, not a study; the
  dashed y = x identity line serves it.
- Hover tip and rectangle pick-mode behave like Trend: DUT data display and
  DUT exclusion come free from the existing signals.

## Non-goals (this spec, explicitly)

- N×M grids (group of A vs group of B). The N×1 shape is the ruled design;
  an "A list" combo is a future additive change if ever requested.
- Enabling `Correlation_cb` / the "Correlation" export sheet — follow-up
  task once the view ships.
- **Cross-run / cross-file / cross-head value matching** (final-test vs
  wafer-sort, bench vs handler): `dutIndex` is a per-`(file, head, site)`
  record counter (`deps/rust_stdf_helper` record tracker), so pairing parts
  across runs requires the PART_ID / wafer-XY supersede key
  (`deps/dut_supersede.py`) and a panel redesign. Documented candidate
  follow-up feature, not this one.
- Porting the exporter's co-failure matrix into the GUI, or an all-pairs
  Pearson matrix anywhere (exporter follow-up idea, not this spec).
- Confidence intervals / significance tests for r, ρ.

## Anti-goals (would count as failure)

- Any change that regresses Trend/Histo/Bin/Wafer pick-mode or the
  chunked-build invariants (issue #46, `tests/test_chart_build_batching.py`).
- Fetching B's data once per pair (the 2N mistake) — see the caching rule.
- Blocking the GUI on a large selection — everything rides `_startChartBuild`.
- New third-party dependencies (no scipy — it is not in
  `pyproject.toml` dependencies; Spearman is numpy-only).

## Constraints

- Python 3.13, PyQt5 + pyqtgraph 0.13.7, numpy ≥ 2.3.
- Ruff: `deps/**/*.py` at line-length 100, target py313.
- User-visible strings wrapped in `self.tr(...)` / `tr(...)` per house style.
- Chart classes live in `deps/ChartWidgets.py` (established home of
  TrendChart / BinChart / WaferMap); do not split the file in this feature.
- Tests are flat files in `tests/` (pytest, `pythonpath = ["."]`); Qt-level
  tests have precedent (`tests/test_wafer_merge_ui.py`).
- Line numbers below are from branch `chore/quality-makefile` @ ef88896;
  expect drift, the identifiers are the anchor.

## UX — the ruled design (user ruling, 2026-12-19)

- The **Test Selection list stays ACTIVE on the Correlate tab** (unlike
  Bin). Every test checked there is an "A" (X axis). The SearchBox and
  Clear button work as on Trend.
- **One combo box in the tab's picker bar selects "B" (Y axis)**, fed from
  `completeTestList` (all tests in the database, same items/order as the
  test list model). The combo deliberately includes tests that are also
  selected in the list — A = B must be reachable.
- Picker bar also carries: `y = x line` checkbox (default on) and
  `fit line` checkbox (default on). Scatter dots are **always colored by
  site**: panels are one per file (Trend precedent), so a color-by-File
  switch would be meaningless inside single-file panels — dropped (agent
  call, 2026-12-19; revisit only if cross-run matching ever lands).
- Chart units: `product(selTests, selHeads)` exactly like Trend
  (`STDF-Viewer.py:2061`), one `CorrelationChart` per (A test, head), with
  one panel per selected file inside each chart. Charts sorted by test
  number, not selection order.
- Stats table: one row per chart unit — columns: Pair (A × B), n,
  Pearson r, Spearman ρ, slope, intercept. Head shown in the Pair cell when
  more than one head is selected. Reuse `BinWaferTableModel` in the
  Correlate branch of `updateStatTableContent`.
- Empty state: no A tests selected → the same behavior Trend shows for an
  empty selection; the B combo alone draws nothing.
- Selection of sites/heads/files/exclusions/supersede mode reuses the
  shared selection panel unchanged; any change rebuilds via the existing
  `onSelect` flow.

## Data model and join

- **Join-semantics ruling** (agent call, 2026-12-19, following issue #54's
  sketch mechanics and the list-driven N×1 UX ruling): A and B values pair
  strictly **within the same `(fid, head, site)`** — one fetch per test,
  inner join on `dutIndex`. Cross-run matching is the non-goal above.
- Join key: `(fid, head, site, dutIndex)`. A DUT is in a pair's population
  iff it has a valid (non-NaN, flag-valid) value in **both** tests; the
  fetchers' own validity filtering (`getTrendChartData` path: NaN mask,
  flags, exclusion, supersede mode) is authoritative — do not re-derive it.
- **Caching rule:** B is the same in every pair. Per chart-build batch,
  fetch B's per-(fid, site) vectors **once** per (head, fid, site) and hold
  the cache in the build ctx; each A_i joins against it. A pair costs one
  A fetch + one join, never a second B fetch.
- Per panel the joined payload is three aligned arrays: A values, B values,
  DUT indices (needed for hover and pick-mode). Suggested ctx entry shape
  (builder may adjust internals, not semantics):
  `data[fid][site] = (aVals, bVals, dutIdxs)`.
- Repeated test numbers (MPR/PMR) are distinct selectable tests, same as
  the Trend tab handles them.

## Math — pure, Qt-free, new module `deps/correlation.py`

(numpy only; no Qt imports so tests run without QApplication)

- `CorrStats` dataclass: `n: int`, `pearson: float`, `spearman: float`,
  `slope: float`, `intercept: float` — coefficients are NaN when undefined.
- `correlation_stats(a: np.ndarray, b: np.ndarray) -> CorrStats`:
  - Pearson r: standard formula over finite values.
  - Spearman ρ: Pearson over **average ranks** (ties share the mean rank —
    implement in numpy; no scipy).
  - OLS: `slope = Σ(x−x̄)(y−ȳ) / Σ(x−x̄)²`, `intercept = ȳ − slope·x̄`.
    (This corrects issue #54's "B = a + r·A" shorthand, which only holds
    on standardized axes.)
  - Degenerate cases return `n` with NaN coefficients: n < 2, or zero
    variance in either vector (a constant/clamped test).
- `align_on_dut(a_duts, a_vals, b_duts, b_vals) -> (a, b, duts)`:
  intersect DUT indices, return the three aligned arrays (pure; the GUI
  passes the fetcher's `dutList`/`dataList` pairs for one (head, fid, site)).
- A degenerate pair (NaN coefficients) draws the scatter with **no fit
  line** and reports `n` in the stats row with em-dashes for the
  coefficients; `validData` stays False only when the population is empty.

## View

- `CorrelationChart(GraphicViewWithMenu)` in `deps/ChartWidgets.py`,
  modeled on `TrendChart`: title = `"{A_num} {A_name} × {B_num} {B_name}"`
  (append `" — Head {h}"` when more than one head is selected), per-file
  panels in a plot grid, file labels via `ClickableText` like
  `TrendChart.addFileLabel`.
- `CorrelationViewBox(TrendViewBox)`: scatter panels. **Pick-mode caveat
  (the one non-obvious constraint):** `TrendViewBox` recovers DUTIndex from
  the x coordinate, which is meaningless here — x is the A *value*.
  Override `getSelectedDataForDutTable()` following the
  `WaferViewBox.owners` precedent (`deps/ChartWidgets.py:938`): build
  `{(x, y): dutIndex}` from the exact drawn arrays at draw time and resolve
  selections through it. Returned pairs stay `(fid, dutIndex)` so
  `showDutData` / `excludeDuts` signals work unchanged. Coordinates may
  collide (quantized/discrete tests put two DUTs on one point): the map is
  `{(x, y): list[dutIndex]}` and a selection at a shared coordinate
  resolves to **all** DUTs at it.
- Hover tip: `DUT {d} · Site {s}` + both values, formatted with
  `ss.getSetting().getFloatFormat()`.
- Lines per panel: dashed identity y = x (only meaningful when A and B are
  in the same units — draw it always, the toggle is the user's escape
  hatch), solid OLS fit when coefficients are defined. Reuse the
  `CHART_PENS` palette styles; exact pens are the builder's choice.
- Axis labels: test names, same labeling convention as the Trend y-axis.

## Enablement wiring

- `STDF-Viewer.py:447`: `setTabVisible(tab.Correlate, True)` (PPQQ stays
  hidden).
- `STDF-Viewer.py:1812`: keep Bin in the list-disable check, remove
  Correlate from it.
- `STDF-Viewer.py:2041`: keep Bin in the fake single-test `selTests` line,
  remove Correlate from it (Correlate uses `getSelectedTests()`).
- `updateTabContent` / batch ctx: Correlate joins the dispatch the same way
  Trend/Histo/Bin/Wafer do; `updateStatTableContent` Correlate branch
  replaces the stub at `STDF-Viewer.py:2218-2220`.
- Tab icon already registered (`STDF-Viewer.py:982`); `tab_dict` entry and
  `clearCurrentTab` membership already exist (`STDF-Viewer.py:399`, `:2728`).

## What's left to the builder

- Exact pens/colors for fit and identity lines; legend construction.
- Picker-bar widget construction (follows the
  `_buildTemperatureSelectionUI` group-box/layout pattern in
  `STDF-Viewer.py`; the correlation_tab currently carries only
  `scrollArea_correlation` + `verticalLayout_correlation`).
- Internal batch-ctx structure for the B cache, within the caching rule's
  semantics.
- Test file names beyond the pinned `tests/test_correlation_math.py` (pure
  math + align) — suggest `tests/test_correlation_tab.py` for the UI wiring
  following `test_wafer_merge_ui.py` patterns.
- Exporter untouched in this feature.

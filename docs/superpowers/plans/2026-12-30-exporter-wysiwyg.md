# Exporter WYSIWYG Refactor (#102) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Excel report reads its DUT-level filters from the main window's Filters panel (WYSIWYG), and the exporter collapses from a 3-page wizard to the approved single-page dialog (strip · test picker · wafer chips · sheet grid · path · Confirm).

**Architecture:** Keep the `rinfo` tuple as the generator contract but append one trailing `dut_flags: dict` (supersede/result flags, built from live window getters at Confirm) because the engine (`report_core`'s Overview block) must not import UI or window state. `ReportingMixin` swaps its settings reads for the window's live getters (`getSupersedeMode/getResultMode/isExcludeAborted/isMatchWaferXY/getCheckedTemperatures`) — the progress dialog is modal, so live reads cannot tear mid-export. The dialog-local File/Head/Site grids, DUT-mode/result groups and temperature group are deleted; tests and wafers stay dialog-local per the ruled contract.

**Tech Stack:** PyQt5 (Qt5 enum names), pydantic settings (`GeneralConfig`), pytest offscreen suite, xlsxwriter exporter engine (unchanged).

**Spec:** `docs/superpowers/specs/2026-12-29-export-menu-design.md` (approved; v3 mockup embedded on #102). Contract: DUT filters = window; tests + wafers = dialog (default all); sheets + path = dialog.

## Global Constraints

- Gates after every task: `uv run pytest -q` green; `make check` (test floor 85 % on `deps/exporter`, ruff, pylint ≥ 10.0, pyright 0 errors) green at Task 6; exporter-only tasks run `uv run pytest tests/exporter -q` (907 tests must stay green).
- PyQt5 enum names (`Qt.ItemDataRole.DisplayRole`, not Qt6). New E1101s need targeted inline disables (astroid).
- The engine layer (`deps/exporter/`) never imports `deps/ui` or the window — the only DUT-flag transport into the engine is the `rinfo` tuple.
- `-1` in a sites list means "All sites" (both window getter and fetchers already agree); an empty files/heads/sites list means "no rows" everywhere — do NOT add an "empty = all" fallback.
- Classic (non-modern) exports keep today's behavior: no DUT-level filtering (the `_export*` helpers return `None` when `modern_export` is off).
- New files get the house GPL header box; Conventional Commits cite `(issue #102)`; user-facing changes go to `CHANGELOG.md` `[Unreleased]`.
- Never block the Qt event loop: no new fetches outside the existing `waitFor*` handshake.

## Review Focus

1. **Every-DUT-filter-unchecked window** (files/sites/heads all unchecked): export must start and produce a valid report with zero data rows — like the empty charts. Test: Task 5.
2. **Old config files** carrying the retired keys (`"Hide Remeasured"`, `"DUT Result Filter"`, …): app must start with defaults, no load error. Test: Task 6.
3. **Window radio flipped between two consecutive exports**: second export reflects the new mode (live reads, no stale settings). Test: Task 2.
4. **Wafer picker on a merged session**: `(Merged)` chip exists only for WAFER_IDs spanning >1 window-checked file; wafers of unchecked files are absent. Test: Task 4.
5. **Translator sweep**: removed widget names must not survive in `changeLanguage` wiring (`STDF-Viewer.py:507-549`) or translators. Check: Task 4.

---

### Task 1: `CurrentViewStrip` widget + window summarizer

**Files:**
- Create: `deps/ui/current_view_strip.py`
- Test: `tests/test_current_view_strip.py`

**Interfaces:**
- Produces: `summarize_window_state(win) -> dict` with keys `{"population": [str, …], "modes": [str, …]}` — population chips for files/sites/heads/temps (temps omitted when `win.getCheckedTemperatures()` returns `None`; a fully-unchecked group renders e.g. `"Sites: none"`), modes only when active (`Latest Only` when `win.getSupersedeMode() is SupersedeMode.LATEST_ONLY`, `Fail only`/`Pass only` from `win.getResultMode()`, `Exclude Aborted` when `win.isExcludeAborted()`). `class CurrentViewStrip(QtWidgets.QWidget)` with `set_summary(summary: dict) -> None` (renders chips as styled labels: gray `#2a3038` population, accent modes) and a fixed caption label "Follows the Filters panel — change filters in the main window". Object names: `currentViewStrip`, `stripChips`, `stripCaption` (theme styling lands in Task 4).

- [ ] **Step 1: Write the failing tests** — offscreen (`QT_QPA_PLATFORM` is set by `tests/conftest.py`): stub window = `SimpleNamespace(getCheckedFiles=lambda: [0, 1, 2], getCheckedSites=lambda: [-1], getCheckedHeads=lambda: [0], getCheckedTemperatures=lambda: None, getSupersedeMode=lambda: SupersedeMode.LATEST_ONLY, getResultMode=lambda: ResultMode.FAIL_ONLY, isExcludeAborted=lambda: False)`. Assert `summarize_window_state(stub)` == `{"population": ["3 files · merged"→ actual: "3 files", "All sites", "1 head"], "modes": ["Latest Only", "Fail only"]}` (pin exact strings: files chip is `f"{n} files"` / `f"{n} files · merged"` when >1 — merger detection is NOT in scope, plain count; sites: `[-1]` → `"All sites"`, else `"Sites 0–3"` style ranges; heads similar). Assert `strip.set_summary(...)` creates one label per chip with the chip text, caption text exact, and `modes` chips carry property `class="mode"`.
- [ ] **Step 2: Run** `uv run pytest tests/test_current_view_strip.py -v` — expect FAIL (module missing).
- [ ] **Step 3: Implement** the module (QWidget + two helper builders; no theme QSS yet; GPL header box).
- [ ] **Step 4: Run** — PASS.
- [ ] **Step 5: Commit** `feat(ui): CurrentViewStrip widget + window summarizer (issue #102)`.

### Task 2: `ReportingMixin` reads live window state

**Files:**
- Modify: `deps/reporting.py:22-152` (`_exportLatestExclusion`, `_exportResultExclusion`, `_exportResultMode`, `_exportManualExclusions`, `_exportTemperatureExclusion:113`, `getTemperatureSelectionForReport:140`, `_exportKeepAll:142`)
- Test: `tests/test_export_filters_wysiwyg.py` (new)

**Interfaces:**
- Consumes: window getters `getSupersedeMode/isMatchWaferXY/getResultMode/isExcludeAborted/getCheckedTemperatures` (existing, `deps/panel/filters_panel.py`), `DataInterface.getLatestOnlyExclusions/getResultExclusions/getTemperatureExclusions/getManualDutExclusions` (existing, signatures in recon).
- Produces: same signatures/return contracts as today (`dict | None`); the module-level import gains `SupersedeMode` (from `deps.dut_supersede`, next to `ResultMode`).

Behavior swaps (exact):
- `settings.gen.hide_remeasured` → `self.getSupersedeMode() == SupersedeMode.LATEST_ONLY`; `settings.gen.match_wafer_xy` → `self.isMatchWaferXY()` (in `_exportLatestExclusion`; keep the `modern_export` + `data_interface` None-guards).
- `_exportKeepAll`: → `self.getSupersedeMode() == SupersedeMode.KEEP_ALL` (keep `modern_export`/`data_interface` guards; drop `hide_remeasured`/`keep_all_runs` reads).
- `_exportResultMode`: settings `result_filter` string → `self.getResultMode()` (returns `ResultMode` directly; delete the string mapping).
- `_exportResultExclusion`: `settings.gen.exclude_aborted` → `self.isExcludeAborted()`.
- `_exportManualExclusions`: drop the `settings.gen.export_manual_exclusions` gate — apply whenever the manual-exclusion stamp is active (read the body first; keep its stamp/None semantics).
- `self.exporter.getSelectedTemperatures()` (lines 113 and 140) → `self.getCheckedTemperatures()` (`None` = inactive — same contract the callers already handle).

- [ ] **Step 1: Failing tests** — stub host `class _Host(ReportingMixin)` supplying the getters as lambdas + `data_interface = MagicMock()` + whatever stamp attr the manual body reads; assert each swap: LATEST_ONLY → `getLatestOnlyExclusions(fids, match_wafer_xy=<cb>)` called; KEEP_ALL → `_exportKeepAll()` True; `resultPass` → `_exportResultMode()` is `ResultMode.PASS_ONLY` and `getResultExclusions(..., exclude_aborted=<cb>)` args match; temps → `getTemperatureExclusions` receives `getCheckedTemperatures()`'s list; manual applied with toggle-state irrelevant.
- [ ] **Step 2: Run** — FAIL (reads settings today).
- [ ] **Step 3: Implement** the swaps.
- [ ] **Step 4: Run** new + `uv run pytest tests/exporter tests/test_dut_supersede.py -q` — PASS (existing exporter tests stub these paths; any that assert settings-driven behavior get updated in this task).
- [ ] **Step 5: Commit** `refactor(exporter): DUT-level export filters read the window's live state (issue #102)`.

### Task 3: `dut_flags` rides `rinfo`

**Files:**
- Modify: `deps/ui/dialogs/uic_stdExporter.py:223-232` (classic `__init__` unpack), `:1918-1927` (`start()` rinfo build), `deps/exporter/generator.py:410-433` (Overview block)
- Test: `tests/exporter/test_generator.py`, `tests/exporter/test_generator_dut.py` (fixture updates), `tests/test_report_dialog_layout.py` (flags assertions land in Task 5 — here only fixture shape)

**Interfaces:**
- Produces: `rinfo` is now a **9-tuple** ending in `dut_flags: dict` with EXACT keys `hide_remeasured: bool, keep_all_runs: bool, match_wafer_xy: bool, result_filter: "all"|"pass_only"|"fail_only", exclude_aborted: bool, manual_exclusions: bool` (values from the live getters; `result_filter` maps `ResultMode.ALL/PASS_ONLY/FAIL_ONLY` → the strings the Overview row already renders). Classic generator exposes `self.dutFlags: dict`; `report_core`'s Overview call reads `self.dutFlags.get(...)` instead of `getSetting().gen.<field>` for those six values (`split_temperature`, `wafer_heat_selected`, `correlation_selected` stay as-is). `manual_exclusions` in flags is `True` (the per-DUT gating `and self._dut210_manual_count > 0` stays in `report_core`).

- [ ] **Step 1: Update fixtures first (failing)** — in `tests/exporter/test_generator.py` `generated`/`generated_multi` and `test_generator_dut.py` builders: append the flags dict to every reportInfo tuple (`{"hide_remeasured": False, …}`; the `hide_remeasured=True` cases at `test_generator_dut.py:296/426/1188/1208` pass `{"hide_remeasured": True, …}`). Run — FAIL (unpack error).
- [ ] **Step 2: Implement** — extend the unpack, build the dict in `start()` from `self.mainUI` getters, swap the six `getSetting().gen.*` reads in `report_core`.
- [ ] **Step 3: Run** `uv run pytest tests/exporter -q` — PASS (907).
- [ ] **Step 4: Commit** `refactor(exporter): dut_flags dict rides reportInfo, engine stops reading DUT settings (issue #102)`.

### Task 4: Dialog rebuild — the approved single page

**Files:**
- Modify: `deps/ui/forms/stdfViewer_exportUI.py` (delete `stackedWidget`/`testPage`/`sitePage` + `previousBtn`/`nextBtn`; `contentPage` gains: strip host layout, tests group (move existing `TestList`/`SearchBox`/`Search`/`Clear`/`Addbutton`/`AddAllbutton`/`Removebutton`/`RemoveAllbutton`/`ExportTestList` widgets verbatim), wafers group (`waferAll`/`waferNone` buttons + `gridLayout_wafer`), `SplitTemperature_cb` moves beside `ModernReport_cb`)
- Modify: `deps/ui/dialogs/uic_stdExporter.py` (delete wizard nav + DUT/temp/site handlers and getters; wire strip + wafer chips; `refreshUI` re-signature; `showUI` refresh)
- Modify: `deps/ui/dialogs/uic_stdExporter.py` theme block — style new buttons via existing `style_neutral_button`/`style_primary_button` (#22)
- Test: `tests/test_report_dialog_layout.py` (rewrite), `tests/test_temperature_ux.py` (exporter-dialog class replaced), `tests/test_hooks.py` (remove `gotoNextPage` + settings-persistence tests), `tests/test_theme.py` (drop nav-button refs)

**Interfaces:**
- Produces (consumed by Task 5): `refreshUI(completeTestList: list, completeWaferList: list) -> None`; `getSelectedWaferTuples() -> list` (tuples from `parseTestString` over checked wafer chips, same shape `getExportWaferTuples` returned; single-entry-all-merged case → `[]` as before); `self.strip: CurrentViewStrip`; `getSelectedContents/getExportTestTuples/getOutPath` unchanged; `showUI()` keeps modal `exec()` + sets `closeEventByThread = False` + refreshes the strip via `summarize_window_state(self.mainUI)`.
- Wafer chips: built in `refreshUI` from `waferListWithMerged(completeWaferList, self.mainUI.getCheckedFiles())` (`deps/SharedSrc.py:1012`), ALL checked by default, `waferAll`/`waferNone` toggle them (same idiom as the old `toggleSite`).

- [ ] **Step 1: Rewrite the layout tests (failing)** — fixture: parent QWidget with `data_interface=None` + getter lambdas; `refreshUI(tests, wafers)`; assert: `nextBtn`/`previousBtn`/`stackedWidget` gone; strip chip labels match the getters; wafer chips = expected list incl. one `(Merged)` entry for an ID spanning two checked files and none for an unchecked file's ID; test picker widgets present on the single page; `SplitTemperature_cb.parentWidget()` is the options row.
- [ ] **Step 2: Run** — FAIL.
- [ ] **Step 3: Form surgery + dialog rewiring** (delete listed handlers/getters: `gotoNextPage`, `gotoPreviousPage`, nav part of `changeBtnStyle`, `toggleSite`, `removeSiteCBs`, `getSelected_FileHeadSite`, `getSelectedTemperatures`, `seedTemperatureSelection`, `_init_result_filter_controls`, `onSupersedeModeChanged`, `onMatchWaferXYToggled`, `onResultModeChanged`, `onExcludeAbortedToggled`, `onManualExclusionsToggled`; keep `onModernToggled`, `onSplitTemperatureToggled`, test-picker handlers, `getSelectedContents`, `getOutPath`).
- [ ] **Step 4: Run** the four test files + `uv run pytest tests -q` — PASS.
- [ ] **Step 5: Translator sweep** — `grep -rn "nextBtn\|previousBtn\|sitePage\|testPage\|dut_selection_group\|dut_result_group\|temperature_selection\|SupersedeLatest_rb\|ResultPass_rb\|ExcludeAborted_cb\|ManualExclusions_cb\|MatchWaferXY_cb\|file_selection\|head_selection\|site_selection" deps/ STDF-Viewer.py --include="*.py"` → zero hits outside this task's deletions; fix `changeLanguage` wiring if named.
- [ ] **Step 6: Commit** `feat(exporter): single-page Export dialog — strip, test picker, wafer chips (issue #102)`.

### Task 5: `start()` + `refreshUI` window-fed rewiring

**Files:**
- Modify: `deps/ui/dialogs/uic_stdExporter.py` (`start()`: sources + validation), `deps/loader.py:156-163` (`refreshUI` call), `deps/ui/dialogs/uic_stdExporter.py:661-667` → (no; `STDF-Viewer.py:661-667` `onExportReport` — keep as-is, quirk documented)
- Test: `tests/test_report_dialog_layout.py` (start-level tests), `tests/test_output_paths.py` (should pass unchanged)

**Interfaces:**
- Consumes: Task 3 flags builder, Task 4 `getSelectedWaferTuples`.
- Produces: `rinfo` sources — `selectedFiles = self.mainUI.getCheckedFiles()`, `selectedHeads = self.mainUI.getCheckedHeads()`, `selectedSites = self.mainUI.getCheckedSites()`, `waferTuples = self.getSelectedWaferTuples()`. Validation: keep ONLY the tests-empty check (when a chart sheet is selected); delete the "File, Head and Site cannot be empty" branch. `totalLoopCnt` math unchanged (it consumes the new lists identically).

- [ ] **Step 1: Failing tests** — dialog with stubbed `mainUI` getters; monkeypatch `progressDisplayer.setReportInfo` to capture `rinfo`; call `start()`; assert lists came from the getters (not dialogs), wafer tuples from chips, flags dict correct; empty-selection case (getters → `[]`) produces `rinfo` with `[]` and NO warning dialog (`QMessageBox.warning` not called).
- [ ] **Step 2: Run** — FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** full suite — PASS.
- [ ] **Step 5: Commit** `feat(exporter): report selections come from the Filters panel state (issue #102)`.

### Task 6: Settings retirement, CHANGELOG, gates

**Files:**
- Modify: `deps/SharedSrc.py:187-204` (remove `hide_remeasured`, `keep_all_runs`, `match_wafer_xy`, `result_filter`, `exclude_aborted`, `export_manual_exclusions` — KEEP `modern_export`, `split_temperature`, sheet toggles)
- Modify: `CHANGELOG.md` (`[Unreleased]` → Changed/Removed entries)
- Test: `tests/test_settings_backcompat.py` (new, tiny)

- [ ] **Step 1: Failing test** — `GeneralConfig` model constructed from a dict containing the six removed aliases + all kept ones loads with defaults for removed, values for kept.
- [ ] **Step 2: Run** — FAIL (fields still exist).
- [ ] **Step 3: Remove the fields; sweep readers**: `grep -rn "hide_remeasured\|keep_all_runs\|match_wafer_xy\|result_filter\|exclude_aborted\|export_manual_exclusions" deps/ tests/ STDF-Viewer.py --include="*.py" | grep -v "dut_flags\|dutFlags\|test_export_filters_wysiwyg"` → only intentional hits (tests' flags dicts, `params.gen.*` test helpers if kept); fix stragglers.
- [ ] **Step 4: `make check`** (all four gates) + `uv run pytest -q` — green.
- [ ] **Step 5: Commit** `refactor(exporter): retire dialog-owned DUT-filter settings (issue #102)` + CHANGELOG in same or follow-up commit `docs(changelog): record exporter WYSIWYG refactor (issue #102)`.

## Self-review notes

- Spec coverage: contract halves (window-fed DUT filters → Tasks 2/5; dialog-local tests+wares → Task 4; sheets/path unchanged → untouched), strip widget → Task 1 (+ spec's "Reusable widget" section: `summarize_window_state` + `set_summary` is the documented contract), engine purity → Task 3, settings retirement → Task 6, #50 path hygiene → already exists (`getOutPath`/`outFileDialog` untouched — verified recon).
- Step scan: no TBD lines; every test step pins exact strings/signatures; implementation steps carry only decisions the tests don't determine (chip styling, form surgery order).
- Type consistency: `dut_flags` key names match between Task 3 Interfaces and Task 5 builder; `refreshUI` 2-arg signature consistent in Tasks 4/5 and `deps/loader.py`.
- Proportion: plan ≈ spec+evidence density, no code transcripts.

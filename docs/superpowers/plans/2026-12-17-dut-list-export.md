# DUT PASS/FAIL List Export Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a Utility-menu action "Export DUT Lists…" that writes machine-readable DUT PASS and FAIL lists (hybrid `#`-preamble + strict CSV body, one row per DUT) from loaded STDF data, so an external tool can re-measure failed DUTs.

**Architecture:** A pure, Qt-free writer module `deps/dut_list_export.py` owns all formatting, scope grouping, counting and file writing. It consumes `DutRecord`s from `deps/dut_supersede.py` (extended with three enrichment fields) and reuses `compute_latest_fid_ranks` + `compute_latest_only_exclusions` for supersession — never `deps/exporter/dedup.py`. A new dialog panel `deps/uic_stdDutListExport.py` collects app state (checked files, records, file info, settings) and runs the writer on a QThread worker (the converter pattern). The `STDF-Viewer.py` hook is ~10 lines.

**Tech Stack:** Python 3.13, PyQt5 (Qt 5.15), stdlib-only writer (no `csv` module — RFC 4180 quoting implemented directly), pytest (offscreen Qt), `uv run pytest`.

**Spec:** `docs/superpowers/specs/2026-12-17-dut-list-export-design.md` (approved 2026-12-17). The spec is normative for the file format; this plan argues from it.

## Global Constraints

- **Fork merge constraint (standing):** fork-owned work = new files + tiny hooks; never rewrite upstream files in place. `STDF-Viewer.py` edits are limited to the import line, the Utility-menu hook and the handler, each marked `# fork(falbany):`. Never edit generated UI files (`deps/ui/*.py`) or `deps/rust_stdf_helper/` (frozen — no Rust, no new SQL).
- `deps/dut_supersede.py` is **fork-owned** (all four commits by falbany, added post-fork) — extending it is allowed. `deps/exporter/` is upstream — untouched by this feature.
- **File content is always English** (column names, Result values) regardless of UI language. UTF-8 without BOM, LF line endings, dot decimal separator, no thousands separators, no units in values, RFC 4180 quoting, empty cell = unknown (never `N/A`/`-`/`0` stand-ins).
- **Column order is fixed** (15 columns, `Result` last); within major version 1.0 names/order never change; new columns are appended after `Result`. Consumers map by header name.
- **Preamble key order is fixed** (see Task 2); `#STDF-DUT-LIST 1.0` is always line 1.
- **Supersession** comes only from `deps/dut_supersede.py`: `compute_latest_fid_ranks(file_dates, force_merge_order=merge_mode)` + `compute_latest_only_exclusions(records, selected_fids, fid_ranks, match_wafer_xy)`. `match_wafer_xy` is the **persisted** setting `getSetting().gen.match_wafer_xy` (never the GUI checkbox). Temperature-scoped keys come for free from the machinery.
- **Checked files only:** the export covers `getCheckedFiles()` (STDF-Viewer.py:1194), never the whole database.
- **Result classification:** superseded → `SUPERSEDED` (never written to any list); else `Flag & 24 == 0` → `PASS`, `Flag & 24 == 8` → `FAIL`, otherwise `UNKNOWN`. FAIL list = `Result ∈ {FAIL, UNKNOWN}`; PASS list = `Result = PASS`.
- **Counting invariants:** `#TotalDUT == #PassDUT + #FailDUT + #UnknownDUT`; `#Rows` = exact data rows of the file; in a FAIL file `#Rows == #FailDUT + #UnknownDUT`, in a PASS file `#Rows == #PassDUT`.
- **File naming:** `DUTLIST_<WAFER_ID>_<PASS|FAIL>.csv` (Wafer scope), `DUTLIST_<source-stem>_<PASS|FAIL>.csv` or `DUTLIST_FID<fid>_<PASS|FAIL>.csv` (STDF scope), `DUTLIST_ALL_<PASS|FAIL>.csv` (All scope).
- `#Generator` uses `deps.app_version.currentVersion()` — never a hardcoded version.
- **No new transDict keys:** the repo has no `.ts` sources or `.qm` generator, so new UI strings are `tr()`-wrapped and render English until translations are recompiled out-of-repo. zh_CN translation is deferred (flagged builder call).
- Tests: `uv run pytest` (`pythonpath = ["."]`, `testpaths = ["tests"]`); Qt tests set `os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")` **before** PyQt5 imports; `qapp` fixture pattern `QtWidgets.QApplication.instance() or QtWidgets.QApplication([])`.
- Commit style follows the branch history: `feat(ng): …`, `test(ng): …`, `docs(ng): …`.

## Review Focus

Input classes the spec implies but no single task's happy-path covers — each is pinned by a named test in the owning task:

- **PartTXT containing commas, quotes or newlines** must round-trip through RFC 4180 quoting (`pandas.read_csv(comment='#')` reads it back). → `test_csv_line_quotes_commas_and_doubles_quotes`, `test_dut_row_quotes_part_text` (Task 2).
- **Excluding a die's latest measurement must not resurrect an older run** (supersede-first ordering). → `test_excluding_latest_does_not_resurrect_older` (Task 3).
- **Merge-mode provenance:** several `#SourceFile` lines share one Fid; `FileID` column = group Fid; STDF-scope naming falls back to `DUTLIST_FID<fid>`; multi-subfile `file_paths` never crash. → `test_merge_mode_source_files_share_fid`, `test_stdf_scope_merge_mode_naming` (Task 3), end-to-end in Task 4.
- **Degenerate selections:** no checked files, no wafer DUTs in Wafer scope, or neither list checked → zero files written, no crash, clear dialog message. → `test_empty_scope_writes_nothing` (Task 3), dialog-disable tests (Task 5).
- **Lot/Product/Node disagreement or absence** across checked files → the key is omitted, never emitted with a wrong or partial value. → `test_agreeing_value_omits_on_disagreement` (Task 3).
- **UNKNOWN folded into FAIL:** every FAIL-file row has `Result ∈ {FAIL, UNKNOWN}` and `#Rows == #FailDUT + #UnknownDUT`; `SUPERSEDED` never appears in any written row. → `test_fail_list_contains_unknown_not_superseded` (Task 3).

## File Structure

| File | Status | Responsibility |
|------|--------|----------------|
| `deps/dut_supersede.py` | modify (fork-owned) | `DutRecord` gains `part_text` / `tests_executed` / `test_time_ms`; `parse_dut_record` consumes slots 2/4/5 |
| `deps/dut_list_export.py` | **create** (pure, no Qt) | formatting layer, preamble builder, scope planning, counting, orchestration `export_dut_lists`, file writing |
| `deps/DataInterface.py` | modify (tiny fork hook) | public `getDutRecords()` accessor over the existing cache |
| `deps/uic_stdDutListExport.py` | **create** (Qt) | dialog panel: scope combo, PASS/FAIL checkboxes, output dir, Export, progress; arg collection; QThread worker |
| `STDF-Viewer.py` | modify (~10-line hook) | import + Utility-menu action + handler |
| `tests/test_dut_supersede.py` | modify | enrichment-field tests + `make_full_row` parameterisation |
| `tests/test_dut_list_export.py` | **create** | pure writer unit tests (byte-level) |
| `tests/test_dut_list_export_db.py` | **create** | real-DB integration tests (real `DataInterface` + Rust fetcher) |
| `tests/test_dut_list_export_dialog.py` | **create** | offscreen dialog tests |

---

### Task 1: Extend `DutRecord` with the three enrichment fields

**Files:**
- Modify: `deps/dut_supersede.py` (dataclass at :62-81, `parse_dut_record` at :220-252)
- Test: `tests/test_dut_supersede.py` (`make_full_row` at :30)

**Interfaces:**
- Consumes: nothing (first task).
- Produces (used by Tasks 2–4):
  - `DutRecord.part_text: str | None = None`
  - `DutRecord.tests_executed: int | None = None`
  - `DutRecord.test_time_ms: int | None = None`
  - `_parse_test_time_ms(value: Any) -> int | None` (module-private)
  - `make_full_row(..., part_text: str = "", tests_executed: int = 10, test_time: str = "12 ms")` — new optional parameters, existing defaults keep every current call site working.

The 11-slot row contract (from `DatabaseFetcherRust.getFullDUTInfoFromDutArray`, deps/DatabaseFetcherRust.py:399): slot 0 fid, 1 part_id, **2 part_text**, 3 head-site, **4 tests_executed (int or None)**, **5 test_time (`"N ms"` string or None)**, 6 hbin, 7 sbin, 8 wafer_id, 9 xy, 10 dut_flag. `parse_dut_record` currently ignores slots 2/4/5; this task stops ignoring them.

- [ ] **Step 1: Extend `make_full_row` and write the failing tests**

In `tests/test_dut_supersede.py`, add parameters `part_text: str = ""`, `tests_executed: int = 10`, `test_time: str = "12 ms"` to `make_full_row` and use them for slots 2/4/5 (replacing the hardcoded `"", 10, "12 ms"`). Then add:

```python
class TestDutRecordEnrichment:
    def test_parse_dut_record_carrys_enrichment_fields(self):
        row = make_full_row(part_text="Lot 42, rev A", tests_executed=152, test_time="340 ms")
        rec = parse_dut_record(0, 1, row)
        assert rec.part_text == "Lot 42, rev A"
        assert rec.tests_executed == 152
        assert rec.test_time_ms == 340

    def test_empty_part_text_is_none(self):
        rec = parse_dut_record(0, 1, make_full_row(part_text=""))
        assert rec.part_text is None

    def test_missing_test_time_is_none(self):
        rec = parse_dut_record(0, 1, make_full_row(test_time=None))
        assert rec.test_time_ms is None

    def test_unparseable_test_time_is_none(self):
        rec = parse_dut_record(0, 1, make_full_row(test_time="abc"))
        assert rec.test_time_ms is None

    def test_defaults_keep_existing_call_sites_working(self):
        rec = parse_dut_record(0, 1, make_full_row())
        assert (rec.part_text, rec.tests_executed, rec.test_time_ms) == (None, 10, 12)
```

(Import `parse_dut_record` alongside the existing imports from `deps.dut_supersede`.)

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_dut_supersede.py::TestDutRecordEnrichment -v`
Expected: FAIL — `TypeError: parse_dut_record() unexpected keyword` / assertion errors on the new fields (they don't exist yet).

- [ ] **Step 3: Implement the fields and the slot parsing**

In `deps/dut_supersede.py`:

1. Append to the `DutRecord` dataclass (after `temperature`, all defaulted so every existing construction stays valid):

```python
    part_text: str | None = None  # PRR slot 2 — for DUT-list export enrichment
    tests_executed: int | None = None  # PRR slot 4 (TestCount)
    test_time_ms: int | None = None  # PRR slot 5 ("N ms") parsed to int
```

2. Add next to the other `_parse_*` helpers:

```python
def _parse_test_time_ms(value: Any) -> int | None:
    """Parse the SQL-formatted ``"N ms"`` TestTime slot; None when absent/unparseable."""
    if value is None:
        return None
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if isinstance(value, str):
        text = value.strip()
        if text.endswith(" ms"):
            text = text[: -len(" ms")].strip()
        try:
            return int(text)
        except ValueError:
            return None
    return None
```

3. In `parse_dut_record`, extend the `DutRecord(...)` construction with:

```python
        part_text=str(info[2]) if len(info) > 2 and info[2] else None,
        tests_executed=int(info[4]) if len(info) > 4 and info[4] is not None else None,
        test_time_ms=_parse_test_time_ms(info[5] if len(info) > 5 else None),
```

(`build_dut_records` needs no change — it `replace()`s only `temperature`.)

- [ ] **Step 4: Run the tests and the whole supersede suite**

Run: `uv run pytest tests/test_dut_supersede.py -v`
Expected: all PASS (new class + every existing test unchanged).

- [ ] **Step 5: Commit**

```bash
git add deps/dut_supersede.py tests/test_dut_supersede.py
git commit -m "feat(ng): carry PartText/TestsExecuted/TestTime in DutRecord for the DUT-list export"
```

---

### Task 2: Pure writer — formatting layer

**Files:**
- Create: `deps/dut_list_export.py`
- Test: `tests/test_dut_list_export.py`

**Interfaces:**
- Consumes: `DutRecord` (Task 1), `deps.temperature.format_temperature_label` (existing, deps/temperature.py:168 — `25.0 → "25"`, `25.5 → "25.5"`), `deps.app_version.currentVersion` (existing).
- Produces (used by Tasks 3–5):
  - `FORMAT_MARKER = "#STDF-DUT-LIST 1.0"`
  - `COLUMNS: tuple[str, ...]` — the 15 names in spec order: `DUT, FileID, PartID, PartTXT, Temperature_C, HWBin, SWBin, WaferID, X, Y, Head, Site, TestsExecuted, TestTime_ms, Result`
  - `RESULT_PASS = "PASS"`, `RESULT_FAIL = "FAIL"`, `RESULT_UNKNOWN = "UNKNOWN"`, `RESULT_SUPERSEDED = "SUPERSEDED"`
  - `format_cell(value: str | int | float | None) -> str` — `None → ""`; `float → format_temperature_label(value)`; `int → str(value)`; `str → value` unchanged.
  - `csv_line(fields: Sequence[str | int | float | None]) -> str` — RFC 4180: a field is quoted when it contains `,` `"` `\r` or `\n`; internal `"` doubled; joined with `,`; no trailing newline.
  - `dut_row(rec: DutRecord, result: str) -> str` — `csv_line` of the 15 fields in `COLUMNS` order: `rec.dut_index, rec.fid, rec.part_id, rec.part_text, rec.temperature, rec.hbin, rec.sbin, rec.wafer_id, rec.x, rec.y, rec.head, rec.site, rec.tests_executed, rec.test_time_ms, result`.
  - `build_preamble(*, list_type: str, scope: str, source_files: Sequence[tuple[int, str]], lot_id: str | None, product_id: str | None, node: str | None, hide_remeasured: bool, exclusions: int, counts: Mapping[str, int], rows: int, generated: str, generator: str) -> list[str]` — `counts` carries keys `TotalDUT/PassDUT/FailDUT/UnknownDUT/SupersededDUT`.
  - `render_file(*, list_type, scope, source_files, lot_id, product_id, node, hide_remeasured, exclusions, counts, rows, generated, generator) -> str` — `"\n".join(preamble + [",".join(COLUMNS)] + rows) + "\n"`.

Preamble key order (fixed; `lot_id`/`product_id`/`node` omitted when `None`):

```
#STDF-DUT-LIST 1.0
#ListType=<PASS|FAIL>
#SourceFile=<fid>:<filename>        (repeatable, in source_files order)
#LotID=<v>  #ProductID=<v>  #Node=<v>
#Generated=<UTC ISO 8601, e.g. 2026-12-17T14:03:11Z>
#Generator=STDF-Viewer-NG <currentVersion()>
#Scope=<Wafer:<WAFER_ID>|STDF:<fid>|All>
#HideReMeasured=on|off
#Exclusions=<n>
#TotalDUT=<n> #PassDUT=<n> #FailDUT=<n> #UnknownDUT=<n> #SupersededDUT=<n>
#Rows=<n>
```

- [ ] **Step 1: Write the failing tests**

Create `tests/test_dut_list_export.py` (module docstring cites the spec; no Qt, no offscreen needed). Reuse `make_full_row` from `tests/test_dut_supersede.py` by copying its 11-slot builder into the new file if an import is awkward (house style duplicates fixtures — `tests/test_wafer_merge_ui.py` does the same); prefer `from tests.test_dut_supersede import make_full_row` only if pytest's rootdir import allows it, otherwise duplicate. Tests:

```python
def test_csv_line_quotes_commas_and_doubles_quotes():
    assert csv_line(['a,b', 'say "hi"', "plain", None, 12]) == '"a,b","say ""hi""",plain,,12'

def test_csv_line_leaves_safe_fields_unquoted():
    assert csv_line(["W1", 3, "25.0", ""]) == "W1,3,25.0,"

def test_format_cell_rules():
    assert format_cell(None) == ""
    assert format_cell(25.0) == "25"        # format_temperature_label trims .0
    assert format_cell(25.5) == "25.5"
    assert format_cell(-40.0) == "-40"
    assert format_cell(7) == "7"
    assert format_cell("W1") == "W1"

def test_dut_row_field_order_and_quoting():
    rec = parse_dut_record(2, 5, make_full_row(fid=2, part_id="SN9", part_text='Lot "A", rev B',
                                               tests_executed=152, test_time="340 ms",
                                               wafer_id="W1", xy=(113, 76), dut_flag="Failed - 0x08"))
    line = dut_row(rec, RESULT_FAIL)
    assert '"Lot ""A"", rev B"' in line
    assert line.startswith("5,2,SN9,")                      # DUT=5, FileID=2
    assert line.endswith(",1,0,152,340,FAIL")               # Head=1, Site=0 (make_full_row defaults)
    assert len(list(csv.reader([line]))[0]) == 15           # tests may import csv; the writer may not

def test_render_file_structure():
    text = render_file(list_type="FAIL", scope="Wafer:W1",
                       source_files=[(1, "a.stdf"), (2, "b.stdf")],
                       lot_id="LOT42", product_id=None, node="TEXASS",
                       hide_remeasured=True, exclusions=3,
                       counts={"TotalDUT": 2, "PassDUT": 0, "FailDUT": 1,
                               "UnknownDUT": 1, "SupersededDUT": 0},
                       rows=["1,2,SN, ,25,1,1,W1,1,1,1,1,10,12,FAIL"],
                       generated="2026-12-17T14:03:11Z",
                       generator="STDF-Viewer-NG 9.9.9")
    lines = text.split("\n")
    assert lines[0] == "#STDF-DUT-LIST 1.0"
    assert lines[1] == "#ListType=FAIL"
    assert lines[2] == "#SourceFile=1:a.stdf" and lines[3] == "#SourceFile=2:b.stdf"
    assert "#ProductID=" not in text          # omitted when None
    assert "#Node=TEXASS" in text
    assert ",".join(COLUMNS) in lines         # header present, right before the data
    assert lines[-2].endswith(",FAIL")        # the single data row
    assert lines[-1] == ""                    # trailing LF
    assert text.endswith("FAIL\n")            # LF-terminated, no CR anywhere
    assert "\r" not in text
```

(The writer itself must NOT import `csv`; tests may — `test_dut_row_field_order_and_quoting` uses `csv.reader` to verify the 15-field round-trip.)

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_dut_list_export.py -v`
Expected: FAIL — `ModuleNotFoundError: No named module 'deps.dut_list_export'` (or import errors).

- [ ] **Step 3: Implement the formatting layer**

Create `deps/dut_list_export.py` — module docstring cites the spec; imports: `from __future__ import annotations`, `os`, `re`, `collections.abc.{Mapping, Sequence}`, `dataclasses.dataclass`, `datetime.UTC, datetime`, `typing.{Any, Callable}`, `from deps.dut_supersede import DutRecord`, `from deps.temperature import format_temperature_label`. **No Qt, no csv module.** Implement `FORMAT_MARKER`, `COLUMNS`, the four `RESULT_*` constants, `format_cell`, `csv_line` (quoting rule: `if any(ch in field for ch in ',"\r\n')` → `'"' + field.replace('"', '""') + '"'`), `dut_row`, `build_preamble` (exact key order above; `#HideReMeasured=on` when `hide_remeasured` else `off`), `render_file`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_dut_list_export.py -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add deps/dut_list_export.py tests/test_dut_list_export.py
git commit -m "feat(ng): DUT-list export writer — formatting layer"
```

---

### Task 3: Pure writer — scope planning, counting, orchestration

**Files:**
- Modify: `deps/dut_list_export.py`
- Test: `tests/test_dut_list_export.py`

**Interfaces:**
- Consumes: Task 2's formatting layer; `deps.dut_supersede.compute_latest_fid_ranks` (:110) and `compute_latest_only_exclusions` (:338); `deps.app_version.currentVersion` (:31).
- Produces (used by Tasks 4–5):
  - `collect_source_files(file_paths: Sequence[Sequence[str]], checked_fids: Sequence[int]) -> list[tuple[int, str]]` — `[(fid, os.path.basename(path)) for fid in sorted(checked_fids) for path in file_paths[fid]]` (fid ascending, subfid order within a fid; merge mode → several lines share one fid). `file_paths` is the fetcher's list-of-lists indexed by fid (`DatabaseFetcherRust.file_paths`, verified at :249) — the type hint accepts both that and a dict.
  - `agreeing_value(file_info: Mapping[str, Sequence[str]], field: str, checked_fids: Sequence[int]) -> str | None` — per-fid rendered values from `getFileInfo()`; all checked fids non-empty and equal → the value; else `None` (field missing → `None`).
  - `safe_name(text: str) -> str` — replaces `< > : " / \ | ? *` and control chars with `_` (filename safety for WAFER_IDs).
  - `file_stem_for_fid(fid: int, file_paths: Sequence[Sequence[str]]) -> str` — one path → `os.path.splitext(os.path.basename(path))[0]`; several paths → `f"FID{fid}"`.
  - `PlannedFile` — frozen dataclass: `filename: str`, `list_type: str`, `scope: str`, `rows: Sequence[str]`, `counts: Mapping[str, int]` (keys `TotalDUT/PassDUT/FailDUT/UnknownDUT/SupersededDUT/Exclusions`), `source_files`, `lot_id`, `product_id`, `node`, `hide_remeasured: bool`.
  - `plan_export(*, records_by_fid, checked_fids, file_dates, merge_mode, manual_exclusions, match_wafer_xy, scope, list_types, source_files, lot_id, product_id, node, file_paths) -> list[PlannedFile]` — pure planning (no I/O).
  - `export_dut_lists(*, records_by_fid, checked_fids, file_dates, merge_mode, manual_exclusions, match_wafer_xy, scope, list_types, source_files, lot_id, product_id, node, file_paths, output_dir, generated=None, generator=None, progress=None) -> list[str]` — plan + render + write; `generated` defaults to `datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")`, `generator` to `f"STDF-Viewer-NG {currentVersion()}"`; `progress(done, total)` called after each written file; `os.makedirs(output_dir, exist_ok=True)`; files opened `open(path, "w", encoding="utf-8", newline="")` — **`newline=""` is mandatory** so LF survives on Windows; returns written paths.

**Algorithm (locked by the spec — implement exactly):**

1. `fid_ranks = compute_latest_fid_ranks(file_dates, force_merge_order=merge_mode)`.
2. `latest_excl = compute_latest_only_exclusions(records_by_fid, checked_fids, fid_ranks, match_wafer_xy=match_wafer_xy)` — computed on the **full checked population, before manual exclusions** (supersede-first: excluding a die's latest measurement must not resurrect an older run).
3. Classify every record of every checked fid: in `manual_exclusions[fid]` → exclusion bucket; elif in `latest_excl[fid]` → superseded bucket; else `result = {"Pass": RESULT_PASS, "Failed": RESULT_FAIL, "Unknown": RESULT_UNKNOWN}[rec.status]` → candidate row (`dut_row(rec, result)`). The mapping is total: `status == "Superseded"` implies `stdf_superseded` implies membership in `latest_excl`.
4. Group per `scope` (`"wafer"` | `"stdf"` | `"all"`):
   - **wafer**: group by `rec.wafer_id` (`None`/`""` → non-wafer, skipped here); wafers in ascending `WAFER_ID` order; one `PlannedFile` per (wafer, list_type); `scope=f"Wafer:{wid}"`; `hide_remeasured=True`; filename `DUTLIST_<safe_name(wid)>_<LIST>.csv`; population counts = that wafer's records only. A `WAFER_ID` of literal `"N/A"` stays a wafer id (only `None`/`""` are non-wafer).
   - **stdf**: one group per checked fid ascending; `scope=f"STDF:{fid}"`; `hide_remeasured=False`; filename `DUTLIST_<stem>_<LIST>.csv` — **collision rule:** if two checked fids share a stem, every colliding file uses `DUTLIST_<stem>_F<fid>_<LIST>.csv` (deterministic, order-independent); population = that fid's records.
   - **all**: single group; `scope="All"`; `hide_remeasured=True`; filename `DUTLIST_ALL_<LIST>.csv`; rows sorted `(rec.wafer_id is None, rec.wafer_id or "", rec.fid, rec.dut_index)` — wafer groups in WAFER_ID order, non-wafer rows last; population = all checked records.
5. Row order inside every file: `(rec.fid, rec.dut_index)` ascending (the wafer/all key above reduces to this within a group).
6. Per (group, list_type): files emitted **FAIL first, then PASS** (iterate `("FAIL", "PASS")` filtered by `list_types`; anything else ignored). FAIL rows = candidates with result ∈ {FAIL, UNKNOWN}; PASS rows = result PASS. `counts`: `TotalDUT = Pass+Fail+Unknown` (non-superseded population), `SupersededDUT` and `Exclusions` from the buckets, `#Rows = len(rows)`.
7. `export_dut_lists` renders each `PlannedFile` via `render_file(...)` (Task 2) and writes it.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_dut_list_export.py`. Fixture (module level):

```python
from deps.dut_supersede import build_dut_records

def _full_info():
    """fid 0 (older) + fid 1 (newer), shared WAFER_ID W1; SN1 re-measured pass."""
    return {
        0: {1: make_full_row(fid=0, part_id="SN1", wafer_id="W1", xy=(10, 10), dut_flag="Failed - 0x08"),
            2: make_full_row(fid=0, part_id="SN2", wafer_id="W1", xy=(11, 10), dut_flag="Pass - 0x00"),
            3: make_full_row(fid=0, part_id="SN3", wafer_id="W1", xy=(12, 10), dut_flag="Unknown - 0x10")},
        1: {1: make_full_row(fid=1, part_id="SN1", wafer_id="W1", xy=(10, 10), dut_flag="Pass - 0x00"),
            4: make_full_row(fid=1, part_id="SN4", wafer_id=None, xy=None, dut_flag="Failed - 0x08")},
    }

def _records():
    return build_dut_records(_full_info())

_FILE_DATES = {0: (1, "2026-01-01 08:00:00 (UTC+00:00)", ""),
               1: (1, "2026-01-02 08:00:00 (UTC+00:00)", "")}
_FILE_PATHS = {0: ["/tmp/a.stdf"], 1: ["/tmp/b.stdf"]}
_SOURCE_FILES = [(0, "a.stdf"), (1, "b.stdf")]
_KW = dict(checked_fids=[0, 1], file_dates=_FILE_DATES, merge_mode=False,
           manual_exclusions={}, match_wafer_xy=False, source_files=_SOURCE_FILES,
           lot_id="LOT42", product_id=None, node=None, file_paths=_FILE_PATHS)
```

Tests (assertion values are exact — they pin the spec):

```python
def test_wafer_scope_merged_fail_list():
    # SN1 fid0-dut1 Failed is superseded by fid1-dut1 Pass → absent; SN3 Unknown → present
    files = plan_export(records_by_fid=_records(), scope="wafer", list_types=("FAIL",), **_KW)
    assert [f.filename for f in files] == ["DUTLIST_W1_FAIL.csv"]
    f = files[0]
    assert f.scope == "Wafer:W1" and f.hide_remeasured is True
    assert len(f.rows) == 1 and ",UNKNOWN" in f.rows[0]
    assert "SN1" not in f.rows[0]
    assert f.counts == {"TotalDUT": 3, "PassDUT": 2, "FailDUT": 0,
                        "UnknownDUT": 1, "SupersededDUT": 1, "Exclusions": 0}

def test_excluding_latest_does_not_resurrect_older():
    kw = {**_KW, "manual_exclusions": {1: {1}}}   # exclude fid1-dut1 = SN1's latest
    files = plan_export(records_by_fid=_records(), scope="wafer",
                        list_types=("FAIL", "PASS"), **kw)
    all_rows = [r for f in files for r in f.rows]
    assert not any("SN1" in r for r in all_rows)  # die gone entirely
    fail = next(f for f in files if f.list_type == "FAIL")
    assert fail.counts["Exclusions"] == 1

def test_fail_list_contains_unknown_not_superseded():
    files = plan_export(records_by_fid=_records(), scope="all", list_types=("FAIL",), **_KW)
    results = {r.rsplit(",", 1)[1] for r in files[0].rows}
    assert results == {"UNKNOWN", "FAIL"}         # non-wafer SN4 Failed included in All
    assert files[0].counts["TotalDUT"] == files[0].counts["PassDUT"] + files[0].counts["FailDUT"] + files[0].counts["UnknownDUT"]
    assert len(files[0].rows) == files[0].counts["FailDUT"] + files[0].counts["UnknownDUT"]

def test_all_scope_row_order():
    files = plan_export(records_by_fid=_records(), scope="all", list_types=("PASS",), **_KW)
    f = files[0]
    assert f.filename == "DUTLIST_ALL_PASS.csv" and f.scope == "All" and f.hide_remeasured is True
    assert [r.split(",")[0:2] for r in f.rows] == [["0", "2"], ["1", "1"]]  # (fid, dut) in groups

def test_stdf_scope_per_fid():
    files = plan_export(records_by_fid=_records(), scope="stdf", list_types=("FAIL", "PASS"), **_KW)
    assert [f.filename for f in files] == ["DUTLIST_a_FAIL.csv", "DUTLIST_a_PASS.csv",
                                           "DUTLIST_b_FAIL.csv", "DUTLIST_b_PASS.csv"]
    a_fail = files[0]
    assert a_fail.scope == "STDF:0" and a_fail.hide_remeasured is False
    assert len(a_fail.rows) == 1 and "SN3" in a_fail.rows[0]      # SN1 fid0 superseded, not written
    b_fail = files[2]
    assert len(b_fail.rows) == 1 and "SN4" in b_fail.rows[0]      # non-wafer included

def test_stdf_scope_merge_mode_naming():
    paths = {0: ["/tmp/g1.stdf", "/tmp/g2.stdf"]}
    kw = {**_KW, "file_paths": paths, "checked_fids": [0],
          "source_files": [(0, "g1.stdf"), (0, "g2.stdf")],
          "file_dates": {0: (2, "2026-01-01 08:00:00 (UTC+00:00)", "")}}
    files = plan_export(records_by_fid=build_dut_records({0: _full_info()[0]}),
                        scope="stdf", list_types=("FAIL",), **kw)
    assert [f.filename for f in files] == ["DUTLIST_FID0_FAIL.csv"]

def test_stem_collision_suffix():
    paths = {0: ["/x/LOT.stdf"], 1: ["/y/LOT.stdf"]}
    kw = {**_KW, "file_paths": paths, "source_files": [(0, "LOT.stdf"), (1, "LOT.stdf")]}
    files = plan_export(records_by_fid=_records(), scope="stdf", list_types=("FAIL",), **kw)
    assert [f.filename for f in files] == ["DUTLIST_LOT_F0_FAIL.csv", "DUTLIST_LOT_F1_FAIL.csv"]

def test_agreeing_value_omits_on_disagreement():
    info = {"LOT_ID": ("LOT42", "LOT43"), "PROC_ID": ("X", "X"), "NODE_NAM": ("", "TEXASS")}
    assert agreeing_value(info, "LOT_ID", [0, 1]) is None
    assert agreeing_value(info, "PROC_ID", [0, 1]) == "X"
    assert agreeing_value(info, "NODE_NAM", [0, 1]) is None       # one empty → omitted
    assert agreeing_value(info, "NODE_NAM", [1]) == "TEXASS"      # single fid → emitted
    assert agreeing_value(info, "MISSING", [0, 1]) is None

def test_collect_source_files_and_safe_name():
    assert collect_source_files({1: ["/b.stdf"], 0: ["/a.stdf", "/c.stdf"]}, [1, 0]) == \
        [(0, "a.stdf"), (0, "c.stdf"), (1, "b.stdf")]
    assert safe_name('W/1:x') == "W_1_x"          # / and : replaced
    assert safe_name('a"b|c<d>') == "a_b_c_d_"    # " | < > replaced

def test_empty_scope_writes_nothing(tmp_path):
    recs = build_dut_records({0: {1: make_full_row(fid=0, part_id="SN1", wafer_id=None,
                                                   dut_flag="Failed - 0x08")}})
    kw = {**_KW, "records_by_fid": recs, "checked_fids": [0],
          "file_dates": {0: (1, "", "")}, "file_paths": {0: ["/a.stdf"]},
          "source_files": [(0, "a.stdf")]}
    assert plan_export(scope="wafer", list_types=("FAIL", "PASS"), **kw) == []
    assert export_dut_lists(scope="wafer", list_types=("FAIL",), output_dir=str(tmp_path / "out"), **kw) == []

def test_export_writes_lf_utf8_bytes(tmp_path):
    out = tmp_path / "nested" / "out"
    paths = export_dut_lists(records_by_fid=_records(), scope="wafer", list_types=("FAIL",),
                             output_dir=str(out), **_KW)
    assert [os.path.basename(p) for p in paths] == ["DUTLIST_W1_FAIL.csv"]
    raw = open(paths[0], "rb").read()
    assert raw.startswith(b"#STDF-DUT-LIST 1.0\n")
    assert not raw.startswith(b"\xef\xbb\xbf")   # no BOM
    assert b"\r" not in raw                      # LF only, on Windows too
    text = raw.decode("utf-8")
    assert "#Scope=Wafer:W1" in text and "#Rows=1" in text and "#TotalDUT=3" in text
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_dut_list_export.py -v`
Expected: the Task 2 tests still PASS; every new test FAILS with `ImportError`/`NameError` on the not-yet-written names.

- [ ] **Step 3: Implement planning + orchestration**

Add to `deps/dut_list_export.py` exactly per the algorithm above. Notes: `plan_export` does no I/O; `export_dut_lists` is the only function that touches the filesystem. A `PlannedFile.counts` carries **six** keys (the five population keys + `Exclusions`); when rendering, pass the five population keys as `render_file(counts=...)` and `counts["Exclusions"]` as the separate `exclusions` argument (`build_preamble` takes them apart). `#Rows` is derived as `len(rows)` at render time. Progress: `total = len(planned_files)`, call `progress(i + 1, total)` after each write when not `None`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_dut_list_export.py -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add deps/dut_list_export.py tests/test_dut_list_export.py
git commit -m "feat(ng): DUT-list export writer — scopes, counts and orchestration"
```

---

### Task 4: Integration — real session DB end-to-end

**Files:**
- Test: `tests/test_dut_list_export_db.py` (create; no production code changes expected — if the real fetch path exposes a gap, fix it in the owning module and say so in the commit message)

**Interfaces:**
- Consumes: Tasks 1–3 (`getDutRecords` not yet — use `di._getDutRecords()` here or land Task 5's accessor first; prefer running Task 5's accessor step before this task's tests if executing out of order); `DataInterface` (real), `DatabaseFetcherRust` (real, frozen).
- Produces: the proven fixture pattern for any future export work.

The fixture copies the **real-DB pattern** from `tests/test_latest_only_ui.py`: `_SCHEMA_SQL` (lines 31–104, verbatim) + `_create_db(path, populate)` (lines 115–126, verbatim: `sqlite3.connect` → `executescript` → `populate` → `DataInterface()` → `di.dbPath = path` → `di.loadDatabase()`). House style duplicates fixtures across test files (`tests/test_wafer_merge_ui.py` does the same) — copy, don't import.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_dut_list_export_db.py` with the copied schema + `_create_db`, then:

```python
def _populate(conn: sqlite3.Connection):
    conn.executemany("INSERT INTO File_List VALUES (?, ?, ?, '', '', '', '')",
                     [(0, 0, "/tmp/lot_day1.stdf"), (1, 0, "/tmp/lot_day2.stdf")])
    conn.executemany("INSERT INTO File_Info VALUES (?, ?, ?, ?)", [
        (0, 0, "START_T", "2026-01-01 08:00:00 (UTC+00:00)"),
        (0, 0, "FINISH_T", "2026-01-01 10:00:00 (UTC+00:00)"),
        (1, 0, "START_T", "2026-01-02 08:00:00 (UTC+00:00)"),
        (1, 0, "FINISH_T", "2026-01-02 10:00:00 (UTC+00:00)"),
        (0, 0, "LOT_ID", "LOT42"), (1, 0, "LOT_ID", "LOT42"),
        (0, 0, "PROC_ID", "XYZ-100"), (1, 0, "PROC_ID", "XYZ-100"),
        (0, 0, "NODE_NAM", "TEXASS"), (1, 0, "NODE_NAM", "TEXASS"),
    ])
    conn.executemany("INSERT INTO Wafer_Info VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     [(0, 1, 0, 0, 0, 0, 0, 0, "W1", "", "", "", "", ""),
                      (1, 1, 0, 0, 0, 0, 0, 0, "W1", "", "", "", "", "")])
    # Dut_Info: Fid, HEAD_NUM, SITE_NUM, DUTIndex, TestCount, TestTime, PartID, PartText,
    #           HBIN, SBIN, Flag, WaferIndex, XCOORD, YCOORD, Supersede
    conn.executemany("INSERT INTO Dut_Info VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [
        (0, 1, 0, 1, 152, 340, "SN1", "Lot 42, rev A", 5, 5, 8, 0, 10, 10, 0),   # W1 fail
        (0, 1, 0, 2, 152, 298, "SN2", "", 5, 10, 0, 0, 11, 10, 0),               # W1 pass
        (0, 1, 0, 3, 100, 120, "SN3", "", 1, 1, 16, 0, 12, 10, 0),               # W1 unknown (16&24)
        (1, 1, 0, 1, 152, 300, "SN1", "Lot 42, rev A", 5, 5, 0, 0, 10, 10, 0),   # re-measure pass
        (1, 1, 0, 2, 90, 80, "SN4", "", 9, 9, 8, None, None, None, 0),           # non-wafer fail
    ])
```

Tests:

```python
def test_wafer_scope_end_to_end(tmp_path):
    di = _create_db(str(tmp_path / "s.db"), _populate)
    checked = list(range(di.num_files))
    records = di._getDutRecords()          # or di.getDutRecords() once Task 5's accessor lands
    out = tmp_path / "out"
    paths = export_dut_lists(
        records_by_fid=records, checked_fids=checked,
        file_dates=di.DatabaseFetcher.getFileDates(), merge_mode=di.isMergeMode(),
        manual_exclusions=di.getManualDutExclusions(checked), match_wafer_xy=False,
        scope="wafer", list_types=("FAIL", "PASS"),
        source_files=collect_source_files(di.file_paths, checked),
        lot_id=agreeing_value(di.DatabaseFetcher.getFileInfo(), "LOT_ID", checked),
        product_id=agreeing_value(di.DatabaseFetcher.getFileInfo(), "PROC_ID", checked),
        node=agreeing_value(di.DatabaseFetcher.getFileInfo(), "NODE_NAM", checked),
        file_paths=di.file_paths, output_dir=str(out),
        generated="2026-12-17T00:00:00Z", generator="STDF-Viewer-NG test")
    assert sorted(os.path.basename(p) for p in paths) == ["DUTLIST_W1_FAIL.csv", "DUTLIST_W1_PASS.csv"]
    fail_text = open(next(p for p in paths if p.endswith("FAIL.csv")), encoding="utf-8").read()
    assert "#LotID=LOT42" in fail_text and "#ProductID=XYZ-100" in fail_text and "#Node=TEXASS" in fail_text
    assert "SN3" in fail_text and "SN4" not in fail_text        # wafer scope excludes non-wafer
    assert "SN1" not in fail_text                               # superseded by fid1's pass
    pass_text = open(next(p for p in paths if p.endswith("PASS.csv")), encoding="utf-8").read()
    assert "SN2" in pass_text and "SN1" in pass_text            # fid1's winning SN1 pass
    assert '"Lot 42, rev A"' in pass_text                       # PartTXT round-trips quoted

def test_manual_exclusion_end_to_end(tmp_path):
    di = _create_db(str(tmp_path / "s.db"), _populate)
    di.addManualDutExclusions([(1, 1)])                         # SN1's latest measurement
    checked = list(range(di.num_files))
    paths = export_dut_lists(... same collection as above ..., scope="wafer",
                             list_types=("FAIL", "PASS"), output_dir=str(tmp_path / "out2"), ...)
    texts = "".join(open(p, encoding="utf-8").read() for p in paths)
    assert "SN1" not in texts                                   # die gone, older run not resurrected
    assert "#Exclusions=1" in texts

def test_merge_mode_provenance_end_to_end(tmp_path):
    def populate_merged(conn):
        _populate(conn)
        conn.execute("INSERT INTO File_List VALUES (0, 1, '/tmp/lot_day1b.stdf', '', '', '', '')")
    di = _create_db(str(tmp_path / "m.db"), populate_merged)
    di.setMergeMode(True)
    checked = list(range(di.num_files))
    source_files = collect_source_files(di.file_paths, checked)
    assert source_files.count((0, "lot_day1.stdf")) == 1 and (0, "lot_day1b.stdf") in source_files
    paths = export_dut_lists(..., scope="stdf", list_types=("FAIL",), output_dir=str(tmp_path / "out3"), ...)
    assert any(os.path.basename(p) == "DUTLIST_FID0_FAIL.csv" for p in paths)  # multi-subfile fallback
```

(`...` = the same collected-argument block as `test_wafer_scope_end_to_end`; factor it into a local helper `_export(di, scope, list_types, out)` inside the test file.)

- [ ] **Step 2: Run tests**

Run: `uv run pytest tests/test_dut_list_export_db.py -v`
Expected: PASS if Tasks 1–3 are correct. A failure here means the real fetch path diverges from the unit fixtures — diagnose against `FETCH_SELECT_DUT_SUMMARY` (schema.rs:617-637) before touching anything else.

- [ ] **Step 3: Commit**

```bash
git add tests/test_dut_list_export_db.py
git commit -m "test(ng): DUT-list export end-to-end against a real session DB"
```

---

### Task 5: Dialog panel + `DataInterface` accessor

**Files:**
- Modify: `deps/DataInterface.py` — one public accessor next to `_getDutRecords` (:294), fork-marked
- Create: `deps/uic_stdDutListExport.py`
- Test: `tests/test_dut_list_export_dialog.py`
- Modify: `tests/test_dut_list_export_db.py` — switch `di._getDutRecords()` to the public `di.getDutRecords()` (proves the accessor on the real path)

**Interfaces:**
- Consumes: Task 3's `export_dut_lists`, `collect_source_files`, `agreeing_value`; `getSetting().gen.match_wafer_xy` (deps/SharedSrc.py:187); `showCompleteMessage(transFunc, outPath, title=None, infoText=None, icon=None)` (deps/SharedSrc.py:935); the converter's QThread pattern (deps/uic_stdConverter.py:41-43, 99-110, 136-138).
- Produces (used by Task 6):
  - `DataInterface.getDutRecords() -> dict[int, list[DutRecord]]` — public wrapper over `_getDutRecords()`.
  - `deps.uic_stdDutListExport.collect_export_args(parent, *, scope: str, list_types: tuple[str, ...], output_dir: str) -> dict` — the full `export_dut_lists` kwargs including `output_dir`.
  - `deps.uic_stdDutListExport._ExportWorker(QtCore.QObject)` — signals `progressSignal(int)`, `finishedSignal(list)`, `errorSignal(str)`; `@Slot() run()`.
  - `deps.uic_stdDutListExport.stdfDutListExport(QtWidgets.QDialog)` — with `showUI()` (refresh enabled-state, then `self.exec_()`).

- [ ] **Step 1: Add the `DataInterface` accessor**

In `deps/DataInterface.py`, immediately after `_getDutRecords`:

```python
    # fork(falbany): DUT list export — public accessor for the supersede record cache
    def getDutRecords(self) -> dict[int, list[DutRecord]]:
        """The cached per-file DUT records (all fids, data-level — view filters never apply)."""
        return self._getDutRecords()
```

- [ ] **Step 2: Write the failing dialog tests**

Create `tests/test_dut_list_export_dialog.py` — offscreen (`os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")` before PyQt5 imports), `qapp` fixture per house pattern. Stub data layer (duplicate the `make_full_row`/`_full_info` fixture from `tests/test_dut_list_export.py` — house style):

```python
class _StubFetcher:
    def getFileDates(self):
        return {0: (1, "2026-01-01 08:00:00 (UTC+00:00)", ""),
                1: (1, "2026-01-02 08:00:00 (UTC+00:00)", "")}
    def getFileInfo(self):
        return {"LOT_ID": ("LOT42", "LOT42"), "PROC_ID": ("", ""), "NODE_NAM": ("", "")}

class _StubDataInterface:
    num_files = 2
    file_paths = {0: ["/tmp/a.stdf"], 1: ["/tmp/b.stdf"]}
    DatabaseFetcher = _StubFetcher()
    def getDutRecords(self):
        return build_dut_records(_full_info())
    def isMergeMode(self):
        return False
    def getManualDutExclusions(self, selectFiles=None):
        return {}

class _FakeParent(QtWidgets.QWidget):
    def __init__(self, di):
        super().__init__()
        self.data_interface = di
        self._checked = [0, 1]
    def getCheckedFiles(self):
        return list(self._checked)
```

Tests:

```python
def test_defaults(qapp):
    dlg = stdfDutListExport(_FakeParent(_StubDataInterface()))
    assert dlg.scopeCombo.count() == 3
    assert dlg.passCheck.isChecked() and dlg.failCheck.isChecked()

def test_collect_export_args_maps_ui_state(qapp, tmp_path):
    parent = _FakeParent(_StubDataInterface())
    kw = collect_export_args(parent, scope="stdf", list_types=("FAIL",),
                             output_dir=str(tmp_path))
    assert kw["checked_fids"] == [0, 1] and kw["scope"] == "stdf"
    assert kw["merge_mode"] is False and kw["match_wafer_xy"] is False  # persisted setting
    assert kw["source_files"] == [(0, "a.stdf"), (1, "b.stdf")]
    assert kw["lot_id"] == "LOT42" and kw["product_id"] is None  # PROC_ID empty → omitted
    assert 1 in kw["records_by_fid"]

def test_worker_run_writes_files(qapp, tmp_path):
    kw = collect_export_args(_FakeParent(_StubDataInterface()), scope="wafer",
                             list_types=("FAIL", "PASS"), output_dir=str(tmp_path))
    worker = _ExportWorker(kw)
    seen = []
    worker.finishedSignal.connect(seen.append)
    worker.run()                       # synchronous — no thread timing in tests
    assert len(seen) == 1 and len(seen[0]) == 2   # both lists written
    assert sorted(os.path.basename(p) for p in seen[0]) == ["DUTLIST_W1_FAIL.csv", "DUTLIST_W1_PASS.csv"]

def test_export_disabled_without_data(qapp):
    dlg = stdfDutListExport(_FakeParent(None))
    dlg._refresh_enabled()
    assert not dlg.exportBtn.isEnabled() and dlg.exportBtn.toolTip()

def test_export_disabled_without_checked_files(qapp):
    parent = _FakeParent(_StubDataInterface())
    parent._checked = []
    dlg = stdfDutListExport(parent)
    dlg._refresh_enabled()
    assert not dlg.exportBtn.isEnabled() and dlg.exportBtn.toolTip()
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `uv run pytest tests/test_dut_list_export_dialog.py -v`
Expected: FAIL — `ModuleNotFoundError: deps.uic_stdDutListExport`.

- [ ] **Step 4: Implement the dialog**

Create `deps/uic_stdDutListExport.py` (module docstring cites the spec; `# fork(falbany):` header comment). Imports: `os`, `PyQt5.{QtCore, QtWidgets}`, `deps.SharedSrc.getSetting, showCompleteMessage`, `deps.dut_list_export.{collect_source_files, agreeing_value, export_dut_lists}`.

- `collect_export_args(parent, *, scope, list_types, output_dir) -> dict`:

```python
    di = parent.data_interface
    checked = parent.getCheckedFiles()
    file_info = di.DatabaseFetcher.getFileInfo()
    return dict(
        records_by_fid=di.getDutRecords(),
        checked_fids=checked,
        file_dates=di.DatabaseFetcher.getFileDates(),
        merge_mode=di.isMergeMode(),
        manual_exclusions=di.getManualDutExclusions(checked),
        match_wafer_xy=getSetting().gen.match_wafer_xy,
        scope=scope,
        list_types=list_types,
        source_files=collect_source_files(di.file_paths, checked),
        lot_id=agreeing_value(file_info, "LOT_ID", checked),
        product_id=agreeing_value(file_info, "PROC_ID", checked),
        node=agreeing_value(file_info, "NODE_NAM", checked),
        file_paths=di.file_paths,
        output_dir=output_dir,
    )
```

- `_ExportWorker` exactly as specified in Interfaces: `run()` calls `export_dut_lists(**self.kwargs, progress=...)` emitting `progressSignal(int(100 * done / total))` per file; on success `finishedSignal.emit(paths)`; on any exception `errorSignal.emit(repr(exc))` (never crash the worker thread — the exporter precedent emits `"Error@@@" + repr(e)`).
- `stdfDutListExport(QtWidgets.QDialog)`:
  - Widgets (programmatic, no `.ui` file): `scopeCombo` with `self.tr("Per wafer")` / `self.tr("Per STDF")` / `self.tr("All wafers")` (default index 0); `passCheck`/`failCheck` (`self.tr("PASS list")` / `self.tr("FAIL list")`, both checked); output-dir row = `dirEdit` (QLineEdit, pre-filled from `getSetting().gen.recent_dir` when set) + `browseBtn` (`self.tr("Browse...")` → `QFileDialog.getExistingDirectory`); `exportBtn` (`self.tr("Export")`); `progressBar` (QProgressBar, max 100, hidden).
  - `_refresh_enabled()` — disables `exportBtn` with a tooltip in three cases: no `data_interface`/`num_files == 0` → `self.tr("Load STDF data first")`; `getCheckedFiles()` empty → `self.tr("No file checked")`; neither list checked → `self.tr("Select at least one list")`; else enabled.
  - `_on_export()` — builds `scope = ("wafer", "stdf", "all")[self.scopeCombo.currentIndex()]`, `list_types = tuple(t for t, cb in (("FAIL", self.failCheck), ("PASS", self.passCheck)) if cb.isChecked())` (FAIL first — matches the writer's emit order); `collect_export_args(...)`; QThread + worker per the converter pattern (deps/uic_stdConverter.py:99-110); `progressBar.show()`; slots: progress → `progressBar.setValue`; finished → `progressBar.hide()`, `showCompleteMessage(self.tr, output_dir, title=self.tr("Export DUT Lists"), infoText="\n".join(os.path.basename(p) for p in paths))`, clean up thread (`quit()` + `wait()`, converter :136-138); error → `QMessageBox.critical` + clean up.
  - `showUI()` — `self._refresh_enabled()` then `self.exec_()` (modal, converter pattern).
  - **No new transDict keys** (global constraint): every string `tr()`-wrapped; zh_CN deferred.

- [ ] **Step 5: Run tests; switch the integration test to the public accessor**

Run: `uv run pytest tests/test_dut_list_export_dialog.py tests/test_dut_list_export_db.py -v`
Expected: all PASS. Then in `tests/test_dut_list_export_db.py` replace `di._getDutRecords()` with `di.getDutRecords()` and re-run — PASS proves the accessor on the real path.

- [ ] **Step 6: Commit**

```bash
git add deps/DataInterface.py deps/uic_stdDutListExport.py tests/test_dut_list_export_dialog.py tests/test_dut_list_export_db.py
git commit -m "feat(ng): Export DUT Lists dialog panel"
```

---

### Task 6: Utility-menu hook

**Files:**
- Modify: `STDF-Viewer.py` — import line (~:42 area), Utility-menu block (:317-330), handler next to `onToXLSX` (:617)
- Test: `tests/test_dut_list_export_dialog.py` (append one test)

**Interfaces:**
- Consumes: Task 5's `stdfDutListExport`.
- Produces: the user-visible feature.

- [ ] **Step 1: Write the failing test**

Append to `tests/test_dut_list_export_dialog.py`:

```python
def test_hook_handler_exists(main_window_module):
    assert hasattr(main_window_module.MyWindow, "onExportDutLists")
```

(`main_window_module` is the conftest fixture that imports the dashed-name `STDF-Viewer.py` offscreen — it executes the module, so a syntax or import error in the hook fails this test.)

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_dut_list_export_dialog.py::test_hook_handler_exists -v`
Expected: FAIL — `AttributeError: onExportDutLists`.

- [ ] **Step 3: Add the three fork-marked hook pieces**

1. Import, next to the other `deps` imports (~line 42 area):

```python
from deps.uic_stdDutListExport import stdfDutListExport  # fork(falbany): DUT list export
```

2. Utility-menu hook, immediately after `self.ui.toolBar.addWidget(self.utilityBtn)` (:330):

```python
        # fork(falbany): DUT list export — Utility menu action
        self.actionDutListExport = QtWidgets.QAction(self.tr("Export DUT Lists…"), self)
        self.utilityMenu.addAction(self.actionDutListExport)
        self.actionDutListExport.triggered.connect(self.onExportDutLists)
```

3. Handler, next to `onToXLSX` (:617):

```python
    # fork(falbany): DUT list export
    def onExportDutLists(self):
        dlg = stdfDutListExport(self)
        dlg.showUI()
```

- [ ] **Step 4: Run the test and the full suite**

Run: `uv run pytest tests/test_dut_list_export_dialog.py -v` then `uv run pytest`
Expected: all PASS (the 3 known environmental failures in `test_frozen_check`/`test_report_dialog_layout` fail on clean main too — baseline, don't chase).

- [ ] **Step 5: Manual check (record the result in the PR)**

Run the app (`uv run python "STDF-Viewer.py"`), load one or more real STDFs, open **Utility → Export DUT Lists…**: dialog opens; export with real data; verify the written CSV opens in Excel/pandas (`pd.read_csv(path, comment="#")`), the FAIL file contains only `FAIL`/`UNKNOWN` rows, and `#Rows` matches.

- [ ] **Step 6: Commit**

```bash
git add STDF-Viewer.py tests/test_dut_list_export_dialog.py
git commit -m "feat(ng): Export DUT Lists action in the Utility menu"
```

---

## Out of scope (deliberate)

- zh_CN translations for the new strings (no `.ts`/`.qm` tooling in-repo; strings are `tr()`-wrapped so a future recompile picks them up).
- Per-DUT physical-file attribution in merge mode (does not exist in the DB — `Dut_Info` has no SubFid; spec'd limitation).
- Any change to `deps/exporter/`, `deps/ui/*.py`, `rust_stdf_helper/`.
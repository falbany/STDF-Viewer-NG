# DUT PASS/FAIL list export — design

Status: APPROVED (user, 2026-12-17) · Branch: `feature/dut-list-export` from `main` · Date: 2026-12-17

## Intent & why

The maintainer exports DUT lists to feed an **external tool** whose job is to
re-measure failed DUTs on the prober. Today the only path is a hand-made
per-wafer text file (`#Fail coordinate die list` + `Wafer_ID=… Die=… X=… Y=…
Bin=…` lines) that breaks on values containing spaces, carries no provenance,
has no version marker, and folds HW/SW bin into one ambiguous `Bin`.

This feature adds a **Utility-menu export** that writes machine-readable DUT
PASS and FAIL lists in a versioned, self-describing format: a `#`-prefixed
metadata preamble plus a strict CSV body, one row per DUT. The re-measure
contract is `(WaferID, X, Y, Result)`; every other column is enrichment that
makes the file broadly usable beyond the maintainer's own tool (Excel,
pandas, MES, any language).

## Goals

- Export **DUT FAIL** and **DUT PASS** lists from loaded STDF data.
- **FAIL list = precisely the re-measure set**: latest measurement per die,
  `Result ∈ {FAIL, UNKNOWN}` (UNKNOWN folded into FAIL — user ruling
  2026-12-17).
- Three **scope choices** (user ruling 2026-12-17): per-wafer (default),
  per-STDF, all-wafer.
- A **versioned format spec** other tools can be written against (this doc is
  the normative spec once approved).
- Fork-merge-safe: new fork-owned files + tiny hooks; `rust_stdf_helper`
  stays frozen.

## Non-goals / anti-goals

- **Not** an Excel report — `deps/exporter/` (xlsxwriter workbook) is
  untouched by this feature.
- **Not** a view-level export: current table filters (sites, search box,
  issue-#210 filters) do NOT apply. The export is data-level. (DUT
  *exclusions* are the one exception — see Decisions.)
- No new STDF parsing, no Rust changes, no new SQL where an existing fetch
  suffices.
- No per-test detail (which tests failed) — this is a DUT-level list; the
  DUT Summary sheet already covers per-test analysis.
- Anti-goal: a format that requires the app to read it back. One-way export.

## Constraints

- **Fork merge constraint (standing ruling):** fork-owned work = new files +
  tiny hooks; never rewrite upstream files in place. `STDF-Viewer.py` edits
  are limited to the Utility-menu hook, marked `# fork(falbany):`.
- `rust_stdf_helper/` is the frozen directory (IDEAS.md item 3 convention):
  reuse `DatabaseFetcherRust.full_dut_summary_rows` (12 columns, one row per
  DUT per file) and the app-side parsers.
- Supersession uses app-side `deps/dut_supersede.py::compute_latest_fid_ranks`
  + `DataInterface._mergeMode` plumbing — NOT `deps/exporter/dedup.py`
  (ruling carried over from the wafer-merge-ui feature, 2026-12-16).
- UI strings go through `tr()`/transDict like every other panel; **file
  content is always English** (column names, Result values) regardless of UI
  language.
- Qt threading contract: long exports must not freeze the UI (the exporter's
  `generate_report` slot pattern is the in-repo precedent).

## Approaches considered

1. **Hybrid: `#` metadata preamble + strict CSV body** — CHOSEN (user,
   2026-12-17). One self-contained file; provenance and version travel with
   the data; `pandas.read_csv(comment='#')` and any language parse it;
   closest to the maintainer's current mental model (smallest tool
   adaptation).
2. Pure CSV + sidecar `meta.json` — rejected: two files to keep together;
   the sidecar gets lost.
3. JSON / JSON Lines — rejected: not spreadsheet-friendly; larger change for
   the consumer tool; verbose.

## Format specification (normative)

### File layout

```
#STDF-DUT-LIST 1.0            ← magic marker + schema version (always line 1)
#ListType=FAIL                 ← PASS | FAIL
#SourceFile=1:LOT42_W1.stdf    ← REPEATABLE, one per contributing STDF,
#SourceFile=2:LOT42_W2.stdf      "<fid>:<filename>"
#LotID=LOT42                   ← only when ALL source files agree; else omitted
#ProductID=XYZ-100             ← same agreement rule
#Node=TEXASS                   ← same agreement rule
#Generated=2026-12-17T14:03:11Z ← UTC, ISO 8601
#Generator=STDF-Viewer-NG 4.1.0
#Scope=Wafer:W1                ← Wafer:<WAFER_ID> | STDF:<fid> | All
#HideReMeasured=on             ← on = cross-file merge applied (Wafer/All
#                                 scopes); off = STDF scope. Superseded rows
#                                 are never written in ANY scope (uniform rule)
#Exclusions=3                  ← DUTs excluded in-app, dropped from the file
#TotalDUT=5000                 ← population context (see Counting rules)
#PassDUT=4100
#FailDUT=872
#UnknownDUT=28
#SupersededDUT=0
#Rows=900                      ← EXACT data-row count of THIS file (validation key)
DUT,FileID,PartID,PartTXT,Temperature_C,HWBin,SWBin,WaferID,X,Y,Head,Site,TestsExecuted,TestTime_ms,Result
1,1,SN000001,"Lot 42, rev A",25,5,5,W1,113,76,1,1,152,340,FAIL
```

### Columns (fixed order, map-by-name contract)

| # | Column | Type | Source | Notes |
|---|--------|------|--------|-------|
| 1 | DUT | int | Dut_Info.DUTIndex | per-file index; key is (FileID, DUT) |
| 2 | FileID | int | Dut_Info.Fid | source STDF id (see #SourceFile map) |
| 3 | PartID | text | Dut_Info.PartID | |
| 4 | PartTXT | text | Dut_Info.PartText | RFC 4180 quoted when needed |
| 5 | Temperature_C | float | resolve_dut_temperature | empty when unknown |
| 6 | HWBin | int | Dut_Info.HBIN | |
| 7 | SWBin | int | Dut_Info.SBIN | |
| 8 | WaferID | text | Wafer_Info.WAFER_ID | empty for non-wafer DUTs |
| 9 | X | int | Dut_Info.XCOORD | STDF raw coordinates |
| 10 | Y | int | Dut_Info.YCOORD | |
| 11 | Head | int | Dut_Info.HEAD_NUM | |
| 12 | Site | int | Dut_Info.SITE_NUM | |
| 13 | TestsExecuted | int | Dut_Info.TestCount | |
| 14 | TestTime_ms | int | Dut_Info.TestTime | integer milliseconds |
| 15 | Result | enum | Dut_Info.Flag / Supersede | PASS \| FAIL \| UNKNOWN \| SUPERSEDED |

Schema-evolution rule: within a major version, column names and order never
change; new columns are **appended** after `Result`. Consumers map by header
name, never by position.

### Result classification

From the DUT's stored `Flag` and its supersession state (same bit rule as
`FETCH_SELECT_DUT_SUMMARY`):

- superseded (see next section) → `SUPERSEDED`
- `Flag & 24 == 0` → `PASS`
- `Flag & 24 == 8` → `FAIL`
- otherwise → `UNKNOWN`

**Supersession state** is the app's, never a new rule: a row is superseded
when the STDF itself marks it (`Dut_Info.Supersede`) **or** when
`dut_supersede.compute_latest_only_exclusions` drops it as an older
occurrence of its match key across the checked files. The match key comes
from the user's current settings — `(WAFER_ID, X, Y)` when "Match Wafer XY"
is checked, else `(WAFER_ID, PART_ID)` — and is always temperature-scoped
(issue #30: a run at one temperature never supersedes another). Non-wafer
DUTs dedupe by `(temperature, PART_ID, "")` through the same machinery;
records with no key (no PART_ID, no XY under match_wafer_xy) are never
cross-superseded.

**List membership (uniform, all scopes):** `ListType=FAIL` file contains
`Result ∈ {FAIL, UNKNOWN}` (user ruling: UNKNOWN folds into FAIL so nothing
indeterminate escapes re-measurement). `ListType=PASS` contains
`Result = PASS` only. `SUPERSEDED` rows are **never written to either list
in any scope** — they are counted in `#SupersededDUT` (population context)
and otherwise invisible. This keeps one consumer contract: FAIL-file rows
always have `Result ∈ {FAIL, UNKNOWN}`.

### Invariant formatting rules

- UTF-8 (no BOM), LF line endings.
- Comma delimiter, RFC 4180 quoting (fields containing `,` `"` or newline
  are quoted; `"` doubled).
- Dot decimal separator; no thousands separators; no units in values
  (units live in column names: `Temperature_C`, `TestTime_ms`).
- **Empty cell = unknown/missing** — never `N/A`, `-`, or `0` stand-ins.
- English column names and Result values regardless of UI language.
- Deterministic row order: FileID ascending, then DUT ascending (per scope
  grouping below).

### Counting rules

- **Population** = the scope's DUT records (checked files; per-Fid for STDF
  scope) minus the rows manual exclusions dropped. Every population row
  classifies as PASS / FAIL / UNKNOWN / SUPERSEDED (superseded = in the
  latest-only exclusion set).
- `#TotalDUT` = non-superseded population rows. **Invariant:**
  `#TotalDUT == #PassDUT + #FailDUT + #UnknownDUT`.
- `#SupersededDUT` = superseded population rows — context for "how many
  re-measures happened" (0 when none); never written to a list.
- `#Exclusions` = rows manual exclusions dropped, counted before the
  population (context only).
- `#Rows` = exact number of data rows in THIS file. Consumer validation:
  `len(rows) == #Rows`. This is the only count a consumer must trust.
  In a FAIL file `#FailDUT + #UnknownDUT == #Rows`; in a PASS file
  `#PassDUT == #Rows` (all scopes).

### Scopes (user ruling 2026-12-17: all three offered)

| Scope | Files produced | Merge behaviour | `#Scope` value |
|-------|----------------|-----------------|----------------|
| **Wafer** (default) | one file per WAFER_ID present in loaded data | merged across STDFs; latest measurement per die wins (app-side supersede ranks: merge-utility order authoritative when files were merged, else STDF timestamps — same rule as the wafer-merge feature) | `Wafer:<WAFER_ID>` |
| **STDF** | one file per source Fid | no cross-file merge — that file's DUTs as measured; rows superseded by a newer file are counted in `#SupersededDUT` but, like every scope, never written to the lists | `STDF:<fid>` |
| **All** | single file covering everything | merged per WAFER_ID exactly as Wafer scope; non-wafer DUTs included with empty WaferID | `All` |

- In Wafer/All scopes superseded rows are **replaced, not emitted** — the
  FAIL list is exactly the re-measure set.
- Non-wafer DUTs (no WAFER_ID): included in STDF and All scopes (empty
  WaferID/X/Y); excluded from per-wafer files (no wafer to re-measure). In
  merged scopes they dedupe through the same machinery, by
  `(temperature, PART_ID)`.
- Multiple wafers in All scope are separated by the WaferID column; rows
  stay sorted FileID→DUT within each wafer group (wafer groups in WAFER_ID
  order).

### File scope, provenance & exclusions

- **Checked files only.** The export covers the files selected in the main
  window (`getCheckedFiles()`), never the whole database. This matches the
  app-wide convention (every view and the wafer list are checked-file
  driven) and the supersede machinery itself, which takes `selected_fids`.
- **Merge-utility provenance limit.** When files were loaded through the
  Merge utility, one Fid contains several physical STDFs (`File_List` PK is
  `(Fid, SubFid, Filename)`), while `Dut_Info` has **no SubFid column** —
  per-DUT physical attribution does not exist in the database (same-group
  files collapse in the loader; by design, per the issue #20 diagnosis).
  Rules that follow:
  - `#SourceFile=<fid>:<filename>` is emitted **once per physical STDF**; in
    merge mode several lines share one Fid.
  - The `FileID` column is always `Dut_Info.Fid` — in merge mode it
    identifies the merge **group**, not a physical file.
  - STDF scope produces one file per Fid; in merge mode there is no single
    physical stem, so the name falls back to `DUTLIST_FID<fid>_<LIST>.csv`.
- **Exclusions.** Only the app's manual DUT exclusions apply (the
  `(fid, dutIndex)` pairs from the DUT Summary context menu); result
  filters (#210) and view filters do not (non-goal above). Order:
  supersession is computed first on the full checked-file population, then
  manual exclusions drop rows — so excluding a die's *latest* measurement
  removes the die entirely rather than resurrecting an older run (matches
  the app's view behaviour, where both filters are independent row drops).
  `#Exclusions` counts the rows manual exclusions dropped.

### File naming

Generated names (user picks the output directory; the utility does not ask
per file):

- Wafer scope: `DUTLIST_<WAFER_ID>_<PASS|FAIL>.csv`
- STDF scope: `DUTLIST_<source-stem>_<PASS|FAIL>.csv` (source filename
  without extension)
- All scope: `DUTLIST_ALL_<PASS|FAIL>.csv`

### Example — full merged FAIL file

```
#STDF-DUT-LIST 1.0
#ListType=FAIL
#SourceFile=1:LOT42_W1.stdf
#SourceFile=2:LOT42_W1_retest.stdf
#LotID=LOT42
#ProductID=XYZ-100
#Generated=2026-12-17T14:03:11Z
#Generator=STDF-Viewer-NG 4.1.0
#Scope=Wafer:W1
#HideReMeasured=on
#Exclusions=3
#TotalDUT=4972
#PassDUT=4100
#FailDUT=844
#UnknownDUT=28
#SupersededDUT=0
#Rows=872
DUT,FileID,PartID,PartTXT,Temperature_C,HWBin,SWBin,WaferID,X,Y,Head,Site,TestsExecuted,TestTime_ms,Result
1,2,SN000001,"Lot 42, rev A",25,5,5,W1,113,76,1,1,152,340,FAIL
2,1,SN000002,,25,5,10,W1,114,76,1,1,152,298,UNKNOWN
```

(File 2 re-measured die 1 and it still fails → FileID=2 is the winning
measurement. Die 2 was only measured in file 1 and is indeterminate →
UNKNOWN, folded into the FAIL list. `#Rows=872 = 844+28`.)

## UI design

- New Utility-menu action **"Export DUT Lists…"** (toolbar Utility dropdown,
  same pattern as "To XLSX"): `STDF-Viewer.py` hook only — create the action,
  add it to `utilityMenu`, connect to a handler that opens the new dialog.
- New fork-owned dialog `deps/uic_stdDutListExport.py` (naming follows the
  existing `uic_std*` panel convention):
  - **Scope** combo: Per wafer (default) / Per STDF / All wafers.
  - **Lists**: PASS and FAIL checkboxes, both checked by default.
  - **Output directory** picker (QFileDialog, like the converter panels).
  - **Export** button → progress bar (reuse the loader-progress pattern) →
    completion message with the list of written files.
  - Disabled (with tooltip) until STDF data is loaded.
- Pure writer module `deps/dut_list_export.py`: no Qt imports; takes fetched
  DUT rows + scope + list type, returns/writes files. Testable without a GUI.
- Data path: existing `DatabaseFetcherRust` fetches (DUT summary rows, file
  list, wafer info) + `dut_supersede.compute_latest_fid_ranks` for merged
  scopes. If the formatted `DUT Flag` string proves awkward for Result
  parsing, prefer an existing raw-Flag fetch over new Rust (frozen
  directory).

## Decisions (user rulings, 2026-12-17)

1. Approach A — hybrid preamble + CSV body.
2. UNKNOWN folds into the FAIL list.
3. Export unit default = WAFER_ID merged across STDFs, latest wins; the FAIL
   list is precisely the re-measure set.
4. Utility offers per-wafer / per-STDF / all-wafer scope choices.
5. Consumer is an external tool; format must be broadly usable, not
   tailored to one reader.

## Builder's calls (agent decisions, flagged for review)

- **Checked files only:** the export covers the files selected in the main
  window (`getCheckedFiles()`), never the whole database — the app-wide
  convention every view follows.
- **Exclusions respected, supersede-first:** only the app's manual DUT
  exclusions apply (result filters #210 and view filters do NOT — non-goal).
  Supersession is computed first on the full checked-file population, then
  manual exclusions drop rows, so excluding a die's *latest* measurement
  removes the die entirely rather than resurrecting an older run (matches
  the app's view behaviour). `#Exclusions` counts the rows dropped.
- **Uniform SUPERSEDED rule:** superseded rows are never written to either
  list in any scope — counted in `#SupersededDUT` only. Rationale: the FAIL
  list is the re-measure set; a superseded measurement is not a re-measure
  target.
- **Merge-mode provenance limits** (see "File scope, provenance &
  exclusions"): `#SourceFile` one line per *physical* STDF (several lines
  may share one Fid); the `FileID` column is the merge-group Fid;
  per-DUT physical attribution does not exist in the database
  (`Dut_Info` has no SubFid); STDF scope in merge mode names files
  `DUTLIST_FID<fid>_<LIST>.csv`.
- **Timestamps in UTC** (`…Z`) — unambiguous across timezones for an
  archival/machine field.
- **Both lists in one action** by default (checkboxes let the user pick
  one) — matches "export the DUT FAIL list and the DUT PASS list".
- **Wafer group order in All scope:** WAFER_ID ascending; within a group,
  FileID→DUT.
- **Dialog naming/placement** follows the `uic_std*` + Utility-menu
  precedent; hook in `STDF-Viewer.py` is ~10 lines with a `# fork(falbany):`
  marker.
- **Milestone-1 note:** if the quarantine-light layout lands first, these
  files move to the NG zone (`viewer_extensions/`); the hook shape is
  unaffected.

## What's left to the builder (plan phase)

- **Reuse `deps/dut_supersede.py`, don't re-implement:** it already has
  `parse_dut_record` / `build_dut_records` and the field parsers
  (`_parse_head_site`, `_parse_bin`, `_parse_xy`, `_parse_status`) — the
  supersession state, match key (per the user's "Match Wafer XY" setting)
  and temperature scoping all come from `compute_latest_fid_ranks` +
  `compute_latest_only_exclusions`. The pure writer module consumes its
  outputs and adds only the formatting/writing layer.
- Exact fetch reuse: confirm `full_dut_summary_rows` covers every column
  (Head/Site come from the formatted "Head N - Site M" string — parsed
  inside `dut_supersede` already).
- Result parsing strategy (formatted flag string prefix vs raw Flag) —
  verify against `Dut_Info.Flag` availability in existing fetches; the
  classification rule itself is fixed (see "Result classification").
- Threading: which existing pattern to copy for non-blocking export
  (exporter's `generate_report` slot vs loader signals).
- Test fixtures: build a small SQLite DB (two Fids, one shared WAFER_ID,
  re-measured die, one UNKNOWN, one excluded DUT) and assert file contents
  byte-for-byte; unit-test the writer purely (no Qt).
- transDict entries for the new UI strings (English + zh_CN, following the
  existing translation flow).
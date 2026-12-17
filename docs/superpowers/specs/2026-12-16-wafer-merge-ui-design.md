# Design: Merged wafer map entry in the Wafer Selection list

**Date:** 2026-12-16 · **Author:** brainstorming session (falbany + agent) · **Status:** proposed

## Intent and why

The exporter has merged wafer maps since 2026-11-13: when a real `WAFER_ID`
spans 2+ loaded files (a re-measured wafer) and "Hide re-measured DUTs (keep
latest)" is on, it fuses the per-file wafer payloads die-by-die (latest file
wins each die) into an extra `Wafer {ID} (Merged)` worksheet
(`deps/exporter/wafer_merge.py`). The main UI has no equivalent: a re-measured
wafer shows as two separate maps in the Wafer tab, and the "Hide re-measured"
checkbox only affects DUT-level dedup (`deps/dut_supersede.py`), not the maps.
This design brings the UI to parity: a merged map appears as an extra entry in
the Wafer Selection list.

## Goals

1. **Extra list entry.** For every real (non-NULL/empty) `WAFER_ID` spanning
   **2+ checked files**, the Wafer Selection list gains one entry
   `"{WAFER_ID} (Merged)"` alongside the per-file entries. Per-file entries
   are unchanged. Placement: right after the last per-file entry of that
   wafer ID's group.
2. **Always present — no checkbox gating.** The entry appears whenever the
   wafer ID spans 2+ *checked* files, regardless of the "Hide re-measured
   DUTs (keep latest)" setting (user decision 2026-12-16, overriding the
   exporter's gating). The entry set is recomputed in `refreshWaferList`
   because it depends on which files are checked.
3. **Per-die supersede semantics, identical to the exporter.** The merged map
   is built die-by-die by the existing pure
   `deps/exporter/wafer_merge.py::merge_wafer_payloads`: latest file wins each
   die coordinate, dies measured once keep their result. "Latest" ordering uses
   the **app-side** helper `deps/dut_supersede.py::compute_latest_fid_ranks`
   — the same rule and the same plumbing the UI's DUT dedup already uses
   (`DatabaseFetcher.getFileDates()` + `DataInterface._mergeMode`).
   **`deps/exporter/dedup.py` is NOT reused** (user decision 2026-12-16).
   The two load modes resolve "latest" as follows (user decision 2026-12-16,
   merge-utility case called out explicitly):
   - **Merge-utility mode** (`DataInterface.isMergeMode() == True`, i.e. the
     DB was produced by the merge panel): the user deliberately ordered the
     files, so the order IS the rule — `force_merge_order=True` makes
     `compute_latest_fid_ranks` return rank = Fid, and the merged map walks
     payloads ascending by Fid so the **last group in the user-built merge
     list wins each die**. Fid order must not be second-guessed by timestamps
     in this mode.
   - **Open-button mode** (files opened one by one): Fid is arbitrary open
     order and must not be trusted — rank follows MRR `FINISH_T`, fallback
     MIR `START_T`, tie → Fid.
   - Accepted limitation inherited from the 2026-11-13 design: dies
     re-measured *within* one merge group are already collapsed by the
     loader, so the superseded-die marker can only flag re-measures across
     different Fids/groups.
4. **Re-measured dies flagged visually.** Superseded dies (measured in 2+
   files) get a visible marker on the merged map — an orange outline around
   those dies — mirroring the exporter's bold orange border. The cell/die
   still shows the latest result. `merge_wafer_payloads` already returns the
   superseded coordinate set; the UI draws it.
5. **Merged map respects the same view filters as per-file maps.** Site
   selection, issue #210 result/manual-die filters, DUT exclusions and
   temperature masks apply to each per-file payload before merging, exactly
   as they do for the per-file map fetches.
6. **Unit tests** for the new `DataInterface` merge fetch (ordering via
   `compute_latest_fid_ranks`, payload fusion, superseded set, NULL/empty ID
   exclusion, single-checked-file → no merged entry) and for the list-entry /
   routing plumbing.

## Non-goals

- No changes to the exporter or its merged sheets.
- No changes to the Rust loader / DB schema.
- No changes to the "Hide re-measured DUTs (keep latest)" checkbox semantics
  (DUT-level dedup only).
- The stacked wafer entry (`waferIndex == -1`) is untouched.
- NULL/empty `WAFER_ID` wafers are never merged (same rule as the exporter:
  two unrelated NULL-ID wafers must never cross-supersede).

## Anti-goals (would make this a failure even if it "works")

- A merged map whose die values come from the *older* file.
- Merged entries appearing for wafers measured in only one checked file.
- Merged entries leaking into the list when their files are unchecked.
- Counts/statistics on the merged map disagreeing with the merged grid.

## Constraints

- `WaferMap.setWaferData` (deps/ChartWidgets.py:1854) consumes the
  `getWaferMapData` dict shape (`Bounds`, `ID`, `Info`, `Data`, `Statistic`,
  `Palette`); `merge_wafer_payloads` consumes/returns the `getWaferReportPayload`
  `map` shape (`Bounds`, `ID`, `Info`, `Data`, `Statistic`, `Palette`, `BinPF`,
  `Properties`). The shapes are near-identical; the builder writes the small
  adapter between merged output and the widget.
- The merged entry spans multiple fids and cannot be a plain
  `(waferIndex, fid, waferID)` tuple in `completeWaferList`; it needs a
  reserved marker that `parseTestString`/`refreshWaferList`/selection routing
  understand.
- The main window calls `DataInterface` synchronously on the UI thread for
  chart fetches (STDF-Viewer.py:2007); the merged fetch does N per-file
  payload fetches — same pattern, heavier, acceptable.
- `WaferMap` renders dies as pyqtgraph scatter items; the orange outline is an
  overlay pass on the superseded coordinates, not a per-die widget change.

## Approaches considered

1. **Merge glue inside `DataInterface` — CHOSEN.** New sibling fetch, e.g.
   `getMergedWaferMapData(...)`: fetches per-file payloads, orders them with
   `compute_latest_fid_ranks`, calls the existing pure `merge_wafer_payloads`,
   returns the merged map dict + superseded coords. The main window adds the
   list entry in `refreshWaferList` and routes its selection to the new fetch.
   Pros: matches the app's "all fetches live in DataInterface" pattern;
   reuses tested merge semantics and the existing rank plumbing; no exporter
   `dedup.py` import. Cons: one more method in an already large class.
2. **Merge glue in the main-window layer.** Selection handler does the
   fetches/merge inline. Rejected: multi-fetch orchestration and ranking in
   the largest file in the repo, away from the other data logic.
3. **Merge in the Rust/DB layer.** Rejected: already rejected 2026-11-13 for
   the exporter (provenance-dependent ordering, duplicated logic, no other
   consumer).

## Decisions made (in conversation)

| Decision | Call |
|---|---|
| Merged wafer presentation | Extra "(Merged)" entry in Wafer Selection; per-file maps stay |
| Gating | Always present when WAFER_ID spans 2+ checked files; NO checkbox |
| Re-measured die marker | Yes — orange outline on superseded dies in the merged map |
| Rank/ordering source | `deps/dut_supersede.py::compute_latest_fid_ranks`; `deps/exporter/dedup.py` NOT reused |
| Merge-utility mode | Order is authoritative: rank = Fid, last group in the user-built merge list wins each die (`force_merge_order=True` via `DataInterface._mergeMode`); timestamps only used in open-button mode |
| Merge core | Reuse `deps/exporter/wafer_merge.py::merge_wafer_payloads` (pure, tested); user's exclusion named only `dedup.py` — flagged in conversation, no objection |
| Architecture | Approach 1: glue in `DataInterface` |

## Left to the builder

- Reserved marker scheme for the merged entry (e.g. `waferIndex = -2`, or a
  sentinel tuple form) and its plumbing through `parseTestString`,
  `refreshWaferList` and the selection dispatch.
- Which per-file fetch feeds the merge (`getWaferReportPayload` vs
  `getWaferMapData`) and the exact adapter to the widget shape.
- Orange outline implementation in pyqtgraph (outline vs. border overlay
  item) and the exact hex (exporter uses the palette-fallback orange
  `#FE7B00`).
- Merged entry label sanitization for odd wafer IDs.
- Click behavior on the merged map: proposed — a die click resolves to the
  winning (latest) file's DUT for cross-tab selection; superseded older-file
  DUTs are not selectable from the merged map.
- Whether the merged entry restores selection across file-checkbox changes
  like per-file entries do today.

## Amendment 2026-12-16: die-basis counting everywhere (post-merge review)

The maintainer's duplicate-file probe and exported-sheet comparison surfaced
two counting divergences, resolved by ruling:

1. **GUI map legends counted DUT measurements, the export counted dies.**
   `getWaferCoordsDict` returns one row per DUT (`Supersede=0`, no grouping),
   so a die re-measured *within* one file (reprobe, new PART_IDs) was counted
   once per measurement in the GUI legend (e.g. SBIN 1 = 1378 entries on 1294
   dies) while the exported sheet's SW table counts the deduplicated die grid
   (live COUNTIF, ruling of 2026-11-12 in `deps/exporter/charts.py`). The
   export cannot count entries (one cell = one sbin), so the GUI moved:
   `getWaferMapData` now collapses every die to its last measurement
   (`dedupe_wafer_coords`, same last-write rule as `build_wafer_grid`) before
   counting. GUI legend = GUI map = exported table = exported map.
   This supersedes the earlier "per-file entries and maps stay unchanged"
   scope line for the legend/map COUNTS only; per-file entries, selection and
   routing are untouched, and the Detailed Info stat table remains DUT-based.
2. **The merged sheet showed a die re-measured intra-file under its OLD
   sbin.** The merge emitted sbin groups string-sorted; the sheet's
   last-write-wins dedup then picked whichever group sorted last (8 over 2/17/20)
   instead of the true latest measurement. `merge_wafer_payloads` now keeps
   sbin groups in first-appearance (measurement) order, matching the per-file
   payload's group order, so a duplicated file's merged sheet is identical to
   its per-file sheet.

The merged map's "latest file wins each die" semantics, the superseded-die
orange outline, and the exporter's outputs are unchanged by this amendment
(only the GUI counts/visual align to the export).
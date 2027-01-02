# Export Menu Design — one Export entry, four destinations

Date: 2026-12-29
Status: approved (2026-12-30 — pure dropdown ruled; selection contract refined ×2: DUT filters window-fed, tests+wafers dialog-local; v3 dialog mockup approved and captured on #102). Amended 2027-01-02 (user-directed, via #106): SQLite Database… added as the fourth destination; item counts, append rules and reuse targets updated accordingly.
Issues touched: #90 (STDF export with filters), #24 (DUT PASS/FAIL lists), #89 (STDF writer, backend of #90), #106 (SQLite database export)

## Intent and why

The toolbar's **Export** button opens exactly one thing today: the Excel
report dialog. Export is becoming a *family* of destinations, not a single
dialog:

1. **Excel Report** — today's XLSX report dialog (exists).
2. **STDF File** — write the (merged, filtered) dataset back out as STDF
   (#89 writer + #90 filtered export).
3. **Device States** — the DUT PASS/FAIL list export designed in #24
   (approved spec lives on the `feature/dut-list-export` branch).
4. **SQLite Database** — write the dataset out as a clean, documented
   SQLite analysis database for external tools — pandas/DuckDB/SQL
   (issue #106; design decisions captured there, spec to follow).

The user picked the menu shape explicitly: the Export button becomes a
**pure dropdown** — clicking it always opens the menu, the same idiom as
the existing Utility button. Excel Report stays the first item and keeps
Ctrl+E as its direct shortcut, so the everyday path is unchanged in cost.

## Current state (evidence)

- Toolbar layout, generated form: `deps/ui/forms/stdfViewer_MainWindows.py:944-948`
  — `Open · Merge · Fail Marker · Export · Settings`; spacer; Utility
  (widget) · About (`STDF-Viewer.py:437-444`).
- `actionExport`: Ctrl+E, tooltip "Customize a STDF report"
  (`stdfViewer_MainWindows.py:1098-1100`), wired to
  `MyWindow.onExportReport` → `self.exporter.showUI()`
  (`STDF-Viewer.py:359`, `:661-663`, dialog created once at `:342`).
- Dropdown precedent: `utilityBtn` is a `QToolButton` + `QMenu` +
  `ToolButtonPopupMode.InstantPopup`, menu-indicator hidden by stylesheet
  (`STDF-Viewer.py:419-435`).
- Load gating: `onLoadState` disables a named-action list including
  `actionExport` (`deps/loader.py:289-297`).
- The exporter dialog is created once and refreshed per load
  (`exporter.refreshUI(...)` in `updateData`, `deps/loader.py:157-163`).

## Goals

- One Export entry point that scales to all export destinations.
- Zero regression on the Excel path: same dialog, same Ctrl+E, same
  enable/disable behavior.
- Discoverable homes for the upcoming exports; no dead menu items in
  the shipped state.
- Consistent toolbar idiom (pure dropdown = Utility's pattern; theme QSS
  follows issue #22's palette rules).

## Non-goals

- The internal design of the STDF export dialog (format options,
  compression, supersede choice) — that is #89/#90's own design and
  implementation.
- The internal design of the Device States dialog — #24's approved spec
  on `feature/dut-list-export` owns it. This effort touches neither its
  code nor its spec; it only reserves the menu slot (see decided item 5).
- The internal design of the SQLite Database dialog — #106's own spec
  owns it (analysis schema, the "Export all" checkbox). This effort
  only reserves the menu slot (amended 2027-01-02).
- A menubar (the app has none today; the toolbar is the menu bar).

## Anti-goals (what would make this a failure)

- Making the Excel report slower or less obvious to reach.
- Shipping menu items that open nothing (dead entries).
- A second, competing "export" concept in the Utility menu (Utility keeps
  session/font/conversion duties; export duties move under Export).

## Decided (by the user)

1. **Pure dropdown**: the Export button always opens a menu on click;
   no split-button default action. Same pattern as Utility
   (`InstantPopup`, hidden menu-indicator).
2. **Four menu items** (three at approval; `SQLite Database…` added by
   the 2027-01-02 amendment, #106), in this order, ellipsis = opens a
   dialog:
   - `Excel Report…` (Ctrl+E)
   - `STDF File…`
   - `Device States…`
   - `SQLite Database…`
3. "Device States" is the user's chosen label for #24's DUT PASS/FAIL
   list export; when #24 is implemented, its spec gets a one-line
   placement amendment (was "Utility → Export DUT Lists…", now this
   menu; the dialog title may keep the DUT-list wording). The amendment
   itself belongs to #24's work, not this effort.
4. **Menu items carry icons** (ruled in the 2026-12-29 mockup session —
   browser pick + terminal confirmation). Fitting icons come from the
   existing `getIcon` set; the builder picks the closest match (four
   icons as of the 2027-01-02 amendment).

## Decided (my call, flagged for review)

5. **Ctrl+E stays bound to the Excel Report item only.** The new items
   get no shortcuts for now (avoids collisions; add later if a
   destination earns one).
6. **The menu lands with the STDF File export (#89/#90).** At landing,
   Excel + STDF File are enabled; the `Device States…` item is appended
   by #24's own implementation later, and `SQLite Database…` the same
   way by #106's (amended 2027-01-02). No dead items at any point.
   *Note: the pairing question was put to the user without an answer —
   this is my call, chosen because the STDF export is this session's
   stated priority while #24's branch contains no code yet (implementing
   it would smuggle a whole second feature into this effort). Easy to
   swap for "menu + Device States" or "menu alone" before the plan.
7. **Gating keeps `actionExport` and adds the new controls.** The p7
   regression test (`tests/test_p7_load_gating.py`) hard-pins
   `GATED_ACTIONS` including `actionExport` and drives a stub holder that
   never runs `MyWindow.__init__` — so `actionExport` **stays** in the
   disable list (it remains the Excel Report item, keeping the object
   name and Ctrl+E-dies-during-load behavior). The Export `QToolButton`
   and the new menu actions (STDF File…, Device States…, SQLite
   Database… — as each lands) are *added* to the gated set; the button
   disable is getattr-guarded (`getattr(self, "exportBtn", None)`) — the
   same house pattern as the `statusZone` guards in `deps/loader.py`. The
   test's `GATED_ACTIONS` tuple gains the new entries.
8. **"What you see is what you get" is the rule for DUT-level filters**
   (ruled 2026-12-30, refined twice the same day): files, sites, heads,
   temperatures, supersede/result modes come from the Filters panel and
   no dialog re-asks them. **Tests AND wafers are exempt by ruling**:
   both stay per-export choices inside each export dialog (dialog-local,
   default = all), because reports often target more tests/wafers than
   the window is currently charting. The Excel report meets none of the
   DUT-level half today (its dialog re-asks everything dialog-side,
   reset per load); the refactor is issue #102 (collapse to one page,
   window-fed DUT filters, inlined test + wafer pickers). This menu's
   STDF File export consumes the same plumbing and the same picker
   pattern. (Whether the STDF dialog also offers an explicit "export
   everything, ignore current filters" override is that dialog's own
   design question — the default is the current view. The SQLite
   dialog answered its own version on 2027-01-02: an "Export all"
   checkbox skips the DUT-level drop-sets — superseded DUTs are kept
   and flagged, not dropped; the default stays the current view.)
9. **No Utility-menu changes** in this work (Utility keeps Load/Save
   Session, Add Font, To-XLSX converter untouched; `actionToXLSX` is a
   *format conversion* utility, not a data export — it stays).

## Left to the builder

- Exact widget assembly: retire `actionExport` as a toolbar action vs.
  keep it as the Excel menu item inside the new `QMenu` (either works;
  keep the object name so tests/theme references survive).
- Pick the menu-item icons from the existing `getIcon` set (user ruled:
  items carry icons; decided item 4 — four items as of the 2027-01-02
  amendment).
- Theme/QSS for the button (mirror `utilityBtn`; palette-driven per #22).
- Translation entries for the changed/new labels — four, not two:
  `Excel Report…` (today's action is just "Export"), `STDF File…`,
  `Device States…`, `SQLite Database…` (`transSrc.py` + `self.tr(...)`).
- Test placement: offscreen tests for menu construction, item order,
  gating during a fake load (extending `GATED_ACTIONS`), and Ctrl+E
  routing.
- Branching: this work starts from `main` (the current checkout is the
  unpushed `feat/ui-p7-states-feedback` branch — do not stack on it); the
  generated form is hand-edited in this repo (no `.ui` sources), so
  widget assembly is a plain code edit.

## Open implementation note (for #89/#90, not this design)

The STDF File dialog should follow #50's save-dialog hygiene (start in
`recent_dir`, prefilled name) from its first commit, since it is new UI —
don't inherit the old dialogs' bad habit. It also depends on #102's
window→export plumbing (the WYSIWYG selection source): land #102 first or
build the plumbing as part of the STDF work, not a third copy.

## Reusable widget: the current-view strip

Ruled by the maintainer (2026-12-30, approving the v3 mockup — captured on
#102): the **"Exporting — current view" strip is a reusable widget**, not a
one-off of the Excel dialog. Every dialog in the Export menu embeds it so
the DUT-level contract is *displayed*, not just documented.

**Contract:**

- Read-only. One input: a summary dict of the current window state, e.g.
  `{files: "3 files · merged", sites: "Sites 0–3", heads: "Heads 0",
  temps: "-40 °C · 25 °C · 125 °C", modes: ["Latest Only", "Fail only"]}`.
- Gray chips = population actually in view (the DUTs the charts render);
  blue chips = active modes with visible effect (Latest Only, Fail only,
  …). A mode chip is absent when the mode is off — nothing to advertise.
- Fixed caption: "Follows the Filters panel — change filters in the main
  window".
- Tests and wafers are **never** strip chips (dialog-local per the
  contract); a dialog's own pickers announce those populations.
- Refreshes whenever the dialog is opened (dialogs are created once and
  re-shown, so the strip must re-read state on show, not on construction).

**Reuse targets:** Export Excel Report (#102, first), STDF File… (#90),
Device States… (#24), SQLite Database… (#106). The approved mockup:
`screenshots/export_dialog_v3_mockup.png` (also embedded on #102).

**Left to the builder:** the class name and home (a small `QWidget` under
`deps/ui/`, fed by `deps/reporting.py`-derived state, is the natural fit),
theme integration per #22, and the exact chip layout algorithm.

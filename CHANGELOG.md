# Changelog

All notable changes to STDF-Viewer-NG are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed

- **Exports mirror what you see** (issue #102): the Excel report now reads its
  DUT-level filters — files, sites, heads, temperatures, Latest Only, Pass/Fail
  result mode, manual DUT exclusions — live from the Filters panel, exactly
  what the charts render. The Report Generator dialog collapsed from a
  3-page wizard to one page: a read-only "Exporting — current view" strip
  (the same widget the upcoming STDF-File and Device-States exports reuse),
  the test picker (defaulting to **all** tests), a new wafer chip grid with
  "(Merged)" entries (defaulting to all wafers), the sheet grid and the
  output path. The duplicated File/Head/Site grids and DUT Selection/Result
  groups are gone, and with them the config keys they wrote (`Hide Remeasured`,
  `Keep All Runs`, `Match Wafer XY`, `DUT Result Filter`, `Exclude Aborted`,
  `Export Manual Exclusions`) — old config files load unchanged. The test
  lists stretch with the dialog so the page fits without an outer scrollbar
  (the canvas scrolls only when the wafer rows or a small window need it),
  and the dialog re-applies its themed surfaces when shown so its cards and
  wells render correctly in both Light and Dark. The test picker shows the
  Available/Export counts, the Search box filters both lists at once (re-applied
  after every move), and the move buttons sit centred between the lists. The
  Wafers section moved above Report Content, hides when the loaded data has no
  wafers, and deactivates (visibly dimmed) when Wafer Map is unchecked — as do
  the Modern-only options when the Modern report format is off. Report Content
  gained All/None buttons beside its title, and every control carries a guidance
  tooltip explaining its job and interactions.

### Added

- **States & feedback** (issue #71): the app now tells you where it stands. An
  empty chart tab stops being a glare-white field and shows a themed empty state
  — a ghost trend glyph, "Select a test to plot" with the real Filters-panel
  shortcut (`Ctrl+Shift+F`), or "No data for this selection" when a selection
  comes back empty — in both themes. The status bar gained permanent context that
  transient messages no longer blank out: a load-state dot (gray no database /
  amber loading / green ready) with `N files loaded · M tests · K sites` on the
  left, the current selection (`Selected: 1136 · sim3_ref`) and the last chart
  build's render time on the right, and transient messages in between. During a
  load, the bare percentage strip became a labelled progress chip — `Loading
  3 files… 64%` while parsing, `Building charts… 7/12` while rendering — with
  Stop still prominent; the existing mid-parse gating of Open/Merge/Export/Fail
  Marker/session actions is now pinned by a regression test against the real
  generated form. (Focus-visible keyboard rings, the issue's fourth item, are
  deferred to the PyQt5 → PySide6 migration.)
- **Test Statistics table refresh** (issue #70): the numbers-first table now reads
  like one. A new **Cp** column (issue #70 follow-up) sits beside Cpk with the same
  threshold-aware chip treatment — every Cp/Cpk value renders as a tinted pill that
  always prints its number (green ≥ `cpk_thrsh`, amber between the threshold and 1.0,
  red below 1.0, `N/A`/`∞` plain), so an off-centre process with a healthy two-sided
  spread is visible at a glance. The row identity became a real first **Test** column
  — semibold `test_num · name` over a muted `Head · Sites · File · temp` line with the
  full string as tooltip — and it sorts, as does every column: numeric-aware with
  `N/A`/`∞` pinned last, the caret persisting across re-selections and tab switches.
  Numeric columns right-align to their decimal point in the app's monospace default;
  the header is uppercase, small and muted; zebra gives way to 1 px hairlines; the
  last column stretches so the horizontal scrollbar stays away until the new Min/Max
  columns genuinely need it. A slim vertical rail inside the table's left edge
  carries the row count and four icon actions — TSV copy of the selection, one-sheet
  xlsx export of the selected rows (never re-queries the data layer), a name-keyed
  column chooser (Test Name hides by default — the identity line already says it)
  and a comfortable/compact density toggle that applies on the spot — reclaiming the
  standalone toolbar's height on the dock. Bin Summary, Wafer and Correlation join
  the same language: a real header line with bare values (the per-bin columns are
  the union across rows and the bin names live in the header tooltips), the
  two-line identity column, the rail and the unified row heights, with the bin
  colour fills kept — while the full-report xlsx export stays byte-identical (it
  never reads the on-screen tables). Density and hidden columns are session
  settings; the toolbar strings re-translate with the language. Wafer statistics
  now count each die once at its latest measurement — matching the map legend and
  the xlsx report — with a new "Wafer Statistics: Per die" Settings checkbox
  restoring the legacy all-measurements counting for re-probed wafers.
- **Correlation tab** (issue #54): the built-but-hidden Correlate view is now a
  real analysis tool — an interactive two-test value scatter with correlation
  statistics, the visual answer to "does this DC value track that AC value?".
  The Test Selection list stays active on the tab and drives the "A" tests
  (X axis) while one combo picks "B" (Y), producing one chart per pair
  (A1×B, A2×B, …) with the same batching/progress/Stop machinery as the other
  tabs. Each panel (one per file) draws a site-colored scatter of matched DUTs
  with a dashed y = x identity line and the least-squares fit line, hover tips
  show both values and the DUT index in the theme's tooltip colors, and the
  rectangle pick-mode selects every DUT sharing a coordinate and feeds the
  existing DUT data / exclusion actions. The bottom statistics table gains one
  row per pair with n, Pearson r, Spearman ρ and the fit's slope and intercept
  (numpy-only math in `deps/correlation.py`; the fit corrects the issue
  sketch's `B = a + r·A` shorthand). Values pair strictly within one run (same
  file, head and site) and non-finite readings are excluded from the
  population; cross-run correlation by PART_ID is a documented follow-up. The
  exporter's Test Correlation Map (co-failure screening) is unchanged.
- **Histogram boxplots** (#59) show each site's median, quartiles and whiskers
  beside its bars in both chart orientations and exported images. The Histo Plot
  settings let you hide the boxplots or just the outlier points.
- **Filters panel refresh** (issue #69): one collapsible section idiom for
  Tests/Wafers, Files, Temperatures, Sites, Heads and Devices. The checkbox
  sections (Files, Temperatures, Sites, Heads) show a live selected count
  ("n of m") while a selection is active, falling back to the plain total;
  Devices shows displayed/total device counts while filters hide any
  (plain total otherwise, hidden when nothing is loaded — the in-section
  "Excluded: N" chip + Reset stay). Inline search with `Ctrl+F` focus and
  a live "n of m" count; a 3 px accent-bar selection; and persisted
  splitter sizes and section collapse states with a double-click reset.
- **Ten more font choices**: the bundle now ships Atkinson Hyperlegible
  Next, DM Sans, Geist, Geist Mono, Google Sans, IBM Plex Mono, IBM Plex
  Sans, Noto Sans, Open Sans and Roboto (all SIL OFL) next to the existing
  JetBrains Mono and LXGW WenKai Mono — all selectable under Settings →
  Font, with no extra install step.

### Changed

- **The main window is split into seven single-responsibility mixins** (issue
  #81): the 3,230-line `MyWindow` class now composes FiltersPanel, ChartsTabs,
  StatsPanel and DataTables mixins under the new `deps/panel/` package (one
  module per visible surface) with Loader, Reporting and DUT-selection mixins
  flat in `deps/` beside the domain engines. Every method moved verbatim —
  zero behavior changes and the test suite passes unchanged — while
  `STDF-Viewer.py` shrinks from 3,542 to 865 lines of entry-point surface, and
  a new structural pin test guards the composition against double definitions.

### Fixed

- Wafer-map report KPI cards classify each die by its own `PRR.PART_FLG`
  result (issue #103, report path): when a tester writes a missing or
  non-P/F soft-bin pass/fail code, the exported sheet's Yield/Fails/Total
  cards used to read every die as Unknown (Yield 0.00% / 0 fails on a
  fully failing wafer). The payload now carries per-die statuses keyed by
  the deduplicated die grid (coordinate-latest wins, Keep All decodes
  superseded runs' real result), the cards classify from them — feeding
  live `COUNTIF` formulas over the per-die status map — and the merged
  wafer sheet unions the statuses with the newest file winning a shared
  coordinate. That P/F map renders like the soft-bin maps beside it,
  behind one blank spacer column so the two grids read as distinct
  maps: numeric X/Y axis cells (a coordinate copies as a number, not
  text), conditional formatting in the theme's green/red (neutral
  yellow for unknown) over the P/F/U markers, and print setup placing
  it on the sheet's second printed page (manual column break, over-
  then-down page order, explicit print area covering the donut).
  Soft-bin `BIN_PF` stays where it belongs: the map palette and the
  fallback for synthetic payloads without per-die statuses.
- Closing a trend chart or histogram no longer raises an error if a final
  resize arrives after its layout has been removed.
- Hovering a point on the Trend tab shows its tooltip again in split mode:
  pyqtgraph 0.14 passes `data=` to every tip callable and the trend tip did
  not accept it, so the hover died with a TypeError before rendering.
- Fail markers now use the same test flags as the Test Statistics failure count
  when filtering DUTs or when a test summary is missing its failure count. A
  timeout alone no longer marks a test as failed (#29).
- The report exporter and converter now accept a filename such as
  `report.xlsx` when the current directory is writable (#35). (docs(release): add the Correlation tab to the changelog)
- Stacked wafer maps now render all dies in green when no dies failed (#30).
- Clearing the Cpk threshold or histogram bin count in Settings now keeps the
  previous value while applying other valid edits. The threshold respects the
  decimal separator used by the input field (#34).
- File groups now select the latest start and finish times across subfiles
  by UTC instant when their local offsets differ (#38).
- The font chosen in Settings now applies to the selection lists: the
  app-wide font pass used to skip `QListView` widgets — a leftover from the
  language-switching era — so the Filters-panel test and wafer lists and
  both Export-dialog test lists kept the old family. They follow the
  Settings font now, at startup and on every change, whether the Export
  dialog is open or hidden.

## [4.2.0] - 2026-12-19

### Added

- **Dockable sidebar and Test Statistics panels** (#1): the selection sidebar
  and Test Statistics table can be docked around the chart area, floated to
  another monitor or closed, and restored from the new View drop-down in the
  header bar (with icons, tooltips and Ctrl+Shift+F/T/R shortcuts); dock layout
  is remembered between runs and Reset Layout restores the defaults.
- **Light/Dark theme selection** (#22): the Settings panel offers Light, Dark
  or Auto (follow the system theme); the choice applies immediately to the
  whole application. Charts keep their light background in every theme.
- **Bar Graph Orientation and Infinite Values settings** (#48): the Histo Plot
  page of the Settings panel now exposes the existing bar orientation
  preference — Horizontal or Vertical bars for Histogram and Bin charts — and
  the General page exposes Infinite Values (Hide or Clamp to range for ±Inf
  test values). Both apply live to the open view and the statistics table.
  The Settings dialog also opens sized to fit its standard pages within the
  screen, so they start without scrollbars and refit as files or fonts change.
- **Native installers, built with Briefcase** (issue #4): a `.dmg` for macOS (Apple
  silicon only), an `.msi` for Windows and a `.deb` for Linux. They are the only
  installers a release ships. `make briefcase-dev` runs the app as Briefcase packages
  it, and `make briefcase-package-local` builds the installer of the current system.
- **`STDF-Viewer` and `stdf-viewer` commands** (#13): an installed package exposes
  both spellings.
- **Merged wafer map in the Wafer Selection list** (issue #20): a real `WAFER_ID`
  measured in 2+ checked files gains one extra `"{WAFER_ID} (Merged)"` entry right
  after its per-file entries — selecting it draws the die-by-die fused map (the
  latest file wins each die, per the same supersede rule as the DUT Summary) with
  re-measured dies outlined in orange, matching the Excel exporter's merged
  worksheet. Per-file maps, the stacked wafer entry and the exporter are unchanged.
- **Batched chart construction with progress and Stop** (#46): selecting many tests
  builds charts in small timer slices instead of freezing the window; the existing
  progress indicator and Stop button show progress, Stop keeps the panels already
  built and drops the rest, and a new selection or tab change cancels the in-flight
  build.
- This changelog: the Linux package ships it as its documentation.

### Changed

- **Interaction colors follow the theme tokens** (#52): the table/list
  selection highlight now mixes toward the app accent blue (`#009DEB`) instead
  of a separate `#0096FF`, and the pick-mode overlay colors plus the trend
  mean/median/limit/spec pens are named tokens in `deps/theme.py` rather than
  per-class literals.
- **Quality gates and Makefile targets**: Ruff, Pylint and Pyright checks now
  cover the UI layer and `STDF-Viewer.py` as well as the exporter, with shared
  `make` quality targets and the codebase formatted and cleaned up to pass them.
- **Modern theme styling** (#22): both Light and Dark use refined slate-tinted
  surfaces with WCAG-readable text, rounded buttons/inputs/tabs/group boxes,
  a underlined tab bar, modern table headers and rounded scrollbars, all driven
  by palette roles so live theme switches restyle open windows and dialogs.
- **Wafer map legends count distinct dies, matching the export** (issue #20):
  the GUI map legend used to count one entry per DUT measurement, so a die
  re-measured within one file (reprobe with new PART_IDs) inflated the counts
  and the yield share (e.g. SBIN 1 shown as 1378 entries on 1294 real dies).
  The map now collapses every die to its last measurement — the same
  last-write rule the exported sheet grid applies — so the GUI legend, the
  GUI map and the exported table/map agree cell-for-cell. The Detailed Info
  stat table keeps its DUT-based numbers.
- The project names Florent Albany (falbany) as its maintainer; Noon Chen
  remains credited as the original author.
- `uv` is the documented way to install, and `requirements.txt` is gone (#13).
- CI runs on the `-latest` runners and packages only with Briefcase; the legacy
  PyInstaller build tooling is removed and Intel Mac builds are dropped (#4, #27).

### Removed

- The unused legacy PyInstaller packaging kit (`build_tools/`, its spec files,
  templates and pickles), the parked `.github/workflows/build.yml.disabled`
  workflow, the `pyinstaller` dev dependency and `scripts/frozen_check.py`'s
  PyInstaller-only `modules` mode (#27).
- The deprecated Cython/OMP STDF parser (`deps/cystdf/`, the upstream V3
  loader) that nothing imports — the Rust helper replaced it — along with its
  stale wheel exclusion, bundle pruning entry and ignore/attributes rules (#40).

### Fixed

- The **File Selection** group in the Filters panel stays visible and usable
  when a huge amount of files is loaded: its checkbox grid starts capped at
  four visible rows and scrolls the remaining checkboxes instead of growing
  the group box beyond the sidebar and collapsing/clipping the selection, and
  the splitter handle still resizes it between one row and the full grid.
- The **Temperature Selection** checkboxes use the same inner margins as
  **File Selection** instead of sitting flush against the group box border.
- The merged wafer map counts SBINs on the same basis as the per-file maps
  (issue #20): loading the same file twice used to show fewer DUTs in the
  `"(Merged)"` legend than in either per-file legend, because the merge
  collapsed every die to one cell while per-file legends count one entry per
  measurement of a die. Both now count distinct dies (see the Changed entry
  above), identical files merge to identical counts, and the merged sheet no
  longer shows a die re-measured within one file under its OLD sbin — the
  merged payload keeps the per-file sbin group order, so the sheet's
  last-write dedup picks the true latest measurement instead of whichever
  sbin number sorts last.
- An installed package ships its fonts, and keeps its settings, logs, databases and
  user-added fonts in the app-data folder of the user, not next to the code (#13).
- The Linux `.deb` declares `libgssapi-krb5-2`, so it starts on a clean Ubuntu system (#4).
- The main window's **Temperature Selection** and **File Selection** group boxes no
  longer leave a dead band below their checkboxes (#22): they were forced to a
  hand-rolled height (`50 + rows × (checkbox + 7)`) that overshot their content.
  They now hug their natural height (title + grid + margins), so the checkboxes sit
  tight inside the box at every row count.
- The **Detailed Info `QToolBox` tabs no longer clip their text** (#22): the tab
  button height is fixed by the style at font-metrics height + 8px, so the previous
  7px vertical padding left a content area 8px shorter than the text and cut off the
  bottom of the glyphs on real font rendering. The vertical padding is now 2px, which
  keeps the full text visible at every font size and DPI.
- The **File Info list is densified** (#22): its rows were locked at their
  content height plus 20px, making every line far taller than the dense DUT
  Summary table. Rows now use their natural content height, so the two tables
  share the same compact line height.
- The Report Generator's **File/Head/Site page no longer scrolls sideways**
  (#22): the screen cap used to shrink the dialog below the page's natural
  width, putting a horizontal scrollbar over the Split Temperature checkbox.
  The width cap is now raised to the page's natural width — on a narrow
  screen the dialog may extend past the screen edge rather than scroll
  sideways — while the height stays screen-capped and the page keeps
  scrolling vertically.

## [0.0.1] - 2026-12-15

First release of STDF-Viewer-NG, the maintained continuation of
[noonchen/STDF-Viewer](https://github.com/noonchen/STDF-Viewer), published as a GPLv3
fork with full credit to the original author.

### Added

- **Excel report exporter** on xlsxwriter, greatly accelerated (about twice as fast
  to export): Report Overview, Test Statistics matrix, wafer heat maps, stacked
  wafers, donut charts, DUT Summary, DUT Status (the transposed DUT Summary), a bin
  map per wafer with a live cell grid, the merged bin map of re-measured wafers, and
  a Test Correlation Map.
- **DUT selection**: Latest-Only, the three-way supersede mode (Keep All, R&R), wafer
  (X, Y) matching, the Pass/Fail/Exclude-Aborted result filter, and the exclusion of
  selected DUTs by hand. The exporter honors all of it.
- **Temperature selection**: Part IDs tagged with their temperature, charts split per
  file and temperature, and a Split Temperature option in the exporter.
- **Installers and releases from CI** (issue #3): tests and lint gates on pull
  requests; a draft release with four installers and `checksums.txt` on a tag.

### Fixed

- Charts are no longer cropped, and multi-file charts come out equalized, on screen
  and in exports.
- The report generator dialog stays within the screen, whatever the number of files.

### Changed

- The version of the app is the git tag; nothing in the repository carries a version
  number (issue #3).

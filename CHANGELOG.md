# Changelog

All notable changes to STDF-Viewer-NG are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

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

### Fixed

- Fail markers now use the same test flags as the Test Statistics failure count
  when filtering DUTs or when a test summary is missing its failure count. A
  timeout alone no longer marks a test as failed (#29).
- The report exporter and converter now accept a filename such as
  `report.xlsx` when the current directory is writable (#35). (docs(release): add the Correlation tab to the changelog)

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

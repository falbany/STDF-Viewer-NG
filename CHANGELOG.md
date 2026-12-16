# Changelog

All notable changes to STDF-Viewer-NG are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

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
- This changelog: the Linux package ships it as its documentation.

### Changed

- The project names Florent Albany (falbany) as its maintainer; Noon Chen
  remains credited as the original author.
- `uv` is the documented way to install, and `requirements.txt` is gone (#13).
- CI runs on the `-latest` runners and packages only with Briefcase; the PyInstaller
  workflow is deactivated as `.github/workflows/build.yml.disabled` until parity is
  proven, and Intel Mac builds are dropped (#4).

### Fixed

- The merged wafer map counts SBINs on the same basis as the per-file maps
  (issue #20): loading the same file twice used to show fewer DUTs in the
  `"(Merged)"` legend than in either per-file legend, because the merge
  collapsed every die to one cell while per-file legends count one entry per
  measurement of a die. The merged map now counts the surviving measurements
  per die — identical files merge to identical counts — and its percent shares
  use the same basis. The exported sheets are unchanged (their bin tables were
  already live counts over the deduplicated die grid).
- An installed package ships its fonts, and keeps its settings, logs, databases and
  user-added fonts in the app-data folder of the user, not next to the code (#13).
- The Linux `.deb` declares `libgssapi-krb5-2`, so it starts on a clean Ubuntu system (#4).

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

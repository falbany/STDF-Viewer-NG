# STDF Viewer <img src="screenshots/stdfViewer.png" height=50>

[![CI](https://github.com/falbany/STDF-Viewer-NG/actions/workflows/ci.yml/badge.svg)](https://github.com/falbany/STDF-Viewer-NG/actions/workflows/ci.yml) [![release](https://github.com/falbany/STDF-Viewer-NG/actions/workflows/release.yml/badge.svg)](https://github.com/falbany/STDF-Viewer-NG/actions/workflows/release.yml) [![license](https://img.shields.io/github/license/falbany/STDF-Viewer-NG)](https://github.com/falbany/STDF-Viewer-NG/blob/main/LICENSE)

STDF Viewer is a free, fast and powerful GUI tool to visualize STDF (semiconductor Standard Test Data Format) data files.

**Maintainer:** Florent Albany (falbany) ([GitHub](https://github.com/falbany)) — <florent.albany@gmail.com>

**Original author:** Noon Chen (noonchen) ([GitHub](https://github.com/noonchen))

> **STDF-Viewer-NG** is an actively maintained continuation of [noonchen/STDF-Viewer](https://github.com/noonchen/STDF-Viewer), published as a GPLv3 fork with full credit to the original author. It adds, among other things, a greatly accelerated xlsxwriter-based Excel report exporter (Report Overview, Test Statistics matrix, wafer heat maps, stacked wafers, donut charts, DUT Summary), extended DUT Selection (Latest-Only, 3-way Keep-All-R&R supersede, wafer (X, Y) matching, Pass/Fail/Exclude-Aborted filters, manual DUT exclusion), Part-ID temperature tagging with per-temperature chart splits, chart export fixes, and native installers built with Briefcase. Future work: a web frontend.

| [中文版](README_CN.md) |

<img src="screenshots/mainUI.png">

## Table of Content

- [STDF Viewer ](#stdf-viewer-)
  - [Table of Content](#table-of-content)
  - [**Build**](#build)
    - [Using `uv`](#using-uv)
    - [pip and pipx](#pip-and-pipx)
    - [Native installers](#native-installers)
  - [**Usage**](#usage)
    - [Open STDF files](#open-stdf-files)
    - [Merge STDF files](#merge-stdf-files)
    - [Find failed test items](#find-failed-test-items)
    - [Looking for DUT info](#looking-for-dut-info)
    - [Display GDR \& DTR](#display-gdr--dtr)
    - [Analyzing test data](#analyzing-test-data)
      - [Test data](#test-data)
      - [Trend chart](#trend-chart)
      - [Histogram](#histogram)
    - [Analyzing bin distribution](#analyzing-bin-distribution)
    - [Viewing wafer maps](#viewing-wafer-maps)
    - [Read complete test data of specific DUTs](#read-complete-test-data-of-specific-duts)
      - [From `DUT Summary`](#from-dut-summary)
      - [From `Test Summary`](#from-test-summary)
      - [From Plots](#from-plots)
    - [Generating an Excel report](#generating-an-excel-report)
    - [Settings](#settings)
    - [Utilities](#utilities)
      - [Load \& Save Session](#load--save-session)
      - [Add Font](#add-font)
      - [Converter](#converter)
  - [**Having issues?**](#having-issues)
  - [**Acknowledgements**](#acknowledgements)
  - [**License**](#license)
  - [**Download**](#download)
  - [**Contributions**](#contributions)

## **Build**

Prerequisites:

- Python 3.13+
- [Rust](https://www.rust-lang.org/tools/install), unless you build with `uv`: it installs a toolchain by itself when it finds none

> [!NOTE]
> You might need to install `patchelf` in some Linux distributions to build.

### Using `uv`

1. Install [uv](https://docs.astral.sh/uv/#installation).
2. Install the project, its dependencies and `rust_stdf_helper` from the checkout:

```shell
uv sync
```

1. Run the app from the checkout:

```shell
uv run STDF-Viewer
```

1. Or install the `STDF-Viewer` command globally:

```shell
uv tool install --editable .
STDF-Viewer
```

### pip and pipx

`pip` ignores `[tool.uv.sources]`, so install `rust_stdf_helper` first.

With pip:

```shell
pip install ./deps/rust_stdf_helper
pip install .
STDF-Viewer
```

With pipx:

```shell
python -m pip wheel ./deps/rust_stdf_helper -w dist
pipx install . --pip-args="--find-links dist"
```

### Native installers

[Briefcase](https://briefcase.beeware.org/) builds the installers of the releases: a `.dmg` for macOS (Apple silicon), an `.msi` for Windows and a `.deb` for Linux. Each one is built on its own system; macOS also needs the [command line tools of Xcode](https://developer.apple.com/xcode/).

```shell
make briefcase-dev              # run the app as Briefcase packages it
make briefcase-package-local    # build the installer of this system, in dist/
```

Both run `make wheels` first, the wheel of `rust_stdf_helper` that the installers need. The installers are not signed with a certificate: the first launch asks you to confirm.

## **Usage**

### Open STDF files

STDF Viewer supports files under STDF V4 and V4-2007 Specification, ZIP\*, GZ and BZIP compressed STDF files can also be opened without decompression.

STDF files can be opened in 3 ways:

1. Select STDF files in a file dialog by clicking `open` button on the toolbar.
2. Right click on a STDF file and select STDF Viewer to open.
3. Drag STDF files into the GUI to open.

If multiple STDF files are selected, compare mode is automatically enabled, you will see multiple sections in a single plot

**\*Note**: ZIP format support is limited, works only if:\*

- _ZIP file is not password protected._
- _Contains only 1 file per ZIP._
- ~~_ZIP file is created using `DEFLATE` compression method, which is the default on popular OSs' native zip tool._~~ (V4.0.0)

<br>

### Merge STDF files

(Introduced in V4.0.0) Open the merge panel by clicking `Merge` button on the toolbar, user can add multiple files in merge groups,
files in a same group will be merged into a single file and index 0 is regarded as the first file in a group.

<img src="screenshots/merge panel.png">

Adding multiple merge groups is also supported, in case you'd like to compare merge groups.

<img src="screenshots/merge result.png">

<br>

### Find failed test items

By clicking the `Fail Marker` button on the toolbar can paint all failed test items in <span style="color:red">red</span>, if the `Find Low Cpk` is enabled in `Settings`, test items with Cpk lower than the threshold (can be set in `Settings`) will be painted in <span style="color:orange">orange</span>.

<img src="screenshots/failmarker.png">

<br>

### Looking for DUT info

DUTs' info can be viewed in `Detailed Info` -> `DUT Summary`. Each line in the table represents a single DUT, and it will be marked in <span style="color:red">red</span> if this DUT is failed.

(Introduced in V4.0.0) Superseded DUTs will be marked in grey. A normal stdf file will contains several K DUTs, in order to improve performance, DUT Summary will not load all DUTs to the table, but if you want to load all, right click on the table and select `Fetch All Rows`.

If STDF files contain multiple heads and/or sites, you may also filter out the DUTs of non-interest by selecting specific heads and/or sites in `Site/Head Selection`.

DUTs' info can be sorted by any columns. For instance, the screenshot below showing the result of sorting the DUTs by Part ID.

<img src="screenshots/dut summary.png">

<br>

### Display GDR & DTR

All the GDR (Generic Data Record) and DTR (Datalog Text Record) will be listed in `Detailed Info` -> `GDR & DTR Summary`. The precise location of GDR & DTR is hard to trace, the relative location compared to PIR/PRR is given instead.

For GDR, each line in the `Value` column represents a V1 data, which is displayed in the format of `{V1 index} {V1 data type}: {V1 data}`.

Same as DUT Summary table, use `Fetch All Rows` to load all data into the table.

_Note: Data of `Bn` & `Dn` type is shown in HEX string._

<img src="screenshots/GDR DTR summary.png">

<br>

### Analyzing test data

**\*Importance Notice**: Functional Tests (FTR) have no test value, instead, the test flag is used as the test value for drawing trend charts and histograms\*

All test items in the STDF file will be shown in the `Test Selection`, in which you can select single or multiple test item(s). The search box below can help you find test item(s) more easily.

Statistic (Cpk, mean, std dev, etc.) of the test items in the selected heads and sites is displayed in `Test Statistics`.

#### Test data

Select test item(s) and then navigate to `Detailed Info` -> `Test Summary`. Each row is a DUT that's been tested in the selected heads and sites, data of selected tests will be appended to the rightmost column.

<img src="screenshots/test summary.png">

#### Trend chart

Display interactive trend charts of test item(s), y axis is the value of the test item, x axis is the index of DUTs that's been tested in selected head and site. You can hover over the point to show more information.

<img src="screenshots/trend interactive.png">

If the test have PAT enabled, e.g. high/low limits in PTRs are changing over duts, the dynamic limits will be shown instead.

<img src="screenshots/trend dynamic limit.png">

#### Histogram

Display interactive histograms of test item(s), y axis is the test value distribution. ~~you can hover over the rectangle to display its data range and dut counts.~~

<img src="screenshots/histo.png">

<br>

### Analyzing bin distribution

Display histograms of dut counts of each hardware bin and software bin in selected heads and sites.

`Test Statistic` table displays the dut counts, bin name, bin number and precentage, bins with DUT counts of 0 will be hidden.

<img src="screenshots/bin.png">

<br>

### Viewing wafer maps

If STDF files contain wafer information (WCR, WIR, WRR records), the `Wafer Map` tab will be enabled.

There is a stacked wafer map at the top of `Wafer Selection` that summarizes the total count of fail dut in each (X, Y) coordinates of all wafermaps in the current file.

<img src="screenshots/wafer stacked.png">

Other entries in `Wafer Selection` represents the wafer maps in the file, color of each die is determined by its software bin.

<img src="screenshots/wafer.png">

You can hide some software bins by clicking icons in the legend.

<img src="screenshots/wafer hide.png">

<br>

### Read complete test data of specific DUTs

In some cases, it would be helpful to see the detailed test results of some DUTs, as shown below. It can be achieved by several methods in the STDF Viewer.

<img src="screenshots/dut data table.png">

#### From `DUT Summary`

Select row(s) of interest and right click, click `Read selected DUT data` in the context menu.

<img src="screenshots/dut summary read dut data.png">

#### From `Test Summary`

Select cell(s) of interest and right click, click `Read selected DUT data` in the context menu.

<img src="screenshots/test summary read dut data.png">

#### From Plots

Right click on a plot and select `Data Pick Mode`, select a region of interest then right click and select `Show Selected DUT Data`. Remember you can use legend icon to hide some data to help you select.

<img src="screenshots/trend interactive 2.png">

<img src="screenshots/histo interactive.png">

<img src="screenshots/bin interactive.png">

<img src="screenshots/wafer interactive.png">

<br>

### Generating an Excel report

Almost all information displayed on STDF Viewer can be exported to an Excel report through the single-page Export Excel Report dialog. Every control carries a tooltip explaining what it does.

<img src="screenshots/export dialog.png">

- **Current view**: a read-only summary of the filters and DUT selection the report will use; change them in the main window.
- **Tests**: the searchable dual-list test picker. Search filters both `Available` and `Export list`; move tests with `>`, `>>`, `<`, `<<` or by double-clicking a row. It defaults to all tests.
- **Wafers**: shown when the loaded files contain wafer data. The pills select the wafers to export (per-file, merged and stacked heat map); the section is disabled while `Wafer Map` is unchecked.
- **Report Content**: the sheets to include; `All` / `None` toggle every available content. Modern-only options (`Test Correlation`, `Report Overview`, `Stacked Wafer Map` and `Split Temperature`) are disabled when `Modern report format` is unchecked.
- **Output File**: the destination `.xlsx` path, typed directly or chosen with `Browse…`.

Each checkbox in `Report Content` will be saved in an individual sheet in the report.

- `File Info`: File properties, MIR, MRR, ATR, RDR and SDR info.
- `DUT Summary`: Content in DUT Summary table, test data will be added if test items are selected.
- `Trend Chart`: Trend Plot + Statistics.
- `Histogram`: Histogram Plot + Statistics.
- `Bin Chart`: Bin Plot + bin summary.
- `Wafer Map`: All Wafermap Plots, plus the Stacked Wafer Map heat map when the stacked pill is selected (Modern report format only).
- `Test Statistics`: Statistics of all selected test items; split per temperature with `Split Temperature` (Modern report format only).
- `GDR & DTR Summary`: All GDR and DTR info.
- `Test Correlation`: Test Correlation Map (Modern report format only).
- `Report Overview`: Report Overview summary sheet (Modern report format only).

The numbers of figures/data in the report are based on numbers of tests in `Export list` and selected Heads and Sites.

The dialog follows the selected light or dark theme, and unchecking `Modern report format` in the footer switches back to the classic report:

**Dark theme**

<img src="screenshots/export dialog dark.png">

**Classic report format** (Modern-only options disabled)

<img src="screenshots/export dialog classic.png">

<br>

### Settings

STDF Viewer offers a global setting UI, which can change the appearance of figures, colors of each sites/bins, etc. in STDF Viewer or the exported report.

The description should be self-explanatory, feel free to play it around.

<img src="screenshots/setting.png">

### Utilities

There is a `Utilities` button on toolbar from V4.0.0.

<img src="screenshots/utilities.png">

#### Load & Save Session

You can save current parse cache as a session so that you don't have to reload STDF files again, it can be helpful if you need to access some STDF multiple times.

#### Add Font

This process is much simpler then previous releases. All you need to do is select a `.ttf` font and select it in `Settings`!

#### Converter

This tool can dump STDF records into a xlsx file, it can be used for debugging.

<br>

## **Having issues?**

If you have encountered any error, follow these steps to create a report:

1. Open STDF-Viewer and click `About` in the top-right corner.<img src="screenshots/how to open debug panel.png">
2. Click `debug` button to show the debug panel.<img src="screenshots/debug panel.png">
3. Click `Display Log File` to print all the error logs on the screen; If the error is file-related, click `STDF Record Type Reader` and select the file that triggers the error.
4. Click `Save Result` and create an issue on the [NG issue tracker](https://github.com/falbany/STDF-Viewer-NG/issues).

## **Acknowledgements**

STDF Viewer uses code from the following open sources, much thanks to their authors.

- [rust-stdf](https://github.com/noonchen/rust-stdf) <- by Noon Chen
- [pyqtgraph](https://github.com/pyqtgraph/pyqtgraph)
- [flate2](https://crates.io/crates/flate2)
- [bzip2](https://crates.io/crates/bzip2)
- [rusqlite](https://crates.io/crates/rusqlite)

Not used in version 4.0.0 and above:

- ~~[minizip](https://www.winimage.com/zLibDll/minizip.html)~~
- ~~[hashmap](https://gist.github.com/warmwaffles/6fb6786be7c86ed51fce)~~
- ~~[message_queue](https://github.com/LnxPrgr3/message_queue)~~

Not used in version 3.0.5 and above:

- ~~[pystdf](https://github.com/cmars/pystdf)~~

<br>

## **License**

STDF Viewer is licensed under GPL V3.0, which means the software is free but I don't take any responsibilites if anything goes wrong due to the usage of the STDF Viewer, it is always safe to be skeptical about the results or images on the STDF Viewer.

The icons that I designed for STDF Viewer is licensed under [Attribution-NonCommercial 4.0 (CC BY-NC 4.0)](https://creativecommons.org/licenses/by-nc/4.0/).

<br>

## **Download**

The installers are on the [releases page](https://github.com/falbany/STDF-Viewer-NG/releases). Each release carries the three native installers, built with Briefcase:

- `STDF-Viewer-<version>-macos-arm64.dmg`
- `STDF-Viewer-<version>-windows-x64.msi`
- `STDF-Viewer-<version>-linux-amd64.deb`

They are not signed with a certificate, so the first launch asks you to confirm: on macOS _Privacy & Security → Open Anyway_, on Windows _SmartScreen → More info → Run anyway_. `-linux-amd64.deb` is built on the Ubuntu version of the `ubuntu-latest` runner (currently Ubuntu 26.04) and depends on the Python of that distribution.

<br>

## **Contributions**

Pull requests and bug reports are always welcomed. See [CONTRIBUTING.md](CONTRIBUTING.md) for how to report an issue, set up a development environment and run the checks before opening a pull request.

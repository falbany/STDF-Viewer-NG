# Light/Dark theme selection — design

- Repo: `falbany/STDF-Viewer-NG` (GPLv3 fork of `noonchen/STDF-Viewer`)
- Date: 2026-12-17
- Branch: `feature/theme-selection`
- Issue: #22

## Intent

Users should be able to choose a **Light**, **Dark** or **Auto** (follow-system)
theme in the Settings panel. The theme applies to the **whole application** —
main window, menus, tables and every dialog (Settings, Exporter, Merge, DUT
Data, Debug, Loading) — **except pyqtgraph charts/plots, which stay light**.

## Goals

- Three theme choices persisted in `STDF-Viewer.config`: `Light`, `Dark`, `Auto`.
- `Auto` resolves the OS theme at startup (Windows registry, macOS defaults,
  Linux gsettings; fallback `Light`).
- Switching the theme in Settings applies **immediately** (no restart); open
  dialogs pick the new theme up when reopened.
- Material Design–inspired dark palette (hand-rolled, no new dependency).
- Charts (pyqtgraph) keep their white background in every mode.

## Non-goals

- **Live re-theming while the app runs** when the OS theme changes in `Auto`
  mode (Windows `WM_SETTINGCHANGE` listening). `Auto` re-resolves at startup
  and whenever the user applies Settings. Stretch only.
- Pixel-perfect Material rendering. The QML *Qt Quick Controls* Material style
  (doc.qt.io/qt-6/qtquickcontrols-material.html) is QML-only and cannot be
  used by this QtWidgets app; we take Material **colors and feel** on the
  Fusion engine.
- Theming the exported Excel/PDF reports (they have their own look).
- Restyling the vendored `cystdf`/`rust_stdf_helper` trees or upstream headers.

## Constraints

- PyQt5 / Qt 5.15 Widgets — no `QStyleHints.colorScheme` (Qt 6.5+), so `Auto`
  needs platform-specific OS queries.
- **No new runtime dependencies** (project convention; rules out `qt-material`,
  whose PyPI page lists PySide6/PyQt6 only).
- The app already runs `app.setStyle('Fusion')` in `run()`
  (`STDF-Viewer.py`), so dark mode = Fusion + dark palette; light mode =
  Fusion + default palette (today's look). Packaging (Briefcase/PyInstaller)
  unchanged.
- pyqtgraph is globally configured `background='w'` in
  `deps/ChartWidgets.py:54` — charts are light by construction; the palette
  must not leak into them.

## Approaches considered

1. **A1 — hand-rolled Material palette on Fusion (chosen).** One new module
   builds a Material dark `QPalette` (`#121212` window, `#1E1E1E`/`#2C2C2C`
   surfaces, light text hierarchy); applied app-wide via `QApplication.setPalette`
   so every dialog inherits it. Zero dependencies, small surface, charts
   untouched. Trade-off: Fusion widget shapes, not QML-Material rendering.
2. **A2 — `qt-material` library.** Authentic Material look out of the box, but
   it is a full QSS stylesheet (clashes with existing hardcoded stylesheets,
   themes pyqtgraph too unless excluded), PyQt5 support is not officially
   listed, and it adds a runtime dependency. Rejected.
3. **B — full QSS themes (light.qss + dark.qss).** Total control but a large,
   permanent maintenance burden and high risk of visual gaps. Rejected.

## Decisions (user-confirmed unless marked as my call)

- **Scope:** whole application except pyqtgraph charts/plots (user).
- **Modes:** Light / Dark / Auto (user).
- **Engine:** Material colors on Fusion, hand-rolled (user: "A1 with material
  style").
- **Immediate application**, no restart (proposed, user did not object).
- **Config key:** `GeneralConfig.theme`, alias `"Theme"`, values
  `"Light" | "Dark" | "Auto"`.
- **Default value: `"Light"`** — *my call*: preserves today's look for existing
  users after upgrade; dark/Auto are opt-in. (Alternative: `"Auto"`.)
- **Accent/highlight color: keep the app's existing blue `#009DEB`** — *my
  call*: branding continuity; Material dark surfaces carry the look.
- **Settings UI placement:** a "Theme" combo box on the **General** page,
  created programmatically in `stdfSettings.__init__` following the fork
  precedent (issue #30 added the Part-ID regex row the same way), placed in
  the next free grid row — no edit of the generated
  `deps/ui/stdfViewer_settingsUI.py`.
- **New module `deps/theme.py`** following the `deps/temperature.py` /
  `deps/dut_supersede.py` fork pattern: pure functions + thin Qt glue,
  unit-testable.

## Changes

1. **`deps/theme.py` (new)**
   - `MATERIAL_DARK` color constants; `build_dark_palette() -> QPalette`.
   - `resolve_system_mode() -> "Light" | "Dark"` per platform:
     - Windows: registry `HKCU\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize\AppsUseLightTheme` (`0` → Dark).
     - macOS: `defaults read -g AppleInterfaceStyle` (present → Dark).
     - Linux: `gsettings get org.gnome.desktop.interface color-scheme`
       (`prefer-dark` → Dark); any failure → `Light`.
   - `apply_theme(app, mode)`: `Dark` → `app.setPalette(build_dark_palette())`;
     `Light`/`Auto`+light → restore the style's standard (light) palette.
2. **`deps/SharedSrc.py`** — `GeneralConfig.theme` field (alias `"Theme"`,
   default `"Light"`, values validated to the three modes).
3. **`STDF-Viewer.py` (`run()`)** — after `app.setStyle('Fusion')`, apply the
   saved theme (`Auto` resolved via `resolve_system_mode()`).
4. **`deps/uic_stdSettings.py`**
   - `__init__`: add the "Theme" combo (Light/Dark/Auto) to the General page.
   - `initWithParentParams`: populate it from `settings.gen.theme`.
   - `getUserSettings`: read it back.
   - `applySettings`: when `gen.theme` changed, call `apply_theme` immediately
     (same live-application pattern as the Part-ID regex, user ruling 9).
5. **Hardcoded-light cleanup (small, targeted)** — the Settings dialog frame's
   hardcoded `#BEBDBF` button QSS and the exporter next/prev button QSS get
   palette-aware equivalents so they do not glare in dark mode; the orange
   transpose button (`uic_stdDutData.py`) is an intentional accent and stays.
6. **Tests — `tests/test_theme.py` (new)**
   - Palette builder returns a dark window color and light text.
   - `resolve_system_mode` per platform with the OS query mocked.
   - `apply_theme` swaps/restores the application palette.
   - Config round-trip: `"Theme" = "Dark"` survives dump/load; invalid values
     fall back to the default.
   - Settings dialog: combo reflects and returns the saved theme.
   - Charts: pyqtgraph global background stays `'w'` after a dark apply.
7. **`CHANGELOG.md`** — one `Added` bullet under `[Unreleased]`.

## Verification

- `uv run pytest` — new `tests/test_theme.py` plus the full existing suite
  (offscreen Qt) stays green.
- Manual: Windows light OS + `Auto` → light app; Windows dark OS + `Auto` →
  dark app; explicit Dark → dark app with white charts; switch theme in
  Settings → immediate restyle, no restart.
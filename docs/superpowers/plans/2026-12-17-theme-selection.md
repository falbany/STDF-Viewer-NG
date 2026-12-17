# Light/Dark Theme Selection Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let users pick Light, Dark or Auto (follow-system) theme in the Settings panel; the theme restyles the whole application immediately, while pyqtgraph charts stay light.

**Architecture:** One new module `deps/theme.py` builds a Material-inspired dark `QPalette` and applies it app-wide via `QApplication.setPalette` (the app already runs Fusion). A `theme` field on `GeneralConfig` persists the choice in `STDF-Viewer.config`; the Settings dialog gains a "Theme" combo on its General page (added programmatically, fork precedent). `Auto` resolves the OS theme at startup through platform-specific queries.

**Tech Stack:** Python 3.13, PyQt5 (Qt 5.15) `QPalette`/`QApplication`, pydantic + tomlkit (config), `winreg`/`subprocess` (Auto mode), pytest (offscreen Qt).

**Spec:** `docs/superpowers/specs/2026-12-17-theme-selection-design.md` (issue #22)

## Global Constraints

- **No new runtime dependencies.** Everything is stdlib + existing PyQt5/pydantic/tomlkit.
- Theme values are exactly `"Light"`, `"Dark"`, `"Auto"`; config alias `"Theme"`; default `"Light"`.
- Dark palette values (Material-inspired, fixed): Window `#121212`, Base `#1E1E1E`, Button `#2C2C2C`, text roles (`WindowText`, `Text`, `ButtonText`, `ToolTipText`) `#E1E1E1`, Disabled text `#7A7A7A`, Highlight `#009DEB` (the app's existing accent), HighlightedText `#FFFFFF`, AlternateBase `#1E1E1E`, Link `#4FC3F7`.
- **Charts stay light:** never touch `pg.setConfigOptions(...)` in `deps/ChartWidgets.py:54`; pyqtgraph keeps `background='w'` in every mode.
- **Do not edit generated UI files** (`deps/ui/*.py`) — add widgets programmatically in `deps/uic_stdSettings.py`, following the issue #30 precedent.
- Fork comment convention: `# fork(falbany): issue #22 — ...`.
- Tests run offscreen (`QT_QPA_PLATFORM=offscreen`, set in `tests/conftest.py` and per-module like `tests/test_temperature_ux.py`); the `qapp` fixture pattern is `QtWidgets.QApplication.instance() or QtWidgets.QApplication([])`.
- `Auto` resolves the OS theme at startup and on Settings apply; live re-theming on OS change (WM_SETTINGCHANGE) is a non-goal.

## Review Focus

- `Auto` mode on a machine where the OS query fails or is unsupported (no `gsettings`, locked registry, non-Windows/mac dev box): the app must start in Light, never crash. → pinned by `TestResolveSystemMode::test_query_failure_falls_back_to_light` (Task 1).
- A user-edited or corrupt config with an invalid `Theme` value (`"Neon"`, empty string): the app must fall back to `"Light"` instead of raising at load. → pinned by `TestConfigTheme::test_invalid_value_falls_back_to_light` (Task 2).
- Switching Light→Dark→Light must fully restore the original look (stale dark palette must not persist). → pinned by `TestApplyTheme::test_light_restores_standard_palette` (Task 1).
- The dark palette must not leak into pyqtgraph plots: global chart background stays `'w'` after a dark apply. → pinned by `TestChartsStayLight::test_pyqtgraph_background_stays_white_after_dark_apply` (Task 1).
- Widgets with hardcoded light QSS (the Settings dialog frame's `#BEBDBF` buttons) must remain readable in dark mode. → pinned by `TestSettingsFrameDarkCleanup::test_frame_qss_has_no_hardcoded_light_gray` (Task 5), plus manual check.

---

### Task 1: `deps/theme.py` — palette, apply, Auto resolution

**Files:**
- Create: `deps/theme.py`
- Test: `tests/test_theme.py`

**Interfaces:**
- Consumes: `deps.SharedSrc.getSetting()` (existing; returns `SettingParams`), `pyqtgraph` (already a dependency).
- Produces (used by Tasks 2–4):
  - `build_dark_palette() -> QtGui.QPalette`
  - `apply_theme(app: QtWidgets.QApplication, mode: str) -> None` — `"Dark"` installs the dark palette; anything else restores the style's standard palette.
  - `resolve_system_mode() -> str` — `"Dark"` or `"Light"`; never raises.
  - `apply_saved_theme(app: QtWidgets.QApplication) -> None` — reads `getSetting().gen.theme`, resolves `"Auto"` via `resolve_system_mode()`, calls `apply_theme`.
  - Constants: `THEME_MODES = ("Light", "Dark", "Auto")`, `DARK_WINDOW = "#121212"`, `DARK_BASE = "#1E1E1E"`, `DARK_BUTTON = "#2C2C2C"`, `DARK_TEXT = "#E1E1E1"`, `DARK_DISABLED = "#7A7A7A"`, `ACCENT = "#009DEB"`.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_theme.py` (module docstring cites the spec and issue #22; `os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")` before PyQt5 imports, per `tests/test_temperature_ux.py`):

```python
class TestDarkPalette:
    def test_material_dark_colors(self, qapp):
        p = build_dark_palette()
        assert p.color(QtGui.QPalette.Window).name() == "#121212"
        assert p.color(QtGui.QPalette.Base).name() == "#1e1e1e"
        assert p.color(QtGui.QPalette.Button).name() == "#2c2c2c"
        assert p.color(QtGui.QPalette.WindowText).name() == "#e1e1e1"
        assert p.color(QtGui.QPalette.Text).name() == "#e1e1e1"
        assert p.color(QtGui.QPalette.Highlight).name() == "#009deb"
        assert p.color(QtGui.QPalette.HighlightedText).name() == "#ffffff"
        assert p.color(QtGui.QPalette.Disabled, QtGui.QPalette.WindowText).name() == "#7a7a7a"
```

plus classes:

- `TestApplyTheme` (fixture `qapp`):
  - `test_dark_applies_dark_palette`: `apply_theme(qapp, "Dark")` → `qapp.palette().color(QtGui.QPalette.Window).name() == "#121212"`.
  - `test_light_restores_standard_palette`: capture `standard = qapp.style().standardPalette()`; apply Dark then `"Light"` → `qapp.palette().color(QtGui.QPalette.Window) == standard.color(QtGui.QPalette.Window)`.
  - `test_unknown_mode_restores_light`: `apply_theme(qapp, "Neon")` → window color equals the standard palette's.
- `TestResolveSystemMode` (monkeypatch `sys.platform` and the OS queries):
  - `test_windows_registry_dark`: platform `"win32"`, mocked `winreg` query returning `0` for `AppsUseLightTheme` → `"Dark"`; returning `1` → `"Light"`.
  - `test_macos_defaults`: platform `"darwin"`, mocked `subprocess.run` returning `AppleInterfaceStyle` = `Dark` → `"Dark"`; non-zero returncode → `"Light"`.
  - `test_linux_gsettings`: platform `"linux"`, mocked `subprocess.run` stdout `'prefer-dark'` → `"Dark"`; `'prefer-light'` → `"Light"`.
  - `test_query_failure_falls_back_to_light`: every query raising (`OSError`, `FileNotFoundError`, ...) → `"Light"`; unknown platform → `"Light"`.
- `TestApplySavedTheme` (monkeypatch `deps.theme.getSetting` with `types.SimpleNamespace(gen=types.SimpleNamespace(theme=...))`):
  - `test_auto_resolves_system_mode`: theme `"Auto"`, `resolve_system_mode` monkeypatched to `"Dark"` → app window `#121212`.
  - `test_explicit_dark_skips_resolution`: theme `"Dark"`, `resolve_system_mode` monkeypatched to raise → still dark (resolution not called).
  - `test_light_keeps_light`: theme `"Light"` → window stays light.
- `TestChartsStayLight`:
  - `test_pyqtgraph_background_stays_white_after_dark_apply`: import `deps.ChartWidgets` (sets the global pg options), `apply_theme(qapp, "Dark")`, then `pg.getConfigOption("background") == "w"`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_theme.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'deps.theme'` (or import errors for the new names).

- [ ] **Step 3: Implement `deps/theme.py`**

Header comment block matching the other `deps/` modules, then `# fork(falbany): issue #22 — light/dark theme selection`. Contents:

- The constants listed in **Interfaces** (exact hex values from Global Constraints).
- `build_dark_palette()`: build a `QPalette`, set the roles listed in Global Constraints (including their `Disabled` group counterparts for text roles), return it.
- `apply_theme(app, mode)`: `if mode == "Dark": app.setPalette(build_dark_palette()) else: app.setPalette(app.style().standardPalette())`.
- `resolve_system_mode()`: dispatch on `sys.platform` (`"win32"` / `"darwin"` / else-Linux); wrap each query in `try/except Exception` → `"Light"`:
  - Windows: `winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")` + `winreg.QueryValueEx(key, "AppsUseLightTheme")`; `0` → `"Dark"`, else `"Light"`.
  - macOS: `subprocess.run(["defaults", "read", "-g", "AppleInterfaceStyle"], capture_output=True, text=True, timeout=5)`; returncode `0` and stdout contains `"Dark"` → `"Dark"`.
  - Linux: `subprocess.run(["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"], capture_output=True, text=True, timeout=5)`; stdout contains `"prefer-dark"` → `"Dark"`.
  - Unknown platform → `"Light"`.
- `apply_saved_theme(app)`: `mode = getSetting().gen.theme`; `if mode == "Auto": mode = resolve_system_mode()`; `apply_theme(app, mode)`. Import `getSetting` explicitly: `from deps.SharedSrc import getSetting`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_theme.py -v`
Expected: all passed.

- [ ] **Step 5: Commit**

```bash
git add deps/theme.py tests/test_theme.py
git commit -m "feat(ng): add the theme module — Material dark palette, apply and Auto resolution (#22)"
```

---

### Task 2: `GeneralConfig.theme` config field

**Files:**
- Modify: `deps/SharedSrc.py` (`GeneralConfig`, after `report_overview`, before `file_symbols`)
- Test: `tests/test_theme.py` (append)

**Interfaces:**
- Consumes: `THEME_MODES` from Task 1.
- Produces: `GeneralConfig.theme: str` (alias `"Theme"`, default `"Light"`, invalid values coerced to `"Light"`); used by `apply_saved_theme` (Task 1) and the Settings dialog (Task 3).

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_theme.py`:

```python
class TestConfigTheme:
    def test_default_is_light(self):
        assert SettingParams().gen.theme == "Light"

    def test_round_trip_through_toml(self, tmp_path):
        settings = SettingParams()
        settings.gen.theme = "Dark"
        path = tmp_path / "config.toml"
        with open(path, "w", encoding="utf-8") as f:
            tomlkit.dump(settings.model_dump(by_alias=True), f)
        with open(path, "rb") as f:
            reloaded = SettingParams(**tomllib.load(f))
        assert reloaded.gen.theme == "Dark"
        assert '"Theme" = "Dark"' in path.read_text(encoding="utf-8")

    def test_invalid_value_falls_back_to_light(self):
        assert SettingParams(gen={"theme": "Neon"}).gen.theme == "Light"
        assert SettingParams(gen={"theme": ""}).gen.theme == "Light"
```

(Add `import tomlkit, tomllib` and `from deps.SharedSrc import SettingParams` at the top of the test module.)

- [ ] **Step 2: Run tests to verify it fails**

Run: `uv run pytest tests/test_theme.py -k ConfigTheme -v`
Expected: FAIL — `theme` attribute missing / no validation.

- [ ] **Step 3: Implement the field in `deps/SharedSrc.py`**

In `GeneralConfig`, after `report_overview`:

```python
    theme: str = Field("Light", alias="Theme")  # fork(falbany): issue #22 light/dark theme — "Light" | "Dark" | "Auto"

    @field_validator("theme")
    @classmethod
    def validate_theme(cls, v: str):
        # a corrupt or hand-edited config must not break startup
        return v if v in ("Light", "Dark", "Auto") else "Light"
```

The tuple is inlined on purpose: `deps/theme.py` imports `getSetting` from `SharedSrc` at module level (Task 1), so `SharedSrc` must **not** import from `theme` — that would be circular. `THEME_MODES` stays defined in `theme.py` for the UI and tests; the dependency direction is one-way (`theme → SharedSrc`).

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_theme.py -v`
Expected: all passed.

- [ ] **Step 5: Commit**

```bash
git add deps/SharedSrc.py tests/test_theme.py
git commit -m "feat(ng): persist the Theme setting in the config file (#22)"
```

---

### Task 3: Settings dialog — Theme combo + live apply

**Files:**
- Modify: `deps/uic_stdSettings.py` (`stdfSettings.__init__`, `initWithParentParams`, `getUserSettings`, `applySettings`)
- Test: `tests/test_theme.py` (append)

**Interfaces:**
- Consumes: `apply_saved_theme(app)` (Task 1), `GeneralConfig.theme` (Task 2), the existing `indexDic_*` pattern in `deps/uic_stdSettings.py`.
- Produces: `indexDic_theme = {0: "Light", 1: "Dark", 2: "Auto"}` and `indexDic_theme_reverse` (module-level, same pattern as `indexDic_lang`); widget `self.settingsUI.themeComboBox` (created programmatically, General page grid row 7).

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_theme.py`:

```python
class TestSettingsThemeCombo:
    def _dialog(self, qapp):
        from deps.uic_stdSettings import stdfSettings
        return stdfSettings()

    def test_combo_offers_the_three_modes(self, qapp):
        dlg = self._dialog(qapp)
        combo = dlg.settingsUI.themeComboBox
        assert [combo.itemText(i) for i in range(combo.count())] == ["Light", "Dark", "Auto"]

    def test_init_populates_from_saved_theme(self, qapp, monkeypatch):
        import deps.uic_stdSettings as mod
        from deps.SharedSrc import SettingParams
        saved = SettingParams()          # real model — initWithParentParams
        saved.gen.theme = "Dark"         # reads every gen/trend/histo field
        monkeypatch.setattr(mod, "getSetting", lambda: saved)
        dlg = self._dialog(qapp)
        dlg.initWithParentParams()
        assert dlg.settingsUI.themeComboBox.currentText() == "Dark"

    def test_get_user_settings_reads_the_combo(self, qapp):
        dlg = self._dialog(qapp)
        dlg.settingsUI.themeComboBox.setCurrentIndex(2)  # Auto
        assert dlg.getUserSettings().gen.theme == "Auto"


class TestApplySettingsThemeHook:
    def test_theme_change_applies_immediately(self, qapp, monkeypatch):
        import deps.uic_stdSettings as mod
        from deps.SharedSrc import SettingParams
        calls = []
        monkeypatch.setattr(mod, "apply_saved_theme", lambda app: calls.append(app))
        orig = SettingParams()                      # theme defaults to "Light"
        monkeypatch.setattr(mod, "getSetting", lambda: orig)
        dlg = mod.stdfSettings()
        dlg.settingsUI.themeComboBox.setCurrentIndex(1)   # Dark
        dlg.parent = types.SimpleNamespace(
            ui=types.SimpleNamespace(
                tabControl=types.SimpleNamespace(currentIndex=lambda: 0)),
            updateTabContent=lambda: None,
            updateStatTableContent=lambda: None,
            refreshTestList=lambda: None,
            clearTestItemBG=lambda: None,
            changeLanguage=lambda: None,
            onPartIdTempRegexChanged=lambda: None)
        dlg.applySettings()
        assert len(calls) == 1
```

(Add `import types` at the top of the test module; `ROOT` is added in Task 4.)

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_theme.py -k "ThemeCombo or ThemeHook" -v`
Expected: FAIL — `themeComboBox` attribute missing.

- [ ] **Step 3: Implement in `deps/uic_stdSettings.py`**

1. Module level, next to the other dicts:

```python
indexDic_theme = {0: "Light", 1: "Dark", 2: "Auto"}  # fork(falbany): issue #22
indexDic_theme_reverse = {v: k for k, v in indexDic_theme.items()}
```

2. In `__init__`, after the Part-ID regex block, following the same programmatic pattern (label + combo into `self.settingsUI.gridLayout`, next free row 7, label column 0 / combo column 1), with `# fork(falbany): issue #22 — theme selection on the General page` comment; populate the combo with `indexDic_theme.values()`; import `apply_saved_theme` at module top: `from .theme import apply_saved_theme`.

3. `initWithParentParams`: `self.settingsUI.themeComboBox.setCurrentIndex(indexDic_theme_reverse.get(settings.gen.theme, 0))`.

4. `getUserSettings`: `userSettings.gen.theme = indexDic_theme[self.settingsUI.themeComboBox.currentIndex()]`.

5. `applySettings`: add the flag `themeChanged = False`; set it when `origSettings.gen.theme != userSettings.gen.theme`; after `origSettings.updateConfig(userSettings)` and the refresh calls, invoke `apply_saved_theme(QtWidgets.QApplication.instance())` when `themeChanged` — directly (theme is app-global; no parent method needed, unlike the regex hook).

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_theme.py -v`
Expected: all passed.

- [ ] **Step 5: Commit**

```bash
git add deps/uic_stdSettings.py tests/test_theme.py
git commit -m "feat(ng): Theme combo in the Settings panel with live apply (#22)"
```

---

### Task 4: Startup wiring in `run()`

**Files:**
- Modify: `STDF-Viewer.py` (`run()`, right after `app.setStyle('Fusion')`)
- Test: `tests/test_theme.py` (append)

**Interfaces:**
- Consumes: `apply_saved_theme(app)` (Task 1), `getSetting()` (already loaded at startup by the existing config machinery).
- Produces: nothing for later tasks.

- [ ] **Step 1: Write the failing test**

`run()` cannot be executed in tests (it claims the single-instance lock and enters `app.exec_()`), so pin the wiring with a source-contract test, the pattern used by `tests/test_release_contract.py`:

```python
class TestStartupWiring:
    def test_run_applies_the_saved_theme_after_fusion(self):
        source = (ROOT / "STDF-Viewer.py").read_text(encoding="utf-8")
        assert "apply_saved_theme(app)" in source
        fusion = source.index("app.setStyle('Fusion')")
        apply = source.index("apply_saved_theme(app)")
        assert fusion < apply  # theme applied once the style is set
```

(Add `ROOT = Path(__file__).resolve().parent.parent` if not already in the test module.)

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_theme.py -k StartupWiring -v`
Expected: FAIL — `apply_saved_theme` not present in `STDF-Viewer.py`.

- [ ] **Step 3: Wire it in `run()`**

In `STDF-Viewer.py`: import `apply_saved_theme` from `deps.theme` alongside the other `deps` imports, and in `run()` immediately after `app.setStyle('Fusion')`:

```python
    # fork(falbany): issue #22 — apply the saved theme (Auto resolved here)
    apply_saved_theme(app)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_theme.py -v`
Expected: all passed.

- [ ] **Step 5: Commit**

```bash
git add STDF-Viewer.py tests/test_theme.py
git commit -m "feat(ng): apply the saved theme at startup (#22)"
```

---

### Task 5: Settings frame dark-mode cleanup

**Files:**
- Modify: `deps/uic_stdSettings.py` (`stdfSettings.__init__`)
- Test: `tests/test_theme.py` (append)

**Interfaces:**
- Consumes: `self.settingsUI.frame` (the General/Trend/... nav frame with the hardcoded `#BEBDBF` QSS from the generated UI file — do NOT edit the generated file; override programmatically).
- Produces: nothing for later tasks.

- [ ] **Step 1: Write the failing test**

```python
class TestSettingsFrameDarkCleanup:
    def test_frame_qss_has_no_hardcoded_light_gray(self, qapp):
        from deps.uic_stdSettings import stdfSettings
        dlg = stdfSettings()
        qss = dlg.settingsUI.frame.styleSheet()
        assert "#BEBDBF" not in qss
        assert "#009DEB" in qss  # the checked/pressed accent survives
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_theme.py -k FrameDarkCleanup -v`
Expected: FAIL — the generated `#BEBDBF` QSS is still in force.

- [ ] **Step 3: Override the frame QSS in `__init__`**

In `stdfSettings.__init__` (after `setupUi`), with a `# fork(falbany): issue #22 — palette-aware nav buttons` comment:

```python
        self.settingsUI.frame.setStyleSheet(
            "QPushButton { color: palette(text); background-color: transparent;"
            " border-radius: 5px; padding-left: 10px; padding-right: 10px; }"
            " QPushButton:pressed, QPushButton:checked {"
            " color: white; background-color: #009DEB;"
            " border: 1px solid rgb(0, 50, 0); }")
```

The normal state now follows the active palette (light or dark); the checked/pressed accent keeps the app blue.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_theme.py -v`
Expected: all passed.

- [ ] **Step 5: Commit**

```bash
git add deps/uic_stdSettings.py tests/test_theme.py
git commit -m "fix(ng): palette-aware Settings nav buttons for dark mode (#22)"
```

---

### Task 6: Changelog + full verification

**Files:**
- Modify: `CHANGELOG.md` (`## [Unreleased]` → `### Added`)
- Test: `tests/test_theme.py` (append)

**Interfaces:**
- Consumes: nothing.
- Produces: completed change set.

- [ ] **Step 1: Write the failing test**

```python
class TestChangelog:
    def test_unreleased_records_the_theme_selection(self):
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        unreleased = changelog.split("## [0.0.1]")[0]
        assert "theme" in unreleased.lower()
        assert "Light" in unreleased and "Dark" in unreleased and "Auto" in unreleased
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_theme.py -k Changelog -v`
Expected: FAIL — `[Unreleased]` does not mention the theme yet.

- [ ] **Step 3: Add the changelog bullet**

Under `## [Unreleased]` → `### Added`, as the first bullet:

```markdown
- **Light/Dark theme selection** (#22): the Settings panel offers Light, Dark
  or Auto (follow the system theme); the choice applies immediately to the
  whole application. Charts keep their light background in every theme.
```

- [ ] **Step 4: Run the new tests and the full suite**

Run: `uv run pytest tests/test_theme.py -v`
Expected: all passed.

Run: `uv run pytest`
Expected: full suite green (existing config/contract tests unaffected).

- [ ] **Step 5: Manual verification (Windows)**

- Windows light OS, `Auto` → app starts light.
- Windows dark OS (Settings → Personalize → Colors → Dark), `Auto` → app starts dark.
- Explicit `Dark` → dark app; Trend/Histo/PPQQ plots still white; Settings, Exporter and Merge dialogs dark and readable.
- Switch Light→Dark in Settings → Confirm → immediate restyle, no restart.

- [ ] **Step 6: Commit**

```bash
git add CHANGELOG.md tests/test_theme.py
git commit -m "docs(ng): record the theme selection in the changelog (#22)"
```
# Dockable Sidebar & Test Statistics (NG #1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the selection sidebar and Test Statistics table dockable, floatable and closable `QDockWidget`s with View-menu toggles, a Reset Layout recovery action and persisted dock layout, while the seven data-view tabs stay in the unchanged central `tabControl`.

**Architecture:** A new NG-owned module `deps/workspace.py` reparents `Selection_splitter` and `groupBox_stats` into two docks and makes `tabControl` the central widget. It owns the View menu, retranslation and layout encode/restore helpers. A `WorkspaceConfig` section in `deps/SharedSrc.py` stores the base64 `saveState()` payload; `STDF-Viewer.py` has three small fork-hook calls (install, retranslate, save before config dump).

**Tech Stack:** Python 3.13, PyQt5 (Qt 5.15), pydantic + tomlkit, pytest offscreen Qt.

**Spec:** `docs/superpowers/specs/2026-12-17-dockable-workspace-design.md` (NG #1 only; NG #2 and data-view docks are out of scope).

## Global Constraints

- Do **not** wrap any of `info_tab`, `trend_tab`, `histo_tab`, `ppqq_tab`, `bin_tab`, `wafer_tab`, `correlation_tab` in docks; `ui.tabControl` stays the central `QTabWidget` with all seven tabs and existing behavior untouched.
- Do **not** edit generated UI files (`deps/ui/stdfViewer_MainWindows.py`, `deps/ui/transSrc.py`).
- Keep existing widget references valid: `ui.Selection_splitter`, `ui.groupBox_stats`, `ui.tabControl`, and all child widgets remain usable.
- Fork comment convention in upstream files: `# fork(falbany): NG#1 — ...`.
- Dock object names are stable and independent of translation: `dockSelection`, `dockTestStatistics`.
- Default areas: Selection `LeftDockWidgetArea`, Test Statistics `BottomDockWidgetArea`; `BottomLeftCorner` owned by `LeftDockWidgetArea`; initial sizes measured from the current window: sidebar width `340`, stats height `166`. Both docks are closable, movable, floatable and allowed in all dock areas.
- Config alias is `Workspace` / `Layout State`, default `""`; invalid values fall back to `""`; corrupt/unsupported layout state falls back to the default layout without crashing.
- Tests run offscreen (`QT_QPA_PLATFORM=offscreen`, set in `tests/conftest.py` and per-module like `tests/test_theme.py`).

## Review Focus

- A corrupt or hand-edited `Layout State` (bad base64, or valid base64 that `restoreState()` rejects): the app must start with the default dock layout, not crash. → pinned by `TestWorkspacePersistence::test_invalid_saved_state_falls_back_to_default_layout` (Task 3).
- `saveState()` failing during exit (window already torn down, e.g. `atexit` ordering): exit must not crash and the previously saved `layout_state` must not be erased. → pinned by `TestWorkspacePersistence::test_save_layout_failure_keeps_previous_state` (Task 3).
- A dock closed via its X or floated off-screen: the View action must reflect visibility both ways and Reset Layout must bring both panels back docked and on-screen. → pinned by `TestViewMenu::test_closing_dock_unchecks_action` and `test_reset_layout_recovers_hidden_and_floating_panels` (Task 2).
- Applying the Settings dialog (which builds a fresh default `SettingParams` and calls `updateConfig`) must not wipe the saved workspace layout. → pinned by `TestWorkspaceConfig::test_update_config_preserves_layout_state` (Task 3).
- Replacing the central widget deletes `LR_splitter`/`Tab_Table_splitter`; the two panels must be reparented into their docks first so existing widget references and `tabControl` stay alive. → pinned by `TestDocks::test_wraps_sidebar_and_stats_and_keeps_widget_references` (Task 1), plus manual dark-mode smoke check in Task 4.

---

### Task 1: `deps/workspace.py` — sidebar and Test Statistics docks

**Files:**
- Create: `deps/workspace.py`
- Test: `tests/test_workspace.py`

**Interfaces:**
- Consumes: `Ui_MainWindow` attributes `Selection_splitter`, `groupBox_stats`, `tabControl` on `window.ui` (window has a `tr()` method, as `MyWindow` does).
- Produces (used by Tasks 2–4):
  - `SELECTION_DOCK_OBJECT_NAME = "dockSelection"`
  - `STATS_DOCK_OBJECT_NAME = "dockTestStatistics"`
  - `DEFAULT_SIDEBAR_WIDTH = 340`
  - `DEFAULT_STATS_HEIGHT = 166`
  - `class Workspace` with `__init__(self, window: QtWidgets.QMainWindow)` and attributes `window`, `selection_dock`, `stats_dock` (both `QtWidgets.QDockWidget`).
  - `install_workspace(window: QtWidgets.QMainWindow) -> Workspace`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_workspace.py` with this header and fixtures plus the two Task 1 test classes:

```python
"""Tests for NG #1 — dockable sidebar and Test Statistics panels.

Spec: docs/superpowers/specs/2026-12-17-dockable-workspace-design.md
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt5 import QtCore, QtWidgets

from deps.SharedSrc import SettingParams
from deps.ui.stdfViewer_MainWindows import Ui_MainWindow
from deps.workspace import (
    DEFAULT_SIDEBAR_WIDTH,
    DEFAULT_STATS_HEIGHT,
    SELECTION_DOCK_OBJECT_NAME,
    STATS_DOCK_OBJECT_NAME,
    Workspace,
    install_workspace,
)


@pytest.fixture()
def qapp():
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    return app


def _make_window():
    window = QtWidgets.QMainWindow()
    ui = Ui_MainWindow()
    ui.setupUi(window)
    window.ui = ui
    return window, ui


@pytest.fixture()
def workspace_window(qapp):
    window, ui = _make_window()
    workspace = install_workspace(window)
    window.resize(1440, 847)
    window.show()
    qapp.processEvents()
    yield window, ui, workspace
    window.close()


class TestDocks:
    def test_wraps_sidebar_and_stats_and_keeps_widget_references(self, workspace_window):
        window, ui, workspace = workspace_window
        assert isinstance(workspace.selection_dock, QtWidgets.QDockWidget)
        assert workspace.selection_dock.objectName() == SELECTION_DOCK_OBJECT_NAME
        assert workspace.selection_dock.widget() is ui.Selection_splitter
        assert isinstance(workspace.stats_dock, QtWidgets.QDockWidget)
        assert workspace.stats_dock.objectName() == STATS_DOCK_OBJECT_NAME
        assert workspace.stats_dock.widget() is ui.groupBox_stats
        assert window.centralWidget() is ui.tabControl
        assert ui.tabControl.count() == 7
        assert ui.tabControl.currentIndex() == 0

    def test_default_layout_and_features(self, workspace_window):
        window, _, workspace = workspace_window
        assert window.dockWidgetArea(workspace.selection_dock) == QtCore.Qt.LeftDockWidgetArea
        assert window.dockWidgetArea(workspace.stats_dock) == QtCore.Qt.BottomDockWidgetArea
        assert window.corner(QtCore.Qt.BottomLeftCorner) == QtCore.Qt.LeftDockWidgetArea
        for dock in (workspace.selection_dock, workspace.stats_dock):
            assert dock.features() & QtWidgets.QDockWidget.DockWidgetClosable
            assert dock.features() & QtWidgets.QDockWidget.DockWidgetMovable
            assert dock.features() & QtWidgets.QDockWidget.DockWidgetFloatable
            assert dock.allowedAreas() == QtCore.Qt.AllDockWidgetAreas
            assert dock.isVisible()
        assert 0 < workspace.selection_dock.width() <= window.width() // 2
        assert 0 < workspace.stats_dock.height() <= window.height() // 2
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_workspace.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'deps.workspace'`.

- [ ] **Step 3: Implement `deps/workspace.py` with docks, central tabControl and default layout**

Use the spec's header/comment convention (`# fork(falbany): NG#1 — dockable sidebar and Test Statistics`). Define the five public names in **Interfaces**. `Workspace.__init__` must:

1. Read `ui = window.ui`.
2. Create `self.selection_dock = QtWidgets.QDockWidget(window.tr("Selection"), window)` with object name `SELECTION_DOCK_OBJECT_NAME`, and `self.stats_dock = QtWidgets.QDockWidget(ui.groupBox_stats.title(), window)` with object name `STATS_DOCK_OBJECT_NAME`.
3. Set `DockWidgetClosable | DockWidgetMovable | DockWidgetFloatable` and `allowedAreas = QtCore.Qt.AllDockWidgetAreas` on both.
4. Reparent the existing widgets **before** touching the central widget: `selection_dock.setWidget(ui.Selection_splitter)`, `stats_dock.setWidget(ui.groupBox_stats)`.
5. Detach the tabs and make them central: `ui.tabControl.setParent(None)` then `window.setCentralWidget(ui.tabControl)`. (`setCentralWidget` deletes the old `centralwidget` with the empty splitters; the dock widgets and `tabControl` already have new parents.)
6. `window.addDockWidget(Qt.LeftDockWidgetArea, self.selection_dock)`, `window.addDockWidget(Qt.BottomDockWidgetArea, self.stats_dock)`, `window.setCorner(Qt.BottomLeftCorner, Qt.LeftDockWidgetArea)`.
7. Apply initial sizes with `window.resizeDocks([self.selection_dock], [DEFAULT_SIDEBAR_WIDTH], Qt.Horizontal)` and `window.resizeDocks([self.stats_dock], [DEFAULT_STATS_HEIGHT], Qt.Vertical)`.

`install_workspace(window)` creates and returns `Workspace(window)`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_workspace.py -v`
Expected: both tests pass.

- [ ] **Step 5: Commit**

```bash
git add deps/workspace.py tests/test_workspace.py
git commit -m "feat(ng): wrap sidebar and Test Statistics in dock widgets (#1)"
```

---

### Task 2: View menu, visibility sync, Reset Layout and retranslation

**Files:**
- Modify: `deps/workspace.py`
- Test: `tests/test_workspace.py` (append)

**Interfaces:**
- Consumes: `Workspace.selection_dock`, `Workspace.stats_dock`, the constants from Task 1.
- Produces (used by Tasks 3–4):
  - `Workspace.view_menu: QtWidgets.QMenu`
  - `Workspace.selection_action: QtWidgets.QAction` (checkable)
  - `Workspace.stats_action: QtWidgets.QAction` (checkable)
  - `Workspace.reset_action: QtWidgets.QAction` (not checkable)
  - `Workspace.retranslate(self) -> None`
  - `Workspace.reset_layout(self) -> None`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_workspace.py`:

```python
class TestViewMenu:
    def test_view_menu_actions_toggle_panels(self, workspace_window, qapp):
        window, _, workspace = workspace_window
        assert workspace.view_menu.title() == "View"
        assert window.menuBar().actions()[0].menu() is workspace.view_menu
        assert workspace.selection_action.isCheckable()
        assert workspace.stats_action.isCheckable()
        assert not workspace.reset_action.isCheckable()
        assert workspace.selection_action.isChecked()
        assert workspace.stats_action.isChecked()
        workspace.selection_action.trigger()
        qapp.processEvents()
        assert not workspace.selection_dock.isVisible()
        assert not workspace.selection_action.isChecked()
        workspace.selection_action.trigger()
        qapp.processEvents()
        assert workspace.selection_dock.isVisible()
        assert workspace.selection_action.isChecked()

    def test_closing_dock_unchecks_action(self, workspace_window, qapp):
        window, _, workspace = workspace_window
        workspace.stats_dock.close()
        qapp.processEvents()
        assert not workspace.stats_action.isChecked()
        workspace.stats_action.trigger()
        qapp.processEvents()
        assert workspace.stats_dock.isVisible()
        assert workspace.stats_action.isChecked()

    def test_reset_layout_recovers_hidden_and_floating_panels(self, workspace_window, qapp):
        window, _, workspace = workspace_window
        workspace.selection_dock.hide()
        workspace.stats_dock.setFloating(True)
        workspace.stats_dock.move(5000, 5000)
        qapp.processEvents()
        workspace.reset_action.trigger()
        qapp.processEvents()
        assert not workspace.stats_dock.isFloating()
        assert window.dockWidgetArea(workspace.selection_dock) == QtCore.Qt.LeftDockWidgetArea
        assert window.dockWidgetArea(workspace.stats_dock) == QtCore.Qt.BottomDockWidgetArea
        assert workspace.selection_dock.isVisible()
        assert workspace.stats_dock.isVisible()
        assert workspace.selection_action.isChecked()
        assert workspace.stats_action.isChecked()

    def test_retranslate_updates_menu_and_dock_titles(self, workspace_window, monkeypatch):
        window, ui, workspace = workspace_window
        monkeypatch.setattr(window, "tr", lambda text: f"T:{text}")
        ui.groupBox_stats.setTitle("T:Test Statistics")
        workspace.retranslate()
        assert workspace.view_menu.title() == "T:View"
        assert workspace.selection_dock.windowTitle() == "T:Selection"
        assert workspace.selection_action.text() == "T:Selection"
        assert workspace.stats_dock.windowTitle() == "T:Test Statistics"
        assert workspace.stats_action.text() == "T:Test Statistics"
        assert workspace.reset_action.text() == "T:Reset Layout"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_workspace.py -k ViewMenu -v`
Expected: FAIL — `Workspace` has no `view_menu` / `retranslate` / `reset_layout`.

- [ ] **Step 3: Implement the View menu and Workspace methods**

In `Workspace.__init__`, after docks are created, build the menu:

- `self.view_menu = window.menuBar().addMenu(window.tr("View"))`.
- Create checkable `QAction`s with texts `window.tr("Selection")` and `self.stats_dock.windowTitle()`; add them in order selection, stats, separator, `reset_action` (`window.tr("Reset Layout")`).
- `action.triggered.connect(dock.setVisible)` for each checkable action; `dock.visibilityChanged.connect(action.setChecked)` for each dock so closing via the dock X updates the action.
- `reset_action.triggered.connect(self.reset_layout)`.

Implement `reset_layout`: for each of `(selection_dock, LeftDockWidgetArea)` and `(stats_dock, BottomDockWidgetArea)`, call `dock.setFloating(False)`, `window.addDockWidget(area, dock)`, `dock.show()`; restore the `BottomLeftCorner` ownership and `resizeDocks` defaults; end with action checked state matching dock visibility.

Implement `retranslate`: set `view_menu` title from `window.tr("View")`, `selection_dock` title and `selection_action` text from `window.tr("Selection")`, `stats_dock` title and `stats_action` text from `window.ui.groupBox_stats.title()`, and `reset_action` text from `window.tr("Reset Layout")`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_workspace.py -v`
Expected: all Task 1 and Task 2 tests pass.

- [ ] **Step 5: Commit**

```bash
git add deps/workspace.py tests/test_workspace.py
git commit -m "feat(ng): add View menu toggles and Reset Layout for docks (#1)"
```

---

### Task 3: Workspace config section and layout persistence

**Files:**
- Modify: `deps/SharedSrc.py` (`SettingParams`, `updateConfig`)
- Modify: `deps/workspace.py`
- Test: `tests/test_workspace.py` (append)

**Interfaces:**
- Consumes: `deps.SharedSrc.getSetting()`, `Workspace`, docks/actions from Tasks 1–2.
- Produces:
  - `SettingParams.workspace: WorkspaceConfig` (alias `"Workspace"`), field `layout_state: str` (alias `"Layout State"`, default `""`).
  - `encode_layout_state(window: QtWidgets.QMainWindow) -> str`
  - `decode_layout_state(state: str) -> QtCore.QByteArray | None`
  - `restore_layout_state(window: QtWidgets.QMainWindow, state: str) -> bool`
  - `Workspace.save_layout(self) -> None`
  - `Workspace.__init__` restores saved state when valid; `Workspace.reset_layout` clears saved state.

- [ ] **Step 1: Write the failing tests**

Extend the imports in `tests/test_workspace.py` with `base64`, `tomllib`, `Path`, `tomlkit`, and the new workspace helpers (`decode_layout_state`, `encode_layout_state`, `restore_layout_state`; import `deps.workspace as workspace_mod`). Append:

```python
class TestWorkspaceConfig:
    def test_default_layout_state_is_empty(self):
        assert SettingParams().workspace.layout_state == ""

    def test_round_trip_through_toml(self, tmp_path):
        settings = SettingParams()
        settings.workspace.layout_state = "abc123"
        path = tmp_path / "config.toml"
        with open(path, "w", encoding="utf-8") as f:
            tomlkit.dump(settings.model_dump(by_alias=True), f)
        with open(path, "rb") as f:
            reloaded = SettingParams.model_validate(tomllib.load(f))
        assert reloaded.workspace.layout_state == "abc123"
        assert "Workspace" in path.read_text(encoding="utf-8")

    def test_old_config_without_workspace_uses_default(self):
        reloaded = SettingParams.model_validate({"General": {"Language": "English"}})
        assert reloaded.workspace.layout_state == ""

    def test_invalid_layout_state_falls_back_to_empty(self):
        for bad in (123, [], {}, None, True):
            parsed = SettingParams.model_validate({"Workspace": {"Layout State": bad}})
            assert parsed.workspace.layout_state == ""

    def test_update_config_preserves_layout_state(self):
        orig = SettingParams()
        orig.workspace.layout_state = "saved"
        orig.updateConfig(SettingParams())
        assert orig.workspace.layout_state == "saved"


class TestLayoutStateEncoding:
    def test_encode_decode_round_trip(self, workspace_window):
        window, _, _ = workspace_window
        encoded = encode_layout_state(window)
        assert isinstance(encoded, str) and encoded
        assert decode_layout_state(encoded) == window.saveState()

    def test_empty_and_invalid_state_return_none(self):
        assert decode_layout_state("") is None
        assert decode_layout_state("not-base64!!!") is None

    def test_restore_does_not_touch_tab_state(self, workspace_window, qapp):
        window, ui, _ = workspace_window
        state = encode_layout_state(window)
        ui.tabControl.setCurrentIndex(3)
        assert restore_layout_state(window, state)
        qapp.processEvents()
        assert ui.tabControl.currentIndex() == 3


class TestWorkspacePersistence:
    def _install(self, qapp, monkeypatch, settings):
        monkeypatch.setattr(workspace_mod, "getSetting", lambda: settings)
        window, ui = _make_window()
        workspace = install_workspace(window)
        window.resize(1440, 847)
        window.show()
        qapp.processEvents()
        return window, ui, workspace

    def test_install_restores_saved_layout(self, qapp, monkeypatch):
        settings = SettingParams()
        window, ui, workspace = self._install(qapp, monkeypatch, settings)
        ui.tabControl.setCurrentIndex(2)
        workspace.selection_dock.hide()
        workspace.stats_dock.setFloating(True)
        qapp.processEvents()
        settings.workspace.layout_state = encode_layout_state(window)
        window.close()

        window2, ui2, workspace2 = self._install(qapp, monkeypatch, settings)
        assert ui2.tabControl.currentIndex() == 0  # tab state is not persisted
        assert workspace2.selection_dock.isHidden()
        assert not workspace2.selection_action.isChecked()
        assert workspace2.stats_dock.isFloating()
        workspace2.selection_action.trigger()  # hidden panel stays reachable
        qapp.processEvents()
        assert workspace2.selection_dock.isVisible()
        window2.close()

    @pytest.mark.parametrize(
        "bad_state",
        ["not-base64!!!", base64.b64encode(b"garbage").decode("ascii")],
    )
    def test_invalid_saved_state_falls_back_to_default_layout(
        self, qapp, monkeypatch, bad_state
    ):
        settings = SettingParams()
        settings.workspace.layout_state = bad_state
        window, _, workspace = self._install(qapp, monkeypatch, settings)
        assert window.dockWidgetArea(workspace.selection_dock) == QtCore.Qt.LeftDockWidgetArea
        assert window.dockWidgetArea(workspace.stats_dock) == QtCore.Qt.BottomDockWidgetArea
        assert workspace.selection_dock.isVisible()
        assert workspace.stats_dock.isVisible()
        window.close()

    def test_save_layout_writes_config_state(self, qapp, monkeypatch):
        settings = SettingParams()
        window, _, workspace = self._install(qapp, monkeypatch, settings)
        workspace.stats_dock.hide()
        workspace.save_layout()
        assert decode_layout_state(settings.workspace.layout_state) is not None
        window.close()

    def test_save_layout_failure_keeps_previous_state(self, qapp, monkeypatch):
        settings = SettingParams()
        _, _, workspace = self._install(qapp, monkeypatch, settings)
        settings.workspace.layout_state = "previous"

        def boom(_window):
            raise RuntimeError("window already deleted")

        monkeypatch.setattr(workspace_mod, "encode_layout_state", boom)
        workspace.save_layout()
        assert settings.workspace.layout_state == "previous"

    def test_reset_layout_clears_saved_state(self, qapp, monkeypatch):
        settings = SettingParams()
        window, _, workspace = self._install(qapp, monkeypatch, settings)
        workspace.save_layout()
        assert settings.workspace.layout_state
        workspace.reset_layout()
        assert settings.workspace.layout_state == ""
        window.close()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_workspace.py -k "WorkspaceConfig or LayoutStateEncoding or WorkspacePersistence" -v`
Expected: FAIL — missing `workspace` config field and layout-state helpers.

- [ ] **Step 3: Implement the config section and persistence**

In `deps/SharedSrc.py`:

- Add `WorkspaceConfig(BaseModel)` with `layout_state: str = Field("", alias="Layout State")` and a `@field_validator("layout_state", mode="before")` returning `v if isinstance(v, str) else ""`.
- Add `workspace: WorkspaceConfig = Field(default_factory=WorkspaceConfig, alias="Workspace")` to `SettingParams`.
- In `SettingParams.updateConfig`, leave `self.workspace` untouched (the Settings dialog builds a default `SettingParams`, so copying it would wipe the saved layout). Add a short comment saying workspace state is owned by the workspace module.

In `deps/workspace.py`:

- Import `base64`, `QtCore`, and `getSetting` from `deps.SharedSrc` (module-level; `SharedSrc` must not import `workspace`).
- `encode_layout_state(window)`: `state = window.saveState()`; return `""` if `state.isEmpty()`; otherwise base64-encode `bytes(state)` to ASCII text.
- `decode_layout_state(state)`: return `None` for empty string; decode ASCII with `base64.b64decode(..., validate=True)` catching `(ValueError, UnicodeEncodeError, binascii.Error)` and return `None` on failure; return `QtCore.QByteArray(data)`.
- `restore_layout_state(window, state) -> bool`: decode; return `False` if `None`; return `bool(window.restoreState(decoded))`.
- `Workspace.__init__`: after building docks and the View menu, try `restore_layout_state(self.window, getSetting().workspace.layout_state)`; if it returns `False`, apply the default layout (move the Task 1 placement/size logic into a reusable `_apply_default_layout()` helper). Sync action checked states from `not dock.isHidden()` after restore/default.
- `Workspace.reset_layout`: set `getSetting().workspace.layout_state = ""`, apply default layout and action sync.
- `Workspace.save_layout`: inside `try/except Exception`, call `encode_layout_state(self.window)`; if the result is non-empty, assign it to `getSetting().workspace.layout_state`. On any exception return without touching the config.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_workspace.py -v`
Expected: all tests pass.

- [ ] **Step 5: Commit**

```bash
git add deps/SharedSrc.py deps/workspace.py tests/test_workspace.py
git commit -m "feat(ng): persist dock workspace layout in config (#1)"
```

---

### Task 4: MyWindow wiring, changelog and full verification

**Files:**
- Modify: `STDF-Viewer.py` (import, `MyWindow.__init__`, `changeLanguage`, `onExit`)
- Modify: `CHANGELOG.md`
- Test: `tests/test_workspace.py` (append)

**Interfaces:**
- Consumes: `install_workspace`, `Workspace.retranslate`, `Workspace.save_layout` from Tasks 1–3.
- Produces: complete NG #1 feature.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_workspace.py` (add `from pathlib import Path` if not already imported; `ROOT = Path(__file__).resolve().parent.parent`):

```python
ROOT = Path(__file__).resolve().parent.parent


class TestMainWindowWiring:
    def _source(self):
        return (ROOT / "STDF-Viewer.py").read_text(encoding="utf-8")

    def test_workspace_installed_after_config_and_before_language(self):
        source = self._source()
        init_body = source.split("def __init__(self):", 1)[1].split(
            "def checkNewVersion", 1
        )[0]
        install = "self.workspace = install_workspace(self)"
        assert install in init_body
        assert init_body.index("loadConfigFile()") < init_body.index(install)
        assert init_body.index(install) < init_body.index("self.changeLanguage()")

    def test_change_language_retranslates_workspace(self):
        source = self._source()
        lang_body = source.split("def changeLanguage(self):", 1)[1].split(
            "def openNewFile", 1
        )[0]
        assert lang_body.index("self.ui.retranslateUi(self)") < lang_body.index(
            "self.workspace.retranslate()"
        )

    def test_exit_saves_layout_before_dumping_config(self):
        source = self._source()
        exit_body = source.split("def onExit(self):", 1)[1].split(
            "def getDataInterface", 1
        )[0]
        assert exit_body.index("self.workspace.save_layout()") < exit_body.index(
            "dumpConfigFile()"
        )


class TestChangelog:
    def test_unreleased_records_the_dockable_sidebar_and_stats(self):
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        unreleased = changelog.split("## [0.0.1]")[0]
        assert "dockable" in unreleased.lower()
        assert "Test Statistics" in unreleased
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_workspace.py -k "MainWindowWiring or Changelog" -v`
Expected: FAIL — wiring and changelog entry are missing.

- [ ] **Step 3: Wire `deps.workspace` into `MyWindow` and add the changelog bullet**

In `STDF-Viewer.py`:

- Add near the existing fork imports (line ~43):
  `from deps.workspace import install_workspace  # fork(falbany): NG#1 — dockable sidebar and Test Statistics`
- In `MyWindow.__init__`, immediately after `loadConfigFile()` (line ~236), add:
  `self.workspace = install_workspace(self)  # fork(falbany): NG#1 — docks must exist before changeLanguage`
- In `changeLanguage`, right after `self.ui.retranslateUi(self)`, add:
  `self.workspace.retranslate()  # fork(falbany): NG#1 — retranslate dock titles and View menu`
- In `onExit`, immediately before `dumpConfigFile()`, add:
  `self.workspace.save_layout()  # fork(falbany): NG#1 — capture dock layout before saving config`

In `CHANGELOG.md` under `## [Unreleased]` → `### Added`, add a first bullet:

```markdown
- **Dockable sidebar and Test Statistics panels** (#1): the selection sidebar
  and Test Statistics table can be docked around the chart area, floated to
  another monitor or closed, and restored from the new View menu; dock layout
  is remembered between runs and Reset Layout restores the defaults.
```

- [ ] **Step 4: Run the new tests and the full suite**

Run: `uv run pytest tests/test_workspace.py -v`
Expected: all workspace tests pass.

Run: `uv run pytest`
Expected: full suite green (existing config/theme/UI tests unaffected).

- [ ] **Step 5: Manual smoke check**

Launch the app (`make run` or `uv run python STDF-Viewer.py`):
- Confirm selection sidebar on the left, `tabControl` center, Test Statistics below; switching all tabs behaves as before (including disabled Wafer/PPQQ/Correlation rules).
- Drag both docks to other edges, float each to another monitor, close each via X; confirm View menu checks follow and restore them; confirm Reset Layout recovers an off-screen floating panel.
- Toggle Light/Dark theme; dock title bars/menus remain readable.
- Restart the app and confirm the dock layout and visibility persist.
- Confirm tab selection and stats/sidebar contents still follow `tabControl.currentIndex()`.

- [ ] **Step 6: Commit**

```bash
git add STDF-Viewer.py CHANGELOG.md tests/test_workspace.py
git commit -m "feat(ng): wire dockable sidebar and Test Statistics into the main window (#1)"
```

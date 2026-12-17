# Dockable sidebar and Test Statistics (NG #1) — Design

Status: PROPOSED (awaiting user approval)
Date: 2026-12-17
Issue: [NG#1](https://github.com/falbany/STDF-Viewer-NG/issues/1)

## Scope change

This design originally covered both NG#1 and NG#2 (data views as docks).
**Scope is now NG#1 only:** `info_tab`, `trend_tab`, `histo_tab`, `ppqq_tab`,
`bin_tab`, `wafer_tab` and `correlation_tab` stay in the existing `tabControl`
`QTabWidget` and are **not** wrapped in `QDockWidget`s. NG#2 remains deferred.

## Intent and why

The sidebar and Test Statistics table share the main window with the chart area
today, all inside nested splitters. NG#1 makes these two regions detachable as
floating/dockable panels. The chart area (`tabControl`) stays the central
region unchanged, so all existing tab-driven logic and view behavior are
untouched.

## Goals

- Wrap `Selection_splitter` (the whole selection sidebar) in a `QDockWidget`:
  dockable at main-window edges, floatable to any monitor, closable, and
  restorable from a **View** menu.
- Wrap `groupBox_stats` (Test Statistics) in a separate `QDockWidget` with the
  same capabilities.
- Keep `tabControl` as the central widget/QTabWidget with its seven tabs and
  existing behavior exactly as today (no dock wrapper, no tab-controller
  adapter, no change to `currentIndex()` logic).
- Preserve today's default visual structure: selection sidebar on the left,
  `tabControl` filling the central region, Test Statistics below it.
- Add a **View** menu with checkable toggles for Filters and Test Statistics,
  plus **Reset Layout**, so closed/off-screen panels can always be recovered.
- Persist dock layout with `QMainWindow.saveState()` / `restoreState()` in the
  existing TOML config, with invalid/empty state falling back to the default
  layout.

## Non-goals / anti-goals

- Any `QDockWidget` wrapping of data-view tabs (NG#2); all view tabs remain in
  `tabControl`.
- Changes to chart generation, selection logic, Test Statistics content,
  reports/exports, or tab-keyed refresh/actions.
- Changing `STDF-Viewer.py` into a dock-aware architecture or touching
  generated `deps/ui/stdfViewer_MainWindows.py`.
- Persisting window geometry/position, only dock workspace state.
- PySide6 migration or other milestone work.

## Constraints

- Qt 5 / PyQt5, Python 3.13.
- Upstream-zone discipline: implement in a new NG-owned module (e.g.
  `deps/workspace.py`, following `deps/theme.py`); keep edits in
  `STDF-Viewer.py` small and marked `# fork(falbany): NG#1`.
- Keep existing widget attributes available (`ui.Selection_splitter`,
  `ui.groupBox_stats`, `ui.tabControl`, etc.) because existing code and tests
  reference them.
- Config uses Pydantic `SettingParams` in `deps/SharedSrc.py` with TOML aliases
  and tolerant validation (bad values fall back, never crash startup).
- CI exercises offscreen Qt (`QT_QPA_PLATFORM=offscreen`).

## Approaches considered

### 1. NG workspace module wrapping the two widgets — chosen

A new NG module in `deps/` creates the two `QDockWidget`s at runtime, moves the
existing widgets into them, builds the View menu, and handles layout
save/restore. Existing UI/splitter/logic code stays largely untouched.

- Tradeoff: a small startup hook and reparenting code are required, but
  upstream/generated UI stays untouched and all tab logic is unchanged.
- Tradeoff: native dock title-bar chrome differs slightly from the old splitter
  frames; structural layout and initial sizes match, not pixel-exact rendering.

### 2. Rewrite main UI / splitters around docks — rejected

Editing generated UI or rewriting the central window would create upstream
sync conflicts for no benefit, especially since only two panels move.

## Design

### Module and lifecycle

Add `deps/workspace.py` (NG-owned) containing:

- a workspace builder that reparents `Selection_splitter` and `groupBox_stats`
  into `QDockWidget`s;
- View menu creation and visibility synchronisation;
- layout state encode/decode helpers.

`MyWindow.__init__` installs the workspace after `setupUi(self)` and
`loadConfigFile()` (so saved layout state is available), and before
`updateIcons()` / `changeLanguage()`. No replacement of `ui.tabControl` is
needed. `changeLanguage()` gets a small hook to retranslate the View menu and
dock titles after `self.ui.retranslateUi(self)`. Shutdown captures
`saveState()` before `dumpConfigFile()` (in the close/`onExit` path).

### Docks and default layout

- **Selection dock:** wraps `Selection_splitter`, title "Filters" (translated
  via existing labels/retranslation), stable object name e.g. `dockSelection`.
  Features: closable, movable, floatable. Default area:
  `LeftDockWidgetArea`.
- **Test Statistics dock:** wraps `groupBox_stats`, title taken from the
  existing "Test Statistics" translation, stable object name e.g.
  `dockTestStatistics`. Same features. Default area: `BottomDockWidgetArea`.
- Both docks allow all dock areas.
- Keep `tabControl` as the central region. Detach only the two panel widgets from
  their old splitters; leave the chart/tab widgets and their layout intact (the
  central container may be simplified to hold `tabControl` directly, as long as
  all existing `ui.*` widget references remain valid).
- Configure corner ownership so the sidebar spans full height on the left and
  Test Statistics sits below the central tab area, matching today's structure.
- Apply initial sizes via `resizeDocks()` measured from the current splitter
  proportions so sidebar width and Test Statistics height are close to today.

### View menu

- Add a **View** drop-down button to the header toolbar (next to Settings)
  with checkable show/hide toggles for
  **Filters** and **Test Statistics**, synced with dock visibility (including
  closing via the dock's X button).
- Actions carry icons and tooltips; shortcuts are `Ctrl+Shift+F` (Filters),
  `Ctrl+Shift+T` (Test Statistics) and `Ctrl+Shift+R` (Reset Layout).
- Include **Reset Layout**, which restores the default dock areas/visibility
  and clears saved layout state. This is a small safety net if a panel is
  floating off-screen.
- Unavailable/hidden concerns from NG#2 do not apply; these two panels are
  always available.
- Translation: menu labels and dock titles update when language changes.

### Layout persistence

- Add a small Pydantic config section (e.g. `WorkspaceConfig` with
  `layout_state: str = Field("", alias="Layout State")`) under
  `SettingParams.workspace` (`alias="Workspace"`), and include it in
  `updateConfig()`.
- On save: base64-encode `MainWindow.saveState()` into `workspace.layout_state`.
- On startup: decode and `restoreState()`; if empty/invalid/corrupt or restore
  returns false, keep the default layout. Ensure both panel docks stay available
  via View menu even if a restored layout hides them.
- Reset Layout clears the saved state and reapplies the default arrangement.
- Saving/restoring does not touch `tabControl` state or current tab.

## Tests and verification

- New offscreen Qt test module (e.g. `tests/test_workspace.py`) covering:
  - workspace builds both docks and preserves original widget references
    (`Selection_splitter`, `groupBox_stats`, `tabControl`);
  - default dock areas/features, sidebar left and stats bottom, and `tabControl`
    remains a `QTabWidget` central widget with all tabs intact;
  - each panel can be hidden/closed and restored via View menu action;
    visibility stays synced both ways; Reset Layout works;
  - non-persistence of tab state: switching tabs still drives existing behavior
    unchanged;
  - layout state round-trip and corrupt/empty fallback;
  - config TOML serialization for the new section and backward compatibility
    with existing configs;
  - retranslation updates dock/menu labels.
- Run the full pytest suite plus lint gates.
- Manual smoke run: launch app, drag/float/close/restore both panels, verify
  chart tabs behave exactly as before, restart to confirm persisted layout, and
  verify Reset Layout.

## What is left to the builder

- Exact module/class/helper names and internal implementation ordering.
- Exact default dock sizes/corner settings tuned by measuring the current window.
- Minor styling polish for dock title bars within the existing theme.
- Any additional tests needed to protect existing GUI behavior.

# Chart Build Batching Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stop multi-test selection from freezing the GUI by building interactive charts in timer slices with progress and Stop.

**Architecture:** `updateTabContent` cancels any previous build, clears the tab, captures the selection/filter context and schedules a single-shot `QTimer` slice builder. Each slice builds charts for a ~40 ms budget (at least one) until the queue is empty or the user presses Stop.

**Tech Stack:** Python 3.13, PyQt5 (`QTimer`, status-bar `loaderProgress`/`stopLoadButton`), pytest offscreen.

**Spec:** `docs/superpowers/specs/2026-12-18-chart-build-batching-design.md`

## Global Constraints

- Interactive chart content, widget types and layout order stay unchanged.
- Reuse `ui.loaderProgress` / `ui.stopLoadButton`; file loading takes priority over chart building.
- Stale timer callbacks must be no-ops via a generation token.

## Review Focus

- Selection changes / tab switch while building must not append stale charts to the new tab.
- Stop must keep already-built panels and hide progress.
- Database reload / start of a file load cancels an active build.
- Empty or single-test selection still renders correctly.
- Bin tab (`selTests = [""]`, multiple heads) goes through the same batcher.

---

### Task 1: Batched chart builder with progress and Stop

**Files:**
- Modify: `STDF-Viewer.py` (`updateTabContent`, `clearAllContents`, `onTerminateLoad`, `onLoadState`)
- Create: `tests/test_chart_build_batching.py`

**Interfaces:**
- `MyWindow.CHART_BUILD_SLICE_MS = 40`
- `MyWindow._cancelChartBuild() -> None`
- `MyWindow._startChartBuild(layout, work_items, ctx) -> None`
- `MyWindow._chartBuildSlice(gen: int) -> None`
- `MyWindow._finishChartBuild() -> None`

- [ ] **Step 1: Write failing tests** in `tests/test_chart_build_batching.py` using a stub holder around `MyWindow` methods:
  - `updateTabContent` with 3 tests schedules work and does not call `genPlot` synchronously for all items; processing timers builds all 3 in order.
  - Progress bar reaches 100% during build and hides at completion; percent format.
  - Pressing Stop (via `onTerminateLoad`) keeps built panels and drops the rest.
  - Starting a new `updateTabContent` cancels the old queue (no stale charts after full timer drain).
  - Switching to Info tab cancels any active build.
- [ ] **Step 2: Run tests to confirm failure.**
- [ ] **Step 3: Implement batching**, cancel hooks, and Stop dispatch in `STDF-Viewer.py`.
- [ ] **Step 4: Run new tests plus existing suite.**
- [ ] **Step 5: Commit.**

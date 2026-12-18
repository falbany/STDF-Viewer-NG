# Issue #46 — Batched chart builder for multi-test selection

## Intent

Selecting many test items (e.g. Ctrl+A on a few hundred tests) must not freeze
the GUI while `updateTabContent` builds every `(test, head)` chart
synchronously.

## Goals

- Build interactive charts in `QTimer.singleShot(0, ...)` slices with a small
  per-slice time budget, returning control to the Qt event loop between slices.
- Reuse the existing status-bar progress widget (`loaderProgress`) and Stop
  button (`stopLoadButton`) while a chart build is running.
- Keep chart content/semantics unchanged: same `genPlot` call, same widgets,
  same layout order.
- A new selection change / tab change / database reload cancels the in-flight
  build and starts over (or clears, for the Info tab / unloaded database).
- Stop keeps the panels already built and drops the remaining queue.

## Non-goals

- Capping the number of panels or adding a "refine selection" hint.
- Lazy first-paint builds for hidden tabs.
- Moving `genPlot`/DB fetches off the GUI thread.

## Approaches considered

1. **Batched builder + progress + Stop (chosen)** — issue's minimal first step;
   semantics unchanged, freeze gone.
2. Batched builder + cap/hint — adds a selection-size product rule not requested.
3. Cap + hint only — still blocks proportionally to the cap.

## Design

- `updateTabContent` cancels any running build, clears the tab, then enqueues
  `product(selTests, selHeads)` work items and schedules a single-shot timer.
- Build state lives on `MyWindow`: generation token, queue, target tab, layout,
  captured selection/filter context, total/built counters.
- Each slice builds charts until either the ~40 ms budget is spent or at least
  one chart was built, then re-arms the timer. Progress is `built / total`
  formatted like the loader (`%.2f%%`).
- `onTerminateLoad` dispatches: file load takes priority; otherwise an active
  chart build is stopped (remaining items dropped, built panels kept, progress
  hidden, status message with shown/total).
- `clearAllContents`, `updateTabContent` and `onLoadState(loading=True)` cancel
  any active build. Cancellation is idempotent and guards via the generation
  token so stale timers are no-ops.

## What is left to the builder

- Exact slice budget constant and status message wording.
- Tests: no synchronous build of all charts in one call; progress/Stop wiring;
  cancellation on new selection and on tab switch.

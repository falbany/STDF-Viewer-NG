"""Offscreen Qt tests for issue #46 — batched chart builder.

Selecting many tests used to build every chart synchronously inside
`updateTabContent`, freezing the GUI for the whole build. The builder now
enqueues `(test, head)` work items and builds them in timer slices with the
status-bar progress bar and Stop button.
"""

import os
from types import MethodType, SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PyQt5 import QtWidgets

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from deps.SharedSrc import tab


@pytest.fixture(scope="module")
def qapp():
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    return app


def _holder(main_window_module, qapp, tests=None, heads=(1,)):
    tests = [(1, 0, "T1"), (2, 0, "T2")] if tests is None else tests
    win = QtWidgets.QMainWindow()
    holder = SimpleNamespace()
    holder._win = win
    holder.currentTab = tab.Trend
    holder.tests = list(tests)
    holder.heads = list(heads)
    holder.calls = []
    holder.statuses = []
    holder._fileLoading = False
    holder.CHART_BUILD_SLICE_MS = main_window_module.MyWindow.CHART_BUILD_SLICE_MS
    progress = QtWidgets.QProgressBar(win)
    progress.setMaximum(10000)
    holder.ui = SimpleNamespace(
        tabControl=SimpleNamespace(currentIndex=lambda: holder.currentTab),
        loaderProgress=progress,
        stopLoadButton=QtWidgets.QToolButton(win),
    )
    holder.tab_dict = {}
    for t in tab:
        container = QtWidgets.QWidget(win)
        layout = QtWidgets.QVBoxLayout(container)
        holder.tab_dict[t] = {"layout": layout, "scroll": None}
    holder.data_interface = MagicMock()
    holder.data_interface.hasTemperatureSplit.return_value = False
    holder.getCheckedSites = lambda: [-1]
    holder.getCheckedHeads = lambda: list(holder.heads)
    holder.getCheckedFiles = lambda: [0]
    holder.getCheckedTemperatures = lambda: []
    holder._activeDutExclusion = lambda files: None
    holder.isKeepAllRuns = lambda: False
    holder.getSelectedTests = lambda: list(holder.tests)
    holder.tr = lambda s: s
    holder.statusBar = lambda: SimpleNamespace(showMessage=lambda *a: None)
    holder.updateStatus = lambda msg, **kw: holder.statuses.append(msg)
    holder.updateTestDataTable = lambda: None
    holder.tmodel_dut = MagicMock()
    holder.proxyModel_tmodel_dut = MagicMock()

    def genPlot(testTuple, head, selectSites, tabType, selectFiles,
                dut_exclusion=None, include_superseded=False, select_temps=None):
        holder.calls.append((testTuple, head))
        return QtWidgets.QGraphicsView()

    holder.genPlot = genPlot
    for name in (
        "updateTabContent",
        "clearCurrentTab",
        "clearAllContents",
        "_cancelChartBuild",
        "_startChartBuild",
        "_chartBuildSlice",
        "_updateChartBuildProgress",
        "_addChartToLayout",
        "_finishChartBuild",
        "_stopChartBuild",
        "onTerminateLoad",
    ):
        setattr(holder, name, MethodType(getattr(main_window_module.MyWindow, name), holder))
    return holder


def _drain(qapp, holder):
    for _ in range(200):
        qapp.processEvents()
        if not getattr(holder, "_chartBuildActive", False):
            qapp.processEvents()
            break


class TestBatchedChartBuild:
    def test_update_tab_content_defers_chart_build(self, qapp, main_window_module):
        tests = [(1, 0, "T1"), (2, 0, "T2"), (3, 0, "T3")]
        holder = _holder(main_window_module, qapp, tests=tests)
        holder.updateTabContent()
        # nothing is built synchronously on the GUI thread
        assert holder.calls == []
        assert holder.ui.loaderProgress.isHidden() is False
        assert holder.ui.stopLoadButton.isHidden() is False
        _drain(qapp, holder)
        assert holder.calls == [(t, 1) for t in tests]
        assert holder.ui.loaderProgress.isHidden() is True
        assert holder.ui.stopLoadButton.isHidden() is True

    def test_slices_build_incrementally_and_report_progress(
        self, qapp, main_window_module
    ):
        holder = _holder(
            main_window_module, qapp,
            tests=[(1, 0, "T1"), (2, 0, "T2"), (3, 0, "T3")],
        )
        holder.CHART_BUILD_SLICE_MS = 0  # one chart per slice
        seen_progress = []
        base = holder.genPlot

        def genPlot(*args, **kwargs):
            seen_progress.append(holder.ui.loaderProgress.value())
            return base(*args, **kwargs)

        holder.genPlot = genPlot
        holder.updateTabContent()
        gen = holder._chartBuildGen
        holder._chartBuildSlice(gen)
        assert len(holder.calls) == 1
        assert len(seen_progress) == 1
        _drain(qapp, holder)
        assert len(holder.calls) == 3
        assert seen_progress == [0, 3333, 6666]
        assert holder.ui.loaderProgress.value() == 10000
        assert holder.ui.loaderProgress.format() == "100.00%"

    def test_stop_keeps_built_panels_and_drops_remaining(
        self, qapp, main_window_module
    ):
        holder = _holder(
            main_window_module, qapp,
            tests=[(1, 0, "T1"), (2, 0, "T2"), (3, 0, "T3")],
        )
        holder.CHART_BUILD_SLICE_MS = 0
        holder.updateTabContent()
        gen = holder._chartBuildGen
        holder._chartBuildSlice(gen)
        assert len(holder.calls) == 1
        layout = holder.tab_dict[tab.Trend]["layout"]
        assert layout.count() == 1
        holder.onTerminateLoad()
        assert holder._chartBuildActive is False
        assert holder.ui.loaderProgress.isHidden() is True
        assert holder.ui.stopLoadButton.isHidden() is True
        assert "stopped" in holder.statuses[-1]
        _drain(qapp, holder)
        assert len(holder.calls) == 1
        assert layout.count() == 1

    def test_new_selection_cancels_running_build(self, qapp, main_window_module):
        old_tests = [(1, 0, "T1"), (2, 0, "T2"), (3, 0, "T3")]
        holder = _holder(main_window_module, qapp, tests=old_tests)
        holder.CHART_BUILD_SLICE_MS = 0
        holder.updateTabContent()
        gen = holder._chartBuildGen
        holder._chartBuildSlice(gen)
        assert holder.calls == [((1, 0, "T1"), 1)]
        holder.tests = [(9, 0, "T9")]
        holder.updateTabContent()
        _drain(qapp, holder)
        assert holder.calls == [((1, 0, "T1"), 1), ((9, 0, "T9"), 1)]
        layout = holder.tab_dict[tab.Trend]["layout"]
        assert layout.count() == 1

    def test_info_tab_switch_cancels_running_build(self, qapp, main_window_module):
        holder = _holder(
            main_window_module, qapp,
            tests=[(1, 0, "T1"), (2, 0, "T2")],
        )
        holder.CHART_BUILD_SLICE_MS = 0
        holder.updateTabContent()
        gen = holder._chartBuildGen
        holder._chartBuildSlice(gen)
        assert len(holder.calls) == 1
        holder.currentTab = tab.Info
        holder.updateTabContent()
        assert holder._chartBuildActive is False
        _drain(qapp, holder)
        assert len(holder.calls) == 1

    def test_clear_all_contents_cancels_running_build(self, qapp, main_window_module):
        holder = _holder(
            main_window_module, qapp,
            tests=[(1, 0, "T1"), (2, 0, "T2")],
        )
        holder.CHART_BUILD_SLICE_MS = 0
        holder.updateTabContent()
        gen = holder._chartBuildGen
        holder._chartBuildSlice(gen)
        holder.selectionTracker = {}
        holder.fileMetaData = []
        holder.clearAllContents()
        assert holder._chartBuildActive is False
        _drain(qapp, holder)
        assert len(holder.calls) == 1

    def test_bin_tab_heads_are_batched(self, qapp, main_window_module):
        holder = _holder(main_window_module, qapp, tests=[], heads=(1, 2))
        holder.currentTab = tab.Bin
        holder.updateTabContent()
        assert holder.calls == []
        _drain(qapp, holder)
        assert holder.calls == [("", 1), ("", 2)]

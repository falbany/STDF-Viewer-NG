"""Correlate tab UI pieces (issue #54 spec): CorrelationViewBox
coordinate-based pick-mode, CorrelationChart panels, picker wiring, batch
integration and the statistics-table rows. Qt tests run offscreen; no
pytest-qt in the dev group, so the app is created directly (the
test_chart_image_export.py pattern)."""

import os
import warnings

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest
from PyQt5 import QtCore, QtWidgets
from PyQt5.QtWidgets import QApplication


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_pick_resolves_all_duts_at_shared_coordinate(qapp):
    from deps.ChartWidgets import CorrelationViewBox

    v = CorrelationViewBox()
    v.setFileID(3)
    # two DUTs share the (1.5, 512.0) coordinate (quantized test)
    v.setDutAtMap({(1.5, 512.0): [17, 42], (2.0, 530.0): [7]})
    v.slpoints.addPoints(pos=[(1.5, 512.0), (2.0, 530.0)])
    assert sorted(v.getSelectedDataForDutTable()) == [(3, 7), (3, 17), (3, 42)]


def test_pick_unknown_coordinate_yields_nothing(qapp):
    from deps.ChartWidgets import CorrelationViewBox

    v = CorrelationViewBox()
    v.setFileID(0)
    v.setDutAtMap({(1.0, 1.0): [1]})
    v.slpoints.addPoints(pos=[(9.9, 9.9)])
    assert v.getSelectedDataForDutTable() == []


# ---------------------------------------------------------------- Task 3


def _chart_data(**overrides):
    import numpy as np

    d = {
        "testA": (1, 0, "Cont_VDD"),
        "testB": (7, 0, "Freq_Core"),
        "head": 0,
        "showHead": False,
        "data": {
            0: {
                0: (
                    np.array([1.0, 2.0, 3.0]),
                    np.array([2.0, 4.0, 6.0]),
                    np.array([10, 11, 12]),
                )
            }
        },
    }
    d.update(overrides)
    return d


def test_chart_builds_one_viewbox_per_file(qapp):
    import numpy as np

    from deps.ChartWidgets import CorrelationChart

    c = CorrelationChart()
    c.setFileNames(["a.stdf", "b.stdf"])
    c.setData(
        _chart_data(
            data={
                0: {0: (np.array([1.0, 2.0]), np.array([2.0, 4.0]), np.array([1, 2]))},
                1: {0: (np.array([1.5, 2.5]), np.array([3.0, 5.0]), np.array([5, 6]))},
            }
        )
    )
    assert c.validData
    assert len(c.view_list) == 2


def test_degenerate_pair_hides_fit_line(qapp):
    import numpy as np

    from deps.ChartWidgets import CorrelationChart

    c = CorrelationChart()
    c.setFileNames(["a.stdf"])
    c.setLineToggles(identity=True, fit=True)
    # constant B -> zero variance -> no fit line
    c.setData(_chart_data(data={0: {0: (np.array([1.0, 2, 3]), np.array([5.0, 5, 5]), np.array([1, 2, 3]))}}))
    assert c.validData
    assert not any(getattr(it, "_is_corr_fit", False) for it in c.view_list[0].addedItems)


def test_identity_toggle_hides_line(qapp):
    from deps.ChartWidgets import CorrelationChart

    c = CorrelationChart()
    c.setFileNames(["a.stdf"])
    c.setLineToggles(identity=False, fit=True)
    c.setData(_chart_data())
    assert not any(getattr(it, "_is_corr_identity", False) for it in c.view_list[0].addedItems)


def test_fit_line_present_when_defined(qapp):
    from deps.ChartWidgets import CorrelationChart

    c = CorrelationChart()
    c.setFileNames(["a.stdf"])
    c.setLineToggles(identity=True, fit=True)
    c.setData(_chart_data())
    assert any(getattr(it, "_is_corr_fit", False) for it in c.view_list[0].addedItems)
    assert any(getattr(it, "_is_corr_identity", False) for it in c.view_list[0].addedItems)


# ---------------------------------------------------------------- Task 4


@pytest.fixture(scope="module")
def corr_host(qapp):
    """Minimal host carrying the real generated main-window form so
    MyWindow methods run unbound — the house pattern (no test builds a
    live MyWindow; the wafer tests call genPlot on stubs the same way)."""
    import types

    from deps.ui.stdfViewer_MainWindows import Ui_MainWindow

    w = QtWidgets.QMainWindow()
    ui = Ui_MainWindow()
    ui.setupUi(w)
    host = types.SimpleNamespace(ui=ui, data_interface=None, tr=lambda s, *a: s)
    yield host
    w.deleteLater()


def test_picker_bar_builds_with_defaults(main_window_module, corr_host):
    mod = main_window_module
    mod.MyWindow._buildCorrelationPickerUI(corr_host)
    assert corr_host.correlationTestBCombo is not None
    assert corr_host.correlationIdentityCb.isChecked()
    assert corr_host.correlationFitCb.isChecked()


def test_correlate_tab_visible_flip(main_window_module, corr_host):
    mod = main_window_module
    mod.MyWindow._setCorrelationTabVisible(corr_host, True)
    idx = corr_host.ui.tabControl.indexOf(corr_host.ui.correlation_tab)
    assert corr_host.ui.tabControl.isTabVisible(idx)


def test_correlate_keeps_test_list_enabled(main_window_module, corr_host):
    mod = main_window_module
    corr_host._syncDutSelectionWidgets = lambda: None
    corr_host.ui.tabControl.setCurrentIndex(
        corr_host.ui.tabControl.indexOf(corr_host.ui.correlation_tab)
    )
    mod.MyWindow.onSelect(corr_host)
    assert corr_host.ui.TestList.isEnabled()


def test_bin_still_disables_test_list(main_window_module, corr_host):
    mod = main_window_module
    corr_host._syncDutSelectionWidgets = lambda: None
    corr_host.ui.tabControl.setCurrentIndex(corr_host.ui.tabControl.indexOf(corr_host.ui.bin_tab))
    mod.MyWindow.onSelect(corr_host)
    assert not corr_host.ui.TestList.isEnabled()


def test_picker_change_triggers_rebuild(main_window_module, corr_host):
    mod = main_window_module
    corr_host.updateTabContent = lambda: calls.append("rebuilt")
    calls = []
    corr_host.data_interface = object()
    mod.MyWindow._onCorrelationPickerChanged(corr_host)
    assert calls == ["rebuilt"]
    corr_host.data_interface = None
    mod.MyWindow._onCorrelationPickerChanged(corr_host)
    assert calls == ["rebuilt"]  # no data loaded -> no rebuild


# ---------------------------------------------------------------- Task 5


class _Sig:
    def __init__(self):
        self.emitted = []

    def emit(self, payload):
        self.emitted.append(payload)


def _trend_payload(fid, site, duts, vals):
    return {"TestInfo": {fid: {"TEST_NUM": 1, "TEST_NAME": "x"}},
            "Data": {fid: {site: {"dataList": vals, "dutList": duts}}}}


class _CorrStubDI:
    """getTrendChartData stub counting calls per test tuple (A = num 1..3,
    B = num 7 with twice the A values so the OLS slope is 2.0)."""

    def __init__(self, duts, vals):
        self.a_payload = _trend_payload(0, 0, duts, vals)
        self.b_payload = _trend_payload(0, 0, duts, vals * 2)
        self.calls = []

    def getTrendChartData(self, testTuple, head, sites, files,
                          dut_exclusion=None, include_superseded=False,
                          select_temps=None):
        self.calls.append(testTuple[0])
        return self.b_payload if testTuple[0] == 7 else self.a_payload

    def getFileNames(self):
        return ["a.stdf"]


def _corr_stub_host(di):
    import types

    ctx = {"_corrB": (7, 0, "Freq_Core"), "_corrBCache": {}}
    return types.SimpleNamespace(
        data_interface=di,
        signals=types.SimpleNamespace(
            showDutDataSignal_TrendHisto=_Sig(), excludeDutDataSignal_TrendHisto=_Sig()
        ),
        correlationIdentityCb=types.SimpleNamespace(isChecked=lambda: True),
        correlationFitCb=types.SimpleNamespace(isChecked=lambda: True),
        getCheckedHeads=lambda: [0],
        _chartBuildCtx=ctx,
        _correlationStatsRows=[],
    )


def test_b_fetched_once_for_many_pairs(main_window_module, qapp):
    import numpy as np

    mod = main_window_module
    di = _CorrStubDI(np.array([10, 11, 12]), np.array([1.0, 2.0, 3.0]))
    host = _corr_stub_host(di)
    for num in (1, 2, 3):
        chart = mod.MyWindow.genPlot(
            host, (num, 0, f"T{num}"), 0, [0], mod.tab.Correlate, [0],
            dut_exclusion=None, include_superseded=False, select_temps=None,
        )
        assert chart is not None and chart.validData
    # one B fetch (num 7), three A fetches (num 1..3)
    assert di.calls.count(7) == 1
    assert [c for c in di.calls if c != 7] == [1, 2, 3]


def test_stats_rows_appended_per_pair(main_window_module, qapp):
    import numpy as np

    mod = main_window_module
    di = _CorrStubDI(np.array([10, 11, 12]), np.array([1.0, 2.0, 3.0]))
    host = _corr_stub_host(di)
    for num in (1, 2, 3):
        mod.MyWindow.genPlot(
            host, (num, 0, f"T{num}"), 0, [0], mod.tab.Correlate, [0],
            dut_exclusion=None, include_superseded=False, select_temps=None,
        )
    assert len(host._correlationStatsRows) == 3
    label, stats = host._correlationStatsRows[0]
    assert "T1" in label and "Freq_Core" in label
    assert stats.n == 3 and stats.slope == 2.0


def test_no_b_selection_builds_nothing(main_window_module, qapp):
    import numpy as np

    mod = main_window_module
    di = _CorrStubDI(np.array([10]), np.array([1.0]))
    host = _corr_stub_host(di)
    host._chartBuildCtx = {"_corrB": None, "_corrBCache": {}}
    chart = mod.MyWindow.genPlot(
        host, (1, 0, "T1"), 0, [0], mod.tab.Correlate, [0],
        dut_exclusion=None, include_superseded=False, select_temps=None,
    )
    assert chart is None
    assert di.calls == []


# ---------------------------------------------------------------- Task 6


def _stats_host(corr_host):
    """corr_host + the real bwmodel + stubbed selection helpers so
    updateStatTableContent runs unbound (house pattern)."""
    from deps.customizedQtClass import BinWaferTableModel

    corr_host.bwmodel = BinWaferTableModel()
    corr_host.data_interface = object()  # stats guard only; Correlate branch never calls it
    corr_host.getSelectedTests = lambda: []
    corr_host.getCheckedFiles = lambda: []
    corr_host._activeDutExclusion = lambda f: None
    corr_host._activeResultExclusion = lambda f: None
    corr_host._activeManualExclusion = lambda f: None
    corr_host.isKeepAllRuns = lambda: False
    corr_host.ui.tabControl.setCurrentIndex(
        corr_host.ui.tabControl.indexOf(corr_host.ui.correlation_tab)
    )
    return corr_host


def test_stats_row_formats_degenerate_as_emdash(main_window_module, corr_host):
    from deps.correlation import CorrStats

    mod = main_window_module
    host = _stats_host(corr_host)
    host._correlationStatsRows = [
        (
            "1 Cont_VDD × 7 Freq_Core",
            CorrStats(n=5, pearson=float("nan"), spearman=0.9, slope=0.31, intercept=-2.7),
        )
    ]
    mod.MyWindow.updateStatTableContent(host)
    assert host.ui.dataTable.model() is host.bwmodel
    assert [cell[0] for cell in host.bwmodel.content[0]] == ["5", "—", "0.9", "0.31", "-2.7"]
    assert host.bwmodel.vheader[0] == "1 Cont_VDD × 7 Freq_Core"


def test_stats_empty_rows_clear_table(main_window_module, corr_host):
    mod = main_window_module
    host = _stats_host(corr_host)
    host._correlationStatsRows = []
    mod.MyWindow.updateStatTableContent(host)
    assert host.ui.dataTable.model() is host.bwmodel
    assert host.bwmodel.content == []


def test_finish_build_refreshes_stats(main_window_module, corr_host):
    mod = main_window_module
    host = _stats_host(corr_host)
    calls = []
    host.updateStatTableContent = lambda: calls.append("stats")
    host.ui.loaderProgress.hide = lambda: None
    host.ui.stopLoadButton.hide = lambda: None
    host._chartBuildQueue = ["leftover"]
    host._chartBuildCtx = {"tabType": mod.tab.Correlate}
    host._chartBuildGen = 0
    mod.MyWindow._finishChartBuild(host)
    assert calls == ["stats"]
    # a Trend batch must not touch the correlation stats
    host._chartBuildQueue = ["leftover"]
    host._chartBuildCtx = {"tabType": mod.tab.Trend}
    mod.MyWindow._finishChartBuild(host)
    assert calls == ["stats"]


# ---------------------------------------------------------------- live-data fixes


def test_view_range_change_keeps_scatter_metadata_consistent(qapp):
    """pyqtgraph re-sets the scatter to the CLIPPED subset on every view
    range change (zoom/hover); per-point metadata lists would go stale
    and raise 'Length of meta data does not match number of points'."""
    import pyqtgraph as pg

    from deps.ChartWidgets import CorrelationChart

    c = CorrelationChart()
    c.setFileNames(["a.stdf"])
    c.setData(_chart_data())
    view = c.view_list[0]
    view.setRange(xRange=(1.0, 2.0), yRange=(2.0, 4.0), padding=0)
    QApplication.processEvents()
    # metadata mismatch would surface as SystemError above
    assert any(isinstance(it, pg.PlotDataItem) for it in view.addedItems)


def test_hover_tip_resolves_dut_from_coordinate(qapp):
    from deps.ChartWidgets import CorrelationChart

    c = CorrelationChart()
    c.setFileNames(["a.stdf"])
    c.setData(_chart_data())
    view = c.view_list[0]
    # the viewbox map still resolves every DUT at a shared coordinate
    assert view.dutAt[(1.0, 2.0)] == [10]


def test_combo_displays_spaces_but_keeps_parseable_data(main_window_module, corr_host):
    mod = main_window_module
    mod.MyWindow._buildCorrelationPickerUI(corr_host)
    combo = corr_host.correlationTestBCombo
    corr_host.data_interface = object()  # refresh guard only
    corr_host.completeTestList = ["1000\tglxy_SS_IH", "1132\tsim1 ref\tSimule_1"]
    corr_host._sortedTestList = lambda: corr_host.completeTestList  # sort not under test
    mod.MyWindow.refreshCorrelationCombo(corr_host)
    assert "\t" not in combo.itemText(0)
    assert combo.itemData(0) == "1000\tglxy_SS_IH"
    assert combo.itemData(1) == "1132\tsim1 ref\tSimule_1"


def test_scatter_carries_no_per_point_metadata(qapp):
    """The scatter must not carry per-point metadata lists: pyqtgraph
    copies 'data' verbatim into every re-setData (with the CLIPPED point
    subset) on view-range changes, so any full-length list goes stale
    and raises 'Length of meta data does not match number of points'.
    Tips resolve through the viewbox coordinate map instead."""
    import pyqtgraph as pg

    from deps.ChartWidgets import CorrelationChart

    c = CorrelationChart()
    c.setFileNames(["a.stdf"])
    c.setData(_chart_data())
    pdi = next(it for it in c.view_list[0].addedItems if isinstance(it, pg.PlotDataItem))
    assert pdi.scatter.opts.get("data") in (None, [])


# ---------------------------------------------------------------- auto-scale


def test_small_span_values_are_not_clamped_to_two_units(qapp):
    """Trend's minXRange=2 is sane for a DUTIndex axis but wrong for test
    values: a population spanning ~0.1 V must not be clamped into a
    2-unit-wide minimum window (points squeezed into a few % of the panel),
    and the user must be able to zoom below 2 units."""
    import numpy as np

    from deps.ChartWidgets import CorrelationChart

    c = CorrelationChart()
    c.setFileNames(["a.stdf"])
    a = np.array([1.20, 1.22, 1.24, 1.26])  # span 0.06
    b = a * 100.0
    c.setData(_chart_data(data={0: {0: (a, b, np.array([1, 2, 3, 4]))}}))
    view = c.view_list[0]
    min_x = view.state["limits"]["xRange"][0]
    assert min_x is not None and min_x < 0.05, f"minXRange={min_x} locks zoom above the data span"
    x0, x1 = view.viewRange()[0]
    assert x1 - x0 < 1.0, f"initial view span {x1 - x0:.3f} clamped, data is 0.06 wide"


def test_zero_span_expands_relative_to_magnitude(qapp):
    """A constant-A test (n>1 DUTs on one x value) must expand the zero
    span relative to the data magnitude (±5%), not the shared ±1-unit
    nudge which dwarfs sub-unit values like 1e-3 V."""
    import numpy as np

    from deps.ChartWidgets import CorrelationChart

    c = CorrelationChart()
    c.setFileNames(["a.stdf"])
    a = np.array([1.0e-3, 1.0e-3, 1.0e-3])  # constant, magnitude 1e-3
    b = np.array([2.0, 4.0, 6.0])
    c.setData(_chart_data(data={0: {0: (a, b, np.array([1, 2, 3]))}}))
    assert c.validData
    view = c.view_list[0]
    x0, x1 = view.viewRange()[0]
    assert x1 - x0 < 0.01, f"zero span expanded to {x1 - x0} instead of ±5% of 1e-3"


# ---------------------------------------------------------------- popup anchoring


def test_combo_popup_anchors_to_field_top_left(main_window_module, corr_host):
    mod = main_window_module
    mod.MyWindow._buildCorrelationPickerUI(corr_host)
    combo = corr_host.correlationTestBCombo
    corr_host.data_interface = object()
    corr_host.completeTestList = [f"{1000 + i}\ttest_{i}" for i in range(60)]
    corr_host._sortedTestList = lambda: corr_host.completeTestList
    mod.MyWindow.refreshCorrelationCombo(corr_host)
    win = combo.window()
    win.resize(700, 500)
    win.show()
    QApplication.processEvents()
    combo.showPopup()
    QApplication.processEvents()
    popup = combo.view().window()
    anchor = combo.mapToGlobal(QtCore.QPoint(0, 0))
    pr = popup.geometry()
    assert (pr.x(), pr.y()) == (anchor.x(), anchor.y()), (
        f"popup at ({pr.x()},{pr.y()}) not anchored to field top-left ({anchor.x()},{anchor.y()})"
    )
    combo.hidePopup()
    win.hide()


def test_combo_popup_stays_inside_main_window(main_window_module, corr_host):
    del main_window_module
    combo = corr_host.correlationTestBCombo
    win = combo.window()
    win.resize(700, 400)
    win.show()
    QApplication.processEvents()
    combo.showPopup()
    QApplication.processEvents()
    popup = combo.view().window()
    win_g = win.geometry()
    pr = popup.geometry()
    assert win_g.contains(pr), (
        f"popup {pr} escapes main window {win_g}"
    )
    combo.hidePopup()
    win.hide()


# ---------------------------------------------------------------- review fixes


def test_hover_tip_accepts_pyqtgraph_data_kwarg(qapp):
    """pyqtgraph 0.14 calls every tip as tip(x=..., y=..., data=...) —
    a tip callable without the data kwarg raises TypeError and the hover
    tip silently never renders. The tip must also format both values
    with the user's float format (spec), and never print a value under
    the DUTIndex label."""
    import numpy as np

    from deps.ChartWidgets import CorrelationChart
    from deps.SharedSrc import getSetting

    c = CorrelationChart()
    c.setFileNames(["a.stdf"])
    import pyqtgraph as pg

    a = np.array([1.2345, 7.0])
    b = np.array([2.3456, 8.0])
    c.setData(_chart_data(data={0: {0: (a, b, np.array([10, 20]))}}))
    pdi = next(it for it in c.view_list[0].addedItems if isinstance(it, pg.PlotDataItem))
    tip = pdi.scatter.opts["tip"]
    # the exact call shape pyqtgraph's hoverEvent uses
    text = tip(x=1.2345, y=2.3456, data=None)
    assert "DUT 10" in text and "Site 0" in text
    ffmt = getSetting().getFloatFormat()
    assert ffmt % 1.2345 in text and ffmt % 2.3456 in text
    # a coordinate miss must not render a value as a DUTIndex
    miss = tip(x=0.0, y=0.0, data=None)
    assert "DUTIndex: 0" not in miss


def test_stop_publishes_partial_stats(main_window_module, corr_host):
    mod = main_window_module
    from deps.correlation import CorrStats

    host = _stats_host(corr_host)
    calls = []
    host.updateStatTableContent = lambda: calls.append("stats")
    host._correlationStatsRows = [
        ("1 T1 × 7 Freq_Core", CorrStats(n=3, pearson=1.0, spearman=1.0, slope=2.0, intercept=0.0))
    ]
    host._chartBuildActive = True
    host._chartBuildBuilt = 1
    host._chartBuildTotal = 3
    host._chartBuildCtx = {"tabType": mod.tab.Correlate}
    host._cancelChartBuild = lambda: None  # ctx cleared in production
    host.updateStatus = lambda *a, **k: None
    host.ui.loaderProgress.hide = lambda: None
    host.ui.stopLoadButton.hide = lambda: None
    mod.MyWindow._stopChartBuild(host)
    assert calls == ["stats"]


def test_zero_a_publishes_empty_stats(main_window_module, corr_host):
    mod = main_window_module
    host = _stats_host(corr_host)
    calls = []
    host.updateStatTableContent = lambda: calls.append("stats")
    # rows were reset by updateTabContent; the empty queue never starts a
    # batch, so the cleared table must still be published
    host._correlationStatsRows = []
    empty_ctx = {"tabType": mod.tab.Correlate, "_corrB": (7, 0, "Freq_Core"), "_corrBCache": {}}
    mod.MyWindow._startChartBuild(host, host.ui.verticalLayout_trend, [], empty_ctx)
    assert calls == ["stats"]


# ---------------------------------------------------------------- themed hover tip


def test_viewbox_suppresses_native_tooltip(qapp):
    """pyqtgraph pushes the aggregated tip through vb.setToolTip(), whose
    QToolTip rendering ignores the theme's tooltip palette on some
    platforms (pale text on a white box) — the viewbox suppresses the
    native tooltip and remembers the text for its own themed item."""
    from deps.ChartWidgets import CorrelationViewBox

    v = CorrelationViewBox()
    v.setToolTip("DUT 10 · Site 0\nA = 1 · B = 2")
    assert v.toolTip() == ""
    assert v._tipText == "DUT 10 · Site 0\nA = 1 · B = 2"


def test_hover_tip_item_follows_theme_tooltip_palette(qapp):
    import types

    from PyQt5 import QtGui as qgui

    from deps.ChartWidgets import CorrelationViewBox

    v = CorrelationViewBox()
    v.setToolTip("DUT 10 · Site 0\nA = 1 · B = 2")
    ev = types.SimpleNamespace(scenePos=lambda: QtCore.QPointF(5.0, 7.0))
    v._onScatterHovered(None, [object()], ev)
    assert v.tipItem.isVisible()
    palette = qgui.QGuiApplication.palette()
    assert v.tipItem.color == palette.color(qgui.QPalette.ColorRole.ToolTipText)
    assert v.tipItem.fill.color() == palette.color(qgui.QPalette.ColorRole.ToolTipBase)
    # exit: pyqtgraph pushes an empty tip, the item hides
    v.setToolTip("")
    v._onScatterHovered(None, [], ev)
    assert not v.tipItem.isVisible()


def test_hover_tip_position_maps_scene_to_view(qapp):
    """The tip item lives in the ViewBox's DATA coordinate system — the
    hover event's scene position (pixels) must be converted through
    mapSceneToView before placing it, or the tip lands outside the view
    in the live app (data axes are nothing like pixel coordinates)."""
    import types

    from deps.ChartWidgets import CorrelationViewBox

    v = CorrelationViewBox()
    v.setToolTip("DUT 10 · Site 0")
    v.mapSceneToView = lambda sp: QtCore.QPointF(1.5, 2.5)  # stubbed transform
    ev = types.SimpleNamespace(scenePos=lambda: QtCore.QPointF(300.0, 200.0))
    v._onScatterHovered(None, [object()], ev)
    assert v.tipItem.isVisible()
    assert v.tipItem.pos() == QtCore.QPointF(1.5, 2.5)


# ---------------------------------------------------------------- inf values


def test_draw_survives_inf_values(qapp):
    """Continuity-style data carries +/-inf for open readings; the
    fetchers filter NaN only, so inf reaches the chart — it must be
    excluded from the population and the axes, not poison setRange
    ('Cannot set range [-inf, inf]' / overflow-cast warnings)."""
    import numpy as np
    import pyqtgraph as pg

    from deps.ChartWidgets import CorrelationChart

    c = CorrelationChart()
    c.setFileNames(["a.stdf"])
    a = np.array([-np.inf, -462.0, -460.0])
    b = np.array([-476.0, -471.0, np.inf])
    c.setData(_chart_data(data={0: {0: (a, b, np.array([1, 2, 3]))}}))
    assert c.validData
    view = c.view_list[0]
    x0, x1 = view.viewRange()[0]
    y0, y1 = view.viewRange()[1]
    assert np.isfinite([x0, x1, y0, y1]).all()
    # the inf DUT is out of the population entirely
    assert sorted(d for duts in view.dutAt.values() for d in duts) == [2]
    for it in view.addedItems:
        if isinstance(it, pg.PlotDataItem):
            assert np.isfinite(it.xData).all() and np.isfinite(it.yData).all()


def test_join_excludes_inf_from_stats(main_window_module, qapp):
    import numpy as np

    mod = main_window_module
    di = _CorrStubDI(np.array([10.0, 11.0, 12.0]), np.array([1.0, np.inf, 3.0]))
    host = _corr_stub_host(di)
    mod.MyWindow.genPlot(
        host, (1, 0, "T1"), 0, [0], mod.tab.Correlate, [0],
        dut_exclusion=None, include_superseded=False, select_temps=None,
    )
    label, stats = host._correlationStatsRows[0]
    assert stats.n == 2  # the inf pair is out of the population


def test_hover_handler_accepts_numpy_points_array(qapp):
    """pyqtgraph's sigHovered passes points as a numpy array of SpotItems
    — truthiness on it raises 'truth value of an array is ambiguous' and
    the hover tip dies with an uncaught error (app log evidence)."""
    import types

    import numpy as np

    from deps.ChartWidgets import CorrelationViewBox

    v = CorrelationViewBox()
    v.setToolTip("DUT 10 · Site 0")
    v.mapSceneToView = lambda sp: QtCore.QPointF(1.0, 1.0)
    pts = np.array([object(), object()], dtype=object)
    ev = types.SimpleNamespace(scenePos=lambda: QtCore.QPointF(0.0, 0.0))
    v._onScatterHovered(None, pts, ev)
    assert v.tipItem.isVisible()


# ---------------------------------------------------------------- dtype/overflow


def _shown_chart(a, b, dtype=float):
    import numpy as np

    from deps.ChartWidgets import CorrelationChart

    c = CorrelationChart()
    c.setFileNames(["a.stdf"])
    c.setData(
        _chart_data(
            data={
                0: {
                    0: (
                        np.asarray(a, dtype=dtype),
                        np.asarray(b, dtype=dtype),
                        np.arange(len(a), dtype=np.int64),
                    )
                }
            }
        )
    )
    c.resize(800, 400)
    c.show()
    QApplication.processEvents()
    if c.view_list:
        c.view_list[0].updateViewRange()
    return c


def test_float32_inputs_produce_no_overflow_warnings(qapp):
    """The loader hands float32 value arrays over; numpy float32 scalars
    fed into pyqtgraph's limits math overflow-cast on every view update
    (the 'overflow encountered in cast' storm). Everything reaching the
    ViewBox must be float64 / plain floats."""
    import warnings as w

    with w.catch_warnings(record=True) as caught:
        w.simplefilter("always")
        c = _shown_chart([-464.0, -462.0, -460.0], [-476.0, -471.0, -467.5], np.float32)
        QApplication.processEvents()
        c.hide()
    overflow = [x for x in caught if "overflow" in str(x.message)]
    assert overflow == []
    assert c.view_list[0].addedItems


def test_chart_inputs_cast_to_float64(qapp):
    import numpy as np
    import pyqtgraph as pg

    c = _shown_chart([-464.0, -462.0, -460.0], [-476.0, -471.0, -467.5], np.float32)
    c.hide()
    pdi = next(it for it in c.view_list[0].addedItems if isinstance(it, pg.PlotDataItem))
    assert pdi.xData.dtype == np.float64 and pdi.yData.dtype == np.float64


def test_huge_finite_values_keep_finite_axes(qapp):
    """Sentinel-sized finite readings (e.g. 1.5e308) must not overflow
    the padding arithmetic into inf axes."""
    import numpy as np

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        c = _shown_chart([-1.5e308, -462.0, -460.0], [-476.0, -471.0, -467.5])
        QApplication.processEvents()
        c.hide()
    x0, x1 = c.view_list[0].viewRange()[0]
    assert np.isfinite([x0, x1]).all()
    invalid = [x for x in caught if "invalid value" in str(x.message)]
    assert invalid == []

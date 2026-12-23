"""Site distributions and their position relative to the histogram bars."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pyqtgraph as pg
import pytest
from PyQt5.QtWidgets import QApplication

from deps import ChartWidgets as charts
from deps.SharedSrc import getSetting, pyqtGraphPlot2Bytes


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_whiskers_clamp_to_data_and_identify_outliers():
    stats, outliers = charts.histoBoxStats([0, 1, 2, 3, 4, 5, 6, 7, 20])
    assert stats == (0, 2, 4, 6, 12)
    np.testing.assert_array_equal(outliers, [20])
    stats, outliers = charts.histoBoxStats([3, 3, 3, 3, 3])
    assert stats == (3, 3, 3, 3, 3)
    assert not outliers.size


@pytest.mark.parametrize("vertical", [True, False])
@pytest.mark.parametrize("enabled, show_outliers", [(False, True), (True, False), (True, True)])
def test_site_boxes_in_separate_bands(qapp, monkeypatch, vertical, enabled, show_outliers):
    settings = getSetting()
    monkeypatch.setattr(settings.gen, "vert_bar", vertical)
    monkeypatch.setattr(settings.histo, "show_boxp", enabled)
    monkeypatch.setattr(settings.histo, "show_boxpol", show_outliers)
    monkeypatch.setattr(settings.histo, "norm_histobars", True)
    data = [0, 1, 2, 3, 4, 5, 6, 7, 20]
    site = {
        "dutList": list(range(1, 10)),
        "dataList": data,
        "Min": 0,
        "Max": 20,
        "Mean": np.mean(data),
        "Median": 4,
        "SDev": np.std(data),
    }
    chart = charts.HistoChart()
    chart.setData(
        {
            "TestInfo": {
                0: {
                    "TEST_NUM": 42,
                    "TEST_NAME": "Box",
                    "LLimit": 0.0,
                    "LSpec": 1.0,
                    "HLimit": 21.0,
                    "HSpec": 20.0,
                    "Unit": "",
                }
            },
            "Data": {0: {1: site, 2: site.copy()}},
        }
    )
    view = chart.view_list[0]
    boxes = [item for item in view.addedItems if type(item).__name__ == "HistoBoxGroup"]
    assert len(boxes) == (2 if enabled else 0)
    for index, group in enumerate(boxes):
        (path,) = [item.path() for item in group.childItems() if hasattr(item, "path")]
        bounds = path.boundingRect()
        start, end = (
            (bounds.top(), bounds.bottom()) if vertical else (bounds.left(), bounds.right())
        )
        band = view.viewRange()[1 if vertical else 0][1] / 2
        assert index * band + 1 < start < end < (index + 1) * band
        points = [item for item in group.childItems() if isinstance(item, pg.ScatterPlotItem)]
        assert len(points) == int(show_outliers)
        if show_outliers:
            np.testing.assert_array_equal(points[0].getData()[0 if vertical else 1], [20])
    assert pyqtGraphPlot2Bytes(chart).getvalue().startswith(b"\x89PNG")
    chart.close()

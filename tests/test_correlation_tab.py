"""Correlate tab UI pieces (issue #54 spec): CorrelationViewBox
coordinate-based pick-mode, CorrelationChart panels, picker wiring, batch
integration and the statistics-table rows. Qt tests run offscreen; no
pytest-qt in the dev group, so the app is created directly (the
test_chart_image_export.py pattern)."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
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

"""Check typed report paths without launching either export worker."""

import os
from unittest.mock import Mock

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5 import QtWidgets

from deps import uic_stdConverter
from deps.uic_stdExporter import stdfExporter


@pytest.mark.parametrize(
    ("output", "valid"),
    [
        ("report.xlsx", True),
        ("results/report.xlsx", True),
        ("", False),
        ("missing/report.xlsx", False),
        ("results", False),
    ],
)
def test_export_and_conversion_output_paths(tmp_path, monkeypatch, output, valid):
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    monkeypatch.chdir(tmp_path)
    (tmp_path / "results").mkdir()
    (tmp_path / "sample.std").touch()
    parent = QtWidgets.QWidget()
    parent.data_interface = None
    exporter = stdfExporter(parent)
    converter = uic_stdConverter.StdfConverter(parent)
    warning = Mock()
    start = Mock()
    monkeypatch.setattr(QtWidgets.QMessageBox, "warning", warning)
    monkeypatch.setattr(uic_stdConverter.QThread, "start", start)
    try:
        exporter.exportUI.plainTextEdit.setPlainText(output)
        assert exporter.getOutPath() == (output if valid else None)

        converter.convertUI.stdf_in_text.setPlainText("sample.std")
        converter.convertUI.convert_out_text.setPlainText(output)
        converter.convert()
        if valid:
            start.assert_called_once()
            warning.assert_not_called()
            assert converter.c.outPath == output
        else:
            start.assert_not_called()
            warning.assert_called_once()
    finally:
        parent.deleteLater()
        app.processEvents()


def test_bare_filename_requires_writable_current_directory(monkeypatch):
    from deps.SharedSrc import hasWritableOutputDirectory

    access = Mock(return_value=False)
    monkeypatch.setattr(os, "access", access)
    assert not hasWritableOutputDirectory("report.xlsx")
    access.assert_called_once_with(os.curdir, os.W_OK)

"""Offscreen Qt tests for the main window File Selection with many files.

Loading a huge amount of files used to grow the File Selection group box to
its full checkbox grid height (one extra row per four files), overflowing the
Filters splitter and leaving only a thin, clipped strip visible. The group box
now caps its visible rows and scrolls the remaining checkboxes.
"""

import os
from types import MethodType, SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PyQt5 import QtWidgets

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from deps.ui.stdfViewer_MainWindows import Ui_MainWindow


@pytest.fixture(scope="module")
def qapp():
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    return app


def _data_interface(num_files):
    di = MagicMock()
    di.num_files = num_files
    di.getFileNames.return_value = [f"file{i}.std" for i in range(num_files)]
    return di


def _holder(main_window_module, num_files, qapp, height=847):
    win = QtWidgets.QMainWindow()
    ui = Ui_MainWindow()
    ui.setupUi(win)
    ui.file_selection.hide()
    holder = SimpleNamespace(
        ui=ui,
        _win=win,
        tr=lambda s: s,
        data_interface=_data_interface(num_files),
        file_cb_dict={},
        CHECKBOX_PER_ROW=main_window_module.MyWindow.CHECKBOX_PER_ROW,
        MAX_VISIBLE_FILE_ROWS=main_window_module.MyWindow.MAX_VISIBLE_FILE_ROWS,
        _connectedCbs=set(),
    )
    main_window_module.MyWindow._buildFileSelectionScrollUI(holder)
    holder.refreshFileCheckbox = MethodType(
        main_window_module.MyWindow.refreshFileCheckbox, holder
    )
    win.resize(1440, height)
    win.show()
    qapp.processEvents()
    holder.refreshFileCheckbox()
    qapp.processEvents()
    return holder


def _close(holders):
    for holder in holders:
        holder._win.close()
        holder._win.deleteLater()


class TestFileSelectionManyFiles:
    def test_initial_height_is_capped_instead_of_growing_with_file_count(
        self, qapp, main_window_module
    ):
        few = _holder(main_window_module, 2, qapp)
        at_cap = _holder(main_window_module, 13, qapp)
        huge = _holder(main_window_module, 401, qapp)
        try:
            few_h = few.ui.file_selection.height()
            at_cap_h = at_cap.ui.file_selection.height()
            huge_h = huge.ui.file_selection.height()
            # a couple of files still hug their single row
            assert few_h < at_cap_h
            # beyond the visible-row budget the initial height stops growing
            assert huge_h == at_cap_h
            # the default view stays a small fraction of the sidebar
            assert huge_h < 300
        finally:
            _close((few, at_cap, huge))

    def test_splitter_can_resize_group_box_between_one_row_and_all_rows(
        self, qapp, main_window_module
    ):
        holder = _holder(main_window_module, 401, qapp)
        try:
            fs = holder.ui.file_selection
            sp = holder.ui.Selection_splitter
            scroll = fs.findChild(QtWidgets.QScrollArea)
            assert scroll is not None
            initial = fs.height()
            # a resize range exists: the old fixed min == max locked the splitter
            assert fs.minimumHeight() < initial < fs.maximumHeight()
            stacked_before = sp.sizes()[0]
            # drag the handle down 60 px -> File Selection shrinks
            sp.moveSplitter(stacked_before + 60, 1)
            qapp.processEvents()
            shrunk = fs.height()
            assert shrunk == initial - 60
            assert scroll.height() < initial
            # drag the handle back up 120 px past its starting point -> grows
            sp.moveSplitter(sp.sizes()[0] - 120, 1)
            qapp.processEvents()
            assert fs.height() == shrunk + 120
            assert fs.height() > initial
            assert scroll.height() > initial
        finally:
            _close((holder,))

    def test_every_checkbox_is_reachable_in_the_scroll_area(
        self, qapp, main_window_module
    ):
        holder = _holder(main_window_module, 401, qapp)
        try:
            fs = holder.ui.file_selection
            assert fs.isVisible()
            assert len(holder.file_cb_dict) == 401
            scroll = fs.findChild(QtWidgets.QScrollArea)
            assert scroll is not None
            # never squeeze the checkbox grid to the viewport (issue #202)
            assert not scroll.widgetResizable()
            content = scroll.widget()
            assert content is not None
            assert len(content.findChildren(QtWidgets.QCheckBox)) == 401
            # the rows beyond the visible budget are scrolled, not clipped
            assert scroll.verticalScrollBar().maximum() > 0
            assert fs.height() < content.height()
        finally:
            _close((holder,))

    def test_group_box_is_hidden_with_a_single_file(self, qapp, main_window_module):
        holder = _holder(main_window_module, 1, qapp)
        try:
            assert not holder.ui.file_selection.isVisible()
            assert holder.file_cb_dict == {}
        finally:
            _close((holder,))

    def test_reload_with_fewer_files_shrinks_back(self, qapp, main_window_module):
        holder = _holder(main_window_module, 401, qapp)
        try:
            capped_h = holder.ui.file_selection.maximumHeight()
            initial_h = holder.ui.file_selection.height()
            holder.data_interface = _data_interface(2)
            holder.refreshFileCheckbox()
            qapp.processEvents()
            assert holder.ui.file_selection.maximumHeight() < capped_h
            assert holder.ui.file_selection.height() < initial_h
        finally:
            _close((holder,))

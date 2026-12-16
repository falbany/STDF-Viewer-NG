"""Merged wafer map in the Wafer Selection list (2026-12-16 design):
list grammar, merged-entry helper, DataInterface merge fetch, WaferMap
overlay and main-window dispatch."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from deps.SharedSrc import (
    MERGED_LABEL_SUFFIX,
    MERGED_WAFER_INDEX,
    parseTestString,
    waferListWithMerged,
)

W01_F0 = "File0-#1\tW01"
W01_F1 = "File1-#1\tW01"
W02_F0 = "File0-#2\tW02"
STACKED = "-\tStacked Wafer Map"


def test_parse_merged_entry_marker():
    assert parseTestString(f"-M\tW08{MERGED_LABEL_SUFFIX}", True) == (
        MERGED_WAFER_INDEX, MERGED_WAFER_INDEX, f"W08{MERGED_LABEL_SUFFIX}",
    )


def test_parse_stacked_and_perfile_unchanged():
    assert parseTestString(STACKED, True) == (-1, -1, "Stacked Wafer Map")
    assert parseTestString(W01_F0, True) == (1, 0, "W01")


def test_merged_entry_after_group_last_entry():
    out = waferListWithMerged([STACKED, W01_F0, W02_F0, W01_F1], {0, 1})
    assert out == [STACKED, W01_F0, W02_F0, W01_F1, f"-M\tW01{MERGED_LABEL_SUFFIX}"]


def test_no_merged_entry_with_one_checked_file():
    out = waferListWithMerged([STACKED, W01_F0, W01_F1], {0})
    assert f"-M\tW01{MERGED_LABEL_SUFFIX}" not in out
    assert W01_F1 not in out  # unchecked file's entry filtered out


def test_same_fid_twice_does_not_merge():
    # one file measuring the same WAFER_ID twice: NOT "2+ checked files"
    dup = "File0-#3\tW01"
    out = waferListWithMerged([W01_F0, dup], {0})
    assert f"-M\tW01{MERGED_LABEL_SUFFIX}" not in out


def test_null_ids_never_merge():
    for null_name in ("None", ""):
        a = f"File0-#1\t{null_name}"
        b = f"File1-#1\t{null_name}"
        assert waferListWithMerged([a, b], {0, 1}) == [a, b]


def test_interleaved_groups_insert_after_own_group():
    W03_F1 = "File1-#2\tW03"
    out = waferListWithMerged([W01_F0, W02_F0, W01_F1, W03_F1], {0, 1})
    assert out.index(f"-M\tW01{MERGED_LABEL_SUFFIX}") == out.index(W01_F1) + 1

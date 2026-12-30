"""ReportingMixin — every exporter/report bridge (window split, issue #81).

File-level pylint policy (ruled 2026-12-28): the methods here moved verbatim
from MyWindow and carry its structural findings; the decomposition pass
(genPlot/onSelect/stats) retires these disables.
"""
# pylint: disable=too-many-public-methods,too-many-branches,too-many-statements,missing-function-docstring

from PyQt5.QtCore import Qt

from deps.dut_supersede import ResultMode, SupersedeMode
from deps.SharedSrc import getSetting, pyqtGraphPlot2Bytes, tab


class ReportingMixin:
    """Every exporter/report bridge, moved verbatim from MyWindow (issue #81):
    the Modern-export exclusion maps, the keep-all/result-mode state, and the
    get*ForReport data sources the report generator renders. Reads host state
    MyWindow still owns (data_interface, exporter, tmodel_datalog,
    fileMetaData, genPlot)."""

    def _exportLatestExclusion(self, fids: list[int]) -> dict | None:
        """
        Latest-only DUT exclusions when the window's DUT Selection tab is in
        Latest Only mode (issue #102: live Filters-panel state — the export
        IS the GUI state now, no persisted copy).
        """
        if (
            self.data_interface is None
            or not getSetting().gen.modern_export
            or self.getSupersedeMode() != SupersedeMode.LATEST_ONLY
        ):
            return None
        return self.data_interface.getLatestOnlyExclusions(
            fids, match_wafer_xy=self.isMatchWaferXY()
        )

    def _exportResultExclusion(self, fids: list[int]) -> dict | None:
        """
        Issue #210 result-filter exclusions (Pass Only / Fail Only / Exclude
        Aborted) classified against the raw PART_FLG status in Keep All (R&R)
        mode, from the window's live radio state (issue #102). None when
        inactive.
        """
        if self.data_interface is None or not getSetting().gen.modern_export:
            return None
        result_mode = self._exportResultMode()
        exclude_aborted = self.isExcludeAborted()
        if result_mode == ResultMode.ALL and not exclude_aborted:
            return None
        return self.data_interface.getResultExclusions(
            fids,
            include_superseded=self._exportKeepAll(),
            result_mode=result_mode,
            exclude_aborted=exclude_aborted,
        )

    def _exportResultMode(self) -> ResultMode:
        """The window's live Pass/Fail result filter (issue #210) as a ResultMode."""
        return self.getResultMode()

    def _exportManualExclusions(self, fids: list[int]) -> dict | None:
        """
        The live manually-excluded DUT set restricted to `fids`. The window's
        charts apply manual exclusions unconditionally, so the export does
        too (issue #102 retired the `gen.export_manual_exclusions` toggle).
        None when the set is empty.
        """
        if self.data_interface is None or not getSetting().gen.modern_export:
            return None
        manual = self.data_interface.getManualDutExclusions(fids)
        return manual or None

    def _exportFilterExclusion(self, fids: list[int]) -> dict | None:
        """
        Union of the issue #210 result-filter and manual exclusions — the
        per-wafer report sheets' drop-set: unlike the supersede policy, the
        filtered dies vanish from the (Merged) wafer sheets instead of
        keeping an orange border.
        """
        result = self._exportResultExclusion(fids)
        manual = self._exportManualExclusions(fids)
        if result is None and manual is None:
            return None
        merged: dict[int, set[int]] = {}
        for source in (result, manual):
            for fid, duts in (source or {}).items():
                merged.setdefault(fid, set()).update(duts)
        return merged

    def _exportTemperatureExclusion(self, fids: list[int]) -> dict | None:
        """
        Issue #30: the window's checked temperature groups — DUTs of
        unchecked temperatures drop from everything the export produces.
        Modern-only (like every other DUT-level filter: classic mode has no
        temperature UI). None when the selection is inactive (no checkboxes
        = ≤ 1 group / nothing unchecked).
        """
        if self.data_interface is None or not getSetting().gen.modern_export:
            return None
        checked_temps = self.getCheckedTemperatures()
        if checked_temps is None or not self.data_interface.hasTemperatureSplit():
            return None
        excl = self.data_interface.getTemperatureExclusions(fids, checked_temps)
        return excl or None

    def _exportDutExclusion(self, fids: list[int]) -> dict | None:
        """
        Combined Modern-export exclusion map: Latest Only supersede (issue
        #208) ∪ result filter (issue #210) ∪ manual exclusions (issue #210)
        ∪ temperature filter (issue #30). None when none of them is active.
        """
        latest = self._exportLatestExclusion(fids)
        result = self._exportResultExclusion(fids)
        manual = self._exportManualExclusions(fids)
        temps = self._exportTemperatureExclusion(fids)
        if latest is None and result is None and manual is None and temps is None:
            return None
        merged: dict[int, set[int]] = {}
        for source in (latest, result, manual, temps):
            for fid, duts in (source or {}).items():
                merged.setdefault(fid, set()).update(duts)
        return merged

    def getTemperatureSelectionForReport(self) -> list | None:
        """Issue #30: the window's checked temperature groups for the
        DUT-block prune (channel round-trip)."""
        return self.getCheckedTemperatures()

    def _exportKeepAll(self) -> bool:
        """
        True when the window's DUT Selection tab is in Keep All (R&R) mode.
        """
        return bool(
            self.data_interface is not None
            and getSetting().gen.modern_export
            and self.getSupersedeMode() == SupersedeMode.KEEP_ALL
        )

    def getFileInfoForReport(self, fids: list[int]):
        """
        For report generator, File Info rows filtered by the given file ids.
        """
        excl = self._exportDutExclusion(fids)
        res_excl = self._exportResultExclusion(fids)
        man_excl = self._exportManualExclusions(fids)
        keep_all = self._exportKeepAll()
        source_rows = (
            self.fileMetaData
            if excl is None and not keep_all
            else self.data_interface.getFileMetaData(
                dut_exclusion=excl,
                include_superseded=keep_all,
                result_dropped=res_excl,
                manual_dropped=man_excl,
            )
        )
        info = []
        for row in source_rows:
            # the first element is the field name, the rest is one value per file
            infoRow = [self.tr(row[0])] + [row[fid + 1] for fid in fids if fid + 1 < len(row)]
            info.append([ele if isinstance(ele, str) else str(ele) for ele in infoRow])
        return info

    def getDUTSummaryForReport(
        self, heads: list[int], sites: list[int], fids: list[int], testTuples: list
    ):
        """
        For report generator
        Return data for `DutSummary` content
        """
        return self.data_interface.getDutSummaryReportContent(testTuples, heads, sites, fids)

    def getDutInfoForReport(self, heads: list[int], sites: list[int], fids: list[int]) -> dict:
        # fork(falbany): re-measure filter — dutInfo-only fetch for stat-only
        # exports. 2026-11-17: wafer-aware dedup reads the WAFER_ID (slot 8),
        # so this uses the FULL dutInfo fetch — the same rows the DUT-block
        # path reads (superseded DUTs included); identical selections give
        # identical drop-sets on both paths. Fids with no DUTs under the
        # head/site selection are omitted (same as the heavy fetch).
        dutIndexDict = self.data_interface.DatabaseFetcher.getDutIndexDictFromHeadSite(
            heads, sites, fids
        )
        return {
            fid: self.data_interface.DatabaseFetcher.getFullDUTInfoFromDutArray(dutIndexes, fid)
            for fid, dutIndexes in dutIndexDict.items()
        }

    def getFileDatesForReport(self, fids: list[int]) -> dict:
        # fork(falbany): supersede ordering — per-Fid SubFid counts + STDF
        # timestamps (FINISH_T / START_T) + explicit merge flag for the "latest" rank map
        dates = self.data_interface.DatabaseFetcher.getFileDates()
        is_merged = self.data_interface.isMergeMode()
        if is_merged is None:
            return {fid: dates[fid] for fid in fids if fid in dates}
        return {fid: (*dates[fid], is_merged) for fid in fids if fid in dates}

    def getManualExclusionsForReport(self, fids: list[int]) -> dict:
        """fork(falbany): issue #210 — the live manually-excluded DUT set
        restricted to the export selection, for the DUT-block prune."""
        manual = self._exportManualExclusions(fids)
        return manual or {}

    def getDatalogForReport(self, fids: list[int]):
        # this table uses sql query model
        model = self.tmodel_datalog
        fidSet = set(fids)

        # # method 1: store complete data in a list
        # while model.canFetchMore():
        #     model.fetchMore()

        # datalog = []
        # for row in range(model.rowCount()):
        #     datalogRow = []
        #     for col in range(model.columnCount()):
        #         d = model.data(model.index(row, col), Qt.ItemDataRole.DisplayRole)
        #         datalogRow.append(d if isinstance(d, str) else "")
        #     datalog.append(datalogRow)
        # return datalog

        # method 2: use generator
        # Yield whatever rows are currently in the model, then call fetchMore()
        # and yield again, repeating until the underlying query is exhausted.
        # column 0 is the File ID, only the requested files are yielded.
        row = 0
        while True:
            while row < model.rowCount():
                datalogRow = []
                for col in range(model.columnCount()):
                    d = model.data(model.index(row, col), Qt.ItemDataRole.DisplayRole)  # pylint: disable=no-member
                    datalogRow.append(d.strip("\n") if isinstance(d, str) else str(d))
                row += 1
                fid = int(datalogRow[0])
                if fid in fidSet:
                    yield datalogRow
            if not model.canFetchMore():
                break
            model.fetchMore()

    def getImageBytesForReport(
        self, testTuple: tuple, head: int, sites: list[int], fids: list[int], tabType: tab
    ):
        """
        For report generator
        """
        excl = self._exportDutExclusion(fids)
        keep_all = self._exportKeepAll()
        chart = self.genPlot(
            testTuple,
            head,
            sites,
            tabType,
            fids,
            dut_exclusion=excl,
            include_superseded=keep_all,
        )
        return pyqtGraphPlot2Bytes(chart)

    def getTestStatisticForReport(
        self, heads: list[int], sites: list[int], fids: list[int], tabType: tab, kargs: dict
    ):
        """
        For report generator, kargs contains (testTuple or isHBIN)
        """
        data = []
        keep_all = self._exportKeepAll()
        if tabType in [tab.Trend, tab.Histo, tab.PPQQ]:
            testTuples = kargs["testTuples"]
            # fork(falbany): re-measure filter — honor explicit drop-set or exporter DUT mode
            excl = kargs.get("dut_exclusion")
            if excl is None:
                excl = self._exportDutExclusion(fids)
            d = self.data_interface.getTestStatistics(
                testTuples,
                heads,
                sites,
                fids,
                dut_exclusion=excl,
                include_superseded=keep_all,
            )
            # add translated hheader, put an empty string for matching
            data.append([""] + [self.tr(h) for h in d["HHeader"]])
            # vheader + statistics
            for vh, dataRow in zip(d["VHeader"], d["Rows"], strict=False):
                data.append([vh] + dataRow)

        elif tabType == tab.Bin:
            isHBIN = kargs["isHBIN"]
            d = self.data_interface.getBinStatistics(
                heads,
                sites,
                fids,
                dut_exclusion=self._exportDutExclusion(fids),
                include_superseded=keep_all,
                result_dropped=self._exportResultExclusion(fids),
                manual_dropped=self._exportManualExclusions(fids),
            )
            for vh, dataRow in zip(d["VHeader"], d["Rows"], strict=False):
                if isHBIN == dataRow[0][-1]:
                    data.append([vh] + [ele[0] for ele in dataRow])

        elif tabType == tab.Wafer:
            # fork(falbany): issue #2 cell-grid bin map — flagged fetch
            # returns the bundled payload (info rows + map data + palette)
            # for the new exporter; the classic body below stays untouched
            # for the legacy exporter and the stacked wafer
            if "waferMapData" in kargs:
                wafer_tuple = kargs["waferMapData"]
                # Stacked Wafer Heat Map (-1) honors the full exclusion map
                # (Latest Only + issue #210 filters) so retested/superseded
                # and filtered dies are not double-counted; per-wafer sheets
                # stay raw w.r.t. Latest Only so merge_wafer_payloads keeps
                # orange superseded-die highlights on the (Merged) sheet, but
                # the issue #210 result-filter/manual dies vanish there too.
                # Keep All (R&R) includes superseded dies everywhere.
                excl = (
                    self._exportDutExclusion(fids)
                    if wafer_tuple[0] == -1
                    else self._exportFilterExclusion(fids)
                )
                return self.data_interface.getWaferReportPayload(
                    wafer_tuple,
                    sites,
                    fids,
                    dut_exclusion=excl,
                    include_superseded=keep_all,
                    result_dropped=self._exportResultExclusion(fids),
                    manual_dropped=self._exportManualExclusions(fids),
                )
            waferTuples = kargs["testTuples"]
            d = self.data_interface.getWaferStatistics(
                waferTuples,
                sites,
                dut_exclusion=self._exportDutExclusion(fids),
                include_superseded=keep_all,
                result_dropped=self._exportResultExclusion(fids),
                manual_dropped=self._exportManualExclusions(fids),
            )
            for vh, dataRow in zip(d["VHeader"], d["Rows"], strict=False):
                data.append([vh] + [ele[0] for ele in dataRow])

        return data

"""Merged wafer payload for re-measured wafers (pure functions).

With "Hide re-measured DUTs (keep latest)" checked, a real WAFER_ID
measured in 2+ loaded files gets one extra merged worksheet: the
per-file payloads the exporter already fetched are fused die-by-die,
the latest file's result superseding the older ones (see the
2026-11-13 wafer-merge design). All logic lives here — pure dicts in,
pure dicts out; nothing touches the Rust core, the DB or the GUI.

Payload shape: {"rows": list, "map": dict} as
DataInterface.getWaferReportPayload returns; the map carries Bounds
(xmax, xmin, ymax, ymin), ID, Info, Data ({sbin: {"x": [...], "y":
[...]}}), Statistic, Palette, BinPF, optional DieStatus ({(x, y): "Pass"
| "Failed" | "Unknown"} — per-die PART_FLG statuses, issue #103) and
Properties. Callers pass the
payloads ASCENDING by supersede rank (oldest first — deps.exporter.dedup
compute_fid_ranks); the LAST payload wins each die coordinate and owns
the identity rows, while Palette / BinPF / DieStatus / Statistic names
union with the later mapping winning conflicts.
"""


def merged_wafer_groups(waferTuples: list) -> list[str]:
    """Real wafer IDs spanning >= 2 wafer tuples, first-appearance order.

    `waferTuples` is the exporter's `(waferIndex, fid, WAFER_ID)` list:
    the stacked-wafer tuple (`wafer[0] == -1`) is skipped and NULL/empty
    IDs are excluded from merging — two unrelated NULL-ID wafers must
    never cross-supersede (NULL renders as the literal "None"; empty
    treated the same).
    """
    counts: dict[str, int] = {}
    order: list[str] = []
    for wafer in waferTuples or []:
        if wafer[0] == -1:
            continue
        wafer_id = wafer[2]
        if wafer_id is None or wafer_id == "" or wafer_id == "None":
            continue
        if wafer_id not in counts:
            counts[wafer_id] = 0
            order.append(wafer_id)
        counts[wafer_id] += 1
    return [wafer_id for wafer_id in order if counts[wafer_id] >= 2]


def merge_wafer_payloads(payloads: list) -> tuple[dict, set]:
    """Fuse per-file wafer payloads (ascending by supersede rank) into
    the merged map dict for `write_wafer_map_block`.

    Returns `(merged_map_data, superseded_coords)`:
    - `Data`: per-payload DUT entries indexed by coordinate, then
      overwritten walking oldest -> newest (the LAST payload measuring a
      coordinate contributes ALL of its entries there — winner-writes-
      all), converted back to the `{sbin: {"x": [...], "y": [...]}}`
      shape with sbin keys sorted ascending and xs/ys in consistent
      parallel order. A die measured N times by its owner appears N
      times, mirroring the per-file payloads (getWaferCoordsDict rows);
      `build_wafer_grid` deduplicates for the exported cell grid.
    - `superseded_coords`: `{(x, y)}` present in >= 2 payloads'
      coordinate sets — the bold-orange-border dies.
    - `Bounds`: union over payloads whose Bounds are 4 ints —
      `(max xmax, min xmin, max ymax, min ymin)`; if none valid, the
      LAST payload's Bounds stand.
    - `ID` / `Info` / `Properties`: from the LAST payload verbatim (the
      caller takes the LAST payload's `rows` alongside).
    - `Palette` / `BinPF`: union; on conflict the LATER mapping wins.
    - `DieStatus` (issue #103): union per die coordinate; LATER payload
      wins a shared coordinate (same coordinate-latest rule as the
      per-file payloads) so the merged sheet's KPI cards classify dies by
      the newest PART_FLG result. Absent from every input payload (e.g.
      legacy/synthetic payloads) -> the key stays absent and the cards
      fall back to `BinPF` + palette.
    - `Statistic`: `{sbin: (name, count, pct)}` — name from the union
      (later wins), count = surviving DUT entries of that sbin (the
      per-file legend basis: identical payloads merge to identical
      counts, 2026-12-16 user ruling), pct = share of those entries.
      The exported sheet's SW table stays grid-based (live COUNTIF over
      the deduplicated cells) and only takes the bin NAMES from here.
    """
    payload_entries: list[dict] = []  # per payload: coord -> [sbin, ...] per DUT entry
    coord_sets: list[set] = []
    group_order: list = []  # sbin first-appearance order across payloads
    for payload in payloads or []:
        data = (payload.get("map") or {}).get("Data") or {}
        entries: dict[tuple, list] = {}
        for sbin, xy in data.items():
            # x/y are numpy arrays in real payloads — truth-testing one
            # (arr or []) raises ValueError for len > 1; None-check like
            # build_wafer_grid instead
            if sbin not in group_order:
                group_order.append(sbin)
            xs, ys = xy.get("x"), xy.get("y")
            if xs is None or ys is None:
                continue
            for x, y in zip(xs, ys, strict=False):
                entries.setdefault((x, y), []).append(sbin)
        payload_entries.append(entries)
        coord_sets.append(set(entries))

    superseded: set[tuple] = set()
    seen: set[tuple] = set()
    for coords in coord_sets:
        superseded |= seen & coords
        seen |= coords

    # winner-writes-all per coordinate (2026-12-16 user ruling, duplicate-
    # file probe): the LAST payload measuring a coordinate contributes ALL
    # of its DUT entries there — a die re-measured within one file counts
    # once per measurement, exactly like the per-file map legends which
    # count getWaferCoordsDict's Supersede=0 rows
    merged_entries: dict[tuple, list] = {}
    for entries in payload_entries:
        merged_entries.update(entries)

    # {sbin: [(x, y), ...]} one entry per DUT measurement, coords sorted
    # within each group — parallel xs/ys, deterministic. Groups keep
    # first-appearance order (NOT string sort): the sheet tables dedup
    # Data last-write-wins per coordinate, so group order must match the
    # per-file payload's measurement order or a die re-measured intra-file
    # (say 8 -> 2) flips back to its OLD sbin on the merged sheet
    # (2026-12-16 user report)
    per_sbin: dict[object, list] = {}
    for coord, sbins in merged_entries.items():
        for sbin in sbins:
            per_sbin.setdefault(sbin, []).append(coord)
    data = {
        sbin: {
            "x": [c[0] for c in sorted(per_sbin[sbin])],
            "y": [c[1] for c in sorted(per_sbin[sbin])],
        }
        for sbin in group_order
        if sbin in per_sbin
    }

    # Palette / BinPF / DieStatus / Statistic-name union, LATER payload wins conflicts
    palette: dict = {}
    bin_pf: dict = {}
    die_status: dict = {}
    has_die_status = False
    names: dict = {}
    for payload in payloads or []:
        m = payload.get("map") or {}
        palette.update(m.get("Palette") or {})
        bin_pf.update(m.get("BinPF") or {})
        if "DieStatus" in m:
            has_die_status = True
            die_status.update(m.get("DieStatus") or {})
        names.update(
            {
                sbin: stat[0]
                for sbin, stat in (m.get("Statistic") or {}).items()
                if isinstance(stat, tuple) and stat
            }
        )

    total = sum(len(coords) for coords in per_sbin.values())
    statistic = {
        sbin: (
            names.get(sbin, f"Bin {sbin}"),
            len(per_sbin[sbin]),
            100.0 * len(per_sbin[sbin]) / total if total else 0.0,
        )
        for sbin in group_order
        if sbin in per_sbin
    }

    last_map = (payloads[-1].get("map") or {}) if payloads else {}
    merged = dict(last_map)
    merged["Data"] = data
    merged["Statistic"] = statistic
    merged["Palette"] = palette
    merged["BinPF"] = bin_pf
    if has_die_status:
        merged["DieStatus"] = die_status

    valid_bounds = [
        m["Bounds"]
        for m in ((p.get("map") or {}) for p in (payloads or []))
        if isinstance(m.get("Bounds"), (tuple, list))
        and len(m["Bounds"]) == 4
        and all(isinstance(v, int) for v in m["Bounds"])
    ]
    if valid_bounds:
        merged["Bounds"] = (
            max(b[0] for b in valid_bounds),
            min(b[1] for b in valid_bounds),
            max(b[2] for b in valid_bounds),
            min(b[3] for b in valid_bounds),
        )
    return merged, superseded

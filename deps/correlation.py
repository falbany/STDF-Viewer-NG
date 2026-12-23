"""Pure correlation math for the Correlate tab (issue #54 spec): Pearson
r, average-rank Spearman rho, OLS overlay coefficients, and the per-DUT
alignment of two tests' value vectors. numpy only — no Qt here, so tests
run without an application."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class CorrStats:
    """One A×B pair's statistics; coefficients are NaN when undefined
    (n < 2, or zero variance in either vector — a constant/clamped test).
    The stats table renders NaN as an em-dash; the chart drops the fit."""

    n: int
    pearson: float
    spearman: float
    slope: float
    intercept: float


def _average_ranks(x: np.ndarray) -> np.ndarray:
    """Rank 1..n with tie groups sharing their mean rank (numpy-only
    Spearman; scipy is deliberately not a dependency)."""
    order = np.argsort(x, kind="stable")
    sorted_x = x[order]
    ranks = np.empty(x.size, dtype=float)
    i = 0
    while i < x.size:
        j = i
        while j + 1 < x.size and sorted_x[j + 1] == sorted_x[i]:
            j += 1
        ranks[order[i : j + 1]] = (i + j) / 2.0 + 1.0
        i = j + 1
    return ranks


def _pearson(x: np.ndarray, y: np.ndarray) -> float:
    dx = x - x.mean()
    dy = y - y.mean()
    denom = np.sqrt((dx * dx).sum() * (dy * dy).sum())
    return float((dx * dy).sum() / denom) if denom else float("nan")


def correlation_stats(a: np.ndarray, b: np.ndarray) -> CorrStats:
    """Statistics of one A×B pair over already-finite, equal-length value
    vectors (the fetchers filter NaN before this call).

    Both vectors are divided by their shared magnitude first: Pearson,
    Spearman and the OLS slope are scale-invariant, and sentinel-sized
    readings (±1e308-class) would otherwise overflow the squared
    deviations into inf/NaN."""
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    n = int(a.size)
    scale = max(
        float(np.max(np.abs(a))) if n else 0.0,
        float(np.max(np.abs(b))) if n else 0.0,
        1.0,
    )
    a_s = a / scale
    b_s = b / scale
    pearson = _pearson(a_s, b_s)
    spearman = _pearson(_average_ranks(a_s), _average_ranks(b_s))
    dx = a_s - a_s.mean()
    denom = (dx * dx).sum()
    # zero variance in EITHER vector is degenerate (a constant/clamped
    # test): r/rho are undefined and the OLS line would be meaningless
    if n < 2 or denom == 0 or ((b_s - b_s.mean()) ** 2).sum() == 0:
        return CorrStats(
            n=n,
            pearson=pearson,
            spearman=spearman,
            slope=float("nan"),
            intercept=float("nan"),
        )
    slope = float((dx * (b_s - b_s.mean())).sum() / denom)
    # intercept back in the original units (single multiply, no overflow
    # risk beyond what the inputs already carry)
    intercept = float(b.mean() - slope * a.mean())
    return CorrStats(n=n, pearson=pearson, spearman=spearman, slope=slope, intercept=intercept)


def align_on_dut(
    a_duts: np.ndarray, a_vals: np.ndarray, b_duts: np.ndarray, b_vals: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Inner-join two tests' per-DUT vectors on DUT index; returns
    (aVals, bVals, duts) over the intersection in ascending dut order."""
    a_duts = np.asarray(a_duts)
    b_duts = np.asarray(b_duts)
    _, a_idx, b_idx = np.intersect1d(a_duts, b_duts, return_indices=True)
    order = np.argsort(a_duts[a_idx])
    a_idx = a_idx[order]
    return np.asarray(a_vals)[a_idx], np.asarray(b_vals)[b_idx[order]], a_duts[a_idx]

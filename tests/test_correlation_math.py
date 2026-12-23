"""Pure correlation math (issue #54 spec): Pearson r, average-rank
Spearman rho, OLS slope/intercept, DUT-aligned value vectors. numpy only,
no Qt, so these run without an application."""

import numpy as np
import pytest

from deps.correlation import align_on_dut, correlation_stats


def test_perfect_positive():
    s = correlation_stats(np.array([1.0, 2, 3, 4]), np.array([2.0, 4, 6, 8]))
    assert (s.n, s.pearson, s.spearman, s.slope, s.intercept) == (4, 1.0, 1.0, 2.0, 0.0)


def test_perfect_negative():
    s = correlation_stats(np.array([1.0, 2, 3]), np.array([6.0, 4, 2]))
    assert s.pearson == pytest.approx(-1.0)
    assert s.slope == pytest.approx(-2.0)
    assert s.intercept == pytest.approx(8.0)


def test_monotonic_nonlinear_r_below_rho():
    s = correlation_stats(np.array([1.0, 2, 3, 4]), np.array([1.0, 8, 27, 64]))
    assert s.spearman == pytest.approx(1.0)
    assert s.pearson == pytest.approx(0.9513, abs=1e-3)


def test_ties_use_average_ranks():
    s = correlation_stats(np.array([1.0, 1, 2]), np.array([3.0, 4, 5]))
    assert s.spearman == pytest.approx(0.8660, abs=1e-3)


def test_zero_variance_is_degenerate():
    s = correlation_stats(np.array([5.0, 5, 5]), np.array([1.0, 2, 3]))
    assert s.n == 3
    assert all(np.isnan(getattr(s, f)) for f in ("pearson", "spearman", "slope", "intercept"))


def test_single_dut_is_degenerate():
    s = correlation_stats(np.array([1.0]), np.array([2.0]))
    assert s.n == 1
    assert np.isnan(s.pearson) and np.isnan(s.slope)


def test_ols_known_fit():
    s = correlation_stats(np.array([1.0, 2, 3, 4]), np.array([3.0, 5, 7, 9]))
    assert s.slope == pytest.approx(2.0) and s.intercept == pytest.approx(1.0)


def test_align_keeps_ascending_dut_order():
    a, b, d = align_on_dut(
        np.array([3, 1, 2]), np.array([30.0, 10, 20]),
        np.array([2, 5, 1]), np.array([200.0, 500, 100]),
    )
    assert d.tolist() == [1, 2]
    assert a.tolist() == [10.0, 20.0]
    assert b.tolist() == [100.0, 200.0]


def test_align_disjoint_is_empty():
    a, b, d = align_on_dut(np.array([1]), np.array([1.0]), np.array([2]), np.array([2.0]))
    assert d.size == 0 and a.size == 0 and b.size == 0

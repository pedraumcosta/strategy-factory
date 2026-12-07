"""Plan §17 topic 25: dependence-honest t-statistics for an IC series."""

import random

import pytest

from factory.screens import ic_robust


def test_newey_west_matches_the_plain_t_on_independent_draws():
    rng = random.Random(1)
    xs = [rng.gauss(0.02, 0.3) for _ in range(4000)]
    assert ic_robust.newey_west_t(xs, 42) == pytest.approx(
        ic_robust.plain_t(xs), rel=0.15)


def test_overlap_inflates_the_plain_t_and_newey_west_removes_it():
    # a 21-day moving sum of iid shocks: the shape of an h21 IC series
    rng = random.Random(2)
    e = [rng.gauss(0.0, 1.0) for _ in range(6000 + 21)]
    xs = [sum(e[i:i + 21]) / 21 for i in range(6000)]
    naive = abs(ic_robust.plain_t(xs))
    honest = abs(ic_robust.newey_west_t(xs, 42))
    assert honest < 0.4 * naive
    # true mean is zero: the honest statistic must not call it significant
    assert honest < 2.5
    block = ic_robust.nonoverlap_t(xs, 21)
    assert abs(block["median"]) < 2.5 and block["n_per_offset"] == 6000 // 21


def test_a_real_mean_survives_both_honest_estimators():
    rng = random.Random(3)
    e = [rng.gauss(0.0, 1.0) for _ in range(6000 + 21)]
    xs = [0.2 + sum(e[i:i + 21]) / 21 for i in range(6000)]
    assert ic_robust.newey_west_t(xs, 42) > 4
    assert ic_robust.nonoverlap_t(xs, 21)["min"] > 3


def test_month_count_t_and_degenerate_inputs():
    xs = [0.1, 0.3, float("nan"), 0.2, 0.4]
    assert ic_robust.month_count_t(xs, 4) == pytest.approx(ic_robust.plain_t(
        [0.1, 0.3, 0.2, 0.4]))
    assert ic_robust.newey_west_t([0.1], 5) != ic_robust.newey_west_t([0.1], 5)
    assert ic_robust.nonoverlap_t([], 21)["n_per_offset"] == 0

"""Plan §17 topic 27: the name-permutation placebo test."""

import math

import numpy as np
import pandas as pd
import pytest

from factory.screens import placebo


def _panel(seed=0, days=700, names=20):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2021-01-01", periods=days, freq="D")
    cols = [f"N{i}" for i in range(names)]
    rets = pd.DataFrame(rng.normal(0, 0.03, (days, names)), index=idx, columns=cols)
    close = 100 * (1 + rets).cumprod()
    return close, rets, rng


def test_step_t_takes_every_hth_and_handles_the_degenerate_cases():
    xs = [0.1, 9.0, 0.3, 9.0, 0.2, 9.0, 0.4, 9.0]
    assert placebo.step_t(xs, 2) == pytest.approx(placebo.step_t([0.1, 0.3, 0.2, 0.4], 1))
    assert placebo.step_t([1.0] * 10, 1) == math.inf       # the ORACLE at its horizon
    assert math.isnan(placebo.step_t([0.0] * 10, 1))
    assert math.isnan(placebo.step_t([0.1, 0.2], 1))


def test_min_p_is_one_family_level_across_horizons():
    # the candidate is the best at one horizon only: its family p is small
    rows = [[5.0, 0.0, 0.0]] + [[float(i % 3), 1.0, 1.0] for i in range(199)]
    out = placebo.min_p(rows)
    assert out["p_by_horizon"][0] == pytest.approx(1 / 200)
    assert out["family_p"] <= 0.05
    # an unremarkable candidate is not
    rows = [[1.0, 1.0, 1.0]] + [[float(i % 7), float(i % 5), float(i % 3)]
                                for i in range(199)]
    assert placebo.min_p(rows)["family_p"] > 0.05
    # nan never helps the candidate
    rows = [[float("nan")] * 3] + [[0.0, 0.0, 0.0]] * 199
    assert placebo.min_p(rows)["family_p"] == 1.0


def test_a_factor_with_real_information_passes():
    close, rets, rng = _panel(1)
    # the score sees a noisy copy of each name's next-5-day return
    fwd5 = close.shift(-5) / close - 1
    factor = fwd5 + rng.normal(0, 0.15, fwd5.shape)
    out = placebo.placebo_test(factor, close, "2021-01-01", "2022-11-01", seed=3)
    assert out["passed"] and out["family_p"] <= 0.05
    assert out["ic_mean"][5] > 0


def test_persistent_noise_fails():
    close, _, rng = _panel(2)
    e = rng.standard_normal(close.shape)
    x = np.empty_like(e)
    x[0] = e[0] / math.sqrt(1 - 0.98 ** 2)
    for i in range(1, len(e)):
        x[i] = 0.98 * x[i - 1] + e[i]
    factor = pd.DataFrame(x, index=close.index, columns=close.columns)
    out = placebo.placebo_test(factor, close, "2021-01-01", "2022-11-01", seed=4)
    assert not out["passed"]
    assert out["placebo_coverage"] == 1.0

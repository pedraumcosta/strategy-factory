"""The drift control's pieces (Plan §17 topic 33), on synthetic data."""

import numpy as np
import pandas as pd
import pytest

from factory.screens import drift_control as dc
from factory.screens.book import BookSpec, annual_vol

SPEC = BookSpec(vol_target_annual=0.20, ann_factor=256, idm=2.5,
                vol_floor_annual=0.005)


def _returns(n=600, names=("A", "B"), seed=33):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2000-01-03", periods=n)
    return pd.DataFrame(rng.normal(0, 0.01, (n, len(names))), index=idx,
                        columns=list(names))


def test_long_only_is_plus_ten_exactly_on_the_candidates_cells():
    fc = _returns(50) * 500
    fc.iloc[:7, 0] = np.nan
    fc.iloc[20:25, 1] = np.nan
    lo = dc.long_only_panel(fc)
    assert lo.isna().equals(fc.isna())
    assert (lo.to_numpy()[~fc.isna().to_numpy()] == 10.0).all()


def test_expanding_vol_is_causal():
    r = _returns()
    base = dc.expanding_vol(r, SPEC)
    bumped = r.copy()
    bumped.iloc[400:] *= 5.0
    again = dc.expanding_vol(bumped, SPEC)
    pd.testing.assert_frame_equal(base.iloc[:400], again.iloc[:400])
    assert not base.iloc[400:].equals(again.iloc[400:])


def test_expanding_vol_falls_back_to_the_registered_estimate_when_short():
    r = _returns()
    r.iloc[:100, 1] = np.nan                      # B starts 100 days late
    got, fast = dc.expanding_vol(r, SPEC), annual_vol(r, SPEC)
    pd.testing.assert_series_equal(got["A"].iloc[:249], fast["A"].iloc[:249])
    assert got["A"].iloc[249] != fast["A"].iloc[249]
    pd.testing.assert_series_equal(got["B"].iloc[:349], fast["B"].iloc[:349])
    slow = r["A"].expanding(min_periods=250).std() * 256 ** 0.5
    assert got["A"].iloc[-1] == pytest.approx(slow.iloc[-1])


def test_the_floor_applies_to_the_expanding_estimate():
    r = _returns() * 1e-6
    assert (dc.expanding_vol(r, SPEC).dropna() >= SPEC.vol_floor_annual).all().all()


def test_beta_and_residual():
    r = _returns()
    x, noise = r["A"], r["B"]
    assert dc.beta(x, x) == pytest.approx(1.0)
    assert dc.residual(x, x, dc.beta(x, x)).abs().max() == pytest.approx(0.0)
    y = 0.7 * x + noise + 0.001                   # the mean stays in the residual
    b = dc.beta(y, x)
    assert b == pytest.approx(0.7, abs=0.1)
    assert dc.residual(y, x, b).mean() == pytest.approx(
        y.mean() - b * x.mean())

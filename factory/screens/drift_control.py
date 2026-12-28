"""The drift control (Plan §17 topic 33): pieces that separate a book's
signal from being long what rose, and from the timing of its volatility
scaling. Nothing here judges a candidate."""

from __future__ import annotations

import math

from factory.screens.book import FORECAST_AVG, BookSpec, annual_vol

SLOW_MIN_OBS = 250


def long_only_panel(forecast):
    """+10 on every cell where the candidate has a forecast, NaN elsewhere,
    so the control is scored on exactly the candidate's cells."""
    return forecast.where(forecast.isna(), FORECAST_AVG)


def expanding_vol(returns, spec: BookSpec):
    """Annualized expanding-window standard deviation of daily returns
    through the day itself; the registered estimate until an instrument has
    SLOW_MIN_OBS observations; the spec's floor throughout. Causal."""
    slow = returns.expanding(min_periods=SLOW_MIN_OBS).std() \
        * math.sqrt(spec.ann_factor)
    fast = annual_vol(returns, spec)
    return slow.where(slow.notna(), fast).clip(lower=spec.vol_floor_annual)


def beta(y, x) -> float:
    """Least-squares slope of y on x (with an intercept), common days only."""
    import pandas as pd

    d = pd.concat([y, x], axis=1).dropna()
    yy, xx = d.iloc[:, 0], d.iloc[:, 1]
    return float(((xx - xx.mean()) * (yy - yy.mean())).sum()
                 / ((xx - xx.mean()) ** 2).sum())


def residual(y, x, b: float):
    """y - b·x: what is left of y after its exposure to x, mean included."""
    return y - b * x

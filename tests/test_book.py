"""Plan §17 topic 18 — the Carver book simulator, proven on synthetic panels."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from factory.screens.book import (MULTIPLIER_CAP, BookSpec, book_stats,
                                  combined_forecast,
                                  diversification_multiplier, simulate)
from factory.screens.feasibility import feasibility, feasibility_from_returns


def _returns(n_days=1500, n_names=10, seed=5, sigma=0.03):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2021-01-01", periods=n_days, freq="D")
    return pd.DataFrame(rng.normal(0, sigma, (n_days, n_names)), index=idx,
                        columns=[f"N{i}" for i in range(n_names)])


def _const(returns, value):
    return pd.DataFrame(value, index=returns.index, columns=returns.columns)


def test_zero_forecast_holds_nothing():
    r = _returns()
    out = simulate(_const(r, 0.0), r, BookSpec(buffer=0.0))
    assert out["held"].abs().to_numpy().max() == 0.0
    assert out["daily"]["net"].abs().max() == 0.0


def test_average_forecast_realizes_the_vol_target_on_independent_names():
    r = _returns(n_days=3000, n_names=10)
    idm = math.sqrt(10)          # independent names: 1/sqrt(sum w^2)
    spec = BookSpec(vol_target_annual=0.20, idm=idm, buffer=0.0,
                    cost_per_side=0.0)
    out = simulate(_const(r, 10.0), r, spec)
    vol = book_stats(out["daily"]["net"].iloc[100:], spec.ann_factor)["vol_ann"]
    assert 0.17 < vol < 0.23


def test_band_lowers_turnover_and_costs_scale_with_the_rate():
    r = _returns()
    fc = _const(r, 10.0)
    no_band = simulate(fc, r, BookSpec(buffer=0.0))["daily"]
    band = simulate(fc, r, BookSpec(buffer=0.10))["daily"]
    assert band["turnover"].iloc[50:].sum() < 0.5 * no_band["turnover"].iloc[50:].sum()
    cheap = simulate(fc, r, BookSpec(cost_per_side=0.001))["daily"]["cost"].sum()
    dear = simulate(fc, r, BookSpec(cost_per_side=0.002))["daily"]["cost"].sum()
    assert math.isclose(dear, 2 * cheap, rel_tol=1e-9)
    assert cheap > 0


def test_held_weight_stays_inside_the_band():
    r = _returns()
    spec = BookSpec(buffer=0.10, vol_floor_annual=0.0)
    out = simulate(_const(r, 10.0), r, spec)
    from factory.screens.book import target_weights
    target, avg = target_weights(_const(r, 10.0), r, spec)
    gap = (out["held"] - target).abs().iloc[50:]
    assert (gap <= avg.iloc[50:] * spec.buffer + 1e-12).all().all()


def test_oracle_earns_and_noise_does_not():
    r = _returns(seed=9)
    spec = BookSpec(cost_per_side=0.0)
    oracle = 20.0 * np.sign(r.shift(-1))
    rng = np.random.default_rng(1)
    noise = pd.DataFrame(rng.normal(0, 10, r.shape), index=r.index,
                         columns=r.columns)
    t_oracle = book_stats(simulate(oracle, r, spec)["daily"]["net"], 365)["t"]
    t_noise = book_stats(simulate(noise, r, spec)["daily"]["net"], 365)["t"]
    assert t_oracle > 10
    assert abs(t_noise) < 2.5


def test_book_is_causal_under_future_perturbation():
    r = _returns(seed=11)
    fc = (r.rolling(20).mean() / r.rolling(20).std() * 10).clip(-20, 20)
    cut = 900
    tampered = r.copy()
    tampered.iloc[cut:] *= -2.0
    fc_t = (tampered.rolling(20).mean() / tampered.rolling(20).std() * 10).clip(-20, 20)
    base = simulate(fc, r, BookSpec())
    tamp = simulate(fc_t, tampered, BookSpec())
    pd.testing.assert_frame_equal(base["held"].iloc[:cut], tamp["held"].iloc[:cut])
    pd.testing.assert_frame_equal(base["daily"].iloc[:cut], tamp["daily"].iloc[:cut])


def test_long_only_never_shorts_and_caps_hold():
    r = _returns()
    raw = {"a": _const(r, 1.0), "b": _const(r, -5.0)}
    spec = BookSpec(fdm=1.5)
    both = combined_forecast(raw, {"a": 30.0, "b": 1.0}, {"a": 0.5, "b": 0.5}, spec)
    # a: 30 capped to 20; b: -5 -> (10 - 2.5) * 1.5 = 11.25
    assert math.isclose(float(both.iloc[0, 0]), 11.25)
    huge = combined_forecast({"a": _const(r, 9.0)}, {"a": 10.0}, {"a": 1.0},
                             BookSpec(fdm=2.5))
    assert float(huge.to_numpy().max()) == 20.0
    short = combined_forecast({"a": _const(r, -3.0)}, {"a": 1.0}, {"a": 1.0},
                              BookSpec(long_only=True))
    assert float(short.to_numpy().max()) == 0.0
    out = simulate(short, r, BookSpec(long_only=True))
    assert out["held"].to_numpy().min() >= 0.0


def test_multiplier_is_one_on_clones_and_capped():
    clones = np.ones((4, 4))
    assert math.isclose(diversification_multiplier([0.25] * 4, clones), 1.0)
    indep = np.eye(4)
    assert math.isclose(diversification_multiplier([0.25] * 4, indep), 2.0)
    assert diversification_multiplier([0.01] * 100, np.eye(100)) == MULTIPLIER_CAP
    negative = np.array([[1.0, -0.9], [-0.9, 1.0]])   # floored at zero
    assert math.isclose(diversification_multiplier([0.5, 0.5], negative),
                        math.sqrt(2))


def test_feasibility_from_returns_matches_the_close_entry_point():
    r = _returns(n_days=600)
    close = 100 * (1 + r).cumprod()
    assert feasibility(close) == feasibility_from_returns(close.pct_change())


# --- the oracle: pysystemtrade's own numbers, recorded as a fixture ---------
# Produced outside this repo (Projects/pst-oracle/run_oracle.py, the clone at
# bbf5cf8, pandas 2.3.3): EWMAC 16/64, scalar 3.75, 16% vol target, 256-day
# year, vol span 35, no vol floor, FDM = IDM = 1, three USD futures.

ORACLE = "fixtures/pst_oracle_ewmac.csv"
COMPARE_FROM = "2018-01-01"      # two years of warm-up for the 2016 start


def _oracle(instrument):
    from pathlib import Path
    df = pd.read_csv(Path(__file__).resolve().parent.parent / ORACLE,
                     index_col=0, parse_dates=True)
    # holiday rows stay, empty, as the oracle keeps them: its business-day
    # index drops the price change on a holiday AND on the day after from
    # the vol estimate. Dropping the rows instead moves the forecast by up
    # to 3.7 units — measured; the convention is the oracle's, kept here
    # only so the arithmetic is compared like for like.
    return df[df["instrument"] == instrument]


def _oracle_book(instrument, oracle_sigma=False):
    o = _oracle(instrument)
    adj = o["adj_price"]
    price_vol = adj.diff().ewm(span=35, min_periods=10).std()
    raw = ((adj.ewm(span=16, min_periods=1).mean()
            - adj.ewm(span=64, min_periods=1).mean()) / price_vol.ffill())
    returns = (adj.diff() / o["price"].shift(1)).to_frame(instrument)
    spec = BookSpec(vol_target_annual=0.16, ann_factor=256, vol_span=35,
                    vol_floor_annual=0.0, buffer=0.0, cost_per_side=0.0)
    forecast = combined_forecast({"ewmac": raw.to_frame(instrument)},
                                 {"ewmac": 3.75}, {"ewmac": 1.0}, spec)
    sigma = (o["pct_vol"] * 16.0).to_frame(instrument) if oracle_sigma else None
    held = simulate(forecast, returns, spec, sigma)["held"][instrument]
    return o.loc[COMPARE_FROM:], forecast[instrument].loc[COMPARE_FROM:], \
        held.loc[COMPARE_FROM:]


def test_forecast_matches_pysystemtrade():
    for code in ("US10", "CORN", "GOLD"):
        o, forecast, _ = _oracle_book(code)
        err = (forecast - o["forecast"]).abs().max()
        assert err < 1e-4, (code, err)          # forecast units, cap is 20


def test_position_chain_matches_pysystemtrade_given_its_vol():
    """Forecast -> position, with the oracle's own vol: the chain itself."""
    for code in ("US10", "CORN", "GOLD"):
        o, _, held = _oracle_book(code, oracle_sigma=True)
        err = (held - o["weight"]).abs().max()
        assert err < 1e-4, (code, err)          # fraction of capital


def test_position_with_the_registered_vol_tracks_pysystemtrade():
    """The registered sigma is the EWMA std of percent returns; the oracle
    divides a price-change vol by today's price. Two estimators of one
    quantity, so the tolerance is stated, not zero (measured: median
    0.7-2.9%, 99th percentile 3-13%, worst on CORN)."""
    for code in ("US10", "CORN", "GOLD"):
        o, _, held = _oracle_book(code)
        big = o["weight"].abs() > 0.05
        rel = ((held - o["weight"]).abs() / o["weight"].abs())[big]
        assert rel.median() < 0.05, (code, rel.median())
        assert rel.quantile(0.99) < 0.20, (code, rel.quantile(0.99))
        assert np.corrcoef(held, o["weight"])[0, 1] > 0.999


# --- Plan §17 topic 20: fill delay and holding cost --------------------------

def test_fill_delay_equals_shifting_the_target_and_stays_causal():
    from factory.screens.book import target_weights
    r = _returns(seed=13)
    fc = (r.rolling(20).mean() / r.rolling(20).std() * 10).clip(-20, 20)
    spec = BookSpec(buffer=0.0, cost_per_side=0.0)
    held = simulate(fc, r, spec, fill_delay=1)["held"]
    target, _ = target_weights(fc, r, spec)
    pd.testing.assert_frame_equal(held.iloc[1:], target.shift(1).fillna(0.0).iloc[1:])
    cut = 900
    tampered = r.copy()
    tampered.iloc[cut:] *= -2.0
    fc_t = (tampered.rolling(20).mean() / tampered.rolling(20).std() * 10).clip(-20, 20)
    a = simulate(fc, r, BookSpec(), fill_delay=1)
    b = simulate(fc_t, tampered, BookSpec(), fill_delay=1)
    pd.testing.assert_frame_equal(a["held"].iloc[:cut], b["held"].iloc[:cut])


def test_delay_costs_the_oracle_its_edge():
    r = _returns(seed=9)
    spec = BookSpec(cost_per_side=0.0)
    oracle = 20.0 * np.sign(r.shift(-1))
    late = book_stats(simulate(oracle, r, spec, fill_delay=1)["daily"]["net"], 365)["t"]
    right = book_stats(simulate(20.0 * np.sign(r.shift(-2)), r, spec,
                                fill_delay=1)["daily"]["net"], 365)["t"]
    assert abs(late) < 3 and right > 10


def test_holding_cost_is_charged_on_held_notional():
    r = _returns()
    fc = _const(r, 10.0)
    spec = BookSpec(buffer=0.0, cost_per_side=0.0)
    free = simulate(fc, r, spec)["daily"]
    rate = _const(r, 0.0001)
    charged = simulate(fc, r, spec, holding_cost=rate)["daily"]
    assert free["cost"].abs().max() == 0.0
    expected = (charged["exposure"] * 0.0001).shift(1).fillna(0.0)
    pd.testing.assert_series_equal(charged["cost"], expected, check_names=False)


def test_net_screen_passes_a_real_edge_and_calibrates():
    from factory.screens.ts_screen import run_net_book_screen
    rng = np.random.default_rng(3)
    idx = pd.bdate_range("2010-01-01", periods=2000)
    signal = pd.DataFrame(rng.normal(0, 1, (2000, 8)), index=idx,
                          columns=[f"N{i}" for i in range(8)])
    r = 0.01 * (0.15 * signal.shift(2) + rng.normal(0, 1, (2000, 8)))
    folds = [("1", "2010-06-01", "2013-12-31"), ("2", "2014-01-01", "2017-08-30")]
    spec = BookSpec(ann_factor=256, cost_per_side=0.0001)
    good = run_net_book_screen("edge", (signal * 10).clip(-20, 20), r, spec, folds)
    assert good["calibration_valid"] and good["passed"]
    flat = run_net_book_screen("none", _const(r, 0.0), r, spec, folds)
    assert not flat["passed"]
    dear = BookSpec(ann_factor=256, cost_per_side=0.01)
    assert not run_net_book_screen("edge", (signal * 10).clip(-20, 20), r, dear,
                                   folds)["passed"]

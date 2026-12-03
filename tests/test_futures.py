"""Plan §17 topic 19 — the shipped-futures loader, vetting and rules, proven
on synthetic CSVs. No real instrument is read here."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from factory import futures
from factory.screens.book import BookSpec, simulate
from factory.screens.ts_screen import book_returns


def _write(root, code, adj, price=None, carry=None, price_contract=20200300,
           carry_contract=20200600):
    for sub in ("adjusted_prices_csv", "multiple_prices_csv", "csvconfig"):
        (root / sub).mkdir(exist_ok=True)
    idx = adj.index + pd.Timedelta(hours=23)
    pd.DataFrame({"price": adj.values}, index=idx).rename_axis("DATETIME") \
        .to_csv(root / "adjusted_prices_csv" / f"{code}.csv")
    price = adj if price is None else price
    carry = price if carry is None else carry
    pd.DataFrame({"CARRY": carry.values, "CARRY_CONTRACT": carry_contract,
                  "PRICE": price.values, "PRICE_CONTRACT": price_contract,
                  "FORWARD": carry.values, "FORWARD_CONTRACT": carry_contract},
                 index=idx).rename_axis("DATETIME") \
        .to_csv(root / "multiple_prices_csv" / f"{code}.csv")


def _walk(start, end, seed, sigma=0.5, level=1000.0):
    idx = pd.bdate_range(start, end)
    rng = np.random.default_rng(seed)
    return pd.Series(level + np.cumsum(rng.normal(0, sigma, len(idx))), index=idx)


def test_return_is_change_over_previous_valid_price_and_skips_a_gap(tmp_path):
    idx = pd.bdate_range("2010-01-04", periods=5)
    adj = pd.Series([-5.0, -4.0, np.nan, -2.0, -1.0], index=idx).dropna()
    price = pd.Series([100.0, 110.0, 120.0, 125.0], index=adj.index)
    _write(tmp_path, "A", adj, price=price)
    df = futures.load_instrument(tmp_path, "A")
    assert df["ret"].iloc[1] == pytest.approx(1.0 / 100.0)
    assert df["ret"].iloc[2] == pytest.approx(2.0 / 110.0)   # across the gap
    wide = futures.panel({"A": df}, "ret", fill=0.0)
    assert wide.loc[idx[2], "A"] == 0.0                      # convention (a)


def test_extreme_return_is_masked(tmp_path):
    adj = _walk("2010-01-04", "2010-03-31", 1)
    adj.iloc[20:] += 900.0                       # a 90 % one-day move
    _write(tmp_path, "A", adj)
    df = futures.load_instrument(tmp_path, "A")
    assert np.isnan(df["ret"].iloc[20])
    assert df["ret"].abs().max() < futures.MAX_ABS_RETURN


def test_hard_stop_keeps_the_holdout_unread(tmp_path):
    _write(tmp_path, "A", _walk("2015-01-01", "2022-12-30", 2))
    df = futures.load_instrument(tmp_path, "A")
    assert df.index.max() <= pd.Timestamp(futures.HARD_STOP)


def test_vetting_drops_short_histories_and_duplicates(tmp_path):
    long = _walk("2000-01-03", "2019-12-31", 3)
    other = _walk("2000-01-03", "2019-12-31", 4)
    clone = long.loc["2004-01-01":] * 1.0        # same market, shorter history
    short = _walk("2015-01-01", "2019-12-31", 5)
    for code, s in (("LONG", long), ("OTHER", other), ("CLONE", clone),
                    ("SHORT", short)):
        _write(tmp_path, code, s)
    out = futures.load(tmp_path)
    assert sorted(out["frames"]) == ["LONG", "OTHER"]
    assert out["dropped"]["SHORT"].startswith("history")
    assert out["dropped"]["CLONE"].startswith("duplicate of LONG")
    assert out["descriptor"].panels["adj"].level_safe is False
    assert out["descriptor"].ann_factor == 256


def test_ewmac_is_invariant_to_a_price_shift(tmp_path):
    adj = _walk("2010-01-04", "2012-12-31", 6)
    _write(tmp_path, "A", adj)
    _write(tmp_path, "B", adj - 5000.0, price=adj)     # negative levels
    a = futures.load_instrument(tmp_path, "A")
    b = futures.load_instrument(tmp_path, "B")
    for trial in ("ewmac_16_64", "ewmac_set"):
        pd.testing.assert_series_equal(futures.TRIALS[trial](a),
                                       futures.TRIALS[trial](b),
                                       check_names=False, rtol=1e-9)
    assert futures.ewmac_set(a).abs().max() <= futures.FORECAST_CAP


def test_carry_sign(tmp_path):
    adj = _walk("2010-01-04", "2011-12-30", 7)
    # the carry contract is NEARER and dearer: backwardation, positive carry
    _write(tmp_path, "BACK", adj, carry=adj + 5.0, price_contract=20200600,
           carry_contract=20200300)
    # the carry contract is FURTHER and dearer: contango, negative carry
    _write(tmp_path, "CONT", adj, carry=adj + 5.0, price_contract=20200300,
           carry_contract=20200600)
    back = futures.carry(futures.load_instrument(tmp_path, "BACK")).dropna()
    cont = futures.carry(futures.load_instrument(tmp_path, "CONT")).dropna()
    assert (back > 0).all() and (cont < 0).all()
    pd.testing.assert_series_equal(back, -cont)


def test_book_returns_on_a_returns_panel_equals_the_close_path():
    rng = np.random.default_rng(8)
    idx = pd.date_range("2021-01-01", periods=400, freq="D")
    close = pd.DataFrame(100 * np.exp(np.cumsum(rng.normal(0, 0.03, (400, 6)), axis=0)),
                         index=idx, columns=list("ABCDEF"))
    fc = close.pct_change(20)
    pd.testing.assert_series_equal(book_returns(fc, close),
                                   book_returns(fc, None, close.pct_change()))


def test_per_instrument_cost_panel_reproduces_the_single_rate():
    rng = np.random.default_rng(9)
    idx = pd.date_range("2021-01-01", periods=500, freq="D")
    r = pd.DataFrame(rng.normal(0, 0.02, (500, 5)), index=idx, columns=list("ABCDE"))
    fc = pd.DataFrame(10.0, index=idx, columns=r.columns)
    spec = BookSpec(cost_per_side=0.002)
    flat = simulate(fc, r, spec)["daily"]
    panel = simulate(fc, r, spec, cost_per_side=pd.DataFrame(
        0.002, index=idx, columns=r.columns))["daily"]
    pd.testing.assert_frame_equal(flat, panel)
    dear = simulate(fc, r, spec, cost_per_side=pd.DataFrame(
        {c: 0.002 * (i + 1) for i, c in enumerate(r.columns)}, index=idx))["daily"]
    assert dear["cost"].sum() > flat["cost"].sum()


# --- Plan §17 topic 20: the cost discipline ----------------------------------

def _frames(tmp_path, n=3):
    for i in range(n):
        _write(tmp_path, f"I{i}", _walk("1999-01-01", "2012-12-31", 20 + i))
    return {f"I{i}": futures.load_instrument(tmp_path, f"I{i}") for i in range(n)}


def test_cost_filter_keeps_cheap_drops_dear_and_unknown(tmp_path):
    frames = _frames(tmp_path)
    kept, dropped = futures.cost_filter(
        frames, {"I0": 0.002, "I1": 0.03, "I2": float("nan")})
    assert list(kept) == ["I0"] and set(dropped) == {"I1", "I2"}


def test_sr_cost_is_cost_over_annual_vol(tmp_path):
    frames = _frames(tmp_path, 1)
    costs = futures.panel(frames, {"I0": frames["I0"]["price"] * 0 + 0.0002},
                          carry_forward=True)
    got = futures.sr_cost_per_trade(frames, costs)["I0"]
    sigma = frames["I0"]["ret"].loc[futures.IS_START:].std() * 16
    assert got == pytest.approx(0.0002 / sigma, rel=0.25)


def test_turnover_falls_with_speed_and_the_limit_drops_fast_rules(tmp_path):
    frames = _frames(tmp_path)
    t = futures.forecast_turnover(frames)
    speeds = [t[f"ewmac_{f}_{s}"] for f, s in futures.EWMAC_SCALARS]
    assert speeds == sorted(speeds, reverse=True)
    allowed = futures.allowed_variations({"cheap": 1e-5, "dear": 0.009}, t)
    assert allowed["cheap"] == futures.VARIATIONS[:-1]   # no carry in this fixture
    assert "ewmac_2_8" not in allowed["dear"]
    assert set(allowed["dear"]) < set(allowed["cheap"])


def test_net_forecast_follows_the_allowed_rules(tmp_path):
    df = _frames(tmp_path, 1)["I0"]
    assert futures.net_forecast(df, "ewmac_16_64", ["carry"]) is None
    assert futures.net_forecast(df, "carry", ["ewmac_16_64"]) is None
    only = futures.net_forecast(df, "ewmac_set", ["ewmac_16_64"])
    pd.testing.assert_series_equal(only, futures.ewmac(df, 16, 64))
    pd.testing.assert_series_equal(
        futures.net_forecast(df, "trend_carry", ["ewmac_16_64"]), only)
    full = futures.net_forecast(df, "ewmac_set", futures.VARIATIONS)
    pd.testing.assert_series_equal(full, futures.ewmac_set(df), rtol=1e-3)
    assert futures.trend_fdm(1) == 1.0
    assert futures.trend_fdm(6) == pytest.approx(futures.FDM_EWMAC_SET, abs=1e-3)


def test_smoothed_carry_moves_less_than_raw(tmp_path):
    adj = _walk("1999-01-01", "2012-12-31", 31)
    rng = np.random.default_rng(4)
    carry_px = adj - 2.0 + pd.Series(rng.normal(0, 0.3, len(adj)), index=adj.index)
    _write(tmp_path, "C", adj, carry=carry_px)
    df = futures.load_instrument(tmp_path, "C")
    raw, smooth = futures.carry(df), futures.carry_smooth(df)
    assert smooth.diff().abs().mean() < 0.3 * raw.diff().abs().mean()


def test_holding_cost_is_two_sides_per_roll(tmp_path):
    frames = _frames(tmp_path, 1)
    costs = futures.panel(frames, {"I0": frames["I0"]["price"] * 0 + 0.001},
                          carry_forward=True)
    hold = futures.holding_cost_panel(costs, {"I0": 4})
    assert hold["I0"].dropna().iloc[-1] == pytest.approx(0.001 * 2 * 4 / 256)


# --- Plan §17 topic 22: the frozen universe and the holdout gate -------------

def test_load_frozen_matches_the_vetted_frames_and_stops_at_the_hard_stop(tmp_path):
    _write(tmp_path, "A", _walk("1999-01-01", "2022-12-30", 41))
    frames = futures.load_frozen(tmp_path, ["A"])
    assert frames["A"].index[-1] <= pd.Timestamp(futures.HARD_STOP)
    pd.testing.assert_frame_equal(frames["A"], futures.load_instrument(tmp_path, "A"))
    with pytest.raises(ValueError):
        futures.load_frozen(tmp_path, ["MISSING"])


def test_futures_holdout_cannot_be_spent_unsigned(tmp_path):
    import json
    from factory.ledgers import holdout
    from factory.orchestrator.approvals import ApprovalError
    ledger = tmp_path / "holdout_futures.json"
    ledger.write_text(json.dumps({"windows": [
        {"range": "20200101-20240328", "status": "clean"}]}))
    run = tmp_path / "run"
    (run / "approvals").mkdir(parents=True)
    with pytest.raises(ApprovalError):
        holdout.spend(ledger, "20200101-20240328", run)
    assert holdout.is_clean(ledger, "20200101-20240328")

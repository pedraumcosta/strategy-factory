"""G-passive (§22/§23) + tear sheet from a synthetic export zip.

The fixture is built to make the §23 verdicts checkable by hand:
- 91 days (Jan–Mar 2024), equity compounding ~+0.2%/day with a small
  alternating wiggle (so variance is nonzero);
- the book holds 90% stake currency → realized exposure 0.10;
- the universe does +1%/day in January, −1%/day in February, +0.1%/day
  in March, written as a CUMULATIVE rel_mean like freqtrade does.
"""

import io
import json
import zipfile

import pytest

from factory.validation import gpassive


def make_export(tmp_path, strategy="X", with_bench=True):
    import pandas as pd

    days = 91
    dates = pd.date_range("2024-01-01", periods=days, freq="D", tz="UTC")
    equity, eq = [], 1000.0
    for i in range(days):
        equity.append(eq)
        eq *= 1.002 + (0.001 if i % 2 else -0.001)
    rows = []
    for d, e in zip(dates, equity):
        rows.append({"date": d, "currency": "USDT", "total_quote": e * 0.9})
        rows.append({"date": d, "currency": "BTC", "total_quote": e * 0.1})
    wallet = pd.DataFrame(rows)

    cum, acc = [], 1.0
    for d in dates:
        acc *= 1 + (0.01 if d.month == 1 else -0.01 if d.month == 2 else 0.001)
        cum.append(acc - 1)
    mc = pd.DataFrame({"date": dates, "rel_mean": cum})

    zp = tmp_path / "backtest-result-testtag.zip"
    with zipfile.ZipFile(zp, "w") as z:
        frames = [(f"backtest-result-testtag_{strategy}_wallet.feather", wallet)]
        if with_bench:
            frames.append(("backtest-result-testtag_market_change.feather", mc))
        for name, df in frames:
            buf = io.BytesIO()
            df.to_feather(buf)
            z.writestr(name, buf.getvalue())
        z.writestr("backtest-result-testtag_config.json",
                   json.dumps({"stake_currency": "USDT"}))
    return zp


def test_judge_the_section_23_form(tmp_path):
    c = gpassive.curves_from_export(make_export(tmp_path), "X")
    tear, gp = gpassive.judge(c)

    # exposure: 10% of equity is not in the stake currency, every day
    assert gp["exposure_mean"] == pytest.approx(0.10, abs=1e-6)
    # scaling shrinks a positive benchmark toward cash
    assert 0 < gp["universe_scaled_total"] < gp["universe_total"]
    # steady +0.2%/day beats a whipsawing universe on Sharpe
    assert gp["pass_sharpe"] and gp["sharpe_strategy"] > gp["sharpe_universe"]
    assert gp["pass_scaled_return"]
    # direction split: Jan (+36%) is unbeatable, Feb (−25%) and Mar (+3%) are not
    assert gp["up_months_beaten"] == "1/2"
    assert gp["down_months_beaten"] == "1/1"
    assert gp["months_beaten"] == "2/3"

    assert tear["months"] == 3 and tear["positive_months"] == 3
    assert tear["mtm_total_return"] == pytest.approx(
        gp["strategy_total"], abs=1e-12)
    assert tear["mtm_max_drawdown"] <= 0
    assert len(tear["monthly"]) == 3 and "universe" in tear["monthly"][0]


def test_missing_benchmark_degrades_not_crashes(tmp_path):
    c = gpassive.curves_from_export(make_export(tmp_path, with_bench=False), "X")
    assert c.bench is None
    tear, gp = gpassive.judge(c)
    assert "error" in gp
    assert "mtm_total_return" in tear  # tear sheet still computed


def test_missing_wallet_is_a_loud_error(tmp_path):
    zp = tmp_path / "backtest-result-empty.zip"
    with zipfile.ZipFile(zp, "w") as z:
        z.writestr("backtest-result-empty.json", "{}")
    with pytest.raises(ValueError, match="wallet.feather"):
        gpassive.curves_from_export(zp, "X")


def test_render_png_writes_a_figure_or_declines(tmp_path):
    c = gpassive.curves_from_export(make_export(tmp_path), "X")
    out = tmp_path / "tearsheet.png"
    ok = gpassive.render_png(c, "X", out)
    assert ok == out.exists()  # matplotlib present -> file; absent -> False


# --- Plan §17 topic 24: the weekly-block Sharpe, reported and not judged ---

def _curves(rets, bench):
    import pandas as pd

    idx = pd.date_range("2021-01-01", periods=len(rets), freq="D")
    r = pd.Series(rets, index=idx)
    return gpassive.Curves(equity=(1 + r).cumprod(), rets=r,
                           bench=pd.Series(bench, index=idx),
                           exposure=pd.Series(1.0, index=idx))


def _ar1(rng, n, rho, mu=0.0005, sd=0.01):
    out, e = [], 0.0
    for _ in range(n):
        e = rho * e + rng.gauss(0, sd)
        out.append(mu + e)
    return out


def test_block_sharpe_agrees_with_daily_on_iid_returns():
    import random
    from factory.validation import dsr

    rng = random.Random(11)
    rets = [rng.gauss(0.001, 0.01) for _ in range(7 * 520)]
    daily = dsr.sharpe(rets, 365)
    weekly = gpassive.block_sharpe(rets)
    # 520 blocks: the two estimates differ only by sampling error
    assert weekly == pytest.approx(daily, abs=0.35)


def test_block_sharpe_is_lower_under_positive_autocorrelation():
    import random
    from factory.validation import dsr

    rng = random.Random(12)
    rets = _ar1(rng, 7 * 520, rho=0.5, mu=0.001)
    assert gpassive.block_sharpe(rets) < 0.75 * dsr.sharpe(rets, 365)


def test_block_sharpe_drops_the_partial_block_and_refuses_short_series():
    import random

    rng = random.Random(13)
    rets = [rng.gauss(0.001, 0.01) for _ in range(7 * 30)]
    assert gpassive.block_sharpe(rets + [0.5, 0.5, 0.5]) == \
        pytest.approx(gpassive.block_sharpe(rets))
    assert gpassive.block_sharpe(rets[:7 * 26 - 1]) is None
    assert gpassive.block_sharpe(rets[:7 * 26]) is not None
    assert gpassive.block_sharpe([0.001] * 400) is None  # zero variance


def test_judge_reports_null_weekly_fields_on_a_short_export(tmp_path):
    c = gpassive.curves_from_export(make_export(tmp_path), "X")
    _, gp = gpassive.judge(c)
    assert gp["sharpe_strategy_weekly"] is None
    assert gp["sharpe_universe_weekly"] is None
    assert gp["sharpe_horizons_disagree"] is None
    assert "fewer than 26" in gp["sharpe_weekly_note"]


def test_weekly_fields_never_move_pass_sharpe_and_flag_a_disagreement():
    import random

    rng = random.Random(14)
    n = 7 * 1500
    strat = [rng.gauss(0.0012, 0.01) for _ in range(n)]
    # stationary sd 0.01, daily Sharpe ~0.20; rho 0.8 cuts it ~2.5x on blocks
    bench = _ar1(rng, n, rho=0.8, mu=0.002, sd=0.006)
    _, gp = gpassive.judge(_curves(strat, bench))
    # the benchmark leads on daily returns and trails on weekly blocks
    assert gp["sharpe_universe"] > gp["sharpe_strategy"]
    assert gp["sharpe_universe_weekly"] < gp["sharpe_strategy_weekly"]
    assert gp["sharpe_horizons_disagree"] is True
    # the verdict is the daily comparison, exactly as before topic 24
    assert gp["pass_sharpe"] is False
    assert gp["sharpe_weekly_note"] is None


def test_dossier_line_states_the_weekly_pair_or_why_it_is_missing():
    from factory.stages.validate import _weekly_sharpe_line

    short = _weekly_sharpe_line({"sharpe_strategy_weekly": None,
                                 "sharpe_weekly_note": "fewer than 26 blocks"})
    assert "not judged" in short and "fewer than 26" in short
    agree = _weekly_sharpe_line({"sharpe_strategy_weekly": 0.85,
                                 "sharpe_universe_weekly": 1.15,
                                 "sharpe_horizons_disagree": False})
    assert "0.85" in agree and "1.15" in agree and "disagree" not in agree
    split = _weekly_sharpe_line({"sharpe_strategy_weekly": 1.2,
                                 "sharpe_universe_weekly": 1.1,
                                 "sharpe_horizons_disagree": True})
    assert "disagree" in split


# --- Plan §17 topic 32: the weekly-block Sharpe at every anchor ---

def test_the_first_anchor_is_block_sharpe_and_iid_gives_a_narrow_band():
    import random

    rng = random.Random(32)
    rets = [rng.gauss(0.001, 0.01) for _ in range(7 * 1500)]
    anchors = gpassive.block_sharpe_anchors(rets)
    assert len(anchors) == 7
    assert anchors[0] == pytest.approx(gpassive.block_sharpe(rets))
    band = gpassive.block_sharpe_band(rets)
    assert band["min"] <= band["median"] <= band["max"]
    assert band["max"] - band["min"] < 0.25   # 1,500 blocks: sampling error only


def test_no_band_when_the_last_anchor_is_one_block_short():
    rets = [0.001 * ((i % 5) - 2) for i in range(7 * 26)]
    assert gpassive.block_sharpe(rets) is not None      # 26 blocks at anchor 0
    assert gpassive.block_sharpe_anchors(rets) is None  # 25 from anchor 1 on
    assert gpassive.block_sharpe_band(rets) is None


def test_a_disagreement_at_one_anchor_raises_the_flag_and_moves_no_verdict():
    import random

    rng = random.Random(1)
    n = 7 * 200
    strat = [rng.gauss(0.001, 0.01) for _ in range(n)]
    bench = [rng.gauss(0.001, 0.01) for _ in range(n)]
    _, gp = gpassive.judge(_curves(strat, bench))
    # daily: the benchmark leads, and so it does at the first anchor …
    assert gp["pass_sharpe"] is False
    assert gp["sharpe_strategy_weekly"] < gp["sharpe_universe_weekly"]
    # … but not at every anchor: the gap band straddles zero
    assert gp["sharpe_weekly_gap_band"]["min"] < 0 < gp["sharpe_weekly_gap_band"]["max"]
    assert gp["sharpe_horizons_disagree"] is True
    assert gp["sharpe_strategy_weekly_band"]["min"] <= gp["sharpe_strategy_weekly"]


def test_dossier_line_prints_the_band_when_there_is_one():
    from factory.stages.validate import _weekly_sharpe_line

    line = _weekly_sharpe_line({
        "sharpe_strategy_weekly": 0.87, "sharpe_universe_weekly": 1.12,
        "sharpe_strategy_weekly_band": {"min": 0.78, "median": 0.83, "max": 0.87},
        "sharpe_universe_weekly_band": {"min": 1.07, "median": 1.12, "max": 1.16},
        "sharpe_weekly_gap_band": {"min": -0.37, "max": -0.23},
        "sharpe_horizons_disagree": False})
    assert "0.78–0.87" in line and "1.07–1.16" in line
    assert "-0.37 to -0.23" in line and "disagree" not in line

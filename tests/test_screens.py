"""The factor-screen generator: DSL causality by construction, the
ORACLE/NOISE calibration contract on synthetic prices, and S2 wiring.

H3's factor is the running example: ts_ret(close, 40) / ts_std(ts_ret(close, 1), 40).
"""

import json
from pathlib import Path

import pytest

from factory.screens import dsl
from factory.screens.screen import FactorSpec, load_panels, run_screen

XSM = "ts_ret(close, 40) / ts_std(ts_ret(close, 1), 40)"


# --- DSL --------------------------------------------------------------------

def test_validate_accepts_the_h3_factor():
    dsl.validate(XSM)
    dsl.validate("cs_rank(ts_mean(volume, 20) * close) - 0.5")
    dsl.validate("-ts_mean(funding, 7)")   # the FundingCarryTilt card


def test_validate_accepts_the_topic14_composites():
    """Plan §17 topic 14: the two registered composite expressions parse —
    a composite is one DSL expression, no new screen machinery."""
    dsl.validate("cs_zscore(-ts_mean(funding, 7))"
                 " + cs_zscore(close / ts_max(close, 90))")
    dsl.validate("cs_zscore(-ts_mean(funding, 7))"
                 " + cs_zscore(close / ts_max(close, 90))"
                 " + cs_zscore(-ts_std(ts_ret(close, 1), 60))")


def test_validate_accepts_the_topic15_constructions():
    """Plan §17 topic 15: the three registered Carver constructions parse."""
    dsl.validate("(ts_ewma(close, 16) - ts_ewma(close, 64))"
                 " / (ts_std(ts_ret(close, 1), 25) * close)")
    dsl.validate("(ts_ewma(close, 32) - ts_ewma(close, 128))"
                 " / (ts_std(ts_ret(close, 1), 25) * close)")
    dsl.validate("-ts_mean(funding, 7) / ts_std(ts_ret(close, 1), 25)")


def test_ts_ewma_is_causal_and_window_gated():
    """Perturbing rows after t leaves ts_ewma at t unchanged (causality),
    and no value exists before n observations (the rolling contract)."""
    import numpy as np
    import pandas as pd

    idx = pd.date_range("2024-01-01", periods=60, freq="D")
    rng = np.random.default_rng(7)
    base = pd.DataFrame({"A": rng.random(60) + 1, "B": rng.random(60) + 1},
                        index=idx)
    bent = base.copy()
    bent.iloc[40:] = 999.0
    a = dsl.evaluate("ts_ewma(close, 16)", {"close": base})
    b = dsl.evaluate("ts_ewma(close, 16)", {"close": bent})
    pd.testing.assert_frame_equal(a.iloc[:40], b.iloc[:40])
    assert a.iloc[:15].isna().all().all()      # min_periods = n
    assert a.iloc[15:].notna().all().all()
    # pinned semantics: pandas span EWMA, the convention Carver cites
    expected = base.ewm(span=16, min_periods=16, adjust=True).mean()
    pd.testing.assert_frame_equal(a, expected)


@pytest.mark.parametrize("bad,why", [
    ("ts_lag(close, -1)", "negative lag would read the future"),
    ("ts_ret(close, 0)", "zero window"),
    ("ts_ret(close, n)", "window must be a literal"),
    ("close.shift(-1)", "attribute access"),
    ("__import__('os')", "unknown function"),
    ("open", "not a panel"),
    ("close[0]", "subscript"),
    ("ts_ret(close, 1) > 0", "comparison"),
    ("lambda: close", "lambda"),
    ("3.14", "no panel referenced"),
    ("ts_ret(close, 40.5)", "float window"),
    ("ts_ret(close, True)", "bool window"),
])
def test_validate_rejects(bad, why):
    with pytest.raises(dsl.FactorExprError):
        dsl.validate(bad)


def _panel(days=120, assets=6, seed=7):
    import numpy as np
    import pandas as pd
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2021-01-01", periods=days, freq="D")
    cols = [f"A{i}" for i in range(assets)]
    close = pd.DataFrame(
        100 * np.exp(np.cumsum(rng.normal(0, 0.03, (days, assets)), axis=0)),
        index=idx, columns=cols)
    volume = pd.DataFrame(rng.uniform(1e5, 1e6, (days, assets)),
                          index=idx, columns=cols)
    return {"close": close, "volume": volume}


def test_evaluate_matches_hand_built_pandas():
    p = _panel()
    out = dsl.evaluate(XSM, p)
    px = p["close"]
    want = (px.pct_change(40) / px.pct_change().rolling(40).std())
    import pandas as pd
    pd.testing.assert_frame_equal(out, want)


def test_evaluate_funding_panel():
    import numpy as np
    import pandas as pd
    p = _panel()
    rng = np.random.default_rng(3)
    p["funding"] = pd.DataFrame(rng.normal(0, 1e-4, p["close"].shape),
                                index=p["close"].index,
                                columns=p["close"].columns)
    out = dsl.evaluate("-ts_mean(funding, 7)", p)
    pd.testing.assert_frame_equal(out, -p["funding"].rolling(7).mean())


def test_evaluate_refuses_an_absent_panel():
    with pytest.raises(dsl.FactorExprError, match="funding"):
        dsl.evaluate("-ts_mean(funding, 7)", _panel())


def test_causality_by_construction():
    """The §20.10 rule, directly: the factor at date t computed from data
    <= t equals the factor at date t computed from ALL data. No revision."""
    p = _panel()
    full = dsl.evaluate(XSM, p)
    cut = 80
    trunc = dsl.evaluate(XSM, {k: v.iloc[:cut] for k, v in p.items()})
    import pandas as pd
    pd.testing.assert_frame_equal(full.iloc[:cut], trunc)


# --- the screen and its calibration contract --------------------------------

def _write_feathers(data_dir: Path, panels):
    (data_dir / "binance").mkdir(parents=True)
    import pandas as pd
    for sym in panels["close"].columns:
        df = pd.DataFrame({
            "date": pd.DatetimeIndex(panels["close"].index).tz_localize("UTC"),
            "close": panels["close"][sym].values,
            "volume": panels["volume"][sym].values,
        })
        df.to_feather(data_dir / "binance" / f"{sym}_USDT-1d.feather")


def _write_funding(data_dir: Path, close, syms=None, rate=1e-4):
    """One feather per symbol, three 8h events per close-index day."""
    import pandas as pd
    (data_dir / "funding").mkdir()
    dates = pd.DatetimeIndex(close.index).tz_localize("UTC")
    events = pd.DataFrame({
        "date": [d + pd.Timedelta(hours=h) for d in dates for h in (0, 8, 16)],
        "fundingRate": rate,
    })
    for sym in (syms if syms is not None else close.columns):
        events.to_feather(data_dir / "funding" / f"{sym}_USDT-funding.feather")


def test_load_panels_adds_the_funding_panel(tmp_path):
    panels = _panel(days=30, assets=3)
    _write_feathers(tmp_path, panels)
    _write_funding(tmp_path, panels["close"])
    out = load_panels(tmp_path, [f"{s}/USDT" for s in panels["close"].columns])
    f = out["funding"]
    assert f.index.equals(out["close"].index)
    # three 8h events of 1e-4 sum onto each close-index day
    assert (f.round(12) == 3e-4).all().all()


def test_load_panels_without_funding_dir_has_no_funding_panel(tmp_path):
    panels = _panel(days=30, assets=3)
    _write_feathers(tmp_path, panels)
    out = load_panels(tmp_path, [f"{s}/USDT" for s in panels["close"].columns])
    assert "funding" not in out


def test_load_panels_refuses_a_half_covered_funding_dir(tmp_path):
    panels = _panel(days=30, assets=3)
    _write_feathers(tmp_path, panels)
    _write_funding(tmp_path, panels["close"], syms=["A0"])
    with pytest.raises(FileNotFoundError, match="A1"):
        load_panels(tmp_path, [f"{s}/USDT" for s in panels["close"].columns])


def test_load_panels_subset_mode_nans_the_uncovered_names(tmp_path):
    """Plan §17 topic 13: a pre-registered battery may declare the perp
    subset — uncovered names become all-NaN funding columns, prices stay."""
    panels = _panel(days=30, assets=3)
    _write_feathers(tmp_path, panels)
    _write_funding(tmp_path, panels["close"], syms=["A0"])
    out = load_panels(tmp_path, [f"{s}/USDT" for s in panels["close"].columns],
                      funding="subset")
    f = out["funding"]
    assert list(f.columns) == list(out["close"].columns)
    assert (f["A0"].round(12) == 3e-4).all()
    assert f["A1"].isna().all() and f["A2"].isna().all()


def test_load_panels_rejects_an_unknown_funding_mode(tmp_path):
    panels = _panel(days=30, assets=3)
    _write_feathers(tmp_path, panels)
    with pytest.raises(ValueError, match="funding mode"):
        load_panels(tmp_path, ["A0/USDT"], funding="lenient")


FOLDS = [("1", "2021-02-01", "2022-01-31"), ("2", "2021-08-01", "2022-07-31")]


def test_oracle_passes_noise_fails_on_random_walks(tmp_path):
    """The calibration contract on prices with NO structure: look-ahead is
    the only thing that can pass, and the seeded noise arm must not."""
    panels = _panel(days=640, assets=10, seed=11)
    _write_feathers(tmp_path, panels)
    spec = FactorSpec(name="Cand", expr=XSM,
                      universe=[f"A{i}/USDT" for i in range(10)])
    res = run_screen(spec, tmp_path, tmp_path / "out", folds=FOLDS)
    assert res["verdicts"]["ORACLE"].passed
    assert not res["verdicts"]["NOISE"].passed
    assert res["valid"]
    # momentum on a random walk earns nothing
    assert not res["verdicts"]["Cand"].passed
    # CSV is in the judge's schema and the judge can re-read it
    from factory.gates import factor as fj
    v = fj.judge_csv(res["csv"], "ORACLE")
    assert v.passed


# --- S2 wiring ---------------------------------------------------------------

CARD = {
    "name": "Cand", "premise": "p", "edge_source": "momentum",
    "cross_sectional": True,
    "universe": [f"A{i}/USDT" for i in range(10)], "timeframe": "1d",
    "holding_period_days": 10,
    "estimates": {"gross_edge_per_trade": 0.02, "per_trade_sd": 0.05,
                  "trades_available": 2000},
    "estimates_basis": "test", "parameters": {"lookback": 40},
    "provenance": "test",
    "factor": {"expr": XSM},
}


def _run_s2(tmp_path, card, data_dir, folds=None):
    from factory.orchestrator import manifest as mf
    from factory.stages.pipeline import screen_stage
    run_dir = mf.new_run("x", tmp_path / "runs")
    art = run_dir / "artifacts"
    art.mkdir(exist_ok=True)
    (art / "hypothesis.json").write_text(json.dumps(card))
    ledger = tmp_path / "trials.jsonl"
    res = screen_stage(data_dir, ledger, folds=folds)(run_dir, mf.load(run_dir))
    return res, run_dir, ledger


def test_s2_runs_the_measured_screen_and_kills_a_dead_factor(tmp_path):
    panels = _panel(days=640, assets=10, seed=11)
    _write_feathers(tmp_path / "data", panels)
    # folds cross the S2 interface — no reaching past it to patch internals
    res, run_dir, ledger = _run_s2(tmp_path, CARD, tmp_path / "data", folds=FOLDS)
    assert res.status == "killed"
    assert "factor_screen" in res.report
    report = (run_dir / "artifacts" / "screen_report.md").read_text()
    assert "ORACLE" in report and "NOISE" in report and "valid" in report
    # the screen is a trial on the ledger — searches are counted
    kinds = [json.loads(l)["kind"] for l in open(ledger)]
    assert "factor_screen" in kinds


def test_s2_kills_cross_sectional_card_without_a_factor(tmp_path):
    card = {**CARD}
    card.pop("factor")
    res, _, _ = _run_s2(tmp_path, card, tmp_path / "nodata")
    assert res.status == "killed"
    assert "factor.expr" in res.report


def test_s2_without_data_dir_keeps_the_old_contract(tmp_path):
    res, run_dir, _ = _run_s2(tmp_path, CARD, None)
    assert res.status == "passed"
    assert "REQUIRED" in (run_dir / "artifacts" / "screen_report.md").read_text()


# --- §17.10: the estimate screens on tilt-style cards --------------------------

TILT_EST = {"gross_edge_per_trade": 0.0025, "per_trade_sd": 0.07,
            "trades_available": 4200, "turnover_per_trade": 0.1}


def _est_card(est):
    card = {**CARD, "cross_sectional": False, "estimates": est}
    card.pop("factor")
    return card


def test_s2_passes_a_cheap_tilt_on_both_estimate_gates(tmp_path):
    """The §17.8 pincer, resolved: per-trade accounting of a 10%-turnover
    weekly tilt clears cost coverage (12.5x) AND the noise floor (the
    resolution target is the claimed 0.25%, needing ~3013 of 4200 holds)."""
    res, run_dir, _ = _run_s2(tmp_path, _est_card(TILT_EST), None)
    assert res.status == "passed"
    report = (run_dir / "artifacts" / "screen_report.md").read_text()
    assert "PASS `noise_floor`" in report
    assert "PASS `cost_coverage`" in report
    # the structured verdicts travel on the StageResult, not only in markdown
    assert {g["gate"]: g["passed"] for g in res.data["gates"]} == {
        "noise_floor": True, "cost_coverage": True}


def test_s2_full_turnover_verdicts_are_unchanged(tmp_path):
    """No weakening: with turnover 1.0 (or omitted) a thin claim still dies
    at cost coverage, and the first LowVol card's noise-floor kill
    (0.6% at sd 12%, 1500 < 1537) reproduces exactly."""
    thin = {"gross_edge_per_trade": 0.0025, "per_trade_sd": 0.07,
            "trades_available": 4200}
    res, _, _ = _run_s2(tmp_path / "thin", _est_card(thin), None)
    assert res.status == "killed" and "cost_coverage" in res.report
    first = {"gross_edge_per_trade": 0.006, "per_trade_sd": 0.12,
             "trades_available": 1500}
    res, _, _ = _run_s2(tmp_path / "first", _est_card(first), None)
    assert res.status == "killed"
    assert "needs ≥1537" in res.report and "noise_floor" in res.report


def test_s2_kills_an_impossible_turnover(tmp_path):
    res, _, _ = _run_s2(tmp_path, _est_card({**TILT_EST, "turnover_per_trade": 1.4}), None)
    assert res.status == "killed"
    assert "turnover_per_trade" in res.report


# --- Plan §17 topic 28: asset() references and the where_pos gate -------------

CASCADE = ("where_pos(-ts_ret(close, 3), (ts_ret(asset(close, ETH), 3) + "
           "ts_ret(asset(close, SOL), 3)) / 2 - ts_ret(asset(close, BTC), 3))")


def test_validate_accepts_the_topic28_gate_and_names_its_references():
    dsl.validate(CASCADE)
    assert dsl.referenced_assets(CASCADE) == {"ETH", "SOL", "BTC"}
    assert dsl.referenced_assets(XSM) == set()


@pytest.mark.parametrize("bad", [
    "asset(close)",                      # arity
    "asset(ts_ret(close, 1), BTC)",      # panel must be bare
    "asset(close, btc)",                 # symbol must be upper-case
    "asset(close, 'BTC')",               # and a bare name, not a string
    "asset(close, volume)",              # a panel is not a symbol
    "where_pos(close)",                  # arity
    "BTC",                               # a symbol alone is not a panel
    "where_pos(close, __import__)",      # still a closed grammar
])
def test_validate_rejects_malformed_references(bad):
    with pytest.raises(dsl.FactorExprError):
        dsl.validate(bad)


def _gate_panels():
    import pandas as pd
    full = _panel(assets=6)["close"]
    full.columns = ["BTC", "ETH", "SOL", "X0", "X1", "X2"]
    uni = {"close": full[["X0", "X1", "X2"]]}
    refs = {"close": full[["BTC", "ETH", "SOL"]]}
    r3 = full.pct_change(3)
    s = r3[["ETH", "SOL"]].mean(axis=1) - r3["BTC"]
    want = (-r3[["X0", "X1", "X2"]]).where(s > 0)
    return full, uni, refs, want, pd


def test_gate_matches_the_battery_construction_with_references():
    full, uni, refs, want, pd = _gate_panels()
    out = dsl.evaluate(CASCADE, uni, refs)
    pd.testing.assert_frame_equal(out, want)
    assert list(out.columns) == ["X0", "X1", "X2"]   # references never ranked
    assert out.isna().any().any() and out.notna().any().any()


def test_an_asset_inside_the_universe_needs_no_reference():
    full, _, _, _, pd = _gate_panels()
    out = dsl.evaluate("asset(close, BTC)", {"close": full})
    for c in full.columns:
        pd.testing.assert_series_equal(out[c], full["BTC"], check_names=False)


def test_an_unloaded_reference_is_refused():
    _, uni, _, _, _ = _gate_panels()
    with pytest.raises(dsl.FactorExprError, match="reference series"):
        dsl.evaluate(CASCADE, uni)


def test_gate_is_causal_by_construction():
    _, uni, refs, _, pd = _gate_panels()
    full = dsl.evaluate(CASCADE, uni, refs)
    cut = 80
    trunc = dsl.evaluate(CASCADE, {k: v.iloc[:cut] for k, v in uni.items()},
                         {k: v.iloc[:cut] for k, v in refs.items()})
    pd.testing.assert_frame_equal(full.iloc[:cut], trunc)


def test_run_screen_loads_references_outside_the_universe(tmp_path):
    panels = _panel(days=900, assets=9)
    names = ["BTC", "ETH", "SOL"] + [f"A{i}" for i in range(6)]
    for k in panels:
        panels[k].columns = names
    _write_feathers(tmp_path / "data", panels)
    res = run_screen(
        FactorSpec(name="Gate", expr=CASCADE,
                   universe=[f"A{i}/USDT" for i in range(6)]),
        tmp_path / "data", tmp_path / "out",
        folds=[("1", "2021-01-01", "2022-06-30"), ("2", "2021-07-01", "2022-12-31")])
    import csv
    rows = list(csv.DictReader(open(res["csv"])))
    assert {r["factor"] for r in rows} == {"Gate", "ORACLE", "NOISE"}
    assert res["valid"]


def test_card_rejects_a_reference_outside_the_registered_universes():
    from factory import card as card_mod
    card = {"name": "G", "premise": "p", "edge_source": "other",
            "cross_sectional": True, "universe": ["ADA/USDT"],
            "timeframe": "1d", "holding_period_days": 1,
            "estimates": {"gross_edge_per_trade": 0.001, "per_trade_sd": 0.04,
                          "trades_available": 1000},
            "estimates_basis": "b", "parameters": {"n": 3}, "provenance": "t",
            "factor": {"expr": "where_pos(-ts_ret(close, 3), "
                               "ts_ret(asset(close, NOTACOIN), 3))"}}
    assert any("NOTACOIN" in p for p in card_mod.validate(card))
    card["factor"]["expr"] = CASCADE
    assert card_mod.validate(card) == []

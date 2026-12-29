"""Plan §17 topic 34: the opening-range retest rules on hand-built bars."""

import numpy as np
import pandas as pd

from factory.screens import opening_range as orr


def bars(rows):
    """rows: (minute, open, high, low, close) -> arrays."""
    a = np.array(rows, dtype=float)
    return a[:, 0].astype(int), a[:, 1], a[:, 2], a[:, 3], a[:, 4]


# range 100..101 over 09:30-09:34; breakout at minute 5; rejection at minute 7;
# entry at minute 8's open (101.2), stop 100.9 -> risk 0.3, 2R target 101.8
BASE = [(0, 100.5, 101.0, 100.0, 100.5), (1, 100.5, 100.8, 100.2, 100.6),
        (2, 100.6, 100.9, 100.3, 100.7), (3, 100.7, 100.9, 100.4, 100.8),
        (4, 100.8, 101.0, 100.5, 100.9),
        (5, 100.9, 101.6, 100.9, 101.5),       # closes above 101: breakout
        (6, 101.5, 101.6, 101.2, 101.3),       # no touch of 101
        (7, 101.1, 101.3, 100.9, 101.2)]       # touches, closes above level and open
WIN = BASE + [(8, 101.2, 101.4, 101.1, 101.3), (9, 101.3, 101.9, 101.2, 101.8)]


def flip(rows, pivot=202.0):
    return [(m, pivot - o, pivot - l, pivot - h, pivot - c) for m, o, h, l, c in rows]


def run(rows, strict=False):
    m, o, h, l, c = bars(rows)
    s = orr.find_setup(m, o, h, l, c, strict=strict)
    if "skip" in s:
        return s, None
    return s, orr.resolve(o, h, l, c, s["entry_idx"], s["side"], s["entry"], s["risk"])


def test_long_reaches_target_and_short_mirrors():
    s, r = run(WIN)
    assert s["side"] == 1 and s["entry_idx"] == 8
    assert abs(s["entry"] - 101.2) < 1e-9 and abs(s["risk"] - 0.3) < 1e-9
    assert r["kind"] == "target" and r["r"] == 2.0
    s2, r2 = run(flip(WIN))
    assert s2["side"] == -1 and abs(s2["risk"] - 0.3) < 1e-9
    assert abs(s2["entry"] - 100.8) < 1e-9
    assert r2["kind"] == "target" and r2["r"] == 2.0


def test_bar_reaching_both_is_the_stop():
    _, r = run(BASE + [(8, 101.2, 101.9, 100.8, 101.5)])
    assert r["kind"] == "stop" and r["r"] == -1.0 and r["both"]


def test_excess_is_zero_mean_for_either_side():
    m, o, h, l, c = bars(BASE + [(8, 101.2, 101.9, 100.5, 101.5)])
    s = orr.find_setup(m, o, h, l, c)
    a = orr.resolve(o, h, l, c, s["entry_idx"], 1, s["entry"], s["risk"])
    b = orr.resolve(o, h, l, c, s["entry_idx"], -1, s["entry"], s["risk"])
    assert a["r"] == -1.0 and b["r"] == -1.0      # the bar spans both levels both ways
    assert orr.excess(a["r"], b["r"]) + orr.excess(b["r"], a["r"]) == 0.0


def test_gap_through_stop_fills_at_open():
    _, r = run(BASE + [(8, 101.2, 101.3, 101.0, 101.1), (9, 100.6, 100.7, 100.5, 100.6)])
    assert r["kind"] == "stop" and abs(r["r"] - (100.6 - 101.2) / 0.3) < 1e-9


def test_time_exit_is_last_close():
    _, r = run(BASE + [(8, 101.2, 101.4, 101.0, 101.3), (389, 101.3, 101.5, 101.2, 101.35)])
    assert r["kind"] == "time" and abs(r["r"] - 0.5) < 1e-9


def test_no_entry_after_cutoff():
    late = BASE[:7] + [(150, 101.1, 101.3, 100.9, 101.2), (151, 101.2, 101.9, 101.1, 101.8)]
    s, _ = run(late)
    assert s == {"skip": "no_rejection_by_cutoff"}
    ok = BASE[:7] + [(149, 101.1, 101.3, 100.9, 101.2), (150, 101.2, 101.9, 101.1, 101.8)]
    s, r = run(ok)
    assert s["entry_idx"] == 8 and r["r"] == 2.0


def test_opposite_side_close_voids():
    rows = BASE[:6] + [(6, 101.5, 101.5, 99.5, 99.8), (7, 99.9, 101.3, 99.9, 101.2),
                       (8, 101.2, 101.9, 101.1, 101.8)]
    s, _ = run(rows)
    assert s == {"skip": "void_opposite_close"}


def test_strict_rejects_a_bar_loose_accepts():
    # minute 7: body 101.1->101.2, low 100.9, high 101.6: wick 0.2 of range 0.7
    rows = BASE[:7] + [(7, 101.1, 101.6, 100.9, 101.2), (8, 101.2, 101.4, 101.1, 101.3)]
    assert "skip" not in run(rows)[0]
    assert run(rows, strict=True)[0] == {"skip": "no_rejection_by_cutoff"}
    # low 100.8: wick 0.3 of range 0.5 -> strict accepts
    deep = BASE[:7] + [(7, 101.1, 101.3, 100.8, 101.2), (8, 101.2, 101.4, 101.1, 101.3)]
    assert "skip" not in run(deep, strict=True)[0]


def test_incomplete_range_is_skipped():
    s, _ = run(WIN[1:])
    assert s == {"skip": "range_incomplete"}


def test_bars_after_exit_do_not_change_the_trade():
    _, r1 = run(WIN + [(10, 101.8, 150.0, 50.0, 60.0)])
    _, r0 = run(WIN)
    assert r1 == r0


def test_anchor_follows_daylight_saving():
    def frame(utc):
        idx = pd.date_range(utc, periods=6, freq="1min", tz="UTC")
        return pd.DataFrame({"date": idx, "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0})
    summer = list(orr.sessions(frame("2024-07-01 13:30")))     # EDT: 09:30
    winter = list(orr.sessions(frame("2024-12-02 14:30")))     # EST: 09:30
    assert summer[0][1][0] == 0 and winter[0][1][0] == 0
    assert list(orr.sessions(frame("2024-12-02 13:20"))) == []  # 08:20 EST: before the open
    assert list(orr.sessions(frame("2024-07-06 13:30"))) == []  # a Saturday


def test_day_stats_counts_days_not_trades():
    days = ["a"] * 100 + ["b"] * 100 + ["c"]
    vals = [1.0] * 100 + [1.0] * 100 + [-2.0]
    s = orr.day_stats(days, vals)
    assert s["n_days"] == 3 and s["n_trades"] == 201
    assert s["mean_daily"] == 0.0 and s["t"] == 0.0
    r = orr.day_clustered_rate(["a", "a", "b", "b"], [1, 1, 0, 0])
    assert r["rate"] == 0.5 and r["se"] > 0.3    # two days, not four trades


def _runner():
    import importlib
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    return importlib.reload(importlib.import_module("run_battery34"))


def _session_frame(day, rows):
    base = pd.Timestamp(f"{day} 13:30", tz="UTC")       # 09:30 EDT
    return pd.DataFrame({
        "date": [base + pd.Timedelta(minutes=int(m)) for m, *_ in rows],
        "open": [r[1] for r in rows], "high": [r[2] for r in rows],
        "low": [r[3] for r in rows], "close": [r[4] for r in rows]})


def test_holiday_session_is_dropped_and_fee_reaches_net():
    b = _runner()
    df = pd.concat([_session_frame("2026-07-02", WIN), _session_frame("2026-07-03", WIN)])
    b.configure(SPAN=("2026-01-01", "2026-12-31"))
    rows, _ = b.trades_for("X", df, np.random.default_rng(0))
    assert {r["day"] for r in rows} == {"2026-07-02", "2026-07-03"}
    b.configure(HOLIDAYS=frozenset({"2026-07-03"}))
    rows, _ = b.trades_for("X", df, np.random.default_rng(0))
    assert {r["day"] for r in rows} == {"2026-07-02"}

    t = pd.DataFrame([r for r in rows if r["book"] == "ORR_loose"] * 2)
    t.loc[1, "day"] = "2026-07-06"
    risk_pct = 0.3 / 101.2
    for fee in (0.001, 0.0005):
        b.configure(FEE_SIDE=fee)
        net = b.book_stats(t)["net"]["mean_trade"]
        assert abs(net - (2.0 - 2 * fee / risk_pct)) < 1e-4
    assert "net_working_fee" in b.book_stats(t)
    import pytest
    with pytest.raises(KeyError):
        b.configure(NOT_A_SETTING=1)

"""M8: the dry-run review assembles honestly from fetched artifacts."""

import json
import sqlite3
from pathlib import Path

from factory.observer import review


def dense(start: str, days: float, step_min: int = 5, **extra):
    """One ok snapshot every `step_min` minutes for `days` days."""
    from datetime import datetime, timedelta
    t0 = datetime.strptime(start, "%Y-%m-%dT%H:%M:%S%z")
    n = int(days * 24 * 60 / step_min) + 1
    return [{"at": (t0 + timedelta(minutes=step_min * i)).strftime(
                "%Y-%m-%dT%H:%M:%S%z"),
             "ok": True, "state": "running", "open_trades": 0, **extra}
            for i in range(n)]


def write_snapshots(p: Path, rows):
    with open(p, "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")


def test_review_reports_uptime_alerts_and_interim_status(tmp_path):
    rows = ([{"at": "2026-09-30T10:00:00+0000", "ok": False, "error": "booting"}]
            + dense("2026-09-30T10:05:00+0000", 2))
    rows[-1]["open_trades"] = 3
    write_snapshots(tmp_path / "snapshots.jsonl", rows)
    con = sqlite3.connect(tmp_path / "dryrun.sqlite")
    con.execute("CREATE TABLE trades (pair TEXT, open_date TEXT, "
                "close_date TEXT, close_profit REAL, is_open INTEGER)")
    con.executemany("INSERT INTO trades VALUES (?,?,?,?,?)", [
        ("BTC/USDT", "2026-09-30", "2026-10-01", 0.01, 0),
        ("ETH/USDT", "2026-10-01", None, None, 1),
    ])
    con.commit(); con.close()
    (tmp_path / "parity_report.md").write_text("# Parity report — X\n- ok\n")

    r = review.assemble(tmp_path)
    assert r["observation"]["snapshots"] == len(rows)
    assert r["observation"]["failed"] == 1
    assert r["observation"]["uptime_ratio"] == (len(rows) - 1) / len(rows)
    assert r["observation"]["outages"] == []
    assert r["observation"]["coverage_ratio"] == 1.0
    assert r["observation"]["open_trades_max"] == 3
    assert r["trading"] == {"trades": 2, "open": 1, "closed": 1, "wins": 1,
                            "mean_profit_ratio": 0.01}
    assert not r["review_complete"]          # ~2 days observed, not 30
    md = review.render(r)
    assert "Interim review" in md and "days" in md
    assert "Parity report — X" in md
    assert "cannot tell you" in md


def test_review_survives_missing_artifacts(tmp_path):
    r = review.assemble(tmp_path)
    assert "error" in r["observation"] and "error" in r["trading"]
    assert "no parity report" in r["parity_report"]
    review.render(r)  # must not raise


def test_thirty_days_flips_to_judgeable(tmp_path):
    write_snapshots(tmp_path / "snapshots.jsonl",
                    dense("2026-09-30T10:00:00+0000", 31))
    r = review.assemble(tmp_path)
    assert r["review_complete"]
    assert r["observation"]["coverage_ratio"] == 1.0
    assert "HG3 evidence" in review.render(r)


def test_a_dead_box_is_not_a_complete_window(tmp_path):
    """The 2026-11-05 specimen: two and a half hours of polls, the box
    stopped for four weeks, then restarted. First-to-last spans 30 days and
    every poll taken answered ok; the window is nonetheless one day old."""
    rows = (dense("2026-11-05T17:22:00+0000", 0.1)
            + dense("2026-12-03T20:15:00+0000", 2))
    write_snapshots(tmp_path / "snapshots.jsonl", rows)
    r = review.assemble(tmp_path)
    o = r["observation"]
    assert o["uptime_ratio"] == 1.0                 # the figure that lied
    assert not r["review_complete"]
    assert o["clock_restarts"] == 1 and len(o["outages"]) == 1
    assert o["outages"][0]["hours"] > 24 * 27
    assert o["window_start"] == "2026-12-03T20:15:00+0000"
    assert o["observed_days"] == 2.0
    md = review.render(r)
    assert "Interim review" in md and "OUTAGE" in md


def test_a_short_outage_costs_coverage_but_keeps_the_clock(tmp_path):
    rows = (dense("2026-10-01T00:00:00+0000", 1)
            + dense("2026-10-02T06:00:00+0000", 1))      # six hours dark
    write_snapshots(tmp_path / "snapshots.jsonl", rows)
    o = review.assemble(tmp_path)["observation"]
    assert o["clock_restarts"] == 0 and len(o["outages"]) == 1
    assert o["window_start"] == "2026-10-01T00:00:00+0000"
    assert o["observed_days"] == 2.25
    assert abs(o["coverage_ratio"] - 2 / 2.25) < 1e-6


def test_excursions_are_net_bounds_beside_the_result(tmp_path):
    con = sqlite3.connect(tmp_path / "dryrun.sqlite")
    con.execute("CREATE TABLE trades (pair TEXT, open_date TEXT, close_date TEXT, "
                "close_profit REAL, is_open INTEGER, open_rate REAL, min_rate REAL, "
                "max_rate REAL, fee_open REAL, fee_close REAL, is_short INTEGER)")
    con.executemany("INSERT INTO trades VALUES (?,?,?,?,?,?,?,?,?,?,?)", [
        ("A/USDT", "2026-12-04 12:46:00", "2026-12-04 16:21:00", -0.1016, 0,
         100.0, 90.0, 101.0, 0.001, 0.001, 0),
        ("B/USDT", "2026-12-19 00:00:00", None, None, 1,
         100.0, 99.0, 106.0, 0.001, None, 0),          # open: no exit fee yet
        ("C/USDT", "2026-12-20 00:00:00", None, None, 1,
         100.0, 95.0, 105.0, 0.001, 0.001, 1),          # short: skipped
    ])
    con.commit(); con.close()
    ex = review.excursions(tmp_path / "dryrun.sqlite")
    assert [e["pair"] for e in ex] == ["A/USDT", "B/USDT"]
    a, b = ex
    assert abs(a["best"] - (101 * 0.999 / 100.1 - 1)) < 1e-12
    assert abs(a["worst"] - (90 * 0.999 / 100.1 - 1)) < 1e-12
    assert a["worst"] <= a["profit_ratio"] <= a["best"]
    assert abs(b["best"] - (106 * 0.999 / 100.1 - 1)) < 1e-12 and b["is_open"]
    md = review.render(review.assemble(tmp_path))
    assert "Excursions while open" in md and "hindsight bounds" in md
    assert "| B/USDT | 2026-12-19 00:00 | open |" in md


def test_a_database_without_price_extremes_reports_no_excursions(tmp_path):
    con = sqlite3.connect(tmp_path / "dryrun.sqlite")
    con.execute("CREATE TABLE trades (pair TEXT, open_date TEXT, "
                "close_date TEXT, close_profit REAL, is_open INTEGER)")
    con.execute("INSERT INTO trades VALUES ('A/USDT','2026-09-30','2026-10-01',0.01,0)")
    con.commit(); con.close()
    assert review.excursions(tmp_path / "dryrun.sqlite") == []
    assert "Excursions" not in review.render(review.assemble(tmp_path))

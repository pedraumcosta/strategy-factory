"""The dry-run review (S7 → HG3 surface): turn the deploy box's observer
data into a judgment-ready report.

The 30-day dry-run is the Plan §6 Phase-3 gate and the best holdout
available (§18.2) — this module is how that review is conducted *through
the factory*: fetch observer_data/ + dryrun.sqlite (tools/fetch_dryrun.sh),
then `factory dryrun-review <dir>` renders stats, uptime, alerts, trades
and the latest parity report into review.md + a notebook. The verdict
stays human, like every gate worth having.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

from factory.observer.parity import dryrun_trades

REVIEW_TARGET_DAYS = 30
POLL_INTERVAL_SECS = 300      # the observer's default cadence
GAP_FACTOR = 3                # a silence longer than 3 polls is an outage
CLOCK_RESET_HOURS = 24        # an outage this long restarts the 30-day clock
_FMT = "%Y-%m-%dT%H:%M:%S%z"


def snapshot_stats(snapshots: Path,
                   interval_secs: int = POLL_INTERVAL_SECS) -> dict:
    """Poll counts plus what the polls cannot say by themselves: the
    observer lives on the box it watches, so a dead box writes nothing and
    a count of ok polls over polls taken stays high through any outage
    (found 2026-12-03: 28 days down would have reviewed as a complete
    window). Time is therefore judged against the wall clock: a silence
    longer than GAP_FACTOR polls is an outage, and one longer than
    CLOCK_RESET_HOURS restarts the window."""
    n = ok = alerts = 0
    first = last = None
    open_trades_max = 0
    states: dict[str, int] = {}
    stamps = []
    with open(snapshots) as f:
        for line in f:
            s = json.loads(line)
            n += 1
            first = first or s["at"]
            last = s["at"]
            stamps.append(datetime.strptime(s["at"], _FMT))
            if s.get("ok"):
                ok += 1
                st = s.get("state") or "?"
                states[st] = states.get(st, 0) + 1
                open_trades_max = max(open_trades_max, s.get("open_trades") or 0)
            else:
                alerts += 1

    gap_secs = interval_secs * GAP_FACTOR
    outages, window_start, covered = [], (stamps[0] if stamps else None), 0.0
    for prev, cur in zip(stamps, stamps[1:]):
        secs = (cur - prev).total_seconds()
        if secs <= gap_secs:
            covered += secs
            continue
        outages.append({"from": prev.strftime(_FMT), "to": cur.strftime(_FMT),
                        "hours": round(secs / 3600, 1)})
        if secs > CLOCK_RESET_HOURS * 3600:
            window_start, covered = cur, 0.0
    window_days = ((stamps[-1] - window_start).total_seconds() / 86400
                   if stamps else 0.0)
    resets = sum(o["hours"] > CLOCK_RESET_HOURS for o in outages)
    return {"snapshots": n, "ok": ok, "failed": alerts,
            "uptime_ratio": ok / n if n else None,
            "first": first, "last": last,
            "observed_days": round(window_days, 2),
            "window_start": window_start.strftime(_FMT) if stamps else None,
            "covered_days": round(covered / 86400, 2),
            "coverage_ratio": (covered / 86400 / window_days
                               if window_days > 0 else None),
            "outages": outages, "clock_restarts": resets,
            "states": states, "open_trades_max": open_trades_max}


def trade_stats(db: Path) -> dict:
    trades = dryrun_trades(db)
    closed = [t for t in trades if not t["is_open"]
              and t["profit_ratio"] is not None]
    return {"trades": len(trades), "open": sum(t["is_open"] for t in trades),
            "closed": len(closed),
            "wins": sum(t["profit_ratio"] > 0 for t in closed),
            "mean_profit_ratio": (sum(t["profit_ratio"] for t in closed)
                                  / len(closed) if closed else None)}


def excursions(db: Path) -> list[dict]:
    """Per trade: the realized result beside the best and worst net
    liquidation value reached while open (Plan §15.3, 2026-12-21), from the
    max_rate / min_rate the bot stores. HINDSIGHT BOUNDS: nothing here is a
    result a rule could have banked. Empty when the database predates the
    columns. Long positions only — a short is skipped, not mis-signed."""
    need = ("open_rate", "min_rate", "max_rate", "fee_open", "fee_close")
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        cols = {r[1] for r in con.execute("PRAGMA table_info(trades)")}
        if not set(need) <= cols:
            return []
        short = "is_short" if "is_short" in cols else "0"
        rows = con.execute(
            "SELECT pair, open_date, close_profit, is_open, open_rate, "
            f"min_rate, max_rate, fee_open, fee_close, {short} "
            "FROM trades ORDER BY open_date").fetchall()
    finally:
        con.close()
    out = []
    for pair, od, pr, io, o, lo, hi, fo, fc, sh in rows:
        if sh or not o or lo is None or hi is None:
            continue
        cost = o * (1 + (fo or 0))
        net = lambda rate: rate * (1 - (fc if fc is not None else fo or 0)) / cost - 1
        out.append({"pair": pair, "open_date": od, "is_open": bool(io),
                    "profit_ratio": pr, "best": net(hi), "worst": net(lo)})
    return out


def assemble(data_dir: Path) -> dict:
    """data_dir holds a fetched observer_data/ (snapshots.jsonl,
    parity_report.md) and dryrun.sqlite."""
    out: dict = {"generated_at": datetime.now().astimezone().isoformat(),
                 "source_dir": str(data_dir)}
    snaps = data_dir / "snapshots.jsonl"
    out["observation"] = (snapshot_stats(snaps) if snaps.exists()
                          else {"error": "no snapshots.jsonl"})
    db = data_dir / "dryrun.sqlite"
    out["trading"] = (trade_stats(db) if db.exists()
                      else {"error": "no dryrun.sqlite"})
    if db.exists():
        out["excursions"] = excursions(db)
    parity_md = data_dir / "parity_report.md"
    out["parity_report"] = (parity_md.read_text() if parity_md.exists()
                            else "(no parity report fetched)")
    days = out["observation"].get("observed_days") or 0
    out["review_complete"] = days >= REVIEW_TARGET_DAYS
    out["days_remaining"] = max(0, round(REVIEW_TARGET_DAYS - days, 1))
    return out


def render(r: dict) -> str:
    o, t = r["observation"], r["trading"]
    lines = [f"# Dry-run review — generated {r['generated_at'][:16]}", ""]
    if r["review_complete"]:
        lines.append(f"**The {REVIEW_TARGET_DAYS}-day window is complete.** "
                     "This review is HG3 evidence: judge it, then approve or "
                     "reject.")
    else:
        lines.append(f"**Interim review** — {o.get('observed_days', 0)} days "
                     f"observed, {r['days_remaining']} to go before the "
                     f"{REVIEW_TARGET_DAYS}-day gate can be judged.")
    lines += ["", "## Observation", ""]
    if "error" in o:
        lines.append(f"- {o['error']}")
    else:
        cov = o.get("coverage_ratio")
        lines += [
            f"- {o['snapshots']} snapshots from {o['first']} to {o['last']}",
            f"- **window: {o['observed_days']} days**, from "
            f"{o.get('window_start')} (the clock restarts after any outage "
            f"longer than {CLOCK_RESET_HOURS}h; restarts so far: "
            f"{o.get('clock_restarts', 0)})",
            f"- wall-clock coverage of the window: "
            + (f"**{cov:.1%}**" if cov is not None else "n/a")
            + f" ({o.get('covered_days', 0)} days with a poll at least every "
            f"{POLL_INTERVAL_SECS * GAP_FACTOR // 60} min)",
            f"- polls answered: {o['uptime_ratio']:.1%} "
            f"({o['failed']} failed polls, each one an alert) — a dead box "
            "takes no polls, so this figure alone cannot show an outage",
        ]
        for g in o.get("outages", []):
            lines.append(f"- OUTAGE {g['hours']}h: no snapshot from "
                         f"{g['from']} to {g['to']}")
        lines += [
            f"- bot states seen: {o['states']}; max concurrent open trades: "
            f"{o['open_trades_max']}",
        ]
    lines += ["", "## Trading (dry-run DB)", ""]
    if "error" in t:
        lines.append(f"- {t['error']}")
    else:
        lines.append(f"- {t['trades']} trades ({t['open']} open, "
                     f"{t['closed']} closed, {t['wins']} wins)")
        if t["mean_profit_ratio"] is not None:
            lines.append(f"- mean profit ratio on closed trades: "
                         f"{t['mean_profit_ratio']:+.4%}")
    if r.get("excursions"):
        pct = lambda x: "open" if x is None else f"{x:+.2%}"
        lines += ["", "### Excursions while open (net of fees)", "",
                  "| pair | opened | result | best | worst |",
                  "|---|---|---|---|---|"]
        lines += [f"| {e['pair']} | {str(e['open_date'])[:16]} | "
                  f"{pct(e['profit_ratio'])} | {e['best']:+.2%} | "
                  f"{e['worst']:+.2%} |" for e in r["excursions"]]
        lines += ["", "Best and worst are hindsight bounds from the bot's "
                  "stored price extremes — not results a rule could have "
                  "banked. A pattern here justifies defining and replaying "
                  "a causal exit, nothing more."]
    lines += ["", "## Latest parity report", "", r["parity_report"].rstrip(),
              "", "## What this review cannot tell you", "",
              "- Nothing here validates the *strategy* — dry-run measures "
              "execution reality (uptime, fills, parity), not edge.",
              "- A clean 30-day window is also fresh holdout data accruing "
              "on the ledger; spending it still requires HG2b."]
    return "\n".join(lines) + "\n"

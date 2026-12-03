"""Plan §17 topic 21: how many pair-weeks of Binance history exist beyond
the 52-name universe, and what the added names look like.

A universe measurement — no signal is evaluated, not a ledger trial.
Enumerates every spot *USDT base on Binance Vision (delisted included)
with topic 13's name exclusions, and for each reads its monthly 1d files
<= 2025-12 (nothing later: the holdout rule) for liquidity and volatility
over its own last 365 available days.

  uv run python tools/crypto_breadth_inventory.py            # fetch + report
  uv run python tools/crypto_breadth_inventory.py --json f   # report a saved run
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import sys
import time
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median, pstdev

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_universe import (KLINES, LAST_MONTH, STABLE_FIAT, WRAPPED,  # noqa: E402
                            ZIP_URL, _s3_list, months_of)

ROOT = Path(__file__).resolve().parents[1]
FUNDING = "data/futures/um/monthly/fundingRate/"
IS_FIRST, IS_LAST = "2021-01", "2025-06"      # the registered in-sample span
WEEKS_PER_MONTH = 52 / 12
TIERS = [("≥ $10M", 10e6), ("≥ $5M", 5e6), ("≥ $1M", 1e6),
         ("≥ $250k", 250e3), ("all", 0.0)]
CARD_EDGE, CARD_SD, Z = 0.0007, 0.12, 1.96    # CarryBreakoutComposite's card
NEEDED_AT_CARD = 112_896
LIQUIDITY_DAYS = 365


def month_rows(sym: str, month: str) -> list[tuple[int, float, float]]:
    """(open_time_ms, close, quote_volume) per daily row of one monthly zip."""
    key = f"{KLINES}{sym}/1d/{sym}-1d-{month}.zip"
    for attempt in range(4):
        try:
            with urllib.request.urlopen(ZIP_URL.format(key=key), timeout=60) as r:
                raw = r.read()
            break
        except Exception:
            if attempt == 3:
                return []
            time.sleep(2 ** attempt)
    z = zipfile.ZipFile(io.BytesIO(raw))
    rows = []
    with z.open(z.namelist()[0]) as fh:
        for row in csv.reader(io.TextIOWrapper(fh, encoding="utf-8")):
            if not row or not row[0].strip().isdigit():
                continue
            ts = int(row[0])
            if ts > 10 ** 14:
                ts //= 1000
            rows.append((ts, float(row[4]), float(row[7])))
    return rows


def measure(base: str) -> dict | None:
    sym = f"{base}USDT"
    try:
        months = months_of(sym)
    except Exception:
        return None
    if not months:
        return None
    daily: list[tuple[int, float, float]] = []
    for m in months[-13:]:
        daily.extend(month_rows(sym, m))
    daily = sorted(set(daily))[-LIQUIDITY_DAYS:]
    closes = [c for _, c, _ in daily]
    rets = [b / a - 1 for a, b in zip(closes, closes[1:]) if a > 0]
    return {"first_month": months[0], "last_month": months[-1],
            "months": months, "n_days": len(daily),
            "median_quote_vol_usd": round(median(v for _, _, v in daily)) if daily else 0,
            "daily_sd": round(pstdev(rets), 5) if len(rets) > 30 else None}


def candidates() -> list[str]:
    syms = sorted(p.rstrip("/").rsplit("/", 1)[1] for p in _s3_list(KLINES, "prefix"))
    bases = {s[:-4] for s in syms if s.endswith("USDT")}
    out = []
    for s in syms:
        if not s.endswith("USDT"):
            continue
        base = s[:-4]
        if not base or base in STABLE_FIAT or base in WRAPPED:
            continue
        if ((base.endswith("UP") and base[:-2] in bases) or
                (base.endswith("DOWN") and base[:-4] in bases) or
                (base.endswith(("BULL", "BEAR")) and base[:-4] in bases)):
            continue
        out.append(base)
    return out


def perp_bases() -> set[str]:
    out = set()
    for p in _s3_list(FUNDING, "prefix"):
        sym = p.rstrip("/").rsplit("/", 1)[1]
        if sym.endswith("USDT"):
            base = sym[:-4]
            out.add(base)
            for prefix in ("1000000", "1000"):     # memecoin perps
                if base.startswith(prefix):
                    out.add(base[len(prefix):])
    return out


def fetch() -> dict:
    names = candidates()
    print(f"{len(names)} candidate bases after name filters", flush=True)
    perps = perp_bases()
    out = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        for i, (base, meta) in enumerate(zip(names, pool.map(measure, names))):
            if meta:
                meta["perp"] = base in perps
                out[base] = meta
            if i % 50 == 0:
                print(f"  {i}/{len(names)}", flush=True)
    return {"built_at": time.strftime("%Y-%m-%d"), "last_month": LAST_MONTH,
            "symbols": out}


def pair_weeks(months: list[str], first: str | None, last: str | None) -> float:
    n = sum(1 for m in months if (first is None or m >= first)
            and (last is None or m <= last))
    return n * WEEKS_PER_MONTH


def needed(weekly_sd: float) -> int:
    return math.ceil((Z * weekly_sd / CARD_EDGE) ** 2)


def report(inv: dict, expanded: set[str]) -> list[str]:
    syms = inv["symbols"]
    lines = [f"# Crypto breadth inventory — Plan §17 topic 21 ({inv['built_at']})",
             "",
             f"{len(syms)} Binance spot USDT bases with 1d history ≤ {inv['last_month']} "
             "(delisted included; stablecoins, leveraged tokens and wrapped pegs excluded). "
             "No signal evaluated.", ""]
    known = {b: m for b, m in syms.items() if b in expanded}
    lines.append(f"Check — the registered 52-name universe: {len(known)} found, "
                 f"{round(sum(pair_weeks(m['months'], IS_FIRST, IS_LAST) for m in known.values())):,} "
                 f"pair-weeks on {IS_FIRST} → {IS_LAST} (the card cites 11,000).")
    lines.append("")
    for label, sub in (("All spot USDT names", syms),
                       ("Names with a USDT perpetual (funding exists)",
                        {b: m for b, m in syms.items() if m["perp"]})):
        lines += [f"## {label}", "",
                  "| liquidity tier | names | pair-weeks, in-sample span | pair-weeks, full history | "
                  "median weekly sd | pair-weeks needed at that sd | supply ÷ need |",
                  "|---|---|---|---|---|---|---|"]
        for tier, floor in TIERS:
            t = {b: m for b, m in sub.items() if m["median_quote_vol_usd"] >= floor}
            if not t:
                continue
            is_pw = sum(pair_weeks(m["months"], IS_FIRST, IS_LAST) for m in t.values())
            full = sum(pair_weeks(m["months"], None, None) for m in t.values())
            sds = [m["daily_sd"] * math.sqrt(7) for m in t.values() if m["daily_sd"]]
            sd = median(sds) if sds else float("nan")
            need = needed(sd)
            lines.append(f"| {tier} | {len(t)} | {round(is_pw):,} | {round(full):,} | "
                         f"{sd:.1%} | {need:,} | {is_pw / need:.2f}× / {full / need:.2f}× |")
        lines.append("")
    lines += [f"Needed at the card's own sd ({CARD_SD:.0%}): {NEEDED_AT_CARD:,} pair-weeks. "
              "Liquidity and sd are each name's last 365 available days ≤ 2025-12, so a "
              "tier is today's label applied to all of a name's history.", ""]
    return lines


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", type=Path, default=None,
                    help="report a saved inventory instead of fetching")
    args = ap.parse_args()
    if args.json:
        inv, out_dir = json.loads(args.json.read_text()), args.json.parent
    else:
        inv = fetch()
        out_dir = ROOT / "runs" / f"crypto-breadth-inventory-{time.strftime('%Y%m%d-%H%M%S')}"
        out_dir.mkdir(parents=True)
        (out_dir / "inventory.json").write_text(json.dumps(inv, indent=1))
    from factory.universe import expanded
    lines = report(inv, set(expanded()))
    (out_dir / "report.md").write_text("\n".join(lines))
    print("\n".join(lines))
    print("report:", out_dir / "report.md")


if __name__ == "__main__":
    main()

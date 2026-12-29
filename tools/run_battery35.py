"""Plan §17 topic 35: topic 34's opening-range retest on Binance's US-stock
perpetuals (USD-M futures, 1-minute bars), 2026-01 -> 2026-11.

  uv run python tools/run_battery35.py --fetch     (once; outside the repo)
  uv run python tools/run_battery35.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_klines_1m_session as fetcher  # noqa: E402
import run_battery34 as b34  # noqa: E402

URL = ("https://data.binance.vision/data/futures/um/monthly/klines/"
       "{sym}/1m/{sym}-1m-{month}.zip")
DATA = Path.home() / "freqtrade-data" / "binance_um_1m_us_session"
FIRST_MONTH = {
    "TSLA": 1, "AMZN": 2, "MSTR": 2, "COIN": 2, "HOOD": 2, "PLTR": 2,
    "INTC": 2, "CRCL": 2, "NVDA": 3, "GOOGL": 3, "META": 3, "AAPL": 4,
    "MSFT": 4, "SPY": 4, "QQQ": 4, "AMD": 5, "NFLX": 6}
LAST_MONTH = 11
INDEX = ["SPY", "QQQ"]
HOLIDAYS_2026 = frozenset({
    "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25",
    "2026-06-19", "2026-07-03", "2026-09-07", "2026-11-26"})
FEE_SIDE = 0.0005


def fetch() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    gaps = {}
    for sym, first in FIRST_MONTH.items():
        months = [f"2026-{m:02d}" for m in range(first, LAST_MONTH + 1)]
        _, n, missing = fetcher.fetch(sym, DATA, months, URL)
        print(f"{sym}: {'kept, on disk' if n < 0 else n} missing={len(missing)}",
              flush=True)
        if missing:
            gaps[sym] = missing
    if gaps:
        (DATA / "missing.json").write_text(json.dumps(gaps, indent=1))


def settings() -> None:
    b34.configure(
        DATA=DATA, SPAN=("2026-01-01", "2026-11-30"), SEED=20261229,
        UNIVERSE=sorted(FIRST_MONTH), FEE_SIDE=FEE_SIDE,
        HOLIDAYS=HOLIDAYS_2026, TOPIC=35, BATTERY="topic35",
        CLASSES={"index": INDEX,
                 "single_names": sorted(set(FIRST_MONTH) - set(INDEX))})


if __name__ == "__main__":
    if sys.argv[1:] == ["--fetch"]:
        fetch()
    else:
        settings()
        sys.argv = sys.argv[:1]
        b34.main()

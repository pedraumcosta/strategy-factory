"""Fetch 1-minute spot klines for LEGACY_17, US-session rows only — Plan §17
topic 34's data fetch. Source: Binance Vision monthly spot 1m zips, months
2021-01 -> 2025-12 (nothing later is fetched: HARD_STOP's year end).

Only rows with 13:00 <= UTC time <= 21:05 are kept (09:30-16:00
America/New_York under both daylight regimes). Output, outside the repo:

  ~/freqtrade-data/binance_1m_us_session/<SYM>_USDT-1m.feather
      (date utc, open, high, low, close, volume)

A file already on disk is never overwritten. A missing month is recorded in
missing.json beside the feathers and not retried silently.

  uv run python tools/fetch_klines_1m_session.py
"""

from __future__ import annotations

import io
import json
import sys
import time
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from factory.universe import LEGACY_17  # noqa: E402

URL = ("https://data.binance.vision/data/spot/monthly/klines/"
       "{sym}/1m/{sym}-1m-{month}.zip")
OUT = Path.home() / "freqtrade-data" / "binance_1m_us_session"
COLS = ["date", "open", "high", "low", "close", "volume"]
MONTHS = [f"{y}-{m:02d}" for y in range(2021, 2026) for m in range(1, 13)]
KEEP_FROM, KEEP_TO = 13 * 60, 21 * 60 + 5     # minutes of the UTC day


def month_frame(sym: str, month: str, url_fmt: str = URL) -> pd.DataFrame | None:
    url = url_fmt.format(sym=sym, month=month)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                raw = r.read()
            break
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)
        except Exception:
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)
    z = zipfile.ZipFile(io.BytesIO(raw))
    with z.open(z.namelist()[0]) as fh:
        df = pd.read_csv(fh, header=None, usecols=range(6), names=COLS,
                         dtype=str)
    df = df[df["date"].str.strip().str.isdigit()]     # header line, newer files
    ts = df["date"].astype("int64")
    ts = ts.where(ts < 10 ** 14, ts // 1000)          # 2025+ in microseconds
    out = df[COLS[1:]].astype("float64")
    out.insert(0, "date", pd.to_datetime(ts, unit="ms", utc=True))
    minute = out["date"].dt.hour * 60 + out["date"].dt.minute
    return out[(minute >= KEEP_FROM) & (minute <= KEEP_TO)]


def fetch(sym: str, out: Path = OUT, months=MONTHS,
          url_fmt: str = URL) -> tuple[str, int, list[str]]:
    dest = out / f"{sym}_USDT-1m.feather"
    if dest.exists():
        return sym, -1, []
    pair = f"{sym}USDT"
    frames, missing = [], []
    for month in months:
        f = month_frame(pair, month, url_fmt)
        if f is None:
            missing.append(month)
        else:
            frames.append(f)
    df = (pd.concat(frames).drop_duplicates("date").sort_values("date")
          .reset_index(drop=True))
    df.to_feather(dest)
    return sym, len(df), missing


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    gaps = {}
    with ThreadPoolExecutor(4) as pool:
        for sym, n, missing in pool.map(fetch, LEGACY_17):
            print(f"{sym}: {'kept, on disk' if n < 0 else n} "
                  f"missing={len(missing)}", flush=True)
            if missing:
                gaps[sym] = missing
    if gaps:
        (OUT / "missing.json").write_text(json.dumps(gaps, indent=1))


if __name__ == "__main__":
    main()

"""Dependence-honest t-statistics for a daily IC series — Plan §17 topic 25.

The standing judge (factory/gates/factor.py) divides the daily-IC variance
by a month count summed over overlapping folds, and has no term for the
overlap of h-day forward returns. These three estimators read one span,
every date once. They report; they do not judge a candidate — the judge is
unchanged.
"""

from __future__ import annotations

import math
import statistics


def _clean(series) -> list[float]:
    return [float(x) for x in series if x == x]


def plain_t(xs: list[float]) -> float:
    n = len(xs)
    if n < 2:
        return float("nan")
    sd = statistics.stdev(xs)
    return statistics.fmean(xs) / (sd / math.sqrt(n)) if sd > 0 else float("nan")


def newey_west_t(series, lag: int) -> float:
    """mean / sqrt(LRV / n), LRV = g0 + 2 * sum_{k=1..lag} (1 - k/(lag+1)) g_k
    on the demeaned series (autocovariances with divisor n)."""
    xs = _clean(series)
    n = len(xs)
    if n < 2:
        return float("nan")
    lag = min(lag, n - 1)
    mean = statistics.fmean(xs)
    d = [x - mean for x in xs]
    lrv = sum(v * v for v in d) / n
    for k in range(1, lag + 1):
        g = sum(d[i] * d[i - k] for i in range(k, n)) / n
        lrv += 2 * (1 - k / (lag + 1)) * g
    return mean / math.sqrt(lrv / n) if lrv > 0 else float("nan")


def nonoverlap_t(series, step: int) -> dict:
    """The ordinary t on every `step`-th observation, at each offset."""
    xs = _clean(series)
    ts = [t for t in (plain_t(xs[k::step]) for k in range(step)) if t == t]
    if not ts:
        return {"median": float("nan"), "min": float("nan"),
                "max": float("nan"), "n_per_offset": 0}
    return {"median": statistics.median(ts), "min": min(ts), "max": max(ts),
            "n_per_offset": len(xs) // step}


def month_count_t(series, n_months: int) -> float:
    """The judge's own formula on one span: daily variance over the span's
    distinct month count — isolates the fold double-count."""
    xs = _clean(series)
    if len(xs) < 2 or n_months < 1:
        return float("nan")
    sd = statistics.stdev(xs)
    return statistics.fmean(xs) / (sd / math.sqrt(n_months)) if sd > 0 else float("nan")

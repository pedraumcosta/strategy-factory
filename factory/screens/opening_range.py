"""The opening-range retest as an event study — Plan §17 topic 34.

Rules are fixed in the registration; this module is their code. Everything
is written for a long. A short is the same code on mirrored prices
(`mirror`), so the two sides cannot drift apart.

One session is four float arrays (open, high, low, close) and `minute`, the
integer minutes since 09:30 America/New_York of each bar, ascending. Bars may
be missing; nothing is filled.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

TZ = "America/New_York"
OPEN_MIN = 9 * 60 + 30
SESSION_MIN = 390            # 09:30 .. 15:59
RANGE_BARS = 5               # 09:30 .. 09:34
CUTOFF_MIN = 150             # a rejection bar must have closed by 12:00
TARGET = 2.0
TARGETS = (1, 1.5, 2, 2.5, 3, 3.5, 4, 5, 6, 7, 8, 9, 10)


def mirror(o, h, l, c):
    """Prices reflected through zero: a short here is a long there."""
    return -o, -l, -h, -c


def sessions(df: pd.DataFrame):
    """Yield (day, minute, o, h, l, c) per Monday-Friday New York session.

    `df` has a tz-aware `date` column (bar open time) and OHLC floats."""
    local = df["date"].dt.tz_convert(TZ)
    minute = (local.dt.hour * 60 + local.dt.minute - OPEN_MIN).to_numpy()
    keep = (minute >= 0) & (minute < SESSION_MIN) & (local.dt.dayofweek < 5).to_numpy()
    day = local.dt.strftime("%Y-%m-%d").to_numpy()[keep]
    minute = minute[keep]
    o, h, l, c = (df[k].to_numpy(dtype=float)[keep]
                  for k in ("open", "high", "low", "close"))
    if len(day) == 0:
        return
    cuts = np.flatnonzero(day[1:] != day[:-1]) + 1
    starts = np.concatenate(([0], cuts))
    ends = np.concatenate((cuts, [len(day)]))
    for a, b in zip(starts, ends):
        yield day[a], minute[a:b], o[a:b], h[a:b], l[a:b], c[a:b]


def find_setup(minute, o, h, l, c, strict: bool = False) -> dict:
    """The day's setup, or {'skip': reason}. Returned prices are real
    (unmirrored); `side` is +1 long, -1 short; `entry_idx` indexes the bars."""
    n_range = int(np.searchsorted(minute, RANGE_BARS))
    if n_range < RANGE_BARS:
        return {"skip": "range_incomplete"}
    hi, lo = float(h[:n_range].max()), float(l[:n_range].min())
    if not hi > lo:
        return {"skip": "range_zero"}
    side, b = 0, -1
    for i in range(n_range, len(minute)):
        if c[i] > hi:
            side, b = 1, i
            break
        if c[i] < lo:
            side, b = -1, i
            break
    if side == 0:
        return {"skip": "no_breakout"}
    if side == 1:
        mo, mh, ml, mc, level, far = o, h, l, c, hi, lo
    else:
        mo, mh, ml, mc = mirror(o, h, l, c)
        level, far = -lo, -hi
    for i in range(b + 1, len(minute)):
        if minute[i] >= CUTOFF_MIN:
            return {"skip": "no_rejection_by_cutoff"}
        if mc[i] < far:
            return {"skip": "void_opposite_close"}
        if ml[i] <= level and mc[i] > level and mc[i] > mo[i]:
            if strict:
                wick = min(mo[i], mc[i]) - ml[i]
                if not wick >= 0.5 * (mh[i] - ml[i]):
                    continue
            if i + 1 >= len(minute):
                return {"skip": "no_bar_after_rejection"}
            entry, stop = float(mo[i + 1]), float(ml[i])
            risk = entry - stop
            if not risk > 0:
                return {"skip": "risk_not_positive"}
            return {"side": side, "entry_idx": i + 1, "entry": abs(entry),
                    "risk": risk, "range_high": hi, "range_low": lo}
    return {"skip": "no_rejection_by_cutoff"}


def resolve(o, h, l, c, entry_idx: int, side: int, entry: float, risk: float,
            target: float = TARGET) -> dict:
    """Walk the bars from the entry bar. Returns the result in R, its kind
    ('target' | 'stop' | 'time') and the excursions in R up to the exit."""
    if side == -1:
        o, h, l, c = mirror(o, h, l, c)
        entry = -entry
    stop, goal = entry - risk, entry + target * risk
    mfe = mae = 0.0
    for j in range(entry_idx, len(o)):
        if o[j] <= stop:
            return _out((o[j] - entry) / risk, "stop", mfe, max(mae, (entry - o[j]) / risk))
        if o[j] >= goal:
            return _out((o[j] - entry) / risk, "target", max(mfe, (o[j] - entry) / risk), mae)
        if l[j] <= stop:
            return _out(-1.0, "stop", max(mfe, (h[j] - entry) / risk), max(mae, 1.0),
                        both=bool(h[j] >= goal))
        if h[j] >= goal:
            return _out(target, "target", max(mfe, target), max(mae, (entry - l[j]) / risk))
        mfe = max(mfe, (h[j] - entry) / risk)
        mae = max(mae, (entry - l[j]) / risk)
    return _out((c[-1] - entry) / risk, "time", mfe, mae)


def _out(r, kind, mfe, mae, both=False):
    """`both`: the exit bar reached the stop and the target; booked as the stop."""
    return {"r": float(r), "kind": kind, "mfe": float(mfe), "mae": float(mae),
            "both": both}


def excess(r_side: float, r_other: float) -> float:
    """A side's result over the zero-information baseline at the same entry
    (the average of the two sides): half the difference between them."""
    return 0.5 * (r_side - r_other)


def oracle_side(c, entry: float) -> int:
    """ORACLE arm: the sign of (last close of the session - entry)."""
    return 1 if c[-1] >= entry else -1


def day_stats(days, values) -> dict:
    """Mean and t over daily means: each day is one observation."""
    s = pd.Series(np.asarray(values, dtype=float), index=np.asarray(days))
    daily = s.groupby(level=0).mean()
    n = int(len(daily))
    if n < 2:
        return {"n_days": n, "n_trades": int(len(s)), "mean_daily": None, "t": None}
    sd = float(daily.std(ddof=1))
    mean = float(daily.mean())
    t = mean / (sd / math.sqrt(n)) if sd > 0 else None
    return {"n_days": n, "n_trades": int(len(s)),
            "mean_daily": round(mean, 5),
            "mean_trade": round(float(s.mean()), 5),
            "t": None if t is None else round(t, 2)}


def day_clustered_rate(days, hits) -> dict:
    """A share of trades and its standard error with days as clusters
    (ratio estimator: sum of hits over sum of counts, linearised)."""
    f = pd.DataFrame({"d": np.asarray(days), "x": np.asarray(hits, dtype=float)})
    g = f.groupby("d")["x"].agg(["sum", "count"])
    n, tot = len(g), g["count"].sum()
    p = float(g["sum"].sum() / tot)
    resid = g["sum"] - p * g["count"]
    se = float(math.sqrt(n / (n - 1) * (resid ** 2).sum()) / tot) if n > 1 else None
    return {"rate": round(p, 4), "se": None if se is None else round(se, 4),
            "n_trades": int(tot), "n_days": int(n)}

"""The Carver book simulator — Plan §17 topic 18.

The research loop for a continuously held, volatility-targeted book: the
chain of `U2 Carver Digest.md` (forecast scale and cap, combination with a
diversification multiplier, volatility targeting, instrument weights, the
no-trade band, costs) as one registered convention with a-priori constants
— nothing here is estimated from the data it is run on.

It takes a wide daily-RETURNS panel, never price levels, so a universe
whose levels are not level-safe (back-adjusted futures) enters on the same
footing as crypto; the caller owns how a return is formed. Raw forecasts
come from the caller too (the DSL, or a fixture).

Accounting is Carver's: capital is fixed, so every figure is a fraction of
capital and returns are not compounded. The weight held at t is decided
from rows <= t and earns the t -> t+1 return.

Running this module is not by itself a trial; a battery that judges a
candidate with it is, and needs its own registration.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

FORECAST_AVG = 10.0       # the long-run average absolute forecast
FORECAST_CAP = 20.0
MULTIPLIER_CAP = 2.5      # FDM and IDM alike


@dataclass(frozen=True)
class BookSpec:
    vol_target_annual: float = 0.12
    ann_factor: int = 365
    vol_span: int = 36
    vol_min_periods: int = 10
    vol_floor_annual: float = 0.10
    fdm: float = 1.0
    idm: float = 1.0
    buffer: float = 0.10          # band half-width, as a share of the average position
    cost_per_side: float = 0.001  # fraction of traded notional
    long_only: bool = False


def diversification_multiplier(weights, corr) -> float:
    """1 / sqrt(W·H·Wᵀ), negative correlations floored at zero, capped."""
    import numpy as np

    w = np.asarray(weights, dtype=float)
    h = np.clip(np.asarray(corr, dtype=float), 0.0, None)
    var = float(w @ h @ w)
    if var <= 0:
        return MULTIPLIER_CAP
    return min(1.0 / math.sqrt(var), MULTIPLIER_CAP)


def combined_forecast(raw: dict, scalars: dict, weights: dict, spec: BookSpec):
    """Scale and cap each rule, combine, apply the FDM, cap again. A date
    with any rule missing has no forecast."""
    total = None
    for rule, frame in raw.items():
        scaled = (frame * scalars[rule]).clip(-FORECAST_CAP, FORECAST_CAP)
        part = scaled * weights[rule]
        total = part if total is None else total + part
    out = (total * spec.fdm).clip(-FORECAST_CAP, FORECAST_CAP)
    return out.clip(lower=0.0) if spec.long_only else out


def annual_vol(returns, spec: BookSpec):
    sigma = returns.ewm(span=spec.vol_span, min_periods=spec.vol_min_periods).std()
    return (sigma * math.sqrt(spec.ann_factor)).clip(lower=spec.vol_floor_annual)


def target_weights(forecast, returns, spec: BookSpec, sigma=None):
    """(target, average_position): notional weights as fractions of capital.
    average_position is the weight at a forecast of 10 — the band's unit.
    `sigma` replaces the registered annualized vol estimate with the
    caller's own panel (an oracle comparison; a universe with its own
    convention)."""
    if sigma is None:
        sigma = annual_vol(returns, spec)
    valid = forecast.notna() & sigma.notna()
    n = valid.sum(axis=1)
    avg = (spec.vol_target_annual / sigma).div(n.where(n > 0), axis=0) * spec.idm
    avg = avg.where(valid)
    return avg * forecast / FORECAST_AVG, avg


def simulate(forecast, returns, spec: BookSpec, sigma=None,
             cost_per_side=None, holding_cost=None, fill_delay: int = 0) -> dict:
    """Run the book. Returns {"daily": DataFrame[gross, cost, net, turnover,
    exposure], "held": DataFrame of held weights}. `cost_per_side`, a
    dates × names panel of per-side cost fractions, replaces the spec's
    single rate (a universe whose instruments cost differently).
    `holding_cost`, a same-shaped panel, is a daily charge per unit of
    held notional (futures rolls). `fill_delay` is in rows: the weight
    held from row t is the one decided on rows <= t - fill_delay (Plan
    §17 topic 20)."""
    import numpy as np
    import pandas as pd

    target, avg = target_weights(forecast, returns, spec, sigma)
    if fill_delay:
        target, avg = target.shift(fill_delay), avg.shift(fill_delay)
    tgt = target.fillna(0.0).to_numpy()
    band = (avg.fillna(0.0) * spec.buffer).to_numpy()
    ret = returns.reindex_like(target).fillna(0.0).to_numpy()

    if cost_per_side is None:
        rate = np.full(tgt.shape, spec.cost_per_side)
    else:
        rate = cost_per_side.reindex_like(target).fillna(0.0).to_numpy()
    carry_rate = (None if holding_cost is None
                  else holding_cost.reindex_like(target).fillna(0.0).to_numpy())

    days, names = tgt.shape
    held = np.zeros((days, names))
    traded = np.zeros(days)
    paid = np.zeros(days)
    prev = np.zeros(names)
    for t in range(days):
        drifted = prev * (1.0 + ret[t])
        new = np.clip(drifted, tgt[t] - band[t], tgt[t] + band[t])
        moved = np.abs(new - drifted)
        traded[t] = moved.sum()
        paid[t] = (moved * rate[t]).sum()
        if carry_rate is not None:
            paid[t] += (np.abs(new) * carry_rate[t]).sum()
        held[t] = prev = new

    held_df = pd.DataFrame(held, index=target.index, columns=target.columns)
    gross = (held_df.shift(1) * returns.reindex_like(target)).sum(axis=1)
    turnover = pd.Series(traded, index=target.index)
    cost = pd.Series(paid, index=target.index).shift(1).fillna(0.0)
    daily = pd.DataFrame({"gross": gross, "cost": cost, "net": gross - cost,
                          "turnover": turnover,
                          "exposure": held_df.abs().sum(axis=1)})
    return {"daily": daily, "held": held_df}


def book_stats(series, ann_factor: int) -> dict | None:
    """Mean, t and annualized Sharpe of a daily fraction-of-capital series."""
    s = series.dropna()
    if len(s) < 2:
        return None
    mean, std = float(s.mean()), float(s.std())
    if std <= 0:
        return None
    return {"n_days": len(s),
            "t": round(mean / (std / math.sqrt(len(s))), 2),
            "sr_ann": round(mean / std * math.sqrt(ann_factor), 3),
            "vol_ann": round(std * math.sqrt(ann_factor), 4),
            "mean_ann": round(mean * ann_factor, 4)}

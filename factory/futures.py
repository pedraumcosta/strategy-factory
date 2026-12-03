"""The shipped-futures universe — Plan §17 topic 19.

Loader, vetting and the registered Carver rule forecasts for
`futures-pst-shipped`: the continuous-futures CSVs inside the pysystemtrade
clone, read as DATA by path. Nothing of that (GPL-3) project is imported
or copied; the arithmetic below is written from `U2 Carver Digest.md`.

Every panel here is non-level-safe (a back-adjusted price can be negative),
so nothing divides by or compares a level: returns are an adjusted-price
change over the current-contract price, and the rules are price
differences over a price-difference volatility.

The holdout is enforced at the seam: `load` stops at HARD_STOP unless a
caller passes another date, and no battery in this repo does.
"""

from __future__ import annotations

from pathlib import Path

from factory.universe import PanelSpec, UniverseDescriptor

HARD_STOP = "2019-12-31"          # 2020-01-01 → 2024-03-28 is the holdout
IS_START = "2000-01-01"
FOLDS = [("1", "2000-01-01", "2004-12-31"), ("2", "2005-01-01", "2009-12-31"),
         ("3", "2010-01-01", "2014-12-31"), ("4", "2015-01-01", "2019-12-31")]
ANN_FACTOR = 256
MAX_ABS_RETURN = 0.5
MIN_IS_DAYS = 2560
DUPLICATE_CORR = 0.97
DUPLICATE_MIN_DAYS = 250
VOL_SPAN = 36
VOL_MIN_PERIODS = 10

EWMAC_SCALARS = {(2, 8): 10.6, (4, 16): 7.5, (8, 32): 5.3,
                 (16, 64): 3.75, (32, 128): 2.65, (64, 256): 1.87}
CARRY_SCALAR = 30.0
FDM_EWMAC_SET = 1.095             # flat 0.8 correlation across six speeds
FDM_TREND_CARRY = 1.265           # correlation 0.25, two styles
FORECAST_CAP = 20.0

# Plan §17 topic 20 — the net-of-costs registration
MAX_SR_COST_PER_TRADE = 0.01      # the instrument cost filter
SPEED_LIMIT_SR = 0.13             # annual SR a rule variation may spend
CARRY_SMOOTH_SPAN = 90
TREND_CORR = 0.8                  # flat, across EWMAC speeds
DEFAULT_ROLLS_PER_YEAR = 4


def descriptor(symbols) -> UniverseDescriptor:
    spec = PanelSpec("business-day close at t, known at t", level_safe=False)
    return UniverseDescriptor(name="futures-pst-shipped", symbols=tuple(symbols),
                              panels={"adj": spec, "price": spec},
                              calendar="business", ann_factor=ANN_FACTOR,
                              taker_cost_bps=float("nan"))


def _year_fraction(contract):
    return (contract // 10000) + ((contract % 10000) // 100) / 12.0


def load_instrument(data_dir: Path, code: str, hard_stop: str = HARD_STOP):
    """One instrument on its own observed days: adj, price, returns and the
    annualized roll (carried forward), or None when it has no usable data."""
    import pandas as pd

    adj_path = data_dir / "adjusted_prices_csv" / f"{code}.csv"
    mult_path = data_dir / "multiple_prices_csv" / f"{code}.csv"
    if not (adj_path.exists() and mult_path.exists()):
        return None
    adj = (pd.read_csv(adj_path, index_col=0, parse_dates=True).iloc[:, 0]
           .resample("1B").last().loc[:hard_stop].dropna())
    if len(adj) < 2:
        return None
    mult = (pd.read_csv(mult_path, index_col=0, parse_dates=True)
            .resample("1B").last().loc[:hard_stop])
    price = mult["PRICE"].ffill().reindex(adj.index)
    denom = price.shift(1)
    ret = adj.diff() / denom.where(denom > 0)
    ret = ret.where(ret.abs() < MAX_ABS_RETURN)

    gap = (_year_fraction(mult["CARRY_CONTRACT"])
           - _year_fraction(mult["PRICE_CONTRACT"]))
    floor = 1.0 / 365.25
    gap = gap.where(gap.abs() >= floor, floor * gap.apply(lambda g: -1.0 if g < 0 else 1.0))
    roll = ((mult["PRICE"] - mult["CARRY"]) / gap)
    roll = roll.where((mult["PRICE"] - mult["CARRY"]) != 0)
    roll = roll.ffill().reindex(adj.index)
    return pd.DataFrame({"adj": adj, "price": price, "ret": ret, "roll": roll})


def vet(frames: dict) -> tuple[dict, dict]:
    """The registered vetting: history floor, then the duplicate rule.
    Returns (kept frames, {dropped code: reason})."""
    import pandas as pd

    dropped, days = {}, {}
    for code, df in frames.items():
        n = int(df["ret"].loc[IS_START:].notna().sum())
        if n < MIN_IS_DAYS:
            dropped[code] = f"history {n} < {MIN_IS_DAYS}"
        else:
            days[code] = n
    order = sorted(days, key=lambda c: (-days[c], c))
    rets = pd.DataFrame({c: frames[c]["ret"] for c in order})
    corr = rets.corr(min_periods=DUPLICATE_MIN_DAYS)
    kept: list[str] = []
    for code in order:
        twin = next((k for k in kept if corr.at[code, k] > DUPLICATE_CORR), None)
        if twin is None:
            kept.append(code)
        else:
            dropped[code] = f"duplicate of {twin} (corr {corr.at[code, twin]:.3f})"
    return {c: frames[c] for c in kept}, dropped


def load(data_dir: Path, hard_stop: str = HARD_STOP) -> dict:
    """The vetted universe: {"frames", "dropped", "returns", "descriptor"}.
    `returns` is the wide panel under convention (a): zero on an in-life
    day without a price, absent outside the instrument's life."""
    codes = sorted(p.stem for p in (data_dir / "adjusted_prices_csv").glob("*.csv"))
    raw = {}
    for code in codes:
        df = load_instrument(data_dir, code, hard_stop)
        if df is not None:
            raw[code] = df
    frames, dropped = vet(raw)
    return {"frames": frames, "dropped": dropped,
            "returns": panel(frames, "ret", fill=0.0),
            "observed_returns": panel(frames, "ret"),
            "descriptor": descriptor(frames)}


def panel(frames: dict, column_or_series, fill=None, carry_forward=False):
    """Per-instrument series -> wide business-day panel, bounded to each
    instrument's life. `column_or_series` is a column name or a dict of
    per-instrument series on that instrument's observed days."""
    import pandas as pd

    cols = {}
    for code, df in frames.items():
        s = (df[column_or_series] if isinstance(column_or_series, str)
             else column_or_series[code])
        cols[code] = s
    wide = pd.DataFrame(cols).sort_index()
    wide = wide.reindex(pd.bdate_range(wide.index[0], wide.index[-1]))
    for code, df in frames.items():
        first, last = df.index[0], df.index[-1]
        col = wide[code]
        inside = (wide.index >= first) & (wide.index <= last)
        if carry_forward:
            col = col.ffill()
        if fill is not None:
            col = col.fillna(fill)
        wide[code] = col.where(inside)
    return wide


def price_vol(adj):
    return adj.diff().ewm(span=VOL_SPAN, min_periods=VOL_MIN_PERIODS).std()


def _capped(raw, scalar):
    return (raw * scalar).clip(-FORECAST_CAP, FORECAST_CAP)


def ewmac(df, fast: int, slow: int):
    adj = df["adj"]
    raw = (adj.ewm(span=fast, min_periods=1).mean()
           - adj.ewm(span=slow, min_periods=1).mean()) / price_vol(adj)
    return _capped(raw, EWMAC_SCALARS[(fast, slow)])


def ewmac_set(df):
    total = sum(ewmac(df, f, s) for f, s in EWMAC_SCALARS) / len(EWMAC_SCALARS)
    return (total * FDM_EWMAC_SET).clip(-FORECAST_CAP, FORECAST_CAP)


def carry(df):
    raw = df["roll"] / (price_vol(df["adj"]) * ANN_FACTOR ** 0.5)
    return _capped(raw, CARRY_SCALAR)


def trend_carry(df):
    total = 0.5 * ewmac_set(df) + 0.5 * carry(df)
    return (total * FDM_TREND_CARRY).clip(-FORECAST_CAP, FORECAST_CAP)


TRIALS = {
    "ewmac_16_64": lambda df: ewmac(df, 16, 64),
    "ewmac_set": ewmac_set,
    "carry": carry,
    "trend_carry": trend_carry,
}
FDM = {"ewmac_16_64": 1.0, "ewmac_set": FDM_EWMAC_SET, "carry": 1.0,
       "trend_carry": FDM_TREND_CARRY}


def forecast_panel(frames: dict, trial: str):
    """The trial's forecast as a wide panel, carried through in-life
    holidays (convention a)."""
    rule = TRIALS[trial]
    return panel(frames, {c: rule(df) for c, df in frames.items()},
                 carry_forward=True)


def cost_panel(data_dir: Path, frames: dict):
    """Per-side cost as a fraction of notional: (spread cost + per-block
    commission / point size) / current-contract price."""
    import pandas as pd

    cfg = pd.read_csv(data_dir / "csvconfig" / "instrumentconfig.csv").set_index("Instrument")
    spread = pd.read_csv(data_dir / "csvconfig" / "spreadcosts.csv").set_index("Instrument")["SpreadCost"]
    series = {}
    for code, df in frames.items():
        points = float(spread.get(code, 0.0) or 0.0)
        if code in cfg.index:
            points += float(cfg.at[code, "PerBlock"]) / float(cfg.at[code, "Pointsize"])
        price = df["price"].where(df["price"] > 0)
        series[code] = points / price
    return panel(frames, series, carry_forward=True)


# --- Plan §17 topic 20: Carver's cost discipline -----------------------------
# The cost filter, the speed limit, smoothed carry and the roll holding cost.
# All of it is measured without a return forecast being scored: a cost in SR
# units is a property of the instrument, a turnover a property of the filter.

VARIATIONS = [f"ewmac_{f}_{s}" for f, s in EWMAC_SCALARS] + ["carry"]


def carry_smooth(df):
    raw = df["roll"] / (price_vol(df["adj"]) * ANN_FACTOR ** 0.5)
    return _capped(raw.ewm(span=CARRY_SMOOTH_SPAN, min_periods=1).mean(),
                   CARRY_SCALAR)


def variation(df, name: str):
    if name == "carry":
        return carry_smooth(df)
    _, fast, slow = name.split("_")
    return ewmac(df, int(fast), int(slow))


def sr_cost_per_trade(frames: dict, costs) -> dict:
    """{code: median in-sample (per-side cost fraction / annualized sigma)}."""
    out = {}
    for code, df in frames.items():
        sigma = (df["ret"].ewm(span=VOL_SPAN, min_periods=VOL_MIN_PERIODS).std()
                 * ANN_FACTOR ** 0.5)
        cost = costs[code].reindex(df.index)
        ratio = (cost / sigma.where(sigma > 0)).loc[IS_START:HARD_STOP]
        out[code] = float(ratio.median())
    return out


def cost_filter(frames: dict, sr_cost: dict) -> tuple[dict, dict]:
    """(kept frames, {dropped code: SR cost}). A missing cost drops too."""
    kept, dropped = {}, {}
    for code, df in frames.items():
        c = sr_cost.get(code, float("nan"))
        if c <= MAX_SR_COST_PER_TRADE:
            kept[code] = df
        else:
            dropped[code] = c
    return kept, dropped


def forecast_turnover(frames: dict) -> dict:
    """{variation: annual forecast turnover}, averaged across instruments on
    in-sample days: 256 x mean |change in forecast| / 20."""
    out = {}
    for name in VARIATIONS:
        per = []
        for df in frames.values():
            step = variation(df, name).diff().abs().loc[IS_START:HARD_STOP]
            if step.notna().sum():
                per.append(float(step.mean()) * ANN_FACTOR / (2 * 10.0))
        out[name] = sum(per) / len(per) if per else float("nan")
    return out


def allowed_variations(sr_cost: dict, turnover: dict) -> dict:
    """{code: [variations under the speed limit]}."""
    return {code: [v for v in VARIATIONS if turnover[v] * c <= SPEED_LIMIT_SR]
            for code, c in sr_cost.items()}


def trend_fdm(n: int) -> float:
    return 1.0 / ((1.0 + TREND_CORR * (n - 1)) / n) ** 0.5


def net_forecast(df, trial: str, allowed: list):
    """The topic-20 forecast of one instrument, or None when the speed limit
    leaves the trial no rule on it."""
    speeds = [v for v in allowed if v != "carry"]
    has_carry = "carry" in allowed

    def trend():
        total = sum(variation(df, v) for v in speeds) / len(speeds)
        return (total * trend_fdm(len(speeds))).clip(-FORECAST_CAP, FORECAST_CAP)

    if trial == "ewmac_16_64":
        return variation(df, "ewmac_16_64") if "ewmac_16_64" in speeds else None
    if trial == "ewmac_set":
        return trend() if speeds else None
    if trial == "carry":
        return carry_smooth(df) if has_carry else None
    if trial == "trend_carry":
        if speeds and has_carry:
            total = 0.5 * trend() + 0.5 * carry_smooth(df)
            return (total * FDM_TREND_CARRY).clip(-FORECAST_CAP, FORECAST_CAP)
        if speeds:
            return trend()
        return carry_smooth(df) if has_carry else None
    raise KeyError(trial)


def net_forecast_panel(frames: dict, trial: str, allowed: dict):
    """(wide forecast panel, the frames it covers)."""
    series = {c: net_forecast(df, trial, allowed[c]) for c, df in frames.items()}
    used = {c: frames[c] for c, s in series.items() if s is not None}
    return panel(used, {c: series[c] for c in used}, carry_forward=True), used


def rolls_per_year(data_dir: Path, codes) -> dict:
    import pandas as pd

    cfg = pd.read_csv(data_dir / "csvconfig" / "rollconfig.csv").set_index("Instrument")
    return {c: (len(str(cfg.at[c, "HoldRollCycle"])) if c in cfg.index
                else DEFAULT_ROLLS_PER_YEAR) for c in codes}


def holding_cost_panel(costs, rolls: dict):
    """Daily charge per unit of held notional: two sides per roll."""
    import pandas as pd

    per_year = pd.Series({c: rolls[c] for c in costs.columns})
    return costs * 2.0 * per_year / ANN_FACTOR


def load_frozen(data_dir: Path, codes, hard_stop: str = HARD_STOP) -> dict:
    """Frames for a universe fixed elsewhere — no vetting is re-run, so a
    later `hard_stop` cannot change membership (Plan §17 topic 22)."""
    frames = {}
    for code in codes:
        df = load_instrument(data_dir, code, hard_stop)
        if df is None:
            raise ValueError(f"frozen instrument {code} has no data")
        frames[code] = df
    return frames

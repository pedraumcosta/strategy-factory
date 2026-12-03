"""Plan §17 topic 18: the feasibility arithmetic on a cross-asset futures
universe — the first recomputation topic 16 called for ("if the factory
ever expands venues, this arithmetic is the first thing to recompute").

Reads the futures CSVs that ship inside the pysystemtrade clone, as DATA,
by path: nothing is imported from that (GPL-3) project and nothing of it
is copied here. Evaluates NO signal — not a ledger trial.

Returns: a back-adjusted series is returns-safe, not level-safe (it can be
negative), so the daily return is the adjusted price CHANGE over the
previous day's current-contract price, on a business-day index:

    r_t = (adj_t - adj_{t-1}) / price_{t-1}

  uv run python tools/futures_feasibility.py --data <.../data/futures>
  uv run python tools/futures_feasibility.py --data <...> --json out.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from factory.screens.feasibility import feasibility_from_returns

ANN_FACTOR = 256          # business days; the futures calendar
MAX_ABS_RETURN = 0.5      # beyond this a daily move is a data/denominator artefact
WINDOWS = [("full span", None, None), ("2000 onward", "2000-01-01", None),
           ("last 10y", "2014-04-01", None),
           ("crypto-comparable", "2021-01-01", None)]


def load_returns(data_dir: Path):
    import pandas as pd

    cols = {}
    for adj_path in sorted((data_dir / "adjusted_prices_csv").glob("*.csv")):
        mult_path = data_dir / "multiple_prices_csv" / adj_path.name
        if not mult_path.exists():
            continue
        adj = pd.read_csv(adj_path, index_col=0, parse_dates=True).iloc[:, 0]
        px = pd.read_csv(mult_path, index_col=0, parse_dates=True)["PRICE"]
        adj = adj.resample("1B").last()
        px = px.resample("1B").last().ffill()
        denom = px.shift(1).reindex(adj.index)
        r = adj.diff() / denom.where(denom > 0)
        cols[adj_path.stem] = r.where(r.abs() < MAX_ABS_RETURN)
    return pd.DataFrame(cols).sort_index()


def asset_classes(data_dir: Path) -> dict:
    import pandas as pd

    cfg = pd.read_csv(data_dir / "csvconfig" / "instrumentconfig.csv")
    return dict(zip(cfg["Instrument"], cfg["AssetClass"]))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True,
                    help="pysystemtrade's data/futures directory")
    ap.add_argument("--json", type=Path, default=None)
    args = ap.parse_args()

    returns = load_returns(args.data)
    classes = asset_classes(args.data)
    counts: dict = {}
    for name in returns.columns:
        counts[classes.get(name, "?")] = counts.get(classes.get(name, "?"), 0) + 1

    card = {"universe": "pysystemtrade shipped futures",
            "n_instruments": returns.shape[1],
            "span": [str(returns.index[0].date()), str(returns.index[-1].date())],
            "asset_classes": counts, "windows": []}
    print(f"universe: {returns.shape[1]} futures instruments, "
          f"{card['span'][0]}..{card['span'][1]}")
    print("asset classes: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    for label, start, end in WINDOWS:
        w = feasibility_from_returns(returns.loc[start:end],
                                     ann_factor=ANN_FACTOR)["pooled"]
        if not w:
            continue
        card["windows"].append({"window": label, **w})
        pr = (f"  PR {w['participation_ratio']} ({w['pr_names']} names) "
              f"-> sr_min {w['sr_min_pr']}" if "participation_ratio" in w else "")
        print(f"{label:>18}: {w['years']}y  names {w['n_corr_names']}  "
              f"rho_bar {w['rho_bar']}  n_eff {w['n_eff']} -> sr_min {w['sr_min']}{pr}")
    print("\nCaveats: the set includes duplicate contracts (micro/mini of one"
          "\nmarket), and names enter at different dates, so `years` is the"
          "\nwindow's span, not every name's history. No signal was evaluated.")

    if args.json:
        args.json.write_text(json.dumps(card, indent=2))
        print(f"\nwrote {args.json}")


if __name__ == "__main__":
    main()

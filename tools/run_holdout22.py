"""Plan §17 topic 22: the futures holdout read — `trend_carry`, frozen as
topic 20 ran it, judged ONCE on 2020-01-01 -> 2024-03-28.

  uv run python tools/run_holdout22.py --data <.../data/futures> --dry-run
      the frozen path stopped at 2019-12-31; must reproduce topic 20.
      Reads no holdout, spends nothing.
  uv run factory approve <run-id> hg2b          (the human's signature)
  uv run python tools/run_holdout22.py --data <.../data/futures>
      verifies the signature, records the spend, then reads the window.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_battery import LEDGER, ROOT  # noqa: E402

from factory import futures  # noqa: E402
from factory.ledgers import holdout  # noqa: E402
from factory.screens.book import BookSpec  # noqa: E402
from factory.screens.ts_screen import run_net_book_screen, window_stats  # noqa: E402

TRIAL = "trend_carry"
SOURCE_RUN = "battery-topic20-20261203-134744"
RUN_ID_FILE = ROOT / "ledgers" / "holdout_futures_run.txt"
HOLDOUT_LEDGER = ROOT / "ledgers" / "holdout_futures.json"
WINDOW = "20200101-20240328"
HOLDOUT = ("2020-01-01", "2024-03-28")
IS_SPAN = (futures.IS_START, futures.HARD_STOP)
IS_SR_NET = 1.112
CARVER = dict(vol_target_annual=0.20, ann_factor=futures.ANN_FACTOR,
              idm=2.5, vol_floor_annual=0.005)
T_CONFIRM = 2.0


def frozen() -> dict:
    src = json.loads((ROOT / "runs" / SOURCE_RUN / "results.json").read_text())
    return src["universe"]["allowed"]


def run_book(data_dir: Path, allowed: dict, hard_stop: str, span) -> dict:
    frames = futures.load_frozen(data_dir, sorted(allowed), hard_stop)
    fc, used = futures.net_forecast_panel(frames, TRIAL, allowed)
    cols = list(used)
    rets = futures.panel(used, "ret", fill=0.0)
    costs = futures.cost_panel(data_dir, used)
    hold = futures.holding_cost_panel(costs, futures.rolls_per_year(data_dir, cols))
    r = run_net_book_screen(TRIAL, fc, rets, BookSpec(buffer=0.10, **CARVER),
                            [("window", span[0], span[1])], cost_per_side=costs,
                            holding_cost=hold, fill_delay=1)
    r["n_live"] = int(rets.loc[span[0]:span[1]].notna().any().sum())
    return r


def verdict(pooled: dict | None) -> str:
    if not pooled:
        return "UNREADABLE"
    if pooled["t"] >= T_CONFIRM:
        return "CONFIRMED"
    return "REFUTED" if pooled["sr_ann"] <= 0 else "INCONCLUSIVE"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    allowed = frozen()

    if args.dry_run:
        r = run_book(args.data, allowed, futures.HARD_STOP, IS_SPAN)
        got = r["book"]["sr_net"]
        print(f"frozen path, in-sample: net SR {got} (topic 20: {IS_SR_NET}), "
              f"{r['n_live']} instruments")
        assert abs(got - IS_SR_NET) < 1e-9, "frozen path does not reproduce topic 20"
        print("reproduced. No holdout was read.")
        return

    run_dir = ROOT / "runs" / RUN_ID_FILE.read_text().strip()
    # spend() verifies the HG2b signature and refuses a spent window; the
    # spend is on the ledger before a single holdout row is loaded
    holdout.spend(HOLDOUT_LEDGER, WINDOW, run_dir)
    print(f"holdout {WINDOW} spent by {run_dir.name}; reading.")

    r = run_book(args.data, allowed, HOLDOUT[1], HOLDOUT)
    daily = r.pop("daily").loc[HOLDOUT[0]:HOLDOUT[1]]
    pooled = r["pooled"].get(TRIAL)
    v = verdict(pooled) if r["calibration_valid"] else "VOID (calibration invalid)"
    cum = daily["net"].cumsum()
    by_year = {str(y): round(float(g.sum()), 4)
               for y, g in daily["net"].groupby(daily.index.year)}
    out = {"verdict": v, "window": HOLDOUT, "pooled": r["pooled"],
           "calibration_valid": r["calibration_valid"], "book": r["book"],
           "n_live": r["n_live"], "net_return_by_year": by_year,
           "max_drawdown": round(float((cum - cum.cummax()).min()), 4),
           "gross": window_stats(daily["gross"], *HOLDOUT, futures.ANN_FACTOR),
           "in_sample_sr_net": IS_SR_NET}

    from factory.ledgers import trials
    trials.append(LEDGER, "holdout_read", run_dir.name,
                  {"factor": TRIAL, "battery": "topic22", "window": WINDOW,
                   "design": r["design"], "verdict": v,
                   "calibration_valid": r["calibration_valid"]})
    (run_dir / "holdout_result.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()

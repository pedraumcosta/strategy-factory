"""Plan §17 topic 20: the Carver book net of costs — the four topic-19
books on the cost-filtered universe, with the speed limit, smoothed carry,
a one-day fill delay and roll holding costs, judged on NET returns,
in-sample 2000-2019. The holdout (2020 onward) is not read. Zero LLM spend.

  uv run python tools/run_battery20.py --data <.../data/futures> --vet-only
  uv run python tools/run_battery20.py --data <.../data/futures>
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_battery import LEDGER, ROOT  # noqa: E402

from factory import futures  # noqa: E402
from factory.screens.book import BookSpec  # noqa: E402
from factory.screens.feasibility import (assert_feasible,  # noqa: E402
                                         feasibility_from_returns)
from factory.screens.ts_screen import run_net_book_screen  # noqa: E402

PRIOR_SR = 0.2
SPAN = (futures.IS_START, futures.HARD_STOP)
CARVER = dict(vol_target_annual=0.20, ann_factor=futures.ANN_FACTOR,
              idm=2.5, vol_floor_annual=0.005)
FILL_DELAY = 1
TRIALS = ["ewmac_16_64", "ewmac_set", "carry", "trend_carry"]


def main() -> None:
    import pandas as pd

    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--vet-only", action="store_true",
                    help="universe, costs, turnover and feasibility only; "
                         "scores no forecast")
    args = ap.parse_args()

    uni = futures.load(args.data)
    costs = futures.cost_panel(args.data, uni["frames"])
    sr_cost = futures.sr_cost_per_trade(uni["frames"], costs)
    spread = pd.read_csv(args.data / "csvconfig" / "spreadcosts.csv") \
        .set_index("Instrument")["SpreadCost"]
    no_spread = [c for c in uni["frames"]
                 if c not in spread.index or not spread[c] > 0]
    for code in no_spread:          # cost unknown: dropped, never traded free
        sr_cost[code] = float("nan")
    turnover = futures.forecast_turnover(uni["frames"])
    frames, dropped = futures.cost_filter(uni["frames"], sr_cost)
    allowed = futures.allowed_variations({c: sr_cost[c] for c in frames}, turnover)

    returns = futures.panel(frames, "ret", fill=0.0)
    card = feasibility_from_returns(
        futures.panel(frames, "ret").loc[SPAN[0]:SPAN[1]],
        futures.FOLDS, futures.ANN_FACTOR)
    p = card["pooled"]
    kept_count = {v: sum(v in a for a in allowed.values()) for v in futures.VARIATIONS}
    print(f"cost filter: {len(frames)} of {len(uni['frames'])} instruments kept "
          f"(dropped {len(dropped)}, of which no spread on file: {no_spread})")
    print("forecast turnover/yr:", {k: round(v, 1) for k, v in turnover.items()})
    print("instruments per variation under the speed limit:", kept_count)
    print(f"in-sample {SPAN[0]}..{SPAN[1]}: rho_bar {p['rho_bar']}  "
          f"n_eff {p['n_eff']}  sr_min {p['sr_min']}"
          f"  (by participation ratio {p.get('sr_min_pr')})")
    assert_feasible(PRIOR_SR, p["sr_min"])
    print(f"feasible: prior {PRIOR_SR} >= floor {p['sr_min']}")
    if args.vet_only:
        print("kept:", " ".join(sorted(frames)))
        return

    from factory.ledgers import trials

    hold = futures.holding_cost_panel(
        costs[list(frames)], futures.rolls_per_year(args.data, frames))
    calibration = (returns, costs[list(frames)], hold)
    results: dict = {}
    for name in TRIALS:
        fc, used = futures.net_forecast_panel(frames, name, allowed)
        cols = list(used)
        rets = futures.panel(used, "ret", fill=0.0)
        book = {}
        for label, buffer in (("band_10pct", 0.10), ("no_band", 0.0)):
            r = run_net_book_screen(name, fc, rets, BookSpec(buffer=buffer, **CARVER),
                                    futures.FOLDS, cost_per_side=costs[cols],
                                    holding_cost=hold[cols], fill_delay=FILL_DELAY,
                                    calibration=calibration)
            r.pop("daily")
            book[label] = r
        judged = book["band_10pct"]
        results[name] = {**judged, "n_instruments": len(cols),
                         "no_band": book["no_band"]["book"]}

    sr = {n: results[n]["book"]["sr_net"] for n in results}
    claims = {
        "D1_all_pass_net": all(r["passed"] for r in results.values()),
        "D2_combination_adds": sr["trend_carry"] > max(sr["ewmac_set"], sr["carry"]),
        "D3_variations_add": sr["ewmac_set"] > sr["ewmac_16_64"],
        "D4_band_raises_net": all(r["book"]["sr_net"] > r["no_band"]["sr_net"]
                                  for r in results.values()),
    }

    out_dir = ROOT / "runs" / f"battery-topic20-{time.strftime('%Y%m%d-%H%M%S')}"
    out_dir.mkdir(parents=True)
    lines = [f"# §17 topic 20 battery — the Carver book net of costs\n\n"
             f"{len(frames)} cost-filtered futures (of {len(uni['frames'])}), "
             f"in-sample {SPAN[0]}..{SPAN[1]}; feasibility floor {p['sr_min']} "
             f"(N_eff {p['n_eff']}); fill delay {FILL_DELAY} day; holdout "
             f"from 2020 unread.\n",
             "## Claims\n```json\n" + json.dumps(claims, indent=1) + "\n```\n",
             "## Speed limit\n```json\n" + json.dumps(
                 {"forecast_turnover": {k: round(v, 1) for k, v in turnover.items()},
                  "instruments_per_variation": kept_count}, indent=1) + "\n```\n"]
    for name, r in results.items():
        trials.append(LEDGER, "factor_screen", out_dir.name,
                      {"factor": name, "battery": "topic20",
                       "design": r["design"], "passed": r["passed"],
                       "calibration_valid": r["calibration_valid"]})
        verdict = "PASS" if r["passed"] else "KILL"
        lines.append(f"## {name}: **{verdict}**\n```json\n"
                     + json.dumps({"n_instruments": r["n_instruments"],
                                   "pooled": r["pooled"], "book": r["book"],
                                   "no_band": r["no_band"],
                                   "folds": [x for x in r["rows"]
                                             if x["factor"] == name]},
                                  indent=1) + "\n```\n")
        print(name, "->", verdict, r["n_instruments"], json.dumps(r["pooled"][name]),
              json.dumps(r["book"]), "no band:", json.dumps(r["no_band"]))
    print("calibration:", json.dumps({k: results[TRIALS[0]]["pooled"][k]
                                      for k in ("ORACLE", "NOISE")}))
    print("claims:", json.dumps(claims))
    (out_dir / "report.md").write_text("\n".join(lines))
    (out_dir / "results.json").write_text(json.dumps(
        {"universe": {"kept": sorted(frames),
                      "dropped_by_cost": {c: (None if v != v else round(v, 5))
                                          for c, v in dropped.items()},
                      "sr_cost_per_trade": {c: round(sr_cost[c], 5) for c in frames},
                      "allowed": allowed},
         "forecast_turnover": turnover, "feasibility": card, "claims": claims,
         **results}, indent=1))
    print("report:", out_dir / "report.md")


if __name__ == "__main__":
    main()

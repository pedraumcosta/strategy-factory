"""Plan §17 topic 19: the Carver confirmation battery — four registered
time-series books (one EWMAC speed, the EWMAC set, carry, trend+carry) on
the vetted shipped-futures universe, in-sample 2000-2019. The holdout
(2020 onward) is not read. Zero LLM spend.

  uv run python tools/run_battery19.py --data <.../data/futures> --vet-only
  uv run python tools/run_battery19.py --data <.../data/futures>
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
from factory.screens.book import BookSpec, book_stats, simulate  # noqa: E402
from factory.screens.feasibility import (assert_feasible,  # noqa: E402
                                         feasibility_from_returns)
from factory.screens.ts_screen import run_ts_screen_returns  # noqa: E402

PRIOR_SR = 0.2                    # Carver's single-rule prior, low end
SPAN = (futures.IS_START, futures.HARD_STOP)
CARVER = dict(vol_target_annual=0.20, ann_factor=futures.ANN_FACTOR,
              idm=2.5, vol_floor_annual=0.005)


def carver_form(forecast, returns, costs, fdm: float, buffer: float) -> dict:
    # the registered forecasts already carry their FDM; the spec's stays 1
    spec = BookSpec(buffer=buffer, **CARVER)
    daily = simulate(forecast, returns, spec, cost_per_side=costs)["daily"]
    daily = daily.loc[SPAN[0]:SPAN[1]]
    net = book_stats(daily["net"], futures.ANN_FACTOR)
    gross = book_stats(daily["gross"], futures.ANN_FACTOR)
    return {"sr_net": net["sr_ann"], "sr_gross": gross["sr_ann"],
            "t_net": net["t"], "vol_ann": net["vol_ann"],
            "turnover_ann": round(float(daily["turnover"].mean()) * futures.ANN_FACTOR, 2),
            "cost_ann": round(float(daily["cost"].mean()) * futures.ANN_FACTOR, 4),
            "exposure_mean": round(float(daily["exposure"].mean()), 2)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--vet-only", action="store_true",
                    help="universe + feasibility only; builds no forecast")
    args = ap.parse_args()

    uni = futures.load(args.data)
    frames, returns = uni["frames"], uni["returns"]
    card = feasibility_from_returns(uni["observed_returns"].loc[SPAN[0]:SPAN[1]],
                                    futures.FOLDS, futures.ANN_FACTOR)
    p = card["pooled"]
    reasons: dict = {}
    for why in uni["dropped"].values():
        key = why.split(" ")[0]
        reasons[key] = reasons.get(key, 0) + 1
    print(f"vetted universe: {len(frames)} instruments kept, dropped {reasons}")
    print(f"in-sample {SPAN[0]}..{SPAN[1]}: rho_bar {p['rho_bar']}  "
          f"n_eff {p['n_eff']}  sr_min {p['sr_min']}"
          f"  (by participation ratio {p.get('sr_min_pr')})")
    assert_feasible(PRIOR_SR, p["sr_min"])
    print(f"feasible: prior {PRIOR_SR} >= floor {p['sr_min']}")
    if args.vet_only:
        print("kept:", " ".join(sorted(frames)))
        return

    from factory.ledgers import trials

    costs = futures.cost_panel(args.data, frames)
    results: dict = {}
    for name in futures.TRIALS:
        fc = futures.forecast_panel(frames, name)
        r = run_ts_screen_returns(name, fc, returns, futures.FOLDS,
                                  futures.ANN_FACTOR)
        r["carver_form"] = {
            "band_10pct": carver_form(fc, returns, costs, futures.FDM[name], 0.10),
            "no_band": carver_form(fc, returns, costs, futures.FDM[name], 0.0)}
        results[name] = r

    sr = {n: results[n]["pooled"][n]["sr_ann"] for n in results}
    claims = {
        "C1_all_pass_positive": all(r["passed"] for r in results.values()),
        "C2_combination_adds": sr["trend_carry"] > max(sr["ewmac_set"], sr["carry"]),
        "C3_variations_add": sr["ewmac_set"] > sr["ewmac_16_64"],
    }

    out_dir = ROOT / "runs" / f"battery-topic19-{time.strftime('%Y%m%d-%H%M%S')}"
    out_dir.mkdir(parents=True)
    lines = [f"# §17 topic 19 battery — Carver's trend and carry as "
             f"time-series books\n\n{len(frames)} vetted futures, in-sample "
             f"{SPAN[0]}..{SPAN[1]}; feasibility floor {p['sr_min']} "
             f"(N_eff {p['n_eff']}); holdout from 2020 unread.\n",
             "## Claims\n```json\n" + json.dumps(claims, indent=1) + "\n```\n"]
    for name, r in results.items():
        trials.append(LEDGER, "factor_screen", out_dir.name,
                      {"factor": name, "battery": "topic19",
                       "design": r["design"], "passed": r["passed"],
                       "calibration_valid": r["calibration_valid"]})
        verdict = "PASS" if r["passed"] else "KILL"
        lines.append(f"## {name}: **{verdict}**\n```json\n"
                     + json.dumps({"pooled": r["pooled"],
                                   "carver_form": r["carver_form"],
                                   "folds": [x for x in r["rows"]
                                             if x["factor"] == name]},
                                  indent=1) + "\n```\n")
        print(name, "->", verdict, json.dumps(r["pooled"][name]),
              json.dumps(r["carver_form"]))
    print("calibration:", json.dumps({k: results["ewmac_16_64"]["pooled"][k]
                                      for k in ("ORACLE", "NOISE")}))
    print("claims:", json.dumps(claims))
    (out_dir / "report.md").write_text("\n".join(lines))
    (out_dir / "results.json").write_text(json.dumps(
        {"universe": {"kept": sorted(frames), "dropped": uni["dropped"]},
         "feasibility": card, "claims": claims, **results}, indent=1))
    print("report:", out_dir / "report.md")


if __name__ == "__main__":
    main()

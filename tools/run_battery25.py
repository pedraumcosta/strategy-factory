"""Plan §17 topic 25: the screen's t-statistic re-measured on topic 14's
five panels. The standing judge is re-run first as a regression arm (it
must reproduce topic 14's recorded numbers); then each factor's daily IC
series is read once over the whole in-sample span with a Newey-West t,
a non-overlapping-sample t and the judge's formula at the distinct month
count. Reported, never a stage verdict. Zero LLM spend.

  uv run python tools/run_battery25.py
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_battery import DATA_DIR, LEDGER, ROOT, SEED, ic_screen  # noqa: E402
from run_battery14 import COMPONENTS, COMPOSITES, FUNDING_DIR  # noqa: E402

from factory.screens import ic_robust  # noqa: E402
from factory.universe import expanded  # noqa: E402

RECORDED = ROOT / "runs" / "battery-topic14-20261107-142927" / "results.json"
T_MIN = 2.0


def robust_read(factor_wide, close, start: str, end: str) -> dict:
    from factory.screens.screen import PERIODS, daily_ic

    f = factor_wide.loc[start:end]
    out = {}
    for h in PERIODS:
        fwd = (close.shift(-h) / close - 1.0).loc[start:end]
        s = daily_ic(f, fwd).dropna()
        n_months = len(s.resample("ME").mean().dropna())
        nov = ic_robust.nonoverlap_t(s.tolist(), h)
        out[str(h)] = {
            "ic_mean": round(float(s.mean()), 4),
            "n_days": len(s), "n_months": n_months,
            "t_daily_naive": round(ic_robust.plain_t(s.tolist()), 2),
            "t_month_count": round(ic_robust.month_count_t(s.tolist(), n_months), 2),
            "t_newey_west": round(ic_robust.newey_west_t(s.tolist(), 2 * h), 2),
            "t_nonoverlap_median": round(nov["median"], 2),
            "t_nonoverlap_min": round(nov["min"], 2),
            "t_nonoverlap_max": round(nov["max"], 2),
            "n_per_offset": nov["n_per_offset"],
        }
    return out


def main() -> None:
    import numpy as np
    import pandas as pd

    from factory.ledgers import trials
    from factory.screens import dsl
    from factory.screens.screen import (ORACLE_HORIZON, load_panels,
                                        registered_folds)

    folds = registered_folds()
    start, end = folds[0][1], folds[-1][2]
    perp = [b for b in expanded()
            if (FUNDING_DIR / f"{b}_USDT-funding.feather").exists()]
    panels = load_panels(DATA_DIR, perp, "1d")
    close = panels["close"]
    recorded = json.loads(RECORDED.read_text())

    exprs = dict(COMPONENTS)
    exprs.update({k: v[0] for k, v in COMPOSITES.items()})

    # calibration arms, built exactly as ic_screen builds them
    rng = np.random.default_rng(SEED)
    noise = pd.DataFrame(rng.standard_normal(close.shape),
                         index=close.index, columns=close.columns)
    oracle = close.shift(-ORACLE_HORIZON) / close - 1.0
    arms = {"NOISE": robust_read(noise, close, start, end),
            "ORACLE": robust_read(oracle, close, start, end)}
    r2 = (all(abs(arms["NOISE"][h]["t_newey_west"]) < T_MIN for h in arms["NOISE"])
          and arms["ORACLE"]["21"]["t_newey_west"] >= T_MIN)

    results: dict = {"span": [start, end], "names": len(perp),
                     "calibration_arms": arms, "r2_calibration_valid": bool(r2),
                     "factors": {}}
    r1_all = True
    for name, expr in exprs.items():
        panel = dsl.evaluate(expr, panels)
        judged = ic_screen(name, panel, panels, folds)
        rec = recorded[name]["ic_by_horizon"]
        r1 = all(round(judged["ic_by_horizon"][h][k], 4) == round(rec[h][k], 4)
                 for h in rec for k in ("mean", "t"))
        r1_all &= r1
        rob = robust_read(panel, close, start, end)
        h21 = rob["21"]
        holds = bool(h21["ic_mean"] > 0 and h21["t_newey_west"] >= T_MIN)
        results["factors"][name] = {
            "r1_regression_identical": bool(r1),
            "judge_recorded": rec, "robust": rob,
            "r3_holds_at_standing_bar": holds,
        }
    results["r1_regression_identical"] = bool(r1_all)
    results["run_valid"] = bool(r1_all and r2)

    out_dir = ROOT / "runs" / f"battery-topic25-{time.strftime('%Y%m%d-%H%M%S')}"
    out_dir.mkdir(parents=True)
    lines = ["# §17 topic 25 — the screen's t-statistic re-measured\n",
             f"{len(perp)} perp-funded names, span {start} → {end}. "
             f"R1 regression identical: **{r1_all}**. "
             f"R2 calibration valid: **{r2}**. Run valid: **{results['run_valid']}**.\n",
             "| factor | h21 IC | judge t (recorded) | month-count t | Newey–West t | "
             "non-overlap t median (min / max) | R3 |",
             "|---|---|---|---|---|---|---|"]
    for name, r in results["factors"].items():
        h = r["robust"]["21"]
        lines.append(
            f"| `{name}` | {h['ic_mean']:+.4f} | {r['judge_recorded']['21']['t']:.2f} | "
            f"{h['t_month_count']:.2f} | {h['t_newey_west']:.2f} | "
            f"{h['t_nonoverlap_median']:.2f} ({h['t_nonoverlap_min']:.2f} / "
            f"{h['t_nonoverlap_max']:.2f}) | "
            f"{'holds' if r['r3_holds_at_standing_bar'] else 'does not hold'} |")
        trials.append(LEDGER, "factor_screen", out_dir.name,
                      {"factor": name, "battery": "topic25",
                       "design": "cross_sectional_ic_robust_t",
                       "passed": r["r3_holds_at_standing_bar"],
                       "calibration_valid": results["run_valid"]})
    for arm in ("NOISE", "ORACLE"):
        h = arms[arm]["21"]
        lines.append(f"| {arm} | {h['ic_mean']:+.4f} | — | {h['t_month_count']:.2f} | "
                     f"{h['t_newey_west']:.2f} | {h['t_nonoverlap_median']:.2f} "
                     f"({h['t_nonoverlap_min']:.2f} / {h['t_nonoverlap_max']:.2f}) | — |")
    (out_dir / "report.md").write_text("\n".join(lines) + "\n")
    (out_dir / "results.json").write_text(json.dumps(results, indent=1))
    print("\n".join(lines))
    print("report:", out_dir / "report.md")


if __name__ == "__main__":
    main()

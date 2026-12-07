"""Plan §17 topic 27, part C: the seventeen cross-sectional battery screens
of topics 11-15 re-judged under the placebo judge, each on its own
registered panel and expression. Recorded verdicts come from the committed
results.json files and are reported beside the new ones. Zero LLM spend.

  uv run python tools/run_battery27.py
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_battery12 as b12  # noqa: E402
import run_battery13 as b13  # noqa: E402
import run_battery14 as b14  # noqa: E402
import run_battery15 as b15  # noqa: E402
from run_battery import (DATA_DIR, LEDGER, ROOT, UNIVERSE, age_factor,  # noqa: E402
                         funding_factor, ic_screen)

from factory.universe import expanded  # noqa: E402

RUNS = ROOT / "runs"
RECORDED = {
    "11": (RUNS / "battery-topic11-20261106-204942" / "results.json", None),
    "12": (RUNS / "battery-topic12-20261107-125340" / "results.json", "candidates"),
    "13": (RUNS / "battery-topic13-20261107-142749" / "results.json", "calibration"),
    "14": (RUNS / "battery-topic14-20261107-142927" / "results.json", None),
    "15": (RUNS / "battery-topic15-20261108-122000" / "results.json", None),
}


def recorded(topic: str, name: str) -> dict:
    path, key = RECORDED[topic]
    d = json.loads(path.read_text())
    return (d[key] if key else d)[name]


def main() -> None:
    from factory.ledgers import trials
    from factory.screens import dsl
    from factory.screens.screen import load_panels, registered_folds

    folds = registered_folds()
    out: list[tuple[str, str, dict]] = []

    # topics 11 and 12 — the legacy 17
    p17 = load_panels(DATA_DIR, UNIVERSE, "1d")
    c17 = p17["close"]
    out.append(("11", "FundingCarryTilt",
                ic_screen("FundingCarryTilt", funding_factor(c17), p17, folds)))
    out.append(("11", "ListingAgeEffect",
                ic_screen("ListingAgeEffect", age_factor(c17), p17, folds)))
    fac, alt_close = b12.cascade_factor(c17)
    out.append(("12", "EthBtcSectorCascade",
                ic_screen("EthBtcSectorCascade", fac, {"close": alt_close}, folds)))
    out.append(("12", "OiPriceDivergence",
                ic_screen("OiPriceDivergence", b12.oi_divergence_factor(c17),
                          p17, folds)))

    # topic 13 — expanded breadth, funding as a subset panel
    p13 = load_panels(DATA_DIR, expanded(), "1d", funding="subset")
    for name, expr in b13.DSL_CONSTRUCTIONS.items():
        out.append(("13", name, ic_screen(name, dsl.evaluate(expr, p13), p13, folds)))
    fct = -p13["funding"].rolling(7, min_periods=5).mean()
    out.append(("13", "FundingCarryTilt",
                ic_screen("FundingCarryTilt", fct, p13, folds)))

    # topics 14 and 15 — the perp-funded expanded panel, full coverage
    perp = [b for b in expanded()
            if (b14.FUNDING_DIR / f"{b}_USDT-funding.feather").exists()]
    p14 = load_panels(DATA_DIR, perp, "1d")
    comp: dict = {}
    for name, expr in b14.COMPONENTS.items():
        comp[name] = ic_screen(name, dsl.evaluate(expr, p14), p14, folds)
        out.append(("14", name, comp[name]))
    for name, (expr, parts) in b14.COMPOSITES.items():
        r = ic_screen(name, dsl.evaluate(expr, p14), p14, folds)
        best = max(b14.pooled_h21_ic(comp[c]) for c in parts)
        r["best_component_h21_ic"] = round(best, 4)
        r["beats_components"] = bool(b14.pooled_h21_ic(r) > best)
        r["passed"] = bool(r["passed"] and r["beats_components"])
        out.append(("14", name, r))
    for name, (expr, _kin) in b15.CANDIDATES.items():
        out.append(("15", name, ic_screen(name, dsl.evaluate(expr, p14), p14, folds)))

    out_dir = RUNS / f"battery-topic27-{time.strftime('%Y%m%d-%H%M%S')}"
    out_dir.mkdir(parents=True)
    lines = ["# §17 topic 27, part C — the battery screens re-judged under the "
             "placebo judge\n",
             "| topic | screen | recorded (best t) | new t h1 / h5 / h21 | "
             "p h1 / h5 / h21 | family p | placebo coverage | new | calibration |",
             "|---|---|---|---|---|---|---|---|---|"]
    results: dict = {}
    for topic, name, r in out:
        rec = recorded(topic, name)
        rec_t = max(v["t"] for v in rec["ic_by_horizon"].values())
        ic = r["ic_by_horizon"]
        differs = bool(rec["passed"]) != bool(r["passed"])
        results[f"{topic}:{name}"] = {**r, "recorded_passed": bool(rec["passed"]),
                                      "recorded_ic_by_horizon": rec["ic_by_horizon"],
                                      "differs": differs}
        trials.append(LEDGER, "factor_screen", out_dir.name,
                      {"factor": name, "battery": "topic27",
                       "rejudges_topic": topic, "design": "cross_sectional_ic_placebo",
                       "passed": r["passed"], "recorded_passed": bool(rec["passed"]),
                       "family_p": r["family_p"],
                       "calibration_valid": r["calibration_valid"]})
        lines.append(
            f"| {topic} | `{name}` | {'PASS' if rec['passed'] else 'KILL'} ({rec_t:.2f}) | "
            + " / ".join(f"{ic[h]['t']:.2f}" for h in ("1", "5", "21")) + " | "
            + " / ".join(f"{ic[h]['p']:.3f}" for h in ("1", "5", "21"))
            + f" | {r['family_p']:.3f} | {r['placebo_coverage']} | "
            f"{'PASS' if r['passed'] else 'KILL'}{' **differs**' if differs else ''} | "
            f"{'valid' if r['calibration_valid'] else '**INVALID**'} |")
    (out_dir / "report.md").write_text("\n".join(lines) + "\n")
    (out_dir / "results.json").write_text(json.dumps(results, indent=1, default=str))
    print("\n".join(lines))
    print("report:", out_dir / "report.md")


if __name__ == "__main__":
    main()

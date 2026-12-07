"""Plan §17 topic 26, part A: choose the judge's statistic on synthetic
noise alone. Two nulls on topic 14's panel and span — iid noise redrawn
daily, and persistent AR(1) noise per name — 400 seeded draws each. Each
estimator on the registered menu is scored by its two-sided rejection rate
at |t| >= 2 per horizon; the first one at or under 7.5 % everywhere under
both nulls becomes the judge's statistic. No candidate is read: not a trial.

  uv run python tools/calibrate_judge26.py
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_battery import DATA_DIR, ROOT  # noqa: E402
from run_battery14 import FUNDING_DIR  # noqa: E402

from factory.gates import factor as factor_judge  # noqa: E402
from factory.screens import ic_robust  # noqa: E402
from factory.universe import expanded  # noqa: E402

DRAWS = 400
SEED0 = 26_000_000
AR_COEF = 0.98
BOUND = 0.075
T_MIN = 2.0
MENU = ("nw_2h", "nw_4h", "nw_6h", "every_h")   # registered order


def estimate(name: str, xs: list[float], h: int) -> float:
    if name == "every_h":
        return ic_robust.plain_t(xs[::h])
    return ic_robust.newey_west_t(xs, int(name[3]) * h)


def legacy_t(series, folds, start, end, h: int) -> float:
    """The standing judge's pooled t, from the same daily IC series."""
    rows = []
    for _, s, e in list(folds) + [("pooled", start, end)]:
        w = series.loc[s:e]
        rows.append({f"ic_mean_{h}": w.mean(), f"ic_std_{h}": w.std(),
                     f"ic_nmonths_{h}": len(w.resample("ME").mean())})
    return factor_judge._pooled(rows, h)[1]


def main() -> None:
    import numpy as np
    import pandas as pd

    from factory.screens.screen import (PERIODS, daily_ic, load_panels,
                                        registered_folds)

    folds = registered_folds()
    start, end = folds[0][1], folds[-1][2]
    perp = [b for b in expanded()
            if (FUNDING_DIR / f"{b}_USDT-funding.feather").exists()]
    close = load_panels(DATA_DIR, perp, "1d")["close"]
    fwd = {h: (close.shift(-h) / close - 1.0).loc[start:end] for h in PERIODS}
    names = MENU + ("legacy_judge",)

    def draw(kind: str, seed: int) -> pd.DataFrame:
        rng = np.random.default_rng(seed)
        e = rng.standard_normal(close.shape)
        if kind == "persistent":
            x = np.empty_like(e)
            x[0] = e[0] / np.sqrt(1 - AR_COEF ** 2)   # stationary start
            for i in range(1, len(e)):
                x[i] = AR_COEF * x[i - 1] + e[i]
            e = x
        return pd.DataFrame(e, index=close.index, columns=close.columns)

    out: dict = {"draws": DRAWS, "ar_coef": AR_COEF, "bound": BOUND,
                 "names": len(perp), "span": [start, end], "nulls": {}}
    for ki, kind in enumerate(("iid", "persistent")):
        rej = {n: {h: 0 for h in PERIODS} for n in names}
        rule = {n: 0 for n in names}
        for i in range(DRAWS):
            f = draw(kind, SEED0 + ki * 1_000_000 + i).loc[start:end]
            ts = {n: {} for n in names}
            for h in PERIODS:
                s = daily_ic(f, fwd[h]).dropna()
                xs = s.tolist()
                for n in MENU:
                    ts[n][h] = estimate(n, xs, h)
                ts["legacy_judge"][h] = legacy_t(s, folds, start, end, h)
            for n in names:
                for h in PERIODS:
                    rej[n][h] += abs(ts[n][h]) >= T_MIN
                rule[n] += max(ts[n].values()) >= T_MIN
        out["nulls"][kind] = {
            n: {"two_sided_rejection": {str(h): rej[n][h] / DRAWS for h in PERIODS},
                "rule_false_pass": rule[n] / DRAWS} for n in names}

    def calibrated(n: str) -> bool:
        return all(out["nulls"][k][n]["two_sided_rejection"][str(h)] <= BOUND
                   for k in out["nulls"] for h in PERIODS)

    out["calibrated"] = {n: calibrated(n) for n in names}
    out["chosen"] = next((n for n in MENU if calibrated(n)), None)

    out_dir = ROOT / "runs" / f"calibration-topic26-{time.strftime('%Y%m%d-%H%M%S')}"
    out_dir.mkdir(parents=True)
    lines = ["# §17 topic 26, part A — the judge's statistic chosen on noise\n",
             f"{len(perp)} names, {start} → {end}, {DRAWS} draws per null, "
             f"bound {BOUND:.1%} on the two-sided rejection rate at |t| ≥ 2.\n",
             "| estimator | null | h1 | h5 | h21 | rule false-pass | calibrated |",
             "|---|---|---|---|---|---|---|"]
    for n in names:
        for k in out["nulls"]:
            r = out["nulls"][k][n]
            lines.append(f"| `{n}` | {k} | " + " | ".join(
                f"{r['two_sided_rejection'][str(h)]:.1%}" for h in PERIODS)
                + f" | {r['rule_false_pass']:.1%} | {out['calibrated'][n]} |")
    lines.append(f"\n**Chosen: `{out['chosen']}`**")
    (out_dir / "report.md").write_text("\n".join(lines) + "\n")
    (out_dir / "results.json").write_text(json.dumps(out, indent=1))
    print("\n".join(lines))
    print("report:", out_dir / "report.md")


if __name__ == "__main__":
    main()

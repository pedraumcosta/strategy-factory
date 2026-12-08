"""Plan §17 topic 27, part A: the placebo rule put through three synthetic
nulls on topic 14's panel and span — noise redrawn daily, an AR(1) per name
at 0.98, and one at 0.998 — 300 seeded draws each, every draw judged by the
full rule with its own 199 placebos. Valid when the false-pass rate is at
most 8.5 % under every null. No candidate is read: not a trial.

  uv run python tools/calibrate_judge27.py
"""

from __future__ import annotations

import json
import sys
import time
from multiprocessing import Pool
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_battery import DATA_DIR, ROOT  # noqa: E402
from run_battery14 import FUNDING_DIR  # noqa: E402

from factory.screens import placebo  # noqa: E402
from factory.universe import expanded  # noqa: E402

DRAWS = 300
SEED0 = 27_000_000
NULLS = {"iid": 0.0, "ar_0.98": 0.98, "ar_0.998": 0.998}
BOUND = 0.085
_CTX: dict = {}


def _init() -> None:
    from factory.screens.screen import load_panels, registered_folds

    folds = registered_folds()
    perp = [b for b in expanded()
            if (FUNDING_DIR / f"{b}_USDT-funding.feather").exists()]
    _CTX["close"] = load_panels(DATA_DIR, perp, "1d")["close"]
    _CTX["span"] = (folds[0][1], folds[-1][2])


def _one(job: tuple[str, int]) -> tuple[str, bool, float]:
    import numpy as np
    import pandas as pd

    kind, seed = job
    close = _CTX["close"]
    coef = NULLS[kind]
    rng = np.random.default_rng(seed)
    e = rng.standard_normal(close.shape)
    if coef:
        x = np.empty_like(e)
        x[0] = e[0] / np.sqrt(1 - coef ** 2)
        for i in range(1, len(e)):
            x[i] = coef * x[i - 1] + e[i]
        e = x
    f = pd.DataFrame(e, index=close.index, columns=close.columns)
    out = placebo.placebo_test(f, close, *_CTX["span"], seed=seed + 500_000)
    return kind, out["passed"], out["family_p"]


def main() -> None:
    jobs = [(k, SEED0 + ki * 1_000_000 + i)
            for ki, k in enumerate(NULLS) for i in range(DRAWS)]
    with Pool(10, initializer=_init) as pool:
        res = pool.map(_one, jobs, chunksize=5)
    out: dict = {"draws": DRAWS, "n_placebos": placebo.N_PLACEBOS,
                 "family_alpha": placebo.FAMILY_ALPHA, "bound": BOUND, "nulls": {}}
    for k in NULLS:
        mine = [r for r in res if r[0] == k]
        ps = sorted(r[2] for r in mine)
        out["nulls"][k] = {
            "false_pass_rate": sum(r[1] for r in mine) / len(mine),
            "family_p_quartiles": [ps[len(ps) // 4], ps[len(ps) // 2],
                                   ps[3 * len(ps) // 4]]}
    out["valid"] = all(v["false_pass_rate"] <= BOUND for v in out["nulls"].values())
    out_dir = ROOT / "runs" / f"calibration-topic27-{time.strftime('%Y%m%d-%H%M%S')}"
    out_dir.mkdir(parents=True)
    lines = ["# §17 topic 27, part A — the placebo rule on three synthetic nulls\n",
             f"{DRAWS} draws per null, {placebo.N_PLACEBOS} placebos each, family "
             f"level {placebo.FAMILY_ALPHA:.0%}, bound {BOUND:.1%}.\n",
             "| null | false-pass rate | family p quartiles |", "|---|---|---|"]
    for k, v in out["nulls"].items():
        lines.append(f"| {k} | {v['false_pass_rate']:.1%} | "
                     + " / ".join(f"{q:.2f}" for q in v["family_p_quartiles"]) + " |")
    lines.append(f"\n**Valid: {out['valid']}**")
    (out_dir / "report.md").write_text("\n".join(lines) + "\n")
    (out_dir / "results.json").write_text(json.dumps(out, indent=1))
    print("\n".join(lines))
    print("report:", out_dir / "report.md")


if __name__ == "__main__":
    main()

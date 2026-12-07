"""Judge a factor-screen CSV (lab/wf/factor_screen.py output).

Plan §22: a ranking factor earns a fold set only if some horizon shows
significantly positive pooled IC. The screen always runs beside an ORACLE
(look-ahead) arm and a NOISE arm so the numbers have a scale; the judge is
applied per arm. The H1/H3 factor (ret40/std40) came out negative at every
horizon (pooled t to −6.1) — the screen would have saved the 2026 holdout.
Concentration is NOT screenable (Plan §22); this gate cannot promise the
tear sheet won't kill.
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from pathlib import Path

HORIZONS = (1, 5, 21)
FAMILY_ALPHA = 0.05   # Plan §17 topic 27: one level for the three-horizon rule


@dataclass(frozen=True)
class FactorVerdict:
    factor: str
    passed: bool
    reason: str
    ic_by_horizon: dict  # horizon -> {"mean": pooled IC, "t": pooled t[, "p"]}
    family_p: float | None = None   # set only by the placebo judge


def _pooled(rows: list[dict], h: int) -> tuple[float, float]:
    """Pool per-fold monthly IC series: weight fold means by month count,
    combine variances, recompute t on the pooled sample."""
    means = [float(r[f"ic_mean_{h}"]) for r in rows]
    sds = [float(r[f"ic_std_{h}"]) for r in rows]
    ns = [int(float(r[f"ic_nmonths_{h}"])) for r in rows]
    n = sum(ns)
    mean = sum(m * k for m, k in zip(means, ns)) / n
    # pooled second moment -> variance
    m2 = sum((s * s + m * m) * k for s, m, k in zip(sds, means, ns)) / n
    var = max(m2 - mean * mean, 1e-18)
    t = mean / math.sqrt(var / n)
    return mean, t


def _placebo_row(rows: list[dict]) -> dict | None:
    for r in rows:
        if r.get("fold") == "pooled" and str(r.get("perm_family_p", "")) != "":
            return r
    return None


def _judge_placebo(row: dict, factor: str) -> FactorVerdict:
    """Plan §17 topic 27: the pooled row's family p, taken from the factor's
    own name-permuted placebos — one span, every date once."""
    fam = float(row["perm_family_p"])
    ic = {h: {"mean": float(row[f"perm_ic_{h}"]), "t": float(row[f"perm_t_{h}"]),
              "p": float(row[f"perm_p_{h}"])} for h in HORIZONS}
    best_h = min(ic, key=lambda h: ic[h]["p"])
    ok = fam <= FAMILY_ALPHA and ic[best_h]["mean"] > 0
    detail = ", ".join(f"h{h}: IC {v['mean']:+.4f} (t {v['t']:+.1f}, p {v['p']:.3f})"
                       for h, v in ic.items())
    return FactorVerdict(
        factor, ok,
        f"placebo family p {fam:.3f} vs {FAMILY_ALPHA} at best horizon "
        f"{best_h}d with IC>0; {detail}",
        ic, fam)


def judge(rows: list[dict], factor: str, t_min: float = 2.0) -> FactorVerdict:
    mine = [r for r in rows if r["factor"] == factor]
    if not mine:
        raise ValueError(f"no rows for factor {factor!r}")
    placebo_row = _placebo_row(mine)
    if placebo_row is not None:
        return _judge_placebo(placebo_row, factor)
    # legacy CSVs (the lab screen's output, hence every graveyard fixture)
    # carry no placebo columns and are judged by the formula they were
    # recorded under — the corpses must be re-killed unchanged
    ic = {}
    for h in HORIZONS:
        mean, t = _pooled(mine, h)
        ic[h] = {"mean": mean, "t": t}
    best_h = max(ic, key=lambda h: ic[h]["t"])
    ok = ic[best_h]["mean"] > 0 and ic[best_h]["t"] >= t_min
    detail = ", ".join(f"h{h}: IC {v['mean']:+.4f} (t {v['t']:+.1f})" for h, v in ic.items())
    return FactorVerdict(
        factor,
        ok,
        f"legacy month-count t: best horizon {best_h}d needs IC>0 with "
        f"t≥{t_min}; {detail}",
        ic,
    )


def judge_csv(path: Path, factor: str, t_min: float = 2.0) -> FactorVerdict:
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    return judge(rows, factor, t_min)

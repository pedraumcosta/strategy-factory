"""The name-permutation placebo test — Plan §17 topic 27.

The pass bar for a ranking factor is taken from the factor itself: its
histories are reassigned to names at random, which keeps its persistence,
cross-sectional shape and missing-value pattern and breaks only the tie
between a name's score and that name's return. For a score with no
information the test is exact whatever its persistence — the property the
fixed t >= 2 bar lacked (topic 26: the standing judge rejects persistent
noise at h21 14.8 % of the time and daily noise never).

Statistic per horizon h: the ordinary t of the daily cross-sectional
Spearman IC taken every h-th day from the first. Across horizons: the
single-step min-p, so one family level governs the whole three-horizon rule.
"""

from __future__ import annotations

import math

N_PLACEBOS = 199
FAMILY_ALPHA = 0.05


def step_t(ic_series, h: int) -> float:
    """t of every h-th observation from the first; +inf for a positive
    sample with no variance (the ORACLE at its own horizon), nan when the
    sample is too short or flat at or below zero."""
    xs = [float(x) for x in ic_series if x == x][::h]
    n = len(xs)
    if n < 3:
        return float("nan")
    mean = sum(xs) / n
    var = sum((x - mean) ** 2 for x in xs) / (n - 1)
    if var <= 1e-24:
        return float("inf") if mean > 0 else float("nan")
    return mean / math.sqrt(var / n)


def min_p(stats: list[list[float]]) -> dict:
    """Single-step min-p over rows = [candidate, placebo 1, ...] and columns
    = horizons. nan reads as the worst possible value."""
    k = len(stats)
    cols = len(stats[0])
    clean = [[-math.inf if v != v else v for v in row] for row in stats]
    p = [[sum(1 for i in range(k) if clean[i][j] >= clean[r][j]) / k
          for j in range(cols)] for r in range(k)]
    mins = [min(row) for row in p]
    return {"p_by_horizon": p[0],
            "family_p": sum(1 for m in mins if m <= mins[0]) / k}


def placebo_test(factor_wide, close, start: str, end: str, seed: int,
                 n_placebos: int = N_PLACEBOS, periods=(1, 5, 21)) -> dict:
    """The full rule for one factor panel on one span."""
    import numpy as np
    import pandas as pd

    from factory.screens.screen import daily_ic

    f = factor_wide.loc[start:end]
    fwd = {h: (close.shift(-h) / close - 1.0).loc[start:end] for h in periods}
    fwd = {h: x.reindex(columns=f.columns) for h, x in fwd.items()}

    def read(panel):
        ics = {h: daily_ic(panel, fwd[h]) for h in periods}
        return ([step_t(ics[h].tolist(), h) for h in periods], ics)

    cand_t, cand_ic = read(f)
    cand_cells = int((f.notna() & fwd[periods[0]].notna()).sum().sum())
    rng = np.random.default_rng(seed)
    rows, kept = [cand_t], []
    values = f.to_numpy()
    for _ in range(n_placebos):
        perm = rng.permutation(values.shape[1])
        pf = pd.DataFrame(values[:, perm], index=f.index, columns=f.columns)
        t, _ = read(pf)
        rows.append(t)
        kept.append(int((pf.notna() & fwd[periods[0]].notna()).sum().sum()))
    mp = min_p(rows)
    return {
        "t": {h: cand_t[i] for i, h in enumerate(periods)},
        "p": {h: mp["p_by_horizon"][i] for i, h in enumerate(periods)},
        "ic_mean": {h: float(cand_ic[h].mean()) for h in periods},
        "family_p": mp["family_p"],
        "passed": bool(mp["family_p"] <= FAMILY_ALPHA),
        "placebo_coverage": (round(sum(kept) / len(kept) / cand_cells, 4)
                             if cand_cells and kept else float("nan")),
        "n_placebos": n_placebos,
    }

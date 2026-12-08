# §17 topic 25 — the screen's t-statistic re-measured

52 perp-funded names, span 2021-01-01 → 2025-07-01. R1 regression identical: **True**. R2 calibration valid: **False**. Run valid: **False**.

| factor | h21 IC | judge t (recorded) | month-count t | Newey–West t | non-overlap t median (min / max) | R3 |
|---|---|---|---|---|---|---|
| `cmp_funding_carry` | +0.0506 | 3.44 | 2.05 | 3.35 | 2.42 (1.43 / 3.28) | holds |
| `cmp_distance_from_highs` | +0.0574 | 3.05 | 1.59 | 2.28 | 1.83 (1.30 / 2.50) | holds |
| `cmp_low_volatility` | +0.0922 | 4.36 | 2.25 | 2.88 | 2.73 (2.15 / 3.12) | holds |
| `CarryBreakoutComposite` | +0.0640 | 3.52 | 1.97 | 2.86 | 2.23 (1.83 / 3.24) | holds |
| `CarryBreakoutQuietComposite` | +0.0897 | 4.58 | 2.50 | 3.50 | 2.92 (2.42 / 3.56) | holds |
| NOISE | -0.0003 | — | -0.01 | -0.08 | -0.29 (-1.39 / 2.15) | — |
| ORACLE | +1.0000 | — | nan | nan | nan (nan / nan) | — |

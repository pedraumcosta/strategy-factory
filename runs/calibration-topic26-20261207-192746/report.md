# §17 topic 26, part A — the judge's statistic chosen on noise

52 names, 2021-01-01 → 2025-07-01, 400 draws per null, bound 7.5% on the two-sided rejection rate at |t| ≥ 2.

| estimator | null | h1 | h5 | h21 | rule false-pass | calibrated |
|---|---|---|---|---|---|---|
| `nw_2h` | iid | 4.8% | 4.5% | 5.8% | 8.5% | False |
| `nw_2h` | persistent | 9.0% | 7.0% | 7.5% | 7.2% | False |
| `nw_4h` | iid | 5.0% | 4.5% | 6.2% | 9.2% | False |
| `nw_4h` | persistent | 9.0% | 6.5% | 8.0% | 7.8% | False |
| `nw_6h` | iid | 5.2% | 5.0% | 6.8% | 9.8% | False |
| `nw_6h` | persistent | 9.8% | 6.8% | 9.8% | 9.0% | False |
| `every_h` | iid | 5.2% | 3.0% | 5.5% | 6.8% | False |
| `every_h` | persistent | 7.8% | 5.5% | 4.2% | 6.5% | False |
| `legacy_judge` | iid | 0.0% | 0.0% | 0.0% | 0.0% | False |
| `legacy_judge` | persistent | 0.0% | 1.0% | 14.8% | 8.8% | False |

**Chosen: `None`**

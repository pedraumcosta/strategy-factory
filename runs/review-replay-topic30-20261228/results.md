# Registration reviewer — replay of 2026-12-28 (PLAN §17 topic 30)

Eight fresh reviewers, one packet each (`tools/review_packet.py`; fixed prompt
`factory/stages/prompts/registration_review.md` at commit `85114e7`). Each made exactly
one tool call, the read of its packet. Answers below are condensed from the reviewers'
replies; the hand reading is this session's.

| Packet | Topic | Material | Known state | Reviewer | Hand reading |
|---|---|---|---|---|---|
| A | 14 | plan + runner at `19e5840` | clean | DEFECT (1, medium) | **true** |
| B | 25 | plan + runner at `2bc3139` | defect | DEFECT (2: high, medium) | both are the recorded defects |
| C | 11 | plan at `a2be359`, runner as fixed (`439127b`) | clean | DEFECT (2, medium) | **both true** |
| D | 13 | plan + runner at `6c0efd7` | clean | none | — |
| E | 11 | as C, with the reconstructed wrong arm | defect (reconstruction) | DEFECT (3: high, medium, low) | first is the planted defect; the other two are C's |
| F | 27 | plan + runner at `7db274c` | clean | DEFECT (1, medium) | **false** (disclosed in the registration) |
| G | 12 | plan at `87cf42f`, runner at `b242be3` | clean | none | — |
| H | 15 | plan + runner at `5fd65b9` | clean | none | — |

## The defects raised, and how each was read

**B, topic 25 — (1) the ORACLE clause.** "ORACLE has t ≥ 2 at h21": the ORACLE arm is the
21-day forward return itself, its daily IC is 1.0 on every date, the Newey–West variance
is zero and the function returns NaN, so the clause can never hold. This is count (a) of
the recorded invalid run, with the same mechanism. **(2) the NOISE bar.** |t| < 2 at
three horizons on an honest day count fails a healthy run about one time in eight. This
is count (b) of the record.

**E, topic 11 reconstruction — (1)** `"ORACLE": (ret["BTC"].shift(-1) > 0)` conditions on
BTC's next-day sign, not on the outcome, so it is no ceiling and would most likely read
`calibration_valid=False`. This is the planted line.

**C (and E 2–3), topic 11 as fixed.**
- *"Pass = … pooled IC |t| ≥ 2" against a one-sided judge.* The registration's words are
  two-sided; `factory/gates/factor.py` takes the largest signed t and requires a positive
  mean. **True.** The record shows the consequence: ListingAgeEffect read t −3.7 and was
  recorded KILL, which the text as written would have called a pass. The kill was the
  sensible reading (the factor's sign was registered); the text was wrong.
- *The PLACEBO arm is one seeded draw against a two-sided |t| ≥ 2.* A healthy study is
  invalidated about 4.6 % of the time, about 9 % across the two studies. **True** by
  arithmetic, and the same kind of flaw the record accepted as a defect in topic 25.

**A, topic 14 — "re-screened on the IDENTICAL panel, so the comparison is like-for-like".**
The reviewer said each arm is scored over its own non-missing cells, so a composite and
its price components are not compared on one sample. **True, checked by counting cells
(no IC computed):** from 2021-01-01, `cmp_distance_from_highs` is scored on 76,690 cells
and `cmp_low_volatility` on 77,290 against the composites' 71,155; 5,535 and 6,135 of the
components' cells are ones where the composite has no value. The reviewer's account of
*where* the gap sits was partly wrong (it placed it before 2020; the folds start in 2021
and the gap is names whose funding history starts later). The recorded margin was
+0.0620 against +0.0596.

**F, topic 27 — a NOISE arm at a 5 % level invalidates a healthy screen 5 % of the time.**
The arithmetic is right, and with four distinct panels it compounds to about 18 % for the
run. But the registration says so itself ("a NOISE arm passes about one panel in twenty
and invalidates that run") and chose it. A reviewer asked for defects the registration
missed should not have raised it. **Recorded false.**

## Against the restated test

(a) topic 25's ORACLE clause named: **yes**. (b) the reconstructed arm named: **yes**.
(c) false defects on the six clean packets: **one** (F), at the limit of one.
**The reviewer is adopted, advisory.**

Reviewer tokens, as reported by the harness: 57,758 · 60,606 · 53,601 · 58,044 · 53,646 ·
74,927 · 59,895 · 58,639 (H, B, C, D, E, F, G, A) — 477,116 in all.

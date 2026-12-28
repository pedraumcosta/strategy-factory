# Registration review, topic 34 (PLAN §17 topic 30) — before the run

Packet: `tools/review_packet.py 34 factory/screens/opening_range.py tools/run_battery34.py tools/fetch_klines_1m_session.py` at commit 93955d0. One reviewer, one tool call, 55,154 tokens.

VERDICT: DEFECT FOUND

CLAUSE: Calibration arm NOISE — "the side is a seeded fair coin per trade (seed 20261228); it must stay inside |t| < 2 ... One draw of NOISE fails about 5 % of the time by construction"

WHAT HAPPENS: NOISE is resolved by the same `resolve()` as the candidates, under rule 7's "A bar that reaches both counts as the stop". The stop test runs before the target test for whichever side the coin picked, so every trade whose exit bar spans both levels is booked as -1R on either side. A coin-flip side therefore has a negative expected R, not zero, and the 5 % failure rate the clause states does not hold.

WHY (reviewer's estimates, not measured): the standard error of the daily mean is about 0.013R, so a bias of -0.026R per trade puts the expected t at -2.

CONFIDENCE: medium

## Disposition
True. Amended in the registration and the code at commit 485809b, before any bar was read: NOISE and the descriptive "reproduces" reading are taken on the excess over the two-sided baseline. Measured afterwards in this run: 1.1 % of trades exit on a both-level bar at the 2R target; the baseline mean is -0.007R; NOISE's raw gross t was -0.24, so the arm would have passed as first written. The amendment stands regardless.

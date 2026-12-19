# Dry-run review — generated 2026-12-19T19:02

**Interim review** — 16.08 days observed, 13.9 to go before the 30-day gate can be judged.

## Observation

- 4659 snapshots from 2026-11-05T17:22:47+0000 to 2026-12-19T22:01:27+0000
- **window: 16.08 days**, from 2026-12-03T20:10:20+0000 (the clock restarts after any outage longer than 24h; restarts so far: 1)
- wall-clock coverage of the window: **100.0%** (16.08 days with a poll at least every 15 min)
- polls answered: 99.9% (3 failed polls, each one an alert) — a dead box takes no polls, so this figure alone cannot show an outage
- OUTAGE 672.4h: no snapshot from 2026-11-05T19:47:58+0000 to 2026-12-03T20:10:20+0000
- bot states seen: {'running': 4656}; max concurrent open trades: 3

## Trading (dry-run DB)

- 6 trades (2 open, 4 closed, 0 wins)
- mean profit ratio on closed trades: -10.5097%

## Latest parity report

# Parity report — DonchianBreakout17 (as of 2026-12-19)

- dry-run trades: 6  |  backtest trades: 1  |  matched: 1
- mean |profit delta| on matched closed trades: 0.0459%
- **dry-run only (backtest missed):** ALGO/USDT@2026-12-04, NEAR/USDT@2026-12-04, ZEC/USDT@2026-12-04, UNI/USDT@2026-12-19, LINK/USDT@2026-12-19

## What this review cannot tell you

- Nothing here validates the *strategy* — dry-run measures execution reality (uptime, fills, parity), not edge.
- A clean 30-day window is also fresh holdout data accruing on the ledger; spending it still requires HG2b.

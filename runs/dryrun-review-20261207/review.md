# Dry-run review — generated 2026-12-07T11:48

**Interim review** — 3.77 days observed, 26.2 to go before the 30-day gate can be judged.

## Observation

- 1117 snapshots from 2026-11-05T17:22:47+0000 to 2026-12-07T14:44:36+0000
- **window: 3.77 days**, from 2026-12-03T20:10:20+0000 (the clock restarts after any outage longer than 24h; restarts so far: 1)
- wall-clock coverage of the window: **100.0%** (3.77 days with a poll at least every 15 min)
- polls answered: 99.7% (3 failed polls, each one an alert) — a dead box takes no polls, so this figure alone cannot show an outage
- OUTAGE 672.4h: no snapshot from 2026-11-05T19:47:58+0000 to 2026-12-03T20:10:20+0000
- bot states seen: {'running': 1114}; max concurrent open trades: 3

## Trading (dry-run DB)

- 4 trades (0 open, 4 closed, 0 wins)
- mean profit ratio on closed trades: -10.5097%

## Latest parity report

# Parity report — DonchianBreakout17 (as of 2026-12-07)

- dry-run trades: 4  |  backtest trades: 0  |  matched: 0
- **dry-run only (backtest missed):** ALGO/USDT@2026-12-04, NEAR/USDT@2026-12-04, ZEC/USDT@2026-12-04, ALGO/USDT@2026-12-06

## What this review cannot tell you

- Nothing here validates the *strategy* — dry-run measures execution reality (uptime, fills, parity), not edge.
- A clean 30-day window is also fresh holdout data accruing on the ledger; spending it still requires HG2b.

# Dry-run review — generated 2026-12-03T17:12

**Interim review** — 0.0 days observed, 30 to go before the 30-day gate can be judged.

## Observation

- 31 snapshots from 2026-11-05T17:22:47+0000 to 2026-12-03T20:10:20+0000
- **window: 0.0 days**, from 2026-12-03T20:10:20+0000 (the clock restarts after any outage longer than 24h; restarts so far: 1)
- wall-clock coverage of the window: n/a (0.0 days with a poll at least every 15 min)
- polls answered: 93.5% (2 failed polls, each one an alert) — a dead box takes no polls, so this figure alone cannot show an outage
- OUTAGE 672.4h: no snapshot from 2026-11-05T19:47:58+0000 to 2026-12-03T20:10:20+0000
- bot states seen: {'running': 29}; max concurrent open trades: 2

## Trading (dry-run DB)

- 2 trades (2 open, 0 closed, 0 wins)

## Latest parity report

# Parity report — DonchianBreakout17 (as of 2026-12-03)

- dry-run trades: 2  |  backtest trades: 0  |  matched: 0
- **dry-run only (backtest missed):** ETH/USDT@2026-11-05, UNI/USDT@2026-11-05

## What this review cannot tell you

- Nothing here validates the *strategy* — dry-run measures execution reality (uptime, fills, parity), not edge.
- A clean 30-day window is also fresh holdout data accruing on the ledger; spending it still requires HG2b.

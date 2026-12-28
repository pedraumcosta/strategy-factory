# Dry-run review — generated 2026-12-28T12:58

**Interim review** — 24.82 days observed, 5.2 to go before the 30-day gate can be judged.

## Observation

- 7172 snapshots from 2026-11-05T17:22:47+0000 to 2026-12-28T15:57:32+0000
- **window: 24.82 days**, from 2026-12-03T20:10:20+0000 (the clock restarts after any outage longer than 24h; restarts so far: 1)
- wall-clock coverage of the window: **100.0%** (24.82 days with a poll at least every 15 min)
- polls answered: 100.0% (3 failed polls, each one an alert) — a dead box takes no polls, so this figure alone cannot show an outage
- OUTAGE 672.4h: no snapshot from 2026-11-05T19:47:58+0000 to 2026-12-03T20:10:20+0000
- bot states seen: {'running': 7169}; max concurrent open trades: 10

## Trading (dry-run DB)

- 15 trades (9 open, 6 closed, 0 wins)
- mean profit ratio on closed trades: -10.4024%

### Excursions while open (net of fees)

| pair | opened | result | best | worst |
|---|---|---|---|---|
| ALGO/USDT | 2026-12-04 12:46 | -10.16% | +0.81% | -10.99% |
| NEAR/USDT | 2026-12-04 12:46 | -11.39% | +1.76% | -11.39% |
| ZEC/USDT | 2026-12-04 12:46 | -10.36% | +5.36% | -10.69% |
| ALGO/USDT | 2026-12-06 00:00 | -10.13% | +0.56% | -10.29% |
| UNI/USDT | 2026-12-19 00:00 | open | +8.53% | -4.58% |
| LINK/USDT | 2026-12-19 00:10 | open | +2.80% | -5.84% |
| AVAX/USDT | 2026-12-20 00:00 | -10.21% | -0.20% | -10.21% |
| ETH/USDT | 2026-12-20 00:00 | open | +3.69% | -7.57% |
| ADA/USDT | 2026-12-20 00:00 | open | +1.29% | -9.09% |
| LTC/USDT | 2026-12-20 00:00 | open | +1.08% | -8.67% |
| TRX/USDT | 2026-12-20 00:00 | open | +1.35% | -2.42% |
| DOGE/USDT | 2026-12-23 00:00 | open | +0.31% | -9.09% |
| ZEC/USDT | 2026-12-23 00:00 | -10.17% | -0.17% | -10.17% |
| BNB/USDT | 2026-12-23 00:00 | open | +2.96% | -3.68% |
| XRP/USDT | 2026-12-25 00:00 | open | +2.46% | -6.39% |

Best and worst are hindsight bounds from the bot's stored price extremes — not results a rule could have banked. A pattern here justifies defining and replaying a causal exit, nothing more.

## Latest parity report

# Parity report — DonchianBreakout17 (as of 2026-12-28)

- dry-run trades: 15  |  backtest trades: 12  |  matched: 12
- mean |profit delta| on matched closed trades: 1.2653%
- **dry-run only (backtest missed):** ALGO/USDT@2026-12-04, NEAR/USDT@2026-12-04, ZEC/USDT@2026-12-04

## What this review cannot tell you

- Nothing here validates the *strategy* — dry-run measures execution reality (uptime, fills, parity), not edge.
- A clean 30-day window is also fresh holdout data accruing on the ledger; spending it still requires HG2b.

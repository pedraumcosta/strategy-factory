# Dry-run review — generated 2026-12-21T10:20

**Interim review** — 17.71 days observed, 12.3 to go before the 30-day gate can be judged.

## Observation

- 5129 snapshots from 2026-11-05T17:22:47+0000 to 2026-12-21T13:16:51+0000
- **window: 17.71 days**, from 2026-12-03T20:10:20+0000 (the clock restarts after any outage longer than 24h; restarts so far: 1)
- wall-clock coverage of the window: **100.0%** (17.71 days with a poll at least every 15 min)
- polls answered: 99.9% (3 failed polls, each one an alert) — a dead box takes no polls, so this figure alone cannot show an outage
- OUTAGE 672.4h: no snapshot from 2026-11-05T19:47:58+0000 to 2026-12-03T20:10:20+0000
- bot states seen: {'running': 5126}; max concurrent open trades: 7

## Trading (dry-run DB)

- 11 trades (7 open, 4 closed, 0 wins)
- mean profit ratio on closed trades: -10.5097%

### Excursions while open (net of fees)

| pair | opened | result | best | worst |
|---|---|---|---|---|
| ALGO/USDT | 2026-12-04 12:46 | -10.16% | +0.81% | -10.99% |
| NEAR/USDT | 2026-12-04 12:46 | -11.39% | +1.76% | -11.39% |
| ZEC/USDT | 2026-12-04 12:46 | -10.36% | +5.36% | -10.69% |
| ALGO/USDT | 2026-12-06 00:00 | -10.13% | +0.56% | -10.29% |
| UNI/USDT | 2026-12-19 00:00 | open | +5.76% | -0.73% |
| LINK/USDT | 2026-12-19 00:10 | open | +2.47% | -2.53% |
| AVAX/USDT | 2026-12-20 00:00 | open | -0.20% | -6.36% |
| ETH/USDT | 2026-12-20 00:00 | open | +0.93% | -5.25% |
| ADA/USDT | 2026-12-20 00:00 | open | +1.29% | -5.43% |
| LTC/USDT | 2026-12-20 00:00 | open | +1.08% | -6.00% |
| TRX/USDT | 2026-12-20 00:00 | open | -0.09% | -2.00% |

Best and worst are hindsight bounds from the bot's stored price extremes — not results a rule could have banked. A pattern here justifies defining and replaying a causal exit, nothing more.

## Latest parity report

# Parity report — DonchianBreakout17 (as of 2026-12-21)

- dry-run trades: 11  |  backtest trades: 3  |  matched: 3
- mean |profit delta| on matched closed trades: 0.0459%
- **dry-run only (backtest missed):** ALGO/USDT@2026-12-04, NEAR/USDT@2026-12-04, ZEC/USDT@2026-12-04, AVAX/USDT@2026-12-20, ETH/USDT@2026-12-20, ADA/USDT@2026-12-20, LTC/USDT@2026-12-20, TRX/USDT@2026-12-20

## What this review cannot tell you

- Nothing here validates the *strategy* — dry-run measures execution reality (uptime, fills, parity), not edge.
- A clean 30-day window is also fresh holdout data accruing on the ledger; spending it still requires HG2b.

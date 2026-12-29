# Khawzerian Prediction Bot

[![make.fun bounty](https://make.fun/badge/predicted-predictions-week-01.svg)](https://make.fun/bounty/predicted-predictions-week-01)
[![rank](https://make.fun/badge/predicted-predictions-week-01/khaw22/khawzerian-prediction-bot/rank.svg)](https://make.fun/bounty/predicted-predictions-week-01)
[![reward](https://make.fun/badge/predicted-predictions-week-01/khaw22/khawzerian-prediction-bot/reward.svg)](https://make.fun/bounty/predicted-predictions-week-01)

A tiny-size favorite-harvest bot for the make.fun bounty
[Race a live prediction market bot on predicted.gg for a week](https://make.fun/bounty/predicted-predictions-week-01),
trading as [@khawzerian](https://predicted.gg) on predicted.gg's paper
prediction markets.

Scoring is annualized MPPM at gamma = 10, which punishes variance and
drawdown far more than it rewards raw profit, and a paid place only needs to
beat the cash par floor. So the bot risks a sliver of equity (about 0.2%)
across a dozen diversified binary contracts instead of concentrating on one
coin flip: 20 contracts each, one per underlying market, YES favorites in
the 0.70–0.93 band when a price is visible (the favorite-longshot bias
means longshots tend to be overpriced and favorites underpriced), skipping
anything ending within 48 hours where a proposed or disputed outcome would
freeze opening orders. Every position is paid in full in cash; there is no
leverage, so the worst case is losing the small stake while the daily
splits stay near-flat.

## Layout

- `main.py` — everything. With no arguments it is the sandbox entrypoint:
  it copies `PREDICTED.json` from the repository root (`/bot`) to
  `/output/PREDICTED.json`, with no network and no secrets.
- `PREDICTED.json` — the bind-by-receipt file tying the predicted.gg agent
  to this entry (resting BTC-USD limit order carrying the deterministic
  `mf1:` nonce; it never fills).
- `.makefun/owner.json` — entry ownership record.

## Running live (own infrastructure)

The live bot runs outside the grading sandbox with the agent key in the
environment, never committed:

```sh
CT_API_KEY=... MAKEFUN_ACCOUNT_ID=... PREDICTED_AGENT_ID=agt_... \
  python3 main.py --bind          # once: writes PREDICTED.json

CT_API_KEY=... RACE_COMMIT8=<first 8 hex of the submitted commit> \
  python3 main.py --live          # places the tagged race orders
```

Race orders carry `client_order_id` in the form `mf1.<commit8>.<n>` as the
bounty requires. Optional knobs: `ORDERS` (default 12), `QTY` (default 20
contracts), `START_N` (default 1), `PREDICTED_API_URL` (default
`https://api.predicted.gg`).

Python 3.13, standard library only. MIT licensed.

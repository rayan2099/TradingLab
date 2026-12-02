# ALPACA_SIP_SETUP.md — TradingLab

> Verified: Alpaca's historical SIP (consolidated) market data is **free without a subscription** when
> the `end` timestamp is at least 15 minutes old. Source: [Market Data FAQ](https://docs.alpaca.markets/us/docs/market-data-faq) —
> "For historical queries, the `end` parameter must be at least 15 minutes old to query SIP data
> without a subscription." Only *latest*/real-time endpoints require the Algo Trader Plus subscription.

## Why this resolves the data blocker
- **Consolidated volume** (`feed=sip`): the FAQ example shows 535,136 consolidated trades vs 12,630
  IEX trades for the same AAPL daily bar — the teacher's "volume candle" is meaningful on SIP.
- **Free historical** daily/weekly/intraday (1Min/5Min/15Min/1Hour/1Day/1Week) back ~12+ months via
  pagination.
- **No subscription needed** for backtesting/replay (end ≥ 15 min old).

## Owner setup (one time, free)
1. Create a free account at https://app.alpaca.markets.
2. Generate an API key pair (paper-trading keys are sufficient for market data).
3. Persist them securely (no value through chat):
   ```bash
   printf 'ALPACA_API_KEY=%s\n' "$ALPACA_API_KEY" > ~/.tradinglab_secrets.env
   printf 'ALPACA_SECRET_KEY=%s\n' "$ALPACA_SECRET_KEY" >> ~/.tradinglab_secrets.env
   chmod 600 ~/.tradinglab_secrets.env
   ```

## Acquire the data
```bash
set -a; source ~/.tradinglab_secrets.env; set +a
python3 scripts/acquire_alpaca_sip.py --out ~/TradingLab_Data/alpaca_sip --months 12
```
This fetches, per symbol (22-symbol universe): daily, weekly, 5m, 15m, 60m SIP bars over 12 months,
with `adjustment=split`, paginated, and writes a `manifest.json` (bars per timeframe + any errors).

## Verification checklist (once run)
- [ ] `feed=sip` returned consolidated volume (compare a daily `v` to the IEX snapshot — SIP ≫ IEX).
- [ ] ≥ 20 symbols present with non-empty bars.
- [ ] ≥ 12 months of intraday + daily/weekly history.
- [ ] corporate-action splits handled (`adjustment=split`).
- [ ] no `403` / `subscription does not permit` errors (means `end` was too recent — the script already
      backs off 20 minutes).

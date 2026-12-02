# SAUDI_MARKET_DATA.md — TradingLab

> Investigation of authorized Saudi (Tadawul) market-data providers, 2026-12-02. **This corrects the
> earlier assumption that "no authorized retail API exists."** No purchase made; prices are list
> figures to be confirmed before any authorization.

## SAHMK (sahmk.sa) — the primary candidate (Tadawul-licensed)

- **Licensed by تداول السعودية (Saudi Exchange)** — footer states "مرخص من تداول السعودية".
- Endpoint: `GET https://api.sahmk.sa/api/v1/historical/{symbol}/?interval=&from=&to=&limit=&offset=`.
- **Timeframes:** `1min`, `5min`, `15min`, `30min`, `60min`, `1d`, `1w`, `1mo`.
- **Fields:** open/high/low/close/volume + `adjusted_close`, `turnover`, `trade_count`.
- **Tiered access (the critical constraint):**
  | Plan | Historical intervals available |
  |---|---|
  | Free | none |
  | Starter | `1d`, `1w`, `1mo` |
  | Pro | + `15min`/`30min`/`60min` (90 days each) |
  | Business | + `5min` (90 days); 15/30min to 6 months; 60min to 1 year |
  | Enterprise | `1min` + custom depth |
- Python SDK: `github.com/sahmk-sa/sahmk-python`; MCP server for AI agents also available.

**Implication:** SAHMK provides the teacher's exact timeframes (5m/15m/60m/1d/1w) with OHLCV + volume +
turnover, Tadawul-licensed. The limitation is **historical depth by tier** — intraday (5m/15m) is
capped at ~90 days on the Business tier, so only recent teacher examples are reconstructible unless a
deeper tier is authorized.

## Q4 (q4.sa)

- Has `get-price-history` (market) endpoint; API reference exists at `q4.sa/docs/api-reference/market/get-price-history`.
- Detail on timeframes/volume/licensing not yet confirmed (content truncated). Treat as a secondary
  candidate to compare against SAHMK before any decision.

## Argaam (developer.argaam.com)

- Market Data Layer API (sandbox documented). Historical/timeframe/volume detail not yet confirmed.
  Treat as a third candidate.

## Next step (no purchase without authorization)

Confirm SAHMK pricing tiers (sahmk.sa/developers/pricing) and whether the Business tier's 90-day
5-minute coverage is sufficient to reconstruct the teacher's recent chart examples; then compare Q4
and Argaam on the same dimensions (coverage, volume completeness, timeframes, price). The owner must
authorize any paid tier before purchase.

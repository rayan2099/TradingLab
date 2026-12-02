# MARKET_DATA_SOURCES.md — TradingLab

> Authorized market-data options for the two market contexts, evaluated for availability, coverage,
> granularity, licensing, and cost. **No subscription has been purchased; none will be without
> authorization.** Price-only and price+volume experiments are separated so the volume limitation does
> not block price-only methodological work.

## Current (free) source

| Source | Feed | Coverage | Granularity | Licensing | Cost |
|---|---|---|---|---|---|
| **Alpaca (IEX)** | IEX single-venue | US equities, ~2 years free | 1-min bars (5-min aggregated in the lab) | permissive for research | $0 (paper/free tier) |

**Limitation (verified):** IEX is ~2–3 % of US consolidated volume, so the volume dimension is not a
faithful proxy for the teacher's consolidated-volume concept. Price geometry is fine.

## Authorized alternatives (not purchased)

| Source | Feed | Coverage | Granularity | Licensing | Cost (approx) |
|---|---|---|---|---|---|
| **Polygon.io** | SIP **consolidated** US equities | full history | 1-min / tick | research-friendly | from ~$29–79/mo (Stocks Basic–Advanced) |
| **Alpaca (paid)** | SIP consolidated (US bundle) | full history | 1-min / tick | research-friendly | ~$99/mo US equity bundle |
| **IEX Cloud** | IEX only | US | 1-min | research-friendly | legacy/limited |
| **Tadawul (official)** | Saudi equities | full | 1-min/tick | **licensed vendors only** (Refinitiv/Bloomberg/Eikon) | institutional, high |
| **TickerChart (Saudi)** | Tadawul + Saudi equities | full | tick/1-min | **no public retail API** | 129 SAR/mo (pro bundle) + 50 SAR live data |

## Decision rule

- **Price-only examinations** proceed on the existing Alpaca IEX 5-min data now.
- **Volume-sensitive examinations** remain `UNKNOWN`/unscored on IEX data until a consolidated US
  source (Polygon or Alpaca paid) or Tadawul data is authorized — do not score a volume claim against
  a single-venue feed.
- **Tadawul** (the teacher's native market) has no authorized retail API; TickerChart is the visual
  reference but not a data source. This must not block US-market price-only experiments.

## Experiment category → data requirement

| Category | Requires | Current status |
|---|---|---|
| Candle geometry (gap/engulfing/doji) | price OHLC only | ✅ proceeds on IEX |
| Zone/level identification | price OHLC only | ✅ proceeds on IEX |
| Volume candle / volume interpretation | **consolidated volume** | ⚠️ UNKNOWN until a consolidated/Tadawul source |
| Session/timing-sensitive patterns | native session calendar | ⚠️ US vs Tadawul session mismatch documented |

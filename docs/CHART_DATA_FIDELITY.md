# CHART_DATA_FIDELITY.md — TradingLab

> Whether the self-rendered charts (and the data behind them) preserve what Abu Abdullah's methodology
> requires. Verified against the actual Alpaca dataset (`alpaca_v5_20261202_114756`).

## Verified facts (measured, not assumed)

| Property | Value | Methodology impact |
|---|---|---|
| Feed | **Alpaca IEX, single-venue** | IEX is ~2–3 % of US consolidated volume — a "volume candle" here is NOT a consolidated-volume candle |
| Timeframe | native **5-minute** | 15m/60m/daily/weekly must be **aggregated**, not assumed present |
| Sessions | 19 sessions, **6.5 h each** (09:30–16:00 ET) | intraday bars are complete; the 18 "gaps" are session boundaries, not missing bars |
| Missing intraday bars | **0** (18 inter-session gaps only) | no fabricated bars needed |
| Corporate actions | none in window (no splits) | candle prices are action-clean |
| Market | **US equities** (AAPL/MSFT/NVDA) | the teacher teaches **Tadawul (Saudi)** — 10:00–15:00, ~5 h sessions, different volume/session characteristics |

## Consequences for the methodology

1. **Volume must be treated with uncertainty.** `volume_rank` (by-eye proxy) on IEX is a *relative*
   rank, not the teacher's consolidated-volume judgment. The deterministic layer already reports
   `volume:UNKNOWN` and only feeds the model the *rank* — this is correct; do not let a single-venue
   spike drive a "volume candle" claim as if it were consolidated.
2. **Timeframe aggregation** for 15m/60m/240m must be built from the 5m bars before claiming those
   timeframes are examined (the autonomous demo currently uses 5m only).
3. **Saudi vs US session structure** means the teacher's intraday patterns (15m/5m inside a daily/weekly
   zone) transfer in *shape* but not in session timing; any Tadawul-specific timing assumption must not
   be silently applied to US bars.
4. **Where data quality prevents a valid methodological interpretation, report UNKNOWN** rather than
   inferring (e.g. consolidated volume, Saudi session gaps).

## Verdict

Self-rendered charts are **faithful for price geometry and 5m candle structure**, but **IEX volume is
not a faithful proxy for the teacher's consolidated-volume concept** — the volume gate must remain
conservative (`UNKNOWN`) until consolidated or Tadawul data is available.

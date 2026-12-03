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

---

## Round 2 acquisition review (2026-12-03, Claude; nothing bought, no account or trial created)

Requirement set by the owner: 20 Saudi stocks across sectors and liquidity; ≥ 12 months of 5m **and**
15m bars; daily/weekly context; exchange volume; and the periods of the teacher's examples (his X/Telegram
charts are mostly **2024 – mid-2026**).

| Source | 5m history | 15m history | Daily / weekly | Volume | Price (list, excl. VAT) | Licence for our use | Meets 12 m intraday? |
|---|---|---|---|---|---|---|---|
| **SAHMK** API (Tadawul-licensed) | Business: 90 days | Business: 6 months (Pro: 90 days) | Starter+; depth not stated | Yes (+ turnover, trade count) | Free 0 (no history) · Starter 149 · Pro 499 · **Business 1,499 SAR/month** · Enterprise: quote | Internal storage, research and backtesting allowed; no raw redistribution; label "مقدمة من سهمك" if displayed | **No** on self-serve tiers (60m reaches 1 year). Enterprise depth "by agreement" |
| **Saudi Exchange** (official) | Tick data; trading history since 1993 (equities) per eReference Data page | derivable from ticks | Yes | Yes (exchange source) | Fees schedule (search snippets, **not read directly**: site returns 403 to automated fetches) lists Historical Data and tick-data **licences at ~30,000 SAR/yr**. These appear to be **distribution** licences, not an end-user purchase. eReference Data per-user packages (Business 200 / Private 50 SAR, period unclear) cover reference and history 'up to 10 years', granularity unstated | Licence agreement via the Exchange's customer service | **Possibly**, the only source shown to hold intraday history back to the teacher's periods. Product, price and licence type **unverified**: needs a quote |
| **TickerChart** (teacher's own tool) | Charts show months of 15m (his 2024–25 screenshots) | same | Yes | Yes | **iPhone app** in-app purchase: Saudi market $29.99/month (two weeks $21.99); desktop pricing not read (site is a JS shell) | Export rights **not found**; site is a JS shell, terms unread | Unknown: depends on whether the desktop app exports candles and what its terms allow |
| **Q4** (q4.sa) | none | none | Daily since listing, 1w, 1mo | Yes | Individual 199 SAR/month; API "coming soon" (waitlist) | No resale/repackaging; automated access only via approved APIs | **No** (no intraday) |
| **Argaam** Market Data Layer API | today only | today only | EOD history ("30+ years") | not confirmed | Sales-quoted (sales@argaam.com) | Delayed per Tadawul distribution agreement | **No** (no intraday history) |
| **Twelve Data** | not stated | not stated | XSAU listed, "Delay: EOD" | yes on time_series | Pro from $99/month | Personal/internal use | Very unlikely |
| **EODHD** | 5m from Oct 2020 for "other exchanges", **no 15m** | resample from 5m | – | yes | $29.99/month (intraday plan) | Personal plan | **Saudi coverage not confirmed**; an EODHD forum reply says they do not carry Saudi stocks |
| **TradingView** | listed; bar depth not stated | – | – | – | Tadawul real-time add-on ~$29.95/month (unverified) | Export of bars not stated; ToS generally prohibit bulk extraction | Unknown, not a data licence |

Local entitlements found: none with data. A TickerChart workspace file among the owner's downloads is a
**workspace** only (layouts, drawings, indicator settings), no price history. No TickerChart or
other market-data application is installed on the Mac.

### What is achievable, cheapest first
1. **Free, now:** SAHMK free tier has no history; Q4 Limited has no market data. There is **no free path** to Saudi intraday history.
2. **TickerChart one-month trial of value (USD 29.99):** the only low-cost route that might reach the teacher's periods, and only if its export is permitted. Needs the owner to check the export function and terms in their own account (or authorise one month).
3. **SAHMK Business, 1 month (SAR 1,499 + VAT):** today: 15m for 6 months, 5m for 90 days, 60m for 1 year, for any of the 20 stocks. Running it for 6 more months would accumulate 12 months of 15m forward, but never the teacher's 2024–25 periods.
4. **Saudi Exchange historical/tick data:** the only source indicated to cover 12 months+ of intraday and the teacher's periods. The ~SAR 30,000/yr figures seen in search snippets look like distribution licences; an end-user research quote is needed. Unverified.

Not done: no account, trial, form or purchase. Prices are list figures read on 2026-12-03 (SAHMK pricing page and historical docs; Q4 pricing, docs and terms; Argaam developer catalogue; Twelve Data and EODHD pricing; Saudi Exchange fees via search snippets only, because the site blocks automated fetches). TickerChart and Saudi Exchange pages were not read directly. Confirm before any authorisation.

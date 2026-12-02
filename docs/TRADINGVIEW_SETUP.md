# TRADINGVIEW_SETUP.md — TradingLab

> Preparation for integrating the chart platform as the operational environment. Status:
> **UNVERIFIED** — nothing here has been tested; it records requirements and a concrete acceptance
> test, and flags what must be checked before use.

> **Correction from the transcripts (lesson 5):** the teacher's own platform is **TickerChart
> (تيكر شارت)** — Saudi Tadawul, الباقة الاحترافية (professional bundle, 129 SAR/month) + live data
> (50 SAR/month), desktop/laptop only. His screen design is: 5m (1 week), 15m (3 months), "متابعة"
> watch (2 weeks), 1h (3 months), daily (1 year), weekly (5 years), plus MA200, RSI, volume, and
> market scanners (الأكثر ارتفاعاً / الأكثر انخفاضاً / الراصد / السيولة). TradingView is named in the
> mission as an option, but the methodology is taught on Saudi equities via TickerChart — the
> autonomous-navigation target must reconcile this (see `docs/COURSE_TO_CODE.md` "How the lab differs
> from the course" for the crypto/Tadawul market gap).

## 1. Access methods (authorized + ToS-respecting)

TradingView has **no public API for third-party chart navigation**. The realistic authorized methods:

| Method | What it gives | Requirements | Use |
|---|---|---|---|
| **A. Browser automation** (Playwright / Puppeteer against the owner's logged-in session) | full chart UI navigation + screen capture | the owner's TradingView account + a persistent browser profile; ToS check required | the operational navigation path |
| **B. Headless chart capture** (same browser, headless) | chart screenshots on a schedule | same as A | internal observation only |
| **C. TradingView data REST/WebSocket** | OHLCV data via an official API key | a TradingView paid plan + API key; data licensing check | *data*, not navigation — the deterministic engine already has Alpaca data, so this is optional |

**Method A is the intended path.** It is not built yet; this doc is the setup for it.

## 2. Browser requirements

- A Chromium-family browser with **Playwright** (or Puppeteer) and a **persistent, logged-in
  TradingView profile** (cookies kept out of the repo; store the profile path in `runtime/.env`).
- JavaScript enabled; no ad-blocker that hides TradingView's chart canvas.
- A deterministic way to locate the chart element (TradingView DOM changes; use a data-testid or the
  chart container selector, and re-verify on every run).

## 3. Authentication requirements

- **Session:** the owner logs in once in the persistent profile; the harness reuses the session and
  detects expiry (redirect to login) as a fail-closed condition — never stores the password.
- **Optional data key:** if Method C is used, `TRADINGVIEW_API_KEY` (never committed).

## 4. Navigation mapping (deterministic oracle first)

The engine already has a deterministic viewport (`runtime/chart_v53.py`): `set_timeframe`, `zoom`,
`pan`, `inspect_candle`, `volume_profile`, `render`. TradingView navigation must mirror these ops:

| Deterministic op | TradingView action |
|---|---|
| `set_timeframe(f)` | switch interval to f (5/15/60/1D/1W) |
| `zoom(to)` | zoom in/out to the same candle count |
| `pan(...)` | scroll to the same right edge; clamp at the last closed candle |
| `inspect_candle(frame, t)` | read OHLCV + volume for candle t |
| `render` | capture the viewport |

## 5. Autonomous navigation acceptance test

The acceptance test proves the browser view matches the deterministic engine **before** any AI relies
on it. Run, for a fixed symbol + cutoff:

1. Pick a symbol and a cutoff; compute the deterministic view (`chart_v53` bars for frame f).
2. Drive TradingView (Method A) to that symbol + interval f + the same right edge.
3. Read back the visible candles' OHLCV and compare to the deterministic bars:
   - **Pass:** for the visible closed candles, OHLCV matches within tick rounding; no candle after
     the cutoff is visible; timeframe, symbol and candle count match.
   - **Fail closed:** any mismatch (a future candle shown, wrong interval, missing symbol) fails the
     test and blocks the AI path.
4. Repeat on 5, 15, 60, 1D, 1W and on two symbols before enabling autonomous use.

This is the same `FUTURE_CANDLE` / closed-bar discipline the deterministic engine already enforces
(`semantic_v53` fails closed if a candle after the cutoff appears).

## 6. Constraints

- Manual screenshots from the owner must not become an operational dependency (mission §6).
- Real-money execution stays disabled; TradingView integration is for **navigation and observation**,
  not order routing.
- Data licensing: do not redistribute TradingView-rendered data; use Alpaca/other licensed feeds for
  the deterministic bars.

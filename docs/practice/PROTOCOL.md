# Practice protocol: SAR 1,000 virtual trading on Abu Abdullah's method

Pre-registered 2026-12-03, **before** the full Period A simulation was run.
Code: [`practice/`](../../practice/). Status: IMPLEMENTED, TESTED (synthetic + no-look-ahead check on private data).

## Data and leakage controls
- Data: private Alpaca **SIP** bars for 22 US large caps (5m, 15m, daily), 2025-12-08 → 2026-12-02. Never committed. Location: `~/TradingLab_Data/alpaca_sip`.
- Regular session only (09:30–16:00 ET, DST-aware). The open and close prints are excluded from intraday volume-candle comparisons (US analogue of «شموع المزاد لا قيمة لها»).
- Higher-timeframe zones use daily bars **strictly before** the session date. Weekly bars are rebuilt from those days, and the latest (possibly unfinished) week is always dropped.
- Swings need k closed bars on the right, so the last k bars of any array can never be swings.
- `test_practice.NoLookAheadTests` re-evaluates 25 random bars with everything after the bar deleted. The decision, stop, target and patterns must be identical.
- **Model-memory control:** all demo and simulation sessions are dated **July 2026 or later**, after the analyst model's training cutoff (June 2026). Earlier months serve only as zone history.
- Benchmarks B001/B002/B003 and the blind ZIPs were not opened.

## Periods
| Period | Dates | Use |
|---|---|---|
| Warm-up | 2025-12-08 → 2026-06-30 | zone history only |
| **A: simulation** | 2026-07-01 → 2026-09-30 | v1 (frozen in this commit) run once. Demo sessions were drawn from here. A smoke test on Jul 1–10 was run before this commit to check the code; it changed nothing. |
| **B: untouched test** | 2026-10-01 → 2026-12-02 | v1 and v2 (fixes from the Period A mistakes review) each run **once** |

## The coded method (v1). Teacher rules are cited to `docs/CANDLES_VOLUME_RULES.md` (CVR)
- **Higher-timeframe buyer zones (CVR §2.1a):** previous bottom; volume candle price rose from; prominent buying candle (daily ≥ 3 %, weekly ≥ 10 %; zone = low→close); broken previous high; broken long selling candle (انتفاء السلبية); close above a volume candle after a decline; Fibonacci 50–61.8 %.
- **Seller zones (CVR §2.2a), used as obstruction:** unbroken previous tops; broken bottoms; prominent daily selling candles.
- **Entry (CVR §3.1):** a bullish 15m pattern completes on a bar close while price is in contact with a buyer zone. The patterns are bullish engulfing (single decision), false break, close above a selling candle (≥ 0.95 %), close above a volume candle, inside bar, fakey, failed bearish engulfing, pin bar, and broken buying candle then close above. «لا دخول إلا بنموذج لحظي داعم للصعود».
- **Stop:** the lowest point between («أدنى نقطة بينهما»), minus 0.05 %. Rejected if it exceeds **3 %** (msg 43).
- **Target:** **2R** (practice group: 2–3× the stop). Rejected if a seller zone starts above the entry and below the target.
- **Exit:** stop (checked first if stop and target fall in the same bar; gaps fill at the open), target, or the close of the 10th session.
- **System parameters** (not given by the teacher) are listed in `engine.PARAMS` and reported with every run.

## Account and costs
- SAR 1,000 = USD 266.67 at 3.75. Long only, no leverage, **fractional shares assumed**.
- 1 % equity risk per trade (RISK_POLICY), at most 3 open positions, notional capped by cash.
- The 5 % drawdown halt is *measured and reported* (RISK_POLICY: hard halt in paper/live, measured in backtests). Since 2026-12-03 (owner rule) `simulate` enforces it by default; `--halt 0` reproduces the round 1 tables.
- Fill at the **next bar's open**, slippage 2 bp per side. Commission scenarios: (a) zero commission (e.g. [Riyad Capital](https://www.riyadcapital.com/us-market) basic plan); (b) 0.5 %, min USD 0.50, max USD 3 ([Raseed](https://raseedinvest.com/en/support/how-much-does-raseed-charge-per-trade)); (c) USD 1.99 minimum per order ([Sahm Capital](https://www.sahmcapital.com/pricing)). All three come from a web-search summary, not verified on the brokers' fee pages.

## Baselines and reporting
- Matched random entries: same symbol, stop % and 2R target, at a random bar in the same period (200 reps).
- Equal-weight buy-and-hold of the 22 stocks.
- Report trade count, win rate, mean R with a 95 % CI, return, max drawdown and fees. A positive result on fewer than ~100 trades is labelled inconclusive.

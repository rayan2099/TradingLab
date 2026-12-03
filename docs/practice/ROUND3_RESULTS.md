# Round 3 results: the method on US speculative top gainers (Eval, 2026-09-01 → 12-02)

Pre-registered in [ROUND3_PROTOCOL](ROUND3_PROTOCOL.md) (commit 83cd12f) before any new symbol was fetched.
Every run below happened **once**, after the freeze. Data: authorized Alpaca SIP (free historical feed),
150-stock universe U3 plus SPY, never committed. Symbols, fills and journals stay private in
`~/TradingLab_Data/experiments/round3_20261203/`; this public file reports aggregates and session numbers only.

## Short answer
- **The coded method (engine v3, teacher-fidelity changes, top-gainer gate) is inconclusive:** 51 trades
  without the halt, mean −0.24R, 95 % CI −0.88…+0.40. Below the 100-trade bar, and the interval spans 0.
- **The one run with enough trades is indistinguishable from random entries:** v2 on all of U3,
  352 trades, mean −0.16R (CI −0.34…+0.02); matched random entries give a median −0.11R (5th–95th
  percentile −0.30…+0.04). That is "no edge as coded" for the ungated engine, on this data.
- **My discretionary sessions were positive but decide nothing:** 6 trades in 30 sessions, 4 wins,
  +5.23R as journaled, SAR 1,052.65, max drawdown 1.6 %, no halt. This result is fragile:
  - Applied mechanically (any bearish engulfing within 0.2 % of the post-entry high, exit at the next
    open), my own exit rule I-d would have exited 3 of the 4 winners early, for a total of about **+0.3R**
    (see Deviations).
  - Six trades is far too few either way.
- **The engine on the same 30 days lost and halted:** v2 4 trades −3.95R, v3 4 trades −3.34R; both reach
  the 5 % halt on their fourth trade.
- **The teacher's own test (`g#21784`) fails for the coded version:** the engine signalled before noon on
  the day's #1 gainer on only **5 of 65** Eval days (v3), 6 of 65 (v2).
- **The selection itself was a headwind (post hoc, label as such):** the #1 gainer at 10:00 ET fell a
  median **−2.0 %** to the close and rose on only 40 % of days. The 10:00 screen is a TradingLab
  assumption (category E), not the teacher's rule, so this confounds hypothesis 6 rather than testing it.

## Engine runs (Eval, zero commission + 2 bp slippage, SAR 1,000, 1 % risk)
The 5 % halt applies to every run (owner rule). The no-halt run is the full statistical sample.

| Run | With halt: trades / mean R / final SAR / halted | No halt: trades | mean R | 95 % CI | final SAR | max DD |
|---|---|---|---|---|---|---|
| **v3 + gate** (main) | 18 / +0.27 / 1,050.97 / 24 Sep | 51 | −0.24 | −0.88…+0.40 | 859.05 | 20.8 % |
| v2 + gate | 17 / +0.22 / 1,051.30 / 16 Sep | 76 | −0.20 | −0.59…+0.18 | 916.56 | 16.4 % |
| v2, all U3 | 14 / +0.24 / 987.53 / 3 Sep | **352** | −0.16 | −0.34…+0.02 | 568.15 | 55.7 % |

The halted runs stop opening trades on the halt date. Positions already open run to their exits, which
is how two of them end above SAR 1,000. That is **not** a result: same-day random entries on those trades
had medians of +0.34R (v3) and +0.61R (v2), at or above the engine.

**Random baselines (200 reps, no-halt samples):**

| Run | Engine mean R | Period-random median (p05…p95) | Same-day-random median (p05…p95) |
|---|---|---|---|
| v3 + gate | −0.24 | −0.09 (−0.68…+0.47) | 0.00 (−0.29…+0.37) |
| v2 + gate | −0.20 | −0.09 (−0.48…+0.39) | +0.01 (−0.21…+0.31) |
| v2, all U3 | −0.16 | −0.11 (−0.30…+0.04) | −0.10 (−0.20…+0.03) |

No run beats either baseline's 95th percentile. Dev (Jul–Aug, reported only, v3 unchanged):
- v3 + gate: 38 trades, −0.28R.
- v2 all: 253 trades, +0.10R (CI −0.14…+0.33).

The sign flip for v2-all between Dev and Eval is noise, not a regime.

## My 30 blind sessions (Eval)
- **Method.** One bar per decision, `pass` allowed, close-based stop, at most one trade, exit by the
  close of the 3rd later session. Sessions are numbered in date order.
- **Outcomes after the session close are sealed** and were opened only by `round3 resolve`.

| # | Outcome | R | Notes |
|---|---|---|---|
| 1 | stop | −1.59 | close-stop loss beyond 1R |
| 6 | target (sealed) | +2.00 | mechanical I-d exit: +0.99 |
| 7 | target, in session | +2.00 | mechanical I-d exit: +0.24 |
| 10 | target (sealed) | +2.00 | second order after the first voided; no I-d signal |
| 20 | stop | −1.18 | retest entry; engulf 2 bars after a lower high, not at the high |
| 22 | target (sealed) | +2.00 | mechanical I-d exit: −0.14 (held through in a batched step) |

**Totals:**
- 6 trades, 4 wins, +5.23R, mean +0.87R.
- SAR 1,000 → **1,052.65**; max drawdown 1.6 %; no halt.

**Engine on the same 30 days:**
- v2: 4 trades (+2.0, −1.2, −2.11, −2.64) = −3.95R.
- v3: 4 trades (+2.0, −1.2, −2.11, −2.03) = −3.34R.
- Under the 5 % halt both stop after trade 4: SAR ≈ 960 (v2) and ≈ 966 (v3).
- The engine and I never traded on the same day (overlap 0 of 30).

**Why I passed (23 passes; one more session ended with no fill).** The reasons were named in the
decision text, so my category-I habits can be scored separately:

| Main reason | Sessions |
|---|---|
| I-b: no structural stop within 3 % (wide bars on low-priced or gapping stocks) | 10 |
| I-c / `g#4222`: the 2R target sits inside a daily seller | 8 |
| I-a: the opening move was sold (>50 % retrace) | 3 |
| Downtrend with no zone-1 backbone (counter-trend bounce) | 1 |
| News event (+220 % gap) | 1 |

One more session triggered twice, but both fills were cancelled because the fill made the risk >3 %. It ended
with no trade.
- **Rules used by the trades.** All six used a structural stop (I-b) and checked room (I-c). None used a
  fixed engine stop.
- **What the result tests.** It is the teacher's method **plus** my I-rules, not the teacher's method alone.

## Verdicts on the six hypotheses (update to [ROUND3_DIAGNOSIS](ROUND3_DIAGNOSIS.md))
| # | Hypothesis | After round 3 |
|---|---|---|
| 1 | Incomplete understanding | **Still supported.** Applying AA's selection (top gainers, above the 15m 200 MA, close stop) did not turn the coded engine positive. The missing pieces (uptrend zone, market quality, batches, reading "is there room") are where my sessions differed. |
| 2 | Wrong zones | **Supported.** The engine found the #1 gainer before noon on 5 of 65 days. Its zones and patterns are not what moves these stocks. |
| 3 | Too rigid | **Partly.** Fixed 3 % stops exclude most low-priced movers (10 of my 23 passes). That is a Saudi-calibrated number (category M), and on $2–10 US stocks it rules out the trade, not the risk. |
| 4 | Context | **Supported, weakly.** My passes were mostly context (sellers overhead, downtrend, fading open). The engine has no "room to target" or "downtrend" layer. Six trades cannot confirm it helps. |
| 5 | Implementation | **Supported, then addressed.** v3 adds the close stop and filters. It did not rescue the engine (v3 ≈ v2). |
| 6 | No edge | **Still open for the method; leading explanation for the engine as coded.** v2-all, 352 trades, sits inside its random band. v3 + gate is under 100 trades. The selection rule faded on average, a confound that is ours, not the teacher's. |

## What this does and does not show
- It does **not** show the teacher's method has no edge. The coded version is a partial, assumption-laden
  translation (see [METHOD_TAXONOMY](METHOD_TAXONOMY.md)), and the discretionary sample is 6 trades.
- It **does** show the coded engine, even with the teacher's stop and selection, is indistinguishable
  from random entries on US speculative stocks over Sep–Nov 2026.
- **The defensible next step is forward data, not more backtests on the same months:** blind sessions on dates
  after 2026-12-02, with I-d applied strictly and every bar stepped singly, until there are about 30 trades.
- Money stays off, the halt stays on, and nothing is bought.

## Deviations (also recorded in the protocol)
See [ROUND3_PROTOCOL § Deviations](ROUND3_PROTOCOL.md#deviations-recorded-after-the-run-2026-12-03).

**Reproducibility.** The numbers above reproduce at commit a00454d (pre-gate). From the PTDP gate commit
on, `practice/simulate.py` always applies the 5 % halt and gate sizing, so the "no halt" runs no longer
reproduce at HEAD.

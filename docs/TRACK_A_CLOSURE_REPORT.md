---
type: closure report
track: A (does any price-and-volume entry rule have an edge worth trading?)
status: CLOSED by the owner (2026-12-13; final 2026-12-14, after the ETF test)
authorization: cmsg_01HQSEBXCPjGGo16mFvVNwDuUHGs4P4hKiY73z7tKbYV5G, cmsg_01HQSEBXCPjGGo16mFvVNwDuEbeNfezyQiYuUqpK2paUzf
cost: USD 0.00
---
# Track A closure report

**Result: no tested entry rule made reliable money after costs.** Paid model runs, training, data fetching and 2022/2023 US data stay off.

All results come from past data and coded rules. They do not prove that no edge exists anywhere, or that a skilled person reading charts could not do better.

## 1. What was tested

R is the amount risked on one trade. "Net" includes costs (round trip: 0.30% for Track A stocks and crypto, 0.10% for ETFs with 0.30% as a check, 0.20% for Phase 1 and 2).

### Phase 1 and 2: crypto indicator strategies (BTC, ETH, SOL)
| tested | result on 2025-01 to 2026-11 (start SAR 1,000) |
|---|---|
| Five 1h strategies: trend, mean reversion, momentum, breakout, volume | 506 to 910. All lost and all crossed the 5% drawdown line. Buy and hold: 508 to 520 |
| The same five, buying only in an uptrend | 888 to 1,044. Better, still failed |
| TrendRider, 4h | 1,013 on 15 trades. Never crossed the 5% line; far too few trades to show an edge |
| Candles with volume, 1h and 4h | 981 to 1,012. No edge |

None passed the scorecard. Two notes: the machine-learning slot was only a placeholder and made no trades, and Phase 2 used 2021-2024 crypto prices for design. That is separate from the protected 2022/2023 US stock data. Source: `docs/history/PHASE2_RESEARCH.md` and the Phase 1 scorecards.

### Track A, 15m and 60m: Abu Abdullah's zones and patterns as coded rules
| set | main row | trades | net R per trade (95% range) | random entries |
|---|---|---|---|---|
| v2/v3, six large caps, to 2026-08-01 | baseline 15m | 622 | -0.65 (-0.85, -0.45) | -0.70 |
| 16 other large caps | `above_sell`, the only lead | 68 | -0.29 (-0.68, +0.10) | -0.19 |
| 150 speculative names, 2026-05-15 to 07-31 | baseline 15m | 4,811 | -0.29 (-0.44, -0.13) | -0.33 |
| BTC/ETH/SOL 1h | baseline | 1,468 | -0.32 (-0.42, -0.24) | -0.34 |
| 100 US names, 2021 | baseline 60m | 4,129 | -0.25 (-0.35, -0.15) | -0.24 |
| 100 US names, 2021 | strict major zones 15m | 4,148 | -0.34 (-0.44, -0.25) | -0.34 |
| 100 US names, 2021 | MOD-MP-001 15m | 2,108 | -0.26 (-0.36, -0.16) | -0.26 |

Also ruled out: seller-zone clearance, fresh zones only, wider stops, pattern confluence, volume rank, the 200-bar average, breakeven stops, partial exits with a trail, and each pattern on its own. `above_sell` looked good on 29 trades (+0.51R) and then failed on the 16 other large caps and on 2021.

### Track A, daily bars: stocks and crypto (100 rows)
| set | result |
|---|---|
| 2021, about 1,850 liquid US stocks a day (56 rows) | 54 rows lost. The two positive rows (EMA pullback, first half) turned negative in the second half |
| 2026 to 08-01, 172 stocks (28 rows) | 19 rows positive on average, but none reliably better than random entries. Many rest on 1 to 13 trades, in stocks partly chosen for their volatility in the same months |
| Crypto, 2024-11 to 2025-12 (8 rows) | 7 slightly positive on 19 to 37 trades; not distinguishable from random |
| Crypto, 2026 to 08-01 (8 rows) | all 8 lost |

**Tight-base breakouts were the one repeatable signal.** They beat random entries in both halves of 2021 with the 2R and 10-day-low exits, but still lost money, even before costs.

**One of these 201 stock and crypto rows from v3 onward had a net range above zero:** impulse plus pullback in 2026, with a 5% stop and 12 trades. It rests on a few large winners in the pre-selected stocks, and its advantage over random is not reliable. With this many rows, a few false positives are expected.

### Track A, daily bars: 22 major US ETFs, 2021, 0.35% risk a trade (30 rows)
The last test, run once on 2026-12-14 with the rules committed first. Full 2021 at 0.05% cost a side:

| rule | trades | net R (95% range) | better than a random ETF? | account return | largest fall | 5% halt |
|---|---|---|---|---|---|---|
| ETF_1 momentum, trail | 70 | -0.08 (-0.43, +0.29) | no | -0.7% | 6.8% | 2021-12-01 |
| ETF_1 momentum, close under SMA50 | 49 | +0.10 (-0.36, +0.63) | no | +1.8% | 6.4% | 2021-12-01 |
| ETF_2 trend pullback, 3R | 79 | +0.52 (+0.01, +1.08) | no (-0.01R) | +2.9% | 2.3% | never |
| ETF_2 trend pullback, trail | 124 | +0.05 (-0.20, +0.30) | no | -1.1% | 3.2% | never |
| ETF_3 tight range, trail | 114 | +0.13 (-0.27, +0.57) | no | +3.3% | 5.4% | 2021-09-14 |

SPY returned +26.9% and 60/40 (SPY/IEF) +13.7%, price only. Holding SPY at each rule's own average invested share would have returned 5.0% to 8.7%, more than every rule. Lower risk and calmer assets
reduced the damage, but three of the five accounts still crossed 5%. ETF_2 with a 3R target made money in a rising year, but no more than random ETFs bought on the same days, and not reliably so at 0.15% a side.
Four of the 30 rows had a net range above zero: ETF_1 with the SMA50 exit in the first half (both cost levels), and ETF_2 3R in the first half and the full year (low cost only). None was reliably better than random
ETFs, and ETF_1 reversed to a reliable loss in the second half.

## 2. Why paid Track B was not justified

Track B would pay a language model to choose among these setups. The evidence does not support that:

1. **There was no edge to choose from.** Most setups did about as well as random entries with the same stop and exit.
2. **Costs were large against the risk.** On large-cap 15m setups the median stop was 0.56%, so a 0.30% round trip used about half of the amount risked. On daily tight bases it was still about 16%.
3. **No filter fixed it.** Every mechanical filter we tried left the result negative or too small a sample to trust.
4. **A paid run could not have settled the question.** The prepared runs covered five sessions, far too few trades to measure an edge this small.

This does not show that a model has no skill. It shows there was no measured base worth paying to build on.

## 3. Why every 2021 daily stock run hit the 5% halt

All 56 daily stock account simulations for 2021 (1% risk a trade) crossed the 5% line: between 2021-01-11 and 02-16 for the first half, and between 07-19 and 11-05 for the second. The 2021 15m/60m tests measured single trades, not an account, so they say nothing about the halt.

- **Losing streaks.** With 1% risk a trade, about five net losses in a row reach 5%. These strategies won only 12% to 34% of their trades.
- **Negative average.** 54 of the 56 rows lost money per trade, so the account drifted down.
- **Stops sat inside normal movement.** A 3% or 5% stop on one volatile stock is often hit by ordinary daily swings or an overnight gap. The median trade lasted 1 to 7 days.
- **SPY is a different bet.** It made +28.7% by holding about 500 companies all year with no stop. Even so, its own largest fall in 2021 was 5.4%, which would also have crossed a 5% line.

**The halt is strict even for a good system.** In a simple simulation of one trade at a time at 1% risk, the chance of hitting it within 100 trades was about:

| system | average per trade | chance of a 5% drawdown |
|---|---|---|
| tight base, 2021 | -0.29R | 100% |
| break-even after costs | 0.00R | 99% |
| a genuinely good system | +0.20R | 93% |

So the halt alone does not show that a strategy is bad; the negative average does. The halt did its job by stopping losing systems early. Whether 1% risk and a 5% halt fit together is a question for any future project. The ETF test tried 0.35% risk: three of its five full-year accounts still crossed 5%. No production limit was changed.

## 4. Limits of this evidence
- The zones, patterns and several thresholds are coded readings of written lessons.
- 2026 history is short, and the six large caps were already used for development.
- Trades on the same days are related, so the effective sample is smaller than the trade count.
- Daily bars cannot show whether a stop was hit before or after a same-day entry; those cases were counted as losses. The opposite assumption did not make tight base profitable.

## 5. Repository state
Checked on 2026-12-14 on `dev/2026-12-13-full-integration`:
- Working tree clean after this commit.
- No local machine path in any tracked file or anywhere in the branch history.
- All 11 frozen files match their pinned versions, including the six frozen code files.
- All suites pass: 1,148 tests, 4 skipped.
- The branch is pushed to GitHub with the owner's approval. This is the only copy of the report in the repository.
- `backup/` branches still hold the old paths. They are local only and must never be pushed.

## 6. If this is ever reopened
Start only with a new idea or new information, not another filter on the same prices. Fix the rules first, test once on data not used before, and keep 2022/2023 sealed until a rule has already made money elsewhere.

**Records:** decisions D-180 to D-189; scripts `audit_track1_edge_and_universe.py`, `validate_above_sell_frozen.py`, `track_a_local_checks.py`, `track_a_structural.py`, `track_a_daily.py`, `track_a_etf.py`. Result files are kept outside git.

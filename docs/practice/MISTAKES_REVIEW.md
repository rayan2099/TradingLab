# Mistakes review: Period A (2026-07-01 → 2026-09-30), engine v1

Written **before** Period B was run. Results are from `python -m practice.simulate --version v1` (zero-commission scenario, 153 trades). The subgroup slices below hold 20–120 trades each and several are compared at once, so read them as direction, not proof.

## What happened
| | Value |
|---|---|
| Trades / win rate | 153 / 40.5 % (90 stops, 62 targets, 1 time exit) |
| Mean R (95 % CI) | +0.20R (−0.09 … +0.49): **not statistically distinguishable from zero** |
| Matched random entries (same stop %, 2R target) | median −0.04R, 95th percentile +0.19R |
| SAR 1,000 → | **SAR 1,127.82** (+12.8 %), max drawdown 6.75 % (the 5 % paper halt would have triggered) |
| Equal-weight buy-and-hold of the 22 stocks | SAR 1,066.83 (+6.7 %) |
| Same trades with a Saudi retail tariff (0.5 %, min USD 0.50) | **SAR 379** (−62 %), fees SAR 728 |
| Same trades with a USD 1.99 minimum commission | **account depleted**: fees exceeded equity |

## The demonstration's defects, checked against 153 trades
| Defect (from the demo) | Evidence in Period A | Decision for v2 |
|---|---|---|
| **D1** entry inside a seller zone | Inside: 34 trades, +0.37R. Outside: 119 trades, +0.15R. **My demo intuition did not generalize.** | Not adopted |
| **D2** pattern window of 10 bars | Fidelity issue: the teacher sets no such limit | Window raised to one session (26 bars) |
| **D3** unbounded zone width | Narrow zones (≤ 4 %): +0.18R. Wide: +0.25R. No support. | Not adopted (the zone over-count remains a fidelity problem) |
| **D4** signals on the session's first bars | First bar of a session: 39 trades, **+0.00R**. Others: +0.26R. | Skip the opening bar |
| **D5** stop inside noise | Stop < 1× 15m ATR: 22 trades, **−0.44R**, 23 % wins. Others: +0.30R. Stops of 0.3–0.6 %: −0.26R. Stops of 0.6–1.0 %: +0.93R. | Require stop ≥ 1× ATR(20) on 15m |

## Findings that contradict expectations (reported, not "fixed")
- **Daily trend:** buying in a daily uptrend did worst (47 trades, −0.26R). Downtrends did best (46 trades, +0.72R). The teacher calls the uptrend "the backbone". On these large caps over this quarter the coded zones behaved like mean reversion. Adding an anti-trend filter would invent a rule, so none was added.
- **Confluence («النظرة الشمولية»):** setups with 4 or more zones plus patterns did *not* beat simpler ones (+0.14R vs +0.31R). The coded confluence mostly counts overlapping zones, which is not what the teacher means by several bullish patterns in one place. The coded measure is wrong; this does not refute the teacher.
- **Costs dominate at this account size:** on a USD 267 account, position notionals are USD 50–267, so any minimum commission costs 0.2–4 % per side, against average stops of 0.7 %.

## Pre-declared v2 (frozen in the same commit as this note)
`v2 = v1 + {pattern_window_bars: 26, skip_opening_bar: True, min_stop_atr: 1.0}`. v1 and v2 each run **once** on Period B (2026-10-01 → 2026-12-02). If v2 fails to beat v1 there, the fixes are overfit.

## Outcome on Period B (appended after the one-shot run)
v1: 128 trades, −0.17R, SAR 891.55. v2: 109 trades, +0.10R, SAR 1,087.31. Buy-and-hold: SAR 980.29. v2 beat v1 out of sample, but neither interval excludes zero. See [VIABILITY_VERDICT](VIABILITY_VERDICT.md).

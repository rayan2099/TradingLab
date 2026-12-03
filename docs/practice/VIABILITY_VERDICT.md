# Viability verdict: SAR 1,000 on Abu Abdullah's method (2026-12-03)

**Verdict: not financially viable as tested.** The coded method shows no edge that can be told apart from random entries. At SAR 1,000, real Saudi brokerage fees by themselves would destroy the account. Live trading stays disabled; this note does not support changing that.

## Evidence (all post-training-cutoff data, pre-registered protocol: [PROTOCOL](PROTOCOL.md))
| Run | Trades | Win % | Mean R (95 % CI) | Random-entry median / 95th pct | SAR 1,000 → (zero commission) | Max DD | With 0.5 % / min USD 0.50 fee | With USD 1.99 min fee |
|---|---|---|---|---|---|---|---|---|
| A, Jul–Sep, v1 | 153 | 40.5 | +0.20 (−0.09, +0.49) | −0.04 / +0.19 | **1,127.82** | 6.8 % | 379 | depleted |
| B, Oct–Dec 2, v1 | 128 | 28.1 | −0.17 (−0.48, +0.13) | +0.04 / +0.29 | **891.55** | 15.4 % | 364 | 11 |
| B, Oct–Dec 2, v2 | 109 | 37.6 | +0.10 (−0.29, +0.49) | +0.01 / +0.27 | **1,087.31** | 10.2 % | 516 | 6 |
| Buy & hold, 22 stocks | | | | | A: 1,066.83 · B: 980.29 | | | |

- **The edge is unproven.** No run's mean-R interval excludes zero, and none clearly beats matched random entries. v1's gain in Period A (+12.8 %) reversed in the untouched Period B (−10.8 %).
- **The review fixes helped out of sample, but not significantly.** v2 (skip the opening bar, require stop ≥ 1× ATR, full-session pattern window) beat v1 in Period B by +0.27R per trade and turned −10.8 % into +8.7 %. That fits the fixes being real, but the interval is too wide to call.
- **The risk policy would have halted it.** Max drawdown exceeded the 5 % paper halt in every run.
- **Costs decide viability at this size.** Notionals are USD 50–267 against an average stop near 0.7 %. A 0.5 % or USD 1.99 commission costs a large fraction of 1R on every trade. Fees were 54–100 % of starting capital over the period. Even a zero-commission broker, with the observed +0.1R and 1 % risk, earns about SAR 1 per trade. The SAR 100 target would take roughly 100 trades with no losing streak beyond the halt.
- **The demonstration** ([summary](DEMONSTRATION.md); journals and charts kept private) showed the human-style reading beating the coded engine on 4 sessions (+4.1R vs −4R). That is 3 analyst trades, which is evidence of nothing statistically. One "fix" I drew from it, vetoing entries inside seller zones, was *contradicted* by 153 trades.

## Why this is not a verdict on the teacher
- The method was built for **Tadawul** (1 %/3 %/10 % thresholds set on Saudi stocks, long only, his screen and liquidity tools). It was tested on **US mega-caps**, the only intraday data authorized and available. Saudi intraday data is still the missing piece.
- The code turns a discretionary, confluence-based method into fixed thresholds. Zones are over-generated (1,175 of about 1,430 symbol-days counted as "at a zone"), and "النظرة الشمولية" is approximated by counting zones, which is not what he means.
- The teacher himself tells students not to trade until they have practised a great deal (lesson 5).

## What would change the verdict (in order of value)
1. **Saudi intraday data** for the market the method was designed for. Re-run this exact protocol there.
2. **Forward paper trading** (no money) for 2–3 months with frozen v2, at least 100 trades, judged against the same random baseline.
3. A **zero-commission, fractional-share** route, or a larger notional, before any real-money discussion. At SAR 1,000, fees dominate whatever edge exists.
4. Better zone fidelity: rank and limit zones the way the teacher draws them, and score "several patterns in the same place" properly. That needs the adjudicated teacher labels (owner task).

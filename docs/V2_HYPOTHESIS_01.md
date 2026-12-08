# V2-HYPOTHESIS-01: research specification (2026-12-08)

**Status: AUTHORIZED for offline research (owner, 2026-12-08 18:03Z). Section 8 supersedes anything above it that differs. Not approved for any decision.** Source of the hypotheses:
`PROVISIONAL_AI_ADJUDICATION_2026-12-08.md` (AI interpretations, not teacher rules). V1 stays the only active strategy.

It was run on 2026-12-08: see `V2_01_RESULTS_2026-12-08.md` (`D-126`). The paragraph below describes the earlier,
preparation-only stage.

Reading of the assignment: this document is the preparation. No experiment code is written and nothing was run on
development data for it. Only symbol and session counts and a synthetic pattern check were computed.

## 1. Code that would change

**Correction:** existing V1 permits sweep and confirmation within the same candle, but requires at least four candles.

Nothing below is edited in place. A new research module (proposed `core/v2_hypothesis.py`, runner
`scripts/v2_compare.py`) would compose the existing helpers with switches. No active module may import it (to be tested).

| Ruling | V1 component today | Research-copy change |
|---|---|---|
| Q1 2R | `core/deterministic_engine.py::evaluate_v1_setup`, `OPPOSING_SELLER_LT_2R_POLICY` | switch the disqualifier off; the 2R target is unchanged |
| Q1/Q2 significance | `detect_unbroken_seller_zones` via `causal_pivots_k1` | seller pivots of width 2 or 3 (feeds all three seller gates) |
| Q2 buyer side | `detect_broken_high_buyer_zones` via `causal_pivots_k1` | buyer pivots of width 2 or 3 |
| Q3 | `detect_broken_high_buyer_zones` (`invalidated`), `_touch_recent_bars` | after a close below, allow: new close above, then departure (V1 test), then a pattern touch after that departure |
| Q4 | `scan_bullish_fakey_at` (returns the first, shortest match) | return every mother of 4 to 10 candles and cluster them |
| Q4 length | `scan_bullish_fakey_at(max_len=10)` | up to 80 candles (the observation layer's existing window, `core/perception.py`) |
| Q5 | `is_same_session_contiguous`; also `runtime/qualification_v5.py::evaluate` | allow the overnight boundary between consecutive regular sessions (no missing or short bars); call `mother_sequence` directly, because `qualification_v5` rejects it again |
| Q6 | `scan_bullish_fakey_at(min_len=4)` | `min_len=3`; separately, require the first sweep before the confirmation candle |
| Q7 | none | no change |

Already V1 behaviour, so no variant: same-session seller highs, same-timeframe invalidation, high and low on one
candle, separate pattern-line and execution risk, inside candle as its own mother, colour and earlier wicks ignored.

Pivot width changes zones only. `core/structural_trend.py` keeps k=1, so the trend rule (D-116, D-117) is identical in
every variant. The 3% limits, the inner-seller ban (D-099), the 8% width abstain and the legacy
"down" gate are unchanged.

"Significance equals pivot width" is **my proxy**, not part of any ruling.

## 2. Variants (one switch each, fixed before any result)

| ID | Change from baseline | Frames |
|---|---|---|
| B0 | none (V1) | 15m, 5m |
| H1 | no 2R gate | 15m |
| H2S2, H2S3 | seller pivot width 2, 3 | 15m |
| H2B2, H2B3 | buyer pivot width 2, 3 | 15m |
| H3 | reclaimed buyer zones | 15m |
| H4 | all mothers of 4 to 10 candles, clustered | 15m |
| H4L | H4 with up to 80 candles (compared with H4) | 15m |
| H5 | cross-session sequences | 15m |
| H6A | three-candle form allowed | 15m, 5m, scored independently |
| H6B | separate sweep required (stricter) | 15m, 5m, scored independently |

**H4 reading.** Every mother is run through all gates. A cluster is reported twice: eligible if **any** mother passes,
and eligible only if **all** pass. These are bounds, in H4, H4L and every combination. "Any" is not a rule for picking a mother, which Q4 forbids.

**What the length limit excludes.** Of the six SMR mothers only those of 4 and 10 candles fit V1's limit (15, 20, 21 and
26 candles are longer), and only the 4-candle one is in the same session. All six appear only with H4, H5 and the longer
limit together. H4 alone therefore does not meet Q4's "preserve all candidates".

The 5m baseline is V1's gates applied at 5m for comparison; the active strategy reads 15m.

**Combined, run only after every single variant is reported:** C1 = H1 + H3 + H4 + H5 + H6A at width 1. C0 = C1 with
the 2R gate kept. C2 and C3 = C1 with seller width 2 and 3. C4 = C1 with up to 80 candles. No other combination may be added after results are seen.

## 3. Data

- Development partition only (`historical_dataset.partitions()`), 34 symbols without data gaps, 2026-07-15 to 08-31
  (all 34 sessions, including dates that appear in the exposure ledger for other stocks). Slices end 08-31. A trade not resolved by then is "unresolved"; no later data is read.
- **Frozen cases:** every frozen symbol-day is skipped, as is any candidate whose pattern or holding period touches
  one. Later candidates on those stocks still see earlier bars as zone history; this cannot be avoided.
- **Three groups, always reported separately:** (a) the 4 stocks behind the seven question charts, including SMR,
  where the hypotheses came from and which are never counted as support; (b) 7 other stocks with no frozen case;
  (c) the 23 stocks that supply a frozen case, with those days skipped. Groups (a) and (b) are the 11 stocks of the
  first research run, so neither is unseen.
- Not touched: the sealed session, its reserve symbols, B002, B003, the frozen packet and manifest contents beyond
  the symbol-days needed to skip them.
- Optional, needs owner approval: 97 previously exposed symbols have data (completeness unchecked). Using them
  would mark them development material permanently.

## 4. Measures

| Measure | Definition |
|---|---|
| Eligibility | funnel per variant: pattern closes, then each gate, then eligible; shown before and after D-117; sets added and removed against B0 |
| Pattern coverage | closes with a completed pattern over closes examined; for H6A, new closes and closes whose mother changed, separately |
| Zone relevance | per candidate: seller zones and merged price areas above entry, nearest distance in R, buyer zones touched. Proxy only: whether price reached the nearest seller and closed above it on that timeframe within the holding period. No labels exist, so this is not "relevance" proven |
| Duplicates | one opportunity = (symbol, frame, confirmation candle, stop price). Also count confirmations reusing one sweep-low candle. 5m and 15m are the same opportunity when their stop-low falls in the same 15m candle |
| Stop compliance | pattern-line risk, confirmation-close risk and next-open fill risk, each against 3% |
| Discovery delay | minutes from the close of the lowest-low candle to the confirmation close; for matched 5m/15m opportunities, the difference in confirmation time; pivot confirmation delay = k candles |
| Net performance | `scripts/trend_sensitivity.py::outcome`: next-open fill, stop before target inside a bar, 2R target, exit after 3 further sessions, 0.15% fee and 0.05% slippage per side. Repeated at 0.25% slippage |
| Drawdown | resolved trades ordered by entry, one open trade per symbol, cumulative net R, largest fall from a peak |
| Sample size | opportunities, symbols, symbol-days, resolved and unresolved trades |

The costs are the paper-account defaults, **not measured US spreads or your broker's fees**.

**Reporting rule (proposed):** below 30 resolved trades, list the counts and each result in R and state "too small";
give no mean, win rate or ranking. No variant is adopted from this comparison, whatever it shows.

## 5. Procedure

1. Owner approves this specification and the open points in section 7.
2. Implement the research module with synthetic tests for each switch, including causality (adding later bars
   changes nothing before the cutoff).
3. **Parity gate:** with all switches off, status, disqualifiers, entry and stop equal `evaluate_v1_setup` on every
   examined close. Any difference stops the run.
4. Freeze code, parameters and the data hashes in a commit.
5. Run B0, then each single variant, once. Report.
6. Run C0 to C3, once. Report.
7. A bug fix after results is recorded, and all affected variants are rerun.

No model calls, no orders, no examination, `$0.00`.

## 6. What this can and cannot show

Earlier development counts (34 symbols, only the 23 sessions outside the exposure ledger, frozen days not skipped): 334 15m pattern closes,
6 engine-qualified, **none of those 6 with the trend structure D-117 requires**. So after D-117 most variants will
probably have too few trades for any performance statement. The comparison can show which assumption changes
eligibility and by how much. It cannot show that any variant is correct or profitable. With more than a dozen variants,
a good-looking small result is likely to be chance.

## 7. Open points for the owner

1. **PTDP wording conflict.** `AGENTS.md` says every simulation must route entries through the PTDP gate; this
   assignment says no PTDP activation. Proposal: outcome arithmetic only, as `trend_sensitivity.py` did, with no
   `paper.Account`, no position and no permit. Needs your explicit yes before step 5.
2. **Pivot width as the stand-in for "significant" seller areas** (H2S2, H2S3).
3. **Previously exposed symbols:** add them for sample size, or keep to the 34.

## 8. Authorized amendments (fixed before any outcome; exact values in `V2_01_MANIFEST.json`)

- **Trend arms:** the three alignments of `TREND_SENSITIVITY_2026-12-08.md` at pivot widths 1, 2 and 3, applied to V1
  signals. A structural setting replaces both trend gates, as in that study. Every other configuration is shown under
  the V1 trend rule and, descriptively, before D-117 ("ENGINE").
- **Pattern duration** is its own variant (H7, up to 80 candles, V1's shortest-match choice). H4L (all mothers, 80) is a
  combination. C5 and C6 are C1 with "60m not down" and "daily only".
- **Reference R0:** every V1 pattern with only the 3% execution limit, to see what the gates add.
- **Data:** 99 stocks without data gaps (the 34 development stocks and 65 previously examined ones). The 12-stock
  evaluation reserve is excluded whole, including 2 stocks later seen in forward-test material, so 95 of the "97" were
  candidates and 30 of those had gaps. Original and added stocks are reported separately.
- **Outcomes:** path on 5m candles from the next open; three cost settings (zero fee + 2 bp; 0.15% + 0.05%, primary;
  0.15% + 0.25%); a candle touching both levels is stop-first, with target-first as a bound.
- **One trade per sweep low and per stock at a time.** Several stops at one close: the lowest stop is used.
- **Drawdown:** no portfolio drawdown, because no capital allocation is defined. Only the largest fall of the summed R.
- **Reporting:** under 30 completed outcomes, descriptive statistics without a verdict (this replaces "no mean").
  From 30, preliminary development evidence.
- **PTDP:** the owner authorized offline arithmetic. `core/v2_outcomes.py` uses the standard library only. The frozen
  engine, used for signals, loads `runtime/ptdp.py` at import and never calls it. No gate, permit or account is used.
- **Not outcome-blind:** the trend settings on the original 34 stocks already had outcomes published in the trend study.

**Why the added stocks count as consumed** (my judgment from the records; the owner may overrule it):

| Source | Evidence it was used |
|---|---|
| V1 audit and TL-L003 | executed, `EXAMINATION_REGISTRY.md` lines 55-56 |
| Pilot A01, Pilot A02 | executed and failed, `EXAMINATION_REGISTRY.md` (A01 and A02 entries) |
| Round 3 blind sessions | "every run happened once", `docs/practice/ROUND3_RESULTS.md` |
| Forward rehearsal | a rehearsal; the forward evaluation covers only sessions after its freeze (`docs/forward/FORWARD_PROTOCOL.md` §1) |

Days that earlier examinations used for these stocks are **not** excluded. None of this data is independent. The
chart-image benchmarks (B002, B003) were not opened, so whether any of their images show these stocks is unchecked.

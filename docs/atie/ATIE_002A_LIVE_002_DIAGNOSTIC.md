---
type: run diagnostic report
run: ATIE-002A-LIVE-002
status: HALTED EARLY by a production defect. Single authorized run consumed; not resumed, not repeated.
date: 2026-12-13
authorization: owner message cmsg_01HQSEBXCPjGGo16mFvVNwDuU7D7hJ2Jg6SHYU9TYDgdfA
frozen commit: 60055a7 (agent code identical to 6ae2da5; only the live runner limits, window selection, labels and the exposure registry differ)
---
# ATIE-002A-LIVE-002 diagnostic

> **Corrected (2026-12-13, TL-MAC-001).** The first version of this report said no entry was proposed. That was wrong. The agent wrote one META proposal; it was withdrawn before reaching any gate, so no order was submitted or executed. The table and items 3, 5 and 7 below are corrected.

| META proposal (call 63, 2026-12-08 09:45 ET) | count |
|---|---|
| written by the model (entry 668.13, stop 651.37, target 700) | 1 |
| submitted to the execution gates | 0 |
| orders queued | 0 |
| orders filled | 0 |

What happened: the "entry with no knowledge request" follow-up answered the proposal, the knowledge results did not fit the input bound, and the agent withdrew it. Run offline against the gates of commit 6904841, it would have been refused (gross R 1.90; target evidence on a 15m area; PTDP zone state). See `METHODOLOGY_AUTHORITY_AUDIT.md`.


## Outcome
| item | value |
|---|---|
| window authorized | 2026-12-04 to 12-11 (6 sessions, 36 scheduled reviews) |
| window reached | 2026-12-04, 12-07 and 12-08 up to 10:30 ET (13 scheduled reviews and 8 wakes) |
| halt | `INPUT_BOUND_EXCEEDED_NO_CALL_MADE est=29680 > 28181` |
| provider calls | 72 of 300 |
| expenditure | USD 0.3311064 of 3.00 (ledger cap 2.985785); nothing reserved |
| entry proposals written / submitted to gates / orders / fills | 1 / 0 / 0 / 0 |
| final equity | 266.67 (unchanged), drawdown 0 |
| after-cost result | USD 0 trading P&L, minus USD 0.3311 inference |
| journal and PTDP chains | verify OK |

All six sessions were fetched and frozen, but 2026-12-08 after 10:30 through 12-11 were never shown to the model. They are still marked EXPOSED in the registry, conservatively.

## Cause of the halt (reproduced exactly)
The last reply (call 72) was a decision that declared MISSING_EVIDENCE with tool rounds left. `run_tick` then appended its reply and the INVESTIGATE_NOW message to the conversation **without checking the input bound** (only tool results are checked). The next request estimated 29,680 tokens, above the 28,181 bound, `BudgetedModel` refused it before any call (no spend), and the loop treats that refusal as a budget halt for the **whole run**. Re-estimating the recorded messages plus that reply and message gives exactly 29,680.

- The INVESTIGATE_NOW path predates this correction (commit 531d7d0). My new coverage follow-up and entry repair message in 6ae2da5 append the same unchecked way, so they carry the same hazard.
- The offline rehearsal and the 276 tests missed it: the scripted replies and fixtures never built a conversation near the bound.
- A per-review size limit should end that review, not the run.
- Call 72's decision was also discarded (never journaled as a decision). It proposed no entry.

## The eight measurements (13 reviews and 8 wakes only; 20 journaled decisions)
1. **Opportunities detected and missed.** Monitor: 1,842 observations, 247 unique events, 104 delivered, 59 followed by investigation, 45 delivered and not investigated. The agent qualified 0 and executed 0. The monitor detects events, not qualified opportunities, so "missed opportunities" cannot be established without an independent labelled review. Its 94 "expired unseen" includes events after the halt and overstates misses.
2. **Investigation completeness.** Labels: 14 NO_TRADE_EVIDENCED, 3 INVESTIGATION_PENDING, 3 NO_TRADE_FOCUS_NOT_EXAMINED. 124 tool requests (2 failed, 0 refused). The coverage follow-up fired 8 times; of 20 named-but-unexamined symbols the agent then requested evidence for 19 (the other one stayed named and unexamined). This is the first real-model sign the follow-up changes behaviour; it does not show decisions got better.
3. **Knowledge utilization.** 6 knowledge searches and 12 `rules` calls; knowledge in 4 of 21 reviews; units shown in 2 of 20 decisions; 0 citations (the one written proposal carried none that reached a gate).
4. **Market structure interpretation.** 121 structured observations: 69 verified, 31 unverifiable (frame not approved for D-116), 11 malformed, 10 "contradicted". **Those 10 are not reliable evidence of misreading.** All 5 candle contradictions are a host defect: the model sent the price as a string (`"350.62"`), the host requires a number and marks it contradicted although the values are equal. Of the 5 structure contradictions, 4 state the host's own label followed by detail text (exact-string comparison), and 1 is prose in the value field. These false contradictions were fed back to the agent in the next brief and can block an entry.
5. **Correct and incorrect trade qualifications.** No proposal reached a gate and no order existed, so the host qualified and refused nothing. The one written proposal (META, above) was withdrawn by the agent; it has not been independently judged correct or incorrect.
6. **Justified and unsupported abstentions.** At least one decision is unsupported. On 2026-12-08 10:30 the agent stood aside on META saying no cited level at or above about 683 (the 2R target) existed and the only swing high above price was 669.30. The visible daily history at that cutoff has 36 sessions with highs at or above 683 and 10 daily swing highs there (713.22 on 2026-10-21, up to 779.82). The agent had requested META's daily frame once, at 12-04 09:45, and only for structure; `nearby` was used on 15m. So the evidence was available and not retrieved. This does not show that a trade would have qualified or won: seller-zone, PTDP and target-evidence gates were never reached. The other abstentions have not been independently reviewed; labels measure process only. The coverage follow-up works per symbol, not per timeframe, so it could not catch this.
7. **Entry repair outcomes.** Not exercised (no proposal reached the repair step).
8. **Risk and after-cost performance.** No position, no risk taken, no drawdown, inference cost USD 0.3311. Nothing about profitability can be concluded.

Losing trades: none, so none was classified.

## Spending safeguards
Checked before the run with the real ledger and a worst-billing fake provider: the dollar cap stopped calls at 210 with USD 2.97, and the 300-call cap stopped a small-prompt run at USD 1.22. In the live run neither cap was approached.

## Data
Alpaca SIP, split-adjusted, fetched 2026-12-13 into `~/TradingLab_Data/alpaca_sip_live002` (hashes in `artifacts/atie_002a_live_002_prep/data_sha256.txt`). No bar files or journals for 12-04 to 12-11 were found on this machine before the fetch. I also fetched 12-02 to 12-03: 12-02 to verify consistency (open, high, low and close identical on every overlapping bar; some volumes differ slightly, the older values kept) and 12-03 as warm-up context so there is no hole before the window. That is one day more than "December 4 to 11".

## Proposed follow-up (not done; needs the owner's approval)
1. Check the input bound before any appended follow-up, repair or forced-decision message, skip it if it does not fit, and let an oversized review abstain without halting the run.
2. Compare numeric strings as numbers and structure values by their leading label.
3. Make the coverage follow-up aware of timeframes when a decision turns on a target or a level.
A new replay needs a new window (this one is now exposed), a new id and new authorization.

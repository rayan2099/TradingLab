---
type: evidence summary (facts and unverified items; no competence claim)
status: executed once under the owner's authorization cmsg_01HQSEBXCPjGGo16mFvVNwDu2kHg7gNk3xb5ZF933fAtSm. DEVELOPMENT_SMOKE_TEST on previously exposed data (2026-11-25, 11-27, 11-30, 12-01, 12-02). It cannot show out-of-sample competence, generalization or profitability.
date: 2026-12-12
---
# ATIE-002A-LIVE-001 evidence summary

Frozen commit `9eae9e2` (clean tracked tree; freeze sha256 `c9fd010dd03918120e270c871163603f7da4b48954f6b0e69cfb6e3242399d9c`), model `deepseek-flash`, six symbols, paper only, monitor and wakes on (wake setting USD 0.30), target evidence on. Single execution; id recorded as consumed (`~/TradingLab_Data/atie_consumed_auth_ids.txt` and the ledger). No intervention, no forced trade, no parameter change during the run, no reference answers given. Run folder: `artifacts/atie_002a_live/ATIE-002A-LIVE-001/` (journal, ledger, freeze, citations, equity curve, results, per-decision audit; the full transcripts stay untracked, in the evidence bundle given to the owner).

## Execution and cost (ledger)
- 27 of 27 scheduled ticks plus 12 event wakes; 99 inference calls of the 220 allowed; no halt; journal and PTDP chain intact.
- Committed USD 0.358229 of the USD 3.00 ceiling (ledger cap used 2.985785); nothing reserved at the end; wake spend USD 0.1133 of the USD 0.30 setting, 30 wake calls. 1,060,283 input and 33,453 output tokens; the largest call billed 20,957 input tokens (bound 31,000). USD 0.0036 per call.
- 5 malformed replies (format errors the contract repaired or abstained on), 0 transport failures.

## Monitor and events
- 708 of 708 symbol-bars observed. 206 unique events queued (1,177 more generic area crossings and touches kept in the log, retrievable), 185 delivered, 60 investigated (the symbol was examined in the delivering call), 14 expired unseen (freshness, no delivery opportunity), 0 budget-blocked, 0 evicted, 125 delivered but not investigated.
- High-priority classes: 59 events, 56 delivered, accounting complete; 10 wakes deferred by the 30-minute gap and 5 by the daily cap; delivery wait median 0, maximum 45 in-session minutes.
- By kind (queued / delivered): completed Fakey candidates 32 / 30 (7 invalidated before delivery), inside-bar 58 / 56 (13 invalidated), D-116 48 / 44 (25 superseded), volume 41 / 29, area invalidation 8 / 8, tracked-candidate invalidation alerts 19 / 18.

## What the agent did (facts from the journal and transcripts)
- No entry was proposed in 27 ticks: 0 entries, 0 refused proposals, 0 trades, 0 position management, P&L zero, equity unchanged. Target evidence and the 2.0R gate were therefore not exercised by the model in this run (they were exercised offline).
- Tools used: structure 81, candles 37, rules 31, nearby 29, areas 18, volume 11, knowledge search 6, shapes 2, other 3. 16 declared uncertainties (MISSING_EVIDENCE, CONFIRMED_NEGATIVE).
- The stated reasons for standing aside repeat one gate: daily and 60m structure labelled ESTABLISHED_DOWN for the symbols it screened, with `zone.downtrend` treated as a disqualifier, plus overhead unbroken seller origins within 1R. That is the owner-approved D-116 operational definition being used as a trend gate on its approved frames. Whether the gate was applied correctly, or whether the standing aside was right, is NOT judged here and needs independent review.
- Knowledge: 6 searches (4 naming rule ids), 23 distinct units reached the model, 14 of them Abu Abdullah's verbatim Arabic (`AA_ORIGINAL`), all texts identical to the library. One query contained a stray mixed-script token. Reach only: whether the passages were relevant, understood or correctly applied is UNVERIFIED. 0 knowledge citations were produced because no entry was proposed.

## Not established
Any claim about competence, profitability, or that the agent's reading of the market was correct; real-market delivery guarantees; whether the knowledge changed any decision. Independent review should use the decision-by-decision audit and the transcripts.

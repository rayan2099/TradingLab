---
type: design
status: IMPLEMENTED and TESTED offline with scripted fixtures. No live run, no model, USD 0.00. Nothing here is INDEPENDENTLY VALIDATED.
date: 2026-12-12
supersedes: the "not wired" statements in ATIE_002_MONITOR_AND_PRIORITY2_3_NOTES.md
---
# ATIE-002: policy, monitor, capabilities, data path

## 1. Reward-to-risk (OWNER_ECONOMIC_POLICY, owner 2026-12-12)
- Rule: for a long proposal, gross R = (target - entry) / (entry - stop) must be at least 2.0, else the entry is refused (`atie/loop.py` `try_entry`; config `PortfolioConfig.min_gross_rr = 2.0`, loosening refused by `validate_config`). The host never moves the target.
- Authority label: owner economic policy. It is NOT a teacher-derived rule and has no `rule_id` in the registry. The seller-clearance restriction (`zone.seller`, agent-judged, OWNER_ENGINEERING_RESTRICTION) is separate and unchanged. This replaces my earlier reading of "2R" as the seller-clearance policy only.
- Net R is calculated separately from the PTDP gate's own arithmetic (`atie/economics.py`): commission and slippage on both sides, loss at the stop including costs, reward at the target net of costs. It is reported, not gated.
- Target support: `target_rationale_ar` is already mandatory. The host additionally records a fact (`target_vs_visible_history`: whether the target is above every high held for that symbol). It does not refuse on it, because no source gives a numeric support test. UNRESOLVED, owner decision: whether a stricter mechanical evidence test is wanted.
- Evidence: `atie/tests/test_rr_policy.py` (below 2.0 refused with the OWNER_ECONOMIC_POLICY reason and no pending order; 2.05 and 3.0 accepted; net below gross; config cannot be loosened). Historical results are not rewritten; frozen V1 is not modified.

## 2. Event monitor wired into the loop (`atie/monitor.py`, `atie/loop.py`; config `ATIEConfig.monitor`, OFF by default)
- Observes every authorized symbol at every completed 15m bar (coverage counted: symbol-bars expected vs observed).
- Neutral events only: op, parameters and cutoff as provenance; no entry, stop, target, side, score or validity keys (`assert_neutral`); no new numeric threshold anywhere. Kinds: `mother_sequence_completed_swept_low` and `..._low_not_broken` (bullish Fakey shape per methodology_v12, 15m and 60m), `closed_above_area_high`, `closed_below_area_low`, `closed_inside_area` (log-only by default), `range_touched_area_after_close_above`, `closed_below_area_low_after_close_above`, `d116_state_change` (60m and daily only), `volume_rank_1` (15m and 60m, the op's own rank), `held_close_below_stated_reference` (closes below numbers the agent itself wrote in its own pretrade for a held or pending position).
- Simultaneous changes are one event per kind, symbol, bar and frame (nearest 5 areas listed, full count stated).
- Delivery: one bounded batch per scheduled review or wake (default 8 events, 3 per symbol); the agent can pull more with the `events` tool (limit 15). Display order puts wake kinds first, then newest; this is not a quality ranking.
- Wakes between hourly ticks (`wake_enabled`): only on the configured wake kinds (default: swept-low mother sequence, close below an area after a close above, D-116 change, close below a number the agent stated for a held position; area crossings and touches fire at almost every bar, exhausted the daily cap in the first readiness run, and are left to scheduled batches and the `events` pull), only inside the session and before the close, minimum gap 30 minutes, at most 3 per day, 2 tool rounds, at most 40 wake calls and USD 0.05 per examination, calls reserved for the remaining scheduled ticks. Scheduled reviews are unchanged and also carry the event batch.
- Freshness is counted in in-session minutes (15 per replay bar), not wall-clock, so an event seen on the 16:00 bar is 15 minutes old at the next session's first bar. Before this fix a daily-frame D-116 change could never be delivered. Tested (`Freshness`).
- Recorded: duplicates, evicted unseen, expired unseen, expired while budget-blocked, delivered but not investigated, wake skipped (journal `wake_skipped`), deferred wakes by reason, investigation latency, and a discovery split. 'Investigated' means only that the agent requested market data for the event's symbol in the call that delivered the event: it does not show use or understanding and is never evidence of unaided discovery. If the agent examines a symbol while events for it are still undelivered, that is recorded as a fact (`events_whose_symbol_was_examined_before_delivery`); nothing is withdrawn or credited (tested with an agent that examines a symbol regardless of events). Qualification and execution are separate ledger stages.
- Evidence: `atie/tests/test_monitor.py`, `atie/tests/test_integration_monitor.py` (16 tests).

## 3. Methodology support (no detector, no new definition)
| Need | Support | Status |
|---|---|---|
| Previous swing-low buyer areas | `areas` op origin tags `swing_low_k*` with candidate side relative to price | IMPLEMENTED (existing) |
| Retest chronology | `areas` columns (first close above, touches after, first close below after) plus new `area_history` tool (time-ordered closes relative to the origin range, departure, re-entries) | IMPLEMENTED, TESTED |
| Volume candle areas | `areas` origin tag `volume_above_previous_N`; `volume` op rank | IMPLEMENTED (existing) |
| Broken bearish candle areas | any area whose origin candle closed down (`area_history.origin_candle.direction = down_close`) with its departure above the high | facts exposed; the definition of "broken bearish candle zone" is the agent's judgement |
| Departure, return, invalidation evidence | `area_history` chronology rows | IMPLEMENTED, TESTED |
Unresolved (no numeric source): what counts as "prominent" buying candle, how much return is a valid retest, when an area is invalidated. These stay agent judgements; candidate identification is separate from methodological confirmation and from execution eligibility (the PTDP gate).

## 4. D-116
Still exposed on its approved 60m and daily frames (the op labels 15m as outside approval). It is an owner-approved operational definition, not teacher-certified doctrine. It does not replace the existing trend restriction (`zone.downtrend`); no formal replacement without independent verification and explicit owner approval.

## 5. Calendar and contamination: verified along the data path (`atie/tests/test_calendar_data_path.py`, 8 tests, mutation-checked)
| Path | Result |
|---|---|
| Historical 15m | extended-hours and post-close prints removed by the exchange calendar; 14 bars on an early close; holiday bars dropped |
| 60m | re-aggregated from filtered 15m only; on an early close the 12:30 to 13:00 half hour has no 60m candle (V1 aggregation needs 4 bars per bucket); no junk high leaks |
| Daily | vendor bar released at 16:00 ET of its date (V1 `normalize_daily_bars`), i.e. after every decision of an early-close day: conservative, no leak |
| Weekly | derived from daily; current partial week excluded |
| Perception and market tools | every op and `observe` swept at four cutoffs: no candle id or price from after the close |
| Event generation | events only on in-session bars; none cite a post-close candle |
| Decision scheduling | early-close ticks at 10:30, 11:30, 12:30; decisions allowed until the 12:45 bar end, none at the close bar |
| Paper execution | no fill bar at or after 13:00 on the early close; every model request scanned: no post-close candle id |
Mutation check: with the session filter switched off, 4 of the 8 tests fail. Timestamp convention: candle id is its start time ET; a bar is usable at its end; the close bar end equals the session close.
Not covered: the real vendor 15m files for dates inside the ATIE-001 window (kept as evidence, not reused).

## 5b. Knowledge in the request
A search that names `rule_ids` gives each named rule its own search and its own verbatim slot (`for_rule_id`), so generic query words cannot crowd it out. Lexical floor, measured by `scripts/ka_named_rule_floor.py` (`registries/knowledge_assurance/NAMED_RULE_LEXICAL_FLOOR.json`): searching with the rule's first Arabic term, 12 of 12 V1-entry rules and 31 of 47 rules overall return at least one verbatim unit that literally contains one of the library's own Arabic terms for that rule; with the registry question as the query, 11 of 12 and 30 of 47. This is a lexical floor, NOT evidence that a passage supports the rule or that the agent understands it.

## 6. Integration
Branch `atie-002/integrated` merges `tl-ka-001/knowledge-assurance` (verbatim-first search, `rule_ids`, rule-to-original retrieval candidates) into the ATIE-002 work. One configuration: `ATIEConfig` with the monitor and 2.0R policy; `ToolHost` uses the verbatim-first knowledge tools. `scripts/atie_002a_readiness.py` runs the integrated examination and records what the model request actually contained.

## 7. Risk controls (unchanged, asserted by tests)
Long only; 1% risk per trade; stop within 3%; 5% drawdown halt (latched); 3 positions; total open risk 3%; no leverage; PTDP permit required for every open; no real-money path.

---
type: correction record
status: IMPLEMENTED and TESTED offline (13 regression tests plus the existing suites). No paid inference, no protected data. Real-model behaviour with the correction is UNVERIFIED.
date: 2026-12-12
directive: owner, "TradingLab — Contextual Intelligence Correction", 2026-12-12T14:12Z
---
# Contextual intelligence correction

## 1. Recorded failures, investigated (ATIE-002A-LIVE-001 transcripts; host measurements recomputed on the same window)
| call | tick | what the agent wrote | host measurement at that cutoff |
|---|---|---|---|
| 94 | 12-02 12:30 | notes: "Whole universe scan: ... AMZN, GOOGL, NVDA daily ESTABLISHED_DOWN" (one grouped sentence, no NVDA measurement this tick) | NVDA daily ESTABLISHED_UP (the agent had measured it UP on every earlier tick from call 35 to 82); AMZN and GOOGL daily were DOWN |
| 95 | 12-02 13:30 | "NVDA ... 60m flipped to ESTABLISHED_UP" and "NVDA daily still ESTABLISHED_DOWN (from memory)" | NVDA 60m ESTABLISHED_DOWN, NVDA daily ESTABLISHED_UP. The 60m flip event delivered that tick (id 587f15cb41ec) belonged to AMZN; the agent also named AMZN's flip in the same message |
| 98 | 12-02 14:30 | notes repeat "NVDA 60m flipped ESTABLISHED_UP at 13:30 ... daily ESTABLISHED_DOWN so still blocked"; AMZN 60m still treated as UP | NVDA unchanged (60m DOWN, daily UP); AMZN 60m had just flipped UP to UNDETERMINED (event 676cf12b619b in the same brief) |
| 46 | 11-30 11:30 | "I have never seen META's or AAPL's DAILY as anything but ESTABLISHED_DOWN" | META and AAPL daily were UNDETERMINED; declared MISSING_EVIDENCE with zero tool rounds used |
Scope of the audit: a regex audit of grouped "SYMBOL daily/60m STATE" statements over all 99 calls found 45 checkable claims and 3 contradicted by the host (calls 53, 94, 95); the form of the statements varies, so this is a lower bound, not a rate.
Consequence in the run: NVDA was the only name whose structural gate the agent had measured as open (daily UP since 11-30); from call 94 it was treated as blocked on a daily state nobody measured. No entry was proposed in the run, so no trade was affected, but a decision-relevant fact was wrong for three ticks.

## 2. Root causes
1. **No host-side symbol context.** Structure labels existed only inside tool answers and events; between ticks they survived as the agent's own free-text notes, which the next brief presented back as memory. A state not re-measured was carried as if current.
2. **Grouped, unmeasured statements.** One sentence about several symbols mixed measured and remembered values; nothing marked which was which.
3. **Event attribution is the agent's own bookkeeping.** An event for AMZN and a state for NVDA sat in the same brief; no check tied a stated state to the symbol of the event or measurement it came from.
4. **Evidence ids are not symbol-specific.** A candle id (`15m:2026-12-02T14:00`) exists on every symbol; the entry gate accepted an id shown for ANY symbol.
5. **No rule for declared-missing evidence.** The agent declared MISSING_EVIDENCE and stopped with tool rounds unused, deferring a lookup that was available in the same tick to the next hourly review.

## 3. Implementation (no new market rule, no change to Abu Abdullah's methodology, no relaxed restriction; the agent still decides)
- `atie/context.py` and `atie/loop.py`: **host symbol context** in every brief for every symbol: D-116 label on the approved 60m and daily frames, `as_of` the cutoff, `changed_since_last_brief` when a label flipped (the same measurement the `structure` tool returns).
- **Structured observations** (optional key `observations` in the decision): one per symbol and frame, never grouped: `kind` structure_state or candle_value, `status` confirmed | hypothesis | unresolved, `source` tool | event | brief | memory | inference, `source_ref` for events. Separates confirmed facts, working hypotheses and unresolved uncertainty (the existing `uncertainty` field stays).
- **Deterministic checks** at decision time (`check_observations`): an observation sourced from an event whose symbol differs is rejected (cross-symbol attribution); an event or symbol or candle that was not shown is rejected; a confirmed value is compared with the host's own measurement (structure via the `structure` op; numbers via the candle itself) and marked verified or contradicted with the host value; a "confirmed" claim whose source is memory or inference is downgraded to a hypothesis. Nothing here judges a trade.
- **Persistence without carrying errors:** stored claims return in the next brief's memory with the CURRENT host value and `still_true`, so a stale or wrong claim is visibly stale; contradictions also come back as `claims_contradicted_or_rejected_last_tick`.
- **Entry gates:** evidence ids must have been shown FOR THE ENTRY'S SYMBOL (events are credited to their own symbol); an entry resting on a confirmed observation the host contradicts is refused with the reason. The 2.0R gate, target evidence, risk limits and the PTDP gate are untouched.
- **Independent investigation:** if the agent declares MISSING_EVIDENCE with no entry while tool rounds remain, the host sends one neutral nudge per tick ("INVESTIGATE_NOW ... request it now or say why not"); no conclusion is suggested and the agent may decline.
- Preserved unchanged: event monitor and its priorities, knowledge tools, risk controls, budget ledger.

## 3b. Regression tests (`atie/tests/test_contextual_correction.py`, 13)
Fixtures reproduce, offline, with the labels recorded above (no vendor prices): the AMZN event attributed to NVDA (rejected); NVDA 60m and daily claims contradicted by measurement at calls 95 and 98; memory-sourced "confirmed" claims downgraded; META and AAPL dailies at call 46; the stale AMZN 60m claim restated as no longer true at call 98; unknown event, unknown symbol and malformed observations; numeric candle claims verified against the candle; in the loop: the brief carries measured structure for every symbol and flags a flip; a contradicted claim returns in the next brief and memory restates it; one investigation nudge per tick and no loop; an entry citing ids shown only for another symbol is refused; an entry resting on a contradicted claim is refused; and nothing is forced (an agent that stands aside trades nothing).

## 4. Remaining limitations (stated, not hidden)
- Observations are optional: a claim made only in free text is not checked. The system prompt asks for them; it does not force them (forcing would substitute for the agent's judgement).
- Only D-116 labels on 60m and daily and single-candle numbers are verifiable by the host; interpretive claims (a pattern, a zone's validity) are the agent's and stay unchecked.
- `symbol_context` adds about 100 to 300 tokens per brief (more with a larger universe); the 31,000-token input bound still applies.
- The investigation nudge can add calls (at most the remaining tool rounds, one nudge per tick); it is inside the existing ledger ceilings.
- Not demonstrated: that a real model uses the context and observations well. That needs a run, which is not authorized here.
- The TL-INT-48 wire adapter has no symbol memory (a fresh alias per context); the equivalent controls there are alias-bound lookups, `series:row_id` citation mismatch logging, the audit-only arithmetic check, and no carried notes.

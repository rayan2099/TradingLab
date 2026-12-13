> **Superseded in part (2026-12-13, TL-MAC-001).** The mandatory `zone.broken_high` and `pattern.fakey`, and the 15m-only trigger, no longer apply to ATIE. See `docs/atie/METHODOLOGY_AUTHORITY_CORRECTION.md`. The text below is the historical design.

# ATIE-001 simplified agent response contract (`atie_v1`)

One JSON object per reply, either tool form A or decision form B. Parsing is strict: duplicate keys, NaN, unknown keys, a mixed form, a missing `summary`, a bad `uncertainty.kind` fail closed. One repair message per tick is allowed; a second failure records `abstain_malformed` and the loop continues.

## Form A, ask
`{"requests":[{"tool":"market","symbol":"AAPL","op":"structure","frame":60}, {"tool":"knowledge","op":"search","query":"..."}, {"tool":"rules"}, {"tool":"portfolio"}, {"tool":"journal","op":"recent","n":5}]}` (`rules` lists the registry: role, statuses, question, and the ids mandatory for an ENTER)

## Form B, decide
`summary` (required), `focus[]`, `entries[]` (at most one per tick), `manage[]`, `uncertainty{kind, missing[]}`, `notes_for_next_tick`.

Entry: `symbol, entry, stop, target, hypothesis, evidence_ids[], knowledge_refs[{unit_id, span?, claim?}], rule_assessments[{rule_id, status}], pretrade{...}`.
`pretrade` is the agent's own Arabic narrative: `trend_ar, zone{lo,hi,rule_id,type_ar,timeframe,formed,state,state_evidence_ar,why_ar}, trigger{rule_id,tf:15,at,level,candles[],pattern_low,detail_ar,relation_ar} where `at` and `candles` are candle ids copied from a tool answer (e.g. `15m:2026-12-01T14:45`); the host converts them to the ISO end times the PTDP report uses (formatting only), golden_rule{kind,factor_ar,how_ar}, opposing[], stop_reason_ar, target_rationale_ar, scenarios{positive_ar,negative_ar,neutral_ar}, reasons_ar[], invalidate_if_ar`.
Manage: `{position_id, action: HOLD|EXIT|TIGHTEN_STOP, new_stop?, reason?}`.

## Removed from the model (derived by the host)
`decision` label (from the presence of entries/manage), `role` per rule, status vocabularies, `authority`, the verbatim `quote`, citation lists, `supporting_knowledge_unit_ids`, evidence-id formatting, entailment blocks, sizing, costs, quantity, timestamps, data cutoff, report ids, the approval question, methodology terms and sources. The model may not state a role (an extra key is refused).

## Host verification, all fail-closed, none manufactured
1. Evidence ids must be candle ids the model was shown this tick (`Episode`). An id from a refused or withheld result is not citable.
2. `knowledge_refs`: `unit_id` must have been delivered or retrieved this tick. The host renders the exact passage (the whole unit, or the character span). An undelivered id or bad span is dropped and journaled as `citation_problems`; nothing is substituted. Each rendered citation carries `mechanical_validity` and `semantic_support: UNREVIEWED`. Semantic support is never auto-scored.
3. `rule_assessments`: every id the existing registry marks mandatory for ENTER (zone.broken_high, pattern.fakey, method.stop, zone.downtrend, zone.seller) must be listed, REQUIREMENTs MET and DISQUALIFIERs ABSENT; an omitted one blocks (it never passes by silence). Unknown id blocks; a status outside the role vocabulary blocks for REQUIREMENT and DISQUALIFIER and is a warning for OBSERVATION. ENTER needs at least one rule assessed MET or OBSERVED, every assessed REQUIREMENT MET, every assessed DISQUALIFIER ABSENT. The host adds no assessment the model did not make.
4. The trigger must be a closed 15m bar at or before the cutoff and close above the stated level; the stated candles must exist.
5. PTDP: a missing model field makes the report `insufficient_data` (no permit). Otherwise `Gate.submit` applies every PTDP rule (Arabic narrative, terminology, golden rule, opposing evidence, 1% risk with costs, 5% stop, no leverage, protocol registration).
6. `PortfolioGuard`: stop within 3% of entry (existing methodological ruling; the PTDP gate keeps its outer 5%), max 3 positions, total open risk, gross exposure (cash-limited), daily loss limit, halt latch, stop distance.

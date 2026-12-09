---
type: report
status: IMPLEMENTED, TESTED (own acceptance). NOT closed: awaiting DeepSeek independent verification and two owner decisions.
---
# TL-ISSUE-001: wiring Abu Abdullah's knowledge into the agent (2026-12-09, `$0.00`, no model call)

Branch `tl-issue-001/knowledge-wiring` (from `a8662c3`). Evidence: `registries/knowledge_wiring_acceptance.json` (aggregate only; no source text). Reproduce: `scripts/build_knowledge_library.py`, then `scripts/knowledge_wiring_acceptance.py`.

## 1. DeepSeek's finding, verified on current code: CONFIRMED
- V1 prompt (`core/ai_decision_provider.py`): `methodology_knowledge` is a fixed bundle of 11 of the 47 registry rules. No retrieval, no lessons, no `CANDLES_VOLUME_RULES.md`, no group messages.
- Runtime agent (`runtime/agent.py`): `RECALL_KNOWLEDGE` carried only prior corrections and the registry hash. `runtime/retrieval.py` ranks only the 47-rule concepts.

## 2. What was built (existing components reused; no model change, no methodology change)
- `core/knowledge_library.py`: unit store with exact source slices, authority labels, Arabic-aware BM25 search, bilingual concept expansion (from the existing registry, `terms_v53`, `learning.CONCEPTS`), fetch with neighbours, prompt builder.
- `scripts/build_knowledge_library.py`: builds the private index in `~/TradingLab_Data/knowledge_library/` (6,216 units, 22 sources). Not committed.
- Wiring, opt-in, default unchanged: `build_ai_prompt(payload, knowledge=None)` and `AIDecisionProvider(knowledge_library=...)`; `Agent(..., knowledge=...)` emits `KNOWLEDGE_SEARCH` and `KNOWLEDGE_FETCH` events (search all authorities, fetch the top Abu Abdullah passage with neighbours); `--knowledge DIR` flag.
- Authority classes: AA_ORIGINAL, AA_DERIVED, OTHER_TEACHER, MOD, OWNER_INTERPRETATION, ENGINEERING, UNCLASSIFIED. Only the first two enter the prompt by default. Others are searchable and always labelled.
- The `docs/CANDLES_VOLUME_RULES.md` mixed document is split by section: 1-5 and 8.1 derived from Abu Abdullah; "course B" headings other teacher; 6-7 engineering; 8.2-8.3 Mod; 8.4-8.7 UNCLASSIFIED (mixed Mod and teacher answers, cannot be attributed per item).

## 3. Acceptance results
| Test | Result |
|---|---|
| Inventory | 22 linked sources; 5 declared not linked (below) |
| Reachability | 6,216 of 6,216 units fetchable by id, indexed, and findable by their own rare terms in the top 10 (rate 1.00 for every source) |
| Multi-source retrieval | 8 queries (English and Arabic): every one returned 3 or more sources (lessons, registry, CVR, Telegram, owner rulings) |
| Independent before/after (19 claims written by the second-pass auditor, each with its cited CVR line) | Before: 0/19 in the V1 prompt bundle, 0/19 by the 47-rule retrieval top 5. After: 19/19 in library top 5, 15/19 at rank 1. Default search (Abu Abdullah authorities only) finds 11/19; the other 8 sit in engineering, mixed or Mod sections and are returned only when all authorities are requested |
| Registry-rule regression (25 semantic cases) | existing retriever 5/25, library alone 14/25, union 16/25. Not worse than before |
| Reaches the actual request | Provider path with offline transport: 6 units in the request, 5 outside the 47 rules, exact text of all 6 present in the sent prompt string |
| Text integrity | 318 source-slice units checked, 0 mismatches; 5,847 group messages equal the database text, 0 mismatches; 47 registry units contain their term, condition and qualification; 128 of 128 units that open with "but/unless/except"-type cues have the previous sentence linked, and the prompt builder adds it |
| Protected content | 0 indexed messages are held out or in the reserved split |
| No regression | Default prompt byte-identical to `a8662c3`; agent decisions identical with and without the library (events 57 vs 65, the extra 8 are knowledge events); core 287 tests OK (277 existing + 10 new), runtime 295 OK (4 skipped as before), practice 40 OK |

## 4. Honest limits (why this is not declared closed)
1. **Token envelope.** The V1 input bound is 9,000 tokens and the base prompt already uses about 5,970. With knowledge held inside that bound, the default V1 prompt carries about 6 units. For the 8 claims in V1's own scope (zones and entry), only 1 reached the default prompt; before it was 0. Reaching more needs either a higher input bound (owner cost decision) or a request channel (point 2).
2. **No request channel in the frozen V1 schema.** V1 is a single turn with a fixed output contract; letting the model ask for details means adding an output field, which is a V1 change. The runtime agent does have search and fetch. Owner decision needed.
3. **Not linked, with reasons:** Abu Abdullah's X posts (exam and correction references; ERR-035 contamination risk, needs an owner decision); 32 voice messages and 28 videos (no transcript exists); lesson PDFs and slide images (download-protected or only photos); the owner's 23 additional lessons and 252 preliminary units (not stored in any reachable resource); sealed evaluation and holdout content (deliberately excluded).
4. CVR sections 8.4-8.7 stay UNCLASSIFIED, so they are excluded from the default prompt until the owner attributes them.
5. Lesson transcripts 1-5 are linked from a private copy; the group messages are linked read-only through the holdout guard. Neither is committed.
6. The 19-claim sample is independent of the index build but small and all from one document. DeepSeek should test it on a wider sample.
7. Retrieval quality was measured; answer quality of a model using this knowledge was not (no model call, `$0.00`).

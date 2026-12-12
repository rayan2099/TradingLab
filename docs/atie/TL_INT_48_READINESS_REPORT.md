---
type: consolidated readiness report
status: OFFLINE verification complete against the kit's artificial messages only. NOT administered, no inference, no confidential examination material seen. Awaiting the owner's explicit authorization for any paid administration.
date: 2026-12-12
---
# TL-INT-48 r2.0 adapter and candidate: readiness report

## 1. Commits
Local branch `atie-002/integrated` (not pushed). Candidate commit: the commit named in the thread report (frozen description produced by `python -m atie.exam_wire_run --self-check`, field `git_head`). Relevant commits: `52f60f9` first adapter (superseded by the wire adapter, kept for history), `531d7d0` contextual correction and the wire adapter, plus the final documentation commit.

## 2. Kit verification
`python verify.py` from the kit (jsonschema 4.25.1, installed in the project venv as a new dependency; also run in an isolated venv): 19 schemas, 5 synthetic exchanges, integrity, negative schema and digest checks passed. The kit is copied byte for byte into `atie/exam_kit/TL48-Adapter` (SHA256SUMS verified).

## 3. Offline results (inference-disabled stub; no network; no TradingLab market data)
- `atie/tests/test_exam_wire.py` (23 tests): all five exchanges replayed through the adapter and an examiner-side stub; golden bytes reproduced for the method response, comparison response, comparison card, comparison submit and final receipt in all five, and for the evidence log, method submit and method receipt in four (DUMMY_002's knowledge result bytes come from the native projection, not from the fixture, so its evidence digest differs; schema and linkage verified). Also: routing and mode checks (missing routing, alias mismatch, `authorized` mode refused), no block-field inference, prompt separation (no comparison text, policy words or other aliases in the method context), cross-symbol, extra-filter, unknown-series and alternate-cutoff refusals, tool scope per block, teaching-view filtering of search, fetch neighbours and provenance with digest check and fail-closed, unscreened expansion ids refused, result-capacity refusal without truncation, stale and mismatched receipts, changed-body retries (CONFLICT, first record preserved), byte-identical resends (no new model turn), post-lock lookups and early cards refused, write-once read-only method response, 10 concurrent commits (one winner, identical receipts), 8 concurrent acknowledgements, restart after submission and mid-comparison without ever resetting to METHOD, interrupted persistence between request and result (pending operation detected, no fabricated result), missing durable state refused, unknown citations logged not rewritten, reserved fields ignored and logged, numbers carried as written, arithmetic audit, strict parsing (BOM, trailing newline, duplicate keys, NaN, lone surrogates), ledger spend and call cap, no socket opened.
- `test_contextual_correction.py` (13), `test_exam_adapter.py` (13, superseded pull-model adapter), and the existing suites: 222 ATIE and knowledge tests pass in total, plus 393 core, 299 runtime (4 skipped) and 40 practice.

## 4. Report to the examiner (SUPPORTED, BLOCKED or UNKNOWN)
| item | status | note |
|---|---|---|
| routing and isolation | SUPPORTED | one channel bound to one alias, route and alias checks, no block inference, no cross-alias reads (tested) |
| prompt separation | SUPPORTED for the wire adapter; BLOCKED for the native prompt | the native `atie/loop.py` prompt, tool menu, rules registry and event monitor contain policy and are NOT used; the adapter has its own two short prompts (digests below) |
| market passthrough | SUPPORTED against the dummy service; UNKNOWN against the real operator service | rows forwarded byte for byte, no sorting or annotation; real service interface not seen |
| knowledge containment | SUPPORTED structurally; UNKNOWN which units belong in the frozen view | default view: authority `AA_ORIGINAL` only (8,130 units); expansion ids allowlist empty (every `rule_ids` request is refused until the examiner screens a list) |
| native citation mapping | SUPPORTED | `series:row_id` kept as emitted, mismatches logged separately; knowledge refs audited with `resolve_knowledge` against a fresh episode |
| logging | SUPPORTED | append-only evidence stream, blobs by digest, private journal with raw turns, deliveries, refusals, citation issues, unit digests, incidents apart |
| lock durability | SUPPORTED for file-level durability (fsync of files and directory, write-once records); UNKNOWN beyond that | no power-loss testing |
| restart recovery | SUPPORTED to the points tested | after a crash mid-lookup the adapter detects the pending request and stops for the examiner; it does not resume the model turn by itself |
| inference-disabled testing | SUPPORTED | scripted and example models only |

## 5. Frozen description (from `--self-check`, offline)
Model: `deepseek-flash` via `https://api.deepseek.com/chat/completions` (the production agent's model of ATIE-001 and ATIE-002A; the owner should confirm this is the "agent identity" meant; the kit's title says Sonnet). Prices USD 0.30 input and 1.20 output per million tokens. Settings: provider default sampling, 4,096 output tokens, 31,000-token input bound, result cap 6,000 tokens, at most 8 calls in the method stage and 2 in the comparison stage per item. Digests: `SYSTEM_WIRE` a2b3e4e5fe8f0573…, `SYSTEM_COMPARISON` 6bfc724e927c5c25…, tool text A 9059ea7e25103665, B 854140315e21c488, C 66021e26de3f8fe9, teaching view `00be8a3d3b2145b0…` (8,130 units), expansions.json `ea705702dc822b8e…`, kit SHA256SUMS `99bd6ba8c7a0104d…`. Full hashes of the adapter files are in the `--self-check` output. Exposure attestation: only the kit's artificial messages and fixtures were used; no examination file, reference answer or confidential material was opened.

## 6. Differences from the production reasoning architecture (disclosed)
1. **No native market tools.** The production agent reasons with `structure`, `areas`, `nearby`, `volume`, `shapes`, `swings`, `pivots`, `candles`, `area_history`; the wire contract allows only raw OHLCV rows per series. A candidate that depends on those computed tools is weaker here by construction.
2. **No policy prompt.** The production system prompt, rules registry, PTDP, portfolio, journal, event monitor, risk limits and 2.0R gate are absent. The model sees the examiner's instructions and question, a short protocol prompt, raw rows and the teaching view. Where the production agent's policy information could not be avoided it is BLOCKED, not rewritten: nothing in production was changed.
3. **Knowledge** uses the production retrieval semantics (original-first KnowledgeTools) but over a smaller isolated view; named-rule expansion is off until screened ids are supplied.
4. **Contextual correction** lives in the production loop (symbol context, observations, per-symbol evidence ids). In the adapter each alias is a fresh, single-symbol context; equivalent controls are listed in the correction document, section 4.
5. **Two-stage structure** is the examiner's, not the agent's: the comparison card is appended to the locked facts only, with no tools.

## 7. Execution, calls and money
- There is no standalone command: the examiner drives the exchange through local callbacks. Offline self-check: `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m atie.exam_wire_run --self-check`. Integration entry (examiner side): `atie.exam_wire_run.CandidateFactory(root, BudgetedModel(...), view, view_digest, market_service=...).session(alias)` then `open`, `on_method_ack`, `on_comparison_card`, `on_final_ack`.
- Maximum inference calls: 10 per item (8 + 2), 480 for 48 items; proposed ceiling 500.
- Worst-case expenditure: USD 0.014215 per call (31,000 input tokens at 0.30 and 4,096 output at 1.20 per million) times 480 = **USD 6.82**; proposed ledger ceiling USD 7.00 less one maximum call. The reservation and halt logic is the one proved for ATIE-002A.
- Expected expenditure: about 6 calls per item at the ATIE-002A observed USD 0.0036 per call is roughly 290 calls and USD 1.0; block A items need 2 calls, block C more. Estimate only: the blocks' mix and the evidence sizes are not known to me.

## 8. Evidence export specification (per alias, under `<root>/<alias>/`)
`item.json` and `routing.json` (exact bytes), `evidence.ndjson` (exact event stream, final LF) and `blobs/<sha256>` (every payload), `method_response.bin`, `method_submit.json`, `method_ack.json`, `comparison_card.json`, `comparison_response.bin`, `comparison_submit.json`, `final_ack.json`, `sealed.json` (per-file digests), `journal.jsonl` (raw model turns and usage, deliveries, refusals, unit digests, citation and arithmetic audits, candidate format errors; private), `incidents.jsonl` (protocol faults and operator faults; private), `state.json`. The examiner receives `evidence.ndjson` and blobs on the audit channel before accepting a submission.

## 9. Unresolved blockers and decisions
1. The examiner's callback driver and real read-only market service (interfaces not provided beyond the kit).
2. Which authorities form the frozen teaching-only view (default `AA_ORIGINAL`) and which expansion rule ids are screened (default none).
3. Confirm the model identity (DeepSeek Flash) and whether any temperature setting is required.
4. Explicit owner authorization, id and ceilings for any paid administration (proposed 500 calls, USD 7.00). None is requested for the current offline work.
5. Mid-turn crash policy: the kit says stop and notify; I implemented exactly that.
6. The contextual correction is verified offline only; the production loop with it has not been run against a model.

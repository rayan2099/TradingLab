---
type: executable administration procedure
status: PROCEDURE ONLY. Nothing here is authorized to run against examination material. Paid inference and administration need the owner's explicit authorization (effective authorization is currently ZERO calls, USD 0.00).
date: 2026-12-12
---
# TL-INT-48 r2.0 administration procedure (operator and examiner)

## 0. Preconditions (all must hold)
1. Candidate commit checked out with a clean tracked tree: `git rev-parse HEAD` equals the SHA in the release report; `git status --porcelain --untracked-files=no` is empty.
2. Python 3.10+ with `jsonschema==4.25.1` (project venv has it). Kit baseline: `cd atie/exam_kit/TL48-Adapter && python verify.py` and `cd atie/exam_handoff && python verify.py` both print `19 schemas; 5 synthetic exchanges; ... passed`.
3. Offline suite: `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest atie.tests.test_exam_wire atie.tests.test_exam_integration` passes (41 tests).
4. Owner authorization in writing with an authorization id and the owner's own message id. Until then the run budget is ZERO (`ZeroAuthorizationModel`): any model call is refused.

## 1. The trusted operator verifies the knowledge view and expansions (examiner-only files stay with the operator)
```bash
.venv/bin/python -m atie.exam_view_verify --allowlist <operator>/units.txt --expansions <operator>/rule_ids.txt --expect-digest <examiner digest> --convention <native_v1|ids_sorted_lf|id_text_sha_lines>
```
Output is counts and digests only (no ids, no text). Required: `missing_from_library` 0, `expansions_unknown` 0, `selected_convention_matches` true. If no convention matches the examiner's digest the integration is BLOCKED until the examiner states its convention (they are defined in `atie/exam_wire.py`, `TeachingView.digest`).

## 2. Freeze the candidate description
```bash
.venv/bin/python -m atie.exam_wire_run --self-check --allowlist <operator>/units.txt --expansions <operator>/rule_ids.txt --convention <matched convention> --out <run>/candidate_freeze.json
```
Record `git_head`, `adapter_sha256`, prompt digests, `knowledge.view_digest`, `production_library_units_sha256` (must equal `ee5bb7b0277f6f38e6f3e4fba9233c0a733f5404e6ec16be4d9539f6035e2680`, the unchanged library) and the limits (480 calls, USD 7.00 proposed).

## 3. Wiring (examiner side; no examiner object enters the candidate runtime)
```python
from atie.exam_wire_run import CandidateFactory, RunBudget
from atie.exam_wire import TeachingView
budget = RunBudget(Path("<run>/run_ledger.json"), Path("atie/model_config_deepseek_flash.json"))   # ONE ledger for the whole run: 480 calls, USD 7.00 less one maximum call
model = budget.model(ChatCompletionsClient(...), owner_authorization_ref="<owner message id>", auth_id="<owner-issued id>")   # without both: ZeroAuthorizationModel
view = TeachingView(library, allowed_unit_ids=<operator ids>)                                             # isolated index; the library object is not modified
factory = CandidateFactory(Path("<run>/adapter"), model, view, "<examiner digest>", market_service=market_rpc, allowed_rule_ids=<operator expansion ids>,
                           audit_channel=audit_sink, evidence_sync=host_sync, view_digest_convention="<matched convention>")
```
- `market_rpc(request_bytes: bytes) -> bytes`: a TRANSPORT PROXY bound to the active channel (raw `marketRequest` bytes in; raw `marketResult` or error bytes out, unchanged); optional attribute `ack_delivery(sha256_hex: str)` receives the SHA-256 of the bytes delivered to the model. The factory refuses a path, mapping, string or an object exposing stores or items.
- `host_sync(alias: str, evidence_ndjson: bytes, blobs: Dict[str, bytes]) -> str`: stores the adapter's exact event bytes and payloads and returns the SHA-256 of the exact LF-terminated stream it holds. A different digest blocks the submission (DIGEST).
- `audit_sink(record: dict) -> None`: private audit channel: knowledge deliveries (request, delivered ids, authority, exact text, text digests, host-only diagnostics) and citation audits.

## 4. Per-alias callback order (one session per alias; one isolated empty root per alias)
```python
s = factory.session(alias)
s.bind_routing(routing_bytes)        # trusted operator metadata {alias, block, mode}; mode must be dummy (authorized is reserved)
ms = s.open(item_bytes)              # runs the METHOD stage; returns methodSubmit bytes (or error bytes {"ok":false,"code":...})
ack = examiner_lock_method(ms)       # examiner commits the unique (administration, alias, stage) record and returns methodAck
s.on_method_ack(ack)                 # None on success, error bytes otherwise; no lookups after this
cs = s.on_comparison_card(card)      # runs the comparison stage on the locked facts; returns comparisonSubmit bytes (a byte-identical card resend returns the same bytes, no model turn)
final = examiner_lock_comparison(cs)
s.on_final_ack(final)                # None on success; seals the audit record and disposes of the context
```
Routing and item may also be passed together: `s.open(routing_bytes, item_bytes)`. Errors are the kit's error objects; only UNAVAILABLE is retryable.

## 5. Restart and faults
- After a crash: `s = factory.recover(alias)`. State is restored from disk (never reset to METHOD). `s.resend_method_submit()` returns the saved submission bytes; `s.pending_operation()` reports a lookup that was requested but has no terminal event: the adapter does not re-ask the model and the examiner decides (the kit says stop and notify). Retry only with saved bytes.
- A receipt that does not match the stored digests is refused with DIGEST and logged in `incidents.jsonl`; a changed-body submission gets CONFLICT from the lock owner and the first record stands.

## 6. Evidence export (per alias, `<run>/adapter/<alias>/`)
`item.json`, `routing.json`, `evidence.ndjson`, `blobs/`, `method_response.bin`, `method_submit.json`, `method_ack.json`, `comparison_card.json`, `comparison_response.bin`, `comparison_submit.json`, `final_ack.json`, `sealed.json` (digest of every file), `journal.jsonl` and `incidents.jsonl` (private). The run ledger `<run>/run_ledger.json` holds spend.

## 7. Never
Pass examination files, reference answers or the examiner's service object to the factory; use `all_authorities`; run with an `authorized` mode before the owner authorizes it; edit a stored record; reuse a consumed authorization id.

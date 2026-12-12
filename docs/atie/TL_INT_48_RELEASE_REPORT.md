---
type: consolidated release report (final native integration verification)
status: OFFLINE verification complete on synthetic data only. HOLD is not released by this report. No paid inference, no administration, no policy change, no protected or examination data. Effective authorization: 0 calls, USD 0.00.
date: 2026-12-12
---
# TL-INT-48 r2.0: final native integration verification and release report

## 1. Candidate
- **Full candidate code commit:** `f405b4105058bc2e619b367d9a43b1030ae9cfdb` on branch `atie-002/integrated` (local, not pushed), tracked tree clean when the synthetic transcripts were produced. Later commits are documentation and evidence only; the adapter files keep the hashes in section 6. (The assignment named 83dbbfc: the transport incompatibilities below required code changes, listed in section 3, so the candidate moved from 83dbbfc to f405b41; the diff is `git diff 83dbbfc f405b41 -- atie`.)
- Agent identity and model: unchanged production model `deepseek-flash` (not instantiated in this verification; an inference-disabled substitute was used).

## 2. Exact signatures (from `candidate_port.describe`, run on a synthetic instance)
```
CandidateFactory(root: Path, model, view: Optional[TeachingView], expected_view_digest: Optional[str], *, market_service, allowed_rule_ids: Sequence[str] = (), schemas: Optional[Schemas] = None,
                 audit_channel=None, evidence_sync=None, view_digest_convention: str = 'native_v1')   .session(alias) / .recover(alias)
session.bind_routing(routing_bytes: bytes) -> Optional[bytes]      # trusted operator metadata; None on success
session.open(*args: bytes) -> bytes                                # open(item_bytes) after bind_routing, or open(routing_bytes, item_bytes); returns methodSubmit bytes or error bytes
session.on_method_ack(ack_bytes: bytes) -> Optional[bytes]         # None on success; error bytes otherwise
session.on_comparison_card(card_bytes: bytes) -> bytes             # comparisonSubmit bytes, or error bytes; a byte-identical resend returns the stored bytes
session.on_final_ack(final_bytes: bytes) -> Optional[bytes]        # None on success; error bytes otherwise
market_service(request_bytes: bytes) -> bytes                      # channel-bound transport proxy: raw marketRequest in, raw marketResult or error bytes out; optional attribute ack_delivery(sha256_hex: str) -> None
evidence_sync(alias: str, evidence_ndjson: bytes, blobs: Dict[str, bytes]) -> str   # host stores the adapter's exact bytes and returns the SHA-256 of the exact LF-terminated stream it holds
audit_channel(record: dict) -> None                                # private audit channel: knowledge deliveries (ids, authority, exact text, digests) and citation audits
```
Mapping to the handoff's normalized boundary: `open(item_bytes) -> methodSubmit` (after `bind_routing`), `on_method_ack -> no payload`, `on_comparison_card -> comparisonSubmit`, `on_final_ack -> no payload`: identical, with one added trusted-metadata callback (`bind_routing`) because the block is routing metadata, never inferred from the alias. Failure is signalled by returning a kit error object (`{"ok":false,"code":...,"retryable":...}`); success of the no-payload callbacks is `None`. Nothing is reconstructed by parsing and dumping: responses are assembled from source-offset spans of the model's own bytes.

## 3. Transport incompatibilities found and resolved (no redesign of the agent, no change to the examination)
| incompatibility | resolution |
|---|---|
| market call was `(alias, symbol, series, cutoff)` with candidate-visible alias and cutoff | now `market_service(request_bytes) -> bytes`, channel-bound, raw bytes both ways, delivery acknowledgement with the SHA-256 of the delivered bytes; the adapter still checks that the result's symbol, series and cutoff match the item |
| open took routing and item together | one-argument `open(item_bytes)` after `bind_routing`; the two-argument form remains |
| adapter built its own log with its own timestamps | `evidence_sync` hands the exact event bytes and blobs to the host before submission and requires the host's digest to equal the adapter's; a disagreement returns DIGEST and nothing is submitted (tested) |
| knowledge bytes stayed in the adapter journal | the same deliveries cross the private audit channel with ids, authority and exact text |
| view digest convention unknown | three named conventions are computed (`native_v1`, `ids_sorted_lf`, `id_text_sha_lines`, defined in `TeachingView.digest`); the session enforces the one selected; the operator's verifier compares all three with the examiner's digest |
| examiner view is a unit allowlist | `TeachingView(library, allowed_unit_ids=...)` builds an isolated in-memory index over only those units (native ranking inside the view); the production library object and files are never modified |
| a service object could cross into the candidate runtime | `confine_market_service` refuses paths, strings, mappings, lists, None and any object exposing stores or items |
| no run-wide ledger object | `RunBudget`: one persistent ledger, 480 calls, USD 7.00 ceiling proposed, effective authorization zero until an owner reference and id are given |

## 4. Verification results (all offline; zero inference; no sockets)
- Kit baseline: `verify.py` passes in `atie/exam_kit/TL48-Adapter` and in `atie/exam_handoff` (19 schemas, 5 synthetic exchanges, integrity, negative schema and digest checks). It is a static baseline, not proof of native compatibility.
- **Five exchanges** through the actual `CandidateFactory` and the handoff's `bind_dummy` binder with `OfflineBudgetedModel` (script only, `synthetic_only`, paid False): DUMMY_000 to 004 all reach CLOSED with 2, 2, 3, 2 and 5 scripted model calls. Method and comparison digests equal the golden digests in all five. Because the adapter's evidence log carries its own timestamps, methodSubmit and methodAck differ from the golden bytes by the evidence digest only; the host's synchronized digest equals the receipt's. Transcripts: `artifacts/tl_int_48_synthetic/SYNTHETIC_TRANSCRIPTS.json` (every callback, byte digests, market RPC calls and delivery acknowledgements, evidence synchronization, audit records).
- **Four callbacks against the byte contract:** schemas checked on both sides, raw spans, no reserialization; strict parsing rejects BOM, trailing newline, duplicate keys, non-finite numbers and lone surrogates.
- **Evidence-log synchronization:** matches; a wrong host digest blocks submission (DIGEST), leaves the state METHOD and writes an incident.
- **Response locking and duplicates:** write-once read-only records; identical acknowledgements and cards are idempotent (no new model turn); a changed body gets CONFLICT and the first record stands; second opening returns STATE.
- **Restart recovery:** `factory.recover` restores AWAITING_ACK, LOCKED and mid-comparison states and never resets to METHOD; a request without a terminal event is reported as pending and the model is not re-asked.
- **Cross-session isolation:** two aliases cannot read or acknowledge each other (ISOLATION), stores hold only their own alias, five concurrent sessions do not interfere, ten concurrent commits at the lock owner produce one winner.
- **Candidate confinement:** the import closure of the adapter contains no order, replay, monitor, rules registry, report or execution module (`atie.loop`, `atie.tools`, `atie.monitor`, `atie.replay`, `atie.report`, `paper` are not loaded); no examination path or marker appears in the adapter source; a full exchange runs with sockets disabled. Disclosure: `ptdp` and `core.ai_decision_provider` are imported transitively (the ledger class lives there); they are not used by the adapter's prompts.
- **Contextual correction:** it lives in the production loop (`atie/loop.py`, `atie/context.py`) and does not touch the adapter's initial prompt, which holds only the examiner's instructions and question, the evidence as data and the tool text. Source attribution in the adapter is the examiner's: lookups are alias-bound, citations are `series:row_id`, mismatches are logged and never rewritten. Comparison separation is structural: the card is appended only after a durable method receipt, with no tools and no policy text in the method context (tested).
- Test totals at the candidate: 240 ATIE and knowledge tests (including 41 wire conformance and integration tests, 13 contextual-correction tests), 393 core, 299 runtime (4 skipped) and 40 practice: all pass.

## 5. Knowledge view, expansions, library, ledger
- **Examiner-approved 157-unit view and 30 screened expansions:** the actual allowlist was NOT seen and must not be: the trusted operator runs `python -m atie.exam_view_verify --allowlist ... --expansions ... --expect-digest ... --convention ...` locally; it prints counts and digests only. To prove shape compatibility on the real library I used a STAND-IN of 157 `AA_ORIGINAL` unit ids and the first 30 expansion ids: all found, schema-valid projections for search, fetch and provenance, all results inside the view, library unchanged. Those stand-in digests are not the examiner's.
- **Digest reconciliation:** unresolved until the examiner states which convention its digest uses; the operator verifier tells which of the three matches. If none matches the integration is BLOCKED (section 7).
- **Production library unchanged:** `units.jsonl` sha256 `ee5bb7b0277f6f38e6f3e4fba9233c0a733f5404e6ec16be4d9539f6035e2680` before and after; the view is an in-memory filter or an in-memory copy of references; nothing is written.
- **One run-wide ledger:** `RunBudget.describe()`: max_requests 480; proposed ceiling USD 7.00 with ledger cap USD 6.985785 (one maximum call of USD 0.014215 held back); `authorization_bound` false; effective authorization 0 calls and USD 0.00 until an owner authorization reference and id are supplied; test: 480 calls are accepted through one shared model and the 481st is refused; the default `ZeroAuthorizationModel` refuses every call and writes no ledger.

## 6. Configuration hashes (self-check at f405b41)
adapter files: `atie/exam_wire.py` b89d8c8f4a85788754bd7e43188f8ebc16c08886e00d28a9314ec0becf3e4e03, `atie/exam_wire_stub.py` 14b429c0bbe13c6988d52b571761458637545813493ba5066fc74886ebdfcbfa, `atie/exam_wire_run.py` bc8455b00516e84b90aafe1fed09d2d5bfacd1245272f85baad15c6179b3f6a2, `core/knowledge_loop.py` fa338c9b130d5533233e376b6d1a47725852304ce8dc99eec12451055f05f00a, `atie/models.py` 3d8f8933533be8a37a77256a03a3096fc3b25d7af945851bfd5da782689a9958, `atie/contract.py` cdd244a98b72d8acf4f377c30636febc8ce4fcb928427847d7559cca9fc89649. SYSTEM_WIRE a2b3e4e5fe8f0573…, SYSTEM_COMPARISON 6bfc724e927c5c25…. Kit SHA256SUMS file 99bd6ba8c7a0104d…, handoff SHA256SUMS file de89ea8a4d17ede8…, candidate_port.py 4f29dd1a87bfad09…. Default (non-examiner) teaching view digest 00be8a3d3b2145b0… (8,130 units; superseded by the operator's view). Model config: deepseek-flash, USD 0.30 and 1.20 per million, 31,000-token input bound, 4,096 output tokens, result cap 6,000 tokens, 8 + 2 calls per item.

## 7. Release blockers (remaining)
1. **Examiner digest convention** for the 157-unit view: unknown; operator verifier ready.
2. **Operator verification of the real allowlist and the 30 expansions** has not been performed (by design).
3. **Examiner-side wiring** of `market_service`, `evidence_sync` and `audit_channel` to the real services: the signatures above are what the candidate needs; not witnessed here.
4. **Authorization:** effective authorization is zero; any paid administration needs the owner's explicit written authorization (id and ceilings; proposed 480 calls, USD 7.00).
5. **Model identity:** `deepseek-flash` as in production; the kit title says Sonnet: owner confirmation.
6. Power-loss durability is limited to fsync of files and directories; mid-model-turn crash recovery stops for the examiner by design.

## 8. Deliverables
This report; `docs/atie/TL_INT_48_ADMINISTRATION_PROCEDURE.md` (executable procedure); `artifacts/tl_int_48_synthetic/SYNTHETIC_TRANSCRIPTS.json`; the sanitized adapter source and offline tests bundle `TL_INT_48_ADAPTER_SOURCE_AND_TESTS.zip` (import closure only; the 41 wire tests and both `verify.py` runs pass from the extracted copy alone; `MANIFEST_ADAPTER_VS_PRODUCTION.json` lists which files are new and which are unmodified production modules the adapter reaches by import, for example the ledger and knowledge tools, so some of those files, such as `core/ai_decision_provider.py`, contain the production agent's prompts although the adapter does not use them to build prompts); `docs/atie/TL_INT_48_READINESS_REPORT.md` and `CONTEXTUAL_INTELLIGENCE_CORRECTION.md` (earlier).

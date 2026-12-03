# Workstation operational acceptance — 2026-12-03

Status: IMPLEMENTED and TESTED locally on synthetic execution fixtures and existing historical SIP data. Not independently validated and not a profitability claim. No paid API call was made.

## Implemented

- Atomic recovery checkpoint bound to the session journal, PTDP journal and dataset fingerprint. Restores replay clock, portfolio, positions, pending order, approved unused permit, proposals, observations, opportunity memory, screen state and risk halt. Recovery marks the agent disconnected and never restores a consumed permit.
- Deterministic request builder with unchanged instructions, methodology registry and PTDP schema in the first developer message and an explicit 12-hour cache breakpoint. Dynamic market evidence follows in the user message.
- Persistent budget ledger: attempted/completed calls, request bytes, input/output/reasoning/cache-read/cache-write tokens, actual-usage cost estimate, conservative preflight authorization reserved even after an ambiguous failure, remaining authorization, cache-hit rate, per-opportunity consumption and explicit stop reason. Changing an existing authorization fails closed.
- Conservative preflight assumes UTF-8 bytes / 2 input tokens and the complete configured output allowance before a request. This estimate may overstate cost; it is intentionally not described as billed cost.
- Offline SIP audit and startup validation reject digest errors, duplicate/unordered candles, invalid OHLCV and incomplete 5-minute sessions. Missing bars are never filled.
- Headless Chrome acceptance uses only synthetic bars and exercises report inspection, approve, simulated fill, target exit, reject, defer and Arabic RTL. Screenshot: `docs/screenshots/workstation-synthetic-acceptance-ar.png`.

## Unified local launcher

Start a new no-cost manual paper session with `python3 terminal/launch_workstation.py --manifest /absolute/path/to/manifest.json`. Resume its exact portfolio, proposals, permit, replay clock, observations and budget ledger by adding `--journal /absolute/path/to/the/printed/session.jsonl`. Paid model execution additionally requires both `--execute-model` and an explicit positive `--max-estimated-usd`; no model execution is the default.

## OpenAI caching and pricing evidence

Official OpenAI documentation says caching reuses an unchanged prefix, supports explicit breakpoints, and reports `cached_tokens`, `cache_write_tokens` and write-lifetime details. It also notes that reusable GPT-6.2 instructions should be in the first developer message rather than top-level instructions. [Prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching)

The configured standard GPT-6.2 Astra rates are $8/M input, $0.40/M cached input, $10/M 30-minute writes, $20/M 12-hour writes and $40/M output. These are configurable and are estimates until reconciled against billing. [GPT-6.2 Astra](https://developers.openai.com/api/docs/models/gpt-6.2-astra)

## Deterministic benchmark

Baseline values marked “owner log” come from the supplied expanded experiment record. Optimized request measurements use the same 124-instrument manifest at 2026-11-30 15:40 UTC, with ALM, SGML, SHAZ and SPY selected. No optimized paid experiment was authorized.

| Metric | Baseline | Optimized | Difference |
|---|---:|---:|---:|
| Instruments screened | 124 | 124 | 0 |
| Market minutes covered | ~70 (owner log) | not run end-to-end | unavailable |
| Model calls | 8 (owner log) | 0 (no authorization) | not comparable |
| Model calls per market hour | ~6.86 | unavailable | unavailable |
| Total request bytes | 916,927 (owner log) | 120,565 for one equivalent selected scan | not comparable across call counts |
| Equivalent single-request bytes | 120,313 | 120,565 | +252 bytes |
| Stable reusable prefix | not explicit | 32,491 bytes, SHA-256 `a3c3f60b5a0d…` | cacheable prefix established |
| Total input/output tokens | unavailable | unavailable without a model response | unavailable |
| Cache hit rate | no reported reads | unavailable without paid run | unavailable |
| Estimated API expenditure | unavailable | $0 incurred in development | unavailable |
| Opportunities tracked / proposals | no accepted proposal | no paid run | unavailable |
| Screening recall | not measured | not measured | requires registered baseline evaluation |
| Invalid proposals / operational failures | no accepted proposal; stopped on byte ceiling | no model run | unavailable |

The optimized request is slightly larger because explicit cache metadata is added. The intended efficiency gain is reuse of the stable 32,491-byte prefix, not a claim that the first request is smaller. Actual cache benefit must be established from response usage and billing during a separately authorized experiment.

## Verification

- `python3 -m unittest discover -s terminal -p 'test_*.py' -v` → 32 passed.
- `python3 terminal/browser_acceptance.py` → passed complete synthetic UI lifecycle and created screenshot.
- `python3 terminal/audit_market_data.py ~/TradingLab_Data/terminal/expanded_market_01/manifest.json` → 124 digests, 208,320 bars, 22 common SIP sessions, no gap filling.
- JavaScript parse and `git diff --check` passed.
- Full runtime discovery found 295 tests but 80 errors are blocked by absent `runtime/exam_data/v3_sample.json`; 4 tests skipped. No fixture was fabricated.
- Selected practice suites ran 40 tests; 23 passed and 17 forward-harness tests are blocked by missing Pillow (`PIL`). No package was installed.

## Remaining limitations

- A full paid baseline-vs-optimized cache/cost/recall comparison requires explicit API authorization.
- Partial fills and richer multi-position management remain outside the workstation simulator’s current one-position policy.
- Recovery uses an atomic JSON checkpoint plus both hash chains; external process-level locking across separate server processes remains a launcher/port guard rather than a filesystem lease.
- Browser acceptance currently requires the local Google Chrome application.
- Methodology-aware screening remains an experimental heuristic and must not be treated as validated recall.


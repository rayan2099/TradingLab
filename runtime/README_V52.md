# V5.2: controller recovery for the V5.1 reasoning pilot

Research prototype. No orders, no paid calls in tests or CI. Not approved for trading.

## What is in `runtime/`

- **V5.1 baseline, unchanged.** Every `*.py`, the registry and the READMEs from `TradingLab_V51_Reasoning.zip` (sha256 `195b20ca…9d75`) are byte-identical copies. `exam_data/` is **not** committed because it holds provider market data. See `DATA_MANIFEST.json`.
- **V5.2 additions:**
  - `semantic_v52.py` is the controller.
  - `evidence_v52.py` picks the relevant rules and builds compact evidence.
  - `qualification_v52.py` derives the trade direction.
  - `run_v52.py` is the capped runner.
  - `replay_v51_traces.py` is the offline replay.
  - `test_v52.py` holds the regressions.
  - `fixtures/v51_traces.json` holds the recorded model replies only.
  - `tools/` holds the synthetic fixture generator and the trace extractor.

## How the five V5.1 failures were fixed

| # | V5.1 failure (from the saved traces and code) | V5.2 change | Regression |
|---|---|---|---|
| 1 | The model repeated `inspect 15` and `ValueError('repeated inspection')` ended the case (4/6 cases) | Each request carries `state`: round, rounds left, `inspected_frames`, `allowed_frames`, `allowed_actions`, action/result `history` and `must_conclude`. A repeat gets a specific `REPEATED_INSPECTION` code. Only `conclude` is allowed on the final round. | `F1RepeatedInspection` |
| 2 | The conclusion had extra top-level keys `decision` and `no_orders` and got `ValueError('invalid conclusion')` (1/6) | A full JSON contract with complete examples (no `...`). The contract stays **strict**, so extra keys are still rejected, never silently accepted. The model gets **one** bounded repair that names the exact extra keys. A second violation ends the case with `REPAIR_EXHAUSTED`. | `F2ExtraTopLevelKeys` |
| 3 | Only `type(e).__name__` was saved, so the message was lost | `diagnostics[]` records the code, full message, stage, round, call index, a bounded reply excerpt (≤600 chars), finish reason and usage. Transport, incomplete-reply and budget errors are never repaired. | `F3ErrorsKeepMessages` |
| 4 | `side='sell'` only for `engulf_bear`, otherwise `buy` | `derive_side()` uses the pattern's own completed candles. If those don't establish a direction, side is `None`/UNKNOWN and no directional zone or obstruction evidence is collected. Note that V5's `mother_sequence` only completes inside/fakey bullishly, so the old default happened to match for detected patterns. It was still wrong for any other pattern. | `F4AmbiguousDirection` |
| 5 | Every call carried all 47 rules and up to 393 opposing pivots | 20 rules mapped to the relevant gates, with provenance (source document plus line range). Pivots at the same price on different timeframes are merged into one level. Obstructions are sorted nearest-first, and contacts most-recent-first. 8 items per page, with `omitted` counts and an `expand` action, so nothing is dropped silently. Bars are sent as columns. The full deterministic evidence is fingerprinted in `evidence_archive_sha256`. | `F5OversizedPayload` |

The model never changes gate states or risk. `ABSTAIN` and the risk veto are unchanged. `approved_for_trading` is always false.

Strict-contract decision: harmless metadata is **not** allowed. Any change to the contract has to be an explicit code change.

## Offline replay of the six saved V5.1 cases (ALL MOCKED, no network)

`python3 replay_v51_traces.py --evidence-dir <dir with original proposals*.json>`

| Case | V5.1 controller + recorded replies | V5.2 + recorded replies only | V5.2 + recorded, then scripted policy on repair | V5.2 + scripted policy only |
|---|---|---|---|---|
| AAPL 0 | failed_closed `ValueError` | REPEATED_INSPECTION, then recording ends | proposal, 3 calls | proposal, 2 calls |
| AAPL 1 | failed_closed `ValueError` | REPEATED_INSPECTION, then recording ends | proposal, 3 calls | proposal, 2 calls |
| MSFT 0 | failed_closed `ValueError` | REPEATED_INSPECTION, then recording ends | proposal, 3 calls | proposal, 2 calls |
| MSFT 1 | failed_closed `ValueError` | REPEATED_INSPECTION, then recording ends | proposal, 3 calls | proposal, 2 calls |
| NVDA 0 | proposal | proposal (warning: cites only `initial`) | proposal, 1 call | proposal, 1 call |
| NVDA 1 | failed_closed `ValueError` | INVALID_TOP_LEVEL_KEYS, then recording ends | proposal, 3 calls | proposal, 2 calls |
| **Total** | **1/6 valid, 11 calls, 213,327 actual input tokens** | 1/6 valid, 5/5 failures diagnosed by code | 6/6 structurally valid, 16 calls, ~93,600 est. tokens (−56%) | 6/6 structurally valid, 11 calls, ~63,500 est. tokens (−70%) |

How to read this table:

- **The V5.1 column is reproduced exactly** from the saved evidence: 6/6 cases match the recorded status and error, and the token total matches the owner summary.
- **The "scripted policy" columns are mocks.** They show the controller reaches a valid conclusion when the replier follows the contract. They do **not** show that DeepSeek or any other model will follow it. They say nothing about semantic correctness. Every mocked conclusion is all-UNKNOWN.
- **V5.2 token counts are estimates.** They come from the byte sizes of the actual V5.2 requests, using `prompt_tokens = 0.437 × non-rule bytes + 6,038`. That fit was made on the 11 real V5.1 calls and is accurate to within 197 tokens per call. The constant part is scaled by the V5.2 system+rules byte ratio. The handover's target of ≤85,331 is met only on the scripted-policy path. When the repair path fires in 5 of 6 cases, the estimate is about 93,600.
- **The saved evidence only contains the 15m frame.** So in the replay, `allowed_frames` is empty after one inspection. A live run with the V5 `dataset.json` files would offer 5/60/1440/10080 as well.

## Full-data replay on the owner's V5 datasets (ALL MOCKED, no network)

`python3 replay_v5_datasets.py --v5-dir ~/TradingLab_Data/experiments/alpaca_v5_20261202_114756 --v51-dir ~/TradingLab_Data/experiments/reasoning_v51_20261202_115405`

Inputs are 3 datasets, each with 1,446 five-minute IEX bars covering 19 sessions (2026-11-02 to 2026-11-29). Their hashes are in `DATA_MANIFEST.json`.

- **V5.1 is reproduced exactly.** The original V5.1 Investigator was re-run with the model replaced by playback of its recorded replies. The regenerated proposals equal the saved `proposals.json` for **6/6 cases** (status, error, trace and evidence), and all 3 event hash chains verify. The deterministic engine and the saved traces agree.
- **V5.2 runs on the same replay with all five timeframes.** It selects the same 6 candidates. The derived sides are sell/sell for AAPL and MSFT and buy for NVDA, matching V5.

| Mode | Structurally valid | Calls | Repairs | Repeated inspections executed | Estimated input tokens |
|---|---|---|---|---|---|
| Recorded replies, then the scripted policy on repair | 6/6 | 20 | 5 | 0 | ~117,000 (−45%) |
| Scripted policy only | 6/6 | 12 | 0 | 0 | ~62,600 (−71%) |

With all frames available, the repair path inspects a second frame (5m) and then concludes, so it uses 4 calls per case instead of 3. The ≤85,331 token target is met only when the model follows the contract from the first reply. The same caveats as above apply: these are mocks, and the conclusions are all UNKNOWN.

## Run

```bash
cd runtime
python3 tools/make_synthetic_fixture.py        # only if exam_data/v3_sample.json is absent (CI does this)
python3 -m unittest -v                         # 69 tests: 37 V5.1 baseline + 32 V5.2; 3 skip without private evidence
TRADINGLAB_V51_EVIDENCE=/path/to/evidence python3 -m unittest test_v52 -v   # +3 saved-trace replay tests
```

To use the real fixture, copy the original `exam_data/` from the V5.1 bundle over the synthetic one. The baseline tests pass on both: 37/37 on the real fixture and 37/37 on the synthetic one.

A paid run needs owner approval plus explicit ceilings. It is not done here:

```bash
python3 run_v52.py --v5-dir "$V5_RUN" --out "$OUT" --execute-model --max-calls 24 --max-total-request-bytes 400000
```

Ceilings (calls, bytes per request, total bytes) are checked **before** any network call. The key is read from the environment and never logged. See `.env.example`.

## What this does not fix (open issues from the handover)

- The evidence validator still checks that references **exist**, not that they **support** the claim. V5.2 adds warnings only: `BROAD_CITATION`, `RULE_NOT_SUPPLIED`, `ENTRY_WITHOUT_PREREQUISITES`.
- The rule relevance map is a fixed engineering mapping, not expert retrieval.
- Candidate selection is still the deterministic engine's first candidate, 2 per symbol. It is not autonomous scanning.
- The obstruction "nearest first" ordering is a transparent heuristic, not a validated clearance algorithm.
- There are no independent labels, so semantic accuracy is still `null`.

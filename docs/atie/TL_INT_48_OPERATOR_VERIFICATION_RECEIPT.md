---
type: trusted local operator verification receipt (non-content)
status: HOLD. The operator verification could NOT be completed: required private inputs are missing on this Mac. Nothing was reconstructed, no production file was modified, no examination material was opened, no network or paid inference was used.
date: 2026-12-12
revision: 1d71e0ef5136af07388d40969d9a71e4867460ab
---
# TL-INT-48 trusted local operator verification: receipt

## Result: HOLD (missing inputs)
`check_native.py` was NOT executed: its first required argument, the examiner's `knowledge-policy.json`, does not exist here. Per Operator.md, missing inputs mean HOLD. No receipt JSON of the check exists, and none was invented or copied from `expected.json`.

## Missing inputs (reported immediately)
1. **`$EXAMINER`: the privately retained frozen examiner integration directory.** It must contain `knowledge-policy.json` (the script pins its sha256 to `b54f44f5739eee6d2c1f92778e7d1b5a94e24ddcacb8fa01e4070f4152d576e0`) and the examiner's Python module `knowledge` exposing `build_view` (imported by `check_native.py`). A search of the home folder, `~/TradingLab_Data`, `~/TradingLab-Training`, Downloads, Desktop and Documents (by name and by Spotlight) found no `knowledge-policy.json`, no `basis.json` and no examiner integration directory. The only `knowledge.py` on the machine is `~/Downloads/TradingLab_knowledge_v21_8_5/knowledge.py`, an unrelated older research module with no `build_view`; it was not used.
2. **`$STAGE`: the private stage of the approved eligible view.** It must contain exactly `units.jsonl`, `expansions.json` and `basis.json` (raw file hashes expected by the reference: `units.jsonl` e70b4231…, `expansions.json` 9da1a370…, `basis.json` e1a94a5d…). Not present. It was not built from the production library by the implementation side, because the approved 157 ids, the 30 screened expansions, the provenance basis and the exclusions are examiner-only material that must not be reconstructed.

## What WAS verified (non-content)
| check | result |
|---|---|
| operator package integrity (`SHA256SUMS`: `check_native.py`, `expected.json`, `Operator.md`) | OK |
| production library pin: sha256 of the local `units.jsonl` | `ee5bb7b0277f6f38e6f3e4fba9233c0a733f5404e6ec16be4d9539f6035e2680`, equal to the value `check_native.py` requires ("production ledger identity") |
| `expansions.json` is present beside `units.jsonl` in the production library (12,004 bytes); its terms vs the 30 screened expansions: NOT checked (the screened map lives in the missing policy) | present |
| corrected build identity: revision `1d71e0ef5136af07388d40969d9a71e4867460ab` exists locally as a commit; extracted with `git archive` to a scratch directory; adapter `build_id` computed from that extraction | `97865cb763e50c4037e0fe72b920d8fbc410ced1d44da08a7e4f4c6797062b78` |
| runtime | Python 3.11.15, jsonschema 4.25.1, no network used |
| production files modified | none (library files untouched; the operator package and scratch extraction are outside the library) |
| examination material, source passages, ids, credentials | none read or returned |

## Not verified (blocked by the missing inputs)
157 approved units, 30 screened expansions, provenance and exclusions, and the frozen commitments (`reference`, `native_v1`, `projection_v1`, `expansion_sha256`, `content_and_basis`); `isolated_index_constructed` in operator mode; the staged-file pins; binding of the checked bytes to the worker mount; the alias-specific empty-view capability for the no-library block.

## Next step (owner or examiner)
Place the private examiner integration directory (with `knowledge-policy.json` and `knowledge.py`) and the private stage on the Mac, outside the repository, then run, as Operator.md specifies:
```bash
SRC=<git archive of 1d71e0ef5136af07388d40969d9a71e4867460ab>; EXAMINER=<private integration directory>; STAGE=<private stage>; LIB=~/TradingLab_Data/knowledge_library
cd <operator package dir> && PYTHONPATH="$SRC:$SRC/runtime:$EXAMINER" python -B check_native.py "$EXAMINER/knowledge-policy.json" "$STAGE" operator "$LIB/units.jsonl"
```
Require exit 0, `mode` operator, `isolated_index_constructed` true and equality with `expected.json` for `reference`, `native_v1`, `projection_v1`, `expansion_sha256` and `content_and_basis`. I will then attach the JSON receipt and the attestation. Until then the verdict is HOLD.

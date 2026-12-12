---
type: trusted local operator verification receipt (non-content)
status: BLOCKED (first production check). No receipt.json was generated; nothing was substituted, no frozen commitment or hash was changed, no production file was written, no network or paid inference was used.
date: 2026-12-12
revision: 1d71e0ef5136af07388d40969d9a71e4867460ab
---
# TL-INT-48 trusted local operator verification: receipt

## Verdict: BLOCKED
The private inputs arrived and were executed exactly as the package's README.md procedure prescribes (the README's Terminal block, with the supplied ZIP path and the project Python environment: Python 3.11.15, jsonschema 4.25.1, already importing, so no wheel fallback was used) against the actual production library `~/TradingLab_Data/knowledge_library`.

`verify.command` stopped at `check_native.py` with: **`BLOCKED: production expansion terms`**. This is the script's first production check, so no later check ran and no `receipt.json` exists.

## What passed before the stop
| check | result |
|---|---|
| package `SHA256SUMS` (all payload files including wheels) | OK |
| `native/` closure (28 files) against revision `1d71e0ef5136af07388d40969d9a71e4867460ab` | all 28 files byte-identical to the commit's files |
| production `units.jsonl` identity pin (`ee5bb7b0277f6f38e6f3e4fba9233c0a733f5404e6ec16be4d9539f6035e2680`) | matches |
| `stage/expansions.json` equals the policy's screened map | yes (30 ids) |
| the 30 screened expansion ids exist in production `expansions.json` (47 ids there) | yes, all 30 |

## The mismatch (non-content diagnostics; no terms or passages are reproduced)
The policy's screened map gives **2 ordered terms per id** for all 30 ids. Production `expansions.json` (sha256 `ea705702dc822b8e…`, unchanged since the TL-KA-001 inventory) holds **4 to 11 terms per id**. For the 30 ids:
- identical ordered terms: **0**
- same terms in a different order: **0**
- different term sets: **30**
- policy terms all contained in the production list: **7**; of those, in the same relative order: 7; policy list a prefix of production's: **0**
- ids where at least one policy term does not occur in the production list at all: **23**

So the examiner's frozen screened terms were not taken from this machine's production expansion map: for 23 of 30 ids they include terms the production map does not contain, and for the other 7 they are a strict subset. The verifier requires equality with production (`terms.get(i) == policy terms`), and Operator.md says a mismatch is HOLD, a stop, not permission to change a hash or substitute terms. I did not edit, normalize or replace any supplied or production file.

## Not verified (blocked by the above)
The 157 production units against the policy (membership, kind, source, authority, text hashes), provenance basis, the exclusions, `isolated_index_constructed` in operator mode, `projection_v1`, `native_v1`, `reference`, `expansion_sha256`, `content_and_basis`, and the staged-file pins.

## What the examiner must decide (not me)
Either (a) state which native source the policy's 2-term lists came from and supply it, or the production-terms version of the policy with its own frozen commitments, or (b) confirm that the screened terms are intentionally a reduced set, and then the verifier's equality requirement (and the frozen `expansion_sha256`) must be re-issued by the examiner. I will re-run the identical procedure on the corrected package.

## Housekeeping
The extraction made by the README block is at `~/TL48-private.vXT39MaE` (owner-only permissions, outside the repository, not distributed). My earlier extra copy under `TradingLab_Data/exports` was deleted. Nothing from the private package is committed or attached.

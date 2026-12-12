---
type: trusted local operator attestation and receipt record (non-content)
status: PASS. EXP-01 verification executed against the actual production knowledge library; exit 0; every frozen commitment matched.
date: 2026-12-12
corrected build: 1d71e0ef5136af07388d40969d9a71e4867460ab
---
# TL-INT-48 operator attestation (EXP-01)

**Result: PASS.** The README's Terminal block was run unchanged except for the ZIP path, in a FRESH extraction directory (`$HOME/TL48-private.I6FZScow`, owner-only permissions, outside the repository), with the previously verified project Python environment and no network. `verify.command` exited 0 and printed "Local verification passed", after the script's own two stages: the production map and frozen stage matched ("Checking production units next"), and the separate production-units check and final commitments check then passed. The receipt is `docs/atie/TL_INT_48_OPERATOR_RECEIPT_EXP01.json` (sha256 `8c7ad13fe9c1183940bfec9bd910d388a9468996df9f459b7387a7980457a12b`), byte-identical to the generated `receipt.json`.

## Receipt values (all equal to `expected.json`)
`mode` operator; `revision` EXP-01; `isolated_index_constructed` true; `units` 157 (`AA_ORIGINAL` 154, `AA_DERIVED` 3); `expansions` 30; `term_count` 79; `reference` `c44c9723c999…`; `native_v1` `1d9a5fc93d73…` (the same value as the previous commitment: the unit set is unchanged); `projection_v1` `4e5a8a991b21…`; `content_and_basis` `3032b31bd8fe…`; `expansion_sha256` `8a31410fca99…`; `policy_sha256` `ed84e05a1e43…`; staged files `units.jsonl` `e70b4231…`, `expansions.json` `8a31410f…`, `basis.json` `e1a94a5d…`. The receipt contains no ids, passages, credentials or examination content.

## Attestation
| item | status |
|---|---|
| corrected build identity | revision `1d71e0ef5136af07388d40969d9a71e4867460ab`; all 28 files of the package's `native/` closure are byte-identical to that commit's files |
| actual runtime | Python 3.11.15, jsonschema 4.25.1 from the existing project environment; the wrapper's imports succeeded, so the local-wheel fallback was NOT used; no network; `PYTHONNOUSERSITE` set by the wrapper |
| production library inputs | `units.jsonl` sha256 `ee5bb7b0277f6f38e6f3e4fba9233c0a733f5404e6ec16be4d9539f6035e2680` and `expansions.json` sha256 `ea705702dc822b8e87d2e3bc2249447c29a9f2de7b74b1a7d0660552507a16f1` (the byte-original map; reported earlier to the examiner); both files unmodified (the script re-hashes them after the check; modification times remain 2026-12-09) |
| expansions | the examiner's 30 lists are ordered subsets of the production terms: the verifier found each approved term in order in the production list, and the recorded source positions equal the examiner's ledger; the stage map equals the policy |
| 157 units and provenance | every approved unit exists once in production with equal kind, source, authority and text hash; the evidence basis in `basis.json` equals the policy's for all 157; `content_and_basis` matches; the detached view equals the clean view built by `build_view` (no unapproved metadata, links, headings or rule fields); index order sorted |
| exclusions | the stage contains exactly `units.jsonl`, `expansions.json`, `basis.json`; no excluded or extra record is in the view; the production store and library were read only; no exclusion was restored or modified |
| frozen commitments | `reference`, `native_v1`, `projection_v1` (and its commitment verifier), `expansion_sha256`, `content_and_basis` and the file pins all match; the combined gate `verify_view` passed |
| what was not done | no paid inference, no network, no examination administration, no production change; the private package is not committed or attached; this scope is knowledge equivalence only, not authorization |

## Housekeeping
The earlier BLOCKED extraction (`~/TL48-private.vXT39MaE`) and this one remain on the operator Mac, outside the repository, owner-only. The previous BLOCKED receipt stays valid as history (`TL_INT_48_OPERATOR_VERIFICATION_RECEIPT.md`): its cause was the superseded 2-term policy, replaced by EXP-01.

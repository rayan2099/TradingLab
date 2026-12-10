# TL-ISSUE-003 acceptance report (offline, $0.00, no model call)

Status: IMPLEMENTED and TESTED offline. NOT independently validated. Not closed. No live-model claim.

| # | Criterion | Evidence |
|---|---|---|
| 1 | schema and prompt share vocabularies | `T01Vocabulary` (generated from `core/rule_roles.py`) |
| 2 | optional observations cannot block a valid ENTER | `T02OptionalObservations`; replay E02, E07 |
| 3 | failed requirements block | `T03T04Mandatory` |
| 4 | present disqualifiers block (NO_TRADE) | `T03T04Mandatory`, `T11Uncertainty` |
| 5 | unknown mandatory not treated as satisfied | `T05T06T07Bypass` |
| 6 | invalid vocabulary cannot bypass | `T05T06T07Bypass`, replay E04, E05, E06 stay blocked |
| 7 | unknown rule ids safe | `T08UnknownRules`; registry covers all 47 ids |
| 8 | citations validated | `T09Knowledge` |
| 9 | candidate zones cannot pass as V1 | `T10ZoneStages` |
| 10 | NO_TRADE / ABSTAIN consistent | `T11Uncertainty` (7 required cases) |
| 11 | TL-ISSUE-001 intact | knowledge_minimum_checks ALL PASS; knowledge_wiring_acceptance regression block true |
| 12 | TL-ISSUE-002 intact | perception_acceptance ALL PASS (T1-T10) |
| 13 | frozen V1 unchanged | `T12T13Preserved` (git diff vs 32bf1d0 of engine, trend, zone verifier, paper trader, ptdp, pilot artifacts, dataset: empty); legacy prompt byte-identical |
| 14 | no regression | core suite 385 OK (345 before, +40 new), runtime suite OK |

## Offline replay (`TL_ISSUE_003_OFFLINE_REPLAY_RESULTS.json`)
A1 reproduces the pilot validator exactly for all 20 cases (raw and gated). A2 runs the original unmodified outputs through the corrected validator; the only addition is a `contract_version` marker, no status, role or evidence touched.
- Before (pilot): raw ENTER 6, gated ENTER 1 (E03).
- A2 after: gated ENTER 2 = E02 and E07. E04, E05, E06 stay blocked for real vocabulary violations on DISQUALIFIERs (NOT_MET, NA, MET). Non-ENTER decisions unchanged.
- **Honest regression on E03:** the one pilot ENTER that passed (reference ENTER) now blocks under A2, because the model wrote zone.seller = MET, which is invalid for a DISQUALIFIER. The original outputs were written under the contradictory legacy contract, so this is a contract-translation artefact, not evidence about the model. It must not be hidden or fixed by auto-converting MET to ABSENT.
- B fixtures (labelled, not model performance): E02, E05, E06, E07 reach ENTER; E04 stays ABSTAIN. Every edit cites a payload fact (opposing_facts, HTF directions, zone broken_at, departed_at, htf_retested).
- C mutation battery on a passing fixture: 20 mutations, all as expected (observation INSUFFICIENT, NOT_OBSERVED, NA pass; missing or failed requirement, PRESENT or malformed disqualifier, role downgrade, unknown rule id, candidate zone, missing retest evidence, undelivered citation, blocking condition all stay blocked).

## Not demonstrated
Live-model behaviour under the new contract, the ten buyer-zone false positives (preserved, not claimed removed), citation semantic support, token budget of the v3 prompt at 31,000 across the pilot cases beyond the gate scripts.

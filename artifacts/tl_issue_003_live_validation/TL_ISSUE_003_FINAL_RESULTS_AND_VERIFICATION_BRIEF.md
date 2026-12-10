# TL-ISSUE-003 final live validation: results and independent verification brief

Authorization `TL-ISSUE-003-LIVE-VALIDATION-20261210-001` (consumed). Implementation commit `875727d` (adds the 1.10 reservation factor to owner-approved `d6cc069`). Model `deepseek-flash`, contract `v3_role_aware`, 20 frozen cases, no reference or prompt edits, no real trading. One execution, no reruns, no retries.

Scope: this validates output-contract compliance and decision consistency. It is not an examination of autonomous trading or investigation competence.

## Spend
- 23 calls (20 round 1, 3 round 2), cap was 40. Actual ledger spend (peak, no cache) **$0.26957** of the $0.60 ceiling. Cache-aware peak $0.2314, off-peak $0.1157.
- Every call was reserved at estimator x 1.10 before it was made. Largest billed/estimated ratio seen: 1.045, so no reservation breach, no halt (`halt_reason` null).
- Billed prompt tokens exceeded 31,000 on 17 of 23 calls (max 32,294) while the estimator stayed at or below 31,000 (max 30,989). The bound is an estimator bound; the provider tokenizer counts about 4.5% higher. Same property as the baseline.

## Frozen diagnostic metrics (TL_ISSUE_003_DIAGNOSTIC_SCORES.json)
| Metric | Target | Result | Status |
|---|---|---|---|
| M1 raw ENTER recall | >= 6/7 | 6/7 | met |
| M2 gated ENTER recall | >= 6/7 | 1/7 | FAILED |
| M3 invalid ENTER decisions | 0 | 0 | met |
| M4 invalid DISQUALIFIER vocabulary | 0 | 0 | met |
| M5 accepted mandatory-role downgrades | 0 | 0 (0 attempts) | met |
| M6 optional observation blocking ENTER | 0 | 0 by recorded override reason; 5 by the frozen sole-blocker test | see note |
| M7 ABSTAIN recall | >= 5/6 | gated 6/6, raw 1/6 | met only through the gate; see note |
| M8 valid citations when relevant | all | 44 citations; 5 ENTER cases blocked by mechanical citation checks | FAILED |
| M9 candidate vs qualified zone | correct | 4 non-ENTER cases still claim the V1 buyer zone without the host qualifying it (N01, N04, A02, A03) | FAILED |

Overall decision accuracy (90% is a proposed target only): gated 0.50, raw 0.55. Not reached.

Notes
- M6: the frozen sole-blocker test strips observations and citations together, so it counts citation-only blocks. All five override reasons are knowledge-entailment failures (`quote_not_in_unit`, `listed_without_quote`), none names an observation rule. The non-conflated reading is 0. Both are in the file.
- M7: gated ABSTAIN 6/6 is mostly the fail-safe, not the model. Raw ABSTAIN is 1/6 (A03). A01 and A05 became ABSTAIN because the model output was unparseable. A02, A04, A06 are NO_TRADE converted by the uncertainty-semantics gate. Report this as gate behaviour, not model competence.
- Parse failures: 6 of 20 raw responses were unusable. Four had duplicate JSON keys (N02, N05, N07, A01). Two were empty or an echo of `{"type":"json_object"}` (E07, A05). The gate turned them into ABSTAIN. This is a new failure mode versus the baseline and a model/format issue, not fixed here.
- Buyer-zone false positives: the ten historical cases are N01 to N06, A01, A02, A03, A05 (criterion `has_bz_ref = false AND model_bz_status = MET`, verified against the baseline audit, exactly ten). Under v3, 4 of the ten are still measurable false positives (N01, N04, A02, A03); N02, N05, A01, A05 cannot be assessed because their output did not parse; N03, N06 and the rest were not MET. Nothing is claimed fixed.

## Frozen TL-ISSUE-002 protocol (unchanged scorer, OFFLINE_FORENSIC_SCORE_AUDIT.json)
Raw: ENTER recall 85.71%, NO_TRADE recall 57.14%, ABSTAIN recall 16.67%, false entry rate 0%. Gated: ENTER recall 14.29%, NO_TRADE 42.86%, ABSTAIN 100%, false entry rate 0%. Rule-id citations 168/168 valid, knowledge unit ids 30/30 valid, 12/12 proposed levels exact, 8/9 candle ids valid.

## What the comparison with the baseline shows
- The role-aware contract removed the baseline's contract defects: zero invalid DISQUALIFIER vocabulary (baseline 30), zero downgrade acceptance, zero observation-driven blocks, raw ENTER recall held at 6/7 with 0 false entries.
- It did not recover gated ENTER recall. The gate now blocks on the mechanical knowledge citation check: the model quotes knowledge text that is not verbatim in the delivered unit (cvr:L170, L193, L161). This is a citation-behaviour problem, and semantic support has not been judged.
- Different from the baseline besides the contract: perception sections newly omitted in 15 of 20 cases (token audit), round-2 results truncated to about 900 characters in all 3 round-2 calls, per-call 31,000 estimator check, unseeded sampling (no seed, so a rerun may differ), 1.10 reservation factor.

## Limitations to carry
Perception displacement; round-2 tool results truncated (E01 913 of 5,904 chars, N04 821 of 2,806, A01 920 of 4,333), so tool-use competence is not measured; estimator vs provider tokenizer; unseeded sampling; raw vs gated decisions; semantic citation support exported but unreviewed (`citations.records`); small sample (20 cases, 7/7/6); one run.

## Independent verification package
All in `artifacts/tl_issue_003_live_validation/`: `TL_ISSUE_003_RAW_MODEL_RESPONSES.jsonl` (every request and response), `TL_ISSUE_003_TOOL_CALL_JOURNAL.jsonl`, `TL_ISSUE_003_LIVE_VALIDATION_RESULTS.json`, `budget_ledger.json`, `PREFLIGHT_VERIFICATION.json`, `OFFLINE_FORENSIC_SCORE_AUDIT.json`, `TL_ISSUE_003_DIAGNOSTIC_SCORES.json`.
Reproduce scoring offline:
```
python scripts/score_tl_issue_002_protocol_on_run.py --run-dir artifacts/tl_issue_003_live_validation --out-dir artifacts/tl_issue_003_live_validation
python scripts/score_tl_issue_003_live_validation.py --run-dir artifacts/tl_issue_003_live_validation --out artifacts/tl_issue_003_live_validation/TL_ISSUE_003_DIAGNOSTIC_SCORES.json
```
Verifier checks: (1) ledger shows 23 requests, $0.26957, authorization consumed; (2) no request exceeds 31,000 by the estimator; (3) re-score reproduces the table; (4) judge semantic support of the 44 citations; (5) inspect the six parse failures and the 5 citation blocks; (6) confirm `core/` is unchanged since `a0bfed6`.

Status words: IMPLEMENTED and TESTED (contract, 385 tests). INDEPENDENTLY VALIDATED: no. Model competence: UNVERIFIED. Live trading: disabled.

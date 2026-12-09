# TL-ISSUE-002 live pilot plan (PREPARED, NOT AUTHORIZED, NOT RUN)

Status: UNVERIFIED. Runs only after (1) DeepSeek independent verification of TL-ISSUE-002 and (2) the owner's explicit authorization. `scripts/perception_pilot.py --live` raises until then; only `--dry-run` (scripted transport, 0 USD) exists. No trading permission, real trade or retraining is involved.

## What it measures
Not whether the observations reached the request (already proven offline), but whether the model USES them and reads them correctly:
1. Use: share of the 20 decisions that cite candle ids, name sections, or issue market-tool requests (`scripts/perception_pilot_score.py`).
2. Truth of citations: candle ids that exist at the cutoff (a missing or future id is a false reference); numbers in a sentence that cites a candle matched against that candle's O/H/L/C.
3. Interpretation: each decision's structure and zone statements are compared with the D-116 label and the raw facts at the cutoff and graded by the independent verifier against the methodology (this script never judges an interpretation).
4. Requests: which ops the model asks for, how many extra rounds, and whether the answers were then used.
5. Comparison: the same 20 cutoffs scored against a no-perception run only if the owner adds budget; otherwise the baseline is the frozen-run decision already on file.

## Design (fixed before any output exists)
- 20 cases: seed 20261209, 3 cutoff fractions (0.3, 0.55, 0.8) over the 23 development symbols, 2025-12 to 2026-12 data only; no sealed, B003, 2022 or 2023 data.
- Real 5-minute frames from the vendor 5m rows; knowledge on; perception on; input bound 28,000; at most 1 extra request round per decision.
- Strict spend cap 0.25 USD including every call, retry and extra round, enforced by the reservation ledger (`max_budget_usd=0.25`, single-use authorization id). At the ledger's worst-case rates one call costs 0.00984 USD, so at most 25 calls fit: 20 decisions plus 5 spare calls. The ledger refuses a call that could exceed the cap; unfinished decisions are reported as unfinished, not retried past the cap. Actual rates may be lower (see the report); the cap is not relaxed.
- Output: transcript hashes and scores in a registry; model ID, exact configuration, actual billed usage and cost recorded; failures kept.

## Not claimed
Twenty decisions show usage and citation accuracy, not trading skill or independent competence.

## Redesign for the final remediation (20 analytic cases)
Cases come from `scripts/perception_pilot.py --dry-run` (seed 20261209): 16 cutoffs per symbol are labelled from engine facts, then 7 positive (a confirmed pattern candidate with an established 60m trend), 7 negative (no confirmed or pending pattern and no established 60m trend) and 6 ambiguous (a pending pattern, or daily and 60m disagreeing) are drawn. The truth for each case is stored before any model output exists.
Measures (`scripts/perception_pilot_score.py`, `score_against_truth`): structure state named vs engine; pattern claims supported vs unsupported vs missed; market-tool use; abstention on negative and ambiguous cases; unsupported directional conclusions on negative cases; plus the earlier candle-id and number checks. Interpretation against the methodology is judged by the independent verifier.
Spend controls before execution: hard cap USD 0.25 through the reservation ledger (refuses a call that could exceed it), worst case USD 0.00984 per call at 28,000 input and 1,200 output, so at most 25 calls (20 decisions plus 5 spare for extra rounds or retries), one retry per case, extra rounds limited, stop on the first breach. The live path raises NOT AUTHORIZED. It needs DeepSeek verification and the owner's explicit authorization; nothing has been called.

## Update 2026-12-09T19:40Z (owner thread directives)
- Bound applied: 31,000 for the perception path only; frozen V1 stays 9,000. Worst case per call USD 0.01074 (31,000 input at 0.30 plus 1,200 output at 1.20 per 1M); the USD 0.25 cap allows 23 calls (20 decisions plus 3 spare), so extra rounds and retries are limited to 3 in total, and the reservation ledger refuses any call that could exceed the cap. The cap stays valid.
- Reference answers: `registries/perception_pilot_reference_cases.json` holds the 20 engine-derived references. DeepSeek reviews them independently BEFORE any model answer exists; scoring uses the reviewed reference, not the engine alone.
- No paid run without the owner's explicit authorization.

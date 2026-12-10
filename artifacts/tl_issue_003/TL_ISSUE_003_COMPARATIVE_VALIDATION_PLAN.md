# TL-ISSUE-003 comparative live validation plan (PREPARED, NOT EXECUTED)

Engineering base: branch `tl-issue-003/role-aware-contract`, commit `a0bfed6` (DeepSeek engineering acceptance: PASS). Model competence under the new contract: UNVERIFIED. No spend, no live call, no key read happened in this preparation. Execution needs a new owner authorization.

## 1. Preflight findings the owner must see first
1. **Round 1 fits, by the host estimator.** All 20 requests are between 15,200 and 30,989 tokens (limit 31,000). The estimator is not the provider tokenizer: on the baseline the provider billed 1.02 to 1.08 times the estimate on large requests (mean 1.05), so real prompts are about 31,600 to 33,400 tokens. The baseline had the same property and the same 31,000 estimator bound.
2. **The v3 contract costs 1,868 tokens** (bare V1 prompt 8,438 to 10,306; the contract text alone is 2,150). Knowledge was not displaced: the delivered unit ids are identical to the baseline in all 20 cases. **Perception was displaced:** the packer fills the same 31,000, so in 15 of 20 cases at least one whole perception section (`lower.5m.candle_relations`, `lower.5m.mother_sequences`, `lower.15m.candle_relations`, `higher.60m.candidate_areas`) is now omitted that the baseline delivered. Omitted sections stay named in the always-present manifest and are fetchable by market tools (the baseline model never used a market tool). This is a confound, not a defect: it is the cost of the new contract inside an unchanged bound.
3. **No omitted section is needed to evaluate a mandatory condition.** The facts for zone.broken_high, pattern.fakey, method.stop, zone.downtrend and zone.seller come from the host payload (buyer zone fields, completed pattern, structural trend, opposing facts), which is always delivered in full. Whether the model would judge the pattern better with the omitted 5m sections is unknown.
4. **Round 2 has almost no room.** Round 1 uses 30,000 to 31,000 of the 31,000, so tool results fit only about 1,000 characters (dry run) or must be withheld. The baseline round 2 had no bound check (one request was 31,037 by estimator). I added a bound check to every call and made round 2 shrink or withhold tool results to fit. With the bound unchanged, the knowledge-tool and market-tool paths are therefore close to unusable in round 2, so this run cannot measure tool-use competence. Options for the owner, none taken by me: accept; reserve round-2 headroom out of perception (a larger deviation from the baseline); or raise the bound (not allowed by your instruction).
5. **Exact maximum reservation: $0.560395** (cap $0.60, headroom $0.039605), see section 6. The baseline estimate of $0.568 assumed 4,000 tokens of round-2 growth and is not reused.

## 2. Experiment definition
Baseline run `TL-ISSUE-002-LIVE-PILOT-20261210-001` (immutable, read only). Proposed run: same 20 cases, model `deepseek-flash`, cutoffs, market data (source file hashes verified per case), reference answers, V1 restrictions and frozen scoring protocol. Intended change: the `v3_role_aware` contract and its validator. Single sample per case: model sampling is not seeded, so a 20-case single run cannot separate the contract effect from sampling noise.

## 3. Every other difference (no prompt optimisation added)
| Item | Baseline | Proposed |
|---|---|---|
| Prompt contract | legacy single vocabulary | v3 role-aware (`build_ai_prompt(contract="role_aware")`) |
| Validator | legacy gate | role-aware gate, `require_role_aware=True`, host-verified absence, zone stage, citation and uncertainty gates |
| Perception sections delivered | see manifest | 15 of 20 cases lose 1 to 3 sections to the larger contract (section 1.2) |
| Knowledge units | 5 to 7 per case | identical ids |
| Per-call 31,000 check | round 1 only | every call; round 2 results shrunk or withheld |
| Citation delivered set | not applicable | units shown in round 1 plus units actually visible in round 2 |
| Authorization and ledger | consumed id | new owner id, fresh ledger, empty output directory required |
| Output files | `TL_ISSUE_002_*` | `TL_ISSUE_003_*` under `artifacts/tl_issue_003_live_validation/` |
| Wall-clock and pricing tier | 2026-12-10 earlier run | peak or off-peak may differ; reservation uses peak, no-cache rates |
| Sampling | unseeded | unseeded |
Unchanged: dataset, scoring protocol and reference answers (hashes in the metrics file), model id, endpoint, `thinking` disabled, JSON response format, 4,096 output, 2 rounds, 40 calls, knowledge budget 2,500, `MAX_TOOL_RESULT_JSON_CHARS` 12,000, the V1 frozen code.

## 4. Metrics (frozen before execution)
`TL_ISSUE_003_FROZEN_DIAGNOSTIC_METRICS.json` registers M1 to M9 and the reported-not-gated items. The frozen TL-ISSUE-002 protocol runs first and unchanged through `scripts/score_tl_issue_002_protocol_on_run.py` (a path-only wrapper; on the baseline it reproduces `OFFLINE_FORENSIC_SCORE_AUDIT.json` byte for byte). Overall accuracy 0.90 is a proposed target, not a replacement of the frozen acceptance protocol. Semantic citation support is exported for independent review and is not auto-scored. **The ten historical buyer-zone false positives (owner-confirmed, verified against the baseline forensic audit):** criterion `has_bz_ref = false AND model_bz_status = MET` yields exactly TL002-N01 to N06, A01, A02, A03, A05. All ten are preserved and none is claimed fixed. **Budget addendum (owner condition, 2026-12-10):** every call is reserved at estimator x 1.10 before it is made (baseline max billed/estimated ratio 1.079), the 31,000 bound is still checked on the raw estimator, billed prompt tokens above the reservation halt the run, and the ledger refuses any call whose projection exceeds $0.60. Worst-case total with every call at the reservation: $0.596777.

## 5. Offline verification done
Token audit and budget preflight (`scripts/tl_issue_003_preflight.py`), the live runner executed end to end against a stubbed responder (21 calls, all at most 31,000, authorization consumed, files written), ledger replay and 41st-call refusal, scorer run on the baseline (6/7, 1/7, 0.50 and 0.75, ABSTAIN 2/6, observation blockers E02 and E07), frozen-scorer parity, core suite 385 OK. Engineering code in `core/` is unchanged since `a0bfed6`.

## 6. Budget
Input bound 31,000, output 4,096, 2 rounds, 40 calls. Ledger simulation (real `BudgetReservationLedger`): round 1 at the exact estimates $0.276091, round 2 at the full 31,000 bound $0.284300, **total $0.560395**. If the provider bills 1.079 times the estimate on every call and every call emits 4,096 tokens, the actual worst case is $0.589134, still under $0.60. Expected spend if it behaves like the baseline: about $0.25 to $0.29, not a guarantee. The consumed pilot id is refused by the runner and by the ledger; the runner also refuses a non-empty output directory and any id not containing `TL-ISSUE-003`.

## 7. Execution (after a new owner authorization only)
```
cd ~/TradingLab-Training/wt_tl_issue_003
PYTHONDONTWRITEBYTECODE=1 ~/TradingLab-Training/.venv/bin/python scripts/run_tl_issue_003_live_validation.py --preflight
PYTHONDONTWRITEBYTECODE=1 ~/TradingLab-Training/.venv/bin/python scripts/run_tl_issue_003_live_validation.py --execute --auth-id <NEW-OWNER-ISSUED-TL-ISSUE-003-ID>
PYTHONDONTWRITEBYTECODE=1 ~/TradingLab-Training/.venv/bin/python scripts/score_tl_issue_002_protocol_on_run.py --run-dir artifacts/tl_issue_003_live_validation
PYTHONDONTWRITEBYTECODE=1 ~/TradingLab-Training/.venv/bin/python scripts/score_tl_issue_003_live_validation.py --run-dir artifacts/tl_issue_003_live_validation
```
Needs `DEEPSEEK_API_KEY` in the environment or `~/.tradinglab_secrets.env` (never printed).

## 8. Remaining limitations
Estimator versus provider tokenizer (about 5% under); perception displacement confound; round 2 effectively unusable; one unseeded sample per case; citation semantics unreviewed; the list of ten false positives is unlocated; `method.stop` role, 3% ceiling and the two owner restrictions are still open engineering readings; model-level validation proves nothing about live trading, which stays disabled.

## 9. Artifact hashes (sha256)
- `artifacts/tl_issue_003/TL_ISSUE_003_TOKEN_AUDIT.json`: `eb7a539b1baa8b5627be4e1cb4e03c19b8c5c15a1b56408f762a9e0cf6700d0f`
- `artifacts/tl_issue_003/TL_ISSUE_003_FROZEN_DIAGNOSTIC_METRICS.json`: `b7bf6c62007efc44f40fef2128a3ebb5b917d6d727082d5cae6f679c5a97d4e7`
- `artifacts/tl_issue_003/TL_ISSUE_003_BUDGET_PREFLIGHT.json`: `dd96e4ac12366869f5c8e724a1e0419231b27f99a32f6f731a646528414c27d6`
- `scripts/run_tl_issue_003_live_validation.py`: `fe1948250f722ad39e13dd605482e66bede778358dc4f6b2e355f6b32322fe95`
- `scripts/score_tl_issue_003_live_validation.py`: `bf2b0dd6479c53aa7fe5f8d5c570b80f71eb355a417e30c77bd9cac1826b5ee9`
- `scripts/score_tl_issue_002_protocol_on_run.py`: `cdd7d944ac198d00cc815826e9ae1f74fa83595d68692777b8746985ab2d27bb`
- `scripts/tl_issue_003_preflight.py`: `2432615e3d66ed84b9c9eb3c356d7722e9eb4e0ff6473f1199b9f639dbcfe84f`
Frozen inputs (dataset, scoring protocol, reference answers, registry, baseline files) are hashed inside the metrics file.

# ATIE-001 repository state record (2026-12-10, before implementation)

Recorded so nothing is overwritten or hidden. Source: `git worktree list`, `git branch -vv`.

| Branch | HEAD | Where | Note |
|---|---|---|---|
| `tl-issue-002/perception-wiring` | `342203c` | main checkout `research-code` | untracked `scripts/p0_and_8cases_inspect.py` left alone |
| `tl-issue-003/role-aware-contract` | `5e64233` | worktree `wt_tl_issue_003` | TL-ISSUE-003 engineering plus the authorized live validation (local, not pushed) |
| `atie-001/autonomous-examination` | cut from `5e64233` | worktree `wt_tl_issue_003` | this work (local, not pushed) |
| `tl-issue-002/dataset-correction` | `32bf1d0` | .gemini worktree | untouched |
| `exp/delta-03-perception` | `a8662c3` | .gemini worktree | untouched |
| `tradinglab/v1-integration` | `a8662c3` | branch only | V1 frozen, untouched |
| `tl-issue-001/knowledge-wiring` | `4a0f1c1` | branch only | untouched |
| `tradinglab/v1-step2` | `0d3a286` | branch only | untouched |
| `chatgpt/model-training` | `47a4136` | `origin/chatgpt/model-training` | untouched |

Open pull requests: not queried (no authenticated `gh` network call was made). Nothing was pushed.

## TL-ISSUE-003 status (stated plainly)
Engineering remediation SUCCEEDED (role-aware contract, 385 core tests, zero invalid DISQUALIFIER vocabulary, zero role-downgrade acceptance, zero observation-driven blocks). The live acceptance examination FAILED: gated ENTER recall 1/7 (needs 6/7), citation mechanical checks blocked five ENTERs, buyer-zone false positives not fixed, six of twenty raw replies unusable. TL-ISSUE-003 is NOT declared passed. Evidence: `artifacts/tl_issue_003_live_validation/` (commits `3f8397b`, `5e64233`). Spend $0.26957 of $0.60 under authorization `TL-ISSUE-003-LIVE-VALIDATION-20261210-001` (consumed).

## What ATIE-001 does not touch
Frozen V1, benchmarks B001-B003, `eval_set_v1`, the TL-ISSUE-002/003 run artifacts, `core/` (unchanged since `a0bfed6`), `runtime/` (unchanged), `ptdp_protocols.json` (unchanged: ATIE-001 is a proposal, not registered).

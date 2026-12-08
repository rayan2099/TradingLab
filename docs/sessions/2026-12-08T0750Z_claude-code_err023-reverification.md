---
type: agent-session
status: TESTED
---
# Session — 2026-12-08T07:50Z / Claude Code / ERR-023 re-verification

- Branch / starting commit: `tradinglab/v1-integration` at `307c6cb` (ERR-023 work was already committed when this session started).
- Ending implementation commit: none; this note is documentation only.
- Objective and scope: independently re-check `307c6cb` against code and frozen evidence. No inference, no examination, no new rules, `$0.00` spend.
- Dataset partition / leakage checks: read only the three alt-gate dev packets and submissions already disclosed to the engineering role. No B003 or holdout access.

## Completed work
- TESTED: all suites re-run. `core` 62 OK (1 skip: nested macOS sandbox, unrelated), `practice` 40 OK, `research/remediation` 5 OK, `runtime` OK (4 skips), `terminal` 54 OK outside the sandbox (3 errors inside it: local port binding).
- TESTED: `scripts/reassess_alt_gate_offline.py` re-run with its output redirected to a temp folder. Results equal [the report](../ERR023_INVESTIGATION_REPORT.md) section 4: (A) ALT-DEV-1 gated to NO_TRADE by `completeness`, DEV-2 and DEV-3 pass; (B) all three invalid for lacking `contract_version`; (C) all three pass.
- TESTED: SHA-256 prefixes of the three frozen decision files match `8edcdbcc…`, `44144664…`, `c95df4c4…`. The sealed folder listing is unchanged.
- VERIFIED in code: the v2 branch of `validate_ai_entailment` empties `mrules` only after the pattern gate has read it, and no gate after `completeness` reads `met_rule_ids`, `bad_mrule` or `has_unmet_mrule`. No other gate is bypassed.
- VERIFIED in evidence: the frozen ALT-DEV-1 `output_contract` offers `MET|NOT_MET|INSUFFICIENT|NA` with no polarity. Registry `zone.downtrend` condition is "قمم وقيعان أدنى" with qualification "قد تظهر فرصة مضاربية عند تحقق الإيجابية أو انتفاء السلبية". The model's own `basis` strings show opposite uses of `NOT_MET` for `zone.downtrend`: ALT-DEV-1 "No blocking daily or 60m downtrend… (both up)" against ALT-DEV-2 "اليومي و60 دقيقة هابطان…". ALT-DEV-3 uses `zone.prior_high: MET` to mean the obstruction is present.

## Addition to the open methodology point (question 7)
The ALT-DEV-1 daily "bearish engulfing" on 04-17 is engulfing only under an inclusive body definition: 04-16 `o 105.2 c 106.5`, 04-17 `o 106.5 c 104.8`. The 04-17 open equals, and does not exceed, the prior close. This is recorded for the owner; no ruling is made here.

## Unresolved issues and next executable action
Unchanged from the report: the owner answers questions 6 and 7 in [OWNER_ADJUDICATION_ARABIC.md](../OWNER_ADJUDICATION_ARABIC.md). `scripts/reassess_alt_gate_offline.py` hard-codes a home path; fix it before any push.

## Closeout
No secrets, market data, chart renders or sealed artifacts committed. No push. `scripts/p0_and_8cases_inspect.py` left untracked on purpose.

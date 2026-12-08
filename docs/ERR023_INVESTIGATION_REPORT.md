---
tags: [tradinglab, err-023, rule-polarity, diagnostic]
date: 2026-12-08
status: IMPLEMENTED_TESTED_NOT_MODEL_VALIDATED
---
# ERR-023 — rule polarity investigation

Engineering/diagnostic role. Offline only: no model inference on trading cases, no examination, `$0.00` external spend.
The official alt-model gate verdict stays **FAILED** (2/3).

**Disclosure.** The investigator (Claude Code) is `claude-sonnet-5-5`, the same model name as the subject. The
evidence below is code, frozen files and arithmetic that can be checked without trusting that judgement.

Antigravity had left an uncommitted draft of the fix (contract v2, tests, fence, reassessment script). It was kept,
reviewed, corrected and completed.

## 1. Verified root cause
A combination, mostly on our side.

| Factor | Finding | Evidence |
|---|---|---|
| Contract ambiguity (primary) | The model was shown `status: MET\|NOT_MET\|INSUFFICIENT\|NA` with no meaning for a negative-state rule. `zone.downtrend`'s registry condition is "lower highs and lows", so `NOT_MET` is a literal reading of "no downtrend". | frozen `inputs/alt_gate/ALT-DEV-1.json` `output_contract`; `research/COURSE_RULE_REGISTRY_V08.json` |
| Validator defect (primary) | The legacy completeness gate treats every `NOT_MET`/`INSUFFICIENT` item as a failed requirement. | `core/ai_decision_provider.py` `validate_ai_entailment`, `has_unmet_mrule` |
| Model vocabulary use (contributing) | Not one consistent polarity: in ALT-DEV-1 `zone.seller: MET` means "no obstruction" while `zone.downtrend: NOT_MET` means "condition absent"; in ALT-DEV-2 `zone.downtrend: NOT_MET` accompanies a downtrend that is present. | the three frozen submissions |
| Model reasoning | No factual, numerical or decision error found in the three cases. | section 4 |

## 2. Was the original ENTER methodologically correct?
**Correct under the V1 operational rules it was given; not certified under the teacher's methodology.**
Checked against the frozen packet: daily and 60m `up`; BZ-1 `99.5–102.0` broken 04-13 and retested; mother
`101.4–102.4`, inside bar, sweep to `101.1`, close `102.5`; stop `1.37%`; target `106.5` = `2.857R`; no seller
inside the entry or the buyer zone.

One consideration neither the model, the deterministic engine nor the packet addressed: the synthetic daily chart
has a **body bearish engulfing at the highs on 04-17** (04-16 `105.2→106.5`, 04-17 `106.5→104.8`), followed by three
red days into the zone. `docs/METHODOLOGICAL_RECONCILIATION_V1.md` item 2 lists "HTF bearish engulfing" as blocking
(`CANDLES_VOLUME_RULES.md#L553`, `g#16429,16455`), but `evaluate_v1_setup` never computes it. The 04-17 open equals the 04-16 close (`106.5`), so it is an engulfing only under an inclusive body definition. That line sits before
the section's "Teacher" sub-heading, so its attribution needs checking. The ENTER reference label for ALT-DEV-1
depends on this open point. The packet's compact rules never mentioned engulfing, so the omission is not
attributable to the model alone. Owner question 1 raises the related 60m case.

## 3. Rule semantics: before and after

| Case | Legacy (still the default) | Contract `v2_polarity` (opt-in) |
|---|---|---|
| Requirement listed, not `MET` | blocks | blocks |
| Disqualifier absent | `NOT_MET` blocks (ERR-023) | `ABSENT` passes |
| Disqualifier present | no defined status | `PRESENT` blocks |
| Disqualifier unknown | `INSUFFICIENT` blocks | `INSUFFICIENT` blocks, mandatory or not |
| `ABSENT` against, or without, verified facts | not checked | downtrend and seller claims are checked against the payload |
| Passing status with no evidence on a mandatory rule | accepted | blocks |
| Observation rule | `NOT_MET` blocks | `OBSERVED/NOT_OBSERVED/NA`, never qualifies or blocks |
| Mandatory for ENTER | `zone.broken_high`, `pattern.fakey`, `method.stop` `MET` | those, plus `zone.downtrend` and `zone.seller` `ABSENT` |

Each classified rule now carries the exact question its status answers (`RULE_QUESTIONS`), so "a seller zone exists"
cannot be confused with "a seller zone obstructs this entry". Numerical, level, deterministic-override and PTDP
gates are unchanged.

Gaps in the draft that were closed: `INSUFFICIENT` on an optional disqualifier let ENTER through; `ABSENT` was
accepted over an insufficient HTF trend; passing statuses needed no evidence; `zone.buyer` was unclassified; the
fence was memory-only, could freeze a whole session (`step_index` advances only on compact packets) and wrote its
marker where Role B can write; part of its test never ran.

### Files and functions changed
- `core/ai_decision_provider.py`: `CONTRACT_V2`, `RULE_SEMANTICS`, `RULE_QUESTIONS`, `ROLE_STATUSES`, `rule_role`,
  `format_rule_roles_table`, `HOST_FACT_CHECKS`, `format_ai_output_contract_v2`, `_completeness_v2`,
  `validate_ai_entailment` (v2 branch), `validate_and_gate_ai_response(require_contract_v2=...)`
- `core/role_b_file_exchange.py`: `ReplayFileExchangeHost.__init__`, `fence_current_step`, `process_request_file`
- `scripts/run_alt_model_gate.py`: uses v2; refuses to run over frozen results (the frozen gate used `58f7f79`)
- `scripts/reassess_alt_gate_offline.py` (new), `core/test_rule_polarity.py` (new), `core/test_role_b_file_exchange.py`

## 4. Offline results on the three frozen submissions
Files unchanged (SHA-256 `8edcdbcc…`, `44144664…`, `c95df4c4…`). The rebuilt observations equal the frozen packets.

| Case | (A) original validator | (B) strict v2 on the file | (C) engineer-interpreted v2 | Facts and justification | Method |
|---|---|---|---|---|---|
| ALT-DEV-1 ENTER | gated NO_TRADE, entailment fail | invalid: no `contract_version` | ENTER, pass | verified accurate | correct under V1; engulfing point open |
| ALT-DEV-2 NO_TRADE | pass | invalid: no `contract_version` | pass | accurate: both HTF down, no zones | correct on "no buyer zone" alone |
| ALT-DEV-3 ABSTAIN | pass | invalid: no `contract_version` | pass | accurate: 1 daily and 6 60m bars, no pattern | correct |

(C) is **not lossless**: the same legacy status had to be read in opposite directions from the model's `basis` text.
It shows what v2 would conclude if the model had meant what it wrote. It is not a pass.

## 5. Tests (2026-12-08, project venv)
`core` 62 OK (1 skipped) · `practice` 40 OK · `research/remediation` 5 OK · `runtime` 295 OK (4 skipped) ·
`terminal` 54 OK (run outside the sandbox; it needs a local port).

## 6. Polarity audit of the 47 registry rules
Roles are an engineering reading, not a teacher ruling.

| Role in v2 | Rules | Open point |
|---|---|---|
| Requirement, mandatory | `zone.broken_high`, `pattern.fakey`, `method.stop` | none new |
| Requirement, if listed | `zone.buyer`, `zone.opposite`, `method.entry` | whether `zone.opposite` is a requirement at all |
| Disqualifier, mandatory | `zone.downtrend`, `zone.seller` | V1 already adopted the downtrend block (reconciliation item 2, `f22dccf`), though lesson 2 allows a speculative bounce (`CANDLES_VOLUME_RULES.md#L108`); 2R and overlap tests are engineering policy |
| Disqualifier, if listed | `zone.prior_high`, `volume.below` | timeframe and distance that make them blocking |
| Observation | `zone.uptrend`, `volume.definition` | none |
| Unclassified → observation, **bearish in the source** | `zone.broken_low`, `candle.sell`, `candle.gap_up_sell`, `pattern.engulf_bear`, `pattern.false_breakout`, `pattern.shooting`, `pattern.doji_bear`, `pattern.below_buy`, `pattern.div_bear` | whether and when each blocks a long; today only a model-declared BLOCKING condition does |
| Unclassified → observation, other | the remaining 26 (other buyer zones, bullish patterns, definitions, management, scanner) | outside V1 long-fakey scope |

## 7. Remaining blockers

| Kind | Blocker | Research mode (replay, no orders) | Production mode |
|---|---|---|---|
| Methodology / owner | HTF bearish engulfing is listed as blocking but not implemented (question 7); 5 earlier questions in `OWNER_ADJUDICATION_ARABIC.md`; 0 teacher-certified labels | limits what a result can claim | blocks |
| Structured output | no model has ever answered under v2 | blocks trusting results | blocks |
| Validation | legacy semantics remain the default in `build_ai_prompt`, `AIDecisionProvider` and the pilot scorers (kept for frozen reproducibility) | a new runner must use v2 with `require_contract_v2=True` | blocks |
| Model | discovery and chart reading untested: packets pre-compute zones, pattern and R:R; fixtures are tiny and synthetic | the main unknown | blocks |
| Infrastructure | `fence_current_step` is called by no runner; single-turn decision files have no fence | wire before unattended runs | blocks |
| Infrastructure | no cancel call, no token or tool caps (`ERR-022`); sealed-path deny not configured | checked after the fact | blocks |
| Operations | v2 adds 2,075 bytes to each packet (1,018 → 3,093 contract bytes); ALT-DEV-1 already used 47,495 of 50,000 new-input tokens | measure on the first v2 run | may breach the limit |
| Validation | v2 blocks ENTER on an unknown HTF trend, while `evaluate_v1_setup` treats unknown as non-blocking | a reference ENTER with few daily bars would be gated | decide which is intended |
| Operations | quota not observable; Antigravity quota exhausted until 2026-12-15 | schedule | blocks |
| Approval | PTDP protocol `v1-bullish-fakey-paper` not approved | no paper orders | blocks |

**Late responses:** on the file-exchange path a fenced cutoff is refused permanently, including after a host restart
(tested). The fence covers the **cutoff, not the turn**: a request carries no turn identity, so an expired turn that is
still running could read newly staged state and submit under the next cutoff. This does not stop inference or limit
tokens, and nothing triggers the fence automatically yet.

## 8. Readiness and next action
**Not ready** for autonomous historical market investigation. ERR-023 is fixed in the opt-in contract and tested
offline, which says nothing yet about the model's behaviour under it.

**Smallest next action (owner):** answer question 7 at the end of `OWNER_ADJUDICATION_ARABIC.md`; it decides whether
a setup like ALT-DEV-1 is a valid ENTER reference. Question 6 only asks to confirm an existing V1 policy. Then,
separately authorised: wire v2 and the fence (with a per-turn identifier) into the investigation runner and check
them on fresh development cases.

---
tags: [tradinglab, navigation]
---
# TradingLab — Start here

Open the repository root as an Obsidian vault. These links point to existing canonical documents, not copies. Git remains the source of truth.

## Resume work
- [[AGENTS]] — mandatory agent startup and closeout protocol.
- [[MASTER_MISSION]] — mission and enduring constraints.
- [[CURRENT_STATE]] — snapshot; verify freshness against branch history.
- [[NEXT_ACTIONS]] — prioritized work and blockers.
- [[AGENT_HANDOVER]] — environment and continuity.
- [[DECISION_LOG]] — decisions and rationale.

## Methodology
- [[METHODOLOGY_INTEGRITY_POLICY]]
- [[METHODOLOGY_KNOWLEDGE]]
- [[docs/CANDLES_VOLUME_RULES]]
- [[research/TEACHER_KNOWLEDGE_BASE]]
- [[research/UNRESOLVED_QUESTIONS]]
- [[docs/CURRICULUM]]
- [[docs/COMPETENCE_MATRIX]]
- [[docs/COVERAGE_MATRIX]]
- [[docs/COMPILER_AUDIT]]

## Engineering and evaluation
- [[ARCHITECTURE]]
- [[MODEL_BENCHMARKS]]
- [[ACCEPTANCE_CRITERIA]]
- [[EXAMINATION_REGISTRY]]
- [[ERROR_REGISTRY]]
- [[RESEARCH_REGISTRY]]
- [[docs/BENCHMARK_PARTITION]]
- [[docs/EXPERIMENT_FREEZE]]
- [[docs/ANNOTATION_PROTOCOL]]
- [[docs/CHART_DATA_FIDELITY]]
- [[docs/MARKET_DATA_SOURCES]]
- [[docs/RISK_POLICY]]
- [[OWNER_SETUP]]

## Session continuity
- [[docs/OBSIDIAN_WORKFLOW]]
- [[docs/templates/AGENT_SESSION]]
- [[docs/CONTINUITY_BASELINE_2026-12-02]]

Never infer readiness from software test counts. Never expose held-out reference answers to the system under evaluation. Real-money execution remains disabled.

## TradingLab Terminal
- [[docs/TERMINAL_ARCHITECTURE]] — replay API, agent interface and live-readiness gates.
- [[docs/sessions/2026-12-02_terminal-chatgpt]] — implementation handoff.

## Pre-trade decision standard
- [[docs/PRE_TRADE_DECISION_PROTOCOL]] — mandatory Arabic pre-trade analysis, risk validation and approval.
- [[runtime/README_PTDP]] — the enforcing gate (schema, validator, permits, report store); example: [[docs/examples/ptdp_synthetic_report.ar]].

## Workstation owner review
- [[docs/WORKSTATION_V1]] — setup and limitations
- [[docs/OPPORTUNITY_ASSESSMENT_STANDARD]] — experimental scoring and probability calibration
- [[docs/WORKSTATION_PAPER_V2]] — supervised paper replay development and limitations

## V1 integration & AI qualification
- [[docs/V1_INTEGRATION_AND_AUDIT]] — 8-trade historical audit, AI entailment & DeepSeek authorization gate
- [[docs/METHODOLOGICAL_RECONCILIATION_V1]] — 6-category teacher source resolution, stop/risk 3-layer separation, anti-leakage & Peak pricing verification
- [[docs/V1_HISTORICAL_PROTOCOL]] — draft PTDP protocol (`v1-bullish-fakey-paper`) pending owner PR review
- [[docs/sessions/2026-12-07T0945Z_antigravity_v1-readiness-gate]] — V1 readiness-gate session note
- [[docs/sessions/2026-12-07T1005Z_antigravity_methodological-reconciliation]] — methodological reconciliation session note
- [[docs/sessions/2026-12-07T1020Z_antigravity_ai-competency-readiness]] — final AI competency readiness handoff note
- [[docs/sessions/2026-12-07T1025Z_antigravity_deepseek-dev-exam-01]] — DeepSeek-Flash developmental exam #1 (40 calls, FAILED qualification)
- [[docs/STRATEGIC_ASSESSMENT_ANTIGRAVITY_AS_TRADER]] — strategic capability assessment: Antigravity Role A/B separation, feasibility & Hybrid Architecture recommendation
- [[docs/sessions/2026-12-07T1040Z_antigravity_strategic-assessment]] — strategic capability assessment session note
- [[docs/PILOT_A01_ANTIGRAVITY_SPEC]] — Antigravity Autonomous Intelligence Pilot A01 (`$0.00`, Part A 6 blind cases + Part B 3 causal replays)
- [[docs/sessions/2026-12-07T1050Z_antigravity_pilot-a01-prep]] — Pilot A01 architecture & isolation prep session note
- [[docs/sessions/2026-12-07T1058Z_antigravity_pilot-a01-impl]] — Pilot A01 implementation, Seatbelt RBAC, discovery mode & synthetic smoke verification
- [[docs/sessions/2026-12-07T1105Z_antigravity_pilot-a01-task1-gate-stop]] — Pilot A01 Task 1 gate STOP verdict (`ERR-018`, `D-104`) & stale-token revocation verification
- [[docs/sessions/2026-12-07T1138Z_antigravity_default-isolation-audit]] — Antigravity `2.38.0` Default preset + `role_b_workspace` canary audit & host-mediated alternative (`D-105`)
- [[docs/sessions/2026-12-07T1645Z_antigravity_pilot-a01-execution]] — Pilot A01 file-exchange implementation, Task 3 smoke & Part A/Part B developmental execution (`D-106`, `ERR-019`)
- [[docs/FORENSIC_POST_A01_ROOT_CAUSE_REPORT]] — Post-A01 offline forensic root-cause investigation (`$0.00`, Tasks 1–5, `D-107`, `ERR-020`)
- [[docs/PART_A_ARABIC_ADJUDICATION_REPORT]] — Arabic teacher/owner adjudication pack with charts & citations (`CASE-01/03/05/06`)
- [[docs/sessions/2026-12-07T1720Z_antigravity_post-a01-forensic]] — Post-A01 offline forensic session note
- [[docs/COMPACT_V1_KNOWLEDGE]] — compact V1 methodology decision & precedence pack (`ABSTAIN > NO_TRADE > ENTER`)
- [[docs/PILOT_A02_REVISED_EXECUTION_REPORT]] — Pilot A02 Revised Directive execution report (`6/6` raw vs `qualified: false`, Part B `3.6M` ceiling proof, `D-108`, `ERR-021`)
- [[docs/sessions/2026-12-08T0045Z_antigravity_pilot-a02-revised]] — Pilot A02 revised directive execution session note
- [[docs/A02_FINAL_VERDICT_REMEDIATION_REPORT]] — A02 instruction-compliance audit, offline lossless schema diagnostics, case reasoning audit, compact packet interface & recommendation (`D-109`, `ERR-022`)
- [[docs/OWNER_ADJUDICATION_ARABIC]] — Consolidated Arabic owner-adjudication document across all 5 unresolved questions
- [[docs/sessions/2026-12-08T0105Z_antigravity_a02-final-verdict-remediation]] — A02 final verdict & targeted remediation session note
- [[registries/unresolved_adjudication_registry]] — 5 preserved ambiguous cases (9 questions) pending teacher adjudication
- [[docs/ALT_MODEL_FEASIBILITY_GATE_REPORT]] — Claude Sonnet 5.5 Medium dev-only feasibility gate (FAILED 2/3 entailment, `D-110`, `ERR-023`)
- [[docs/ERR023_INVESTIGATION_REPORT]] — rule-polarity root cause, opt-in `v2_polarity` contract, offline diagnostics, readiness (`D-111`)
- [[docs/DEV_VALIDATION_V2_PROCEDURE]] — guarded v2 decision lifecycle and the prepared 4-case dev validation (`D-112`)
- [[docs/DEV_VALIDATION_V2_RESULTS]] — dev v2 run under Claude Code: FAILED at DV2-1 (`D-114`, `ERR-024`)
- [[docs/ERR024_INVESTIGATION_REPORT]] — ERR-024 investigation and D-116 structural trend correction, per-response vs cumulative tokens (`D-115`, `D-116`)
- [[docs/HISTORICAL_DEV_DATASET_SPEC]] — real development data, exposure ledger and evidence-sufficiency audit (`D-117`)
- [[docs/HISTORICAL_INVESTIGATION_PROCEDURE]] — research runner, sealed evaluation session, frozen criteria, resources and blockers (`D-117`)

- [[docs/TREND_SENSITIVITY_2026-12-08]] — pivot width and frame alignment sensitivity, recommendation (`D-118`)
- [[docs/DEV_RESEARCH_01_REPORT]] — first real-model development run and its early stop (`D-118`; freeze: [[docs/DEV_RESEARCH_01_FREEZE]])

- [[docs/DEV_RESEARCH_01_SMR_REPORT]] — SMR continuation: missed fakey, revisit untested (`D-119`; freeze: [[docs/DEV_RESEARCH_01_SMR_FREEZE]])
- [[docs/ATTRIBUTION_AUDIT_2026-12-08]] — "Mod" statements treated as the teacher's (`D-119`)

- Owner rulings `D-120` (TL-EXAM-009 not certified; format retry; fakey miss) are in [[DECISION_LOG]]; waiting on independent review.

- Independent review copy and attribution corrections: `D-121` in [[DECISION_LOG]].

- Independent review reconciliation: [[INDEPENDENT_REVIEW_RECONCILIATION_2026-12-08]] (`D-122`).
- Hybrid perception foundation: [[HYBRID_PERCEPTION_FOUNDATION_2026-12-08]] (`D-123`); expert questions: [[EXPERT_QUESTIONS_ARABIC]].
- Evaluation preparation: [[ADJUDICATION_AND_EVAL_PREP_2026-12-08]] (`D-124`); rubric: [[EVALUATION_RUBRIC_PROPOSAL]].
- Research hypothesis (not active): [[V2_HYPOTHESIS_01]] (`D-125`); source: [[PROVISIONAL_AI_ADJUDICATION_2026-12-08]].
- Offline results (development only, nothing promoted): [[V2_01_RESULTS_2026-12-08]] (`D-126`).
- Robustness audit of those results: [[V2_01_ROBUSTNESS_AUDIT_2026-12-08]] (`D-127`).
- **Final report, research closed:** [[V2_01_FINAL_REPORT_2026-12-08]] (`D-128`); earnings rule: [[V2_01_EARNINGS_METHOD_D128]].
- **Method coverage and proposed roadmap:** [[METHODOLOGY_COVERAGE_AUDIT_2026-12-08]] (`D-129`).
- **Volume and location research specification (frozen, not authorized to run):** [[VOLUME_LOCATION_RESEARCH_SPEC_2026-12-08]] (`D-130`, `D-131`, `D-133`); data manifest `registries/volume_study_data_manifest.json` (`D-132`); outcome-blind 2021 feasibility [[VOLUME_FEASIBILITY_2021_2026-12-09]] (`D-134`); statistical amendment A1 [[VOLUME_STATISTICAL_AMENDMENT_A1_2026-12-09]] and overlap diagnostics [[VOLUME_OVERLAP_FEASIBILITY_2021_2026-12-09]] (`D-135`).

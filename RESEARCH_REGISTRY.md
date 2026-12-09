# RESEARCH_REGISTRY.md — TradingLab

> Index of research artifacts (committed) and private resources (hashed references only).
> Do not duplicate contents that live in their source files; this is the map.

## Committed artifacts

| Path | What it is |
|---|---|
| `research/README.md` | extraction layer overview |
| `research/RESEARCH_PROGRESS.json` | authoritative extraction checkpoint (status `in_progress`) |
| `research/MESSAGE_REVIEW_INDEX.jsonl` | what was actually reviewed |
| `research/CHART_CASES_DATASET.jsonl` | text-derived vs visually-reviewed cases |
| `research/FAILURE_CASES.jsonl` | failure cases |
| `research/TRADING_RULES_MASTER.json` | codable rules + provenance |
| `research/TEACHER_KNOWLEDGE_BASE.md` | teacher knowledge |
| `research/MOD_KNOWLEDGE_BASE.md` | mod knowledge |
| `research/UNRESOLVED_QUESTIONS.md` | access/calibration gaps |
| `research/RULE_CONFLICTS.md` | detected conflicts |
| `research/V05_RESEARCH_ACCEPTANCE.md`, `V10_KNOWLEDGE_ASSIMILATION.md` | acceptance notes |
| `research/FINAL_RESEARCH_REPORT.md` | research report (in progress) |
| `research/SEMANTIC_TEST_CASES_V08.json` | semantic test cases |
| `research/PATTERN_LIBRARY.json` | pattern library |
| `docs/CANDLES_VOLUME_RULES.md` | baseline candles & volume rules (msg-level provenance) |
| `runtime/COURSE_RULE_REGISTRY_V08.json` | 47-rule normalized registry (byte-identical to `research/` copy) |
| `runtime/registry.py` (+ `runtime/test_registry.py`) | machine-readable examination/error registry (append-only, sha256-chained, future-data separation) |
| `runtime/paper.py` (+ `runtime/test_paper.py`) | deterministic paper-execution simulator (fills, fees, slippage, sizing, 5% latched halt) |
| `runtime/evidence_v52.py` (+ `runtime/test_evidence.py`) | evidence-grounded rule retrieval (legacy fixed-map path preserved) |
| `runtime/examine.py` (+ `runtime/test_examine.py`) | on-case examination runner (evaluate → optional model → entailment → registry record) |
| `runtime/walkforward.py` (+ `runtime/test_walkforward.py`) | deterministic walk-forward paper-trading experiment (system-hypothesis entry model, `paper.Account` fills) |
| `runtime/glossary.py` (+ `runtime/test_glossary.py`) | organized teacher terminology (Arabic → English → rule id → lesson → definition), 59 entries |
| `OWNER_SETUP.md` | consolidated owner setup spec: exact inputs that unblock live reasoning, data, labels, platform |
| `registries/` | `examinations.jsonl` / `outcomes.jsonl` / `errors.jsonl` (created on first use) + `registries/README.md` |
| `runtime/DATA_MANIFEST.json` | hashed inventory of private resources |
| `runtime/fixtures/v51_traces.json` | 6 recorded V5.1 model replies (no bars/pivots) |
| `research/tools/*.py` | V05–V13 research scripts (historical; superseded by `runtime/`) |

## Private resources (NOT committed — referenced by hash in `runtime/DATA_MANIFEST.json`)

| Resource | Size / count | Location |
|---|---|---|
| X (Twitter) corpus | 7,998 tweets · 9,795 images (9,699 distinct) | owner `~/Downloads` / `~/TradingLab_Data` |
| Telegram export | 26,398 records · 14,940 photos | owner machine |
| `research.sqlite` | 26,398 msgs · 14,940 imgs | `~/Downloads/TradingLab_v03/research.sqlite` |
| Holdout exam images | B001=20 · B002=20 · B003=60 · 337 held-out msg ids | owner machine |
| Alpaca V5 datasets | AAPL/MSFT/NVDA × 1,446 5-min IEX bars (19 sessions) | `~/TradingLab_Data/experiments` |
| Handover | `TradingLab_Agent_Handover.md` (51,207 B) + `TradingLab_Handover_Evidence.zip` | owner machine |

## Rules for handling private data

- Never commit market data, terminal logs, Telegram/X material, transcripts, or secrets.
- Reference private inputs by sha256 in `DATA_MANIFEST.json`, not by inline content.
- Holdout isolation is enforced by `runtime/holdout_guard.py` (B003 reserve + salted id hashes).

## 2026-12-08 (`D-118`)
- `docs/TREND_SENSITIVITY_2026-12-08.md`, `scripts/trend_sensitivity.py` — trend policy sensitivity on development data.
- `docs/DEV_RESEARCH_01_REPORT.md` — first real-model development run.
- Private: independent review packet, 16 cases, sha256 `d9ff220d57657ab2c0a12da2d8b6c66841a6d91ce873a146add7c1eb893861f5` (owner machine).

## 2026-12-08 (`D-119`)
- `docs/DEV_RESEARCH_01_SMR_REPORT.md`, `scripts/run_dev_research_01_smr.py` — SMR continuation.
- `docs/ATTRIBUTION_AUDIT_2026-12-08.md` — who actually wrote the cited group statements.

## Optional hypotheses (not rules, not certification requirements)
- **H-REPEAT-VISITS** (`D-120`): "a support visited many times becomes fragile". Source: group member "Mod" (`g#17014`), a community interpretation. Untested; testing it needs its own authorization.

- `registries/adjudication_corrections.json` — corrections to exam adjudication records (`D-121`).
- Private: independent review copy, 11 cases, sha256 `a6887b5e1e24adfdc20737c59b146c26cafb72030210502593d6aa4cd6ac7342` (owner Desktop).

- `docs/INDEPENDENT_REVIEW_RECONCILIATION_2026-12-08.md` — three-way crosswalk, restriction provenance and tally, observation-packet proposal (`D-122`). Scripts: `scripts/reconcile_independent_review.py`, `scripts/restriction_tally.py`.
- **H-SELLER-DEF** (`D-122`): the seller-zone detector, more than the 2R number, drives exclusions (140 of 334 closes pass non-trend gates without the three seller gates, 12 with them). Untested against labels.
- **H-XSESSION-FAKEY** (`D-122`): same-session limit is stricter than the source; 234 skipped shape closes in development data.
- `docs/HYBRID_PERCEPTION_FOUNDATION_2026-12-08.md` (`D-123`): observation layer, seller-zone diagnostic, fresh-set proposal. **H-SELLER-DEF** refined: exclusions come mainly from zone density (median 16 prior-high zones above entry), not one attribute. **H-MOTHER-CHOICE** (open): several mothers can complete on one candle on both sides of the 3% limit.
- `docs/ADJUDICATION_AND_EVAL_PREP_2026-12-08.md` (`D-124`): frozen `tradinglab-evalset-v1` (not run), zone verifier, multiple-mother diagnostic (**H-MOTHER-CHOICE**, `ERR-031`), seller relevance (**H-SELLER-DEF** corrected: one nearby price area blocks, not the raw zone count).
- `docs/V2_HYPOTHESIS_01.md` (`D-125`): **V2-HYPOTHESIS-01**, SPECIFIED, UNTESTED. Hypotheses from provisional AI interpretations (`docs/PROVISIONAL_AI_ADJUDICATION_2026-12-08.md`), not teacher rules.
- `docs/V2_01_RESULTS_2026-12-08.md` (`D-126`): **V2-HYPOTHESIS-01** RUN on development data, not independently validated. Coverage: trend rule and seller gates block most opportunities (supports further study of **H-SELLER-DEF**); **H-XSESSION-FAKEY** adds 636 15m pattern closes; **H-MOTHER-CHOICE** changed no eligibility. No performance claim; post-hoc gap cap and `ERR-033` apply.
- `docs/V2_01_ROBUSTNESS_AUDIT_2026-12-08.md` (`D-127`): post-hoc robustness audit. No configuration shows profitability; C5/C6 gains depend on overnight gaps and a few sessions. Open: earnings dates not applied to overnight holds; overnight carry of 15m entries not settled; close-based against intrabar stop.
- `docs/V2_01_FINAL_REPORT_2026-12-08.md` (`D-128`): **V2-HYPOTHESIS-01 CLOSED**, development evidence only, not independently validated, nothing promoted. Earnings exit rule lowers C5/C6; remaining mean rests on a few overnight gaps.
- `docs/METHODOLOGY_COVERAGE_AUDIT_2026-12-08.md` (`D-129`): inventory of 77 method concepts with attribution, implementation, observability and evidence; prioritisation and roadmap PROPOSED, nothing tested. No concept has component-level profit evidence.
- `docs/VOLUME_LOCATION_RESEARCH_SPEC_2026-12-08.md` (`D-130`): **H1** close above a volume candle vs matched ordinary candle; **H2** interaction with buyer-zone location; **H3** return to a daily volume-candle zone vs matched candle zone. SPECIFIED, UNTESTED, not approved.
- `docs/VOLUME_LOCATION_RESEARCH_SPEC_2026-12-08.md` revised (`D-131`): partitions 2021/2022/2023; H3 likely underpowered with one development year. Still UNTESTED.
- `D-133`: H1, H2, H3 (volume candle confirmation; volume x daily buyer zone; volume candle return). Frozen, UNTESTED on market data. Data: `registries/volume_study_data_manifest.json`.
- `D-134`: outcome-blind 2021 feasibility of H1-H3: UNTESTED for effects; sample adequacy FAILED the frozen match-rate rule. `docs/VOLUME_FEASIBILITY_2021_2026-12-09.md`.
- `D-135`: statistical amendment A1 (overlap weighting) PROPOSED; 2021 outcome-blind diagnostics: H1 balance achieved, coverage 65%, precision rule met; H2 and H3 precision not met. Inference method validated on synthetic data. No outcome computed. `docs/VOLUME_STATISTICAL_AMENDMENT_A1_2026-12-09.md`, `docs/VOLUME_OVERLAP_FEASIBILITY_2021_2026-12-09.md`.

- `D-136`: H1 outcome study on 2021 executed once; primary +0.018 ATR, 95% interval -0.002 to +0.038, Holm-adjusted p 0.215; NO MEANINGFUL DIFFERENCE DETECTED; robustness FAILED; high-only +0.039 inconclusive; H2/H3 suspended; no validation run.

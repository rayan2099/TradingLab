# DECISION_LOG.md — TradingLab

> Important architectural/technical decisions, rationale, alternatives considered, evidence.
> Append-only; newest first.

## 2026-12-02 — take-over session

### D-001 · Establish `deepseek/baseline` from V5.3, not from `main` or `codex`
- **Decision:** the working branch is based on `claude/v53-chart-tools-arabic` (latest reasoning
  engine), with the `codex` knowledge-extraction layer restored on top.
- **Rationale:** `main` is only the Phase 1 Freqtrade lab; the mission's "V5.1 reasoning engine"
  actually lives in the V5.2/V5.3 `runtime/`. The codex `research/` layer is the evidence trail the
  mission requires preserved. Neither workstream is merged; both must coexist.
- **Alternatives:** (a) build on `main` — loses the engine; (b) build on `codex` only — loses the
  V5.2/V5.3 recovery; (c) wait for a human merge decision — blocks all progress.
- **Evidence:** branch/PR topology and file diffs inspected (`git ls-tree`, `git merge-base`).

### D-002 · Restore `research/` + `docs/CANDLES_VOLUME_RULES.md` onto the baseline
- **Decision:** restore the codex extraction artifacts into the working branch.
- **Rationale:** the mission mandates preserving valuable existing work and traceable rule sources;
  `runtime/terms_v53.py` cites `docs/CANDLES_VOLUME_RULES.md` which the V5.3 branch had deleted
  (broken reference). The two registries are byte-identical, so no semantic drift is introduced.
- **Evidence:** `git checkout origin/codex/… -- research/ docs/CANDLES_VOLUME_RULES.md`; `cmp` shows
  registries byte-identical.

### D-003 · Deterministic-first evidence contract (target architecture)
- **Decision:** keep the deterministic/AI split already present in V5.x; add an **entailment
  checker** so a model's gate claim is verified to be *supported by* the cited deterministic
  evidence (not merely that the ref exists).
- **Rationale:** V5.1 failures F4/F5 and open-issue #1 ("existence, not entailment") are the
  highest-value, fully-unblocked repairs; arithmetic/geometry must be replayable and testable.
- **Alternatives:** rely on the model to self-verify (already proven insufficient); wait for labels
  (blocked on private data).
- **Evidence:** `runtime/README_V52.md` open issues; `semantic_v51.validate()` source.

### D-004 · Durable-docs layout at repo root; reuse `docs/RISK_POLICY.md`
- **Decision:** mission-listed durable docs live at repo root; risk limits stay authoritative in
  `docs/RISK_POLICY.md` + `user_data/strategies/lab_risk.py` (not duplicated).
- **Rationale:** "reuse existing equivalent documents rather than creating unnecessary duplicates."

## Decisions deferred

- Reconcile `research/` ↔ `runtime/` into a single tree and assign ownership of the duplicated
  registry (A5). Deferred until after the baseline is reviewed.
- Any live model run (no key in this environment) and any paper/live execution (policy).

### D-005 · Entailment checker: record-and-flag, not a hard gate (fail-closed semantics)
- **Decision:** `runtime/entail.py` verifies a definitive gate claim against the cited deterministic
  evidence and returns `overclaim`/`contradicts`/`unverifiable`/`ok`. It is wired into
  `semantic_v53.investigate` as a *recorded* `entailment` result plus an `entailment_validation`
  flag, not as a case-terminating error.
- **Rationale:** proposals are always non-authoritative (`approved_for_trading=False`), so a hard
  fail would destroy the full proposal and obstruct error analysis. Flagging unsupported claims in
  the durable output preserves evidence while enforcing "every conclusion must be supported by
  observable evidence". `contradicts`/`overclaim` flip `entailment_validation` to `failed`;
  `unverifiable` (zone identity, volume classification) marks expert-only claims so they are never
  counted as validated.
- **Alternatives:** (a) hard-fail the case on entailment — loses the proposal; (b) silently upgrade
  UNKNOWN — unacceptable; (c) do nothing — leaves open issue #1 unresolved.
- **Evidence:** 24 tests in `runtime/test_entail.py`; full suite 129 pass / 4 skip.

### D-006 · Paper simulator: conservative stop-first fill + exact lab_risk sizing
- **Decision:** `runtime/paper.py` models spot/long fills against closed bars only. When a stop and a
  target both lie inside one bar's range, the **stop fills first** (conservative for a long). Sizing
  uses the exact lab_risk formula `stake = equity · RISK_PER_TRADE / (stop_pct + FEE_BUFFER)`, and the
  5% drawdown halt is **latched** (only a human reset re-enables trading).
- **Rationale:** mirror the hard limits already enforced in `user_data/strategies/lab_risk.py` so the
  financial experiment's accounting is identical whether it runs on the simulator or the Freqtrade
  harness; "stop-first" avoids the simulator being optimistic about ambiguous bars.
- **Alternatives:** target-first (optimistic — rejected); no latched halt (would not enforce the risk
  policy); no fee/slippage model (would overstate results).
- **Evidence:** 11 tests in `runtime/test_paper.py`; full suite 172 pass / 4 skip.

### D-007 · Evidence-grounded rule retrieval (open issue #2)
- **Decision:** `relevant_rule_ids(candidate, side, gates)` now has two modes: legacy (`gates=None`,
  the fixed side/pattern map, kept for the V5.1 characterization) and evidence-grounded (`gates`
  given). Grounded mode includes a rule only when the deterministic gate evidence exhibits its
  condition — obstruction rules only with opposing references, prior-low/prior-high only with a
  matching contact, and only `volume.definition` among the volume rules (the engine gives a
  comparative ratio, not a "volume candle" identification, so the expert volume rules are not grounded).
- **Rationale:** reduces the noise the model sees and grounds every supplied rule in evidence actually
  present, rather than speculatively sending a fixed set. The legacy path is preserved so the V5.1
  payload-size characterization remains reproducible.
- **Alternatives:** (a) a full source-document retrieval engine over the registry conditions — deferred
  (the corpus is only 47 rules; the condition-matching gain is marginal vs the risk of inventing
  semantics); (b) keep the fixed map — leaves open issue #2 open.
- **Evidence:** 7 tests in `runtime/test_evidence.py`; full suite 183 pass / 4 skip.

### D-008 · Examination runner: one candidate = one auditable registry record
- **Decision:** `runtime/examine.py` ties together `qualification_v52.evaluate` → (optional
  `semantic_v53` model) → `entail` → `registry.record_examination`, so one call produces a complete,
  auditable examination record. A run with no candidate is **not** an examination (raises).
- **Rationale:** makes the machine-readable registry (D-… E2) actually usable per-case, and keeps the
  registry honest — real records arrive only when the owner's data/labels do; the runner is exercised
  only against the synthetic fixture with `agreement: UNLABELED`.
- **Alternatives:** (a) record "no candidate" runs as examinations — rejected (not a chart case);
  (b) bake the model call in — rejected (keep it optional/mocked).
- **Evidence:** 3 tests in `runtime/test_examine.py`; full suite 186 pass / 4 skip.

### D-009 · Obstruction distance in evidence + consolidated owner setup spec
- **Decision:** (a) `evidence_v52.build` now attaches `distance_pct` to each obstruction level so the
  model receives the objective "how far is the obstruction" fact instead of having to derive it from
  `price` vs `reference`; (b) add `OWNER_SETUP.md`, the consolidated specification of the exact inputs
  (keys, data paths, holdout manifest, transcript/style-guide) that unblock live reasoning, market
  data, labels and platform access — the mission's §16 setup requirement.
- **Rationale:** the deterministic, offline layer is now substantially complete; the remaining
  high-value work is blocked on owner resources, so an exact, actionable setup spec is the highest-value
  next artifact. `distance_pct` removes a class of "incorrect numerical conclusion" the model could make.
- **Evidence:** 8 tests in `runtime/test_evidence.py`; full suite 187 pass / 4 skip.

### D-010 · Autonomous candidate iteration (B4), ranking left as engineering policy
- **Decision:** `Investigator.decide` (run_v51/v52/v53) now picks the first *uninvestigated*
  candidate (`next(x for x in candidates if digest(x) not in seen)`) instead of always
  `candidates[0]`, so the engine keeps scanning candidates rather than stalling once the top one is
  seen. The ranking itself is left unchanged and explicitly an engineering policy.
- **Rationale:** the `seen` set made `candidates[0]` a hard stop when it was already investigated,
  even though lower-ranked candidates were unexamined. Iterating removes that deadlock without
  inventing a "methodology-relevant" ranking (which would risk encoding unverified rules).
- **Alternatives:** (a) methodology-aware ranking — deferred (would risk inventing rules; the
  mission requires ranking to stay an engineering policy); (b) raise `case_limit` blindly — cost,
  without the fall-through fix the extra budget would be wasted on the same candidate.
- **Evidence:** 1 test in `test_v52.py`; full suite 188 pass / 4 skip.

### D-011 · Frozen quantitative acceptance thresholds (mission §11)
- **Decision:** freeze 23 acceptance thresholds/requirements in `ACCEPTANCE_CRITERIA.md` across four dimensions,
  each justified by the metric's nature (objective vs. expert-subjective) and the fail-closed risk
  philosophy — e.g. engineering near-100 %, objective pattern recognition ≥90 %, expert-subjective
  zone/obstruction/volume ≥80 %, fail-closed recall ≥70 % / false-positive ≤20 % / abstention ≥80 %,
  and paper expectancy >0 with profit factor ≥1.2 and a ≤5 % drawdown (the hard halt).
- **Rationale:** the mission requires thresholds to be defined and justified *before* the holdout is
  evaluated so they cannot be tuned after seeing results. Measurement is still blocked on the owner's
  labels, but the targets are now fixed and frozen.
- **Alternatives:** (a) wait until labels exist to set thresholds — would invite post-hoc tuning;
  (b) set arbitrary 95 % bars everywhere — unrealistic for expert-subjective metrics.
- **Evidence:** `ACCEPTANCE_CRITERIA.md`; `NEXT_ACTIONS.md` F1 marked done.

### D-012 · Resource discovery corrects the "blocked" assumption; integration + annotation protocol
- **Decision:** (a) `scripts/setup_resources.sh` discovers/validates/configures resources on this machine
  and produces a sanitized readiness report. Its discovery run **corrects** the earlier assumption that
  the private data was on a remote owner box: the Alpaca V5 datasets verify 3/3, and the Telegram export,
  `research.sqlite`, X corpus, benchmark exam images + the teacher's replies, holdout exclusion manifest
  and style guide are all present locally. (b) Restore `docs/COURSE_TO_CODE.md` + the phase audits into
  PR #8 and write `docs/INTEGRATION_PLAN.md` (the Freqtrade Phase-2 indicator lab stays in its branches,
  kept only as a yardstick). (c) Write `docs/ANNOTATION_PROTOCOL.md` clarifying that B001/B002/B003 are
  **benchmark cases with the teacher's replies as ground truth** (status `pending_adjudication`), distinct
  from the exclusion manifest, and defining how labels become scored ground truth.
- **Rationale:** the corrected resource picture changes the plan — the 1,000-case program and offline
  validation can start now (data present); only API keys and the lesson transcripts remain missing.
- **Evidence:** `scripts/setup_resources.sh` (3/3 dataset hashes verified); `docs/INTEGRATION_PLAN.md`;
  `docs/ANNOTATION_PROTOCOL.md`; `OWNER_SETUP.md` §2/§3 corrected.

### D-013 · Offline validation on real data: V5.1/V5.2 replay + fresh deterministic runs
- **Decision:** run the engine against the verified Alpaca datasets instead of only the synthetic
  fixture. (a) `replay_v5_datasets.py` reproduces the documented V5.1/V5.2 replay on real data —
  `v51_regenerated_equals_saved: true`, V5.1 token total 213,327 matches the handover, V5.2 recovers
  all 6 cases (`candidate_matches_v51: true`); (b) a fresh `run_v5.py` on AAPL/MSFT/NVDA yields 51
  `pattern_geometry:SUPPORTED` candidates each, `integrity_check: passed`, 0 paper orders. Also
  discovered the existing benchmark adjudication program in `~/Downloads/TradingLab_v03/`
  (`v04_adjudication.json` 20 records with disagreement flags, `B00001_findings.md` 8 extracted rules).
- **Rationale:** replaces a "blocked on private data" claim with an executed reproduction; the exact
  V5.1 failure replay is now verified, and the deterministic engine is proven on real IEX data.
- **Evidence:** `replay_v5_datasets.py` and `run_v5.py` runs above (all integrity-checked).

### D-014 · Walk-forward paper trading: the naive system hypothesis has no edge (honest baseline)
- **Decision:** `runtime/walkforward.py` runs the deterministic detector forward over closed bars and
  simulates a minimal, clearly-labelled **system hypothesis** entry model — bullish pattern + a
  prior-low zone contact, stop ≤3 %, target +3 %, one position — through `paper.Account` on the real
  Alpaca data. Result: **no edge** (AAPL 7 trades, PF 0.76, −7.5 SAR; MSFT/NVDA hit the 5 % halt with
  PF ≈0.27 and ≈−42/−44 SAR). The halt fired correctly, validating the risk control.
- **Rationale:** this is the mission §12 financial experiment in its most honest form — a *baseline*
  that proves the paper pipeline end-to-end and shows the naive zone-proxy (prior-low contact) is not
  the teacher's market-maker zone, so a negative result is expected and informative, not a failure.
- **Alternatives:** skip it (leaves the financial pipeline unexercised); or claim a real strategy
  (would be inventing an unvalidated entry rule).
- **Evidence:** `runtime/walkforward.py` + 2 tests (`test_walkforward.py`); full suite 190 pass / 4 skip.

### D-015 · Benchmark ingested as a hash-referenced manifest (100 cases, all pending adjudication)
- **Decision:** `scripts/ingest_benchmark.py` reads the local benchmark program (B001/B002/B003,
  two schemas) and writes `registries/benchmark_manifest.json` — case_id → image sha256, source
  message id, expert, adjudication status, and the registry rule ids the teacher reply invokes
  (deterministic term matching). Image bytes and reply text are **never** copied into the repo.
- **Rationale:** makes the 100 exam cases discoverable/referenceable by the repo's scoring tooling
  (`registry.py`/`examine.py`) without committing private data; it is the bridge to the first scored
  `semantic_accuracy` once the owner freezes the labels (all 100 are currently `pending_adjudication`).
- **Evidence:** `registries/benchmark_manifest.json` (100 cases: B001=20, B002=20, B003=60; 21 with
  deterministically-cited rules).

### D-016 · First semantic-accuracy signal: blind vision disagrees with context review (75 % timeframe)
- **Decision:** `scripts/score_adjudication.py` scores the existing `v04_adjudication.json` (20 B001
  cases) by tallying its disagreement flags between the blind vision review and the human context
  review. Result: timeframe disagreement **15/20 (75 %)**, symbol **9/20 (45 %)**, any disagreement
  **16/20 (80 %)**; all 20 `decision`s are `pending`.
- **Rationale:** this is the first *measured* signal on chart vision, and it is a red flag — a blind
  model reading cannot be trusted for timeframe/symbol. It supports the §8 plan: vision must be
  cross-checked deterministically or by the operator, and DeepSeek should coordinate a specialist
  vision component rather than assume the capability. It is preliminary (not the scored benchmark).
- **Evidence:** `scripts/score_adjudication.py`; recorded in `MODEL_BENCHMARKS.md`.

### D-017 · Prior live DeepSeek reasoning exam located and independently checked
- **Decision:** record the prior live exam at `~/TradingLab_Data/experiments/deepseek_exam_20261201_205959`
  (8 methodology questions, 8 valid structured answers, 7/8 self-reported correct, `semantic_review:
  pending`). I checked all 8 answers against the registry: every cited rule id exists and every
  `decision_code` is consistent with the rule's condition/qualification. A separate `exam_v22_4_3b` run
  recorded 2 `JSONDecodeError`s — the "invalid structured response" class V5.2 already repairs.
- **Rationale:** this is prior live-model evidence that must not be lost; it partially answers the
  "live DeepSeek reasoning verification" item and provides a methodology-reasoning baseline (≈87 %),
  still preliminary because it is self-reported, not independently adjudicated.
- **Evidence:** recorded in `MODEL_BENCHMARKS.md` (benchmark row + note).

### D-018 · Organize the teacher's terminology into an agent-facing glossary
- **Decision:** extract and organize Abu Abdullah's Arabic terminology from the lesson 1-5 transcripts
  and discussions into `runtime/glossary.py` — 59 entries across 9 categories (principles, buying/selling
  zones, positive/negative candles, bearish/bullish patterns, volume, method), each mapping the Arabic
  term to its English gloss, the registry rule id, the source lesson and the definition as he states it.
  52 entries map to registry rules (validated by a test that every rule id exists).
- **Rationale:** the transcripts are the primary methodological authority; organizing their terminology
  (تحقق الإيجابية / انتفاء السلبية, النظرة الشمولية, الفوليوم مفتاح الحقيقة, the 7+7 zones, the 4+4
  candles, the ~9 intraday patterns) into one lookup makes it directly usable by the reasoning agent and
  preserves the original Arabic for fidelity. It complements (not replaces) `terms_v53.SPOKEN`.
- **Evidence:** `runtime/glossary.py` + 6 tests (`test_glossary.py`); full suite 196 pass / 4 skip.

### D-019 · First live end-to-end V5.3 examination (OHLCV) — deepseek-flash reasons + abstains correctly
- **Decision:** run `run_v53.py --execute-model` on real AAPL data (1 case, 3 calls, ~27k tokens,
  0 repairs). The model worked the chart and produced a valid, entailment-passing proposal: a bearish
  engulfing (`side=sell`) with all four gates UNKNOWN and a `no entry` decision — zone negativity not
  achieved, a nearby unbroken prior low obstruction, and weak volume (rank 18/21). Arabic reasons are in
  the teacher's spoken voice (شمعة ابتلاعية سلبية، بار كميات، قمة سابقة، عائق) and cite specific
  evidence ids. Fail-closed behavior and the term check both held.
- **Evidence:** `/tmp/tradinglab_v53_live` (summary + proposals); 3 calls, entailment `pass`, 0 warnings.

### D-020 · deepseek-flash native vision confirmed; first chart-image examination (B001-001)
- **Decision:** `scripts/test_deepseek_api.py` confirmed deepseek-flash **accepts image input** (a 1×1
  PNG → "Blank"), correcting the earlier assumption that the DeepSeek API is text-only. The first
  chart-image examination (`scripts/examine_chart_image.py`) read benchmark B001-001 and returned a
  structured reading — daily chart, Apple/NASDAQ, 6 notable candles, volume spikes — with honest
  `uncertainties` (price bounds, axis labels). The teacher's reply for that case is a gap-candle
  measurement point ("الشمعة ذات الفجوة تحدد من افتتاحها وحتى إغلاقها"), which the vision reading
  does not yet reproduce; that gap is the adjudication work, not a vision failure.
- **Evidence:** `scripts/test_deepseek_api.py`, `scripts/examine_chart_image.py`; B001-001 reading above.

### D-021 · First-pass benchmark adjudication (B001): 11 corrections mapped to rules
- **Decision:** `scripts/adjudicate_b001.py` performs the source-grounded mapping step
  (ANNOTATION_PROTOCOL step 4) over the 20 B001 teacher replies. Result: **11 corrections,
  4 praise/ack, 2 questions, 3 other; 13 cases map to registry rules** (gap candle, volume candle,
  zone boundaries, "تحقق الإيجابية not entry"). Keyword mapping is deliberately a first pass — it has
  false positives/negatives (e.g. B001-007's "تحقق الإيجابية" is shadowed by the praise keyword), so
  no label is frozen; the owner's adjudication remains the final step.
- **Rationale:** this begins "systematic methodology validation" by confirming the teacher's
  corrections map to the codified registry/glossary, and quantifies how many benchmark cases are
  corrections vs praise/questions.
- **Evidence:** `scripts/adjudicate_b001.py`; first-pass table above.

### D-022 · First measured semantic accuracy (B001 blind benchmark): methodological recognition ≈ 0
- **Decision:** build isolated reference labels (18 sufficient / 2 unresolved) from ONLY the teacher's
  replies + glossary, then run 18 blind vision examinations (`run_benchmark.py`, 19,044 tokens) and
  score rule identification and decision. Result: **rule identification 1/18 (5.6 %)**, decision
  10/18 (55.6 %, inflated by the "observation" default). Pipeline success is 18/18 and vision reads
  the charts, but the system almost never maps the chart to the teacher's specific rule (e.g. B001-001
  gap candle read as "prominent buy/sell/volume" instead of `candle.gap_up/down_sell`).
- **Rationale:** this is the honest baseline the mission required, and it cleanly separates the four
  success kinds — pipeline ✓, visual perception ✓, methodological recognition ✗ (5.6 %), decision ✗
  (≈chance). The gap-candle miss is therefore a **competence deficiency**, not a pipeline defect, and
  is the target of the learning cycle (structured visual inspection + targeted rule retrieval).
- **Evidence:** `registries/b001_reference_labels.json`, `scripts/run_benchmark.py`,
  `registries/b001_run.json`.

### D-023 · Root cause isolated: retrieval (33%) + investigation (17%), NOT knowledge/application
- **Decision:** run A-E controlled probes on 6 representative B001 failures. Rates:
  A knowledge 100%, C application 100%, B perception 50%, D retrieval 33%, E investigation 17%.
  So the model KNOWS the rules and can APPLY them when told which one, but cannot RETRIEVE the right
  rule nor decide WHAT to investigate. The "methodological vs visual" question is answered: it is a
  retrieval + investigation deficiency, not knowledge, and only partly perception.
- **Evidence:** `scripts/root_cause.py` (6 cases × 5 probes).

### D-024 · First Learning Engine: structured concepts + investigation order + retrieval index
- **Decision:** `runtime/learning.py` encodes 8 concept modules (gap up/down, volume.above, engulfing,
  zone.buyer, shooting, doji) with the full structure (Arabic term, teacher's definition, measurement
  convention incl. NOT_from, visual triggers, applicability, examples, counterexamples, exceptions,
  common mistakes, relationships, deterministic verification, exam cases) plus an ordered
  INVESTIGATION checklist and a deterministic feature->concept RETRIEVAL index — targeting exactly the
  two deficient capabilities (E and D). 5 tests.
- **Evidence:** `runtime/learning.py` + `test_learning.py`; full suite 201 pass / 4 skip.

### D-025 · Hybrid retrieval + dynamic investigation engines (retrieval index top-1 50 %, bounded by coverage)
- **Decision:** `runtime/retrieval.py` (hybrid: deterministic feature match + Arabic terminology +
  token-overlap semantics + relationship propagation + context) and `runtime/investigation.py`
  (dynamic loop: observe -> hypothesize -> prioritize -> retrieve -> reject -> conclude). Retrieval
  index top-1/top-3/top-5 = 50 % on B001 — correct whenever the concept is in the (8-concept) index,
  bounded by Learning-Engine coverage (many reference rules are not yet modules). Investigation
  correctly ranks the gap-up sell #1 and rejects unsupported concepts.
- **Perceptual audit:** dHash over all 100 images -> 0 cross-batch near-duplicates (plus the earlier
  0 exact-sha256 and 0 source-message overlap) — the partition is clean.
- **Evidence:** `runtime/retrieval.py`, `runtime/investigation.py`, `test_retrieval_investigation.py`
  (6 tests); full suite 207 pass / 4 skip.

### D-026 · Autonomous chart investigation demonstrated (self-rendered, no external platform)
- **Decision:** `scripts/autonomous_investigate.py` proves the full loop on historical replay: render
  AAPL 5m from Alpaca OHLCV (Pillow) -> deepseek-flash vision reads it -> deterministic cross-check
  (12 gaps, 5 engulfing, volume rank) -> retrieval + investigation -> conclusion (volume.above +
  zone.buyer). This removes the TickerChart/TradingView blocker: TradingLab renders its OWN charts and
  investigates them. Added METHODOLOGY_INTEGRITY_POLICY.md, docs/OPEN_SOURCE_EVALUATION.md (adopt none
  now; playwright/qdrant/langgraph/lightweight-charts are future infra; TradingAgents strategies
  rejected), docs/COVERAGE_MATRIX.md (7/39 glossary rules module-ized; 32 missing).
- **Evidence:** `scripts/autonomous_investigate.py`; report at `/tmp/tradinglab_investigate/AAPL_report.json`.

### D-027 · Complete 17-case diagnostic (semantic grading) + Learning Engine expanded to 39/39
- **Decision:** `scripts/diagnostic_17.py` ran A-E probes on all 17 B001 failures with an independent
  semantic grader (checks meaning + measurement convention + conclusion against the teacher-derived
  reference, NOT keywords). Semantic rates: knowledge 53 %, application 41 %, perception 6 %,
  retrieval 6 %, investigation 6 %. This corrects the earlier keyword probe (100 %/100 %) — keyword
  presence massively overestimated competence. The true profile: partial knowledge, near-zero
  perception/retrieval/investigation. Separately, `learning.py` was expanded 7 -> 39/39 glossary
  rules (retrieval top-3/top-5 50% -> 83%; top-1 stays 50%).
- **Evidence:** `registries/b001_diagnostic_17.json`; `runtime/learning.py` (40 concepts);
  retrieval `evaluate()` top-1 0.5 / top-3 0.833 / top-5 0.833.

### D-028 · Methodological Knowledge Compiler + chart-data fidelity + curriculum
- **Decision:** `runtime/compiler.py` classifies all 40 concepts by executability — A (9 executable
  patterns), B (18 measurable conventions the deterministic engine owns, e.g. gap open-to-close),
  C (4 visual not-coded: doji/fakey/pin/shooting), D (2 context), E (3 qualification), F (4 unresolved:
  divergence, volume.cause, fib) — 30 coded / 10 not-coded. Convention regression tests assert the
  teacher's conventions (gap open-to-close NOT prior close; engulfing reference = close; buying
  thresholds 1/3/10; volume by-eye; stop5 is lesson-4 not the 3% rule). Chart-data fidelity verified:
  IEX is single-venue (~2-3% of consolidated volume) so the volume gate must stay conservative; 19
  sessions 6.5h; 0 intraday missing bars; US vs Tadawul session mismatch documented. Curriculum gated
  on L-levels (S0 zones -> S6 management) written.
- **Evidence:** `runtime/compiler.py`, `runtime/test_compiler.py` (9 tests), `docs/CHART_DATA_FIDELITY.md`,
  `docs/CURRICULUM.md`; full suite 216 pass / 4 skip.

### D-029 · Freeze + A/B/C/D comparison + compiler audit (perception is the bottleneck)
- **Decision:** frozen the implementation (commit 4353e5e, docs/EXPERIMENT_FREEZE.md). A/B/C/D comparison
  on 18 B001 cases (36 calls): recall A=16.7% (FP 2.89/case), B=33.3% (FP 4.72), C=16.7% (FP 1.78,
  abstain 61%), D=11.1% (FP 1.06, abstain 61%). The structured prompt (B) doubles recall over
  unstructured (A) but at high noise; retrieval/investigation (C/D) cut noise but also recall. Ceiling
  ~33% with noise -> the bottleneck is VISUAL PERCEPTION, which no prompt/retrieval change fixes.
  Compiler audit: only 16 of 30 "coded" concepts resolve to a real callable; the ZONE rules
  (uptrend/downtrend/prior_low/high/broken_high/low) are described but not implemented.
- **Evidence:** `registries/b001_arch_compare.json`, `docs/COMPILER_AUDIT.md`, `docs/MARKET_DATA_SOURCES.md`.

### D-030 · Zone observations implemented + two-stage experiment: perception is NOT the sole bottleneck
- **Decision:** `runtime/zones.py` implements the teacher's zone OBSERVATIONS deterministically
  (swing points, trend higher-high/higher-low, broken highs/lows, contacts) — objective observations,
  NOT interpretations (a swing low is not a buyer zone). 5 tests. The two-stage experiment
  (`scripts/stage_b.py`) supplies the reference `expected` as VERIFIED observations and asks the model
  to interpret: rule recall 50 %, decision 67 % — vs Stage A (perception) ~6–33 %. So perception is a
  MAJOR bottleneck but NOT the sole one: even with correct observations the model mis-maps half the
  rules. Two deficiencies: (1) perception, (2) observation->rule interpretation.
- **Evidence:** `runtime/zones.py`, `runtime/test_zones.py`, `scripts/stage_b.py`,
  `registries/b001_stage_b.json`; full suite 221 pass / 4 skip.

### D-031 · Merged PR #9 (Obsidian continuity) + safe vault sync mechanism
- **Decision:** merged documentation-only PR #9 (7 files, +123/-0) into `deepseek/baseline` via
  `git merge --no-ff` (clean, no conflicts). Adopted AGENTS.md as the operating protocol; created
  `scripts/sync_obsidian.sh` (pull-only `--ff-only`, branch-switch only when clean, push requires
  `--push`). Discovered `~/TradingLab-Obsidian` is a worktree of the stale Claude clone
  (`TradingLab_Data/code/TradingLab_v53`), not tracking `deepseek/baseline` — the sync script reports
  and requires a clean switch. Full suite 221 pass / 4 skip; all TRADINGLAB_HOME wikilinks resolve.
- **Evidence:** merge commit `2f6a071`; session note `docs/sessions/2026-12-02_obsidian-continuity.md`.

### D-032 · DeepSeek V4 Pro vs flash (Stage B interpretation, identical conditions)
- **Decision:** benchmarked `deepseek-v4-pro` against `deepseek-flash` on the 18-case Stage B
  (correct observations supplied; thinking disabled, json_object, identical prompts/scoring).
  v4-pro: rule recall 61.1 %, decision 77.8 %; flash: rule recall 55.6 %, decision 55.6 %.
  v4-pro is measurably better (+5.5pp recall, +22.2pp decision) but still ~61 % recall -> model
  capability is a significant (not sole) blocker. Recommendation: use v4-pro for the runtime
  reasoning layer, flash for cheap development.
- **Evidence:** `scripts/stage_b_model.py`; tokens 4622 (v4-pro) vs 4547 (flash).

### D-033 · v4-pro Stage A perception: no clear win over flash (perception needs a different fix)
- **Decision:** Stage A (raw chart -> rules) on `deepseek-v4-pro`: config A recall 22.2 %, config B
  11.1 % vs flash A=16.7 %/B=33.3 %. v4-pro is slightly better on A but worse on B -> NO clear
  perception win. Combined with Stage B (v4-pro +22pp decision, +5.5pp recall), the conclusion is:
  **v4-pro helps REASONING, not PERCEPTION.** The ~6-33 % perception floor must be fixed by
  deterministic feature extraction + structured OHLCV (+ possibly a specialist vision model), not by
  a stronger general model.
- **Evidence:** Stage A on 18 B001 cases; see docs/MODEL_COMPARISON.md.

### D-034 · Stage B failure-mode analysis + failed few-shot discrimination (negative result)
- **Decision:** categorized the 9 Stage B failures: (1) DIRECTION/VARIANT confusion (volume.above vs
  below; gap_up vs gap_down; zone.uptrend vs prior_low/high) = the dominant failure mode, plus
  (2) category confusion (volume vs method.entry) and (3) one abstention. A naive global
  discrimination preamble tested on v4-pro HURT recall (0.667 -> 0.500) vs baseline — a negative
  result. Implication: the ~33-40 % mis-mapping is variant-level discrimination, and textual
  opposites-listing does not fix it; next attempts must be structured per-case examples, chain-of-
  thought, or deterministic observation supply (Config E), not a global note.
- **Evidence:** Stage B failure table above; baseline 0.667/0.778 vs few-shot 0.500/0.667 on v4-pro.

### D-035 · Deterministic facts fix the direction/variant discrimination; v4-pro thinking mode unusable
- **Decision:** three linked findings. (1) `deepseek-v4-pro` native "thinking: enabled" is UNUSABLE —
  it consumed 6000 reasoning tokens on a trivial 2-option question and produced zero final answer; the
  appropriate config is thinking:disabled + json_object. (2) A naive global discrimination preamble
  HURT Stage B recall (0.667 -> 0.500). (3) Supplying DETERMINISTIC facts (computed OHLCV: open vs
  prior high/low, open->close direction) raises direction mapping to 85 % (17/20) vs the ~40 % direction
  confusion observed with textual observations. Conclusion: the ~40 % interpretation gap is a
  PERCEPTION/OBSERVATION deficiency (text lacks precise directional facts), not a reasoning deficiency;
  Config E (deterministic observation supply) is the fix.
- **Evidence:** direction test on AAPL OHLCV (20 deterministic gap events, v4-pro); thinking-mode test.

### D-036 · Config E: deterministic observation supply -> 93.3% rule recall (bottleneck isolated)
- **Decision:** full Config E self-labeled evaluation on Alpaca OHLCV (`scripts/config_e.py`,
  deepseek-v4-pro, 30 deterministic features): rule recall **93.3%** (28/30), 2 opposite-direction,
  0 other. The complete competence ladder is now measured:
  perception (raw vision) 6-33% -> textual observation 61-67% -> **deterministic facts 93.3%**.
  Definitive conclusion: the interpretation deficiency is an OBSERVATION deficiency, not a reasoning
  deficiency. The model applies the teacher's methodology at ~93% when given computed facts; the
  bottleneck is producing precise facts from raw charts (perception), which is deterministic for OHLCV
  data but vision-bound (6-33%) for the teacher's Saudi screenshots.
- **Evidence:** `scripts/config_e.py`, `registries/config_e_result.json` (30 features, 28 correct).

### D-037 · End-to-end Config E: deterministic investigation -> methodologically-sound conclusions (3 symbols)
- **Decision:** `scripts/investigate_deterministic.py` runs the full Config E loop on AAPL/MSFT/NVDA:
  deterministic facts (trend, swings, broken levels, gap/engulf events, volume rank) -> deepseek-v4-pro
  interpretation -> evidence-based conclusion. All three produced CORRECT, fail-closed results:
  AAPL sideways/prior_high/engulfing -> observation (no entry); MSFT sideways/broken_high/no pattern ->
  observation; NVDA uptrend/broken_high/no completed pattern -> observation with an Arabic reason in the
  teacher's voice (نراقب فقط). Rules cited match the deterministic facts. This is the 93.3 %-interpretation
  path made end-to-end and repeated across instruments.
- **Evidence:** `scripts/investigate_deterministic.py`, `registries/investigate_deterministic_result.json`.

### D-038 · Audit of the 93.3% Config E result (the "342.75 > 343.00" example was a report typo)
- **Decision:** re-verified `registries/config_e_result.json`: 28/30 (93.3%), numerator 28, denominator 30.
  Re-ran the deterministic detection over AAPL and found 0 internally-contradictory facts (every
  gap_up fact has open > prior high). The reported example "open 342.75 > prior high 343.00" was a
  TYPO in the round-report prose (an illustrative string I wrote without checking arithmetic), NOT a
  defect in the deterministic layer. Honest clarification: the 93.3 % reference labels are the SELF-
  COMPUTED deterministic features, NOT independent teacher labels — so it is a unit test of
  interpretation (input -> rule), not independent competence. The 93.3 % vs 61-67 % vs 6-33 % is an
  INPUT-REPRESENTATION improvement (facts vs prose vs pixels), not a model improvement (same v4-pro).
- **Evidence:** audit script; 0 contradictory facts; D-036 result re-confirmed.

### D-039 · Saudi data + specialist perception: SAHMK is Tadawul-licensed; OCR extracts chart identity
- **Decision:** (1) SAHMK (sahmk.sa) IS a Tadawul-licensed Saudi OHLCV API (5m/15m/60m/1d/1w/1mo,
  OHLCV + turnover + adjusted_close), tiered by plan (Free none; Starter 1d/1w/1mo; Pro +15/30/60min;
  Business +5min, 90d intraday). This corrects the "no authorized retail API" assumption. Q4 and Argaam
  are secondary candidates (detail not yet confirmed). (2) Tesseract OCR (system binary, available)
  extracts the chart IDENTITY from B001 screenshots (B001-001 -> "Apple 1D NASDAQ O228.65 H229.35
  L225.73 C227.37"); B001 mixes US (TradingView) and Saudi (TickerChart) charts. Design: OCR identity
  only (never candle pixels) -> branch US/Saudi -> authorized OHLCV -> reconstruct -> deterministic
  facts -> Config E interpretation. No purchase made.
- **Evidence:** docs/SAUDI_MARKET_DATA.md, docs/PERCEPTION_PLAN.md; tesseract output above.

### D-040 · OCR identity extraction over B001: benchmark is Saudi + US mix; symbol/market/date readable
- **Decision:** `scripts/ocr_headers.py` (free tesseract) ran over 20 B001 screenshots. Findings:
  (1) B001 is a MIX of Saudi Tadawul charts (B001-020 "SAUDI CABLE CO.-15-TADAWUL", B001-017 "ALDAWAA
  MEDICAL SERV", B001-008 "PEGX30") and TradingView US charts (B001-001 "Apple 1D-NASDAQ", B001-013
  "created with TradingView.com"); (2) OCR reliably extracts symbol/market/date identity, but the OHLC
  header is noisy (only 3/20 clean) -> the reconstruction workflow must use OCR for IDENTITY and the
  API for exact OHLCV, with the header OHLC only as an alignment check, never as the price source.
- **Evidence:** `scripts/ocr_headers.py`, `registries/b001_ocr_headers.json` (20 cases).

### D-041 · Naive tesseract OCR is insufficient on mobile screenshots (25% classifiable)
- **Decision:** keyword-classifying the 20 B001 cases from naive tesseract output yields only ~25 %
  clean (4 Saudi + 1 US + 15 unknown/garbled). Root cause: these are mobile-app screenshots (TickerChart
  / TradingView mobile) with Arabic text, small fonts and a status bar, which naive `--psm 6` tesseract
  garbles. The clean US chart (B001-001) OCRs fine, so it is a screenshot-quality + OCR-config problem,
  not a concept problem. Next: evaluate PaddleOCR (better small/multi-lingual text) and header-region
  crop+upscale preprocessing, or hybrid OCR + deepseek-v4-pro vision for the header identity only.
- **Evidence:** classification over `registries/b001_ocr_headers.json` (Saudi 4 / US 1 / unknown 15).

### D-042 · Preprocessing (crop+upscale+autocontrast+sharpen) makes Saudi headers OCR-readable
- **Decision:** naive tesseract garbled the mobile screenshots (25% classifiable). Adding header-region
  crop + 3x upscale + autocontrast + sharpen makes the Saudi symbol/market/OHLC readable:
  B001-020 "SAUDI CABLE CO.-15-TADAWUL ... 139.1 +0.3", B001-017 "ALDAWAA MEDICAL SERV",
  B001-008 "O:38.90 H:40.60 L:38.00 C:32.00". So the identity stage (symbol + market + date) is viable;
  exact OHLCV still comes from the API, not pixels. Wired into `scripts/ocr_headers.py`.
- **Evidence:** preprocessed OCR output above; D-041 superseded by this positive result.

### D-043 · Corpus coverage audit: teacher examples are ~1.5y old -> SAHMK Pro 90-day intraday cannot reconstruct them
- **Decision:** inventoried the 100-case benchmark + B001 dates from OCR. The corpus is from **2025**
  (~1.5 years old), a Saudi(TickerChart)+US(TradingView) mix. SAHMK's intraday history is capped at
  90 days (Pro/Business), so **SAHMK Pro cannot reconstruct the teacher's intraday examples**; only
  daily/weekly (Starter, depth unverified to 2025) are candidates. Recommendation: do NOT buy SAHMK Pro
  for intraday reconstruction; justify any subscription on daily/weekly reconstruction or verify a
  deeper-history tier (Enterprise / one-time export / Q4 / Argaam). US examples are reconstructible
  today via Alpaca (price geometry). Image perception stays the fallback for non-reconstructible cases.
- **Evidence:** docs/CORPUS_COVERAGE_AUDIT.md; OCR date hints (B001-003 "Jul 03 2025", B001-020
  "Sun 13 Jul", B001-013 "11:45 2025").

### D-044 · Alignment engine built; OHLC-alone is ambiguous (needs date to disambiguate)
- **Decision:** `runtime/align.py` (provider-independent) aligns a screenshot's OCR header OHLC to the
  historical bars and reconstructs the window + deterministic facts (trend/swings/breaks). Round-trip
  on AAPL: ALIGNED, but 38 bars matched the same OHLC within 0.15% -> OHLC is not unique; the header
  DATE/TIMESTAMP (which OCR also extracts, e.g. "Sun 13 Jul") is required to pin the exact bar. So the
  alignment key = (symbol, timeframe, date) with OHLC as a confirmation check, not the sole key.
- **Evidence:** `runtime/align.py` (round-trip: bar_index 1397, n_matches 38).

### D-045 · End-to-end reconstruction loop proven on self-controlled data
- **Decision:** `scripts/reconstruction_fixture.py` runs the FULL pipeline on a self-rendered AAPL chart:
  render (header carries symbol/timeframe/OHLC/timestamp) -> OCR (crop+upscale) -> parse header (with
  the "O"->"0" OCR ambiguity handled by anchoring on H/L/C/t) -> align_by_date (recovered the EXACT bar
  1445) -> deterministic facts -> deepseek-v4-pro interpretation ("sideways / broken_high / observation",
  rule zone.broken_high, no forced entry). The whole perception/reconstruction/interp loop is now
  proven working without any paid subscription. Remaining gap is only the teacher's Saudi examples
  (need SAHMK deep-history or image fallback).
- **Evidence:** `scripts/reconstruction_fixture.py`; result at `/tmp/reconstruct_fixture_result.json`.

### D-046 · Reconstruction is data-bound; independent-evaluation protocol written
- **Decision:** verified the honest constraint: local Alpaca data is Nov 2026 only (1 month) and no
  ALPACA_* credentials exist, so the ~2025 teacher examples (US and Saudi) cannot be reconstructed with
  current resources — the reconstruction loop is proven on SYNTHETIC fixtures only. Wrote
  `docs/INDEPENDENT_EVALUATION_PROTOCOL.md` (frozen config, precision+recall+FP+abstention+data-integrity
  +generalization metrics, isolation rules, B002 access conditions). Real independent validation is now
  blocked on: (1) Alpaca/Polygon historical US OHLCV credentials, or (2) a Saudi provider with >1-year
  intraday history (SAHMK 90-day limit excludes the corpus).
- **Evidence:** data range 2026-11-02..11-29; no ALPACA_* in env/secrets; docs/INDEPENDENT_EVALUATION_PROTOCOL.md.

### D-047 · Full 100-case corpus inventory (identity, not answers)
- **Decision:** `scripts/corpus_inventory.py` OCR'd the header of all 100 benchmark images (B002/B003
  answers stay frozen; identity only). Result: market Saudi 26 / US 6 / crypto 1 (TetherUS-Binance) /
  diagram 1 (fakey teaching slide) / 68 unresolved (OCR noise). Years span 2020-2026, concentrated 2025
  (~1.5 years old) -> confirms SAHMK 90-day intraday cannot reconstruct the corpus. The corpus is a
  heterogeneous mix needing MULTIPLE sources (SAHMK Saudi + Alpaca/Polygon US + Binance crypto), and the
  68 unresolved need better OCR (PaddleOCR) or vision-identity fallback before reconstruction.
- **Evidence:** `registries/corpus_inventory.json` (100 cases); `scripts/corpus_inventory.py`.

### D-048 · Arabic OCR (ara+eng) reveals corpus is majority-Saudi; classifier needs specific markers
- **Decision:** tesseract had Arabic data but was run English-only. Re-running with `-l ara+eng`
  read the Arabic text (B001-010 -> Arabic prices + "المتقدمة"). The naive "any Arabic char -> Saudi"
  classifier then over-classified (99/100), because Arabic is also the phone UI language on US charts.
  Correct conclusion: the corpus is MAJORITY Saudi (the teacher's Tadawul course), with a minority of
  US/crypto/diagram cases; the exact split needs specific market markers (TADAWUL/TASI/TickerChart/
  company names), not "any Arabic". Identity extraction remains the hard perception limit on these
  noisy mobile screenshots.
- **Evidence:** `registries/corpus_inventory.json` re-run with ara+eng; `-l ara` sample above.

### D-049 · Corrected market split (specific markers): Saudi 22 / US 1 / crypto 1 / diagram 1 / 75 unknown
- **Decision:** re-classified the 100-case inventory with SPECIFIC market markers (not "any Arabic char",
  which is the phone UI). Result: Saudi 22, US 1, crypto 1, diagram 1, unknown 75. Reconstruction
  feasibility today: ~25 % classifiable (Saudi needs SAHMK with 90-day limit -> daily/weekly only;
  US needs Alpaca/Polygon creds; crypto Binance free; diagram not reconstructible). The 75 unknown are
  the perception-hardness floor: naive tesseract (even ara+eng + preprocessing) and general LLM vision
  both fail on ~75 % of these noisy mobile screenshots. Next real lever is PaddleOCR or manual identity
  annotation for the unknown subset.
- **Evidence:** re-classification over `registries/corpus_inventory.json`.

### D-050 · PaddleOCR evaluation blocked: disk full (287 MiB free)
- **Decision:** attempting `pip install paddleocr` (authorized free tool) failed with OSError 28
  "No space left on device" — the root/data volume is 98-100 % used with ~287 MiB available, so the
  ~1 GB paddlepaddle install cannot proceed. This blocks the last free, un-tried perception lever
  (PaddleOCR on the 75 unresolved cases). Remaining levers are now all owner/machine-gated: (1) free
  disk space for PaddleOCR, (2) historical US OHLCV credentials (Alpaca/Polygon), (3) a Saudi provider
  with >1-year intraday history, or (4) manual identity annotation of the 75 unknown cases.
- **Evidence:** pip OSError 28; `df -h` shows 287 MiB available on a 228 GiB volume.

### D-051 · TradingLab Terminal (PR #10, ChatGPT) — merged; paper-only replay shell
- **Decision:** merge `feature/tradinglab-terminal` (PR #10): `terminal/server.py` + `terminal/index.html`
  + `terminal/test_server.py`. Multi-instrument replay shell over `platform_v3.ScheduledPlatform` +
  `chart_v53.volume_rank`, timeframes 5/15/60/1440, actions advance/halt/analysis/zone/trendline/
  paper_intent, SHA256-chained journal, token-authed HTTP. Fail-closed: no live execution or fills,
  paper intents are not orders, halt blocks advance. Resolved a docs-only conflict in DECISION_LOG.md.
- **Evidence:** `terminal/test_server.py` (3 tests); `docs/TERMINAL_ARCHITECTURE.md`.

### D-052 · Autonomous multi-timeframe investigation (Workstream C) — 3 symbols, all fail-closed
- **Decision:** `scripts/autonomous_session.py` runs an agent over AAPL/MSFT/NVDA across 5m/15m/60m:
  deterministic facts per timeframe -> deepseek-v4-pro multi-timeframe interpretation. All three
  produce methodologically-correct, fail-closed conclusions (AAPL sideways/prior_high -> abstain;
  MSFT 60m downtrend/broken_low -> abstain; NVDA sideways/broken lows -> abstain) — multi-timeframe
  structure + zone identified, no forced trade, proper abstention. This is the autonomous-investigation
  core the mission requires, fully unblocked on the existing 4,338 candles (no screenshots).
- **Evidence:** `scripts/autonomous_session.py`, `registries/autonomous_session.json`.

### D-053 · Controlled replay session (Workstream D): terminal Lab driven end-to-end, fail-closed
- **Decision:** `scripts/replay_session.py` drives the merged terminal `Lab` over AAPL/MSFT/NVDA:
  5 advance steps x 3 symbols x (analysis + paper_intent) + halt = 37 SHA256-chained journal entries.
  Readiness confirms mode=replay, live_execution=False, live_feed/broker disconnected, halted=True,
  blockers listed. This demonstrates controlled replay + persistent evidence + paper intents + fail-closed
  controls on the existing data. The intent logic is currently a placeholder (always abstain); wiring the
  multi-timeframe interpretation into the intent decision is the next refinement.
- **Evidence:** `scripts/replay_session.py`; 37 chained journal entries; readiness JSON.

### D-054 · Integrated replay: terminal Lab + multi-timeframe interpretation -> evidence-based paper intents
- **Decision:** `scripts/replay_integrated.py` closes the C+D loop: at each advance step it reads
  5m/15m/60m from the terminal Lab, computes deterministic facts, asks deepseek-v4-pro, and journals
  the REAL paper_intent (23 SHA256-chained entries, 9 intents across 3 steps x 3 symbols). All intents
  are `abstain` with correct reasons (insufficient data at higher timeframes / no completed pattern /
  weak signals) — fail-closed, no forced trade, rules cited where relevant (zone.uptrend/downtrend).
- **Evidence:** `scripts/replay_integrated.py`; `/tmp/replay2.jsonl` (23 chained entries).

### D-055 · True autonomous navigation: agent selects what to investigate next
- **Decision:** `scripts/autonomous_navigation.py` lets deepseek-v4-pro DRIVE the investigation loop
  (no fixed sequence). Over 6 steps it correctly prioritized higher timeframes first (AAPL 60m ->
  AAPL 15m), then explored market-wide context (MSFT 60m -> 15m -> 5m), then returned to AAPL 5m,
  each step with a hypothesis (e.g. "check if the 60m downtrend is rebounding on 15m"). Evidence
  recorded per (symbol,timeframe). This is the autonomous-navigation core — the agent independently
  selects instruments/timeframes and builds a multi-timeframe picture.
- **Evidence:** `scripts/autonomous_navigation.py`; `registries/autonomous_navigation.json`.

### D-056 · Full autonomous loop: navigation -> multi-timeframe evidence -> correct abstain
- **Decision:** appended the final-conclusion step to the autonomous navigation: given the gathered
  evidence (AAPL 60m sideways/15m up/5m sideways; MSFT 60m down/15m up/5m sideways), deepseek-v4-pro
  correctly concluded ABSTAIN — "No completed MM zone with aligned intraday pattern across timeframes".
  This completes the autonomous-intelligence loop: agent selects what to investigate -> gathers
  multi-timeframe evidence -> reaches a fail-closed, evidence-based conclusion. No forced trade.
- **Evidence:** conclusion over `registries/autonomous_navigation.json`.

### D-057 · Fully-logged autonomous replay: agent-driven navigation journaled end-to-end
- **Decision:** `scripts/autonomous_replay.py` runs the agent-driven navigation THROUGH the terminal
  Lab: each investigate step reads from the Lab and journals (analysis), and the final conclusion is a
  paper_intent — 9 SHA256-chained entries, final "no_entry / No qualifying setup across all instruments
  and timeframes", halted=True. The autonomous loop is now fully logged and controlled (Workstreams C+D
  integrated). Fixed the Lab's symbol-validation constraint (journal entries must use a feed symbol).
- **Evidence:** `scripts/autonomous_replay.py`; `/tmp/autonomous_replay.jsonl` (9 chained entries).

### D-058 · PaddleOCR installed but blocked by macOS code-signing (Team ID) on the bundled Python
- **Decision:** retried PaddleOCR now that disk freed to ~2.3 GiB; the install succeeded but the
  bundled (DSH) Python's hardened runtime rejects every pip-installed compiled extension with
  "different Team IDs" — first chardet (fixed by forcing the pure-Python wheel), then pydantic_core
  (a required Rust/C extension for pydantic v2, cannot be pure-Python). So PaddleOCR cannot run in the
  bundled Python. Workaround: install PaddleOCR in a NON-hardened Python (e.g. a fresh venv from a
  Homebrew python3.11/3.12), which would load the binaries normally.
- **Evidence:** chardet 7.7.0 (pure) import OK; pydantic_core dlopen "different Team IDs" error.

### D-059 · PaddleOCR: three machine-level blockers; needs a dedicated venv (disk now 1.8 GiB)
- **Decision:** PaddleOCR remains blocked by three environment issues: (1) the bundled DSH Python is
  hardened (rejects pip binaries with "different Team IDs" — pydantic_core is uncompilable as pure
  Python), (2) the uv-managed python3.11 is externally-managed (PEP 668, refuses pip), (3) disk is now
  1.8 GiB free (dropped from 2.3 as the earlier install consumed space). The correct fix is a dedicated
  `venv` from python3.11 + `pip install paddleocr`, but that needs ~1.5 GiB and a compatible Python.
  This is environment setup, not a code issue; the perception floor (75 cases) remains the only
  dependency on it. The autonomous-intelligence core is unaffected and complete.
- **Evidence:** PEP 668 "externally managed"; hardened pydantic_core dlopen; `df` 1.8 GiB.

### D-060 · Actual paper execution: terminal Lab + paper.Account (intent -> fill -> stop/target -> P&L)
- **Decision:** `scripts/paper_execution.py` wires the terminal Lab to `paper.Account` so a paper BUY
  intent actually EXECUTES: open_long (qty 21.86 via 1%-risk sizing, entry_fill 358.68 with slippage,
  fee, cost 7850.89 on a 10k account), then 40 advance bars applied through Account.on_bar -> the stop
  (355.00) was hit first and the position closed with P&L -107.68 (equity 9892.32). Risk controls held:
  an earlier over-leveraged sizing was correctly rejected (insufficient cash), stop-first fill, no halt.
  43 SHA256-chained journal entries. This is actual simulated execution, not intent recording.
- **Evidence:** `scripts/paper_execution.py`; `/tmp/paper_exec.jsonl` (43 chained entries).

### D-061 · Persistent activity dashboard: experiment history + portfolio + risk (status-tiered)
- **Decision:** `scripts/dashboard.py` generates `docs/DASHBOARD.html` + `registries/dashboard.json`
  aggregating capabilities with explicit status tiers (IMPLEMENTED / TESTED / INDEPENDENTLY VALIDATED /
  NOT DONE): Config E 93.3% (TESTED, self-labeled), Stage B 50%, Stage A 33.3% (weak), autonomous
  investigation TESTED, paper execution TESTED, independent validation NOT DONE (owner-gated). The
  paper account state is now persisted to `registries/paper_account.json`. Satisfies tasks 6 (dashboard)
  and 9 (status distinction in docs).
- **Evidence:** `scripts/dashboard.py`, `docs/DASHBOARD.html`, `registries/dashboard.json`.

### D-062 · Terminal browser auth fixed: token embedded in URL + auto-connect
- **Decision:** the "repeated browser auth failures" root cause was manual token copy-paste. Fixed:
  server.py prints a clickable `http://127.0.0.1:PORT/?token=...` URL, and index.html auto-fills the
  token from the URL query and auto-connects. Smoke-tested: GET / =200, /api/stocks without token =401,
  with token =200, readiness mode=replay. Auth is still enforced (no token -> 401) but local startup is
  now seamless. Terminal tests still 3/3.
- **Evidence:** patched terminal/server.py + terminal/index.html; smoke test above.

### D-063 · Curriculum L3 (discrimination) measured: 8/8 = 100% with deterministic facts
- **Decision:** ran the deferred L3 discrimination experiment (valid vs deceptive examples) on 8 pairs
  (engulfing valid/deceptive, gap up/down, volume above/below, prior_low vs broken_low) with
  deterministic facts. Result 8/8 = 100% correct discrimination. This fills the L3 competence level and
  reinforces the ladder: L1 knowledge 53%, L2 recognition ~6% (perception), L3 discrimination 100%
  (with facts), L4 discovery 5.6% (blind vision) — interpretation is strong when facts are supplied,
  perception is the bottleneck. Curriculum execution now has L1/L2/L3/L4 measured.
- **Evidence:** 8-pair discrimination run on deepseek-v4-pro; competence matrix updated.

### D-064 · Curriculum L5 (contextual application) measured: 50% (3/6)
- **Decision:** L5 experiment (judge setup significance in market structure) on 6 contextual cases:
  3/6 correct. Failure modes: (1) a gap_up_sell AT a prior high + 60m downtrend was judged
  "not_significant" (expected significant — possibly the model applying a long-only bias, or a genuine
  contextual miss), and (2) two cases conflated "abstain" (insufficient evidence: pattern-without-zone,
  zone-without-pattern) with "not_significant" (a judged negative). So contextual application is 50% —
  clearly harder than L3 discrimination (100%), and the abstain-vs-negative boundary is the weak spot.
- **Evidence:** 6-case L5 run on deepseek-v4-pro.

### D-065 · L5 abstain-vs-negative boundary: textual rule does NOT fix it (negative result)
- **Decision:** tested an explicit "significant / not_significant / abstain" decision rule on the L5
  contextual cases. Result: with-rule 3/6 (0.50) vs baseline 4/6 (0.67) — the rule did not help, and
  the baseline itself varies 0.50-0.67 across runs (model noise at n=6). Consistent with the earlier
  few-shot preamble negative: textual decision rules do not fix the model's contextual boundary. The
  L5 abstain-vs-negative weakness is a genuine reasoning limitation, not a missing-instruction problem;
  the deterministic path (Config E facts) is the reliable lever, not prompt additions.
- **Evidence:** 6-case L5 A/B (baseline 4/6 vs rule 3/6) on deepseek-v4-pro.

### D-066 · PaddleOCR resolves the perception floor: 53% classification + clean OHLC extraction
- **Decision:** created a dedicated venv (`~/TradingLab_Data/pocr_venv`, python3.11) which resolves the
  hardened-runtime (Team ID) + PEP-668 blockers, installed PaddleOCR, and fixed the 3.x API
  (predict()/rec_texts). Evaluated on 15 B001 screenshots: PaddleOCR classifies 8/15 (53%) vs
  Tesseract ~25%, and — more importantly — extracts CLEAN identity: B001-001 "Apple Inc · 1D - NASDAQ
  O228.65 H229.35 L225.73 C227.37", B001-002 "Fetch.AI/TetherUS-4h-BINANCE", B001-020 "SAUDI CABLE CO.
  -15-TADAWUL", B001-013 "2025 SAR 15 TADAWUL". So PaddleOCR is the perception answer: ~2.5x better
  classification AND clean symbol/timeframe/date/OHLC extraction where tesseract and DeepSeek vision
  both failed.
- **Evidence:** `scripts/paddleocr_eval.py`, `registries/paddleocr_eval.json` (15 cases).

### D-067 · Unified perception comparison (20 B001 cases, 8 dimensions)
- **Decision:** compared Tesseract vs PaddleOCR vs (prior) DeepSeek vision on all 20 B001 cases.
  PaddleOCR: market 10/20 (US 1 / crypto 1 / Saudi 8 / unknown 10 — honest unknowns), OHLC 8/20,
  timeframe ~10/20, date 3/20, full identity ~8/20. Tesseract (specific markers) ~25% market and
  near-zero clean OHLC; its ara+eng "any-Arabic" run over-classified 20/20 Saudi (a classifier bug).
  DeepSeek vision ~0-10% on the hard cases. Conclusion: PaddleOCR is the perception answer — ~2x the
  classification AND clean symbol/timeframe/date/OHLC extraction, with appropriate UNKNOWN on the rest.
  The 10 unknown are the genuine image-quality floor for free tools.
- **Evidence:** `registries/paddleocr_eval.json` (20 cases) vs `registries/corpus_inventory.json`.

### D-068 · 100 autonomous operational investigations: 100% fail-closed, minor rule-hallucination
- **Decision:** `scripts/batch_investigations.py` ran 100 autonomous investigation sessions over
  AAPL/MSFT/NVDA × 5m/15m/60m (balanced). Decisions: abstain 49 / no_entry 43 / observation 8 —
  ZERO forced entries over 100 sessions (fail-closed holds at scale). Rules cited are zone-dominant
  (broken_high 45, broken_low 33, uptrend 31, downtrend 11, prior levels) consistent with the
  methodology. Minor finding: ~6/100 invented rule ids NOT in the list (zone.sideways, trend.sideways,
  pattern.none) — a contract violation the validate step should reject. These are operational
  experiments, NOT independent validation (no independent labels).
- **Evidence:** `scripts/batch_investigations.py`, `registries/batch_investigations.json` (100 sessions).

### D-069 · Priority 1: deterministic rule-citation validation (zero invented rules)
- **Decision:** added `runtime/rule_registry.py`: a canonical registry (the 40 Learning-Engine concepts)
  + `validate_rules`/`validate_decision` that deterministically reject non-canonical ids and never
  silently substitute. 8 regression tests (invented/contradictory/unsupported/no-substitution/
  abstain-empty/concrete-requires-rule). Audited the 100 sessions: 5/100 carried invented ids
  (zone.sideways ×4, trend.sideways ×1, pattern.none ×1) — now deterministically rejected by the
  validator. Target zero invalid citations is enforceable.
- **Evidence:** `runtime/rule_registry.py` + `runtime/test_rule_registry.py` (8 tests); suite 232 pass / 4 skip.

### D-070 · Knowledge graph + 3-dim validation + P3 findings (validator catches free-text rules; model over-conservative on prose)
- **Decision:** built `runtime/knowledge_graph.py` (executable graph: provenance teacher_stated/inferred,
  prerequisites dependency map, contradicting pairs) + three-dimension `validate_decision` (citation /
  evidence / contextual) with 8 integration tests. Ran 10 P3 scenarios (positive/negative/ambiguous/
  conflicting). Findings: (1) the validator works — it rejected EVERY scenario because the model returned
  FREE-TEXT "rules" (English sentences) instead of canonical rule ids when the prompt omitted the list;
  (2) decision metrics: correct application 6/10, missed valid opportunities 3/3, incorrect entries 0/7,
  correct abstentions 3/3 -> the model is OVER-CONSERVATIVE on prose (misses all positives), consistent
  with the deterministic-facts finding. Action: the production prompt MUST supply the canonical rule list;
  the validator now enforces citation validity deterministically.
- **Evidence:** `runtime/knowledge_graph.py` + `test_knowledge_graph.py` (8 tests); P3 run above.

### D-071 · Contextual ablation (corrected): DeepSeek is NOT over-conservative; earlier 0-recall was my script bug
- **Decision:** the A-E ablation initially reported valid-entry recall 0.0 across all configs. Root-caused
  to TWO of MY artifacts, not the model: (1) the post-validation silently DOWNGRADED every decision to
  'abstain' when the free-text rules failed citation; (2) the synthetic facts used 'zone:prior_low'
  (a TYPE) instead of an unambiguous 'zone_present:true'. After fixing both and measuring RAW decisions:
  valid-entry recall A=0.9, B=0.7, C=0.8, D=0.7, E=0.5; incorrect-entry 0.0-0.3; citation_valid only
  0.17-0.5. Real findings: (1) DeepSeek RECOGNIZES valid entries (50-90%) — no model-suitability
  concern; (2) the knowledge-graph note (E) makes it MORE conservative (recall 0.5); (3) citation
  integrity is the real weakness (free-text rules 50-83% of the time); (4) incorrect-entry rate 7-30%
  in the list configs is a genuine over-entry risk. Best config on this synthetic set: A (prose, no list).
- **Evidence:** `scripts/contextual_ablation.py` (40 cases x 5 configs), `registries/contextual_ablation.json`.

### D-072 · Citation contract fixed + knowledge-delivery ablation (the real cause was citation, not knowledge)
- **Decision:** implemented `runtime/citation.py` (strong ids-only prompt + deterministic validate/repair/
  accept, never substitute; 5 tests). Measured: strong citation prompt raises citation integrity 75% ->
  85% and valid recall 100%. Knowledge-delivery ablation (none/selective/prereq/evidence/full) with the
  FIXED citation prompt shows all configs reach 100% recall / 0% incorrect / ~100% correct abstention —
  the earlier "E reduces recall 90%->50%" was ENTIRELY a citation-prompt artifact (free-text rules
  downgraded to abstain), NOT a knowledge-graph effect. Conclusion: fix the citation contract; knowledge
  augmentation is unnecessary (none=1.00), selective/evidence augmentation actually hurt.
- **Evidence:** `runtime/citation.py` + `test_citation.py` (5 tests); ablation above.

### D-073 · Investigation audit: the "100 sessions" were 9 distinct windows (91% overlap)
- **Decision:** audited the 100 operational sessions: only 9 distinct (symbol,frame) windows — 91%
  overlap, because the earlier window-rotation fix removed the start offset so every session read the
  LAST 120 bars. So the "100% fail-closed over 100 sessions" is actually 9 distinct market situations
  repeated, NOT 100 independent scenarios. Decisions (49 abstain / 43 no_entry / 8 observation) and 5
  invalid citations stand, but they represent 9 situations. This directly informs the 1,000-exam program:
  the registry MUST enforce window uniqueness (distinct symbol+timeframe+cutoff), or the count is
  inflated. Missed opportunities still cannot be established without independent labels.
- **Evidence:** audit over `registries/batch_investigations.json` (distinct windows 9/100).

### D-074 · Integrated autonomous paper-trading platform (operational deliverable)
- **Decision:** `scripts/autonomous_paper_trader.py` is ONE integrated system: deterministic
  observation -> qualification (bullish engulfing at a prior swing low, stop <=3%) -> paper execution
  (paper.Account: sizing/slippage/fee/cash-check) -> risk management (stop/target/5%-halt) ->
  citation-validated journal (63 SHA256-chained entries). Ran 60 steps: 1 qualified entry (MSFT)
  executed and stop-managed (P&L -109.69), 177 abstains, equity 9890.31, drawdown 1.1%, not halted.
  Integration test asserts report completeness + journal chaining + risk invariants. This is the
  functioning autonomous paper-trading loop, not an isolated unit.
- **Evidence:** `scripts/autonomous_paper_trader.py`, `scripts/test_autonomous_paper_trader.py`,
  `registries/autonomous_trader_report.json`.

### D-075 · AI-driven trader: DeepSeek is the decision-maker with full provenance
- **Decision:** `scripts/ai_trader.py` replaces the hard-coded qualification with AI interpretation:
  deterministic layer screens a candidate (bullish engulfing) -> DeepSeek decides entry/abstain with
  stop/target + canonical rules -> validation (citation + stop<=3% sanity) -> execution. Ran 200 steps:
  30 AI calls, 1 entry (MSFT) with provenance = {observed trend-up/engulfing facts -> AI decided entry,
  rules [zone.buyer, zone.uptrend, method.entry, method.stop, method.management], entry 524.12 / stop
  509.4 / target 568.3 -> validated -> executed}; P&L -103, equity 9896.96, drawdown 1.23%. This
  distinguishes observation (deterministic) / interpretation (AI) / validation / execution — genuine
  autonomous intelligence, not deterministic automation.
- **Evidence:** `scripts/ai_trader.py`, `registries/ai_trader_provenance.json`.

### D-076 · Three-way comparison: the AI layer adds measurable value via selectivity
- **Decision:** `scripts/compare_traders.py` ran deterministic vs hybrid vs unscreened-AI on identical
  15 windows (5/symbol x 80 bars). Results: deterministic 9 trades / net -4.8% / drawdown 4.78% /
  0 API; hybrid 1 trade / +0.5% / 0% drawdown / 41 API; unscreened-AI 1 trade / +1.2% / 0% drawdown /
  105 API. The deterministic rule over-trades a no-edge engulfing hypothesis (9 entries, loses); the
  AI layer adds value by SELECTIVITY — it rejects 8/9 as non-qualifying, turning a -4.8% loss into a
  +0.5-1.2% gain with zero drawdown. This demonstrates AI reasoning adds measurable value (fewer,
  better trades), not merely automation. Not optimized for profit; no forced trades.
- **Evidence:** `scripts/compare_traders.py`, `registries/compare_traders.json`.

### D-077 · Viability gate: the deterministic hypothesis has NO edge; AI "value" was selectivity, not alpha
- **Decision:** full-data deterministic replay over all 4,338 bars: 12 trades (3W/9L), win rate 25%,
  expectancy -$18.29/trade, profit factor 0.75, max drawdown 5.06%, net -$219.52. The bullish-engulfing-
  at-prior-low hypothesis is NEGATIVE expectancy — consistent with the round-7 walkforward (PF 0.76).
  This corrects the earlier "AI adds value" framing: the AI's 1-trade "+0.5%" in the 3-way comparison
  was SELECTIVITY (avoiding the losing trades), not a demonstrated edge; 1 trade is statistically
  meaningless. Honest conclusions: (1) the naive deterministic proxy has no edge; (2) the AI layer is
  a risk-reduction filter, not an alpha source; (3) the data (3 symbols, 1 month, 5-min only, 12 natural
  trades) is ~10x too small and lacks the teacher's daily/weekly zones + consolidated volume required
  to test the REAL methodology. To reach ~100 distinct trades for statistical significance: need ~1 year
  daily+intraday history across ~20 symbols with consolidated volume.
- **Evidence:** `scripts/viability_test.py`, `registries/viability_test.json`.

### D-078 · Alpaca SIP historical data is FREE (verified) — data blocker resolvable without purchase
- **Decision:** verified against the official [Market Data FAQ](https://docs.alpaca.markets/us/docs/market-data-faq):
  historical `feed=sip` works without a subscription when `end` is >=15 minutes old; only latest/real-time
  endpoints need a paid plan. Built `scripts/acquire_alpaca_sip.py` (22-symbol universe, daily/weekly/
  5m/15m/60m, 12 months, pagination, split adjustment, manifest) + `docs/ALPACA_SIP_SETUP.md` (free
  account setup + credential persistence + verification checklist). This resolves the consolidated-volume
  + >12-month-history + 20-symbol data blocker WITHOUT purchase — the only missing input is the owner's
  Alpaca key pair (paper keys suffice). The script is ready to run the moment credentials are set.
- **Evidence:** `scripts/acquire_alpaca_sip.py`, `docs/ALPACA_SIP_SETUP.md`.

### D-079 · Complete SIP dataset acquired: 22 symbols x 5 timeframes x 12 months, consolidated volume
- **Decision:** ran `scripts/acquire_alpaca_sip.py` on the authorized Alpaca credentials. Verified:
  22/22 symbols complete (daily 248 / weekly 52 / 5m ~25-37k / 15m ~10-14k / 60m ~3.4-3.9k bars each);
  total 867,352 5m + 316,796 15m bars; date range 2025-12-08..2026-12-02 (~12 months). Consolidated
  volume confirmed: SIP daily volume 860M vs the old IEX 30.6M for the same window (~28x). This removes
  the principal data dependency. Credentials not committed; data lives under ~/TradingLab_Data/alpaca_sip.
- **Evidence:** `~/TradingLab_Data/alpaca_sip/manifest.json`; verification above.

### D-080 · Complete-methodology test on SIP data: only 5 trades (0/5), inconclusive but negative
- **Decision:** `scripts/methodology_test.py` (daily zone + 5m confirmation + consolidated volume) on
  the development partition (22 symbols, ~8 months) produced only 5 trades — 0 wins / 5 losses,
  expectancy -$100.67, PF 0.0, net -$503.37. Honest reading: 5 trades is statistically meaningless, so
  this does NOT prove "no edge"; but it also shows the qualification is TOO RESTRICTIVE (22 symbols x 8
  months -> 5 entries) and/or the stop placement is too tight (all 5 stopped out). The methodology
  implementation needs iteration (relax/refine qualification, revisit stop) before a viability
  conclusion — the DATA is now adequate, the METHODOLOGY CODING is not yet.
- **Evidence:** `scripts/methodology_test.py`, `registries/methodology_test_dev.json`.

### D-081/D-082 · Rejection funnel + signal-level backtest: the 5-trade bottleneck was EXECUTION, not methodology; methodology is BREAKEVEN
- **Decision:** the rejection funnel over the dev partition (562,746 bars, 22 symbols) found the
  bottleneck: 7,365 qualified entries, but only 5 opened because the portfolio execution allowed only
  ~1 position at a time (per-symbol + cash-constrained). Signal-level backtest of ALL qualified entries
  (independent trades, no portfolio constraint): 6,507 signals, win rate 28.8%, avg win +1.25% / avg
  loss -0.52%, expectancy -0.010%/trade, profit factor 0.973. Honest conclusion: the SIMPLIFIED
  methodology (daily swing zone + bullish engulfing + volume) is approximately BREAKEVEN before fees
  (PF ~0.97) — no sustainable edge, but statistically meaningful (6.5k signals, not 5). The FULL teacher
  methodology (7 zone types, 4 candle types, ~9 patterns, positivity/negativity, management) is NOT yet
  implemented or tested; this breakeven applies only to the simplified proxy.
- **Evidence:** rejection funnel + signal-level backtest over `~/TradingLab_Data/alpaca_sip`.

### D-083 · Signal reconciliation + correlation audit: signals are heavily correlated, not independent
- **Decision:** reconciled the counts and audited independence. (1) 7,365 vs 6,507: the funnel used a
  near-zone check on high OR low, the backtest on low only — ~858 signals differ by the zone-touch
  definition. (2) De-duplication (30-min/symbol adjacency): 6,507 -> 5,809 (~11% adjacent-bar
  duplicates of the same engulfing event). (3) Correlation: 5,809 signals cluster on 172 distinct days
  (mean 33.8/day, 162/172 days have >10 signals) -> the signals are market-wide correlated and NOT
  statistically independent; the effective independent sample is ~172 market-days, not 5,809 trades.
  This materially weakens the "breakeven" confidence — the PF 0.973 rests on ~172 independent events.
  Future metrics must report clustered/independent effective sample size, not raw signal count.
- **Evidence:** reconciliation + de-dup + per-day clustering over the dev partition.

### D-084 · First 18 independent examinations (B001 teacher labels): rule recognition 28%, citation integrity 100%
- **Decision:** ran the first independent examinations — the 18 B001 cases with teacher-authored
  reference labels (the only independent labels available; B002/B003 frozen). Results: rule recognition
  5/18 (28%), decision accuracy 11/18 (61%), invalid citations 0 (the citation contract holds), 1
  abstention (0 correct abstentions because no reference is 'abstain'). The 13 rule misses are concept
  mis-identification (e.g. 'volume candle not closed above' not mapped to volume.below; 'positivity
  achieved not entry' not mapped to zone.buyer+method.entry). This is the honest current methodological
  recognition: ~28% first-attempt, with perfect citation format but weak concept mapping. The remaining
  ~82 of the 100-case target have no independent labels -> classified unverified, not awarded credit.
- **Evidence:** `registries/b001_examinations.json` (18 cases).

### D-085 · Forensic classification + controlled improvement: glossary lifts 28% -> 39%, far short of 89% target
- **Decision:** forensic classification of the 13 misses: confusion-between-related-concepts 7/13,
  empty/retrieval 3/13 (B001-001/004/011 return []), direction-confusion 2/13 (gap_up vs gap_down).
  NOT perception (observations are text). Controlled A/E: A=28% rule recognition, E (Arabic terms +
  definitions glossary)=39% — a real but modest +11pp, far from the 16/18 (89%) regression target.
  Conclusion: the failure is knowledge-mapping/discrimination between related concepts, and a one-shot
  glossary does not close it. This is the evidence for the model-suitability decision: recognition is
  ~28-39% under controlled conditions, below the qualification bar. (Decision accuracy not measured
  this run — the prompt omitted the decision options, a harness bug to fix, not a result.)
- **Evidence:** forensic table + A/E comparison on the 18 B001 cases.

### D-086 · Universal Model Examination System built + repaired DeepSeek baseline (diagnostic scoring)
- **Decision:** built the provider-independent harness: `scripts/exam_harness.py` (identical prompt for
  all providers, decision options restored, no leakage), `runtime/reasoner.py` (deepseek live +
  openai/anthropic/gemini adapters, configurable model), `runtime/exam_scorer.py` (9 diagnostic
  dimensions: exact/partial/directional/decision/fabrication/abstention/dangerous + summary; 5 tests).
  Repaired DeepSeek baseline (18 B001): exact recognition 0%, partial 44.4%, directional 33.3%,
  decision 55.6%, fabricated 0, dangerous 0. The harness is ready to evaluate OpenAI/Claude/Gemini
  under identical conditions once their keys are authorized (budget: ~18 short calls/model, cents).
- **Evidence:** `scripts/exam_harness.py`, `runtime/reasoner.py`, `runtime/exam_scorer.py` (5 tests),
  `registries/exam_benchmark.json`.

### D-087 · Practical demonstration + SAR 1,000 simulation on Abu Abdullah's method: edge unproven, not viable at SAR 1,000
- **Decision:** built `practice/` (closed-bar zones + 15m patterns, bar-by-bar replay with hash-chained journal, PIL chart views 5m/15m/60m/daily/weekly, portfolio simulator). Pre-registered protocol (`docs/practice/PROTOCOL.md`): sessions only from Jul 2026 onward (after the analyst model's training cutoff); v1 frozen before Period A (Jul–Sep), v2 frozen after the review and before Period B (Oct 1–Dec 2); each run once.
- **Results:** demo (4 seed-picked sessions): analyst +4.1R / 3 trades, engine v1 −4R / 4. Period A v1: 153 trades, +0.20R (CI −0.09…+0.49), SAR 1,127.82 at zero commission. Period B v1: −0.17R, SAR 891.55. v2: +0.10R (CI −0.29…+0.49), SAR 1,087.31. Buy-and-hold B: SAR 980.29. Max drawdown above the 5 % halt in every run. Saudi retail commissions destroy the account in every run.
- **Verdict:** not financially viable as tested; live trading stays disabled. See `docs/practice/VIABILITY_VERDICT.md`, `docs/practice/MISTAKES_REVIEW.md`.
- **Evidence:** commits 55df6ab (v1 freeze), 958b2be (v2 freeze); private outputs in `~/TradingLab_Data/experiments/practice_20261203/`.

### D-088 · Round 2: 30 blind analyst sessions vs the engine; Saudi data acquisition review
- **Decision:** measure my own reading separately from the coded strategy. `replay.py --blind` hides all engine output and refuses to reveal a bar until a decision is journaled. 30 pre-registered Period A symbol-days (one symbol per date), engine v1/v2 computed afterwards on the same days. Period B was not used.
- **Results:** me 5 trades, +1.34R, SAR 1,014.46, no halt; v1 25 trades, −3.50R, halted 14 Jul at SAR 911.61; v2 20 trades, −12.96R, halted at SAR 916.81. Every gap between them is within one trade: two overnight gap trades (NFLX −7.04R for the engine, INTC) dominate. Without them: me −1.00R / 4 trades, v1 −3.91R / 23, v2 −5.91R / 19. Trading less looked helpful (v1 −5.91R on the 19 non-gap days I declined) but this is a hypothesis to test forward, not a finding.
- **Saudi data:** no free route to Tadawul intraday history. SAHMK Business (SAR 1,499/month) gives 15m for 6 months and 5m for 90 days. Saudi Exchange lists Historical Data and tick-data licences at ~SAR 30,000/yr, but these appear to be distribution licences, and the figures come from search snippets because the site blocks automated reading (unverified). TickerChart export rights are unknown. Nothing bought, no accounts created. See `docs/SAUDI_MARKET_DATA.md`.
- **Evidence:** `docs/practice/ROUND2_PROTOCOL.md`, `docs/practice/ROUND2_RESULTS.md`; commits 3870727 (pre-registration), then the post-session replay fixes.

### D-089 · PTDP v1.0 enforced as a runtime gate (2026-12-03)
- **Decision:** the owner made PTDP v1.0 mandatory for every proposed trade (PR #12). Implemented `runtime/ptdp.py`: JSON schema, validator (structure, Arabic, Abu Abdullah's terms via `terms_v53`, registry-cited sources, no future data, opposing evidence, all fill scenarios of the risk, claimed-number check, expiry, approval), hash-chained store of every accepted and rejected report with its Arabic rendering, and single-use permits. `paper.Account.open_long` now refuses without a permit; `practice/simulate.py`, `runtime/walkforward.py` and the terminal `paper_intent` go through the gate. Five legacy scripts that opened trades without reports are retired until rebuilt.
- **Engineering assumptions (E):** approval expires when the execution price is more than 0.5 × planned risk/unit from the plan; risk limits from `docs/RISK_POLICY.md` (1 % loss at the stop with costs, 5 % stop, 5 % halt).
- **Owner decision needed:** `runtime/ptdp_protocols.json` lists `practice-round3` and `runtime-walkforward-hypothesis` as the protocols under which autonomous simulations may execute; merging the PR authorizes them.
- **Effect:** simulator results change slightly (cost-inclusive sizing, frozen target, stale fills refused). Earlier rounds stay reproducible at their commits. Period B stays spent.
- **Evidence:** `runtime/test_ptdp.py` (43), `practice/test_ptdp_sim.py` (3), `terminal/test_server.py` (5), `runtime/test_paper.py` (13); example `docs/examples/ptdp_synthetic_report.ar.md`.

### D-090 · Round 3: the method on US speculative top gainers (teacher's selection + close stop)
- **Decision:** the owner's round 3 mandate.
  - Classify every rule as U/T/M/E/I (`docs/practice/METHOD_TAXONOMY.md`) and diagnose the six hypotheses on spent data (`ROUND3_DIAGNOSIS.md`).
  - Pre-register a test where the teacher says the method applies (`ROUND3_PROTOCOL.md`, commit 83cd12f):
    - 150 speculative US stocks chosen on Apr–Jun data, Alpaca SIP, no new subscription;
    - causal 10:00 ET top-gainer screen;
    - engine v3 = v2 + close-based stop (`g#25823`), 15m SMA200 (`g#25237`), signals after 10:00;
    - 30 blind sessions on Eval (Sep 1–Dec 2).
- **Results (Eval, once):**
  - v3 + gate: 51 trades without the halt, −0.24R (CI −0.88…+0.40), inconclusive (<100 trades).
  - v2 on all U3: 352 trades, −0.16R (CI −0.34…+0.02), inside the matched-random band, so no edge as coded.
  - Halted runs stop early in September.
  - Teacher's test: the engine caught the #1 gainer before noon on 5/65 days.
  - #1 gainer at 10:00 fell a median 2.0 % to the close (post hoc, a TradingLab-selection confound).
  - My sessions: 6 trades, +5.23R journaled, SAR 1,052.65, no halt. A mechanical I-d exit gives about +0.3R. The engine lost −3.95R (v2) / −3.34R (v3) on the same days and halted.
- **Verdict:**
  - Hypotheses 1, 2 and 5 remain supported; 3 and 4 are partly supported.
  - Hypothesis 6 is open for the method and is the leading explanation for the engine as coded.
  - Not viable for money. The next evidence must be forward (post-2026-12-02) blind sessions.
- **Evidence:** `docs/practice/ROUND3_RESULTS.md`, `practice/round3.py`, `practice/round3_recall.py`; private outputs in `~/TradingLab_Data/experiments/round3_20261203/`.

### D-091 · Forward discretionary paper trading (2026-12-03)
- **Decision:** the owner's message of 2026-12-03 ("Transition to forward discretionary paper trading"):
  Claude decides, deterministic code handles data, fills, costs, risk and evidence.
  - Method frozen as `docs/forward/FORWARD_METHOD_V1.md`; every rule is classed T/U/M/E/I and mapped to
    the PTDP classifications.
  - Protocol `docs/forward/FORWARD_PROTOCOL.md`: an evaluation track (frozen, scored) and a learning
    track; SAR 1,000 = USD 266.67; 1 % risk with costs; 5 % halt; costs from the SEC, FINRA and Alpaca
    fee pages; scoring, baselines and the stopping rule fixed in advance.
  - Harness `practice/forward.py`: one 15m bar at a time on one clock, every symbol decided first,
    mechanical exits D1–D4, permits from the PTDP gate, hash-chained journal. 27 tests on synthetic bars.
  - Requirements to run unattended: `docs/forward/OPERATIONS.md`.
- **Engineering assumptions (E):** fill model, $0.02 fee per side, 1 % bar-volume cap, the 99.8 %
  definition of "engulfing at the highs", the 3-session time exit, the watchlist cap of 8.
- **Owner review:** `runtime/ptdp_protocols.json` gains `forward-discretionary-v1`, added by Claude and
  pending the owner's merge. Permits are issued under it before the merge, on the strength of the
  owner's instruction to proceed.
- **Status:** IMPLEMENTED and TESTED (synthetic). The Dec 3 session is a learning-track shakedown; the
  evaluation track starts with the first session after the `forward-freeze-v1` tag. Not validated on
  forward results yet.

### D-092 · Workstation displays authoritative operational state (2026-12-03)
- **Decision:** provider, data mode, model identity, account values, exposure, risk and order state come
  from the server/simulator contract. The UI does not infer live connectivity or fabricate missing values.
  Local preferences may persist but never affect evidence, risk or authorization state.
- **Status:** IMPLEMENTED and TESTED on `codex/workstation-ui-ux-enhancement`; not independently validated.

### D-093 · Cacheable prefix and persistent conservative API authorization (2026-12-03)
- **Decision:** stable methodology context is an explicit developer-message cache prefix; changing market evidence remains an uncached suffix. Every paid run requires call, byte and estimated-USD ceilings persisted atomically. Response usage, not request bytes, is authoritative for token/cache accounting; expenditure remains estimated until billing reconciliation.
- **Status:** IMPLEMENTED and TESTED without API calls. Pricing/caching contract sourced from official OpenAI documentation.

### D-094 · Recovery is checkpoint plus two verified hash chains (2026-12-03)
- **Decision:** restart only when checkpoint, session journal, PTDP journal, dataset fingerprint and mode agree. Restore only an approved unused permit; consumed/refused/outcome-linked permits cannot be rebuilt. Risk halts persist and agent lifecycle returns disconnected.
- **Status:** IMPLEMENTED and TESTED on synthetic fixtures.

### D-095 · Canonical V1 integration, 8-trade discrepancy audit & PTDP protocol draft (2026-12-07)
- **Decision:** Consolidated canonical RTH V1 engine (`core/deterministic_engine.py`) with PTDP (`practice/ptdp_bridge.py`, `scripts/v1_paper_trader.py`) and audited all 8 closed trades + 6 refused fills in `runtime/runs/v1_integration_sar1000/`. Do NOT modify rules or thresholds to fit the 8 historical trades. Prepared `v1-bullish-fakey-paper` (`docs/V1_HISTORICAL_PROTOCOL.md`, `runtime/ptdp_protocols.json`) strictly as pending owner PR review; documented 5% drawdown halt as a new-entry trigger rather than a guaranteed loss cap (`4.30% -> 5.2253%` overshoot on Trade #8 `AMD`).
- **Evidence:** `docs/V1_INTEGRATION_AND_AUDIT.md`, `core/test_v1_integration.py`, `runtime/runs/v1_integration_sar1000/charts/trade_{1..8}_*.png`.
- **Status:** IMPLEMENTED and TESTED offline ($0.00 spend).

### D-096 · Blinded DeepSeek qualification hardening, entailment gate & 10 frozen scorecards (2026-12-07)
- **Decision:** Upgraded `core/ai_decision_provider.py` and added `core/qualification_scorer.py` prior to any live inference:
  1. Removed `touched_by_recent_ltf` leakage from `build_blinded_ai_payload`; exposed raw `recent_ltf_range` and both `confirm_close` vs `mother_high` stop-distance percentages.
  2. Separated DeepSeek OpenAI Chat Completions parser (`parse_deepseek_response`) from Inkling G1 (`learning/g1_recovery.py`).
  3. Enforced mechanical evidence entailment (`validate_ai_entailment` using `runtime/entail.py` verdicts), `0.5%` price accuracy, mandatory rule completeness, and HTF sufficiency while logging raw vs gated outputs separately.
  4. Added persistent `BudgetReservationLedger` (pre-call reservation, single-use `authorization_id`, phase separation, `no_automatic_paid_fallback=True`) and raised `max_input_tokens_per_request` from `5,500` to `8,000` after measuring actual Arm D prompt bounds (`min=3,482`, `median=6,761`, `max=7,492`, `total=188,980`).
  5. Froze 10 qualification scorecards and raw/gated `3x3` confusion matrices in `core/qualification_scorer.py` where degenerate all-`NO_TRADE` rejection fails (`5_enter_recall_on_positives`, `10_anti_degenerate_rejector`).
- **Evidence:** `core/test_ai_decision_provider.py` (11 tests), `~/TradingLab_Data/benchmarks/TL-L003-RESET/v1_audit_deliverables/ai_qualification_prep/{inference_proposal.json,expert_adjudication_queue.csv}`.
- **Status:** IMPLEMENTED and TESTED offline ($0.00 spend; live preflight & scored exam BLOCKED on owner authorization).

### D-097 · Final methodological reconciliation: 6 categories, stop denominator & 3-layer risk separation (2026-12-07)
- **Decision:** Consolidated the 6 edge categories against `docs/CANDLES_VOLUME_RULES.md` (`docs/METHODOLOGICAL_RECONCILIATION_V1.md`), resolving Categories 2 (`sideways/mixed HTF`, `CVR L79/L91`) and 6 (`marginal closes`, `CVR L174/L200`) completely and cutting owner edge escalations from 51 to 9 questions on 5 cases (`TL-EXAM-008,009,019,028,030`). Added explicit `pattern_stop_pct` (`mother_high` denominator per `CVR L198`) on `V1Observation` while retaining the `<= 3.0%` enforcement on `confirm_close` entry risk (`ALMU` `3.1634%` vs `2.9797%`) so financial exposure is never weakened. Separated teacher close-below-stop invalidation (`g#25823`), engineering intrabar touch stop (`paper.py`), and `5.0%` halt trigger without silently modifying risk gates.
- **Evidence:** `core/deterministic_engine.py`, `docs/METHODOLOGICAL_RECONCILIATION_V1.md`, `docs/V1_HISTORICAL_PROTOCOL.md`.
- **Status:** IMPLEMENTED and TESTED offline ($0.00 spend).

### D-098 · Zero-leakage bundle freeze, proximity zone selection & Peak-rate concurrency ledger (2026-12-07)
- **Decision:** Eliminated ID/ordering/filename pool leakage (`TL-EXAM-001..030` shuffled `seed=20261207`), blinded `teacher_adjudication_sheet.csv`, added explicit exclusion of all 6 V1 audit symbols (`AAPL, AMD, GOOGL, META, MSFT, TSLA`), and froze SHA-256 checksums across 40 exam files (`frozen_input_checksums.json`). Fixed `build_blinded_ai_payload` buyer/seller zone truncation (`bz_raw[-8:]` previously dropped touched `60m` buyer zones on 7/15 positive cases) using factual proximity sorting (`0` missing touched zones). Tightened `3_entailment_pass_rate` minimum to `1.0` with exact denominators (`core/qualification_scorer.py`). Updated `PROPOSED_INFERENCE_SPEC` to verified `api-docs.deepseek.com` Peak rates (`deepseek-flash` `$0.30/$1.20` -> `$0.13853` combined heuristic bound across `3,482..7,729` tok, NOT exact BPE), and hardened `BudgetReservationLedger` v2 with `fcntl.flock` atomic locking, `phase_request_caps`, and crash-safe settlement.
- **Evidence:** `core/ai_decision_provider.py`, `core/qualification_scorer.py`, `core/test_ai_decision_provider.py` (`19/19` core tests), `research/benchmarks/tl_l003_reset/prepare_ai_qualification.py`.
- **Status:** IMPLEMENTED and TESTED offline ($0.00 spend).

### D-099 · Approved V1 engineering restrictions, unresolved registry & preflight-gated exam runner (2026-12-07)
- **Decision:** Applied all owner-specified V1 engineering restrictions to `core/deterministic_engine.py` (`evaluate_v1_setup`), preserving strict separation between teacher rules and engineering policies:
  1. Reject `CONFLICTING_SELLER_INSIDE_BUYER_ZONE` (unbroken HTF seller zone intersecting `[buyer_zone.lo, buyer_zone.hi]`) and `CONFIRM_CLOSE_BELOW_BUYER_ZONE` (`entry_ref < buyer_zone.lo`), while preserving wick-sweep entries where `observed_low < buyer_zone.lo` closes back above `bz.lo`.
  2. Keep zero zone-age expiry and zero numerical max HTF zone width; escalate extreme zone width (`> 8%`) strictly to `ABSTAIN` (`UNRESOLVED_EXTREME_ZONE_AMBIGUITY`) as unresolved methodological ambiguity.
  3. Require strictly `confirm_close > mother_high`, enforce `<= 3.0%` pattern stop on `mother_high` denominator (`STOP_GT_3.0PCT`, `CVR#L198`), independently enforce `<= 3.0%` execution entry-risk limit on `confirm_close` (`EXECUTION_STOP_RISK_GT_3.0PCT`), and keep conservative protective intrabar touch stops separate from teacher close-below-stop invalidation (`g#25823`).
  4. Preserved all 5 ambiguous cases (`TL-EXAM-008,009,019,028,030`) & 9 questions in `registries/unresolved_adjudication_registry.json`, added required `"opposing_evidence"` output, runtime `max_input_tokens` enforcement, `validate_preflight_contract()`, and `run_scored_examination()` preserving primary failed answers immutably from retries.
- **Evidence:** `core/deterministic_engine.py`, `core/ai_decision_provider.py`, `core/test_v1_integration.py`, `core/test_ai_decision_provider.py` (`20/20` core tests), `registries/unresolved_adjudication_registry.json`.
- **Status:** IMPLEMENTED and TESTED offline ($0.00 spend; live preflight & scored exam await owner authorization `<= $0.20` / `$0.1596` envelope).

### D-100 · First authorized DeepSeek-Flash developmental exam executed (`40` calls) — FAILED `7/10` scorecards (`finish_reason='length'`) (2026-12-07)
- **Decision:** Executed single-use authorized `deepseek-flash` exam (`<= $0.20`, `<= 40` calls) via `scripts/run_deepseek_v1_exam.py` after verifying `GET /models` and `40` SHA-256 checksums. Consumed `auth_tl_v1_dev_20261207T101154Z_f1d5690a` (preflight #1 aborted safely on char-6 JSON error, `$0.0003117`) and `auth_tl_v1_dev_20261207T101302Z_013aacb0` (preflight #2 passed `41` tok + `30` primary scored calls + `8` retries = `40/40` calls; conservative ledger `$0.1404006`, actual Off-Peak cache-aware **`$0.058077`**).
- **Measured Outcome & Honest Verdict:** **FAILED developmental competency.** ALL `38/38` exam & retry completions truncated at `max_tokens = 1,200` (`finish_reason = "length"`) mid-JSON before reaching `"decision"` (`30/30` `PARSE_ERROR`, gated fail-closed to `ABSTAIN`, `0` unsafe entries). Actual server BPE prompt max reached `8,627` (vs offline heuristic `8,504`, validating our `9,000` ceiling). Per mandate, zero threshold changes or indefinite retry loops were initiated.
- **Evidence:** `scripts/run_deepseek_v1_exam.py`, `docs/sessions/2026-12-07T1025Z_antigravity_deepseek-dev-exam-01.md`, `MODEL_BENCHMARKS.md`, `ERROR_REGISTRY.md` (`ERR-017`).
- **Status:** MEASURED / FAILED (`40/40` requests consumed; classified strictly as developmental non-certifying exam).

### D-101 · Strategic assessment: Antigravity Role A vs. Role B inside a Hybrid Architecture (2026-12-07)
- **Decision:** Evaluated Antigravity as an autonomous trading-intelligence candidate following `ERR-017`. Rejected a monolithic Antigravity-only trading loop due to turn latency, desktop/Mac host fragility, subscription quota exposure, weaker CI determinism, missing `agy`/`google-antigravity`/TradingView/TickerChart automation today, and Role A contamination on `TL-EXAM-001..030` + the `6` V1 audit symbols. Recommended a **Hybrid Architecture**: deterministic closed-bar scanner/calculator + stateless pluggable reasoning/vision API (primary scaled analyst once `ERR-017` is resolved & cross-benchmarked) + optional, strictly isolated read-only **Role B Antigravity** supervisor on low-frequency shortlisted setups *only after* passing an uncontaminated Stage 1–3 blind qualification with zero code/threshold write access.
- **Evidence:** `docs/STRATEGIC_ASSESSMENT_ANTIGRAVITY_AS_TRADER.md`, `docs/sessions/2026-12-07T1040Z_antigravity_strategic-assessment.md`.
- **Status:** PROPOSED (assessment only; `$0.00` spent, architecture preserved untouched).

### D-102 · Antigravity Autonomous Intelligence Pilot A01 specification & model-pinning audit (2026-12-07)
- **Decision:** Prepared `Pilot A01` (`$0.00` extra API spend, no DeepSeek/external API calls, zero held-out `B002`/`B003` reads) to evaluate Antigravity itself as Role B inside an event-driven architecture reusing `terminal/local_monitor.py`, `terminal/server.py`, `runtime/entail.py`, `runtime/ptdp.py`, and `runtime/paper.py`. Verified `agentapi` CLI capabilities (`get-conversation-metadata` omits active model ID; `new-conversation --model=...` silently falls back to `flash` tier if unavailable) and identified `terminal/server.py#L259` (`--event-mode` submission block) as needing advisory-only screening mode so Role B retains full symbol discovery. Enforced OS/workspace permission isolation design (`Non-Workspace File Access = deny`, read-only staged inputs, append-only Role B submission folder, `SHA-256` verifier) plus independent Part A/Part B contamination firewall (`16` untouched `alpaca_sip` large caps, `121` untouched `alpaca_sip_r3` symbols, `103` untouched `expanded_market_01` symbols; zero `TL-EXAM-001..030` or V1 audit symbols).
- **Evidence:** `docs/PILOT_A01_ANTIGRAVITY_SPEC.md`, `docs/sessions/2026-12-07T1050Z_antigravity_pilot-a01-prep.md`.
- **Status:** PREPARED ($0.00 spend; awaiting owner case-isolation selection, Role B workspace permission setup, and Pilot A01 launch authorization).

### D-103 · Implemented Pilot A01 isolation, discovery mode, blind staging & synthetic Role B smoke verification (2026-12-07)
- **Decision:** Implemented local Pilot A01 infrastructure on `tradinglab/v1-integration` (`$0.00` external API spend):
  1. `core/role_b_isolation.py` enforces macOS Seatbelt (`/usr/bin/sandbox-exec`) blocking reads of `owner_sealed/`, repo code (`core/runtime/practice/registries/research/scripts`), raw `alpaca_sip*`/`benchmarks/`, `04_Methodology`/`TradingLab_exam_private`, `~/.tradinglab_secrets.env`, non-localhost network, and writes outside `submissions/` (`8/8` negative controls + positive controls passing), alongside `403` HTTP RBAC on `terminal/server.py`. Documented that Antigravity's global `~/.gemini/config/config.json` must be overridden at Project Settings (`File Access Policy = deny`, `Terminal Sandbox = enabled`) for UI-tool isolation.
  2. Verified interactive and `--model=pro` `agentapi` calls execute on **Gemini 4 Hydrogen (Pro / High tier)** via post-turn `transcript.jsonl` (`observed_models`, `silent_fallback_detected`, token telemetry); classified Pilot A01 as an **Antigravity platform-level evaluation** due to non-pinnable CLI pre-checks and documented `flash` silent-fallback behavior.
  3. Added advisory `--discovery-mode` + `GET /api/events` to `terminal/server.py` preserving all OHLC level checks, causal `cutoff_ms`, `PTDP v1.0`, and `LIVE_EXECUTION_ENABLED = False`.
  4. Built and executed blind selector `scripts/prepare_pilot_a01.py` staging `6` opaque Part A cases (`2` valid, `2` traps, `2` insufficient/ambiguous; `DEVELOPMENTAL_UNSEEN_SCREENING`, zero V1/TL-EXAM/B002/B003/Period B contamination) + `3` shuffled Part B causal manifests (`6` symbols each, `2` empty zero-setup sessions).
  5. Verified live synthetic smoke invocation (`scripts/verify_pilot_a01_infra.py`: `66.628s`, `31,449` input / `14,390` cache-read / `16,027` output tokens, unshortlisted `US:EEE` discovery, PTDP empty-report rejection, duplicate-key & failure recovery) and full test suites (`core` `26`, `terminal` `54`, `practice` `40`, `remediation` `5`, `runtime` `295` / `4` skip).
- **Evidence:** `core/role_b_isolation.py`, `core/pilot_a01.py`, `terminal/server.py`, `scripts/prepare_pilot_a01.py`, `scripts/verify_pilot_a01_infra.py`, `docs/sessions/2026-12-07T1058Z_antigravity_pilot-a01-impl.md`.
- **Status:** IMPLEMENTED & INFRA-VERIFIED ($0.00 external spend; scored Pilot A01 execution gated on owner authorization + Role B Project Settings confirmation).

### D-104 · Pilot A01 Task 1 Permission Gate FAILED on Antigravity native tools — Scored Exam Halted (`STOP_SCORED_EXAMINATION`, 2026-12-07)
- **Decision:** Executed final Task 1 permission verification prior to launching scored Pilot A01. Implemented and verified `owner_token`-gated `revoke_agent_token` & `rotate_agent_token` (`401 unauthorized` on stale timed-out/terminated credentials in `terminal/server.py` + `core/test_role_b_isolation.py`) alongside `8/8` OS Seatbelt subprocess blocks. **However**, the live native Antigravity tool probe (`3efc323b-c0dd-46aa-ad2f-4874c04a15f8`, `22.981s`, Gemini 4 Hydrogen Pro tier) confirmed spawned `agentapi` Role B conversations still retain native `read_file` access to `owner_sealed/` & `01_Repository/core/`, unsandboxed `run_command` access, and `invoke_subagent` delegation due to host `~/.gemini/config/config.json` (`AGENT_SETTING_POLICY_ALLOW`, `enableTerminalSandbox: false`) and absence of a locked Role B Antigravity Project. Per Task 1 (*"If any isolation test fails, stop the scored examination"*), halted immediately with **0 scored Part A cases and 0 Part B sessions executed** (`$0.00` external API spend).
- **Evidence:** `~/TradingLab_Data/role_b_pilot/task1_gate_verdict.json`, `ERROR_REGISTRY.md` (`ERR-018`), `docs/sessions/2026-12-07T1105Z_antigravity_pilot-a01-task1-gate-stop.md`.
- **Status:** BLOCKED / HALTED (`0` scored pilot executions; awaiting owner Antigravity project lockdown or architecture sign-off).

### D-105 · Default preset & `role_b_workspace` project audit (`hub-2.38.0`): Terminal Sandbox passes; host-mediated exchange proposed (2026-12-07)
- **Decision:** Investigated Antigravity `2.38.0` docs and re-ran native canary tests inside the new `role_b_workspace` project (`2518cb4a-2739-49b2-ab8f-4bbedbb7c026`) under the **Default** preset (`$0.00` external API spend). Verified Terminal Sandbox now natively blocks `owner_sealed/`, `01_Repository/core/`, `~/.tradinglab_secrets.env`, Role A `transcript.jsonl`, and `127.0.0.1` loopback sockets (`4278af9a`, `a27fc958`), while non-workspace `read_file` pauses at interactive **Ask** (`5ca7b1fb`). Because `General -> Permissions -> Advanced -> Tool Permissions` are global in `2.38.0` and `Default` Terminal Sandbox blocks `127.0.0.1` HTTP for Part B `terminal/server.py`, Pilot A01 remains unexecuted and the simplest practical alternative is proposed: (1) add sealed/private/secrets directories globally to `File reads: deny paths` (preserving `01_Repository/` for Role A), and (2) use host-mediated read-only file exchange inside `role_b_workspace/inputs/` and `submissions/` for Part B instead of direct localhost HTTP inside Role B.
- **Evidence:** `~/TradingLab_Data/role_b_pilot/task1_default_preset_audit.json`, `docs/sessions/2026-12-07T1138Z_antigravity_default-isolation-audit.md`, `ERROR_REGISTRY.md` (`ERR-018`).
- **Status:** PROPOSED (superseded by authorized implementation & execution in `D-106`).

### D-106 · Host-mediated Role B file exchange & Pilot A01 developmental execution verdict (`FAILED` Part A `0.3333` / `0` trades in Part B, 2026-12-07)
- **Decision:** Authorized and implemented `core/role_b_file_exchange.py` (`ReplayFileExchangeHost` with atomic `.tmp`+`fsync`+`os.replace`, `chmod 0444`/`0555` staging, `seen_request_ids` deduplication, `max_requests_per_turn=32`, causal `cutoff_ms` enforcement, `render_chart_png`, and unauthorized-op rejection) plus fail-closed `audit_role_b_transcript_security` (`core/pilot_a01.py`) inside `role_b_workspace` (`2518cb4a-2739-49b2-ab8f-4bbedbb7c026`). Audited `hub-2.38.0` subagent delegation (`5dd50793` paused on `Ask` with `0` bytes read — documented honestly as approval-based `Ask`, not kernel `Deny`), identified minimal global `File reads: deny paths` protecting sealed/secrets paths without blocking Role A, passed Task 3 live synthetic verification (`ok: true`, `US:EEE` tested, `security_passed: true`, unauthorized/stale & `1s` timeout checks passed), and executed **Pilot A01** (`$0.00` external API spend, `gemini-4-hydrogen-tiered-xhigh`, `0` silent fallbacks, `0` security violations):
  - **Part A (`6` blinded cases):** **FAILED qualification (`qualified: false`)**: `entailment_rate=1.0`, `negative_trap_false_positives=0`, `gated_accuracy=0.3333` (`2/6`), `abstain_recall=0.0` (`0/2`), `valid_opportunity_recall=0.0` (`0/2`), `mean_latency_seconds=235.427s`. Diagnosed extreme-risk `NO_TRADE` collapse (`6/6`), refusal on marginal `A01-CASE-05`, AND visual detection on `A01-CASE-06` showing `PAT-FAKEY-1` formed strictly above `BZ-1.hi` (`698.01 > 690.0`, `htf_retested=false`).
  - **Part B (`3` causal sessions):** `0` proposals across `session_1` (`72/72` bars, `6` wakeups through `13:15 ET`, `2` control setups), `session_2` (`12` bars, `0`-setup control, aborted at `360s` timeout), and `session_3` (`72/72` bars, `5` wakeups, `0`-setup control; `wk 3` R2 exceeded remaining `32`-action budget).
  - **Architecture recommendation:** **DO NOT DEPLOY / DO NOT QUALIFY** Antigravity Role B yet as primary trader (`ERR-019`: `~160–361s`/turn latency, over-conservative `NO_TRADE` bias). **RETAIN** `core/role_b_file_exchange.py` + `audit_role_b_transcript_security` as a reusable sandboxed supervisor harness while escalating `part_a_adjudication_sheet.csv` (`A01-CASE-05`, `A01-CASE-06`, `A01-CASE-01/03`) to independent teacher review and re-prioritizing a bounded stateless API exam (`ERR-017` fix) as the scalable primary loop under the Hybrid Architecture (`D-101`).
- **Evidence:** `core/role_b_file_exchange.py`, `scripts/run_pilot_a01.py`, `~/TradingLab_Data/role_b_pilot/owner_sealed/{part_a_results.json,part_b_results.json}`, `docs/sessions/2026-12-07T1645Z_antigravity_pilot-a01-execution.md`, `ERROR_REGISTRY.md` (`ERR-018`, `ERR-019`).
- **Status:** EXECUTED & MEASURED (`$0.00` external API spend; Part A `qualified: false`; provisional HOLD on live deployment; Role A engineering architecture preserved).

### D-107 · Post-A01 offline forensic root-cause verdict & minimal single-variable next experiment (`$0.00`, 2026-12-07)
- **Decision:** Executed full offline forensic audit across Pilot A01 transcripts (`37` conversations), Part B causal journals, deterministic source code, DeepSeek Dev Exam #1, and Inkling traces (`$0.00` extra spend; `f992c6c` & sealed labels preserved untouched):
  1. **Zero uninvestigated reasoning misses in Part B (`ERR-020`):** Both `session_1` internal opportunities (`US:LEU` `14:45`/`15:30 ET`) were physically dropped from `LEU.json` (`0` bars on `2026-08-26`) by `export_terminal_slice` (`core/pilot_a01.py#L132-135`), AND occurred after `max_wakeups=6` expired at `13:15 ET`. Role B accurately abstained on `LEU`, `CDNL`, `SWMR`.
  2. **Reference integrity discrepancy (`A01-CASE-06` `SITM` & `CASE-05` `AMZN` & `CASE-01/03`):** Identified verified `core/deterministic_engine.py#L453` bug (`ltf_bars[-8:]` matching pre-breakout `16:30` bars on `CASE-06`) alongside `CASE-05` (`60m` bearish engulfing/fatigue vs deterministic `2.27R`) and `ABSTAIN` vs `NO_TRADE` precedence on `>8%` zones; published Arabic adjudication report [docs/PART_A_ARABIC_ADJUDICATION_REPORT.md](docs/PART_A_ARABIC_ADJUDICATION_REPORT.md) with all PNG charts and 5 concrete questions.
  3. **Computational audit (`56,843,316` total input+cache tokens across `37` transcripts, `88.4%` cache-read):** Isolated Antigravity's `~11.5k` per-conv prefix + $O(N^2)$ tool replay vs controller design confounds (`37` fresh convs re-reading methodology `135` times, `30`-action PNG batches triggering `360s` timeouts, `0`-token logging on timed-out calls).
  4. **Recommended next experiment (`H1`, unexecuted):** Step 0 (`$0.00`): owner/teacher adjudicates `part_a_adjudication_sheet.csv` via the Arabic report. Step 1 (requires separate budget authorization): single-variable `deepseek-flash` rerun on frozen `TL-EXAM-001..030` raising ONLY `max_tokens: 1,200 -> 4,096` (`<= 36` calls, `<= 410k` tokens, `<= $0.26` Peak worst-case).
- **Evidence:** `docs/FORENSIC_POST_A01_ROOT_CAUSE_REPORT.md`, `docs/PART_A_ARABIC_ADJUDICATION_REPORT.md`, `ERROR_REGISTRY.md` (`ERR-020`), `docs/sessions/2026-12-07T1720Z_antigravity_post-a01-forensic.md`.
- **Status:** COMPLETED OFFLINE ($0.00 external spend; next inference experiment deferred pending Step 0 Arabic adjudication and explicit budget authorization).

### D-108 · Pilot A02 Revised Directive Execution — Examiner/Infra Repaired, `6/6` Raw Part A Accuracy, Honest Schema & Part B Budget Failures (`$0.00`, 2026-12-08)
- **Decision:** Executed Tasks 1–5 of the A02 Revised Directive cleanly (`$0.00` external API spend, preserving `f992c6c`, `aaed25b`, and all A01 artifacts):
  1. **Examiner & Infra Fixes (`core/deterministic_engine.py`, `core/pilot_a01.py`, `core/role_b_file_exchange.py`):** Fixed `ltf_bars[-8:]` pre-breakout lookback using `pat["sequence_bars"]` + `min_bar_start_ms=broken_at`; replaced `export_terminal_slice` day-dropping with contiguous real-bar segments + explicit `discontinuities`; added timeout transcript token capture + hard ceiling enforcement in `RoleBController`; created `docs/COMPACT_V1_KNOWLEDGE.md` & host pre-staging (`relevant_rules_digest`, `working_memory`, `request_schema`), and verified dev-only synthetic calibration (`DEV-CALIB-ENTER` -> `ENTER`, `DEV-CALIB-ABSTAIN` -> `ABSTAIN`) + KV growth (`23.11M`/`26.39M` vs `1.23M` modeled).
  2. **Fresh Unseen Pilot A02 Part A (`6` cases, `60` symbols & `4` disputed patterns excluded):** Raw decision accuracy reached **`6/6` (`100.0%`)** at `974,206` in+cache (`453,000` in + `521,206` cache) + `157,190` out and `104.134s` mean latency (`0` timeouts, `6/6` security PASS), curing A01's `0.3333` `NO_TRADE` collapse. **Overall verdict: `qualified: false` (`ERR-021`)** because omitting the explicit nested 11-key JSON skeleton from the compact prompt yielded `entailment_rate = 0.0`, `gated_accuracy = 0.6667`, and fail-closed `NO_TRADE` downgrades on `A02-CASE-03` & `A02-CASE-06`.
  3. **Fresh Unseen Pilot A02 Part B (`2` sessions, `<= 3.6M` in+cache ceiling):** `session_1` (`2026-09-23`, `1` control at `15:30 ET`) completed `24` bars / `4` of `5` wakeups (`57.14%` hourly coverage, `3,038,744` in+cache, `0` proposals, `internal_qualified_investigated=0` / `uninvestigated=1`) before `240s` timeout on stale prior-step response files at `wk 4 R2`. Purging stale files eliminated timeouts in `session_2` (`2026-08-05`, `0`-setup control: `6/6` wakeups, `36` bars, `71.43%` hourly coverage, `0` false proposals) before halting cleanly at `wk 6` (`13:00 ET`) on `4,025,960 >= 3,600,000` (`~671k`/wakeup with autonomous 2-round visual `get_chart` turns).
  4. **No A03 started automatically:** Escalated owner policy choices on Part A schema-skeleton prompt fix vs Hybrid stateless run, Part B `3.6M` vs `6.0M–8.0M` budget vs 1-round constraint, and pending Arabic teacher adjudication (`Holdout evaluations = 0`).
- **Evidence:** `docs/PILOT_A02_REVISED_EXECUTION_REPORT.md`, `docs/COMPACT_V1_KNOWLEDGE.md`, `~/TradingLab_Data/role_b_pilot/owner_sealed_a02/{part_a_results.json,part_b_results.json,a02_pre_exam_gate_audit.json}`, `ERROR_REGISTRY.md` (`ERR-021`), `docs/sessions/2026-12-08T0045Z_antigravity_pilot-a02-revised.md`.
- **Status:** EXECUTED & HONESTLY FAILED QUALIFICATION (`$0.00` external API spend; awaiting owner escalation decisions before any A03 or paid API run).

### D-109 · A02 Final Verdict Accepted (`FAILED`), Budget-Enforceability Audit, Schema & Compact-Packet Remediation (`$0.00`, 2026-12-08)
- **Decision:** Accepted A02's frozen `FAILED` qualification verdict without re-running A02, DeepSeek, or A03 (`$0.00` spend; rejecting `6M–8M` session budget expansion), and executed targeted engineering remediation & audits across 4 axes:
  1. **Accountability & Budget-Enforceability (`docs/A02_FINAL_VERDICT_REMEDIATION_REPORT.md`, `ERR-022`):** Audited every Part A/B deviation against the `120s` / `12` tools / `3` rounds / `4,000` generated / `50,000` new-input bounds; documented honestly that `agentapi`/`CreateConversation` lack token/tool caps and that `3,600,000` acted as a post-consumption stopping threshold (`4,025,960` overshoot in `session_2`), not a hard mid-turn ceiling.
  2. **Schema Repair & Lossless Offline Diagnostic (`core/ai_decision_provider.py`, `core/pilot_a01.py`, `scripts/run_pilot_a02.py`):** Restored canonical 11-key nested contract (`format_ai_output_contract()`) + `timeout_seconds=120` in `run_pilot_a02.py`, and evaluated `--diagnostic-normalized-a02` (`normalize_a02_submission_lossless`) offline without weakening `validate_ai_entailment`: `5/6` recovered (`entailment_rate = 0.8333`, `gated_accuracy = 1.0`), `A02-CASE-02` honestly retained fail on prose-only `mandatory_rule_evaluation` (`diagnostic_qualified_under_thresholds = false`).
  3. **Genuine Reasoning & Compact One-Round Interface (`core/role_b_file_exchange.py`):** Audited all `6` raw A02 submissions (`6/6` accurate candle/zone/level reasoning with `CASE-01` `BZ-3`/`SZ-1` note); added `build_compact_evidence_packet()` + `purge_step_artifacts()` + `validate_compact_packet_safety()` (`10,050` bytes / `~2,512` est. dev packet tokens, zero leakage, stale purge & step validation verified).
  4. **Consolidated Arabic Adjudication (`docs/OWNER_ADJUDICATION_ARABIC.md`):** Unified all `5` open ambiguities (`A01-CASE-05`, `A01-CASE-01/03`, `TL-EXAM-008/009/019/028/030`, `A02-CASE-02` width) distinguishing owner policy vs `0` teacher-certified holdouts; recommended **NO** for multi-round intraday loops on current Antigravity limits vs **stateless API loops + selective single-turn supervisory packets**.
- **Evidence:** `docs/A02_FINAL_VERDICT_REMEDIATION_REPORT.md`, `docs/OWNER_ADJUDICATION_ARABIC.md`, `core/ai_decision_provider.py`, `core/role_b_file_exchange.py`, `ERROR_REGISTRY.md` (`ERR-022`), `docs/sessions/2026-12-08T0105Z_antigravity_a02-final-verdict-remediation.md`.
- **Status:** REMEDIATED OFFLINE (`$0.00`; frozen A01/A02 preserved; no A03/DeepSeek run; awaiting owner adjudication & architectural decision).

### D-110 · Final alternative-model feasibility gate (Claude Sonnet 5.5 Medium in Antigravity) — FAILED, stopped (`$0.00`, 2026-12-08)
- **Decision:** Ran exactly 3 development-only Role B invocations (`scripts/run_alt_model_gate.py`, single-turn compact packets, synthetic ALT-DEV cases, no A01/A02/TL-EXAM data). Served model verified from transcripts as `claude-sonnet-5-5-medium` (0 fallbacks, 0 security violations). Decisions 3/3 correct (ENTER, NO_TRADE, ABSTAIN) and all within acceptance limits (16.6–28.7 s, 5–6 tools, 1,809–3,265 output tokens, 27.5k–47.5k new input tokens), but **ALT-DEV-1 failed evidence entailment** (`zone.downtrend` labelled `NOT_MET` = "downtrend absent", which the unchanged validator treats as a contradiction on ENTER) → gate `FAILED` (2/3). Validator not weakened; no retry/model switch; no scored exam or qualification proposal.
- **Operational finding:** no documented cancel API (only a `RUN_STATE_CANCELLING` value), no enforceable token/tool/latency caps, quota not observable → not production-qualified for primary intraday operation.
- **Recommendation:** Antigravity stays principal engineering agent and specialist supervisor/auditor; not primary trading intelligence.
- **Evidence:** `docs/ALT_MODEL_FEASIBILITY_GATE_REPORT.md`, `~/TradingLab_Data/role_b_pilot/owner_sealed_alt_gate/{alt_gate_results.json,*_transcript.jsonl,dev_key.json}`.
- **Status:** COMPLETED / FAILED GATE (`$0.00`).

### D-111 · ERR-023 investigated; polarity-aware contract completed (`$0.00`, 2026-12-08, Claude Code)
- **Decision:** Continued Antigravity's uncommitted draft. `mandatory_rule_evaluation` gains an opt-in `v2_polarity` contract (requirement / disqualifier / observation, one question per classified rule, fail-closed on unknown or unsupported claims). Durable late-request fence on the file exchange. Legacy semantics, frozen artifacts and the FAILED gate verdict unchanged. No examination, model comparison or inference on trading cases.
- **Not decided (owner):** how a daily bearish engulfing applies to a lower-timeframe fakey (listed as blocking in the V1 reconciliation, not implemented). The V1 downtrend block stays in force; confirmation is optional. Rule roles are engineering policy until adjudicated.
- **Evidence:** `docs/ERR023_INVESTIGATION_REPORT.md`, `core/test_rule_polarity.py`, `ERROR_REGISTRY.md` (`ERR-023`).
- **Status:** IMPLEMENTED + TESTED; NOT MODEL-VALIDATED.

### D-112 · ERR-023 closed; V1 scope policy recorded; v2 and fencing wired; dev validation prepared (`$0.00`, 2026-12-08, Claude Code)
- **Owner acceptance:** ERR-023 investigation (`307c6cb`, `8e2599c`, `ed686d0`) accepted by the owner on 2026-12-08. Official FAILED verdicts and all original artifacts unchanged.
- **V1 scope policy (owner, 2026-12-08):** taken as approved by the owner's own message, which states it. Documentation only; no code, reference or score changed.
  - ENTER stays refused during an established daily or 60m downtrend. This is a **V1 strategy-scope restriction**, not a universal rule of Abu Abdullah's methodology. Speculative downtrend reversals are a future research topic.
  - A historical higher-timeframe bearish pattern is **not** an automatic disqualifier. Its relevance, whether it is still active, and its relation to the proposed buyer zone must be established.
  - Materially unresolved contradictory higher-timeframe evidence prevents ENTER. Enforced today only through what the model declares (`contradiction_check`, BLOCKING condition, `INSUFFICIENT` disqualifier); the host has no bearish-pattern detector.
  - Still unresolved: equal-body-boundary engulfing definition; blocking semantics of the other bearish patterns.
- **Engineering:** `core/decision_turn_guard.py` (single-turn guard and `run_guarded_exchange_turn`), restart fencing and a host-side request ledger in `core/role_b_file_exchange.py`, prepare-only `scripts/run_dev_validation_v2.py`. Legacy semantics kept only in the frozen pilot runners.
- **Evidence:** `docs/DEV_VALIDATION_V2_PROCEDURE.md`, `core/test_decision_turn_guard.py` (26 tests, including the runner end to end with a fake controller), commits `7f9bd1c` and the follow-up.
- **Status:** IMPLEMENTED + TESTED offline; NOT MODEL-VALIDATED; validation PREPARED, NOT EXECUTED.

### D-113 · Claude Code CLI as a distinct Role B execution harness for the dev v2 validation (`$0.00`, 2026-12-08)
- **Owner authorization (2026-12-08):** Option 1: one non-trading probe, then the 4 authorized DV2 cases only if the probe passes; 5 invocations at most; subscription only; no retries, no model switch.
- **Why:** Antigravity is not reachable from this environment (no language-server address; quota exhausted until 2026-12-15). Claude Code is a different harness; its results are not equivalent to the ALT-DEV (Antigravity) results.
- **Harness:** `core/claude_code_controller.py`. Clean environment (no API key, no host-session variables); `claude auth status` must report `claude.ai` / `firstParty` before any call (verified 2026-12-08: Pro subscription). Tools Read and Write only, no MCP, `dontAsk`: the case packet and its three charts may be read, one submission file may be written and read back; repository, `~/.claude`, sealed keys, host state, other data and every other case folder are denied. Auth and model calls run outside the engineering tool sandbox because they need the keychain and network.
- **Settings:** requested `--model claude-sonnet-5-5 --effort medium`. Served model verified from every assistant message; `modelUsage` keys recorded separately. Effort is requested only; the CLI does not report it.
- **Accounting:** new input tokens = uncached input + cache creation; cache reads recorded apart. Tools = tool_use blocks. Any tool call outside the allowed files is a security violation.
- **Deadline:** 120 s; the local process group is killed. That does not necessarily cancel remote inference.
- **Unchanged:** cases DV2-1..4, labels, pass rule and limits (calibrated on Antigravity; a breach here is a comparability finding, not a reason to change them).

### D-114 · Dev validation v2 executed under the Claude Code harness: FAILED at DV2-1, stopped (`$0.00`, 2026-12-08)
- **Run:** owner-authorized (thread messages of 2026-12-08). Probe PASSED (served `claude-sonnet-5-5`, Read/Write only, both forbidden canaries refused). DV2-1 (expected ENTER): raw NO_TRADE, gated NO_TRADE, schema valid, contract `v2_polarity`, entailment pass, 81.6 s, 5 tools, 18,882 new input tokens, **12,203 output tokens (limit 4,000)**, security passed. Two failures: decision and output-token limit. Stopped as required; DV2-2..4 not run and not exposed to the model. 2 of 5 invocations used, no retries.
- **Cause (observed, not adjudicated):** the model declared `zone.downtrend` PRESENT on 60m ("lower highs, lower lows") where the host labels 60m `up` from swing pivots; the synthetic pullback into the daily zone is a smooth decline with no intermediate pivots. Whether such a pullback is an "established 60m downtrend" under `D-112` is undefined: `ERR-024`, owner question 8. Reference label not changed.
- **Not changed after execution began:** cases, labels, pass rule, limits, validator. The PRESENT-claim entailment gap and output-token accounting under Claude Code are recorded as findings only.
- **Comparability:** Claude Code is a distinct harness (`D-113`); this result is not comparable one-for-one with the Antigravity ALT-DEV result.
- **Evidence:** `docs/DEV_VALIDATION_V2_RESULTS.md`; telemetry outside the repository.
- **Status:** FAILED (development validation, not a scored examination). Autonomous historical investigation not started; no plan prepared.

### D-115 · ERR-024 investigated offline; owner decisions on trend semantics and computational limits (`$0.00`, 2026-12-08)
- **Owner (2026-12-08), recorded as a PROPOSED owner-approved engineering interpretation pending the owner's confirmation of the operational wording, not a teacher-certified rule:** an established higher-timeframe downtrend (confirmed structural swing points) still blocks ENTER in V1; declining individual candles do not by themselves establish it; a corrective movement into a daily buyer zone is not automatically a disqualifier; if the two cannot be distinguished, no ENTER.
- **Owner on limits:** the 4,000-token limit applies to the completed DV2 run and its violation stays recorded. For future work, competence and efficiency are scored separately; 4,000 stays the optimization target; excess tokens are not by themselves evidence of wrong reasoning.
- **Findings:** model error under Decision 1 (no confirmed lower high or lower low on 60m or daily for k = 1..3); host `up` labels fragile (k = 1 gap pivot, first-vs-last-close fallback); trend semantics inconsistent across registry, packet, contract and engine; validator never checks PRESENT claims on non-ENTER decisions. About 8,000 of 12,203 output tokens were reasoning discarded by two CLI max-token recoveries triggered by our 4,000 per-response cap (estimate).
- **Unchanged:** DV2-1 reference and FAILED result, commits `eeca8cc`, `9d71d62`, all artifacts, validator, limits.
- **Evidence:** `docs/ERR024_INVESTIGATION_REPORT.md`. **Status:** INVESTIGATED; fixes NOT IMPLEMENTED.

### D-116 · Owner-approved V1 structural trend definition implemented; symmetric trend entailment (`$0.00`, 2026-12-08, offline)
- **Owner (2026-12-08 13:24Z), owner-approved V1 operational definition, not teacher-certified:** an established downtrend needs the last two confirmed structural swing highs AND lows descending; individual candles are not swing points; a declining leg is corrective only if prior upward structure is established; no downtrend ≠ uptrend; insufficient or contradictory structure → INSUFFICIENT/UNDETERMINED → no ENTER; locked causal pivot rule kept, no new sensitivity parameter.
- **Implemented:** `core/structural_trend.py` (no directional fallback), host-only facts through `DecisionTurnGuard.accept(host_facts=…)`, a `trend` entailment gate on every decision (PRESENT and ABSENT both checked; missing facts fail closed under v2), ENTER requires `clear` on both frames, no upgrade path, pullback/re-buy source in `COMPACT_V1_KNOWLEDGE.md`.
- **DV2-1 offline regression:** the frozen snapshot now fails the trend gate (contradicts) and stays NO_TRADE. The frozen ENTER reference is not reachable under D-116 (daily INSUFFICIENT); reference and FAILED result unchanged.
- **Not changed:** `evaluate_v1_setup`, legacy payload labels, frozen artifacts, limits, budgets.
- **Open:** mixed structure treated as UNDETERMINED (blocks ENTER), stricter than reconciliation item 2; owner to confirm.
- **Evidence:** `docs/ERR024_INVESTIGATION_REPORT.md` §8–9; `core/test_structural_trend.py` (25 tests). **Status:** IMPLEMENTED + TESTED offline; NOT MODEL-VALIDATED.

### D-117 · Mixed structure blocks ENTER; ERR-024 closed; move to real historical data (`$0.00`, 2026-12-08, offline)
- **Owner (2026-12-08 13:57Z):** mixed structural evidence is UNDETERMINED and blocks ENTER under V1. Supersedes the earlier conditional acceptance of sideways trends. Only sufficiently established upward or corrective structures satisfy V1 trend eligibility. An owner-approved conservative strategy restriction, **not** a teacher-certified universal rule. Sideways and downtrend-reversal opportunities are preserved as future research (`research/RESEARCH_HYPOTHESES.md`).
- **Owner:** `00f2c5d` accepted; close ERR-024; no more tiny synthetic cases; use real historical data with a minimal investigation runner; no model calls.
- **Done:** `COMPACT_V1_KNOWLEDGE.md` no longer says sideways is valid; terminal suite 54/54 (run outside the tool sandbox for the local port); exposure ledger, development audit and sealed evaluation selection (`scripts/historical_dataset.py`); research runner (`core/historical_investigation.py`, 9 offline tests).
- **Finding (blocker, nothing tuned):** on 34 unexposed development symbols (2026-07-15..08-31) both daily and 60m were upward or corrective at 24 of 782 midday samples (3.1%) and 12 of 334 fakey closes; none of the 6 engine-qualified setups passed the structural requirement. `docs/HISTORICAL_DEV_DATASET_SPEC.md`.
- **Legacy kept:** `build_ai_prompt` and `_fact_htf_downtrend` still treat sideways as acceptable for frozen reproducibility; neither is used by the guarded v2 or research pathway to permit ENTER.
- **Status:** IMPLEMENTED + TESTED offline; NOT MODEL-VALIDATED.

### D-118 · Real-market development run 01, trend sensitivity, independent review packet (2026-12-08, subscription only, `$0.00` extra)
- **Owner authorization:** up to 9 Sonnet 5.5 calls on development data (unscored); offline k=1/2/3 and frame-alignment sensitivity; anonymized packet for ChatGPT labels. No V1 rule change.
- **Run:** 5 of 9 calls; one step produced 3 decisions (NO_TRADE). Stopped early by a runner defect (`ERR-025`), not by a stop rule. `docs/DEV_RESEARCH_01_REPORT.md`.
- **Sensitivity:** the daily+60m conjunction, not k, drives trend eligibility; strict trend (12 of 334 fakey closes) and the other gates (16) are similarly severe and no close passes both; outcomes (0-4 trades per configuration) rank nothing. `docs/TREND_SENSITIVITY_2026-12-08.md`.
- **Recommendation (not a decision):** keep V1; later test "60m not established down" against independent labels, and review the 2R clearance policy.
- **Correction:** `g#25936, 26354, 26369` are by the group member "Mod", not the teacher (`ERR-026`). `D-116`/`D-117` remain owner operational rules; their cited teacher support is only trend-by-tops-and-bottoms.
- **Open (owner):** use the 4 unused calls on a re-frozen continuation or not; obtain and freeze the ChatGPT labels.

### D-119 · Run 01 completed on SMR; attribution audit (2026-12-08, subscription only, `$0.00` extra)
- **Owner authorization:** the 4 unused calls on SMR, with investigation discipline; accept the "Mod" correction and audit its reach; then stop.
- **Result:** 3 calls used (8 of 9 in total); NO_TRADE raw and gated. Sonnet read 15m and missed a completed fakey (`ERR-027`). Revisiting not tested. `docs/DEV_RESEARCH_01_SMR_REPORT.md`.
- **Attribution:** the re-buy line is kept as Mod's community interpretation; two further Mod statements (`g#17014`, `g#16429/16455`) were relied on as support. Nothing rescored. `docs/ATTRIBUTION_AUDIT_2026-12-08.md`.
- **V1 and acceptance criteria:** unchanged. **No further inference is authorized.**

### D-120 · Owner rulings after the SMR report (2026-12-08, documentation only, `$0.00`)
- Report accepted. The `g#17014` ("support visited many times becomes fragile", Mod) question is withdrawn from TL-EXAM-009's certification requirements; kept as an attributed community interpretation and optional hypothesis. TL-EXAM-009 is **not certified**; other open requirements are recorded (`docs/ATTRIBUTION_AUDIT_2026-12-08.md` §6).
- The SMR invalid-JSON resubmission is an **output-format recovery retry**; originals preserved.
- The SMR fakey miss is a distinct perception or application failure, separate from the NO_TRADE decision (`ERR-027`).
- The unused invocation is revoked; no Sonnet run. No change to V1, trend requirements, evidence gates or the sealed evaluation package. Next decision follows independent methodological review.

### D-121 · Mod statements are never mandatory; TL-EXAM-008 corrected; review ZIP delivered (2026-12-08, `$0.00`)
- Owner: apply the attribution correction to TL-EXAM-008 and to any case; preserve original examination records; document corrections separately; certify neither 008 nor 009. Recorded in `registries/adjudication_corrections.json`; original registry restored unchanged.
- Review packet leak found and removed from the delivered copy (`ERR-029`): `~/Desktop/TradingLab_Independent_Review.zip`, 11 of 16 cases, sha256 `a6887b5e1e24adfdc20737c59b146c26cafb72030210502593d6aa4cd6ac7342`. Original packet and sealed evaluation selection unchanged.

### D-122 · Independent review reconciled; strategy and perception assessment (2026-12-08, `$0.00`, no model call)
- Owner: preserve the assessment as an independent AI opinion, reconcile, assess overconstraint and hybrid feasibility, change nothing in V1.
- Report: `docs/INDEPENDENT_REVIEW_RECONCILIATION_2026-12-08.md`. All 11 cases are non-entries under V1 for reviewer, engine and (4 cases) Sonnet, so the set cannot measure V1 entry recall.
- **Recommendation (not a decision):** build a teacher-labelled positive reference before changing the strategy or calling a model.

### D-123 · Hybrid perception foundation (2026-12-08, `$0.00`, no model call)
- Owner: accept the reconciliation; separate computational perception from AI judgment; do not wait for adjudication on measurable capabilities; discretionary readings stay uncertified. No strategy, radar, examination, order or PTDP change.
- Done: observation layer and evidence interface (additive; V1 engine, trend classifier and exchange host unchanged), seller-zone diagnostic, seven Arabic expert questions, fresh-set proposal. Report: `docs/HYBRID_PERCEPTION_FOUNDATION_2026-12-08.md`.
- Status: IMPLEMENTED and TESTED offline. Not validated by a model or an expert.

### D-124 · Adjudication and evaluation preparation (2026-12-08, `$0.00`, no model call)
- Owner approved: expert document to Desktop; preparing the 23-case set including the six likely positives (not labels), later dates only if clean; a separate research-grade check so an AI zone is not wrong merely for being absent from the engine; keep all six SMR mothers; no new priority, expiry, count or clearance rule. Do not execute the evaluation.
- Done: set frozen (5 positive candidates + 1 re-binned as ambiguous; 3 marked as sharing a first-run day: **owner's call to keep or drop**), zone verifier, multiple-mother and seller-relevance diagnostics, rubric proposal. Dates after 08-31 not used. Report: `docs/ADJUDICATION_AND_EVAL_PREP_2026-12-08.md`.
- V1, execution validator, PTDP and examination records unchanged.

### D-125 · Provisional AI interpretations and V2-HYPOTHESIS-01 (2026-12-08, `$0.00`, no model call, nothing run)
- Owner: no qualified human expert is available. ChatGPT answered the seven questions; record them as provisional AI research interpretations, **not teacher certification**. Write a separate research specification, keep V1 unchanged, stop before any comparison. The frozen 23 cases may later be assessed by AI, never as teacher-certified labels.
- Done: `docs/PROVISIONAL_AI_ADJUDICATION_2026-12-08.md` and `docs/V2_HYPOTHESIS_01.md` (SPECIFIED; not implemented, not run).
- Found: V1 has no separate-sweep requirement (Q6); only `min_len=4` blocks the three-candle form.
- Open for the owner: `AGENTS.md` requires simulations to route through PTDP while this assignment forbids PTDP activation; pivot width as proxy for "significant" seller areas; whether to add previously exposed symbols.

### D-126 · V2-HYPOTHESIS-01 offline experiment run (2026-12-08, `$0.00`, no model call, no order)
- Owner authorized (18:03Z): isolated research copy, V1 parity first, offline hypothetical outcomes without PTDP activation, k=1/2/3, previously examined stocks as development data, frozen manifest before outcomes, no promotion.
- Done: parity 0 differences (347,568 closes); manifest `e233d59a8bbc` committed in `a63f092`; 99 stocks, 70 views. Report `docs/V2_01_RESULTS_2026-12-08.md`, tables `docs/V2_01_RESULTS_TABLES.md`.
- Result: V1 allowed 2 entries from 1,479 15m patterns. C5/C6 (looser trend rule) are positive but gap-dependent, near zero or negative on the original 34 stocks, not independent. `ERR-033`.
- Decision: nothing promoted; V1 unchanged; methodology questions stay with the owner.

### D-127 · Financial robustness audit of V2-HYPOTHESIS-01 (2026-12-08, `$0.00`, no model call, no order)
- Owner: results provisionally accepted as development evidence; V1 frozen; nothing promoted; no parameter optimization; repair the stress test, measure overnight dependency, concentration and restriction effects; stop.
- Done: `docs/V2_01_ROBUSTNESS_AUDIT_2026-12-08.md`. The frozen run is unchanged and reproduced trade for trade.
- Found: C5/C6 gains depend on overnight holding (same-day exit: -0.01R and -0.07R per trade); best 3 sessions give 71% of gains; session-grouped ranges reach zero or below, correcting the `D-126` statement.
- Also found: the teacher earnings restriction on overnight holding was not applied in the experiment, and its intrabar stop differs from the close-based stop of the forward method.
- Recommended, not decided: check overnight trades against earnings dates (needs the owner's yes or a supplied calendar).

### D-128 · Earnings restriction applied; V2-HYPOTHESIS-01 research closed (2026-12-08, `$0.00`, no model examination, no order)
- Owner: corrected financial findings accepted; neither C5 nor C6 promoted; public earnings dates for development stocks may be retrieved under stated conditions; apply only what the source supports; consolidate and stop.
- Done: rule fixed before results (`docs/V2_01_EARNINGS_METHOD_D128.md`), exit rule only, original results preserved; final report `docs/V2_01_FINAL_REPORT_2026-12-08.md`.
- Found: with the broad reading C5 falls from +0.92R to +0.63R and C6 from +0.87R to +0.48R; ranges include zero. With the flagged-stock reading no US trade is affected. Conclusion unchanged: nothing shown profitable.
- Disclosure: 3 of 17 development stocks searched by symbol also supply a case in the frozen set; nothing linking them to it was sent. For the owner to judge.

### D-129 · V2-HYPOTHESIS-01 formally closed; broader methodology coverage audit (2026-12-08, `$0.00`, no experiment, no model call, no external lookup)
- Owner: no configuration promoted; V1 and results preserved; earnings practice is not a universal rule, both readings kept; record the three-case disclosure and flag the cases; no further Fakey-only optimization, perception code kept; audit the whole method and propose a roadmap, then stop.
- Done: `docs/METHODOLOGY_COVERAGE_AUDIT_2026-12-08.md` (77 concepts, 9 in V1); `ERR-035` with `registries/evalset_v1_exposure_flags.json`; closure addendum in the V2-01 final report; dated correction in the rules document.
- Proposed, not decided: volume candle and zone location first, then stop and exit handling on fixed entries; new unexposed data before any profit figure.

### D-130 · Component research, phase one: volume candles and zone location specified (2026-12-08, `$0.00`, nothing run or queried)
- Owner: coverage audit at `e84752f` accepted; V1 and V2-01 frozen; move from optimizing one setup to measuring component contributions, starting with volume candles and location; specify, do not run; stop for approval.
- Done: `docs/VOLUME_LOCATION_RESEARCH_SPEC_2026-12-08.md`; combined exclusion rule added to the frozen-set flags.
- Proposed, not approved: three primary hypotheses, engineering definitions, US data 2021 to November 2025 in three partitions.

### D-131 · Direction approved; conditional 2021-2023 acquisition; availability verified, bulk stopped on disk space (2026-12-08, `$0.00`, no experiment, no model call)
- Owner: direction approved, §3 and §4 still under review; acquire 2021-2023 only if free, within the universe and partitions (2021 development, 2022 validation, 2023 reserve), as compressed Parquet with checkpoints, keeping 5 GB free; stop before any predictive experiment.
- Done: spec revised with teacher/engineering labels and verification results; guarded downloader `scripts/acquire_volume_study.py` (5 offline tests); Desktop copy of the `b9f0e4e` version.
- Stopped: about 1.8 GB free, below the floor. No bulk data. Open: survivorship method, 2020 warm-up, definitions.

### D-132 · 2020-2023 consolidated market data acquired and verified (2026-12-09, `$0.00`)
- Owner authorized (2026-12-08T21:03Z): universe reconstruction from merger and delisting records; late-2020 warm-up; proceed if at least 7.5 GB free (13.1 GB was). Partitions: 2020 warm-up, 2021 development, 2022 validation, 2023 reserve.
- Done: 4 daily partitions (all 43,705 candidate tickers) and 4 intraday partitions for 12 quarterly top-150 lists, free Basic plan, `sip`, raw prices, ticker as traded. 877 MB; 12.8 GB free after. Hashes, partition bounds, duplicates, invalid bars and file lists all clean. Manifest: `registries/volume_study_data_manifest.json`; per-file hashes private beside the data.
- Warm-up: daily from 2020-06-01 (120-candle zone history plus 10-day volume window need about 130 sessions); 5-minute from 2020-10-01. Bars through the 16:00 bar are kept (auction bars preserved, per D-133).
- Survivorship: delisted names found through asset lists, merger and removal records and names after 2023 (8,675 tickers, names only). 149 of 631 member tickers are in no asset list. Companies in no list and no record remain invisible.

### D-133 · Final volume research amendments applied; specification frozen; implementation tested on synthetic data (2026-12-09, `$0.00`)
- Owner consolidated amendments to H1-H3, the volume, auction, gap, confirmation, zone, outcome, matching and statistics rules, approved for research and specification freeze. Not teacher-certified.
- Done: `docs/VOLUME_LOCATION_RESEARCH_SPEC_2026-12-08.md` rewritten (choices left open by the amendments listed in section 11); `core/volume_study.py`, `core/volume_study_run.py` with 38 synthetic tests; no hypothesis run on market data, no event counts taken.
- Still requires separate authorization: counts step, then the 2021 event study.

### D-134 · Outcome-blind 2021 feasibility for H1-H3; supplemental rulings applied (2026-12-09, `$0.00`)
- Owner: eight D-133 choices accepted for feasibility; extra reporting on attribution, matching, uncertainty, corporate actions and universe integrity; counts and matching only, no outcomes, no 2022 or 2023 reads.
- Done: blind assembly (no outcome code path, tested); attribution classes kept per event; matching diagnostics; corporate-action review (`core/corporate_actions_check.py`) that applies a split only when prices show it; universe leakage and identity checks; uncertainty estimator changed to resample events and controls together and let the wider of session/block and stock intervals decide (specification section 6.3). Matching tolerances and effect thresholds unchanged.
- Result: H1 matched 43%, H2 40% to 47%, H3 55%, all under the 70% rule; volume candles are larger than ordinary ones; 58% of ordinary events sit at a buyer zone. See [feasibility report](docs/VOLUME_FEASIBILITY_2021_2026-12-09.md). Decisions on matching, zone definition and sample are the owner's.

### D-135 · Statistical amendment A1: overlap weighting, zone diagnostics, validated inference (2026-12-09, `$0.00`)
- Owner: D-134 findings accepted; original matching failed adequacy (design failure, not evidence on H1-H3); develop an overlap-weighted approach on 2021 only; no outcomes; 2022 stays validation, 2023 reserve; zone definition not changed.
- Done: amendment A1 (separately versioned; original spec, matching and results preserved); overlap and common-population weighting; comparisons A, B, C; coverage, balance, effective n, weight concentration; Z0-Z3 diagnostics; mixed-event comparisons; dependence counts; precision rule; synthetic inference validation.
- Findings: H1 balance achieved (largest difference 0.022 with delay, 0.90 without) but only 65% of high events have comparable ordinary candles; H3 balance achieved, 78% coverage, precision short (minimum detectable about 0.27 vs 0.15); H2 four-cell generalised weights failed balance (1.12), a common-population calibration balances (0.046) but high-cell effective n about 900 (minimum detectable about 0.10 vs 0.05); 58% ordinary zone coverage persists under Z1-Z3 and comes from wide stacked zones; inference: combination of session, stock and cell variances with refit weights covers 95-97%, pigeonhole too wide, one-way too narrow.
- Recommendation: only H1 proceeds to outcome authorization (owner decision). H2 and H3 not ready on 2021 alone. `docs/VOLUME_OVERLAP_FEASIBILITY_2021_2026-12-09.md`.

### D-136 · H1 outcome study on 2021 executed once (2026-12-09, `$0.00`)
- Owner authorized one H1 outcome execution on 2021 only (comparisons A, B, C; C primary; matching as benchmark; high-only and mixed reported separately), approved planning assumptions (0.4 and 1.5 ATR, design effect 1/2/4), suspended H2 and H3, kept Z0, and set the next milestone to TL-INTEGRATION-01 (integrated agent), not further standalone research.
- Pre-outcome clarification: the primary estimator keeps all events and downweights those outside the comparable range (18.9% of high weight lies outside); the restricted version was reported as a sensitivity. No material design failure.
- Result (`docs/VOLUME_H1_OUTCOME_RESULTS_2021_2026-12-09.md`): C +0.018 ATR (+11 bp), 95% interval -0.002 to +0.038, p = 0.072, Holm-adjusted 0.215, 98.33% interval -0.006 to +0.043; verdict NO MEANINGFUL DIFFERENCE DETECTED. Unadjusted +0.024, B +0.015, matching +0.013, high-only +0.039 (interval reaches +0.080, inconclusive), mixed 0.000. A1 robustness check FAILED (estimate -0.006 without the top 5% of sessions; 51% of stocks same sign; all four quarters positive but not individually significant). Benchmark-relative association in an overlap population, not profitability.
- Nothing promoted; no tuning; 2022 validation and 2023 reserve untouched.

### D-137 · H1 ruling recorded (2026-12-09)
- Owner: H1 closed for the authorized 2021 study; verdict NO MEANINGFUL DIFFERENCE DETECTED; A1 robustness failed. Commit `a8662c3` and outputs preserved. Volume stays contextual information only: no mandatory filter, confidence multiplier or sizing; the high-only sensitivity is exploratory. No H2, H3, extra H1, 2022/2023, paid calls or downloads; V1, benchmarks, labels and holdouts frozen; DeepSeek stays the independent post-implementation verifier; TL-INTEGRATION-01 implementation not started.

### D-138 · TL-ISSUE-001: knowledge library wired into the agent paths (2026-12-09, `$0.00`)
- Owner order (urgent): DeepSeek found the agent could not reach Abu Abdullah's knowledge beyond the 11 fixed rules. Confirmed in code. No retraining, no methodology change, isolated branch `tl-issue-001/knowledge-wiring`.
- Done: library, builder, opt-in wiring in `build_ai_prompt`, `AIDecisionProvider` and `runtime/agent.py` (defaults byte-identical), tests, acceptance run. Report `docs/KNOWLEDGE_WIRING_TL_ISSUE_001_2026-12-09.md`.
- Open: not closed. DeepSeek verification pending; owner decisions on the token bound, a V1 request channel, X posts, and attribution of CVR sections 8.4-8.7.

### D-139 · TL-ISSUE-001 owner directives applied (2026-12-09, `$0.00`)
- Owner: results positive, issue still open; library must work in actual operation with the frozen copy kept for comparison; no 6-unit limit, the agent must request more on demand (not one large prompt); options and costs before any spend; request ability built in an isolated version; exact list of unlinked sources with fastest routes; unattributed material stays separate; DeepSeek verifies; closure needs reachability, a wide independent sample, source coverage and blockers.
- Done: live agent default-on (`--frozen` baseline); `core/knowledge_loop.py` request tools (search, fetch, provenance) refusing unmetered rounds; provenance links; gated sources (tweets fail closed, transcripts, EXTERNAL_COMPILED); wide sample (121 claims) and coverage; options and sources report; DeepSeek brief. Tweets found on this machine (older notes stale).
- Not authorized and not done: live model calls, downloads, tweet indexing (needs exposure list), transcription, OCR.

### D-140 · Owner-supplied lessons 1-5 transcript compared and linked (2026-12-09, `$0.00`)
- Owner supplied a direct transcript (lessons 1-5 plus discussions 2 and 3) as an original source, with an Arabic instruction preface. Compared with the indexed transcript: the transcript text is identical (23 of 23 paragraphs, 112,284 characters, 26,019 words; 100% in both directions); the only difference is the owner's 916-character instruction preface, which is not knowledge and is not indexed. New knowledge: none. Nothing deleted; both files are recorded with their hashes as the same source.
- Availability: 142 of 142 lesson units are exact slices of the owner's file; 100% of its non-whitespace characters are inside indexed units. Phrase re-ranking added to search (fragment recall at 5: 78.5% to 96.9%). Live agent now also searches Abu Abdullah's own words in Arabic. Possible transcription errors are flagged in a private file, uncorrected.
- Report: `registries/lesson_source_comparison.json`, `scripts/lesson_source_compare.py`.

### D-141 · Tweets and image text linked; exam exposure derived locally (2026-12-09, `$0.00`)
- Owner order: provisionally accept lessons 1-5; link the rest of Abu Abdullah's knowledge, above all the 7,998 tweets, with exam protection; exhaust local options first; list decisions that need approval; finalize the DeepSeek brief. No new research, retraining or spend.
- Done: exclusion list derived from the local X split manifest and local records, fail closed (2,408 withheld); 5,585 tweets indexed with 0 exposure violations on an independent re-check; local free OCR of 558 Telegram images as a separate AA_OCR class kept out of the default prompt; regression green. Voice transcription blocked on a system permission and a decoder download. Report `docs/TL_ISSUE_001_STATUS_AND_DECISIONS_2026-12-09.md`.

### D-142 · TL-ISSUE-001 owner final rulings; extra lessons linked; minimum gate (2026-12-09, `$0.00`)
- Owner: no voice or video transcription; account ahmed_0562 is Abu Abdullah's; keep the 2,408 withheld tweets withheld; add the 23 lessons and 252 units as a source independent of his methodology; no PDFs needed; no paid image analysis; define the minimum tests; keep unattributed material separate; stop gathering knowledge; send to DeepSeek.
- Done: compiled lessons linked as EXTERNAL_COMPILED (605 units, never default); minimum gate of 7 offline checks passes; DeepSeek brief finalized. Not done: live-model proof (needs authorization); DeepSeek dispatch (a paid call, relayed by the owner).

### D-143 · TL-ISSUE-002 market perception wired to the agent (2026-12-09, `$0.00`, no model call)
- Owner order: verify DeepSeek's diagnosis; wire `core/perception.py` and `observations.v1` into the real agent path; expose the structural classifier; let the agent ask for more market information; no new gap from token limits; list missing perception capabilities; reuse old functions; invent no numbers (volume classes, structural pivots); keep TL-ISSUE-001 and frozen V1.
- Diagnosis confirmed: no caller of `core/perception.py` on the model or agent path.
- Done (IMPLEMENTED, TESTED offline): `core/market_tools.py` (17 on-demand ops, whole-section packing, manifest), opt-in provider and loop wiring, default-on live-agent events and `agent.market`, additive parameters in `core/perception.py`, 25-row coverage matrix, one-command gate (8 of 8 pass on 12 development symbols).
- Reversal recorded: D-116 said the structural trend is host-only and never model-visible. At the owner's direction (item 3) it is now offered to the model in its own sections, labelled as the owner's operational definition, not teacher-certified. The V1 validator and gates are unchanged.
- Open: the frozen 9,000-token bound cannot carry the observations (about 24,000 needed, 28,000 with knowledge); paid rounds are not authorized. DeepSeek verification pending. Status: NOT CLOSED.

## D-144 (2026-12-09T18:59Z): input bound for the perception path
Owner decision via the project chat: 28,000 input tokens for the isolated TL-ISSUE-002 path only. Applied as the `perception=True` default; frozen V1 stays 9,000. Not a paid-call authorization. TL-ISSUE-002 still NOT CLOSED pending DeepSeek verification.

## D-145 (2026-12-09): final corrective round for TL-ISSUE-002
Owner option A applied (28,000 for the perception path only; V1 frozen at 9,000). Real 5-minute vendor frame added to the developed path without synthetic candles; lesson 5 simple 200 on 15m (AAL.L5.016.06) delivered as a measurement and preset with its source and no attributed meaning; facts, measurements and candidates for volume, structural pivots and shapes stay without invented thresholds. With the 5m frame the full set needs about 31,000 tokens: at 28,000, 3 of 10 sampled cases omit only `lower.5m.mother_sequences` (named, fetchable); raising to 31,000 is the owner's decision. Live pilot (20 decisions, cap 0.25 USD) prepared, NOT authorized, NOT run. TL-ISSUE-002 NOT CLOSED pending independent verification.

## D-146 (2026-12-09): TL-ISSUE-002 final remediation after DeepSeek PARTIAL (`$0.00`, no model call)
- Perception is now the default in the provider (`perception=None` resolves to on) and the live agent; `perception=False` needs a written `legacy_perception_ack`. Frozen V1 exam runner opts out explicitly and keeps 9,000. An AST path-guard test fails any construction that is neither default, True, nor False with an ack. Deterministic V1 research runners use no model and are untouched.
- Added from his text, without invented numbers: `shapes` op (geometry, relations, pin bar, shooting star, doji, spinning top, base candle, marubozu, engulfing and its failure, completion, confirmation and negation). Numeric flags are labelled engineering candidates and overridable. `swings` op (multi-width swing highs and lows, relations, evidence; none labelled structural or internal because he did not define them). `volume` op extended with rank/ratio per lookback, distribution of prior candles and same-time-of-day comparison; no multiplier or class.
- Structural classifier D-116 reviewed against 7 constructed reference cases (three-way agreement) and an independent re-derivation on real data (96/96); the 40-bar close change is shown not to decide. D-116 stays the owner's operational definition.
- Gate: 10 tests (new T9 paths, T10 independent capability recomputation) ALL PASS. Capability register: `registries/perception_capability_register.json`.
- Bound: stays 28,000 as approved. With the new sections about 35,000 holds everything; at 28,000 some sections are omitted whole and named. The 31,000 request came by relay only and awaits the owner's own confirmation in the thread.
- Pilot redesigned to 20 stratified cases (7 positive, 7 negative, 6 ambiguous) with engine ground truth and truth-based scoring; dry-run only, live path refuses. NOT CLOSED: needs DeepSeek verification and the owner's authorization for any spend.

## D-147 (2026-12-09T19:40Z): 31,000 bound confirmed in the thread
Owner thread message: 31,000 input tokens for the developed perception path only; frozen V1 stays 9,000. Applied. Ten-case test: 4 of 10 still omit `lower.5m.*` sections (named, fetchable), knowledge identical 10/10. Pilot cap USD 0.25 still valid (23 calls at worst-case rates). Reference answers go to DeepSeek for independent review before any model answer. Daily and weekly history gap documented, not fillable from permitted local data. Development stopped; handed to DeepSeek. No paid run without explicit owner authorization.

## D-148 (2026-12-10): TL-ISSUE-003 role-aware output contract and gate
Developed path now uses one role-aware contract (v3_role_aware) from `core/rule_roles.py`: REQUIREMENT MET/NOT_MET/INSUFFICIENT, DISQUALIFIER PRESENT/ABSENT/INSUFFICIENT, OBSERVATION OBSERVED/NOT_OBSERVED/INSUFFICIENT/NA. Unknown rule ids refuse; model cannot downgrade roles; INSUFFICIENT/NA/NOT_MET never become ABSENT. Zone stages, citation provenance and NO_TRADE versus ABSTAIN semantics added. Legacy prompt kept byte-identical for the frozen V1 comparator. IMPLEMENTED and TESTED offline ($0); NOT independently validated; no live-model claim. Open: method.stop role and 3% ceiling, owner restrictions zone.downtrend/zone.seller, semantic citation support, 9,000 bound cannot hold the role-aware prompt. Replay E03 flips to NO_TRADE under strict vocabulary (artefact of the old contract). See `artifacts/tl_issue_003/`.

## D-149 (2026-12-10): TL-ISSUE-003 authorized live validation outcome
Authorization `TL-ISSUE-003-LIVE-VALIDATION-20261210-001` consumed: 23 calls, USD 0.26957 of 0.60. Engineering remediation SUCCEEDED (zero DISQUALIFIER vocabulary violations, zero role downgrades, zero invalid ENTER, reservation factor 1.10 held). Live acceptance FAILED: gated ENTER recall 1/7 (needs 6/7), five ENTERs blocked by the mechanical verbatim-quote check, buyer-zone false positives not fixed, six of twenty raw replies unusable. TL-ISSUE-003 is NOT declared passed. Evidence: `artifacts/tl_issue_003_live_validation/`, commits `3f8397b`, `5e64233`. Nothing erased.

## D-150 (2026-12-10): ATIE-001 direction, offline implementation only
Owner message 2026-12-10T09:28Z. Branch `atie-001/autonomous-examination`. Model supplies intelligence (narrative, ids, prices, judgments); host supplies mechanics (quotation rendering, roles, vocabularies, sizing, fills, gate, journal). One loop from observation to outcome. Defaults: smallest contract, host never manufactures analytical content, refuse rather than truncate, tighten-only risk config. 31,000 input bound is PROPOSED for ATIE, unconfirmed. Protocol `atie-001` is NOT registered (owner decision). No unseen data exists, so any run is a DEVELOPMENT_SMOKE_TEST. No paid call, no push, no protected data touched. Status: IMPLEMENTED and TESTED offline (22 tests); live behaviour UNVERIFIED. Docs `docs/atie/`.

## D-151 (2026-12-10): ATIE-001 supervisory rulings applied, live smoke test authorized
Owner message 2026-12-10T10:06Z authorized `ATIE-001-LIVE-001` (DeepSeek Flash, USD 0.50, 105 calls, 31,000 input and 4,096 output tokens, 5 sessions, six symbols, DEVELOPMENT_SMOKE_TEST). Preflight changes: mandatory entry rules must all be evaluated (omission blocks); the existing 3% stop ruling is enforced, not the 5% gate ceiling; one canned analytical default removed; wire payload aligned with earlier runners; call pacing across ticks; pending orders expire; protocol `atie-001` appended to `runtime/ptdp_protocols.json` locally (no PR, no push). Report: `docs/atie/ATIE_001_PREFLIGHT_REPORT.md`. Consequence recorded: with the registry's mandatory set, ATIE entries are V1 bullish-fakey entries only.

## D-152 (2026-12-10): ATIE-001-LIVE-001 executed
One run, window 2026-11-25..12-02, six symbols, DEVELOPMENT_SMOKE_TEST. 30/30 ticks, 77 calls, USD 0.2079 of 0.50, 0 interventions, 0 trades, 6 malformed (JSON-mode `type` key echo), 0 gate rejections. Entry path, management and citations NOT exercised; intelligence UNREVIEWED. Authorization consumed. Evidence `artifacts/atie_001_live/ATIE-001-LIVE-001/`, reports `docs/atie/live_001/`. TL-ISSUE-003 stays FAILED (D-149).

## D-154 (2026-12-12): ATIE-001 early-close erratum
ATIE-001-LIVE-001 treated the 2026-11-27 early close as a full session (15 of 30 ticks saw post-close bars). Frozen evidence is left untouched, the run is not repeated, and the flaw is recorded in `docs/atie/ATIE_001_ERRATUM_EARLY_CLOSE.md`. Offline fix: exchange calendar and session filter in the ATIE layer only.

## D-153 (2026-12-12): TL-KA-001 knowledge assurance, first findings and fix
Found: in ATIE-001-LIVE-001 every knowledge unit served to the agent was a project compilation (cvr) or registry paraphrase; none was Abu Abdullah's verbatim text (`registries/knowledge_assurance/REQUEST_AUDIT_ATIE_001.json`). Decision: the ATIE tool host searches verbatim-first with rule-id expansion (`core/knowledge_loop.py`, off by default for every other caller; frozen V1 prompts untouched). Not decided: whether registry-to-original links are correct (needs an independent reviewer), the status of the 23 `RAY` lesson analyses, any transcription. Evidence: `docs/knowledge_assurance/TL_KA_001_STATUS.md`.

## D-155 (2026-12-12): OWNER_ECONOMIC_POLICY mechanical 2.0R gross minimum
Owner clarified (continuation authorization 2026-12-12): long proposals need gross R = (target-entry)/(entry-stop) >= 2.0, enforced mechanically; net R (costs and slippage on both outcomes) is calculated separately; the seller-clearance restriction stays separate; the host never moves a target. Not a teacher-derived rule. Supersedes my earlier reading of "2R" as the seller-clearance policy only. Implemented in `atie/loop.py` and `atie/config.py`, tested in `atie/tests/test_rr_policy.py`. Open: whether target evidence becomes a mechanical test. Historical results and frozen V1 untouched.

## D-156 (2026-12-12): event monitor integration approved and implemented
Monitor wired into the ATIE loop behind `ATIEConfig.monitor` (default OFF): every symbol at every completed 15m bar, neutral events, bounded batches, configurable wake and spend limits, dropped and expired events recorded, event-assisted discovery kept apart from agent-initiated. Design and evidence: `docs/atie/ATIE_002_POLICY_DESIGN_AND_CAPABILITIES.md`, `docs/atie/ATIE_002A_READINESS.md`.

## D-157 (2026-12-12): TL-KA-001 and ATIE-002 integrated on `atie-002/integrated`
Branches merged; one examination configuration. TL-KA-001 is NOT declared complete (owner ruling). The reconstructed operating protocol is preserved at `docs/governance/TRADINGLAB_OPERATING_PROTOCOL.md` with its own caveat (not byte-identical to the missing original; AGENTS.md and owner rulings take precedence). The 23-lesson collection keeps authority EXTERNAL_COMPILED. DeepSeek authors the independent knowledge examinations.

## D-158 (2026-12-12): review corrections before ATIE-002A readiness
(1) Named `rule_ids` in a knowledge search get their own verbatim slot and a reported lexical floor; (2) wake kinds narrowed to sparse kinds after the first readiness run showed area crossings exhausted the daily cap; (3) event freshness is counted in in-session minutes (daily-frame D-116 changes were undeliverable before); (4) the discovery split was removed: 'investigated' means the symbol was examined in the delivering call, and examination before delivery is recorded without withdrawing or crediting events. Evidence: `docs/atie/ATIE_002A_READINESS.md`.

## D-159 to D-162 (2026-12-12): ATIE-002A final event-delivery correction (owner options A+B)
D-159 generic area crossings and touches are log-only (kept and retrievable; promoted when the symbol is held). D-160 priority-aware bounded delivery (position-material, invalidation, completed Fakey, other methodological, volume; delivery order only, never confirmation). D-161 lifecycle states (actionable, superseded, invalidated, historical), no infinite freshness, exact reasons for every undelivered event, 100% accounting of high-priority events. D-162 target-evidence verification under the owner economic policy (cited candle high or area boundary verified; target must not exceed it; host never moves it). Reproduction found the first audit's low counts came mostly from a 20-tick fixture window: 1,101 of 1,223 events were discovered after the last model call. Details and numbers: `docs/atie/ATIE_002A_EVENT_DELIVERY_CORRECTION.md`. The original DeepSeek diagnosis text was not supplied and is not reconstructed. Synthetic evidence only; no real-market delivery guarantee.

## D-163 to D-167 (2026-12-12): ATIE-002A final preflight (owner 12:06Z and 12:08Z)
D-163 already-invalidated Fakey candidates are not pushed as opportunities and stay retrievable; an invalidation touching a candidate the agent was shown or a symbol with an open or pending position raises a `tracked_candidate_invalidated` alert (class invalidation, wake kind). D-164 the 2.0R gross minimum is re-evaluated at the actual fill open and a gapped fill below it is refused. D-165 live-runner guards: ATIE-002A id prepared with 220 calls and USD 3.00 but refused without `--owner-authorization-ref`, clean frozen tree, target evidence and monitor on, no `--max-ticks`, rehearsal ids cannot reach the provider, ledger cap = authorized cap minus one maximum call, consumed ids recorded on disk. D-166 the state-driven market architecture is deferred (proposal slot only). D-167 DeepSeek's original event diagnosis is preserved verbatim as historical and superseded; the 20-tick fixture is an examination-design defect, separate from the real first-in-first-out weaknesses. Record: `docs/atie/ATIE_002A_PREFLIGHT.md`. No paid call was made.

## D-168 (2026-12-12): ATIE-002A-LIVE-001 executed once under the owner's authorization
Owner message cmsg_01HQSEBXCPjGGo16mFvVNwDu2kHg7gNk3xb5ZF933fAtSm (verbatim in docs/atie/ATIE_002A_OWNER_AUTHORIZATION.md). Wake expenditure setting USD 0.30 applied through MonitorConfig. Executed at frozen commit 9eae9e2: 27 ticks, 12 wakes, 99 calls, USD 0.358, no entries. DEVELOPMENT_SMOKE_TEST on exposed data; no competence or profitability claim. Evidence: docs/atie/ATIE_002A_LIVE_001_EVIDENCE_SUMMARY.md. No further run authorized.

## D-168b to D-170 (2026-12-12): TL-INT-48 preparation (offline only)
D-168b contextual intelligence correction (host symbol context, structured observations checked deterministically, per-symbol evidence ids, one investigation nudge per tick) after the ATIE-002A-LIVE-001 findings at calls 46, 94/95, 98; record: docs/atie/CONTEXTUAL_INTELLIGENCE_CORRECTION.md. D-169 the examiner's wire contract (kit v1.0, verbatim in atie/exam_kit) is implemented as an adapter BESIDE the production loop (atie/exam_wire.py), with an examiner-side stub for testing; the pull-model adapter atie/exam_adapter.py is superseded. D-170 jsonschema 4.25.1 added to the project venv as a dependency. Readiness: docs/atie/TL_INT_48_READINESS_REPORT.md. No paid inference, no administration, no policy change; nothing authorized.

## D-171 (2026-12-12): TL-INT-48 final native integration verification (offline)
Candidate code commit f405b41. Transport reconciliation with the examiner's normalized boundary: channel-bound market proxy on raw bytes with delivery acknowledgement; one-argument open after bind_routing; evidence synchronization with the host before submission; private audit channel; three named digest conventions with an operator-run verifier; isolated allowlist index; run-wide ledger with zero effective authorization; candidate confinement. No paid inference, no administration, no policy change. Record: docs/atie/TL_INT_48_RELEASE_REPORT.md.

## D-172 (2026-12-12): TL-INT-48 correction ticket (base f405b41)
(1) TeachingView is a detached Library index with exact screened expansions and a combined projection commitment, verified at factory, session and recovery; the earlier fallback to a wide-library post-ranking filter (caused by a wrong import name and a broad except) is removed. (2) Delivery accounting: stage, check exact capacity, confirm handoff, then commit; uncertain acknowledgement stops for reconciliation; recovery credits only confirmed deliveries. (3) Authorization is a verified capability bound to run, alias, build, view and caps, redeemed at a separate trusted broker; strings are not authority; the superseded runner can never go live. Inert mock signer and broker for tests only. Record: docs/atie/TL_INT_48_CORRECTION_RELEASE_REPORT.md. No paid inference, no administration.


## D-173 (2026-12-12): Production intelligence correction (offline)
Owner assignment 2026-12-12 (consolidated production intelligence correction). Traced the production path and corrected only demonstrated gaps: one neutral coverage follow-up per tick when a terminal decision names a symbol the agent requested no market evidence for; one exact-feedback repair round for entry completeness and evidence problems (price and risk gates are never repaired, no price is touched); raw malformed replies preserved whole with sha256; tool requests journaled; decision-basis measurement labels and report counts. Switches `ContextConfig.coverage_follow_up` and `entry_repair_rounds` default ON. No change to risk limits, the 2.0R policy, target evidence, PTDP, the knowledge corpus or ranking, D-116 definitions or the monitor. 276 atie tests pass. Offline only: nothing here shows real model behaviour. Record: docs/atie/PRODUCTION_INTELLIGENCE_CORRECTION.md. No paid inference, no data fetch, no push; an unseen replay needs owner authorization (data window, id, limits).

## D-174 (2026-12-13): ATIE-002A-LIVE-002 executed once; halted early by a production defect
Owner authorization cmsg_01HQSEBXCPjGGo16mFvVNwDuU7D7hJ2Jg6SHYU9TYDgdfA. Frozen commit 60055a7. 72 calls, USD 0.3311, 13 of 36 reviews plus 8 wakes, no orders and no trades (corrected 2026-12-13: one META entry was written and then withdrawn before any gate; see D-177). Halt: an unchecked INVESTIGATE_NOW append exceeded the input bound and the loop halted the whole run. Also found: numeric-string observations marked contradicted; one unsupported META abstention. Not resumed or repeated. Report: docs/atie/ATIE_002A_LIVE_002_DIAGNOSTIC.md. Evidence (market data and transcripts) kept outside git.

## D-175 (2026-12-13): ATIE-002A-LIVE-002 targeted correction (offline)
Owner approval cmsg_01HQSEBXCPjGGo16mFvVNwDu94EKDg9jzUcZAHWfQxQRJ2. Input limit checked on every appending path; a review-size limit ends only that review and keeps the decision in hand; spending, integrity and risk halts unchanged. Numeric strings and recognised structure labels parsed; malformed and unverifiable separated from contradicted. Coverage follow-up also states unsearched higher-frame levels behind level or target claims. Audit now covers all alpaca_sip datasets. 297 atie tests pass. Record: docs/atie/ATIE_002A_LIVE_002_CORRECTION.md. No replay, fetch or paid inference.

## D-176 (2026-12-13): Context efficiency correction and independent opportunity inventory (offline)
Owner instruction cmsg_01HQSEBXCPjGGo16mFvVNwDuYLg62XV8CN4wiqTZkTdVxY. Compact memory and factored events, investigation and closing reserves, journal returns originals by tick; input limit unchanged. Recorded META review: opening 14,949 to 9,011 and a follow-up plus a further tool round fit. 306 atie tests pass. Inventory with the pre-existing V1 screen on 12-04..11: 0 of 11 protocol fakeys and 0 of 22 wider sequences pass. Record: docs/atie/CONTEXT_EFFICIENCY_CORRECTION.md. No fetch, paid inference or trading.

## D-177 (2026-12-13): ATIE-003 preparation paused; methodology authority audit (read-only)
Owner message cmsg_01HQSEBXCPjGGo16mFvVNwDuNMVjSRB5UNLiWmQFVvM7UN. Findings: docs/atie/METHODOLOGY_AUTHORITY_AUDIT.md. Includes a correction: ATIE-002A-LIVE-002 did contain one entry proposal. No code changed, no paid inference.

## D-178 (2026-12-13): TL-MAC-001 methodology authority correction (offline)
Owner message cmsg_01HQSEBXCPjGGo16mFvVNwDuBBRWyfURZrsb1dAVjg8yKp. zone.broken_high and pattern.fakey are no longer exclusive: the agent chooses any of 10 buy zones and 10 bullish patterns from AA_ORIGINAL sources and the host verifies the claims on closed candles (`atie/methodology.py`). Qualification is recorded apart from execution eligibility. Preserved: 2R, 1% risk, 3% stop, position, drawdown and capital limits, protective stops, PTDP. Added as execution restrictions: D-116 established 60m or daily downtrend refused mechanically (D-112), self-stated seller zone within 2R with zone.seller ABSENT refused, stop at or below the pattern low. Every proposal version is journaled. Records: docs/atie/METHODOLOGY_AUTHORITY_CORRECTION.md and METHODOLOGY_AUTHORITY_TRACEABILITY.md. TESTED offline; UNVERIFIED with a real model. No paid inference, fetch or trading. ATIE-003 stays paused.

## D-179 (2026-12-13): TL-MAC-001 final production readiness (offline)
Owner message cmsg_01HQSEBXCPjGGo16mFvVNwDuRqfaVCkvkZeKLvQ5uuf71C (3376516 provisionally accepted). Downtrend refusal kept with no override; challenges and refusals recorded as `independent_review`. Refusals tagged teacher, engineering reading, evidence or owner policy; refusals resting only on engineering readings are `undetermined`, still not executed. Sizing now limited to affordable cash (a tight stop could never fill). Holds journaled. BreakoutStub replaced by ScriptedAgent. Event monitor inspected, not changed: discovery is biased toward mother sequences (options put to the owner). One offline transaction and ten more on real exposed candles with a scripted agent. ATIE-003 packet prepared, not independently reviewed. Record: docs/atie/TL_MAC_001_FINAL_READINESS.md. No paid inference, fetch or trading.

## D-180 (2026-12-13): GTC-001 offline close-out (USD 0.00)
Owner message cmsg_01HQSEBXCPjGGo16mFvVNwDu3pPY6E8KQMkW4RxkfrTjNt. Commit beaeced had deleted atie.run_examination.live(), so no arm could start; restored. Chart op crashed on a wrong config path, sent a local file path instead of image data and was not offered to the model; fixed. Experience lifecycle now links to the review that proposed. area_history accepts weekly. Track A audit rebuilt on the development split only: no measurable gross edge over random entries; negative after costs. Monitor inspected, unchanged. No paid inference.

## Monitor: emitters needed to wake on the other eight bullish patterns (report only, nothing changed)
One detector per completed 15m and 60m bar for each of: engulf_bull, failed_bear, pin, doji_bull, above_sell, volume.above, broken_buy, false_break (fakey and inside already have mother-sequence events). Each needs: a neutral event kind with key candle, line, completing candle and lowest point; a KIND_CLASS entry; an INVALIDATION_REF on the lowest point; an entry in MonitorConfig.wake_kinds. Reusing methodology.verify_pattern keeps one definition. Wakes stay capped at 3 a day, and doji and volume readings pass about half of all candles.

## D-181 (2026-12-13): Hygiene and Track A selective ablation (USD 0.00)
Owner message cmsg_01HQSEBXCPjGGo16mFvVNwDuXMwwN5XbczSkLRBo32jJEZ. `runtime/exam_data` symlink removed from the index (it remains in history from beaeced: rewrite or squash before any push). Track A v3 on the development split only: no filter or exit rule shows a gross edge whose day-bootstrap interval excludes zero. 15m above_sell (n=29) is positive but exploratory and its interval includes zero. Report: ~/Downloads/track1_audit_v3.json (outside git). Validation and out-of-sample untouched.

## D-182 (2026-12-13): Path hygiene and history squash (USD 0.00)
Owner message cmsg_01HQSEBXCPjGGo16mFvVNwDu2zPGuNbigUdZMZvVDKkXt7. Local machine paths replaced in 28 tracked files. TL_ISSUE_002_PILOT_BUDGET_AND_SAFEGUARDS.md keeps it (hash in the handover manifest). The two TL-ISSUE-002 pilot artifacts are untracked again (kept on disk, unchanged); the frozen-file test now compares their content with the verified base. The unpushed commits 942e75a, 869c9e0, beaeced, 9e6db29, bd25a3a, 2657597 and 5b24d60 were squashed into one on top of 45eba40; hashes cited in earlier entries refer to the local backup branch. 45eba40 is already on the public remote branch dev/2026-12-13-full-integration and still contains the path: cleaning it needs a force-push, which was not done. core.knowledge_library now defaults the fields missing from merged units (one core test was failing).

## D-183 (2026-12-13): Frozen above_sell validation check and local data inventory (USD 0.00)
Run once after freezing (commit a0e300f): signals 2026-08-02..10-01, n=2 closed trades (1 unresolved, 15 setups before filters), net mean +1.77R. Too small to confirm or reject. 10-02..12-02 not used. Local data: alpaca_sip (22 US large caps, 2025-12..2026-12-02), alpaca_sip_r3 (151 US speculative stocks, 5m/15m from 2026-05-15), volume_study 2021 (about 519 symbols, 5m, exposed by D-136; 2022/2023 protected and not opened), Binance BTC/ETH/SOL 1h 2024-11-27..2026-11-27 in ~/Developer/trading-lab. Nothing fetched.

## D-184 (2026-12-13): Path scrub of the public dev branch (owner approval cmsg_01HQSEBXCPjGGo16mFvVNwDuVrwmq7sHZ4ZVQcmT9TynCZ)
**Untracked pilot files (kept on disk, unchanged):** `artifacts/tl_issue_002_live_pilot/TL_ISSUE_002_RAW_MODEL_RESPONSES.jsonl` and `artifacts/tl_issue_002_live_pilot/TL_ISSUE_002_LIVE_PILOT_RESULTS.json`.
**Frozen code:** `runtime/ptdp.py`, `core/deterministic_engine.py`, `core/structural_trend.py`, `core/zone_verifier.py`, `core/decision_turn_guard.py`, `scripts/v1_paper_trader.py` are byte-identical to base 32bf1d0 (git blob ids compared). Only the test's comparison changed: it now checks the pinned blob ids, so it holds after the history rewrite and on a clone.
**The failing knowledge test:** `core.test_market_tools.ProviderDelivery.test_knowledge_is_not_displaced_by_perception` raised KeyError `has_exception_cue` in `knowledge_context`: the 299 units merged by TL-KI-002 lack that field (and `prev`/`next`). `core.knowledge_library.load_library` now defaults the three fields; no unit text changed.
**Hand-over record:** one path line in `docs/TL_ISSUE_002_PILOT_BUDGET_AND_SAFEGUARDS.md` was scrubbed, so its sha256 is now 7ee45aa0b9580cc584351f6ec39dabceb25a7c18d8f1256b3974dd4a1490c0e4; the manifest and hand-over keep the original 25146bc8f6d59bc832519fa8f9fe6da1425f7912e49f18ef2b49a33ed649c6a3.
**History:** every commit from 6da6f33 (2026-12-06) on this branch is rewritten with the home path replaced, then force-pushed. Commit hashes cited above are the pre-rewrite ones.

## D-185 (2026-12-13): Three offline Track A checks on local data (USD 0.00)
Specification committed before running (scripts/track_a_local_checks.py). No row on any set has a gross or net 95% interval above zero. Frozen 15m above_sell on the other 16 large caps: net -0.29R (n=68, development) and -0.33R (n=23, validation): the lead did not generalise. 150 speculative names (2026-05-15..07-31, n_eff 5.25): baseline net -0.29R against -0.33R random; above_sell net -0.01R (n=822). BTC/ETH/SOL 1h (n_eff 1.28): baseline gross 0.00R, net -0.32R. Results outside git: ~/Downloads/track_a_*.json. Partitions: docs/DATA_PARTITIONS.md covers only the 22 SIP symbols; round 3 protocol covers the speculative set; no rule found for the crypto bars (cut at 2026-08-01 as instructed).

## D-186 (2026-12-13): Structural diagnostic: strict major zones, MOD-MP-001, 2021 regime (USD 0.00)
Owner message cmsg_01HQSEBXCPjGGo16mFvVNwDuQd9qs2xJCJdbc3V4DJ5F6P. Specification committed first (scripts/track_a_structural.py, 6c0eee8). Strict zones cut the speculative 15m setups from 51,402 to 11,234 without improving results. No row has a net 95% interval above zero. 2021 (100 names, 2021Q1 point-in-time list): every well-sampled row loses 0.23 to 0.34R net; above_sell 15m gross interval is entirely below zero (n=2,583). MOD-MP-001 15m trigger beat random entries on the speculative names (net -0.08 v -0.25R) but not in 2021 (-0.26 v -0.26R). Its daily trigger is near break-even net in 2021 (-0.01R, n=205, interval -0.39 to +0.48) with 6.5% stops, above the owner's 3% cap. 2022 and 2023 not opened. Results outside git: ~/Downloads/track_a_structural_*.json.

## D-187 (2026-12-13): 15m/60m candlestick rules dropped; daily-bar diagnostic (USD 0.00)
Owner message cmsg_01HQSEBXCPjGGo16mFvVNwDuN23QRf5VbkHuUd65o6pdy3: 15m/60m mechanical candlestick rules are dropped as the alpha source and Tadawul intraday bars will not be bought. Specification committed first (scripts/track_a_daily.py, 8a9ffff). 2021 (about 1,850 liquid US stocks a day): no row in either half has a net 95% interval above zero; tight-base breakouts beat matched random entries in both halves (2R: +0.12R and +0.07R) but lose 0.30 to 0.34R net; impulse + pullback loses in both halves; the only positive row (EMA pullback, 2 ATR trail, first half) reverses in the second. 2026 to 08-01: too few F1/F2 trades (1 to 13); one sensitivity row (F2 20d, 5% stop, 10-day-low trail, n=12) is above zero because of a few large winners (PENG, VSH, ALAB, TNGX) in names that were screened for volatility during April to June 2026, so that row is selected with hindsight; its excess over random includes zero. Crypto: not different from random in 2024-25 (n 19 to 37), and losing in 2026. SPY returned +28.7% in 2021. Splits with 2022/2023 and 2026 after 08-01 not opened. Results outside git: ~/Downloads/track_a_daily.json.

## D-188 (2026-12-13): Track A closed
Owner message cmsg_01HQSEBXCPjGGo16mFvVNwDuUHGs4P4hKiY73z7tKbYV5G. Track A is closed: no tested entry rule made reliable money after costs. Paid inference, training, data fetching and 2022/2023 access stay off; tight base will not be run on 2022. Report: docs/TRACK_A_CLOSURE_REPORT.md.

## D-189 (2026-12-14): Final ETF test at 0.35% risk (USD 0.00); Track A stays closed
Owner message cmsg_01HQSEBXCPjGGo16mFvVNwDuVPryfMjuNSBkc73y2HWV46. 22 ETFs, 2021 daily bars already on disk, specification committed first (scripts/track_a_etf.py, a40d450). No rule reliably beat random ETFs over the full year, and every account returned less than SPY held at the same average invested share. ETF_2 with a 3R target: +0.52R net (0.01 to 1.08), equal to random ETFs on the same days. At 0.05% a side three of five full-year accounts crossed 5%. The 0.35% risk was used in this simulation only; no production limit changed. 2022/2023 not opened. Results: ~/Downloads/track_a_etf.json. Included in docs/TRACK_A_CLOSURE_REPORT.md. Owner confirmed the closure on 2026-12-14 (cmsg_01HQSEBXCPjGGo16mFvVNwDuEbeNfezyQiYuUqpK2paUzf).

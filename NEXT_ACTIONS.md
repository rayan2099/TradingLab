# NEXT_ACTIONS.md — TradingLab roadmap

> Prioritized, dependency-aware execution plan. Re-evaluated every session.
> Status labels: IMPLEMENTED · TESTED · INDEPENDENTLY VALIDATED · FAILED · UNVERIFIED · BLOCKED.

---

## Phase A — Baseline & continuity (current)

| # | Action | Depends on | Status |
|---|---|---|---|
| A1 | Verify environment, repo, branches, PRs, durable state | — | IMPLEMENTED (see `CURRENT_STATE.md`) |
| A2 | Reproduce/characterize V5.1 failures | A1 | TESTED — 105 tests pass; 4 skip; exact replay **BLOCKED** on private `proposals*.json` |
| A3 | Restore `research/` + `docs/CANDLES_VOLUME_RULES.md` | A1 | IMPLEMENTED |
| A4 | Durable docs (this set) | A1–A3 | IN PROGRESS |
| A5 | Reconcile `research/` ↔ `runtime/` into one coherent tree; document ownership of the duplicated registry | A3 | pending |
| A6 | Open PR for the baseline (from `deepseek/baseline`) | A4–A5 | pending |

## Phase B — Repair the evidence contract (highest-priority technical work)

| # | Action | Depends on | Status |
|---|---|---|---|
| B1 | Entailment checker: verify a gate claim (zone/obstruction/volume/entry) is *supported by* the cited deterministic evidence, not merely that the ref exists | A5 | IMPLEMENTED + TESTED (`runtime/entail.py`, `runtime/test_entail.py`) |
| B2 | Wire entailment into `semantic_v53.py` validation (record `entailment`/`entailment_validation`; fail-closed flags `overclaim`/`contradicts`) | B1 | IMPLEMENTED + TESTED (129 pass / 4 skip) |
| B3 | Expand deterministic pattern/candle detection beyond engulf/inside/fakey/failed-bear, driven **only** by registry `condition` fields + `docs/CANDLES_VOLUME_RULES.md` | A5 | **DONE** — `derive_side` + `qualification_v52.evaluate` handle `above_sell`/`below_buy`/`broken_buy`/`false_break`/`false_breakout`; `detect_candle_patterns` + `detect_false_breaks` wired into scan behind the `extended_scan` flag (default off → replay reproducibility preserved). 25 tests. Remaining gaps (not fabricated): pin/shooting/doji (fuzzy thresholds), volume.above/below (needs a "volume candle"), RSI divergence |
| B4 | Autonomous candidate selection (scan all timeframes, rank by methodology-relevant criteria) replacing first-candidate-only | B3 | **DONE (iteration)** — `Investigator.decide` (V5.1/V5.2/V5.3) now falls through to the next uninvestigated candidate instead of stalling on `candidates[0]`. Methodology-aware ranking remains **deferred** (the current rank is an explicitly documented engineering policy, not an expert qualification) |

## Phase C — Knowledge retrieval & semantic validation

| # | Action | Depends on | Status |
|---|---|---|---|
| C1 | Evidence-grounded rule retrieval replacing the fixed 20-rule map | A5 | **DONE** — `relevant_rule_ids(c, side, gates)` includes a rule only when the deterministic gate evidence exhibits its condition (obstruction rules only with references; prior-low/high only with a matching contact; only `volume.definition` among volume rules). 7 tests in `test_evidence.py`. Source-document corpus retrieval (over `docs/CANDLES_VOLUME_RULES.md` + teacher/mod KBs) remains open |
| C2 | Independent label acquisition for the diagnostic benchmark (30–50 cases) | owner data | **BLOCKED** on private holdouts |
| C3 | First semantic-accuracy measurement | C1, C2 | BLOCKED |

## Phase D — Vision & platform

| # | Action | Depends on | Status |
|---|---|---|---|
| D1 | `perception/` component: chart image → deterministic reconstruction + cross-check | C2 (labels) | BLOCKED on data |
| D2 | TradingView / platform navigation integration (licensing + access verified) | D1 | BLOCKED |

## Phase E — Execution & examination

| # | Action | Depends on | Status |
|---|---|---|---|
| E1 | Paper-execution simulator (fills, fees, slippage, sizing, risk halt) | B2 | **DONE** — `runtime/paper.py` (+ 11 tests) mirrors lab_risk (1% risk/trade, 0.3% fee buffer, 5% latched halt, spot/long only). Not yet wired to a live engine run |
| E2 | `examination/` harness + `EXAMINATION_REGISTRY.md`/`ERROR_REGISTRY.md` tooling | A5 | **DONE** — `runtime/registry.py` (store) + `runtime/examine.py` (on-case runner: evaluate → optional model → entailment → registry record). 3 tests in `test_examine.py`. The batch runner over many candidates still pending |
| E3 | 1,000-case program (batches of ~50) with leakage isolation | C2, E1, E2 | BLOCKED on data |

## Phase F — Validation & financial experiment

| # | Action | Depends on | Status |
|---|---|---|---|
| F1 | Define + freeze quantitative acceptance thresholds (before holdout) | C2 | **DONE** — 22 justified thresholds frozen in `ACCEPTANCE_CRITERIA.md` (engineering / methodology / judgment / financial). Measurement still blocked on labels |
| F2 | Paper replication of the SAR 1,000 → 1,100 objective with full cost model | E1, F1 | pending |
| F3 | Readiness evidence + owner authorization for live | F1–F2 | BLOCKED by policy until validated |

---

## Immediate next executable steps (corrected after resource discovery)

1. **Adjudicate the benchmark labels** (B001/B002/B003) per `docs/ANNOTATION_PROTOCOL.md` — the
   teacher's replies are present and `pending_adjudication`; converting them to scored labels is now
   the decisive unblock for semantic accuracy (needs the owner as adjudicator).
2. **Run offline V5.x on the verified datasets** (`~/TradingLab_Data/experiments/alpaca_v5_*`, 3/3
   sha256) — `replay_v5_datasets.py` + `run_v53.py` (no key needed for deterministic replay).
3. **Live reasoning** once `DEEPSEEK_API_KEY` is supplied (`OWNER_SETUP.md` §3.1).
4. **TradingView navigation** once the owner authorizes an access method (`docs/TRADINGVIEW_SETUP.md`).

## Blocker register (exact, with what can continue independently)

- **No `DEEPSEEK_API_KEY`** → live reasoning calls impossible here. *Continue:* all mocked replay,
  contract/controller work, deterministic components, offline V5.x runs on the verified datasets.
- **No `ALPACA_API_KEY`/`ALPACA_SECRET_KEY`** → live acquisition impossible; **historical datasets
  are present and verified**. *Continue:* full offline replay and the 1,000-case program on the
  verified datasets.
- **Lesson transcripts not located** → 1 skipped test; voice-fidelity work. *Continue:* everything
  else (the style guide and spoken terms are present).
- **No real-money authorization** → paper/real execution out of scope. *Continue:* the paper
  simulator + Freqtrade dry-run harness.

## 2026-12-02 — protocol + Obsidian
- [OWNER] run `bash scripts/sync_obsidian.sh` in `~/TradingLab-Obsidian` (or authorize the branch
  switch) so the vault tracks `deepseek/baseline` (currently a stale Claude-lineage worktree).
- [AGENT] every session: follow `AGENTS.md`; read `TRADINGLAB_HOME.md` first; update CURRENT_STATE,
  NEXT_ACTIONS, DECISION_LOG; append a session note per `docs/templates/AGENT_SESSION.md`.

## 2026-12-02 — post Config-E milestone (honest plateau)
- [MEASURED] interpretation = 93.3 % rule recall with deterministic facts (Config E); 6-33 % with raw
  vision; 61-67 % with prose. Reasoning is NOT the bottleneck; OBSERVATION is.
- [BLOCKED] independent validation on the teacher's SAUDI screenshots: no Tadawul OHLCV (no authorized
  retail API), so they remain vision-bound (6-33 %) and cannot be scored via Config E.
- [BLOCKED] 1,000 independent examinations require teacher-derived labels; deterministic self-labeling
  is a unit test of interpretation, not an independent competence measure.
- [OWNER] to unblock: authorize a Tadawul data source, OR authorize a specialist vision/OCR layer for
  screenshots, OR provide annotated OHLCV for a subset of the teacher's Saudi examples.

## Terminal workstream (isolated from benchmark freeze)
1. Run terminal tests and full runtime regression; verify HTTP boundaries.
2. Load authorized US datasets; Saudi access/depth remains unresolved. Integrate runtime investigator and paper simulator with next-bar fills, gap and currency controls.
3. Implement isolated evaluator and per-agent sessions; add weekly calendar and richer chart controls.
4. Implement authorized read-only live feed, stale-feed halt, reconnection and reconciliation; shadow operations only until all existing readiness gates and owner authorization. See [[docs/TERMINAL_ARCHITECTURE]].

## 2026-12-03 — after the practice simulation (see docs/practice/VIABILITY_VERDICT.md)
1. [OWNER] Authorize a Saudi intraday data source; re-run `practice/` unchanged on Tadawul (the method's home market).
2. [AGENT] Forward paper-trade frozen v2 (no money) for 2–3 months, 100+ trades, vs the matched random baseline: `python -m practice.simulate --version v2 --baseline`.
3. [AGENT] Zone fidelity: rank/limit zones as the teacher draws them; replace the zone-count "confluence" with a pattern-count measure; validate on adjudicated teacher labels.
4. [OWNER] No real money at SAR 1,000: minimum commissions exceed the observed edge.

## 2026-12-03 (round 2), see docs/practice/ROUND2_RESULTS.md and docs/SAUDI_MARKET_DATA.md
1. [OWNER] Choose a Saudi data route: (a) check whether your TickerChart subscription can export 15m/5m candles and what its terms allow; (b) one month of SAHMK Business (SAR 1,499 + VAT) for 6 months of 15m; (c) a Saudi Exchange historical-data quote. Nothing is bought until you approve.
2. [AGENT] Forward blind sessions on live-delayed data (Dec 2026 onward), one bar at a time, to grow the analyst sample past 30 trades. Period B stays closed.
3. [AGENT] Engine: do not tune on Period A/B again. Selectivity (pre-open zone + room) is the measured difference, to be tested forward, not fitted.

## 2026-12-03 — PTDP v1.0 gate (see runtime/README_PTDP.md)
- Every experiment builds a PTDP report per trade through `ptdp.Gate`; `paper.Account` cannot open without a permit. Status: IMPLEMENTED, TESTED (synthetic). Not independently validated.
- Next: make the V5.3 reasoning agent write its own PTDP report (not the mechanical builder) and run it through the gate on fresh, non-Period-B data; rebuild or delete the five retired scripts; owner to confirm the protocols in `runtime/ptdp_protocols.json`.

## 2026-12-03 (round 3), see docs/practice/ROUND3_RESULTS.md
1. [AGENT] **Forward blind sessions** on dates after 2026-12-02 (the only fully fresh data):
   - top-gainer selection, one bar per step, no batching;
   - I-d written as a mechanical rule before starting;
   - target about 30 trades, 5 % halt, no money.
2. [AGENT] Code the missing teacher pieces before any new engine test, each sourced:
   - uptrend zone (zone 1);
   - "room to target" (I-c/`g#4222`);
   - market quality (`g#3872`, needs a US equivalent).
   Freeze, then test on forward data only.
3. [AGENT] Replace the fixed 3 % stop cap (category M, Saudi-calibrated) with a volatility-relative cap. Pre-register it; do not tune on Sep–Nov.
4. [OWNER] No decision needed. Nothing was bought, and no accounts were created.

## 2026-12-03 (forward paper trading), see docs/forward/
1. [AGENT] Each US trading day, after the close: fetch, replay the session bar by bar through
   `practice/forward.py`, then scan and plan the next session and push its hash before 14:30 UTC.
2. [AGENT] Stop at 30 evaluation trades, 60 sessions, 2027-03-31 or the 5 % halt, then score with
   `practice/forward_score.py` and report.
3. [OWNER] Review and merge the `forward-discretionary-v1` protocol entry (PR #14).
4. [OWNER, optional] To run without you: a local scheduled task in the Claude app and a sandbox write
   allowance for two private data folders (`docs/forward/OPERATIONS.md`). Not created by Claude.

## 2026-12-03 — workstation UI follow-up
1. [AGENT] Add durable replay/account recovery with hash-chain verification before restoring pending orders.
2. [AGENT] Add structured agent disconnection, credential, budget, invalid-response and stale-data states.
3. [AGENT] Automate bilingual browser acceptance for approval choices, portfolio updates and preference reload.

## 2026-12-03 — operational acceptance follow-up
1. [OWNER] If desired, explicitly authorize a bounded optimized API run with a USD ceiling to measure cache reads, actual token usage and screening recall.
2. [AGENT] Add a filesystem session lease and partial-fill recovery after the one-position simulator policy is revised.
3. [RESOLVED] Synthetic runtime fixture (`runtime/tools/make_synthetic_fixture.py`) and `Pillow` in `~/TradingLab-Training/.venv` are verified present and passing.

## 2026-12-07 — Post Dev Exam #1 (`deepseek-flash` FAILED at `1,200` output cap; `40/40` calls exhausted)
1. [OWNER — policy/budget decision] Decide next action on **`ERR-017`**: DeepSeek-Flash (`deepseek-flash`) truncated `38/38` responses (`30` exam + `8` retries) at `max_tokens = 1,200` (`finish_reason = "length"`), scoring `0/30` parsed decisions (`FAILED 7/10 scorecards`; actual off-peak spend `$0.058077` / `$0.1404006` conservative Peak bound). Any follow-up run requires either increasing `max_output_tokens_per_request` (e.g. `4,096`) / streamlining verbose per-rule prompt output, OR evaluating an alternative model under fresh explicit owner budget authorization.
2. [OWNER] Review PR entry `v1-bullish-fakey-paper` in `runtime/ptdp_protocols.json` (`docs/V1_HISTORICAL_PROTOCOL.md`) — remains **unapproved** and inactive.
3. [OWNER] Adjudicate the 5 preserved ambiguous cases (`9` questions) in `registries/unresolved_adjudication_registry.json` (`expert_adjudication_queue.csv`) and provide independent teacher verdicts (`teacher_adjudication_sheet.csv`) separately from deterministic controls.
4. [OWNER — architecture decision (`D-101`)] Review [docs/STRATEGIC_ASSESSMENT_ANTIGRAVITY_AS_TRADER.md](docs/STRATEGIC_ASSESSMENT_ANTIGRAVITY_AS_TRADER.md): decide whether to proceed with the recommended **Hybrid Architecture** (fixing `ERR-017` on stateless APIs + optional Role B blind Stage 1 exam on an uncontaminated `30–50`-case holdout/fresh pool excluding `TL-EXAM-001..030` and the `6` V1 audit symbols).
5. [OWNER — Pilot A01 Forensic Investigation & Next Gate (`D-107` / `ERR-020`)] Completed offline audit ([docs/FORENSIC_POST_A01_ROOT_CAUSE_REPORT.md](docs/FORENSIC_POST_A01_ROOT_CAUSE_REPORT.md) + [docs/PART_A_ARABIC_ADJUDICATION_REPORT.md](docs/PART_A_ARABIC_ADJUDICATION_REPORT.md)); deterministic chronology (`core/deterministic_engine.py`) and gap-preserving slice export (`export_terminal_slice`) fixes are now verified. Pending owner/teacher adjudication remains open on `CASE-05` (`AMZN` `60m` negativity vs `2.27R`) and `CASE-01/03` (`ABSTAIN` vs `NO_TRADE`).

## 2026-12-08 — Post Pilot A02 Final Verdict & Targeted Remediation (`$0.00`, `D-109` / `ERR-022`)
1. [OWNER — Architectural & Adjudication Decision (`D-109`, `ERR-022`)] Review [docs/A02_FINAL_VERDICT_REMEDIATION_REPORT.md](docs/A02_FINAL_VERDICT_REMEDIATION_REPORT.md) and adjudicate the 5 open methodological questions in [docs/OWNER_ADJUDICATION_ARABIC.md](docs/OWNER_ADJUDICATION_ARABIC.md) (distinguishing owner policy vs `0` independently teacher-certified holdouts):
   - Frozen official A02 verdict remains **`FAILED`**; offline lossless normalization recovers `5/6` while retaining failure on `A02-CASE-02` (`normalized_entailment = 0.8333`).
   - Current multi-round Antigravity `agentapi` cannot enforce `<= 4,000` generated tokens, `<= 50,000` new input tokens, or `<= 12` native tool calls; decide next phase (enforceable stateless API loops vs calibrated single-turn supervisory compact-packet evaluation under explicit owner policy).
2. [OWNER] Configure global IDE `File reads: deny paths` on `owner_sealed/`, `owner_sealed_a02/`, and secrets folders, and review pending PR `v1-bullish-fakey-paper` in `runtime/ptdp_protocols.json`.

## 2026-12-08 — After alt-model gate (`D-110`, `ERR-023`)
1. [OWNER] Accept or reject the recommendation in `docs/ALT_MODEL_FEASIBILITY_GATE_REPORT.md` (Antigravity as supervisor/engineer, not primary trader). No further Role B runs are authorized.
2. [OWNER, optional] Authorize a clarification of disqualifier-status semantics in the output contract (`ERR-023`) before any future independent qualification.

## 2026-12-08 — After ERR-023 investigation (`D-111`)
1. [OWNER] Answer question 7 at the end of `docs/OWNER_ADJUDICATION_ARABIC.md` (daily bearish engulfing). Question 6 is an optional confirmation of the existing downtrend block. Supersedes item 2 of the `D-110` list.
2. [AGENT, needs separate authorization] Wire `v2_polarity` (`require_contract_v2=True`) and `fence_current_step` into the investigation runner, then check on fresh development cases. Not started.

## 2026-12-08 — After operational integration (`D-112`)
Supersedes the `D-111` list.
1. [OWNER] Authorize, or not, the 4-case dev validation in `docs/DEV_VALIDATION_V2_PROCEDURE.md` (4 invocations, `$0.00`, existing subscription).
2. [AGENT, after 1] Stage and run it exactly as written; report; stop.
3. [OWNER, open] Equal-body engulfing definition and the blocking role of the other bearish patterns (`docs/OWNER_ADJUDICATION_ARABIC.md`, question 7).
4. [Next milestone, after a pass] Autonomous historical market investigation through `run_guarded_exchange_turn` and the guard. PTDP approval is still required before any paper order.

## 2026-12-08 — After dev v2 run (`D-114`, `ERR-024`)
Supersedes the `D-112` list.
1. [OWNER] Question 8 in `docs/OWNER_ADJUDICATION_ARABIC.md`: is a corrective 60m pullback into a daily buyer zone an "established 60m downtrend" that blocks ENTER?
2. [OWNER] How the 4,000 output-token limit applies under Claude Code (count includes reasoning across turns), or whether to keep it and treat this as a harness limitation.
3. [AGENT, after 1–2, needs new authorization] Fix what the answers require (fixture, host trend facts in the packet, PRESENT-claim entailment check) and validate on new fresh cases; DV2-1 is now exposed and cannot be reused blind.
4. [OWNER, open] Question 7 (equal-body engulfing, other bearish patterns).

## 2026-12-08 — After ERR-024 investigation (`D-115`)
Supersedes items 1–3 of the `D-114` list.
1. [OWNER] Confirm the operational wording of Decision 1 (question 8 decision block in `docs/OWNER_ADJUDICATION_ARABIC.md`).
2. [AGENT, offline, after 1 and a go-ahead] Host structural trend fact (explicit states, no first-vs-last fallback); validator checks PRESENT trend disqualifiers against it (unsupported → entailment failure, decision stays non-ENTER); replay test on the frozen DV2-1 submission. No inference.
3. [LATER, needs authorization] New fresh cases; competence and efficiency scored separately; avoid per-response truncation retries.

## 2026-12-08 — After structural trend correction (`D-116`)
Supersedes the `D-115` list.
1. [OWNER] Confirm that mixed structure (HH with LL, or LH with HL) is UNDETERMINED and blocks ENTER, or say how sideways ranges should be treated (`OWNER_ADJUDICATION_ARABIC.md`, end).
2. [AGENT, offline, $0] Build new fresh dev cases whose daily and 60m history contains enough confirmed swings (ENTER with established up or corrective structure; established downtrend; insufficient; mixed), checked by `core/structural_trend.py` before staging. Smallest step toward autonomous historical investigation.
3. [OWNER] Authorize, or not, a compact validation on those cases scoring competence and efficiency separately, without a per-response cap that triggers truncation retries.
4. [AGENT, after a pass] Historical investigation runner through `run_guarded_exchange_turn` with `host_facts`. PTDP approval still required before any paper order.

## 2026-12-08 — Real-market development (`D-117`)
Supersedes the `D-116` list (no further synthetic cases).
1. [OWNER] Is requiring both daily and 60m upward or corrective intended? It leaves ENTER reachable at 3.1% of samples.
2. [OWNER] Authorize, or not, the unscored development investigation (`docs/HISTORICAL_INVESTIGATION_PROCEDURE.md` §2–4), including the per-response cap.
3. [OWNER] Say who labels the evaluation cutoffs independently of the engine.
4. [AGENT, after 2] Run it, review by hand, report tokens against the 4,000 target. PTDP approval still required before any paper order.

## 2026-12-08 — After development run 01 (`D-118`)
Supersedes the `D-117` list (items 1-3 answered by the owner; run executed).
1. [OWNER] Give the review packet to ChatGPT; save its answers unchanged before looking at any engine or model result.
2. [OWNER] Authorize, or not, a re-frozen continuation: 4 unused calls on SMR with up to 4 rounds (alternative: SMR and CMPS, 2 rounds each).
3. [AGENT, after 1] Hash the answers, compare with engine and Sonnet decisions, list disagreements for owner or expert adjudication.
4. [OWNER, later] Trend frame rule and 2R clearance (`docs/TREND_SENSITIVITY_2026-12-08.md` §7).

## 2026-12-08 — After the SMR continuation (`D-119`)
Item 2 of the `D-118` list is done. No model call is authorized.
1. [OWNER] ChatGPT labels for the 16 cases, saved unchanged before any comparison (packet only).
2. [OWNER] Withdraw or keep the questions that rest on `g#17014` (TL-EXAM-009 is excluded only for that).
3. [AGENT, after 1] Compare and list disagreements for adjudication.
4. [OWNER, later] Whether to add a deterministic missed-pattern check (`ERR-027`) before any further model run.

## 2026-12-08 — After owner rulings (`D-120`)
Supersedes item 2 of the `D-119` list. No model call is authorized.
1. [OWNER] Independent methodological review of the 16-case packet; save answers unchanged before comparison.
2. [OWNER, after 1] Next decision.

## 2026-12-08 — Independent review (`D-121`)
1. [OWNER] Give the reviewer only `~/Desktop/TradingLab_Independent_Review.zip`; save the answers unchanged.
2. [OWNER] Next decision. No model call is authorized.
3. [KNOWN, not changed] Nothing reads `registries/adjudication_corrections.json`; `prepare_ai_qualification.py` would still generate `g#17014` questions and overwrite the registry if rerun.

## 2026-12-08 — After reconciliation (`D-122`)
1. [OWNER] Approve or reject building a teacher/expert-labelled positive reference (report §7).
2. [OWNER] Questions: which highs are seller zones; may a fakey cross sessions; may sweep and close be one candle.
3. No model call, V1 change or architecture work is authorized.

## 2026-12-08 — After the perception foundation (`D-123`)
1. BLOCKED on owner: give `TradingLab_Expert_Questions_AR.html` to a qualified expert (or answer it).
2. BLOCKED on owner: approve the fresh evaluation set (23 cases) and whether dates after 08-31 may be used.
3. BLOCKED on owner: decide how a model's own zone is graded before any run with observations.
No model call, strategy change or order is authorized. Details: `docs/HYBRID_PERCEPTION_FOUNDATION_2026-12-08.md`.

## 2026-12-08 — After evaluation preparation (`D-124`)
1. BLOCKED on owner: give the expert the question document and the blind packet `TradingLab_assessment_packet_EV.zip`.
2. BLOCKED on owner: keep or drop the 3 candidates that share a first-run day.
3. Do not run the set. No model call, strategy change or order is authorized.

## 2026-12-08 — After V2-HYPOTHESIS-01 (`D-125`)
1. BLOCKED on owner: approve the procedure and decide the three open points in `docs/V2_HYPOTHESIS_01.md` §7.
2. Then: implement `core/v2_hypothesis.py`, tests and parity gate; freeze; run single variants before combinations.
3. Do not run the frozen set or open the sealed session. No model call or order is authorized.

## 2026-12-08 — After the V2-HYPOTHESIS-01 results (`D-126`)
- STOPPED for the owner, as assigned. No further run or tuning without a new authorization.
- Owner decisions: which timeframes must trend up; what makes a seller zone significant and whether 2R is only a target.
- If authorized later: a labelled zone and pattern sample; then one frozen definition measured forward with real broker costs and a cost test that keeps levels fixed (`ERR-033`).

## 2026-12-08 — After the robustness audit (`D-127`)
- STOPPED for the owner. No further analysis of this dataset and no parameter search without a new authorization.
- Needs the owner: permission to look up earnings dates, or a supplied calendar, to check the overnight trades.
- Later measurement only with exit rules frozen first (close-based stop, earnings restriction), on new data with real broker costs.

## 2026-12-08 — V2-HYPOTHESIS-01 closed (`D-128`)
- STOPPED. The earnings lookup is done. No further analysis of this dataset without a new authorization.
- For the owner to decide if work resumes: which reading of the earnings practice applies to US stocks; stop type; required trend frames; seller-zone significance.
- Any future performance question needs one definition frozen first, then forward data with real broker costs.

## 2026-12-08 — Coverage audit done, roadmap proposed (`D-129`)
- STOPPED. No experiment, lookup or model call is authorized.
- Owner decides: whether volume candle and zone location are the next study; the starting volume definition; whether to set aside unexposed data now.
- If approved, the first step is Stage 0 (written definitions, no outcomes) in `docs/METHODOLOGY_COVERAGE_AUDIT_2026-12-08.md`.
- Any later scoring of the frozen set reports results with and without `EV-18`, `EV-19`, `EV-22`.

## 2026-12-08 — Volume and location specification awaiting approval (`D-130`)
- BLOCKED on the owner: definitions and hypotheses (spec §4 and §3); development-data download; then counts, then the event study, each authorized separately.
- First step after approval: event module with synthetic tests in the existing layout; no download or run without its own approval.
- Free disk space on the Mac was about 2.5 GB.

## 2026-12-08 — Data acquisition blocked on disk space (`D-131`)
- Owner: free the disk to at least 6 GB (7.5 GB for all three years); review spec §3 and §4; choose the survivorship method; decide on 2020 warm-up.
- Then: write the quarterly universe screen, download 2021 first (`scripts/acquire_volume_study.py`), run integrity checks, and stop before counts.

## 2026-12-09 — Volume study ready for experimental authorization (`D-132`, `D-133`)
- Owner: read section 11 of the specification (eight choices I made), then authorize the counts step on 2021 (groups, match rates, adequacy; no outcomes), and later the event study.
- Then: counts only, freeze data hashes and code in a commit, run once, report all results.

## 2026-12-09 — Owner decisions after the 2021 feasibility report (`D-134`)
- Decide: keep frozen matching and accept inadequacy, or approve a change (delay matching, range band, regression adjustment); whether "at a zone" (58% of ordinary events) is acceptable; whether 2022 may join development.
- Outcome analysis remains unauthorized.

## 2026-12-09 — After amendment A1 (`D-135`)
- Owner decides: authorize H1 outcome analysis (comparison C primary, high-only sensitivity required); confirm planning spread 0.4 / 1.5 ATR and design effect 2; whether H2/H3 need more data (2022 stays validation); zone definition review for H2.
- No outcome analysis until authorized.

## 2026-12-09 — After the H1 outcome study (`D-136`)
- Owner direction: next milestone TL-INTEGRATION-01 (integrated autonomous trading agent); no H2, H3 or further standalone statistical studies; no additional data acquisition.
- Volume candles: H1 shows no detectable meaningful benchmark-relative information on 2021 (primary +0.018 ATR, fragile). Any use of the 2022 validation partition needs a new owner authorization.
- Record the broad stacked buyer-zone issue as a future methodology research question (Z0 unchanged; Z1-Z3 diagnostic only).

## TL-ISSUE-001 follow-ups
1. DeepSeek independent verification of the wiring on a wider sample.
2. Owner decisions: V1 input-token bound vs a request channel (schema change); X posts; attribution of CVR sections 8.4-8.7; the missing 23 lessons.
- TL-ISSUE-001 round 2 owner inputs: tweet exposed-id list; OK for local transcription (model download); the extra-lessons file in `sources/extra_compiled/`; authorization for the option B pilot; then DeepSeek verification per `docs/DEEPSEEK_VERIFICATION_BRIEF_TL_ISSUE_001.md`.

## TL-ISSUE-002 follow-ups
1. DeepSeek independent verification (`docs/DEEPSEEK_VERIFICATION_BRIEF_TL_ISSUE_002.md`).
2. Owner decisions: the input-token bound (about 24,000 or 28,000) or paid rounds; definitions the teacher did not give (volume classes, structural versus internal pivots, uptrend-line anchors, sloping lines); 5m to the V1 provider path; a pilot of about 20 live decisions (worst case under 0.20 USD, not authorized).

## TL-ISSUE-002 final round
1. Relay the updated DeepSeek brief. 2. Owner: stay at 28,000 (3 of 10 omit 5m sequences, named) or approve about 31,000. 3. After verification and explicit authorization only: live pilot per `docs/PERCEPTION_PILOT_PLAN_TL_ISSUE_002.md`.

## TL-ISSUE-002 next
1. Owner or coordinator relays docs/DEEPSEEK_VERIFICATION_BRIEF_TL_ISSUE_002.md to DeepSeek.
2. Owner confirms the input bound in the thread (31,000 applied per owner thread message).
3. After verification only, owner decides on the 20-case pilot ($0.25 cap, docs/PERCEPTION_PILOT_PLAN_TL_ISSUE_002.md).

- TL-ISSUE-003: DeepSeek independent verification using `artifacts/tl_issue_003/TL_ISSUE_003_DEEPSEEK_VERIFICATION_BRIEF.md`. Any live-model validation needs a separate explicit owner authorization.

## ATIE-001 next (owner decisions)
1. Review `docs/atie/` and register or reject protocol `atie-001` (`atie/ptdp_protocol_atie001_proposal.json`).
2. Choose the data route (smoke test on exposed bars, or authorize a post-2026-12-02 fetch after freeing disk) and confirm the 31,000 bound for ATIE.
3. Only then issue a new `ATIE-001-*` authorization with model config, cap and call limit (plan: `docs/atie/ATIE_001_LIVE_EXAMINATION_PLAN_AND_COST.md`).

## After ATIE-001-LIVE-001
1. Independent review of `ATIE_001_DECISION_BY_DECISION_AUDIT.json` (30 ticks, review sheets pending).
2. Owner decides: fix the JSON-mode `type` key echo (contract or prompt) and the unbounded `shapes` request, then whether any second run is authorized; the genuinely unseen forward-data examination remains a separate mission.
3. Reviewed PR for the `atie-001` protocol entry.

## TL-KA-001 next
1. Owner answers: lessons 6 onward of the course, the 3 voice messages, who the `RAY` analyses belong to, an independent test author, TRADINGLAB_OPERATING_PROTOCOL.md.
2. Independent review of rule-to-original candidates (`his_words_retrieval_candidates_unreviewed`).
3. ATIE-002 offline work: monitor layer, ATIE-001 early-close erratum, D-116 status note.

## ATIE-002A next (owner decisions)
Authorization and ceiling for any live run; unexposed data; target-evidence rule; wake limits; DeepSeek examinations; lessons 6+; D-116 verification. See docs/atie/ATIE_002A_READINESS.md.

## ATIE-002A after the delivery correction
Owner decision on docs/atie/ATIE_002A_EXECUTION_AUTHORIZATION_REQUEST.md (id, window, ceilings, smoke-test classification). Supply the original DeepSeek diagnosis text. Everything else as listed above.

## ATIE-002A execution
Owner: authorize the exact command in docs/atie/ATIE_002A_PREFLIGHT.md section 6 (cite your authorizing message id), confirm the provider prices, and decide the wake USD cap.

## After ATIE-002A-LIVE-001
Independent review of the decision-by-decision audit and transcripts (DeepSeek). No further run is authorized.

## TL-INT-48
Owner/examiner: decisions in docs/atie/TL_INT_48_READINESS_REPORT.md section 9; no administration without explicit authorization.


## Production intelligence correction follow-up
Owner decision needed: authorize a data window from 2026-12-04, a new run id and limits (proposal in docs/atie/PRODUCTION_INTELLIGENCE_CORRECTION.md section 7). Until then no replay. The closed TL-INT-48 sitting awaits the examiner's grading.

## After the ATIE-002A-LIVE-002 correction
Owner decision only: whether to authorize a new window, id and limits. Open question for that decision: brief size versus the 31,000 input bound.

## Before any further paid replay
Owner decision: whether to authorize one, and on what window length. The V1 screen passed about two cases a month on these six symbols in exposed data, so a six-session window can barely test detection.

## After TL-MAC-001
Owner review of docs/atie/METHODOLOGY_AUTHORITY_CORRECTION.md, including whether an evidence-backed challenge should override the D-116 downtrend refusal. ATIE-003 stays paused until then; a replay needs a new owner authorization.

## Before ATIE-003
1. Owner names an independent reviewer for the packet. 2. Owner decides the event monitor option. 3. Owner authorizes window, cap and attempts, or changes them. See docs/atie/TL_MAC_001_FINAL_READINESS.md.

## After Track A closure
No trading experiment is authorized. ATIE-003 and Track B stay paused. Any restart needs a new idea or new information and an owner decision (docs/TRACK_A_CLOSURE_REPORT.md, section 6).

# CURRENT_STATE.md — TradingLab baseline

> Authoritative snapshot of what exists, what works, and what is missing.
> Established 2026-12-02 by the DeepSeek take-over session.
> **Everything below was verified against the repository and a local test run on this date.**
> Anything not verified is labelled UNVERIFIED.

---

## 1. Repository topology (verified)

- Remote: `https://github.com/rayan2099/TradingLab` (public). GitHub CLI authenticated as `rayan2099` (scopes: `gist`, `read:org`, `repo`, `workflow`).
- **Only `main` is merged.** `main` = commit `77ea85a` "Phase 1 baseline: Freqtrade lab, 6 slots + benchmark, risk v2" (28 files). It is a **Freqtrade paper-trading lab** — *not* the methodology reasoning engine.

| Branch | Purpose | PR | State |
|---|---|---|---|
| `main` | Phase 1 Freqtrade lab (7 bots, risk v2) | — | merged |
| `phase1-hardening` | Scorecard, persisted risk, local runner, CI | #1 | OPEN |
| `claude/project-thread-ohwu8c` | Phase 2 strategy lab | #2 | DRAFT |
| `claude/project-thread-jvxaag` | Candles & volume rules (draft) | #3 | DRAFT |
| `claude/project-thread-gwnxhe` | Center repo on الملخص ٩ course | #4 | DRAFT |
| `codex/comprehensive-knowledge-extraction` | **Knowledge-extraction layer (`research/`)** | #5 | OPEN |
| `claude/v52-controller-recovery` | **V5.2 controller recovery (`runtime/`)** | #6 | DRAFT |
| `claude/v53-chart-tools-arabic` | **V5.3 chart tools + Arabic terms** | #7 | DRAFT |

### Critical structural finding

`codex/comprehensive-knowledge-extraction` and `claude/v52-controller-recovery` are **sibling branches**, both forked from `main` (`77ea85a`), neither merged into the other:

- `codex` adds `research/` — the evidence-traceable **knowledge-extraction** layer for the Telegram group «احتراف المضاربات اللحظية ٩» (PR #5).
- `claude/v52→v53` adds `runtime/` — the **V5.1→V5.3 reasoning engine** (PR #6, #7), which imports `COURSE_RULE_REGISTRY_V08.json` and `methodology_v12.py` from the codex work but drops the rest of `research/`.

The two valuable workstreams had drifted apart. The V5.3 branch deleted `docs/CANDLES_VOLUME_RULES.md` even though `runtime/terms_v53.py` still cites it (`CVR = 'docs/CANDLES_VOLUME_RULES.md@588c3915…'`).

**Action taken this session:** created working branch `deepseek/baseline` from `claude/v53-chart-tools-arabic` and restored `research/` + `docs/CANDLES_VOLUME_RULES.md` from the codex branch so both workstreams coexist. `research/COURSE_RULE_REGISTRY_V08.json` and `runtime/COURSE_RULE_REGISTRY_V08.json` are byte-identical (verified).

---

## 2. Version lineage (verified from `runtime/`)

| Version | What it is | Evidence of existence |
|---|---|---|
| V2 | adaptive/practical agent, 427-action journal, 50 advances | `adaptive.py`, `practical.py`, DATA_MANIFEST `events(5).jsonl`, `report(7).json` |
| V3 | research platform, navigation/scan cache | `platform_v3.py`, `run_v3.py`, `qualification_v3.py` |
| V4 | Alpaca IEX adapter (5-min raw bars, paper calendar) | `alpaca_v4.py`, `run_v4.py`, `README_V4.md` |
| V5 | rule-linked deterministic research (SUPPORTED geometry only) | `run_v5.py`, `qualification_v5.py`, `README_V5.md` |
| **V5.1** | bounded **DeepSeek** model investigation pilot | `semantic_v51.py`, `run_v51.py`, `README_V51.md` |
| **V5.2** | controller recovery for the five V5.1 failures | `semantic_v52.py`, `evidence_v52.py`, `qualification_v52.py`, `run_v52.py`, `README_V52.md` |
| **V5.3** | chart tools + teacher's Arabic terms + spoken voice | `chart_v53.py`, `terms_v53.py`, `semantic_v53.py`, `run_v53.py`, `README_V53.md` |

The V5.1 engine itself arrived as an external archive `TradingLab_V51_Reasoning.zip` (sha256 `195b20ca…9d75`), imported unchanged as the V5.2 baseline (`3049e12`).

---

## 3. What the engine actually is (verified from source)

The deterministic core is **not** a trading strategy — it is a research instrument that always abstains:

- `methodology_v12.py` — OHLC primitives: `engulf` (bull/bear, body/full-range), `mother_sequence` (inside/fakey), `false_break`, `qualify`. The only implemented patterns.
- `agent.py` — `Platform` (closed-bar interface: **no future candles**, no broker) + `Agent` state machine (`context → scan → investigate → decide → advance`). `decide()` returns `ABSTAIN` with `risk_veto: True` and lists unresolved blockers. Scope note in source: *"engulf only; other patterns not implemented in this policy"*.
- `reasoning.py` — deterministic evidence: pattern discovery, volume comparison, zone/obstruction **hypotheses** (all marked `not_adjudicated` / `expert_qualified: None`).
- `semantic_v5x.py` — the **DeepSeek** model layer (`deepseek-flash`, non-thinking, JSON mode). Model claims are proposals only; they never authorize orders or change gate states.
- `evidence_v52.py` — picks relevant rules (fixed engineering mapping) + compact paged evidence.
- `qualification_v52.py` — derives trade direction from the pattern's own completed candles (`None`/UNKNOWN when ambiguous).
- `chart_v53.py` — chart viewport ops: `set_timeframe`, `zoom`, `pan`, `inspect_candle`, `volume_profile`, `render` (SVG).
- `terms_v53.py` — teacher's Arabic terms from the registry `term` field + spoken-voice forms (lesson transcripts).

**Knowledge base:** `COURSE_RULE_REGISTRY_V08.json` — 47 rules with fields `id, term, kind, condition, qualification, expert, source, status, empirically_validated`. Scope: *"Spoken lessons 1–5 and discussions 2–3; not exhaustive; normalized paraphrases, not verbatim quotations."* **`empirically_validated` is present but no rule is empirically validated** (this is the "semantic accuracy null" problem).

**The method (one sentence, from `docs/CANDLES_VOLUME_RULES.md`):** find a market-maker zone on a higher timeframe (daily/weekly), wait for price to return into it, enter only when an intraday pattern (15m/5m) forms inside the zone, stop ≤ 3 %.

---

## 4. Test status (reproduced locally this session)

Environment: macOS, Python 3.11.4, stdlib only. Commands run in `runtime/`:

```
python3.11 tools/make_synthetic_fixture.py   # generated 78-bar synthetic fixture
python3.11 -m unittest -v                    # Ran 188 tests … OK (skipped=4)
```

- **188 tests pass** (V5.1–V5.3 baseline + entailment + patterns + evidence retrieval + registry +
  paper simulator + examination runner + autonomous iteration). See `NEXT_ACTIONS.md` for the map.
- **4 skipped**, all because private data is not present:
  1. `SavedTraceReplay.test_v51_reproduced_exactly` (needs `TRADINGLAB_V51_EVIDENCE` = original `proposals*.json`)
  2. `SavedTraceReplay.test_v52_failures_all_diagnosed`
  3. `SavedTraceReplay.test_v52_repair_and_compliant`
  4. `SpokenVoiceTests.test_spoken_counts_match_private_transcripts` (needs `TRADINGLAB_TRANSCRIPTS`)
- The V5 sample run summary (deterministic engine, AAPL) still reads:
  `pattern_geometry:SUPPORTED 51, zone:UNKNOWN 51, obstruction:UNKNOWN 51, volume:UNKNOWN 51, entry:UNKNOWN 51, approved_for_trading: False, paper_orders: 0`.

**Mechanical success is real; trading competence is not yet demonstrated.**
**The deterministic, offline-testable foundation is complete (as of round 10); the remaining work**
**is blocked on owner resources — see `OWNER_SETUP.md`.**

---

## 5. The V5.1 failures (documented + regression-tested, **exact reproduction now verified on real data**)

The five failures are recorded in `runtime/README_V52.md` and enforced by `test_v52.py` (F1–F5, all pass). The offline replay was **reproduced on the verified Alpaca datasets 2026-12-02**: `replay_v5_datasets.py` regenerates the V5.1 proposals byte-equal to the saved ones (`v51_regenerated_equals_saved: true`), the V5.1 token total matches the documented 213,327, and V5.2 recovers all 6 cases to valid proposals (`candidate_matches_v51: true`).

| # | V5.1 failure | Root-cause class | V5.2 fix (TESTED) |
|---|---|---|---|
| F1 | model repeated `inspect 15` → `ValueError('repeated inspection')` (4/6) | prompt/contract under-specified state | `state` carries rounds/inspected/allowed/history; `REPEATED_INSPECTION` code; final round must conclude |
| F2 | conclusion had extra keys `decision`,`no_orders` → `ValueError('invalid conclusion')` (1/6) | strict contract + no repair path | full JSON contract, one bounded repair naming exact extra keys |
| F3 | only `type(e).__name__` saved → message lost | diagnostics | `diagnostics[]` records code+message+stage+round+usage |
| F4 | `side='sell'` only for `engulf_bear`, else `buy` | hardcoded default direction | `derive_side()` from the pattern's own candles; `None`/UNKNOWN when ambiguous |
| F5 | every call carried all 47 rules + up to 393 pivots | oversized payload | 20 rules mapped to gates + paginated evidence (8/page), bars as columns |

The 8 failure modes in the take-over brief map onto these five plus the open issues in §6.

---

## 6. Open issues (from `README_V52.md`, updated at V5.3 + this session's repair)

1. ~~Evidence validator checks that references *exist*, not that they *support* the claim.~~ **REPAIRED** — `runtime/entail.py` (round 1).
2. ~~Rule relevance map is a fixed engineering mapping, not expert retrieval.~~ **REPAIRED** — `relevant_rule_ids(c, side, gates)` is evidence-grounded (round 6).
3. ~~Candidate selection = the deterministic engine's first candidate, 2 per symbol.~~ **REPAIRED** — 9 patterns detected (rounds 2/5) and `decide()` iterates to the next uninvestigated candidate (round 9).
4. **Obstruction "nearest-first" ordering is a heuristic, not a validated clearance algorithm.** Still open — but each obstruction now carries `distance_pct`; clearance adjudication needs independent labels (blocked).
5. **No independent labels → semantic accuracy is `null`.** Still open — blocked on the owner's holdouts (B001/B002/B003); unblock path in `OWNER_SETUP.md`.

---

## 7. Data inventory (private, NOT in this repository — listed by hash only)

Authoritative inventory: `runtime/DATA_MANIFEST.json` (verified on the V5.3 branch; kept in sync with the owner's Mac on 2026-12-02).

| Resource | Size / count | Where | Access from this session |
|---|---|---|---|
| X (Twitter) corpus | 7,998 tweets, 9,795 images (9,699 distinct) | owner `~/Downloads` / `~/TradingLab_Data` | **BLOCKED** (not on this machine) |
| Telegram export | 26,398 records, 14,940 photos | owner machine | **BLOCKED** |
| `research.sqlite` | 26,398 msgs / 14,940 imgs | owner machine | **BLOCKED** |
| Holdout exam images | B001=20, B002=20, B003=60; 337 held-out msg ids | owner machine | **BLOCKED** |
| Alpaca V5 datasets | AAPL/MSFT/NVDA × 1,446 5-min IEX bars, 19 sessions (2026-11-02…11-29) | owner machine | **BLOCKED** |
| Handover `TradingLab_Agent_Handover.md` | 51,207 bytes (sha256 `d9750cdb…`) | handover evidence zip | **BLOCKED** (content not in repo) |
| V5.1 recorded model replies | 11 replies, 6 cases | `runtime/fixtures/v51_traces.json` | **available** |

---

## 8. Execution capability of this session (verified, corrected 2026-12-02)

- Available: `git 2.54`, `gh` (authed as `rayan2099`), `python3.11/3.14/3.15`, `node 22`. No `pnpm`.
- **No `DEEPSEEK_API_KEY`** → live model calls are impossible here (offline replay + mocks only).
- **No `ALPACA_API_KEY`/`ALPACA_SECRET_KEY`** → live *acquisition* impossible; **historical datasets are present and sha256-verified** (`~/TradingLab_Data/experiments/alpaca_v5_*`, 3/3).
- **Private research data IS present on this machine** (corrected from an earlier "blocked" claim): Telegram
  export, `research.sqlite`, the X corpus, the benchmark exam images + the teacher's replies
  (`~/Downloads/TradingLab_v03/benchmark_B00{1,2,3}/`), the holdout exclusion manifest, and the style guide.
  The lesson transcripts have not been located.
- Net: this session can run the deterministic/mocked test suite **and real offline replays on the verified
  datasets**, read the committed registry/rules, and modify the repository. It cannot perform live model
  calls, live data acquisition, vision on real charts, or real/paper execution (no API keys). See
  `scripts/setup_resources.sh` and `docs/INTEGRATION_PLAN.md`.

---

## 9. Preserve / repair / replace / extend (first-pass decisions)

- **PRESERVE** — `main` Freqtrade risk harness (`lab_risk.py`, safety gate, RISK_POLICY); the 47-rule registry; `methodology_v12.py`; `research/` extraction trail (restored this session); `docs/CANDLES_VOLUME_RULES.md`; `runtime/` V5.1–V5.3 engine and its regression tests.
- **REPAIR** — the `research/` ↔ `runtime/` split (reconcile into one coherent tree); broken `CANDLES_VOLUME_RULES.md` reference (fixed by restore); evidence validator (existence → entailment).
- **REPLACE** — fixed rule-relevance map → evidence-grounded retrieval; obstruction "nearest-first" → validated clearance semantics; first-candidate selection → autonomous scanning.
- **EXTEND** — visual chart perception (none today), paper execution (none today — `paper_orders` always 0), examination registry + error registry + continuous-improvement loop, independent labels for semantic validation.

---

## 10. What "done" means (deferred to ACCEPTANCE_CRITERIA.md)

See `ACCEPTANCE_CRITERIA.md`. Thresholds are defined **before** any final holdout evaluation. Current measurable state: 0 independently validated examinations; 0 paper trades; semantic accuracy `null`.

## 2026-12-02 — Obsidian continuity integrated (PR #9)
- Merged PR #9 (documentation-only): `AGENTS.md`, `TRADINGLAB_HOME.md` (central dashboard),
  `docs/OBSIDIAN_WORKFLOW.md`, session template, `.gitignore` (excludes `.obsidian/`, `.trash/`,
  `.tradinglab_secrets.env`). 221 tests pass. Obsidian = navigation over the SAME repo, not a copy.
- `scripts/sync_obsidian.sh`: safe pull-only GitHub sync for `~/TradingLab-Obsidian` (fast-forward only).
- Note: the local vault is a worktree of the stale Claude clone; sync script requires a clean switch
  to `deepseek/baseline`.

## Terminal feature branch (2026-12-02, ChatGPT)
IMPLEMENTED initial local multi-instrument replay shell in `terminal/`; 20-symbol target catalog, private hashed manifest, closed-bar API, chart UI, intent journal and halt. No real dataset loaded in this session; tests authored but execution UNVERIFIED. No broker, live feed, paper fills or independent competence claim. See [[docs/TERMINAL_ARCHITECTURE]]. This feature branch does not change the frozen baseline.

## 2026-12-02 — autonomous intelligence loop complete (Workstreams B/C/D)
- Terminal (PR #10) merged: paper-only replay shell, 3/3 tests, SHA256 journal.
- Autonomous multi-timeframe investigation: agent drives the loop (selects instrument/timeframe +
  hypothesis), gathers 5m/15m/60m evidence, and concludes correctly (abstain when no completed zone+pattern).
- Interpretation = 93.3% with deterministic facts (deepseek-v4-pro); perception/reconstruction proven
  on synthetic fixtures; corpus = majority-Saudi ~2025 (25% classifiable, 75% perception floor).
- Remaining: Saudi deep-history data (A), independent teacher-derived labels, PaddleOCR (disk now ~2.3GiB).

## 2026-12-03 — practical demonstration + SAR 1,000 simulation (Claude, branch claude/project-thread-bvavvt)
- IMPLEMENTED + TESTED: `practice/` engine, replay CLI, simulator; 8 tests incl. a no-look-ahead check on private SIP data; runtime suite 250 pass / 4 skip.
- Data: private Alpaca SIP, 22 US large caps, 5m/15m/daily, 2025-12-08 → 2026-12-02 (`~/TradingLab_Data/alpaca_sip`).
- MEASURED (not independently validated): no statistically demonstrable edge (all mean-R CIs straddle 0; not separable from matched random entries). v2 fixes beat v1 out of sample (+0.27R/trade), within noise. Fees make SAR 1,000 non-viable. Details: `docs/practice/VIABILITY_VERDICT.md`.

## 2026-12-03 (round 2): blind analyst sessions + Saudi data review (Claude, branch claude/project-thread-bvavvt)
- IMPLEMENTED: blind replay mode (record-before-advance enforced in code) and `practice/round2.py`. TESTED on 30 sessions.
- MEASURED (descriptive, 5 trades, within one trade of each other): my selective reading +1.34R vs engine v1 −3.50R / v2 −12.96R on the same days. Both engine halts come from one overnight gap trade. See `docs/practice/ROUND2_RESULTS.md`.
- Saudi intraday data: none free; options and costs in `docs/SAUDI_MARKET_DATA.md`. Owner decision needed before any purchase.

## Update 2026-12-03 — pre-trade decision gate
- PTDP v1.0 is enforced in code on branch `claude/ptdp-gate` (draft PR, stacked on PR #12): `runtime/ptdp.py`, `runtime/ptdp_schema.json`, `runtime/ptdp_builder.py`, `runtime/ptdp_protocols.json`, `practice/ptdp_bridge.py`. TESTED on synthetic data only. Live execution remains disabled.

## 2026-12-03 (round 3): method where the teacher says it applies (Claude, branch claude/project-thread-bvavvt)
- IMPLEMENTED + TESTED:
  - engine v3 (close stop, SMA200 15m, after-10:00 signals);
  - `replay --stop-mode close` and the `pass` action;
  - `practice/round3.py` (screen, select, resolve, simulate), `round3_diag.py`, `round3_recall.py`;
  - universe screen and parameterised SIP acquisition. 10 practice tests pass.
- MEASURED (not independently validated):
  - Coded engine on Sep–Nov US speculative stocks is inconclusive with the gate (51 trades).
  - It is indistinguishable from random without the gate (352 trades).
  - My blind sessions: +5.23R over 6 trades (fragile: about +0.3R with a mechanical exit rule).
  - Details: `docs/practice/ROUND3_RESULTS.md`.

## 2026-12-03 (forward paper trading): Claude as the discretionary trader (branch claude/project-thread-bvavvt)
- Frozen method, protocol, harness, scoring and operating requirements in `docs/forward/`,
  `practice/forward*.py`, `scripts/forward_fetch.sh`. Paper only; real-money execution stays disabled.
- Learning-track shakedown on 2026-12-03 after the close; evaluation from the first session after the
  `forward-freeze-v1` tag. Plan hashes in `docs/forward/PLAN_LEDGER.md`.

## 2026-12-03 — workstation operational UI enhancement
- IMPLEMENTED + TESTED on `codex/workstation-ui-ux-enhancement`: authoritative provider/data-mode/model
  disclosure, state-filtered watchlist, persistent UI preferences and simulator-derived risk metrics.
- 11 terminal tests pass; English and Arabic rendering verified with historical IEX data.
- No paid model call, live feed, broker route, frozen-protocol change or independent validation.
- Evidence: `docs/WORKSTATION_UI_UX_AUDIT.md`.

## 2026-12-03 — operational acceptance and cost controls
- IMPLEMENTED + TESTED from baseline `c175cef`: atomic recovery, single-use permit restoration,
  explicit stable prompt-cache prefix, persistent API budget ledger, SIP completeness validation and
  synthetic headless-browser acceptance. Terminal suite: 32 passed; no paid model calls.
- Private audit: 124 SIP instruments, 208,320 bars, 22 common sessions, all digests verified, no gap filling.
- Evidence and honest benchmark gaps: `docs/WORKSTATION_OPERATIONAL_ACCEPTANCE.md`.

## 2026-12-07 — V1 integration, 8-trade audit & AI qualification readiness gate (`tradinglab/v1-integration`)
- **IMPLEMENTED + TESTED (`056907d`, `397a383`, `284e105` + Readiness Gate):**
  - Canonical causal V1 engine in `core/deterministic_engine.py` (RTH `60m`/`daily` broken-high buyer zones, completed Bullish Fakey, `<= 3.0%` stop cap) wired to PTDP (`practice/ptdp_bridge.py`, `scripts/v1_paper_trader.py`).
  - Discrepancy audit of all 8 completed trades and 6 refused fills in `runtime/runs/v1_integration_sar1000/` (`docs/V1_INTEGRATION_AND_AUDIT.md`): 2 wick-only stop exits (`META` #4, `AMD` #8) vs teacher close-below-stop (`g#2137,25823`), 1 conflicting inner seller zone (`AAPL` #7 vs `g#3686`), 2 wide `60m` zones (`META` 4.69%, `AMD` 6.30%), and `5.2253%` drawdown halt clarification (trigger vs loss cap).
  - Hardened `core/ai_decision_provider.py`: removed `touched_by_recent_ltf` leakage, added DeepSeek-specific `parse_deepseek_response()`, `validate_ai_entailment()` reusing `runtime/entail.py` verdicts, `0.5%` price verification, and persistent single-use `BudgetReservationLedger` (`$0.00` authorized by default).
  - Added `core/qualification_scorer.py` with 10 frozen scorecards, raw + gated `3x3` matrices, anti-degenerate-rejector gate, and verified offline ground-truth integrity (`SEMANTIC_TEST_CASES_V08.json` 25/25 valid rules, `b001_reference_labels.json` 20 labels).
  - Staged 30 pre-Period-B cases + measured Arm D token bounds (`3,482..7,492`, mean `6,299.3`, total `188,980` tokens; `$0.09265` combined measured worst-case across 1 preflight + 30 exam + 9 retries) + 51 isolated edge questions (`expert_adjudication_queue.{json,csv}`).
  - Drafted `docs/V1_HISTORICAL_PROTOCOL.md` (`v1-bullish-fakey-paper`) in `runtime/ptdp_protocols.json` pending owner PR approval.
- **UPDATED (2026-12-07 Methodological Reconciliation, `5234eab` -> HEAD):**
  - Consolidated the 6 edge categories in `docs/METHODOLOGICAL_RECONCILIATION_V1.md`, resolving Categories 2 & 6 via primary teacher rules (`CVR L79/L91`, `L174/L200`) and shrinking owner edge escalations from 51 down to **9** specific questions across **5** cases (`expert_adjudication_queue.csv`).
  - Added explicit `pattern_stop_pct` (`mother_high` line denominator) to `V1Observation` while enforcing `<= 3.0%` on entry risk (`stop_pct` = `confirm_close`) so risk controls are never weakened, and documented the 3-layer stop separation (teacher close-below-stop vs engineering touch stop vs `5%` halt trigger).
  - Fixed `build_blinded_ai_payload` buyer/seller zone truncation (`0` missing touched zones across all 15 `POS` cases), eliminated `case_id`/`chart_path` pool leakage via shuffled opaque `TL-EXAM-001..030` IDs (`seed=20261207`), blinded `teacher_adjudication_sheet.csv`, excluded all 6 V1 audit symbols (`AAPL, AMD, GOOGL, META, MSFT, TSLA`), and froze `40` SHA-256 digests (`frozen_input_checksums.json`).
  - Tightened `core/qualification_scorer.py` (`3_entailment_pass_rate = 1.0`) with explicit numerators/denominators, verified official `api-docs.deepseek.com` pricing (`deepseek-flash` Peak `$0.30/$1.20` -> `$0.13853` combined heuristic bound across `1` preflight + `30` exam + `9` retries; 40-call `$0.1596`), and hardened `BudgetReservationLedger` with `fcntl.flock` + atomic temp writes + `phase_request_caps`.
- **BLOCKED:** Owner authorization (`$0.13853` / max `$0.1596` Peak-safe ceiling + `DEEPSEEK_API_KEY`) for live preflight & 30-case exam; OS TCC access to `~/Downloads`; owner review of 9 edge questions & `v1-bullish-fakey-paper` PR.
- **UPDATED (2026-12-07 AI Competency Readiness, `7eed575` -> HEAD):**
  - Applied owner-mandated V1 restrictions in `core/deterministic_engine.py`: `CONFLICTING_SELLER_INSIDE_BUYER_ZONE`, `CONFIRM_CLOSE_BELOW_BUYER_ZONE` (while preserving wick sweeps), `STOP_GT_3.0PCT` (`mother_high`), independent `EXECUTION_STOP_RISK_GT_3.0PCT` (`confirm_close`), and `ABSTAIN` on `UNRESOLVED_EXTREME_ZONE_AMBIGUITY`.
  - Preserved all 5 ambiguous cases & 9 questions in `registries/unresolved_adjudication_registry.json`; frozen 30-case set control counts: `8` `ENTER`, `13` `NO_TRADE`, `9` `ABSTAIN` (`5` missing HTF + `4` extreme-width ambiguity); heuristic Arm D token bounds `3,775..8,022` (`total=206,507 <= 8,500` ceiling, Peak combined bound `$0.14196 <= $0.1596` operational envelope, `$0.20` proposed owner max).
  - Wired `"opposing_evidence"` schema requirement, input-token bound enforcement, `validate_preflight_contract()`, and `run_scored_examination()` preserving primary failed answers separately from retries. All offline tests pass (`core/` 20/20, `$0.00` spend).
- **MEASURED (2026-12-07 `deepseek-flash` Developmental Exam #1, `f22dccf` -> HEAD):**
  - Executed `40/40` authorized calls (`2` preflight + `30` scored exam + `8` retries) via `scripts/run_deepseek_v1_exam.py` (`$0.1404006` conservative Peak ledger / `$0.058077` actual off-peak cache-aware; `284,543` prompt / `45,605` completion tokens).
  - **FAILED `7/10` scorecards (`qualified = false`):** `100%` of exam & retry responses (`38/38`) truncated at `max_tokens = 1,200` (`finish_reason = "length"`) mid-JSON before emitting `"decision"` or `"explanation_ar"`, failing closed to gated `ABSTAIN` (`9_unsupported_enter_surviving_gate = 0`). Logged honestly under `ERR-017` and `D-100` without altering thresholds or exceeding budget.
  - **STRATEGIC ASSESSMENT (`ffd7e6e` -> `a71949c`, `$0.00`):** Authored critical evaluation of Antigravity as trading intelligence (`docs/STRATEGIC_ASSESSMENT_ANTIGRAVITY_AS_TRADER.md`, `D-101`): verified Antigravity 2.0 host tools (`agentapi`, `ConversationService`, `schedule` cron sidecars, `localhost`-only `browserAllowlist.txt`; `agy` CLI, `google-antigravity` SDK, and `playwright` not installed; `PIL` installed), documented Role A contamination on `TL-EXAM-001..030`, rejected monolithic Antigravity trading, and recommended a **Hybrid Architecture** + Stage 1–3 uncontaminated Role B disqualification protocol.
  - **PILOT A01 PREPARED (`a71949c` -> `16c0484`, `$0.00`):** Completed Pilot A01 readiness spec (`docs/PILOT_A01_ANTIGRAVITY_SPEC.md`, `D-102`) for testing Antigravity itself (Role B) in an event-driven architecture.
  - **PILOT A01 IMPLEMENTED & INFRA-VERIFIED (`16c0484` -> `0109c21`, `$0.00` external spend):** Built `core/role_b_isolation.py`, advisory `--discovery-mode` (`terminal/server.py`), blind staging (`scripts/prepare_pilot_a01.py`), and synthetic smoke (`66.628s`).
  - **PILOT A01 TASK 1 GATE VERDICT (`0109c21` -> `edb70cf`, `$0.00`):** HALTED under `Turbo`.
  - **DEFAULT PRESET & `role_b_workspace` AUDIT (`edb70cf` -> `aa60309`, `$0.00`):** Verified Antigravity `hub-2.38.0` docs & re-ran 3 native canaries inside `role_b_workspace` (`2518cb4a-2739-49b2-ab8f-4bbedbb7c026`) under **Default**. Terminal Sandbox blocks `owner_sealed/`, `01_Repository/core/`, `~/.tradinglab_secrets.env`, Role A `transcript.jsonl`, and `127.0.0.1` loopback (`4278af9a`, `a27fc958`), while non-workspace `read_file` pauses at interactive `Ask` (`5ca7b1fb`, and delegated `research` subagent `5dd50793` with `0` bytes read).
  - **HOST-MEDIATED FILE EXCHANGE & PILOT A01 EXECUTION (`aa60309` -> HEAD, `$0.00`):**
    - Implemented `core/role_b_file_exchange.py` (`ReplayFileExchangeHost`), fail-closed `audit_role_b_transcript_security` (`core/pilot_a01.py`), and `scripts/run_pilot_a01.py`; passed Task 3 live synthetic smoke (`ok=true`, `US:EEE` tested, `security_passed=true`, unauthorized & `1s` timeout checks passed).
    - **Part A (`6` blinded cases, `gemini-4-hydrogen-tiered-xhigh`):** **FAILED qualification (`qualified=false`, `D-106`, `ERR-019`)** — `entailment_rate=1.0`, `negative_trap_false_positives=0`, `gated_accuracy=0.3333` (`2/6`), `abstain_recall=0.0` (`0/2`), `valid_opportunity_recall=0.0` (`0/2`), `mean_latency=235.427s`, `6/6` `security_passed=true`. Role B output `NO_TRADE` on `6/6` cases, rejecting `A01-CASE-05` (`AMZN`) and spotting `PAT-FAKEY-1` above `BZ-1.hi` (`698.01 > 690.0`) on `A01-CASE-06` (`SITM`).
    - **Part B (`3` causal sessions):** `0` false positives on empty controls (`session_2` `12` bars / `360s` timeout; `session_3` `72/72` bars / `5` wakeups) and `0` trades on `session_1` (`72/72` bars, `6` wakeups capped `13:15 ET`, `2` control setups). `0` security violations across all turns.
    - Regression tests verified after final edits: `core` `28` (`1` Seatbelt skip), `practice` `40/40`, `remediation` `5/5`, `runtime` `295` (`4` missing-data skips), `terminal` `51/54` sandboxed / `54/54` unsandboxed.
  - **PILOT A02 REVISED DIRECTIVE EXECUTED (`2026-12-08`, `$0.00` external API spend, `D-108`, `ERR-021`):**
    - Repaired `core/deterministic_engine.py` (`pat["sequence_bars"]` + `min_bar_start_ms=broken_at` zone-touch chronology), `core/pilot_a01.py` (`export_terminal_slice` non-fabricated contiguous segments with explicit `discontinuities`, timeout token capture + `RoleBController` ceilings), created `docs/COMPACT_V1_KNOWLEDGE.md`, and extended `core/role_b_file_exchange.py` (`pre_stage_candidates`, `relevant_rules_digest`, `working_memory`, `request_schema`), verified on synthetic dev calibration (`DEV-CALIB-ENTER` -> `ENTER`, `DEV-CALIB-ABSTAIN` -> `ABSTAIN`).
    - **Part A (`6` fresh unseen cases, `60` symbols & `4` disputed patterns excluded, `0` timeouts, `6/6` security PASS):** Raw accuracy jumped **`0.3333 -> 6/6 (100.0%)`** at `974,206` in+cache (`453,000` in + `521,206` cache; `-77.1%`) & `104.134s` mean latency (`-55.8%`), yet **FAILED qualification (`qualified=false`, `entailment_rate=0.0`, `gated_accuracy=0.6667`, `valid_recall=0.0`)** due to nested 11-key JSON schema type/key mismatches after compacting the prompt.
    - **Part B (`2` fresh sessions, `0` false proposals, `0` security violations):** `session_1` (`2026-09-23`, `1` control at `15:30 ET`) covered `24` bars / `4` of `5` wakeups (`57.14%` hourly coverage, `3,038,744` in+cache, `investigated=0` / `uninvestigated=1`) before `240s` timeout on stale response files (`wk 4 R2`); after purging stale files, `session_2` (`2026-08-05`, `0`-setup control) completed `6/6` wakeups (`36` bars, `71.43%` hourly coverage, `0` timeouts) before halting at `wk 6` (`13:00 ET`) after overshooting the `3,600,000` post-consumption stopping threshold (`4,025,960`). No A03 started.
  - **A02 FINAL VERDICT & TARGETED REMEDIATION (`2026-12-08`, `$0.00`, `D-109`, `ERR-022`):** Frozen official A02 remains **`FAILED` (`qualified: false`)**; `6M–8M` expansion rejected. Completed full instruction-compliance audit (`docs/A02_FINAL_VERDICT_REMEDIATION_REPORT.md` — documenting `agentapi` lack of pre-turn token/tool caps & non-hard post-consumption stops), lossless offline schema diagnostic (`--diagnostic-normalized-a02`: `5/6` pass, `A02-CASE-02` retains fail on prose rules, `diagnostic_qualified=false`), case-by-case 6-submission reasoning audit, compact 1-round evidence packet interface (`core/role_b_file_exchange.py`: `build_compact_evidence_packet` + `purge_step_artifacts` + `validate_compact_packet_safety`, `10,050` bytes / `~2,512` est. dev tokens), and consolidated Arabic owner-adjudication pack (`docs/OWNER_ADJUDICATION_ARABIC.md`). Post-edit tests verified: `core` `33` (`32` ok, `1` Seatbelt skip), `practice` `40/40`, `remediation` `5/5`, `runtime` `295` (`4` skips), `terminal` `54/54` unsandboxed.
  - **REMAINING OWNER ITEMS:** Adjudicate the `5` unresolved methodological questions in `docs/OWNER_ADJUDICATION_ARABIC.md` (`Holdout evaluations` still `0`); review `docs/A02_FINAL_VERDICT_REMEDIATION_REPORT.md` recommendation (against continuous multi-round intraday Antigravity loops in favor of enforceable stateless HTTP loops / bounded single-turn supervisory packets); configure global IDE `Deny` paths & review draft `v1-bullish-fakey-paper` PR.

- **ALT-MODEL FEASIBILITY GATE (`2026-12-08`, `$0.00`, `D-110`, `ERR-023`):** Claude Sonnet 5.5 Medium in Antigravity, 3 dev-only invocations: decisions 3/3 correct and efficient, entailment 2/3 → **gate FAILED**; stopped, no further experiments. No cancel API / enforceable caps / observable quota. Recommendation: Antigravity = engineering agent + specialist supervisor, not primary trader. Report: `docs/ALT_MODEL_FEASIBILITY_GATE_REPORT.md`. Core tests: 33 run, 32 ok, 1 skipped.

## 2026-12-08 — ERR-023 (`D-111`)
- IMPLEMENTED + TESTED: opt-in `v2_polarity` contract and durable late-request fence. NOT MODEL-VALIDATED; fence not called by any runner; legacy contract remains the default.
- FAILED (unchanged): alt-model gate 2/3. Not ready for autonomous historical investigation. Details: `docs/ERR023_INVESTIGATION_REPORT.md`.

## 2026-12-08 — ERR-023 closed, operational integration (`D-112`)
- Owner accepted ERR-023. FAILED verdicts unchanged.
- IMPLEMENTED + TESTED: new decisions go through `DecisionTurnGuard` with `require_contract_v2=True` (deadline, fence on timeout/interrupt/failure, restart fencing, duplicate refusal, snapshot hash). The file exchange fences unterminated turns on restart and keeps a host-side request ledger. Fencing does not cancel inference or cap tokens.
- PREPARED, NOT EXECUTED: 4-case dev validation (`docs/DEV_VALIDATION_V2_PROCEDURE.md`). Needs owner authorization for inference.
- Tests: `core` 88 (1 skip), `practice` 40, `research/remediation` 5, `runtime` 295 (4 skips), `terminal` 54 (outside the sandbox).

## 2026-12-08 — Claude Code harness and dev v2 run (`D-113`, `D-114`)
- IMPLEMENTED + TESTED: `core/claude_code_controller.py` (subscription-only, Read/Write only, deny roots, served-model check, deadline kill). Probe PASSED.
- FAILED: dev validation v2 stopped at DV2-1 (NO_TRADE vs expected ENTER; output tokens over limit). `ERR-024` open. Not ready for autonomous historical investigation.
- `D-115` (offline): ERR-024 investigated: model error under owner Decision 1, plus host-label fragility, cross-layer trend inconsistency and an unchecked PRESENT path in the validator. Fixes not implemented. `docs/ERR024_INVESTIGATION_REPORT.md`.
- `D-116` (offline): structural trend fact and symmetric trend entailment implemented and tested (`core` 127 OK, 1 skip). Frozen DV2-1 replay: trend gate contradicts, stays NO_TRADE. Under D-116 the DV2 fixtures lack enough confirmed daily swings for ENTER. NOT MODEL-VALIDATED.
- `D-117` (offline): ERR-024 CLOSED (implemented, regression-tested, not model-validated). Mixed structure blocks ENTER. Real-data development audit, sealed evaluation selection and research runner `core/historical_investigation.py` IMPLEMENTED + TESTED with a scripted controller; no model call, no real-CLI run of the runner. Tests: `core` 136 (1 skip), `practice` 40, `research/remediation` 5, `runtime` 295 (4 skips), `terminal` 54 (outside the sandbox). Blockers: `docs/HISTORICAL_INVESTIGATION_PROCEDURE.md` §7.

- `D-118` (2026-12-08): development run 01 used 5 of 9 authorized calls and stopped early on a runner defect (`ERR-025`, fixed and TESTED offline). Trend sensitivity done; V1 unchanged. Teacher misattribution corrected (`ERR-026`). Independent labels for 16 anonymized cases NOT YET obtained. No model competence is established.

- `D-119` (2026-12-08): development run 01 closed at 8 of 9 calls. SMR: NO_TRADE, a completed 15m fakey missed (`ERR-027`); revisiting untested; independent labels still missing. V1 unchanged. No inference authorized.

- `D-120` (2026-12-08): development report accepted; TL-EXAM-009's Mod question withdrawn, case still not certified; no inference authorized. Waiting on independent methodological review.

- `D-121` (2026-12-08): leak-free review copy (11 cases) on the owner's Desktop; TL-EXAM-008/009 uncertified. Waiting on independent methodological review.

- `D-122` (2026-12-08): independent review reconciled (`docs/INDEPENDENT_REVIEW_RECONCILIATION_2026-12-08.md`). V1 unchanged. Blocker: no certified positive reference.
- `D-123` (2026-12-08): hybrid perception foundation IMPLEMENTED and TESTED offline (`core` 152 OK, 1 skip). V1 unchanged. Blockers: no certified positive reference; validator rejects non-engine zones; no model has used the observations.
- `D-124` (2026-12-08): 23-case set frozen and not run; zone verifier and diagnostics IMPLEMENTED and TESTED offline. Blockers: expert answers and labels; keep or drop 3 marked candidates; no candidate passes the V1 trend requirement.
- `D-125` (2026-12-08): ChatGPT answers recorded as provisional AI interpretations; `V2-HYPOTHESIS-01` SPECIFIED only. V1 unchanged. BLOCKED on owner approval before any experiment code or run. Expert questions remain open.
- `D-126` (2026-12-08): V2-HYPOTHESIS-01 IMPLEMENTED and TESTED offline (core 190 tests, 1 skipped; practice 10). Run on 99 development stocks; NOT independently validated; nothing promoted; V1 unchanged. Supersedes the `D-125` BLOCKED line.
- `D-127` (2026-12-08): V2-01 robustness audit TESTED, NOT independently validated. Stress-cost defect corrected separately (`ERR-033`). No configuration promoted; V1 unchanged. Stopped for the owner.

- `D-128` (2026-12-08): earnings exit rule IMPLEMENTED and TESTED, applied offline; V2-HYPOTHESIS-01 research CLOSED. Most earnings dates rest on one public calendar (UNVERIFIED individually); one stock has no date. Not independently validated. V1 unchanged.

- `D-129` (2026-12-08): V2-HYPOTHESIS-01 formally CLOSED by the owner. Methodology coverage audit written (document and code reading only, NOT validated). Frozen 23-case set unchanged, 3 cases flagged for sensitivity reporting (`ERR-035`). V1 unchanged. Stopped for the owner.

- `D-130` (2026-12-08): volume and zone-location research SPECIFIED only. No experiment, download, query or model call. BLOCKED on owner approval. V1 and V2-01 frozen.

- `D-131` (2026-12-08): Alpaca consolidated history VERIFIED reachable on the free tier (minimal probes only). Downloader IMPLEMENTED and TESTED offline. Bulk acquisition BLOCKED on free disk space; survivorship UNRESOLVED. No experiment run.

- `D-132`/`D-133` (2026-12-09): 2020-2023 consolidated data acquired and VERIFIED (integrity, hashes, partitions); survivorship limits disclosed. Volume study specification FROZEN; implementation TESTED on synthetic data only. No hypothesis executed. BLOCKED on owner authorization for the counts step.

- `D-134` (2026-12-09): outcome-blind 2021 enumeration and matching feasibility DONE (counts only). H1-H3 NOT adequately sized under frozen thresholds (match rates 40-55% vs 70%). Corporate-action and universe integrity checks passed with disclosed limits. No outcome computed; 2022/2023 untouched. BLOCKED on owner decisions.

- `D-135` (2026-12-09): statistical amendment A1 and outcome-blind overlap diagnostics on 2021 DONE (no outcome computed). H1 adequate under proposed rule (restricted overlap estimand); H2, H3 not ready. Inference validated on synthetic data. BLOCKED on owner decisions (outcome authorization for H1, planning spread, more data for H2/H3, zone review).

- `D-136` (2026-12-09): H1 outcome study executed once on 2021 (no other partition). Primary comparison C: +0.018 ATR (+11 bp), 95% interval -0.002 to +0.038, Holm-adjusted p 0.215; verdict NO MEANINGFUL DIFFERENCE DETECTED; robustness check FAILED; high-only +0.039 (inconclusive), mixed 0.000. H2 and H3 suspended. IMPLEMENTED/executed, not independently validated. `docs/VOLUME_H1_OUTCOME_RESULTS_2021_2026-12-09.md`.

## TL-ISSUE-001 (2026-12-09)
Knowledge library wired opt-in into the V1 prompt path and the runtime agent on branch `tl-issue-001/knowledge-wiring`; default behavior unchanged. IMPLEMENTED and own-TESTED; not independently validated; not closed. See `docs/KNOWLEDGE_WIRING_TL_ISSUE_001_2026-12-09.md`. Note: the lesson 1-5 transcripts are located (private copy in the knowledge directory), contradicting the older "not located" claim.

## TL-ISSUE-002 market perception (2026-12-09, branch `tl-issue-002/perception-wiring`, local)
- IMPLEMENTED and TESTED: `observations.v1`, the D-116 structure and 17 on-demand market ops reach the model prompt (opt-in `perception=True`), the request loop and the live agent (default-on, `--frozen` off). Gate `scripts/perception_acceptance.py`: 8 of 8 pass on 12 development symbols. Report `docs/PERCEPTION_WIRING_TL_ISSUE_002_2026-12-09.md`; matrix `registries/perception_coverage_matrix.json`.
- NOT CLOSED: the frozen 9,000-token bound cannot carry the observations (about 24,000 needed, 28,000 with knowledge); live-model use UNVERIFIED; DeepSeek verification pending. Frozen V1 files byte-identical to `a8662c3`.

## TL-ISSUE-002 final remediation (2026-12-09)
IMPLEMENTED and TESTED offline: perception default on, shapes, swings, volume measurements, real 5m, path guard, gate T1-T10 ALL PASS, 20-case stratified pilot design (dry-run only). UNVERIFIED: model use of perception. BLOCKED: DeepSeek final verification (brief ready), owner authorization for any paid run, owner confirmation of the 31,000 bound (28,000 applies). See D-146 and registries/perception_capability_register.json. Not closed.

## TL-ISSUE-003 (2026-12-10, branch tl-issue-003/role-aware-contract, base 32bf1d0)
IMPLEMENTED and TESTED offline: role-aware contract, registry (47 ids), gate, zone stages, knowledge provenance, uncertainty semantics. Core 385 tests and runtime suite pass; TL-ISSUE-001/002 gates pass. UNVERIFIED: live-model behaviour; INDEPENDENTLY VALIDATED: no (awaits DeepSeek). Deliverables in `artifacts/tl_issue_003/`.

## ATIE-001 (2026-12-10, branch atie-001/autonomous-examination, local only)
IMPLEMENTED and TESTED offline: integrated autonomous examination loop (`atie/`), 22 readiness tests, `core` 385 and runtime/practice suites unchanged and passing. UNVERIFIED: any real model behaviour. BLOCKED: no unseen data (DEVELOPMENT_SMOKE_TEST only), PTDP protocol `atie-001` unregistered, 31,000 bound for ATIE unconfirmed, free disk 3.7 GB under the 5 GB floor, no live authorization. TL-ISSUE-003: engineering succeeded, live acceptance FAILED (D-149).

## ATIE-001 live smoke test (2026-12-10)
TESTED live (development smoke test): 30/30 ticks, 0 human interventions, USD 0.2079 spent, no trades. UNVERIFIED: entry path with a real model, position management, citation semantics, all perception and methodology judgments (independent review pending). `atie-001` protocol registered locally, PR review pending.

## TL-KA-001 (2026-12-12)
TESTED offline: source inventory from disk, 12,964-unit traceability register, text of all 11,575 lesson, Telegram and X units equals the raw files, verbatim-first knowledge search for the ATIE tool path. UNVERIFIED: that retrieved passages support the rules, any understanding or application. BLOCKED: independent test authoring, lessons beyond 5, voice transcription, status of the `RAY` lesson analyses (owner asked).

## ATIE-002A readiness (2026-12-12, branch atie-002/integrated)
TESTED offline with scripted fixtures: 2.0R OWNER_ECONOMIC_POLICY gate, event monitor with wakes and limits, area_history chronology, calendar correction along the whole data path, verbatim-first knowledge in the actual model request. UNVERIFIED: real-model behaviour, semantic relevance, profitability. No live run, USD 0.00. See docs/atie/ATIE_002A_READINESS.md.

## ATIE-002A event-delivery correction (2026-12-12)
IMPLEMENTED and TESTED offline (synthetic): priority-aware delivery, lifecycle states, exact loss reasons, retrievable log and history, held-symbol promotion, target-evidence verification. High-priority accounting 330 of 330 (322 delivered, 8 invalidated before any delivery opportunity, each with its reason). UNVERIFIED: real-market delivery, model use of events. See docs/atie/ATIE_002A_EVENT_DELIVERY_CORRECTION.md and docs/atie/ATIE_002A_EXECUTION_AUTHORIZATION_REQUEST.md.

## ATIE-002A preflight (2026-12-12)
TESTED offline: dress rehearsal through the live entry point on the real 5-session window with an injected fake client (USD 0.00), production configuration, real budget ledger. READY FOR OWNER AUTHORIZATION; not authorized, not run. See docs/atie/ATIE_002A_PREFLIGHT.md.

## ATIE-002A-LIVE-001 (2026-12-12)
EXECUTED once (INDEPENDENTLY VALIDATED: no). 27 ticks, 99 calls, USD 0.358 of 3.00, no entries, no trades. Evidence summary: docs/atie/ATIE_002A_LIVE_001_EVIDENCE_SUMMARY.md. UNVERIFIED: whether the standing-aside decisions were correct; relevance of delivered knowledge.

## TL-INT-48 preparation (2026-12-12)
IMPLEMENTED and TESTED offline: contextual correction; wire-contract adapter (kit verify.py passes; golden bytes reproduced). UNVERIFIED: real model behaviour, the examiner's real driver and market service. BLOCKED on owner/examiner: view membership, expansion ids, model confirmation, authorization. See docs/atie/TL_INT_48_READINESS_REPORT.md.


## Production intelligence correction (2026-12-12)
IMPLEMENTED and TESTED offline (276 atie tests pass, 18 new): coverage follow-up, entry repair round, raw reply preservation, tool-request journaling, decision-basis measurement. UNVERIFIED: any effect on a real model. BLOCKED: unseen-market replay (no unseen data on disk, no owner authorization). Report: docs/atie/PRODUCTION_INTELLIGENCE_CORRECTION.md; evidence: artifacts/production_intelligence/.

## ATIE-002A-LIVE-002 (2026-12-13)
EXECUTED once, HALTED EARLY (FAILED as a full replay). Window 2026-12-04..11 now EXPOSED. Three production defects UNFIXED (see docs/atie/ATIE_002A_LIVE_002_DIAGNOSTIC.md). The authorization id is consumed.

## ATIE-002A-LIVE-002 targeted correction (2026-12-13)
IMPLEMENTED and TESTED offline: the three production defects from the halted run. UNVERIFIED with a real model. A new replay needs a new unseen window, id and owner authorization.

## Context efficiency correction (2026-12-13)
IMPLEMENTED and TESTED offline; UNVERIFIED with a real model. Opportunity inventory for 12-04..11: no mechanically qualified case; NOT independently validated.

## TL-MAC-001 methodology authority correction (2026-12-13)
IMPLEMENTED and TESTED offline (342 atie tests pass). UNVERIFIED with a real model; the reading of teacher units is not independently validated. ATIE production accepts any supported zone and pattern; see docs/atie/METHODOLOGY_AUTHORITY_CORRECTION.md. BLOCKED on owner review before ATIE-003.

## TL-MAC-001 final production readiness (2026-12-13)
IMPLEMENTED and TESTED offline (350 atie, 299 runtime with 4 skipped, 393 core tests pass). Production transaction demonstrated with a SCRIPTED agent on exposed data: not model intelligence. BLOCKED before ATIE-003: an independent reviewer must fill the review packet, and the owner must authorize the run. See docs/atie/TL_MAC_001_FINAL_READINESS.md.

## Track A (2026-12-13)
CLOSED by the owner (D-188): no tested entry rule made reliable money after costs. See docs/TRACK_A_CLOSURE_REPORT.md. Paid runs, training, fetching and 2022/2023 access are off.

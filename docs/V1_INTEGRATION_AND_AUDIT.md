# V1 Integration, Historical Audit & AI Qualification Readiness Gate

> **Branch:** `tradinglab/v1-integration` (`056907d`, `397a383`, `284e105` + Readiness Gate updates)  
> **Spending Status:** `$0.00` authorized (`allow_network=False`, `max_budget_usd=0.0`, `LIVE_EXECUTION_ENABLED=False`).

---

## 1. Canonical V1 System Overview

- **Canonical deterministic engine:** `core/deterministic_engine.py` (`evaluate_v1_setup`, causal closed-bar replay, strictly contiguous same-session RTH `09:30-16:00 ET`, HTF `60m` / `daily` broken-high buyer zones, completed Bullish Fakey, `<= 3.0%` stop cap).
- **PTDP & paper execution:** `practice/ptdp_bridge.py` + `scripts/v1_paper_trader.py` + `practice/paper.py` + `runtime/ptdp.py`.
- **AI DecisionProvider:** `core/ai_decision_provider.py` (`AIDecisionProvider`, `build_blinded_ai_payload`, `parse_deepseek_response`, `validate_ai_entailment`, `BudgetReservationLedger`).
- **Qualification scorer:** `core/qualification_scorer.py` (`score_qualification_run`, `FROZEN_QUALIFICATION_THRESHOLDS`, `build_confusion_matrix_3x3`, `evaluate_offline_semantic_suite`).

---

## 2. Offline 8-Trade Session Audit (`runtime/runs/v1_integration_sar1000/`)

Session config: SAR 1,000 (`$266.67` at `3.75`), 1% equity risk, `0.15%` commission + `0.05%` slippage per leg (`0.40%` round-trip), `valid_minutes=30`, `stop_mechanism='touch'`, `5%` drawdown halt.

| # | Symbol | Permit | Signal UTC | BZ (TF, range, width%) | Stop % | Exit Reason | Net PnL USD | Classification Summary |
|---:|---|---|---|---|---:|---|---|---|
| 1 | `TSLA` | `543a5acded7f` | `06-08T16:30Z` | `daily [389.0, 402.12] (3.26%)` | `1.363%` | `target` (`415.72`) | `+$3.5167` | Unresolved judgment (mother above BZ, overnight hold) |
| 2 | `AAPL` | `7e74e2a0d96a` | `06-09T19:00Z` | `daily [290.0, 294.76] (1.61%)` | `0.683%` | `stop` (`C=289.20 < 289.34`) | `-$2.6208` | Normal trading risk |
| 3 | `MSFT` | `8057cc074177` | `06-11T17:45Z` | `daily [381.68, 387.21] (1.43%)` | `1.410%` | `stop` (`C=382.50 < 384.0`) | `-$2.5917` | Unresolved judgment (79d-old BZ, overnight hold) |
| 4 | `META` | `3f3e0ad550fe` | `07-02T18:15Z` | `60m [582.91, 611.60] (4.69%)` | `0.463%` | `stop` (wick `L=580.42, C=584.81`) | `-$2.2795` | Teacher concern (wide BZ; wick stop vs close stop) + Economic (`0.61:1` net R:R) |
| 5 | `GOOGL` | `4506eb7d8733` | `07-21T19:15Z` | `daily [341.93, 353.476] (3.27%)` | `0.409%` | `stop` (`C=347.11 < 348.28`) | `-$2.1185` | Unresolved (`$0.01` marginal close) + Economic (`0.53:1` net R:R) |
| 6 | `MSFT` | `3c9bc51e04bc` | `07-22T19:15Z` | `daily [388.22, 395.57] (1.86%)` | `0.713%` | `stop` (`C=384.215 < 386.96`) | `-$2.5160` | Unresolved (dip below `zone.lo`, overnight hold) + Normal risk |
| 7 | `AAPL` | `add3fdaf6fc3` | `07-23T19:00Z` | `60m [317.32, 325.68] (2.57%)` | `0.296%` | `target` (`322.48`) | `+$0.5166` | Teacher violation (inner SZ `[324.44, 324.70]` inside BZ) + Economic (`0.28:1` net R:R) |
| 8 | `AMD` | `ddcd26e64fa3` | `08-06T17:00Z` | `60m [483.1601, 515.62] (6.30%)` | `2.074%` | `stop` (wick `L=481.00, C=493.31`) | `-$2.5082` | Teacher concern (6.30% wide BZ; wick stop vs close stop) + DD overshoot |

Annotated 15m charts for all 8 trades are stored locally (gitignored) under `runtime/runs/v1_integration_sar1000/charts/`.

### Six-Category Classification of Audit Findings

1. **Teacher-confirmed methodological violation / concern:**
   - **Conflicting inner seller zone inside buyer zone:** Trade #7 (`AAPL`) entered inside `60m` BZ `[317.32, 325.68]` while unbroken `60m` `prior_high` `[324.44, 324.70]` sat directly inside `[bz.lo, bz.hi]` (`docs/CANDLES_VOLUME_RULES.md#L596`, `g#3686`).
   - **Stop exit trigger on intrabar wick vs close-below-stop:** Trades #4 (`META`, exit bar `18:45Z` `L=580.42`, `C=584.81 > 583.76`) and #8 (`AMD`, exit bar `18:15Z` `L=481.00`, `C=493.31 > 485.548`) stopped out on wicks even though both candles closed back above the Fakey stop (`docs/CANDLES_VOLUME_RULES.md#L451, #L581`, `g#2137,25823`).
   - **Wide zones:** Trades #4 (`4.69%`) and #8 (`6.30%`) triggered inside very wide `60m` zones (`docs/CANDLES_VOLUME_RULES.md#L253`, "don't draw it wide").
2. **Owner-approved V1 rule violation:**
   - **None** across the 8 completed trades (all passed `<= 3.0%` stop cap, RTH contiguous Bullish Fakey, broken-high buyer zone). Note `core/deterministic_engine.py` uses `(confirm_close - stop) / confirm_close`, which is slightly more conservative than the teacher's `mother_high` denominator (`docs/CANDLES_VOLUME_RULES.md#L198, #L372`, `msg 44`).
3. **Engineering policy choice (not teacher rules):**
   - `2R` fixed target & `>= 2R` clearance to nearest seller zone above; `valid_minutes=30` order expiry (cleanly refused 4 overnight gap orders out of 6 refused fills); conservative intrabar `touch` stop execution.
4. **Economic weakness:**
   - `0.40%` round-trip friction compresses net reward-to-risk on `< 0.5%` stops (`Trade #7`: `0.28:1`, `Trade #5`: `0.53:1`, `Trade #4`: `0.61:1`).
5. **Unresolved contextual judgment:**
   - Pattern bounds extending beyond `[bz.lo, bz.hi]` (`#1 TSLA`, `#6 MSFT`), 79-day-old zone without fresh HTF touch (`#3 MSFT`), marginal `$0.01` confirm close (`#5 GOOGL`), and holding intraday 15m entries overnight (`#1, #3, #6, #7`). Isolated into `expert_adjudication_queue.{json,csv}` for owner review on the 30-case qualification pool.
6. **Normal trading risk & 5.2253% Drawdown Halt:**
   - Equity began at `$266.67`, peaked at `$270.1867`, stood at `$258.5768` (`4.30%` DD `< 5.0%`) before Trade #8 (`AMD`), and lost `-$2.5082` to close at `$256.0686` (`5.2253%` DD -> `halted=True`). The `5%` rule is a **new-entry halt trigger**, not a guaranteed hard realized loss cap.

---

## 3. AI Hardening, Ground Truth & Pre-Inference Authorization

- **Leakage & Measurement Removal:** Removed `touched_by_recent_ltf` from `build_blinded_ai_payload`; exposed raw `recent_ltf_range` plus both `stop_distance_from_confirm_close_pct` and `stop_distance_from_mother_high_pct`.
- **DeepSeek Parser Separation:** Implemented `parse_deepseek_response()` in `core/ai_decision_provider.py` for OpenAI-compatible Chat Completions JSON (`finish_reason` truncation block, duplicate-key & `NaN`/`Inf` rejection, Inkling token rejection), explicitly separated from `learning/g1_recovery.py`.
- **Deterministic Entailment Gate:** Implemented `validate_ai_entailment()` reusing `runtime/entail.py` verdict vocabulary (`ok`, `overclaim`, `contradicts`, `unverifiable`) checking cited zone overlap, pattern presence, `0.5%` price tolerance on `entry`/`stop`, mandatory rule completeness, contradiction consistency, and HTF bar sufficiency, preserving raw responses separately from gated outcomes.
- **Accessible Independent Ground Truth:** Verified `docs/CANDLES_VOLUME_RULES.md`, `research/SEMANTIC_TEST_CASES_V08.json` (25 cases, 100% valid rule IDs), `registries/b001_reference_labels.json` (20 labels), and `b002_examiner_labels.json` (20 examiner-derived labels). Raw Telegram/X/Downloads archives (`04_Methodology`) remain OS TCC-blocked (`Operation not permitted`).
- **Focused Expert Edge Queue:** Extracted **51** specific contextual edge questions (`wide_zone_gt3pct: 17`, `sideways_or_mixed_htf: 13`, `inner_seller_overlap: 7`, `stale_zone_gt30d: 6`, `wick_below_zone_lo: 4`, `marginal_confirm_lt01pct: 4`) with charts and line-numbered citations in `expert_adjudication_queue.{json,csv}`.
- **Frozen 10-Scorecard Evaluation (`core/qualification_scorer.py`):** Pre-inference frozen thresholds (`FROZEN_QUALIFICATION_THRESHOLDS`), full raw + gated `3x3` confusion matrices, and an explicit anti-degenerate-rejector check ensuring all-`NO_TRADE` fails qualification.
- **Measured DeepSeek Token & Budget Spec (`$0.00` current budget):**
  - Across all 30 Arm D prompts: `min=3,482`, `median=6,761`, `mean=6,299.3`, `max=7,492`, `total=188,980` tokens (`fits_max_input_tokens_per_request=True` under updated `8,000` input ceiling, `1,200` output cap).
  - Separated budget (`deepseek-chat` pricing `$0.28/1M` input, `$0.42/1M` output): `1` preflight (`$0.001204`) + `30` scored exam (`$0.068034`) + `9` retries (`$0.023416`) = **`$0.09265` combined measured worst-case** (hard 40-call ceiling `$0.1098`), guarded by persistent `BudgetReservationLedger` with single-use `authorization_id` replay blocking and `no_automatic_paid_fallback=True`.

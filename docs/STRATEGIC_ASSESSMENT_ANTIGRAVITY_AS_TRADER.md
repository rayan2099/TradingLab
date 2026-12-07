---
tags: [tradinglab, strategy, governance, architecture, self-assessment]
date: 2026-12-07
status: STRATEGIC ASSESSMENT — NO IMPLEMENTATION OR TRADING AUTHORIZED
---

# Strategic Capability Assessment: Antigravity as Trading Intelligence

> **Governance Status:** Assessment only. Zero implementation, paid inference, model training, protocol activation, or trading initiated. Existing TradingLab architecture (`tradinglab/v1-integration`, commit `ffd7e6e`) preserved unchanged.  
> **Mandate Principle:** Model and agent selection must serve the ultimate mission—autonomous, faithful application of Ahmed Abu Abdullah's methodology with verified post-cost profitability. Neither Antigravity nor DeepSeek is indispensable.

---

## Executive Verdict

- **Can Antigravity immediately replace external models as TradingLab's sole autonomous trader?** **No.**
- **Can Antigravity conditionally serve as a strictly isolated Role B trading-intelligence component inside a Hybrid Architecture?** **Conditional Yes — strictly *after* passing an uncontaminated blind examination** separated physically from Role A (Systems Engineering) and backed by a deterministic screening/risk spine.
- **Strongest Finding:** DeepSeek-Flash's `0/30` failure on Developmental Exam #1 ([`ERR-017`](../ERROR_REGISTRY.md#L112-L116)) was a **token-budget truncation defect (`max_tokens=1,200` `finish_reason='length'`)**, not yet proof that stateless reasoning APIs are inferior to hosting the entire trading loop inside Antigravity. Meanwhile, Antigravity itself has **0 blind trading exams**, **0 scored visual chart benchmarks**, **host/latency/reproducibility constraints**, and **Role A contamination** on existing V1/exam cases.

---

## 1. Candidacy Justification (Demonstrated vs. Theoretical vs. Absent Capabilities)

| Dimension | Demonstrated in TradingLab / Observed Runtime | Platform-Available (Untested on Live Trading) | Absent / Currently Blocked |
|---|---|---|---|
| **Contextual reasoning** | Consolidated `51` contextual questions into `6` source-resolved vs unresolved categories ([METHODOLOGICAL_RECONCILIATION_V1.md](METHODOLOGICAL_RECONCILIATION_V1.md)); audited `8` V1 trades & `6` refused fills ([V1_INTEGRATION_AND_AUDIT.md](V1_INTEGRATION_AND_AUDIT.md)). | Uncontaminated real-time contextual triage across novel live tickers. | Independent unseen holdout score (`Holdout evaluations = 0`, `Independently labelled = 0`). |
| **Visual chart interpretation** | Verified local chart rendering works (`Pillow` `PIL: True` in `.venv`, `practice`/`core` PNG generators). | Multimodal image inspection via `read_file` on local PNG charts. | Empirical accuracy on `B001/B002/B003` or `TL-EXAM`. Prior blind vision (`v04_adjudication.json`) showed `75%` TF & `45%` symbol disagreement (`MODEL_BENCHMARKS.md`). |
| **Numerical market-data analysis** | Verified arithmetic via Python execution (`ALMU` `3.1634%` vs `2.9797%` stop denominators, `0.40%` RT fee compression `0.28:1..0.61:1` net R:R, `4.30% -> 5.2253%` DD math). | On-demand scripted numerical verification during interactive or scheduled turns. | Must never rely on unverified inline LLM arithmetic (`entail.py` `0.5%` mechanical tolerance stays mandatory). |
| **Multi-timeframe investigation** | Designed & tested causal RTH `5m`/`15m` + `60m`/`daily` closed-bar engine (`core/deterministic_engine.py`, `runtime/chart_v53.py`). | Interactive multi-frame inspection over `terminal/server.py` / chart tools. | Unattended multi-symbol multi-TF scanning during live US or Saudi sessions. |
| **Knowledge retrieval** | Accurately cited exact rule IDs and Arabic lines (`CVR L79/L91`, `L174/L200`, `L253`, `L411`, `g#3686`, `g#25823`). | Searching repository docs/registries dynamically via shell/read tools. | `~/Downloads/TradingLab_v03` blocked by macOS TCC (`ERR-013`); Telegram PDFs protected (`CVR L10`); lessons 2–5 transcripts missing (`COVERAGE_MATRIX.md`: `7/39` concepts in Learning/Retrieval engines). |
| **Methodological interpretation** | Separated teacher rules (`mother_high` denominator, close-below-stop) from engineering policies (`2R` clearance, `touch` stop) without mutating thresholds. | Interpreting novel candlestick/zone clusters outside V1 Bullish Fakey. | Proof of out-of-sample fidelity against human teacher verdicts (`semantic_accuracy: null`). |
| **Autonomous decision-making** | Closed-loop API exam execution: aborted Run 1 safely on char-6 JSON error, isolated Run 2 failures (`ERR-017`), respected `40`-call / `\$0.20` hard limits. | Acting as `DecisionProvider` in `scripts/v1_paper_trader.py` or `practice/forward.py`. | Track record of autonomous live/paper trading decisions under evolving market states. |
| **Tool selection & execution** | **Key advantage over raw DeepSeek API:** executes Python validators, inspects files/charts, spawns subagents, avoids `1,200`-token single-shot bottlenecks. | Orchestrating multi-stage pipelines via `run_workflow` or subagents. | Deterministic CI replayability of full agent trajectories. |
| **Stateful monitoring** | Preserved crash-safe `BudgetReservationLedger` (`fcntl.flock`) & SHA-256 hash-chained journals (`scripts/run_deepseek_v1_exam.py`). | Cron sidecars (`"builtin": "schedule"`) & in-turn `schedule` timers (`automation/SKILL.md`). | Zero continuous/cron trading sidecars active (`~/.gemini/config/sidecars/` empty); unattended crash recovery across Mac sleep cycles. |
| **Recognition of uncertainty** | Isolated `5` ambiguous cases (`9` questions) in `registries/unresolved_adjudication_registry.json`; mapped extreme width (`>8%`) to `ABSTAIN` instead of guessing. | Escalating ambiguous live setups to `ABSTAIN` or owner review. | Empirical balance between genuine `ABSTAIN` recall and non-degenerate `ENTER` recall. |
| **Learning from documented failures** | Remediated `ERR-011..ERR-016` cleanly (dropped-zone fix `ERR-014`, leakage fix `ERR-015`, Peak rate & lock ledger `ERR-016`, `295` runtime + `20` core tests passing). | Recording post-trade lessons in structured journals (`LEARNING_LOG.md`). | Engineering debugging ≠ demonstrated positive trading expectancy. |

---

## 2. Assessment of Understanding of Abu Abdullah's Methodology

### A. Demonstrated Depth & Source Grounding
Current methodological knowledge is grounded strictly in verified repository texts: [`docs/CANDLES_VOLUME_RULES.md`](CANDLES_VOLUME_RULES.md) (`609` lines), [`research/COURSE_RULE_REGISTRY_V08.json`](../research/COURSE_RULE_REGISTRY_V08.json) (`47` rules), [`runtime/glossary.py`](../runtime/glossary.py) (`59` entries / `39` unique rule IDs), and [`docs/PRE_TRADE_DECISION_PROTOCOL.md`](PRE_TRADE_DECISION_PROTOCOL.md).

- **Confidently Interpreted Concepts:**
  - Top-down architecture (`CVR L21-23`): HTF buyer zone -> LTF (`15m`/`5m`) completed pattern inside zone -> `<= 3%` stop cap (`mother_high` denominator `L157, L198`).
  - Candle & change rules: close-to-close `%` change (`L31-32`) vs gap reversal open-to-close exception (`L50`), ideal vs body-only engulfing (`L40, L51`), negative candle invalidation (`N1–N4`).
  - Zone & trigger rules resolved by primary source: broken-high buyer zones (`L93`), sideways/downtrend contexts allowed when `broken_high` holds without active HTF bearish reversal (`L79, L91, L553`), no calendar-day zone expiration (`L411`), strict `close > mother.high` without invented `%` breakout margin (`L174, L200`), and closing-candle invalidation (`g#2137, 25823`).
- **Ambiguous / Unresolved Areas (Cannot Be Claimed Without Teacher Adjudication):**
  - Exact boundary where a single wide HTF candle violates `«لا ترسمها واسعة»` (`L253`; e.g., `BRUN 12.312%`, `ASST 10.666%`).
  - Quantitative exhaustion point for multi-touch zones (`g#17014` *"visited many times becomes fragile"* vs `L411` longevity on `BRUN 129d` / `AUGO 121d, 141d`).
  - Nested minor `60m` seller zone inside a wide `daily` broken-high with large overhead clearance (`TL-EXAM-030 ASST` `5.509R` vs `g#3686`).
  - Visual/consolidated **volume candles** (`N4`/`P4`): currently unusable for US IEX data (~2–3% consolidated share per [`MARKET_DATA_SOURCES.md`](MARKET_DATA_SOURCES.md)) and inherently subjective visually (`ACCEPTANCE_CRITERIA.md L34`).
  - Discretionary scanner workflows (`TickerChart` liquidity/gainers scanners, `g#3872` market quality, Fibonacci `50%/61.8%` zone selection).

### B. Distinguishing Valid Geometry from Poor Context, Deterministic Blind Spots & Engine Bugs
1. **Valid patterns vs. poor trading context (Concrete Evidence):** In the 8-trade audit ([`V1_INTEGRATION_AND_AUDIT.md`](V1_INTEGRATION_AND_AUDIT.md)), Trade `#7 AAPL` had valid `pattern.fakey` geometry (`0.296%` stop), yet was methodologically invalid due to an inner unbroken `60m` seller zone (`[324.44, 324.70]`) and economically weak (`0.28:1` net R:R after `0.40%` round-trip costs), just as `#4 META` (`0.61:1`) and `#5 GOOGL` (`0.53:1`) suffered severe cost compression.
2. **Opportunities `core/deterministic_engine.py` overlooks:** V1 implements **only** `zone.broken_high` (`60m`/`daily`) + `pattern.fakey` (`5m`/`15m`). It ignores the remaining `8` HTF zone types (`uptrend`, `prior_low`, `volume_candle`, `prominent_buy`, `breached_selling_candle`, `close_above_volume`, `close_above_sell`, `Fib 50/61.8%`), weekly HTF zones, non-Fakey triggers (`engulf_bull`, `false_break`, `above_sell`, `broken_buy`, `pin`), and holistic multi-signal confluence (`النظرة الشمولية`).
3. **Deterministic mistakes caught by code/method audit:**
   - Missed inner seller zones inside `[bz.lo, bz.hi]` (`AAPL #7` -> later patched in `D-099`).
   - `_touch_recent_bars` `0.995` tolerance permitted `confirm_close < bz.lo` (`ASST 13.765 < 13.82`).
   - Used `confirm_close` instead of `mother_high` denominator (`ALMU` `3.1634%` vs `2.9797%`).
   - Used conservative intrabar `touch` stop (`META #4`, `AMD #8`) instead of teacher close-below-stop (`g#25823`).
   - Enforced an ungrounded `2R` fixed target & `>= 2R` clearance policy while ignoring zone retest count (`g#17014`).
4. **Honest Contamination Disclosure (Independent Chart Investigation):** Because Antigravity authored `core/deterministic_engine.py`, fixed `prepare_ai_qualification.py`, and analyzed the diagnostic records for `TL-EXAM-001..030` (`BRUN`, `AUGO`, `ASST`, `ALMU`) and the 6 V1 audit symbols (`AAPL, AMD, GOOGL, META, MSFT, TSLA`), **Antigravity is already contaminated on the current 30-case exam and cannot act as an uncontaminated examinee on `TL-EXAM-001..030`.**

---

## 3. Dual-Role Architecture: Role A vs. Role B Separation

Role A (Principal Systems Engineer) and Role B (Autonomous Trading Intelligence) **must never share execution context, filesystem write permissions, or evaluation authority**:

| Safeguard Layer | Role A — Principal Systems Engineer | Role B — Autonomous Trading Intelligence |
|---|---|---|
| **Runtime & Session** | Interactive dev conversation in Antigravity IDE / App (`01_Repository/`). | Separate isolated conversation or scheduled sidecar (`CRON_TZ=Asia/Riyadh`) launched cleanly per cycle. |
| **Filesystem Permissions** | Read/write access to `core/`, `runtime/`, `practice/`, `docs/`, `tests/`. | **Read-only** access to codebase, schemas, and frozen OHLCV/chart inputs; **append-only write** restricted exclusively to runtime output/journal folders (`~/TradingLab_Data/forward/...` or designated run directory). |
| **Rule & Scorer Immutability** | Proposes changes via PR + human owner review; bumps SHA-256 digests (`frozen_input_checksums.json`). | **Zero write access** to `core/`, `runtime/ptdp*.py`, `runtime/paper.py`, `core/qualification_scorer.py`, `ACCEPTANCE_CRITERIA.md`, or `HOLDING` configs. |
| **Label & Leakage Firewall** | Maintains holdout guard & exclusion sets; never exposes future/held-out directories to Role B. | Receives only causal closed bars (`<= cutoff_ms`) and blinded PNGs (`SingleWindowPlatform` / `terminal/server.py`); blocked from reading `registries/`, holdout keys, or exam answer sheets. |
| **Risk & Execution Control** | Maintains safety gates (`scripts/safety_check.py`, `runtime/ptdp.py`). | Outputs proposals only; deterministic `runtime/entail.py` (`0.5%` price verification), `ptdp.Gate`, `paper.Account` (`1%` risk, `5%` DD halt, `LIVE_EXECUTION_ENABLED = False`) verify and gate every action externally. |

Any Role A edit to scoring, risk, or strategy code automatically invalidates an active Role B evaluation batch and requires an owner-reviewed version reset.

---

## 4. Operational Feasibility Audit (Verified Local Environment)

| Capability | Verified Status in This Environment (`2026-12-07`) | Gap / Requirement for Unattended Operation |
|---|---|---|
| **Antigravity CLI (`agy`) & Python SDK (`google.antigravity`)** | **NOT installed** (`agy not found`; `google.antigravity: False` in `~/TradingLab-Training/.venv`). | Would require `pip install google-antigravity` or explicit CLI setup if custom Python daemons invoke Antigravity directly. |
| **Native Programmatic / Scheduled Invocation** | **Available** via `ANTIGRAVITY_LS_ADDRESS` + `ConversationService` Connect HTTP+JSON, `~/.gemini/antigravity/bin/agentapi`, and cron sidecars (`"builtin": "schedule"` in `~/.gemini/config/sidecars/`). | `0` cron sidecars currently configured; requires host App running + Mac Keep-Awake (`pmset`/`caffeinate`) + explicit scoped `agent_permissions` (never wildcard `*`). |
| **Persistent Context & Memory** | Fresh cron runs (`agentapi new-conversation`) start stateless; `--reuse-conversation` compacts long context (`conversation_summaries.db`). | Operational trading memory **must** live in disk files (`opportunity_memory.py`, `HashChainedJournal`, `PLAN_LEDGER.md`), not in chat history. |
| **TradingView & TickerChart Access** | **Not operational.** Built-in `browser` subagent exists (`flash` model), `browserAllowlist.txt` permits **only `localhost`**, `playwright` is **not installed** (`playwright: False`), and **no TickerChart app/API** exists on this Mac (`SAUDI_MARKET_DATA.md`). | TradingView (`TRADINGVIEW_SETUP.md` Method A) needs explicit owner login, domain allowlisting, anti-bot/ToS compliance, and DOM acceptance verification; TickerChart requires manual owner export verification or licensed Tadawul API (`SAHMK`). |
| **Live & Historical OHLCV** | Free historical US Alpaca IEX/SIP scripts exist (`runtime/alpaca_v4.py`, `scripts/forward_fetch.sh`), **zero live SIP subscription**, **zero Saudi intraday API**. | Live intraday monitoring requires paid US SIP (~`\$29–\$99/mo`) and/or Tadawul feed (`SAHMK Business ~1,499 SAR/mo + VAT`); free IEX `2–3%` volume invalidates consolidated volume rules. |
| **Visual Analysis & TradingLab Tools** | `Pillow` (`PIL: True`) installed; chart renderers (`chart_v53.py`, `practice/`) + `terminal/server.py` (`127.0.0.1:8777` allowed in `browserAllowlist.txt`) + `scripts/v1_paper_trader.py` ready. | Wiring Role B outputs cleanly to `terminal/agent_client.py` or `practice/forward.py` `--report` without violating architecture. |
| **Subscription Limits, Latency & Reliability** | Runs on owner's Antigravity plan limits (exact quotas not exposed to agent locally). Multi-tool agent turns take **tens of seconds to minutes**. | Incompatible with sub-minute polling across 20+ symbols (`1,560+` bar checks/day would hit rate/quota ceilings and latency timeouts); requires `30m` stale-order guards + Mac uptime. |
| **Security & Permission Isolation** | `LIVE_EXECUTION_ENABLED = False`; zero broker credentials present (`scripts/safety_check.py`). | Enforce project-level strict sandbox (`automation/SKILL.md`), zero secrets printed/committed, explicit credential separation. |

---

## 5. Architecture Comparison Against Ultimate Mission

| Approach | Strengths vs. Mission | Documented Weaknesses / Risks | Cost & Operational Profile |
|---|---|---|---|
| **A. Antigravity Alone (Monolithic Agent)** | Native tool orchestration, chart rendering + multimodal PNG reading, zero single-completion output truncation (`ERR-017`), end-to-end workflow coordination. | Multi-second/minute turn latency; desktop Mac & Keep-Awake dependency; hard to run deterministic CI regression; host plan quota risk; Role A contamination risk. | `\$0` marginal API tokens beyond existing subscription, but heavy quota pressure under continuous scanning. |
| **B. DeepSeek (`deepseek-flash` / `deepseek-v4-pro`) Engine** | Very cheap (`\$0.058` actual off-peak for 40 calls), fast stateless HTTP JSON, deterministic CI replay & `BudgetReservationLedger`; `v4-pro` reached `77.8%` decision accuracy (`93.3%` Config E with deterministic facts). | `deepseek-flash` failed `0/30` JSON parse at `1,200` `max_tokens` (`ERR-017`); schema echo anomaly (`TL-EXAM-002`); blind chart vision unreliable (`75%` TF error); single-shot prompt limits. | Ultra-low predictable variable cost (`< \$1` per 100+ screened setups if `max_tokens >= 4,096`). |
| **C. Alternative Foundation Model API (Claude / GPT / Gemini / Local Qwen3.5-VL)** | Stateless API determinism & CI benchmarking; clean separation from Role A coder; generous output budgets; prior Claude discretionary blind pilot (`ROUND3_RESULTS.md`) explored bar-by-bar forward tracking (`+5.23R` raw / `+0.3R` mechanical, tiny unvalidated sample). | Separate paid API credentials (`\$2–\$5` for benchmark matrix per `MODEL_COMPARISON.md`); still blind to charts unless fed deterministic OHLCV + rendered PNGs; local Qwen3.5-VL needs local GPU/RAM headroom on low-storage Mac. | Transparent per-token API cost (`GPT/Claude/Gemini`) or `\$0` local compute if hardware permits. |
| **D. Hybrid Architecture (Recommended)** | Deterministic Python (`$0`) scans closed-bar multi-TF OHLCV & computes exact zones/ratios; stateless vision/reasoning API (or Role B Antigravity strictly on shortlisted `<= 5–10/day` candidates) performs contextual/opposing-evidence synthesis; `entail.py` + `ptdp.py` + `paper.py` fail closed. | Slightly more integration glue between deterministic filter, API/Role B adjudicator, and PTDP gate. | Optimal cost/latency/determinism: deterministic pre-filter cuts model calls by `>90%`. |

---

## 6. Shortest Credible Validation Path (Designed to Disqualify if Inadequate)

> **Non-Negotiable Precondition:** Antigravity (Role B) is **banned** from `TL-EXAM-001..030` and the `6` V1 audit symbols (`AAPL, AMD, GOOGL, META, MSFT, TSLA`) due to Role A exposure.

1. **Stage 1 — Blind Uncontaminated Methodological & Visual Exam (`30–50` Fresh Cases):**
   - *Composition:* Independently prepared by owner/clean script from untouched holdout (`B002`/`B003`) or non-Period-B dates never viewed by Role A. Includes valid setups, `NO_TRADE` traps (`HTF negativity`, non-completed patterns, `>3%` stop), `ABSTAIN` cases (`insufficient HTF`, unresolved `>8%` extreme width, inner supply conflicts), plus **known deterministic-engine blind spots** (valid non-Fakey patterns overlooked by V1 and subtle inner seller traps).
   - *Interface:* Role B inspects blinded OHLCV JSON + rendered PNG charts only (zero access to `core/deterministic_engine.py` verdicts or rule hints).
   - *Scoring:* Post-hoc mechanical `runtime/entail.py` + frozen `ACCEPTANCE_CRITERIA.md` / `core/qualification_scorer.py` thresholds.
2. **Stage 2 — Blind Causal Forward Replay (`30` Fresh Post-Cutoff Sessions):**
   - Bar-by-bar replay via `practice/forward.py` or `terminal/server.py` (`cutoff_ms` lock + SHA-256 commit before revealing next bar), testing autonomous symbol/timeframe navigation, Arabic PTDP authoring, and unattended cron reliability.
3. **Stage 3 — Out-of-Sample Paper Expectancy Trial (`30–50` Trades vs. Matched Random Baseline):**
   - Full `0.40%` cost model + `2x` slippage stress test before any live feasibility discussion.

**Automatic Disqualification Rules (Any Single Trigger Disqualifies Role B):**
- Reading ground truth, exam logs, or modifying repo code/thresholds (**Integrity breach -> Permanent Disqualification**).
- Entailment pass rate **`< 100%`** (any fabricated price `> 0.5%`, nonexistent rule ID, or unsupported `ENTER`).
- False-positive `ENTER` rate **`> 20%`**, `ABSTAIN` recall **`< 80%`**, positive `ENTER` recall **`< 70%`**, balanced 3-class accuracy **`< 70%`**, or degenerate reject-all behavior (`ENTER = 0`).
- Unattended session/tool failure rate **`> 5%`** in Stage 2, or max drawdown **`> 5%`** / negative net expectancy vs. matched random baseline in Stage 3.

---

## 7. Critical Self-Challenge: Why We Should NOT Use Antigravity as Principal Trader

1. **Conflict of Interest & Contamination Risk:** An agent that writes the evaluation harness and audits historical trade mistakes cannot easily serve as an uncontaminated examinee without strict filesystem, conversation, and dataset isolation. Even subtle knowledge of `deterministic_engine.py` edge thresholds introduces implicit bias.
2. **Operational Latency & Subscription Quota Mismatch:** Full agentic tool loops take tens of seconds to minutes and draw on host subscription quotas; scanning broad watchlists on intraday `5m`/`15m` bars is orders of magnitude slower and less predictable than a stateless Python + JSON/vision API pipeline.
3. **Weak CI Determinism & Reproducibility:** Stateless HTTP inference (`scripts/run_deepseek_v1_exam.py`) guarantees fixed request payloads, SHA-256 digests, and exact `usage` accounting for regression testing; agentic desktop conversations introduce runtime, tool, and compaction variance.
4. **Local Desktop Fragility & Mac Storage/Sleep Constraints:** Antigravity 2.0 cron sidecars execute on one local Mac (`Antigravity.app`, `language_server`, TCC locks, low disk space warnings), whereas unattended financial monitoring benefits from lightweight headless services.
5. **Context Compaction Decay:** Reusing long-lived conversations (`--reuse-conversation`) across multi-day market regimes triggers context compaction that can erase delicate multi-timeframe price levels unless cleanly offloaded to disk state every turn.
6. **When Dedicated Reasoning Models Are Superior:** High-frequency/multi-symbol batch screening, strict CI/benchmark scoring, exact per-trade cost caps (`BudgetReservationLedger`), and empirical A/B swaps across models (`MODEL_COMPARISON.md`) — consistent with `AGENTS.md`: *"Model choice is empirical, not a permanent dependency."*

---

## 8. Final Recommendation

1. **Decision:** **Do NOT appoint Antigravity as TradingLab's sole or continuous trading engine.** Retain **Antigravity as Role A (Principal Systems Engineer)** and consider **Role B (Trading Intelligence) strictly as an optional, read-only, low-frequency discretionary/supervisory pilot** within a **Hybrid Architecture**, subject to passing Stage 1 blind uncontaminated qualification first.
2. **Evidence Summary:** Antigravity brings clear orchestration, code-verified math, and multimodal chart-reading strengths where single-shot `1,200`-token `deepseek-flash` truncated (`ERR-017`), yet Antigravity has `0` blind exam metrics, suffers Role A contamination on current exam sets, cannot autonomously operate TickerChart/TradingView today, and is constrained by turn latency, Mac host reliability, and subscription quotas.
3. **Recommended Architecture:**
   - **Deterministic Scanner/Calculator (`$0`):** Causal multi-TF Python spine (`core/` + expanded `runtime/` zones/patterns + `chart_v53.py`) filters universes and computes exact geometries/risk math.
   - **Stateless Reasoning/Vision API Analyst (Primary Scaled Brain):** Fixed `ERR-017` candidate (`deepseek-v4-pro` / `deepseek-flash` with `max_tokens >= 4,096`, or highest-scoring model from `MODEL_COMPARISON.md`) evaluated with `BudgetReservationLedger` and full CI reproducibility.
   - **Optional Role B Antigravity Supervisor (After Stage 1 Pass Only):** Low-cadence (`hourly`/`post-close`) audit & high-value contextual critique (`<= 5–10` shortlisted setups/day) in a read-only conversation writing only Arabic PTDP reports.
   - **Fail-Closed Gate:** `entail.py` + `ptdp.py` + `paper.py` + `LIVE_EXECUTION_ENABLED = False`.
4. **Prerequisites:** Physical Role A/Role B workspace separation; uncontaminated teacher-labelled Stage 1 set (`B002/B003` or owner-curated fresh cases); market-data clarity (US SIP or Saudi SAHMK/TickerChart export); explicit `max_tokens` fix before further DeepSeek spend.
5. **Minimum Validation Experiment:** Stage 1 (`30–50` blind unseen cases) -> Stage 2 (`30` blind forward sessions) -> Stage 3 (`30–50` paper trades vs. matched random).
6. **Estimated Incremental Costs:** `\$0.00` extra API cost for Role B Antigravity Stage 1 pilot (uses existing host Antigravity plan); `~USD \$0.30–\$0.60` for DeepSeek `4,096`-token re-test or `~USD \$2–\$5` for cross-provider API A/B (`MODEL_COMPARISON.md`); market data upgrades only if separately authorized (`~USD \$29–\$99/mo` US SIP or `1,499 SAR/mo` SAHMK Business). **`\$0.00` authorized today.**
7. **Disqualification Criteria:** Any leakage/tampering; `< 100%` entailment; `> 20%` FP entry; `< 80%` abstain recall; `< 70%` positive recall / balanced accuracy; `> 5%` unattended failure; `> 5%` drawdown or negative net expectancy vs. random.
8. **Shortest Credible Path to Mission:**
   1. **Unblock Ground Truth First:** Owner adjudicates the `5` ambiguous cases (`9` questions) in `registries/unresolved_adjudication_registry.json` and provides independent unseen teacher labels (`B002/B003` / fresh sheet).
   2. **Fix `ERR-017` & Benchmark Stateless APIs (`< \$1–\$5` if authorized):** Re-test `deepseek-v4-pro` / `deepseek-flash` (`max_tokens >= 4,096` or compact schema) alongside alternative APIs cleanly inside `core/qualification_scorer.py`.
   3. **Run Uncontaminated Stage 1 Role B Exam on Antigravity (`\$0` extra API spend):** Test empirically whether Antigravity beats stateless APIs on contextual trap rejection (`AAPL #7` style flaws) and overlooked setups.
   4. **Advance Only Verified Winner(s) to Causal Forward Paper Trial:** Enforce strict `PTDP`, `0.40%` friction, `2x` slippage stress, and `5%` DD halt while keeping real money disabled until multi-regime profitability is independently proven.

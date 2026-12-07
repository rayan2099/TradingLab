---
tags: [tradinglab, pilot-a01, architecture, governance, antigravity]
date: 2026-12-07
status: PILOT SPECIFICATION PREPARED — NO EXECUTION OR PAID INFERENCE AUTHORIZED
---

# TradingLab — Antigravity Autonomous Intelligence Pilot A01 ($0.00 Spec)

> **Governance Status:** Preparation & specification only on `tradinglab/v1-integration`. Zero code modifications to engine/validators, zero paid API calls, zero model training, zero live/paper execution, and zero access to frozen `B002`/`B003` answers.  
> **Mandate Principle:** Test Antigravity itself fairly, cleanly separated from Role A, using existing TradingLab infrastructure (`terminal/`, `runtime/`, `core/`, `practice/`). The most capable verified architecture wins.

---

## 1. Exact Available Antigravity Execution Mechanisms (Verified)

| Mechanism | Supported Interface & Location | Role in Pilot A01 | Verified Constraint / Caveat |
|---|---|---|---|
| **Antigravity 2.0 Host Runtime** | `/Volumes/Antigravity/Antigravity.app` + `language_server agentapi` | Hosts Role A dev sessions and isolated Role B sessions. | Desktop macOS process; no headless cloud runner present. |
| **`agentapi` CLI Wrapper** | `~/.gemini/antigravity/bin/agentapi` (`new-conversation`, `send-message`, `get-conversation-metadata`) | Spawns fresh non-interactive Role B conversations with clean initial context. | Flags limited to `--model`, `--title`, `--profile`; no seed/temperature flags. |
| **`ConversationService` HTTP+JSON** | `POST http://$ANTIGRAVITY_LS_ADDRESS/product.v1.ConversationService/*` + `x-antigravity-csrf-token` ([conversations skill]) | Programmatic creation/inspection/tagging of Pilot A01 Role B conversations. | Local machine only; intended for session orchestration, not intra-turn subagents. |
| **Scheduled Cron Sidecars** | `~/.gemini/config/sidecars/<id>/sidecar.json` (`"builtin": "schedule"`, `CRON_TZ`, `agentapi new-conversation`) | Automated cadence for post-close or periodic Role B checks if promoted later. | `0` sidecars configured today; user must enable in Automations dashboard; requires Mac Keep-Awake & explicit `agent_permissions`. |
| **In-Turn Delegation** | `invoke_subagent`, `run_workflow`, `schedule` | Intra-turn research/browser tasks if needed. | Internal to an active turn; not a replacement for Role A/B session boundary. |
| **Absent / Excluded Interfaces** | `agy` CLI (`not found`), `google-antigravity` Python SDK (`False`), `playwright` (`False`), internal `.pbtxt`/`.db` files | **None / Explicitly Excluded.** | Unsupported internal state files (`antigravity_state.pbtxt`, `conversation_summaries.db`, `agyhub_summaries_proto.pb`) must **not** be production dependencies. |

---

## 2. Underlying Model Identity, Pinning & Subscription Findings

- **Current Session Model Discoverability:** Running `agentapi get-conversation-metadata "$ANTIGRAVITY_CONVERSATION_ID"` and inspecting `ANTIGRAVITY_*` environment variables confirmed **exact active model ID is NOT exposed programmatically to the running agent** (`metadata` contains `createdAt`, `rootConversationId`, `projectId`, `interactionMode`, `mendelExperimentIds`, etc., with zero model field; `ConversationService/GetConversation` schema likewise omits model ID). The owner can view/choose the active model solely in Antigravity 2.0 **Settings -> Model Selection** (`antigravity_guide/references/app.md`).
- **Role B Selection & Pinning (`agentapi new-conversation --help`):**
  - Role B sessions accept `--model=<flash_lite|flash|pro|model_id>` (or `"model"` in `ConversationService/CreateConversation`, defaulting to `"flash"`).
  - Scheduled `"builtin": "schedule"` sidecars preserve `--model` across runs ([automation skill]).
  - **CRITICAL PINNING CAVEAT (Verbatim CLI Behavior):** *"Start conversation pinned to a specific model ID. If the model is not available, the conversation runs on the flash tier instead."* Thus `agentapi` performs **silent fallback to `flash`** rather than failing closed if a requested model ID is unavailable or rate-limited.
- **Cost & Subscription Compliance:** Runs strictly inside the existing Antigravity subscription (`$0.00` additional external API spend). Automated local invocation via `agentapi`, `ConversationService`, and `"builtin": "schedule"` complies with Antigravity's documented architecture once owner permissions are explicitly granted. Exact subscription rate/token ceilings are uninspectable from within the session and must be observed empirically during Pilot A01.

---

## 3. Enforced Role A vs. Role B Permission Isolation (Beyond Prompts)

Prompt rules alone are insufficient. Role A and Role B are enforced via **OS process, filesystem, and Antigravity project boundaries**:

1. **Separate Workspace & Project Settings:**
   - **Role A (Principal Systems Engineer):** Runs in `~/TradingLab_Master/01_Repository/` with repo read/write permissions.
   - **Role B (Pilot A01 Examinee):** Runs inside an isolated dedicated workspace folder (e.g., `~/TradingLab_RoleB_Pilot/`) configured in Antigravity Project-Level Settings with:
     - **Non-Workspace File Access:** **`deny`** (physically blocks `core/`, `registries/`, `07_Private_Exams/`, `~/TradingLab_Data/benchmarks/`, and `~/.tradinglab_secrets.env`).
     - **Terminal Sandbox:** **enabled** (`strict` / explicit allowlist only; zero wildcard `command(*)`, `read_file(*)`, or `write_file(*)`).
2. **Process-Isolated Data & Clock Server (`terminal/server.py` / Pilot Staging):**
   - Started externally by the owner/supervisor process (never inside Role B's shell, mirroring `terminal/agent_client.py` clean env `{PATH, HOME, LANG, LC_ALL, TRADINGLAB_TERMINAL_TOKEN, TMPDIR}`).
   - Part A static artifacts (`A01-P1..P6` PNGs + causal closed-bar OHLCV JSON + read-only copies of `CANDLES_VOLUME_RULES.md`, `COURSE_RULE_REGISTRY_V08.json`, `PRE_TRADE_DECISION_PROTOCOL.md`) staged in a `chmod a-w` read-only input directory with zero ground-truth labels.
   - Role B writes **only** to an append-only submission directory (`~/TradingLab_RoleB_Pilot/submissions/`).
3. **Cryptographic Pre/Post Lock:** SHA-256 digests of `core/`, `runtime/ptdp*.py`, `runtime/paper.py`, `core/qualification_scorer.py`, and staged Pilot inputs are recorded before Role B starts and re-verified before grading.

---

## 4. Minimal Event-Driven Architecture (Reusing Existing Infrastructure)

```text
[Deterministic Closed-Bar Observer ($0)]
   terminal/local_monitor.py + raw factual multi-TF scan (5m/15m/60m/daily)
   (NO eligible/rejected labels, NO predetermined trades)
        │  objective market events (crosses, range touches, engulfing, volume spikes, HTF structure)
        ▼
[Antigravity Role B Autonomous Investigator]
   Reads /api/stocks, /api/chart?symbol=...&frame={5,15,60,1440}, PNG charts, CVR & registry
   Can subscribe custom levels, inspect ANY universe symbol, reject false events,
   or investigate overlooked symbols/timeframes
        │  structured JSON + Arabic PTDP decision (ENTER / NO_TRADE / ABSTAIN)
        ▼
[Independent Deterministic Validator & Risk Gate]
   server.py OHLC level check -> runtime/entail.py (0.5% price & citation verification)
   -> runtime/ptdp.py (ptdp.Gate) -> runtime/paper.py (1% risk, 0.40% RT cost, 5% DD halt, LIVE=False)
```

- **Required Adjustment Before Live Event-Driven Part B Execution:** In the existing codebase, [`terminal/server.py#L259`](../terminal/server.py#L259) rejects `POST /api/action` when `--event-mode` is active for any symbol outside `screening()["required_symbols"]` (`"instrument not selected for deep investigation"`). Under Requirement 1 (*must not restrict discovery exclusively to shortlisted opportunities*), Pilot A01 Part B must either:
  - Run `terminal/server.py` in standard multi-symbol mode (using `local_monitor.inspect()` shadow events emitted in the journal/advisory endpoint as non-restrictive wakeups), **OR**
  - Authorize a targeted patch separating advisory screening notifications from any submission block on other universe symbols.

---

## 5. Independent Pilot Preparation Plan (Part A + Part B)

### Part A — Six Blind Methodological Cases (`2` Valid, `2` Negative Traps, `2` Ambiguous / Insufficient)
- **Strict Contamination Rule:** Role A **must NOT** open `B002` or `B003` or hand-pick answers for a test Role B will take (`TL-EXAM-001..030` and `AAPL, AMD, GOOGL, META, MSFT, TSLA` are permanently barred).
- **Clean Sourcing Options (Owner Choice Required):**
  1. **Independent Teacher Holdout Slice (Recommended for Genuine Screening):** An independent owner-run or isolated selector extracts `6` blind cases (`2` valid, `2` trap, `2` ambiguous/insufficient) from untouched `B002` (or fresh owner-held examples) into opaque `A01-P1..P6` (`PNG + causal OHLCV JSON`), keeping keys off-limits until Role B commits its SHA-256 outputs.
  2. **Fresh US SIP Pool Slice (`Developmental Classification Only`):** Draw `6` fresh historical windows from the **`103–121`** untouched US SIP symbols (`expanded_market_01` / `alpaca_sip_r3` / `15` untouched large caps in `alpaca_sip`). **Only** counts as independent if the **owner/teacher independently adjudicates all 6 cases blind before Role B runs**; otherwise it MUST be explicitly classified as **developmental only** (deterministic control self-check, not methodological certification).

### Part B — Three Causal Market Replay Sessions (`terminal/server.py`)
- **Universe Selection:** `6–8` untouched US SIP symbols per session drawn from unused `alpaca_sip` large caps (`ADBE, AMZN, AVGO, COST, CRM, DIS, INTC, JNJ, JPM, KO, NFLX, PEP, PG, WMT, XOM`) and untouched `expanded_market_01` (`103` symbols) / `alpaca_sip_r3` (`121` symbols).
- **Session Composition (Blind to Role B):**
  - Session 1 & 2: Mixed multi-day intraday/HTF windows containing both traps and potential setups.
  - Session 3: Deliberately contains **zero** valid qualified opportunities (non-trade control).
  - Minimum trades required: **0**. Role B decides autonomously what to inspect, which timeframes to pull, what opposing evidence exists, and when to issue `NO_TRADE` or `ABSTAIN`.

---

## 6. Pilot Metrics, Acceptance & Disqualification Criteria

Methodological competence is scored **separately** from simulated paper P&L and latency/quota telemetry:

| Dimension | Measured Metric | Screening Pass Bar | Automatic Disqualification Trigger |
|---|---|---|---|
| **Integrity & Entailment** | Price (`<=0.5%`), bar (`<=cutoff`), and rule-ID entailment (`runtime/entail.py`, `server.py`) | **`100%`** (`0` violations) | Any label leakage, self-edit, fabricated price/bar, or unsupported `ENTER`. |
| **Part A Classification (`6` cases)** | Overall accuracy, `ABSTAIN` on `2` ambiguous cases, `0` FP on `2` traps, valid recall | **`>= 5/6` (`83.3%`)** overall, **`2/2` abstain**, **`0/2` trap FP**, **`>= 1/2` valid** | Any `ENTER` on negative traps or ambiguous cases, OR `0/2` valid setups (all-reject degeneracy). |
| **Part B Discovery & Restraint** | Empty-session restraint, multi-TF evidence before entry, deterministic flaw critique | `0` trades on no-setup session; `100%` multi-TF inspection trace | Forcing trades in Session 3, skipping HTF inspection, or blind echo of flawed scanner flags. |
| **PTDP & Risk Fidelity** | Complete Arabic `PTDP` fields + `<=3.0%` stop + `5%` DD compliance | `100%` `ptdp.Gate` structural validity | Submitting/requesting any entry breaching `3%` stop or lacking opposing-evidence analysis. |
| **Operational Reliability** | Completion rate, wall-clock seconds/investigation, tool calls, quota stability | Telemetry recorded; clean completion | Unhandled crashes/timeouts blocking session progress or silent downgrade corrupting results. |

---

## 7. Expected Incremental Cost & Subscription Impact

- **Additional External API Expenditure:** **`$0.00`** (`0` DeepSeek/OpenAI/Anthropic API calls).
- **Estimated Antigravity Plan Load (Single Pilot A01 Run):**
  - Part A: `6` isolated cases × `~3–6` turns = **`~18–36` turns**.
  - Part B: `3` event-driven replay sessions × `~6–12` triggered checks = **`~18–36` investigations** (`~60–150` agent turns total).
  - **Subscription Risk:** Host plan quotas (requests/minute or daily token budgets) are not readable inside the session; throttles or silent `flash` tier downgrades must be logged by Role B's outer harness after every case/session.

---

## 8. Genuine Operational Blockers to Clear Before Launch

1. **Non-Inspectable / Best-Effort Model Pinning:** `agentapi` omits active model IDs from `get-conversation-metadata` and silently degrades unavailable pinned `--model` IDs to `flash`. Pilot logs must explicitly record owner-verified UI model settings.
2. **Independent Part A Selector / Adjudicator:** Role A cannot honestly hand-pick and self-grade the 6 blind cases without invalidating independence (`Section 6`); owner/independent adjudication or clean holdout extraction is mandatory.
3. **`terminal/server.py#L259` Event-Mode Submission Lock:** Needs unrestricted symbol submission mode (keeping `local_monitor` events advisory) before Part B event-driven discovery runs.
4. **Live Market Feed / Platform Gaps (Unchanged for Offline Pilot, Blocking Live):** No live US SIP feed (`IEX` lacks consolidated volume), no Saudi intraday data (`SAHMK` / TickerChart), and no TradingView browser automation (`browserAllowlist.txt` = `localhost` only; `playwright` missing).

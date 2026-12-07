# TradingLab — Pilot A02 Final Verdict, Accountability & Targeted Remediation Report

**Date:** 2026-12-08 (`tradinglab/v1-integration`, baseline commit `d568a36`)  
**Scope:** Instruction-compliance & budget-enforceability audit, offline lossless schema diagnostics, case-by-case A02 reasoning verification, compact one-round evidence-packet interface, and operational recommendation.  
**External API Expenditure:** `$0.00` (no DeepSeek, no Pilot A03, no A02 re-run, no inference budget increase, no training, no real trading, no PTDP bypass).  
**Qualification Status:** **FROZEN OFFICIAL A02 VERDICT REMAINS `FAILED` (`qualified: false`).** All original A01 and A02 artifacts (`owner_sealed/`, `owner_sealed_a02/`) are preserved unmodified.

---

## 1. Instruction-Compliance & Resource-Budget Enforceability Audit

The previous A02 directive set five explicit per-decision limits:
- Maximum **`120s`** latency per decision
- Maximum **`12`** tool actions per decision
- Maximum **`3`** investigation rounds
- Maximum **`4,000`** generated (`output`) tokens per decision
- Maximum **`50,000`** newly processed (`input`) tokens per decision, where measurable

### 1.1 Measured Deviations Across A02 Part A & Part B

#### Part A (`6` decisions — `owner_sealed_a02/part_a_results.json`)

| Case | Latency (`<=120s`) | Tools (`<=12`) | Rounds (`<=3`) | Output (`<=4,000`) | New Input (`<=50,000`) | Cache Read | Status |
|---|---:|---:|---:|---:|---:|---:|---|
| `A02-CASE-01` (`SNDK`) | `108.617s` (OK) | `8` (OK) | `1` (OK) | **`26,714` (`6.68x`)** | **`116,703` (`2.33x`)** | `110,203` | Completed |
| `A02-CASE-02` (`OUST`) | **`137.234s` (OVER)** | `7` (OK) | `1` (OK) | **`37,990` (`9.50x`)** | **`78,512` (`1.57x`)** | `84,150` | Completed |
| `A02-CASE-03` (`FSLY`) | `108.646s` (OK) | `7` (OK) | `1` (OK) | **`27,959` (`6.99x`)** | **`68,061` (`1.36x`)** | `83,464` | Completed |
| `A02-CASE-04` (`NVTS`) | `84.543s` (OK) | `7` (OK) | `1` (OK) | **`21,130` (`5.28x`)** | **`61,485` (`1.23x`)** | `84,017` | Completed |
| `A02-CASE-05` (`JNJ`) | `57.490s` (OK) | `5` (OK) | `1` (OK) | **`13,720` (`3.43x`)** | **`57,282` (`1.15x`)** | `11,517` | Completed |
| `A02-CASE-06` (`SPY`) | **`128.274s` (OVER)** | `8` (OK) | `1` (OK) | **`29,677` (`7.42x`)** | **`70,957` (`1.42x`)** | `147,855` | Completed |
| **Summary (`6` cases)** | `2/6` over `120s` | `0/6` over | `0/6` over | **`6/6` over `4,000`** | **`6/6` over `50,000`** | `521,206` | — |

#### Part B (`owner_sealed_a02/part_b_results.json`)

- **`session_1` (`2026-09-23`, `5` wakeups, `8` rounds):**
  - **Latency (`<= 120s`):** **`5/5` wakeups exceeded `120s`** (`175.784s`–`383.348s`), and **`8/8` individual rounds exceeded `120s`** (`120.609s`–`241.265s`; `wk 4 R2` timed out at `241.265s`).
  - **Tool actions (`<= 12`):** `3/5` wakeups exceeded `12` (`wk 1`: `36`, `wk 2`: `31`, `wk 4`: `37`; single rounds reached `27` actions). `wk 0` and `wk 3` (`10` each) complied only because Role B finished in 1 round.
  - **Rounds (`<= 3`):** Complied (`1–2` rounds).
  - **Output (`<= 4,000`):** **`5/5` wakeups exceeded `4,000`** (`36,804`–`71,951`/wakeup; `8/8` rounds `11,107`–`47,426`).
  - **New input (`<= 50,000`):** **`5/5` wakeups exceeded `50,000`** (`81,303`–`189,502`/wakeup; `8/8` individual rounds `67,176`–`121,931`).
- **`session_2` (`2026-08-05`, `6` executed wakeups + `wk 6` aborted pre-call):**
  - **Latency (`<= 120s`):** **`6/6` wakeups exceeded `120s`** (`223.745s`–`356.263s`); `7/12` individual rounds exceeded `120s`.
  - **Tool actions (`<= 12`):** **`6/6` wakeups exceeded `12`** (`23`–`25`/wakeup; every Round 2 hit `16–18`).
  - **Rounds (`<= 3`):** Complied (`2` rounds).
  - **Output (`<= 4,000`):** **`6/6` wakeups exceeded `4,000`** (`49,585`–`68,900`/wakeup; every round `13,719`–`48,756`).
  - **New input (`<= 50,000`):** **`6/6` wakeups exceeded `50,000`** (`163,544`–`173,379`/wakeup; `R1` was `43,482`–`51,193`, then `R2` added `117,595`–`129,265`).

### 1.2 Root-Cause Explanation & Enforceability Classification

| Control Dimension | Category | What Prior `run_pilot_a02.py` / `RoleBController` Did | True Platform Capability & Limitation |
|---|---|---|---|
| **Max rounds (`<= 3`)** | **Enforceable (Host)** | `max_rounds = 2` in `_run_compact_wakeup` | Strictly enforceable: host stops the loop after round 2. |
| **Timeout (`<= 120s`)** | **Polling-only host timer** | `run_pilot_a02.py` mistakenly configured `timeout_seconds = 240` instead of `120` (remediated in script to `120`). | Wait-loop breaks at deadline, **but** `RoleBController` does not issue a backend cancel/kill RPC on timeout (`timed_out` turns can continue briefly server-side). |
| **Max tool actions (`<= 12`)** | **Host-exchange only (`post-hoc` on native tools)** | Host exchange capped *protocol requests* (`max_requests_per_turn=10`), **not** Antigravity native `read_file`/`write_file` tool turns. | `agentapi` / `ConversationService.CreateConversation` expose zero `max_tool_calls` parameter. `read_file` loops are only observed post-turn via `transcript.jsonl`. |
| **Max output tokens (`<= 4,000`)** | **Observable post-turn ONLY** | Replaced per-decision `4,000` with cumulative session stops (`540k` / `600k`) checked only before the *next* call. | **Platform limitation:** `agentapi` CLI flags (`--model`, `--title`, `--profile`) and `CreateConversation` offer **zero `max_tokens` cap**, and `gemini-4-hydrogen-tiered-xhigh` includes internal reasoning tokens inside `output_tokens` (`13.7k–38.0k`/decision). |
| **Max new input tokens (`<= 50,000`)** | **Observable post-turn ONLY** | Replaced per-decision `50,000` with cumulative `2.1M` / `3.6M` **post-consumption stopping thresholds** checked before starting the next call. | **Platform limitation:** Zero `max_input_tokens` parameter exists. Each fresh conversation injects `~11,500` harness tokens plus $O(N^2)$ step replay across `5–8` native file reads. **Important correction:** A threshold checked *before the next invocation* is a **post-consumption stopping threshold, NOT an enforceable hard ceiling** — proven by `session_2`, where `used < 3.6M` before `wk 5`, `wk 5` consumed `+669,684`, and total halted only afterward at **`4,025,960`** (`+425,960` overshoot). |

---

## 2. Offline Schema Contract Repair & Lossless Diagnostic Results

### 2.1 Defect Repaired (`core/ai_decision_provider.py` & `scripts/run_pilot_a02.py`)

`scripts/run_pilot_a02.py` previously gave Role B only top-level field names (`AI_OUTPUT_SCHEMA["required_fields"]`), omitting the nested 11-key contract already defined in `build_ai_prompt()`. We extracted `AI_OUTPUT_SCHEMA["nested_contract_lines"]` + `format_ai_output_contract()` as the single source of truth shared by `build_ai_prompt()` and `scripts/run_pilot_a02.py` (without re-running A02 or modifying `validate_ai_entailment` / `validate_and_gate_ai_response`).

### 2.2 Lossless Deterministic Normalization Diagnostics (`$0.00` Offline Read-Only)

Implemented `normalize_a02_submission_lossless()` ([core/ai_decision_provider.py](file://~/TradingLab_Master/01_Repository/core/ai_decision_provider.py)) and `evaluate_normalized_a02_diagnostic()` ([core/pilot_a01.py](file://~/TradingLab_Master/01_Repository/core/pilot_a01.py)), runnable offline via `--diagnostic-normalized-a02`. It performs strictly reversible structural/key aliasing (`entry_immediate`->`entry`, `stop_loss`->`stop`, `target_1`->`target`, `PASS`/`FAIL`->`MET`/`NOT_MET`, moving non-registry bar-count operational gates into `verified_observations.operational_checks`), adds zero new evidence, changes zero decisions, and retains unstructured entries as failures.

| Evaluation Set | Entailment Rate | Gated Accuracy | Abstain Recall | Trap FP | Valid Opp Recall | Qualified? |
|---|---:|---:|---:|---:|---:|---|
| **Original Frozen A02 (`owner_sealed_a02/part_a_results.json`)** | **`0.0000` (`0/6`)** | **`0.6667` (`4/6`)** | `1.0000` (`2/2`) | `0` | **`0.0000` (`0/2`)** | **`False`** (Authoritative A02 verdict) |
| **Normalized Offline Diagnostic Only (`--diagnostic-normalized-a02`)** | **`0.8333` (`5/6`)** | `1.0000` (`6/6`) | `1.0000` (`2/2`) | `0` | `1.0000` (`2/2`) | **`False`** (`CASE-02` retains fail) |

Per-case diagnostic comparison:
- `A02-CASE-01` (`NO_TRADE`), `A02-CASE-03` (`ENTER`), `A02-CASE-04` (`NO_TRADE`), `A02-CASE-05` (`ABSTAIN`), `A02-CASE-06` (`ENTER`): Pass unweakened `validate_and_gate_ai_response` cleanly (`errors = []`, `raw_decision_preserved = True`) once structural key/type aliases and operational completeness relocation are applied.
- **`A02-CASE-02` (`OUST`, `ABSTAIN`) — Retains Failure:** Role B emitted `mandatory_rule_evaluation` as unstructured `dict[str, str]` prose (`"htf_trend_gate": "PASS - ..."`), without structured `{rule_id, status, evidence_ids}` objects. Retaining these unstructured items leaves `entailment_overclaim:completeness` failing honestly (`normalized_entailment_overall = "fail"`).

---

## 3. Case-by-Case Methodological Reasoning Audit (All 6 Raw A02 Submissions)

Audited directly against `owner_sealed_a02/part_a_sealed_key.json` and blinded `inputs/a02_part_a/*.json`, separating **Decision Correctness (`6/6`)**, **Reasoning Accuracy (`6/6` factual/numerical grounding with 1 secondary disqualifier nuance)**, and **Schema Compliance (`0/6` raw / `5/6` normalized)**:

| Case (`Symbol`) | Decision Match | Candle Structure | Zone & Retest Chronology | Rule Application | Entry / Stop Justification | Supporting vs Opposing Evidence & Nuance |
|---|---|---|---|---|---|---|
| **`A02-CASE-01` (`SNDK`)** | Raw: `NO_TRADE`<br>Expected: `NO_TRADE` | **Accurate:** Exact `PAT-FAKEY-1` mother `[219.45, 221.31]`, `3` inside bars, `low=218.64`, `close=221.65`. | **Accurate:** `BZ-1..BZ-4` broken `09-22` before `09-24` pattern; all pattern bars inside zones. | **Accurate:** Correctly enforces active `60m` downtrend (`zone.downtrend`) as hard disqualifier (`NO_TRADE`, not `ABSTAIN`). | **Accurate (`null` on NO_TRADE):** Verified `1.358%` / `1.2065%` (`<=3%`) and `2.206R` to `SZ-1 [228.29, 228.99]` in reference note. | Caught `60m == down` (`238.69->228.99`); explicitly noted `SZ-1` overlaps upper edge of `BZ-3 [212.25, 228.50]` while leaving `BZ-1/2/4` below `SZ-1` (minor nuance: sealed baseline also lists `CONFLICTING_SELLER_INSIDE_BUYER_ZONE` from `BZ-3` overlap). |
| **`A02-CASE-02` (`OUST`)** | Raw: `ABSTAIN`<br>Expected: `ABSTAIN` | **Accurate:** Mother `[47.21, 47.75]`, inside `[47.44, 47.7459]`, low `46.76`, close `47.86`. | **Accurate:** Explicitly separated touched extreme daily `BZ-1 [40.44, 48.8299]` (`17.182%`, broken `06-29`) from untouched narrow `60m` `BZ-2`/`BZ-3` (`min_low=45.39 > 45.22` after `14:30`). | **Accurate reasoning, failed schema:** Correctly ranked `>8%` single-candle extreme ambiguity with 0 disqualifiers as `ABSTAIN`, NOT `NO_TRADE`. | **Accurate:** Verified `2.0733%`/`2.2984%` stops & `5.5R` to `SZ-1 [53.91, 55.33]`; omitted structured `mandatory_rule_evaluation` objects (prose only). | Properly noted `htf_retested=true` & `VOL-1..7` non-peak (`11–21/21`) as non-disqualifying context. |
| **`A02-CASE-03` (`FSLY`)** | Raw: `ENTER`<br>Expected: `ENTER` | **Accurate:** Mother `[28.645, 28.77]`, inside `[28.65, 28.77]`, low `28.405` (`17:45`), close `28.855` (`18:30`). | **Accurate:** `BZ-1 [28.1429, 28.8498]` (`2.45%`) broken `08-11T19:30`, departed `08-12`, `60m` bar held close `28.28 >= 28.1429` despite `27.8727` wick. | **Accurate:** Applied `zone.uptrend`/`sideways` permission, `zone.broken_high`, `pattern.fakey`, `method.stop`, `zone.prior_high`. | **Accurate:** `entry=28.855` (aliased `entry_immediate`), `stop=28.405` (`1.5595%` / `1.2687%`), `target=29.90` (`2.322R >= 2.0R`). | Balanced opposing `60m` wick (`27.8727`) and moderate `VOL-7` (`91,824`, rank `10/21`) against intact `60m` close & R:R without spurious rejection. |
| **`A02-CASE-04` (`NVTS`)** | Raw: `NO_TRADE`<br>Expected: `NO_TRADE` | **Accurate:** Mother `[11.34, 11.425]`, `2` inside bars, sweep `11.28`, close `11.43`. | **Accurate:** Proved `PAT-FAKEY-1` low `11.28` is `+0.40` (`+3.68%`) strictly above highest zone `BZ-1.hi=10.88`. | **Accurate:** Cited BOTH `NO_BROKEN_HIGH_BUYER_ZONE_TOUCHED` (`zone.broken_high`, `zone.buyer`) AND `60m == down` (`zone.downtrend`). | **Accurate (`null`):** Verified `1.3123%`/`1.2691%` & `7.2R` to `SZ-1 [12.51, 12.96]` are insufficient without zone anchor. | Avoided `ABSTAIN` trap despite wide `BZ-1/2/5` (`>8%`) because price never touched ANY zone and `60m` trend is down. |
| **`A02-CASE-05` (`JNJ`)** | Raw: `ABSTAIN`<br>Expected: `ABSTAIN` | **Accurate:** Verified `9` LTF bars `[200.99, 203.192]` with `completed_pattern=null` (`no pattern.fakey`). | **Accurate:** `0` daily + `2` `60m` bars (`<10`), preventing zone detection (`buyer_zones=[]`). | **Accurate:** Enforced `ABSTAIN` precedence over `NO_TRADE` on `<10` HTF bars. | **Accurate (`null`):** Refused intraday drift entry (`method.entry`). | Correctly flagged `8` bullish `15m` bars as unverified drift without HTF zones/patterns. |
| **`A02-CASE-06` (`SPY`)** | Raw: `ENTER`<br>Expected: `ENTER` | **Accurate:** Mother `[765.42, 765.98]`, inside `[765.54, 765.9399]`, sweep `765.39`/`765.17`, close `766.24`. | **Accurate:** `PAT-FAKEY-1` (`08-31T16:45Z–17:45Z`) post-`broken_at` inside narrow `60m` `BZ-1..BZ-4` (`0.172%–0.297%`), floor `764.715 > 764.68`. | **Accurate:** Allowed `daily=sideways, 60m=sideways`, checked post-`broken_at` zone, stop, `>=2.0R`, non-blocking midday volume. | **Accurate:** `entry=766.24`, `stop=765.17` (`0.1396%` / `0.1057%`), `target_1=770.36` (`SZ-1`, `3.85R`). | Noted gap down from `769.34` and `0.4%` est. round-trip cost vs `0.538%` distance to `SZ-1.lo` cleanly as non-blocking management context. |

---

## 4. Compact One-Round Evidence-Packet Interface

Implemented directly on `ReplayFileExchangeHost` ([core/role_b_file_exchange.py](file://~/TradingLab_Master/01_Repository/core/role_b_file_exchange.py)) rather than expanding token budgets (`6M–8M` rejected):

- **`build_compact_evidence_packet(...)`:** Stages a single step-scoped read-only JSON packet (`evidence_packet_s{step}.json`) + charts containing ONLY:
  1. `objective_events` (`events`, `raw_candidates` — zero deterministic `eligible`/`disqualifiers`/reference verdicts),
  2. `symbol` & `cutoff_ms` / `cutoff_iso`,
  3. Bounded `htf` (`daily <= 8` bars, `60m <= 12` bars + `60m` PNG) and `ltf` (`15m <= 12` bars, `5m <= 8` bars + `15m` PNG),
  4. Causal `missing_data_indicators` (`discontinuities` filtered by `gap_start_ms <= cutoff_ms`),
  5. Compact `methodology_excerpts` (`relevant_rules_digest` + `COMPACT_V1_KNOWLEDGE.md`), `portfolio`, `working_memory`, and bounded `additional_evidence_protocol` (`max_charts_per_request <= 4`, `step_index` + `cutoff_ms` validation).
- **`purge_step_artifacts(...)`:** Removes stale `responses/`, `charts/`, `step_state.json`, and prior `evidence_packet_s*.json` before staging every new step, while `_validate_request_file` rejects any stale `step_index` or `cutoff_ms` request.
- **Verification (`$0.00`, zero LLM calls):**
  - `test_compact_evidence_packet_stale_purge_and_leak_prevention` in [core/test_role_b_file_exchange.py](file://~/TradingLab_Master/01_Repository/core/test_role_b_file_exchange.py) verified stale cleanup, future-gap exclusion, banned-key fail-closed error (`validate_compact_packet_safety`), and stale `step_index` rejection.
  - Development synthetic fakey packet generation produced **`10,050` bytes (`~2,512` estimated packet JSON tokens)** across `daily`, `60m`, `15m`, `5m` + `60m`/`15m` PNGs (`safe: True`).

---

## 5. Verification Ledger (Run After All Edits, `$0.00`)

- `core` (`unittest discover -s core`): **`33` run — `32` OK, `1` skipped** (nested Seatbelt profile inside already-sandboxed shell; includes new normalizer & compact-packet tests).
- `practice` (`unittest discover -s practice`): **`40/40` OK**.
- `research/remediation` (`unittest discover -s research/remediation`): **`5/5` OK**.
- `runtime` (`unittest discover -s runtime`): **`295` run — `291` OK, `4` skipped** (optional private archives absent).
- `terminal` (`unittest discover -s terminal`): **`54/54` OK** (run unsandboxed for `test_http_acceptance.py`).

---

## 6. Operational Recommendation

**Can Antigravity (current `ConversationService` / `gemini-4-hydrogen-tiered-xhigh`) meet our operational requirements?**
- **NO for continuous intraday Part B multi-round loops under strict `<=120s`, `<=12` tools, `<=4,000` generated tokens, `<=50,000` new input tokens:** Antigravity's platform exposes **zero** API parameters to cap `max_output_tokens`, `max_input_tokens`, or `tool_calls`, automatically injects internal reasoning (`13.7k–38k` output tokens/turn) + `~11.5k` harness tokens multiplied over file-read steps (`57k–189k` new input/turn).
- **CONDITIONAL YES only for isolated single-turn / event-driven supervisory evaluation on pre-built compact evidence packets** (where per-turn budgets are calibrated honestly to observable platform floors — e.g., `~25k–40k` thinking+output and `~60k–90k` single-turn input+harness — OR once the platform provides hard non-thinking `max_tokens` parameters). Until then, **stateless HTTP inference backends** (where `max_tokens`, `max_input_tokens`, and single-shot prompts are deterministically enforceable pre-request) remain strictly superior for continuous bounded intraday loops, with Antigravity serving as Principal Systems Engineer and selective audit supervisor.

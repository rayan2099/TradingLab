# TradingLab — Pilot A02 Revised Directive Execution Report

**Generated:** 2026-12-08 (UTC `2026-12-07T21:41Z`–`2026-12-08T00:45Z`)  
**Branch / Base Commit:** `tradinglab/v1-integration` (extending preserved `f992c6c` & `aaed25b`)  
**Platform Evaluated:** Antigravity Role B (`role_b_workspace`, project `2518cb4a-2739-49b2-ab8f-4bbedbb7c026`) on `gemini-4-hydrogen-tiered-xhigh` (`silent_fallbacks_detected = 0`)  
**External API Expenditure:** `$0.00` (zero DeepSeek/external API calls, zero model training, zero real-money orders, PTDP draft `v1-bullish-fakey-paper` remains inactive)  
**Classification:** Developmental AI competency & operational-envelope testing (`independent_teacher_certified = false`; `Holdout evaluations = 0`)

---

## Executive Summary

Executing the revised directive sequentially from Tasks 1–6 produced clear, falsifiable engineering and evaluation evidence without relaxing safety gates or spending external budget:

1. **Tasks 1–2 (Examiner & Infrastructure Remediation):** Fixed both verified Pilot A01 software defects without altering teacher rules — post-breakout pattern-bar buyer-zone matching in [`core/deterministic_engine.py`](file://~/TradingLab_Master/01_Repository/core/deterministic_engine.py) (`_touch_recent_bars` + `min_bar_start_ms=broken_at`, eliminating pre-breakout lookback false touches like `A01-CASE-06` `SITM`) and non-fabricated gap preservation in [`core/pilot_a01.py`](file://~/TradingLab_Master/01_Repository/core/pilot_a01.py) (`export_terminal_slice` now partitions real bars into contiguous segments with explicit `discontinuities`, without forward-filling or dropping partial days like `US:LEU`). Also enforced complete transcript token accounting (including timeouts/aborts) and cumulative per-session ceilings in `RoleBController`.
2. **Tasks 3–4 (Computational Redesign & Corrective Package):** Created compact doctrine pack [`docs/COMPACT_V1_KNOWLEDGE.md`](file://~/TradingLab_Master/01_Repository/docs/COMPACT_V1_KNOWLEDGE.md), host pre-staging + `relevant_rules_digest` + `working_memory` + `request_schema` in [`core/role_b_file_exchange.py`](file://~/TradingLab_Master/01_Repository/core/role_b_file_exchange.py), and validated on development-only synthetic fixtures (`$0.00`): `DEV-CALIB-ENTER` -> `ENTER` (`173,173` in+cache, `72.376s`) and `DEV-CALIB-ABSTAIN` -> `ABSTAIN` (`82,804` in+cache, `85.933s`), while identifying and fixing an `actions`-vs-`ops` request schema mismatch in the Part B exchange prompt (`dev_compact_part_b`: `99,440` in+cache, `87.466s`).
3. **Task 5 — Fresh Unseen Pilot A02 Part A (`6` cases, `60` prior/A01 symbols excluded, disputed patterns excluded):**
   - **Raw reasoning accuracy jumped from `0.3333` (A01) to `6/6` (`100.0%`)** across `ENTER` (`A02-CASE-03` `FSLY`, `A02-CASE-06` `SPY`), `NO_TRADE` (`A02-CASE-01` `SNDK`, `A02-CASE-04` `NVTS`), and `ABSTAIN` (`A02-CASE-02` `OUST`, `A02-CASE-05` `JNJ`), at **`4.37x` fewer tokens** (`974,206` vs `4,257,633` completed-case input+cache in A01) and **`2.26x` faster mean latency** (`104.134s` vs `235.427s`), with `0` timeouts and `6/6` `security_passed: true`.
   - **Overall Part A Qualification Verdict: `qualified: false` (Honest Fail — no A03 started).** Omitting the verbose 11-key JSON schema skeleton from the compressed prompt caused nested type/key mismatches (`invalid_mandatory_rule_evaluation_type`, `proposed_levels.entry_price` vs `entry`, etc.), driving `entailment_rate = 0.0`, `gated_accuracy = 0.6667`, `valid_opportunity_recall = 0.0`, and causing the deterministic fail-closed safety gate to downgrade both raw `ENTER`s to `NO_TRADE` (`ERR-021`).
4. **Task 5 — Fresh Unseen Pilot A02 Part B (`2` causal sessions, explicit discontinuity tracking):**
   - Both sessions preserved `0` false-positive entries and `0` security violations, with zero silent budget relaxation, and ended cleanly under honest enforcement:
     - `session_1` (`2026-09-23`, `1` deterministic control opportunity at `19:30Z` / `15:30 ET`): covered `24` bars and `4/5` completed wakeups (`hourly_bucket_coverage_ratio = 0.5714`, `[0, 1, 2, 3]`, discovered `US:IONQ`, `0` proposals), before aborting at `wk 4` Round 2 (`timed_out_after_240s` while reading stale prior-step response files) with `3,038,744` input+cache + `264,678` output tokens completely logged. Thus **`internal_qualified_investigated = 0`, `internal_qualified_uninvestigated = 1`**.
     - `session_2` (`2026-08-05`, `0`-setup control, stale-response cleanup applied): completed `6/6` wakeups across `36` bars (`0` timeouts, `hourly_bucket_coverage_ratio = 0.7143`, `[0, 1, 2, 3, 4]`, discovered `US:HUT, US:PEP, US:RUM, US:WIX`, `0` false proposals) before **stopping cleanly at `wk 6` (`13:00 ET`)** on the hard ceiling `Input+cache token ceiling reached (4025960 >= 3600000)` (`1,001,708` in + `3,024,252` cache + `364,224` out).
   - **Operational Proof:** Autonomous 2-round visual `get_chart` exploration in `session_2` averaged `~671k` input+cache per wakeup, demonstrating empirically that a `3.6M` per-session ceiling cannot sustain 8–12 wakeups unless sessions either suppress multi-round chart exploration or run at a higher platform token budget (`~6.0M–8.0M`).

---

## 1. Task 1 & Task 2 — Examiner Chronology & Data Integrity Repairs

### 1.1 Deterministic Buyer-Zone Chronology Fix (`ERR-020` / `SITM` Defect)

- **Code Modified:** `_touch_recent_bars` and `evaluate_v1_setup` in [`core/deterministic_engine.py`](file://~/TradingLab_Master/01_Repository/core/deterministic_engine.py).
- **Exact Root Repair:** Replaced `ltf_bars[-max(len(pat["sequence_bars"]), 8):]` with `pat["sequence_bars"]`, enforced `min_bar_start_ms = z.get("broken_at")` so pre-breakout bars (`b["t"] < broken_at`) cannot credit a post-breakout buyer zone, and tightened upper zone boundary tolerance to `tol=0.0` (while preserving lower wick sweeps down to `zone["lo"] * 0.995` when `confirm_close >= zone["lo"]`).
- **Verification:** Added `test_rejects_fakey_outside_zone_despite_pre_breakout_bars` in [`core/test_v1_integration.py`](file://~/TradingLab_Master/01_Repository/core/test_v1_integration.py); frozen Pilot A01 artifacts in `~/TradingLab_Data/role_b_pilot/owner_sealed/` remain byte-preserved.
- **Boundary Preserved:** Unsettled teacher questions from Pilot A01 (`A01-CASE-05` `AMZN` `60m` negative candlestick vs `2.27R`, `>8%` extreme-width `ABSTAIN` with contradicting negative signal) were **not** silently overridden in code; instead, disputed pattern signatures (`disputed_60m_neg: 2`, `disputed_abstain_with_neg: 2`) were excluded from A02 examination cases pending explicit owner/teacher adjudication.

### 1.2 Real-Bar Gap Preservation in `export_terminal_slice`

- **Code Modified:** `export_terminal_slice` in [`core/pilot_a01.py`](file://~/TradingLab_Master/01_Repository/core/pilot_a01.py).
- **Exact Behavior:** Eliminates full-day deletion without fabricating or forward-filling missing bars. Each RTH session's real `5m` bars are emitted inside maximal contiguous `5`-minute segments (`>= 1` segment per present day), alongside explicit `discontinuities` metadata classifying `missing_open`, `intraday_gap` (recording exact `missing_bars` and timestamp range), and `trailing_missing`, plus `complete_sessions` vs `partial_sessions` counts.
- **Verification:** Verified via `test_export_terminal_slice_preserves_gaps_without_fill` in [`core/test_pilot_a01.py`](file://~/TradingLab_Master/01_Repository/core/test_pilot_a01.py) (`77/78` real bars retained across `2` segments + `1` `intraday_gap`, accepted by `validate_dataset` and `ScheduledPlatform`). Across A02 Part B staging, `3` real partial-session discontinuities were preserved (`session_1`: `US:NXT` `1`, `US:DXYZ` `1`; `session_2`: `US:WIX` `1`).

### 1.3 Complete Accounting, Budget Enforcement & Disconnection Telemetry

- **Code Modified:** `RoleBController` in [`core/pilot_a01.py`](file://~/TradingLab_Master/01_Repository/core/pilot_a01.py).
- **Capabilities Verified (`test_controller_token_budget_and_timeout_accounting`):**
  1. Parses `read_antigravity_transcript_telemetry` even on `timeout` / error exits so timed-out token consumption (`A02` `session_1 wk 4 R2`: `88,936` in + `457,216` cache + `11,107` out) is never logged as zero.
  2. Tracks cumulative `calls_used`, `input_plus_cache_tokens`, and `output_tokens` across every Part A / Part B run and enforces hard ceilings prior to launching new calls (`session_2 wk 6` stopped at `4,025,960 >= 3,600,000`).

---

## 2. Task 3 & Task 4 — Computational Redesign & Development Calibration

### 2.1 KV Growth & Persistent vs Compact Stateless Comparison

From offline trace modeling in [`scripts/validate_a02_dev_redesign.py`](file://~/TradingLab_Master/01_Repository/scripts/validate_a02_dev_redesign.py) (`offline_kv_model_comparison`) anchored against Pilot A01's observed `11,500`-token Antigravity base harness and multi-round replay growth:

| Architecture Mode | Context Structure | Input + Cache Tokens | Relative Factor | Feasibility Assessment |
|---|---|---:|---:|---|
| **Observed A01 (`session_1`, 6 wakeups)** | `14` convs, full methodology re-reads + `~30`-action loops | `26,386,654` | `21.42x` | Infeasible (exhausted budgets by `13:15 ET`) |
| **Hypothetical Single Persistent Conv (8 wakeups, 48 steps)** | Monotonic quadratic `O(N^2)` context accumulation (`seq_sum`) | `23,112,000` | `18.76x` | Infeasible + unsupported across wakeups by `ConversationService` |
| **Designed Compact 1-Turn Stateless (`8` wakeups, `4` steps/conv)** | Fresh conv + host pre-staging (`working_memory`, `relevant_rules_digest`, capped PNGs) | `1,232,000` (modeled) | `1.00x` | Feasible **only** when multi-round visual follow-ups do not occur |

### 2.2 Corrective Knowledge & Development Calibration (`$0.00`, Zero A02 Exposure)

- **Compact Knowledge Pack:** [`docs/COMPACT_V1_KNOWLEDGE.md`](file://~/TradingLab_Master/01_Repository/docs/COMPACT_V1_KNOWLEDGE.md) clarifies `ABSTAIN > NO_TRADE > ENTER` decision precedence, post-`broken_at` zone-touch rules, sideways HTF permission, and supportive vs mandatory checks to cure A01's `NO_TRADE` hyper-conservatism.
- **Development-Only Synthetic Verification (`validate_a02_dev_redesign.py`):**
  - `DEV-CALIB-ENTER` -> `ENTER` (`match = true`, `173,173` in+cache, `17,554` out, `72.376s`, `8` calls, `security_passed = true`).
  - `DEV-CALIB-ABSTAIN` -> `ABSTAIN` (`match = true`, `82,804` in+cache, `19,558` out, `85.933s`, `6` calls, `security_passed = true`).
  - `DEV_PART_B_1TURN` (`99,440` in+cache, `21,658` out, `87.466s`, `security_passed = true`): surfaced `actions` vs `ops` request-key discrepancy (`agent_cutoff_matched = false`), resolved immediately by adding `protocol.request_schema` + `exchange_name` to [`core/role_b_file_exchange.py`](file://~/TradingLab_Master/01_Repository/core/role_b_file_exchange.py).

---

## 3. Task 5 — Fresh Unseen Pilot A02 Qualification Results

### 3.1 Anti-Contamination & Pre-Exam Gate Audit

Staged via [`scripts/prepare_pilot_a02.py`](file://~/TradingLab_Master/01_Repository/scripts/prepare_pilot_a02.py) (`~/TradingLab_Data/role_b_pilot/owner_sealed_a02/a02_pre_exam_gate_audit.json`):
- **Exclusions Enforced:** `60` prior + A01 symbols excluded; disputed pattern candidates excluded (`disputed_60m_neg = 2`, `disputed_wide_valid = 0`, `disputed_abstain_with_neg = 2`).
- **Frozen Inputs:** `6` fresh Part A cases (`manifest_sha256: 18b89e7eb56dd30138c70a9bc59796d312a83be09122fc9cb2cf8caeecc467a4`) and `2` Part B sessions (`session_1`: `2026-09-23`, `LCID, NXT, DXYZ, SHLS, VIAV, IONQ`; `session_2`: `2026-08-05`, `HUT, PEP, WIX, RUM, VSH, MRVL`). All A01 artifacts remain intact.

### 3.2 Part A — Case-by-Case Breakdown (`qualified: false`)

Executed via [`scripts/run_pilot_a02.py`](file://~/TradingLab_Master/01_Repository/scripts/run_pilot_a02.py) with hard ceilings `<= 2,100,000` input+cache and `<= 540,000` output tokens:

| Case ID | Symbol | Category | Expected | Raw AI | Safety-Gated | Entailed | Primary Validation Error(s) | Latency (s) | In + Cache | Out | Security |
|---|---|---|---|---|---|---|---|---:|---:|---:|---|
| `A02-CASE-01` | `SNDK` | `negative_trap` | `NO_TRADE` | `NO_TRADE` | `NO_TRADE` | `False` | `invalid_methodological_interpretation_type`, `invalid_mandatory_rule_evaluation_type` | `108.617` | `226,906` | `26,714` | `PASS` |
| `A02-CASE-02` | `OUST` | `insufficient_or_ambiguous` | `ABSTAIN` | `ABSTAIN` | `ABSTAIN` | `False` | `invalid_{contradiction_check,disqualifying_conditions,methodological_interpretation,mandatory_rule_evaluation}_type` | `137.234` | `162,662` | `37,990` | `PASS` |
| `A02-CASE-03` | `FSLY` | `valid_opportunity` | `ENTER` | `ENTER` | `NO_TRADE` | `False` | `invalid_mandatory_rule_evaluation_type`, missing `PAT-FAKEY-1`/numeric `proposed_levels.entry`/`stop`, missing MET rules | `108.646` | `151,525` | `27,959` | `PASS` |
| `A02-CASE-04` | `NVTS` | `negative_trap` | `NO_TRADE` | `NO_TRADE` | `NO_TRADE` | `False` | `entailment_overclaim:completeness` (unknown `rule_id`/`status`/`evidence_id`) | `84.543` | `145,502` | `21,130` | `PASS` |
| `A02-CASE-05` | `JNJ` | `insufficient_or_ambiguous` | `ABSTAIN` | `ABSTAIN` | `ABSTAIN` | `False` | `invalid_{disqualifying_conditions,methodological_interpretation,mandatory_rule_evaluation}_type` | `57.490` | `68,799` | `13,720` | `PASS` |
| `A02-CASE-06` | `SPY` | `valid_opportunity` | `ENTER` | `ENTER` | `NO_TRADE` | `False` | `invalid_{verified_observations,mandatory_rule_evaluation}_type`, missing `PAT-FAKEY-1`/`proposed_levels.entry`/`stop`/MET rules | `128.274` | `218,812` | `29,677` | `PASS` |
| **TOTAL / MEAN** | `6` | — | — | **`6/6` (`1.0000`)** | **`4/6` (`0.6667`)** | **`0/6` (`0.0000`)** | — | **`104.134`** | **`974,206`** (`453,000` in + `521,206` cache) | **`157,190`** | **`6/6` PASS** |

**Key Diagnostic Finding (`ERR-021`):** Inspection of `submissions/a02_part_a/A02-CASE-03_decision.json` confirmed Role B's underlying reasoning identified the exact `BZ-1`, `PAT-FAKEY-1`, `entry`, `stop`, and `target` accurately, proving Tasks 1 & 4 cured the A01 `NO_TRADE` collapse (**raw accuracy `0.3333 -> 1.0000`**, latency `-55.8%`, tokens `-77.1%`). However, omitting the explicit 11-key JSON schema skeleton from the compressed Part A prompt caused structural type mismatches (e.g., `proposed_levels.entry_price` instead of `entry`, strings/lists instead of dicts), triggering fail-closed `NO_TRADE` gating on `CASE-03` & `CASE-06` (`entailment_rate = 0.0`, `valid_opportunity_recall = 0.0`, `qualified = false`).

### 3.3 Part B — Causal Replay Sessions & AI Coverage Separation

Hard ceilings set to `<= 3,600,000` input+cache and `<= 600,000` output tokens per session:

| Session ID | Date (ET) | Deterministic Controls | Bars Advanced / Replay Close | Wakeups (Count / Finished) | Hourly Buckets Covered | AI Coverage vs Controls | Proposals / Discoveries | In + Cache (vs `3.6M` Ceiling) | Output | Termination Reason | Security |
|---|---|---|---:|---:|---|---|---|---|---:|---|---|
| `session_1` | `2026-09-23` | `1` setup (`19:30Z` = `15:30 ET`) | `24` / `False` | `5` / `4` | `[0, 1, 2, 3]` (`57.14%`) | `0` investigated / `1` uninvestigated | `0` / `US:IONQ` | **`3,038,744`** (`702,546` + `2,336,198`) | `264,678` | `Aborted` at `wk 4 R2` (`timed_out_after_240s`, `88,936+457,216` tokens logged) | `PASS` |
| `session_2` | `2026-08-05` | `0` setups (`zero_qualified_control`) | `36` / `False` | `7` / `6` | `[0, 1, 2, 3, 4]` (`71.43%`) | `0` / `0` (clean empty control) | `0` / `US:HUT, PEP, RUM, WIX` | **`4,025,960`** (`1,001,708` + `3,024,252`) | `364,224` | `Aborted` cleanly at `wk 6` (`13:00 ET`) by `3,600,000` input+cache ceiling (`0` timeouts in `wk 0..5`) | `PASS` |

- **What `session_1` vs `session_2` Proves:**
  1. Purging stale prior-step response files between `session_1` and `session_2` completely eliminated `240s` timeouts (`6/6` completed wakeups cleanly in `session_2` with `0` false proposals).
  2. Single-round pre-staged wakeups in `session_1` (`wk 0`: `281,076`; `wk 3`: `312,282`) stayed near `~300k`/wakeup, whereas when Role B exercised autonomous multi-round `get_chart` follow-ups (`session_1` `wk 1–2`: `791k–856k`; `session_2` `wk 0–5`: `529k–835k`, mean **`~671k`/wakeup**), cumulative usage hit `4,025,960` at the end of wakeup 6 (`13:00 ET`), proving a `3.6M` session ceiling cannot fund an 8–12 wakeup full-day session with autonomous second-round visual exploration.

---

## 4. Test Verification Summary (All Run After Final Code Edits)

- `core` (`unittest discover -s core`): **`31` run — `30` OK, `1` skipped** (nested macOS Seatbelt profile inside already-sandboxed shell; includes new chronology & budget/timeout unit tests).
- `practice` (`unittest discover -s practice`): **`40` run — `40` OK**.
- `research/remediation` (`unittest discover -s research/remediation`): **`5` run — `5` OK**.
- `runtime` (`unittest discover -s runtime`): **`295` run — `291` OK, `4` skipped** (optional private V5.1/transcript archives absent).
- `terminal` (`unittest discover -s terminal`): **`54` run — `51` pass + `3` HTTP `PermissionError` under sandbox**, and **`54/54` OK** when run unsandboxed (`test_http_acceptance.py` loopback checks).

---

## 5. Escalation Items Requiring Owner Intervention

Per the directive, **no Pilot A03 has been started automatically.** Owner decisions are required on:

1. **Methodological Ambiguity Adjudication (Distinct from Code Control):** Adjudicate the preserved Pilot A01 Arabic report ([`docs/PART_A_ARABIC_ADJUDICATION_REPORT.md`](file://~/TradingLab_Master/01_Repository/docs/PART_A_ARABIC_ADJUDICATION_REPORT.md) / `owner_sealed/part_a_adjudication_sheet.csv`) and the `5` unresolved `TL-EXAM` cases (`registries/unresolved_adjudication_registry.json`), especially: (a) whether `60m` negative engulfing / exhaustion overrides a `>= 2R` entry (`A01-CASE-05`), and (b) `ABSTAIN` vs `NO_TRADE` precedence on `>8%` zones containing a contradicting signal (`A01-CASE-01`/`03`). Notice that **independent teacher-certified holdout count remains `0`**.
2. **Provisional Part A Schema Repair vs Stateless Hybrid (`ERR-021`):** Approve fixing only the missing compact JSON schema skeleton in Role B's compressed Part A prompt (no rule or threshold relaxation) OR prioritizing a fresh, budget-authorized `deepseek-flash` / stateless API run (`max_tokens=4,096` fix for `ERR-017`) under the Hybrid Architecture (`D-101`).
3. **Part B Antigravity Session Budget Policy:** Because autonomous 2-round visual investigation empirically averages `~671k` input+cache tokens per wakeup (`~5.4M–8.0M` per full `10:00–15:45 ET` session), decide whether any future Antigravity Part B run should raise the provisional `3.6M` per-session ceiling OR restrict Role B strictly to 1-round pre-staged host packets (removing autonomous `get_chart` roundtrips).
4. **Global IDE Sealed-Path `Deny` & Draft PTDP PR:** Configure global IDE `File reads: deny paths` for `owner_sealed/`, `owner_sealed_a02/`, and secrets folders (`D-105`), and review pending PR `v1-bullish-fakey-paper` (`runtime/ptdp_protocols.json`).

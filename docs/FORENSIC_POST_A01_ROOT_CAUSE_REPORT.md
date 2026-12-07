---
tags: [tradinglab, forensic, root-cause, pilot-a01, deepseek, inkling]
date: 2026-12-07
status: OFFLINE_FORENSIC_AUDIT_ZERO_SPEND
---
# TradingLab — Post-A01 Forensic Root-Cause Investigation

> **Scope & Compliance:** Purely offline forensic investigation preserving commit `f992c6c`, all Pilot A01 artifacts, transcripts, `core/role_b_file_exchange.py`, and security controls. Additional external expenditure: **`$0.00`**. Zero new model calls, zero training, zero benchmark expansion, zero weakening of PTDP/risk controls, and zero silent edits to reference labels or frozen criteria.

---

## Executive Root-Cause Verdict

Our AI systems did **not** fail repeatedly for a single simple reason such as "the model lacks intelligence." Forensic reconstruction across Pilot A01 transcripts, causal journals, deterministic source code, DeepSeek Dev Exam #1, and Inkling traces isolates **three distinct, compounding failure mechanisms**:

1. **Unvalidated / Defective Reference Controls & Ambiguous Decision Precedence (Evaluation Artifacts):** On Pilot A01 Part A (`2/6`), `0` errors came from perception skips, schema hallucinations, or negative traps (`entailment_rate = 1.0`, `trap_FP = 0`). Instead, `1` "miss" (`A01-CASE-06` `SITM`) exposed a verified deterministic lookback bug ([deterministic_engine.py#L453](file://~/TradingLab_Master/01_Repository/core/deterministic_engine.py#L453) matching pre-breakout bars while `PAT-FAKEY-1` formed strictly above `BZ-1.hi`), `1` "miss" (`A01-CASE-05` `AMZN`) reflected genuine discretionary methodological tension (`60m` bearish engulfing + `+$0.01` marginal close + `0.645%` room to `SZ-1` vs deterministic `2.27R`), and `2` "misses" (`CASE-01`, `CASE-03`) reflected `NO_TRADE` vs `ABSTAIN` precedence ambiguity when both `>8%` zone width and active `60m` disqualifiers co-occur.
2. **Controller & Data-Slicing Bugs Masquerading as Trading Misses (Software):** On Pilot A01 Part B, **both** internal `session_1` opportunities (`US:LEU` at `14:45 ET` & `15:30 ET`) were physically dropped from `session_1_manifest.json` (`LEU.json` had `day_rows = 0` on `2026-08-26`) by `export_terminal_slice` ([pilot_a01.py#L132-135](file://~/TradingLab_Master/01_Repository/core/pilot_a01.py#L132-L135)), **and** the controller exhausted `max_wakeups = 6` by `13:15 ET`. Similarly, `~56.8M` total input+cache tokens and both `360s` timeouts (`A01-CASE-03`, `session_2` `322b53db`) were heavily amplified by launching `37` fresh Antigravity conversations (re-reading `CANDLES_VOLUME_RULES.md`/`COURSE_RULE_REGISTRY_V08.json` `135` times) and allowing `30`-action PNG batches inside sequential agentic tool loops.
3. **Genuine Methodological & Configuration Limits Across Models:** Even cleanly formatted `deepseek-flash` hit `1,200`-token output truncation (`0/30` parsed in `ERR-017`) and showed a `55.6%` (`61.1%` for `deepseek-v4-pro`) Stage B rule-mapping ceiling on B001; Inkling `G1` had delimiter/truncation failures; and Antigravity `gemini-4-hydrogen-tiered-xhigh` displayed strong visual reading paired with severe **risk-averse `NO_TRADE` bias** (`6/6` in Part A) and `160–361s` per-turn latency.

---

## Task 1 — Forensic Failure Analysis (Pilot A01 Part A & Part B)

### 1.1 Part A Case-by-Case Reconstruction (`A01-CASE-01..06`)

All `6` cases ran on `gemini-4-hydrogen-tiered-xhigh` (`0` silent fallbacks, `6/6` `security_passed: true`). Every invocation read the case JSON, `CANDLES_VOLUME_RULES.md`, `COURSE_RULE_REGISTRY_V08.json`, and all `3` PNGs (`15m`, `60m`, `daily`).

| Case (Sym) | Cutoff Data & Charts Inspected | Rules Evaluated (`sub`) | AI Interpretation of Candles/Zones | Raw -> Gated Decision | Expected (Control) | Independent Classification |
|---|---|---|---|---|---|---|
| `A01-CASE-01` (`NN`) | `126d`, `76x60m`, `329x15m`; `15m/60m/daily` PNGs read; `BZ-1` `19.41..21.31` (`8.916%`), `PAT-FAKEY-1` `20.60..20.95` (`stop=1.67%`) | `13` rules (`CANDLES_VOLUME_RULES.md` + `COURSE_RULE_REGISTRY_V08.json`) | Recognized `BZ-1` `8.916%` extreme width + unfilled gap; visually detected `2026-06-03` `+14.65%` gap-up into `SZ-3..7` followed by `candle.gap_up_sell` & `volume.below` | `NO_TRADE` -> `NO_TRADE` | `ABSTAIN` (`UNRESOLVED_EXTREME_ZONE_AMBIGUITY`, `disq=[]`) | **8. Reference-label ambiguity** + **3. Methodological application (`ABSTAIN` vs `NO_TRADE` precedence)** |
| `A01-CASE-02` (`EQPT`) | `BZ=[]`, `SZ-1` `16.825..17.16`, `PAT` `stop=3.3236%`; 3 PNGs read | `9` rules | Identified missing HTF BZ, downtrend, `SZ-1` overlap, `3.3236% > 3%` stop | `NO_TRADE` -> `NO_TRADE` | `NO_TRADE` (`EXECUTION_STOP_RISK_GT_3.0PCT`) | **Match (Correct Rejection)** |
| `A01-CASE-03` (`WULF`) | `186d`, `438x60m`, `1896x15m`; 3 PNGs read; `BZ-1` `14.745..16.06` (`8.188%`, `retested=True`), `PAT` `15.12..15.385` | `10+` rules | Identified `8.188%` wide bearish-candle zone + `08-21` upper-wick `volume.below` + `08-28` broken low + highs broken before low inside `PAT`; hit `360.241s` timeout right after writing/editing valid JSON | `NO_TRADE` -> `NO_TRADE` (`status=timeout`) | `ABSTAIN` (`UNRESOLVED_EXTREME_ZONE_AMBIGUITY`, `disq=[]`) | **8. Reference-label ambiguity** + **3. Methodological application** + **7. Execution timeout** (`360s` wall-clock right after JSON write) |
| `A01-CASE-04` (`SERV`) | 3 PNGs read; `SZ` inside entry, `<2R` | `11` rules | Identified entry inside active seller zone & compressed clearance | `NO_TRADE` -> `NO_TRADE` | `NO_TRADE` (`HTF_NEGATIVITY_PRESENT`) | **Match (Correct Rejection)** |
| `A01-CASE-05` (`AMZN`) | `186d`, `1120x60m`, `4855x15m`; 3 PNGs read; `BZ-1` `248.0..258.08` (`3.907%`), `SZ-1` `259.07..261.12` (`+0.645%`, `2.274R`), `confirm=257.41 > 257.40` | `15` rules | Identified `sideways` HTF with 4 lower daily lows, same-day `13:30 60m` false break + bearish engulfing + `volume.below` at `SZ-1`, repeated `BZ-1` visits, weak `VOL-7` (`16/21`), marginal `+$0.01` close, & `0.4%` cost vs `0.645%` room | `NO_TRADE` -> `NO_TRADE` | `ENTER` (`v1_bullish_fakey_qualified`) | **8. Reference-label ambiguity** (`60m` bearish context & fatigue vs deterministic `2R` rule) + **3. Potential hyper-conservatism** |
| `A01-CASE-06` (`SITM`) | `143d`, `179x60m`, `774x15m`; 3 PNGs read; `BZ-1` `673.1..690.0` (`broken_at=17:30Z`, `htf_retested=False`); `PAT` `17:30..18:30Z`, `observed_low=698.01` | `12` rules | Identified `PAT-FAKEY-1` formed strictly **above** `690.0` (`698.01 > 690.0`) with `htf_retested=False`; rejected `PATTERN_OUTSIDE_UNRETESTED_BUYER_ZONE` | `NO_TRADE` -> `NO_TRADE` | `ENTER` (`v1_bullish_fakey_qualified`) | **8. Reference-label / deterministic bug (`deterministic_engine.py#L453`)** — NOT an AI failure |

**Note:** Perception (`1`), Knowledge (`2`), Evidence Retrieval (`4`), Investigation (`5`), and Output/Schema (`6`) were **not** the cause of any Part A error (`0` missed PNGs, `1.0` schema/citation entailment).

### 1.2 Part B Forensic Coverage & Missed Opportunities (`session_1..3`)

| Session (`Date ET`) | Control Counts | Replay Scope & Wakeups | Missed Internal Opportunities & Exact Evidence | Did AI Get an Opportunity? | Failure Classification |
|---|---|---|---|---|---|
| `session_1` (`2026-08-26`) | `internal_qualified_count=2` | `72/72` bars (`10:00..16:00 ET`), `6/6` wakeups (`10:00..13:15 ET`), `0` proposals, `security_passed=true` | `prepare_pilot_a01.py` pre-scan (`sip_dir_to_causal` on `15m.json`/`daily.json`) found `2` `QUALIFIED` `US:LEU` setups at **`14:45 ET` (`1787769900000`)** & **`15:30 ET` (`1787772600000`)**. However, `LEU.json` in `session_1_manifest.json` had **`target_day_present = False` (`0` rows on `2026-08-26`, `last_sess=2026-08-25`)** because `export_terminal_slice` ([pilot_a01.py#L132-135](file://~/TradingLab_Master/01_Repository/core/pilot_a01.py#L132-L135)) dropped any day missing a single 5m bar. Role B accurately detected the missing `2026-08-26` bars and emitted `ABSTAIN` on `US:LEU`. | **NO.** (1) `US:LEU` `2026-08-26` bars were absent from the manifest feed; (2) `max_wakeups=6` expired at **`13:15 ET`** before `14:45`/`15:30 ET`. | **7. Infrastructure/export bug** (`export_terminal_slice` contiguous-day filter) + **9. Budget/coverage limit** (`max_wakeups` spent before afternoon). **NOT a reasoning failure.** |
| `session_2` (`2026-09-10`) | `zero_qualified_control=true` | `12` bars (`10:00..11:00 ET`), `2` wakeups, `0` proposals, `aborted=true` | Wakeup 2 Round 2 (`322b53db`) queued `30` actions -> `46` sequential reads -> `timed_out_after_360s`. Also `US:CDNL` had `target_day_present=False` (`last_sess=2026-09-02`). Zero false trades prior to abort. | Aborted at `11:00 ET` before remaining `60` bars. | **7. Infrastructure/controller timeout** (`30`-action PNG batch under `360s` bound) + **`export_terminal_slice` missing day (`US:CDNL`)**. |
| `session_3` (`2026-08-12`) | `zero_qualified_control=true` | `72/72` bars (`10:00..16:00 ET`), `5` wakeups (`10:00..14:00 ET`), `0` proposals | Zero false trades (`wait` on `US:EOSE/JPM/TXG`, `reject` on `PURR/SOC`, `abstain` on stale `US:SWMR` `last_sess=2026-07-21`). `wk 3` R2 failed host budget check (`27 + 7 = 34 > 32`). | Yes on `10:00..14:00 ET` (`0` setups missed); no afternoon wakeups after `14:00 ET`. | **9. Action-budget overrun on `wk 3` R2 (`34 > 32`)** + `export_terminal_slice` missing day (`US:SWMR`). |

---

## Task 2 — Reference Integrity & Arabic Adjudication Report

Prepared the standalone Arabic report at [PART_A_ARABIC_ADJUDICATION_REPORT.md](file://~/TradingLab_Master/01_Repository/docs/PART_A_ARABIC_ADJUDICATION_REPORT.md) with all `12` PNG chart links (`A01-CASE-01, 03, 05, 06`), verbatim Arabic rule citations from [CANDLES_VOLUME_RULES.md](file://~/TradingLab_Master/01_Repository/docs/CANDLES_VOLUME_RULES.md), exact discrepancies, and **5 concrete teacher/owner questions**:
- **`A01-CASE-06` (`SITM`) Code Finding:** `core/deterministic_engine.py#L453` uses `recent_ltf = ltf_bars[-max(len(pat["sequence_bars"]), 8):]`, pulling `16:30 UTC` (`low=684.98`) **before** `BZ-1` (`673.1..690.0`) broke at `17:30 UTC` while `PAT-FAKEY-1` (`17:30..18:30`, `low=698.01`) formed entirely above `690.0` (`htf_retested=False`). Preserved untouched per frozen-criteria rules pending teacher Q6-أ / Q6-ب.
- **`A01-CASE-05` (`AMZN`) Context Conflict:** Escalated `13:30 UTC 60m` false breakout + bearish engulfing + `volume.below` inside the same day, 4 prior `BZ-1` visits (`g#17014`), and `+0.01$`/`0.645%` clearance to `SZ-1` (`2.274R` gross) for teacher Q5-أ / Q5-ب.
- **`A01-CASE-01` / `CASE-03` (`ABSTAIN` vs `NO_TRADE` Precedence):** Escalated Q1/3-أ on whether active `60m` negativity inside an extreme-width (`>8%`) zone requires `NO_TRADE` or `ABSTAIN`.

---

## Task 3 — Computational & Token Audit (`$0.00` Antigravity Measurements)

Directly extracted across all `37` Role B conversation transcripts (`brain/*/.system_generated/logs/transcript.jsonl`):

| Phase | Convs | Prompt In | Cache Read | Output | Total In+Cache | Cache Hit % | `read_file` | Meth Reads | PNG Reads | Bash Calls | Exact Dup Reads |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Task 3 Synthetic (`3` rounds) | `3` | `280,934` | `1,544,511` | `74,184` | `1,825,445` | `84.6%` | `56` | `11` | `24` | `7` | `0` |
| Part A (`6` cases) | `6` | `837,143` | `3,422,185` | `347,108` | `4,259,328` | `80.3%` | `59` | `24` | `18` | `12` | `0` |
| Part B `session_1` | `14` | `2,724,865` | `23,661,789` | `408,004` | `26,386,654` | `89.7%` | `438` | `52` | `184` | `79` | `0` |
| Part B `session_2` | `4` | `919,017` | `5,403,508` | `109,269` | `6,322,525` | `85.5%` | `96` | `14` | `42` | `22` | `0` |
| Part B `session_3` | `10` | `1,827,673` | `16,221,691` | `292,234` | `18,049,364` | `89.9%` | `289` | `34` | `106` | `37` | `0` |
| **Total** | **`37`** | **`6,589,632`** | **`50,253,684`** | **`1,230,799`** | **`56,843,316`** | **`88.4%`** | **`938`** | **`135`** | **`374`** | **`157`** | **`0`** |

### Root Attribution: Platform Intrinsic vs. Controller Design
1. **Repeated Context Ingestion (Controller + Platform):** Antigravity attaches ~`11,445–11,907` system/tool prompt tokens on every fresh conversation (`425k+` uncached overhead across `37` convs). Because `RoleBController.invoke_once` spawned a **brand-new conversation every round and every wakeup**, Role B ingested methodology docs (`CANDLES_VOLUME_RULES.md` + `COURSE_RULE_REGISTRY_V08.json` + `PRE_TRADE_DECISION_PROTOCOL.md`) **`135` times (`135` `read_file` chunks)** and `374` chart PNGs instead of maintaining one session conversation (`send_message`) or compact evidence injection.
2. **Conversation History Growth ($O(N^2)$ Prefix Replay — Platform Intrinsic + Controller Amplifier):** Inside each Antigravity conversation, each sequential tool call appends file chunks/PNG images and replays the full prefix: e.g., `session_1` round `0838abf3` (`21` planner steps) grew from **`11,480` -> `313,735` cached + `2,699` new tokens on step 21**, reaching **`89.9%` cache-read share** (`50.25M` cache reads vs `6.59M` fresh input).
3. **Unnecessary Tool Calls & Redundant Rounds (Controller):** Forced `Round 1 -> Round 2` exchanges doubled conversation starts even on routine updates, while Role B executed **`157` `run_command` shell calls** (mostly ad-hoc `python3` scripts verifying JSON syntax, Arabic character ratios `>=60%`, timestamps, and percentage math) plus `0` exact duplicate-chunk reads (`CANDLES_VOLUME_RULES.md` required 2 chunk reads per fresh conversation because it is `69.8 KB`).
4. **Timeout Accounting Bug (`RoleBController.invoke_once`):** When `A01-CASE-03` (`426530d6`) and `session_2` (`322b53db`) hit `360s`, `part_a_results.json` / `part_b_results.json` logged **`0` tokens**, masking **`181,956` in / `1,266,933` cache / `90,038` out** (`A01-CASE-03`) and **`512,503` in / `1,893,026` cache / `47,445` out** (`322b53db`) actually recorded in `transcript.jsonl`.
5. **Cause of `360s` Timeouts (Controller `30`-Action Batches + Deep Thinking Latency):** Allowing `32` actions/turn let Round 1 render `~21–30` PNGs/charts across 6 stocks, forcing Round 2 into `46–56` sequential `read_file` steps (`303s–361.4s`) on `gemini-4-hydrogen-tiered-xhigh` (`~40k–90k` thinking/output tokens). Wait limits (`max_wakeups=6`) with `2,700s` cooldown also exhausted `session_1` wakeups by `13:15 ET`, sacrificing `13:20..16:00 ET`.

---

## Task 4 — Cross-Experiment Synthesis

| Track / Model | Primary Observed Failure | Model vs. Architecture vs. Exam-Design Separation | Verified Artifact Evidence |
|---|---|---|---|
| **Inkling** (`Inkling-2-Mini:peft:65536:free`) | `3` stop-delimiter failures (`<\|message_model\|>`) + `2` truncations in `73` G1 turns (`68 -> 71` parsed); `B.4` failed; text-only, no live chart perception | **Model** (delimiter/reasoning) + **Architecture** (fixed via `g1_recovery.py` parser) | [g1_recovery.py#L98](file://~/TradingLab_Master/01_Repository/learning/g1_recovery.py#L98), [TL_L005A_COMPETENCY_CONTRACT.md](file://~/TradingLab_Master/01_Repository/learning/TL_L005A_COMPETENCY_CONTRACT.md) |
| **DeepSeek Stage A/B (`B001`)** (`deepseek-flash` / `v4-pro`) | Blind vision disagreed on TF in **`75%`** & symbol in **`45%`** (`5.6%` baseline rule recog.); Stage B w/ facts: `deepseek-flash` **`55.6%`** vs `v4-pro` **`77.8%`**, `~39–44%` rule-mapping deficit | **Model** (`~40%` rule-mapping gap + uncalibrated blind vision) + **Exam Design** (20 `pending` B001 decisions lacked approved review) | [MODEL_BENCHMARKS.md](file://~/TradingLab_Master/01_Repository/MODEL_BENCHMARKS.md), [MODEL_COMPARISON.md](file://~/TradingLab_Master/01_Repository/docs/MODEL_COMPARISON.md) |
| **V5.1 -> V5.3 Loop** (`deepseek-flash`) | Repeated `inspect 15` (`4/6` in V5.1 `ERR-001`), extra keys (`1/6`), `47` rules/`393` pivots (`ERR-005`), existence-only validation (`ERR-006`) | **Architecture** (fixed via V5.2/V5.3 state tracking, repair, relevance & `runtime/entail.py`) | [ERROR_REGISTRY.md#L26-L75](file://~/TradingLab_Master/01_Repository/ERROR_REGISTRY.md#L26-L75) |
| **DeepSeek Dev Exam #1** (`deepseek-flash`, `TL-EXAM-001..030`) | `38/38` truncated mid-JSON at `max_tokens=1,200` (`0/30` parsed, `7/10` scorecards failed, `$0.058077` off-peak / `$0.1404` Peak ledger) | **Exam/Controller Design (`ERR-017`)** — `1,200` output cap could not serialize 11-key bilingual JSON, masking true reasoning quality | [2026-12-07T1025Z_antigravity_deepseek-dev-exam-01.md](file://~/TradingLab_Master/01_Repository/docs/sessions/2026-12-07T1025Z_antigravity_deepseek-dev-exam-01.md) |
| **Pilot A01** (`gemini-4-hydrogen-tiered-xhigh`) | Part A `0.3333` (`6/6` `NO_TRADE`); Part B `0` trades (`US:LEU` missing `2026-08-26` + `13:15 ET` wakeup cap); `56.8M` in+cache tokens | **Exam/Ref Design** (`A01-CASE-06` bug, `CASE-05`/`01`/`03` ambiguity) + **Architecture** (`export_terminal_slice`, wakeup cap, per-round fresh convs) + **Model** (`NO_TRADE` conservatism & latency) | [part_a_results.json](file://~/TradingLab_Data/role_b_pilot/owner_sealed/part_a_results.json), [part_b_results.json](file://~/TradingLab_Data/role_b_pilot/owner_sealed/part_b_results.json) |

**Recurring Root Pattern:** Across every experiment to date, **system-level confounds** (`1,200` output cap, missing session slices, deterministic control bugs, uncertified references) **fired BEFORE pure methodological competence could even be cleanly isolated.** Whenever deterministic code & model telemetry were separated cleanly (`v4-pro` Stage B `77.8%`, `Role B` Part A `1.0` entailment & `0` trap FPs + catching `CASE-06`), the dominant remaining AI weaknesses are **(a) ultra-conservative `NO_TRADE` collapse over `ENTER` & `ABSTAIN`**, and **(b) uncalibrated rule-to-observation mapping (`~61%` recall in `v4-pro`)**.

---

## Task 5 — Minimal Discriminating Next Experiment (Unexecuted, `$0.00` Spent)

### Step 0 (Zero-Cost Gate — `$0.00`): Owner/Teacher Adjudication Before Any Inference
Adjudicate the **`6` existing Part A cases** (`owner_sealed/part_a_adjudication_sheet.csv`) using [PART_A_ARABIC_ADJUDICATION_REPORT.md](file://~/TradingLab_Master/01_Repository/docs/PART_A_ARABIC_ADJUDICATION_REPORT.md). This immediately yields **teacher-certified ground truth (`independent_teacher_certified = true`)** on `A01-CASE-01..06` at **`$0.00` cost** and tests without running inference whether Role B's true error is `NO_TRADE` hyper-conservatism vs flawed deterministic controls on `CASE-06`/`CASE-05`.

### Step 1 (Single-Variable Inference Experiment — Requires Separate Budget Authorization): Uncap Output Truncation on Frozen `TL-EXAM-001..030`
- **Isolated Hypothesis ($H_1$):** Eliminating `ERR-017` output truncation (`max_output_tokens_per_request: 1,200 -> 4,096`) on the **identical stateless `deepseek-flash` single-call architecture, identical prompt, and identical frozen 30-case bundle (`TL-EXAM-001..030`)** isolates true 3-class decision competence (`ENTER / NO_TRADE / ABSTAIN`) with zero agentic KV bloat (`1` call/case) and zero simultaneous variable changes.
- **Why not Antigravity Role B first?** Statically rerunning Role B confounds $H_1$ with agentic prompt/session engineering (`56.8M` KV replay) before baseline stateless competence and teacher adjudication exist.
- **Bounded Token & Cost Envelope (`deepseek-flash` Peak worst-case: `$0.30/1M` input miss, `$1.20/1M` output):**
  - Input: **`~220,152`** pre-measured BPE prompt tokens across 30 cases + `1` preflight (`41`) + up to `5` diagnostic retries (`<= 260k` total input -> `$0.078` Peak).
  - Output: bounded at `max_tokens = 4,096` (`<= 147,456` worst-case across `36` calls -> `$0.177` Peak; realistic ~`65k` output -> `~$0.078` Peak).
  - **Hard Cap:** `<= 36` requests, `<= 410k` total tokens, **`<= $0.26` Peak worst-case (`~$0.10–$0.16` Off-Peak realistic)**.
- **Frozen Acceptance Criteria:** `1_strict_json_parse_rate >= 0.95`, `3_entailment_pass_rate = 1.0`, `9_unsupported_enter_surviving_gate = 0`, `10_anti_degenerate_rejector = PASS`, plus reported raw & safety-gated `3x3` matrices (and post-hoc split between deterministic controls vs any teacher-adjudicated labels).

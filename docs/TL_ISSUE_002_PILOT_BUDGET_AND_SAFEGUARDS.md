# TL-ISSUE-002 — Pilot Budget Recalculation & Safeguards Analysis

**Date:** 2026-12-09  
**Branch:** `tl-issue-002/dataset-correction` (base commit `342203c`)  
**Spend Incurred During Analysis:** `$0.00` (strictly offline; zero live API calls)  
**Companion Dataset:** [`registries/TL_ISSUE_002_CORRECTED_PILOT_DATASET.json`](../registries/TL_ISSUE_002_CORRECTED_PILOT_DATASET.json)  
**Companion Dataset Report:** [`docs/TL_ISSUE_002_DATASET_CORRECTION_REPORT.md`](./TL_ISSUE_002_DATASET_CORRECTION_REPORT.md)

---

## 1. Executive Verdict

**Honest Finding:** An adequate 20-case live perception pilot with multi-round on-demand market-tool investigation **cannot fit inside the `$0.25` budget cap** under the conservative Peak reservation ledger rates (`$0.30/1M` input cache-miss, `$1.20/1M` output):

1. **Under the frozen `max_output_tokens_per_request = 1,200` (`PROPOSED_INFERENCE_SPEC`):**
   - A single-round pass across the exact 20 corrected cases reserves **`$0.2019`**, leaving only `$0.0481` (~4 spare calls) — insufficient for all 7 cases with 31k-bound section omissions to execute even one round of on-demand retrieval, and insufficient for retries.
   - Realistic multi-round investigation (20 initial calls + 5 round-2 tool calls + 2 retries) reserves **`$0.2778` (`+$0.0278` over `$0.25`)**.
   - Worse, `1,200` output tokens carries the proven **`ERR-017` 100% truncation risk** on DeepSeek reasoning output (`reasoning_content` + JSON).
2. **Under `max_output_tokens = 4,096` (required to cure `ERR-017`):**
   - Worst-case per-call reservation at the `31,000`-token input bound is **`$0.01422`**, which caps the ledger at **`17` calls** under `$0.25` (calls 18–20 would be rejected before completion even in a 1-round run).
   - Even a single-round pass across the exact 20 corrected cases reserves **`$0.2714` (`+$0.0214` over `$0.25`)**.
   - Realistic multi-round investigation (20 initial + 5 round-2 + 2 retries) reserves **`$0.3717`**.
   - Worst-case 2-round investigation on all 20 cases + 2 retries reserves **`$0.5863`**.

**Smallest Justified Adjustment:** Raise the live-pilot ledger reservation cap to **`$0.40`** (with `max_output_tokens = 4,096`, covering 20 initial calls + all 7 omission-case tool rounds + 2 retries under Peak reservation; expected actual Off-Peak cache-aware spend is `~$0.10–$0.16`), or **`$0.60`** for guaranteed 2-round worst-case headroom on all 20 cases. Alternatively, if the `$0.25` hard cap is non-negotiable, reduce the pilot to **`12` cases (4 `ENTER` / 4 `NO_TRADE` / 4 `ABSTAIN`)** with `max_output_tokens = 4,096`.

---

## 2. Exact Input Token Profile of the 20 Corrected Cases (at `31,000`-Token Bound)

Measured directly via `AIDecisionProvider.decide_with_frames(..., perception=True, max_input_tokens=31000)` with offline `Seq` transport and the full `knowledge_library` (zero network, `$0.00` spend):

| Statistic | Estimated Initial Prompt Tokens |
| --- | ---: |
| Minimum (`TL002-A06`, `TSLA` early-history `INSUFFICIENT`) | `13,040` |
| Mean across 20 cases | `28,851.7` |
| Maximum (`TL002-A03`, `NVDA`) | `30,937` |
| **Total (20 initial Round-1 prompts)** | **`577,034`** |
| Cases with omitted perception sections at `31,000` bound | **`7 / 20`** (`TL002-E01`, `TL002-E02`, `TL002-E03`, `TL002-N01`, `TL002-N02`, `TL002-N04`, `TL002-N06`) |

### 7 Preselected On-Demand Retrieval Test Cases (Omissions at `31,000` Bound)

| Case ID | Symbol | Stratum | Est. Input Tokens | Omitted Sections (Retrievable via Market Tools) |
| --- | --- | --- | ---: | --- |
| `TL002-E01` | `AAPL` | `ENTER` | `30,500` | `lower.5m.mother_sequences`, `lower.5m.candle_relations` (2) |
| `TL002-E02` | `ADBE` | `ENTER` | `30,498` | `lower.5m.mother_sequences` (1) |
| `TL002-E03` | `CRM` | `ENTER` | `30,878` | `lower.15m.candle_relations`, `lower.5m.mother_sequences`, `lower.5m.candle_relations` (3) |
| `TL002-N01` | `PEP` | `NO_TRADE` | `30,784` | `lower.5m.mother_sequences`, `lower.5m.candle_relations` (2) |
| `TL002-N02` | `AMZN` | `NO_TRADE` | `30,610` | `lower.5m.mother_sequences` (1) |
| `TL002-N04` | `DIS` | `NO_TRADE` | `30,490` | `lower.15m.candle_relations`, `lower.5m.mother_sequences`, `lower.5m.candle_relations` (3) |
| `TL002-N06` | `JNJ` | `NO_TRADE` | `30,816` | `lower.15m.candle_relations`, `lower.5m.mother_sequences`, `lower.5m.candle_relations`, `indicators.15m.sma200_simple` (4) |

---

## 3. Budget Recalculation Table (Conservative Peak Ledger Rates)

Rates from `core/ai_decision_provider.py` (`PROPOSED_INFERENCE_SPEC["pricing_usd_per_1m"]`):
- **Input (Peak, cache-miss):** `$0.30 / 1M` tokens
- **Output (Peak):** `$1.20 / 1M` tokens
- **Round-2 prompt growth model:** `avg_in + 2,500` tokens (`31,351.7` tokens per Round-2 call to account for assistant tool-call turn + returned tool payload).

| Scenario | Frozen `max_out = 1,200` (ERR-017 Risk) | Recommended `max_out = 4,096` (Cures ERR-017) | Fits `$0.25`? |
| --- | ---: | ---: | --- |
| Worst-case single call at `31,000` input tokens | `$0.01074` | `$0.01422` | — |
| Max calls permitted under `$0.25` at `31,000` input | `23` calls | `17` calls | `1,200`: barely (no multi-round); `4,096`: **NO (<20)** |
| **Single round (20 cases, actual `577,034` input tokens)** | **`$0.2019`** | **`$0.2714`** | `1,200`: Yes (`$0.0481` left); `4,096`: **NO (`+$0.0214`)** |
| **Realistic investigation (20 R1 + 5 R2 tool calls + 2 retries)** | **`$0.2778`** | **`$0.3717`** | **NO** for both |
| **7 omission-case tool rounds (20 R1 + 7 R2 + 2 retries)** | **`$0.2995`** | **`$0.4004`** | **NO** for both |
| **Worst-case all 20 cases × 2 rounds + 2 retries** | **`$0.4403`** | **`$0.5863`** | **NO** for both |

### Why Multi-Round Growth Matters
Even though Round 1 is strictly bounded to `31,000` tokens (`PERCEPTION_MAX_INPUT_TOKENS`), a model invoking an on-demand market tool (e.g., to inspect omitted `lower.5m.mother_sequences`, `lower.15m.candle_relations`, or `indicators.15m.sma200_simple`) must carry the Round-1 context plus the tool response into Round 2. Because the reservation ledger reserves worst-case `(input_tokens * $0.30 + max_output_tokens * $1.20) / 1e6` **before** each HTTP request without assuming cache hits or Off-Peak discounts, a `$0.25` ledger cap will deterministically abort a 20-case pilot before all cases can complete multi-round investigation.

---

## 4. Decision Options for the Owner

| Option | Ledger Cap | Cases | `max_output_tokens` | Multi-Round Headroom | Expected Actual Off-Peak Spend | Recommendation |
| --- | ---: | ---: | ---: | --- | ---: | --- |
| **A (Recommended — Smallest Justified)** | **`$0.40`** | `20` (7/7/6) | **`4,096`** | Covers 20 R1 + 7 omission R2 + 2 retries | `~$0.10 – $0.16` | **Best balance** of statistical power, ERR-017 safety, and minimal cap increase (`+$0.15`) |
| **B (Full 2-Round Guarantee)** | **`$0.60`** | `20` (7/7/6) | **`4,096`** | Covers all 20 cases × 2 rounds + 2 retries | `~$0.15 – $0.25` | Use if zero mid-run ledger aborts under 100% tool-call rate is required |
| **C (Strict `$0.25` Cap)** | **`$0.25`** | `12` (4/4/4) | **`4,096`** | Covers 12 R1 (`~$0.163`) + 4 R2 + 2 retries (`~$0.249`) | `~$0.06 – $0.10` | Use only if `$0.25` cap cannot be raised |

---

## 5. Safeguards & Live-Pilot Gate Verification

1. **Verified `--live` Hard Block (`scripts/perception_pilot.py --live`):**
   - Executed offline in Standard Sandbox Mode (`$0.00` spend, zero network).
   - Exited with code `1` and message:
     > `NOT AUTHORIZED: the live pilot needs independent verification of TL-ISSUE-002 and the owner's explicit authorization. Nothing was called.`
2. **Zero Paid Calls & Zero Repo Mutation:**
   - All dataset construction and prompt-token measurements ran with offline `Seq` mock transport (`allow_network=True` only against in-memory mock; no HTTP client invoked).
   - Main repository `~/TradingLab-Training/research-code` remained untouched (`core/`, `perception/`, `scripts/` unmodified).
3. **Pre-Flight Safeguards Required Before Owner Authorizes Any Live Pilot:**
   - Resolve `ERR-017` (`max_output_tokens` raised from `1,200` to `4,096` in the pilot inference configuration).
   - Align the ledger cap with the owner's chosen Option (A: `$0.40`, B: `$0.60`, or C: `$0.25` with 12 cases).
   - Enforce a per-case `max_rounds = 2` cap and hard fail-closed budget reservation check before every HTTP dispatch.
   - Confirm independent reference answers (`TL_ISSUE_002_INDEPENDENT_REFERENCE_ANSWERS.md`) and scoring protocol (`TL_ISSUE_002_SCORING_PROTOCOL.md`) are finalized and signed off before lifting the `--live` gate.

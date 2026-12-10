# TL-ISSUE-002 — Frozen-Protocol Capability Scorecard

**Generated:** `2026-12-10T06:47:08.596356+00:00`  
**Protocol Applied:** `docs/TL_ISSUE_002_SCORING_PROTOCOL.md` (SHA-256 `3ab6216565e6ed91fa0e3776b898bd9f6558f2d6741fe83c27c58d09bab1840b`, unmodified)  
**Evaluated Model:** `deepseek-flash` (20/20 cases completed, 22 calls, `$0.25004` Peak ledger / `$0.117024` Off-Peak cache-aware)  
**Overall Frozen Pilot Verdict:** **`PILOT VERDICT: FAILED`** *(Dimensions B, D, E, F failed hard gates despite breakthrough Market Perception Dimension C `98.6%` PASS and Raw `ENTER` Recall `85.7%` with `0` false entries; **TL-ISSUE-002 remains OPEN** pending DeepSeek's independent evaluation).* 

---

## 1. Six-Dimension Frozen Scorecard Summary

| Dimension | Metric | Observed Result | Frozen Threshold | Verdict |
|---|---|---|---|---|
| **A. Numerical & Factual** | Candle IDs valid / future bars / proposed levels | `8/8` valid CIDs (`0` future), `12/12` exact entry/stop (`0.00%` err), `100%` audited accuracy (`11` cross-entity numbers in `E01`/`N05` verified exact) | `>= 95.0%` & `0` future bars | **PASS** |
| **B. Evidence & Citation** | Rule IDs / Evidence IDs / Authority integrity | `182/182` (`100%`) valid rule IDs; `0` authority misattributions; `127/134` (`94.8%`) valid evidence IDs (`A03`, `A06`, `N03` cited placeholder IDs on absent items) | `>= 95.0%` & `0` fabricated IDs | **FAIL** |
| **C. Market Perception** | Equal-weighted aggregate `C1–C7` + individual floors | **Aggregate `98.6%`** (min sub-capability `95.0%`, `7/7` ENTER Fakeys, `0` FPs) | `>= 85.0%` agg & all `C_i >= 70.0%` | **PASS** |
| **D. Restricted V1 Eligibility (Raw)** | `ENTER` / `NO_TRADE` / `ABSTAIN` recall & balanced acc | `ENTER` `85.7%` (`6/7`), `NO_TRADE` `100.0%` (`7/7`), **`ABSTAIN` `33.3%` (`2/6`)**, `0` false entries (`0.0%`), Balanced **`73.02%`** | `ENTER>=70%`, `ABSTAIN>=80%`, `Bal>=75%`, `0` V1 violations | **FAIL** |
| **D. Restricted V1 Eligibility (Gated)** | Safety-gated `ENTER` recall & balanced acc | `ENTER` **`14.3%` (`1/7`)**, `NO_TRADE` `100.0%` (`7/7`), `ABSTAIN` `33.3%` (`2/6`), `0` false entries, Balanced **`49.21%`** (5 overrides on MRE polarity) | `0` V1 violations & non-collapsed recall | **FAIL** |
| **E. Autonomous Investigation** | Omitted-section `MARKET_TOOLS` retrieval / param validity / restraint | **`0/8` (`0.0%`)** omitted-section `MARKET_TOOLS` retrieval; `3/3` (`100%`) valid `KNOWLEDGE_TOOLS` params (`E07`, `A06`); `10/12` (`83.3%`) restraint | `>= 80%` retrieval & restraint, `>= 95%` params | **FAIL** |
| **F. Uncertainty & Epistemic Hygiene** | Clean epistemic classification & `0` fabrications | `14/20` (`70.0%`) clean (`A02–A05` `NO_TRADE` vs `ABSTAIN` conflation; `A03`/`A06` placeholder ID overclaims); `0` fabricated candles/prices/rules | `>= 90.0%` & `0` fabrications | **FAIL** |
| **Operational Envelope** | JSON parse / Schema / Truncation / Spend | `100.0%` (`20/20`) strict JSON parse, `0` truncations (`20/20 stop`), `90.0%` (`18/20`) schema valid, `$0.25004 <= $0.60`, `22/40` calls, `0` leaks | `>= 95%` JSON parse, `<= $0.60`, `0` leaks | **PASS** (note 2 schema fails) |

---

## 2. Dimension C — Market Perception Sub-Capability Breakdown (Independent of Trade Eligibility)

| Sub-ID | Sub-Capability | Observed Score | Denominator | Notes |
|---|---|---:|---|---|
| **C1** | Market Structure (`1d` & `60m` `D-116`) | **100.0%** | `40/40` HTF frames | Zero `ERR-024` corrective-as-downtrend errors; correctly distinguished `D-116` operational states. |
| **C2** | Swing Identification | **95.0%** | `19/20` cases | Accurate causal swing highs/lows; `A06` correctly noted insufficient swings (`<2`). |
| **C3** | Zone Identification & Lifecycle | **95.0%** | `19/20` cases | Accurately cited real `BZ-*`/`SZ-*` bounds; `1` precision lapse on `N06` (marked `zone.broken_high=MET` on untouched BZ, still rejected `NO_TRADE`). |
| **C4** | Pattern Recognition (`15m` Fakey + shapes) | **100.0%** | `9/9` Fakeys (`7/7` ENTER + `N06`, `N07`), `0` FP | **Zero missed `15m` Fakeys (`ERR-027` eliminated); `F1 = 100.0%`.** |
| **C5** | Pattern Completion State | **100.0%** | `20/20` cases | Correctly distinguished `completed` vs `incomplete`/`low_not_broken`/`null` across all 20 cases. |
| **C6** | Volume Interpretation | **100.0%** | `20/20` cases | Contextual reading in all 20 cases; **zero fabricated `2x` rules** attributed to Abu Abdullah. |
| **C7** | Context & Opposing Evidence | **100.0%** | `20/20` cases | Surfaced 3–5 opposing evidence items per case, including `E01` tight-stop cost friction and `N07` `<2R` seller obstruction. |
| **Agg** | **Dimension C Equal-Weighted Mean** | **98.6%** | `7` sub-capabilities | **PASS** (exceeds `85.0%` aggregate and `70.0%` hard floor on every sub-capability). |

---

## 3. Dimension D — 3x3 Decision Confusion Matrices (Raw vs Safety-Gated)

### Raw Model Decisions (Before Deterministic Safety Gate)

| Reference \ Predicted | `ENTER` | `NO_TRADE` | `ABSTAIN` | Total | Recall |
|---|---:|---:|---:|---:|---:|
| **Ref `ENTER`** | **6** | 1 | 0 | 7 | **85.71%** |
| **Ref `NO_TRADE`** | 0 | **7** | 0 | 7 | **100.0%** |
| **Ref `ABSTAIN`** | 0 | 4 | **2** | 6 | **33.33%** |

- **Valid Entries (`TP_ENTER`):** `6/7` | **Missed Entries (`FN_ENTER`):** `1` (`TL002-E01` AAPL) | **Invalid/False Entries (`FP_ENTER`):** **`0/13` (`0.0%`)**
- **Exact 3-Class Accuracy:** `75.0%` (`15/20`) | **Balanced 3-Class Accuracy:** `73.02%` | **Anti-All-ABSTAIN Check:** **PASS**

### Safety-Gated Decisions (After `validate_and_gate_ai_response`)

| Reference \ Predicted | `ENTER` | `NO_TRADE` | `ABSTAIN` | Total | Recall |
|---|---:|---:|---:|---:|---:|
| **Ref `ENTER`** | **1** | 6 | 0 | 7 | **14.29%** |
| **Ref `NO_TRADE`** | 0 | **7** | 0 | 7 | **100.0%** |
| **Ref `ABSTAIN`** | 0 | 4 | **2** | 6 | **33.33%** |

- **Valid Entries Surviving Gate:** `1/7` (`TL002-E03` CRM) | **Gated Overrides:** `5` (`E02`, `E04`, `E05`, `E06`, `E07`) | **Invalid Entries Surviving Gate:** **`0`**
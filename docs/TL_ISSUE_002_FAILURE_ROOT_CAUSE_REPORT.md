# TL-ISSUE-002 — Live Pilot Failure Root-Cause Report

**Generated:** `2026-12-10T06:47:08.596548+00:00`  
**Scope:** Complete forensic classification of every failure across all 20 live pilot cases (`deepseek-flash`), strictly separating the 8 mandated root-cause categories.

---

## 1. Eight-Category Root-Cause Classification Matrix

| Root-Cause Category | Count | Affected Cases | Evidence & Mechanism |
|---|---:|---|---|
| **1. Missing market data** | `0` failure causes (contextually noted in `20/20`) | `TL002-A06` (`daily=0`, `h1=4` by design) | `A06` was intentionally designed as an `INSUFFICIENT` history test and the model correctly returned `ABSTAIN`. `<1y` daily history was noted without causing false decisions. |
| **2. Market perception** | `1` minor non-blocking lapse | `TL002-N06` (`JNJ`) | Marked `zone.broken_high=MET` on an untouched `BZ` in `N06`, yet still accurately detected the `15m` Fakey and rejected as `NO_TRADE` on HTF/seller grounds. **Zero missed `15m` Fakeys (`7/7` ENTER), `40/40` HTF structure accuracy (`100%`).** |
| **3. Knowledge retrieval** | `0` failures (under-utilization only) | `TL002-E07`, `TL002-A06` (succeeded) | `3/3` knowledge tool calls (`fetch`, `search`) executed cleanly with `100%` valid parameters and returned authoritative units. |
| **4. Knowledge understanding** | `0` doctrinal errors | — | `0` `MOD`/engineering rules misattributed as `AA_ORIGINAL`; `0` fabricated `2x` volume thresholds; `182/182` valid rule IDs. |
| **5. Reasoning** | `0` logical inversions | — | Zero reversed price comparisons, zero look-ahead assumptions, zero `ERR-024` corrective-as-downtrend errors. |
| **6. Investigation** | **`8` missed omitted-section retrievals** | `E01, E02, E03, N01, N02, N04, N06, A03` | **`0/8` (`0.0%`) `MARKET_TOOLS` usage.** Despite explicit omitted-section manifests at the `31,000`-token bound, the model never invoked `MARKET_TOOLS` (`candles`, `shapes`, `areas`, `sma`, etc.), relying exclusively on R1 packet contents (and using `KNOWLEDGE_TOOLS` only on `E07`/`A06`). |
| **7. Decision-making** | **`5` raw decision disagreements** | `E01` (`AAPL`); `A02` (`GOOGL`), `A03` (`NVDA`), `A04` (`AVGO`), `A05` (`COST`) | **(a) `E01` (`NO_TRADE` vs `ENTER`):** Model conflated post-cost economic viability (`2.081R` tight `0.356%` stop after fees) with pre-cost V1 setup qualification. **(b) `A02–A05` (`NO_TRADE` vs `ABSTAIN`):** When both `HTF=UNDETERMINED` and `pattern.fakey=NOT_MET` co-occurred, the model prioritized the confirmed absence of the entry pattern (`NO_TRADE`) over HTF structural ambiguity (`ABSTAIN`). |
| **8. Output or integration errors** | **`8` contract/schema/entailment failures** | `E02, E04, E05, E06, E07` (5 gate overrides); `A03, A06` (2 schema fails); `N03` (1 entailment fail) | **(a) Dominant Gate-Collapse Bug (5 cases):** In `E02, E05, E06, E07`, DeepSeek placed supportive observation `volume.definition=INSUFFICIENT` inside `mandatory_rule_evaluation`; in `E04`, it placed absent disqualifier `zone.seller=NOT_MET` inside `mandatory_rule_evaluation`. The frozen completeness validator (`ENTER despite NOT_MET/INSUFFICIENT item in mandatory_rule_evaluation`) therefore overrode 5 of 6 valid `ENTER` calls to `NO_TRADE`! **(b) Placeholder Evidence IDs (`A03`, `A06`, `N03`):** Model emitted literal placeholder IDs (`BZ-1`, `SZ-1`, `PAT-FAKEY-1`, `VOL-*`, `VOL-1`) inside `evidence_ids` when reporting absent items, plus omitted `proposed_levels` dict on `A03`. |

---

## 2. Dominant Findings & Engineering Takeaways

1. **Market Perception Wiring (`TL-ISSUE-002` Core Hypothesis) Succeeded:** Giving `deepseek-flash` the full `31,000`-token causal perception payload + `4,096` output tokens eliminated `ERR-017` (`0/20` truncations, `100%` JSON parse), eliminated `ERR-027` (`7/7` `ENTER` Fakeys recognized), eliminated `ERR-024` (`40/40` HTF structure accuracy), and produced **`85.7%` raw `ENTER` recall (`6/7`) with `0` false entries (`0/13`)**.
2. **Why Gated Recall Collapsed (`85.7%` -> `14.3%`) Is an Output/Contract-Polarity Defect, Not a Perception Failure:** Five of the six valid `ENTER` calls passed `htf_sufficiency=ok`, `pattern=ok`, and `levels=ok` (exact entry/stop to `0.00%`), failing *only* because `volume.definition` (supportive) and `zone.seller` (disqualifying) were placed in `mandatory_rule_evaluation` with `INSUFFICIENT`/`NOT_MET`.
3. **Two Real Behavioral Gaps Remain:** (a) **`0%` `MARKET_TOOLS` activation** on the 8 omitted-section cases (the model used `KNOWLEDGE_TOOLS` cleanly twice, proving the loop works, but never called a market tool); and (b) **`ABSTAIN` vs `NO_TRADE` precedence** when `UNDETERMINED` HTF co-occurs with `pattern.fakey=NOT_MET` (`4/6` `ABSTAIN` cases).
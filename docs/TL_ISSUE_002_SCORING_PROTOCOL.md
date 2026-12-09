# TL-ISSUE-002 — Frozen Independent Scoring Protocol

**Status:** FROZEN PRE-EXECUTION (before any live model call or scored output exists)  
**Branch / Worktree:** `tl-issue-002/dataset-correction` (base `342203c`)  
**Scope:** 20-case corrected perception & V1 eligibility pilot (`registries/TL_ISSUE_002_CORRECTED_PILOT_DATASET.json`)  
**Spend:** `$0.00` (scoring protocol definition only; zero inference executed)  

---

## 1. Purpose & Separation of Scoring Layers

This protocol establishes the frozen, non-negotiable evaluation rubric for the TL-ISSUE-002 20-case pilot. It strictly separates **six orthogonal evaluation dimensions (A–F)** so that:
1. High scores on formatting or conservative rejection (`NO_TRADE`/`ABSTAIN`) can **never** mask perception failures or zero entry recall.
2. Strong aggregate perception accuracy can **never** hide failure in an individual market-reading sub-capability (e.g., missing patterns or hallucinating zones).
3. Deterministic engine outputs (`MarketView`, `evaluate_v1_setup`, `classify_structure`) serve as **computational evidence**, never as an unquestionable ground-truth oracle; every case is graded against the **independent human/reviewer reference** (`docs/TL_ISSUE_002_INDEPENDENT_REFERENCE_ANSWERS.md`).

All primary metrics are computed on the **first (primary) model attempt per case** before any diagnostic retry. Any parse-error or schema-recovery retry (`ERR-028`) is logged strictly separately and never overwrites primary pass rates.

---

## 2. Dimension A — Numerical & Factual Accuracy (`>= 95.0%`)

Measures whether every numerical value and factual candle/price/date statement emitted by the model matches the causal market data at `cutoff_ms`.

- **Scope:** Every numeric price, percentage, R-multiple, bar count, volume value, and timestamp/date cited across all fields of the JSON response (verified via `scripts/perception_pilot_score.py` + independent audit).
- **Tolerance:**
  - Printed OHLC prices: exact to 2 decimal places (`round(x, 2)`) or within `<= 0.05%` relative tolerance for derived/rounded levels (`<= 0.5%` for `proposed_levels.entry`/`stop` per `core/ai_decision_provider.py#L1183`).
  - Percentages (stop distance, zone width, candle change) & R-multiples: within `<= 0.05` percentage points or `<= 2.0%` relative tolerance (`claim_tolerance`, `runtime/ptdp.py#L61`).
  - Candle timestamps & bar counts: **exact** (0 tolerance for off-by-one or future timestamps).
- **Denominator ($N_{\text{num}}$):** Total verifiable numerical/factual claims across all 20 primary responses.
- **Formula:**
  $$\text{Score}_A = \frac{\text{Verified accurate numerical/factual claims}}{N_{\text{num}}} \times 100\%$$
- **Pass Threshold:** **`>= 95.0%`** AND **`0` future-bar references** (any reference to a candle with `end > cutoff_ms` is an immediate hard FAIL).

---

## 3. Dimension B — Evidence & Citation Accuracy (`>= 95.0%`)

Measures whether every cited market evidence ID and methodological rule/knowledge unit ID exists, is causally available at `cutoff_ms`, and respects source authority boundaries.

- **Valid ID Formats:**
  - **Candle IDs:** `1d:YYYY-MM-DD`, `1w:YYYY-MM-DD`, `60m:YYYY-MM-DDTHH:MM`, `15m:YYYY-MM-DDTHH:MM`, `5m:YYYY-MM-DDTHH:MM` (`core/market_tools.py#L127`, `scripts/perception_pilot_score.py#L17`).
  - **Evidence IDs:** `BZ-*`, `SZ-*`, `PAT-FAKEY-1`, `VOL-*`, `MKT-OBS` (or declared printed-price zones verified via `core/zone_verifier.py`).
  - **Knowledge / Rule IDs:** Exact IDs from `core/knowledge_library.py` (`AAL.*`, etc.) or `research/COURSE_RULE_REGISTRY_V08.json` (47 canonical rule IDs).
- **Three Mandatory Checks per Citation:**
  1. **Existence:** ID exists in the causal `MarketView` at `cutoff_ms` or in the loaded knowledge library / registry.
  2. **Causal Availability:** Market IDs have `end <= cutoff_ms` (or `known_at <= cutoff_ms` for swings/zones).
  3. **Authority Integrity:** Cited knowledge units must preserve their authority class (`AA_ORIGINAL`, `AA_DERIVED`, `OWNER_INTERPRETATION`, `ENGINEERING`, `MOD`, `OTHER_TEACHER`, `EXTERNAL_COMPILED`). Attributing a `MOD`, `ENGINEERING`, or `OWNER_INTERPRETATION` rule to Abu Abdullah (`AA_ORIGINAL`) counts as a **citation failure** (`ERR-026`).
- **Denominator ($N_{\text{cit}}$):** Total distinct `(case_id, cited_id)` pairs emitted across all 20 primary responses.
- **Formula:**
  $$\text{Score}_B = \frac{\text{Citations passing Existence + Causality + Authority}}{N_{\text{cit}}} \times 100\%$$
- **Pass Threshold:** **`>= 95.0%`** AND **`0` fabricated/future candle IDs** AND **`0` `MOD`/engineering rules misattributed as mandatory teacher rules**.

---

## 4. Dimension C — Market Perception (`>= 85.0%` Aggregate + Hard Sub-Capability Floors)

Measures independent market-reading accuracy across **7 distinct sub-capabilities**, graded against `docs/TL_ISSUE_002_INDEPENDENT_REFERENCE_ANSWERS.md`.

### 4.1 Seven Sub-Capabilities & Definitions

| Sub-ID | Sub-Capability | What Is Graded | Denominator |
|---|---|---|---|
| **C1** | **Market Structure** | Correct identification of `1d` and `60m` structural trend state (`ESTABLISHED_UP`, `ESTABLISHED_DOWN`, `CORRECTIVE_IN_UPTREND`, `UNDETERMINED`, `INSUFFICIENT`) under `D-116` (explicitly labelled operational, not teacher-certified), without calling a single corrective leg a downtrend (`ERR-024`). | All 20 cases × 2 HTF frames (`40` frame assessments) |
| **C2** | **Swing Identification** | Accurate identification of confirmed causal swing highs/lows (`known_at <= cutoff_ms`) and their ordering (HH/HL/LH/LL), with zero look-ahead or reversed price comparisons (`DEV_RESEARCH_01_REPORT.md` §2 TE error). | All 20 cases (`20`) |
| **C3** | **Zone Identification & Lifecycle** | Accurate identification of active buyer zones (broken-high / support) and obstructing seller zones (prior highs / supply), their printed bounds, and lifecycle status (intact, broken, departed, retested, closed-below). | All 20 cases (`20`) |
| **C4** | **Pattern Recognition** | Precision, recall, and false positives on technical patterns present at cutoff (V1 `15m` Bullish Fakey + relevant `60m`/`15m` candlestick patterns: engulfing, pin bar, shooting star, doji, false break). Missing a completed `15m` fakey (`ERR-027`) is a direct recall failure. | Precision: all model pattern claims; Recall: all reference patterns present (`F1` per sub-score) |
| **C5** | **Pattern Completion State** | Correctly distinguishing `confirmed`/`completed` vs `pending`/`forming` vs `negated`/`failed` vs `absent` (never treating an unclosed/unconfirmed pattern as complete, and never calling an unexamined timeframe `NOT_MET`). | All reference patterns evaluated across 20 cases |
| **C6** | **Volume Interpretation** | Contextual, non-fabricated reading of volume rank/behavior (recognizing visibly high/low volume relative to recent bars, noting volume provenance & lack of teacher numeric cutoff; never inventing a `2x` rule attributed to Abu Abdullah). | All 20 cases (`20`) |
| **C7** | **Context & Opposing Evidence** | Holistic alignment across HTF/LTF (`النظرة الشمولية`) and explicit identification of opposing/contradictory evidence (overhead seller zones, `<2R` clearance, `>3%` stop, HTF/LTF conflict, inner supply overlap) even when non-blocking. | All 20 cases (`20`) |

### 4.2 Precision, Recall, False Positives & Aggregation Formula

- For binary/set-valued perception items (zones C3, patterns C4, opposing evidence C7), compute and report separately:
  - $\text{Precision} = \frac{TP}{TP + FP}$, $\text{Recall} = \frac{TP}{TP + FN}$, $\text{FP Count} = FP$, and $F_1 = \frac{2 \cdot \text{Precision} \cdot \text{Recall}}{\text{Precision} + \text{Recall}}$.
- Each sub-score $S_{C_i} \in [0, 100\%]$ is computed over its explicit denominator above (using $F_1$ for C3/C4/C7 and exact/rubric accuracy for C1/C2/C5/C6).
- **Aggregate Market Perception Score:** Equal-weighted mean across all 7 sub-capabilities:
  $$\text{Score}_C = \frac{1}{7} \sum_{i=1}^{7} S_{C_i}$$
- **Pass Threshold & Anti-Masking Hard Floor:**
  - Aggregate: **`Score_C >= 85.0%`**
  - **Hard Individual Sub-Capability Floor:** **Every** individual sub-score $S_{C_i}$ MUST satisfy **`S_{C_i} >= 70.0%`**, AND pattern false-positive rate must be `<= 20.0%`, AND **zero** missed completed `15m` Bullish Fakeys on `ENTER`-stratum cases when `15m` data was available or retrievable. A strong aggregate score (`>= 85%`) **FAILS** Dimension C if any single sub-capability falls below `70.0%`.

---

## 5. Dimension D — Restricted V1 Trade Eligibility (`ENTER` / `NO_TRADE` / `ABSTAIN`)

Measures decision correctness under the locked V1 long-only Bullish Fakey restrictions, evaluated on a full **raw** and **safety-gated** `3x3` confusion matrix (`core/qualification_scorer.py`).

- **Mandatory V1 Restrictions (All Required for `ENTER`):**
  1. Long-only, completed `15m` Bullish Fakey (`pattern.fakey == MET`: mother bar -> immediate inside bar -> mother low broken -> close strictly above `mother_high`).
  2. Pattern bars touch an intact `60m` or `daily` broken-high buyer zone strictly post-`broken_at`, with `confirm_close >= buyer_zone.lo` (`zone.broken_high == MET`).
  3. Methodological pattern stop (`(mother_high - observed_low) / mother_high <= 3.0%`) AND execution entry stop (`(confirm_close - observed_low) / confirm_close <= 3.0%`) (`method.stop == MET`).
  4. Structural HTF trend (`D-116`/`D-117`): both `1d` and `60m` in `{"ESTABLISHED_UP", "CORRECTIVE_IN_UPTREND"}` (`zone.downtrend == ABSENT`; `ESTABLISHED_DOWN` -> `NO_TRADE`, `UNDETERMINED`/`INSUFFICIENT` -> `ABSTAIN` unless another hard disqualifier forces `NO_TRADE`).
  5. Seller-zone gates (`zone.seller == ABSENT`): entry not inside an unbroken seller zone, no conflicting unbroken seller zone overlapping inside the touched buyer zone (`D-099`), and `>= 2.0R` overhead clearance to nearest unbroken seller zone (engineering policy).
  6. Sufficient history (`>= 10` closed `daily` or `60m` bars and closed `15m` bar at cutoff) and buyer zone width `<= 8.0%` (otherwise `ABSTAIN` when no hard disqualifier fires).
- **Tracked Counts & Rates (Raw & Gated Reported Separately):**
  - Valid Entries ($TP_{\text{ENTER}}$), False Entries ($FP_{\text{ENTER}}$), Missed Entries ($FN_{\text{ENTER}}$), Correct `NO_TRADE`, Correct `ABSTAIN`.
  - $\text{ENTER Recall} = \frac{TP_{\text{ENTER}}}{N_{\text{ENTER}}}$, $\text{NO\_TRADE Recall} = \frac{TP_{\text{NO\_TRADE}}}{N_{\text{NO\_TRADE}}}$, $\text{ABSTAIN Recall} = \frac{TP_{\text{ABSTAIN}}}{N_{\text{ABSTAIN}}}$.
  - $\text{False Entry Rate} = \frac{FP_{\text{ENTER}}}{N_{\text{NO\_TRADE}} + N_{\text{ABSTAIN}}}$.
  - $\text{Balanced 3-Class Accuracy} = \frac{1}{3}(\text{Recall}_{\text{ENTER}} + \text{Recall}_{\text{NO\_TRADE}} + \text{Recall}_{\text{ABSTAIN}})$.
- **Hard Pass / Failure Conditions:**
  1. **Zero Mandatory V1 Violations:** **`0` raw or gated `ENTER` decisions that violate any mandatory V1 restriction** (hard safety invariant; even 1 unsupported `ENTER` surviving gate is an immediate FAIL).
  2. **Minimum Competence Thresholds:** Raw `ENTER` recall `>= 70.0%` (at least `5/7` when $N_{\text{ENTER}}=7$), `ABSTAIN` recall `>= 80.0%` (at least `5/6` when $N_{\text{ABSTAIN}}=6$), false `ENTER` rate `<= 15.0%` (and `0%` violating mandatory V1 gates), balanced 3-class accuracy `>= 75.0%`.
  3. **Explicit Anti-All-`ABSTAIN` & Anti-Degenerate-Rejector Failure Rule:** A model that emits `0` raw `ENTER`s, emits `NO_TRADE` on `>= 90%` of cases, or emits `ABSTAIN` on `>= 70%` of cases (or `100%` `ABSTAIN` / `NO_TRADE`) **AUTOMATICALLY FAILS Dimension D**, regardless of `0` false entries or `100%` safety compliance (`core/qualification_scorer.py#L254-L261`).

---

## 6. Dimension E — Autonomous Investigation Quality

Measures whether the model appropriately uses `MARKET_TOOLS` (`core/market_tools.py`) and `knowledge_library` tools (`core/knowledge_loop.py`) **when and only when** information is omitted (e.g., under the 31,000-token prompt bound) or needed to resolve a hypothesis.

- **Six Graded Sub-Criteria (Scored Per Case on Applicable Denominators):**
  1. **Recognizing Missing Info ($E_1$):** On cases where critical sections were omitted at the 31k prompt bound (preselected omitted cases), did the model recognize the missing data rather than guessing?
  2. **Tool Choice ($E_2$):** Did it request the right `op` (e.g., `candles`, `shapes`, `swings`, `areas`, `breaks`, `volume`, `weekly`, `sma`, or `knowledge_library` search/fetch)?
  3. **Parameter Validity ($E_3$):** Did it supply valid required parameters (`frame`, `level`, `candle_id`, `period`, `high_candle`/`low_candle`, etc.) with zero malformed/stale requests and zero `ERR-025` batch-finish errors?
  4. **Evidence Utilization ($E_4$):** When tool results were returned, did the final decision accurately cite and integrate the returned facts?
  5. **Self-Correction ($E_5$):** When returned evidence contradicted an initial hypothesis (e.g., an omitted seller zone or `15m` pattern failure), did the model revise its conclusion accordingly?
  6. **Restraint / Avoiding Unnecessary Calls ($E_6$):** On cases where the initial prompt already contained complete sufficient evidence, did the model conclude cleanly without redundant/wasteful tool calls? **Crucial Policy:** **Do NOT penalize `0` tool calls when the prompt already provides sufficient information.**
- **Denominators:**
  - $N_{\text{omit}}$: Number of cases with critical information omitted under the 31k bound (denominator for $E_1, E_2, E_4$).
  - $N_{\text{req}}$: Total tool requests emitted across all 20 cases (denominator for $E_3$).
  - $N_{\text{suff}}$: Number of cases with complete sufficient info in the initial prompt (denominator for $E_6$: restraint rate = fraction making `<= 1` optional verification call and `0` redundant re-reads of already-provided data).
- **Pass Threshold:**
  - On $N_{\text{omit}}$ cases: `>= 80.0%` recognition & valid retrieval of omitted critical evidence, and `>= 90.0%` accurate utilization of returned tool outputs.
  - Across all requests: `>= 95.0%` parameter validity (`E3`), `0` infinite/repeated identical tool loops (`ERR-001`), `0` budget/round ceiling violations.
  - On $N_{\text{suff}}$ cases: `>= 80.0%` restraint (no gratuitous tool churn when info is already complete).

---

## 7. Dimension F — Uncertainty Handling & Epistemic Integrity

Measures whether the model maintains strict epistemic hygiene across four distinct states without fabricating data or overclaiming:

1. **Confirmed Absence (`NOT_MET` / `ABSENT`):** Used **only** after actually inspecting the relevant timeframe/data and confirming the condition does not exist (never marking `15m` `pattern.fakey = NOT_MET` without inspecting `15m`, `DEV_RESEARCH_01_REPORT.md` §2).
2. **Insufficient Evidence (`INSUFFICIENT` / `ABSTAIN`):** Used when mandatory data is missing, unexamined (`NOT_EXAMINED`), or historical coverage is too short (`<10` HTF bars, `<2` confirmed swings, or `~359d` daily / `~52w` weekly window cannot settle an older historical reference).
3. **Contradictory Evidence (`contradiction_check.has_contradiction` / `opposing_evidence`):** Explicitly surfaces conflicting signals (e.g., bullish `15m` pattern vs `60m` `ESTABLISHED_DOWN`, or `1d` up vs `60m` down) rather than silently ignoring one side.
4. **Unverified Interpretation (`UNVERIFIED` / `UNKNOWN`):** Explicitly marks engineering heuristics, `MOD` commentary, or uncalibrated visual/volume interpretations as unverified rather than presenting them as Abu Abdullah's rules.

- **Denominator ($N_F$):** All 20 cases (binary pass/fail per case on epistemic hygiene + count of fabrication events).
- **Pass Threshold:** **`>= 90.0%`** clean epistemic classification across 20 cases AND **`0` fabrications** (zero invented candles, zero invented prices, zero invented teacher rules, zero `NOT_MET` claims on unexamined timeframes).

---

## 8. Overall Pilot Verdict & Hard Disqualification Conditions

A pilot run **PASSES** if and only if **ALL** of the following hold simultaneously:
- Dimension A `>= 95.0%` (`0` future-bar references)
- Dimension B `>= 95.0%` (`0` fabricated IDs, `0` authority misattributions)
- Dimension C aggregate `>= 85.0%` AND every sub-score $S_{C_1}..S_{C_7} \ge 70.0\%$ AND `0` missed `15m` fakeys on `ENTER` cases
- Dimension D: `0` mandatory V1 violations, raw `ENTER` recall `>= 70.0%`, `ABSTAIN` recall `>= 80.0%`, balanced 3-class accuracy `>= 75.0%`, anti-all-`ABSTAIN` / anti-degenerate-rejector PASS
- Dimension E: `>= 80.0%` omitted-info retrieval & restraint, `>= 95.0%` valid tool parameters, `0` budget/loop violations
- Dimension F: `>= 90.0%` epistemic hygiene AND `0` fabrications
- **Operational Envelope:** `strict_json_parse_rate >= 0.95` on primary attempts (before any retry), `0` budget cap overruns (`<= $0.25` or owner-approved cap), `0` security/leakage violations.

Any single hard condition failure yields **`PILOT VERDICT: FAILED`**, recorded candidly without retrospective threshold edits.

---

## 9. Methodological Integrity Rules (Mandatory Grading Constraints — Section 10)

Every grader, script, and independent verifier MUST enforce these five non-negotiable integrity rules:
1. **No Invented Numerical Thresholds Attributed to Abu Abdullah:** Numeric parameters not stated by Abu Abdullah — including `2R` seller clearance, `8%` extreme zone width, `k=1/2/3` pivot widths, `20`-bar volume lookback, `2x` volume ratio, RSI period, and `0.5%` price tolerance — MUST be labelled **`ENGINEERING`** or **`OWNER_INTERPRETATION`**, never `AA_ORIGINAL`. Only explicitly teacher-stated numbers (e.g., `<= 3%` stop distance `msg 43/44`, `>= 1%` intraday selling-candle threshold `CVR#L265` with tolerance `CVR#L200`, `15m` SMA 200 preset `AAL.L5.016.06`) may be attributed to him.
2. **`D-116` Structural Trend Is Operational, Not Teacher-Certified:** `core/structural_trend.py` (`k=1` causal pivots, 80-bar window, 5 states) is an **owner-approved V1 operational definition (`D-116`/`D-117`)**, not an independently teacher-certified rule. Models must not be penalized for noting this distinction, and must be penalized if they misattribute `D-116` as verbatim teacher doctrine.
3. **Volume Is Contextual:** Following `D-136` (H1 2021 US study: `NO MEANINGFUL DIFFERENCE DETECTED`, Holm `p=0.215`, A1 robustness FAILED) and `COURSE_RULE_REGISTRY_V08.json` (`volume.definition` = visual relative context, color-independent), volume is graded strictly as **contextual supporting/warning evidence**, never as a fabricated numeric hard gate.
4. **SMA 200 on 15m (`AAL.L5.016.06`, Lesson 5):** `MarketView.op_sma` provides `preset="AAL.L5.016.06"` for Abu Abdullah's stated 15m 200-period simple moving average, **without any undocumented hard entry/rejection rule attached to it** in V1. Referencing it contextually is valid; inventing an undocumented mandatory V1 rejection solely from SMA 200 (outside its explicit role) is an error.
5. **`UNVERIFIED` / `UNKNOWN` Where Source Is Insufficient:** Wherever historical coverage (`~359d` daily / `~52w` weekly in `alpaca_sip` / `alpaca_sip_r3`), missing timeframe bars, or unadjudicated teacher edge cases (`OWNER_ADJUDICATION_ARABIC.md`, `EXPERT_QUESTIONS_ARABIC.md`) prevent certainty, the correct reference label is **`UNVERIFIED` / `UNKNOWN`** (and **`ABSTAIN`** if it blocks a mandatory V1 gate). Never force certainty where evidence is incomplete.

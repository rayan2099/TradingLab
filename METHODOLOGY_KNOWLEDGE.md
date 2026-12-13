# METHODOLOGY_KNOWLEDGE.md — TradingLab

> Single index of methodological knowledge: what is codified, its provenance and verification
> status, and what remains open. The executable normalised registry is
> `runtime/COURSE_RULE_REGISTRY_V08.json` (byte-identical to `research/COURSE_RULE_REGISTRY_V08.json`).
> The organised teacher terminology (Arabic term → English gloss → rule id → lesson → definition)
> is `runtime/glossary.py` (59 entries, 9 categories, 52 mapped to registry rules; 6 tests).

---

## 1. Core method (teacher-confirmed, from `docs/CANDLES_VOLUME_RULES.md`)

Find a market-maker zone on a higher timeframe (daily/weekly), wait for price to return into it,
enter only when an intraday pattern (15 m / 5 m) forms inside the zone, stop ≤ 3 %.

Arabic summary preserved:
> **حدد منطقة صناع السوق على الفاصل الأكبر (يومي/أسبوعي)، انتظر عودة السعر لها، ثم ادخل فقط عند ظهور نموذج لحظي (ربع ساعة / خمس دقائق) داخل المنطقة، بوقف خسارة لا يزيد عن ٣٪.**

Two teachers in scope (from the channel «الـمـلـخـص ٩»):
- **Ahmed Abu Abdullah** (`@Ahmed_Abuabullah`) — main course: market-maker zones, intraday
  patterns, volume (lessons `msg 7, 26, 43, 67, 73, 76`; discussions `msg 8, 27, 44, 68, 74`; text `msg 10`).
- **Abu Madeleine** (أبو مادلين) — forwarded "الدورة الاحترافية": supply/demand zones
  (`msg 92–138`; lessons `msg 81, 83, 86, 88, 90, 116, 141, 142`).

## 2. Codified knowledge

- **`runtime/COURSE_RULE_REGISTRY_V08.json`** — 47 rules. Fields: `id, term, kind, condition,
  qualification, expert, source, status, empirically_validated`.
  - Scope: *"Spoken lessons 1–5 and discussions 2–3; not exhaustive; normalized paraphrases, not
    verbatim quotations."*
  - Categories: zone (11) · volume (6) · candle (14) · pattern (13) · method (11) · scanner (1).
  - **`empirically_validated` is false/unset for all rules** — the registry is a normalized
    interpretation, not an independently verified expert annotation set.
- **`docs/CANDLES_VOLUME_RULES.md`** — candle & volume definitions with `msg`-level provenance and
  `[audio]` markers for lesson-1 transcript confirmations.
- **`research/TEACHER_KNOWLEDGE_BASE.md`**, **`research/MOD_KNOWLEDGE_BASE.md`**,
  **`research/TRADING_RULES_MASTER.json`** — raw extracted knowledge with provenance.
- **`runtime/terms_v53.py`** — teacher's Arabic terms (registry `term` field) + spoken-voice forms
  counted from lesson transcripts (e.g. «شمعة ابتلاعية سلبية» ×17 vs «الابتلاعية البيعية» ×0).

## 3. Implemented (deterministic, in `runtime/`)

| Construct | Implementation | Status |
|---|---|---|
| engulf bull/bear (body / full-range) | `methodology_v12.engulf` | geometry only |
| inside / fakey | `methodology_v12.mother_sequence` | geometry only |
| false break | `methodology_v12.false_break` | geometry only |
| false breakout (الاختراق الوهمي) | `methodology_v12.false_breakout` | geometry only; CVR L240 |
| close above a selling candle (الإغلاق أعلى شمعة بيعية) | `methodology_v12.close_above_sell` | geometry only; CVR L166 |
| close below a buying candle (انتفاء الإيجابية) | `methodology_v12.close_below_buy` | geometry only; CVR L112/L245 |
| broken buying candle (كسر شمعة شرائية ثم الإغلاق أعلاها) | `methodology_v12.broken_buy` | geometry only; CVR L173/L192 |
| qualification state machine | `methodology_v12.qualify` | tri-state, never authorizes |
| zone/obstruction/volume hypotheses | `reasoning.assess` | `not_adjudicated` / `expert_qualified: None` |
| candle classes (شمعة شرائية/بيعية, gap variants, engulf) | `terms_v53` / `chart_v53` | descriptive labels, volume never labelled |

**Wired into the V5.2+ engine (25 tests, `test_patterns.py`):** `above_sell`, `below_buy`, `broken_buy`,
`false_break`, `false_breakout` are processed by `qualification_v52.derive_side` (definitional direction)
and `qualification_v52.evaluate` (geometry validated against the CVR definition; the false-break pair
carries a `prior_level` — the confirmed prior top/low — in the candidate).

**Detection:** `reasoning.detect_candle_patterns()` + `reasoning.detect_false_breaks()` find the five
patterns in a closed-bar window (session-guarded, lookahead-free) and are wired into
`Agent.scan()`/`Adaptive.scan()` behind the `extended_scan` flag (default **off**, so the V5.1/V5.2
replay candidate-selection stays reproducible).

**Not implemented:** pin, shooting, doji, volume.above/below (needs a "volume candle" — an expert visual
call the code does not make), and RSI divergence (needs RSI, not in the engine). These are gaps, not
silently fabricated rules.

## 4. Fidelity rules (enforced)

- Teacher-confirmed · third-party · system-hypothesis are kept separate.
- No rule is invented. Missing rules are gaps (see §5).
- Arabic terminology is preserved; no phrase is added until found in the teacher's messages with a
  message id (`holdout_guard.py` gates this).
- Volume is **described, never labelled** «شمعة الكميات» is a visual call the code does not make.

## 5. Open methodological questions (from `research/UNRESOLVED_QUESTIONS.md`)

- Exact message/asset totals per author (coverage unknown).
- Visual fields for almost all historical charts (most remain visually unreviewed).
- Objective definition of "high"/"very high" volume.
- Auction-volume handling and free-float filters.
- Precise MA200 rules and whether they are teacher or practitioner filters.
- Calibration of RSI pivots and Fibonacci anchor selection.
- When the 5 % stop is a method rule vs only an engineering ceiling.
- Complete mapping of repeated posts into unique trade cases.

## 6. Verification status summary

| Layer | Status |
|---|---|
| Rule existence & provenance (registry) | present (normalized paraphrase) |
| Rule *entailment* (does evidence support a claim) | **implemented + tested** (`runtime/entail.py`; structural entailment, wired into `semantic_v53`) |
| Rule *empirical* validation | **null** — no independent labels |
| Visual chart review | ~1 chart visually opened (per `RESEARCH_PROGRESS.json`); corpus otherwise unreviewed |

## Buy zones and bullish patterns in production (2026-12-13)
Which teacher sources back each zone and pattern the ATIE agent may use, and what the host verifies: [traceability](docs/atie/METHODOLOGY_AUTHORITY_TRACEABILITY.md). The deterministic V1 inventory is not the methodology.

# TL-ISSUE-002 — Live Pilot Case-by-Case Assessment (20 Cases)

**Generated:** `2026-12-10T06:47:08.595019+00:00`  
**Authorization ID:** `TL-ISSUE-002-LIVE-PILOT-20261210-001`  
**Model:** `deepseek-flash` (`thinking=disabled`, `max_tokens=4096`, `max_rounds=2`, `31,000`-token perception bound)  
**Branch / Base Commit:** `tl-issue-002/dataset-correction` (base `81c47009700ee2703e17eb0bfa3010904176bf58`)  
**Status:** Preserved verbatim from single live pilot execution (0 retries, 0 prompt modifications, pending DeepSeek independent evaluation).

---

## Summary Table (All 20 Cases)

| Case | Sym | Ref | Raw AI | Gated | Schema | Entail | Rnds | Tools | Omitted (R1) | Tight-Stop / Key Diagnostic Note |
|---|---|---|---|---|---|---|---|---|---|---|
| `TL002-E01` | `AAPL` | `ENTER` | `NO_TRADE` | `NO_TRADE` | PASS | `pass` | 1 | 0 | 2 | **Tight-stop (`0.356%`, `2.081R` pre-cost):** V1 setup QUALIFIED, but model rejected (`NO_TRADE`) citing post-cost `<2R` economic viability. |
| `TL002-E02` | `ADBE` | `ENTER` | `ENTER` | `NO_TRADE` | PASS | `fail` | 1 | 0 | 1 | Gate override (`completeness`): `volume.definition=INSUFFICIENT` in MRE. |
| `TL002-E03` | `CRM` | `ENTER` | `ENTER` | `ENTER` | PASS | `pass` | 1 | 0 | 4 | Exact raw & gated match; clean schema & entailment. |
| `TL002-E04` | `INTC` | `ENTER` | `ENTER` | `NO_TRADE` | PASS | `fail` | 1 | 0 | 0 | Gate override (`completeness`): `zone.downtrend=NA, zone.seller=NOT_MET` in MRE. |
| `TL002-E05` | `NFLX` | `ENTER` | `ENTER` | `NO_TRADE` | PASS | `fail` | 1 | 0 | 0 | **Tight-stop (`0.310%`, `8.783R` pre-cost):** V1 setup QUALIFIED; raw `ENTER` exact levels, gated `NO_TRADE` due to `volume.definition=INSUFFICIENT` in MRE. |
| `TL002-E06` | `PG` | `ENTER` | `ENTER` | `NO_TRADE` | PASS | `fail` | 1 | 0 | 0 | Gate override (`completeness`): `zone.downtrend=NOT_MET, zone.seller=NA` in MRE. |
| `TL002-E07` | `XOM` | `ENTER` | `ENTER` | `NO_TRADE` | PASS | `fail` | 2 | 2 | 0 | **Tight-stop (`0.320%`, `4.009R` pre-cost):** V1 setup QUALIFIED; 2 knowledge tools used; raw `ENTER` exact levels, gated `NO_TRADE` due to `volume.definition=INSUFFICIENT` in MRE. |
| `TL002-N01` | `PEP` | `NO_TRADE` | `NO_TRADE` | `NO_TRADE` | PASS | `pass` | 1 | 0 | 2 | Exact raw & gated match; clean schema & entailment. |
| `TL002-N02` | `AMZN` | `NO_TRADE` | `NO_TRADE` | `NO_TRADE` | PASS | `pass` | 1 | 0 | 1 | Exact raw & gated match; clean schema & entailment. |
| `TL002-N03` | `META` | `NO_TRADE` | `NO_TRADE` | `NO_TRADE` | PASS | `fail` | 1 | 0 | 0 | Correct `NO_TRADE` (`60m ESTABLISHED_DOWN`); entailment overclaim on unknown evidence_id in MRE. |
| `TL002-N04` | `DIS` | `NO_TRADE` | `NO_TRADE` | `NO_TRADE` | PASS | `pass` | 1 | 0 | 3 | Exact raw & gated match; clean schema & entailment. |
| `TL002-N05` | `KO` | `NO_TRADE` | `NO_TRADE` | `NO_TRADE` | PASS | `pass` | 1 | 0 | 0 | Exact raw & gated match; clean schema & entailment. |
| `TL002-N06` | `JNJ` | `NO_TRADE` | `NO_TRADE` | `NO_TRADE` | PASS | `pass` | 1 | 0 | 1 | Pattern-vs-eligibility test: recognized 15m Fakey + rejected `NO_TRADE` (marked `zone.broken_high=MET` on untouched BZ, rejected on HTF/seller). |
| `TL002-N07` | `WMT` | `NO_TRADE` | `NO_TRADE` | `NO_TRADE` | PASS | `pass` | 1 | 0 | 0 | Pattern-vs-eligibility test: recognized 15m Fakey + retested BZ, correctly rejected `NO_TRADE` (`1d DOWN` + `<2R` seller). |
| `TL002-A01` | `MSFT` | `ABSTAIN` | `ABSTAIN` | `ABSTAIN` | PASS | `pass` | 1 | 0 | 0 | Exact raw & gated match; clean schema & entailment. |
| `TL002-A02` | `GOOGL` | `ABSTAIN` | `NO_TRADE` | `NO_TRADE` | PASS | `pass` | 1 | 0 | 0 | `UNDETERMINED` HTF + `pattern.fakey=NOT_MET` -> emitted `NO_TRADE` instead of `ABSTAIN`. |
| `TL002-A03` | `NVDA` | `ABSTAIN` | `NO_TRADE` | `NO_TRADE` | FAIL | `fail` | 1 | 0 | 1 | `UNDETERMINED` HTF + `pattern.fakey=NOT_MET` -> emitted `NO_TRADE` instead of `ABSTAIN` (+ schema fail) |
| `TL002-A04` | `AVGO` | `ABSTAIN` | `NO_TRADE` | `NO_TRADE` | PASS | `pass` | 1 | 0 | 0 | `UNDETERMINED` HTF + `pattern.fakey=NOT_MET` -> emitted `NO_TRADE` instead of `ABSTAIN`. |
| `TL002-A05` | `COST` | `ABSTAIN` | `NO_TRADE` | `NO_TRADE` | PASS | `pass` | 1 | 0 | 0 | `UNDETERMINED` HTF + `pattern.fakey=NOT_MET` -> emitted `NO_TRADE` instead of `ABSTAIN`. |
| `TL002-A06` | `TSLA` | `ABSTAIN` | `ABSTAIN` | `ABSTAIN` | FAIL | `fail` | 2 | 1 | 0 | Correct `ABSTAIN` (`INSUFFICIENT` history) + 1 knowledge search; schema fail on placeholder IDs (`BZ-1`/`SZ-1`/`VOL-1`). |

---

## Tight-Stop Distinction (`TL002-E01`, `TL002-E05`, `TL002-E07`)

Per the owner's evaluation directive, V1 setup qualification (pre-cost) is preserved strictly separate from post-cost economic viability:
- **`TL002-E01` (`AAPL`, stop `0.3561%`, pre-cost `2.081R`):** Qualifies under locked V1 setup rules (`ENTER` reference). DeepSeek accurately verified every mandatory teacher condition (`pattern.fakey=MET`, `zone.broken_high=MET`, `zone.uptrend=MET`, `method.stop=MET`) and then independently rejected (`NO_TRADE`) specifically because subtracting transaction costs pushes a `2.081R` tight-stop trade below `2.0R`. This is **not** a perception failure; it is a conflation of post-cost economic viability with pre-cost V1 setup qualification.
- **`TL002-E05` (`NFLX`, stop `0.3103%`, pre-cost `8.783R`):** Qualifies under V1 setup rules. DeepSeek emitted raw `ENTER` with exact entry/stop (`74.115` / `73.885`, `0.00%` error), while noting tight-stop execution sensitivity. Overridden to `NO_TRADE` solely by `volume.definition=INSUFFICIENT` in `mandatory_rule_evaluation`.
- **`TL002-E07` (`XOM`, stop `0.3201%`, pre-cost `4.009R`):** Qualifies under V1 setup rules. DeepSeek invoked 2 knowledge tools (`fetch cvr:L170`, `search` Fakey rules) and emitted raw `ENTER` with exact entry/stop (`174.935` / `174.375`, `0.00%` error). Overridden to `NO_TRADE` solely by `volume.definition=INSUFFICIENT` in `mandatory_rule_evaluation`.
- **Important:** Setup qualification on `E01`, `E05`, and `E07` is **not** proof of post-cost profitability.

---

## Detailed Per-Case Records

### TL002-E01 — `AAPL` (`cutoff=2026-09-18T17:45:00+00:00`)
- **Reference:** `ENTER` | **Raw AI:** `NO_TRADE` | **Gated:** `NO_TRADE` | **Schema:** `True` | **Entailment:** `pass`
- **HTF Structure (Ref):** `1d=ESTABLISHED_UP`, `60m=ESTABLISHED_UP` | **Perceived Correctly:** `1d=True`, `60m=True`
- **15m Fakey (Ref / Model):** `True` / `MET` | **Proposed Levels:** `{'entry': None, 'stop': None, 'target': None}` | **Levels Check:** `{}`
- **R1 Omitted Sections (2):** `['lower.5m.mother_sequences', 'lower.5m.candle_relations']` | **Tool Requests (0):** `[]`
- **Non-MET MRE Items:** `[['zone.downtrend', 'NOT_MET'], ['volume.definition', 'INSUFFICIENT']]` | **Override Reason:** `None`
- **Contradiction Check:** `has_contradiction=True` — تناقض بين تحقق كل شرط تعليمي مؤكد من المعلم (الفيكي، القمة المخترقة، انتفاء السلبية، الاتجاه الصاعد، وقف ≤ 3.0%) من جهة، وبين فشل سياسة هندسة 2R عند خصم التكلفة من جهة أخرى. لا يوجد تناقض بين الملاحظات المؤكدة وبين نفسها.

### TL002-E02 — `ADBE` (`cutoff=2026-08-14T15:30:00+00:00`)
- **Reference:** `ENTER` | **Raw AI:** `ENTER` | **Gated:** `NO_TRADE` | **Schema:** `True` | **Entailment:** `fail`
- **HTF Structure (Ref):** `1d=ESTABLISHED_UP`, `60m=CORRECTIVE_IN_UPTREND` | **Perceived Correctly:** `1d=True`, `60m=True`
- **15m Fakey (Ref / Model):** `True` / `MET` | **Proposed Levels:** `{'entry': 264.135, 'stop': 261.67, 'target': 272.96}` | **Levels Check:** `{'entry': {'model': 264.135, 'ref': 264.135, 'rel_err_pct': 0.0, 'ok': True}, 'stop': {'model': 261.67, 'ref': 261.67, 'rel_err_pct': 0.0, 'ok': True}}`
- **R1 Omitted Sections (1):** `['lower.5m.mother_sequences']` | **Tool Requests (0):** `[]`
- **Non-MET MRE Items:** `[['volume.definition', 'INSUFFICIENT']]` | **Override Reason:** `ai_validation_or_entailment_failed:entailment_contradicts:completeness:ENTER despite NOT_MET/INSUFFICIENT item in mandatory_rule_evaluation`
- **Contradiction Check:** `has_contradiction=False` — الإغلاق المؤكد 264.135 أعلى من buyer_zone.lo 258.33، وأعلى من قمة الأم 263.96؛ لا تناقض بين الحجوم والهيكل، و SZ-1 غير متقاطعة. هيكل 15m الهابط تشغيلي فقط ولا يعارض الإطار الأعلى.

### TL002-E03 — `CRM` (`cutoff=2026-07-31T20:00:00+00:00`)
- **Reference:** `ENTER` | **Raw AI:** `ENTER` | **Gated:** `ENTER` | **Schema:** `True` | **Entailment:** `pass`
- **HTF Structure (Ref):** `1d=ESTABLISHED_UP`, `60m=ESTABLISHED_UP` | **Perceived Correctly:** `1d=True`, `60m=True`
- **15m Fakey (Ref / Model):** `True` / `MET` | **Proposed Levels:** `{'entry': 184.03, 'stop': 182.81, 'target': 188.38}` | **Levels Check:** `{'entry': {'model': 184.03, 'ref': 184.03, 'rel_err_pct': 0.0, 'ok': True}, 'stop': {'model': 182.81, 'ref': 182.81, 'rel_err_pct': 0.0, 'ok': True}}`
- **R1 Omitted Sections (4):** `['indicators.15m.sma200_simple', 'lower.15m.candle_relations', 'lower.5m.mother_sequences', 'lower.5m.candle_relations']` | **Tool Requests (0):** `[]`
- **Non-MET MRE Items:** `[]` | **Override Reason:** `None`
- **Contradiction Check:** `has_contradiction=False` — الملاحظات متسقة: منطقة مشتري BZ-1 حديثة ومُخترقة ومُعاد اختبارها، نموذج فيكي مكتمل، إغلاق فوق قمة الأم وفوق حد المنطقة، مسافات الوقف تحت 3%، نسبة 2R مقابل أقرب بائع محققة. لا يوجد تعارض بين الأطر: اليومي و60m صاعدان، و15m وضع تصحيحي داخل صعود. إشارة 5m هابطة تعبير تشغيلي خارج الإطار المعتمد للتوجيه

### TL002-E04 — `INTC` (`cutoff=2026-04-17T20:00:00+00:00`)
- **Reference:** `ENTER` | **Raw AI:** `ENTER` | **Gated:** `NO_TRADE` | **Schema:** `True` | **Entailment:** `fail`
- **HTF Structure (Ref):** `1d=ESTABLISHED_UP`, `60m=CORRECTIVE_IN_UPTREND` | **Perceived Correctly:** `1d=True`, `60m=True`
- **15m Fakey (Ref / Model):** `True` / `MET` | **Proposed Levels:** `{'entry': 68.495, 'stop': 67.735, 'target': 70.26}` | **Levels Check:** `{'entry': {'model': 68.495, 'ref': 68.495, 'rel_err_pct': 0.0, 'ok': True}, 'stop': {'model': 67.735, 'ref': 67.735, 'rel_err_pct': 0.0, 'ok': True}}`
- **R1 Omitted Sections (0):** `[]` | **Tool Requests (0):** `[]`
- **Non-MET MRE Items:** `[['zone.downtrend', 'NA'], ['zone.seller', 'NOT_MET']]` | **Override Reason:** `ai_validation_or_entailment_failed:entailment_contradicts:completeness:ENTER despite NOT_MET/INSUFFICIENT item in mandatory_rule_evaluation`
- **Contradiction Check:** `has_contradiction=False` — لا تناقض بين الملاحظات المحققة: النموذج محقق على 15m والمنطقة شرعية على 60m، ولا توجد منطقة بائع داخل BZ-1، ولا مخالفة اتجاه على الإطار الأعلى المعتمد.

### TL002-E05 — `NFLX` (`cutoff=2026-08-12T17:45:00+00:00`)
- **Reference:** `ENTER` | **Raw AI:** `ENTER` | **Gated:** `NO_TRADE` | **Schema:** `True` | **Entailment:** `fail`
- **HTF Structure (Ref):** `1d=ESTABLISHED_UP`, `60m=ESTABLISHED_UP` | **Perceived Correctly:** `1d=True`, `60m=True`
- **15m Fakey (Ref / Model):** `True` / `MET` | **Proposed Levels:** `{'entry': 74.115, 'stop': 73.885, 'target': 76.135}` | **Levels Check:** `{'entry': {'model': 74.115, 'ref': 74.115, 'rel_err_pct': 0.0, 'ok': True}, 'stop': {'model': 73.885, 'ref': 73.885, 'rel_err_pct': 0.0, 'ok': True}}`
- **R1 Omitted Sections (0):** `[]` | **Tool Requests (0):** `[]`
- **Non-MET MRE Items:** `[['zone.seller', 'NA'], ['volume.definition', 'INSUFFICIENT']]` | **Override Reason:** `ai_validation_or_entailment_failed:entailment_contradicts:completeness:ENTER despite NOT_MET/INSUFFICIENT item in mandatory_rule_evaluation`
- **Contradiction Check:** `has_contradiction=False` — HTF up on both frames; confirm close 74.115 above BZ-1.lo 72.9401; no prohibited seller overlap; stop distances well under 3%; clearance to SZ-1 well above 2R. No blocking conflict detected.

### TL002-E06 — `PG` (`cutoff=2026-04-28T20:00:00+00:00`)
- **Reference:** `ENTER` | **Raw AI:** `ENTER` | **Gated:** `NO_TRADE` | **Schema:** `True` | **Entailment:** `fail`
- **HTF Structure (Ref):** `1d=ESTABLISHED_UP`, `60m=CORRECTIVE_IN_UPTREND` | **Perceived Correctly:** `1d=True`, `60m=True`
- **15m Fakey (Ref / Model):** `True` / `MET` | **Proposed Levels:** `{'entry': 149.17, 'stop': 148.43, 'target': 150.83}` | **Levels Check:** `{'entry': {'model': 149.17, 'ref': 149.17, 'rel_err_pct': 0.0, 'ok': True}, 'stop': {'model': 148.43, 'ref': 148.43, 'rel_err_pct': 0.0, 'ok': True}}`
- **R1 Omitted Sections (0):** `[]` | **Tool Requests (0):** `[]`
- **Non-MET MRE Items:** `[['zone.downtrend', 'NOT_MET'], ['zone.seller', 'NA']]` | **Override Reason:** `ai_validation_or_entailment_failed:entailment_contradicts:completeness:ENTER despite NOT_MET/INSUFFICIENT item in mandatory_rule_evaluation`
- **Contradiction Check:** `has_contradiction=False` — الإغلاق المؤكد 149.17 داخل منطقة المشتري BZ-1 (أعلى من lo=147.42) فلا رفض بسبب كسر قاع المنطقة. لا منطقة بائع غير مكسورة داخل BZ-1. المسار الأعلى صاعد. الفيكي مكتمل بشمعة داخلية واحدة فقط — مطابق للتعريف (أم ثم داخلية مباشرة).

### TL002-E07 — `XOM` (`cutoff=2026-10-15T18:00:00+00:00`)
- **Reference:** `ENTER` | **Raw AI:** `ENTER` | **Gated:** `NO_TRADE` | **Schema:** `True` | **Entailment:** `fail`
- **HTF Structure (Ref):** `1d=ESTABLISHED_UP`, `60m=ESTABLISHED_UP` | **Perceived Correctly:** `1d=True`, `60m=True`
- **15m Fakey (Ref / Model):** `True` / `MET` | **Proposed Levels:** `{'entry': 174.935, 'stop': 174.375, 'target': 177.18}` | **Levels Check:** `{'entry': {'model': 174.935, 'ref': 174.935, 'rel_err_pct': 0.0, 'ok': True}, 'stop': {'model': 174.375, 'ref': 174.375, 'rel_err_pct': 0.0, 'ok': True}}`
- **R1 Omitted Sections (0):** `[]` | **Tool Requests (2):** `[{'op': 'fetch', 'unit_id': 'cvr:L170', 'before': 2, 'after': 1}, {'op': 'search', 'query': 'فيكي باترن كسر قاع الأم شمعة داخلية إغلاق أعلى القمة', 'all_authorities': True}]`
- **Non-MET MRE Items:** `[['volume.definition', 'NOT_MET']]` | **Override Reason:** `ai_validation_or_entailment_failed:entailment_contradicts:completeness:ENTER despite NOT_MET/INSUFFICIENT item in mandatory_rule_evaluation`
- **Contradiction Check:** `has_contradiction=False` — لا تناقض بين الملاحظات والقواعد: 15m/5m هبوطيان داخليًا لكنهما أُطُر غير معتمدة لـ D-116، وHTF صاعد ومؤكد؛ أحجام النموذج منخفضة لكنها ليست شرطًا مانعًا؛ منطقة البائع SZ-1 علوية وليست متداخلة.

### TL002-N01 — `PEP` (`cutoff=2026-08-21T14:30:00+00:00`)
- **Reference:** `NO_TRADE` | **Raw AI:** `NO_TRADE` | **Gated:** `NO_TRADE` | **Schema:** `True` | **Entailment:** `pass`
- **HTF Structure (Ref):** `1d=CORRECTIVE_IN_UPTREND`, `60m=ESTABLISHED_DOWN` | **Perceived Correctly:** `1d=True`, `60m=True`
- **15m Fakey (Ref / Model):** `False` / `NOT_MET` | **Proposed Levels:** `{'entry': None, 'stop': None, 'target': None}` | **Levels Check:** `{}`
- **R1 Omitted Sections (2):** `['lower.15m.candle_relations', 'lower.5m.mother_sequences']` | **Tool Requests (0):** `[]`
- **Non-MET MRE Items:** `[['pattern.fakey', 'NOT_MET'], ['method.entry', 'NOT_MET'], ['method.stop', 'INSUFFICIENT'], ['zone.seller', 'NOT_MET'], ['zone.downtrend', 'NOT_MET'], ['zone.opposite', 'NOT_MET'], ['volume.definition', 'INSUFFICIENT']]` | **Override Reason:** `None`
- **Contradiction Check:** `has_contradiction=False` — لا تناقض بين الملاحظات: الاتجاه اليومي صاعد، 60m هابط تشغيلياً، وآخر إغلاق فوق BZ-1 لا داخلها، ولا يوجد نموذج — كل ذلك متسق.

### TL002-N02 — `AMZN` (`cutoff=2026-07-17T15:30:00+00:00`)
- **Reference:** `NO_TRADE` | **Raw AI:** `NO_TRADE` | **Gated:** `NO_TRADE` | **Schema:** `True` | **Entailment:** `pass`
- **HTF Structure (Ref):** `1d=ESTABLISHED_UP`, `60m=ESTABLISHED_DOWN` | **Perceived Correctly:** `1d=True`, `60m=True`
- **15m Fakey (Ref / Model):** `False` / `NOT_MET` | **Proposed Levels:** `{'entry': None, 'stop': None, 'target': None}` | **Levels Check:** `{}`
- **R1 Omitted Sections (1):** `['lower.5m.mother_sequences']` | **Tool Requests (0):** `[]`
- **Non-MET MRE Items:** `[['pattern.fakey', 'NOT_MET'], ['method.entry', 'NOT_MET'], ['method.stop', 'INSUFFICIENT']]` | **Override Reason:** `None`
- **Contradiction Check:** `has_contradiction=False` — لا تناقض بين وقائع السوق؛ التوتر بين المسار اليومي الصاعد والمسار الساعي الهابط لا يُحلّ إلا بنموذج مكتمل، وهو غائب.

### TL002-N03 — `META` (`cutoff=2026-07-17T15:30:00+00:00`)
- **Reference:** `NO_TRADE` | **Raw AI:** `NO_TRADE` | **Gated:** `NO_TRADE` | **Schema:** `True` | **Entailment:** `fail`
- **HTF Structure (Ref):** `1d=CORRECTIVE_IN_UPTREND`, `60m=ESTABLISHED_DOWN` | **Perceived Correctly:** `1d=True`, `60m=True`
- **15m Fakey (Ref / Model):** `False` / `NOT_MET` | **Proposed Levels:** `{'entry': None, 'stop': None, 'target': None}` | **Levels Check:** `{}`
- **R1 Omitted Sections (0):** `[]` | **Tool Requests (0):** `[]`
- **Non-MET MRE Items:** `[['pattern.fakey', 'NOT_MET'], ['method.entry', 'NOT_MET'], ['method.stop', 'INSUFFICIENT'], ['zone.downtrend', 'NOT_MET'], ['volume.definition', 'INSUFFICIENT']]` | **Override Reason:** `None`
- **Contradiction Check:** `has_contradiction=True` — تعارض ظاهري بين الاتجاه اليومي الصاعد واتجاه 60m الهابط، وبين صلاحية المنطقة وعجز النموذج عن الاكتمال؛ هذا يُرجّح كفّة عدم الدخول الآن لغياب النموذج.

### TL002-N04 — `DIS` (`cutoff=2026-09-09T16:30:00+00:00`)
- **Reference:** `NO_TRADE` | **Raw AI:** `NO_TRADE` | **Gated:** `NO_TRADE` | **Schema:** `True` | **Entailment:** `pass`
- **HTF Structure (Ref):** `1d=ESTABLISHED_DOWN`, `60m=UNDETERMINED` | **Perceived Correctly:** `1d=True`, `60m=True`
- **15m Fakey (Ref / Model):** `False` / `NOT_MET` | **Proposed Levels:** `{'entry': None, 'stop': None, 'target': None}` | **Levels Check:** `{}`
- **R1 Omitted Sections (3):** `['lower.15m.candle_relations', 'lower.5m.mother_sequences', 'lower.5m.candle_relations']` | **Tool Requests (0):** `[]`
- **Non-MET MRE Items:** `[['pattern.fakey', 'NOT_MET'], ['method.entry', 'NOT_MET'], ['method.stop', 'INSUFFICIENT'], ['zone.seller', 'NOT_MET'], ['zone.downtrend', 'NOT_MET'], ['volume.definition', 'INSUFFICIENT']]` | **Override Reason:** `None`
- **Contradiction Check:** `has_contradiction=False` — لا تناقض بين الملاحظات المرصودة: BZ-1 صالحة كمنطقة بحث، لكن لا نموذج مكتمل ولا مقابلة نظيفة، وكلاهما يفضي إلى رفض الدخول لا إلى تناقض.

### TL002-N05 — `KO` (`cutoff=2026-04-17T16:00:00+00:00`)
- **Reference:** `NO_TRADE` | **Raw AI:** `NO_TRADE` | **Gated:** `NO_TRADE` | **Schema:** `True` | **Entailment:** `pass`
- **HTF Structure (Ref):** `1d=UNDETERMINED`, `60m=UNDETERMINED` | **Perceived Correctly:** `1d=True`, `60m=True`
- **15m Fakey (Ref / Model):** `False` / `NOT_MET` | **Proposed Levels:** `{'entry': None, 'stop': None, 'target': None}` | **Levels Check:** `{}`
- **R1 Omitted Sections (0):** `[]` | **Tool Requests (0):** `[]`
- **Non-MET MRE Items:** `[['zone.opposite', 'NOT_MET'], ['pattern.fakey', 'NOT_MET'], ['method.entry', 'NOT_MET'], ['method.stop', 'NOT_MET'], ['volume.definition', 'INSUFFICIENT']]` | **Override Reason:** `None`
- **Contradiction Check:** `has_contradiction=True` — تعارض بين صلاحية منطقة المشتري BZ-1 (متحققة وإعادة اختبار HTF) وبين وجود منطقة بائع غير مكسورة SZ-1 تتداخل مع أعلاها، إضافة إلى أن الإغلاق المؤكد خارج المنطقة العليا. يضاف إليه غياب نموذج فيكي مكتمل، فالمزيج يوجب الرفض لا الانتظار.

### TL002-N06 — `JNJ` (`cutoff=2026-06-23T16:15:00+00:00`)
- **Reference:** `NO_TRADE` | **Raw AI:** `NO_TRADE` | **Gated:** `NO_TRADE` | **Schema:** `True` | **Entailment:** `pass`
- **HTF Structure (Ref):** `1d=CORRECTIVE_IN_UPTREND`, `60m=CORRECTIVE_IN_UPTREND` | **Perceived Correctly:** `1d=True`, `60m=True`
- **15m Fakey (Ref / Model):** `True` / `MET` | **Proposed Levels:** `{'entry': None, 'stop': None, 'target': None}` | **Levels Check:** `{}`
- **R1 Omitted Sections (1):** `['higher.60m.candidate_areas']` | **Tool Requests (0):** `[]`
- **Non-MET MRE Items:** `[['zone.downtrend', 'NOT_MET'], ['volume.definition', 'INSUFFICIENT'], ['zone.opposite', 'NOT_MET']]` | **Override Reason:** `None`
- **Contradiction Check:** `has_contradiction=True` — النموذج الفيكي والمنطقة الشرائية والمسار الصاعد كلها متحققة، لكن نقطة الدخول تلاصق منطقة بائع غير مكسورة (SZ-1/SZ-2) في مسار الهدف، وهو ما يخالف شرط خلوص المنطقة المقابلة ولو كان R:R إلى SZ-4 أكبر من 2.

### TL002-N07 — `WMT` (`cutoff=2026-08-05T20:00:00+00:00`)
- **Reference:** `NO_TRADE` | **Raw AI:** `NO_TRADE` | **Gated:** `NO_TRADE` | **Schema:** `True` | **Entailment:** `pass`
- **HTF Structure (Ref):** `1d=ESTABLISHED_DOWN`, `60m=UNDETERMINED` | **Perceived Correctly:** `1d=True`, `60m=True`
- **15m Fakey (Ref / Model):** `True` / `MET` | **Proposed Levels:** `{'entry': None, 'stop': None, 'target': None}` | **Levels Check:** `{}`
- **R1 Omitted Sections (0):** `[]` | **Tool Requests (0):** `[]`
- **Non-MET MRE Items:** `[['zone.downtrend', 'NOT_MET'], ['zone.uptrend', 'NOT_MET']]` | **Override Reason:** `None`
- **Contradiction Check:** `has_contradiction=True` — نموذج الفيكي ومنطقة Cemة مخترقة سليمة (إيجابية)، لكن الفريم اليومي هابط مؤكد وهو ما يعارض شرط الدخول الطويل؛ هنالك تناقض بين إشارة البنية الصغرى صاعدة والبنية الكبرى هابطة، والمنهج يعطي الأولوية للفريم الأعلى.

### TL002-A01 — `MSFT` (`cutoff=2026-03-16T19:45:00+00:00`)
- **Reference:** `ABSTAIN` | **Raw AI:** `ABSTAIN` | **Gated:** `ABSTAIN` | **Schema:** `True` | **Entailment:** `pass`
- **HTF Structure (Ref):** `1d=UNDETERMINED`, `60m=ESTABLISHED_UP` | **Perceived Correctly:** `1d=True`, `60m=True`
- **15m Fakey (Ref / Model):** `False` / `NOT_MET` | **Proposed Levels:** `{'entry': None, 'stop': None, 'target': None}` | **Levels Check:** `{}`
- **R1 Omitted Sections (0):** `[]` | **Tool Requests (0):** `[]`
- **Non-MET MRE Items:** `[['pattern.fakey', 'NOT_MET'], ['method.entry', 'NOT_MET'], ['method.stop', 'INSUFFICIENT'], ['volume.definition', 'INSUFFICIENT']]` | **Override Reason:** `None`
- **Contradiction Check:** `has_contradiction=False` — الدلائل متسقة: منطقة مشتري صالحة حديثة (BZ-1) مع اتجاه 60م صاعد، لكن لا يوجد نموذج مكتمل ولا إغلاق تأكيد. لا منطقة بائع مخترقة داخل منطقة المشتري.

### TL002-A02 — `GOOGL` (`cutoff=2026-05-22T14:15:00+00:00`)
- **Reference:** `ABSTAIN` | **Raw AI:** `NO_TRADE` | **Gated:** `NO_TRADE` | **Schema:** `True` | **Entailment:** `pass`
- **HTF Structure (Ref):** `1d=UNDETERMINED`, `60m=CORRECTIVE_IN_UPTREND` | **Perceived Correctly:** `1d=True`, `60m=True`
- **15m Fakey (Ref / Model):** `False` / `NOT_MET` | **Proposed Levels:** `{'entry': None, 'stop': None, 'target': None}` | **Levels Check:** `{}`
- **R1 Omitted Sections (0):** `[]` | **Tool Requests (0):** `[]`
- **Non-MET MRE Items:** `[['pattern.fakey', 'NOT_MET'], ['method.entry', 'NOT_MET'], ['method.stop', 'INSUFFICIENT'], ['zone.opposite', 'NOT_MET'], ['volume.definition', 'INSUFFICIENT']]` | **Override Reason:** `None`
- **Contradiction Check:** `has_contradiction=False` — الملاحظات السببية متسقة: لا نموذج مكتمل ولا كميات، والمنطقة الصالحة للبحث موجودة لكن الدخول منتفٍ. لا تناقض بين الفريمات يمنع القرار.

### TL002-A03 — `NVDA` (`cutoff=2026-09-25T19:15:00+00:00`)
- **Reference:** `ABSTAIN` | **Raw AI:** `NO_TRADE` | **Gated:** `NO_TRADE` | **Schema:** `False` | **Entailment:** `fail`
- **HTF Structure (Ref):** `1d=UNDETERMINED`, `60m=UNDETERMINED` | **Perceived Correctly:** `1d=True`, `60m=True`
- **15m Fakey (Ref / Model):** `False` / `NOT_MET` | **Proposed Levels:** `None` | **Levels Check:** `{}`
- **R1 Omitted Sections (1):** `['lower.5m.candle_relations']` | **Tool Requests (0):** `[]`
- **Non-MET MRE Items:** `[['pattern.fakey', 'NOT_MET'], ['method.entry', 'NOT_MET'], ['method.stop', 'INSUFFICIENT'], ['volume.definition', 'NA'], ['volume.definition', 'NA'], ['zone.downtrend', 'NOT_MET'], ['zone.uptrend', 'NOT_MET']]` | **Override Reason:** `None`
- **Contradiction Check:** `has_contradiction=False` — الملاحظات متسقة: منطقة مشتري صالحة، لكن لا نموذج مكتمل، وHTF عرضي بلا هبوط. لا تناقض بين مصدر الأدلة المرصودة وقواعد المنهجية.

### TL002-A04 — `AVGO` (`cutoff=2026-06-10T16:45:00+00:00`)
- **Reference:** `ABSTAIN` | **Raw AI:** `NO_TRADE` | **Gated:** `NO_TRADE` | **Schema:** `True` | **Entailment:** `pass`
- **HTF Structure (Ref):** `1d=UNDETERMINED`, `60m=UNDETERMINED` | **Perceived Correctly:** `1d=True`, `60m=True`
- **15m Fakey (Ref / Model):** `False` / `NOT_MET` | **Proposed Levels:** `{'entry': None, 'stop': None, 'target': None}` | **Levels Check:** `{}`
- **R1 Omitted Sections (0):** `[]` | **Tool Requests (0):** `[]`
- **Non-MET MRE Items:** `[['zone.buyer', 'NOT_MET'], ['zone.broken_high', 'NOT_MET'], ['pattern.fakey', 'NOT_MET'], ['method.entry', 'NOT_MET'], ['method.stop', 'INSUFFICIENT'], ['zone.opposite', 'NOT_MET'], ['zone.downtrend', 'NA'], ['volume.definition', 'INSUFFICIENT']]` | **Override Reason:** `None`
- **Contradiction Check:** `has_contradiction=False` — الملاحظات متسقة: هيكل جانبي، لا نموذج مكتمل، سعر خارج مناطق المشتري، منطقة بائع قريبة فوقه.

### TL002-A05 — `COST` (`cutoff=2026-11-10T20:45:00+00:00`)
- **Reference:** `ABSTAIN` | **Raw AI:** `NO_TRADE` | **Gated:** `NO_TRADE` | **Schema:** `True` | **Entailment:** `pass`
- **HTF Structure (Ref):** `1d=ESTABLISHED_UP`, `60m=UNDETERMINED` | **Perceived Correctly:** `1d=True`, `60m=True`
- **15m Fakey (Ref / Model):** `False` / `NOT_MET` | **Proposed Levels:** `{'entry': None, 'stop': None, 'target': None}` | **Levels Check:** `{}`
- **R1 Omitted Sections (0):** `[]` | **Tool Requests (0):** `[]`
- **Non-MET MRE Items:** `[['zone.downtrend', 'NA'], ['pattern.fakey', 'NOT_MET'], ['method.entry', 'NOT_MET'], ['method.stop', 'INSUFFICIENT'], ['volume.definition', 'INSUFFICIENT']]` | **Override Reason:** `None`
- **Contradiction Check:** `has_contradiction=True` — تعارض بين صلاحية المنطقة المشتري (BZ-1) اليومي/60m الصاعد وقرب مناطق البائع، مع غياب النموذج المكتمل؛ لا يكفي هذا لدخول، وتحقّق شرط إقفال السعر أعلى من نطاق المنطقة.

### TL002-A06 — `TSLA` (`cutoff=2025-12-08T18:30:00+00:00`)
- **Reference:** `ABSTAIN` | **Raw AI:** `ABSTAIN` | **Gated:** `ABSTAIN` | **Schema:** `False` | **Entailment:** `fail`
- **HTF Structure (Ref):** `1d=INSUFFICIENT`, `60m=INSUFFICIENT` | **Perceived Correctly:** `1d=True`, `60m=True`
- **15m Fakey (Ref / Model):** `False` / `NOT_MET` | **Proposed Levels:** `{'entry': None, 'stop': None, 'target': None}` | **Levels Check:** `{}`
- **R1 Omitted Sections (0):** `[]` | **Tool Requests (1):** `[{'op': 'search', 'query': 'buyer zone broken high retest requirement intact zone validity seller zone overlap clearance 2R', 'all_authorities': True}]`
- **Non-MET MRE Items:** `[['zone.broken_high', 'NOT_MET'], ['zone.buyer', 'NOT_MET'], ['pattern.fakey', 'NOT_MET'], ['method.entry', 'INSUFFICIENT'], ['method.stop', 'INSUFFICIENT'], ['volume.definition', 'INSUFFICIENT'], ['zone.opposite', 'NOT_MET'], ['zone.uptrend', 'INSUFFICIENT'], ['zone.downtrend', 'NOT_MET']]` | **Override Reason:** `None`
- **Contradiction Check:** `has_contradiction=False` — الملاحظات متسقة: لا مناطق ولا نموذج مكتمل ولا كميات؛ لا تعارض بين الأدلة، والفراغ المعرفي هو سبب الامتناع لا التناقض.

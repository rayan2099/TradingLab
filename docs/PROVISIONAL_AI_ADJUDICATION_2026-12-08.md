# Provisional AI methodological interpretations, Q1 to Q7 (2026-12-08)

**These are not teacher certification and not expert adjudication.** The owner has no qualified human expert at present.
The seven questions in `EXPERT_QUESTIONS_ARABIC.md` stay open; nothing there, in `core/zone_verifier.py`
(`OPEN_BY_TYPE`), in any examination record or in V1 changes because of this file.

## Provenance (applies to every item)

| Field | Value |
|---|---|
| Source | ChatGPT answers, as summarized by the owner in project message `cmsg_01HQSEBXCPjGGo16mFvVNwDu7KTj8uxsow25gvxmC3LDvb` (2026-12-08T17:51:35Z) |
| Class | AI-generated research interpretation, adopted by the owner for experiment only |
| ChatGPT model, version, prompt | UNVERIFIED (not provided) |
| Raw answers | UNVERIFIED (only the owner's summary is held) |
| Material shown to ChatGPT | UNVERIFIED. Q4 names the stock, which the anonymised question sheet does not, so the answers may not have been blind to engine results |
| Teacher support cited | none in the message |
| Experimental status | PROPOSED, UNTESTED |

**Consequence for later assessment.** These readings shape `V2-HYPOTHESIS-01`. If the same AI later labels the frozen
23 cases, agreement with V2 measures consistency with that AI, not correctness. Such labels must be reported as AI
opinion, never as a teacher reference, and a different model family is preferable.

## The interpretations

The English text is the owner's, verbatim. The Arabic line is my summary in the method's terms, not a quotation of
Abu Abdullah.

### Q1. Seller zones
> Distinguish local highs from structurally significant seller areas. Same-session highs may qualify. A lower-timeframe close above an hourly zone does not automatically invalidate hourly opposition. Treat 2R clearance as an experimental engineering restriction, not a universal teacher rule.

التمييز بين القمة المحلية ومنطقة البائع المؤثرة. قمة الجلسة نفسها قد تُعتبر. الإغلاق فوقها على فاصل أصغر لا يُسقطها على الساعة. ومسافة الضعفين قيد هندسي وليست قاعدة للأستاذ.

- Against V1: same-session highs and same-timeframe invalidation are what V1 already does. The 2R label matches the existing code comment ("engineering policy").
- Uncertainty: **high**. "Structurally significant" has no definition, so it cannot be tested as written.

### Q2. Structural pivots
> A candle may simultaneously be a local high and low. This does not establish structural significance. Preserve k=1, k=2 and k=3 observations for comparison.

قد تكون الشمعة قمة وقاعاً محليين معاً، وهذا وحده لا يجعلها قمة مؤثرة. تُحفظ قراءات الجوار بشمعة وشمعتين وثلاث للمقارنة.

- Against V1: V1 already allows both. V1 uses k=1 only.
- Uncertainty: **high** on which width, if any, matches the method.

### Q3. Reclaimed zones
> A previously lost zone may be reconsidered after a fresh close above, departure and subsequent retest. Reclaim alone does not establish entry eligibility.

المنطقة التي أُغلق تحتها قد تعود للنظر بعد إغلاق جديد فوقها ثم ابتعاد ثم إعادة اختبار. الاستعادة وحدها لا تكفي للدخول.

- Against V1: V1 drops a buyer zone permanently at the first close below it.
- Uncertainty: **medium**. "Departure" is not quantified; the experiment reuses V1's existing departure test.

### Q4. Multiple mother candles
> Preserve all geometrically valid candidates. Cluster candidates sharing the same execution opportunity. Never select a mother solely to reduce calculated risk. An inside candle may independently become a mother if its own sequence satisfies the applicable definition. Keep pattern-line risk separate from confirmation-price risk. SMR remains NO_TRADE at the reported confirmation price because actual risk exceeds 3%.

تُحفظ كل شموع الأم الصالحة هندسياً وتُجمع إذا كانت فرصة تنفيذ واحدة، ولا تُختار الأم لمجرد تصغير نسبة الوقف. الشمعة الداخلية قد تكون أماً بنموذجها المستقل. وقف خط النموذج غير الوقف من سعر التأكيد.

- Against V1: the two risk figures are already separate. V1 picks the shortest sequence silently (`ERR-031`) and looks at 4 to 10 candles only, which excludes four of the six SMR mothers.
- SMR check: confirmation-close risk is 3.318% (pinned in `core/test_perception.py`), so NO_TRADE agrees with the arithmetic.
- Uncertainty: **medium**. It does not say which mother sets the 3% pattern-line limit when they disagree.

### Q5. Cross-session fakey
> Permit cross-session geometry as a research hypothesis. A gap, red confirmation candle or earlier upper wick without a close above the mother does not automatically invalidate geometry. Evaluate actual execution risk and context independently.

عبور الفيكي لجلستين فرضية بحثية. الفجوة ولون شمعة التأكيد والذيل السابق فوق الأم دون إغلاق لا تُسقط الشكل بذاتها.

- Against V1: colour and earlier wicks are already ignored. V1 refuses any sequence that crosses a session.
- Uncertainty: **high** (offered as a hypothesis).

### Q6. Three-candle fakey
> Test whether an immediate inside candle followed by a candle sweeping below the mother low and closing above the mother high constitutes a completed pattern. Compare this definition with the existing separate-sweep-and-confirmation requirement. Test both 5m and 15m independently.

اختبار اكتمال الفيكي بثلاث شموع: الأم، ثم داخلية، ثم شمعة تكسر قاع الأم وتغلق فوق أعلاها.

- **Factual correction:** neither the active V1 path nor the practice detector (`practice/engine.py::patterns_at`) has a separate-sweep requirement. With four or more candles V1 already accepts one candle that sweeps and closes above (checked on synthetic candles). The only block on the three-candle form is `min_len=4`. The experiment therefore tests the three-candle form against V1, and the separate-sweep requirement as an additional, stricter variant.
- Uncertainty: **high** (a question to test, not a ruling).

### Q7. Evidence hierarchy
> Evaluate higher-timeframe context, buyer zones, opposing seller zones, completed entry confirmation and actual execution risk. Supplementary RSI or volume cannot automatically override confirmed contradictory evidence.

يُنظر في سياق الفاصل الأكبر ومنطقة المشتري ومنطقة البائع المقابلة واكتمال التأكيد ومخاطرة التنفيذ. ولا يلغي RSI أو الفوليوم دليلاً معاكساً مؤكداً.

- Against V1: V1 requires all of these together and reads no RSI or volume. Nothing to change or test.
- Uncertainty: **low** as a constraint; it gives no way to turn a NO_TRADE into an entry.

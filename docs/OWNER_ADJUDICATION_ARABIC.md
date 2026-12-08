---
tags: [tradinglab, methodology, arabic, adjudication, owner-review]
date: 2026-12-08
status: PENDING_OWNER_OR_TEACHER_ADJUDICATION
---
# وثيقة التحكيم المنهجي الموحدة للمالك — المرجعيات المعلّقة

> **تمييز إلزامي بين الاعتماد والسياسة الهندسية:**  
> - **تقدير أستاذ المنهجية المستقل (`independently_teacher_certified`):** **`0`** حالات معتمدة حتى تاريخه (`Holdout evaluations = 0`).  
> - **السياسات الهندسية المؤقتة أو قرارات المالك:** تمثل ضوابط تشغيلية معتمدة هندسياً داخل النظام ولا يجوز وصفها بأنها «اعتماد رسمي من الأستاذ (أحمد أبو عبدالله)» ما لم يصدر تحكيم صريح من الأستاذ أو المالك استناداً إلى نصّ الأستاذ الأصلي.  
> - **أوضاع A01 وA02 المجمدة:** تبقى نتائج Pilot A01 وPilot A02 (`qualified: false`) محفوظة دون إعادة احتساب بأثر رجعي. (تم إصلاح الخطأ البرمجي المؤكد في فحص ما قبل الاختراق `A01-CASE-06 / SITM` على الشفرة الجديدة، بينما تظل الأسئلة الخمسة أدناه بحاجة لقرار المالك).

---

## السؤال (1): سلبية فاصل الساعة + تكرار الزيارات + القرب الشديد من البائع — حالة `A01-CASE-05` (`AMZN`)

### أ. الشارتات المرفقة
- اليومي: [A01-CASE-05_daily.png](file://~/TradingLab_Data/role_b_pilot/role_b_workspace/inputs/part_a/charts/A01-CASE-05_daily.png)
- الساعة (`60m`): [A01-CASE-05_60m.png](file://~/TradingLab_Data/role_b_pilot/role_b_workspace/inputs/part_a/charts/A01-CASE-05_60m.png)
- الربع ساعة (`15m`): [A01-CASE-05_15m.png](file://~/TradingLab_Data/role_b_pilot/role_b_workspace/inputs/part_a/charts/A01-CASE-05_15m.png)

### ب. التعليم المنهجي الأصلي
- المسار العرضي مقبول مع منطقة مشترين ([CANDLES_VOLUME_RULES.md#L79-L91](file://~/TradingLab_Master/01_Repository/docs/CANDLES_VOLUME_RULES.md#L79)).
- الإغلاق أعلى قمة الأم دون تشدد شكلي: «ولا نحجر واسعاً» ([CANDLES_VOLUME_RULES.md#L174, #L200](file://~/TradingLab_Master/01_Repository/docs/CANDLES_VOLUME_RULES.md#L174)).
- ضعف الإيجابية عند الابتلاعية البيعية / الكسر الوهمي على الفاصل الأكبر ([CANDLES_VOLUME_RULES.md#L553, #L596](file://~/TradingLab_Master/01_Repository/docs/CANDLES_VOLUME_RULES.md#L553)) وهشاشة الدعم بكثرة الزيارات `g#17014` ([CANDLES_VOLUME_RULES.md#L549](file://~/TradingLab_Master/01_Repository/docs/CANDLES_VOLUME_RULES.md#L549)).

### ج. التفسيران المتعارضان
- **الضابط الهندسي المؤقت (`ENTER`):** المسار اليومي والساعة عرضيان (`sideways`)، الإغلاق `257.41 > 257.40` (`+0.01$`)، وقف `0.2836% <= 3%`، والعائد الإسمي `2.274R >= 2.0R` قبل `SZ-1` (`259.07–261.12`).
- **تفسير نموذج التقييم (`NO_TRADE`):** وجود كسر وهمي وابتلاع بيعي وإغلاق سلبي في نفس اليوم على فاصل الساعة (`13:30–15:30 UTC`) أدنى شمعة الفوليوم مع `4` زيارات سابقة لـ `BZ-1` ومسافة اسمية ضيقة (`+0.645%` مقابل كلفة تقديرية `0.40%`).

### د. القرار المطلوب
> هل تبطل **الابتلاعية البيعية وكسر قاع شمعة الفوليوم على فاصل الساعة في نفس اليوم** صلاحية نموذج فاكي ربع ساعة داخل المنطقة اليومية (`NO_TRADE`) أم يُعد الدخول صحيحاً (`ENTER`) ما لم يدخل السعر فعلياً داخل منطقة البائع؟

---

## السؤال (2): أولوية `NO_TRADE` مقابل `ABSTAIN` عند اجتماع اتساع المنطقة (`>8%`) مع دليل سلبي مرجّح — `A01-CASE-01` (`NN`) و`A01-CASE-03` (`WULF`)

### أ. الشارتات المرفقة
- `A01-CASE-01`: [daily](file://~/TradingLab_Data/role_b_pilot/role_b_workspace/inputs/part_a/charts/A01-CASE-01_daily.png) | [60m](file://~/TradingLab_Data/role_b_pilot/role_b_workspace/inputs/part_a/charts/A01-CASE-01_60m.png) | [15m](file://~/TradingLab_Data/role_b_pilot/role_b_workspace/inputs/part_a/charts/A01-CASE-01_15m.png)
- `A01-CASE-03`: [daily](file://~/TradingLab_Data/role_b_pilot/role_b_workspace/inputs/part_a/charts/A01-CASE-03_daily.png) | [60m](file://~/TradingLab_Data/role_b_pilot/role_b_workspace/inputs/part_a/charts/A01-CASE-03_60m.png) | [15m](file://~/TradingLab_Data/role_b_pilot/role_b_workspace/inputs/part_a/charts/A01-CASE-03_15m.png)

### ب. التعليم المنهجي والتفسيران
- تحذير الأستاذ: «لا ترسم المنطقة واسعة» ([CANDLES_VOLUME_RULES.md#L253](file://~/TradingLab_Master/01_Repository/docs/CANDLES_VOLUME_RULES.md#L253))؛ لا يوجد حد رقمي منصوص عند الأستاذ لـ `8%` (المعيار `>8% -> ABSTAIN` هو **سياسة تقييم هندسية**).
- **السياسة الهندسية (`ABSTAIN`):** عندما تتجاوز المنطقة `8%` دون مانع آلي في المرجع الحتمي، يُصنف امتناعاً.
- **قراءة النموذج (`NO_TRADE`):** في `NN` و`WULF` رصد بصرياً شمعة فجوة بيعية وإغلاقاً أدنى شمعة الفوليوم على الساعة فاختار الرفض الصريح (`NO_TRADE`).

### ج. القرار المطلوب
> عند اجتماع منطقة أوسع من `8%` مع إشارة سلبية مرجّحة على فاصل الساعة (ليست ترند هابط صريح)، هل الأولوية لـ **`ABSTAIN`** (لعدم الحسم حول اتساع المنطقة) أم **`NO_TRADE`** (لترجيح السلبية البصرية)؟

---

## السؤال (3): الحد المقبول لاتساع المنطقة اليومية من شمعة واحدة (`>9% – 17%`) مع وقف ربع ساعة `<= 3%` — حالات `TL-EXAM-008/019/028/030` و`A02-CASE-02` (`OUST`)

### أ. الشارتات المرفقة
- [TL-EXAM-008.png](file://~/TradingLab_Data/benchmarks/TL-L003-RESET/v1_audit_deliverables/ai_qualification_prep/charts/TL-EXAM-008.png) (`12.312%`) | [TL-EXAM-019.png](file://~/TradingLab_Data/benchmarks/TL-L003-RESET/v1_audit_deliverables/ai_qualification_prep/charts/TL-EXAM-019.png) (`9.652%`) | [TL-EXAM-028.png](file://~/TradingLab_Data/benchmarks/TL-L003-RESET/v1_audit_deliverables/ai_qualification_prep/charts/TL-EXAM-028.png) (`9.265%`) | [TL-EXAM-030.png](file://~/TradingLab_Data/benchmarks/TL-L003-RESET/v1_audit_deliverables/ai_qualification_prep/charts/TL-EXAM-030.png) (`10.666%`)
- `A02-CASE-02` (`17.182%`): [daily](file://~/TradingLab_Data/role_b_pilot/role_b_workspace/inputs/a02_part_a/charts/A02-CASE-02_daily.png) | [60m](file://~/TradingLab_Data/role_b_pilot/role_b_workspace/inputs/a02_part_a/charts/A02-CASE-02_60m.png) | [15m](file://~/TradingLab_Data/role_b_pilot/role_b_workspace/inputs/a02_part_a/charts/A02-CASE-02_15m.png)

### ب. التعليم المنهجي والتفسيران
- الأصل: القمة المخترقة (`zone.broken_high`, [CANDLES_VOLUME_RULES.md#L93](file://~/TradingLab_Master/01_Repository/docs/CANDLES_VOLUME_RULES.md#L93)) مع نهي الأستاذ عن توسيع رسم المنطقة ([CANDLES_VOLUME_RULES.md#L253](file://~/TradingLab_Master/01_Repository/docs/CANDLES_VOLUME_RULES.md#L253)) واشتراط وقف النموذج `<= 3%` (#L157).
- **التعارض:** هل تبقى المنطقة الواسعة جداً صالحة ما دام وقف النموذج اللحظي `<= 3%` (`ENTER`) أم تُستبعد بحد اتساع (`NO_TRADE` / رسم الجزء الأهم منها فقط) أم تبقى قيد الامتناع (`ABSTAIN`)؟

### ج. القرار المطلوب
> حدّد قاعدة مرجعية نهائية للمناطق ذات الاتساع الكبير (`>8%`–`17%`): صالحة مع وقف `<=3%` (`ENTER`) أم غير صالحة (`NO_TRADE`) أم ممتنع عنها (`ABSTAIN`)؟

---

## السؤال (4): تقادم المنطقة اليومية (`>90–141` يوماً دون كسر إغلاق) — حالات `TL-EXAM-008` و`TL-EXAM-009`

### أ. الشارتات المرفقة
- [TL-EXAM-008.png](file://~/TradingLab_Data/benchmarks/TL-L003-RESET/v1_audit_deliverables/ai_qualification_prep/charts/TL-EXAM-008.png) (`129` يوماً) | [TL-EXAM-009.png](file://~/TradingLab_Data/benchmarks/TL-L003-RESET/v1_audit_deliverables/ai_qualification_prep/charts/TL-EXAM-009.png) (`121` و`141` يوماً)

### ب. التعليم المنهجي والتفسيران
- الأصل: صلاحية المنطقة تستمر ما لم تُكسر بإغلاق ([CANDLES_VOLUME_RULES.md#L411, #L425](file://~/TradingLab_Master/01_Repository/docs/CANDLES_VOLUME_RULES.md#L411)) مقابل تنبيه `g#17014` حول إضعاف المنطقة بكثرة الاختبارات ([CANDLES_VOLUME_RULES.md#L549](file://~/TradingLab_Master/01_Repository/docs/CANDLES_VOLUME_RULES.md#L549)).

### ج. القرار المطلوب
> هل تظل المنطقة اليومية غير المكسورة بإغلاق والبالغ عمرها `121–141` يوماً صالحة كلياً ما لم يتعدد ارتدادها، أم يلزم سقف عمر زمني؟

---

## السؤال (5): التداخل الداخلي للبائع وإغلاق التأكيد تحت قاع المنطقة بهامش `0.5%` — حالة `TL-EXAM-030` (`ASST`)

### أ. الشارت المرفق
- [TL-EXAM-030.png](file://~/TradingLab_Data/benchmarks/TL-L003-RESET/v1_audit_deliverables/ai_qualification_prep/charts/TL-EXAM-030.png)

### ب. المعطيات والتفسيران
- منطقة المشتري اليومية `[13.82 – 15.47]` تحوي بداخلها منطقة بائع `[15.28 – 15.38]` أعلى سعر التأكيد `13.765`، كما أغلق الفاكي أسفل `13.82` عند `13.765` (تُقبل فقط بهامش تقارب `0.5%` لا بسحب ذيل مع إغلاق داخل المنطقة).
- القواعد الأصلية: «داخل المنطقة» ([CANDLES_VOLUME_RULES.md#L21-L23, #L159](file://~/TradingLab_Master/01_Repository/docs/CANDLES_VOLUME_RULES.md#L21)), وقاعدة التداخل مع البائع (#L596 `g#3686`).
- **ملاحظة هندسية:** السياسة الهندسية الحالية للمالك ترفض أصلاً `confirm_close < zone.lo` وتمنع تداخل البائع داخل منطقة المشتري — والمطلوب هو تأكيد أن ذلك يتطابق مع حكم الأستاذ المستقل أم يحتاج تخفيفاً في الهامش أو التداخل.

### ج. القرار المطلوب
> تأكيد حكم الأستاذ المستقل في `TL-EXAM-030`: (أ) رفض تداخل منطقة البائع حتى لو وجدت مسافة `>=2R` دونها، و(ب) اشتراط إغلاق شمعة التأكيد على أو فوق `zone.lo` (`confirm_close >= zone.lo`) دون قبول هامش `-0.5%` أسفل المنطقة.

---

## ملاحظة ختامية حول `A01-CASE-06` (`SITM`) والإصلاح الهندسي المنفّذ

- في الشفرة الهندسية الحالية (`core/deterministic_engine.py` ضمن الالتزام `d568a36`) تم إصلاح خطأ التوقيت البرمجي (`ltf_bars[-8:]` ما قبل `broken_at`) بحيث يشترط فحص التلامس حدوث شموع النموذج **بعد `broken_at`** فقط. وتُبقى أرقام Pilot A01 الأصلية مجمدة دون تعديل. يُطلب من المالك أو الأستاذ فقط تأكيد استمرار مطابقة هذا الإصلاح لتعليم القمة المخترقة في `CASE-06`.

---

## السؤال (6) — تأكيد اختياري: المسار الهابط على اليومي أو الساعة
- هذه سياسة معتمدة في V1 ([METHODOLOGICAL_RECONCILIATION_V1.md](METHODOLOGICAL_RECONCILIATION_V1.md)، البند 2) وتبقى سارية ما لم تغيّرها.
- نص الدرس الثاني: المسار الهابط ليس دائماً بيعاً، وقد تظهر ارتدادة مضاربية بنموذج إيجابي أو بانتفاء السلبية ([CANDLES_VOLUME_RULES.md#L108](CANDLES_VOLUME_RULES.md)).
- السياسة الهندسية الحالية (V1): ترفض الدخول إذا كان اليومي **أو** الساعة هابطاً.
> **القرار المطلوب:** (أ) يبقى مانعاً قاطعاً في V1، أم (ب) يسمح بالدخول بشروط تحددها؟

## السؤال (7): ابتلاعية بيعية يومية عند القمة قبل العودة للمنطقة
- مرتبط بالسؤال (1) الذي يخص الابتلاعية على فاصل الساعة.
- مثال تطويري (ALT-DEV-1): ابتلاعية بيعية (بالجسم) على اليومي عند القمة، ثم ثلاثة أيام هبوط إلى منطقة القمة المخترقة، ثم فاكي ربع ساعة مكتمل.
- ملاحظة رقمية: افتتاح شمعة 04-17 (106.5) يساوي إغلاق 04-16 تماماً ولا يتجاوزه، فهي ابتلاعية بالجسم فقط إذا قُبل التساوي.
- وثيقة المطابقة تعدّ الابتلاعية البيعية على الفاصل الأكبر مانعة ([CANDLES_VOLUME_RULES.md#L553](CANDLES_VOLUME_RULES.md)، `g#16429,16455`)، لكن المحرك الحتمي لا يفحصها، ونسبة النص إلى الأستاذ تحتاج تأكيداً.
> **القرار المطلوب:** (أ) تمنع الدخول (`NO_TRADE`)، أم (ب) لا تمنعه بعد وصول السعر إلى المنطقة وتكوّن النموذج (`ENTER`)؟ وإن كانت تمنع، فإلى متى؟

---

## قرار المالك (2026-12-08، `D-112`) بشأن السؤالين (6) و(7)
- **المسار الهابط:** يبقى منع الدخول أثناء مسار هابط قائم على اليومي أو الساعة **قيداً لنطاق استراتيجية V1**، لا قاعدة عامة في منهج أبي عبدالله. الارتدادة المضاربية في المسار الهابط موضوع بحث مستقبلي.
- **النماذج البيعية على الفاصل الأكبر:** لا تُعدّ كل ابتلاعية أو نموذج بيعي سابق مانعاً تلقائياً. يجب إثبات صلته بالحالة، وبقاء أثره، وعلاقته بمنطقة المشتري المقترحة.
- **تعارض غير محسوم:** إذا بقي دليل الفاصل الأكبر متعارضاً تعارضاً جوهرياً دون حسم، يُمنع الدخول.
- **ما زال معلّقاً:** تعريف الابتلاعية عند تساوي حدّ الجسم، وأثر بقية النماذج البيعية في المنع، إلى حين التوضيح المنهجي.

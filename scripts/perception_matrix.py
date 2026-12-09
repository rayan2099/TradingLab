#!/usr/bin/env python3
"""TL-ISSUE-002 Phase B: coverage matrix of the perception capabilities the owner listed (and the audit adds), each row with
its class, what Abu Abdullah defined, the reused function, the on-demand op, where it appears in the prompt, an honest status
and a live probe. Status words:
  PROVIDED                  computed, reachable, no number needed from the teacher
  PROVIDED_PARAMETER_BY_REQUESTER   computed, but the teacher gave no number; the requester supplies and states it
  PARTIAL                   some of it computed; the rest is named in `gap`
  NEEDS_OWNER_DEFINITION    cannot be computed without a definition or number the teacher did not give (not invented here)
  DATA_PATH_GAP             the function exists; one data path does not supply the candles
Source units are library ids retrieved from Abu Abdullah's own words for owner review; retrieval is not proof of definition."""
from __future__ import annotations

ROWS = [
    dict(id="P01", item="الفاصل الأسبوعي / weekly timeframe", cls="price_fact", defined_by_teacher="taught as a timeframe; no weekly threshold beyond the 10% candle class in terms_v53",
         ops=["weekly", "candles(frame=10080)", "structure(frame=10080)", "pivots(frame=10080)"], sections=[], reuse="practice.engine.weekly_from_daily",
         status="PROVIDED", gap="the partial current week is listed apart, never as a closed candle. Runtime sample data (3 days) has no complete week: DATA_PATH_GAP there.",
         probe=dict(op="weekly", n=4), query="الفاصل الأسبوعي الاسبوعي"),
    dict(id="P02", item="الفواصل اللحظية 5/15/60 دقيقة / intraday timeframes", cls="price_fact", defined_by_teacher="taught; per-frame candle thresholds in terms_v53",
         ops=["candles", "gaps", "volume", "patterns"], sections=["lower.15m.*", "lower.5m.*", "higher.60m.*"], reuse="core.perception, runtime.terms_v53",
         status="PARTIAL", gap="V1 decision path builds frames {15, 60, 1440} (ltf_frame=15): 5m exists in the data files but is not supplied to the provider path (DATA_PATH_GAP, an owner or engineering switch, not a function gap). The live agent supplies 5m.",
         probe=dict(op="candles", frame=15, n=5), query="فاصل خمس دقائق خمسة عشر دقيقة"),
    dict(id="P03", item="مناطق المشتري: القاع السابق / prior low", cls="candidate", defined_by_teacher="zone.prior_low: rise then return", ops=["areas", "pivots"],
         sections=["higher.1d.candidate_areas", "higher.60m.candidate_areas"], reuse="core.perception.candidate_areas (origin swing_low_k)", status="PROVIDED_PARAMETER_BY_REQUESTER",
         gap="swing width is a requester choice (the teacher gave none); relevance of a low is interpretation", probe=dict(op="areas", frame=1440, limit=5), query="القاع السابق منطقة مشتري"),
    dict(id="P04", item="شمعة الكميات كمنطقة / volume candle zone", cls="candidate", defined_by_teacher="volume.high/above/below/range: judged by eye against the previous bars",
         ops=["areas(volume_lookback)", "volume"], sections=["higher.*.candidate_areas (origin volume_above_previous_N)"], reuse="core.perception.candidate_areas, runtime.chart_v53.volume_rank",
         status="PROVIDED_PARAMETER_BY_REQUESTER", gap="'high' and 'very high' have no number: no class is assigned, only rank among the previous N candles with N supplied", probe=dict(op="volume", frame=1440, n=5), query="شمعة الكميات عالي"),
    dict(id="P05", item="الشمعة الشرائية البارزة / prominent buying candle", cls="candidate", defined_by_teacher="candle.prominent_buy; 3% daily context (terms_v53 THRESHOLD)", ops=["areas", "gaps(teacher_classes)"],
         sections=["higher.*.candidate_areas (origin close_change_up_ge_threshold)"], reuse="runtime.chart_v53.classify, runtime.terms_v53.THRESHOLD", status="PROVIDED",
         gap="threshold is the teacher's stated per-frame figure; 'prominent' beyond it is interpretation", probe=dict(op="gaps", frame=1440, n=5), query="الشمعة الشرائية البارزة"),
    dict(id="P06", item="القمة المخترقة وإعادة الاختبار / broken top retested", cls="price_fact", defined_by_teacher="zone.broken_high; V1 detects it in its narrow form", ops=["breaks", "candle_history", "areas"],
         sections=["higher.*.swing_points (first_later_close_above)"], reuse="core.perception.pivot_candidates, V1 detect_broken_high_buyer_zones (already in the V1 payload)", status="PROVIDED",
         gap="what counts as a significant top is not defined; facts are given for any level the requester names", probe=dict(op="breaks", frame=1440, level="__last_close__"), query="القمة المخترقة اعادة اختبار"),
    dict(id="P07", item="الشمعة البيعية المخترقة (مصيدة سعرية) / breached selling candle", cls="candidate", defined_by_teacher="zone.broken_low / انتفاء السلبية", ops=["candle_history", "patterns", "areas"],
         sections=["higher.*.candidate_areas (first_close_above_after_that)"], reuse="core.perception._history, runtime.reasoning.detect_candle_patterns", status="PROVIDED", gap="'long' selling candle uses the 3% teacher threshold only",
         probe=dict(op="candle_history", frame=1440, candle_id="__last_candle__"), query="الشمعة البيعية المخترقة مصيدة"),
    dict(id="P08", item="خط الاتجاه الصاعد كمنطقة / uptrend line as a zone", cls="methodological_interpretation", defined_by_teacher="zone.uptrend taught; no rule for choosing the line's anchors", ops=["structure", "pivots"],
         sections=["structure.*"], reuse="core.structural_trend (D-116)", status="NEEDS_OWNER_DEFINITION", gap="sloping lines are listed in NOT_COMPUTED: which two swings anchor the line is not defined", probe=dict(op="structure", frame=1440), query="خط الاتجاه الصاعد"),
    dict(id="P09", item="مناطق البائع (قمم سابقة، شمعة بيعية، شمعة كميات) / seller zones", cls="candidate", defined_by_teacher="zone.seller, zone.prior_high; seller zone types are not all defined (audit: 2 not implemented)",
         ops=["areas", "nearby"], sections=["higher.*.candidate_areas (candidate_side=seller above price)"], reuse="core.perception.candidate_areas", status="PARTIAL",
         gap="mirror origins are provided above price; which candidates are seller zones in his sense is interpretation; undefined seller types stay undefined", probe=dict(op="nearby", frame=1440), query="مناطق البائع"),
    dict(id="P10", item="القمم والقيعان / swing highs and lows", cls="price_fact", defined_by_teacher="used throughout; no width or significance rule", ops=["pivots(width)", "structure"],
         sections=["higher.*.swing_points", "structure.*"], reuse="practice.engine.swings, core.deterministic_engine.causal_pivots_k1", status="PROVIDED_PARAMETER_BY_REQUESTER",
         gap="width is a requester parameter (default 1, the owner's D-116 pivot)", probe=dict(op="pivots", frame=1440, width=2, limit=5), query="القمم والقيعان"),
    dict(id="P11", item="القمم والقيعان البنيوية مقابل الداخلية / structural vs internal", cls="methodological_interpretation", defined_by_teacher="searched; 'internal bottoms' (القيعان الداخلية) appear in his words (MSG.3287: used to look for supporting patterns) with no definition; 'structural' not found in his words; RAY-181 in the owner-supplied compiled file (EXTERNAL, not his) discusses internal swings", ops=[],
         sections=[], reuse="none", status="NEEDS_OWNER_DEFINITION", gap="not computed and not invented: needs the teacher's or the owner's definition of 'structural' and 'internal'", probe=None, query="القمة البنيوية الداخلية"),
    dict(id="P12", item="اتجاه السوق / structural trend", cls="operational_definition", defined_by_teacher="owner V1 operational definition D-116 (not teacher-certified)", ops=["structure"],
         sections=["structure.1d", "structure.60m", "structure.15m", "structure.5m", "structure.1w (op)"], reuse="core.structural_trend.classify_structure", status="PROVIDED",
         gap="verified against an independent re-implementation (scripts/perception_acceptance.py, test 3); not validated against teacher labels", probe=dict(op="structure", frame=60), query="الاتجاه الصاعد الهابط"),
    dict(id="P13", item="النموذج اللحظي: الفيكي / fakey (mother, inside, sweep, close)", cls="candidate", defined_by_teacher="pattern.fakey; V1 detects the strict form", ops=["observations(lower.*.mother_sequences)", "patterns"],
         sections=["lower.15m.mother_sequences", "lower.5m.mother_sequences"], reuse="methodology_v12.mother_sequence via core.perception", status="PROVIDED", gap="no length, session or freshness filter is applied; the model judges", probe=dict(op="patterns", frame=15, n=60), query="الفيكي"),
    dict(id="P14", item="نماذج الشموع: ابتلاعي، دوجي، بن، شوتنج / candle patterns", cls="candidate", defined_by_teacher="pattern.engulf_*, doji_*, pin, shooting", ops=["patterns", "observations(lower.*.candle_relations)"],
         sections=["lower.15m.candle_relations"], reuse="methodology_v12.engulf, runtime.reasoning.detect_candle_patterns/detect_false_breaks", status="PARTIAL",
         gap="engulfing, above-sell, below-buy, broken-buy and false breaks are detected; doji, pin and shooting star have no detector in any engine (FUNCTION_MISSING) and need no new numbers only if the teacher's geometry is supplied", probe=dict(op="patterns", frame=60, n=60), query="الابتلاعية دوجي"),
    dict(id="P15", item="الاختراقات والكسور الكاذبة وإعادة الاختبار / breakouts, false breaks, retests", cls="price_fact", defined_by_teacher="pattern.false_break, false_breakout, broken_buy", ops=["breaks", "patterns", "candle_history"],
         sections=["higher.*.swing_points"], reuse="runtime.reasoning.detect_false_breaks, core.perception._history", status="PROVIDED", gap="levels are named by the requester; no rule says which level matters", probe=dict(op="breaks", frame=60, level="__last_close__"), query="كسر كاذب اختراق"),
    dict(id="P16", item="الفجوات السعرية / price gaps", cls="price_fact", defined_by_teacher="candle.gap_up_sell, gap_down_buy (open-to-close measured), method.gap_shape, method.news_gap", ops=["gaps"],
         sections=["lower.*.candle_relations (open_gap_pct)"], reuse="core.volume_study.gap_range, runtime.chart_v53.classify", status="PROVIDED", gap="news cause of a gap needs data we do not hold (DATA_MISSING)", probe=dict(op="gaps", frame=1440, n=5), query="الفجوة"),
    dict(id="P17", item="الكميات وتصنيفها / volume and its classes", cls="price_fact", defined_by_teacher="five named levels (very high, high, medium, low, very low), judged by eye against the previous candles only (AAL.L4.014.04; cvr:L262 AA_DERIVED: no exact multiplier is given, to be confirmed in the audio pass; REG.volume.definition: no fixed numeric limit)", ops=["volume", "areas(volume_lookback)"],
         sections=["higher.*.candidate_areas (volume origin)"], reuse="runtime.chart_v53.volume_rank", status="NEEDS_OWNER_DEFINITION",
         gap="rank among the previous N candles is provided with N supplied; a HIGH or VERY HIGH class needs a definition the teacher did not give and is not invented", probe=dict(op="volume", frame=60, n=5), query="الفوليوم عالي جدا"),
    dict(id="P18", item="الفيبوناتشي / Fibonacci", cls="price_fact", defined_by_teacher="zone.fib: 0 at the top, 100 at the bottom, 50 or 61.8", ops=["fib"], sections=[], reuse="arithmetic only (practice 'fib' uses an 8% engineering minimum and is not reused)",
         status="PROVIDED_PARAMETER_BY_REQUESTER", gap="anchor swings are named by the requester; no anchor-selection rule exists", probe=dict(op="fib", frame=1440, high_candle="__high__", low_candle="__low__"), query="فيبوناتشي"),
    dict(id="P19", item="المتوسطات المتحركة / moving averages", cls="price_fact", defined_by_teacher="YES for one setting: lesson 5 (AAL.L5.016.06, AA_ORIGINAL) adds a SIMPLE 200 average to his 15-minute screen; MSG.4632 also pairs 1h 100 and daily 50 (type not stated); MSG.7103 discourages spending effort on averages; no rule on what a close above or below means",
         ops=["sma (preset AAL.L5.016.06)"], sections=["indicators.15m.sma200_simple"], reuse="practice.forward.sma", status="PROVIDED",
         gap="the 15m simple 200 is delivered as a measurement with its source; other frames and periods are the requester's choice with no default; its meaning is not stated in the cited unit, so no interpretation is attached", probe=dict(op="sma", preset="AAL.L5.016.06"), query="متوسط مئتين بسيط ربع ساعة"),
    dict(id="P29", item="فاصل الخمس دقائق الحقيقي / real 5-minute frame", cls="price_fact", defined_by_teacher="lesson 5 screen set-up (AAL.L5.016.05): a 5-minute screen over one week", ops=["candles", "structure", "pivots", "areas", "gaps", "volume", "breaks"],
         sections=["structure.5m", "lower.5m.mother_sequences", "lower.5m.candle_relations"], reuse="core.market_tools.RealFiveMinute over the vendor 5m.json via core.deterministic_engine.normalize_rth_bars", status="PROVIDED",
         gap="vendor 5-minute rows only; never built from larger frames; the V1 frozen path still supplies 15, 60 and 1440 only", probe=dict(op="candles", frame=5, n=3), query="خمس دقائق أسبوع"),
    dict(id="P20", item="الدايفرجنس / divergence", cls="price_fact", defined_by_teacher="pattern.div_bear / div_bull (source_interpretation)", ops=["divergence_inputs", "rsi"], sections=[], reuse="practice.engine.rsi",
         status="PROVIDED_PARAMETER_BY_REQUESTER", gap="price and RSI at the swing candles are provided; the divergence itself is not computed; RSI period is required from the requester", probe=dict(op="divergence_inputs", frame=1440, period=14, n_pivots=2), query="الدايفرجنس"),
    dict(id="P21", item="العوائق والمناطق المقابلة للسعر / obstacles and opposing zones", cls="candidate", defined_by_teacher="zone.opposite, zone.current; V1 reads opposing seller zones in its narrow form", ops=["nearby", "areas"],
         sections=["higher.*.candidate_areas"], reuse="core.perception.candidate_areas, V1 opposing_facts (already in the V1 payload)", status="PROVIDED", gap="which candidate is an obstacle is interpretation", probe=dict(op="nearby", frame=60), query="العوائق المنطقة المقابلة"),
    dict(id="P22", item="سياق تاريخي للمنطقة / what price did after an origin", cls="price_fact", defined_by_teacher="النظرة الشمولية", ops=["candle_history", "areas"], sections=["higher.*.candidate_areas (close history columns)"], reuse="core.perception._history",
         status="PROVIDED", gap="none beyond relevance", probe=dict(op="candle_history", frame=1440, candle_id="__last_candle__"), query="النظرة الشمولية"),
    dict(id="P23", item="سياق الأخبار والأرباح / news and earnings", cls="price_fact", defined_by_teacher="method.news_gap", ops=[], sections=[], reuse="core.v2_earnings exists for research", status="DATA_PATH_GAP",
         gap="no news or earnings feed reaches the agent; audit class O3 (needs data we do not hold)", probe=None, query="خبر نتائج الأرباح"),
    dict(id="P24", item="خطوط المقاومة والدعم المائلة / sloping lines", cls="methodological_interpretation", defined_by_teacher="no rule for line anchors", ops=[], sections=[], reuse="none", status="NEEDS_OWNER_DEFINITION",
         gap="listed in NOT_COMPUTED; no definition to implement", probe=None, query="خط اتجاه مائل"),
    dict(id="P26", item="شكل الشمعة: الذيول والجسم، المغزل، البين بار، الدوجي، الشوتنج ستار / candle geometry and shapes", cls="price_fact", defined_by_teacher="shapes are named (pattern.pin, doji_*, shooting); no numeric geometry found",
         ops=["candles (body and wick shares of the range)"], sections=[], reuse="arithmetic only", status="PARTIAL",
         gap="body, upper-wick and lower-wick shares of the range are provided as arithmetic facts; classifying a candle as pin, doji, spinning top or shooting star needs a geometry the sources do not give (FUNCTION_MISSING, not invented)",
         probe=dict(op="candles", frame=15, n=5), query="المغزل البين بار الدوجي"),
    dict(id="P27", item="القيمة المتداولة وجودة السوق / traded value and market quality", cls="price_fact", defined_by_teacher="audit C3 and V5 (supplementary): traded value against recent days", ops=[], sections=[], reuse="none (volume and close are available; no op combines them)",
         status="NEEDS_OWNER_DEFINITION", gap="FUNCTION_MISSING: which recent days, which value (price times volume) and what counts as quality are not defined", probe=None, query="القيمة المتداولة السيولة"),
    dict(id="P28", item="كميات المزاد والصفقات الخاصة، عمق السوق والتيب / auction and private-deal volume, depth and tape", cls="price_fact", defined_by_teacher="audit V4, V6: ignore auction and private-deal volume; depth and tape", ops=[], sections=[], reuse="none",
         status="DATA_PATH_GAP", gap="bar data does not separate auction or private-deal volume and carries no depth or tape (DATA_MISSING)", probe=None, query="كميات المزاد عمق السوق"),
    dict(id="P25", item="تدريج المناطق (طازجة، خروج مرتين، أقل من 6 شموع) / zone grading", cls="methodological_interpretation", defined_by_teacher="course B (a different teacher), not Abu Abdullah", ops=[], sections=[], reuse="none",
         status="NEEDS_OWNER_DEFINITION", gap="excluded: attributed to course B, not to Abu Abdullah (CVR section 2.3-2.5)", probe=None, query="منطقة طازجة"),
]

# Every perception-relevant concept id of docs/METHODOLOGY_COVERAGE_AUDIT_2026-12-08.md (categories 1 to 6) mapped to rows above.
# Categories 7 to 9 (entry and exit, management, surveillance) are not perception and are listed as out of scope, not hidden.
AUDIT_MAP = {
    "BZ1": ["P08", "P12"], "BZ2": ["P03"], "BZ3": ["P04"], "BZ4": ["P05"], "BZ5": ["P06"], "BZ6": ["P07"], "BZ7": ["P18"], "BZ8": ["P21"], "BZ9": ["P04", "P21"], "BZ10": ["P25"],
    "SZ1": ["P12"], "SZ2": ["P09", "P10"], "SZ3": ["P09", "P04"], "SZ4": ["P26", "P04"], "SZ5": ["P07", "P09"], "SZ6": ["P09"], "SZ7": ["P06", "P15"], "SZ8": ["P19", "P21"],
    "P1": ["P15"], "P2": ["P15"], "P3": ["P07", "P14"], "P4": ["P04", "P22"], "P5": ["P26"], "P6": ["P13"], "P7": ["P14"], "P8": ["P14"], "P9": ["P26"], "P10": ["P14"], "P11": ["P13"],
    "P12": ["P26"], "P13": ["P20"], "P14": "NOT_PERCEPTION: confluence is a methodological judgement over the observations",
    "N1": ["P15"], "N2": ["P20"], "N3": ["P26"], "N4": ["P14"], "N5": ["P26"], "N6": ["P05", "P14"], "N7": ["P07", "P22"], "N8": ["P05", "P14"], "N9": ["P14", "P21"],
    "C1": ["P02", "P12"], "C2": ["P12"], "C3": ["P27"], "C4": "NOT_PERCEPTION: stock choice", "C5": ["P19"], "C6": ["P23"], "C7": "NOT_PERCEPTION: timeframe choice and market rule",
    "V1": ["P17", "P04"], "V2": ["P04"], "V3": ["P21", "P22"], "V4": ["P28"], "V5": ["P27"], "V6": ["P28"],
}
DEFINITION_SEARCHES = {
    "moving_average_period": {"queries": ["المتوسط المتحرك", "المتوسطات المتحركة 20 50 200", "moving average period"], "read": "top 4 hits per query, with and without the AA_ORIGINAL filter",
                              "finding": "AAL.L5.016.06 (lesson 5, AA_ORIGINAL): a SIMPLE 200 average on the 15-minute screen, a chart setting with no stated meaning, now delivered as the preset and a 15m section; MSG.4632 pairs 15m 200, 1h 100, daily 50 (type not stated); MSG.7103 discourages averages. Other frames and periods stay requester-supplied"},
    "rsi_period": {"queries": ["مؤشر القوة النسبية RSI", "الدايفرجنس RSI فترة", "RSI 14"], "read": "top 4 hits per query, both filters", "finding": "none: RSI appears only in registry rules pattern.div_bull and pattern.div_bear without a period"},
    "volume_classes": {"queries": ["الفوليوم عالي جدا مقارنة بالشموع السابقة", "شمعة الكميات عالية", "volume candle compared previous candles"], "read": "top 4 hits per query, both filters",
                       "finding": "five named levels (very high, high, medium, low, very low) judged by eye against the previous candles only (AAL.L4.014.03, AAL.L4.014.04; cvr:L262 AA_DERIVED); no multiplier or number anywhere read"},
    "structural_vs_internal_pivots": {"queries": ["القمة البنيوية", "القمم والقيعان الداخلية", "structural high internal high swing"], "read": "top 4 hits per query, both filters",
                                      "finding": "'internal bottoms' used to look for supporting patterns (MSG.3287) without a definition; 'structural' not found in his words; RAY-181 (EXTERNAL compiled file) is not his"},
}

# ---- TL-ISSUE-002 final remediation updates (applied over the rows above) -------------------------------------------------------------------------
_PATCH = {
    "P10": dict(ops=["swings (widths, relations, evidence)", "pivots(width)", "structure"], sections=["swings.1d", "swings.60m"],
                gap="multi-width candidate swing highs and lows with relations (higher, lower, equal), confirming candle and what later closes did to them; the widths are the requester's choice (engineering default 1, 2, 3)",
                probe=dict(op="swings", frame=1440, per_side=2)),
    "P11": dict(status="PARTIAL", ops=["swings"], sections=["swings.1d", "swings.60m"],
                gap="his words use 'internal bottoms' without a definition and 'structural' was not found; swing candidates at several widths are provided and NONE is labelled structural or internal (the widest confirmed width is reported)",
                probe=dict(op="swings", frame=60, per_side=2, widths=[1, 3])),
    "P12": dict(ops=["structure", "swings"], gap="D-116 operational definition (owner approved for width 1 on daily and 60m); reviewed against 7 constructed reference cases with a three-way agreement (classifier, independent re-derivation from the D-116 text, stated truth); not decided by a 40-candle close change; the same rule per width is reported by swings and labelled an extension"),
    "P14": dict(ops=["shapes", "patterns", "observations(lower.*.candle_relations)"], sections=["shapes.1d", "shapes.60m", "shapes.15m"],
                gap="pin bar, shooting star, doji, spinning top, base candle, marubozu, engulfing and the failed bearish engulfing are listed with geometry, price context, completion rule and confirming or negating close; numeric shape flags are engineering candidates, not his numbers",
                probe=dict(op="shapes", frame=60, n=60, limit=5)),
    "P17": dict(status="PARTIAL", ops=["volume (lookbacks, same_slot_days, distribution)", "areas(volume_lookback)"],
                gap="measurements for his visual, contextual comparison with earlier candles: rank and ratio for chosen lookbacks, share of prior candles below, the distribution of the prior candles, same-time-of-day rank and ratio to median; no multiplier or class is applied or implied",
                probe=dict(op="volume", frame=60, n=5, lookbacks=[10, 20], same_slot_days=10)),
    "P26": dict(status="PARTIAL", ops=["shapes", "candles (body and wick shares of the range)"], sections=["shapes.1d", "shapes.60m", "shapes.15m"],
                gap="geometry, descriptors that his words state without numbers (lower wick longer than body, body no larger than wicks, exact zero wicks) and engineering candidate flags for pin bar, shooting star, doji and spinning top; the numbers are labelled engineering and overridable",
                probe=dict(op="shapes", frame=15, n=40, limit=3), query="البين بار الشهاب الدوجي المغزل"),
}
for _r in ROWS:
    _r.update(_PATCH.get(_r["id"], {}))

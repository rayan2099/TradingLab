"""Structured glossary of Abu Abdullah's terminology, organized for the agent.

Extracted from the lesson 1-5 transcripts and discussions (the primary methodological
authority). Each entry maps the teacher's Arabic term to its English gloss, the registry
rule id (where one exists), the source lesson, and the definition as he states it.

This is a reference layer, not a new rule set: it only organizes what the transcripts
say. It complements terms_v53 (the spoken-forms used for the reason_ar term check).
"""
from __future__ import annotations

# entry keys: ar (Arabic term), en (English gloss), rule (registry id or None),
# lesson (int), def_ (the teacher's definition, in his words / paraphrase)

GLOSSARY = {
    'principles': [
        {'ar': 'تحقق الإيجابية', 'en': 'positivity achieved', 'rule': 'zone.buyer', 'lesson': 2,
         'def': 'buyer zones are confirmed by positivity achieved or negativity cancelled'},
        {'ar': 'انتفاء السلبية', 'en': 'negativity cancelled', 'rule': 'zone.buyer', 'lesson': 2,
         'def': 'a prior negative candle is cancelled by a close above it (price trap)'},
        {'ar': 'تحقق السلبية', 'en': 'negativity achieved', 'rule': 'zone.seller', 'lesson': 2,
         'def': 'seller zones are confirmed by negativity achieved or positivity cancelled'},
        {'ar': 'انتفاء الإيجابية', 'en': 'positivity cancelled', 'rule': 'zone.seller', 'lesson': 2,
         'def': 'a prior positive candle is cancelled by a close below it'},
        {'ar': 'النظرة الشمولية', 'en': 'holistic view', 'rule': 'method.confluence', 'lesson': 3,
         'def': 'the more supporting patterns on the chart, the stronger the setup'},
        {'ar': 'المنطقة المقابلة', 'en': 'opposite zone', 'rule': 'zone.opposite', 'lesson': 1,
         'def': 'the prior zone price is returning to (first lens on the larger timeframe)'},
        {'ar': 'المنطقة الحالية', 'en': 'current zone', 'rule': 'zone.current', 'lesson': 1,
         'def': 'the zone forming now on the larger timeframe (second lens)'},
        {'ar': 'إعادة اختبار / تبادل الأدوار', 'en': 'retest / role reversal', 'rule': None, 'lesson': 2,
         'def': 'price returns to a broken level and it holds'},
        {'ar': 'مصيدة سعرية', 'en': 'price trap', 'rule': None, 'lesson': 1,
         'def': 'a strong negative candle that fails to continue down = trapped sellers'},
        {'ar': 'الفوليوم مفتاح الحقيقة', 'en': 'volume is the key to truth', 'rule': 'volume.definition', 'lesson': 4,
         'def': 'volume reveals market makers; only they can form volume candles'},
    ],
    'zones_buying': [
        {'ar': 'المسار الصاعد', 'en': 'uptrend', 'rule': 'zone.uptrend', 'lesson': 1,
         'def': 'higher highs and higher lows; beware of a nearby prior resistance'},
        {'ar': 'القيعان السابقة', 'en': 'prior lows', 'rule': 'zone.prior_low', 'lesson': 1,
         'def': 'a prior low price rose from, then returned to; mark its high and low'},
        {'ar': 'شمعة الكميات (صعدت ثم عاد لها)', 'en': 'volume candle (rose then returned)', 'rule': 'volume.cause', 'lesson': 1,
         'def': 'a volume candle price rose from then returned to is a buyer zone'},
        {'ar': 'الشمعة الشرائية البارزة', 'en': 'prominent buying candle', 'rule': 'candle.prominent_buy', 'lesson': 1,
         'def': 'a long green candle only a strong buyer can form; mark its close and low'},
        {'ar': 'القمة المخترقة', 'en': 'broken high', 'rule': 'zone.broken_high', 'lesson': 1,
         'def': 'a prior high broken and closed above becomes a buyer zone on return'},
        {'ar': 'الشمعة البيعية الطويلة', 'en': 'long selling candle (price trap)', 'rule': 'pattern.above_sell', 'lesson': 1,
         'def': 'a strong bearish candle whose negativity ends by a close above it'},
        {'ar': 'تصحيحات الفيبوناتشي', 'en': 'Fibonacci retracements', 'rule': 'zone.fib', 'lesson': 1,
         'def': '50% and 61.8% levels (0 on the top, 100 on the bottom of the wave)'},
    ],
    'zones_selling': [
        {'ar': 'المسار الهابط', 'en': 'downtrend', 'rule': 'zone.downtrend', 'lesson': 2,
         'def': 'lower lows and lower highs; positivity may still appear, so not absolute'},
        {'ar': 'القمم السابقة', 'en': 'prior highs', 'rule': 'zone.prior_high', 'lesson': 2,
         'def': 'a prior high price fell from then returned to (trapped buyers)'},
        {'ar': 'شمعة الكميات (بعد صعود ثم إغلاق أدنى)', 'en': 'volume candle (after rise, close below)', 'rule': 'volume.below', 'lesson': 2,
         'def': 'a volume candle after a rise that closes below = seller zone'},
        {'ar': 'كسر قاع شمعة الكميات', 'en': 'volume candle low broken', 'rule': None, 'lesson': 2,
         'def': 'a volume candle after a rise whose low is broken confirms the seller'},
        {'ar': 'الشمعة الشرائية المكسورة', 'en': 'broken buying candle', 'rule': 'pattern.below_buy', 'lesson': 2,
         'def': 'a buying candle whose low is broken = positivity cancelled (negative)'},
        {'ar': 'الشمعة البيعية البارزة', 'en': 'prominent selling candle', 'rule': 'candle.sell', 'lesson': 2,
         'def': 'a long bearish candle only a strong seller can form'},
        {'ar': 'القاع المكسور', 'en': 'broken low', 'rule': 'zone.broken_low', 'lesson': 2,
         'def': 'a prior low broken then retested is a seller zone'},
    ],
    'candles_positive': [
        {'ar': 'الشمعة الشرائية', 'en': 'buying candle', 'rule': 'candle.prominent_buy', 'lesson': 1,
         'def': 'close-to-close >= +1% (15m/5m), +3% (1h/daily), +10% (weekly)'},
        {'ar': 'الشمعة الشرائية ذات الفجوة السفلية', 'en': 'gap-down buying candle', 'rule': 'candle.gap_down_buy', 'lesson': 1,
         'def': 'opens with a gap down, close-open >= the buying threshold'},
        {'ar': 'الشمعة الابتلاعية الإيجابية', 'en': 'bullish engulfing', 'rule': 'pattern.engulf_bull', 'lesson': 1,
         'def': 'engulfs the prior candle (full = ideal, body = non-ideal); single-decision'},
        {'ar': 'شمعة الكميات', 'en': 'volume candle', 'rule': 'volume.definition', 'lesson': 1,
         'def': 'highest volume vs the candles before it, judged by eye'},
    ],
    'candles_negative': [
        {'ar': 'الشمعة البيعية', 'en': 'selling candle', 'rule': 'candle.sell', 'lesson': 2,
         'def': 'close-to-close <= -3% (daily context) or the mirror of the buying threshold'},
        {'ar': 'الشمعة البيعية ذات الفجوة العلوية', 'en': 'gap-up selling candle', 'rule': 'candle.gap_up_sell', 'lesson': 2,
         'def': 'opens with a gap up, then falls open-to-close beyond the threshold'},
        {'ar': 'الشمعة الابتلاعية السلبية', 'en': 'bearish engulfing', 'rule': 'pattern.engulf_bear', 'lesson': 2,
         'def': 'engulfs the prior candle; single-decision at its close'},
        {'ar': 'شمعة الكميات (أغلقت أدنى)', 'en': 'volume candle (closed below)', 'rule': 'volume.below', 'lesson': 2,
         'def': 'a volume candle the price closes below'},
    ],
    'patterns_bearish': [
        {'ar': 'الاختراق الوهمي', 'en': 'false breakout', 'rule': 'pattern.false_breakout', 'lesson': 2,
         'def': 'a prior high broken even by a wick; line at the breakout candle low; close below completes'},
        {'ar': 'الدايفرجنس السلبي', 'en': 'negative divergence', 'rule': 'pattern.div_bear', 'lesson': 2,
         'def': 'price higher high while RSI equal/lower high; line at the second-top candle low'},
        {'ar': 'الشهاب الساقط', 'en': 'shooting star', 'rule': 'pattern.shooting', 'lesson': 2,
         'def': 'mostly a long upper wick, small body at the bottom; close below completes'},
        {'ar': 'الشمعة الابتلاعية السلبية', 'en': 'bearish engulfing (exit)', 'rule': 'pattern.engulf_bear', 'lesson': 2,
         'def': 'single-decision; act at its close (line on the close, not the low)'},
        {'ar': 'الدوجي في منطقة بائع', 'en': 'doji in a seller zone', 'rule': 'pattern.doji_bear', 'lesson': 2,
         'def': 'body small vs wicks; close below completes'},
        {'ar': 'كسر شمعة شرائية', 'en': 'broken buying candle', 'rule': 'pattern.below_buy', 'lesson': 2,
         'def': 'a >=1% buying candle whose low is broken = positivity cancelled'},
        {'ar': 'الإغلاق أدنى شمعة الكميات', 'en': 'close below a volume candle', 'rule': 'volume.below', 'lesson': 2,
         'def': 'exit on a close below the volume candle (confirmed exit)'},
    ],
    'patterns_bullish': [
        {'ar': 'الشمعة الابتلاعية الإيجابية', 'en': 'bullish engulfing', 'rule': 'pattern.engulf_bull', 'lesson': 3,
         'def': 'single-decision at its close; reference line on the close, not the high'},
        {'ar': 'الكسر الوهمي', 'en': 'false break', 'rule': 'pattern.false_break', 'lesson': 3,
         'def': 'a prior low broken then a close back above the breakout candle'},
        {'ar': 'الفيكي باترن', 'en': 'fakey', 'rule': 'pattern.fakey', 'lesson': 3,
         'def': 'mother candle, an inside candle, then the mother low broken and a close above its high'},
        {'ar': 'الإنسايد بار', 'en': 'inside bar', 'rule': 'pattern.inside', 'lesson': 3,
         'def': 'mother + inside candle(s), then a close above the mother high'},
        {'ar': 'البين بار', 'en': 'pin bar', 'rule': 'pattern.pin', 'lesson': 3,
         'def': 'long lower wick, small body high; close above completes; color irrelevant'},
        {'ar': 'فشل الابتلاعية البيعية', 'en': 'failed bearish engulfing', 'rule': 'pattern.failed_bear', 'lesson': 3,
         'def': 'a bearish engulfing then a close above its reference (negativity cancelled)'},
        {'ar': 'الإغلاق أعلى شمعة بيعية', 'en': 'close above a selling candle', 'rule': 'pattern.above_sell', 'lesson': 3,
         'def': 'a selling candle then a close above its high (negativity cancelled)'},
        {'ar': 'كسر شمعة شرائية ثم الإغلاق أعلاها', 'en': 'broken buying candle then close above', 'rule': 'pattern.broken_buy', 'lesson': 3,
         'def': 'a buying candle broken below its low (wick or body), then a close above its high; NO such pattern as a plain close above a buying candle'},
        {'ar': 'الدايفرجنس الإيجابي', 'en': 'positive divergence', 'rule': 'pattern.div_bull', 'lesson': 3,
         'def': 'price lower low while RSI higher low; for confirmation only, not standalone entry'},
    ],
    'volume': [
        {'ar': 'بار كميات عالي جداً', 'en': 'very high volume bar', 'rule': 'volume.high', 'lesson': 4,
         'def': 'judged by eye vs the bars before it; no fixed threshold'},
        {'ar': 'بار كميات عالي', 'en': 'high volume bar', 'rule': 'volume.high', 'lesson': 4,
         'def': 'below "very high" but still prominent vs the bars before it'},
        {'ar': 'لون بار الفوليوم لا أهمية له', 'en': 'volume bar color is irrelevant', 'rule': None, 'lesson': 4,
         'def': 'color follows the candle close, not the signal'},
        {'ar': 'الفوليوم يُفهم ولا يُحفظ', 'en': 'volume is understood, not memorized', 'rule': None, 'lesson': 4,
         'def': 'understand the cause of the volume, then predict the move'},
        {'ar': 'أسباب تكون الفوليوم: مقابل دعم أو مقاومة', 'en': 'volume forms against support or resistance', 'rule': 'volume.cause', 'lesson': 4,
         'def': 'against a prior high/low, volume candle high/low, broken candle, or prior top/bottom'},
    ],
    'method': [
        {'ar': 'لا دخول إلا باكتمال النموذج', 'en': 'no entry except on pattern completion', 'rule': 'method.entry', 'lesson': 3,
         'def': 'a zone/support gives positivity, never a direct entry; a completed intraday pattern is required'},
        {'ar': 'وقف الخسارة = أدنى نقطة بين المرجع والإغلاق', 'en': 'stop = lowest point between reference and close', 'rule': 'method.stop', 'lesson': 3,
         'def': 'the lowest point between the pattern line and the confirming close'},
        {'ar': 'حد 5% في الدرس الرابع', 'en': '5% stop limit (lesson 4 example)', 'rule': 'method.stop5', 'lesson': 4,
         'def': 'a trade whose stop exceeds 5% is rejected in that example; not the general 3% rule'},
        {'ar': 'إدارة الصفقة', 'en': 'trade management', 'rule': 'method.management', 'lesson': 5,
         'def': 'quality comes from management, not from the pattern alone'},
        {'ar': 'شموع المزاد لا قيمة لها', 'en': 'auction candles count for nothing', 'rule': None, 'lesson': 3,
         'def': 'ignore auction candles as if they do not exist'},
        {'ar': 'فاصل أكبر / فاصل أصغر', 'en': 'larger / smaller timeframe', 'rule': None, 'lesson': 1,
         'def': 'zone on the larger timeframe, pattern on the smaller (5m/15m, or 1h if busy)'},
    ],
}

# Arabic term -> rule id (flat, for lookups)
_TERM_TO_RULE = {}
for _cat in GLOSSARY.values():
    for _e in _cat:
        if _e.get('rule'):
            _TERM_TO_RULE.setdefault(_e['ar'], _e['rule'])


def terms_for(rule_id):
    """All Arabic terms for a rule id."""
    out = []
    for cat in GLOSSARY.values():
        for e in cat:
            if e.get('rule') == rule_id:
                out.append(e['ar'])
    return sorted(set(out))


def entry_for_rule(rule_id):
    """First entry for a rule id."""
    for cat in GLOSSARY.values():
        for e in cat:
            if e.get('rule') == rule_id:
                return e
    return None


def categories():
    return list(GLOSSARY.keys())


if __name__ == '__main__':
    import json
    print(json.dumps(GLOSSARY, ensure_ascii=False, indent=2))

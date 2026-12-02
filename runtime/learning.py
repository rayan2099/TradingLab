"""TradingLab Learning Engine.

The root-cause experiments (scripts/root_cause.py) established that the model KNOWS the
rules (knowledge 100 %) and can APPLY them when told which rule (application 100 %), but
fails at RETRIEVAL (33 %) and INVESTIGATION (17 %). This module therefore provides two
things the prompt lacked:

1. an ordered INVESTIGATION procedure - visual triggers to check first,
2. a RETRIEVAL index - observed visual features -> candidate methodology concepts,

plus a structured concept module per concept (Arabic term, teacher's definition,
measurement convention, visual characteristics, applicability, examples, counterexamples,
exceptions, common mistakes, relationships, deterministic verification, exam cases).

This is the knowledge side of the competence ladder (L1-L7); recognition/discrimination/
discovery/generalization are measured by the benchmark, not stored here.
"""
from __future__ import annotations

# Each concept: full structured module grounded in the lesson 1-5 transcripts.
CONCEPTS = {
    'candle.gap_up_sell': {
        'ar': 'شمعة بيعية ذات فجوة علوية',
        'definition': 'a candle that opens with a gap UP, then falls from its open to its close by the threshold',
        'measurement': {'what': 'open-to-close % change', 'from': 'open', 'to': 'close',
                        'NOT_from': 'the prior close', 'why': 'the teacher: the gap candle is measured from its opening to its closing'},
        'visual_triggers': ['open above the prior high (gap)', 'red body', 'open-to-close drop >= threshold'],
        'applicable_when': 'the candle opens above the prior high and its open->close fall is >= the timeframe threshold',
        'thresholds': {5: 1.0, 15: 1.0, 60: 3.0, 1440: 3.0, 10080: 10.0},
        'positive_examples': ['B001-001 (the teacher reminds: measured open to close)'],
        'counterexamples': ['a candle that opens flat but falls is just a selling candle, not a gap-up selling candle'],
        'exceptions': ['if there is a gap, the reference is the open, not the prior close'],
        'common_mistakes': ['measuring from the prior close instead of open-to-close', 'confusing with a plain selling candle'],
        'relationships': ['candle.sell', 'volume.definition', 'zone.buyer'],
        'deterministic': "chart_v53.classify: b['o'] > prev['h'] and (o-c)/o >= threshold -> gap_up_selling",
        'exam_cases': ['B001-001'],
    },
    'candle.gap_down_buy': {
        'ar': 'شمعة شرائية ذات فجوة سفلية',
        'definition': 'a candle that opens with a gap DOWN, then rises open-to-close by the threshold',
        'measurement': {'what': 'open-to-close % change', 'from': 'open', 'to': 'close', 'NOT_from': 'prior close'},
        'visual_triggers': ['open below the prior low (gap)', 'green body', 'open-to-close rise >= threshold'],
        'applicable_when': 'the candle opens below the prior low and its open->close rise is >= the timeframe threshold',
        'thresholds': {5: 1.0, 15: 1.0, 60: 3.0, 1440: 3.0, 10080: 10.0},
        'positive_examples': [], 'counterexamples': ['a plain green candle without a gap'],
        'exceptions': ['with a news gap-down and high volume, the exit line is the body top'],
        'common_mistakes': ['assuming gap direction from the word "gap" alone'],
        'relationships': ['candle.prominent_buy', 'volume.definition'],
        'deterministic': "chart_v53.classify: b['o'] < prev['l'] and (c-o)/o >= threshold -> gap_down_buying",
        'exam_cases': [],
    },
    'volume.above': {
        'ar': 'الإغلاق أعلى شمعة الكميات',
        'definition': 'a later close above the high of a volume candle',
        'measurement': {'what': 'close vs the volume candle high', 'from': 'volume candle high', 'to': 'later close'},
        'visual_triggers': ['a volume bar taller than the prior bars', 'a close above that candle'],
        'applicable_when': 'a volume candle formed (judged by eye vs the bars before it) and a later candle closes above its high',
        'positive_examples': ['B001-020 (closed above the volume candle, negativity cancelled)'],
        'counterexamples': ['a close above a NON-volume candle'],
        'exceptions': ['volume is judged by eye, no fixed threshold; IEX volume is single-venue'],
        'common_mistakes': ['using a fixed numeric volume threshold'],
        'relationships': ['volume.definition', 'zone.buyer'],
        'deterministic': 'methodology_v12.close_above_sell / reasoning.detect_candle_patterns (above_sell)',
        'exam_cases': ['B001-020'],
    },
    'pattern.engulf_bull': {
        'ar': 'الشمعة الابتلاعية الإيجابية',
        'definition': 'a candle whose body engulfs the PRIOR candle (full = ideal incl. wicks, body = non-ideal)',
        'measurement': {'what': 'reference line', 'where': 'on the CLOSE, not the high'},
        'visual_triggers': ['green body larger than the prior red body', 'single-decision at close'],
        'applicable_when': 'the current candle body (and optionally wicks) engulfs the prior candle, opposite color',
        'positive_examples': ['B001-018 (bullish engulfing highlighted)'],
        'counterexamples': ['B001-011: the prior candle closed below and was NOT engulfed -> not an engulfing'],
        'exceptions': ['ideal vs non-ideal (body only); volume and % change are irrelevant'],
        'common_mistakes': ['putting the reference on the high instead of the close', 'claiming an engulfing when the prior was not engulfed'],
        'relationships': ['pattern.engulf_bear', 'volume.definition'],
        'deterministic': 'methodology_v12.engulf',
        'exam_cases': ['B001-011', 'B001-018'],
    },
    'zone.buyer': {
        'ar': 'منطقة مشتري / تحقق الإيجابية',
        'definition': 'a buyer zone is confirmed by positivity achieved OR negativity cancelled; reaching the zone is NOT an entry',
        'measurement': {'what': 'positivity achieved / negativity cancelled', 'entry': 'only on a completed supporting pattern'},
        'visual_triggers': ['price at a prior low / buying candle / volume candle', 'a supporting intraday pattern'],
        'applicable_when': 'price returns to a buyer zone AND a supporting intraday pattern completes inside it',
        'positive_examples': ['B001-007 (say positivity achieved, not entry)'],
        'counterexamples': ['B001-012: do not enter just because price reached a bottom'],
        'exceptions': ['the zone itself gives positivity, never a direct entry'],
        'common_mistakes': ['calling a zone touch an "entry"', 'entering without a completed pattern'],
        'relationships': ['method.entry', 'zone.prior_low', 'volume.above'],
        'deterministic': 'methodology_v12.qualify (zone + pattern_complete + intraday)',
        'exam_cases': ['B001-007', 'B001-012'],
    },
    'pattern.shooting': {
        'ar': 'الشهاب الساقط',
        'definition': 'mostly a long upper wick, small body at the bottom; completed by a close below it',
        'measurement': {'what': 'close below the shooting star', 'reference': 'its high and low'},
        'visual_triggers': ['long upper wick', 'small body low'],
        'applicable_when': 'a candle with a long upper wick and small body forms, then a later close below it',
        'positive_examples': ['B001-014 (exit after close below the shooting star)'],
        'counterexamples': ['a candle with a long LOWER wick (that is a pin bar, bullish)'],
        'exceptions': ['color irrelevant; exit timing is a parameter (early vs confirmed)'],
        'common_mistakes': ['confusing with a pin bar'],
        'relationships': ['pattern.pin', 'method.management'],
        'deterministic': 'not yet coded (wick/body ratio threshold not teacher-defined)',
        'exam_cases': ['B001-014'],
    },
    'pattern.doji_bear': {
        'ar': 'الدوجي البيعية',
        'definition': 'body small vs the wicks in a seller zone; completed by a close below it',
        'measurement': {'what': 'close below the doji', 'reference': 'its high and low'},
        'visual_triggers': ['small body vs long wicks'],
        'applicable_when': 'a doji forms in a seller zone and closes below',
        'positive_examples': ['B001-013 (a doji at a bottom may be positive, not negative)'],
        'counterexamples': ['a doji at a bottom is not automatically bearish'],
        'exceptions': ['not every doji is negative; location matters'],
        'common_mistakes': ['treating every doji as negative'],
        'relationships': ['pattern.doji_bull', 'zone.seller'],
        'deterministic': 'not yet coded (body/wick ratio threshold not teacher-defined)',
        'exam_cases': ['B001-013'],
    },
}

# Ordered investigation checklist: what to check first, in the teacher's priority order.
INVESTIGATION_ORDER = [
    {'feature': 'gap', 'check': 'does a candle open beyond the prior high/low?', 'concepts': ['candle.gap_up_sell', 'candle.gap_down_buy']},
    {'feature': 'volume candle', 'check': 'is any volume bar clearly taller than the prior bars (by eye)?', 'concepts': ['volume.above', 'volume.below', 'volume.definition']},
    {'feature': 'engulfing', 'check': 'does a candle body engulf the PRIOR candle?', 'concepts': ['pattern.engulf_bull', 'pattern.engulf_bear']},
    {'feature': 'zone', 'check': 'is price at a drawn rectangle / prior high / prior low?', 'concepts': ['zone.buyer', 'zone.seller', 'zone.prior_low', 'zone.prior_high', 'zone.broken_high', 'zone.broken_low']},
    {'feature': 'wick shape', 'check': 'long upper wick (shooting star) or long lower wick (pin bar)?', 'concepts': ['pattern.shooting', 'pattern.pin']},
    {'feature': 'doji', 'check': 'is the body small vs the wicks?', 'concepts': ['pattern.doji_bear', 'pattern.doji_bull']},
    {'feature': 'broken level', 'check': 'did price break a prior high/low and return?', 'concepts': ['pattern.false_break', 'pattern.false_breakout', 'zone.broken_high', 'zone.broken_low']},
]


def explain(concept_id):
    return CONCEPTS.get(concept_id)


def retrieve(features):
    """Map observed visual features to candidate concepts (deterministic index)."""
    hits = []
    for item in INVESTIGATION_ORDER:
        if item['feature'] in features:
            hits.extend(item['concepts'])
    return sorted(set(hits))


def investigation_prompt():
    """A compact investigation directive for the vision prompt, from INVESTIGATION_ORDER."""
    lines = ['Inspect the chart in this order; for each feature state what you see:']
    for i, item in enumerate(INVESTIGATION_ORDER, 1):
        lines.append(f'{i}. {item["feature"]}: {item["check"]}')
    return '\n'.join(lines)


if __name__ == '__main__':
    import json
    print(json.dumps(CONCEPTS, ensure_ascii=False, indent=2))

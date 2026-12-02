#!/usr/bin/env python3
"""First-pass benchmark adjudication: map each B001 teacher reply to a registry rule and
classify it. This is the SOURCE-GROUNDED mapping step (ANNOTATION_PROTOCOL step 4), not the
frozen label — every case stays pending_adjudication until the owner freezes it.

Usage:  python3 scripts/adjudicate_b001.py [--bench-root ~/Downloads/TradingLab_v03]
"""
import argparse, json
from pathlib import Path

# Correction keywords -> rule ids, grounded in the lesson 1-5 transcripts + glossary.
CORRECTION_RULES = [
    ('الفجوة', 'candle.gap_up_sell'),          # gap candle measured open-to-close
    ('الافتتاح', 'candle.gap_up_sell'),
    ('الكميات', 'volume.definition'),          # volume candle
    ('الإغلاق أعلاها', 'volume.above'),        # close above the volume/buying candle
    ('الإغلاق أدناها', 'volume.below'),
    ('تحقق الإيجابي', 'zone.buyer'),           # positivity achieved, not "entry"
    ('الخط', 'zone.prior_low'),                # line precision (zone boundary)
    ('أعلى', 'zone.prior_high'),
    ('القمة المخترقة', 'zone.broken_high'),
    ('قاع', 'zone.prior_low'),
]


def classify(text):
    if not text:
        return 'empty', []
    t = text
    rules = sorted({r for k, r in CORRECTION_RULES if k in t})
    if any(w in t for w in ('وفقك الله', 'ليست ضمن واجب', 'تطبيق جميل', 'جمييييييل', 'أحسنت', 'كفو')):
        kind = 'praise_or_ack'
    elif any(w in t for w in ('اشرح', 'لماذا', '؟')):
        kind = 'question'
    elif rules:
        kind = 'correction'
    else:
        kind = 'other'
    return kind, rules


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bench-root', default=str(Path.home() / 'Downloads' / 'TradingLab_v03'))
    a = ap.parse_args()
    answers = json.loads((Path(a.bench_root) / 'benchmark_B001' / 'restricted_answers' / 'answers.json').read_text())
    out = []
    for x in answers:
        text = ' '.join(r.get('text', '') for r in x.get('expert_replies', []))
        kind, rules = classify(text)
        out.append({'case_id': x.get('case_id'), 'kind': kind, 'rules': rules,
                    'reply_excerpt': text[:80]})
    summary = {'total': len(out),
               'kinds': {k: sum(1 for o in out if o['kind'] == k) for k in sorted({o['kind'] for o in out})},
               'cases_with_rule': sum(1 for o in out if o['rules']),
               'cases': out}
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()

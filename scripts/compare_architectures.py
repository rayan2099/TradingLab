#!/usr/bin/env python3
"""A/B/C/D architecture comparison on identical development cases (B001).

A  original unstructured vision (name rules from a list)
B  structured methodological prompt (investigation checklist)
C  B + deterministic hybrid retrieval (features -> ranked rules)
D  B + dynamic investigation loop (features -> ranked conclusion)

Configs C and D use B's observed features, so only A and B need model calls (2/case).
Measures: rule recall (top set vs reference), false-positive rate, abstention rate.
"""
import base64, json, os, sys, time, urllib.request
from pathlib import Path

ENDPOINT = 'https://api.deepseek.com/chat/completions'
MODEL = 'deepseek-flash'
REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / 'runtime'))
import learning, retrieval, investigation  # noqa: E402

REF = {l['case_id']: l for l in json.load(open(REPO / 'registries' / 'b001_reference_labels.json'))['labels']}
RULE_LIST = ['candle.gap_up_sell','candle.gap_down_buy','volume.above','volume.below','zone.buyer',
             'zone.seller','zone.prior_low','zone.prior_high','zone.broken_high','zone.broken_low',
             'zone.uptrend','zone.downtrend','pattern.engulf_bull','pattern.engulf_bear',
             'pattern.shooting','pattern.doji_bear','pattern.doji_bull','method.entry',
             'candle.prominent_buy','candle.sell','pattern.false_break','pattern.false_breakout',
             'pattern.inside','pattern.fakey','pattern.pin']

PROMPT_A = ('From this list ' + json.dumps(RULE_LIST) + ' which rule(s) does this chart illustrate? '
             'Return JSON {"rules":[...]}')
PROMPT_B = (learning.investigation_prompt() +
            '\nFrom this list ' + json.dumps(RULE_LIST) +
            ' which rule(s) does the chart clearly illustrate? Return JSON {"features":[...], "rules":[...]}')


def call(path, prompt):
    b64 = base64.b64encode(Path(path).read_bytes()).decode()
    body = json.dumps({'model': MODEL, 'thinking': {'type': 'disabled'}, 'max_tokens': 600,
                       'response_format': {'type': 'json_object'},
                       'messages': [{'role': 'user', 'content': [{'type': 'text', 'text': prompt},
                           {'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + b64}}]}]}).encode()
    req = urllib.request.Request(ENDPOINT, data=body, method='POST',
                                 headers={'Authorization': 'Bearer ' + os.environ['DEEPSEEK_API_KEY'],
                                          'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)['choices'][0]['message']['content']


def score(top_rules, ref_rules):
    top = set(top_rules); ref = set(ref_rules)
    recall = len(top & ref) > 0
    fp = len(top - ref)
    abstain = len(top) == 0
    return recall, fp, abstain


def main():
    base = Path.home() / 'Downloads' / 'TradingLab_v03' / 'benchmark_B001' / 'exam' / 'images'
    cases = [REF[c] for c in sorted(REF) if REF[c]['evidence_sufficiency'] == 'sufficient']
    agg = {k: {'recall': 0, 'fp': 0, 'abstain': 0} for k in 'ABCD'}
    tokens = 0
    for l in cases:
        img = base / f'{l["case_id"]}.jpg'
        ref_rules = l['rule_ids']
        # A and B (model calls)
        try:
            ra = json.loads(call(img, PROMPT_A)); ra_rules = ra.get('rules', [])
        except Exception:
            ra_rules = []
        time.sleep(0.2)
        try:
            rb = json.loads(call(img, PROMPT_B)); rb_rules = rb.get('rules', []); feats = rb.get('features', [])
        except Exception:
            rb_rules, feats = [], []
        # C: retrieval on features; D: investigation on features
        rc_rules = [c for c, _, _ in retrieval.retrieve('', features=feats)[:5]]
        rd = investigation.run(feats, '', None)
        rd_rules = [c['concept'] for c in rd['conclusion'][:5]]
        for k, rules in (('A', ra_rules), ('B', rb_rules), ('C', rc_rules), ('D', rd_rules)):
            rec, fp, ab = score(rules, ref_rules)
            agg[k]['recall'] += int(rec); agg[k]['fp'] += fp; agg[k]['abstain'] += int(ab)
        time.sleep(0.2)
    n = len(cases)
    for k in 'ABCD':
        agg[k]['recall'] = round(agg[k]['recall'] / n, 3)
        agg[k]['fp_rate'] = round(agg[k]['fp'] / n, 3)
        agg[k]['abstain'] = round(agg[k]['abstain'] / n, 3)
    out = {'n': n, 'configs': agg}
    Path(REPO / 'registries' / 'b001_arch_compare.json').write_text(json.dumps(out, indent=2) + '\n')
    print(json.dumps(out, indent=2))


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Stage B benchmark: deepseek-flash vs deepseek-v4-pro, identical cases/observations/scoring.

Interpretation given CORRECT observations (isolates reasoning/knowledge-application).
Both run with thinking disabled + json_object (comparable conditions).
"""
import json, os, sys, time, urllib.request
from pathlib import Path

ENDPOINT = 'https://api.deepseek.com/chat/completions'
REPO = Path(__file__).resolve().parent.parent
REF = {l['case_id']: l for l in json.load(open(REPO / 'registries' / 'b001_reference_labels.json'))['labels']}
RULE_LIST = ['zone.uptrend','zone.downtrend','zone.prior_low','zone.prior_high','zone.broken_high',
             'zone.broken_low','zone.buyer','zone.seller','volume.above','volume.below',
             'volume.definition','candle.gap_up_sell','candle.gap_down_buy','candle.prominent_buy',
             'candle.sell','pattern.engulf_bull','pattern.engulf_bear','pattern.shooting',
             'pattern.doji_bear','pattern.doji_bull','method.entry']


def call(model, messages, max_tokens=400):
    body = json.dumps({'model': model, 'thinking': {'type': 'disabled'}, 'max_tokens': max_tokens,
                       'response_format': {'type': 'json_object'}, 'messages': messages}).encode()
    req = urllib.request.Request(ENDPOINT, data=body, method='POST',
                                 headers={'Authorization': 'Bearer ' + os.environ['DEEPSEEK_API_KEY'],
                                          'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


def run(model):
    cases = [REF[c] for c in sorted(REF) if REF[c]['evidence_sufficiency'] == 'sufficient']
    rule_hit = dec = 0
    tokens = 0
    for l in cases:
        prompt = (f'You are given a VERIFIED chart observation (already correct). Observation: {l["expected"]}. '
                  f'Apply Abu Abdullah methodology: which rule id(s) from {json.dumps(RULE_LIST)} and what '
                  f'decision (observation|no_entry|exit|abstain)? Return JSON {{"rules":[...],"decision":"..."}}.')
        try:
            r = call(model, [{'role': 'user', 'content': prompt}])
            tokens += r.get('usage', {}).get('total_tokens', 0)
            d = json.loads(r['choices'][0]['message']['content'])
        except Exception as e:
            d = {'rules': [], 'decision': 'error'}
        ref_rules = set(l['rule_ids'] or [])
        rule_hit += int(len(set(d.get('rules', [])) & ref_rules) > 0)
        dec += int(d.get('decision') == l['decision'])
        time.sleep(0.2)
    n = len(cases)
    return {'model': model, 'n': n, 'rule_recall': round(rule_hit / n, 3),
            'decision_accuracy': round(dec / n, 3), 'tokens': tokens}


if __name__ == '__main__':
    model = sys.argv[1] if len(sys.argv) > 1 else 'deepseek-v4-pro'
    print(json.dumps(run(model), indent=2))

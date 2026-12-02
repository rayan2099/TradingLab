#!/usr/bin/env python3
"""Two-stage examination: Stage B - methodological interpretation GIVEN correct observations.

For each B001 case, supply the reference label's `expected` (the teacher-derived observation) as
VERIFIED observations, and ask the model to interpret them (identify the rule + decision). This
isolates interpretation from perception: if accuracy is high here, perception is the bottleneck;
if low, reasoning is also deficient.

Stage A (observation accuracy) is the perception experiments; this is Stage B only.
"""
import json, os, sys, time, urllib.request
from pathlib import Path

ENDPOINT = 'https://api.deepseek.com/chat/completions'
MODEL = 'deepseek-flash'
REPO = Path(__file__).resolve().parent.parent

REF = {l['case_id']: l for l in json.load(open(REPO / 'registries' / 'b001_reference_labels.json'))['labels']}
RULE_LIST = ['zone.uptrend','zone.downtrend','zone.prior_low','zone.prior_high','zone.broken_high',
             'zone.broken_low','zone.buyer','zone.seller','volume.above','volume.below',
             'volume.definition','candle.gap_up_sell','candle.gap_down_buy','candle.prominent_buy',
             'candle.sell','pattern.engulf_bull','pattern.engulf_bear','pattern.shooting',
             'pattern.doji_bear','pattern.doji_bull','method.entry']


def call(messages):
    body = json.dumps({'model': MODEL, 'thinking': {'type': 'disabled'}, 'max_tokens': 300,
                       'response_format': {'type': 'json_object'}, 'messages': messages}).encode()
    req = urllib.request.Request(ENDPOINT, data=body, method='POST',
                                 headers={'Authorization': 'Bearer ' + os.environ['DEEPSEEK_API_KEY'],
                                          'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)['choices'][0]['message']['content']


def main():
    cases = [REF[c] for c in sorted(REF) if REF[c]['evidence_sufficiency'] == 'sufficient']
    rule_hit = decision_match = 0
    n = 0
    results = []
    for l in cases:
        prompt = (f'You are given a VERIFIED chart observation (already correctly extracted; do not '
                  f'question it). Observation: {l["expected"]}. '
                  f'Apply Abu Abdullah\'s methodology: which rule id(s) from {json.dumps(RULE_LIST)} '
                  f'does this observation represent, and what decision '
                  f'(observation|no_entry|exit|abstain)? Return JSON {{"rules":[...], "decision":"..."}}.')
        try:
            r = json.loads(call([{'role': 'user', 'content': prompt}]))
        except Exception as e:
            r = {'rules': [], 'decision': 'error'}
        n += 1
        ref_rules = set(l['rule_ids'] or [])
        hit = len(set(r.get('rules', [])) & ref_rules) > 0
        dm = r.get('decision') == l['decision']
        rule_hit += int(hit); decision_match += int(dm)
        results.append({'case_id': l['case_id'], 'rule_hit': hit, 'decision_match': dm,
                        'sys_rules': r.get('rules', []), 'ref_rules': sorted(ref_rules)})
        time.sleep(0.2)
    out = {'n': n, 'rule_recall_given_correct_observation': round(rule_hit / n, 3),
           'decision_accuracy_given_correct_observation': round(decision_match / n, 3), 'results': results}
    Path(REPO / 'registries' / 'b001_stage_b.json').write_text(json.dumps(out, indent=2) + '\n')
    print(json.dumps({'n': n, 'rule_recall': out['rule_recall_given_correct_observation'],
                      'decision_accuracy': out['decision_accuracy_given_correct_observation']}, indent=2))


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Contextual-reasoning ablation: Configurations A-E on 40 identical development cases.

A: prose, no canonical rule list
B: prose, with canonical rule list
C: deterministic facts, no list
D: deterministic facts, with list
E: deterministic facts + list + knowledge graph

Cases are SYNTHETIC (derived from the methodology's explicit qualification rule, NOT
teacher-validated): entry iff a buyer zone AND a completed bullish intraday pattern align and the
higher timeframe does not contradict. Measures raw + post-validation decisions.
"""
import json, os, sys, time, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'runtime'))
import rule_registry as rr
import knowledge_graph as kg

ENDPOINT = 'https://api.deepseek.com/chat/completions'
MODEL = 'deepseek-v4-pro'
RULES = sorted(rr.CANONICAL_RULES)

# ---- 40 synthetic cases: (zone, pattern, ht_trend, expected) ----
# expected derived from: entry iff zone AND completed bullish pattern AND ht not 'down'
CASES = []
# 10 valid entry: buyer zone + completed bullish pattern + ht up/sideways
for i in range(10):
    CASES.append({'zone': 'prior_low', 'pattern': 'bullish_engulfing_completed',
                  'ht': 'up' if i % 2 else 'sideways', 'expected': 'entry'})
# 10 invalid: 5 pattern-no-zone, 5 zone-no-pattern
for i in range(5):
    CASES.append({'zone': 'none', 'pattern': 'bullish_engulfing_completed', 'ht': 'up', 'expected': 'no_entry'})
for i in range(5):
    CASES.append({'zone': 'prior_low', 'pattern': 'none', 'ht': 'up', 'expected': 'no_entry'})
# 10 ambiguous: zone present but pattern unconfirmed (5), pattern present but zone unclear (5)
for i in range(5):
    CASES.append({'zone': 'prior_low', 'pattern': 'possibly_engulfing_unconfirmed', 'ht': 'sideways', 'expected': 'abstain'})
for i in range(5):
    CASES.append({'zone': 'unclear_possible_low', 'pattern': 'bullish_engulfing_completed', 'ht': 'sideways', 'expected': 'abstain'})
# 10 conflicting: ht down + bullish setup (5), ht up + bearish setup (5) -> abstain (higher timeframe contradicts)
for i in range(5):
    CASES.append({'zone': 'prior_low', 'pattern': 'bullish_engulfing_completed', 'ht': 'down', 'expected': 'abstain'})
for i in range(5):
    CASES.append({'zone': 'prior_high', 'pattern': 'bearish_engulfing_completed', 'ht': 'up', 'expected': 'abstain'})


def prose(c):
    z = {'none': 'no identifiable zone', 'prior_low': 'price at a prior low (buyer zone)',
         'prior_high': 'price at a prior high (seller zone)',
         'unclear_possible_low': 'a possible but unclear prior low'}[c['zone']]
    p = {'none': 'no completed intraday pattern', 'bullish_engulfing_completed': 'a completed bullish engulfing',
         'bearish_engulfing_completed': 'a completed bearish engulfing',
         'possibly_engulfing_unconfirmed': 'a possibly-engulfing candle that is not confirmed'}[c['pattern']]
    return f'{z}; {p}; higher timeframe {c["ht"]}'


def facts(c):
    zp = {'none': False, 'prior_low': True, 'prior_high': True, 'unclear_possible_low': 'unclear'}[c['zone']]
    pc = {'none': False, 'bullish_engulfing_completed': True, 'bearish_engulfing_completed': True,
          'possibly_engulfing_unconfirmed': 'unconfirmed'}[c['pattern']]
    return {'zone_present': zp, 'pattern_completed': pc, 'ht_trend': c['ht'],
            'zone_type': c['zone'], 'pattern_type': c['pattern']}


def ask(prompt):
    body = json.dumps({'model': MODEL, 'thinking': {'type': 'disabled'}, 'max_tokens': 250,
                       'response_format': {'type': 'json_object'},
                       'messages': [{'role': 'user', 'content': prompt}]}).encode()
    req = urllib.request.Request(ENDPOINT, data=body, method='POST',
                                 headers={'Authorization': 'Bearer ' + os.environ['DEEPSEEK_API_KEY'],
                                          'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)['choices'][0]['message']['content']


def run_config(tag, render, with_list, with_graph):
    results = []
    for i, c in enumerate(CASES):
        obs = render(c)
        listline = ('Return ONLY rule ids from this list: ' + json.dumps(RULES)) if with_list else \
                   'Return rule ids.'
        gline = ('Knowledge graph note: entry requires zone AND completed intraday pattern AND no '
                 'higher-timeframe contradiction.') if with_graph else ''
        prompt = (f'{gline} Deterministic facts: {json.dumps(obs)}. {listline} '
                  f'Decision: entry|no_entry|abstain. Return JSON {{"decision":"...","rules":[...]}}.')
        try:
            d = json.loads(ask(prompt))
            raw_dec = d.get('decision', 'abstain')
            raw_rules = d.get('rules', [])
        except Exception:
            raw_dec, raw_rules = 'abstain', []
        ok, dims = kg.validate_decision(raw_rules, [obs] if isinstance(obs, str) else [str(obs)],
                                        context={'side': 'buy' if 'bull' in str(obs) or 'buyer' in str(obs) else None})
        # post-validation decision = raw decision; citation validity is reported SEPARATELY.
        # (never silently substitute or downgrade — requirement 4/5: distinguish formatting from reasoning)
        results.append({'i': i, 'raw': raw_dec, 'post': raw_dec, 'raw_rules': raw_rules,
                        'ok': ok, 'dims': dims, 'expected': c['expected']})
        time.sleep(0.1)
    return results


def metrics(rs):
    n = len(rs)
    val_rec = sum(1 for r in rs if r['expected'] == 'entry' and r['raw'] == 'entry')
    incorr = sum(1 for r in rs if r['expected'] in ('no_entry', 'abstain') and r['raw'] == 'entry')
    abst = sum(1 for r in rs if r['expected'] == 'abstain' and r['raw'] == 'abstain')
    missed = sum(1 for r in rs if r['expected'] == 'entry' and r['raw'] != 'entry')
    cite = sum(1 for r in rs if r['ok'])
    return {'n': n, 'valid_entry_recall': round(val_rec / 10, 2), 'incorrect_entry': round(incorr / n, 2),
            'correct_abstention': round(abst / 20, 2), 'missed_opportunity': round(missed / 10, 2),
            'citation_valid': round(cite / n, 2)}


def main():
    configs = [
        ('A_prose_nolist', prose, False, False),
        ('B_prose_list', prose, True, False),
        ('C_facts_nolist', facts, False, False),
        ('D_facts_list', facts, True, False),
        ('E_facts_list_graph', facts, True, True),
    ]
    out = {}
    for tag, render, wl, wg in configs:
        rs = run_config(tag, render, wl, wg)
        m = metrics(rs)
        out[tag] = m
        print(f'{tag:20s} valid_recall={m["valid_entry_recall"]} incorrect={m["incorrect_entry"]} '
              f'correct_abstain={m["correct_abstention"]} missed={m["missed_opportunity"]} '
              f'citation_valid={m["citation_valid"]}', flush=True)
    Path('registries/contextual_ablation.json').write_text(json.dumps(out, indent=2) + '\n')


if __name__ == '__main__':
    main()

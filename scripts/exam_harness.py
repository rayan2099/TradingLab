#!/usr/bin/env python3
"""TradingLab Universal Model Examination System — provider-independent reasoning harness.

Separates: knowledge (learning.py), retrieval (citation.py), examination (this file), scoring
(exam_scorer), from provider adapters (reasoner.py). Evaluates any reasoning model under identical
observations, knowledge, Arabic terminology, decision options, output contract and scoring.

Providers: deepseek (live), openai / anthropic / gemini (adapters; require their keys).
"""
import json, os, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'runtime'))

DECISION_OPTIONS = ['observation', 'no_entry', 'exit', 'abstain']


def build_prompt(observation, include_glossary=False):
    """Identical prompt for every provider. No case-specific hints, no answer leakage."""
    import learning
    guide = ''
    if include_glossary:
        guide = 'Concept glossary: ' + '; '.join(
            f'{rid}={c["ar"]} ({c["definition"]})' for rid, c in sorted(learning.CONCEPTS.items()))[:3500] + '. '
    import citation
    return (f'{guide}Verified observation: {observation}. Identify the methodology concept(s) and '
            f'decision. Decision must be one of {json.dumps(DECISION_OPTIONS)}. '
            f'{citation.citation_instruction()} '
            f'Return JSON {{"decision":"...","rules":[...],"reason":"..."}}.')


def reason(provider, model, messages):
    """Provider-independent reasoner. Returns {content, usage, latency_ms, cost_est}. Raises on no key."""
    from reasoner import reason as _reason
    return _reason(provider, model, messages)


def main():
    import learning, citation, exam_scorer
    ref = [l for l in json.load(open('registries/b001_reference_labels.json'))['labels']
           if l['evidence_sufficiency'] == 'sufficient']
    provider = os.environ.get('EXAM_PROVIDER', 'deepseek')
    model = os.environ.get('EXAM_MODEL', 'deepseek-v4-pro')
    include_glossary = os.environ.get('EXAM_GLOSSARY', '0') == '1'
    results = []
    for l in ref:
        prompt = build_prompt(l['expected'], include_glossary)
        try:
            r = reason(provider, model, [{'role': 'user', 'content': prompt}])
            d = json.loads(r['content'])
        except Exception as e:
            d = {'decision': 'abstain', 'rules': [], 'reason': f'ERR {type(e).__name__}'}
            r = {'usage': {}, 'latency_ms': 0}
        rules, invalid = citation.validate(d.get('rules', []))
        s = exam_scorer.score(d.get('decision'), rules, invalid, l['rule_ids'] or [], l['decision'])
        s.update({'case': l['case_id'], 'provider': provider, 'model': model,
                  'usage': r.get('usage', {}), 'latency_ms': r.get('latency_ms', 0),
                  'rules': rules, 'invalid': invalid, 'reason': d.get('reason', '')[:80]})
        results.append(s)
        time.sleep(0.1)
    summary = exam_scorer.summarize(results)
    print(json.dumps(summary, indent=2))
    Path('registries/exam_benchmark.json').write_text(json.dumps({'provider': provider, 'model': model,
        'glossary': include_glossary, 'summary': summary, 'results': results}, indent=2) + '\n')


if __name__ == '__main__':
    main()

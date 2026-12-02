"""Hybrid methodological retrieval: observations -> ranked concepts.

Combines (1) deterministic visual-feature matching, (2) Arabic terminology matching,
(3) English/Arabic token overlap (semantic similarity), (4) relationship propagation,
and (5) contextual conditions, to rank the applicable methodology concepts. This is the
retrieval layer the root-cause analysis found deficient (33 %); it does NOT retrieve every
rule — it ranks only concepts whose triggers or terms match the observations.

Measure with top-1/top-3/top-5 recall against the isolated B001 reference labels.
"""
from __future__ import annotations

import re

import learning


def _tokens(text):
    text = (text or '').lower()
    return set(re.findall(r"[a-z\u0600-\u06ff]+", text))


def retrieve(observations, features=None, context=None):
    """Return a ranked list of (concept_id, score, reasons).

    observations: free-text (Arabic/English) from the vision pass, or ''.
    features:     observed visual features (subset of the investigation checklist features).
    context:      optional {'side': 'buy'|'sell', 'timeframe': int}.
    """
    obs_tokens = _tokens(observations)
    features = set(features or [])
    context = context or {}
    ranked = []
    for cid, c in learning.CONCEPTS.items():
        score = 0.0
        reasons = []
        # 1. deterministic feature matching
        for item in learning.INVESTIGATION_ORDER:
            if item['feature'] in features and cid in item['concepts']:
                score += 3.0
                reasons.append(f'feature:{item["feature"]}')
        # 2. Arabic terminology matching
        ar = c['ar']
        for tok in _tokens(ar):
            if tok in obs_tokens:
                score += 2.0
                reasons.append('term:' + ar)
        # 3. token overlap with definition/triggers
        defn_tokens = _tokens(c['definition']) | _tokens(' '.join(c['visual_triggers']))
        overlap = obs_tokens & defn_tokens
        if overlap:
            score += 1.0 * min(len(overlap), 3)
            reasons.append('semantic:' + ','.join(sorted(overlap)[:3]))
        # 4. contextual conditions
        side = context.get('side')
        if side == 'buy' and ('buy' in cid or 'bull' in cid or cid in ('zone.buyer', 'volume.above', 'candle.gap_down_buy')):
            score += 0.5
        if side == 'sell' and ('sell' in cid or 'bear' in cid or cid in ('zone.seller', 'volume.below', 'candle.gap_up_sell')):
            score += 0.5
        ranked.append((cid, round(score, 2), reasons))
    # 5. relationship propagation: a concept's relatives get a small boost
    ids = {cid for cid, _, _ in ranked if score > 0 for cid in [cid]}
    boosted = []
    for cid, score, reasons in ranked:
        if score == 0 and any(cid in learning.CONCEPTS.get(r, {}).get('relationships', []) for r in ids):
            score += 0.5
            reasons.append('relationship')
        boosted.append((cid, score, reasons))
    ranked = sorted(boosted, key=lambda x: -x[1])
    return [(cid, s, r) for cid, s, r in ranked if s > 0]


def evaluate(labels_path=None):
    """top-1/top-3/top-5 recall of the retrieval index against the reference labels.

    Each reference label's concept is expressed as its deterministic visual triggers; the
    retrieval engine is asked to rank concepts from those triggers alone (no vision), so this
    measures the INDEX, isolated from perception.
    """
    import json
    from pathlib import Path
    if labels_path is None:
        labels_path = Path(__file__).resolve().parent.parent / 'registries' / 'b001_reference_labels.json'
    labels = [l for l in json.load(open(labels_path))['labels'] if l['evidence_sufficiency'] == 'sufficient']
    top1 = top3 = top5 = 0
    n = 0
    for l in labels:
        if not l['rule_ids']:
            continue
        # ground-truth observation = the concept's own visual triggers, mapped to features
        feats = set()
        for rid in l['rule_ids']:
            c = learning.CONCEPTS.get(rid)
            if not c:
                continue
            for item in learning.INVESTIGATION_ORDER:
                if rid in item['concepts']:
                    feats.add(item['feature'])
        ranked = [cid for cid, _, _ in retrieve('', features=feats)]
        n += 1
        hit = set(ranked) & set(l['rule_ids'])
        if hit and ranked and ranked[0] in l['rule_ids']:
            top1 += 1
        if hit and hit & set(ranked[:3]):
            top3 += 1
        if hit and hit & set(ranked[:5]):
            top5 += 1
    return {'n': n, 'top1': round(top1 / n, 3), 'top3': round(top3 / n, 3), 'top5': round(top5 / n, 3)}


if __name__ == '__main__':
    import json
    print(json.dumps(evaluate(), indent=2))

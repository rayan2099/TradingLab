"""Executable methodological knowledge graph + three-dimension decision validation.

Wraps the Learning Engine (learning.py) and adds:
  - per-concept provenance (source, status: teacher_stated | inferred | hypothesis)
  - prerequisites (dependency map)
  - three-dimension validation: citation / evidence / contextual

Never promotes an inference to a canonical rule without evidence. Canonical registry enforced
via rule_registry.
"""
from __future__ import annotations

import learning
import rule_registry as rr

# provenance defaults: everything in the Learning Engine is teacher-derived unless overridden.
# 'inferred' = derived from teacher examples but not stated as a standalone rule.
# 'hypothesis' = our own assumption (NOT canonical; excluded from validation).
PROVENANCE = {
    'zone.current': {'source': 'lesson 1', 'status': 'inferred'},
    'zone.opposite': {'source': 'lesson 1', 'status': 'inferred'},
    'method.confluence': {'source': 'lesson 3', 'status': 'inferred'},
    'volume.cause': {'source': 'lesson 4', 'status': 'inferred'},
    'pattern.doji_bear': {'source': 'lesson 2', 'status': 'inferred', 'note': 'body/wick threshold not teacher-defined'},
    'pattern.doji_bull': {'source': 'lesson 3', 'status': 'inferred', 'note': 'body/wick threshold not teacher-defined'},
    'pattern.pin': {'source': 'lesson 3', 'status': 'inferred', 'note': 'wick/body ratio not teacher-defined'},
    'pattern.shooting': {'source': 'lesson 2', 'status': 'inferred', 'note': 'wick/body ratio not teacher-defined'},
    'pattern.fakey': {'source': 'lesson 3', 'status': 'teacher_stated', 'note': 'hard condition: candle after mother inside range'},
}

# prerequisites: concept -> mandatory prior concepts (dependency map)
PREREQUISITES = {
    'candle.gap_up_sell': ['candle.sell'],
    'candle.gap_down_buy': ['candle.prominent_buy'],
    'volume.above': ['volume.definition'],
    'volume.below': ['volume.definition'],
    'zone.buyer': ['zone.prior_low', 'method.entry'],
    'zone.seller': ['zone.prior_high', 'method.entry'],
    'pattern.failed_bear': ['pattern.engulf_bear'],
    'pattern.broken_buy': ['candle.prominent_buy'],
    'pattern.below_buy': ['candle.prominent_buy'],
    'pattern.above_sell': ['candle.sell'],
    'method.entry': ['zone.buyer', 'zone.seller'],
    'method.stop': ['method.entry'],
    'method.stop5': ['method.stop'],
}

# conflicting/negating pairs (for contradictory-evidence detection)
CONTRADICTS = {
    ('zone.uptrend', 'zone.downtrend'),
    ('zone.buyer', 'zone.seller'),
    ('volume.above', 'volume.below'),
    ('candle.gap_up_sell', 'candle.gap_down_buy'),
    ('pattern.engulf_bull', 'pattern.engulf_bear'),
    ('zone.prior_low', 'zone.broken_low'),
    ('zone.prior_high', 'zone.broken_high'),
}


def provenance(rule):
    return PROVENANCE.get(rule, {'source': 'lesson 1-5 transcripts', 'status': 'teacher_stated'})


def prerequisites(rule):
    return PREREQUISITES.get(rule, [])


def is_canonical(rule):
    return rule in rr.CANONICAL_RULES and provenance(rule)['status'] != 'hypothesis'


def contradict(a, b):
    return (a, b) in CONTRADICTS or (b, a) in CONTRADICTS


# ---------------------------------------------------------------------------
# three-dimension validation
# ---------------------------------------------------------------------------
def validate_decision(rules, observations, context=None, decision=None):
    """Validate a decision on three dimensions. Returns (ok, {dim: [reasons]}).

    1. citation validity  — every rule id must be canonical
    2. evidence validity  — observations must support the cited rule (teacher triggers)
    3. contextual validity — the rule must be applicable in the context (timeframe / side)
    """
    context = context or {}
    dims = {'citation': [], 'evidence': [], 'contextual': []}
    valid, invalid = rr.validate_rules(rules)
    if invalid:
        dims['citation'].append('invalid_rule_ids:' + ','.join(invalid))
    for r in valid:
        c = learning.CONCEPTS[r]
        # evidence: at least one teacher trigger / feature must be observed (or the rule is method.*)
        if not r.startswith('method.') and observations is not None:
            triggers = ' '.join(c['visual_triggers']).lower()
            obs_txt = ' '.join(observations).lower()
            if not any(t.split()[0] in obs_txt for t in c['visual_triggers'] if t):
                dims['evidence'].append(f'{r}:no_supporting_observation')
        # contextual: side + timeframe
        side = context.get('side')
        if side == 'buy' and ('sell' in r or 'bear' in r):
            dims['contextual'].append(f'{r}:wrong_side_for_buy')
        if side == 'sell' and ('buy' in r or 'bull' in r):
            dims['contextual'].append(f'{r}:wrong_side_for_sell')
        tf = context.get('timeframe')
        if isinstance(tf, int) and 'thresholds' in c.get('measurement', {}) and tf not in c['measurement']['thresholds']:
            dims['contextual'].append(f'{r}:timeframe_not_defined')
    ok = not any(dims.values())
    return ok, dims


if __name__ == '__main__':
    import json
    print(json.dumps({'canonical': len(rr.CANONICAL_RULES),
                      'inferred': [r for r in PROVENANCE if PROVENANCE[r]['status'] == 'inferred']}, indent=2))

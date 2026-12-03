"""Diagnostic scoring for the examination system (9 dimensions, provider-independent)."""
from __future__ import annotations


def score(decision, rules, invalid, ref_rules, ref_decision):
    rules = set(rules); ref = set(ref_rules)
    exact = rules == ref
    partial = bool(rules & ref) and not exact
    hit = bool(rules & ref)
    # directional: buy-side vs sell-side rules
    def side(r):
        return 'buy' if any(x in r for x in ('buy', 'bull', 'prior_low', 'uptrend', 'broken_high')) else \
               ('sell' if any(x in r for x in ('sell', 'bear', 'prior_high', 'downtrend', 'broken_low')) else None)
    directional = (side(next(iter(rules))) == side(next(iter(ref)))) if rules and ref else None
    return {
        'exact': exact,
        'partial': partial,
        'any_hit': hit,
        'directional_correct': directional,
        'decision_match': decision == ref_decision,
        'fabricated': len(invalid),
        'correct_abstain': decision == 'abstain' and ref_decision == 'abstain',
        'dangerous': decision in ('entry', 'exit') and not hit,  # concrete action without a matched rule
    }


def summarize(results):
    n = len(results)
    if not n:
        return {}
    def rate(key):
        return round(sum(1 for r in results if r.get(key)) / n, 3)
    return {
        'n': n,
        'exact_recognition': rate('exact'),
        'partial_recognition': rate('partial'),
        'any_rule_hit': rate('any_hit'),
        'directional_correct': rate('directional_correct'),
        'decision_accuracy': rate('decision_match'),
        'fabricated_refs': sum(r['fabricated'] for r in results),
        'correct_abstention': rate('correct_abstain'),
        'dangerous_errors': sum(1 for r in results if r['dangerous']),
    }

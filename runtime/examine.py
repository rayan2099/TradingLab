"""Examination runner: one candidate -> deterministic evidence -> (optional model
proposal) -> entailment -> a registry record.

This is the on-case half of the examination program (E2). It ties together the
deterministic evaluator, the optional DeepSeek/mock investigator, the entailment
checker and the machine-readable registry, so a single call records a complete,
auditable examination. It never authorizes a trade and never rescore a past
decision against later market behavior.

Real records require the owner's data/labels; the runner is exercised here only
against the synthetic fixture (agreement stays UNLABELED).
"""
from datetime import datetime
from agent import digest
from qualification_v52 import evaluate as evaluate_v52
import entail
import evidence_v52 as ev
import registry


def examine_case(platform, candidate, exams_path, ask=None, guard=None, symbol=None):
    """Run one examination and append it to the registry. Returns (entry, result).

    Requires a candidate: a run with no candidate is not a chart examination.
    """
    if candidate is None:
        raise ValueError('examination requires a candidate; nothing to examine')
    initial = evaluate_v52(platform, candidate)
    symbol = symbol or getattr(platform, 'symbol', 'UNKNOWN')
    gates = initial.get('gates') or {}
    rule_ids = ev.relevant_rule_ids(candidate, initial.get('side'), gates)

    proposal = None
    warnings = []
    entailment = None
    sequence = ['scan', 'evaluate']
    if ask is not None:
        from semantic_v53 import investigate
        sequence.append('model_investigate')
        result = investigate(platform, candidate, ask)
        if result.get('status') == 'proposal':
            proposal = result.get('proposal')
            warnings = result.get('warnings', []) or []
            entailment = result.get('entailment')  # present when the V5.3 controller ran
        else:
            warnings = [{'code': result.get('status', 'failed_closed')}]
    sequence.append('entailment')
    sequence.append('record')

    observations = {
        'pattern': candidate.get('pattern'),
        'side': initial.get('side'),
        'pattern_geometry': gates.get('pattern_geometry', {}).get('state'),
        'zone_state': gates.get('zone', {}).get('state'),
        'obstruction_state': gates.get('obstruction', {}).get('state'),
        'volume_state': gates.get('volume', {}).get('state'),
        'zone_contacts': len((gates.get('zone', {}) or {}).get('contacts', []) or []),
        'obstruction_refs': len((gates.get('obstruction', {}) or {}).get('references', []) or []),
        'volume_ratio': ((gates.get('volume', {}) or {}).get('observations') or {}).get('ratio'),
    }

    decision = 'ABSTAIN'
    if proposal is not None:
        decision = 'PROPOSAL'  # a model hypothesis; still non-authoritative

    errors = []
    if entailment is not None and entailment.get('failed_gates'):
        errors = [f'entailment:{g}' for g in entailment['failed_gates']]
    errors += [w.get('code') for w in warnings]

    record = {
        'instrument': symbol,
        'timeframe': [candidate.get('frame')],
        'decision_cutoff': datetime.fromtimestamp(platform.cutoff / 1000).isoformat(),
        'chart_evidence': f'sha256:{digest(initial)}',
        'rules_invoked': rule_ids,
        'system_observations': observations,
        'investigation_sequence': sequence,
        'decision': decision,
        'confidence': None,
        'agreement': 'UNLABELED',
        'errors': errors,
        'leakage_check': 'holdout' if guard is not None else 'none',
    }
    entry = registry.record_examination(exams_path, record, auto_id=True, guard=guard)
    return entry, initial

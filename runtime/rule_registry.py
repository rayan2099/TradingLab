"""Canonical rule registry + deterministic citation validation.

Every methodological citation (rule id) must exist in the canonical registry; anything else is
rejected deterministically — never silently substituted. This eliminates hallucinated rule ids
(zone.sideways, trend.sideways, pattern.none, ...) found in the 100-session audit.
"""
from __future__ import annotations

import learning
import glossary

# canonical rule ids = the Learning Engine concepts (source-of-truth executable modules)
CANONICAL_RULES = frozenset(learning.CONCEPTS.keys())

# ids the model has been observed to invent (for regression tests)
KNOWN_INVENTED = {'zone.sideways', 'trend.sideways', 'pattern.none', 'zone.trend',
                  'candle.engulf', 'volume.buyer'}


def validate_rules(rules):
    """Return (valid, invalid) where valid are canonical ids and invalid are rejected."""
    rules = list(dict.fromkeys(str(r) for r in (rules or []) if r is not None))  # coerce + dedupe
    valid = [r for r in rules if r in CANONICAL_RULES]
    invalid = [r for r in rules if r not in CANONICAL_RULES]
    return valid, invalid


def validate_decision(rules, decision, require_nonempty=False):
    """Validate a decision payload. Returns (ok, reasons).

    - every rule id must be canonical
    - an 'abstain'/'no_entry' decision may carry empty rules; a concrete decision (observation/
      exit) should carry at least one canonical rule (unless require_nonempty is False).
    """
    reasons = []
    valid, invalid = validate_rules(rules)
    if invalid:
        reasons.append('invalid_rule_ids:' + ','.join(invalid))
    if require_nonempty and decision not in ('abstain', 'no_entry') and not valid:
        reasons.append('concrete_decision_without_rule')
    return (not reasons), reasons


if __name__ == '__main__':
    import json
    print(json.dumps({'canonical_rules': len(CANONICAL_RULES),
                      'sample': sorted(CANONICAL_RULES)[:5]}, indent=2))

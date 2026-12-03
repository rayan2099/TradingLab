"""Citation contract: structured output with canonical rule ids, deterministic validation, bounded repair.

Fixes the measured weakness (free-text "rules" in 50-83% of responses) that silently confounded the
earlier ablation. The prompt constrains rules to the canonical ids; validate rejects anything else;
repair filters to canonical (never substitutes).
"""
from __future__ import annotations

import json
import rule_registry as rr


def rules_list():
    return sorted(rr.CANONICAL_RULES)


def citation_instruction():
    """The strong citation prompt segment."""
    return ('rules MUST be a JSON array of ids chosen ONLY from this exact list, nothing else, no sentences: '
            + json.dumps(rules_list()) + '. If no rule applies, return [].')


def validate(rules):
    """Return (canonical_rules, invalid_rules)."""
    return rr.validate_rules(rules)


def repair(rules):
    """Bounded repair: keep only canonical ids (deduped). Never substitutes an invented rule."""
    valid, _ = rr.validate_rules(rules)
    return valid


def accept(rules):
    """Return (accepted_rules, rejected_rules). Rejected = invented ids (never substituted)."""
    valid, invalid = rr.validate_rules(rules)
    return valid, invalid


if __name__ == '__main__':
    print('canonical rules:', len(rules_list()))

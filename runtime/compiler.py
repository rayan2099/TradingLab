"""Methodological Knowledge Compiler.

Audits every Learning-Engine concept and classifies it by executability, so the deterministic
engine OWNS the teacher's measurement conventions (DeepSeek interprets computed evidence, it does
not re-infer "open-to-close" etc). Classification:

  A  deterministically executable rule (OHLCV-computable)
  B  precisely measurable convention (owns the measurement, e.g. open-to-close)
  C  visually recognizable characteristic (needs vision; convention may be explicit)
  D  context-dependent interpretation (significance within structure)
  E  multi-concept qualification requirement (zone + pattern + intraday)
  F  unresolved methodological definition (no teacher-defined threshold)

This is the source-to-execution traceability layer: Arabic term -> teacher explanation -> source ->
convention -> executable logic -> test -> status.
"""
from __future__ import annotations

import learning

# executable signals we treat as "real code" vs "not coded"
CODED_MARKERS = ('methodology_v12', 'chart_v53', 'paper.py', 'evidence_v52')


def classify(concept_id):
    c = learning.CONCEPTS[concept_id]
    det = (c.get('deterministic') or '').lower()
    meas = c.get('measurement') or {}
    has_convention = bool(meas.get('what'))
    not_coded = ('not yet coded' in det) or ('not coded' in det) or ('needs rsi' in det)

    if concept_id.startswith('method.'):
        return 'E' if concept_id == 'method.entry' else 'B'
    if concept_id in ('zone.current', 'zone.opposite'):
        return 'D'
    if concept_id in ('zone.buyer', 'zone.seller'):
        return 'E'  # qualification = zone positivity AND a completed pattern
    if not_coded:
        return 'C' if concept_id.startswith('pattern.') else 'F'
    if any(m in det for m in CODED_MARKERS):
        # a measurable convention that a deterministic op owns
        return 'B' if has_convention and concept_id.startswith(('candle.', 'volume.', 'zone.')) else 'A'
    return 'F'


def traceability():
    """Source-to-execution table for every concept."""
    rows = []
    for cid, c in sorted(learning.CONCEPTS.items()):
        rows.append({
            'rule': cid, 'class': classify(cid), 'ar': c['ar'],
            'convention': (c.get('measurement') or {}).get('what'),
            'measurement_from_to': (c.get('measurement') or {}).get('from'),
            'NOT_from': (c.get('measurement') or {}).get('NOT_from'),
            'executable': c.get('deterministic'),
            'source': 'lesson 1-5 transcripts + discussions',
            'status': 'CODED' if any(m in (c.get('deterministic') or '').lower() for m in CODED_MARKERS) else 'NOT_CODED',
        })
    return rows


def summary():
    rows = traceability()
    by_class = {}
    for r in rows:
        by_class.setdefault(r['class'], []).append(r['rule'])
    return {
        'total': len(rows),
        'by_class': {k: sorted(v) for k, v in sorted(by_class.items())},
        'coded': sum(1 for r in rows if r['status'] == 'CODED'),
        'not_coded': sum(1 for r in rows if r['status'] == 'NOT_CODED'),
    }


if __name__ == '__main__':
    import json
    print(json.dumps(summary(), indent=2, ensure_ascii=False))

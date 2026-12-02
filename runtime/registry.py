"""Append-only, integrity-checked examination and error registries.

Machine-readable store behind EXAMINATION_REGISTRY.md and ERROR_REGISTRY.md.
Records reference chart evidence by sha256 (never private data). Future market
behavior is recorded SEPARATELY (an outcomes file) and is never allowed inside an
examination record, so an original decision can never be retroactively rescored.
Both files are append-only with a sha256 chain, so tampering is detectable.

Usage:
    rec = {..., 'decision': 'ABSTAIN', ...}           # see REQUIRED_EXAM
    record_examination(path, rec, auto_id=True)        # assigns EX-0001, EX-0002, ...
    record_outcome(path, 'EX-0001', outcome)           # later behavior, kept separate
    record_error(path, {'failure': ..., 'layer': 'reasoning', ...})
    s = summary(path)                                   # counters, no private content
"""
import hashlib
import json
from pathlib import Path

EXAM_SCHEMA = 'tradinglab-examination-v1'
OUTCOME_SCHEMA = 'tradinglab-outcome-v1'
ERROR_SCHEMA = 'tradinglab-error-v1'

REQUIRED_EXAM = ('exam_id', 'instrument', 'timeframe', 'decision_cutoff', 'chart_evidence',
                 'rules_invoked', 'system_observations', 'investigation_sequence', 'decision')
OPTIONAL_EXAM = ('confidence', 'independent_reference', 'agreement', 'errors', 'corrective_action', 'leakage_check', 'notes')

AGREEMENTS = ('MATCH', 'MISMATCH', 'UNLABELED')
ERROR_LAYERS = ('knowledge-base', 'visual-perception', 'numerical-verification', 'context-retrieval',
                'reasoning', 'investigation-orchestration', 'risk-management', 'data-acquisition', 'software')
ERROR_STATUS = ('PROPOSED', 'IMPLEMENTED', 'TESTED', 'VALIDATED', 'REJECTED')
# Fields that would let future behavior retroactively rescore a past decision. Rejected in an examination record.
_FORBIDDEN_OUTCOME_KEYS = ('later_market_behavior', 'outcome', 'pnl', 'return', 'future_price', 'subsequent_behavior')


def _digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False,
                                     separators=(',', ':')).encode()).hexdigest()


class RegistryError(ValueError):
    pass


def _load(path):
    p = Path(path)
    if not p.exists():
        return []
    recs = []
    for i, line in enumerate(p.read_text(encoding='utf-8').splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        try:
            recs.append(json.loads(line))
        except json.JSONDecodeError as e:
            raise RegistryError(f'{path}:{i}: invalid JSON: {e}')
    return recs


def verify_chain(path):
    """True when every record's sequence, prev link and hash are consistent."""
    prev = None
    for i, e in enumerate(_load(path), 1):
        if e.get('seq') != i or e.get('prev_sha256') != prev:
            return False
        if _digest({'seq': i, 'record': e.get('record'), 'prev_sha256': prev}) != e.get('sha256'):
            return False
        prev = e.get('sha256')
    return True


def _append(path, schema, record):
    recs = _load(path)
    prev = recs[-1]['sha256'] if recs else None
    seq = len(recs) + 1
    entry = {'schema': schema, 'seq': seq, 'record': record, 'prev_sha256': prev}
    entry['sha256'] = _digest({'seq': seq, 'record': record, 'prev_sha256': prev})
    with open(path, 'a', encoding='utf-8') as f:
        f.write(json.dumps(entry, ensure_ascii=False, allow_nan=False) + '\n')
    return entry


def _validate_exam(record):
    if not isinstance(record, dict):
        raise RegistryError('examination record must be a dict')
    missing = [k for k in REQUIRED_EXAM if k not in record or record[k] in (None, '', [], {})]
    if missing:
        raise RegistryError(f'examination record missing required fields: {missing}')
    for k in record:
        if k not in REQUIRED_EXAM and k not in OPTIONAL_EXAM:
            raise RegistryError(f'examination record has unknown field {k!r}')
    for k in _FORBIDDEN_OUTCOME_KEYS:
        if k in record:
            raise RegistryError(f'examination record must not carry {k!r}; record the outcome separately with record_outcome')
    tf = record['timeframe']
    if not isinstance(tf, list) or not tf or not all(isinstance(x, int) for x in tf):
        raise RegistryError('timeframe must be a non-empty list of ints')
    rules = record['rules_invoked']
    if not isinstance(rules, list) or not all(isinstance(x, str) for x in rules):
        raise RegistryError('rules_invoked must be a list of rule-id strings')
    seq = record['investigation_sequence']
    if not isinstance(seq, list) or not all(isinstance(x, (str, dict)) for x in seq):
        raise RegistryError('investigation_sequence must be a list of actions')
    if 'confidence' in record and record['confidence'] is not None:
        c = record['confidence']
        if not isinstance(c, (int, float)) or not 0 <= c <= 1:
            raise RegistryError('confidence must be a number in [0, 1] or null')
    if record.get('agreement') is not None and record['agreement'] not in AGREEMENTS:
        raise RegistryError(f'agreement must be one of {AGREEMENTS}')


def next_exam_id(path):
    """Next unused EX-<nnnn>, skipping any gaps so ids are never reused."""
    used = {r['record'].get('exam_id') for r in _load(path) if 'record' in r}
    n = 1
    while f'EX-{n:04d}' in used:
        n += 1
    return f'EX-{n:04d}'


def record_examination(path, record, auto_id=True, guard=None):
    """Validate and append one examination record. Never reuses an exam id."""
    record = dict(record)
    if auto_id and not record.get('exam_id'):
        record['exam_id'] = next_exam_id(path)
    _validate_exam(record)
    existing = {r['record'].get('exam_id') for r in _load(path) if 'record' in r}
    if record['exam_id'] in existing:
        raise RegistryError(f'exam_id {record["exam_id"]} already exists; ids are never reused')
    if guard is not None:
        guard.assert_clean([record])  # raises HoldoutLeak on any held-out id/image reference
    return _append(path, EXAM_SCHEMA, record)


def record_outcome(path, exam_id, outcome):
    """Record later market behavior SEPARATELY, keyed by exam id. Never rescored back."""
    if not isinstance(outcome, dict):
        raise RegistryError('outcome must be a dict')
    entry = _append(path, OUTCOME_SCHEMA, {'exam_id': exam_id, 'outcome': outcome})
    return entry


def record_error(path, entry):
    """Validate and append one error entry (ERROR_REGISTRY taxonomy)."""
    if not isinstance(entry, dict):
        raise RegistryError('error entry must be a dict')
    for k in ('id', 'failure', 'layer', 'status'):
        if k not in entry or entry[k] in (None, '',):
            raise RegistryError(f'error entry missing required field {k!r}')
    if entry['layer'] not in ERROR_LAYERS:
        raise RegistryError(f'error layer must be one of {ERROR_LAYERS}')
    if entry['status'] not in ERROR_STATUS:
        raise RegistryError(f'error status must be one of {ERROR_STATUS}')
    return _append(path, ERROR_SCHEMA, entry)


def records(path):
    return [e['record'] for e in _load(path)]


def summary(path):
    """Counters only — no private content."""
    rs = records(path)
    return {
        'total': len(rs),
        'labelled': sum(1 for r in rs if r.get('agreement') in ('MATCH', 'MISMATCH')),
        'unlabelled': sum(1 for r in rs if r.get('agreement') == 'UNLABELED'),
        'validated_success': sum(1 for r in rs if r.get('agreement') == 'MATCH'),
        'decisions': {d: sum(1 for r in rs if r.get('decision') == d) for d in sorted({r.get('decision') for r in rs})},
    }


def render_exam_markdown(path, out):
    """Regenerate the human-readable EXAMINATION_REGISTRY.md table from the JSONL."""
    rs = records(path); s = summary(path)
    lines = ['# EXAMINATION_REGISTRY.md — TradingLab', '',
             '> Regenerated from the machine-readable registry; do not hand-edit the table.',
             '', '## Per-examination fields', '',
             '```yaml', '- exam_id: EX-<nnn>', '  instrument: <symbol>', '  timeframe: [<list>]',
             '  decision_cutoff: <ISO datetime>', '  chart_evidence: <sha256/ref>', '  rules_invoked: [<rule ids>]',
             '  system_observations: <structured>', '  investigation_sequence: [<ordered actions>]',
             '  decision: ABSTAIN | PROPOSAL | ...', '  confidence: <0..1 or null>',
             '  independent_reference: <label + assessor + provenance>', '  agreement: MATCH | MISMATCH | UNLABELED',
             '  errors: [<ERR-ids>]', '  later_market_behavior: <recorded separately>',
             '  corrective_action: <or null>', '  leakage_check: <batch/holdout status>', '```', '',
             '## Summary', '', f'- Examinations recorded: {s["total"]}', f'- Independently labelled: {s["labelled"]}',
             f'- Validated successes: {s["validated_success"]}', f'- Holdout evaluations: 0', '']
    if rs:
        lines += ['## Records', '', '| exam_id | instrument | timeframe | decision | agreement |', '|---|---|---|---|---|']
        for r in rs:
            lines.append(f'| {r["exam_id"]} | {r["instrument"]} | {",".join(map(str, r["timeframe"]))} | {r["decision"]} | {r.get("agreement", "UNLABELED")} |')
    Path(out).write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return lines


def render_error_markdown(path, out):
    """Regenerate the human-readable ERROR_REGISTRY.md table from the JSONL."""
    rs = records(path)
    lines = ['# ERROR_REGISTRY.md — TradingLab', '',
             '> Regenerated from the machine-readable registry; do not hand-edit the table.',
             '', '| id | failure | layer | status |', '|---|---|---|---|']
    for r in rs:
        lines.append(f'| {r["id"]} | {r["failure"]} | {r["layer"]} | {r["status"]} |')
    Path(out).write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return lines

#!/usr/bin/env python3
"""Ingest the local benchmark program into a hash-referenced manifest (no private data).

Reads the owner's benchmark directories (B001/B002/B003) and writes a SANITIZED manifest
to registries/benchmark_manifest.json: case_id -> image sha256, source message id, expert,
adjudication status, and the rule-ids the teacher reply invokes (via terms_v53 matching).
It never copies image bytes or the teacher's reply text into the repository.

Handles both benchmark schemas: B001 uses ``verified_images.json``/``restricted_answers``
with ``case_id``/``expert_replies``; B002/B003 use ``manifest.json``/``restricted`` with
``id``/``replies``.

Usage:  python3 scripts/ingest_benchmark.py [--bench-root ~/Downloads/TradingLab_v03]
"""
import argparse, glob, json, sys
from pathlib import Path

BATCHES = ('benchmark_B001', 'benchmark_B002', 'benchmark_B003')


def load_json(p):
    return json.loads(Path(p).read_text(encoding='utf-8')) if Path(p).exists() else None


def rule_ids_from_reply(text, rule_terms):
    """Match the teacher's reply text against registry terms; return matched rule ids."""
    if not text:
        return []
    found = []
    for rid, terms in rule_terms.items():
        if any(t and t in text for t in terms):
            found.append(rid)
    return sorted(set(found))


def _first_answers(root):
    for cand in (root / 'restricted_answers' / 'answers.json',
                 root / 'restricted' / 'answers.json',
                 root / 'restricted' / 'answers.jsonl'):
        if cand.exists():
            return load_json(cand)
    hits = glob.glob(str(root / 'restricted*' / '*.json'))
    return load_json(hits[0]) if hits else None


def _image_manifest(root):
    for name in ('verified_images.json', 'manifest.json'):
        m = load_json(root / 'exam' / name)
        if m is not None:
            return m
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bench-root', default=str(Path.home() / 'Downloads' / 'TradingLab_v03'))
    ap.add_argument('--out', default='registries/benchmark_manifest.json')
    args = ap.parse_args()

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'runtime'))
    try:
        import terms_v53 as T
        rule_terms = {rid: [t for t, *_ in forms] for rid, forms in T.SPOKEN.items()}
        for r in T.ev.REGISTRY:
            rule_terms.setdefault(r['id'], []).append(r['term'])
    except Exception as e:
        print(f'[warn] could not load terms_v53 ({e}); rules_cited will be empty', file=sys.stderr)
        rule_terms = {}

    manifest = {'schema': 'tradinglab-benchmark-manifest-v1', 'batches': {}}
    total = 0
    for batch in BATCHES:
        root = Path(args.bench_root) / batch
        if not root.exists():
            continue
        imgs = _image_manifest(root) or []
        answers = _first_answers(root) or []
        by_case = {}
        for x in answers:
            by_case[x.get('case_id') or x.get('id')] = x
        cases = []
        for v in imgs:
            cid = v.get('case_id') or v.get('id')
            a = by_case.get(cid, {})
            src = a.get('source', {}) if isinstance(a.get('source'), dict) else {}
            replies = a.get('expert_replies') or a.get('replies') or []
            reply_text = ' '.join(r.get('text', '') for r in replies) if isinstance(replies, list) else ''
            cases.append({
                'case_id': cid,
                'image_sha256': v.get('sha256'),
                'source_message_id': a.get('source_message_id') or src.get('message_id'),
                'expert': a.get('expert') or src.get('expert'),
                'status': a.get('status', 'pending_adjudication'),
                'rules_cited': rule_ids_from_reply(reply_text, rule_terms),
            })
        manifest['batches'][batch] = {'count': len(cases), 'cases': cases}
        total += len(cases)

    manifest['total_cases'] = total
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'wrote {args.out}: {total} cases across {len(manifest["batches"])} batches (images/replies NOT copied)')


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Score the existing benchmark adjudication (blind review vs context review).

Reads the owner's v04_adjudication.json (NOT committed) and computes the
blind-vs-context disagreement rate per field. This is a PRELIMINARY semantic-accuracy
signal (vision model reading vs human/expert review), not the final scored benchmark:
every record's ``decision`` is still "pending".

Usage:  python3 scripts/score_adjudication.py [--adjudication ~/Downloads/TradingLab_v03/v04_adjudication.json]
"""
import argparse, json
from collections import Counter
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--adjudication', default=str(Path.home() / 'Downloads' / 'TradingLab_v03' / 'v04_adjudication.json'))
    args = ap.parse_args()
    d = json.loads(Path(args.adjudication).read_text(encoding='utf-8'))
    n = len(d)
    flags = Counter()
    fields = Counter()
    for r in d:
        for f in r.get('flags', []):
            flags[f] += 1
            if ':' in f:
                fields[f.split(':', 1)[1]] += 1
    any_flag = sum(1 for r in d if r.get('flags'))
    result = {
        'source': str(args.adjudication),
        'records': n,
        'decisions': dict(Counter(r.get('decision') for r in d)),
        'cases_with_any_disagreement': any_flag,
        'cases_with_no_disagreement': n - any_flag,
        'disagreement_rate_by_field': {
            field: {'count': c, 'rate': round(c / n, 4)} for field, c in fields.most_common()
        },
        'note': 'blind vision review vs human context review; decisions pending — preliminary, not the scored benchmark',
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()

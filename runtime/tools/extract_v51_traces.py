"""Extract the six V5.1 model traces into a small committed fixture.

Only the model's own replies, the candidate descriptor, the cutoff, recorded
status/error and per-call usage are kept. Market bars and pivot lists from the
original proposals.json files are NOT copied (they are Alpaca IEX data; see
DATA_MANIFEST.md). Source files are identified by SHA-256.

Usage: python3 -I tools/extract_v51_traces.py --evidence-dir DIR [--out fixtures/v51_traces.json]
DIR must contain proposals.json (AAPL), proposals(1).json (MSFT), proposals(2).json (NVDA), summary(2).json.
"""
import argparse, hashlib, json
from pathlib import Path

# Mapping inferred from the handover's per-symbol contact/obstruction counts (31/391, 28/393 AAPL; 9/37, 6/37 MSFT; 8/386, 9/383 NVDA)
FILES = [('AAPL', 'proposals.json'), ('MSFT', 'proposals(1).json'), ('NVDA', 'proposals(2).json')]
EXPECTED_COUNTS = {'AAPL': [(31, 391), (28, 393)], 'MSFT': [(9, 37), (6, 37)], 'NVDA': [(8, 386), (9, 383)]}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def extract(d):
    summary = json.loads((d / 'summary(2).json').read_text()); usage = list(summary['usage']); out = []
    for sym, name in FILES:
        path = d / name; recs = json.loads(path.read_text())
        for i, r in enumerate(recs):
            g = r['evidence']['initial']['gates']
            counts = (len(g['zone']['contacts']), len(g['obstruction']['references']))
            if counts != EXPECTED_COUNTS[sym][i]:
                raise ValueError(f'{name}[{i}] counts {counts} do not match handover {EXPECTED_COUNTS[sym][i]}; symbol mapping unsafe')
            n = len(r['trace']); case_usage = usage[:n]; del usage[:n]
            out.append({'symbol': sym, 'case_index': i, 'source_file': name, 'source_sha256': sha(path), 'candidate': r['candidate'],
                        'cutoff': r['cutoff'], 'v5_side': r['evidence']['initial']['side'], 'recorded_status': r['status'],
                        'recorded_error': r.get('error'), 'inspected_evidence_keys': sorted(r['evidence']),
                        'zone_contacts': counts[0], 'obstruction_references': counts[1], 'responses': r['trace'], 'usage': case_usage})
    if usage:
        raise ValueError('usage entries left over; call ordering assumption broken')
    return {'schema': 'tradinglab-v51-trace-fixture', 'summary_sha256': sha(d / 'summary(2).json'), 'calls': summary['calls'], 'cases': out}


def main():
    p = argparse.ArgumentParser(); p.add_argument('--evidence-dir', type=Path, required=True)
    p.add_argument('--out', type=Path, default=Path(__file__).resolve().parents[1] / 'fixtures' / 'v51_traces.json'); a = p.parse_args()
    fx = extract(a.evidence_dir); a.out.write_text(json.dumps(fx, ensure_ascii=False, indent=1)); print(f'wrote {len(fx["cases"])} cases to {a.out}')


if __name__ == '__main__':
    main()

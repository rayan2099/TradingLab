"""Write a deterministic SYNTHETIC stand-in for exam_data/v3_sample.json.

The real exam_data files are provider-reported market data transcribed from a
connector and are not committed to this public repository (see
runtime/DATA_MANIFEST.md). The baseline tests only need a structurally valid,
gap-free single regular session with some engulfing candles, so CI generates
this fixture instead. It is NOT market data and must never be used as evidence
of methodology or performance.

Usage: python3 tools/make_synthetic_fixture.py [--out exam_data/v3_sample.json] [--force]
"""
import argparse, json
from pathlib import Path

START = 1795444200000  # 2026-11-23 09:30 America/New_York, same calendar slot as the private fixture
STEP = 300000
BARS = 78


def rng(seed):
    x = seed
    while True:
        x = (1103515245 * x + 12345) % (2 ** 31)
        yield x / 2 ** 31


def build(seed=20261202):
    r = rng(seed); rows = []; price = 100.0
    for i in range(BARS):
        o = round(price, 2)
        drift = (next(r) - 0.5) * 0.008
        # Every 9th bar is a deliberate opposite-colour engulf of the previous bar.
        if i and i % 9 == 0:
            prev = rows[-1]
            lo, hi = min(prev['o'], prev['c']), max(prev['o'], prev['c'])
            if prev['c'] < prev['o']:  # bearish prev -> bullish engulf
                o = round(lo - 0.05, 2); c = round(hi + 0.08, 2)
            else:                      # bullish prev -> bearish engulf
                o = round(hi + 0.05, 2); c = round(lo - 0.08, 2)
        else:
            c = round(o * (1 + drift), 2)
            if c == o:
                c = round(o + 0.01, 2)
        h = round(max(o, c) + 0.02 + next(r) * 0.15, 2)
        l = round(min(o, c) - 0.02 - next(r) * 0.15, 2)
        v = float(int(50000 + next(r) * 150000))
        rows.append({'o': o, 'h': h, 'l': l, 'c': c, 'v': v, 't': START + i * STEP})
        price = c
    return {'symbol': 'SYN:FIXTURE', 'source': 'SYNTHETIC deterministic fixture (not market data)',
            'sessions': [{'start': START, 'end': START + BARS * STEP}], 'rows': rows}


def main():
    p = argparse.ArgumentParser(); p.add_argument('--out', type=Path, default=Path(__file__).resolve().parents[1] / 'exam_data' / 'v3_sample.json')
    p.add_argument('--force', action='store_true'); a = p.parse_args()
    if a.out.exists() and not a.force:
        raise SystemExit(f'{a.out} exists; refusing to overwrite a possibly real fixture (use --force)')
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(build(), indent=1))
    print(f'wrote synthetic fixture {a.out} ({BARS} bars)')


if __name__ == '__main__':
    main()

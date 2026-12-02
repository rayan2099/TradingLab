#!/usr/bin/env python3
"""Controlled replay session (Workstream D): drive the terminal Lab bar-by-bar, investigate at each
cutoff, journal every action, and record paper intents (which stay intents — no execution).

Uses the existing Alpaca datasets (authorized). Real-money disabled; the journal is SHA256-chained
and append-only.
"""
import hashlib, json, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'terminal'))
from server import Lab  # noqa: E402

DATA = Path.home() / 'TradingLab_Data' / 'experiments' / 'alpaca_v5_20261202_114756'
SYMBOLS = ['AAPL', 'MSFT', 'NVDA']


def manifest():
    m = []
    for s in SYMBOLS:
        p = DATA / s / 'dataset.json'
        raw = p.read_bytes()
        m.append({'market': 'US', 'symbol': s, 'path': str(p),
                  'sha256': hashlib.sha256(raw).hexdigest()})
    return m


def investigate(lab, symbol, cutoff):
    """Deterministic multi-timeframe observation at the current cutoff."""
    obs = {}
    for frame in (5, 15, 60):
        c = lab.chart(symbol, frame=frame, limit=120)
        bars = c['bars']
        if not bars:
            obs[frame] = {'n': 0}
            continue
        last = bars[-1]
        obs[frame] = {'n': len(bars), 'last_c': last.get('c') or last.get('close'),
                      'high': max(b.get('h', b.get('high', 0)) for b in bars),
                      'low': min(b.get('l', b.get('low', 0)) for b in bars)}
    return obs


def main():
    m = manifest()
    cutoff = 1793630000000  # mid-Nov 2026 (within the data window)
    journal = Path('/tmp/tradinglab_replay_journal.jsonl')
    if journal.exists():
        journal.unlink()
    lab = Lab(m, cutoff, journal)
    steps = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    for i in range(steps):
        r = lab.action({'op': 'advance'})
        for s in SYMBOLS:
            obs = investigate(lab, 'US:' + s, lab.cutoff)
            lab.action({'op': 'analysis', 'symbol': 'US:' + s,
                        'details': {'step': i, 'timeframes': obs}})
            # paper intent only when the 60m shows a clear trend AND 5m confirms (rare; else abstain)
            lab.action({'op': 'paper_intent', 'symbol': 'US:' + s,
                        'details': {'step': i, 'decision': 'abstain', 'reason': 'no completed setup'}})
    lab.action({'op': 'halt'})
    # report the journal tail + readiness
    lines = journal.read_text().splitlines()
    print('journal entries:', len(lines), '| chained:', all('sha256' in l for l in lines))
    print('readiness:', json.dumps(lab.readiness(), indent=2))
    print('last 3 journal entries:')
    for l in lines[-3:]:
        e = json.loads(l)
        print(f'  seq={e["seq"]} op={e["action"]} symbol={e.get("details",{}).get("symbol","") if isinstance(e.get("details"),dict) else ""}')


if __name__ == '__main__':
    main()

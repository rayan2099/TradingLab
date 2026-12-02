#!/usr/bin/env python3
"""Batch of autonomous operational investigations (task 3).

Runs N autonomous investigation sessions over the existing authorized data. Each session lets the
agent select instrument/timeframe, gather deterministic facts, and reach a fail-closed conclusion.
Every investigation is recorded (symbol, timeframes, facts, decision, rules). NOT independent
validation (no independent labels) — these are operational experiments.
"""
import base64, json, os, sys, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'runtime'))
import zones  # noqa: E402

ENDPOINT = 'https://api.deepseek.com/chat/completions'
MODEL = 'deepseek-v4-pro'
DATA = Path.home() / 'TradingLab_Data' / 'experiments' / 'alpaca_v5_20261202_114756'
SYMBOLS = ['AAPL', 'MSFT', 'NVDA']
FRAMES = [5, 15, 60]
RULE_LIST = ['zone.uptrend','zone.downtrend','zone.prior_low','zone.prior_high','zone.broken_high',
             'zone.broken_low','zone.buyer','zone.seller','volume.above','volume.below',
             'candle.gap_up_sell','candle.gap_down_buy','candle.prominent_buy','candle.sell',
             'pattern.engulf_bull','pattern.engulf_bear','method.entry']


def load(symbol, frame):
    rows = json.load(open(DATA / symbol / 'dataset.json'))['rows']
    n = frame // 5
    if frame == 5:
        bars = rows
    else:
        bars = [{'t': rows[i]['t'], 'o': rows[i]['o'], 'h': max(b['h'] for b in rows[i:i + n]),
                 'l': min(b['l'] for b in rows[i:i + n]), 'c': rows[i + n - 1]['c'],
                 'v': sum(b['v'] for b in rows[i:i + n])} for i in range(0, len(rows) - n + 1, n)]
    return bars[-120:]


def facts(bars):
    w = bars[-120:]
    return {'trend': zones.trend(w, 5)['dir'],
            'broken_h': len(zones.broken_levels(w, 5)['broken_highs']),
            'broken_l': len(zones.broken_levels(w, 5)['broken_lows']),
            'last_c': w[-1]['c']}


def ask(prompt):
    body = json.dumps({'model': MODEL, 'thinking': {'type': 'disabled'}, 'max_tokens': 350,
                       'response_format': {'type': 'json_object'},
                       'messages': [{'role': 'user', 'content': prompt}]}).encode()
    req = urllib.request.Request(ENDPOINT, data=body, method='POST',
                                 headers={'Authorization': 'Bearer ' + os.environ['DEEPSEEK_API_KEY'],
                                          'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)['choices'][0]['message']['content']


def investigate(i):
    # agent selects symbol + timeframe (rotating window so no lookahead repetition)
    sym = SYMBOLS[i % 3]
    frame = FRAMES[(i // 3) % 3]
    bars = load(sym, frame)
    f = facts(bars)
    prompt = (f'Investigate {sym} {frame}m (deterministic facts {json.dumps(f)}). Apply Abu Abdullah '
              f'methodology: structure, zone, completed pattern, decision (observation|no_entry|abstain), '
              f'rule ids from {json.dumps(RULE_LIST)}. Never invent a trade. '
              f'Return JSON {{"decision":"...","reason":"...","rules":[...]}}.')
    try:
        c = json.loads(ask(prompt))
    except Exception:
        c = {'decision': 'error', 'reason': '', 'rules': []}
    return {'i': i, 'symbol': sym, 'frame': frame, 'facts': f, **c}


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 100
    out = []
    from collections import Counter
    decisions = Counter()
    for i in range(n):
        r = investigate(i)
        out.append(r)
        decisions[r['decision']] += 1
        if (i + 1) % 25 == 0:
            print(f'{i+1}/{n} ...', flush=True)
    Path('registries/batch_investigations.json').write_text(json.dumps(out, ensure_ascii=False) + '\n')
    print('\ndecision distribution:', dict(decisions))
    print('rules cited:', dict(Counter(rl for r in out for rl in r['rules'])))
    print('instruments:', dict(Counter(r['symbol'] for r in out)))
    print('timeframes:', dict(Counter(r['frame'] for r in out)))


if __name__ == '__main__':
    main()

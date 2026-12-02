#!/usr/bin/env python3
"""Autonomous market navigation (Workstream C, true autonomy).

The agent DRIVES the loop: at each step it selects which instrument and timeframe to investigate
next (or concludes), the system computes deterministic facts for that selection, and the agent
interprets and decides the next step. No fixed sequence. Real-money disabled; evidence is recorded.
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


def load(symbol, frame):
    rows = json.load(open(DATA / symbol / 'dataset.json'))['rows']
    if frame == 5:
        return rows
    n = frame // 5
    return [{'t': rows[i]['t'], 'o': rows[i]['o'], 'h': max(b['h'] for b in rows[i:i + n]),
             'l': min(b['l'] for b in rows[i:i + n]), 'c': rows[i + n - 1]['c'],
             'v': sum(b['v'] for b in rows[i:i + n])} for i in range(0, len(rows) - n + 1, n)]


def facts(bars):
    w = bars[-120:]
    return {'trend': zones.trend(w, 5)['dir'],
            'broken_highs': len(zones.broken_levels(w, 5)['broken_highs']),
            'broken_lows': len(zones.broken_levels(w, 5)['broken_lows']),
            'last_c': w[-1]['c']}


def step(state, budget=400):
    prompt = (f'You are an autonomous market investigator with universe {json.dumps(SYMBOLS)} and '
              f'timeframes {json.dumps(FRAMES)}. Observations so far: {json.dumps(state["obs"], ensure_ascii=False)}. '
              f'Decide the NEXT action: either "investigate" (choose a symbol+timeframe you have not yet seen, '
              f'with a one-line hypothesis) or "conclude" (when you have enough evidence). '
              f'Return JSON {{"action":"investigate|conclude","symbol":"...","frame":n,"hypothesis":"...",'
              f'"conclusion":"..."}}. Prefer higher timeframes first for structure, then 5m for patterns.')
    body = json.dumps({'model': MODEL, 'thinking': {'type': 'disabled'}, 'max_tokens': budget,
                       'response_format': {'type': 'json_object'},
                       'messages': [{'role': 'user', 'content': prompt}]}).encode()
    req = urllib.request.Request(ENDPOINT, data=body, method='POST',
                                 headers={'Authorization': 'Bearer ' + os.environ['DEEPSEEK_API_KEY'],
                                          'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)['choices'][0]['message']['content']


def main():
    max_steps = int(sys.argv[1]) if len(sys.argv) > 1 else 6
    state = {'obs': {}, 'trace': []}
    for k in range(max_steps):
        d = json.loads(step(state))
        state['trace'].append(d)
        if d.get('action') == 'conclude':
            print(f'step {k}: CONCLUDE — {d.get("conclusion", "")[:80]}')
            break
        sym, frame = d.get('symbol'), d.get('frame')
        if sym not in SYMBOLS or frame not in FRAMES:
            print(f'step {k}: invalid selection {sym}/{frame}; concluding'); break
        key = f'{sym}:{frame}m'
        if key in state['obs']:
            continue  # already seen; let it pick again
        state['obs'][key] = facts(load(sym, frame))
        print(f'step {k}: investigate {key} — {d.get("hypothesis", "")[:60]} -> trend={state["obs"][key]["trend"]}')
    print('\n--- evidence gathered ---')
    for key, f in state['obs'].items():
        print(f'  {key}: trend={f["trend"]} broken_h={f["broken_highs"]} broken_l={f["broken_lows"]} last={f["last_c"]}')
    Path('registries/autonomous_navigation.json').write_text(json.dumps(state, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    main()

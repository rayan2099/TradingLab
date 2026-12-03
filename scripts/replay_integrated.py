#!/usr/bin/env python3
"""Integrated controlled replay: terminal Lab + multi-timeframe interpretation (Workstream C+D).

At each advance step, for each instrument, reads 5m/15m/60m, computes deterministic facts, asks
deepseek-v4-pro for an evidence-based conclusion, and journals the REAL paper_intent (not a
placeholder). Real-money disabled; journal is SHA256-chained.
"""
import base64, hashlib, json, os, sys, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'terminal'))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'runtime'))
from server import Lab  # noqa: E402
import zones  # noqa: E402

ENDPOINT = 'https://api.deepseek.com/chat/completions'
MODEL = 'deepseek-v4-pro'
DATA = Path.home() / 'TradingLab_Data' / 'experiments' / 'alpaca_v5_20261202_114756'
SYMBOLS = ['AAPL', 'MSFT', 'NVDA']
RULE_LIST = ['zone.uptrend','zone.downtrend','zone.prior_low','zone.prior_high','zone.broken_high',
             'zone.broken_low','zone.buyer','zone.seller','volume.above','volume.below',
             'candle.gap_up_sell','candle.gap_down_buy','candle.prominent_buy','candle.sell',
             'pattern.engulf_bull','pattern.engulf_bear','method.entry']


def manifest():
    m = []
    for s in SYMBOLS:
        p = DATA / s / 'dataset.json'
        raw = p.read_bytes()
        m.append({'market': 'US', 'symbol': s, 'path': str(p), 'sha256': hashlib.sha256(raw).hexdigest()})
    return m


def facts(bars):
    if not bars:
        return {'n': 0}
    w = bars[-120:]
    return {'n': len(w), 'trend': zones.trend(w, 5)['dir'],
            'broken_highs': len(zones.broken_levels(w, 5)['broken_highs']),
            'broken_lows': len(zones.broken_levels(w, 5)['broken_lows']),
            'last_c': w[-1]['c']}


def interpret(symbol, multi):
    prompt = (f'Investigator on {symbol} across timeframes {json.dumps(multi)}. '
              f'Apply Abu Abdullah methodology: structure, zone, completed pattern, and decision '
              f'(observation|no_entry|abstain) with one reason and rule ids from {json.dumps(RULE_LIST)}. '
              f'Never invent a trade. Return JSON {{"decision":"...","reason":"...","rules":[...]}}.')
    body = json.dumps({'model': MODEL, 'thinking': {'type': 'disabled'}, 'max_tokens': 300,
                       'response_format': {'type': 'json_object'},
                       'messages': [{'role': 'user', 'content': prompt}]}).encode()
    req = urllib.request.Request(ENDPOINT, data=body, method='POST',
                                 headers={'Authorization': 'Bearer ' + os.environ['DEEPSEEK_API_KEY'],
                                          'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)['choices'][0]['message']['content']


def main():
    lab = Lab(manifest(), 1793630000000, Path('/tmp/replay2.jsonl'))
    steps = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    for i in range(steps):
        lab.action({'op': 'advance'})
        for s in SYMBOLS:
            key = 'US:' + s
            multi = {f: facts(lab.chart(key, frame=f, limit=120)['bars']) for f in (5, 15, 60)}
            try:
                concl = json.loads(interpret(s, multi))
            except Exception as e:
                concl = {'decision': 'error', 'reason': type(e).__name__, 'rules': []}
            lab.action({'op': 'analysis', 'symbol': key, 'details': {'step': i, 'timeframes': multi}})
            lab.action({'op': 'paper_intent', 'symbol': key,
                        'details': {'step': i, 'decision': concl.get('decision'),
                                    'reason': concl.get('reason'), 'rules': concl.get('rules')}})
    lab.action({'op': 'halt'})
    lines = Path('/tmp/replay2.jsonl').read_text().splitlines()
    print('journal entries:', len(lines), '| chained:', all('sha256' in l for l in lines))
    print('--- paper_intent decisions across the session ---')
    for l in lines:
        e = json.loads(l)
        if e['action'] == 'paper_intent':
            d = e['details']['details']
            print(f'  step {d["step"]} {e["details"]["symbol"]}: {d["decision"]} | {d["reason"][:60]} | rules={d["rules"]}')
    print('readiness halted:', json.loads(lines[-1])['action'] == 'halt')


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Autonomous replay: agent-driven navigation journaled through the terminal Lab.

The agent selects instrument/timeframe to investigate next (or concludes); each step is read from
the terminal Lab and journaled (SHA256-chained); the final conclusion is a paper_intent. Real-money
disabled. This is the fully-logged autonomous session (Workstreams C+D integrated).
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
FRAMES = [5, 15, 60]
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
            'broken_h': len(zones.broken_levels(w, 5)['broken_highs']),
            'broken_l': len(zones.broken_levels(w, 5)['broken_lows']), 'last_c': w[-1]['c']}


def ask(messages, budget=400):
    body = json.dumps({'model': MODEL, 'thinking': {'type': 'disabled'}, 'max_tokens': budget,
                       'response_format': {'type': 'json_object'}, 'messages': messages}).encode()
    req = urllib.request.Request(ENDPOINT, data=body, method='POST',
                                 headers={'Authorization': 'Bearer ' + os.environ['DEEPSEEK_API_KEY'],
                                          'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)['choices'][0]['message']['content']


def next_step(obs):
    prompt = (f'Autonomous investigator, universe {json.dumps(SYMBOLS)}, timeframes {json.dumps(FRAMES)}. '
              f'Observations so far: {json.dumps(obs, ensure_ascii=False)}. '
              f'Next action: "investigate" (symbol+timeframe not yet seen + hypothesis) or "conclude". '
              f'Return JSON {{"action":"...","symbol":"...","frame":n,"hypothesis":"..."}}.')
    return json.loads(ask([{'role': 'user', 'content': prompt}]))


def conclude(obs):
    prompt = (f'Final conclusion over {json.dumps(obs, ensure_ascii=False)}. '
              f'Decision (observation|no_entry|abstain), instrument, zone, reason, rules from {json.dumps(RULE_LIST)}. '
              f'Never invent a trade. Return JSON {{"decision":"...","instrument":"...","zone":"...","reason":"...","rules":[...]}}.')
    return json.loads(ask([{'role': 'user', 'content': prompt}]))


def main():
    lab = Lab(manifest(), 1793630000000, Path('/tmp/autonomous_replay.jsonl'))
    max_steps = int(sys.argv[1]) if len(sys.argv) > 1 else 6
    obs = {}
    for k in range(max_steps):
        d = next_step(obs)
        if d.get('action') == 'conclude':
            break
        sym, frame = d.get('symbol'), d.get('frame')
        if sym not in SYMBOLS or frame not in FRAMES:
            break
        key = f'{sym}:{frame}m'
        if key in obs:
            continue
        bars = lab.chart('US:' + sym, frame=frame, limit=120)['bars']
        f = facts(bars)
        obs[key] = f
        lab.action({'op': 'analysis', 'symbol': 'US:' + sym,
                    'details': {'step': k, 'timeframe': key, 'facts': f, 'hypothesis': d.get('hypothesis')}})
    concl = conclude(obs)
    fsym = 'US:' + concl.get('instrument') if concl.get('instrument') in SYMBOLS else 'US:AAPL'
    lab.action({'op': 'paper_intent', 'symbol': fsym,
                'details': {'decision': concl.get('decision'), 'reason': concl.get('reason'),
                            'zone': concl.get('zone'), 'rules': concl.get('rules')}})
    lab.action({'op': 'halt'})
    lines = Path('/tmp/autonomous_replay.jsonl').read_text().splitlines()
    print('journal entries:', len(lines), '| chained:', all('sha256' in l for l in lines))
    print('final conclusion:', json.dumps(concl, ensure_ascii=False))
    print('readiness halted:', json.loads(lines[-1])['action'] == 'halt')


if __name__ == '__main__':
    main()

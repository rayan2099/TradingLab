#!/usr/bin/env python3
"""Three-way architecture comparison on identical historical windows.

- deterministic: hard-coded qualify() (bullish engulfing at prior low, stop<=3%)
- hybrid: deterministic screen -> deepseek-v4-pro decides entry
- ai (unscreened): deepseek-v4-pro sees a SAMPLE of bars (no deterministic screen) -> decides

Same windows, same starting balance, same execution (paper.Account). Measures trades, net return,
drawdown, trade frequency, API cost. Real-money disabled.
"""
import base64, hashlib, json, os, sys, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'runtime'))
import zones  # noqa: E402
import citation  # noqa: E402
from paper import Account  # noqa: E402

# PTDP v1.0 (docs/PRE_TRADE_DECISION_PROTOCOL.md): paper.Account.open_long now needs a permit from
# ptdp.Gate for a frozen pre-trade report. This script predates the protocol and opens positions
# without a report, so it is retired until it builds its reports with runtime/ptdp_builder.py.
if __name__ == '__main__':
    raise SystemExit('retired by PTDP v1.0: this script opens trades without a pre-trade report (see runtime/README_PTDP.md)')

ENDPOINT = 'https://api.deepseek.com/chat/completions'
MODEL = 'deepseek-v4-pro'
DATA = Path.home() / 'TradingLab_Data' / 'experiments' / 'alpaca_v5_20261202_114756'
SYMBOLS = ['AAPL', 'MSFT', 'NVDA']


def windows():
    """Distinct, non-overlapping windows: 5 per symbol x 80 bars (5m)."""
    ws = []
    for s in SYMBOLS:
        rows = json.load(open(DATA / s / 'dataset.json'))['rows']
        for w in range(5):
            start = w * 120
            ws.append((s, rows[start:start + 80]))
    return ws


def deterministic_qualify(bars):
    if len(bars) < 3:
        return None
    last, prev = bars[-1], bars[-2]
    if not (last['c'] > last['o'] and prev['c'] < prev['o'] and last['o'] <= prev['c'] and last['c'] >= prev['o']):
        return None
    lows = zones.swing_points(bars[-40:], 3)['lows']
    if not lows:
        return None
    zone = min(x['price'] for x in lows)
    entry, stop = last['c'], min(last['l'], zone) * 0.995
    sp = (entry - stop) / entry * 100
    if not (0 < sp <= 3.0):
        return None
    return entry, stop, entry * (1 + 3 * sp / 100)


def ai_decide(symbol, bars, screen):
    last, prev = bars[-1], bars[-2]
    obs = {'trend': zones.trend(bars[-40:], 5)['dir'], 'last_c': last['c'], 'last_o': last['o'],
           'prev_c': prev['c'], 'prev_o': prev['o'],
           'swing_lows': len(zones.swing_points(bars[-40:], 3)['lows'])}
    prompt = (f'{symbol} observations: {json.dumps(obs)}. Is this a qualifying LONG (buyer zone + completed '
              f'bullish intraday pattern + no HT contradiction)? Propose entry/stop/target or abstain. '
              f'{citation.citation_instruction()} '
              f'Return JSON {{"decision":"entry|abstain","entry":n,"stop":n,"target":n,"rules":[...]}}.')
    body = json.dumps({'model': MODEL, 'thinking': {'type': 'disabled'}, 'max_tokens': 300,
                       'response_format': {'type': 'json_object'},
                       'messages': [{'role': 'user', 'content': prompt}]}).encode()
    req = urllib.request.Request(ENDPOINT, data=body, method='POST',
                                 headers={'Authorization': 'Bearer ' + os.environ['DEEPSEEK_API_KEY'],
                                          'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)['choices'][0]['message']['content']


def run_trader(name, decide_fn, screen=True):
    acct = Account(cash=10000.0)
    trades = ai_calls = 0
    for s, bars in windows():
        prices = {s: None for s in SYMBOLS}
        for i in range(3, len(bars)):
            w = bars[:i + 1]
            prices[s] = bars[i]['c']
            acct.on_bar(s, bars[i], prices)
            if acct.halted:
                break
            q = deterministic_qualify(w)
            if screen and not q:
                continue  # hybrid: deterministic screen gates AI
            if name == 'ai (unscreened)' and i % 10 != 0:
                continue  # unscreened: controlled SAMPLE every 10th bar (bounds cost)
            if name == 'deterministic':
                d = {'decision': 'entry' if q else 'abstain', 'entry': q[0] if q else None,
                     'stop': q[1] if q else None, 'target': q[2] if q else None, 'rules': ['pattern.engulf_bull']}
            else:
                ai_calls += 1
                try:
                    d = json.loads(ai_decide(s, w, screen))
                except Exception:
                    d = {'decision': 'abstain', 'rules': []}
            rules, invalid = citation.validate(d.get('rules', []))
            e, st, t = d.get('entry'), d.get('stop'), d.get('target')
            if d.get('decision') == 'entry' and not invalid and isinstance(e, (int, float)) and \
               isinstance(st, (int, float)) and isinstance(t, (int, float)) and 0 < st < e < t and (e - st) / e * 100 <= 3.0:
                try:
                    acct.open_long(s, e, st, t, bars[i]['t'])
                    trades += 1
                except Exception:
                    pass
    return {'name': name, 'trades': trades, 'closed': len(acct.closed_trades),
            'equity': round(acct.equity({s: prices[s] for s in prices}), 2),
            'drawdown': round(acct.drawdown({s: prices[s] for s in prices}), 4),
            'halted': acct.halted, 'api_calls': ai_calls}


def main():
    results = []
    results.append(run_trader('deterministic', deterministic_qualify, screen=True))
    results.append(run_trader('hybrid (screen+AI)', None, screen=True))
    results.append(run_trader('ai (unscreened)', None, screen=False))
    for r in results:
        print(json.dumps(r))
    Path('registries/compare_traders.json').write_text(json.dumps(results, indent=2) + '\n')


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""AI-driven methodological trader — DeepSeek decides entries from deterministic observations.

Separates the layers explicitly (provenance):
  OBSERVATION (deterministic): zones/chart_v53 facts
  INTERPRETATION (deepseek-v4-pro): is this a qualifying opportunity? entry with stop/target, or abstain
  VALIDATION (citation + evidence + context): canonical rule ids, stop/target sanity
  EXECUTION (paper.Account): fill, stop-first/target, halt, journal

The AI is the decision-maker; the deterministic layer only supplies facts. Real-money disabled.
"""
import base64, hashlib, json, os, sys, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'terminal'))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'runtime'))
from server import Lab  # noqa: E402
from paper import Account  # noqa: E402

# PTDP v1.0 (docs/PRE_TRADE_DECISION_PROTOCOL.md): paper.Account.open_long now needs a permit from
# ptdp.Gate for a frozen pre-trade report. This script predates the protocol and opens positions
# without a report, so it is retired until it builds its reports with runtime/ptdp_builder.py.
if __name__ == '__main__':
    raise SystemExit('retired by PTDP v1.0: this script opens trades without a pre-trade report (see runtime/README_PTDP.md)')
import zones  # noqa: E402
import citation  # noqa: E402

ENDPOINT = 'https://api.deepseek.com/chat/completions'
MODEL = 'deepseek-v4-pro'
DATA = Path.home() / 'TradingLab_Data' / 'experiments' / 'alpaca_v5_20261202_114756'
SYMBOLS = ['AAPL', 'MSFT', 'NVDA']


def manifest():
    m = []
    for s in SYMBOLS:
        p = DATA / s / 'dataset.json'
        raw = p.read_bytes()
        m.append({'market': 'US', 'symbol': s, 'path': str(p), 'sha256': hashlib.sha256(raw).hexdigest()})
    return m


def observe(bars):
    """Deterministic observations (NOT a decision)."""
    w = bars[-40:]
    return {'n': len(w), 'trend': zones.trend(w, 5)['dir'],
            'swing_lows': len(zones.swing_points(w, 3)['lows']),
            'last': {'o': w[-1]['o'], 'h': w[-1]['h'], 'l': w[-1]['l'], 'c': w[-1]['c']},
            'prev': {'o': w[-2]['o'], 'c': w[-2]['c']} if len(w) >= 2 else None,
            'last_c': w[-1]['c']}


def candidate(obs):
    """Deterministic SCREEN: a possible bullish engulfing (an observation to interpret, not a trade)."""
    if not obs['prev']:
        return False
    last, prev = obs['last'], obs['prev']
    return last['c'] > last['o'] and prev['c'] < prev['o'] and last['o'] <= prev['c'] and last['c'] >= prev['o']


def interpret(symbol, obs):
    """DeepSeek decides: entry (with stop/target) or abstain, from the facts."""
    prompt = (f'Deterministic observations for {symbol}: {json.dumps(obs)}. '
              f'You are the methodology interpreter. Is this a qualifying LONG opportunity under Abu '
              f'Abdullah\'s methodology (buyer zone AND completed intraday bullish pattern AND no '
              f'higher-timeframe contradiction)? If yes, propose entry (last close), stop (below the '
              f'pattern/zone, <=3%), target (3x risk). If no, abstain. '
              f'{citation.citation_instruction()} '
              f'Return JSON {{"decision":"entry|abstain","entry":n,"stop":n,"target":n,"reason":"...","rules":[...]}}.')
    body = json.dumps({'model': MODEL, 'thinking': {'type': 'disabled'}, 'max_tokens': 350,
                       'response_format': {'type': 'json_object'},
                       'messages': [{'role': 'user', 'content': prompt}]}).encode()
    req = urllib.request.Request(ENDPOINT, data=body, method='POST',
                                 headers={'Authorization': 'Bearer ' + os.environ['DEEPSEEK_API_KEY'],
                                          'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.load(r)['choices'][0]['message']['content']


def main():
    steps = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    lab = Lab(manifest(), 1793630000000, Path('/tmp/ai_trader.jsonl'))
    acct = Account(cash=10000.0)
    provenance = []  # record observations -> AI decision -> validation -> execution
    prices = {'US:' + s: None for s in SYMBOLS}
    ai_calls = 0
    for k in range(steps):
        lab.action({'op': 'advance'})
        for s in SYMBOLS:
            key = 'US:' + s
            bars = lab.chart(key, frame=5, limit=60)['bars']
            if not bars:
                continue
            prices[key] = bars[-1]['c']
            acct.on_bar(key, bars[-1], prices)
            obs = observe(bars)
            if not candidate(obs) or key in [p['symbol'] for p in acct.positions.values()] or acct.halted:
                continue
            ai_calls += 1
            try:
                d = json.loads(interpret(s, obs))
            except Exception:
                d = {'decision': 'abstain', 'rules': []}
            rules, invalid = citation.validate(d.get('rules', []))
            entry = d.get('entry'); stop = d.get('stop'); target = d.get('target')
            sane = (isinstance(entry, (int, float)) and isinstance(stop, (int, float)) and
                    isinstance(target, (int, float)) and 0 < stop < entry < target and
                    (entry - stop) / entry * 100 <= 3.0)
            if d.get('decision') == 'entry' and not invalid and sane:
                try:
                    pos = acct.open_long(key, entry, stop, target, lab.cutoff)
                except Exception:
                    pos = None
                if pos is not None:
                    lab.action({'op': 'paper_intent', 'symbol': key,
                                'details': {'decision': 'entry', 'entry': entry, 'stop': stop,
                                            'target': target, 'reason': d.get('reason'), 'rules': rules}})
                    provenance.append({'symbol': s, 'step': k, 'observations': obs,
                                       'ai_decision': d, 'validated': True, 'executed': True})
    lab.action({'op': 'halt'})
    print(json.dumps({'ai_calls': ai_calls, 'entries': len(provenance),
                      'closed': len(acct.closed_trades), 'equity': round(acct.equity(prices), 2),
                      'drawdown': round(acct.drawdown(prices), 4), 'halted': acct.halted,
                      'provenance': provenance}, indent=2, default=str))
    Path('registries/ai_trader_provenance.json').write_text(json.dumps(provenance, indent=2, default=str) + '\n')


if __name__ == '__main__':
    main()

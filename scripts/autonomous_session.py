#!/usr/bin/env python3
"""Autonomous multi-timeframe investigation session (Workstream C).

An agent investigates ONE instrument across 5m -> 15m -> 60m using the existing authorized
Alpaca OHLCV, computes deterministic observations at each timeframe, and produces a single
evidence-based paper conclusion via deepseek-v4-pro. This is the autonomous-investigation core,
fully unblocked (no screenshot reconstruction). Real-money stays disabled; every action is
recorded.
"""
import base64, json, os, sys, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'runtime'))
import zones  # noqa: E402

ENDPOINT = 'https://api.deepseek.com/chat/completions'
MODEL = 'deepseek-v4-pro'
DATA = Path.home() / 'TradingLab_Data' / 'experiments' / 'alpaca_v5_20261202_114756'
RULE_LIST = ['zone.uptrend','zone.downtrend','zone.prior_low','zone.prior_high','zone.broken_high',
             'zone.broken_low','zone.buyer','zone.seller','volume.above','volume.below',
             'candle.gap_up_sell','candle.gap_down_buy','candle.prominent_buy','candle.sell',
             'pattern.engulf_bull','pattern.engulf_bear','method.entry']


def aggregate(rows, n):
    """Aggregate 5m bars into n-bar timeframes (n=3 -> 15m, n=12 -> 60m)."""
    out = []
    for i in range(0, len(rows) - n + 1, n):
        chunk = rows[i:i + n]
        out.append({'t': chunk[0]['t'], 'o': chunk[0]['o'], 'h': max(b['h'] for b in chunk),
                    'l': min(b['l'] for b in chunk), 'c': chunk[-1]['c'],
                    'v': sum(b['v'] for b in chunk)})
    return out


def facts(rows):
    w = rows[-120:]
    return {'trend': zones.trend(w, 5)['dir'],
            'n_swing_highs': len(zones.swing_points(w, 5)['highs']),
            'n_swing_lows': len(zones.swing_points(w, 5)['lows']),
            'broken_highs': len(zones.broken_levels(w, 5)['broken_highs']),
            'broken_lows': len(zones.broken_levels(w, 5)['broken_lows']),
            'last': {'o': w[-1]['o'], 'h': w[-1]['h'], 'l': w[-1]['l'], 'c': w[-1]['c']}}


def interpret(symbol, multi):
    prompt = (f'You are an autonomous investigator examining {symbol} across timeframes '
              f'(5m/15m/60m). Deterministic observations per timeframe: {json.dumps(multi, ensure_ascii=False)}. '
              f'Apply Abu Abdullah\'s methodology. State: (1) the dominant structure, (2) any market-maker '
              f'zone the price is at on the higher timeframe, (3) any completed intraday pattern, (4) whether '
              f'the available evidence supports a paper opportunity or ABSTAIN, (5) decision '
              f'(observation|no_entry|abstain) with reason, (6) rule ids from {json.dumps(RULE_LIST)}. '
              f'Never invent a trade. Return JSON {{"structure":"...","zone":"...","pattern":"...",'
              f'"opportunity":"...","decision":"...","reason":"...","rules":[...]}}.')
    body = json.dumps({'model': MODEL, 'thinking': {'type': 'disabled'}, 'max_tokens': 500,
                       'response_format': {'type': 'json_object'},
                       'messages': [{'role': 'user', 'content': prompt}]}).encode()
    req = urllib.request.Request(ENDPOINT, data=body, method='POST',
                                 headers={'Authorization': 'Bearer ' + os.environ['DEEPSEEK_API_KEY'],
                                          'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)['choices'][0]['message']['content']


def main():
    symbol = sys.argv[1] if len(sys.argv) > 1 else 'AAPL'
    rows = json.load(open(DATA / symbol / 'dataset.json'))['rows']
    multi = {'5m': facts(rows), '15m': facts(aggregate(rows, 3)), '60m': facts(aggregate(rows, 12))}
    interp = interpret(symbol, multi)
    result = {'symbol': symbol, 'observations': multi, 'conclusion': json.loads(interp)}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    Path('registries/autonomous_session.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    main()

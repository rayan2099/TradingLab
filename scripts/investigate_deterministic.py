#!/usr/bin/env python3
"""End-to-end autonomous investigation with DETERMINISTIC observation supply (Config E).

Instead of rendering a chart and asking vision to read it, TradingLab computes the facts itself
(zones + candle/pattern features from OHLCV) and supplies them to deepseek-v4-pro, which applies
Abu Abdullah's methodology and produces an evidence-based conclusion. This is the 93.3%-interpretation
path made end-to-end, across multiple instruments/timeframes.

Usage:  python3 scripts/investigate_deterministic.py [SYMBOL ...]
"""
import json, os, sys, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'runtime'))
import zones, learning  # noqa: E402

ENDPOINT = 'https://api.deepseek.com/chat/completions'
MODEL = 'deepseek-v4-pro'
DATA = Path.home() / 'TradingLab_Data' / 'experiments' / 'alpaca_v5_20261202_114756'
RULE_LIST = ['zone.uptrend','zone.downtrend','zone.prior_low','zone.prior_high','zone.broken_high',
             'zone.broken_low','zone.buyer','zone.seller','volume.above','volume.below',
             'volume.definition','candle.gap_up_sell','candle.gap_down_buy','candle.prominent_buy',
             'candle.sell','pattern.engulf_bull','pattern.engulf_bear','method.entry']


def facts(rows):
    """Deterministic observation bundle (objective, not interpreted)."""
    w = rows[-120:]
    f = {'trend': zones.trend(w, 5)['dir']}
    sw = zones.swing_points(w, 5)
    f['n_swing_highs'] = len(sw['highs']); f['n_swing_lows'] = len(sw['lows'])
    breaks = zones.broken_levels(w, 5)
    f['broken_highs'] = len(breaks['broken_highs']); f['broken_lows'] = len(breaks['broken_lows'])
    # candle/pattern features in the last 20 bars
    events = []
    prev = None
    for i, b in enumerate(w[-20:], start=len(w) - 20):
        if prev is None:
            prev = b; continue
        pct = (b['c'] - b['o']) / b['o'] * 100
        if b['o'] > prev['h'] and pct < 0:
            events.append(f'gap_up_sell @ {b["t"]} (open {b["o"]:.2f} > prior high {prev["h"]:.2f}; {pct:+.2f}%)')
        elif b['o'] < prev['l'] and pct > 0:
            events.append(f'gap_down_buy @ {b["t"]} (open {b["o"]:.2f} < prior low {prev["l"]:.2f}; {pct:+.2f}%)')
        if b['c'] > b['o'] and prev['c'] < prev['o'] and b['o'] <= prev['c'] and b['c'] >= prev['o']:
            events.append(f'bullish_engulfing @ {b["t"]}')
        if b['c'] < b['o'] and prev['c'] > prev['o'] and b['o'] >= prev['c'] and b['c'] <= prev['o']:
            events.append(f'bearish_engulfing @ {b["t"]}')
        prev = b
    f['recent_events'] = events
    # volume rank of the last bar
    vols = sorted(range(len(w)), key=lambda i: w[i]['v'], reverse=True)
    f['last_bar_volume_rank'] = vols.index(len(w) - 1) + 1
    return f


def interpret(symbol, f):
    prompt = (f'Deterministic observations for {symbol} (last 120 5m bars): '
              f'{json.dumps(f, ensure_ascii=False)}. '
              f'Apply Abu Abdullah\'s methodology. State: (1) the market structure, (2) any zone the '
              f'price is at, (3) any completed intraday pattern, (4) the decision '
              f'(observation|no_entry|exit|abstain) with a one-sentence Arabic/English reason, and '
              f'(5) the rule ids that apply from {json.dumps(RULE_LIST)}. '
              f'Do not invent a trade; the zone alone never authorizes entry. Return JSON '
              f'{{"structure":"...","zone":"...","pattern":"...","decision":"...","reason":"...","rules":[...]}}.')
    body = json.dumps({'model': MODEL, 'thinking': {'type': 'disabled'}, 'max_tokens': 500,
                       'response_format': {'type': 'json_object'},
                       'messages': [{'role': 'user', 'content': prompt}]}).encode()
    req = urllib.request.Request(ENDPOINT, data=body, method='POST',
                                 headers={'Authorization': 'Bearer ' + os.environ['DEEPSEEK_API_KEY'],
                                          'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)['choices'][0]['message']['content']


def main():
    symbols = sys.argv[1:] or ['AAPL', 'MSFT', 'NVDA']
    out = {}
    for s in symbols:
        rows = json.load(open(DATA / s / 'dataset.json'))['rows']
        f = facts(rows)
        try:
            interp = json.loads(interpret(s, f))
        except Exception as e:
            interp = {'error': type(e).__name__}
        out[s] = {'facts': f, 'interpretation': interp}
        print(f'=== {s} ===')
        print(json.dumps(interp, ensure_ascii=False, indent=2))
    Path('registries/investigate_deterministic_result.json').write_text(json.dumps(out, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    main()

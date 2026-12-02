"""Deterministic zone OBSERVATIONS (not interpretations).

Implements the teacher's zone definitions as objective, source-grounded observations. A detected
swing low is an OBSERVATION; whether it is a valid buyer zone is a METHODOLOGICAL interpretation
left to the reasoning layer (methodology_v12.qualify / DeepSeek). This closes the compiler-audit gap:
the zone rules get dedicated, verifiable callables.

Teacher definitions (lesson 1-2 transcripts):
  uptrend    = each top above the prior top AND each bottom above the prior bottom
  downtrend  = each bottom below the prior bottom AND each top below the prior top
  prior low  = a swing low price ROSE FROM, then returned to
  prior high = a swing high price FELL FROM, then returned to
  broken high= a prior high broken by a close above, then retested
  broken low = a prior low broken by a close below, then retested
"""
from __future__ import annotations


def swing_points(bars, lookback=5):
    """Objective swing highs/lows. A bar is a swing high if its high is >= the highs of
    ``lookback`` bars on each side (and analogously low). lookback is a calibration parameter,
    not a teacher-specified threshold."""
    n = len(bars)
    highs = []; lows = []
    for i in range(lookback, n - lookback):
        window_h = max(b['h'] for b in bars[i - lookback:i + lookback + 1])
        window_l = min(b['l'] for b in bars[i - lookback:i + lookback + 1])
        if bars[i]['h'] >= window_h:
            highs.append({'i': i, 't': bars[i]['t'], 'price': bars[i]['h']})
        if bars[i]['l'] <= window_l:
            lows.append({'i': i, 't': bars[i]['t'], 'price': bars[i]['l']})
    return {'highs': highs, 'lows': lows}


def trend(bars, lookback=5):
    """Objective trend per the teacher's definition, from the last 4 swing points."""
    sw = swing_points(bars, lookback)
    hs = sw['highs']; ls = sw['lows']
    if len(hs) >= 2 and len(ls) >= 2:
        higher_highs = hs[-1]['price'] > hs[-2]['price']
        higher_lows = ls[-1]['price'] > ls[-2]['price']
        lower_highs = hs[-1]['price'] < hs[-2]['price']
        lower_lows = ls[-1]['price'] < ls[-2]['price']
        if higher_highs and higher_lows:
            return {'dir': 'up', 'note': 'higher highs and higher lows'}
        if lower_highs and lower_lows:
            return {'dir': 'down', 'note': 'lower lows and lower highs'}
        return {'dir': 'sideways', 'note': 'mixed higher/lower highs and lows'}
    # fallback: no clear swing structure -> first-vs-last direction
    if bars[-1]['c'] > bars[0]['c']:
        return {'dir': 'up', 'note': 'no clear swings; last close > first close (fallback)'}
    if bars[-1]['c'] < bars[0]['c']:
        return {'dir': 'down', 'note': 'no clear swings; last close < first close (fallback)'}
    return {'dir': 'sideways', 'note': 'no clear direction'}


def broken_levels(bars, lookback=5):
    """Objective breaks: a prior swing high later closed above (broken high) or a prior swing low
    later closed below (broken low), and whether price then retested the level."""
    sw = swing_points(bars, lookback)
    out = {'broken_highs': [], 'broken_lows': []}
    for s in sw['highs']:
        later = bars[s['i'] + 1:]
        closes_above = [b for b in later if b['c'] > s['price']]
        if closes_above:
            first = closes_above[0]
            retest = [b for b in later if b['l'] <= s['price'] <= b['h'] and b['t'] > first['t']]
            out['broken_highs'].append({'i': s['i'], 'price': s['price'],
                                        'broken_at': first['t'], 'retested': bool(retest)})
    for s in sw['lows']:
        later = bars[s['i'] + 1:]
        closes_below = [b for b in later if b['c'] < s['price']]
        if closes_below:
            first = closes_below[0]
            retest = [b for b in later if b['l'] <= s['price'] <= b['h'] and b['t'] > first['t']]
            out['broken_lows'].append({'i': s['i'], 'price': s['price'],
                                       'broken_at': first['t'], 'retested': bool(retest)})
    return out


def contacts(bars, level, tol=0.0):
    """Objective price interactions with a level: how many bars touch it (observation only)."""
    return [{'i': i, 't': b['t']} for i, b in enumerate(bars) if b['l'] - tol <= level <= b['h'] + tol]


def observe(bars, lookback=5):
    """The full objective zone-observation bundle (no methodology interpretation)."""
    return {'trend': trend(bars, lookback),
            'swings': swing_points(bars, lookback),
            'breaks': broken_levels(bars, lookback)}


if __name__ == '__main__':
    import json
    from pathlib import Path
    rows = json.load(open(Path.home() / 'TradingLab_Data' / 'experiments' /
                          'alpaca_v5_20261202_114756' / 'AAPL' / 'dataset.json'))['rows']
    obs = observe(rows[-120:])
    print(json.dumps({'trend': obs['trend'], 'n_highs': len(obs['swings']['highs']),
                      'n_lows': len(obs['swings']['lows']),
                      'broken_highs': len(obs['breaks']['broken_highs']),
                      'broken_lows': len(obs['breaks']['broken_lows'])}, indent=2))

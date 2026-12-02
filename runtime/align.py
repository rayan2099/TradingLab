#!/usr/bin/env python3
"""Historical chart alignment engine.

Given a screenshot's OCR-extracted identity (symbol, timeframe, header OHLC), find the matching
historical bar(s) in authorized OHLCV and reconstruct the window + deterministic features. Alignment
is the VALIDATION step: the reconstructed data must reproduce the screenshot's header OHLC before the
case is accepted; otherwise the case stays UNRESOLVED (never fabricated).

This is provider-independent: it consumes rows of {t,o,h,l,c,v} from any authorized source.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'runtime'))
import zones  # noqa: E402


def find_bar(rows, o, h, l, c, tol_pct=0.15):
    """Find bars whose OHLC matches within tol_pct (each of O/H/L/C)."""
    hits = []
    for i, b in enumerate(rows):
        if (abs(b['o'] - o) / o <= tol_pct / 100 and abs(b['h'] - h) / h <= tol_pct / 100 and
                abs(b['l'] - l) / l <= tol_pct / 100 and abs(b['c'] - c) / c <= tol_pct / 100):
            hits.append(i)
    return hits


def align_by_date(rows, date_ms, o, h, l, c, tol_pct=0.15):
    """Pin the bar by timestamp (the disambiguator), then confirm OHLC. Returns the same shape
    as align(). date_ms is the OCR-parsed epoch-ms (or None -> fall back to OHLC-only align)."""
    if date_ms is None:
        return align(rows, {'o': o, 'h': h, 'l': l, 'c': c}, tol_pct)
    # nearest bar to date_ms
    i = min(range(len(rows)), key=lambda k: abs(rows[k]['t'] - date_ms))
    b = rows[i]
    if (abs(b['o'] - o) / o <= tol_pct / 100 and abs(b['h'] - h) / h <= tol_pct / 100 and
            abs(b['l'] - l) / l <= tol_pct / 100 and abs(b['c'] - c) / c <= tol_pct / 100):
        return _package(rows, i, matched_by='date+ohlc')
    return {'status': 'UNRESOLVED',
            'note': f'bar at t={date_ms} does not confirm OHLC {o}/{h}/{l}/{c} (bar={b["o"]}/{b["h"]}/{b["l"]}/{b["c"]})'}


def _package(rows, i, matched_by):
    window = rows[max(0, i - 59): i + 1]
    facts = {'bar_index': i, 'bar_t': rows[i]['t'], 'n_window': len(window),
             'trend': zones.trend(window, 5)['dir'],
             'swing_highs': len(zones.swing_points(window, 5)['highs']),
             'swing_lows': len(zones.swing_points(window, 5)['lows']),
             'breaks': zones.broken_levels(window, 5)}
    return {'status': 'ALIGNED', 'matched_by': matched_by, 'bar_index': i, 'window': window,
            'facts': facts}


def align(rows, header, tol_pct=0.15):
    """header = {o,h,l,c} from OCR. Returns {status, bar_index, window, facts}."""
    o, h, l, c = header['o'], header['h'], header['l'], header['c']
    hits = find_bar(rows, o, h, l, c, tol_pct)
    if not hits:
        return {'status': 'UNRESOLVED', 'note': f'no bar matches OHLC {o}/{h}/{l}/{c} within {tol_pct}%'}
    # prefer the LAST matching bar (screenshot shows a recent bar)
    i = hits[-1]
    return _package(rows, i, matched_by='ohlc-only')


if __name__ == '__main__':
    import json
    rows = json.load(open(Path.home() / 'TradingLab_Data' / 'experiments' /
                          'alpaca_v5_20261202_114756' / 'AAPL' / 'dataset.json'))['rows']
    # pick a known bar and test round-trip: given its OHLC, does align() recover it?
    target = rows[800]
    r = align(rows, {'o': target['o'], 'h': target['h'], 'l': target['l'], 'c': target['c']})
    print(json.dumps({k: v for k, v in r.items() if k != 'window'}, default=str, indent=2))

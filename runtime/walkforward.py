"""Deterministic walk-forward paper-trading experiment (SYSTEM HYPOTHESIS).

Runs the deterministic pattern detector forward over CLOSED bars and simulates a
minimal, source-grounded entry model with ``paper.Account``. This is NOT the
validated methodology and never authorizes real orders; it exists to exercise the
paper pipeline and produce a baseline financial result against which the real
engine can later be measured.

Entry model (system hypothesis, clearly NOT teacher-confirmed):
    * a bullish pattern completes (side == 'buy', geometry SUPPORTED)
    * at least one prior-low zone contact lies inside the signal range
    * enter long at the pattern reference; stop = signal low (capped at 3% below entry)
    * target = +3% (the experimental objective); one position at a time

Future bars are never used to decide an entry. Real money stays disabled.
"""
from alpaca_v4 import WeeklyPlatform
from qualification_v52 import evaluate
from paper import Account
from reasoning import detect_candle_patterns
from methodology_v12 import engulf
from adaptive import candle, same_session


def _bullish_candidates(window, frame):
    """Return candidate dicts for bullish patterns completing on the last bar of window."""
    out = []
    last = window[-1]
    for a, b in zip(window, window[1:]):
        if a['short_session_bar'] or b['short_session_bar'] or not same_session(a, b):
            continue
        if b['end'] != last['end']:
            continue
        e = engulf(candle(a), candle(b))
        if e and e['pattern'] == 'engulf_bull':
            out.append({'frame': frame, 'previous_t': a['t'], 't': b['t'], 'known_at': b['end'], **e})
    for c in detect_candle_patterns(window, frame):
        if c['known_at'] == last['end']:
            out.append(c)
    return out


def walk_forward(d, symbol=None, start_cash=1000.0, frame=5, warmup=40):
    """Walk forward over the dataset; return (account, trades, summary)."""
    symbol = symbol or d.get('symbol', 'UNKNOWN')
    p = WeeklyPlatform(d, len(d['rows']))  # full dataset as the closed-bar view
    bars = p.read_frame(frame)
    acct = Account(start_cash)
    opened = 0
    for i in range(warmup, len(bars)):
        p.cut = i + 1  # 1-based cutoff; only bars[0..i] are "closed"
        window = bars[max(0, i - 35):i + 1]
        # enter a new long only if flat
        if not acct.positions:
            for c in _bullish_candidates(window, frame):
                try:
                    r = evaluate(p, c)
                except ValueError:
                    continue
                if r.get('side') != 'buy' or r['gates']['pattern_geometry']['state'] != 'SUPPORTED':
                    continue
                contacts = r['gates']['zone'].get('contacts') or []
                if not contacts:
                    continue
                entry = c['reference']
                signal = [b for b in window if b['t'] == c['t']][0]
                stop = min([signal['l']] + [x['price'] for x in contacts])
                stop = min(stop, entry * 0.97)  # cap stop at 3% below entry
                target = entry * 1.03
                if stop >= entry or target <= entry:
                    continue
                try:
                    acct.open_long(symbol, entry, stop, target, c['known_at'])
                    opened += 1
                except Exception:
                    pass
                break
        acct.on_bar(symbol, bars[i], {symbol: bars[i]['c']})

    summary = {
        'symbol': symbol, 'bars': len(bars), 'opened': opened,
        'closed': len(acct.closed_trades), 'cash': round(acct.cash, 2),
        'equity': round(acct.equity({symbol: bars[-1]['c']}), 2),
        'halted': acct.halted, 'start_cash': start_cash,
    }
    if acct.closed_trades:
        pnls = [t['pnl'] for t in acct.closed_trades]
        wins = [x for x in pnls if x > 0]
        losses = [x for x in pnls if x <= 0]
        summary['win_rate'] = round(len(wins) / len(pnls), 4)
        summary['expectancy'] = round(sum(pnls) / len(pnls), 4)
        summary['profit_factor'] = round(sum(wins) / abs(sum(losses)), 4) if losses else None
        summary['total_pnl'] = round(sum(pnls), 2)
    else:
        summary.update(win_rate=None, expectancy=None, profit_factor=None, total_pnl=0.0)
    summary['model'] = 'system_hypothesis: bullish pattern + prior-low contact, stop <=3%, target +3%'
    return acct, acct.closed_trades, summary


if __name__ == '__main__':
    import argparse, json
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    ap.add_argument('--start-cash', type=float, default=1000.0)
    a = ap.parse_args()
    d = json.load(open(a.data))
    _, _, s = walk_forward(d, start_cash=a.start_cash)
    print(json.dumps(s, indent=2))

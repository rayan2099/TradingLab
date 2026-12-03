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

PTDP v1.0: every entry first gets a pre-trade report (``ptdp_builder``) that the gate
validates and freezes, accepted or rejected, before the next bar is read. Only a permit
from the gate can open a position (protocol ``runtime-walkforward-hypothesis``).
"""

PROTOCOL = 'runtime-walkforward-hypothesis'


def _iso(ms):
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat()
from alpaca_v4 import WeeklyPlatform
from qualification_v52 import evaluate
from datetime import datetime, timezone

from paper import Account
from ptdp import Gate, ReportStore
from ptdp_builder import build_long_report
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


def walk_forward(d, symbol=None, start_cash=1000.0, frame=5, warmup=40, gate=None):
    """Walk forward over the dataset; return (account, trades, summary).

    ``gate`` defaults to an in-memory PTDP gate; pass ``Gate(ReportStore(dir))`` to keep the reports."""
    gate = gate or Gate(ReportStore())
    reviews = []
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
                t = _iso(c['known_at'])
                obstacles = [o['price'] for o in r['gates']['obstruction'].get('references') or [] if o['price'] > entry]
                seller = ({'lo': min(obstacles), 'hi': min(obstacles), 'type_ar': 'قمة سابقة', 'rule_id': 'zone.prior_high'}
                          if obstacles else None)
                lo = min(x['price'] for x in contacts)
                report = build_long_report(
                    report_id=f'wf-{symbol}-{c["known_at"]}', mode='historical_experiment', protocol=PROTOCOL,
                    symbol=symbol, asset_name=symbol, market=d.get('market', 'US'), currency='USD', price=entry,
                    analysis_time=t, data_cutoff=t, timezone='UTC', data_source=d.get('source', 'dataset'),
                    zone={'lo': lo, 'hi': max(x['price'] for x in contacts), 'rule_id': 'zone.prior_low',
                          'type_ar': 'قاع سابق صعد منه السعر وعاد له', 'timeframe': 'فاصل أكبر'},
                    seller_zone=seller,
                    trigger={'rule_id': c.get('course_rule', 'pattern.engulf_bull'), 'tf': frame, 'at': t,
                             'level': entry, 'pattern_low': stop, 'candles': [_iso(signal['t'])]},
                    stop=stop, target=target, equity=acct.state({symbol: entry}).equity,
                    costs={'commission_pct': acct.fee_rate, 'slippage_pct': acct.slippage},
                    target_rationale_ar='الهدف ثلاثة بالمئة، فرضية النظام مو من الدروس',
                    engineering_notes=[{'term': 'هدف ثلاثة بالمئة ووقف لا يتجاوز ثلاثة بالمئة', 'source': 'runtime/walkforward.py',
                                        'relation_ar': 'أرقام النظام للتجربة، مو قاعدة من الدروس'}])
                rv = gate.submit(report, acct.state({symbol: entry}))
                reviews.append({'sha256': rv.sha256, 'ok': rv.ok, 'status': rv.status, 'permit': rv.permit is not None})
                if rv.permit is None:
                    continue
                try:
                    acct.open_long(symbol, entry, stop, target, t, permit=rv.permit)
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
        'ptdp': {'reports': len(reviews), 'permits': sum(1 for x in reviews if x['permit']),
                 'rejected_by_method': sum(1 for x in reviews if x['ok'] and x['status'] == 'rejected'),
                 'invalid_reports': sum(1 for x in reviews if not x['ok']), 'chain_ok': gate.store.verify_chain()},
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

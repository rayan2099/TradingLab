"""Round 3 diagnostics on the 22-stock data already spent in rounds 1-2 (2026-07-01 .. 2026-11-30).
HYPOTHESIS-GENERATING ONLY: nothing here is used to tune a rule. Prints aggregate numbers, no bars.

    python -m practice.round3_diag --out DIR

1. Teacher's own test (g#21784): did engine signals precede the day's big movers?
2. Stop fidelity (g#25823): how many touch-stops would a close-below-stop rule have kept open?
3. Zone density: how many session-days the engine considers "at a buyer zone".
4. Universe fit (g#25237, g#24328): share of session-days that are momentum days on a speculative name.
"""
from __future__ import annotations

import argparse
import json
import os
from datetime import date, time

from . import engine as E
from . import simulate as SIM
from . import strategy as S

START, END = date(2026, 7, 1), date(2026, 11, 30)


def sessions(m):
    return [d for d in m.sessions if START <= d <= END]


def day_change(m, d):
    idx = m.session_indices(d)
    prev = [x for x in m.days if x['d'] < d]
    if not idx or not prev:
        return None
    return m.m15[idx[-1]]['c'] / prev[-1]['c'] - 1


def run(out):
    res = {'period': [str(START), str(END)], 'note': 'spent data, hypothesis only'}
    markets = {s: S.Market(SIM.ROOT, s) for s in sorted(os.listdir(SIM.ROOT))
               if os.path.isdir(os.path.join(SIM.ROOT, s))}
    p = SIM.params_for('v1')
    rows = []          # one per symbol-day
    for s, m in markets.items():
        for d in sessions(m):
            ctx = S.session_context(m, d)
            idx = m.session_indices(d)
            ch = day_change(m, d)
            sig_bars = []
            at_zone = False
            for n in idx:
                ev = S.evaluate_bar(m, ctx, n, p)
                if ev['zones']:
                    at_zone = True
                if ev['decision'] == 'ENTER':
                    sig_bars.append(n)
            first = sig_bars[0] if sig_bars else None
            fwd = None
            if first is not None:
                fwd = m.m15[idx[-1]]['c'] / m.m15[first]['c'] - 1
            # momentum proxy at 10:30 ET: up >= 2 % from previous close and above 15m 200-bar SMA
            mom = False
            prev = [x for x in m.days if x['d'] < d]
            k = next((n for n in idx if m.m15[n]['et'].time() >= time(10, 30)), None)
            if k is not None and prev and k >= 200:
                sma = sum(x['c'] for x in m.m15[k - 199:k + 1]) / 200
                mom = m.m15[k]['c'] / prev[-1]['c'] - 1 >= 0.02 and m.m15[k]['c'] > sma
            rows.append({'s': s, 'd': str(d), 'ch': ch, 'sig': first is not None,
                         'sig_time': m.m15[first]['et'].strftime('%H:%M') if first is not None else None,
                         'fwd_to_close': fwd, 'at_zone': at_zone, 'mom1030': mom})
    n = len(rows)
    big = [r for r in rows if r['ch'] is not None and r['ch'] >= 0.03]
    # daily top gainer among the 22
    by_day = {}
    for r in rows:
        if r['ch'] is not None:
            by_day.setdefault(r['d'], []).append(r)
    top = [max(v, key=lambda r: r['ch']) for v in by_day.values()]
    sig = [r for r in rows if r['sig']]
    early = lambda r: r['sig'] and r['sig_time'] < '12:00'
    res['symbol_days'] = n
    res['at_buyer_zone_share'] = round(sum(r['at_zone'] for r in rows) / n, 3)
    res['signal_days'] = len(sig)
    res['big_up_days_ge3pct'] = len(big)
    res['recall_big_any_signal'] = round(sum(r['sig'] for r in big) / len(big), 3) if big else None
    res['recall_big_signal_before_noon'] = round(sum(early(r) for r in big) / len(big), 3) if big else None
    res['recall_top_gainer_any_signal'] = round(sum(r['sig'] for r in top) / len(top), 3)
    res['base_rate_signal_day'] = round(len(sig) / n, 3)
    res['base_rate_big_day'] = round(len(big) / n, 3)
    res['precision_signal_day_is_big'] = round(sum(r['ch'] >= 0.03 for r in sig if r['ch'] is not None) / len(sig), 3) if sig else None
    res['mean_fwd_to_close_after_signal'] = round(sum(r['fwd_to_close'] for r in sig) / len(sig), 5) if sig else None
    res['momentum_1030_share'] = round(sum(r['mom1030'] for r in rows) / n, 3)
    mom_rows = [r for r in rows if r['mom1030']]
    res['momentum_days_close_ge3pct'] = round(sum(r['ch'] >= 0.03 for r in mom_rows) / len(mom_rows), 3) if mom_rows else None
    res['momentum_days_by_symbol'] = {s: sum(r['mom1030'] for r in rows if r['s'] == s) for s in markets}

    # 2) stop fidelity on v1 trades in Period A (no halt so every trade is seen)
    pa = SIM.simulate(markets, date(2026, 7, 1), date(2026, 9, 30), 'v1', 'zero_commission', halt=0)
    kept = reached = 0
    stops = [t for t in pa['trades'] if t['why'] == 'stop']
    for t in stops:
        m = markets[t['symbol']]
        ns = next(i for i, b in enumerate(m.m15) if b['et'].isoformat() == t['signal_t'])
        stop, tgt = t['stop'], t['fill'] + 2 * (t['fill'] - t['stop'])
        outcome = 'open'
        for b in m.m15[ns + 1:ns + 1 + 26 * 10]:
            if b['h'] >= tgt and b['c'] >= stop:
                outcome = 'target'
                break
            if b['c'] < stop:
                outcome = 'closed_below'
                break
        kept += outcome != 'closed_below'
        reached += outcome == 'target'
    res['v1_A_stops'] = len(stops)
    res['v1_A_stops_not_closed_below'] = kept
    res['v1_A_stops_that_reached_2R_first_under_close_rule'] = reached
    # full re-score of every Period A v1 trade under the close-below-stop rule (losses can exceed 1R)
    def close_rule_R(t):
        m = markets[t['symbol']]
        ns = next(i for i, b in enumerate(m.m15) if b['et'].isoformat() == t['signal_t'])
        fill, stop = t['fill'], t['stop']
        risk = fill - stop
        tgt = fill + 2 * risk
        days = []
        for b in m.m15[ns + 1:]:
            if b['d'] not in days:
                days.append(b['d'])
            if len(days) > 10:
                break
            if b['o'] >= tgt and b is not m.m15[ns + 1]:
                return (b['o'] - fill) / risk
            if b['h'] >= tgt:
                return 2.0
            if b['c'] < stop:
                return (b['c'] - fill) / risk
            last = b
        return (last['c'] - fill) / risk
    rs_touch = [t['R_gross'] for t in pa['trades']]
    rs_close = [close_rule_R(t) for t in pa['trades']]
    res['v1_A_meanR_touch_stop'] = round(sum(rs_touch) / len(rs_touch), 3)
    res['v1_A_meanR_close_stop'] = round(sum(rs_close) / len(rs_close), 3)
    res['v1_A_close_stop_worst_R'] = round(min(rs_close), 2)
    res['v1_A_close_stop_losses_beyond_1R'] = sum(r < -1.0 for r in rs_close)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, 'diag.json'), 'w') as f:
        json.dump({'summary': res, 'rows': rows}, f, indent=1, default=str)
    print(json.dumps(res, indent=1))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    run(ap.parse_args().out)

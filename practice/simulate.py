"""SAR 1,000 virtual simulation of the coded method over the 22-stock Alpaca SIP universe.

    python -m practice.simulate --start 2026-07-01 --end 2026-09-30 --version v1 --out DIR

Walk-forward over closed 15m bars in time order across all symbols. Entries are signalled on a
bar's close and filled at the NEXT bar's open. Stop/target are checked intrabar (stop first if
both are touched in one bar; gaps fill at the open). Long only, no leverage, fractional shares.
Real orders are impossible: this module has no broker code.

PTDP v1.0 (docs/PRE_TRADE_DECISION_PROTOCOL.md) is mandatory: on the signal bar's close a full
pre-trade report is built, validated and frozen by the gate (practice/ptdp_bridge.py), accepted or
rejected, before the next bar is read. The next-open fill must redeem the gate's permit, which
revalidates price, expiry and risk (loss at the stop, costs included, <= 1 % of equity; 5 % halt).
The target is the one in the frozen plan. There is no switch to turn the gate off.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import statistics
from datetime import date

from . import engine as E
from . import ptdp_bridge as G
from . import strategy as S

ROOT = os.environ.get('TRADINGLAB_SIP', os.path.expanduser('~/TradingLab_Data/alpaca_sip'))
SAR_PER_USD = 3.75

COSTS = {
    # name: (slippage per side as fraction, commission fn(notional_usd) -> usd per side)
    'zero_commission': (0.0002, lambda n: 0.0),
    'pct_0.5_min0.5_max3': (0.0002, lambda n: min(3.0, max(0.5, 0.005 * n))),
    'min_1.99': (0.0002, lambda n: 1.99),
}

VERSIONS = {
    'v1': {},
    # v2: fixes decided in the mistakes review (see docs/practice/MISTAKES_REVIEW.md)
    # D1 (seller-zone veto) and D3 (zone width cap) were NOT supported by Period A and are left out.
    'v2': {'pattern_window_bars': 26, 'skip_opening_bar': True, 'min_stop_atr': 1.0},
    # v3 (round 3, frozen before any new-universe data was fetched): v2 + teacher-sourced fidelity only.
    # stop_on_close: exit at the next open after a 15m CLOSE below the stop (g#25823), not on a touch.
    # above_sma200_15m: stock above its 15m 200-bar average (g#25237). min_signal_end: no signal on a bar
    # ending before 10:00 ET, the time of the causal top-gainer screen (g#2121). The universe gate itself
    # (today's top gainers) is passed to simulate() as `allowed`.
    'v3': {'pattern_window_bars': 26, 'skip_opening_bar': True, 'min_stop_atr': 1.0,
           'stop_on_close': True, 'above_sma200_15m': True, 'min_signal_end': '10:00'},
}


def params_for(version):
    p = dict(E.PARAMS)
    p.update(VERSIONS[version])
    return p


def atr15(bars, n=20):
    xs = bars[-n - 1:]
    if len(xs) < 2:
        return None
    trs = [max(b['h'], a['c']) - min(b['l'], a['c']) for a, b in zip(xs, xs[1:])]
    return sum(trs) / len(trs)


def signal(mkt, ctx, n, p, last_trade_day):
    """v1 = strategy.evaluate_bar unchanged. v2 adds the review fixes as extra vetoes/filters."""
    b = mkt.m15[n]
    if p.get('skip_opening_bar') and b['first']:
        return None
    if p.get('min_signal_end') and b['end'].strftime('%H:%M') <= p['min_signal_end']:
        return None
    if p.get('above_sma200_15m'):
        if n < 199 or b['c'] <= sum(x['c'] for x in mkt.m15[n - 199:n + 1]) / 200:
            return None
    if p.get('max_zone_width_pct'):
        ctx = dict(ctx, buy=[z for z in ctx['buy'] if (z['hi'] - z['lo']) / z['hi'] <= p['max_zone_width_pct']])
    ev = S.evaluate_bar(mkt, ctx, n, p, last_trade_day)
    if ev['decision'] != 'ENTER':
        return None
    if p.get('veto_inside_seller'):
        for z in ctx['sell']:
            if z['lo'] <= ev['entry_ref'] <= z['hi']:
                return None
    if p.get('min_stop_atr'):
        a = atr15(mkt.m15[max(0, n - 25):n + 1])
        if a and (ev['entry_ref'] - ev['stop']) < p['min_stop_atr'] * a:
            return None
    return ev


def run_trade(mkt, n_fill, stop, target_r, p, fill_px=None):
    """Simulate one long trade from the open of bar n_fill. Returns exit dict or None if invalid."""
    bars = mkt.m15
    if n_fill >= len(bars):
        return None
    fill = fill_px if fill_px is not None else bars[n_fill]['o']
    if fill <= stop or (fill - stop) / fill > p['max_stop_pct']:
        return None
    target = fill + target_r * (fill - stop)
    d0 = bars[n_fill]['d']
    sessions = [d for d in mkt.sessions if d >= d0][:p['max_hold_sessions']]
    last_day = sessions[-1]
    pend_exit = False
    for m in range(n_fill, len(bars)):
        b = bars[m]
        if b['d'] > last_day:
            break
        o = b['o'] if m > n_fill else fill
        if p.get('stop_on_close'):
            if pend_exit:
                return {'fill': fill, 'stop': stop, 'target': target, 'exit': o, 'exit_n': m, 'why': 'stop'}
            if b['h'] >= target:
                return {'fill': fill, 'stop': stop, 'target': target, 'exit': max(o, target), 'exit_n': m, 'why': 'target'}
            if b['c'] < stop:
                if b['d'] == last_day and b['last']:
                    return {'fill': fill, 'stop': stop, 'target': target, 'exit': b['c'], 'exit_n': m, 'why': 'stop'}
                pend_exit = True
                continue
        elif b['l'] <= stop:
            return {'fill': fill, 'stop': stop, 'target': target, 'exit': min(o, stop), 'exit_n': m, 'why': 'stop'}
        if b['h'] >= target:
            return {'fill': fill, 'stop': stop, 'target': target, 'exit': max(o, target), 'exit_n': m, 'why': 'target'}
        if b['d'] == last_day and b['last']:
            return {'fill': fill, 'stop': stop, 'target': target, 'exit': b['c'], 'exit_n': m, 'why': 'time'}
    m = min(m, len(bars) - 1)
    return {'fill': fill, 'stop': stop, 'target': target, 'exit': bars[m]['c'], 'exit_n': m, 'why': 'data_end'}


def simulate(markets, start, end, version, cost_name, start_sar=1000.0, risk=0.01, max_pos=3, halt=0.05, allowed=None,
             gate=None):
    """halt: stop opening positions once mark-to-market equity is this far below its peak (owner rule,
    2026-12-03: applies to every simulated experiment). Open positions still run to their exits.
    The PTDP gate refuses new trades at a 5 % drawdown even when ``halt`` is 0.
    gate: a ``ptdp.Gate``; pass one with a ReportStore directory to keep every report."""
    gate = gate or G.new_gate()
    ptdp = {'reports': 0, 'permits': 0, 'rejected_by_method': 0, 'invalid_reports': 0, 'refused_at_fill': 0, 'errors': {}}
    p = params_for(version)
    slip, comm = COSTS[cost_name]
    cash = start_sar / SAR_PER_USD
    # timeline of (end_time, symbol, global index)
    events = []
    for s, m in markets.items():
        for n, b in enumerate(m.m15):
            if start <= b['d'] <= end:
                events.append((b['end'], s, n))
    events.sort()
    ctx_cache = {}
    positions = {}   # symbol -> dict
    pending = {}     # symbol -> signal (fill next bar)
    last_px = {}
    last_trade_day = {}
    trades, equity_curve, signals = [], [], 0
    peak, max_dd = cash, 0.0
    halted_on = None

    def equity():
        return cash + sum(pos['qty'] * last_px.get(s, pos['fill']) for s, pos in positions.items())

    for t, s, n in events:
        m = markets[s]
        b = m.m15[n]
        # 1) fill a pending entry at this bar's open
        if s in pending:
            sig = pending.pop(s)
            fill = b['o'] * (1 + slip)
            stop = sig['stop']
            if fill > stop and (fill - stop) / fill <= p['max_stop_pct'] and len(positions) < max_pos:
                eq = equity()
                try:
                    allowed_qty = sig['_permit'].redeem(s, fill, stop, sig['target'], b['et'].isoformat(),
                                                        G.account_state(eq, max(peak, eq), cash, halted_on))
                except G.PTDPError:
                    ptdp['refused_at_fill'] += 1
                    allowed_qty = 0.0
                qty = min(eq * risk / (fill - stop), allowed_qty)
                fee = comm(qty * fill)
                if qty * fill + fee > cash:
                    qty = max(0.0, (cash - comm(cash)) / fill)
                    fee = comm(qty * fill)
                if allowed_qty > 0 and qty * fill >= 1.0:
                    cash -= qty * fill + fee
                    positions[s] = {'qty': qty, 'fill': fill, 'stop': stop, 'target': sig['target'],
                                    'ptdp': sig['_permit'].report_sha256,
                                    'n_fill': n, 'd0': b['d'], 'fee_in': fee, 'pattern': sig['pattern']['pattern'],
                                    'zones': [z['kind'] + '/' + z['tf'] for z in sig['zones']], 'signal_t': sig['t'],
                                    'risk_pct': (fill - stop) / fill, 'confluence': sig['confluence']}
                    last_trade_day[s] = b['d']
        # 2) manage an open position on this bar
        if s in positions:
            pos = positions[s]
            sessions = [d for d in m.sessions if d >= pos['d0']][:p['max_hold_sessions']]
            px = None
            if True:
                o = b['o'] if n > pos['n_fill'] else pos['fill']
                if p.get('stop_on_close'):
                    # teacher rule (g#25823): the stop is activated by a 15m CLOSE below it; exit next open
                    if pos.get('exit_next'):
                        px, why = o * (1 - slip), 'stop'
                    elif b['h'] >= pos['target']:
                        px, why = max(o, pos['target']), 'target'
                    elif b['c'] < pos['stop']:
                        if b['d'] == sessions[-1] and b['last']:
                            px, why = b['c'] * (1 - slip), 'stop'
                        else:
                            pos['exit_next'] = True
                    elif b['d'] == sessions[-1] and b['last']:
                        px, why = b['c'] * (1 - slip), 'time'
                elif b['l'] <= pos['stop']:
                    px, why = min(o, pos['stop']) * (1 - slip), 'stop'
                elif b['h'] >= pos['target']:
                    px, why = max(o, pos['target']), 'target'
                elif b['d'] == sessions[-1] and b['last']:
                    px, why = b['c'] * (1 - slip), 'time'
            if px is not None:
                fee = comm(pos['qty'] * px)
                cash += pos['qty'] * px - fee
                pnl = pos['qty'] * (px - pos['fill']) - fee - pos['fee_in']
                r = (px - pos['fill']) / (pos['fill'] - pos['stop'])
                trades.append({'symbol': s, 'signal_t': pos['signal_t'], 'exit_t': b['et'].isoformat(), 'why': why,
                               'fill': round(pos['fill'], 4), 'stop': round(pos['stop'], 4), 'exit': round(px, 4),
                               'R_gross': round(r, 3), 'pnl_usd': round(pnl, 4), 'fees_usd': round(fee + pos['fee_in'], 4),
                               'notional_usd': round(pos['qty'] * pos['fill'], 2), 'risk_pct': round(pos['risk_pct'], 5),
                               'pattern': pos['pattern'], 'zones': pos['zones'], 'confluence': pos['confluence'],
                               'ptdp_report_sha256': pos['ptdp']})
                gate.record_outcome(pos['ptdp'], {'exit_t': b['et'].isoformat(), 'why': why, 'fill': pos['fill'],
                                                  'exit': px, 'R_gross': r, 'pnl_usd': pnl})
                del positions[s]
        last_px[s] = b['c']
        # 3) evaluate this closed bar for a new signal
        if s not in positions and s not in pending and not halted_on and (allowed is None or (s, b['d']) in allowed):
            key = (s, b['d'])
            if key not in ctx_cache:
                ctx_cache[key] = S.session_context(m, b['d'], p)
            ev = signal(m, ctx_cache[key], n, p, last_trade_day.get(s))
            if ev:
                signals += 1
                if len(positions) + len(pending) < max_pos:
                    # PTDP: report built and frozen on this close, before the next bar is read
                    eq_now = equity()
                    rep_ = G.report_for_signal(m, ctx_cache[key], ev, p, version, cost_name, eq_now, risk, cash)
                    rv = gate.submit(rep_, G.account_state(eq_now, max(peak, eq_now), cash, halted_on), now=b['end'].isoformat())
                    ptdp['reports'] += 1
                    if not rv.ok:
                        ptdp['invalid_reports'] += 1
                        for e in rv.errors:
                            k = e.split(':')[0]
                            ptdp['errors'][k] = ptdp['errors'].get(k, 0) + 1
                    elif rv.permit is None:
                        ptdp['rejected_by_method'] += 1
                    else:
                        ptdp['permits'] += 1
                        pending[s] = dict(ev, _permit=rv.permit)
        eq = equity()
        peak = max(peak, eq)
        max_dd = max(max_dd, 1 - eq / peak)
        if halt and not halted_on and 1 - eq / peak >= halt:
            halted_on = str(b['d'])
            pending.clear()
        if b['last']:
            equity_curve.append((str(b['d']), round(eq * SAR_PER_USD, 2)))
    final = equity() * SAR_PER_USD
    return {'version': version, 'cost': cost_name, 'start': str(start), 'end': str(end), 'signals': signals,
            'trades': trades, 'final_sar': round(final, 2), 'return_pct': round(final / start_sar - 1, 4),
            'max_drawdown_pct': round(max_dd, 4), 'halted_on': halted_on, 'halt': halt, 'equity_curve': equity_curve, 'params': p,
            'ptdp': dict(ptdp, chain_ok=gate.store.verify_chain())}


def summarize(res):
    tr = res['trades']
    rs = [t['R_gross'] for t in tr]
    n = len(rs)
    out = {k: res[k] for k in ('version', 'cost', 'start', 'end', 'signals', 'final_sar', 'return_pct', 'max_drawdown_pct')}
    out['ptdp'] = {k: v for k, v in res.get('ptdp', {}).items() if k != 'errors'}
    out['trades'] = n
    if n:
        wins = sum(1 for r in rs if r > 0)
        mean = statistics.mean(rs)
        sd = statistics.pstdev(rs) if n > 1 else 0
        out.update({'win_rate': round(wins / n, 3), 'mean_R': round(mean, 3),
                    'mean_R_95ci': [round(mean - 1.96 * sd / math.sqrt(n), 3), round(mean + 1.96 * sd / math.sqrt(n), 3)],
                    'total_fees_sar': round(sum(t['fees_usd'] for t in tr) * SAR_PER_USD, 2),
                    'exits': {w: sum(1 for t in tr if t['why'] == w) for w in ('stop', 'target', 'time', 'data_end')},
                    'by_pattern': {}})
        for t in tr:
            d = out['by_pattern'].setdefault(t['pattern'], [0, 0.0])
            d[0] += 1; d[1] = round(d[1] + t['R_gross'], 3)
    return out


def random_baseline(markets, res, reps=200, seed=7, same_day=False):
    """Matched random entries: same symbol, same stop %, same 2R target, random bar in the same
    period. Returns the distribution of mean gross R."""
    rng = random.Random(seed)
    p = res['params']
    start, end = date.fromisoformat(res['start']), date.fromisoformat(res['end'])
    pools = {s: [n for n, b in enumerate(m.m15) if start <= b['d'] <= end and not b['last']] for s, m in markets.items()}
    means = []
    for _ in range(reps):
        rs = []
        for t in res['trades']:
            m = markets[t['symbol']]
            if same_day:
                d = date.fromisoformat(t['signal_t'][:10])
                pool = [k for k in m.session_indices(d) if not m.m15[k]['last']]
                n = rng.choice(pool)
            else:
                n = rng.choice(pools[t['symbol']])
            fill = m.m15[n + 1]['o'] if n + 1 < len(m.m15) else None
            if fill is None:
                continue
            stop = fill * (1 - t['risk_pct'])
            x = run_trade(m, n + 1, stop, p['target_r'], p, fill)
            if x:
                rs.append((x['exit'] - x['fill']) / (x['fill'] - x['stop']))
        if rs:
            means.append(statistics.mean(rs))
    means.sort()
    return {'reps': len(means), 'median_mean_R': round(means[len(means) // 2], 3),
            'p05': round(means[int(0.05 * len(means))], 3), 'p95': round(means[int(0.95 * len(means))], 3)}


def buy_and_hold(markets, start, end, start_sar=1000.0):
    rets = []
    for s, m in markets.items():
        days = [b for b in m.days if start <= b['d'] <= end]
        prev = [b for b in m.days if b['d'] < start]
        if days and prev:
            rets.append(days[-1]['c'] / prev[-1]['c'] - 1)
    r = statistics.mean(rets)
    return {'equal_weight_return_pct': round(r, 4), 'final_sar': round(start_sar * (1 + r), 2)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--start'); ap.add_argument('--end'); ap.add_argument('--version', default='v1')
    ap.add_argument('--out'); ap.add_argument('--baseline', action='store_true')
    ap.add_argument('--halt', type=float, default=0.05, help='drawdown halt; 0 reproduces the round 1 backtest-mode tables')
    a = ap.parse_args()
    start, end = date.fromisoformat(a.start), date.fromisoformat(a.end)
    syms = sorted(x for x in os.listdir(ROOT) if x.isupper())
    markets = {s: S.Market(ROOT, s) for s in syms}
    os.makedirs(a.out, exist_ok=True)
    report = {'buy_and_hold': buy_and_hold(markets, start, end), 'runs': []}
    for cost in COSTS:
        tag = f'{a.version}_{cost}'
        res = simulate(markets, start, end, a.version, cost, halt=a.halt,
                       gate=G.new_gate(os.path.join(a.out, f'ptdp_{tag}')))
        with open(os.path.join(a.out, f'trades_{tag}.json'), 'w') as f:
            json.dump({k: v for k, v in res.items() if k != 'params'}, f, indent=1, default=str)
        sm = summarize(res)
        if a.baseline and cost == 'zero_commission' and res['trades']:
            sm['random_baseline'] = random_baseline(markets, res)
        report['runs'].append(sm)
        print(json.dumps(sm, ensure_ascii=False))
    report['params'] = params_for(a.version)
    with open(os.path.join(a.out, f'summary_{a.version}.json'), 'w') as f:
        json.dump(report, f, indent=1, default=str)
    print(json.dumps(report['buy_and_hold']))


if __name__ == '__main__':
    main()

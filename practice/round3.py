"""Round 3 (pre-registered, docs/practice/ROUND3_PROTOCOL.md): the method on US speculative stocks,
selected the way the teacher selects (today's top gainers), with the teacher's close-based stop.

    python -m practice.round3 gainers  --start D --end D            # causal top-gainer screen at 10:00 ET
    python -m practice.round3 select   --out DIR --seed N --start D --end D --n N
    python -m practice.round3 simulate --out DIR --start D --end D  # engine v2 / v3, 5 % halt
    python -m practice.round3 resolve  --out DIR                     # analyst sessions + engine on the same days

Data root: TRADINGLAB_SIP (the round 3 universe lives in its own directory, never committed).
Screen (g#2121, g#5464): at 10:00 ET, rank the universe by (close of the 09:45-10:00 bar / previous
daily close - 1). The top K (default 5) with a positive change are "today's top gainers". Only data
closed by 10:00 is used. Analyst sessions take the day's #1.
Trades: one per session; fill next 15m open; stop is activated by a 15m CLOSE below it and exits at the
next open (g#25823); target 2R checked intrabar; exit at the close of the 3rd following session at
the latest. Outcomes after the session close are sealed until resolve.
"""
import argparse, hashlib, json, os, random
from datetime import date, time

from . import simulate as SIM
from . import strategy as S

ROOT = SIM.ROOT
HOLD_AFTER = 3
TOP_K = 5
SCREEN_END = time(10, 0)


def load(root=ROOT):
    syms = sorted(s for s in os.listdir(root) if os.path.isdir(os.path.join(root, s)) and s != 'SPY')
    return {s: S.Market(root, s) for s in syms}


def screen_day(mk, d, k=TOP_K):
    rows = []
    for s, m in mk.items():
        idx = m.session_indices(d)
        prev = [x for x in m.days if x['d'] < d]
        if not idx or not prev:
            continue
        cut = [n for n in idx if m.m15[n]['end'].time() <= SCREEN_END]
        if not cut:
            continue
        ch = m.m15[cut[-1]]['c'] / prev[-1]['c'] - 1
        if ch > 0:
            rows.append((ch, s))
    return [s for ch, s in sorted(rows, reverse=True)[:k]]


def gainers(mk, start, end, k=TOP_K):
    days = sorted({d for m in mk.values() for d in m.sessions if start <= d <= end})
    return {str(d): screen_day(mk, d, k) for d in days}


def select(out, seed, start, end, n):
    mk = load()
    days = sorted({d for m in mk.values() for d in m.sessions if start <= d <= end})
    days = days[:len(days) - HOLD_AFTER] if end >= max(d for m in mk.values() for d in m.sessions) else days
    rng = random.Random(seed)
    picks = []
    for d in sorted(rng.sample(days, n)):
        top = screen_day(mk, d, 1)
        if top:
            picks.append({'date': str(d), 'symbol': top[0]})
    blob = {'rule': __doc__, 'seed': seed, 'start': str(start), 'end': str(end), 'eligible_dates': len(days), 'picked': picks}
    raw = json.dumps(blob, indent=1, sort_keys=True)
    blob['sha256'] = hashlib.sha256(raw.encode()).hexdigest()
    os.makedirs(out, exist_ok=True)
    json.dump(blob, open(os.path.join(out, 'selection.json'), 'w'), indent=1)
    print(blob['sha256'], len(picks))


def _resolve_close(m, n_fill, stop, fill, r_mult, after_n=None, exit_next=False):
    """Close-based stop (exit next open after a 15m close below), 2R target intrabar, time exit at the
    close of the HOLD_AFTER-th later session."""
    target = fill + r_mult * (fill - stop)
    d0 = m.m15[n_fill]['d']
    last_day = [d for d in m.sessions if d >= d0][:1 + HOLD_AFTER][-1]
    start = n_fill if after_n is None else after_n + 1
    for k in range(start, len(m.m15)):
        b = m.m15[k]
        o = b['o'] if k > n_fill else fill
        if exit_next:
            return o, 'stop', k
        if b['d'] > last_day:
            return m.m15[k - 1]['c'], 'time', k - 1
        if b['h'] >= target:
            return max(o, target), 'target', k
        if b['c'] < stop:
            if b['d'] == last_day and b['last']:
                return b['c'], 'stop', k
            exit_next = True
            continue
        if b['d'] == last_day and b['last']:
            return b['c'], 'time', k
    return m.m15[-1]['c'], 'data_end', len(m.m15) - 1


def engine_trade(m, d, version):
    p = SIM.params_for(version)
    ctx = S.session_context(m, d, p)
    for n in m.session_indices(d):
        ev = SIM.signal(m, ctx, n, p, None)
        if ev and n + 1 < len(m.m15):
            fill = m.m15[n + 1]['o']
            if fill <= ev['stop'] or (fill - ev['stop']) / fill > p['max_stop_pct']:
                continue
            px, why, k = _resolve_close(m, n + 1, ev['stop'], fill, p['target_r'])
            return {'signal_t': ev['t'], 'fill': fill, 'stop': ev['stop'], 'exit': px, 'why': why,
                    'R': (px - fill) / (fill - ev['stop']), 'pattern': ev['pattern']['pattern']}
    return None


def resolve(out):
    sel = json.load(open(os.path.join(out, 'selection.json')))
    rows = []
    for pk in sel['picked']:
        d = date.fromisoformat(pk['date']); m = S.Market(ROOT, pk['symbol'])
        sd = os.path.join(out, f"{pk['symbol']}_{pk['date']}")
        row = {'date': pk['date'], 'symbol': pk['symbol'], 'analyst': None}
        if os.path.exists(os.path.join(sd, 'state.json')):
            st = json.load(open(os.path.join(sd, 'state.json')))
            row['completed'] = st['cursor'] >= st['last'] or st.get('passed', False)
            if st.get('aclosed'):
                t = st['aclosed'][0]
                row['analyst'] = {'fill': t['fill'], 'stop': t['stop'], 'exit': t['exit'], 'why': t['why'], 'R': t['R'], 'sealed': False}
            elif st.get('apos') and not st['apos'].get('pending'):
                ap = st['apos']
                px, why, k = _resolve_close(m, ap['fill_n'], ap['stop'], ap['fill'], ap['r_mult'], after_n=st['cursor'],
                                            exit_next=bool(ap.get('exit_next')))
                row['analyst'] = {'fill': ap['fill'], 'stop': ap['stop'], 'exit': px, 'why': why,
                                  'R': (px - ap['fill']) / (ap['fill'] - ap['stop']), 'sealed': True}
            elif st.get('apos') and st['apos'].get('pending'):
                n = st['cursor'] + 1; ap = st['apos']; fill = m.m15[n]['o']
                if fill > ap['stop'] and (fill - ap['stop']) / fill <= 0.03:
                    px, why, k = _resolve_close(m, n, ap['stop'], fill, ap['r_mult'])
                    row['analyst'] = {'fill': fill, 'stop': ap['stop'], 'exit': px, 'why': why,
                                      'R': (px - fill) / (fill - ap['stop']), 'sealed': True}
        for v in ('v2', 'v3'):
            row[v] = engine_trade(m, d, v)
        rows.append(row)
    json.dump(rows, open(os.path.join(out, 'results.json'), 'w'), indent=1, default=str)
    return rows


def simulate(out, start, end):
    mk = load()
    g = gainers(mk, start, end)
    allowed = {(s, date.fromisoformat(d)) for d, ss in g.items() for s in ss}
    res = {}
    for name, version, gate in (('v3_gainers', 'v3', allowed), ('v2_gainers', 'v2', allowed), ('v2_all', 'v2', None)):
        r = SIM.simulate(mk, start, end, version, 'zero_commission', allowed=gate)
        base = {'period': SIM.random_baseline(mk, r), 'same_day': SIM.random_baseline(mk, r, same_day=True)} if r['trades'] else None
        res[name] = {'summary': SIM.summarize(r), 'final_sar': r['final_sar'], 'halted_on': r['halted_on'],
                     'max_dd': r['max_drawdown_pct'], 'random_baseline': base, 'trades': r['trades']}
        nohalt = SIM.simulate(mk, start, end, version, 'zero_commission', allowed=gate, halt=0)
        res[name]['no_halt'] = {'summary': SIM.summarize(nohalt), 'final_sar': nohalt['final_sar'],
                                'max_dd': nohalt['max_drawdown_pct'],
                                'random_baseline': {'period': SIM.random_baseline(mk, nohalt), 'same_day': SIM.random_baseline(mk, nohalt, same_day=True)} if nohalt['trades'] else None,
                                'trades': nohalt['trades']}
    os.makedirs(out, exist_ok=True)
    json.dump({'start': str(start), 'end': str(end), 'gainers': g, 'runs': res}, open(os.path.join(out, 'sim.json'), 'w'), indent=1, default=str)
    for k, v in res.items():
        print(k, json.dumps(v['summary']), v['final_sar'], v['halted_on'], '| no halt:', json.dumps(v['no_halt']['summary']), v['no_halt']['final_sar'])


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('cmd'); ap.add_argument('--out'); ap.add_argument('--seed', type=int, default=0)
    ap.add_argument('--start'); ap.add_argument('--end'); ap.add_argument('--n', type=int, default=30)
    a = ap.parse_args()
    st = date.fromisoformat(a.start) if a.start else None; en = date.fromisoformat(a.end) if a.end else None
    if a.cmd == 'gainers':
        print(json.dumps(gainers(load(), st, en), indent=1))
    elif a.cmd == 'select':
        select(a.out, a.seed, st, en, a.n)
    elif a.cmd == 'simulate':
        simulate(a.out, st, en)
    else:
        print(json.dumps(resolve(a.out), indent=1, default=str))

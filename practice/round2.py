"""Round 2: 30 blind analyst sessions (pre-registered) and their sealed resolution.

    python -m practice.round2 select  --out DIR --seed N      # pre-register 30 symbol-days
    python -m practice.round2 resolve --out DIR               # after ALL sessions: analyst + engine v1/v2

Selection: Period A sessions 2026-07-01..2026-09-24 (holds end before October), minus the four demo
dates and the three sessions after each. One symbol per date (22 correlated large caps: two symbols on
one date would leak market direction), chosen at random among symbols whose previous close sat near an
engine buyer zone. That filter is itself a hint that a zone is nearby; zones are not shown.
Trades: one per session; fill next 15m open; stop first when stop and target share a bar; exit at the
close of the 3rd following session at the latest (HOLD_AFTER). Outcomes after the session close are
sealed until resolve.
"""
import argparse, hashlib, json, os, random
from datetime import date
from . import strategy as S
from . import simulate as SIM
from .select_sessions import SYMS

ROOT = os.path.expanduser('~/TradingLab_Data/alpaca_sip')
START, END = date(2026, 7, 1), date(2026, 9, 24)
DEMO = [date(2026, 7, 7), date(2026, 9, 4), date(2026, 9, 15), date(2026, 9, 28)]
HOLD_AFTER = 3
N = 30


def select(out, seed):
    mk = {s: S.Market(ROOT, s) for s in SYMS}
    days = sorted({d for m in mk.values() for d in m.sessions if START <= d <= END})
    ban = set()
    for d in DEMO:
        later = [x for x in days if x >= d][:1 + HOLD_AFTER]
        ban.update(later)
    days = [d for d in days if d not in ban]
    rng = random.Random(seed)
    picks = []
    for d in sorted(rng.sample(days, len(days))):
        c = []
        for s, m in mk.items():
            if d not in m.sessions:
                continue
            ctx = S.session_context(m, d)
            pc = ctx['prev_close']
            if any(z['lo'] * 0.995 <= pc <= z['hi'] * 1.02 for z in ctx['buy']):
                c.append(s)
        if c:
            picks.append({'date': str(d), 'symbol': rng.choice(sorted(c)), 'n_candidates': len(c)})
    picks = sorted(rng.sample(picks, N), key=lambda x: x['date'])
    blob = {'rule': __doc__, 'seed': seed, 'eligible_dates': len(days), 'picked': picks}
    raw = json.dumps(blob, indent=1, sort_keys=True)
    blob['sha256'] = hashlib.sha256(raw.encode()).hexdigest()
    os.makedirs(out, exist_ok=True)
    json.dump(blob, open(os.path.join(out, 'selection.json'), 'w'), indent=1)
    print(blob['sha256'], len(picks))


def _resolve_from(m, n_fill, stop, fill, r_mult, after_n=None):
    """Walk bars from after_n (exclusive) or n_fill, to the close of the HOLD_AFTER-th later session."""
    target = fill + r_mult * (fill - stop)
    d0 = m.m15[n_fill]['d']
    last_day = [d for d in m.sessions if d >= d0][:1 + HOLD_AFTER][-1]
    start = n_fill if after_n is None else after_n + 1
    for k in range(start, len(m.m15)):
        b = m.m15[k]
        if b['d'] > last_day:
            break
        o = b['o'] if k > n_fill else fill
        if b['l'] <= stop:
            return min(o, stop), 'stop', k
        if b['h'] >= target:
            return max(o, target), 'target', k
        if b['d'] == last_day and b['last']:
            return b['c'], 'time', k
    return m.m15[k - 1]['c'], 'data_end', k - 1


def engine_trade(m, d, version):
    p = SIM.params_for(version)
    ctx = S.session_context(m, d, p)
    for n in m.session_indices(d):
        ev = SIM.signal(m, ctx, n, p, None)
        if ev and n + 1 < len(m.m15):
            fill = m.m15[n + 1]['o']
            if fill <= ev['stop'] or (fill - ev['stop']) / fill > p['max_stop_pct']:
                continue
            px, why, k = _resolve_from(m, n + 1, ev['stop'], fill, p['target_r'])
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
            row['completed'] = st['cursor'] >= st['last']
            if st.get('aclosed'):
                t = st['aclosed'][0]
                row['analyst'] = {'fill': t['fill'], 'stop': t['stop'], 'exit': t['exit'], 'why': t['why'], 'R': t['R'], 'sealed': False}
            elif st.get('apos') and not st['apos'].get('pending'):
                ap = st['apos']
                px, why, k = _resolve_from(m, ap['fill_n'], ap['stop'], ap['fill'], ap['r_mult'], after_n=st['cursor'])
                row['analyst'] = {'fill': ap['fill'], 'stop': ap['stop'], 'exit': px, 'why': why,
                                  'R': (px - ap['fill']) / (ap['fill'] - ap['stop']), 'sealed': True}
            elif st.get('apos') and st['apos'].get('pending'):
                # signal on the session's last bar: fill at the next session's open
                n = st['last'] + 1; ap = st['apos']; fill = m.m15[n]['o']
                if fill > ap['stop'] and (fill - ap['stop']) / fill <= 0.03:
                    px, why, k = _resolve_from(m, n, ap['stop'], fill, ap['r_mult'])
                    row['analyst'] = {'fill': fill, 'stop': ap['stop'], 'exit': px, 'why': why,
                                      'R': (px - fill) / (fill - ap['stop']), 'sealed': True}
        for v in ('v1', 'v2'):
            row[v] = engine_trade(m, d, v)
        rows.append(row)
    json.dump(rows, open(os.path.join(out, 'results.json'), 'w'), indent=1, default=str)
    return rows


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('cmd'); ap.add_argument('--out'); ap.add_argument('--seed', type=int, default=0)
    a = ap.parse_args()
    select(a.out, a.seed) if a.cmd == 'select' else print(json.dumps(resolve(a.out), indent=1, default=str))

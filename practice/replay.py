"""Bar-by-bar replay CLI for the practical demonstration.

    python -m practice.replay init  --symbol AAPL --date 2026-07-14 --out DIR
    python -m practice.replay step  --out DIR [--until-event] [--max N]
    python -m practice.replay note  --out DIR --text "my reading..."
    python -m practice.replay view  --out DIR --tf 5m|15m|60m|daily|weekly --bars N

The cursor only moves forward. Each step reveals ONE closed 15m bar, evaluates it with the shared
strategy, and appends a hash-chained journal entry (with the latest bar time seen) BEFORE the next
bar can be revealed. Charts are rendered from arrays cut at the cursor.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import date

from . import engine as E
from . import strategy as S

ROOT = os.environ.get('TRADINGLAB_SIP', os.path.expanduser('~/TradingLab_Data/alpaca_sip'))


def _load_state(out):
    with open(os.path.join(out, 'state.json')) as f:
        return json.load(f)


def _save_state(out, st):
    with open(os.path.join(out, 'state.json'), 'w') as f:
        json.dump(st, f, ensure_ascii=False, indent=1, default=str)


def _journal(out, st, entry):
    entry['prev_hash'] = st.get('last_hash', '')
    raw = json.dumps(entry, ensure_ascii=False, sort_keys=True, default=str)
    h = hashlib.sha256(raw.encode()).hexdigest()
    entry['hash'] = h
    with open(os.path.join(out, 'journal.jsonl'), 'a') as f:
        f.write(json.dumps(entry, ensure_ascii=False, default=str) + '\n')
    st['last_hash'] = h


def _zone_label(z):
    return f"{z['tf']} {z['kind']} {z['lo']:.2f}-{z['hi']:.2f}"


def narrate(ev, new_zones):
    """Arabic reading in the teacher's spoken style (style guide v1)."""
    parts = []
    t = ev['t'][11:16]
    for z in new_zones:
        parts.append(f"لاحظ، عاد السعر الآن إلى {z['ar']} على الفاصل ال{'يومي' if z['tf'] == 'daily' else 'أسبوعي'} "
                     f"({z['lo']:.2f} – {z['hi']:.2f}). هذه منطقة صالحة للشراء، لكنها لا تعطينا دخولا مباشرا.")
    if ev['labels']:
        parts.append(f"شمعة الساعة {t}: " + '، '.join(ev['labels']) + '.')
    for pt in ev['patterns']:
        parts.append(f"اكتمل نموذج: {E.PAT_AR[pt['pattern']]}" + (f" ({pt['detail']})" if pt['detail'] else '') +
                     f"، أدنى نقطة بينهما {pt['stop_ref']:.2f} وقف الخسارة.")
    if len(ev['patterns']) + len(ev['zones']) >= 3 and ev['patterns']:
        parts.append('النظرة الشمولية: أكثر من دليل في نفس المكان، وهذا يقوي النموذج.')
    if ev['decision'] == 'ENTER':
        parts.append(f"إذن الدخول: الشراء عند افتتاح الشمعة التالية، الوقف {ev['stop']:.2f} "
                     f"({ev['risk_pct']:.2%})، الهدف {ev['target']:.2f} (ضعفي المخاطرة).")
    elif ev['decision'] == 'NO_ENTER':
        parts.append('لا دخول: ' + '؛ '.join(r[1] for r in ev['reasons']))
    elif ev['zones'] and not ev['patterns'] and not new_zones:
        parts.append('ما زلنا داخل المنطقة، ننتظر نموذجا داعما للصعود.')
    return ' '.join(parts) if parts else 'لا جديد.'


def cmd_init(a):
    os.makedirs(a.out, exist_ok=True)
    d = date.fromisoformat(a.date)
    mkt = S.Market(ROOT, a.symbol)
    idx = mkt.session_indices(d)
    if not idx:
        raise SystemExit('no session')
    ctx = S.session_context(mkt, d)
    st = {'symbol': a.symbol, 'date': a.date, 'cursor': idx[0] - 1, 'first': idx[0], 'last': idx[-1],
          'seen_zones': [], 'position': None, 'closed': [], 'last_trade_day': None, 'extend_sessions': a.hold,
          'blind': bool(a.blind), 'order': None, 'apos': None, 'stop_mode': a.stop_mode}
    _save_state(a.out, st)
    if st['blind']:
        _journal(a.out, st, {'kind': 'context', 'session': a.date, 'symbol': a.symbol, 'blind': True,
                             'latest_data_time': str(mkt.days_before(d)[-1]['d']), 'prev_close': ctx['prev_close']})
        _save_state(a.out, st)
        _views(a.out, mkt, st, ctx, ['weekly', 'daily'])
        print(json.dumps({'prev_close': ctx['prev_close']}))
        return
    _journal(a.out, st, {'kind': 'context', 'session': a.date, 'symbol': a.symbol,
                         'latest_data_time': str(mkt.days_before(d)[-1]['d']),
                         'trend': ctx['trend'], 'prev_close': ctx['prev_close'],
                         'buy_zones': [_zone_label(z) + ' ' + z['ar'] for z in ctx['buy']],
                         'sell_zones': [f"{z['kind']} {z['lo']:.2f}-{z['hi']:.2f}" for z in ctx['sell']]})
    _save_state(a.out, st)
    _views(a.out, mkt, st, ctx, ['weekly', 'daily'])
    print(json.dumps({'trend': ctx['trend'], 'prev_close': ctx['prev_close'],
                      'buy_zones_near': [_zone_label(z) for z in ctx['buy'] if z['lo'] <= ctx['prev_close'] * 1.06 and z['hi'] >= ctx['prev_close'] * 0.94],
                      'sell_above': sorted({round(z['lo'], 2) for z in ctx['sell'] if z['lo'] > ctx['prev_close']})[:4]}, ensure_ascii=False, indent=1))


def _views(out, mkt, st, ctx, tfs, nbars=None):
    from .render import render
    d = date.fromisoformat(st['date'])
    cur = st['cursor']
    tag = f"c{cur - st['first'] + 1:03d}"
    paths = []
    near = [z for z in ctx['buy'] if ctx['prev_close'] and z['hi'] >= ctx['prev_close'] * 0.9]
    zones = [{'lo': z['lo'], 'hi': z['hi'], 'side': 'buy', 'label': f"{z['tf']} {z['kind']}"} for z in near]
    zones += [{'lo': z['lo'], 'hi': z['hi'], 'side': 'sell', 'label': f"sell {z['kind']}"} for z in ctx['sell']
              if ctx['prev_close'] and z['lo'] <= ctx['prev_close'] * 1.12]
    lines = []
    if st.get('blind'):
        zones = []
        ap = st.get('apos')
        if ap and not ap.get('pending'):
            lines = [{'y': ap['fill'], 'label': 'entry', 'color': (30, 30, 200)},
                     {'y': ap['stop'], 'label': 'stop', 'color': (200, 30, 30)},
                     {'y': ap['target'], 'label': 'target', 'color': (20, 140, 60)}]
    pos = None if st.get('blind') else st.get('position')
    if pos and pos.get('pending'):
        lines = [{'y': pos['stop'], 'label': 'stop (pending)', 'color': (200, 30, 30)}]
    if pos and not pos.get('pending'):
        lines = [{'y': pos['fill'], 'label': 'entry', 'color': (30, 30, 200)},
                 {'y': pos['stop'], 'label': 'stop', 'color': (200, 30, 30)},
                 {'y': pos['target'], 'label': 'target', 'color': (20, 140, 60)}]
    for tf in tfs:
        p = os.path.join(out, f'{tag}_{tf}.png')
        if tf == 'daily':
            bars = mkt.days_before(d)[-(nbars or 90):]
            render(bars, p, f"{mkt.symbol} DAILY (closed bars before {d}) - zones known at the open", zones, lines)
        elif tf == 'weekly':
            bars = E.weekly_from_daily(mkt.days_before(d))[:-1][-(nbars or 40):]
            render(bars, p, f"{mkt.symbol} WEEKLY (completed weeks only)", zones, lines)
        elif tf in ('15m', '60m'):
            if cur < st['first']:
                continue
            bars = mkt.ltf_upto(cur)
            if tf == '60m':
                bars = E.aggregate(bars, 4)[-(nbars or 40):]
            else:
                bars = bars[-(nbars or 52):]
            render(bars, p, f"{mkt.symbol} {tf} up to {mkt.m15[cur]['end'].strftime('%Y-%m-%d %H:%M')} ET (cursor)", zones, lines)
        elif tf == '5m':
            if cur < st['first']:
                continue
            bars = mkt.m5_upto(mkt.m15[cur]['end'])[-(nbars or 60):]
            render(bars, p, f"{mkt.symbol} 5m up to {mkt.m15[cur]['end'].strftime('%Y-%m-%d %H:%M')} ET (cursor)", zones, lines)
        paths.append(p)
    print('rendered:', *paths)
    return paths


def _manage(mkt, st, n):
    """Fill a pending entry at this bar's open and check stop/target on this bar."""
    b = mkt.m15[n]
    pos = st.get('position')
    msgs = []
    if pos and pos.get('pending'):
        fill = b['o']
        risk = (fill - pos['stop']) / fill
        if fill <= pos['stop'] or risk > E.PARAMS['max_stop_pct']:
            msgs.append(f"ألغي الدخول: الافتتاح {fill:.2f} جعل الوقف غير صالح ({risk:.2%}).")
            st['position'] = None
            return msgs
        pos.update({'pending': False, 'fill': fill, 'fill_t': b['et'].isoformat(),
                    'target': fill + E.PARAMS['target_r'] * (fill - pos['stop'])})
        msgs.append(f"تم الشراء عند الافتتاح {fill:.2f}، الوقف {pos['stop']:.2f}، الهدف {pos['target']:.2f}.")
    if pos and not pos.get('pending'):
        exit_px = None
        if b['l'] <= pos['stop']:
            exit_px = min(b['o'], pos['stop']); why = 'ضرب وقف الخسارة'
        elif b['h'] >= pos['target']:
            exit_px = max(b['o'], pos['target']); why = 'تحقق الهدف'
        if exit_px is not None:
            r = (exit_px - pos['fill']) / (pos['fill'] - pos['stop'])
            msgs.append(f"{why} عند {exit_px:.2f} ({r:+.2f}R).")
            st['closed'].append({**pos, 'exit': exit_px, 'exit_t': b['et'].isoformat(), 'why': why, 'R': r})
            st['position'] = None
    return msgs


def cmd_step(a):
    st = _load_state(a.out)
    if st.get('blind'):
        return blind_step(a, st)
    mkt = S.Market(ROOT, st['symbol'])
    d0 = date.fromisoformat(st['date'])
    ctx = S.session_context(mkt, d0)
    steps = 0
    while steps < a.max:
        n = st['cursor'] + 1
        sess_end = st['last']
        if (st.get('position') or st.get('analyst_open')) and n > sess_end:
            # keep revealing the following sessions while a trade is open (up to extend_sessions)
            future_days = [x for x in mkt.sessions if x > d0][:st['extend_sessions']]
            if future_days:
                sess_end = mkt.session_indices(future_days[-1])[-1]
        if n > sess_end:
            print('END OF REPLAY'); break
        st['cursor'] = n
        steps += 1
        b = mkt.m15[n]
        msgs = _manage(mkt, st, n)
        if b['d'] == d0:
            ev = S.evaluate_bar(mkt, ctx, n, last_trade_day=d0 if (st['closed'] or st.get('position')) else None)
        else:
            ev = {'t': b['et'].isoformat(), 'labels': [], 'patterns': [], 'zones': [], 'decision': 'HOLD', 'reasons': []}
        new = [z for z in ev['zones'] if _zone_label(z) not in st['seen_zones']]
        st['seen_zones'] += [_zone_label(z) for z in new]
        if ev['decision'] == 'ENTER' and not st.get('position'):
            st['position'] = {'pending': True, 'stop': ev['stop'], 'signal_t': ev['t'],
                              'pattern': ev['pattern']['pattern'], 'zones': [_zone_label(z) for z in ev['zones']]}
        elif ev['decision'] == 'ENTER':
            ev['decision'] = 'IN_TRADE'
        text = narrate(ev, new) if b['d'] == d0 else 'جلسة لاحقة: الصفقة مفتوحة، نتابع الوقف والهدف.'
        if msgs:
            text = ' '.join(msgs) + ' ' + text
        entry = {'kind': 'bar', 'cursor': n - st['first'] + 1, 'bar_time': ev['t'], 'latest_data_time': b['end'].isoformat(),
                 'ohlcv': [b['o'], b['h'], b['l'], b['c'], b['v']], 'decision': ev['decision'],
                 'patterns': [x['pattern'] for x in ev.get('patterns', [])], 'zones': [_zone_label(z) for z in ev.get('zones', [])],
                 'reading_ar': text, 'reasons_en': [r[0] for r in ev.get('reasons', [])]}
        for k in ('stop', 'target', 'risk_pct', 'seller_wall'):
            if k in ev:
                entry[k] = ev[k]
        _journal(a.out, st, entry)
        _save_state(a.out, st)
        print(f"[{entry['cursor']:03d}] {ev['t'][5:16]} O{b['o']:.2f} H{b['h']:.2f} L{b['l']:.2f} C{b['c']:.2f} V{b['v']:,} | {ev['decision']} | {text}")
        event = new or ev.get('patterns') or msgs or ev['decision'] in ('ENTER', 'NO_ENTER')
        if a.until_event and event:
            _views(a.out, mkt, st, ctx, ['15m', '5m'])
            break


def _last_entry(out):
    with open(os.path.join(out, 'journal.jsonl')) as f:
        lines = f.read().splitlines()
    return json.loads(lines[-1])


def blind_step(a, st):
    """Analyst-only replay: no engine output. Refuses to reveal a bar unless the latest journal entry is
    an analyst decision taken at the current cursor (record-before-advance). Shows nothing after the
    session ends; an open analyst trade is resolved later, sealed, by practice.round2."""
    last = _last_entry(a.out)
    if st.get('passed'):
        raise SystemExit('REFUSED: session passed (ended with no trade)')
    if last.get('kind') != 'decision' or last.get('cursor') != st['cursor'] - st['first'] + 1:
        raise SystemExit('REFUSED: record a decision at this cursor first (replay decide ...)')
    mkt = S.Market(ROOT, st['symbol'])
    d0 = date.fromisoformat(st['date'])
    ctx = S.session_context(mkt, d0)
    steps = 0
    while steps < a.max:
        n = st['cursor'] + 1
        if n > st['last']:
            print('END OF SESSION (outcome of any open trade is sealed)'); break
        st['cursor'] = n; steps += 1
        b = mkt.m15[n]
        msgs = []
        o = st.get('order')
        ap = st.get('apos')
        if ap and ap.get('pending'):
            fill = b['o']
            if fill <= ap['stop'] or (fill - ap['stop']) / fill > E.PARAMS['max_stop_pct']:
                msgs.append(f'entry cancelled at open {fill:.2f}'); st['apos'] = None; ap = None
            else:
                ap.update({'pending': False, 'fill': fill, 'fill_n': n, 'target': fill + ap['r_mult'] * (fill - ap['stop'])})
                msgs.append(f"FILLED {fill:.2f} stop {ap['stop']:.2f} target {ap['target']:.2f}")
        if ap and not ap.get('pending') and st.get('exit_req'):
            ex = b['o']; r = (ex - ap['fill']) / (ap['fill'] - ap['stop'])
            st.setdefault('aclosed', []).append({**ap, 'exit': ex, 'exit_n': n, 'why': 'analyst_exit', 'R': r})
            st['apos'] = None; ap = None; st['exit_req'] = None; msgs.append(f'EXIT analyst {ex:.2f} ({r:+.2f}R)')
        if ap and not ap.get('pending'):
            ex = None
            if st.get('stop_mode') == 'close':
                # teacher rule (g#25823): a 15m CLOSE below the stop activates it; exit at the next open
                if ap.get('exit_next'):
                    ex = b['o']; why = 'stop'
                elif b['h'] >= ap['target']:
                    ex = max(b['o'], ap['target']); why = 'target'
                elif b['c'] < ap['stop']:
                    ap['exit_next'] = True; msgs.append('closed below stop: exit next open')
            elif b['l'] <= ap['stop']:
                ex = min(b['o'], ap['stop']); why = 'stop'
            elif b['h'] >= ap['target']:
                ex = max(b['o'], ap['target']); why = 'target'
            if ex is not None:
                r = (ex - ap['fill']) / (ap['fill'] - ap['stop'])
                st.setdefault('aclosed', []).append({**ap, 'exit': ex, 'exit_n': n, 'why': why, 'R': r})
                st['apos'] = None; msgs.append(f'EXIT {why} {ex:.2f} ({r:+.2f}R)')
        trig = False
        if o and not st.get('apos') and not st.get('aclosed') and (b['c'] if st.get('stop_mode') == 'close' else b['l']) < o['stop'] + (0 if st.get('stop_mode') == 'close' else 1e-12):
            st['order'] = None; o = None; msgs.append('order void: stop traded before trigger (pattern failed)')
        if o and not st.get('apos') and not st.get('aclosed'):
            if b['c'] > o['above']:
                st['apos'] = {'pending': True, 'stop': o['stop'], 'r_mult': o['r'], 'signal_n': n, 'why': o['why']}
                st['order'] = None; trig = True; msgs.append(f"TRIGGER close {b['c']:.2f} > {o['above']:.2f}: buy next open")
            elif o.get('until') and n - st['first'] + 1 >= o['until']:
                st['order'] = None; msgs.append('order expired')
        cur = n - st['first'] + 1
        _journal(a.out, st, {'kind': 'bar', 'cursor': cur, 'bar_time': b['et'].isoformat(), 'latest_data_time': b['end'].isoformat(),
                             'ohlcv': [b['o'], b['h'], b['l'], b['c'], b['v']], 'events': msgs})
        _save_state(a.out, st)
        print(f"[{cur:03d}] {b['et'].strftime('%H:%M')} O{b['o']:.2f} H{b['h']:.2f} L{b['l']:.2f} C{b['c']:.2f} V{b['v']:,} {' | '.join(msgs)}")
        if trig or msgs:
            break
    _views(a.out, mkt, st, ctx, ['15m', '5m'])


def cmd_decide(a):
    """Record an analyst decision at the current cursor: wait, standing order, cancel, or exit."""
    st = _load_state(a.out)
    cur = st['cursor'] - st['first'] + 1
    entry = {'kind': 'decision', 'cursor': cur, 'action': a.action, 'text': a.text}
    if a.action == 'order':
        st['order'] = {'above': a.above, 'stop': a.stop, 'r': a.r, 'until': a.until, 'why': a.text}
        entry.update(st['order'])
    elif a.action == 'cancel':
        st['order'] = None
        if st.get('apos') and st['apos'].get('pending'):
            st['apos'] = None
    elif a.action == 'buy_next_open':
        if st.get('apos') or st.get('aclosed'):
            raise SystemExit('one trade per session')
        st['apos'] = {'pending': True, 'stop': a.stop, 'r_mult': a.r, 'signal_n': st['cursor'], 'why': a.text}
        st['order'] = None
        entry.update({'stop': a.stop, 'r': a.r})
    elif a.action == 'exit_next_open':
        entry['note'] = 'analyst exit at next open'
        st['exit_req'] = cur
    elif a.action == 'pass':
        # round 3: end the session with no trade; no further bar can be revealed
        if st.get('apos') or st.get('order'):
            raise SystemExit('cannot pass with an open position or standing order')
        st['passed'] = True
    _journal(a.out, st, entry)
    _save_state(a.out, st)
    print('decision recorded at cursor', cur, a.action)


def cmd_note(a):
    st = _load_state(a.out)
    if a.analyst_open is not None:
        st['analyst_open'] = a.analyst_open == 'yes'
    _journal(a.out, st, {'kind': 'analyst_note', 'cursor': st['cursor'] - st['first'] + 1, 'text': a.text})
    _save_state(a.out, st)
    print('noted at cursor', st['cursor'] - st['first'] + 1)


def cmd_view(a):
    st = _load_state(a.out)
    mkt = S.Market(ROOT, st['symbol'])
    ctx = S.session_context(mkt, date.fromisoformat(st['date']))
    _views(a.out, mkt, st, ctx, [a.tf], a.bars)


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest='cmd', required=True)
    i = sp.add_parser('init'); i.add_argument('--symbol'); i.add_argument('--date'); i.add_argument('--out'); i.add_argument('--hold', type=int, default=3); i.add_argument('--blind', action='store_true'); i.add_argument('--stop-mode', choices=['touch', 'close'], default='touch')
    s = sp.add_parser('step'); s.add_argument('--out'); s.add_argument('--until-event', action='store_true'); s.add_argument('--max', type=int, default=1)
    n = sp.add_parser('note'); n.add_argument('--out'); n.add_argument('--text'); n.add_argument('--analyst-open', choices=['yes', 'no'], default=None)
    dd = sp.add_parser('decide'); dd.add_argument('--out'); dd.add_argument('--action', choices=['wait', 'order', 'cancel', 'exit_next_open', 'buy_next_open', 'pass'], required=True)
    dd.add_argument('--text', required=True); dd.add_argument('--above', type=float); dd.add_argument('--stop', type=float)
    dd.add_argument('--r', type=float, default=2.0); dd.add_argument('--until', type=int)
    v = sp.add_parser('view'); v.add_argument('--out'); v.add_argument('--tf'); v.add_argument('--bars', type=int, default=None)
    a = ap.parse_args()
    {'init': cmd_init, 'step': cmd_step, 'note': cmd_note, 'view': cmd_view, 'decide': cmd_decide}[a.cmd](a)


if __name__ == '__main__':
    main()

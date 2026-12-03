"""One decision function shared by the bar-by-bar demonstration and the SAR 1,000 simulation,
so the demo and the simulation can never disagree about what the method would have done."""
from __future__ import annotations

from . import engine as E


class Market:
    """Holds one symbol's private bars and hands out ONLY what was closed at a cursor."""

    def __init__(self, root, symbol):
        raw = E.load_symbol(root, symbol)
        self.symbol = symbol
        self.days = E.daily_bars(raw['daily'])
        self.m15 = E.rth_bars(raw['15m'], 15)
        self.m5 = E.rth_bars(raw['5m'], 5)
        self.sessions = sorted({b['d'] for b in self.m15})
        self._idx = {}
        for n, b in enumerate(self.m15):
            self._idx.setdefault(b['d'], []).append(n)

    def days_before(self, d):
        return [b for b in self.days if b['d'] < d]

    def session_indices(self, d):
        return self._idx.get(d, [])

    def ltf_upto(self, n):
        """15m bars up to and including global index n (closed at its end time)."""
        return self.m15[:n + 1]

    def m5_upto(self, end_time):
        return [b for b in self.m5 if b['end'] <= end_time]


def session_context(mkt, d, p=E.PARAMS):
    return E.htf_context(mkt.days_before(d), p)


def evaluate_bar(mkt, ctx, n, p=E.PARAMS, last_trade_day=None):
    """Decide on the close of global 15m bar n. Returns a dict with the reading and decision."""
    bars = mkt.m15
    b = bars[n]
    lo = max(0, n - 300)
    view = bars[lo:n + 1]           # closed bars only
    i = len(view) - 1
    # zone contact within the recent bars (this or the previous session)
    recent = view[max(0, i - p['contact_lookback_bars']):i + 1]
    touched = {}
    for x in recent:
        for z in E.zones_touched(ctx['buy'], x):
            touched[(z['kind'], z['tf'], z['lo'], z['hi'])] = z
    in_zone = list(touched.values())
    labels = E.candle_labels(view, i, p)
    pats = E.patterns_at(view, i, p) if in_zone else []
    rsi_now = E.rsi([x['c'] for x in view])
    out = {'symbol': mkt.symbol, 't': b['et'].isoformat(), 'n': n, 'o': b['o'], 'h': b['h'], 'l': b['l'],
           'c': b['c'], 'v': b['v'], 'labels': labels, 'zones': in_zone, 'patterns': pats,
           'rsi': rsi_now, 'decision': 'WAIT', 'reasons': []}
    if not in_zone:
        out['reasons'].append(('price not in a higher-timeframe buyer zone', 'السعر ليس في منطقة مشتري على الفاصل الأكبر'))
        return out
    if not pats:
        out['reasons'].append(('in zone, no completed bullish pattern', 'السعر في المنطقة لكن لا يعطينا دخولا مباشرا، فلا دخول إلا باكتمال نموذج داعم للصعود'))
        return out
    if last_trade_day == b['d']:
        out['decision'] = 'NO_ENTER'
        out['reasons'].append(('already traded this symbol today', 'تمت صفقة على السهم اليوم'))
        return out
    # choose the pattern with the tightest valid stop (the pattern line is the close here)
    entry = b['c']
    cands = []
    for pt in pats:
        stop = pt['stop_ref'] * (1 - p['stop_buffer_pct'])
        risk = (entry - stop) / entry
        cands.append((risk, pt, stop))
    cands.sort(key=lambda x: x[0])
    valid = [c for c in cands if 0 < c[0] <= p['max_stop_pct']]
    if not valid:
        out['decision'] = 'NO_ENTER'
        out['reasons'].append((f'stop too wide ({cands[0][0]:.2%} > 3%)', f'وقف الخسارة {cands[0][0]:.2%} يتجاوز ٣٪'))
        return out
    risk, pt, stop = valid[0]
    target = entry + p['target_r'] * (entry - stop)
    wall = E.room_to_sellers(ctx['sell'], entry)
    out.update({'entry_ref': entry, 'stop': round(stop, 4), 'target': round(target, 4), 'risk_pct': risk,
                'pattern': pt, 'seller_wall': wall, 'confluence': len(pats) + len(in_zone)})
    if wall is not None and wall < target:
        out['decision'] = 'NO_ENTER'
        out['reasons'].append((f'seller zone at {wall:.2f} below the 2R target {target:.2f}',
                               f'منطقة بائع عند {wall:.2f} قبل الهدف {target:.2f}، المكان لا يتسع'))
        return out
    out['decision'] = 'ENTER'
    out['reasons'].append(('pattern complete inside the zone, stop <= 3%, room to target',
                           'اكتمل نموذج داعم للصعود داخل المنطقة، الوقف أقل من ٣٪ والهدف متاح'))
    return out

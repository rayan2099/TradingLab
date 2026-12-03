"""Pre-session scan helper for forward paper trading (engineering aid, category E).

It only sorts the universe so the trader can look at charts. It does not choose trades, and its
numbers are not teacher rules. Uses daily bars closed BEFORE the session date.

    TRADINGLAB_SIP=DIR python -m practice.forward_scan --date YYYY-MM-DD [--top 25]

Per symbol (from daily closes through the previous session):
  trend     'up' if the last two confirmed swing highs AND lows are rising (zone.uptrend, AA zone 1),
            'down' if both falling, else 'range'. Swing = k=3 bars each side (E).
  buyer     nearest confirmed swing low below the close (zone.prior_low) and its distance in %.
  seller    nearest confirmed swing high above the close (zone.prior_high), distance in %.
  room      seller distance / buyer distance (how many 'buyer-distance units' of room exist).
  chg1      last session's close-to-close change % (a >= 3 % daily candle = candle.prominent_buy, M).
  vol_x     last session's volume / median of the previous 20.
Prints symbols only to the terminal; writes nothing.
"""
import argparse, os, statistics
from datetime import date

from . import engine as E
from . import forward as F

ROOT = F.HIST  # symbol list; bars come from the merged history + forward fetch (F.daily_before)
K = 3


def swings(days, k=K):
    hi, lo = [], []
    for i in range(k, len(days) - k):
        w = days[i - k:i + k + 1]
        if days[i]['h'] == max(x['h'] for x in w):
            hi.append((i, days[i]['h']))
        if days[i]['l'] == min(x['l'] for x in w):
            lo.append((i, days[i]['l']))
    return hi, lo


def read(days):
    if len(days) < 40:
        return None
    hi, lo = swings(days)
    c = days[-1]['c']
    trend = 'range'
    if len(hi) >= 2 and len(lo) >= 2:
        if hi[-1][1] > hi[-2][1] and lo[-1][1] > lo[-2][1]:
            trend = 'up'
        elif hi[-1][1] < hi[-2][1] and lo[-1][1] < lo[-2][1]:
            trend = 'down'
    below = [v for _, v in lo if v < c]
    above = [v for _, v in hi if v > c]
    b = max(below) if below else None
    s = min(above) if above else None
    bd = (c / b - 1) * 100 if b else None
    sd = (s / c - 1) * 100 if s else None
    vols = [x['v'] for x in days[-21:-1]]
    return {'close': c, 'trend': trend, 'buyer': b, 'buyer_pct': bd, 'seller': s, 'seller_pct': sd,
            'room': (sd / bd) if (sd and bd) else None,
            'chg1': (c / days[-2]['c'] - 1) * 100, 'vol_x': days[-1]['v'] / statistics.median(vols) if vols else None,
            'ath_60': c >= max(x['h'] for x in days[-60:]) * 0.97}


def charts(d, symbols, out):
    """Daily (last 120 closed bars) and weekly (completed weeks) charts before session date d."""
    from .render import render
    os.makedirs(out, exist_ok=True)
    for s in symbols:
        days = F.daily_before(s, d)
        render(days[-120:], os.path.join(out, f'{s}_daily.png'), f'{s} DAILY (closed bars before {d})')
        render(E.weekly_from_daily(days)[:-1][-52:], os.path.join(out, f'{s}_weekly.png'), f'{s} WEEKLY (completed weeks)')
    print('charts in', out)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--date', required=True); ap.add_argument('--top', type=int, default=25)
    ap.add_argument('--charts', nargs='*'); ap.add_argument('--out')
    a = ap.parse_args(); d = date.fromisoformat(a.date)
    for track in ('learning', 'eval'):
        tp = F.BASE / track
        for p in (tp.iterdir() if tp.exists() else []):
            if p.is_dir() and p.name < a.date and (p / 'session.json').exists():
                import json
                if not json.load(open(p / 'session.json'))['done']:
                    raise SystemExit(f'{track} session {p.name} is not finished; finish it before planning {d}')
    prev = max((x for x in F.spy_sessions() if x < d), default=None)
    if prev is None or not any(x['d'] == prev for x in F.daily_before('SPY', d)):
        raise SystemExit(f'the daily bar of the previous session ({prev}) is not fetched yet')
    print(f'daily bars through {prev}')
    if a.charts:
        return charts(d, a.charts, a.out)
    rows = []
    for s in sorted(os.listdir(ROOT)):
        if not os.path.isdir(os.path.join(ROOT, s)) or s == 'SPY':
            continue
        try:
            days = F.daily_before(s, d)
        except Exception:
            continue
        r = read(days)
        if r:
            r['symbol'] = s; rows.append(r)
    up = [r for r in rows if r['trend'] == 'up']
    print(f'universe {len(rows)} | up {len(up)} | range {sum(r["trend"] == "range" for r in rows)} | down {sum(r["trend"] == "down" for r in rows)}')
    # uptrend first, then by room (None = no seller above in the window: open sky)
    up.sort(key=lambda r: -(r['room'] if r['room'] is not None else 99))
    fmt = lambda x, n=1: '-' if x is None else f'{x:.{n}f}'
    print('symbol  close   trend  buyer(dist%)   seller(dist%)  room  chg1%  vol_x  near60dHigh')
    for r in up[:a.top]:
        print(f"{r['symbol']:6} {r['close']:8.2f} {r['trend']:5}  {fmt(r['buyer'],2):>8}({fmt(r['buyer_pct'])})  "
              f"{fmt(r['seller'],2):>8}({fmt(r['seller_pct'])})  {fmt(r['room'])}  {fmt(r['chg1'])}  {fmt(r['vol_x'])}  {r['ath_60']}")
    # range / down names sitting on a prior low (opposite zone) with room to the next seller
    near = [r for r in rows if r['trend'] != 'up' and r['buyer_pct'] is not None and r['buyer_pct'] <= 4
            and (r['room'] is None or r['room'] >= 2)]
    near.sort(key=lambda r: r['buyer_pct'])
    print(f'-- non-uptrend names within 4 % of a prior low with room >= 2: {len(near)}')
    for r in near[:a.top]:
        print(f"{r['symbol']:6} {r['close']:8.2f} {r['trend']:5}  {fmt(r['buyer'],2):>8}({fmt(r['buyer_pct'])})  "
              f"{fmt(r['seller'],2):>8}({fmt(r['seller_pct'])})  {fmt(r['room'])}  {fmt(r['chg1'])}  {fmt(r['vol_x'])}")


if __name__ == '__main__':
    main()

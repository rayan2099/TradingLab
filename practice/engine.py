"""Abu Abdullah practice engine: higher-timeframe zones + 15m patterns on CLOSED bars only.

Every function here takes arrays that the caller has already cut at the decision cursor.
Nothing in this module reads a file or looks past the last element it is given, so a
decision made with these functions can only use information that existed at that time.

Provenance of each rule is the `docs/CANDLES_VOLUME_RULES.md` section given in the
comment (CVR §x). Parameters that the teacher did not specify are marked SYSTEM and
listed in `PARAMS` so they are frozen and reported with every run.
"""
from __future__ import annotations

import json
import os
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

ET = ZoneInfo('America/New_York')

PARAMS = {
    # teacher thresholds, run as written (CVR §1.1, §3.1a "don't be too strict": -0.96 % accepted)
    'ltf_candle_pct': 0.0095,        # 15m buying/selling candle >= 1 % (0.95 % tolerance)
    'daily_candle_pct': 0.03,        # daily buying/selling candle >= 3 %
    'weekly_candle_pct': 0.10,       # weekly buying/selling candle >= 10 %
    'max_stop_pct': 0.03,            # stop must not exceed 3 % (msg 43 @2:00)
    'target_r': 2.0,                 # target 2x the stop (practice group, CVR §5)
    # SYSTEM parameters (not given by the teacher)
    'swing_k_daily': 3,              # bars each side to confirm a daily swing
    'swing_k_ltf': 2,                # bars each side to confirm a 15m swing
    'vol_lookback_daily': 10,        # volume candle = highest volume of the prior N bars
    'vol_lookback_ltf': 20,
    'rise_away_pct': 0.03,           # "price rose from it": a close >= hi*(1+x) after formation
    'zone_history_days': 120,        # how far back zones are taken from
    'fib_min_move': 0.08,            # minimum up-move to draw a Fibonacci retracement
    'contact_lookback_bars': 8,      # zone contact must be within the last N 15m bars
    'pattern_window_bars': 10,       # how far back a 15m pattern may start
    'stop_buffer_pct': 0.0005,       # stop placed this far below the pattern low
    'max_hold_sessions': 10,         # time exit
}


# ---------------------------------------------------------------- data loading

def load_symbol(root, symbol):
    """Load the private Alpaca SIP files for one symbol (never committed)."""
    out = {}
    for tf in ('5m', '15m', 'daily'):
        with open(os.path.join(root, symbol, tf + '.json')) as f:
            out[tf] = json.load(f)['bars']
    return out


def _et(ts):
    return datetime.fromisoformat(ts.replace('Z', '+00:00')).astimezone(ET)


def rth_bars(bars, minutes):
    """Regular-session bars (09:30-16:00 ET) with session date and end time attached."""
    out = []
    for b in bars:
        t = _et(b['t'])
        start = t.hour * 60 + t.minute
        if 570 <= start and start + minutes <= 960:
            nb = dict(b)
            nb['et'] = t
            nb['d'] = t.date()
            nb['end'] = t + timedelta(minutes=minutes)
            nb['first'] = start == 570
            nb['last'] = start + minutes == 960
            out.append(nb)
    return out


def daily_bars(bars):
    out = []
    for b in bars:
        nb = dict(b)
        nb['d'] = date.fromisoformat(b['t'][:10])
        out.append(nb)
    return out


def weekly_from_daily(days):
    """Aggregate COMPLETED daily bars into weeks (ISO weeks)."""
    weeks = []
    for b in days:
        key = b['d'].isocalendar()[:2]
        if weeks and weeks[-1]['key'] == key:
            w = weeks[-1]
            w['h'] = max(w['h'], b['h']); w['l'] = min(w['l'], b['l'])
            w['c'] = b['c']; w['v'] += b['v']; w['d_last'] = b['d']
        else:
            weeks.append({'key': key, 'd': b['d'], 'd_last': b['d'], 'o': b['o'], 'h': b['h'],
                          'l': b['l'], 'c': b['c'], 'v': b['v']})
    return weeks


def aggregate(bars, n, base=15):
    """Change timeframe: merge every n consecutive RTH bars (of ``base`` minutes) of a session."""
    out = []
    cur = None
    for b in bars:
        idx = int(((b['et'].hour * 60 + b['et'].minute) - 570) // base)
        if cur is None or cur['d'] != b['d'] or cur['_slot'] != idx // n:
            if cur:
                out.append(cur)
            cur = dict(b); cur['_slot'] = idx // n; cur['v'] = b['v']
        else:
            cur['h'] = max(cur['h'], b['h']); cur['l'] = min(cur['l'], b['l'])
            cur['c'] = b['c']; cur['v'] += b['v']; cur['end'] = b['end']; cur['last'] = b['last']
    if cur:
        out.append(cur)
    return out


# ---------------------------------------------------------------- candle classes

def chg(prev_close, c):
    """Change % from the previous candle's CLOSE (CVR §1, msg 43 @9:35)."""
    return c / prev_close - 1 if prev_close else 0.0


def body_top(b):
    return max(b['o'], b['c'])


def body_bot(b):
    return min(b['o'], b['c'])


def is_volume_candle(bars, i, lookback, skip=None):
    """«أعلى شمعة كميات مقارنة بما قبلها» (CVR §4): higher volume than each of the prior N bars.
    ``skip`` excludes structurally high-volume bars (US open/close prints) from both sides."""
    if i < lookback:
        return False
    if skip and skip(bars[i]):
        return False
    prior = [b['v'] for b in bars[i - lookback:i] if not (skip and skip(b))]
    return bool(prior) and bars[i]['v'] > max(prior)


def swings(bars, k):
    """Confirmed swing highs/lows: a swing at i needs k CLOSED bars after it, so the last k
    bars of the array can never be swings (no look-ahead)."""
    hs, ls = [], []
    for i in range(k, len(bars) - k):
        win = bars[i - k:i + k + 1]
        if bars[i]['h'] >= max(b['h'] for b in win):
            hs.append(i)
        if bars[i]['l'] <= min(b['l'] for b in win):
            ls.append(i)
    return hs, ls


def trend(bars, k):
    hs, ls = swings(bars, k)
    if len(hs) >= 2 and len(ls) >= 2:
        hh = bars[hs[-1]]['h'] > bars[hs[-2]]['h']
        hl = bars[ls[-1]]['l'] > bars[ls[-2]]['l']
        if hh and hl:
            return 'up'
        if not hh and not hl:
            return 'down'
    return 'sideways'


# ---------------------------------------------------------------- higher-timeframe zones

AR = {
    'prior_low': 'قاع سابق صعد منه السعر وعاد له',
    'volume_candle': 'شمعة كميات صعد منها السعر وعاد لها',
    'buying_candle': 'شمعة شرائية بارزة صعد منها السعر وعاد لها',
    'broken_high': 'قمة سابقة مخترقة (تبادل أدوار)',
    'broken_selling': 'شمعة بيعية طويلة مخترقة (انتفاء السلبية)',
    'close_above_volume': 'إغلاق أعلى شمعة كميات (تحقق إيجابية في المنطقة الحالية)',
    'fib': 'فيبوناتشي ٥٠٪ – ٦١٫٨٪',
    # seller zones
    'prior_high': 'قمة سابقة (مشتري متعلق)',
    'selling_candle': 'شمعة بيعية بارزة هبط منها السعر',
    'broken_low': 'قاع مكسور عاد له السعر',
}


def _rose_away(bars, i, level, pct):
    """Index of the first close >= level*(1+pct) after i, or None."""
    for j in range(i + 1, len(bars)):
        if bars[j]['c'] >= level * (1 + pct):
            return j
    return None


def _broken_below(bars, start, level):
    return any(b['c'] < level for b in bars[start:])


def _broken_above(bars, start, level):
    return any(b['c'] > level for b in bars[start:])


def buyer_zones(bars, tf='daily', p=PARAMS):
    """Lesson 1 buyer zones on the higher timeframe (CVR §2.1a). ``bars`` must end at the last
    CLOSED higher-timeframe bar before the decision time."""
    if len(bars) < 15:
        return []
    k = p['swing_k_daily']
    thr = p['daily_candle_pct'] if tf == 'daily' else p['weekly_candle_pct']
    rise = p['rise_away_pct']
    zones = []
    hs, ls = swings(bars, k)
    n = len(bars)
    lo_i = max(1, n - p['zone_history_days']) if tf == 'daily' else 1

    def add(kind, i, lo, hi, extra=''):
        zones.append({'kind': kind, 'tf': tf, 'lo': round(lo, 4), 'hi': round(hi, 4),
                      'formed': str(bars[i]['d']), 'i': i, 'ar': AR[kind], 'note': extra})

    # 2. prior bottom price rose from, not broken by a close below (CVR §2.1a #2)
    for i in ls:
        if i < lo_i:
            continue
        b = bars[i]
        j = _rose_away(bars, i, b['h'], rise)
        if j is not None and not _broken_below(bars, i + 1, b['l']):
            add('prior_low', i, b['l'], b['h'])
    for i in range(lo_i, n):
        b, pb = bars[i], bars[i - 1]
        c = chg(pb['c'], b['c'])
        # 3. volume candle price rose from (CVR §2.1a #3b)
        if is_volume_candle(bars, i, p['vol_lookback_daily']):
            j = _rose_away(bars, i, b['h'], rise)
            if j is not None and not _broken_below(bars, i + 1, b['l']):
                add('volume_candle', i, b['l'], b['h'], f'vol {b["v"]:,}')
            # 3a. close above a volume candle that came after a decline (current zone)
            declined = i >= 10 and b['c'] < bars[i - 10]['c']
            if declined and j is None:
                for jj in range(i + 1, n):
                    if bars[jj]['c'] > b['h']:
                        if not _broken_below(bars, jj + 1, b['l']):
                            add('close_above_volume', i, b['l'], b['h'], f'closed above on {bars[jj]["d"]}')
                        break
        # 4. prominent buying candle; zone = low -> close (CVR §2.1a #4)
        if c >= thr:
            j = _rose_away(bars, i, b['c'], rise)
            if j is not None and not _broken_below(bars, i + 1, b['l']):
                add('buying_candle', i, b['l'], b['c'], f'{c:+.1%}')
        # 6. long selling candle that price closed above (CVR §2.1a #6)
        if c <= -thr:
            for jj in range(i + 1, n):
                if bars[jj]['c'] > b['h']:
                    if not _broken_below(bars, jj + 1, b['l']):
                        add('broken_selling', i, b['l'], b['h'], f'{c:+.1%}, closed above on {bars[jj]["d"]}')
                    break
    # 5. broken previous high, retest = buyer zone (CVR §2.1a #5)
    for i in hs:
        if i < lo_i:
            continue
        b = bars[i]
        for jj in range(i + 1, n):
            if bars[jj]['c'] > b['h']:
                if not _broken_below(bars, jj + 1, b['l']):
                    add('broken_high', i, b['l'], b['h'], f'broken on {bars[jj]["d"]}')
                break
    # 7. Fibonacci 50-61.8 % of the last confirmed up-wave (CVR §2.1a #7)
    if ls and hs:
        hi_i = hs[-1]
        lows_before = [i for i in ls if i < hi_i]
        if lows_before:
            li = min(lows_before[-3:], key=lambda i: bars[i]['l'])
            top, bot = bars[hi_i]['h'], bars[li]['l']
            if top / bot - 1 >= p['fib_min_move'] and not _broken_below(bars, hi_i + 1, top - 0.618 * (top - bot)):
                add('fib', hi_i, top - 0.618 * (top - bot), top - 0.5 * (top - bot),
                    f'wave {bot:.2f} -> {top:.2f}')
    return zones


def seller_zones(bars, tf='daily', p=PARAMS):
    """Lesson 2 seller zones used as obstructions/targets (CVR §2.2a)."""
    if len(bars) < 15:
        return []
    k = p['swing_k_daily']
    thr = p['daily_candle_pct'] if tf == 'daily' else p['weekly_candle_pct']
    hs, ls = swings(bars, k)
    n = len(bars)
    lo_i = max(1, n - p['zone_history_days']) if tf == 'daily' else 1
    zones = []
    for i in hs:
        if i >= lo_i and not _broken_above(bars, i + 1, bars[i]['h']):
            zones.append({'kind': 'prior_high', 'tf': tf, 'lo': body_top(bars[i]), 'hi': bars[i]['h'],
                          'formed': str(bars[i]['d']), 'ar': AR['prior_high']})
    for i in ls:
        if i < lo_i:
            continue
        b = bars[i]
        if _broken_below(bars, i + 1, b['l']) and not _broken_above(bars, i + 1, b['h'] * 1.0):
            zones.append({'kind': 'broken_low', 'tf': tf, 'lo': b['l'], 'hi': b['h'],
                          'formed': str(b['d']), 'ar': AR['broken_low']})
    for i in range(lo_i, n):
        b = bars[i]
        if chg(bars[i - 1]['c'], b['c']) <= -thr and not _broken_above(bars, i + 1, b['h']):
            zones.append({'kind': 'selling_candle', 'tf': tf, 'lo': b['c'], 'hi': b['h'],
                          'formed': str(b['d']), 'ar': AR['selling_candle']})
    return zones


# ---------------------------------------------------------------- 15m patterns (lesson 3)

PAT_AR = {
    'engulf': 'شمعة ابتلاعية شرائية (أحادية القرار)',
    'false_break': 'كسر وهمي لقاع سابق',
    'above_selling': 'إغلاق أعلى شمعة بيعية (انتفاء السلبية)',
    'above_volume': 'إغلاق أعلى شمعة كميات',
    'inside': 'شمعة أم داخلها جنين، إغلاق أعلى الأم',
    'fakey': 'فيكي: كسر قاع الأم ثم إغلاق أعلى قمتها',
    'failed_bear_engulf': 'فشل الابتلاعية البيعية',
    'pin': 'بين بار وإغلاق أعلاه',
    'broken_buying': 'كسر شمعة شرائية ثم الإغلاق أعلاها',
}


def _ltf_skip(b):
    # US open/close prints carry auction volume; "شموع المزاد لا قيمة لها" for volume comparisons
    return b.get('first') or b.get('last')


def candle_labels(bars, i, p=PARAMS):
    """Descriptive labels for the 15m candle at i (for narration)."""
    b = bars[i]
    out = []
    if i == 0:
        return out
    c = chg(bars[i - 1]['c'], b['c'])
    if c >= p['ltf_candle_pct']:
        out.append(f'شمعة شرائية {c:+.2%}')
    elif c <= -p['ltf_candle_pct']:
        out.append(f'شمعة بيعية {c:+.2%}')
    if is_volume_candle(bars, i, p['vol_lookback_ltf'], _ltf_skip):
        out.append('بار كميات عالية')
    return out


def _bear_engulf(a, b):
    return b['c'] < b['o'] and b['o'] >= a['c'] and b['c'] <= a['o'] and a['c'] > a['o'] - 1e9 and (b['o'] - b['c']) >= abs(a['c'] - a['o'])


def _bull_engulf(a, b):
    """Engulfs the previous body (non-ideal) or body+wicks (ideal); the engulfed candle must not
    keep a long upper wick outside (CVR §1.1 P3)."""
    if not (b['c'] > b['o'] and b['c'] >= body_top(a) and b['o'] <= body_bot(a)):
        return None
    if (b['c'] - b['o']) <= abs(a['c'] - a['o']):
        return None
    ideal = b['h'] >= a['h'] and b['l'] <= a['l']
    upper_left = a['h'] - max(b['c'], body_top(a))
    if not ideal and upper_left > max(1e-9, 1.0 * abs(a['c'] - a['o'])):
        return None
    return 'ideal' if ideal else 'body'


def patterns_at(bars, i, p=PARAMS):
    """Bullish patterns that COMPLETE on the close of bar i. bars[: i+1] only is used."""
    out = []
    W = p['pattern_window_bars']
    b = bars[i]
    lo = max(1, i - W)

    def low_between(a, z):
        return min(x['l'] for x in bars[a:z + 1])

    def first_close_above(j, level):
        # bar i must be the FIRST close above level after j (pattern completes now)
        return b['c'] > level and all(x['c'] <= level for x in bars[j + 1:i])

    # 7 bullish engulfing: single-decision candle
    if i >= 1:
        e = _bull_engulf(bars[i - 1], b)
        if e:
            out.append({'pattern': 'engulf', 'start': i - 1, 'stop_ref': min(bars[i - 1]['l'], b['l']),
                        'detail': e, 'line': b['c']})
    for j in range(lo, i):
        a = bars[j]
        cj = chg(bars[j - 1]['c'], a['c'])
        # 3 close above a selling candle
        if cj <= -p['ltf_candle_pct'] and first_close_above(j, a['h']):
            out.append({'pattern': 'above_selling', 'start': j, 'stop_ref': low_between(j, i),
                        'detail': f'{cj:+.2%}', 'line': a['h']})
        # 10 buying candle broken (even by a wick) then a close above it
        if cj >= p['ltf_candle_pct']:
            broke = [x for x in bars[j + 1:i + 1] if x['l'] < a['l']]
            if broke and first_close_above(j, a['h']):
                out.append({'pattern': 'broken_buying', 'start': j, 'stop_ref': low_between(j, i),
                            'detail': f'{cj:+.2%}', 'line': a['h']})
        # 4 close above an intraday volume candle (that is not already a buying candle)
        if is_volume_candle(bars, j, p['vol_lookback_ltf'], _ltf_skip) and a['c'] <= a['o'] and first_close_above(j, a['h']):
            out.append({'pattern': 'above_volume', 'start': j, 'stop_ref': low_between(j, i),
                        'detail': f'vol {a["v"]:,}', 'line': a['h']})
        # 8 failed bearish engulfing
        if j >= 1 and _bear_engulf(bars[j - 1], a) and first_close_above(j, a['h']):
            out.append({'pattern': 'failed_bear_engulf', 'start': j, 'stop_ref': low_between(j, i),
                        'detail': '', 'line': a['h']})
        # 9 pin bar then a close above it
        rng = a['h'] - a['l']
        if rng > 0 and j >= i - 3:
            lower = body_bot(a) - a['l']; upper = a['h'] - body_top(a)
            if lower >= 2 * abs(a['c'] - a['o']) and lower >= 0.6 * rng and upper <= 0.25 * rng and first_close_above(j, a['h']):
                out.append({'pattern': 'pin', 'start': j, 'stop_ref': low_between(j, i),
                            'detail': '', 'line': a['h']})
        # 6 inside bar / 11 fakey: the candle right after the mother must be inside it
        if j + 1 < i:
            m, nxt = a, bars[j + 1]
            if nxt['h'] <= m['h'] and nxt['l'] >= m['l'] and first_close_above(j, m['h']):
                broke_low = any(x['l'] < m['l'] for x in bars[j + 2:i + 1])
                out.append({'pattern': 'fakey' if broke_low else 'inside', 'start': j,
                            'stop_ref': low_between(j, i), 'detail': '', 'line': m['h']})
    # 2 false break of a prior intraday low: break below, then close back above
    k = p['swing_k_ltf']
    for s in range(max(k, i - 3 * W), i - k):
        win = bars[s - k:s + k + 1]
        if bars[s]['l'] <= min(x['l'] for x in win):
            level = bars[s]['l']
            after = bars[s + k + 1:i + 1]
            br = [n for n, x in enumerate(after) if x['l'] < level]
            if br and b['c'] > level and br[0] < len(after) - 0 and all(x['c'] > level or n >= br[0] for n, x in enumerate(after)):
                # the break must be recent and today's bar is the first close back above after it
                first_break = s + k + 1 + br[0]
                if i - first_break <= 4 and all(x['c'] <= level for x in bars[first_break:i]) and first_break < i:
                    out.append({'pattern': 'false_break', 'start': s, 'stop_ref': low_between(first_break, i),
                                'detail': f'prior low {level:.2f}', 'line': level})
    # keep one entry per pattern name (the most recent start)
    best = {}
    for x in out:
        if x['pattern'] not in best or x['start'] > best[x['pattern']]['start']:
            best[x['pattern']] = x
    return list(best.values())


def bearish_exit_at(bars, i):
    """Exit signals on the close of bar i (lesson 2 part 2): bearish engulfing (single decision)."""
    if i >= 1:
        a, b = bars[i - 1], bars[i]
        if b['c'] < b['o'] and b['o'] >= body_top(a) and b['c'] <= body_bot(a) and (b['o'] - b['c']) > abs(a['c'] - a['o']):
            return 'ابتلاعية بيعية أحادية القرار'
    return None


def rsi(closes, n=14):
    if len(closes) <= n:
        return None
    gains = losses = 0.0
    for a, b in zip(closes[-n - 1:-1], closes[-n:]):
        d = b - a
        gains += max(d, 0); losses += max(-d, 0)
    if losses == 0:
        return 100.0
    rs = gains / losses
    return 100 - 100 / (1 + rs)


# ---------------------------------------------------------------- context per session

def htf_context(days_closed, p=PARAMS):
    """Zones known before the session opens. ``days_closed`` = daily bars strictly before the
    session date. Weekly zones use only completed weeks."""
    weeks = weekly_from_daily(days_closed)
    # the last aggregated week may still be in progress, so it is always dropped (conservative)
    zones = buyer_zones(days_closed, 'daily', p)
    wz = buyer_zones(weeks[:-1], 'weekly', dict(p, swing_k_daily=2)) if len(weeks) > 16 else []
    sz = seller_zones(days_closed, 'daily', p)
    return {'buy': zones + wz, 'sell': sz, 'trend': trend(days_closed, p['swing_k_daily']),
            'prev_close': days_closed[-1]['c'] if days_closed else None}


def zones_touched(zones, bar, tol=0.002):
    """Buy zones the 15m bar is trading inside (low reached the zone, close not far below it)."""
    out = []
    for z in zones:
        if bar['l'] <= z['hi'] * (1 + tol) and bar['c'] >= z['lo'] * (1 - 0.01):
            out.append(z)
    return out


def room_to_sellers(sell_zones, entry):
    above = [z['lo'] for z in sell_zones if z['lo'] > entry]
    return min(above) if above else None

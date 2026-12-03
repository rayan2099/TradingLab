"""Scoring for forward paper trading, as pre-registered in docs/forward/FORWARD_PROTOCOL.md § 5.

Reporting only: it reads the private ledger and bars and changes nothing.

    python -m practice.forward_score --track eval [--reps 1000] [--boot 10000] [--seed 20261204]

Prints aggregates only (no symbols) unless --detail is given; paste only aggregates into public docs.
  - mean R per trade after primary costs, SAR equity, max drawdown, longest losing streak
  - day-clustered bootstrap 95 % interval of mean R (resampling session-days, so same-day trades stay together)
  - baselines with the same costs and exits (D1 target, D2 engulfing at the highs, D3 close stop, D4 3rd-session close):
      (a) matched random entry: same symbol and day, random 15m bar ending 10:00-15:00 ET, same stop % and R multiple
      (b) random watchlist entry: a random name from that day's plan, random bar, same stop % and R multiple
      (c) SPY buy-and-hold over the evaluation sessions
      (d) the day's #1 U3 gainer at 10:00: buy the next open, 3 % close stop, exit at the close
  - fidelity rubric rates from <track>/fidelity.jsonl (one line per decision: {"id":..., "items": {"1": 0|1, ...}})
"""
import argparse
import json
import random
import statistics
from datetime import date

from . import forward as F


def sim_long(bars, i, stop_pct, r_mult, costs, max_sessions=3):
    """Enter at bars[i]['o'] (+slippage); exits as in the method. Returns R after costs, or None if no data."""
    if i >= len(bars):
        return None
    slip = costs['slippage_pct']
    entry = bars[i]['o'] * (1 + slip)
    stop = entry * (1 - stop_pct)
    target = entry + r_mult * (entry - stop)
    qty = 0.01 * F.START_USD / (entry - stop)
    fees = 2 * F.fee(entry * qty, costs) / qty
    days = sorted({b['d'] for b in bars[i:]})
    pending, max_high, prev = None, bars[i]['h'], None
    for j in range(i, len(bars)):
        b = bars[j]
        sess_n = days.index(b['d'])
        if pending:
            px = b['o']
            break
        if j > i and b['o'] >= target:
            px = b['o']
            break
        if b['h'] >= target:
            px = target
            break
        max_high = max(max_high, b['h'])
        if b['c'] < stop or (prev is not None and F.engulf_at_high(prev, b, max_high)):
            pending = True
        if b['last'] and sess_n >= max_sessions:  # D4 at the close wins over a signal on the same close, as in the harness
            px = b['c']
            break
        prev = b
    else:
        return None
    return ((px * (1 - slip)) - entry - fees) / (entry - stop)


def sim_day_close(bars, i, stop_pct, costs):
    """Baseline (d): enter at bars[i] open, 3 % close stop (exit next open), else exit at that day's close."""
    slip = costs['slippage_pct']
    entry = bars[i]['o'] * (1 + slip)
    stop = entry * (1 - stop_pct)
    qty = 0.01 * F.START_USD / (entry - stop)
    fees = 2 * F.fee(entry * qty, costs) / qty
    day = bars[i]['d']
    pending = False
    for b in bars[i:]:
        if b['d'] != day:
            break
        if pending:
            return ((b['o'] * (1 - slip)) - entry - fees) / (entry - stop)
        if b['c'] < stop:
            pending = True
        if b['last']:
            return ((b['c'] * (1 - slip)) - entry - fees) / (entry - stop)
    return None


def window_index(bars, d, rng):
    """Random entry bar: the bar after a random 15m bar ending 10:00-15:00 ET on day d."""
    idx = [j for j, b in enumerate(bars) if b['d'] == d and '10:00' <= F.hhmm(b['end']) <= '15:00']
    return idx[rng.randrange(len(idx))] + 1 if idx else None


def boot_ci(by_day, n, rng):
    days = list(by_day)
    if not days:
        return None
    means = []
    for _ in range(n):
        rs = [r for _ in days for r in by_day[days[rng.randrange(len(days))]]]
        means.append(sum(rs) / len(rs))
    means.sort()
    return means[int(0.025 * n)], means[int(0.975 * n) - 1]


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))] if xs else None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--track', required=True)
    ap.add_argument('--reps', type=int, default=1000)
    ap.add_argument('--boot', type=int, default=10000)
    ap.add_argument('--seed', type=int, default=20261204)
    ap.add_argument('--costs', default='primary')
    ap.add_argument('--detail', action='store_true')
    a = ap.parse_args(argv)
    rng = random.Random(a.seed)
    costs = F.COSTS[a.costs]
    acct = F.load_account(a.track)
    sessions = [s['date'] for s in acct['sessions'] if a.track != 'eval' or s['plan_before_open']]
    trades = [t for t in acct['closed'] if t['entry_date'] in sessions]
    rs = [t['r'] for t in trades]
    by_day = {}
    for t in trades:
        by_day.setdefault(t['entry_date'], []).append(t['r'])
    eq = [F.START_USD] + [s['equity'] for s in acct['sessions']]
    peak, mdd = eq[0], 0.0
    for x in eq:
        peak = max(peak, x)
        mdd = max(mdd, 1 - x / peak)
    streak = best = 0
    for r in rs:
        streak = streak + 1 if r < 0 else 0
        best = max(best, streak)
    print(f'{a.track}: sessions {len(sessions)} | trades {len(rs)} | mean R {statistics.mean(rs) if rs else float("nan"):+.3f} '
          f'| sum R {sum(rs):+.2f} | equity SAR {acct["equity"] * F.SAR_PER_USD:.2f} | max DD (session closes) {mdd * 100:.2f} % '
          f'| longest losing streak {best} | halted {acct["halted"]}')
    ci = boot_ci(by_day, a.boot, rng)
    if ci:
        print(f'  day-clustered bootstrap 95 % CI of mean R: {ci[0]:+.3f} .. {ci[1]:+.3f} ({len(by_day)} trade days)')
    claim = 'descriptive only (fewer than 30 trades)' if len(rs) < 30 else 'claim test applies'
    print(f'  claim level: {claim}')
    # (a) matched random and (b) random watchlist
    cache = {}

    def bars_of(s):
        if s not in cache:
            cache[s] = F.intraday(s)
        return cache[s]
    ma_reps, mb = [[] for _ in range(a.reps)], []
    for t in trades:
        d = date.fromisoformat(t['entry_date'])
        stop_pct = (t['entry'] - t['stop']) / t['entry']
        r_mult = (t['target'] - t['entry']) / (t['entry'] - t['stop'])
        sess = json.loads(F.sess_path(a.track, d).read_text())
        names = sorted(set(sess['watch'] + list(sess['added'])))
        for k in range(a.reps):
            b = bars_of(t['symbol'])
            i = window_index(b, d, rng)
            r = sim_long(b, i, stop_pct, r_mult, costs) if i is not None else None
            if r is not None:
                ma_reps[k].append(r)
            s = names[rng.randrange(len(names))]
            b = bars_of(s)
            i = window_index(b, d, rng)
            r = sim_long(b, i, stop_pct, r_mult, costs) if i is not None else None
            if r is not None:
                mb.append(r)
    reps_mean = [statistics.mean(x) for x in ma_reps if x]
    if reps_mean:
        print(f'  (a) matched random: mean R {statistics.mean(reps_mean):+.3f} | per-rep mean p05 {pct(reps_mean, .05):+.3f} '
              f'median {pct(reps_mean, .5):+.3f} p95 {pct(reps_mean, .95):+.3f}')
    if mb:
        print(f'  (b) random watchlist: mean R {statistics.mean(mb):+.3f}')
    # (c) SPY hold
    if sessions:
        spy = F.intraday('SPY')
        first = [b for b in spy if b['d'].isoformat() == sessions[0]]
        last = [b for b in spy if b['d'].isoformat() == sessions[-1]]
        if first and last:
            g = last[-1]['c'] * (1 - costs['slippage_pct']) / (first[0]['o'] * (1 + costs['slippage_pct']))
            print(f'  (c) SPY hold: SAR {1000 * g:.2f}')
    # (d) the #1 gainer at 10:00 each session
    dr = []
    for s in sessions:
        d = date.fromisoformat(s)
        v = F.View(d, 1)
        best_s, best_c = None, 0
        for sym in F.universe():
            t2, dd = v.today(sym), v.daily(sym)
            if len(t2) >= 2 and dd:
                c = t2[1]['c'] / dd[-1]['c'] - 1
                if c > best_c:
                    best_s, best_c = sym, c
        if best_s:
            b = bars_of(best_s)
            i = next((j for j, x in enumerate(b) if x['d'] == d and F.hhmm(x['end']) == '10:15'), None)
            r = sim_day_close(b, i, 0.03, costs) if i is not None else None
            if r is not None:
                dr.append(r)
    if dr:
        print(f'  (d) #1 gainer at 10:00: {len(dr)} days, mean R {statistics.mean(dr):+.3f}, sum R {sum(dr):+.2f}')
    # fidelity rubric
    fp = F.tdir(a.track) / 'fidelity.jsonl'
    if fp.exists():
        rows = [json.loads(x) for x in fp.read_text().splitlines() if x.strip()]
        items = {}
        for r in rows:
            for k, v in r['items'].items():
                items.setdefault(k, []).append(v)
        print('  fidelity: ' + ', '.join(f'{k}: {sum(v)}/{len(v)}' for k, v in sorted(items.items(), key=lambda x: int(x[0]))))
    if a.detail:
        for t in trades:
            print(f"   {t['entry_date']} {t['symbol']} R {t['r']} {t['exit_why']}")


if __name__ == '__main__':
    main()

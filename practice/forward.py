"""Forward discretionary paper-trading harness (PTDP protocol ``forward-discretionary-v1``).

Claude is the trader; this file is the deterministic side: data views limited to revealed bars, one
session clock, mechanical exits (method D1-D4), fills, costs, the 5 % halt, the PTDP gate and a
hash-chained journal. Paper only: nothing here can reach a broker (``ptdp.LIVE_EXECUTION_ENABLED``).

State (private, never committed): ``~/TradingLab_Data/forward/<track>/``
    account.json            cash, peak, halt, open and closed positions
    journal.jsonl           hash-chained record of every decision, reveal, fill and exit
    ptdp/                   PTDP report store (frozen reports + its own chain)
    <date>/session.json     the session clock, watchlist, decisions and pending orders
    <date>/reports/         report drafts

Commands (``python -m practice.forward <cmd> --track learning|eval --date YYYY-MM-DD ...``):
    open      check the plan hash against docs/forward/PLAN_LEDGER.md and start the session clock
    show      print the revealed bars, positions and mechanical checks (``--chart`` renders PNGs)
    gainers   the day's top-5 U3 gainers at 10:00 ET (only once that bar is revealed); ``--add``
    draft     write a PTDP report skeleton with the computed size; the trader fills the TODO fields
    decide    record a decision for symbols at the current bar (``--d SYM=action:why``)
    step      reveal exactly one 15m bar for every symbol on the clock (refused until all decided)
    status    account summary
    verify    check the journal and PTDP chains
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import engine as E

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'runtime'))
import ptdp  # noqa: E402
import terms_v53 as T  # noqa: E402
from ptdp_builder import NEGATION_RULES  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
ET = ZoneInfo('America/New_York')
HIST = os.environ.get('TRADINGLAB_SIP', os.path.expanduser('~/TradingLab_Data/alpaca_sip_r3'))
FWD = os.environ.get('TRADINGLAB_SIP_FWD', os.path.expanduser('~/TradingLab_Data/alpaca_sip_fwd'))
BASE = Path(os.environ.get('TRADINGLAB_FORWARD', os.path.expanduser('~/TradingLab_Data/forward')))
PROTOCOL = 'forward-discretionary-v1'
SAR_PER_USD = 3.75
START_USD = 1000 / SAR_PER_USD                     # 266.666... USD
COSTS = {  # FORWARD_PROTOCOL § 3; regulatory sell fees modelled as a $0.02 minimum on each side
    'primary': {'commission_pct': 0.0, 'commission_min': 0.02, 'commission_max': None, 'slippage_pct': 0.001},
    'stress': {'commission_pct': 0.0, 'commission_min': 0.02, 'commission_max': None, 'slippage_pct': 0.0025},
}
RULES = {'max_stop_pct': 0.03, 'room_r': 2.0, 'max_positions': 3, 'max_total_risk_pct': 0.03,
         'first_entry_end': '10:00', 'last_entry_end': '15:00', 'engulf_high_frac': 0.998, 'time_exit_sessions': 3,
         'volume_cap': 0.01, 'halt_pct': 0.05, 'sma_n': 200}
# NYSE early closes inside the forward window (13:00 ET). Bars after the close in the data are after-hours
# trades and are dropped. Holidays need no entry: they have no bars.
EARLY_CLOSE = {date(2026, 11, 27): 13 * 60, date(2026, 12, 24): 13 * 60, date(2027, 11, 26): 13 * 60}
FROZEN = ['practice/forward.py', 'practice/forward_scan.py', 'practice/forward_score.py', 'practice/test_forward.py',
          'scripts/forward_fetch.sh', 'docs/forward/FORWARD_METHOD_V1.md', 'docs/forward/FORWARD_PROTOCOL.md',
          'runtime/ptdp_protocols.json', 'runtime/ptdp.py', 'runtime/ptdp_schema.json']
MAX_WATCH = 8
TRIGGERS = ('pattern.engulf_bull', 'pattern.failed_bear', 'pattern.false_break', 'pattern.inside', 'pattern.fakey',
            'pattern.broken_buy', 'pattern.above_sell', 'pattern.pin', 'pattern.doji_bull', 'volume.above')


class Refused(RuntimeError):
    pass


# ---------------------------------------------------------------- data (merged history + forward fetch)

def _load(sym, tf):
    seen = {}
    for root in (HIST, FWD):
        p = os.path.join(root, sym, tf + '.json')
        if os.path.exists(p):
            with open(p) as f:
                for b in json.load(f)['bars']:
                    seen[b['t']] = b
    return [seen[k] for k in sorted(seen)]


def universe():
    return sorted(s for s in os.listdir(HIST) if os.path.isdir(os.path.join(HIST, s)) and s != 'SPY')


def daily_before(sym, d):
    return [x for x in E.daily_bars(_load(sym, 'daily')) if x['d'] < d]


def close_minute(d):
    return EARLY_CLOSE.get(d, 16 * 60)


def intraday(sym, minutes=15):
    out = []
    for b in E.rth_bars(_load(sym, f'{minutes}m'), minutes):
        if b['end'].hour * 60 + b['end'].minute <= close_minute(b['d']):
            b['last'] = b['end'].hour * 60 + b['end'].minute == close_minute(b['d'])
            out.append(b)
    return out


def session_ends(d):
    n = (close_minute(d) - 570) // 15
    return [bar_end(d, k) for k in range(n)]


def by_end(sym, d):
    return {b['end']: b for b in intraday(sym) if b['d'] == d}


def spy_sessions():
    return sorted({b['d'] for b in intraday('SPY')})


def bar_end(d, k):
    """End time (aware, ET) of 15m bar k (0 = 09:30-09:45) on session date d."""
    return datetime(d.year, d.month, d.day, 9, 30, tzinfo=ET) + timedelta(minutes=15 * (k + 1))


def iso(t):
    return t.isoformat()


def hhmm(t):
    return t.strftime('%H:%M')


class View:
    """Everything a decision may see: bars that ended at or before the cursor time. Nothing else."""

    def __init__(self, d, cursor):
        self.d, self.cursor = d, cursor
        self.now = bar_end(d, cursor) if cursor >= 0 else datetime(d.year, d.month, d.day, 9, 30, tzinfo=ET)
        self._c = {}

    def bars(self, sym, minutes=15):
        key = (sym, minutes)
        if key not in self._c:
            self._c[key] = [b for b in intraday(sym, minutes) if b['end'] <= self.now and b['d'] <= self.d]
        return self._c[key]

    def today(self, sym, minutes=15):
        return [b for b in self.bars(sym, minutes) if b['d'] == self.d]

    def daily(self, sym):
        return daily_before(sym, self.d)


def sma(values, n):
    return sum(values[-n:]) / n if len(values) >= n else None


# ---------------------------------------------------------------- state and journal

def tdir(track):
    if track not in ('learning', 'eval'):
        raise SystemExit('track must be learning or eval')
    p = BASE / track
    p.mkdir(parents=True, exist_ok=True)
    return p


def _canon(o):
    return json.dumps(o, sort_keys=True, ensure_ascii=False, separators=(',', ':'), default=str)


class Journal:
    def __init__(self, path):
        self.path = Path(path)
        self.prev, self.n = None, 0
        if self.path.exists():
            for line in self.path.read_text(encoding='utf-8').splitlines():
                e = json.loads(line)
                self.prev, self.n = e['sha256'], e['seq']

    def append(self, kind, payload):
        e = {'seq': self.n + 1, 'prev': self.prev, 'kind': kind, 'logged_utc': datetime.now(timezone.utc).isoformat(),
             'payload': payload}
        e['sha256'] = hashlib.sha256(_canon(e).encode()).hexdigest()
        with self.path.open('a', encoding='utf-8') as f:
            f.write(json.dumps(e, ensure_ascii=False, default=str) + '\n')
            f.flush()
            os.fsync(f.fileno())
        self.prev, self.n = e['sha256'], e['seq']
        return e

    @staticmethod
    def verify(path):
        prev = None
        for line in Path(path).read_text(encoding='utf-8').splitlines():
            e = json.loads(line)
            body = {k: v for k, v in e.items() if k != 'sha256'}
            if e['prev'] != prev or hashlib.sha256(_canon(body).encode()).hexdigest() != e['sha256']:
                return False, e['seq']
            prev = e['sha256']
        return True, None


def load_account(track):
    p = tdir(track) / 'account.json'
    if p.exists():
        return json.loads(p.read_text())
    return {'track': track, 'start_usd': START_USD, 'cash': START_USD, 'peak': START_USD, 'equity': START_USD,
            'halted': False, 'halted_at': None, 'positions': [], 'closed': [], 'sessions': []}


def save(path, obj):
    tmp = Path(str(path) + '.tmp')
    tmp.write_text(json.dumps(obj, indent=1, ensure_ascii=False, default=str))
    os.replace(tmp, path)


def sess_path(track, d):
    return tdir(track) / d.isoformat() / 'session.json'


def load_session(track, d):
    p = sess_path(track, d)
    if not p.exists():
        raise SystemExit(f'no session for {d}; run open first')
    return json.loads(p.read_text())


def gate_for(track):
    return ptdp.Gate(ptdp.ReportStore(tdir(track) / 'ptdp'))


def reissue(gate, sha):
    """Rebuild the permit the gate issued at decision time (a new process cannot hold the object).
    Allowed only if the store holds the protocol approval and no execution or refusal for it yet."""
    kinds = [e['kind'] for e in gate.store.entries if e['report_sha256'] == sha]
    if 'approval' not in kinds:
        raise Refused('no permit was issued for this report')
    if 'execution' in kinds or 'execution_refused' in kinds:
        raise Refused('permit already used or refused')
    r = gate.store.report(sha)
    sc = r['computed']['scenarios'][-1]
    p = ptdp.Permit(report_sha256=sha, report_id=r['report_id'], mode=r['mode'], symbol=r['header']['symbol'],
                    side=r['header']['side'], planned_price=sc['avg_entry'], stop=r['risk']['stop']['level'],
                    target=r['targets']['first']['price'], max_qty=sc['qty'], valid_until=r['decision']['valid_until'],
                    risk_per_unit=sc['risk_per_unit'], costs=r['risk']['costs'], _gate=gate)
    gate._issued[sha] = p
    return p


# ---------------------------------------------------------------- accounting

def fee(notional, costs):
    return ptdp.commission(notional, costs)


def equity(acct, marks):
    return acct['cash'] + sum(p['qty'] * marks.get(p['symbol'], p['last']) for p in acct['positions'])


def open_risk(acct):
    return sum(p['risk_usd'] for p in acct['positions'])


def account_state(acct, eq):
    return ptdp.AccountState(equity=eq, peak_equity=acct['peak'], cash=acct['cash'], halted=acct['halted'],
                             open_risk=open_risk(acct))


def close_position(acct, pos, price, at, why, costs, journal):
    """price: the raw bar price of the exit (open, target, close); slippage applied here."""
    fill = price * (1 - costs['slippage_pct'])
    exit_fee = fee(fill * pos['qty'], costs)
    proceeds = fill * pos['qty'] - exit_fee
    acct['cash'] += proceeds
    pnl = proceeds - pos['cost']
    r_unit = pos['qty'] * (pos['entry'] - pos['stop'])
    done = dict(pos, exit=round(fill, 6), exit_raw=price, exit_at=at, exit_why=why, exit_fee=exit_fee,
                pnl_usd=round(pnl, 6), r=round(pnl / r_unit, 4) if r_unit > 0 else None)
    acct['positions'] = [p for p in acct['positions'] if p['id'] != pos['id']]
    acct['closed'].append(done)
    journal.append('exit', done)
    gate_for(pos['track']).record_outcome(pos['report_sha256'], {k: done[k] for k in (
        'symbol', 'qty', 'entry', 'entry_at', 'exit', 'exit_at', 'exit_why', 'pnl_usd', 'r')} | {'real_money': False})
    return done


# ---------------------------------------------------------------- mechanical checks (method D1-D4)

def engulf_at_high(prev, bar, max_high):
    """D2: red bar whose body covers the previous green body; the higher high >= 99.8 % of the max since entry."""
    if prev is None or not (prev['c'] > prev['o'] and bar['c'] < bar['o']):
        return False
    covers = bar['o'] >= prev['c'] and bar['c'] <= prev['o']
    return covers and max(bar['h'], prev['h']) >= RULES['engulf_high_frac'] * max_high


def checks(pos, bar, prev):
    """Signals at this bar's close for an open position. Returns (exit_next_open_reason or None, notes)."""
    if bar['c'] < pos['stop']:
        return 'D3 close below stop', []
    if engulf_at_high(prev, bar, pos['max_high']):
        return 'D2 bearish engulfing at the highs', []
    return None, [f"stop {pos['stop']:.4f} close {bar['c']:.4f} target {pos['target']:.4f} max_high {pos['max_high']:.4f}"]


# ---------------------------------------------------------------- plan ledger

def ledger_row(d, track):
    text = (REPO / 'docs' / 'forward' / 'PLAN_LEDGER.md').read_text()
    for line in text.splitlines():
        cells = [c.strip(' `') for c in line.strip().strip('|').split('|')]
        if len(cells) >= 3 and cells[0] == d.isoformat() and cells[1].split()[0] == track:
            return cells[2]
    return None


def ledger_commit(sha):
    """(commit, commit time, on a remote branch) of the first commit that added the plan hash to the ledger."""
    out = subprocess.run(['git', '-C', str(REPO), 'log', '--all', '--format=%H %cI', '-S', sha, '--',
                          'docs/forward/PLAN_LEDGER.md'], capture_output=True, text=True).stdout.split('\n')
    rows = sorted((datetime.fromisoformat(t), h) for h, t in (x.split() for x in out if x.strip()))
    if not rows:
        return None, None, False
    t, h = rows[0]
    remote = subprocess.run(['git', '-C', str(REPO), 'branch', '-r', '--contains', h], capture_output=True, text=True).stdout
    return h, t, bool(remote.strip())


def plan_watchlist(text):
    """Symbols listed as '1. SYM ...' under the plan's '## Watchlist' heading."""
    out, inside = [], False
    for line in text.splitlines():
        if line.startswith('## '):
            inside = line.strip().lower() == '## watchlist'
            continue
        m = re.match(r'^\s*\d+\.\s+([A-Z][A-Z.]*)\b', line)
        if inside and m:
            out.append(m.group(1))
    return out


def frozen_diff():
    r = subprocess.run(['git', '-C', str(REPO), 'diff', '--quiet', 'forward-freeze-v1', '--'] + FROZEN)
    head = subprocess.run(['git', '-C', str(REPO), 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
    return r.returncode != 0, head


def freeze_time():
    out = subprocess.run(['git', '-C', str(REPO), 'log', '-1', '--format=%cI', 'forward-freeze-v1'],
                         capture_output=True, text=True)
    return datetime.fromisoformat(out.stdout.strip()) if out.returncode == 0 and out.stdout.strip() else None


# ---------------------------------------------------------------- commands

def cmd_open(a):
    d = date.fromisoformat(a.date)
    jdir = tdir(a.track)
    if sess_path(a.track, d).exists():
        raise SystemExit('session already open')
    other = 'eval' if a.track == 'learning' else 'learning'
    if (BASE / other / d.isoformat() / 'session.json').exists():
        raise SystemExit(f'{d} is already a {other}-track session; one track per day')
    acct = load_account(a.track)
    last = max((date.fromisoformat(x['date']) for x in acct['sessions']), default=None)
    if any(p.name > d.isoformat() for p in tdir(a.track).iterdir() if p.is_dir() and re.match(r'\d{4}-', p.name)):
        raise SystemExit('a later session already exists on this track; sessions run in date order')
    for p in tdir(a.track).iterdir():
        if p.is_dir() and re.match(r'\d{4}-', p.name) and p.name < d.isoformat():
            if not json.loads((p / 'session.json').read_text())['done']:
                raise SystemExit(f'session {p.name} is not finished')
    if acct['positions'] and last is not None:
        nxt = min((x for x in spy_sessions() if x > last), default=None)
        if nxt != d:
            raise SystemExit(f'positions are open: the next session must be {nxt}, so no bar of a position is skipped')
    plan = Path(a.plan)
    text = plan.read_text(encoding='utf-8')
    sha = hashlib.sha256(plan.read_bytes()).hexdigest()
    row = ledger_row(d, a.track)
    opening = datetime(d.year, d.month, d.day, 9, 30, tzinfo=ET)
    commit, committed, on_origin = ledger_commit(sha) if row == sha else (None, None, False)
    plan_ok = row == sha and committed is not None and committed < opening and on_origin
    watch = plan_watchlist(text)
    watch_from_plan = bool(watch)
    if a.track == 'eval':
        ft = freeze_time()
        if ft is None or ft >= opening:
            raise SystemExit('eval track: no forward-freeze-v1 tag before this session')
        changed, head = frozen_diff()
        if changed:
            raise SystemExit('eval track: frozen files differ from forward-freeze-v1')
        if not plan_ok:
            raise SystemExit(f'eval track: plan hash not on origin before the open (row={row}, sha={sha}, at={committed})')
        if a.watch:
            raise SystemExit('eval track: the watchlist comes from the plan file only')
    else:
        head = subprocess.run(['git', '-C', str(REPO), 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
        if not watch:
            watch = sorted(set(a.watch or []))
    if len(watch) > MAX_WATCH:
        raise SystemExit(f'watchlist has {len(watch)} names; the method allows {MAX_WATCH} (A4)')
    held = [p['symbol'] for p in acct['positions']]
    clock = sorted(set(watch + held + ['SPY']))
    ends = session_ends(d)
    spy = by_end('SPY', d)
    if any(t not in spy for t in ends):
        raise SystemExit(f'SPY is missing bars for {d}; fetch the day first')
    gaps = {}
    for s in clock:
        have = by_end(s, d)
        if not have:
            raise SystemExit(f'{s}: no 15m bars for {d}; fetch the day first')
        miss = [hhmm(t) for t in ends if t not in have]
        if miss:
            gaps[s] = miss
    sess = {'date': d.isoformat(), 'track': a.track, 'plan_sha256': sha, 'ledger_row': row, 'ledger_commit_sha': commit,
            'ledger_commit': committed.isoformat() if committed else None, 'ledger_on_origin': on_origin,
            'plan_before_open': plan_ok, 'code_head': head, 'watch_from_plan': watch_from_plan, 'bars': len(ends),
            'missing_bars': gaps, 'watch': watch, 'passed': {}, 'added': {}, 'cursor': -1, 'decisions': {}, 'orders': [],
            'exits': acct.pop('pending_exits', []), 'done': False}
    save(jdir / 'account.json', acct)
    (jdir / d.isoformat()).mkdir(exist_ok=True)
    save(sess_path(a.track, d), sess)
    Journal(jdir / 'journal.jsonl').append('open', {k: sess[k] for k in (
        'date', 'track', 'plan_sha256', 'ledger_commit_sha', 'ledger_commit', 'ledger_on_origin', 'plan_before_open',
        'code_head', 'watch_from_plan', 'watch', 'bars', 'missing_bars')} | {'held': held})
    print(f"session {d} open | plan before open: {plan_ok} | watch {watch} (from plan: {watch_from_plan}) | held {held}"
          + (f" | missing bars {gaps}" if gaps else ''))


def clock_symbols(sess, acct):
    live = [s for s in sess['watch'] + list(sess['added']) if s not in sess['passed']]
    return sorted(set(live + [p['symbol'] for p in acct['positions']]))


def cmd_show(a):
    d = date.fromisoformat(a.date)
    sess, acct = load_session(a.track, d), load_account(a.track)
    v = View(d, sess['cursor'])
    syms = a.sym or clock_symbols(sess, acct) + ['SPY']
    print(f"== {d} cursor {sess['cursor']} | last revealed bar ends {hhmm(v.now)} ET | equity {acct['equity']:.2f} USD "
          f"(SAR {acct['equity'] * SAR_PER_USD:.2f}) peak {acct['peak']:.2f} halted {acct['halted']}")
    for s in syms:
        bars = v.bars(s)
        closes = [b['c'] for b in bars]
        m = sma(closes, RULES['sma_n'])
        dd = v.daily(s)
        prev_close = dd[-1]['c'] if dd else None
        print(f"-- {s}: prev daily close {prev_close} | 15m SMA200 {m and round(m, 4)} | "
              f"{'ABOVE' if m and closes and closes[-1] > m else 'below/none'}")
        for b in (v.today(s) or bars)[-a.n:]:
            chg = f"{(b['c'] / prev_close - 1) * 100:+.2f}%" if prev_close else ''
            print(f"   {b['et'].strftime('%m-%d %H:%M')} o {b['o']:.4f} h {b['h']:.4f} l {b['l']:.4f} c {b['c']:.4f} v {int(b['v'])} {chg}")
        if a.five:
            for b in v.today(s, 5)[-a.five:]:
                print(f"     5m {hhmm(b['et'])} o {b['o']:.4f} h {b['h']:.4f} l {b['l']:.4f} c {b['c']:.4f} v {int(b['v'])}")
    for p in acct['positions']:
        print(f"POSITION {p['symbol']} qty {p['qty']:.6f} entry {p['entry']:.4f} stop {p['stop']:.4f} target {p['target']:.4f} "
              f"max_high {p['max_high']:.4f} sessions {p['sessions']} last {p['last']:.4f}")
    for o in sess['orders']:
        print(f"ORDER {o['symbol']} next open, planned {o['planned']:.4f} stop {o['stop']:.4f} target {o['target']:.4f}")
    for x in sess['exits']:
        print(f"EXIT PENDING {x['symbol']} at next open: {x['why']}")
    if a.chart:
        from .render import render
        out = tdir(a.track) / d.isoformat() / 'charts'
        out.mkdir(exist_ok=True)
        for s in syms:
            bars = v.bars(s)[-a.chart:]
            if bars:
                p = out / f"{s}_15m_{hhmm(v.now).replace(':', '')}.png"
                render(bars, str(p), f'{s} 15m to {hhmm(v.now)} ET {d}')
                print('chart', p)


def cmd_gainers(a):
    d = date.fromisoformat(a.date)
    sess = load_session(a.track, d)
    if sess['cursor'] < 1:
        raise SystemExit('the 10:00 screen needs the 09:45-10:00 bar revealed (cursor >= 1)')
    v = View(d, 1)  # the screen uses bars closed by 10:00 only, whatever the cursor
    rows = []
    for s in universe():
        t = [b for b in v.today(s) if b['end'] == v.now]
        dd = v.daily(s)
        if t and dd:
            rows.append((t[0]['c'] / dd[-1]['c'] - 1, s))
    top = [x for x in sorted(rows, reverse=True) if x[0] > 0][:5]
    for chg, s in top:
        print(f'{s} {chg * 100:+.2f}% at 10:00')
    if a.add:
        if not a.note:
            raise SystemExit('a name added at 10:00 needs a written plan (--note)')
        if a.add not in [s for _, s in top]:
            raise SystemExit('only the top-5 at 10:00 can be added (method A2)')
        sess['added'][a.add] = {'note': a.note, 'at': iso(bar_end(d, sess['cursor']))}
        save(sess_path(a.track, d), sess)
        Journal(tdir(a.track) / 'journal.jsonl').append('add', {'date': a.date, 'symbol': a.add, 'note': a.note,
                                                                'cursor': sess['cursor']})
        print('added', a.add)


def _ref(rid, relation_ar, classification='مستنبطة'):
    return {'term': T.spoken_term(rid), 'rule_id': rid, 'source': f'runtime/COURSE_RULE_REGISTRY_V08.json {rid}',
            'classification': classification, 'relation_ar': relation_ar}


def cmd_draft(a):
    d = date.fromisoformat(a.date)
    sess, acct = load_session(a.track, d), load_account(a.track)
    v = View(d, sess['cursor'])
    if a.trigger not in TRIGGERS:
        raise SystemExit(f'trigger must be one of {TRIGGERS} (method B1)')
    last = v.today(a.sym)[-1]
    price = last['c']
    costs = COSTS['primary']
    qty = ptdp.size_for_risk(price, a.stop, acct['equity'], costs, 0.01)
    qty = min(qty, (acct['cash'] - 0.05) / (price * (1 + costs['slippage_pct'])))
    t_now = iso(v.now)
    nxt = iso(bar_end(d, sess['cursor'] + 1))
    TODO = 'TODO'
    out = tdir(a.track) / d.isoformat() / 'reports'
    out.mkdir(exist_ok=True)
    rid = f"{a.track}-{a.date}-{a.sym}-{hhmm(v.now).replace(':', '')}"
    charts = draw_report_charts(v, a, out, rid, price)
    neg = a.trigger in NEGATION_RULES
    told = {'present': True, 'factor_ar': TODO, 'how_ar': TODO, 'at': t_now, 'level': price, 'by_close': True,
            'complete': True}
    other = {'present': False, 'how_ar': TODO}
    rep = {
        'schema': 'tradinglab.ptdp.v1', 'report_id': rid,
        'mode': 'historical_experiment', 'experimental_protocol': PROTOCOL,
        'agent': {'name': 'claude', 'model': None, 'version': 'forward-method-v1'},
        'header': {'asset_name': TODO, 'symbol': a.sym, 'market': 'US', 'price': price, 'currency': 'USD',
                   'analysis_time': t_now, 'timezone': 'America/New_York', 'data_cutoff': t_now,
                   'data_source': 'Alpaca SIP historical (free feed), revealed bars only', 'market_status': 'مفتوح',
                   'opportunity_type': TODO, 'side': 'long', 'pattern_status': 'مكتمل'},
        'htf': {'trend_ar': TODO, 'timeframe': 'يومي',
                'buyer_zone': {'lo': a.zone[0], 'hi': a.zone[1], 'type_ar': TODO, 'rule_id': a.zone_rule,
                               'timeframe': 'يومي', 'formed': TODO, 'why_ar': TODO},
                'seller_zone': {'lo': a.seller[0], 'hi': a.seller[1], 'type_ar': TODO, 'rule_id': a.seller_rule,
                                'timeframe': 'يومي', 'formed': TODO, 'why_ar': TODO},
                'zone_state': TODO, 'zone_state_evidence_ar': TODO, 'tf_alignment_ar': TODO, 'why_here_ar': TODO},
        'golden_rule': {'negation_of_negative': told if neg else other, 'positive': other if neg else told},
        'entry_trigger': {'rule_id': a.trigger, 'timeframe': '15m', 'at': t_now, 'level': price,
                          'description_ar': T.spoken_term(a.trigger) + ' ' + TODO},
        'patterns': [{'rule_id': a.trigger, 'name_ar': T.spoken_term(a.trigger), 'timeframe': '15m',
                      'candles': [iso(b['end']) for b in v.today(a.sym)[-2:]], 'levels': {},
                      'confirm_level': price, 'invalidation_level': a.stop, 'volume_ar': TODO,
                      'relation_to_htf_ar': TODO}],
        'confluence_ar': TODO,
        'opposing_evidence': [{'factor_ar': TODO, 'kind': TODO, 'blocking': TODO, 'why_not_blocking_ar': TODO}],
        'execution_plan': {'capital': round(acct['equity'], 2),
                           'orders': [{'price': price, 'qty': round(qty, 6), 'type': 'next_open',
                                       'validity_ar': 'صالح لافتتاح الشمعة التالية فقط'}],
                           'allocation_rationale_ar': 'أمر واحد، الحساب صغير وما نقسم الكمية',
                           'cancel_conditions_ar': TODO},
        'risk': {'stop': {'level': a.stop, 'reason_ar': TODO, 'confirm_timeframe': '15m', 'mechanism': 'close'},
                 'costs': costs,
                 'gap_risk_ar': 'الوقف بإغلاق شمعة ربع ساعة، فالتنفيذ عند الوقف غير مضمون، وأي فجوة ممكن تزيد الخسارة',
                 'portfolio_impact_ar': TODO, 'claimed': {}},
        'targets': {'first': {'price': a.target, 'rationale_ar': TODO, 'exit_fraction': 1.0}, 'next': [],
                    'management_ar': 'عند الهدف نخرج بالكمية كلها، ولا ننقل الوقف'},
        'scenarios': {'positive_ar': TODO, 'negative_ar': TODO, 'neutral_ar': TODO,
                      'partial_fill_ar': 'إذا تنفذ جزء من الكمية نبقي نفس الوقف والهدف'},
        'methodology_refs': [_ref(a.zone_rule, 'منطقة المشتري اللي نتداول منها'),
                             _ref(a.seller_rule, 'أقرب بائع فوق، يحدد الهدف'),
                             _ref(a.trigger, 'شرط الدخول على فاصل ربع ساعة'),
                             _ref('method.stop', 'الوقف تحت أدنى نقطة بين النموذج والإغلاق')],
        'evidence': {'charts': charts, 'notes': TODO},
        'decision': {'status': 'complete_awaiting_approval', 'reasons_ar': [TODO], 'valid_until': nxt,
                     'invalidate_if_ar': TODO, 'approval_question_ar': ptdp.APPROVAL_QUESTION_AR},
    }
    p = out / f"{rid}.json"
    p.write_text(json.dumps(rep, ensure_ascii=False, indent=1))
    r_ps = price - a.stop
    worst = price + 0.5 * r_ps * 1.0  # the gate accepts a fill up to 0.5R above the plan
    if (worst * (1 + costs['slippage_pct']) - a.stop) / (worst * (1 + costs['slippage_pct'])) > RULES['max_stop_pct']:
        print(f'  WARNING: a fill up to 0.5R above the plan would make the stop wider than 3 % (C3); leave margin')
    print(f'draft {p}\n  entry(planned) {price:.4f} stop {a.stop:.4f} ({r_ps / price * 100:.2f} %) target {a.target:.4f} '
          f'({(a.target - price) / r_ps:.2f}R) qty {qty:.6f} risk ~{qty * r_ps:.2f} USD')


def draw_report_charts(v, a, out, rid, price):
    """Actual chart evidence for the report: daily (closed bars before the session) with the buyer and seller
    zones, and 15m (revealed bars only) with the planned entry, stop and target."""
    from .render import render
    days = v.daily(a.sym)[-120:]
    bars = v.bars(a.sym)[-80:]
    zones = [{'lo': a.zone[0], 'hi': a.zone[1], 'side': 'buy', 'label': a.zone_rule},
             {'lo': a.seller[0], 'hi': a.seller[1], 'side': 'sell', 'label': a.seller_rule}]
    lines = [{'y': price, 'color': (30, 30, 200), 'label': 'entry'}, {'y': a.stop, 'color': (200, 30, 30), 'label': 'stop'},
             {'y': a.target, 'color': (30, 150, 30), 'label': 'target'}]
    p1, p2 = out / f'{rid}_daily.png', out / f'{rid}_15m.png'
    render(days, str(p1), f'{a.sym} DAILY (closed before {v.d})', zones=zones)
    render(bars, str(p2), f'{a.sym} 15m to {hhmm(v.now)} ET {v.d}', zones=zones, lines=lines)
    return [{'timeframe': '1d', 'from': iso(datetime(days[0]['d'].year, days[0]['d'].month, days[0]['d'].day, tzinfo=ET)),
             'to': iso(datetime(days[-1]['d'].year, days[-1]['d'].month, days[-1]['d'].day, 16, tzinfo=ET)), 'ref': p1.name},
            {'timeframe': '15m', 'from': iso(bars[0]['et']), 'to': iso(bars[-1]['end']), 'ref': p2.name}]


def _todo_left(obj):
    s = json.dumps(obj, ensure_ascii=False)
    return 'TODO' in s


def place_order(a, d, sess, acct, sym, report_path, journal):
    """Method B and C checks, then the PTDP gate. Returns a short result string."""
    v = View(d, sess['cursor'])
    if sess['cursor'] < 0:
        raise Refused('no bar revealed yet')
    end = hhmm(v.now)
    if end < RULES['first_entry_end']:
        raise Refused(f'B5: first tradable bar ends {RULES["first_entry_end"]} ET')
    if end > RULES['last_entry_end']:
        raise Refused(f'B7: no new entry after the {RULES["last_entry_end"]} bar')
    if acct['halted']:
        raise Refused('5 % drawdown halt is active')
    if len(acct['positions']) + len(sess['orders']) >= RULES['max_positions']:
        raise Refused('C5: at most 3 positions')
    if any(o['symbol'] == sym for o in sess['orders']) or any(p['symbol'] == sym for p in acct['positions']):
        raise Refused('already holding or ordered')
    rep = json.loads(Path(report_path).read_text())
    if _todo_left(rep):
        raise Refused('report still has TODO fields')
    rdir = Path(report_path).parent
    if not all((rdir / c['ref']).exists() for c in rep['evidence']['charts']):
        raise Refused('the report cites chart files that do not exist')
    if rep['header']['symbol'] != sym or rep['header']['analysis_time'] != iso(v.now):
        raise Refused('report symbol or analysis time does not match the current bar')
    trig = rep['entry_trigger']['rule_id']
    if trig not in TRIGGERS:
        raise Refused('B1: trigger is not a registry pattern')
    bars = v.bars(sym)
    m = sma([b['c'] for b in bars], RULES['sma_n'])
    planned, stop, target = bars[-1]['c'], rep['risk']['stop']['level'], rep['targets']['first']['price']
    if m is None or planned <= m:
        raise Refused(f'B4: close {planned} not above the 15m SMA200 {m}')
    if (planned - stop) / planned > RULES['max_stop_pct']:
        raise Refused('C3: stop wider than 3 % at the planned entry')
    if target - planned < RULES['room_r'] * (planned - stop):
        raise Refused('B8: target is less than 2R from the planned entry')
    eq = acct['equity']
    if open_risk(acct) + eq * 0.01 > eq * RULES['max_total_risk_pct'] + 1e-9:
        raise Refused('C5: total open risk would exceed 3 %')
    gate = gate_for(a.track)
    review = gate.submit(rep, account_state(acct, eq), now=iso(v.now))
    rec = {'symbol': sym, 'report_sha256': review.sha256, 'status': review.status, 'ok': review.ok,
           'errors': review.errors, 'warnings': review.warnings, 'cursor': sess['cursor']}
    journal.append('ptdp_submit', rec)
    if not review.permit:
        raise Refused(f'PTDP gate: {review.errors or review.status}')
    sess['orders'].append({'symbol': sym, 'report_sha256': review.sha256, 'planned': planned, 'stop': stop,
                           'target': target, 'placed_cursor': sess['cursor']})
    return f'order placed, report {review.sha256[:12]}'


def cmd_decide(a):
    d = date.fromisoformat(a.date)
    sess, acct = load_session(a.track, d), load_account(a.track)
    if sess['done']:
        raise SystemExit('session finished')
    v = View(d, sess['cursor'])
    at = 'pre' if sess['cursor'] < 0 else hhmm(v.now)
    if a.at != at:
        raise SystemExit(f'--at must quote the last revealed bar end ({at}); read the bar first')
    journal = Journal(tdir(a.track) / 'journal.jsonl')
    held = {p['symbol'] for p in acct['positions']}
    reports = dict(x.split('=', 1) for x in (a.report or []))
    dec = sess['decisions'].setdefault(str(sess['cursor']), {})
    items = []
    on_clock = set(clock_symbols(sess, acct))
    for item in a.d:  # validate every item before acting on any
        m = re.match(r'^([A-Z.]+)=(\w+):(.+)$', item, re.S)
        if not m:
            raise SystemExit(f'bad --d {item!r}; use SYM=action:why')
        sym, action, why = m.groups()
        if sym not in on_clock:
            raise SystemExit(f'{sym} is not on the clock (watchlist, 10:00 additions, positions)')
        if sym in dec:
            raise SystemExit(f'{sym} already decided at this bar; decisions are not edited')
        allowed = ('hold', 'exit') if sym in held else ('watch', 'pass', 'order')
        if action not in allowed:
            raise SystemExit(f'{sym}: action must be one of {allowed}')
        items.append((sym, action, why))
    for sym, action, why in items:
        result = action
        try:
            if action == 'order':
                if sym not in reports:
                    raise Refused('an order needs --report SYM=path (PTDP)')
                result = place_order(a, d, sess, acct, sym, reports[sym], journal)
            elif action == 'pass':
                sess['passed'][sym] = {'cursor': sess['cursor'], 'why': why}
            elif action == 'exit':
                sess['exits'].append({'symbol': sym, 'why': f'discretionary (deviation): {why}'})
        except Refused as e:
            result = f'REFUSED: {e}'
            action = 'refused_order'
        dec[sym] = {'action': action, 'why': why, 'result': result}
        journal.append('decision', {'date': a.date, 'cursor': sess['cursor'], 'at': at, 'symbol': sym,
                                    'action': action, 'why': why, 'result': result})
        print(f'{sym}: {result}')
    save(sess_path(a.track, d), sess)
    missing = [s for s in clock_symbols(sess, acct) if s not in dec and s not in sess['passed']]
    print('undecided:', missing or 'none')


def cmd_step(a):
    d = date.fromisoformat(a.date)
    sess, acct = load_session(a.track, d), load_account(a.track)
    if sess['done']:
        raise SystemExit('session finished')
    k = sess['cursor']
    if k >= 0:
        dec = sess['decisions'].get(str(k), {})
        missing = [s for s in clock_symbols(sess, acct) if s not in dec]
        if missing:
            raise SystemExit(f'decide first for: {missing}')
    k += 1
    journal = Journal(tdir(a.track) / 'journal.jsonl')
    costs = COSTS['primary']
    ends = session_ends(d)
    t_open, t_end = ends[k] - timedelta(minutes=15), ends[k]
    last_bar = k == len(ends) - 1
    allb, missing = {}, []
    for s in set(clock_symbols(sess, acct) + [o['symbol'] for o in sess['orders']] + ['SPY']):
        b = by_end(s, d).get(t_end)
        if b is None:
            missing.append(s)   # no trade printed in this bar (halt or no volume): nothing is revealed or filled
        else:
            allb[s] = b
    log = [f'NO BAR (no trades) for {sorted(missing)}'] if missing else []
    # 1. exits pending from the previous close (D2, D3, discretionary): next open
    waiting = []
    for x in sess['exits']:
        pos = next((p for p in acct['positions'] if p['symbol'] == x['symbol']), None)
        if pos and x['symbol'] not in allb:
            waiting.append(x)   # exits at the first bar that trades
        elif pos:
            done = close_position(acct, pos, allb[x['symbol']]['o'], iso(t_open), x['why'], costs, journal)
            log.append(f"EXIT {x['symbol']} at open {done['exit']:.4f}: {x['why']} | R {done['r']}")
    sess['exits'] = waiting
    # 2. orders: fill at this bar's open through the permit
    eq_before = equity(acct, {})
    gate = gate_for(a.track) if sess['orders'] else None
    for o in sess['orders']:
        b = allb.get(o['symbol'])
        try:
            if b is None:
                raise ptdp.PTDPError('no bar at the fill time; the permit expires unused')
            fill = b['o'] * (1 + costs['slippage_pct'])
            if (fill - o['stop']) / fill > RULES['max_stop_pct']:
                raise ptdp.PTDPError('C3: stop wider than 3 % at the fill')
            permit = reissue(gate, o['report_sha256'])
            qty = permit.redeem(o['symbol'], fill, o['stop'], o['target'], iso(t_open), account_state(acct, eq_before))
            cap = RULES['volume_cap'] * b['v']
            partial = qty > cap
            qty = min(qty, cap, (acct['cash'] - 0.02) / fill)
            if qty <= 0:
                raise ptdp.PTDPError('no quantity after volume and cash limits')
            entry_fee = fee(fill * qty, costs)
            cost = fill * qty + entry_fee
            acct['cash'] -= cost
            pos = {'id': f"{d.isoformat()}-{o['symbol']}-{k}", 'symbol': o['symbol'], 'qty': qty, 'entry': fill,
                   'entry_raw': b['o'], 'entry_at': iso(t_open), 'entry_date': d.isoformat(), 'stop': o['stop'],
                   'target': o['target'], 'report_sha256': o['report_sha256'], 'entry_fee': entry_fee, 'cost': cost,
                   'risk_usd': qty * (fill - o['stop']) + entry_fee + fee(o['stop'] * qty, costs)
                   + costs['slippage_pct'] * o['stop'] * qty,
                   'max_high': b['h'], 'last': b['o'], 'sessions': 0, 'partial_fill': partial, 'track': a.track}
            acct['positions'].append(pos)
            journal.append('fill', pos)
            log.append(f"FILL {o['symbol']} qty {qty:.6f} at {fill:.4f} (open {b['o']:.4f}) stop {o['stop']} target {o['target']}"
                       + (' PARTIAL (1 % volume cap)' if partial else ''))
        except (ptdp.PTDPError, Refused) as e:
            journal.append('order_refused', {'symbol': o['symbol'], 'report_sha256': o['report_sha256'], 'why': str(e)})
            gate.record_outcome(o['report_sha256'], {'symbol': o['symbol'], 'filled': False, 'why': str(e), 'at': iso(t_open)})
            log.append(f"ORDER {o['symbol']} NOT FILLED: {e}")
    sess['orders'] = []
    # 3. positions: target intrabar (D1), then the close checks (D2, D3), then the time exit (D4)
    prev_bars = {}
    for pos in list(acct['positions']):
        s = pos['symbol']
        b = allb.get(s)
        if b is None:
            if last_bar and pos['sessions'] >= RULES['time_exit_sessions']:
                log.append(f'{s}: D4 due but no bar at the close; exits at the next bar that trades')
                sess['exits'].append({'symbol': s, 'why': 'D4 time exit (no bar at the 3rd session close)'})
            continue
        hist = [x for x in intraday(s) if x['end'] <= t_end]
        prev = hist[-2] if len(hist) >= 2 and pos['entry_at'] < iso(hist[-1]['et']) else None
        prev_bars[s] = prev
        new_this_bar = pos['entry_at'] == iso(t_open)
        if not new_this_bar and b['o'] >= pos['target']:
            done = close_position(acct, pos, b['o'], iso(t_open), 'D1 target (gap through, at the open)', costs, journal)
            log.append(f"EXIT {s} D1 target gap at {done['exit']:.4f} | R {done['r']}")
            continue
        if b['h'] >= pos['target']:
            done = close_position(acct, pos, pos['target'], iso(t_end), 'D1 target', costs, journal)
            log.append(f"EXIT {s} D1 target at {done['exit']:.4f} | R {done['r']}")
            continue
        pos['max_high'] = max(pos['max_high'], b['h'])
        pos['last'] = b['c']
        why, notes = checks(pos, b, prev)
        if last_bar and pos['sessions'] >= RULES['time_exit_sessions']:
            done = close_position(acct, pos, b['c'], iso(t_end), 'D4 time exit at the close of the 3rd session', costs, journal)
            log.append(f"EXIT {s} D4 time at {done['exit']:.4f} | R {done['r']}")
            continue
        if why:
            if last_bar:
                why += ' (exit at the next session open)'
            sess['exits'].append({'symbol': s, 'why': why})
            log.append(f'SIGNAL {s}: {why} -> exit at the next open')
        else:
            log.append(f'{s}: ' + '; '.join(notes))
    # 4. mark to market at this close, peak and halt
    marks = {s: b['c'] for s, b in allb.items()}
    for p in acct['positions']:
        if p['symbol'] in marks:
            p['last'] = marks[p['symbol']]
    eq = equity(acct, marks)
    acct['equity'] = eq
    acct['peak'] = max(acct['peak'], eq)
    dd = 1 - eq / acct['peak']
    if dd >= RULES['halt_pct'] and not acct['halted']:
        acct['halted'], acct['halted_at'] = True, iso(t_end)
        log.append(f'HALT: drawdown {dd * 100:.2f} % from peak')
    sess['cursor'] = k
    reveal = {s: {x: allb[s][x] for x in ('o', 'h', 'l', 'c', 'v')} for s in sorted(allb)}
    journal.append('reveal', {'date': d.isoformat(), 'cursor': k, 'bar_end': iso(t_end), 'bars': reveal, 'no_bar': sorted(missing),
                              'equity': round(eq, 6), 'peak': round(acct['peak'], 6), 'halted': acct['halted']})
    if last_bar:
        for p in acct['positions']:
            p['sessions'] += 1
        acct['pending_exits'] = sess['exits']   # a signal on the last close exits at the next session's open
        sess['exits'] = []
        sess['done'] = True
        acct['sessions'].append({'date': d.isoformat(), 'equity': round(eq, 6), 'plan_before_open': sess['plan_before_open']})
        journal.append('close', {'date': d.isoformat(), 'equity': round(eq, 6), 'open_positions': len(acct['positions'])})
        log.append(f'SESSION CLOSED equity {eq:.2f} USD = SAR {eq * SAR_PER_USD:.2f}')
    save(sess_path(a.track, d), sess)
    save(tdir(a.track) / 'account.json', acct)
    print(f"revealed bar {k} ending {hhmm(t_end)} ET | equity {eq:.4f} USD (SAR {eq * SAR_PER_USD:.2f}) dd {dd * 100:.2f} %")
    for line in log:
        print('  ' + line)
    for s in sorted(allb):
        b = allb[s]
        print(f"  {s:6} o {b['o']:.4f} h {b['h']:.4f} l {b['l']:.4f} c {b['c']:.4f} v {int(b['v'])}")


def cmd_status(a):
    acct = load_account(a.track)
    closed = acct['closed']
    rs = [c['r'] for c in closed if c['r'] is not None]
    print(f"{a.track}: equity {acct['equity']:.4f} USD = SAR {acct['equity'] * SAR_PER_USD:.2f} | peak {acct['peak']:.4f} | "
          f"halted {acct['halted']} | sessions {len(acct['sessions'])} | trades {len(closed)} | "
          f"sum R {sum(rs):+.2f} | open {len(acct['positions'])}")
    for c in closed:
        print(f"  {c['entry_date']} {c['symbol']} {c['entry']:.4f} -> {c['exit']:.4f} {c['exit_why']} R {c['r']} pnl {c['pnl_usd']:+.4f}")


def replay_cash(journal_path):
    """Cash and open quantities rebuilt from the journal's fills and exits alone (independent of account.json)."""
    cash, open_ = START_USD, {}
    for line in Path(journal_path).read_text(encoding='utf-8').splitlines():
        e = json.loads(line)
        x = e['payload']
        if e['kind'] == 'fill':
            cash -= x['qty'] * x['entry'] + x['entry_fee']
            open_[x['id']] = x['qty']
        elif e['kind'] == 'exit':
            cash += x['qty'] * x['exit'] - x['exit_fee']
            open_.pop(x['id'], None)
    return cash, open_


def cmd_verify(a):
    d = tdir(a.track)
    j = d / 'journal.jsonl'
    ok, bad = Journal.verify(j) if j.exists() else (True, None)
    store = ptdp.ReportStore(d / 'ptdp')
    acct = load_account(a.track)
    cash, open_ = replay_cash(j) if j.exists() else (START_USD, {})
    cash_ok = abs(cash - acct['cash']) < 1e-6 and set(open_) == {p['id'] for p in acct['positions']}
    print(f'journal chain ok: {ok} {bad or ""} | ptdp chain ok: {store.verify_chain()} ({len(store.entries)} entries) | '
          f'cash from journal {cash:.6f} vs account {acct["cash"]:.6f}: {"ok" if cash_ok else "MISMATCH"}')
    return 0 if ok and store.verify_chain() and cash_ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)

    def p(name, fn):
        x = sub.add_parser(name)
        x.add_argument('--track', required=True)
        x.set_defaults(fn=fn)
        x.add_argument('--date', required=name not in ('status', 'verify'))
        return x
    o = p('open', cmd_open); o.add_argument('--plan', required=True); o.add_argument('--watch', nargs='*')
    s = p('show', cmd_show); s.add_argument('--sym', nargs='*'); s.add_argument('--n', type=int, default=8)
    s.add_argument('--five', type=int, default=0); s.add_argument('--chart', type=int, default=0)
    g = p('gainers', cmd_gainers); g.add_argument('--add'); g.add_argument('--note')
    dr = p('draft', cmd_draft)
    dr.add_argument('--sym', required=True); dr.add_argument('--stop', type=float, required=True)
    dr.add_argument('--target', type=float, required=True); dr.add_argument('--trigger', required=True)
    dr.add_argument('--zone-rule', required=True); dr.add_argument('--zone', nargs=2, type=float, required=True)
    dr.add_argument('--seller-rule', required=True); dr.add_argument('--seller', nargs=2, type=float, required=True)
    de = p('decide', cmd_decide); de.add_argument('--at', required=True); de.add_argument('--d', action='append', required=True)
    de.add_argument('--report', action='append')
    p('step', cmd_step)
    p('status', cmd_status)
    p('verify', cmd_verify)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == '__main__':
    sys.exit(main() or 0)

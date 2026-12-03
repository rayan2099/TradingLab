"""Tests for the forward paper-trading harness on synthetic bars (no market data).

    python3 -m unittest practice.test_forward
"""
import contextlib
import io
import json
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from practice import forward as F

SESSIONS = [date(2026, 11, d) for d in (9, 10, 11, 12, 13, 16, 17, 18, 19, 20, 23, 24, 25, 27, 30)]
D = date(2026, 11, 20)  # session index 9: nine sessions of 15m history before it (234 bars > SMA200)


def utc(d, minute_of_day_et):
    # November 2026 after the DST change: ET = UTC-5
    return (datetime(d.year, d.month, d.day, tzinfo=timezone.utc) + timedelta(minutes=minute_of_day_et + 300)).strftime('%Y-%m-%dT%H:%M:%SZ')


def write(root, sym, tf, bars):
    p = Path(root) / sym
    p.mkdir(parents=True, exist_ok=True)
    (p / f'{tf}.json').write_text(json.dumps({'bars': bars}))


def make_data(root, day_bars, later=None, syms=('AAA',), vol=100000, drop=()):
    """AAA: gentle 15m uptrend 90 -> ~99 before D, then ``day_bars`` [(o,h,l,c)] on D (rest flat green),
    then ``later`` {date: [(o,h,l,c)]} or flat green bars. SPY flat."""
    fifteen, daily = [], []
    px = 90.0
    for d in SESSIONS:
        rows = []
        if d < D:
            for k in range(26):
                o = px; c = px + 0.035; rows.append((o, c + 0.02, o - 0.02, c)); px = c
        else:
            spec = day_bars if d == D else (later or {}).get(d, [])
            rows = list(spec)
            last = rows[-1][3] if rows else px
            while len(rows) < 26:
                rows.append((last, last + 0.01, last - 0.005, last + 0.005)); last += 0.005
            px = rows[-1][3]
        for k, (o, h, l, c) in enumerate(rows):
            if (d, k) not in drop:
                fifteen.append({'t': utc(d, 570 + 15 * k), 'o': o, 'h': h, 'l': l, 'c': c, 'v': vol})
        daily.append({'t': f'{d.isoformat()}T05:00:00Z', 'o': rows[0][0], 'h': max(r[1] for r in rows),
                      'l': min(r[2] for r in rows), 'c': rows[-1][3], 'v': 2600000})
    pre = [{'t': f'{(date(2026, 8, 1) + timedelta(days=i)).isoformat()}T04:00:00Z', 'o': 80 + i * 0.1, 'h': 80.5 + i * 0.1,
            'l': 79.5 + i * 0.1, 'c': 80.2 + i * 0.1, 'v': 2000000} for i in range(60)]
    for sym in syms:
        write(root, sym, '15m', fifteen)
        write(root, sym, '5m', [])
        write(root, sym, 'daily', pre + daily)
    spy15 = [{'t': utc(d, 570 + 15 * k), 'o': 500, 'h': 501, 'l': 499, 'c': 500, 'v': 1e6} for d in SESSIONS for k in range(26)]
    write(root, 'SPY', '15m', spy15)
    write(root, 'SPY', '5m', [])
    write(root, 'SPY', 'daily', [{'t': f'{d.isoformat()}T05:00:00Z', 'o': 500, 'h': 501, 'l': 499, 'c': 500, 'v': 1e7} for d in SESSIONS])


ENTRY_DAY = [(99.5, 99.8, 99.0, 99.2), (99.1, 100.1, 99.05, 100.0)]  # red, then a green engulfing closing 100.00


class Harness(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self._saved = (F.HIST, F.FWD, F.BASE)
        F.HIST, F.FWD, F.BASE = str(root / 'hist'), str(root / 'fwd'), root / 'forward'
        (root / 'hist').mkdir()
        self.plan = root / 'plan.md'
        self.plan.write_text('synthetic plan')

    def tearDown(self):
        F.HIST, F.FWD, F.BASE = self._saved
        self.tmp.cleanup()

    def run_cmd(self, *args, d=D):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            F.main(list(args) + ['--track', 'learning', '--date', d.isoformat()])
        return buf.getvalue()

    def sess(self, d=D):
        return F.load_session('learning', d)

    def at(self, d=D):
        k = self.sess(d)['cursor']
        return 'pre' if k < 0 else F.hhmm(F.bar_end(d, k))

    def decide(self, *items, d=D, report=None):
        args = ['decide', '--at', self.at(d)]
        for it in items:
            args += ['--d', it]
        if report:
            args += ['--report', report]
        return self.run_cmd(*args, d=d)

    def open_to_10(self, day_bars=ENTRY_DAY, later=None):
        make_data(F.HIST, day_bars, later)
        self.run_cmd('open', '--plan', str(self.plan), '--watch', 'AAA')
        self.run_cmd('step')
        self.decide('AAA=watch:reading the open')
        self.run_cmd('step')

    def order(self, stop=99.0, target=102.2, sym='AAA'):
        self.run_cmd('draft', '--sym', sym, '--stop', str(stop), '--target', str(target), '--trigger', 'pattern.engulf_bull',
                     '--zone-rule', 'zone.prior_low', '--zone', '98', '99', '--seller-rule', 'zone.prior_high', '--seller', '103', '104')
        p = next((F.BASE / 'learning' / D.isoformat() / 'reports').glob(f'*-{sym}-*.json'))
        s = p.read_text()
        for a, b in (('"from": "TODO"', '"from": "2026-11-01T09:30:00-05:00"'), ('"formed": "TODO"', '"formed": "2026-11-12"'),
                     ('"ref": "TODO"', '"ref": "synthetic"'), ('"opportunity_type": "TODO"', '"opportunity_type": "شراء من منطقة مقابلة"'),
                     ('"asset_name": "TODO"', '"asset_name": "سهم تجريبي"'), ('"zone_state": "TODO"', '"zone_state": "مختبرة"'),
                     ('"kind": "TODO"', '"kind": "seller_zone"'), ('"blocking": "TODO"', '"blocking": false'),
                     ('TODO', 'نص عربي تجريبي للاختبار')):
            s = s.replace(a, b)
        p.write_text(s)
        return self.decide(f'{sym}=order:engulfing at the zone', report=f'{sym}={p}')

    def step_hold(self, n=1, d=D):
        out = ''
        for _ in range(n):
            acct = F.load_account('learning')
            held = {p['symbol'] for p in acct['positions']}
            sess = self.sess(d)
            done = sess['decisions'].get(str(sess['cursor']), {})
            items = [f'{s}=hold:checked' if s in held else f'{s}=watch:checked'
                     for s in F.clock_symbols(sess, acct) if s not in done]
            if items:
                self.decide(*items, d=d)
            out += self.run_cmd('step', d=d)
        return out

    # ------------------------------------------------------------ tests

    def test_view_never_shows_a_future_bar(self):
        self.open_to_10()
        v = F.View(D, self.sess()['cursor'])
        today = v.today('AAA')
        self.assertEqual(len(today), 2)
        self.assertTrue(all(b['end'] <= v.now for b in v.bars('AAA')))

    def test_step_refused_until_every_symbol_decided_and_at_quotes_the_bar(self):
        make_data(F.HIST, ENTRY_DAY)
        self.run_cmd('open', '--plan', str(self.plan), '--watch', 'AAA')
        self.run_cmd('step')
        with self.assertRaises(SystemExit):
            self.run_cmd('step')
        with self.assertRaises(SystemExit):
            self.run_cmd('decide', '--at', '10:00', '--d', 'AAA=watch:x')  # the last bar ends 09:45
        self.decide('AAA=watch:x')
        with self.assertRaises(SystemExit):  # a decision cannot be edited
            self.decide('AAA=pass:x')
        self.run_cmd('step')
        self.assertEqual(self.sess()['cursor'], 1)

    def test_order_fill_size_and_target_exit_verified_independently(self):
        self.open_to_10([*ENTRY_DAY, (100.0, 100.5, 99.8, 100.3), (100.3, 102.5, 100.2, 102.4)])
        out = self.order()
        self.assertIn('order placed', out)
        self.step_hold()  # bar 2: fill at its open
        acct = F.load_account('learning')
        pos = acct['positions'][0]
        c = F.COSTS['primary']
        fill = 100.0 * (1 + c['slippage_pct'])
        self.assertAlmostEqual(pos['entry'], fill)
        eq = F.START_USD
        # independent loss at the stop: the move, $0.02 each side, slippage on the exit side and the entry
        loss = pos['qty'] * (fill - 99.0) + 0.02 + 0.02 + c['slippage_pct'] * (fill + 99.0) * pos['qty']
        self.assertLessEqual(loss, 0.01 * eq + 1e-9)
        self.assertGreater(loss, 0.0095 * eq)  # sized near the limit (the gate shrinks in 3 % steps for fee minimums)
        self.step_hold()  # bar 3 trades through 102.2
        acct = F.load_account('learning')
        self.assertEqual(acct['positions'], [])
        t = acct['closed'][0]
        exit_px = 102.2 * (1 - c['slippage_pct'])
        pnl = t['qty'] * (exit_px - fill) - 0.02 - 0.02
        self.assertAlmostEqual(t['pnl_usd'], pnl, places=6)
        self.assertAlmostEqual(t['r'], pnl / (t['qty'] * (fill - 99.0)), places=3)
        self.assertAlmostEqual(acct['cash'], eq + pnl, places=6)
        self.assertEqual(t['exit_why'], 'D1 target')

    def test_close_below_stop_exits_at_next_open(self):
        self.open_to_10([*ENTRY_DAY, (100.0, 100.5, 99.8, 100.3), (100.3, 100.4, 98.8, 98.9), (98.7, 99.0, 98.5, 98.8)])
        self.order()
        out = self.step_hold(2)
        self.assertIn('D3', out)
        self.assertEqual(len(F.load_account('learning')['positions']), 1)  # not exited on the signal bar
        self.step_hold()
        t = F.load_account('learning')['closed'][0]
        self.assertAlmostEqual(t['exit'], 98.7 * (1 - F.COSTS['primary']['slippage_pct']))
        self.assertLess(t['r'], -1.0)  # a close-based stop can lose more than 1R

    def test_bearish_engulfing_at_the_highs_exits(self):
        self.open_to_10([*ENTRY_DAY, (100.0, 100.5, 99.8, 100.3), (100.3, 101.0, 100.25, 100.9),
                         (100.95, 101.0, 100.1, 100.2), (100.2, 100.4, 100.0, 100.3)])
        self.order()
        out = self.step_hold(3)
        self.assertIn('D2', out)
        self.step_hold()
        t = F.load_account('learning')['closed'][0]
        self.assertTrue(t['exit_why'].startswith('D2'))
        self.assertAlmostEqual(t['exit_raw'], 100.2)

    def test_engulf_definition(self):
        prev = {'o': 100.3, 'c': 100.9, 'h': 101.0}
        self.assertTrue(F.engulf_at_high(prev, {'o': 100.95, 'c': 100.2, 'h': 101.0}, 101.0))
        self.assertFalse(F.engulf_at_high(prev, {'o': 100.95, 'c': 100.2, 'h': 101.0}, 102.0))  # not at the highs
        self.assertFalse(F.engulf_at_high(prev, {'o': 100.8, 'c': 100.2, 'h': 100.9}, 101.0))  # body not covered
        self.assertFalse(F.engulf_at_high(None, {'o': 100.95, 'c': 100.2, 'h': 101.0}, 101.0))

    def test_overnight_carry_and_time_exit_at_third_session_close(self):
        self.open_to_10()
        self.order(stop=99.0, target=103.0)
        self.step_hold(24)
        self.assertTrue(self.sess()['done'])
        days = [d for d in SESSIONS if d > D][:3]
        for d in days:
            self.run_cmd('open', '--plan', str(self.plan), '--watch', d=d)
            self.step_hold(26, d=d)
        acct = F.load_account('learning')
        self.assertEqual(acct['positions'], [])
        t = acct['closed'][0]
        self.assertTrue(t['exit_why'].startswith('D4'))
        self.assertTrue(t['exit_at'].startswith(days[2].isoformat()))

    def test_gap_below_stop_overnight_exits_at_0945_open(self):
        nxt = [d for d in SESSIONS if d > D][0]
        self.open_to_10(later={nxt: [(98.0, 98.2, 97.8, 97.9), (97.7, 98.0, 97.5, 97.8)]})
        self.order()
        self.step_hold(24)
        self.run_cmd('open', '--plan', str(self.plan), '--watch', d=nxt)
        out = self.step_hold(1, d=nxt)
        self.assertIn('D3', out)
        self.step_hold(1, d=nxt)
        t = F.load_account('learning')['closed'][0]
        self.assertAlmostEqual(t['exit_raw'], 97.7)

    def test_signal_on_last_bar_exits_next_session_open(self):
        nxt = [d for d in SESSIONS if d > D][0]
        rows = [*ENTRY_DAY] + [(100.0 + i * 0.01, 100.05 + i * 0.01, 99.95 + i * 0.01, 100.01 + i * 0.01) for i in range(23)]
        rows.append((100.2, 100.25, 98.5, 98.6))  # 15:45 bar closes below the stop
        self.open_to_10(rows, later={nxt: [(98.4, 98.6, 98.3, 98.5)]})
        self.order()
        self.step_hold(24)
        self.assertEqual(len(F.load_account('learning')['pending_exits']), 1)
        self.run_cmd('open', '--plan', str(self.plan), '--watch', d=nxt)
        self.step_hold(1, d=nxt)
        t = F.load_account('learning')['closed'][0]
        self.assertAlmostEqual(t['exit_raw'], 98.4)

    def test_method_refusals(self):
        make_data(F.HIST, ENTRY_DAY)
        self.run_cmd('open', '--plan', str(self.plan), '--watch', 'AAA')
        self.run_cmd('step')
        out = self.decide('AAA=order:too early', report='AAA=/nonexistent')
        self.assertIn('B5', out)
        self.run_cmd('step')
        out = self.order(stop=99.0, target=101.0)  # 1R room only
        self.assertIn('B8', out)

    def test_wide_stop_refused(self):
        self.open_to_10()
        out = self.order(stop=96.5, target=110.0)
        self.assertIn('C3', out)

    def test_todo_left_refused(self):
        self.open_to_10()
        self.run_cmd('draft', '--sym', 'AAA', '--stop', '99', '--target', '102.2', '--trigger', 'pattern.engulf_bull',
                     '--zone-rule', 'zone.prior_low', '--zone', '98', '99', '--seller-rule', 'zone.prior_high', '--seller', '103', '104')
        p = next((F.BASE / 'learning' / D.isoformat() / 'reports').glob('*.json'))
        out = self.decide('AAA=order:x', report=f'AAA={p}')
        self.assertIn('TODO', out)

    def test_halt_blocks_new_orders(self):
        self.open_to_10()
        acct = F.load_account('learning')
        acct['peak'] = acct['equity'] / 0.94
        acct['halted'] = True
        F.save(F.tdir('learning') / 'account.json', acct)
        out = self.order()
        self.assertIn('halt', out)

    def test_journal_chain_and_tamper_detection(self):
        self.open_to_10()
        self.order()
        self.step_hold(2)
        j = F.BASE / 'learning' / 'journal.jsonl'
        self.assertEqual(F.Journal.verify(j), (True, None))
        lines = j.read_text().splitlines()
        e = json.loads(lines[2]); e['payload']['why'] = 'edited later'
        lines[2] = json.dumps(e, ensure_ascii=False)
        j.write_text('\n'.join(lines) + '\n')
        self.assertFalse(F.Journal.verify(j)[0])

    def test_eval_track_needs_the_freeze_tag(self):
        make_data(F.HIST, ENTRY_DAY)
        saved = F.freeze_time
        F.freeze_time = lambda: None
        try:
            with self.assertRaises(SystemExit):
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    F.main(['open', '--track', 'eval', '--date', D.isoformat(), '--plan', str(self.plan), '--watch', 'AAA'])
        finally:
            F.freeze_time = saved

    def test_baseline_simulator_matches_the_harness(self):
        self.open_to_10([*ENTRY_DAY, (100.0, 100.5, 99.8, 100.3), (100.3, 102.5, 100.2, 102.4)])
        self.order()
        self.step_hold(2)
        t = F.load_account('learning')['closed'][0]
        from practice.forward_score import sim_long
        bars = F.intraday('AAA')
        i = next(j for j, b in enumerate(bars) if b['d'] == D and F.hhmm(b['et']) == '10:00')
        r = sim_long(bars, i, (t['entry'] - 99.0) / t['entry'], (102.2 - t['entry']) / (t['entry'] - 99.0), F.COSTS['primary'])
        self.assertAlmostEqual(r, t['r'], places=2)

    def open_multi(self, syms, plan_lines=None, **kw):
        make_data(F.HIST, ENTRY_DAY, syms=syms, **kw)
        self.plan.write_text('# plan\n## Watchlist\n' + '\n'.join(f'{i + 1}. {x} note' for i, x in enumerate(plan_lines or syms))
                             + '\n## Other\n1. ZZZ not a watch name\n')
        self.run_cmd('open', '--plan', str(self.plan))
        self.step_hold(2)

    def test_watchlist_comes_from_the_plan_and_two_symbols_share_one_clock(self):
        self.open_multi(('AAA', 'BBB'))
        sess = self.sess()
        self.assertEqual(sess['watch'], ['AAA', 'BBB'])
        self.assertTrue(sess['watch_from_plan'])
        self.decide('AAA=watch:x')
        with self.assertRaises(SystemExit):   # BBB undecided
            self.run_cmd('step')
        with self.assertRaises(SystemExit):   # not on the clock
            self.decide('ZZZ=watch:x')

    def test_watchlist_cap(self):
        syms = tuple(f'A{c}' for c in 'ABCDEFGHI')
        make_data(F.HIST, ENTRY_DAY, syms=syms)
        self.plan.write_text('## Watchlist\n' + '\n'.join(f'{i + 1}. {x}' for i, x in enumerate(syms)))
        with self.assertRaises(SystemExit):
            self.run_cmd('open', '--plan', str(self.plan))

    def test_three_position_cap(self):
        self.open_multi(('AAA', 'BBB', 'CCC', 'DDD'))
        for sym in ('AAA', 'BBB', 'CCC'):
            self.assertIn('order placed', self.order(sym=sym))
        out = self.order(sym='DDD')
        self.assertIn('C5', out)

    def test_volume_cap_partial_fill(self):
        self.open_multi(('AAA',), vol=50)
        self.order()
        out = self.step_hold()
        self.assertIn('PARTIAL', out)
        self.assertAlmostEqual(F.load_account('learning')['positions'][0]['qty'], 0.5)

    def test_missing_bar_order_expires_and_no_reveal(self):
        self.open_multi(('AAA',), drop={(D, 2)})
        self.order()
        out = self.step_hold()
        self.assertIn('NO BAR', out)
        self.assertIn('NOT FILLED', out)
        self.assertEqual(F.load_account('learning')['positions'], [])

    def test_half_day_has_14_bars_and_drops_after_hours(self):
        hd = date(2026, 11, 27)
        make_data(F.HIST, ENTRY_DAY)
        self.assertEqual(len(F.session_ends(hd)), 14)
        self.assertTrue(all(b['end'].hour < 13 or (b['end'].hour == 13 and b['end'].minute == 0)
                            for b in F.intraday('AAA') if b['d'] == hd))

    def test_one_track_per_day_and_date_order(self):
        make_data(F.HIST, ENTRY_DAY)
        self.run_cmd('open', '--plan', str(self.plan), '--watch', 'AAA')
        buf = io.StringIO()
        with self.assertRaises(SystemExit), contextlib.redirect_stdout(buf):
            F.main(['open', '--track', 'eval', '--date', D.isoformat(), '--plan', str(self.plan)])
        with self.assertRaises(SystemExit):   # D is not finished
            self.run_cmd('open', '--plan', str(self.plan), '--watch', 'AAA', d=SESSIONS[10])

    def test_positions_force_the_next_session(self):
        self.open_to_10()
        self.order(target=103.0)
        self.step_hold(24)
        with self.assertRaises(SystemExit):   # skips 11-23 while a position is open
            self.run_cmd('open', '--plan', str(self.plan), '--watch', d=date(2026, 11, 24))

    def test_gainers_screen_and_add_needs_a_note(self):
        make_data(F.HIST, ENTRY_DAY, syms=('AAA', 'BBB'))
        self.run_cmd('open', '--plan', str(self.plan), '--watch', 'BBB')
        with self.assertRaises(SystemExit):
            self.run_cmd('gainers')            # 10:00 bar not revealed
        self.step_hold(2)
        out = self.run_cmd('gainers')
        self.assertIn('AAA', out)
        with self.assertRaises(SystemExit):
            self.run_cmd('gainers', '--add', 'AAA')
        self.run_cmd('gainers', '--add', 'AAA', '--note', 'plan: engulf at 99-100, stop 99, target 102.2')
        self.assertIn('AAA', F.clock_symbols(self.sess(), F.load_account('learning')))

    def test_verify_rebuilds_cash_from_the_journal(self):
        self.open_to_10([*ENTRY_DAY, (100.0, 100.5, 99.8, 100.3), (100.3, 102.5, 100.2, 102.4)])
        self.order()
        self.step_hold(2)
        out = self.run_cmd('verify')
        self.assertIn('ok', out.split('cash from journal')[1])
        acct = F.load_account('learning')
        acct['cash'] += 1
        F.save(F.tdir('learning') / 'account.json', acct)
        self.assertIn('MISMATCH', self.run_cmd('verify'))

    def test_live_execution_stays_off(self):
        self.assertIs(F.ptdp.LIVE_EXECUTION_ENABLED, False)


if __name__ == '__main__':
    unittest.main()

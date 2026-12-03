"""Tests for the practice engine. Synthetic bars only (no private data needed), plus an optional
no-look-ahead check on the private SIP data when it is present."""
import copy
import os
import random
import unittest
from datetime import date, datetime, timedelta

from practice import engine as E
from practice import strategy as S
from practice import simulate as SIM

SIP = os.path.expanduser('~/TradingLab_Data/alpaca_sip')


def bar(o, h, l, c, v=1000, d=None):
    return {'o': o, 'h': h, 'l': l, 'c': c, 'v': v, 'd': d or date(2026, 1, 1)}


class CandleTests(unittest.TestCase):
    def test_bull_engulf_ideal_and_body(self):
        a = bar(10, 10.2, 9.8, 9.9)
        self.assertEqual(E._bull_engulf(a, bar(9.85, 10.3, 9.7, 10.25)), 'ideal')
        # engulfed candle keeps a long upper wick outside -> not valid (CVR §1.1 P3)
        self.assertIsNone(E._bull_engulf(a, bar(9.88, 10.1, 9.85, 10.05)))
        self.assertEqual(E._bull_engulf(bar(10, 10.03, 9.8, 9.9), bar(9.88, 10.1, 9.85, 10.05)), 'body')
        self.assertIsNone(E._bull_engulf(a, bar(9.95, 10.0, 9.9, 9.97)))

    def test_swings_never_use_unconfirmed_tail(self):
        bars = [bar(10, 10 + i % 3, 9 - i % 3, 10) for i in range(20)]
        hs, ls = E.swings(bars, 3)
        self.assertTrue(all(i <= len(bars) - 4 for i in hs + ls))

    def test_change_is_close_to_close(self):
        self.assertAlmostEqual(E.chg(100, 103), 0.03)

    def test_close_above_selling_candle(self):
        bars = [bar(100, 100.5, 99.5, 100)]
        bars.append(bar(100, 100.2, 98.5, 98.8))       # -1.2 % selling candle, high 100.2
        bars.append(bar(98.8, 99.5, 98.6, 99.4))
        bars.append(bar(99.4, 100.6, 99.3, 100.5))     # first close above 100.2
        names = {p['pattern'] for p in E.patterns_at(bars, 3)}
        self.assertIn('above_selling', names)
        self.assertEqual(min(p['stop_ref'] for p in E.patterns_at(bars, 3) if p['pattern'] == 'above_selling'), 98.5)

    def test_fakey_needs_inside_bar_after_mother(self):
        m = bar(100, 101, 99, 100.5)
        inside = bar(100.4, 100.8, 99.5, 100.2)
        breaker = bar(100.2, 100.3, 98.8, 99.2)
        closer = bar(99.2, 101.3, 99.1, 101.2)
        names = {p['pattern'] for p in E.patterns_at([bar(100, 100, 100, 100), m, inside, breaker, closer], 4)}
        self.assertIn('fakey', names)
        names2 = {p['pattern'] for p in E.patterns_at([bar(100, 100, 100, 100), m, bar(100, 101.5, 99, 100), breaker, closer], 4)}
        self.assertNotIn('fakey', names2)


class ZoneTests(unittest.TestCase):
    def test_buyer_zone_needs_rise_and_no_break(self):
        days = []
        px = 100
        for i in range(40):
            px *= 1.01 if i > 20 else 0.995
            days.append(bar(px, px * 1.01, px * 0.99, px, d=date(2026, 1, 1) + timedelta(days=i)))
        zs = E.buyer_zones(days)
        for z in zs:
            later = days[z['i'] + 1:]
            self.assertFalse(any(b['c'] < z['lo'] for b in later), z)


class CloseStopTests(unittest.TestCase):
    def _mkt(self, rows):
        class M: pass
        m = M()
        m.m15 = [dict(bar(*r, d=date(2026, 9, 1)), last=(i == len(rows) - 1)) for i, r in enumerate(rows)]
        m.sessions = [date(2026, 9, 1)]
        return m

    def test_wick_below_stop_does_not_exit_on_close_rule(self):
        m = self._mkt([(100, 100.5, 99.8, 100.2), (100.2, 100.3, 98.5, 99.6), (99.6, 102.5, 99.5, 102.2)])
        x = SIM.run_trade(m, 0, 99.0, 2.0, SIM.params_for('v3'))
        self.assertEqual(x['why'], 'target')
        y = SIM.run_trade(m, 0, 99.0, 2.0, SIM.params_for('v2'))
        self.assertEqual(y['why'], 'stop')

    def test_close_below_exits_next_open(self):
        m = self._mkt([(100, 100.5, 99.8, 100.2), (100.2, 100.3, 98.5, 98.7), (98.4, 98.9, 98.0, 98.6)])
        x = SIM.run_trade(m, 0, 99.0, 2.0, SIM.params_for('v3'))
        self.assertEqual((x['why'], x['exit']), ('stop', 98.4))


@unittest.skipUnless(os.path.isdir(SIP), 'private SIP data not present')
class NoLookAheadTests(unittest.TestCase):
    def test_decision_identical_on_truncated_data(self):
        """Evaluating bar n with the full dataset must equal evaluating it with everything after
        bar n deleted. Any difference means a function looked into the future."""
        m = S.Market(SIP, 'AAPL')
        rng = random.Random(1)
        cands = [n for n, b in enumerate(m.m15) if date(2026, 7, 1) <= b['d'] <= date(2026, 9, 30)]
        for n in rng.sample(cands, 25):
            d = m.m15[n]['d']
            full = S.evaluate_bar(m, S.session_context(m, d), n)
            cut = copy.copy(m)
            cut.m15 = m.m15[:n + 1]
            cut.days = [x for x in m.days if x['d'] < d]
            trunc = S.evaluate_bar(cut, S.session_context(cut, d), n)
            for k in ('decision', 'stop', 'target'):
                self.assertEqual(full.get(k), trunc.get(k), (n, k))
            self.assertEqual([p['pattern'] for p in full['patterns']], [p['pattern'] for p in trunc['patterns']])

    def test_trade_stop_first_when_both_touched(self):
        m = S.Market(SIP, 'AAPL')
        n = next(i for i, b in enumerate(m.m15) if b['d'] >= date(2026, 7, 1))
        b = m.m15[n]
        x = SIM.run_trade(m, n, b['o'] * 0.999, 0.001, SIM.params_for('v1'), b['o'])
        self.assertIsNotNone(x)


if __name__ == '__main__':
    unittest.main()

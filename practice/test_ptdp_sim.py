"""PTDP gate inside the practice simulator, on SYNTHETIC random-walk bars written to a temp dir
(no private data, no market data)."""
import json
import os
import random
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone

from practice import ptdp_bridge as G
from practice import simulate as SIM
from practice import strategy as S


def _synthetic(root, sym, seed, days=200):
    rnd = random.Random(seed); px = 50.0; d = date(2026, 1, 5); b15, daily, n = [], [], 0
    while n < days:
        if d.weekday() < 5:
            o0 = hi = lo = px; v0 = 0
            for k in range(26):
                t = datetime(d.year, d.month, d.day, 14, 30, tzinfo=timezone.utc) + timedelta(minutes=15 * k)
                o = px; c = max(1, o * (1 + rnd.gauss(0.0002, 0.008)))
                h = max(o, c) * (1 + abs(rnd.gauss(0, 0.003))); l = min(o, c) * (1 - abs(rnd.gauss(0, 0.003)))
                v = int(rnd.uniform(1e4, 1e5) * (3 if rnd.random() < 0.05 else 1))
                b15.append({'t': t.isoformat().replace('+00:00', 'Z'), 'o': o, 'h': h, 'l': l, 'c': c, 'v': v})
                px = c; hi = max(hi, h); lo = min(lo, l); v0 += v
            daily.append({'t': f'{d.isoformat()}T05:00:00Z', 'o': o0, 'h': hi, 'l': lo, 'c': px, 'v': v0}); n += 1
        d += timedelta(days=1)
    os.makedirs(os.path.join(root, sym))
    for tf, bars in (('15m', b15), ('5m', []), ('daily', daily)):
        with open(os.path.join(root, sym, tf + '.json'), 'w') as f:
            json.dump({'bars': bars}, f)


class GatedSimulation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        for i, s in enumerate(['AAA', 'BBB', 'CCC', 'DDD', 'EEE', 'FFF']):
            _synthetic(cls.tmp.name, s, i + 1)
        cls.mk = {s: S.Market(cls.tmp.name, s) for s in sorted(os.listdir(cls.tmp.name))}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_sim(self, version, cost, out=None):
        return SIM.simulate(self.mk, date(2026, 3, 1), date(2026, 9, 30), version, cost, gate=G.new_gate(out))

    def test_every_trade_has_a_frozen_report(self):
        with tempfile.TemporaryDirectory() as out:
            r = self.run_sim('v2', 'zero_commission', out)
            self.assertGreater(len(r['trades']), 0)
            self.assertTrue(r['ptdp']['chain_ok'])
            self.assertGreaterEqual(r['ptdp']['permits'], len(r['trades']))
            for t in r['trades']:
                self.assertTrue(os.path.exists(os.path.join(out, t['ptdp_report_sha256'] + '.ar.md')))
            lines = [json.loads(x) for x in open(os.path.join(out, 'ptdp_journal.jsonl'), encoding='utf-8')]
            kinds = {x['kind'] for x in lines}
            self.assertTrue({'report', 'approval', 'execution', 'outcome'} <= kinds)
            # every execution follows its own frozen report in the journal
            seen = set()
            for x in lines:
                if x['kind'] == 'report':
                    seen.add(x['report_sha256'])
                if x['kind'] == 'execution':
                    self.assertIn(x['report_sha256'], seen)
                    self.assertFalse(x['payload']['real_money'])

    def test_risk_within_one_percent_including_costs(self):
        r = self.run_sim('v2', 'pct_0.5_min0.5_max3')
        for t in r['trades']:
            if t['why'] == 'stop' and abs(t['exit'] - t['stop']) < 1e-6:
                self.assertLessEqual(-t['pnl_usd'], 0.0101 * 1000 / SIM.SAR_PER_USD)

    def test_fixed_fee_that_breaks_the_risk_limit_blocks_all_trades(self):
        r = self.run_sim('v3', 'min_1.99')
        self.assertEqual(r['trades'], [])
        self.assertEqual(r['ptdp']['permits'], 0)
        self.assertGreater(r['ptdp']['rejected_by_method'], 0)


if __name__ == '__main__':
    unittest.main()

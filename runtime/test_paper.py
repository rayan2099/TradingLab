"""Tests for the deterministic paper-execution simulator (paper.py)."""
import unittest

from paper import Account, RiskLimitError, RISK_PER_TRADE, FEE_BUFFER, HARD_DRAWDOWN_LIMIT
from ptdp import Gate, PTDPError
from ptdp_builder import build_long_report

GATE = Gate()


def permit(a, symbol, entry, stop, target, i=0):
    """A PTDP permit for a synthetic setup (prior low zone + close above a selling candle)."""
    t = f'2026-12-01T10:{i:02d}:00-05:00'
    r = build_long_report(
        report_id=f'test-paper-{id(a)}-{i}', mode='historical_experiment', protocol='runtime-walkforward-hypothesis',
        symbol=symbol, asset_name='synthetic', market='US (synthetic)', currency='USD', price=entry,
        analysis_time=t, data_cutoff=t, timezone='America/New_York', data_source='synthetic test bars',
        zone={'lo': stop, 'hi': entry, 'rule_id': 'zone.prior_low', 'type_ar': 'قاع سابق صعد منه السعر وعاد له'},
        trigger={'rule_id': 'pattern.above_sell', 'tf': 15, 'at': t, 'level': entry, 'candles': [t]},
        stop=stop, target=target, equity=a.state().equity,
        costs={'commission_pct': a.fee_rate, 'slippage_pct': a.slippage})
    rv = GATE.submit(r, a.state({symbol: entry}))
    if not rv.ok:
        raise PTDPError('; '.join(rv.errors))
    return rv.permit


def bar(t, o, h, l, c):
    return {'t': t, 'o': o, 'h': h, 'l': l, 'c': c}


class Sizing(unittest.TestCase):
    def test_stop_out_costs_about_one_percent(self):
        a = Account(1000)
        qty = a.size_qty(100, 99, equity=1000)
        # stake = 1000 * 1% / (1% + 0.3%) ; a stop-out costs ~1% of equity
        stake = qty * 100
        self.assertAlmostEqual(stake * (0.01 + FEE_BUFFER), 1000 * RISK_PER_TRADE, places=3)

    def test_stop_below_entry_required(self):
        a = Account(1000)
        with self.assertRaises(RiskLimitError):
            a.size_qty(100, 100, equity=1000)
        with self.assertRaises(RiskLimitError):
            a.size_qty(100, 101, equity=1000)

    def test_stop_distance_capped(self):
        a = Account(1000)
        with self.assertRaises(RiskLimitError):
            a.size_qty(100, 94, equity=1000)  # 6% stop > 5% max


class Fills(unittest.TestCase):
    def test_open_applies_slippage_and_fee(self):
        a = Account(1000, fee_rate=0.0015, slippage=0.0005)
        pos = a.open_long('AAPL', 100, 99, 101, 0, permit=permit(a, 'AAPL', 100, 99, 101, 0))
        self.assertAlmostEqual(pos['entry_fill'], 100.05, places=6)
        self.assertLess(a.cash, 1000)
        self.assertAlmostEqual(a.cash, 1000 - pos['cost'], places=6)

    def test_stop_fill(self):
        a = Account(1000)
        a.open_long('AAPL', 100, 99, 101, 0, permit=permit(a, 'AAPL', 100, 99, 101, 0))
        a.on_bar('AAPL', bar(1, 100, 100.5, 98.5, 98.5), {'AAPL': 98.5})
        self.assertEqual(len(a.closed_trades), 1)
        t = a.closed_trades[0]
        self.assertEqual(t['reason'], 'stop'); self.assertAlmostEqual(t['exit_fill'], 99 * 0.9995, places=6)
        self.assertLess(t['pnl'], 0)

    def test_target_fill(self):
        a = Account(1000)
        a.open_long('AAPL', 100, 99, 101, 0, permit=permit(a, 'AAPL', 100, 99, 101, 0))
        a.on_bar('AAPL', bar(1, 100, 101.5, 100.5, 101.5), {'AAPL': 101.5})
        t = a.closed_trades[0]
        self.assertEqual(t['reason'], 'target'); self.assertGreater(t['pnl'], 0)

    def test_stop_first_when_both_in_one_bar(self):
        a = Account(1000)
        a.open_long('AAPL', 100, 99, 101, 0, permit=permit(a, 'AAPL', 100, 99, 101, 0))
        a.on_bar('AAPL', bar(1, 100, 102, 98, 98), {'AAPL': 98})  # gap through both
        t = a.closed_trades[0]
        self.assertEqual(t['reason'], 'stop_first')  # conservative for a long


class RiskHalt(unittest.TestCase):
    def test_halt_exits_and_latches(self):
        a = Account(1000)
        a.open_long('AAPL', 100, 99, 101, 0, permit=permit(a, 'AAPL', 100, 99, 101, 0))
        a.halt({'AAPL': 95})
        self.assertTrue(a.halted)
        self.assertEqual(len(a.positions), 0)
        self.assertEqual(a.closed_trades[-1]['reason'], 'risk_halt_max_drawdown')
        self.assertEqual(len(a.halt_events), 1)
        with self.assertRaises(RiskLimitError):
            a.open_long('AAPL', 100, 99, 101, 2, permit=object())

    def test_halt_triggers_after_repeated_losses(self):
        a = Account(1000)
        for i in range(20):
            if a.halted:
                break
            a.open_long('AAPL', 100, 99, 101, i, permit=permit(a, 'AAPL', 100, 99, 101, i))
            a.on_bar('AAPL', bar(i + 1, 100, 100.5, 98.5, 98.5), {'AAPL': 98.5})
        self.assertTrue(a.halted)
        self.assertGreaterEqual(a.drawdown({'AAPL': 98.5}), HARD_DRAWDOWN_LIMIT - 0.001)


class Validation(unittest.TestCase):
    def test_requires_stop_entry_target_order(self):
        a = Account(1000)
        with self.assertRaises(RiskLimitError):
            a.open_long('AAPL', 100, 101, 102, 0, permit=object())  # stop above entry
        with self.assertRaises(RiskLimitError):
            a.open_long('AAPL', 100, 99, 99, 0, permit=object())  # target not above entry

    def test_no_permit_no_trade(self):
        a = Account(1000)
        with self.assertRaises(PTDPError):
            a.open_long('AAPL', 100, 99, 101, 0)
        self.assertEqual(a.positions, {})

    def test_permit_is_single_use_and_bound_to_the_plan(self):
        a = Account(1000)
        p = permit(a, 'AAPL', 100, 99, 101)
        with self.assertRaises(PTDPError):
            a.open_long('MSFT', 100, 99, 101, 0, permit=p)   # another symbol
        a.open_long('AAPL', 100, 99, 101, 0, permit=p)
        with self.assertRaises(PTDPError):
            a.open_long('AAPL', 100, 99, 101, 0, permit=p)   # reused

    def test_rejects_nonpositive_cash(self):
        with self.assertRaises(ValueError):
            Account(0)


if __name__ == '__main__':
    unittest.main()

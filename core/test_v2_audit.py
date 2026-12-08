"""D-127 audit arithmetic, checked against numbers worked out by hand."""
import ast
import random
import sys
import unittest
from pathlib import Path

from core import v2_audit as va
from core import v2_outcomes as vo

REPO = Path(__file__).resolve().parents[1]


def path(*rows, closes=()):
    """rows: (date, o, h, l, c); indexes in `closes` mark the candle that ends its session."""
    return [{"t": i * 300, "end": (i + 1) * 300, "et_date": d, "o": o, "h": h, "l": l, "c": c,
             "closes_session": i in closes} for i, (d, o, h, l, c) in enumerate(rows)]


BASE, LOW, STRESS = vo.SCENARIOS["base"], vo.SCENARIOS["low_cost"], vo.SCENARIOS["stress"]


class Defect(unittest.TestCase):
    # open 100, stop 98. Base: fill 100.05, risk 2.05, target 104.15. Stress: fill 100.25, risk 2.25, target 104.75.
    P = path(("d1", 100, 104.5, 99.5, 104.2), ("d2", 110, 111, 109, 110))

    def test_frozen_function_changes_the_trade_with_slippage(self):
        base, stress = vo.outcome(self.P, 98.0, **BASE), vo.outcome(self.P, 98.0, **STRESS)
        self.assertEqual((base["reason"], stress["reason"]), ("target", "gap_target"))
        self.assertGreater(stress["net_r"], base["net_r"])          # higher costs, better result

    def test_fixed_levels_give_hand_worked_numbers(self):
        t = va.walk(self.P, 98.0, BASE["slip"])
        self.assertEqual((t["reason"], t["exit_kind"]), ("target", "touch_target"))
        self.assertAlmostEqual(t["risk"], 2.05)
        self.assertAlmostEqual(t["exit"], 104.15)
        # low: (104.15*0.9998 - 100.02) / 2.05
        self.assertAlmostEqual(va.price(t, **LOW)["net_r"], 4.10917 / 2.05)
        # base: sell 104.097925, fee 0.0015*(100.05+104.097925)
        self.assertAlmostEqual(va.price(t, **BASE)["net_r"], (4.047925 - 0.3062218875) / 2.05)
        # stress: buy 100.25, sell 103.889625
        self.assertAlmostEqual(va.price(t, **STRESS)["net_r"], (3.639625 - 0.3062094375) / 2.05)

    def test_walk_and_price_reproduce_the_frozen_function(self):
        rng = random.Random(7)
        for _ in range(3000):
            last, rows, closes = 100.0, [], []
            for d in range(rng.randint(1, 6)):
                for _ in range(rng.randint(1, 5)):
                    o = last * (1 + rng.gauss(0, 0.015))
                    c = o * (1 + rng.gauss(0, 0.012))
                    rows.append((f"d{d}", o, max(o, c) * 1.006, min(o, c) * 0.994, c))
                    last = c
                closes.append(len(rows) - 1)
            p, stop = path(*rows, closes=closes), rows[0][1] * (1 - rng.uniform(0.001, 0.035))
            for cost in (LOW, BASE, STRESS):
                for first in (False, True):
                    old = vo.outcome(p, stop, target_first=first, **cost)
                    new = va.walk(p, stop, cost["slip"], first)
                    self.assertEqual(old["status"], new["status"])
                    if old["status"] == "complete":
                        self.assertEqual((old["reason"], old["exit_end"]), (new["reason"], new["exit_end"]))
                        self.assertEqual(old["net_r"], va.price(new, **cost)["net_r"])
                        self.assertAlmostEqual(new["regular_move"] + new["overnight_move"], new["exit"] - new["entry"])

    def test_costs_are_monotonic_and_breakeven_is_exact(self):
        t = va.walk(self.P, 98.0, BASE["slip"])
        self.assertGreater(va.price(t, **LOW)["net_r"], va.price(t, **BASE)["net_r"])
        self.assertGreater(va.price(t, **BASE)["net_r"], va.price(t, **STRESS)["net_r"])
        s = va.breakeven_slip([t], 0.0015)
        self.assertAlmostEqual(va.price(t, 0.0015, s)["net_r"], 0.0)


class Overnight(unittest.TestCase):
    def test_split_and_gap_kinds(self):
        p = path(("d1", 100, 101, 99, 101), ("d2", 102, 103, 101, 102.5), ("d3", 106, 107, 105, 106))
        t = va.walk(p, 98.0, 0.0)                                    # target 104, opened through on d3
        self.assertEqual(t["exit_kind"], "overnight_gap_target")
        self.assertAlmostEqual(t["regular_move"], 1.0 + 0.5)         # d1: 100→101, d2: 102→102.5
        self.assertAlmostEqual(t["overnight_move"], 1.0 + 3.5)       # 101→102 and 102.5→106
        inside = va.walk(path(("d1", 100, 101, 99, 101), ("d1", 97, 98, 96, 97)), 98.0, 0.0)
        self.assertEqual(inside["exit_kind"], "intraday_gap_stop")


class Intraday(unittest.TestCase):
    P = path(("d1", 100, 101, 99, 101), ("d1", 101, 102, 100, 101), ("d1", 101.5, 110, 90, 105),
             ("d2", 120, 121, 119, 120), closes=(2,))

    def test_leaves_at_the_open_of_the_last_candle(self):
        t = va.walk(self.P, 98.0, 0.0, mode="intraday")
        self.assertEqual((t["reason"], t["exit"], t["exit_date"]), ("session_exit", 101.5, "d1"))
        self.assertEqual(t["overnight_move"], 0.0)

    def test_close_bound_uses_the_whole_last_candle(self):
        t = va.walk(self.P, 98.0, 0.0, mode="intraday_close")
        self.assertEqual((t["reason"], t["exit"]), ("stop", 98.0))  # both levels in it: stop first

    def test_no_time_left_and_missing_close(self):
        self.assertEqual(va.walk(path(("d1", 100, 101, 99, 100), closes=(0,)), 98.0, 0.0, mode="intraday")["status"],
                         "skipped_no_time")
        self.assertEqual(va.walk(path(("d1", 100, 101, 99, 100)), 98.0, 0.0, mode="intraday")["status"], "incomplete")


class Isolation(unittest.TestCase):
    def test_audit_module_uses_only_the_standard_library(self):
        tree = ast.parse((REPO / "core" / "v2_audit.py").read_text())
        names = {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        names |= {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        self.assertTrue(names <= set(sys.stdlib_module_names) | {"__future__"}, names)

    def test_audit_sources_use_no_ptdp_permit_or_account(self):
        for rel in ("core/v2_audit.py", "scripts/v2_audit_report.py"):
            text = (REPO / rel).read_text()
            for word in ("ptdp", "open_long", "paper.Account", "permit(", "terminal.server"):
                self.assertNotIn(word, text, (rel, word))


if __name__ == "__main__":
    unittest.main()

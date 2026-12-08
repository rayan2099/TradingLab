import ast
import sys
import unittest
from pathlib import Path

from core import v2_audit as va
from core import v2_earnings as ve

REPO = Path(__file__).resolve().parents[1]


def path(*rows, closes=(), pend=()):
    return [{"t": i * 300, "end": (i + 1) * 300, "et_date": d, "o": o, "h": h, "l": l, "c": c,
             "closes_session": i in closes, "pending": d in pend} for i, (d, o, h, l, c) in enumerate(rows)]


ROWS = (("d1", 100, 101, 99, 101), ("d1", 101.5, 102, 100, 101), ("d2", 110, 111, 109, 110), ("d2", 110, 111, 109, 110))


class Pending(unittest.TestCase):
    R = [("2026-06-30", "2026-07-23", None)]

    def test_only_what_is_public_at_the_close_counts(self):
        self.assertFalse(ve.pending("2026-06-29", self.R, "after_close"))     # quarter not ended
        self.assertTrue(ve.pending("2026-07-22", self.R, "before_open"))
        self.assertTrue(ve.pending("2026-07-23", self.R, "after_close"))
        self.assertFalse(ve.pending("2026-07-23", self.R, "before_open"))
        self.assertFalse(ve.pending("2026-07-24", self.R, "after_close"))
        self.assertFalse(ve.pending("2026-07-23", [("2026-06-30", "2026-07-23", "before_open")], "after_close"))
        self.assertEqual(ve.month_end("Feb/2026"), "2026-02-28")


class Restrict(unittest.TestCase):
    def test_nothing_pending_equals_the_original(self):
        p = path(*ROWS, closes=(1, 3))
        out = ve.restrict(p, 98.0, 0.0)
        self.assertFalse(out.pop("restricted"))
        self.assertEqual(out, va.walk(p, 98.0, 0.0))
        self.assertEqual(out["exit"], 110)

    def test_pending_forces_the_same_day_exit(self):
        p = path(*ROWS, closes=(1, 3), pend=("d1", "d2"))
        out = ve.restrict(p, 98.0, 0.0)
        same_day = va.walk(p, 98.0, 0.0, mode="intraday")
        self.assertTrue(out.pop("restricted"))
        self.assertEqual(out, same_day)
        self.assertEqual((out["exit"], out["overnight_move"]), (101.5, 0.0))

    def test_exit_before_the_forced_time_is_untouched(self):
        p = path(("d1", 100, 105, 99, 104), ("d1", 104, 105, 103, 104), closes=(1,), pend=("d1",))
        out = ve.restrict(p, 98.0, 0.0)
        self.assertEqual((out["restricted"], out["exit"]), (False, 104.0))

    def test_entry_on_the_last_candle_of_a_pending_day(self):
        p = path(("d1", 100, 101, 99, 100), ("d2", 100, 101, 99, 100), closes=(0, 1), pend=("d1",))
        self.assertEqual(ve.restrict(p, 98.0, 0.0)["status"], "skipped_no_time")


class Isolation(unittest.TestCase):
    def test_standard_library_and_the_audit_module_only(self):
        tree = ast.parse((REPO / "core" / "v2_earnings.py").read_text())
        names = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        names |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        self.assertTrue({n.split(".")[0] for n in names} <= set(sys.stdlib_module_names) | {"__future__", "core"})
        for word in ("ptdp", "open_long", "paper.Account"):
            self.assertNotIn(word, (REPO / "core" / "v2_earnings.py").read_text())


if __name__ == "__main__":
    unittest.main()

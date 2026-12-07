import unittest

from core.response_parser import parse_model_response
from research.remediation.remediate_v1 import (
    WORST_CASE_COST_USD,
    normalize_rth_bars,
    verify_strict_same_session_contiguous,
)


class TestRemediateV1(unittest.TestCase):
    def _bars(self, n: int = 5):
        # Tuesday 2026-06-02 09:30 ET = 13:30 UTC (EDT)
        out = []
        for i in range(n):
            mins = 9 * 60 + 30 + i * 15
            hh, mm = divmod(mins, 60)
            t = f"2026-06-02T{hh + 4:02d}:{mm:02d}:00Z"
            out.append({"t": t, "o": 10.0, "h": 11.0, "l": 9.5, "c": 10.5, "v": 1000})
        return normalize_rth_bars(out, "15m")

    def test_strict_rth_contiguity_passes(self):
        ok, reason = verify_strict_same_session_contiguous(self._bars(5), "15m")
        self.assertTrue(ok)
        self.assertEqual(reason, "ok")

    def test_missing_bar_gap_fails(self):
        bars = self._bars(5)
        del bars[2]
        ok, reason = verify_strict_same_session_contiguous(bars, "15m")
        self.assertFalse(ok)
        self.assertIn("non_contiguous_gap", reason)

    def test_premarket_filtered_and_overnight_break_rejected(self):
        raw = [
            {"t": "2026-06-02T13:15:00Z", "o": 10, "h": 11, "l": 9, "c": 10, "v": 100},  # 09:15 ET (premarket)
            {"t": "2026-06-02T19:30:00Z", "o": 10, "h": 11, "l": 9, "c": 10, "v": 100},  # 15:30 ET
            {"t": "2026-06-02T19:45:00Z", "o": 10, "h": 11, "l": 9, "c": 10, "v": 100},  # 15:45 ET
            {"t": "2026-06-03T13:30:00Z", "o": 10, "h": 11, "l": 9, "c": 10, "v": 100},  # next day 09:30 ET
        ]
        norm = normalize_rth_bars(raw, "15m")
        self.assertEqual(len(norm), 3)
        ok, reason = verify_strict_same_session_contiguous(norm, "15m")
        self.assertFalse(ok)
        self.assertIn("session_break", reason)

    def test_response_parser_raw_capture(self):
        raw_http = '{"choices":[{"message":{"content":"{\\"decision\\": \\"POSITIVE\\"}"}}]}'
        parsed = parse_model_response(raw_http)
        self.assertEqual(parsed.decision, "POSITIVE")
        self.assertIsNone(parsed.parse_error)

    def test_cost_cap_under_fifty_cents(self):
        self.assertLess(WORST_CASE_COST_USD, 0.50)


if __name__ == "__main__":
    unittest.main()

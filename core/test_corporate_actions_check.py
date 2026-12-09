import unittest

from core import corporate_actions_check as C


def days(n=40, price=50.0, wobble=0.004):
    out, p = [], price
    for i in range(n):
        o = p * (1 + wobble * (-1) ** i)
        p = p * (1 + wobble * (-1) ** (i + 1) * 0.5)
        out.append({"d": f"2021-01-{i + 1:02d}" if i < 31 else f"2021-02-{i - 30:02d}", "o": o, "h": max(o, p) * 1.001,
                    "l": min(o, p) * 0.999, "c": p, "v": 1000.0})
    return out


def with_split(series, at, rate):
    return [dict(d, o=d["o"] / rate, h=d["h"] / rate, l=d["l"] / rate, c=d["c"] / rate, v=d["v"] * rate) if i >= at else d
            for i, d in enumerate(series)]


class Splits(unittest.TestCase):
    def test_confirmed_misdated_and_missing(self):
        s = with_split(days(), 20, 2.0)
        self.assertEqual(C.classify_split(s, 20, 2.0), ("CONFIRMED", 20))
        self.assertEqual(C.classify_split(s, 22, 2.0), ("MISDATED", 20))
        self.assertEqual(C.classify_split(days(), 20, 2.0)[0], "NO_PRICE_CHANGE")
        self.assertEqual(C.classify_split(s, 20, 3.0)[0], "MISMATCH")

    def test_small_ratio_cannot_be_verified_but_large_reverse_can(self):
        self.assertEqual(C.classify_split(with_split(days(), 20, 1.05), 20, 1.05)[0], "AMBIGUOUS_SMALL")
        self.assertEqual(C.classify_split(with_split(days(), 20, 0.2), 20, 0.2), ("CONFIRMED", 20))
        self.assertEqual(C.classify_split(with_split(days(), 20, 1.5), 20, 1.5), ("CONFIRMED", 20))

    def test_review_applies_only_confirmed_splits_and_resets_the_rest(self):
        s = with_split(days(), 20, 2.0)
        got = C.review(s, [("split", s[20]["d"], 2.0), ("split", s[30]["d"], 1.05), ("reset", s[10]["d"], None)])
        self.assertEqual(got["splits"], [(s[20]["d"], 2.0)])
        self.assertEqual(got["resets"], sorted([s[30]["d"], s[10]["d"]]))

    def test_unrecorded_split_like_jump_is_found_only_with_matching_volume(self):
        s = with_split(days(), 20, 3.0)
        self.assertEqual(C.unrecorded_jumps(s, []), [20])
        self.assertEqual(C.unrecorded_jumps(s, [21]), [])
        flat_volume = [dict(d, v=1000.0) for d in s]
        self.assertEqual(C.unrecorded_jumps(flat_volume, []), [])

    def test_junction_discontinuity_becomes_a_reset(self):
        s = days()
        s[15] = dict(s[15], o=s[15]["o"] * 1.6)
        got = C.review(s, [], junctions=[s[15]["d"]])
        self.assertEqual(got["resets"], [s[15]["d"]])


if __name__ == "__main__":
    unittest.main()

"""Offline tests for the research-grade zone check. Synthetic candles; real-data fixtures skip without data."""
from __future__ import annotations

import ast
import json
import sys
import tempfile
import unittest
from datetime import datetime
from unittest import mock
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for p in (REPO, REPO / "scripts", REPO / "runtime", REPO / "practice", REPO / "terminal"):
    sys.path.insert(0, str(p))

from core.historical_investigation import map_declared_zones  # noqa: E402
from core.perception import ET  # noqa: E402
from core import zone_verifier  # noqa: E402
from core.zone_verifier import claim_from_engine, verify_zone  # noqa: E402


def series(rows):
    out = []
    for n, (o, h, l, c) in enumerate(rows):
        t = int(datetime(2026, 7, 1 + n, 9, 30, tzinfo=ET).timestamp() * 1000)
        out.append({"t": t, "end": t + 390 * 60_000, "o": o, "h": h, "l": l, "c": c, "v": 1000 + n})
    return out


# day1..: rise, top (day3: 10..12), pull back, close above 12 (day6), higher, retest, hold
BARS = series([(9, 10, 8.8, 9.8), (9.8, 11, 9.6, 10.8), (11, 12, 10, 11.5), (11.4, 11.6, 10.4, 10.6),
               (10.6, 11.2, 10.2, 11), (11, 13, 10.9, 12.6), (12.6, 14, 12.4, 13.5), (13, 13.2, 11.8, 12.2),
               (12.2, 12.9, 12.1, 12.8)])
CUT = BARS[-1]["end"]
FRAMES = {1440: BARS}


def claim(**kw):
    base = {"id": "Z1", "side": "buyer", "zone_type": "broken_high", "timeframe": "daily",
            "formation_candles": ["1d:2026-07-03"], "lo": 10, "hi": 12, "known_after_candle": "1d:2026-07-04",
            "breakout_candle": "1d:2026-07-06", "retest_candles": ["1d:2026-07-08"],
            "invalidation": {"status": "none", "candles": []}, "references": ["zone.broken_high"],
            "uncertainty": {"level": "low", "note": "synthetic"}}
    base.update(kw)
    return base


def run(c, **kw):
    return verify_zone(c, FRAMES, CUT, **kw)


class Categories(unittest.TestCase):
    def test_engine_listed_zone_stays_unresolved_while_the_questions_are_open(self):
        r = run(claim())
        self.assertEqual((r["category"], r["engine_inventory"]), (2, True), r)
        self.assertIn("expert_q2_what_makes_a_top", r["open_points"])

    def test_1_is_reachable_only_once_the_questions_are_closed(self):
        with mock.patch.dict(zone_verifier.OPEN_BY_TYPE, clear=True):
            r = run(claim())
        self.assertEqual((r["category"], r["engine_inventory"]), (1, True), r)

    def test_2_unresolved_cases(self):
        for c in (claim(references=[]), claim(lo=10.6, formation_candles=["1d:2026-07-03", "1d:2026-07-04"])):
            r = run(c)
            self.assertEqual((r["category"], r["counts_as_analytical_error"]), (2, False), r)

    def test_3_outside_v1_scope(self):
        r = run(claim(zone_type="buying_candle", formation_candles=["1d:2026-07-02"], lo=9.6, hi=10.8,
                      known_after_candle="1d:2026-07-02", breakout_candle=None, retest_candles=[],
                      references=["candle.prominent_buy"]))
        self.assertEqual(r["category"], 3, r)

    def test_4_engine_lookback_is_named(self):
        filler = [(20 + (i % 2) * 0.1, 21, 19, 20) for i in range(130)]
        long = series_long([(9, 10, 8.8, 9.8), (11, 12, 10, 11.5), (11.4, 11.6, 10.4, 10.6), (11, 13, 10.9, 12.6),
                            (12.6, 25, 12.4, 20)] + filler)
        ids = [datetime.fromtimestamp(b["t"] / 1000, ET).strftime("1d:%Y-%m-%d") for b in long]
        r = verify_zone(claim(formation_candles=[ids[1]], known_after_candle=ids[2], breakout_candle=ids[3],
                              retest_candles=[]), {1440: long}, long[-1]["end"])
        self.assertEqual((r["category"], r["engine_limit"]), (4, "outside_the_120_candle_lookback"), r)

    def test_5_contradictions(self):
        for c in (claim(hi=12.34), claim(breakout_candle="1d:2026-07-05"), claim(retest_candles=["1d:2026-07-07"]),
                  claim(formation_candles=["1d:2026-07-20"]), claim(invalidation={"status": "closed_through"})):
            r = run(c)
            self.assertEqual((r["category"], r["counts_as_analytical_error"]), (5, True), r)

    def test_5_future_candle_is_not_evidence(self):
        r = verify_zone(claim(), FRAMES, BARS[4]["end"])
        self.assertEqual(r["category"], 5)
        self.assertIn("candle_not_closed_by_the_cutoff:1d:2026-07-06", r["contradictions"])

    def test_6_insufficient(self):
        for c in (claim(uncertainty={"level": "low"}), claim(breakout_candle=None), claim(zone_type="fibonacci"),
                  {k: v for k, v in claim().items() if k != "formation_candles"},
                  {"id": "SZ-1", "side": "seller", "timeframe": "daily", "lo": 11.6, "hi": 12}):
            r = run(c)
            self.assertEqual(r["category"], 6, r)

    def test_mod_citation_is_not_support(self):
        r = run(claim(references=["g#7"]), authors={7: "Mod Someone"})
        self.assertEqual((r["category"], r["reference"]["mod_messages_not_counted"]), (2, ["g#7"]), r)

    def test_engine_zone_round_trip(self):
        from core.deterministic_engine import detect_broken_high_buyer_zones
        from core.historical_investigation import decorate
        zone = detect_broken_high_buyer_zones([decorate(b) for b in BARS], "daily", CUT)[0]
        r = run(claim_from_engine(zone, BARS, 1440, CUT))
        self.assertEqual((r["category"], r["engine_inventory"]), (2, True), r)


def series_long(rows):
    start = int(datetime(2026, 1, 5, 9, 30, tzinfo=ET).timestamp() * 1000)
    return [{"t": start + n * 86_400_000, "end": start + n * 86_400_000 + 390 * 60_000,
             "o": o, "h": h, "l": l, "c": c, "v": 1000} for n, (o, h, l, c) in enumerate(rows)]


class Isolation(unittest.TestCase):
    def test_no_active_module_imports_the_verifier(self):
        for path in [*REPO.glob("core/*.py"), *REPO.glob("runtime/*.py"), *REPO.glob("practice/*.py")]:
            if path.name.startswith(("zone_verifier", "test_")):
                continue
            names = set()
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.ImportFrom):
                    names.add(node.module or "")
                    names.update(a.name for a in node.names)
                elif isinstance(node, ast.Import):
                    names.update(a.name for a in node.names)
            self.assertFalse([n for n in names if "zone_verifier" in n], path)

    def test_a_verified_zone_is_still_unmatched_by_the_active_mapping(self):
        r = run(claim(zone_type="buying_candle", formation_candles=["1d:2026-07-02"], lo=9.6, hi=10.8,
                      known_after_candle="1d:2026-07-02", breakout_candle=None, retest_candles=[],
                      references=["candle.prominent_buy"]))
        self.assertEqual((r["category"], r["affects_v1_execution"]), (3, False))
        mapped, rows = map_declared_zones(
            {"declared_zones": [{"id": "BZ-1", "side": "buyer", "timeframe": "daily", "lo": 9.6, "hi": 10.8}],
             "evidence_ids": ["BZ-1"]}, {"buyer_zones": [], "seller_zones": []}, FRAMES)
        self.assertEqual(mapped["evidence_ids"], ["BZ-UNMATCHED-1"])


SLICES = Path.home() / "TradingLab_Data" / "research_historical" / "dev" / "slices"


def real(symbol, when):
    from core.role_b_file_exchange import Lab
    import run_dev_research_01 as run01
    cut = int(datetime.strptime(when, "%Y-%m-%d %H:%M").replace(tzinfo=ET).timestamp() * 1000)
    with tempfile.TemporaryDirectory() as tmp:
        lab = Lab([run01._entry(symbol)], cut, Path(tmp) / "j.jsonl", discovery_mode=True)
        return {f: lab.chart(f"US:{symbol}", f, 500)["bars"] for f in (1440, 60, 15)}, cut


@unittest.skipUnless((SLICES / "MARA.json").is_file(), "private development slices not present")
class RealData(unittest.TestCase):
    def test_mara_low_to_close_buying_zones_are_valid_outside_v1(self):
        frames, cut = real("MARA", "2026-08-25 10:30")
        for day, lo, hi in (("2026-08-19", 8.68, 9.66), ("2026-08-20", 9.96, 11.14)):
            r = verify_zone(claim(zone_type="buying_candle", formation_candles=[f"1d:{day}"], lo=lo, hi=hi,
                                  known_after_candle=f"1d:{day}", breakout_candle=None, retest_candles=[],
                                  references=["candle.prominent_buy"]), frames, cut)
            self.assertIn(r["category"], (2, 3), r)
            self.assertEqual(r["facts"]["boundary_convention"], "low_to_close")

    def test_smr_seller_zone_the_validator_failed(self):
        frames, cut = real("SMR", "2026-08-25 10:30")
        recorded = {"id": "SZ-1", "side": "seller", "timeframe": "daily", "lo": 9.95, "hi": 10.135}
        self.assertEqual(verify_zone(recorded, frames, cut)["category"], 6)   # as recorded: no formation candles
        completed = claim(id="SZ-1", side="seller", zone_type="prior_high", lo=9.955, hi=10.135,
                          formation_candles=["1d:2026-08-13", "1d:2026-08-14"],
                          known_after_candle="1d:2026-08-14", breakout_candle=None, retest_candles=[],
                          references=["zone.prior_high"])
        r = verify_zone(completed, frames, cut)               # candles supplied by me, not by the model
        self.assertEqual((r["category"], r["counts_as_analytical_error"]), (2, False), r)


if __name__ == "__main__":
    unittest.main()

"""TL-MAC-001: every supported buy zone and bullish pattern can qualify and reach the execution gate; invented, incomplete, unsupported and risk-violating claims cannot.
All prices are hand-written or SYNTHETIC. Nothing here says any of these setups is a good trade, and the deterministic V1 inventory is not used."""
from __future__ import annotations

import copy
import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

from atie import context as X
from atie import contract as C
from atie import methodology as M
from atie.config import ATIEConfig
from atie.target_evidence import verify_target_evidence
from atie.tests import agents as A
from atie.tests.test_atie import build, run
from core.market_tools import MarketView

ET = ZoneInfo("America/New_York")
START = datetime(2026, 3, 2, 9, 30, tzinfo=ET)


def r(o, h, l, c, v=1000):
    return (o, h, l, c, v)


def bar(row, t, minutes):
    o, h, l, c, v = row
    return {"t": int(t.timestamp() * 1000), "end": int((t + timedelta(minutes=minutes)).timestamp() * 1000), "o": o, "h": h, "l": l, "c": c, "v": v, "et_date": t.date().isoformat()}


def series(rows, minutes=15, start=START):
    return [bar(x, start + timedelta(minutes=minutes * i), minutes) for i, x in enumerate(rows)]


class Data:
    symbols = ["AAA"]

    def __init__(self, frames):
        self.f = frames

    def frames_at(self, symbol, cutoff_ms):
        return {k: [b for b in v if b["end"] <= cutoff_ms] for k, v in self.f.items()}


# ------------------------------------------------------------------ zone sections: (rows, origin row indexes, lo, hi, extra)
BROKEN_HIGH = ([r(99, 100, 98.8, 99.8), r(99.8, 101, 99, 100.2), r(100.2, 100.6, 99.5, 100), r(100, 103.5, 99.9, 103)], [1], 99, 101, {})
ZONES = {
    "zone.broken_high": BROKEN_HIGH,
    "zone.prior_low": ([r(102, 102.5, 101, 101.5), r(100.8, 101, 99, 100.9), r(100.9, 102, 100, 101.8), r(101.8, 103.6, 101.6, 103.5)], [1], 99, 101, {}),
    "volume.definition": ([r(99.5, 100, 99, 99.6), r(99.6, 101, 99, 100.9, 5000), r(100.9, 103.6, 100.8, 103.5)], [1], 99, 101, {}),
    "candle.prominent_buy": ([r(99.4, 99.8, 99.2, 99.5), r(99.6, 101.2, 99, 101), r(101, 103.6, 100.9, 103.5)], [1], 99, 101, {}),
    "candle.gap_down_buy": ([r(100, 100.4, 99.5, 100), r(99, 102.4, 99, 102.2), r(102.2, 103.6, 102, 103.5)], [1], 99, 102.2, {}),
    "candle.sell": ([r(102, 102.6, 101.8, 102.5), r(102.4, 102.6, 99, 100), r(100, 103.6, 99.8, 103.5)], [1], 99, 102.6, {}),
    "pattern.engulf_bull": ([r(100.5, 100.7, 99.8, 99.9), r(99.8, 101.2, 99, 101), r(101, 103.6, 100.9, 103.5)], [1], 99, 101, {}),
    "zone.fib": ([r(95.5, 96, 95, 95.8), r(96, 100.4, 95.9, 100), r(104, 107, 103.8, 106), r(106, 106.2, 102.9, 103)], [0, 2], 101, 101, {"ratio": 50}),
    "zone.uptrend": ([r(96, 96.5, 95.5, 96.2), r(96.2, 96.4, 95, 96), r(96, 100, 95.9, 99.8), r(99.8, 99.9, 99.4, 99.5), r(99.5, 101, 99, 100.8), r(100.8, 104, 99.6, 103.8), r(103.8, 103.9, 102.6, 103)],
                     [1, 2, 4, 5], 99, 101, {}),
}
# ------------------------------------------------------------------ pattern tails: (rows, key row index inside the tail, line, last row is the completing candle)
FAKEY = [r(102, 102.5, 101.2, 101.4), r(101.4, 102.2, 101.5, 101.8), r(101.8, 101.9, 100.5, 101.2), r(101.2, 103, 101, 102.8)]
CONFIRM = r(101.6, 103, 101.4, 102.8)
PATTERNS = {
    "pattern.fakey": (FAKEY, 102.5),
    "pattern.inside": ([r(102, 102.5, 100.5, 101.4), r(101.4, 102.2, 101, 101.8), r(101.8, 102.0, 101.2, 101.5), CONFIRM], 102.5),
    "pattern.engulf_bull": ([r(101.5, 101.8, 100.5, 100.8), r(100.7, 103, 100.4, 102)], 102),
    "pattern.failed_bear": ([r(101, 102, 100.8, 101.8), r(102, 102.1, 100.5, 100.7), CONFIRM], 102.1),
    "pattern.pin": ([r(101.6, 101.9, 100.2, 101.8), CONFIRM], 101.9),
    "pattern.doji_bull": ([r(101.3, 102, 100.5, 101.35), CONFIRM], 102),
    "pattern.above_sell": ([r(102, 102.9, 101.8, 102.8), r(102.6, 102.7, 100.5, 101.2), r(101.2, 103.4, 101, 103.2)], 102.7),
    "volume.above": ([r(101.5, 102, 100.5, 101, 9000), CONFIRM], 102),
    "pattern.broken_buy": ([r(101.2, 101.4, 100.9, 101), r(101, 102.6, 100.8, 102.5), r(102.4, 102.5, 100.6, 101.5), r(101.5, 103.1, 101.4, 103)], 102.6),
    "pattern.false_break": ([r(101.5, 102, 100.8, 101.2), r(101.2, 102.2, 101, 102), r(102, 102.1, 100.5, 101), CONFIRM], 102.1),
}
KEY_AT = {"pattern.failed_bear": 1, "pattern.above_sell": 1, "pattern.broken_buy": 1}                   # tails that start with a candle before the key candle
CANDLES = {"pattern.engulf_bull": lambda n: [0, 1]}
COMBOS = [(z, "pattern.fakey") for z in ZONES] + [("zone.broken_high", p) for p in PATTERNS if p != "pattern.fakey"] + [("zone.current", "volume.above"), ("zone.current", "pattern.above_sell")]


def build_setup(zone_id, pattern_id):
    """(rows, claim function). The claim function reads ids and prices from the bars actually written, never from the verifier."""
    tail, line = PATTERNS[pattern_id]
    head = [r(101, 101.8, 100.8, 101.2)] if zone_id == "zone.current" else ZONES[zone_id][0]          # zone.current: one earlier candle to compare volume and change with
    rows = head + tail
    k = len(head) + KEY_AT.get(pattern_id, 0)

    def claims(bars, scale=1.0):
        ids = [MarketView.cid(b, 15) for b in bars]
        at = len(bars) - 1
        key = bars[k]
        lvl = {"pattern.engulf_bull": bars[at]["c"], "pattern.false_break": bars[at - 1]["h"]}.get(pattern_id, key["h"])
        candles = ids[k:at + 1]
        low = min(b["l"] for b in bars[k:at + 1])
        trigger = {"rule_id": pattern_id, "tf": 15, "at": ids[at], "level": lvl, "candles": candles, "pattern_low": low}
        if zone_id == "zone.current":
            zone = {"rule_id": zone_id, "frame": 15, "origin": [ids[k]], "lo": key["l"], "hi": key["h"]}
        else:
            _rows, origin, lo, hi, extra = ZONES[zone_id]
            base = len(bars) - len(rows)
            if zone_id == "zone.fib":
                lvl50 = bars[base + 2]["h"] - (bars[base + 2]["h"] - bars[base]["l"]) * 0.5
                zlo = zhi = round(lvl50, 4)
            else:
                pick = lambda want: min((bars[base + i][x] for i in origin for x in "ohlc"), key=lambda v: abs(v - want * scale))
                zlo, zhi = pick(lo), pick(hi)
            zone = {"rule_id": zone_id, "frame": 15, "origin": [ids[base + i] for i in origin], "lo": zlo, "hi": zhi, **extra}
        zone["state"] = "بكر"
        return zone, trigger
    return rows, claims


def check(zone_id, pattern_id, rows=None, mutate=None, stop=None, frames=None, cutoff=None):
    base_rows, claims = build_setup(zone_id, pattern_id)
    bars = series(rows if rows is not None else base_rows)
    zone, trigger = claims(bars)
    pt = {"zone": zone, "trigger": trigger}
    entry = {"stop": stop if stop is not None else trigger["pattern_low"], "pretrade": pt}
    if mutate:
        mutate(entry["pretrade"])
    return M.verify_entry(entry, Data(frames or {15: bars}), "AAA", cutoff if cutoff is not None else bars[-1]["end"])


def problems(res):
    return res["pattern_problems"] + res["zone_problems"] + res["stop_problems"]


class EverySupportedZoneAndPatternQualifies(unittest.TestCase):
    def test_the_combinations_cover_every_supported_id(self):
        self.assertEqual({z for z, _ in COMBOS}, set(M.BUYER_ZONES))
        self.assertEqual({p for _, p in COMBOS}, set(M.BULL_PATTERNS))

    def test_each_combination_qualifies_on_its_own_candles(self):
        for z, p in COMBOS:
            with self.subTest(zone=z, pattern=p):
                self.assertEqual(problems(check(z, p)), [])

    def test_a_chosen_id_marked_present_clears_the_role_check(self):
        for z, p in COMBOS:
            rows = [{"rule_id": x, "status": "MET" if C.RULE_ROLE_REGISTRY[x]["role"] == "REQUIREMENT" else "OBSERVED"} for x in (z, p) if x != z or z != p]
            rows += [{"rule_id": "method.stop", "status": "MET"}, {"rule_id": "zone.downtrend", "status": "ABSENT"}, {"rule_id": "zone.seller", "status": "ABSENT"}]
            checked, block, _ = C.check_assessments(rows)
            with self.subTest(zone=z, pattern=p):
                self.assertEqual((block, C.entry_blockers(checked, z, p)), ([], []))

    def test_a_tested_zone_is_reported_as_tested_and_a_broken_top_word_is_replaced_by_the_computed_state(self):
        rows, claims = build_setup("zone.broken_high", "pattern.fakey")
        rows = rows[:4] + [r(103, 103.5, 102, 103.2), r(103.2, 103.3, 100.8, 102), r(102, 103.2, 101.9, 103)] + rows[4:]      # price left the zone, then one return that held
        bars = series(rows)
        ids = [MarketView.cid(b, 15) for b in bars]
        zone = {"rule_id": "zone.broken_high", "frame": 15, "origin": [ids[1]], "lo": bars[1]["l"], "hi": bars[1]["h"], "state": "مخترقة"}
        trigger = {"rule_id": "pattern.fakey", "tf": 15, "at": ids[-1], "level": bars[7]["h"], "candles": ids[7:], "pattern_low": min(b["l"] for b in bars[7:])}
        res = M.verify_entry({"stop": trigger["pattern_low"], "pretrade": {"zone": zone, "trigger": trigger}}, Data({15: bars}), "AAA", bars[-1]["end"])
        self.assertEqual(problems(res), [])
        self.assertEqual((res["zone"]["computed_state"], res["zone"]["claimed_state"], res["zone"]["earlier_returns"]), ("مختبرة", "مخترقة", 1))


class UnsupportedClaimsCannotPass(unittest.TestCase):
    def assertRefused(self, res, fragment):
        self.assertTrue(any(fragment in x for x in problems(res)), problems(res))

    def test_invented_zone_bounds(self):
        self.assertRefused(check("zone.broken_high", "pattern.fakey", mutate=lambda pt: pt["zone"].update(lo=98.11, hi=101.37)), "must each be a price")

    def test_a_candle_that_does_not_exist(self):
        self.assertRefused(check("zone.broken_high", "pattern.fakey", mutate=lambda pt: pt["zone"].update(origin=["15m:2026-03-01T10:00"])), "is not a closed 15m candle")

    def test_a_top_that_was_never_broken(self):
        rows = build_setup("zone.broken_high", "pattern.fakey")[0]
        rows = rows[:3] + [r(100, 100.9, 99.9, 100.8)] + rows[4:]
        self.assertRefused(check("zone.broken_high", "pattern.fakey", rows=rows), "it has not been broken")

    def test_a_zone_closed_below_is_invalidated(self):
        rows = build_setup("zone.broken_high", "pattern.fakey")[0]
        rows = rows[:4] + [r(103, 103, 97.5, 98), r(98, 103, 98, 102)] + rows[4:]
        res = check("zone.broken_high", "pattern.fakey", rows=rows, mutate=lambda pt: pt["zone"].update(origin=["15m:2026-03-02T09:45"], lo=99, hi=101))
        self.assertRefused(res, "invalidated")

    def test_the_agent_saying_the_zone_is_invalidated(self):
        self.assertRefused(check("zone.broken_high", "pattern.fakey", mutate=lambda pt: pt["zone"].update(state="ملغاة")), "invalidated")

    def test_the_broken_top_word_is_ambiguous_for_any_other_zone(self):
        self.assertRefused(check("zone.prior_low", "pattern.fakey", mutate=lambda pt: pt["zone"].update(state="مخترقة")), "ambiguous")

    def test_a_pattern_that_never_reaches_the_zone(self):
        rows = build_setup("zone.broken_high", "pattern.fakey")[0]
        rows = rows[:4] + [r(x[0] + 4, x[1] + 4, x[2] + 4, x[3] + 4) for x in FAKEY]
        self.assertRefused(check("zone.broken_high", "pattern.fakey", rows=rows), "did not reach the zone")

    def test_an_incomplete_pattern(self):
        rows = build_setup("zone.broken_high", "pattern.fakey")[0]
        rows = rows[:-1] + [r(101.2, 102.4, 101, 102.3)]
        self.assertRefused(check("zone.broken_high", "pattern.fakey", rows=rows), "not above the line")

    def test_fakey_without_an_inside_candle(self):
        rows = build_setup("zone.broken_high", "pattern.fakey")[0]
        rows = rows[:5] + [r(101.4, 102.8, 100.4, 101.8)] + rows[6:]
        self.assertRefused(check("zone.broken_high", "pattern.fakey", rows=rows), "not inside it")

    def test_fakey_without_the_low_being_broken(self):
        rows = build_setup("zone.broken_high", "pattern.fakey")[0]
        rows = rows[:6] + [r(101.8, 101.9, 101.3, 101.5), r(101.5, 103, 101.3, 102.8)]
        self.assertRefused(check("zone.broken_high", "pattern.fakey", rows=rows), "was not broken")

    def test_the_specific_requirement_of_each_candle_class(self):
        for pattern, bad, fragment in (
                ("pattern.engulf_bull", r(101.0, 103, 100.4, 102), "not a bullish engulfing"),
                ("pattern.failed_bear", r(101.7, 102.1, 100.5, 101.6), "not a bearish engulfing"),
                ("pattern.pin", r(100.4, 101.9, 100.2, 101.8), "no long lower wick"),
                ("pattern.doji_bull", r(100.6, 102, 100.5, 101.9), "not a doji"),
                ("pattern.above_sell", r(102.6, 102.7, 100.5, 102.5), "not a selling candle"),
                ("volume.above", r(101.5, 102, 100.5, 101, 10), "does not have more volume"),
                ("pattern.broken_buy", r(101, 101.6, 100.8, 101.5), "not a buying candle")):
            with self.subTest(pattern=pattern):
                rows = list(build_setup("zone.broken_high", pattern)[0])
                i = 4 + (1 if pattern == "pattern.engulf_bull" else KEY_AT.get(pattern, 0))
                rows[i] = bad
                self.assertRefused(check("zone.broken_high", pattern, rows=rows), fragment)

    def test_a_broken_buy_candle_whose_low_was_never_broken(self):
        rows = list(build_setup("zone.broken_high", "pattern.broken_buy")[0])
        rows[6] = r(102.4, 102.5, 101.0, 101.5)
        self.assertRefused(check("zone.broken_high", "pattern.broken_buy", rows=rows), "never broken")

    def test_support_only_unknown_and_malformed_claims_are_refused_not_crashed(self):
        self.assertRefused(check("zone.broken_high", "pattern.fakey", mutate=lambda pt: pt["trigger"].update(rule_id="pattern.div_bull")), "supporting evidence only")
        self.assertRefused(check("zone.broken_high", "pattern.fakey", mutate=lambda pt: pt["trigger"].update(rule_id="pattern.moon")), "not a supported")
        for mutate in (lambda pt: pt.update(zone="support"), lambda pt: pt.update(trigger=["x"]), lambda pt: pt["zone"].update(rule_id=["zone.fib"]), lambda pt: pt["trigger"].update(rule_id={}),
                       lambda pt: pt["zone"].update(lo="99", hi="101"), lambda pt: pt["trigger"].update(level="102.5"), lambda pt: pt["trigger"].update(candles=[1, 2]), lambda pt: pt["zone"].update(origin="15m"),
                       lambda pt: pt["zone"].update(frame=[15])):
            self.assertTrue(problems(check("zone.broken_high", "pattern.fakey", mutate=mutate)))

    def test_a_stop_above_the_patterns_lowest_point(self):
        self.assertRefused(check("zone.broken_high", "pattern.fakey", stop=101.0), "method.stop")

    def test_nothing_after_the_cutoff_can_be_cited(self):
        rows = build_setup("zone.broken_high", "pattern.fakey")[0]
        self.assertRefused(check("zone.broken_high", "pattern.fakey", cutoff=series(rows)[-2]["end"]), "is not a closed 15m bar")
        day = bar((99, 101, 98, 100, 1000), datetime(2026, 3, 2, 9, 30, tzinfo=ET), 390)      # still forming at the cutoff
        bars = series(rows)
        res = check("zone.broken_high", "pattern.fakey", mutate=lambda pt: pt["zone"].update(frame=1440, origin=["1d:2026-03-02"]), frames={15: bars, 1440: [day]})
        self.assertRefused(res, "is not a closed 1440m candle")

    def test_five_minute_evidence_is_never_built_from_fifteen(self):
        self.assertRefused(check("zone.broken_high", "pattern.fakey", mutate=lambda pt: pt["trigger"].update(tf=5)), "no 5m data")
        self.assertRefused(check("zone.broken_high", "pattern.fakey", mutate=lambda pt: pt["trigger"].update(tf=1440)), "trigger.tf must be one of")


class NothingStaleQualifies(unittest.TestCase):
    """The setup completed earlier; what closed since then counts."""

    def after(self, *rows):
        return check_late(list(rows))

    def test_a_close_below_the_patterns_lowest_point_after_completion_fails_the_pattern(self):
        res = self.after(r(102.8, 103, 100, 100.2))                  # below the pattern low 100.5, still above the zone
        self.assertTrue(any("has failed since it completed" in x for x in res["pattern_problems"]), res)
        self.assertEqual(res["zone_problems"], [])

    def test_a_close_below_the_zone_after_completion_invalidates_the_zone(self):
        res = self.after(r(102.8, 103, 98, 98.5))
        self.assertTrue(any("invalidated" in x for x in res["zone_problems"]), res)
        self.assertEqual(res["zone"]["computed_state"], "ملغاة")

    def test_a_wick_below_that_does_not_close_below_changes_nothing(self):
        self.assertEqual(problems(self.after(r(102.8, 103, 98, 102))), [])


def check_late(extra):
    rows, claims = build_setup("zone.broken_high", "pattern.fakey")
    bars = series(rows + extra)
    zone, trigger = claims(bars[:len(rows)])
    return M.verify_entry({"stop": trigger["pattern_low"], "pretrade": {"zone": zone, "trigger": trigger}}, Data({15: bars}), "AAA", bars[-1]["end"])


class StructureChallenges(unittest.TestCase):
    def one(self, evidence, value="ESTABLISHED_UP"):
        rows = series([r(100, 101, 99, 100)] * 3, minutes=60)
        o = {"symbol": "AAA", "frame": 60, "kind": "structure_state", "value": value, "status": "confirmed", "source": "tool"}
        if evidence is not None:
            o["evidence"] = evidence
        with mock.patch.object(X, "measure_structure", lambda d, s, t, f: "ESTABLISHED_DOWN"):
            got = X.check_observations([o], data=Data({60: rows}), cutoff_ms=rows[-1]["end"], universe=["AAA"], shown_events={})[0]
        return got, [MarketView.cid(b, 60) for b in rows]

    def test_a_reading_that_cites_visible_candles_is_a_recorded_challenge(self):
        ids = self.one(None)[1]
        got, _ = self.one(ids[:2])
        self.assertEqual((got["verdict"], got["challenge_evidence"], got["host_value"]), ("challenged", ids[:2], "ESTABLISHED_DOWN"))

    def test_unseen_missing_or_malformed_evidence_is_no_challenge_and_never_raises(self):
        ids = self.one(None)[1]
        for ev in (None, [], ids[:1], ["60m:2001-01-01T10:00", "60m:2001-01-01T11:00"], [ids[0], "60m:2001-01-01T10:00"], [1, 2], {"a": 1}, "60m", 7):
            with self.subTest(ev=ev):
                got, _ = self.one(ev)
                self.assertNotEqual(got["verdict"], "challenged", got)


class FailureRecord(unittest.TestCase):
    """The protective stop acts on a touch; the record says separately whether the bar closed below the pattern's failure point."""

    def outcome(self, low, close):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            data = build(td)

            class Agent(PlantedAgent):
                def __call__(inner, messages, n):
                    out = super().__call__(messages, n)
                    for e in json.loads(out).get("entries") or []:
                        from atie.replay import iso_et
                        i = next(i for i, b in enumerate(data.bars15["AAA"]) if iso_et(b["end"]) == inner.last_brief["tick_et"])
                        fill, later = data.bars15["AAA"][i + 1], data.bars15["AAA"][i + 2]
                        fill.update(o=e["entry"], h=e["entry"] * 1.001, l=e["entry"] * 0.999, c=e["entry"])
                        later.update(o=e["entry"], h=e["entry"] * 1.001, l=e["stop"] * low, c=e["stop"] * close)
                    return out
            with mock.patch("atie.context.measure_structure", lambda d, s, t, f: "UNDETERMINED"):
                ex, _, _, _ = run(td, Agent(data, "zone.broken_high", "pattern.fakey"), data=data, target_evidence=True, max_ticks=23)
            return [x["payload"] for x in ex.journal.rows if x["kind"] == "outcome"]

    def test_touch_only(self):
        o = self.outcome(0.999, 1.002)
        self.assertEqual((o[0]["bar_closed_below_it"], o[0]["analytical_invalidation"] > 0), (False, True), o)

    def test_close_below(self):
        o = self.outcome(0.998, 0.999)
        self.assertEqual(o[0]["bar_closed_below_it"], True, o)


class OtherFrames(unittest.TestCase):
    def test_a_real_five_minute_trigger_under_a_fifteen_minute_zone(self):
        zone_bars = series(ZONES["zone.broken_high"][0])
        five = series(FAKEY, minutes=5, start=START + timedelta(minutes=60))
        data = Data({15: zone_bars, 5: five})
        ids = [MarketView.cid(b, 5) for b in five]
        pt = {"zone": {"rule_id": "zone.broken_high", "frame": 15, "origin": [MarketView.cid(zone_bars[1], 15)], "lo": 99, "hi": 101},
              "trigger": {"rule_id": "pattern.fakey", "tf": 5, "at": ids[-1], "level": 102.5, "candles": ids, "pattern_low": 100.5}}
        res = M.verify_entry({"stop": 100.5, "pretrade": pt}, data, "AAA", five[-1]["end"])
        self.assertEqual(problems(res), [])
        errs, facts = verify_target_evidence({"kind": "candle_high", "frame": 5, "ref": ids[-1], "price": 103}, 102.8, 103, data.frames_at("AAA", five[-1]["end"]), "AAA", five[-1]["end"])
        self.assertEqual(errs, [], facts)
        lower = copy.deepcopy(pt); lower["zone"]["frame"] = 5; lower["trigger"]["tf"] = 15
        self.assertTrue(M.verify_entry({"stop": 100.5, "pretrade": lower}, data, "AAA", five[-1]["end"])["zone_problems"])

    def test_daily_and_weekly_zones_and_weekly_target_evidence(self):
        days = [datetime(2026, 1, 5, 9, 30, tzinfo=ET) + timedelta(days=i) for i in range(56)]
        days = [d for d in days if d.weekday() < 5 and d < START]                       # eight whole weeks before the intraday bars
        daily_rows = [(99, 100, 98.8, 99.8, 1000)] * 5 + [(99.8, 101, 99, 100.2, 1000)] * 5 + [(100.2, 100.6, 99.5, 100, 1000)] * 5 + [(100, 103.5, 99.9, 103, 1000)] * (len(days) - 15)
        daily = [bar(x, d, 390) for x, d in zip(daily_rows, days)]
        tail = series(FAKEY)
        data = Data({15: tail, 1440: daily})
        _rows, claims = build_setup("zone.broken_high", "pattern.fakey")
        _z, trigger = claims(series(ZONES["zone.broken_high"][0] + FAKEY))
        ids = [MarketView.cid(b, 15) for b in tail]
        trigger.update(at=ids[-1], candles=ids)
        view = MarketView(data.frames_at("AAA", tail[-1]["end"]), "AAA", tail[-1]["end"])
        week2 = view.cid(view.bars(10080)[1], 10080)
        for frame, origin in ((10080, week2), (1440, "1d:" + days[7].date().isoformat())):
            with self.subTest(frame=frame):
                pt = {"zone": {"rule_id": "zone.broken_high", "frame": frame, "origin": [origin], "lo": 99, "hi": 101}, "trigger": trigger}
                if frame == 1440:
                    pt["zone"]["origin"] = ["1d:" + days[9].date().isoformat()]
                self.assertEqual(problems(M.verify_entry({"stop": 100.5, "pretrade": pt}, data, "AAA", tail[-1]["end"])), [])
        errs, facts = verify_target_evidence({"kind": "candle_high", "frame": 10080, "ref": view.cid(view.bars(10080)[-1], 10080), "price": 103.5}, 102.8, 103.5,
                                             data.frames_at("AAA", tail[-1]["end"]), "AAA", tail[-1]["end"])
        self.assertEqual(errs, [], facts)


# ------------------------------------------------------------------ through the real loop, PTDP and fills
class PlantedAgent(A.EnterOnce):
    """Writes one combination into the synthetic fixture and claims it, with a verified daily high as target evidence."""

    def __init__(self, data, zone_id, pattern_id, tweak=None):
        super().__init__(data, "AAA", 20, bad_unit=False)
        self.zone_id, self.pattern_id, self.tweak = zone_id, pattern_id, tweak

    def __call__(self, messages, n):
        from atie.replay import iso_et
        brief = json.loads(messages[1]["content"])
        if brief["tick_et"] != (self.last_brief or {}).get("tick_et"):
            self.tick += 1
            self.last_brief = brief
        base = {"summary": f"tick {self.tick}", "focus": ["AAA"]}
        if self.tick != self.enter_tick or self.entered:
            return json.dumps(base)
        rows, claims = build_setup(self.zone_id, self.pattern_id)
        tick_end = next(b["end"] for b in self.data.bars15["AAA"] if iso_et(b["end"]) == brief["tick_et"])
        bars = self.data.closed_15m("AAA", tick_end)[-len(rows):]
        close = bars[-1]["c"]
        scale = close / rows[-1][3]
        for b, (o, h, l, c, v) in zip(bars, rows):
            b.update(o=round(o * scale, 4), h=round(h * scale, 4), l=round(l * scale, 4), c=round(c * scale, 4), v=v)
        bars[-1]["c"] = close
        day = self.data.market["AAA"]._base.daily_bars[0]
        day["h"] = round(close * 1.2, 2)
        if not messages[-1]["content"].startswith("RESULTS:"):
            return json.dumps({"requests": [{"tool": "market", "symbol": "AAA", "op": "candles", "frame": 15, "n": 12}]})
        zone, trigger = claims(bars, scale)
        pt = json.loads(json.dumps(A.PRETRADE))
        pt["zone"] = {**pt["zone"], **zone}
        pt["trigger"].update(trigger)
        entry, stop = close, trigger["pattern_low"]
        target = round(entry + 2.05 * (entry - stop), 2)
        pt["target_evidence"] = {"kind": "candle_high", "frame": 1440, "ref": "1d:" + day["et_date"], "price": day["h"]}
        chosen = [{"rule_id": x, "status": "MET" if C.RULE_ROLE_REGISTRY[x]["role"] == "REQUIREMENT" else "OBSERVED"} for x in dict.fromkeys((self.zone_id, self.pattern_id))]
        e = {"symbol": "AAA", "entry": entry, "stop": stop, "target": target, "hypothesis": "h", "evidence_ids": C.CANDLE_ID.findall(messages[-1]["content"])[:2],
             "rule_assessments": chosen + [a for a in A.ASSESS if a["rule_id"] in C.MANDATORY_FOR_ENTER], "pretrade": pt}
        if self.tweak:
            self.tweak(e)
        self.entered = True
        return json.dumps({**base, "entries": [e]})


class ThroughTheLoop(unittest.TestCase):
    def go(self, zone_id, pattern_id, tweak=None, structure="UNDETERMINED"):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            data = build(td)
            patch = mock.patch("atie.context.measure_structure", lambda d, s, t, f: structure) if structure else mock.patch("atie.tests.agents.ASSESS", A.ASSESS)
            with patch:
                ex, _, _, gate = run(td, PlantedAgent(data, zone_id, pattern_id, tweak), data=data, target_evidence=True)
            return ex, gate

    def payloads(self, ex, kind):
        return [x["payload"] for x in ex.journal.rows if x["kind"] == kind]

    def test_every_combination_gets_a_ptdp_permit_and_an_order(self):
        for z, p in COMBOS:
            with self.subTest(zone=z, pattern=p):
                ex, _ = self.go(z, p)
                self.assertEqual(ex.stats["entries_accepted"], 1, self.payloads(ex, "entry_refused"))
                q = self.payloads(ex, "qualification")[0]
                self.assertTrue(q["methodology"]["qualified"] and q["execution"]["eligible"])
                self.assertEqual((q["methodology"]["zone"]["rule_id"], q["methodology"]["pattern"]["rule_id"]), (z, p))
                self.assertIn("order_queued", [s["status"] for s in self.payloads(ex, "proposal_status")])

    def test_a_qualified_setup_in_a_downtrend_is_qualified_and_still_not_executed(self):
        ex, gate = self.go("zone.broken_high", "pattern.fakey", structure="ESTABLISHED_DOWN")
        q = self.payloads(ex, "qualification")[0]
        self.assertEqual((q["methodology"]["qualified"], q["execution"]["eligible"], ex.stats["entries_accepted"]), (True, False, 0))
        self.assertIn("D-112", q["execution"]["owner_and_safeguard_reasons"][0])
        self.assertEqual(self.payloads(ex, "entry_refused")[0]["stage"], "policy")
        self.assertEqual([e for e in gate.store.entries if e["kind"] == "execution"], [])

    def test_risk_violations_cannot_pass(self):
        def wide(e):
            e["stop"] = round(e["entry"] * 0.96, 4); e["target"] = round(e["entry"] * 1.10, 4)
        def thin(e):
            e["target"] = round(e["entry"] + 1.9 * (e["entry"] - e["stop"]), 4)
        def unsupported_target(e):
            e["target"] = round(e["entry"] * 1.5, 2)
        def seller(e):
            e["pretrade"]["seller_zone"] = {"lo": round(e["entry"] + 0.3 * (e["entry"] - e["stop"]), 4), "hi": round(e["entry"] + (e["entry"] - e["stop"]), 4), "type_ar": "منطقة بائع"}
        for name, tweak, fragment in (("stop", wide, "stop"), ("rr", thin, "below the 2.0R"), ("target", unsupported_target, "target evidence"), ("seller", seller, "seller zone")):
            with self.subTest(name):
                ex, gate = self.go("zone.broken_high", "pattern.fakey", tweak=tweak)
                self.assertEqual(ex.stats["entries_accepted"], 0)
                self.assertIn(fragment, json.dumps(self.payloads(ex, "entry_refused")[0]["reasons"]))
                self.assertEqual([e for e in gate.store.entries if e["kind"] == "execution"], [])
                self.assertIn("refused", [s["status"] for s in self.payloads(ex, "proposal_status")])


if __name__ == "__main__":
    unittest.main()


# ------------------------------------------------------------------ the proposal record
def production_cfg():
    cfg = ATIEConfig()                                   # coverage follow-up and one entry repair ON, as in production
    cfg.portfolio.require_target_evidence = True
    return cfg


class ProposalRecord(unittest.TestCase):
    def go(self, after=None, tweak=None, first=None):
        """`after(messages)` answers any host message that follows the entry; `first` replaces the reply that carries the entry."""
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            data = build(td)

            class Agent(PlantedAgent):
                def __call__(inner, messages, n):
                    last = messages[-1]["content"]
                    if inner.entered and not last.startswith("RESULTS:") and messages[-1]["role"] == "user" and len(messages) > 2 and json.loads(messages[1]["content"])["tick_et"] == inner.last_brief["tick_et"] and after:
                        return after(messages)
                    out = super().__call__(messages, n)
                    if first and '"entries"' in out:
                        return first(out)
                    return out
            with mock.patch("atie.context.measure_structure", lambda d, s, t, f: "UNDETERMINED"):
                ex, _, _, _ = run(td, Agent(data, "zone.broken_high", "pattern.fakey", tweak), cfg=production_cfg(), data=data, target_evidence=True)
            return ex

    def payloads(self, ex, kind):
        return [x["payload"] for x in ex.journal.rows if x["kind"] == kind]

    def statuses(self, ex):
        return [(s["proposal_id"], s["status"]) for s in self.payloads(ex, "proposal_status")]

    def test_a_proposal_without_any_knowledge_fetch_goes_to_the_gates_with_no_follow_up(self):
        ex = self.go()
        at = self.payloads(ex, "proposal")[0]["tick"]
        self.assertEqual([x for x in self.payloads(ex, "coverage_follow_up") if x["tick"] == at], [])
        self.assertEqual(self.payloads(ex, "proposal")[0]["entry_as_written"]["symbol"], "AAA")
        self.assertEqual(self.statuses(ex)[0], ("P0001", "order_queued"))
        self.assertIn(self.statuses(ex)[1][1], ("filled", "fill_refused", "order_expired"))

    def test_a_withdrawal_after_the_repair_message_keeps_the_proposal_and_the_agents_reason(self):
        ex = self.go(tweak=lambda e: e.update(evidence_ids=["15m:2001-01-01T10:00"]), after=lambda m: json.dumps({"summary": "I withdraw it: I cannot support it"}))
        self.assertEqual(self.statuses(ex), [("P0001", "withdrawn")])
        self.assertIn("I withdraw it", json.dumps(self.payloads(ex, "proposal_status")[0]["reasons"]))
        self.assertEqual(len(self.payloads(ex, "proposal")), 1)

    def test_a_revision_keeps_both_versions(self):
        def fix(m):
            first = json.loads([x for x in m if x["role"] == "assistant"][-1]["content"])
            first["entries"][0]["evidence_ids"] = C.CANDLE_ID.findall(" ".join(x["content"] for x in m if x["content"].startswith("RESULTS:")))[:2]
            return json.dumps(first)
        ex = self.go(tweak=lambda e: e.update(evidence_ids=["15m:2001-01-01T10:00"]), after=fix)
        self.assertEqual(len(self.payloads(ex, "proposal")), 2, self.payloads(ex, "entry_refused"))
        self.assertEqual(self.statuses(ex)[:2], [("P0002", "order_queued"), ("P0001", "revised")])

    def test_a_proposal_inside_an_unusable_reply_is_kept(self):
        ex = self.go(first=lambda out: json.dumps({**json.loads(out), "unknown_key": 1}), after=lambda m: json.dumps({"summary": "nothing"}))
        self.assertEqual(self.payloads(ex, "proposal")[0]["how"], "written in a malformed reply")
        self.assertEqual(len(self.statuses(ex)), 1)
        self.assertIn(self.statuses(ex)[0][1], ("withdrawn", "not_submitted"))


# ------------------------------------------------------------------ who a refusal comes from, and what is kept for independent review
class Authority(unittest.TestCase):
    def test_every_problem_says_who_it_comes_from(self):
        cases = [check("zone.broken_high", "pattern.fakey", mutate=m) for m in (lambda pt: pt["zone"].update(lo=98.11, hi=101.37), lambda pt: pt["trigger"].update(tf=1440), lambda pt: pt.update(zone="x"),
                                                                                lambda pt: pt["trigger"].update(level=55), lambda pt: pt["zone"].update(state="ملغاة"))]
        cases.append(check("zone.broken_high", "pattern.fakey", stop=101.0))
        for res in cases:
            self.assertTrue(problems(res))
            for x in problems(res):
                self.assertTrue(x.startswith((M.TEACHER, M.READING, M.EVIDENCE)), x)

    def test_the_stated_percents_are_the_teachers_only_on_fifteen_minutes_and_daily(self):
        self.assertEqual(M.VERBATIM_PCT, (15, 1440))
        rows = list(build_setup("zone.broken_high", "pattern.above_sell")[0])
        rows[5] = r(102.6, 102.7, 100.5, 102.5)
        self.assertTrue(any(x.startswith(M.TEACHER) and "not a selling candle" in x for x in problems(check("zone.broken_high", "pattern.above_sell", rows=rows))))

    def test_a_pass_says_which_project_readings_it_rested_on(self):
        res = check("zone.broken_high", "pattern.pin")
        self.assertTrue(any("pin shape" in x for x in res["pattern"]["relied_on_engineering_readings"]))
        self.assertTrue(any("one candle on each side" in x for x in res["zone"]["relied_on_engineering_readings"]))

    def test_the_rules_answer_marks_engineering_readings(self):
        from atie.config import ATIEConfig
        from atie.tools import ToolHost
        got = ToolHost(None, None, None, None, ATIEConfig().context, 0, C.Episode())._one({"tool": "rules"})
        rows = {x["rule_id"]: x for x in got["choose_one_bullish_pattern"]}
        self.assertIn("engineering_reading", rows["pattern.pin"])
        self.assertNotIn("engineering_reading", rows["pattern.engulf_bull"])
        self.assertIn("owner rules", got["authority"])


class IndependentReviewRecord(unittest.TestCase):
    def go(self, pattern="pattern.fakey", tweak=None, structure="UNDETERMINED", observations=None, rows_hook=None):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            data = build(td)

            class Agent(PlantedAgent):
                def __call__(inner, messages, n):
                    o = json.loads(super().__call__(messages, n))
                    if o.get("entries") and observations:
                        o["observations"] = observations(o["entries"][0])
                    return json.dumps(o)
            with mock.patch("atie.context.measure_structure", lambda d, s, t, f: structure):
                ex, _, _, _ = run(td, Agent(data, "zone.broken_high", pattern, tweak), data=data, target_evidence=True, max_ticks=21)
            return ex

    def payloads(self, ex, kind):
        return [x["payload"] for x in ex.journal.rows if x["kind"] == kind]

    def test_a_challenged_downtrend_is_still_refused_and_recorded_for_review(self):
        def reading(e):
            day = e["pretrade"]["target_evidence"]["ref"]                              # the daily candle the run was shown
            return [{"symbol": "AAA", "frame": 1440, "kind": "structure_state", "value": "ESTABLISHED_UP", "status": "confirmed", "source": "tool", "evidence": [day, "1d:2026-03-03"]}]
        ex = self.go(structure="ESTABLISHED_DOWN", observations=reading)
        self.assertEqual(ex.stats["entries_accepted"], 0)
        items = {i["type"]: i for i in self.payloads(ex, "independent_review")}
        self.assertEqual(set(items), {"structure_challenge", "downtrend_refusal"})
        ch = items["structure_challenge"]
        self.assertEqual((ch["host_reading_D116"], ch["agent_reading"], len(ch["cited_candles"])), ("ESTABLISHED_DOWN", "ESTABLISHED_UP", 2))
        self.assertEqual(items["downtrend_refusal"]["agent_challenges_this_review"][0]["cited_candles"], ch["cited_candles"])
        self.assertIn("none", items["downtrend_refusal"]["override"])

    def test_a_refusal_resting_only_on_a_project_reading_is_undetermined_not_disqualified(self):
        def no_wick(e):
            e["pretrade"]["trigger"]["rule_id"] = "pattern.pin"                        # the mother candle has no long lower wick under the project's shape
            e["rule_assessments"] = [dict(a, rule_id="pattern.pin", status="OBSERVED") if a["rule_id"] == "pattern.fakey" else a for a in e["rule_assessments"]]
        ex = self.go(tweak=no_wick)
        q = self.payloads(ex, "qualification")[0]["methodology"]
        self.assertEqual((q["status"], q["qualified"]), ("undetermined_engineering_reading", None), q["problems"])
        self.assertEqual(self.payloads(ex, "entry_refused")[0]["stage"], "engineering_reading")
        self.assertEqual([i["type"] for i in self.payloads(ex, "independent_review")], ["engineering_reading_refusal"])
        self.assertEqual(ex.stats["entries_accepted"], 0)

    def test_a_hold_is_journaled(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            data = build(td)

            class Holder(PlantedAgent):
                def __call__(inner, messages, n):
                    pos = json.loads(messages[1]["content"])["portfolio"]["positions"]
                    if pos:
                        return json.dumps({"summary": "h", "manage": [{"position_id": pos[0]["position_id"], "action": "HOLD", "reason": "r"}]})
                    return super().__call__(messages, n)
            with mock.patch("atie.context.measure_structure", lambda d, s, t, f: "UNDETERMINED"):
                ex, _, _, _ = run(td, Holder(data, "zone.broken_high", "pattern.fakey"), data=data, target_evidence=True, max_ticks=23)
            self.assertTrue(self.payloads(ex, "position_held") or not ex.stats["fills"], ex.stats)


class TightStopFills(unittest.TestCase):
    def test_a_stop_so_tight_that_one_percent_risk_exceeds_cash_still_fills_with_less(self):
        from atie.replay import RealisticAccount
        a = RealisticAccount(266.67, fee_rate=0.0005, slippage=0.001, risk_per_trade=0.01, hard_drawdown=0.05, max_stop=0.03)
        entry, stop = 91.11, 90.775
        qty = a.size_qty(entry, stop, price_by_symbol={})
        cost = entry * (1 + a.slippage) * qty * (1 + a.fee_rate)
        self.assertLessEqual(cost, a.cash)
        self.assertGreater(cost, a.cash * 0.99)
        self.assertLess((entry - stop) * qty, 266.67 * 0.01)

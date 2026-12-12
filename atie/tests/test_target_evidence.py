"""Target-evidence verification (owner economic policy): the target must not exceed ONE cited, host-verified market level. Plumbing tests on synthetic bars."""
import unittest

from core import perception as PERC
from core.market_tools import MarketView
from core.perception import rows_of

from atie.target_evidence import verify_target_evidence
from atie.tests.test_atie import build
from atie.tests.test_preflight import Base


class Verify(Base):
    def setUp(self):
        super().setUp()
        self.data = build(self.td)
        self.t = self.data.event_times[len(self.data.event_times) // 2 + 3]
        self.frames = self.data.frames_at("AAA", self.t)
        bars = [b for b in self.frames[15] if b["end"] <= self.t]
        self.hi = max(bars, key=lambda b: b["h"])
        self.hid = PERC.candle_id(self.hi, 15)

    def v(self, ev, entry, target):
        return verify_target_evidence(ev, entry, target, self.frames, "AAA", self.t)

    def ev(self, **kw):
        d = {"kind": "candle_high", "frame": 15, "ref": self.hid, "price": self.hi["h"]}
        d.update(kw)
        return d

    def test_missing_and_malformed_evidence_is_refused(self):
        self.assertTrue(self.v(None, 1.0, 2.0)[0])
        self.assertTrue(self.v({"kind": "vibes", "frame": 15, "ref": "x", "price": 1}, 1.0, 2.0)[0])
        self.assertTrue(self.v(self.ev(frame=5), 1.0, 2.0)[0])
        self.assertTrue(self.v(self.ev(price=True), 1.0, 2.0)[0])

    def test_unknown_candle_is_refused(self):
        errs, _ = self.v(self.ev(ref="15m:1999-01-01T10:00"), self.hi["h"] - 2, self.hi["h"] - 1)
        self.assertTrue(any("not a closed 15m candle visible" in e for e in errs))

    def test_a_candle_that_closes_after_the_cutoff_is_not_visible(self):
        later = [b for b in self.frames[15] if b["end"] > self.t]
        if later:
            errs, _ = self.v(self.ev(ref=PERC.candle_id(later[0], 15), price=later[0]["h"]), later[0]["h"] - 2, later[0]["h"] - 1)
            self.assertTrue(errs)

    def test_cited_price_must_be_the_candles_own_high(self):
        errs, _ = self.v(self.ev(price=self.hi["h"] + 1.0), self.hi["h"] - 3, self.hi["h"] - 2)
        self.assertTrue(any("is not the candle_high" in e for e in errs))

    def test_target_at_or_below_the_cited_high_passes_and_above_fails(self):
        entry = self.hi["h"] - 2
        self.assertEqual(self.v(self.ev(), entry, self.hi["h"])[0], [])
        self.assertEqual(self.v(self.ev(), entry, self.hi["h"] - 0.5)[0], [])
        errs, _ = self.v(self.ev(), entry, self.hi["h"] + 0.5)
        self.assertTrue(any("exceeds the cited market level" in e for e in errs))

    def test_the_cited_level_must_be_above_the_entry(self):
        errs, _ = self.v(self.ev(), self.hi["h"] + 1, self.hi["h"] + 2)
        self.assertTrue(any("not above the entry" in e for e in errs))

    def test_area_boundaries_are_verified_against_the_areas_op(self):
        mv = MarketView(self.frames, "AAA", self.t)
        found = None
        for f in (1440, 60):
            res = mv.execute([{"op": "areas", "frame": f, "limit": 100}])[0]["results"][0]
            rows = rows_of(res["areas"]) if res.get("areas") else []
            if rows:
                found = (f, rows[0]); break
        if found is None:
            self.skipTest("no area on the synthetic fixture")
        f, a = found
        ok, facts = self.v({"kind": "area_low", "frame": f, "ref": a["origin_candle"], "price": a["low"]}, a["low"] - 2, a["low"] - 1)
        self.assertEqual(ok, [])
        self.assertEqual(facts["market_value_at_ref"], a["low"])
        bad, _ = self.v({"kind": "area_high", "frame": f, "ref": a["origin_candle"], "price": a["low"]}, a["low"] - 2, a["low"] - 1)
        self.assertTrue(bad or a["low"] == a["high"])
        unk, _ = self.v({"kind": "area_low", "frame": f, "ref": "nope", "price": 1.0}, 1.0, 2.0)
        self.assertTrue(unk)


class InLoop(Base):
    def test_default_configuration_requires_target_evidence(self):
        from atie.config import ATIEConfig
        self.assertTrue(ATIEConfig().portfolio.require_target_evidence)

    def test_entry_without_evidence_is_refused_with_the_reason_and_counted(self):
        ex, _, _, _ = self.entry_run(target_evidence=True)
        self.assertEqual(ex.stats["entries_accepted"], 0)
        self.assertEqual(ex.stats["rejected_target_evidence"], 1)
        ref = [r["payload"] for r in ex.journal.rows if r["kind"] == "entry_refused"][0]
        self.assertTrue(any("target evidence" in x and "missing" in x for x in ref["reasons"]))
        self.assertEqual(ex.pending_entries, {})

    def test_entry_citing_an_unseen_candle_is_refused(self):
        ex, _, _, _ = self.entry_run(target_evidence=True, mutate=lambda e: e["pretrade"].update(target_evidence={"kind": "candle_high", "frame": 15, "ref": "15m:2099-01-01T10:00", "price": e["target"]}))
        self.assertEqual(ex.stats["entries_accepted"], 0)
        self.assertEqual(ex.stats["rejected_target_evidence"], 1)

    def test_entry_with_verified_evidence_is_accepted_and_the_facts_are_journaled(self):
        info = {}
        data = build(self.td)
        from atie.tests import agents as A
        import json
        from atie.tests.test_atie import run

        class Agent(A.EnterOnce):
            def __call__(s, m, n):
                out = super().__call__(m, n)
                o = json.loads(out)
                if o.get("entries"):
                    e = o["entries"][0]
                    brief = json.loads(m[1]["content"])
                    frames = data.frames_at("AAA", next(b["end"] for b in data.bars15["AAA"] if __import__("atie.replay", fromlist=["iso_et"]).iso_et(b["end"]) == brief["tick_et"]))
                    hist = [b for b in frames[15]]
                    hi = max(hist, key=lambda b: b["h"])
                    e["target"] = round(hi["h"], 2)
                    e["stop"] = round(e["entry"] - (e["target"] - e["entry"]) / 2.0, 2)
                    e["pretrade"]["target_evidence"] = {"kind": "candle_high", "frame": 15, "ref": PERC.candle_id(hi, 15), "price": hi["h"]}
                    info["rr"] = (e["target"] - e["entry"]) / (e["entry"] - e["stop"]) if e["entry"] > e["stop"] else None
                    info["entry"], info["target"], info["stop"] = e["entry"], e["target"], e["stop"]
                    return json.dumps(o)
                return out
        ex, res, _, gate = run(self.td, Agent(data, "AAA", 20, exit_tick=24), data=data, target_evidence=True)
        if info.get("target", 0) <= info.get("entry", 1e9) or abs(info["entry"] - info["stop"]) / info["entry"] > 0.03:
            self.skipTest(f"synthetic history has no usable level above the entry within the stop limit: {info}")
        self.assertEqual(ex.stats["entries_accepted"], 1, [r["payload"] for r in ex.journal.rows if r["kind"] == "entry_refused"])
        q = [r["payload"] for r in ex.journal.rows if r["kind"] == "entry_queued"][0]["rr"]
        self.assertEqual(ex.stats["fills"], 1)                                                  # end to end: proposal, verification, PTDP permit, fill at the next open, agent exit
        self.assertEqual(ex.stats["closed_trades"], 1)
        self.assertTrue(res["journal_ok"]); self.assertTrue(res["ptdp_chain_ok"])
        self.assertEqual(q["target_evidence_verified"]["kind"], "candle_high")
        self.assertTrue(q["target_evidence_verified"]["target_not_above_cited_level"])


if __name__ == "__main__":
    unittest.main()

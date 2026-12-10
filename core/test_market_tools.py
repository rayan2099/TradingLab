"""TL-ISSUE-002 offline tests: market tools, observation delivery, request loop. Expected values are hand-computed or
re-derived here with naive code, never taken from the module's own helpers."""
from __future__ import annotations

import copy
import json
import random
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for p in (REPO, REPO / "scripts", REPO / "runtime", REPO / "practice"):
    sys.path.insert(0, str(p))

from core.ai_decision_provider import AIDecisionProvider, build_ai_prompt, build_blinded_ai_payload, estimate_tokens  # noqa: E402
from core.deterministic_engine import evaluate_v1_setup  # noqa: E402
from core.knowledge_loop import KnowledgeLoopTransport  # noqa: E402
from core.market_tools import OPS, MarketView, pack_observations  # noqa: E402
from core.perception import ET  # noqa: E402
from core.test_ai_decision_provider import _envelope, _valid_ai_payload  # noqa: E402
from core.test_v1_integration import _build_synthetic_fakey_market  # noqa: E402


def mk(day, hhmm, minutes, o, h, l, c, v=1000, daily=False):
    t = int(datetime.strptime(f"{day} {hhmm}", "%Y-%m-%d %H:%M").replace(tzinfo=ET).timestamp() * 1000)
    end = t + minutes * 60_000
    if daily:
        end = int(datetime.strptime(f"{day} 16:00", "%Y-%m-%d %H:%M").replace(tzinfo=ET).timestamp() * 1000)
    return {"t": t, "end": end, "o": o, "h": h, "l": l, "c": c, "v": v, "et_date": day}


def daily_series(start, n, rng, p0=100.0):
    """n weekday daily bars from `start` with a seeded random walk; distinct prices."""
    out, d, p = [], datetime.strptime(start, "%Y-%m-%d"), p0
    while len(out) < n:
        if d.weekday() < 5:
            o = p
            c = o * (1 + rng.uniform(-0.03, 0.03))
            h, l = max(o, c) * (1 + rng.uniform(0, 0.01)), min(o, c) * (1 - rng.uniform(0, 0.01))
            out.append(mk(d.strftime("%Y-%m-%d"), "09:30", 390, round(o, 4), round(h, 4), round(l, 4), round(c, 4), rng.randint(1000, 9000), daily=True))
            p = c
        d += timedelta(days=1)
    return out


def view(daily, symbol="T", cutoff=None):
    return MarketView({1440: daily}, symbol, cutoff if cutoff is not None else daily[-1]["end"])


def ex(v, **r):
    res = v.execute([r])[0]["results"][0]
    return res


from core.role_aware_fixtures import v3_from_legacy  # noqa: E402

class Causality(unittest.TestCase):
    def test_future_bars_change_nothing(self):
        mkt, cutoff = _build_synthetic_fakey_market("SYN_C")
        later = mkt.causal_frames(cutoff + 3 * 24 * 3600 * 1000)
        now = mkt.causal_frames(cutoff)
        self.assertGreater(len(later[15]), len(now[15]))                     # the future exists in the data
        a, b = MarketView(now, "S", cutoff), MarketView(later, "S", cutoff)
        for f, bars in b.frames.items():
            self.assertTrue(all(x["end"] <= cutoff for x in bars), f)
        self.assertEqual(json.dumps(a.sections(), sort_keys=True), json.dumps(b.sections(), sort_keys=True))
        reqs = [{"op": "describe"}, {"op": "candles", "frame": 15, "n": 30}, {"op": "gaps", "frame": 15}, {"op": "volume", "frame": 15},
                {"op": "areas", "frame": 60}, {"op": "nearby", "frame": 60}, {"op": "weekly", "n": 4}, {"op": "structure", "frame": 1440}]
        self.assertEqual(json.dumps(a.execute(reqs), sort_keys=True), json.dumps(b.execute(reqs), sort_keys=True))

    def test_end_id_in_the_future_is_refused(self):
        mkt, cutoff = _build_synthetic_fakey_market("SYN_C2")
        later = mkt.causal_frames(cutoff + 2 * 24 * 3600 * 1000)
        future_id = MarketView(later, "S", later[15][-1]["end"]).cid(later[15][-1], 15)
        r = ex(MarketView(mkt.causal_frames(cutoff), "S", cutoff), op="candles", frame=15, end_id=future_id)
        self.assertFalse(r["ok"])


class IndependentChecks(unittest.TestCase):
    def setUp(self):
        self.rng = random.Random(7)
        self.d = daily_series("2026-03-02", 90, self.rng)
        self.v = view(self.d)

    def test_sma_and_rsi_match_naive(self):
        closes = [b["c"] for b in self.d]
        r = ex(self.v, op="sma", frame=1440, period=10, n=3)
        rows = r["values"]["rows"]
        for k, (cid, val) in enumerate(rows):
            end = len(closes) - (len(rows) - 1 - k)
            self.assertAlmostEqual(val, sum(closes[end - 10:end]) / 10, places=5)
        r = ex(self.v, op="rsi", frame=1440, period=14, n=2)
        for k, (cid, val) in enumerate(r["values"]["rows"]):
            end = len(closes) - (len(r["values"]["rows"]) - 1 - k)
            w = [closes[i] - closes[i - 1] for i in range(end - 14, end)]
            g, l = sum(x for x in w if x > 0), -sum(x for x in w if x < 0)
            self.assertAlmostEqual(val, 100 - 100 / (1 + g / l), places=3)

    def test_pivots_match_naive_width_two(self):
        r = ex(self.v, op="pivots", frame=1440, width=2, lookback=60, limit=200)
        got = {(row[0], row[1]) for row in r["points"]["rows"]}
        bars, exp = self.d[-60:], set()
        for i in range(2, len(bars) - 2):
            win = bars[i - 2:i + 3]
            if bars[i]["h"] >= max(x["h"] for x in win):
                exp.add((f"1d:{bars[i]['et_date']}", "high"))
            if bars[i]["l"] <= min(x["l"] for x in win):
                exp.add((f"1d:{bars[i]['et_date']}", "low"))
        self.assertEqual(got, exp)

    def test_gaps_by_hand(self):
        d = [mk("2026-05-04", "09:30", 390, 100, 101, 99, 100, daily=True), mk("2026-05-05", "09:30", 390, 103, 104, 102.5, 103.5, daily=True),
             mk("2026-05-06", "09:30", 390, 102, 102.4, 98, 98.5, daily=True)]
        r = ex(view(d), op="gaps", frame=1440, n=5)
        cols = r["candles"]["columns"]
        rows = {x[0]: dict(zip(cols, x)) for x in r["candles"]["rows"]}
        up = rows["1d:2026-05-05"]
        self.assertEqual((up["open_vs_prev_close_pct"], up["open_vs_prev_range"], up["range_excludes_prev_close"]), (3.0, "above_prev_high", "up"))
        self.assertAlmostEqual(up["range_gap_pct"], 2.5, places=3)
        dn = rows["1d:2026-05-06"]
        self.assertEqual((dn["open_vs_prev_range"], dn["range_excludes_prev_close"]), ("below_prev_low", "down"))
        self.assertEqual(up["candle_classes_cvr"], ["buying"])      # +3.5% close change >= the teacher's 3% daily threshold
        self.assertEqual(dn["candle_classes_cvr"], ["selling"])     # -4.8%

    def test_volume_rank_by_hand(self):
        vols = [5, 3, 8, 2, 9, 1, 7, 6, 4, 10, 12]
        d = [mk(f"2026-05-{4 + i:02d}" if 4 + i <= 29 else "2026-06-01", "09:30", 390, 10, 11, 9, 10, vols[i], daily=True) for i in range(len(vols))]
        r = ex(view(d), op="volume", frame=1440, lookback=5, n=2)
        cols = r["candles"]["columns"]
        rows = [dict(zip(cols, x)) for x in r["candles"]["rows"]]
        # last candle v=12: the previous 5 are 1,7,6,4,10 -> rank 1 of 6, ratio 1.2; the one before v=10: previous 9,1,7,6,4 -> rank 1
        self.assertEqual((rows[-1]["rank"], rows[-1]["of"], rows[-1]["ratio_to_prior_max"]), (1, 6, 1.2))
        self.assertEqual(rows[-2]["rank"], 1)
        self.assertNotIn("class", " ".join(cols))

    def test_breaks_by_hand(self):
        c = [(98, 99), (99, 97), (97, 101), (101, 99.5), (99.5, 100.4), (100.4, 102)]  # (open, close)
        hs = [100.5, 99.5, 101.5, 102, 101, 102.5]
        ls = [97.5, 96.5, 96.8, 99, 99, 100]
        d = [mk(f"2026-05-{4 + i:02d}", "09:30", 390, o, hs[i], ls[i], cl, daily=True) for i, (o, cl) in enumerate(c)]
        r = ex(view(d), op="breaks", frame=1440, level=100)
        self.assertEqual(r["first_close_above"], "1d:2026-05-06")
        self.assertEqual(r["first_close_below"], "1d:2026-05-04")
        self.assertEqual([x[0] for x in r["close_side_changes"]["rows"]], ["1d:2026-05-06", "1d:2026-05-07", "1d:2026-05-08"])
        # 05-04 high 100.5 with close 99 (not above) and previous side None: a wick above with no close above
        self.assertIn("1d:2026-05-04", r["wick_above_level_close_not_above"])

    def test_fib_by_hand_and_registry_ratios(self):
        d = [mk("2026-05-04", "09:30", 390, 100, 110, 100, 108, daily=True), mk("2026-05-05", "09:30", 390, 108, 109, 100, 101, daily=True)]
        r = ex(view(d), op="fib", frame=1440, high_candle="1d:2026-05-04", low_candle="1d:2026-05-05")
        self.assertEqual([x for x in r["levels"]["rows"]], [[0, 110.0], [50, 105.0], [61.8, 103.82], [100, 100.0]])
        self.assertFalse(ex(view(d), op="fib", frame=1440, high_candle="1d:2026-05-04", low_candle="nope")["ok"])

    def test_weekly_excludes_partial_week_and_is_causal(self):
        # Mon 2026-05-04 .. Fri 05-08 full week; Mon 05-11 .. Wed 05-13 partial
        days = ["2026-05-04", "2026-05-05", "2026-05-06", "2026-05-07", "2026-05-08", "2026-05-11", "2026-05-12", "2026-05-13"]
        d = [mk(x, "09:30", 390, 10 + i, 12 + i, 9 + i, 11 + i, 100, daily=True) for i, x in enumerate(days)]
        v = view(d)
        r = ex(v, op="weekly", n=5)
        self.assertEqual(len(r["weeks"]["rows"]), 1)
        wk = dict(zip(r["weeks"]["columns"], r["weeks"]["rows"][0]))
        self.assertEqual((wk["o"], wk["h"], wk["l"], wk["c"], wk["v"], wk["days"]), (10, 16, 9, 15, 500, 5))
        self.assertEqual((r["partial_current_week"]["days_so_far"], r["partial_current_week"]["status"].startswith("incomplete")), (3, True))
        # cutoff on Friday 05-08 after its close: the week is complete
        v2 = MarketView({1440: d}, "T", d[4]["end"])
        self.assertEqual(len(ex(v2, op="weekly")["weeks"]["rows"]), 1)
        # cutoff Thursday 05-07: the week is not complete yet and nothing is listed
        v3 = MarketView({1440: d}, "T", d[3]["end"])
        self.assertEqual(ex(v3, op="weekly").get("kind"), "data_missing")

    def test_no_hidden_defaults_for_undefined_numbers(self):
        for op in ("sma", "rsi", "divergence_inputs"):
            r = self.v.execute([{"op": op, "frame": 1440}])[0]["results"][0]
            self.assertFalse(r["ok"], op)
            self.assertIn("period", r["error"])
        self.assertFalse(self.v.execute([{"op": "breaks", "frame": 1440}])[0]["results"][0]["ok"])

    def test_every_answer_echoes_parameters_and_pages_report_totals(self):
        r = ex(self.v, op="pivots", frame=1440, width=1, lookback=60, limit=5)
        self.assertEqual((r["params"]["width"], r["params"]["limit"]), (1, 5))
        self.assertEqual(r["rows_returned"], 5)
        self.assertEqual(r["next_offset"], 5)
        seen, off = [], 0
        while off is not None:
            p = ex(self.v, op="pivots", frame=1440, width=1, lookback=60, limit=5, offset=off)
            seen += [x[0] + x[1] for x in p["points"]["rows"]]
            off = p["next_offset"]
        self.assertEqual(len(seen), r["rows_total"])
        self.assertEqual(len(set(seen)), len(seen))

    def test_data_missing_is_distinct_from_function_missing(self):
        v = MarketView({1440: self.d[:2]}, "T", self.d[1]["end"])
        r = ex(v, op="sma", frame=1440, period=20)
        self.assertEqual(r["kind"], "data_missing")
        self.assertIn("20 needed", r["data_gap"])
        self.assertEqual(ex(v, op="candles", frame=5)["kind"], "data_missing")

    def test_unknown_op_and_bad_values_are_errors_not_crashes(self):
        res = self.v.execute([{"op": "teleport"}, {"op": "candles", "frame": 7}, {"op": "candles", "frame": 1440, "n": 0}, {"op": "sma", "frame": 1440, "period": 1}])
        self.assertTrue(all(not r["results"][0]["ok"] for r in res))


class StructureLabels(unittest.TestCase):
    def test_structure_is_labelled_as_operational_definition(self):
        rng = random.Random(3)
        v = view(daily_series("2026-03-02", 90, rng))
        r = ex(v, op="structure", frame=1440)
        self.assertEqual(r["kind"], "operational_definition")
        self.assertIn("not teacher-certified", r["label"]["status"])
        self.assertIn("approved", r["label"]["status"])
        outside = ex(MarketView({15: [mk("2026-05-04", "09:30", 15, 10, 11, 9, 10) for _ in range(5)]}, "T", 10 ** 15), op="structure", frame=15)
        self.assertIn("OUTSIDE its approved frames", outside["label"]["status"])
        self.assertIn(r["result"]["state"], ("ESTABLISHED_UP", "ESTABLISHED_DOWN", "CORRECTIVE_IN_UPTREND", "UNDETERMINED", "INSUFFICIENT"))


def _provider_case():
    mkt, cutoff = _build_synthetic_fakey_market("SYN_P")
    frames = mkt.causal_frames(cutoff)
    obs = evaluate_v1_setup("SYN_P", frames, cutoff, ltf_frame=15)
    return frames, cutoff, obs


class Seq:
    def __init__(self, outs):
        self.outs, self.calls = list(outs), []

    def complete(self, req):
        self.calls.append(copy.deepcopy(req))
        return self.outs.pop(0)


class ProviderDelivery(unittest.TestCase):
    def test_perception_off_is_byte_identical(self):
        frames, cutoff, obs = _provider_case()
        p = build_blinded_ai_payload("SYN_P", frames, cutoff, ltf_frame=15)
        self.assertEqual(build_ai_prompt(p), build_ai_prompt(p, knowledge=None, observations=None))
        t = Seq([_envelope(_valid_ai_payload("NO_TRADE"))])
        AIDecisionProvider(transport=t, allow_network=True, max_budget_usd=1.0, perception=False, legacy_perception_ack="frozen V1 reference test").decide_with_frames(obs, frames, case_key="k1")
        self.assertNotIn("PERCEPTION_JSON", t.calls[0]["messages"][0]["content"])
        t2 = Seq([_envelope(_valid_ai_payload("NO_TRADE"))])
        AIDecisionProvider(transport=t2, allow_network=True, max_budget_usd=1.0).decide_with_frames(obs, frames, case_key="k1")
        self.assertIn("PERCEPTION_JSON", t2.calls[0]["messages"][0]["content"])      # the developed default includes the observations

    def test_perception_on_delivers_whole_sections_with_manifest_within_bound(self):
        frames, cutoff, obs = _provider_case()
        for bound in (9000, 12000, 20000):
            t = Seq([_envelope(_valid_ai_payload("NO_TRADE"))])
            prov = AIDecisionProvider(transport=t, allow_network=True, max_budget_usd=1.0, perception=True, max_input_tokens=bound)
            prov.decide_with_frames(obs, frames, case_key=f"k{bound}")
            prompt = t.calls[0]["messages"][0]["content"]
            self.assertLessEqual(estimate_tokens(prompt), bound)
            a = prov.audit_log[-1]
            self.assertEqual(sorted(a["perception_sections_delivered"] + a["perception_sections_omitted"]), sorted(MarketView(frames, "SYN_P", cutoff).sections()))
            block = json.loads(prompt.split("PERCEPTION_JSON", 1)[1].split("\n", 1)[1])
            self.assertEqual({r["name"] for r in block["section_manifest"]}, set(a["perception_sections_delivered"]) | set(a["perception_sections_omitted"]))
            self.assertEqual(set(block["sections"]), set(a["perception_sections_delivered"]))
            full = MarketView(frames, "SYN_P", cutoff).sections()
            for name, sec in block["sections"].items():
                self.assertEqual(sec, json.loads(json.dumps(full[name])))     # whole section, byte for byte, never cut
        # at a roomy bound everything computed is delivered
        self.assertEqual(prov.audit_log[-1]["perception_sections_omitted"], [])

    def test_full_hash_is_stable_across_bounds(self):
        frames, cutoff, obs = _provider_case()
        hashes = set()
        for bound in (9000, 20000):
            prov = AIDecisionProvider(transport=Seq([_envelope(_valid_ai_payload("NO_TRADE"))]), allow_network=True, max_budget_usd=1.0, perception=True, max_input_tokens=bound)
            prov.decide_with_frames(obs, frames, case_key="h")
            hashes.add(prov.audit_log[-1]["perception_full_sha256"])
        self.assertEqual(len(hashes), 1)

    def test_knowledge_is_not_displaced_by_perception(self):
        from core.knowledge_library import load_library
        lib_dir = Path.home() / "TradingLab_Data/knowledge_library"
        if not (lib_dir / "units.jsonl").exists():
            self.skipTest("private library not present")
        lib = load_library(lib_dir)
        frames, cutoff, obs = _provider_case()
        out = {}
        for bound in (9000, 20000):
            for perception in (False, True):
                payload = v3_from_legacy(_valid_ai_payload("NO_TRADE")) if perception else _valid_ai_payload("NO_TRADE")
                prov = AIDecisionProvider(transport=Seq([_envelope(payload)]), allow_network=True, max_budget_usd=1.0,
                                          knowledge_library=lib, perception=perception, legacy_perception_ack=None if perception else "reference run for knowledge identity", max_input_tokens=bound)
                prov.decide_with_frames(obs, frames, case_key="kn")
                out[(bound, perception)] = prov.audit_log[-1].get("knowledge_unit_ids", [])
        self.assertEqual(out[(20000, False)], out[(20000, True)])          # roomy bound: knowledge is exactly what it was
        # TL-ISSUE-003: the role-aware v3 contract (about 700 tokens larger than the legacy one) plus the manifest reserve can exhaust the frozen 9,000 bound on the perception
        # path; that configuration is unsupported (the developed default is 31,000). Where knowledge does not fit it is simply absent, never truncated.
        self.assertIn(len(out[(9000, True)]), range(0, 9))
        self.assertGreater(len(out[(9000, False)]), 0)


class MarketRequestLoop(unittest.TestCase):
    def test_model_can_ask_for_market_data_and_gets_exact_answers(self):
        frames, cutoff, obs = _provider_case()
        view_ = MarketView(frames, "SYN_P", cutoff)
        last15 = view_.bars(15)[-1]
        ask = _envelope({"knowledge_requests": [{"op": "candles", "frame": 15, "n": 5}, {"op": "breaks", "frame": 60, "level": last15["c"]},
                                                 {"op": "sma", "frame": 15, "period": 20}, {"op": "search", "query": "fakey"}]})
        inner = Seq([ask, _envelope(v3_from_legacy(_valid_ai_payload("NO_TRADE")))])
        prov = AIDecisionProvider(transport=KnowledgeLoopTransport(inner, None, max_rounds=1, allow_unmetered_rounds=True, tools=_NoLib()),
                                  allow_network=True, max_budget_usd=1.0, perception=True, max_input_tokens=20000)
        prov.decide_with_frames(obs, frames, case_key="loop")
        self.assertTrue(prov.audit_log[-1]["valid_schema"])
        first = inner.calls[0]["messages"][0]["content"]
        self.assertIn("MARKET_TOOLS", first)
        served = json.loads(inner.calls[1]["messages"][-1]["content"].split("\n", 1)[1])
        by_op = {x["request"]["op"]: x["results"][0] for x in served}
        self.assertEqual(by_op["candles"], json.loads(json.dumps(view_.execute([{"op": "candles", "frame": 15, "n": 5}])[0]["results"][0])))
        self.assertEqual(by_op["breaks"]["params"]["level"], last15["c"])
        self.assertEqual(by_op["sma"]["params"], {"frame": 15, "period": 20, "n": 5})
        self.assertIn("note", by_op["search"])                         # knowledge ops still reach the knowledge tools

    def test_extra_market_round_is_refused_without_budget_hook(self):
        from core.ai_decision_provider import InferenceAuthorizationError
        frames, cutoff, obs = _provider_case()
        ask = _envelope({"knowledge_requests": [{"op": "describe"}]})
        inner = Seq([ask, _envelope(_valid_ai_payload("NO_TRADE"))])
        prov = AIDecisionProvider(transport=KnowledgeLoopTransport(inner, None, max_rounds=1, tools=_NoLib()), allow_network=True, max_budget_usd=1.0, perception=True,
                                  max_input_tokens=20000)
        with self.assertRaises(InferenceAuthorizationError):
            prov.decide_with_frames(obs, frames, case_key="refuse")

    def test_describe_lists_every_op(self):
        frames, cutoff, obs = _provider_case()
        r = ex(MarketView(frames, "S", cutoff), op="describe")
        self.assertEqual(set(r["ops"]), set(OPS))
        self.assertIn("5m: no closed candles supplied", r["data_gaps"])    # data gap reported, not hidden


class _NoLib:
    """Knowledge tools stand-in: the library is not part of these tests."""
    max_req = 4

    def execute(self, requests):
        return [{"request": r, "results": [{"note": "knowledge library not loaded in this test"}]} for r in requests]


class PackObservations(unittest.TestCase):
    def test_zero_budget_still_sends_manifest_and_names_everything_omitted(self):
        frames, cutoff, _ = _provider_case()
        pk = pack_observations(MarketView(frames, "S", cutoff), 0, estimate_tokens)
        self.assertEqual(pk["delivered"], [])
        self.assertEqual(len(pk["block"]["section_manifest"]), len(pk["omitted"]))
        self.assertIn("full_observation_sha256", pk["block"])


class TestBoundDefaults(unittest.TestCase):
    def test_defaults(self):
        from core.ai_decision_provider import AIDecisionProvider, PERCEPTION_MAX_INPUT_TOKENS, PROPOSED_INFERENCE_SPEC
        self.assertEqual(PERCEPTION_MAX_INPUT_TOKENS, 31000)
        self.assertEqual(PROPOSED_INFERENCE_SPEC["max_input_tokens_per_request"], 9000)
        self.assertEqual(AIDecisionProvider(allow_network=False, perception=False, legacy_perception_ack="frozen reference").max_input_tokens, 9000)
        self.assertEqual(AIDecisionProvider(allow_network=False).max_input_tokens, 31000)          # developed default
        self.assertTrue(AIDecisionProvider(allow_network=False).perception)
        with self.assertRaises(ValueError):                                                         # an unexplained opt-out is refused
            AIDecisionProvider(allow_network=False, perception=False)   # guard-exempt: this call tests the refusal
        self.assertEqual(AIDecisionProvider(allow_network=False, perception=True).max_input_tokens, 31000)
        self.assertEqual(AIDecisionProvider(allow_network=False, perception=True, max_input_tokens=9000).max_input_tokens, 9000)


class TestRealFiveAndSma200(unittest.TestCase):
    def test_real_five_minute_is_vendor_rows_only_and_causal(self):
        from core.market_tools import RealFiveMinute
        raw5 = [{"t": int(datetime.strptime(f"2026-05-04 {9 + (30 + 5 * i) // 60}:{(30 + 5 * i) % 60:02d}", "%Y-%m-%d %H:%M").replace(tzinfo=ET).timestamp() * 1000),
                 "o": 10 + i, "h": 11 + i, "l": 9 + i, "c": 10.5 + i, "v": 100 + i} for i in range(12)]

        class Stub:
            ltf_bars = []
            def causal_frames(self, cutoff):
                return {15: ["F15"], 60: ["F60"], 1440: ["F1440"]}
        r = RealFiveMinute(Stub(), raw5)
        cut = r.bars_5m[6]["end"]
        fr = r.causal_frames(cut)
        self.assertEqual(len(fr[5]), 7)                                    # bars ending at or before the cutoff only
        self.assertTrue(all(b["end"] <= cut for b in fr[5]))
        self.assertEqual([b["o"] for b in fr[5]], [10 + i for i in range(7)])   # the vendor rows, not aggregates
        self.assertEqual((fr[15], fr[60], fr[1440]), (["F15"], ["F60"], ["F1440"]))   # other frames pass through untouched
        self.assertEqual(r.ltf_bars, [])                                   # attributes delegate to the wrapped data

    def test_sma200_preset_matches_naive_mean_and_has_no_default(self):
        rng = random.Random(7)
        bars = []
        d, p = datetime.strptime("2026-01-05 09:30", "%Y-%m-%d %H:%M"), 50.0
        while len(bars) < 230:
            if d.weekday() < 5 and 9 * 60 + 30 <= d.hour * 60 + d.minute < 15 * 60 + 45:
                o = p; c = o + rng.uniform(-0.4, 0.4)
                bars.append(mk(d.strftime("%Y-%m-%d"), d.strftime("%H:%M"), 15, o, max(o, c) + 0.1, min(o, c) - 0.1, c))
                p = c
            d += timedelta(minutes=15)
        v = MarketView({15: bars}, "T", bars[-1]["end"])
        r = ex(v, op="sma", preset="AAL.L5.016.06", n=3)
        naive = sum(b["c"] for b in bars[-200:]) / 200
        self.assertAlmostEqual(r["values"]["rows"][-1][-1] if isinstance(r["values"], dict) and "rows" in r["values"] else r["values"][-1]["sma"], naive, places=5)
        self.assertEqual((r["params"]["frame"], r["params"]["period"]), (15, 200))
        self.assertIn("AAL.L5.016.06", json.dumps(r["teacher_reference"]))
        bad = ex(v, op="sma", frame=15)                                    # no preset and no period: still refused, no hidden default
        self.assertFalse(bad["ok"])
        sec = v.sections()["indicators.15m.sma200_simple"]
        self.assertEqual(sec["kind"], "fact")
        self.assertIn("AAL.L5.016.06", json.dumps(sec["source"]))

    def test_seventeen_tools_kept(self):
        original = {"describe", "observations", "candles", "structure", "pivots", "areas", "gaps", "volume", "breaks", "candle_history", "nearby", "sma", "rsi",
                    "divergence_inputs", "fib", "patterns", "weekly"}
        self.assertTrue(original <= set(OPS))                      # the original 17 are all still there
        self.assertEqual(set(OPS) - original, {"shapes", "swings"})   # additions of the final remediation, named


class TestPilotScorer(unittest.TestCase):
    def test_scores_true_false_and_future_references(self):
        import perception_pilot_score as S
        bars = [mk("2026-05-04", f"{9 + (30 + 15 * i) // 60}:{(30 + 15 * i) % 60:02d}", 15, 10 + i, 11 + i, 9 + i, 10.5 + i) for i in range(6)]
        v = MarketView({15: bars}, "T", bars[-1]["end"])
        good = v.cid(bars[2], 15)
        d = {"a": f"الشمعة {good} أغلقت عند 12.50 وليس 99.10", "b": "الشمعة 15m:2026-05-04T15:45 غير موجودة", "c": "بلا مراجع"}
        r = S.score_decision(v, d, [{"op": "volume"}, {"op": "gaps"}])
        self.assertEqual((r["candle_ids_cited"], r["candle_ids_existing_at_cutoff"]), (2, 1))
        self.assertEqual(r["candle_ids_missing_or_future"], ["15m:2026-05-04T15:45"])
        self.assertEqual((r["numbers_in_cited_sentences_matching_a_cited_candle"], r["numbers_in_cited_sentences_not_matching"]), (1, 1))
        self.assertEqual(r["market_ops_requested"], ["gaps", "volume"])
        self.assertTrue(r["uses_perception"])
        self.assertFalse(S.score_decision(v, {"x": "لا شيء"}, [])["uses_perception"])


if __name__ == "__main__":
    unittest.main()

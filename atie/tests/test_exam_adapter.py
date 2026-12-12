"""TL-INT-48 adapter verification with DUMMY fixtures (synthetic bars, scripted model, no spend): isolation, evidence delivery, response locking, symbol attribution, recording, expenditure."""
import json
import os
import tempfile
import unittest
from pathlib import Path

from atie import exam_adapter as X
from atie.models import BudgetedModel, ScriptedModel
from atie.replay import ReplayData
from atie.tests import fixtures as F
from core.ai_decision_provider import BudgetReservationLedger


def rd(p):
    with open(p, encoding="utf-8") as fh:
        return [json.loads(l) for l in fh]


class FixtureService:
    """Stands in for the examiner: two items on two aliases, read-only bars as of each cutoff. `leak` makes the service wrongly return a bar after the cutoff."""

    def __init__(self, td, leak=False, extra_keys=None):
        for i, s in enumerate(("AAA", "BBB")):
            F.make_symbol(td, s, 40 + i, days=12)
        self.data = ReplayData(td, ["AAA", "BBB"])
        self.t = self.data.event_times
        self.cut = {"i1": self.t[len(self.t) // 2], "i2": self.t[len(self.t) // 2 + 5]}
        self.sym = {"i1": "AAA", "i2": "BBB"}
        self.alias = {"i1": "ZX1", "i2": "QK7"}
        self.leak, self.extra = leak, extra_keys or {}

    def order(self):
        return ["i2", "i1"]

    def item(self, item_id):
        return {"item_id": item_id, "alias": self.alias[item_id], "cutoff_ms": self.cut[item_id], "prompt": f"UNIQUE-PROMPT-{item_id}: analyse the setup", "stage2_prompt": f"UNIQUE-STAGE2-{item_id}: compare with policy", **self.extra}

    def bars(self, item_id, frame):
        fr = self.data.frames_at(self.sym[item_id], self.cut[item_id] + (3 * 900_000 if self.leak else 0))[frame]
        return [dict(b) for b in fr]


class Script:
    """Per item: one tool round (candles and a knowledge search), then a stage-1 answer citing what it saw, then a stage-2 answer."""

    def __init__(self):
        self.seen = []

    def __call__(self, messages, n):
        self.seen.append(json.loads(json.dumps(messages)))
        last = messages[-1]["content"]
        brief = json.loads(messages[1]["content"])
        alias = brief["symbol"]
        if last.startswith("{") and '"stage":2' in last.replace(" ", ""):
            return json.dumps({"answer": {"comparison": "agree", "stage1_sha256": json.loads(last)["stage1_locked_sha256"]}})
        if last.startswith("RESULTS:"):
            ids = __import__("re").findall(r"15m:\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", last)[:2]
            return json.dumps({"answer": {"analysis": f"analysis of {alias}", "evidence_refs": ids + ["cvr:L1"]}})
        return json.dumps({"requests": [{"tool": "market", "symbol": alias, "op": "candles", "frame": 15, "n": 3}, {"tool": "knowledge", "op": "search", "query": "buyer zone"}]})


def make(td, **kw):
    svc = FixtureService(td / "d", leak=kw.pop("leak", False), extra_keys=kw.pop("extra_keys", None))
    sc = Script()
    model = BudgetedModel(ScriptedModel(sc))
    ad = X.ExamAdapter(svc, F.FakeLibrary(), model, td / "out", **kw)
    return svc, sc, model, ad


class Adapter(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory(); self.td = Path(self._td.name)

    def tearDown(self):
        self._td.cleanup()

    def test_fresh_context_for_every_item(self):
        svc, sc, model, ad = make(self.td)
        ad.run_all()
        item2 = [m for m in sc.seen if "UNIQUE-PROMPT-i1" in json.dumps(m)]
        item1 = [m for m in sc.seen if "UNIQUE-PROMPT-i2" in json.dumps(m)]
        self.assertTrue(item1 and item2)
        for m in item2:                                                    # nothing from the item that ran first appears in any message of the second item
            blob = json.dumps(m)
            self.assertNotIn("UNIQUE-PROMPT-i2", blob); self.assertNotIn("UNIQUE-STAGE2-i2", blob); self.assertNotIn("QK7", blob)
            self.assertNotIn("memory", json.loads(m[1]["content"])); self.assertNotIn("portfolio", json.loads(m[1]["content"]))
        self.assertNotIn("journal", json.loads(item2[0][1]["content"])["tools"])

    def test_only_the_alias_is_visible_and_other_symbols_are_refused(self):
        svc, sc, model, ad = make(self.td)
        ad.run_item("i1")
        blob = json.dumps(sc.seen)
        self.assertIn("ZX1", blob); self.assertNotIn("AAA", blob)
        sc2 = lambda m, n: json.dumps({"requests": [{"tool": "market", "symbol": "BBB", "op": "candles", "frame": 15, "n": 2}]}) if not m[-1]["content"].startswith("RESULTS:") else json.dumps({"answer": {"analysis": "x"}})
        svc2 = FixtureService(self.td / "e")
        ad2 = X.ExamAdapter(svc2, F.FakeLibrary(), BudgetedModel(ScriptedModel(sc2)), self.td / "out2")
        ad2.run_item("i1")
        recs = rd(self.td / "out2" / "items" / "i1" / "record.jsonl")
        obs = [r for r in recs if r["kind"] == "tool_observation"]
        self.assertIn("unknown symbol", json.dumps(obs[0]["result"]))

    def test_evidence_is_read_only_as_of_the_cutoff_even_if_the_service_leaks(self):
        svc, sc, model, ad = make(self.td, leak=True)
        ad.run_item("i1")
        recs = rd(self.td / "out" / "items" / "i1" / "record.jsonl")
        start = [r for r in recs if r["kind"] == "item_start"][0]
        self.assertTrue(start["service_violations"])                       # the leak is detected and recorded
        data = X.ExamData(svc, "i1", "ZX1", svc.cut["i1"])
        for f, rows in data._frames.items():
            self.assertTrue(all(b["end"] <= svc.cut["i1"] for b in rows), f)
        self.assertTrue(all(b["end"] <= svc.cut["i1"] for b in data.frames_at("ZX1", svc.cut["i1"] + 10 ** 9)[15]))

    def test_stage1_is_locked_before_stage2_and_cannot_change(self):
        svc, sc, model, ad = make(self.td)
        ad.run_item("i1")
        d = self.td / "out" / "items" / "i1"
        recs = rd(d / "record.jsonl")
        kinds = [r["kind"] for r in recs]
        self.assertLess(kinds.index("stage1_locked"), kinds.index("stage2_answer"))
        stage2_msgs = [r for r in recs if r["kind"] == "model_call" and r["stage"] == 2][0]["messages"]
        self.assertTrue(any("UNIQUE-STAGE2-i1" in m["content"] for m in stage2_msgs))
        stage1_msgs = [r for r in recs if r["kind"] == "model_call" and r["stage"] == 1]
        self.assertTrue(all("UNIQUE-STAGE2-i1" not in json.dumps(r["messages"]) for r in stage1_msgs))      # the policy comparison text is never visible in stage 1
        mode = os.stat(d / "stage1_locked.json").st_mode & 0o222
        self.assertEqual(mode, 0)                                          # written read-only
        lock = [r for r in recs if r["kind"] == "stage1_locked"][0]["lock"]
        self.assertEqual(X.sha((d / "stage1_locked.json").read_text()), lock["sha256"])
        s2 = [r for r in recs if r["kind"] == "stage2_answer"][0]
        self.assertTrue(s2["echoed_stage1_sha256_matches_lock"] and s2["stage1_file_sha256_unchanged"])

    def test_lock_chain_links_items(self):
        svc, sc, model, ad = make(self.td)
        ad.run_all()
        L = rd(self.td / "out" / "locks.jsonl")
        self.assertEqual(len(L), 2); self.assertIsNone(L[0]["prev"]); self.assertEqual(L[1]["prev"], L[0]["chain_sha256"])

    def test_every_call_request_observation_and_evidence_reference_is_recorded(self):
        svc, sc, model, ad = make(self.td)
        ad.run_item("i1")
        recs = rd(self.td / "out" / "items" / "i1" / "record.jsonl")
        n_calls = len([r for r in recs if r["kind"] == "model_call"])
        self.assertEqual(n_calls, model.calls)
        self.assertEqual(len([r for r in recs if r["kind"] == "tool_observation"]), 2)
        lk = [r for r in recs if r["kind"] == "stage1_locked"][0]
        self.assertTrue(lk["evidence_refs_shown_to_you"])
        self.assertIn("cvr:L1", lk["evidence_refs_shown_to_you"])
        self.assertTrue(all(r.get("reply_text") is not None for r in recs if r["kind"] == "model_call"))

    def test_an_unshown_evidence_reference_is_flagged_not_repaired(self):
        svc = FixtureService(self.td / "d")
        sc = lambda m, n: json.dumps({"answer": {"analysis": "x", "evidence_refs": ["15m:2020-01-01T10:00"]}})
        ad = X.ExamAdapter(svc, F.FakeLibrary(), BudgetedModel(ScriptedModel(sc)), self.td / "o")
        ad.run_item("i1")
        recs = rd(self.td / "o" / "items" / "i1" / "record.jsonl")
        self.assertEqual([r for r in recs if r["kind"] == "stage1_locked"][0]["evidence_refs_NOT_shown"], ["15m:2020-01-01T10:00"])

    def test_items_carrying_reference_or_grading_material_are_refused(self):
        for key in ("expected_classification", "reference_answer", "grading_rubric", "answer_key", "other_items", "alias_map"):
            with self.subTest(key=key):
                svc, sc, model, ad = make(self.td / key, extra_keys={key: "x"}) if (self.td / key).mkdir() is None else (None,) * 4
                with self.assertRaises(ValueError):
                    ad.run_item("i1")
                self.assertEqual(model.calls, 0)                           # refused before any model call

    def test_the_knowledge_library_restriction_is_enforced_on_search_fetch_and_provenance(self):
        lib = X.ExcludingLibrary(F.FakeLibrary(), excluded_unit_ids=["cvr:L2"])
        self.assertEqual([i for i, _ in lib.search("q", k=5)], ["cvr:L1"])
        with self.assertRaises(KeyError):
            lib.fetch("cvr:L2")
        self.assertEqual([u["id"] for u in lib.provenance("cvr:L1")[0]], ["cvr:L1"])
        lib2 = X.ExcludingLibrary(F.FakeLibrary(), excluded_sources=["cvr"])
        self.assertEqual(lib2.search("q"), [])

    def test_only_the_allowed_tools_exist_and_state_tools_are_refused(self):
        sc = lambda m, n: json.dumps({"requests": [{"tool": "journal", "op": "recent"}, {"tool": "portfolio"}, {"tool": "events"}]}) if not m[-1]["content"].startswith("RESULTS:") else json.dumps({"answer": {"analysis": "x"}})
        svc = FixtureService(self.td / "d")
        ad = X.ExamAdapter(svc, F.FakeLibrary(), BudgetedModel(ScriptedModel(sc)), self.td / "o")
        ad.run_item("i1")
        recs = rd(self.td / "o" / "items" / "i1" / "record.jsonl")
        obs = [r for r in recs if r["kind"] == "tool_observation" and r["stage"] == 1]
        self.assertEqual(len(obs), 3)
        self.assertTrue(all("not available in the examination" in json.dumps(o["result"]) for o in obs))

    def test_expenditure_controls_per_item_cap_run_cap_and_ledger(self):
        # a model that never answers: the per-item call cap stops it
        svc = FixtureService(self.td / "d")
        loop = lambda m, n: json.dumps({"requests": [{"tool": "rules"}]})
        model = BudgetedModel(ScriptedModel(loop))
        ad = X.ExamAdapter(svc, F.FakeLibrary(), model, self.td / "o", max_calls_per_item=5)
        r = ad.run_item("i1")
        self.assertLessEqual(r["calls"], 5)
        self.assertFalse(r["stage1_locked"])
        # the real ledger: the persistent call ceiling halts the whole run, recorded
        led = BudgetReservationLedger(self.td / "ledger.json")
        pm = BudgetedModel(ScriptedModel(Script()), ledger=led, auth_id="TL-INT-48-TEST", cap_usd=3.0, max_calls=3, pricing={"input_cache_miss": 0.30, "output": 1.20})
        ad2 = X.ExamAdapter(FixtureService(self.td / "f"), F.FakeLibrary(), pm, self.td / "o2")
        ad2.run_all()
        self.assertIsNotNone(ad2.halt)
        self.assertLessEqual(pm.calls, 3)
        self.assertIn("run_summary.json", os.listdir(self.td / "o2"))


if __name__ == "__main__":
    unittest.main()


class Runner(unittest.TestCase):
    def test_live_is_refused_without_ref_service_and_with_unknown_or_oversized_limits(self):
        from atie import exam_run as R
        import types
        base = dict(auth_id="TL-INT-48-R2-LIVE-001", owner_authorization_ref=None, service=None, model_config=str(Path(__file__).resolve().parents[1] / "model_config_deepseek_flash.json"),
                    out="/nonexistent/x", cap_usd=6.0, max_calls=400, exclude_units=None, exclude_sources=None)
        e = R.guards(types.SimpleNamespace(**base))
        self.assertTrue(any("owner-authorization-ref" in x for x in e) and any("--service" in x for x in e))
        self.assertTrue(any("above the prepared" in x for x in R.guards(types.SimpleNamespace(**{**base, "cap_usd": 9.0}))))
        self.assertTrue(any("no prepared authorization" in x for x in R.guards(types.SimpleNamespace(**{**base, "auth_id": "X"}))))
        import io, contextlib
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(R.live(types.SimpleNamespace(**base)), 2)

    def test_dry_run_on_fixtures_produces_the_evidence_files(self):
        from atie import exam_run as R
        with tempfile.TemporaryDirectory() as td:
            s = R.dry(Path(td) / "out")
            self.assertEqual(len(s["items"]), 2)
            self.assertTrue((Path(td) / "out" / "locks.jsonl").exists())
            fz = json.loads((Path(td) / "out" / "exam_freeze.json").read_text())
            self.assertEqual(fz["allowed_tools"], ["market", "rules", "knowledge", "area_history"])
            self.assertTrue(fz["git_head"] and fz["system_exam_sha256"])
            self.assertTrue(all(i["stage1_locked"] and i["stage2_done"] for i in s["items"]))

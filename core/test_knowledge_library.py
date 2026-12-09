"""Offline tests for core/knowledge_library.py (synthetic sources only; no private data, $0.00)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
for p in (str(REPO_ROOT), str(REPO_ROOT / "runtime"), str(REPO_ROOT / "practice"), str(REPO_ROOT / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

from core import knowledge_library as K  # noqa: E402

TRANSCRIPT = (
    "i dont like the formal reading, i will share transcripts\n"
    "افتتاح الدرس الأول عن المضاربات اللحظية. المنطقة هي إذن بالبحث لا دخول مباشر. لكن لا ندخل قبل اكتمال النموذج.\n\n"
    "الدرس الثاني:\n"
    "شمعة الشوتنج ستار ذيل علوي طويل وجسم صغير. نغلق تحتها حتى يكتمل النموذج.\n\n"
    "مناقشات الدرس الثاني:\n"
    "سؤال عن لون الشمعة. اللون لا يهم في البن بار.\n"
)
MD = "# Title\n\nintro line.\n\n## 1. Candle definitions\n\nA buying candle closes at least 1% above. It must not gap.\n\n## 6. Codable spec\n\nengineering parameter k3 is a guess.\n\n## 8.2 Mod's rules\n\nMod says stop at the low.\n\n### 2.3 Drawing the zone (course B, msg 96)\n\nOther teacher draws wide.\n"


class TestKnowledgeLibrary(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        (self.d / "t.md").write_text(TRANSCRIPT, encoding="utf-8")
        (self.d / "r.md").write_text(MD, encoding="utf-8")
        (self.d / "reg.json").write_text(json.dumps({"rules": [{"id": "zone.buyer", "term": "مناطق صناع السوق لصالح الشراء", "kind": "zone", "condition": "تحقق الإيجابية", "qualification": "لا دخول مباشر", "status": "source_interpretation"}]}), encoding="utf-8")
        tu, traw = K.units_from_transcript(self.d / "t.md", "aal", limit=60)
        mu, mraw = K.units_from_markdown(self.d / "r.md", "cvr", K.classify_cvr)
        ru = K.units_from_registry(self.d / "reg.json")
        self.lib = K.Library(tu + mu + ru, {"aal": traw, "cvr": mraw}, {"zone.buyer": ["buyer zone", "منطقة"]})

    def test_exact_slices_and_full_coverage(self):
        self.assertEqual(self.lib.verify_integrity(), [])
        for src, text in (("aal", TRANSCRIPT), ("cvr", MD)):
            spans = sorted((u["start"], u["end"]) for u in self.lib.units.values() if u["source"] == src)
            for (a, b), (c, d) in zip(spans, spans[1:]):
                self.assertEqual(text[b:c].strip(), "", f"dropped text in {src}")

    def test_authority_separation(self):
        by = {u["id"]: u["authority"] for u in self.lib.units.values()}
        self.assertTrue(any(a == K.AA_ORIGINAL for a in by.values()))
        cvr = {u["heading"]: u["authority"] for u in self.lib.units.values() if u["source"] == "cvr"}
        self.assertEqual(cvr["1. Candle definitions"], K.AA_DERIVED)
        self.assertEqual(cvr["6. Codable spec"], K.ENGINEERING)
        self.assertEqual(cvr["8.2 Mod's rules"], K.MOD)
        self.assertEqual(cvr["2.3 Drawing the zone (course B, msg 96)"], K.OTHER_TEACHER)
        self.assertEqual(next(u for u in self.lib.units.values() if u["kind"] == "owner_note")["authority"], K.UNCLASSIFIED)
        self.assertEqual(next(u for u in self.lib.units.values() if u["id"] == "REG.zone.buyer")["authority"], K.AA_DERIVED)

    def test_default_search_excludes_non_aa_and_labels(self):
        ids = [u for u, _ in self.lib.search("Mod says stop at the low", k=5)]
        self.assertFalse(any(self.lib.units[i]["authority"] == K.MOD for i in ids))
        ids_all = [u for u, _ in self.lib.search("Mod says stop at the low", k=5, authorities=None)]
        self.assertTrue(any(self.lib.units[i]["authority"] == K.MOD for i in ids_all))

    def test_arabic_normalization_and_search(self):
        hits = self.lib.search("لون البن بار", k=3)
        self.assertTrue(hits and "البن بار" in self.lib.units[hits[0][0]]["text"])
        self.assertEqual(K.normalize("الْمَنْطِقَةُ"), K.normalize("المنطقه"))

    def test_fetch_neighbours_preserve_exception(self):
        unit = next(u for u in self.lib.units.values() if u["text"].lstrip().startswith("لكن"))
        ctx = self.lib.fetch(unit["id"], before=1)
        self.assertEqual(len(ctx), 2)
        self.assertIn("إذن بالبحث", ctx[0]["text"])

    def test_context_adds_previous_sentence_for_exception_opener(self):
        q = [("x", "لا ندخل قبل اكتمال النموذج", [])]
        ctx = K.knowledge_context(self.lib, {}, queries=q)
        texts = [u["text"] for u in ctx["units"]]
        self.assertTrue(any("لكن" in t for t in texts))
        self.assertTrue(any("إذن بالبحث" in t for t in texts))

    def test_budget_omits_whole_units_never_truncates(self):
        ctx = K.knowledge_context(self.lib, {}, budget_chars=20, queries=[("x", "الشوتنج ستار ذيل", [])])
        for u in ctx["units"]:
            self.assertEqual(self.lib.units[u["unit_id"]]["text"], u["text"])
        self.assertTrue(ctx["omitted_unit_ids"] or ctx["units"])

    def test_rule_id_boost_reaches_registry_unit(self):
        hits = self.lib.search("unrelated words", k=3, concept_ids=["zone.buyer"])
        self.assertEqual(hits[0][0], "REG.zone.buyer")

    def test_prompt_byte_identical_without_knowledge_and_includes_with(self):
        from core.ai_decision_provider import build_ai_prompt, build_blinded_ai_payload
        from core.test_v1_integration import _build_synthetic_fakey_market
        mkt, cutoff = _build_synthetic_fakey_market("SYN_K1")
        payload = build_blinded_ai_payload("SYN_K1", mkt.causal_frames(cutoff), cutoff, ltf_frame=15)
        base = build_ai_prompt(payload)
        self.assertEqual(base, build_ai_prompt(payload, knowledge=None))
        ctx = K.knowledge_context(self.lib, payload)
        with_k = build_ai_prompt(payload, knowledge=ctx)
        self.assertTrue(with_k.startswith(base))
        self.assertIn("RETRIEVED_KNOWLEDGE_JSON", with_k)
        for u in ctx["units"]:
            self.assertIn(json.dumps(u["text"], ensure_ascii=False)[1:-1], with_k)

    def test_provider_sends_knowledge_to_the_model_request(self):
        from core.ai_decision_provider import AIDecisionProvider, OfflineReplayTransport
        from core.deterministic_engine import evaluate_v1_setup
        from core.test_ai_decision_provider import _envelope, _valid_ai_payload
        from core.test_v1_integration import _build_synthetic_fakey_market
        mkt, cutoff = _build_synthetic_fakey_market("SYN_K2")
        frames = mkt.causal_frames(cutoff)
        obs = evaluate_v1_setup("SYN_K2", frames, cutoff, ltf_frame=15)
        key = f"SYN_K2:{cutoff}"
        tr = OfflineReplayTransport({key: _envelope(_valid_ai_payload("ENTER"))})
        prov = AIDecisionProvider(transport=tr, knowledge_library=self.lib)
        prov.decide_with_frames(obs, frames, case_key=key)
        sent = json.dumps(tr.calls[0], ensure_ascii=False)
        self.assertIn("RETRIEVED_KNOWLEDGE_JSON", sent)
        self.assertTrue(prov.audit_log[0]["knowledge_unit_ids"])
        tr2 = OfflineReplayTransport({key: _envelope(_valid_ai_payload("ENTER"))})
        AIDecisionProvider(transport=tr2).decide_with_frames(obs, frames, case_key=key)
        self.assertNotIn("RETRIEVED_KNOWLEDGE_JSON", json.dumps(tr2.calls[0], ensure_ascii=False))

    def test_tweets_fail_closed_and_exclude_exposed_ids(self):
        import hashlib
        tw = [{"id": 1111111111, "full_text": "a long enough original tweet text"}, {"id": 2222222222, "full_text": "another long enough tweet text"}, {"id": 3333333333, "full_text": "retweet long enough text here", "retweeted_status": {"x": 1}}]
        with self.assertRaises(ValueError):
            K.units_from_tweets(tw, "", frozenset())
        h = hashlib.sha256(b"salt:2222222222").hexdigest()
        units, dropped = K.units_from_tweets(tw, "salt", frozenset([h]))
        self.assertEqual([u["id"] for u in units], ["TW.1111111111"])
        self.assertEqual(dropped, {"exam_exposed": 1, "retweet": 1})

    def test_external_compiled_is_separate_and_not_default(self):
        d = self.d / "x.md"
        d.write_text("# Extra\n\nthe extra lesson says buy low sell high in every case.\n", encoding="utf-8")
        u, raws = K.units_from_text_files([d], "extra_compiled", K.EXTERNAL, "external_compilation")
        lib = K.Library(u, raws, {})
        self.assertEqual(lib.search("buy low sell high"), [])
        self.assertTrue(lib.search("buy low sell high", authorities=None))
        self.assertEqual(lib.verify_integrity(), [])

    def test_ocr_text_is_labelled_and_not_in_default_search(self):
        d = self.d / "7.txt"
        d.write_text("ocr read chart note about resistance breakout level\n", encoding="utf-8")
        u, raws = K.units_from_text_files([d], "ocr_aa", K.AA_OCR, "ocr_of_aa_image")
        lib = K.Library(u, raws, {})
        self.assertEqual(lib.search("chart note resistance breakout"), [])
        hit = lib.search("chart note resistance breakout", authorities=None)
        self.assertEqual(lib.units[hit[0][0]]["authority"], "AA_OCR")

    def test_provenance_links_derived_claim_to_original_messages(self):
        derived = {"id": "D.1", "source": "cvr", "authority": K.AA_DERIVED, "kind": "compilation", "heading": "h",
                   "text": "Support visited many times is fragile. `g#100, 102-103, 999`", "prev": None, "next": None, "start": 0, "end": 5, "rule_ids": []}
        orig = [{"id": f"MSG.{i}", "msg_id": i, "source": "telegram_aa", "authority": K.AA_ORIGINAL, "kind": "verbatim_group_message", "heading": "",
                 "text": f"original {i}", "prev": None, "next": None, "start": 0, "end": 5, "rule_ids": []} for i in (100, 102, 103)]
        lib = K.Library([derived] + orig, {}, {})
        got, missing = lib.provenance("D.1")
        self.assertEqual([u["msg_id"] for u in got], [100, 102, 103])
        self.assertEqual(missing, [999])

    def test_loop_transport_serves_requests_then_final_and_refuses_unmetered_rounds(self):
        from core.ai_decision_provider import InferenceAuthorizationError
        from core.knowledge_loop import KnowledgeLoopTransport
        from core.test_ai_decision_provider import _envelope, _valid_ai_payload

        class Seq:
            def __init__(self, outs):
                self.outs, self.calls = list(outs), []

            def complete(self, req):
                self.calls.append(json.loads(json.dumps(req)))
                return self.outs.pop(0)

        ask = _envelope({"knowledge_requests": [{"op": "search", "query": "الشوتنج ستار ذيل"}, {"op": "fetch", "unit_id": "REG.zone.buyer", "before": 0, "after": 0}]})
        final = _envelope(_valid_ai_payload("NO_TRADE"))
        inner = Seq([ask, final])
        tr = KnowledgeLoopTransport(inner, self.lib, max_rounds=2, allow_unmetered_rounds=True)
        out = tr.complete({"case_key": "k", "messages": [{"role": "user", "content": "BASE"}]})
        self.assertEqual(out, final)
        self.assertEqual(len(inner.calls), 2)
        second = inner.calls[1]["messages"]
        self.assertEqual(len(second), 3)
        self.assertIn("KNOWLEDGE_RESULTS_JSON", second[2]["content"])
        self.assertIn("الشوتنج ستار ذيل علوي طويل", second[2]["content"].encode().decode("utf-8") if False else json.loads(second[2]["content"].split("\n", 1)[1])[0]["results"][0]["text"])
        self.assertTrue(tr.rounds_log[0]["rounds"][0]["result_unit_ids"])
        with self.assertRaises(InferenceAuthorizationError):
            KnowledgeLoopTransport(Seq([ask, final]), self.lib).complete({"case_key": "k", "messages": [{"role": "user", "content": "BASE"}]})
        # hook is called with the round number and an estimate before every extra call
        seen = []
        KnowledgeLoopTransport(Seq([ask, final]), self.lib, before_round=lambda r, e: seen.append(r)).complete({"case_key": "k", "messages": [{"role": "user", "content": "BASE"}]})
        self.assertEqual(seen, [1])

    def test_loop_forces_final_when_model_keeps_asking(self):
        from core.knowledge_loop import KnowledgeLoopTransport
        from core.test_ai_decision_provider import _envelope, _valid_ai_payload

        class Seq:
            def __init__(self, outs):
                self.outs, self.n = list(outs), 0

            def complete(self, req):
                self.n += 1
                return self.outs.pop(0)

        ask = _envelope({"knowledge_requests": [{"op": "search", "query": "x"}]})
        final = _envelope(_valid_ai_payload("NO_TRADE"))
        inner = Seq([ask, ask, final])
        out = KnowledgeLoopTransport(inner, self.lib, max_rounds=1, allow_unmetered_rounds=True).complete({"case_key": "k", "messages": [{"role": "user", "content": "B"}]})
        self.assertEqual(out, final)
        self.assertEqual(inner.n, 3)


if __name__ == "__main__":
    unittest.main()

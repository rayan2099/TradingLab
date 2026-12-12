"""TL-KA-001: the teacher's own words must reach the agent. Synthetic library for the mechanism; the real library (if present) for the three
ATIE-001-LIVE-001 knowledge queries, which returned no AA_ORIGINAL unit at all."""
import json
import unittest
from pathlib import Path

from core import knowledge_library as K
from core.knowledge_loop import KnowledgeTools

REAL = Path.home() / "TradingLab_Data" / "knowledge_library"


def mini():
    u = []
    for i, t in enumerate(["مناطق صناع السوق لصالح البيع هي تحقق السلبية", "الفيكي باترن شمعة أم ثم شمعة داخلية ثم إغلاق فوق القمة", "كلام عام عن الصبر"]):
        u.append(K._unit(f"O{i}", "aa_lessons_1_5_raw", K.AA_ORIGINAL, "verbatim_spoken", "lesson", t, 0, len(t), group=f"g{i}"))
    for i in range(6):
        t = f"seller zone origin candle drop from high compilation note {i}"
        u.append(K._unit(f"D{i}", "cvr", K.AA_DERIVED, "compilation", "cvr", t, 0, len(t), group=f"c{i}"))
    exp = {"zone.seller": ["مناطق صناع السوق لصالح البيع", "zone", "seller"], "pattern.fakey": ["الفيكي باترن", "fakey"]}
    return K.Library(u, {}, exp)


class Mechanism(unittest.TestCase):
    def test_default_behavior_unchanged(self):
        r = KnowledgeTools(mini(), k=3).execute([{"op": "search", "query": "seller zone origin candle drop from high"}])[0]["results"]
        self.assertTrue(all(x["unit_id"].startswith("D") for x in r))
        self.assertNotIn("answer_role", r[0])

    def test_original_first_reaches_his_words_from_an_english_query(self):
        kt = KnowledgeTools(mini(), k=3, original_first=True)
        r = kt.execute([{"op": "search", "query": "seller zone origin candle drop from high"}])[0]["results"]
        self.assertEqual(r[0]["answer_role"], "teacher_verbatim")
        self.assertEqual(r[0]["unit_id"], "O0")                                   # found through the automatic expansion of "seller"
        self.assertTrue(any(x.get("answer_role") == "project_compilation_not_his_words" for x in r))

    def test_rule_ids_and_unknown_ids(self):
        kt = KnowledgeTools(mini(), k=3, original_first=True)
        r = kt.execute([{"op": "search", "query": "mother candle", "rule_ids": ["pattern.fakey", "no.such"]}])[0]["results"]
        self.assertEqual(r[0]["unit_id"], "O1")
        note = [x for x in r if "search_note" in x][0]["search_note"]
        self.assertEqual((note["expanded_with_rule_ids"], note["unknown_rule_ids"]), (["pattern.fakey"], ["no.such"]))

    def test_a_named_rule_keeps_its_own_slot_when_the_query_is_dominated_by_another_concept(self):
        kt = KnowledgeTools(mini(), k=3, original_first=True, k_original=1, k_named=1)
        r = kt.execute([{"op": "search", "query": "seller zone origin candle drop from high", "rule_ids": ["pattern.fakey"]}])[0]["results"]
        named = [x for x in r if x.get("for_rule_id") == "pattern.fakey"]
        self.assertEqual([x["unit_id"] for x in named], ["O1"])
        floor = [x for x in r if "search_note" in x][0]["search_note"]["lexical_floor_per_named_rule"]["pattern.fakey"]
        self.assertEqual(floor["units_containing_one_of_the_rule_arabic_terms"], ["O1"])
        self.assertIn("does not show it supports", floor["meaning"])

    def test_generic_words_do_not_trigger_expansion(self):
        kt = KnowledgeTools(mini(), original_first=True)
        self.assertEqual(kt.auto_concepts("zone high"), [])
        self.assertEqual(kt.auto_concepts("the fakey on the 15m"), ["pattern.fakey"])

    def test_texts_stay_exact(self):
        lib = mini()
        for x in KnowledgeTools(lib, k=3, original_first=True).execute([{"op": "search", "query": "seller zone"}])[0]["results"]:
            if "unit_id" in x:
                self.assertEqual(x["text"], lib.units[x["unit_id"]]["text"])


@unittest.skipUnless((REAL / "units.jsonl").exists(), "real library not present")
class RealLibrary(unittest.TestCase):
    QUERIES = ["seller zone origin candle drop from high, structure daily downtrend", "fakey mother high broken high buyer zone retest",
               "fakey mother candle close above high stop at low two R target seller"]

    def test_the_three_live_queries_now_return_his_verbatim_words(self):
        lib = K.load_library(REAL)
        before = KnowledgeTools(lib, k=5)
        after = KnowledgeTools(lib, k=5, original_first=True)
        for q in self.QUERIES:
            b = [x["authority"] for x in before.execute([{"op": "search", "query": q}])[0]["results"]]
            self.assertNotIn(K.AA_ORIGINAL, b)                                   # the ATIE-001 finding, reproduced
            a = [x for x in after.execute([{"op": "search", "query": q}])[0]["results"] if "unit_id" in x]
            orig = [x for x in a if x["authority"] == K.AA_ORIGINAL]
            self.assertGreaterEqual(len(orig), 1, q)
            for x in a:
                self.assertEqual(x["text"], lib.units[x["unit_id"]]["text"])


if __name__ == "__main__":
    unittest.main()


class Scorer(unittest.TestCase):
    def test_recall_scorer_is_deterministic_and_checks_all_gold_units(self):
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
        import ka_build_tests as T
        lib = mini()
        items = [{"item_id": "a", "question_ar": "الفيكي باترن", "gold_unit_ids": ["O1"], "rule_ids": ["pattern.fakey"]},
                 {"item_id": "b", "question_ar": "الفيكي باترن", "gold_unit_ids": ["O1", "O2"]}]
        r = T.score_recall_items(lib, items)
        self.assertEqual([x["passed"] for x in r], [True, False])
        self.assertEqual(r[1]["missing"], ["O2"])

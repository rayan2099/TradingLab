"""TL-KA-001 step 7: tests of recall, understanding and application, prepared WITHOUT any model call.
(1) RETRIEVAL_RECALL, measured now (free): does a search reach Abu Abdullah's own verbatim words for each registry rule?
(2) the item schema and a deterministic retrieval scorer for independently authored recall items (none exist yet).
(3) UNDERSTANDING and APPLICATION: no independent gold exists yet (the adjudication document is PENDING_OWNER_OR_TEACHER_ADJUDICATION); recorded as BLOCKED, never invented."""
from __future__ import annotations

import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "runtime"))
from core import knowledge_library as K  # noqa: E402
from core.ai_decision_provider import RULE_ROLE_REGISTRY  # noqa: E402
from core.knowledge_loop import KnowledgeTools  # noqa: E402

LIB = Path.home() / "TradingLab_Data" / "knowledge_library"
OUT = ROOT / "registries" / "knowledge_assurance"


def retrieval_recall(lib):
    old, new = KnowledgeTools(lib, k=5), KnowledgeTools(lib, k=5, original_first=True)
    rows = []
    for rid, v in sorted(RULE_ROLE_REGISTRY.items()):
        words = " ".join(re.split(r"[._]", rid))
        forms = {"english_question": v.get("question", ""), "english_id_words": words, "arabic_term": (lib.expansions.get(rid) or [""])[0]}
        for fname, q in forms.items():
            if not q:
                continue
            def n_orig(tools, extra):
                r = tools.execute([{"op": "search", "query": q, **extra}])[0]["results"]
                return sum(1 for x in r if x.get("authority") == K.AA_ORIGINAL)
            rows.append({"rule_id": rid, "scope": v.get("scope"), "query_form": fname, "original_units_old_search": n_orig(old, {}), "original_units_new_search": n_orig(new, {}),
                         "original_units_new_search_with_rule_id": n_orig(new, {"rule_ids": [rid]})})
    def rate(key, scope=None):
        sel = [r for r in rows if scope is None or r["scope"] == scope]
        return round(sum(1 for r in sel if r[key] >= 1) / max(1, len(sel)), 4), len(sel)
    summ = {k: {"all": rate(k), "V1_ENTRY": rate(k, "V1_ENTRY")} for k in ("original_units_old_search", "original_units_new_search", "original_units_new_search_with_rule_id")}
    return rows, summ


ITEM_SCHEMA = {"item_id": "str", "kind": "recall|understanding|application", "question_ar": "str, written by an independent author", "author": "must not be the agent under test",
               "gold_unit_ids": "ids of the verbatim units that answer it (recall items), checked by retrieval", "gold_answer_ar": "the teacher's answer, with source unit id (understanding items)",
               "rubric": "what a correct answer must contain and must not contain (understanding, application)", "status": "AUTHORED|REVIEWED"}


def score_recall_items(lib, items, tools=None):
    """Deterministic: an item passes when ALL its gold units appear in the units the tool actually serves for the question (search by the question, with its rule ids if given).
    No model involved. Understanding and application items need a grader other than the agent and are not scored here."""
    tools = tools or KnowledgeTools(lib, k=5, original_first=True)
    out = []
    for it in items:
        served = {x["unit_id"] for x in tools.execute([{"op": "search", "query": it["question_ar"], **({"rule_ids": it["rule_ids"]} if it.get("rule_ids") else {})}])[0]["results"] if "unit_id" in x}
        out.append({"item_id": it["item_id"], "passed": set(it["gold_unit_ids"]) <= served, "missing": sorted(set(it["gold_unit_ids"]) - served)})
    return out


def main():
    lib = K.load_library(LIB)
    rows, summ = retrieval_recall(lib)
    pack = {"schema": "tl-ka-001.tests_prepared.v1", "no_model_call_made": True,
            "retrieval_recall_measured_now": {"definition": "share of (rule, query form) searches that return at least one AA_ORIGINAL unit in the answer", "summary": summ, "rows": rows},
            "item_schema": ITEM_SCHEMA, "items_authored": 0,
            "authoring_status": "NO independent items exist. Auto-generated cloze items were tried and dropped: spoken text gives 1 usable item in the lessons, and a cloze tests memory of wording, not understanding.",
            "understanding": {"status": "BLOCKED: no independent gold. The owner adjudication file is PENDING_OWNER_OR_TEACHER_ADJUDICATION. Needs an independent author who is not this agent, or owner-approved questions with the teacher's answers."},
            "application": {"status": "BLOCKED for new items; ATIE-002A on unseen data is the application test. Protected benchmark cases (B001-B003, eval_set_v1) are never used here."}}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "TESTS_PREPARED.json").write_text(json.dumps(pack, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"retrieval_recall": summ}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

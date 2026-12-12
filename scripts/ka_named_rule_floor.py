"""TL-KA-001 / ATIE-002A: for every rule in the registry, does a search that NAMES the rule return at least one of Abu Abdullah's verbatim units that literally contains one of the
library's own Arabic terms for that rule? A LEXICAL FLOOR only: it does not show that the passage supports the rule. Output holds ids and counts, no text."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "runtime"))
from core import knowledge_library as K
from core.ai_decision_provider import RULE_ROLE_REGISTRY
from core.knowledge_loop import KnowledgeTools
lib = K.load_library(Path.home() / "TradingLab_Data" / "knowledge_library")
kt = KnowledgeTools(lib, k=5, original_first=True)
rows = {}
for rid, v in sorted(RULE_ROLE_REGISTRY.items()):
    if rid not in lib.expansions:
        rows[rid] = {"in_expansions": False}; continue
    forms = {"registry_question": v.get("question", rid), "first_arabic_term": next((t for t in lib.expansions[rid] if any("؀" <= c <= "ۿ" for c in t)), rid)}
    out = {"scope": v.get("scope"), "in_expansions": True}
    for fname, q in forms.items():
        r = kt.execute([{"op": "search", "query": q, "rule_ids": [rid]}])[0]["results"]
        f = [x for x in r if "search_note" in x][0]["search_note"]["lexical_floor_per_named_rule"][rid]
        out[fname] = {"verbatim_units": f["verbatim_units_for_rule"], "with_rule_arabic_term": f["units_containing_one_of_the_rule_arabic_terms"]}
    rows[rid] = out
def share(form, scope=None):
    sel = [r for r in rows.values() if r.get("in_expansions") and (scope is None or r["scope"] == scope)]
    return {"rules": len(sel), "with_a_lexical_floor_unit": sum(1 for r in sel if r[form]["with_rule_arabic_term"])}
summary = {f: {"all": share(f), "V1_ENTRY": share(f, "V1_ENTRY")} for f in ("registry_question", "first_arabic_term")}
(ROOT / "registries" / "knowledge_assurance" / "NAMED_RULE_LEXICAL_FLOOR.json").write_text(json.dumps({"schema": "tl-ka-001.named_rule_floor.v1", "meaning": "lexical floor only; not semantic support", "summary": summary, "rules": rows}, ensure_ascii=False, indent=1))
print(json.dumps(summary, indent=1))

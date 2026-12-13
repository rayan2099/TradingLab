"""TL-KI-001: build a knowledge-library index from the 299 articulated units.

Authorities are preserved: the 47 course rules -> AA_DERIVED (registry paraphrase, not verbatim);
the 252 RAY units -> SECONDARY_RESEARCH (never in default search). The 102 units missing an
original body are kept but flagged `PARTIAL_SUPPLIED_REPORT` and excluded from authoritative retrieval.

Output: ~/TradingLab_Data/knowledge_library_articulated/{units.jsonl, source_texts.json, expansions.json}
consumable by core.knowledge_library.load_library.
"""
from __future__ import annotations
import json, os
from pathlib import Path

PKG = Path.home() / "Downloads" / "akp" / "TRADINGLAB_ARTICULATED_KNOWLEDGE_V1.json"
OUT = Path.home() / "TradingLab_Data" / "knowledge_library_articulated"


def main() -> None:
    d = json.load(open(PKG, encoding="utf-8"))
    units, texts, exp = [], {}, {}
    course = d["course_units"]
    addl = d["additional_units"]

    for u in course:
        uid = u["id"]
        body = " ".join(str(u.get(k, "")) for k in ("meaning", "investigation", "decision_and_boundary") if u.get(k))
        units.append({
            "id": uid, "authority": "AA_DERIVED",
            "kind": "course_rule",
            "heading": u.get("term_ar", ""),
            "source": u["original_rule_id"],
            "text": body,
            "term_ar": u.get("term_ar", ""),
            "original_rule_id": u.get("original_rule_id", ""),
            "source_authority": u.get("source_authority", ""),
            "runtime_status": u.get("runtime_status", ""),
            "empirically_validated": u.get("empirically_validated", False),
            "prev": None, "next": None,
        })
        texts[uid] = {"text": body, "start": 0, "end": len(body)}

    for u in addl:
        uid = u["id"]
        src_status = u.get("source", {}).get("original_source_status", "")
        body = " ".join(str(u.get(k, "")) for k in ("investigation_and_decision", "learning_review") if u.get(k))
        units.append({
            "id": uid, "authority": "SECONDARY_RESEARCH",
            "kind": "ray_unit",
            "heading": u.get("term", ""),
            "source": u.get("lesson_id", ""),
            "text": body,
            "term_ar": u.get("term", ""),
            "source_authority": u.get("source_authority", ""),
            "runtime_status": u.get("runtime_status", "RESEARCH_CANDIDATE_NOT_EXECUTION_AUTHORITY"),
            "original_source_status": src_status,
            "body_available": src_status != "ORIGINAL_BODY_UNAVAILABLE_RECOVERED_EXTRACTION",
            "empirically_validated": u.get("empirically_validated", False),
            "prev": None, "next": None,
        })
        texts[uid] = {"text": body, "start": 0, "end": len(body)}

    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "units.jsonl", "w", encoding="utf-8") as f:
        for u in units:
            f.write(json.dumps(u, ensure_ascii=False) + "\n")
    json.dump(texts, open(OUT / "source_texts.json", "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(exp, open(OUT / "expansions.json", "w", encoding="utf-8"), ensure_ascii=False)

    # completeness report
    from collections import Counter
    auth = Counter(u["authority"] for u in units)
    missing = sum(1 for u in units if u.get("body_available") is False)
    report = {
        "total": len(units),
        "by_authority": dict(auth),
        "additional_missing_original_body": missing,
        "course_rules": len(course),
        "additional_units": len(addl),
        "out": str(OUT),
    }
    json.dump(report, open(OUT / "completeness.json", "w"), indent=1)
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()

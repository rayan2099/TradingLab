"""TL-KI-002: production-path lifecycle demonstration (offline, scripted, $0).

Connects the 299 articulated units to the production retrieval interface (load_knowledge merge),
runs a decision through the real knowledge tools, records + reviews the experience, emits a reusable
training record, and proves persistence + subsequent retrieval. No model, no inference, no orders.
"""
from __future__ import annotations
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.knowledge_library import load_library, Library
from core.experience_store import ExperienceStore

PROD = Path.home() / "TradingLab_Data" / "knowledge_library"
ART = Path.home() / "TradingLab_Data" / "knowledge_library_articulated"
EXP = Path.home() / "TradingLab_Data" / "experience" / "unit_linked.jsonl"


def merged_library() -> Library:
    prod = load_library(str(PROD))
    art = load_library(str(ART))
    # production path: the articulated units join the SAME unit store as the production library
    merged = dict(prod.units)
    merged.update(art.units)
    texts = dict(prod.source_texts); texts.update(art.source_texts)
    exp = dict(prod.expansions); exp.update(art.expansions)
    return Library(list(merged.values()), texts, exp)


def main() -> None:
    lib = merged_library()
    store = ExperienceStore(str(EXP))

    print("=== production retrieval interface sees the articulated units ===")
    print("total units (production + articulated):", len(lib.units))
    from collections import Counter
    print("by authority:", dict(Counter(u["authority"] for u in lib.units.values())))

    # production-path retrieval: search the fakey unit via the SAME KnowledgeTools the agent uses
    from core.knowledge_loop import KnowledgeTools
    tools = KnowledgeTools(lib)
    res = tools.execute([{"op": "search", "query": "فيكي باترن كسر قاع الأم"}])
    unit = res[0]["results"][0]
    print("\n=== actual model-facing payload (via KnowledgeTools.search) ===")
    print(json.dumps({k: unit[k] for k in ("unit_id", "authority", "kind", "heading", "original_rule_id") if k in unit}, ensure_ascii=False))

    # full lifecycle: decision -> experience -> review -> training record -> retrieval
    exp = store.record(
        decision="NO_TRADE",
        cited_units=[unit["unit_id"]],
        observed={"fakey_complete": True, "zone": "broken-high not retested", "stop_pct": 2.4},
        interpretation="fakey complete but the broken-high buyer zone has no confirmed retest",
        known_at_decision={"retest": None},
        discovered_after={"retest_confirmed_next_session": True},
    )
    store.review(exp["id"],
        outcome={"retest_confirmed_next_session": True, "pattern_would_have_worked": True},
        mistake="rejected on missing retest without requesting the departure/retest evidence",
        improvement="request the zone departure/retest evidence before rejecting on zone.retest",
    )
    reviewed = store.all()[-1]

    print("\n=== training record (for future SFT/preference/RL) ===")
    print(json.dumps(store.training_record(reviewed), ensure_ascii=False, indent=1))

    print("\n=== subsequent investigation retrieves the reviewed experience ===")
    for h in store.retrieve_reviewed("retest"):
        print("retrieved:", h["id"], "->", h["proposed_improvement"])

    print("\n=== persistence ===")
    store2 = ExperienceStore(str(EXP))
    print("records on disk (reloaded fresh store):", len(store2.all()))


if __name__ == "__main__":
    main()

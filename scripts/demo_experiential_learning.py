"""TL-KI-001 offline demonstration: ingest, retrieve, record experience, retrieve reviewed experience.

Proves the plumbing only (scripted, $0, no model): (1) 299 units ingested with authority separation,
(2) a decision before experience exists, (3) recording + review of that experience, (4) retrieval of
the reviewed experience during a later investigation, (5) a concrete improvement in the evidence requested.
"""
from __future__ import annotations
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.knowledge_library import load_library
from core.experience_store import ExperienceStore

IDX = Path.home() / "TradingLab_Data" / "knowledge_library_articulated"
EXP = Path.home() / "TradingLab_Data" / "experience" / "unit_linked.jsonl"


def main() -> None:
    # 1. ingest
    import importlib.util
    spec = importlib.util.spec_from_file_location("build_articulated_index", str(Path(__file__).resolve().parent / "build_articulated_index.py"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); m.main()

    lib = load_library(str(IDX))
    store = ExperienceStore(str(EXP))
    print("\n=== 1. ingested units + authority separation ===")
    print("total units:", len(lib.units))
    from collections import Counter
    print("by authority:", dict(Counter(u["authority"] for u in lib.units.values())))

    # 2. model-facing payload: retrieve the Fakey unit (AA-R28)
    print("\n=== 2. model-facing payload (retrieve AA-R28 by term) ===")
    hits = lib.search("فيكي", k=3, authorities=("AA_DERIVED",))
    top = lib.units[hits[0][0]]
    print(json.dumps({k: top[k] for k in ("id", "authority", "heading", "original_rule_id", "runtime_status") if k in top}, ensure_ascii=False))
    print("text:", top["text"][:180], "...")

    # 3. BEFORE experience: decision abstains because zone departure unconfirmed
    before = store.record(
        decision="ABSTAIN",
        cited_units=["AA-R28", "AA-R09"],
        observed={"fakey_complete": True, "zone": "candidate prior low", "stop_pct": 2.1},
        interpretation="zone qualification ambiguous — no confirmed departure on the higher frame",
        known_at_decision={"higher_frame_close": None},
        discovered_after={"higher_frame_close_above_origin": True},
    )
    print("\n=== 3. BEFORE experience (UNREVIEWED) ===")
    print(json.dumps(before, ensure_ascii=False))

    # 4. review the experience (outcome + mistake + improvement)
    reviewed = store.review(before["id"],
        outcome={"resolved": "higher-frame close above origin confirmed a valid zone; the Fakey worked"},
        mistake="withheld without requesting the higher-frame candle",
        improvement="when a prior-low zone is ambiguous, request the higher-frame candle to confirm departure before withholding",
    )
    print("\n=== 4. reviewed experience (REVIEWED_CASE_MEMORY) ===")
    print(json.dumps(reviewed, ensure_ascii=False))

    # 5. AFTER: a subsequent investigation retrieves the reviewed experience
    print("\n=== 5. AFTER: subsequent investigation retrieves the reviewed experience ===")
    hits = store.retrieve_reviewed("prior low")
    for h in hits:
        print("retrieved:", h["id"], "->", h["proposed_improvement"])
    print("improved evidence request:", "request higher-frame candle to confirm departure (vs the BEFORE behaviour: withhold without requesting)")

    # 6. guard: agent cannot promote beyond REVIEWED_CASE_MEMORY
    print("\n=== 6. promotion guard ===")
    try:
        store.promote(before["id"], "OWNER_APPROVED_POLICY_OR_CAPABILITY_CHANGE")
        print("ERROR: promotion allowed")
    except PermissionError as e:
        print("guard works:", e)


if __name__ == "__main__":
    main()

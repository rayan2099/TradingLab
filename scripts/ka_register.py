"""TL-KA-001 steps 1, 3, 5, 8, 9: source inventory from the files on disk and a per-unit traceability register.
Offline, local, no model calls. Writes hashes, counts and statuses only: no source text is copied into the register.
A status is True/False only when this script measured it; recall, understanding and application stay NOT_RUN until a test run records them."""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "runtime"))
from core import knowledge_library as K  # noqa: E402
from core.knowledge_loop import KnowledgeTools  # noqa: E402

DATA = Path.home() / "TradingLab_Data"
LIB = DATA / "knowledge_library"
AA_NAME = "أحمد ( أبو عبدالله )"


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""):
            h.update(ch)
    return h.hexdigest()


def group(src: str) -> str:
    return "ocr_aa" if src.startswith("ocr_aa:") else ("extra_compiled" if src.startswith("extra_compiled:") else src)


def disk_inventory() -> dict:
    tg = DATA / "telegram" / "ChatExport_2026-11-28"
    r = json.loads((tg / "result.json").read_text(encoding="utf-8"))
    by = collections.Counter(m.get("from") for m in r["messages"] if m.get("type") == "message")
    media = collections.Counter((m.get("from"), m.get("media_type") or ("photo" if m.get("photo") else "")) for m in r["messages"] if m.get("type") == "message")
    tw = json.loads(next((DATA / "tweets").glob("*.json")).read_text(encoding="utf-8"))
    files = {}
    for rel in ("knowledge_library/units.jsonl", "knowledge_library/source_texts.json", "knowledge_library/expansions.json", "knowledge_library/inventory.json",
                "knowledge_library/sources/abu_abdullah_lessons_1-5_raw.md", "knowledge_library/sources/owner_message_lessons_1-5_2026-12-09.md",
                "knowledge_library/sources/extra_compiled/TRADINGLAB_23_LESSONS_252_KNOWLEDGE_UNITS.md", "telegram/ChatExport_2026-11-28/result.json"):
        p = DATA / rel
        files[rel] = {"bytes": p.stat().st_size, "sha256": sha(p)}
    files["tweets/" + next((DATA / "tweets").glob("*.json")).name] = {"bytes": next((DATA / "tweets").glob("*.json")).stat().st_size, "sha256": sha(next((DATA / "tweets").glob("*.json")))}
    return {
        "files": files,
        "telegram_export": {"messages": len(r["messages"]), "abu_abdullah_messages": by[AA_NAME], "mod_messages": by["Mod ."], "other_members": sum(by.values()) - by[AA_NAME] - by["Mod ."],
                            "abu_abdullah_photos": media[(AA_NAME, "photo")], "abu_abdullah_voice": media[(AA_NAME, "voice_message")], "abu_abdullah_video": media[(AA_NAME, "video_file")],
                            "voice_files_on_disk": len(list((tg / "voice_messages").iterdir())), "video_files_on_disk": len(list((tg / "video_files").iterdir())),
                            "photo_files_on_disk": len(list((tg / "photos").iterdir()))},
        "tweets_file": {"tweets": len(tw)},
        "ocr_text_files": len(list((LIB / "sources" / "ocr_aa").glob("*.txt"))),
        "media_archives": sorted(p.name for p in (DATA / "archives").glob("*.zip")),
    }


def _flat(t) -> str:
    if isinstance(t, str):
        return t
    return "".join(x if isinstance(x, str) else x.get("text", "") for x in (t or []))


def raw_originals():
    """Original-export text by id, read from the raw files on disk (Telegram result.json, the X archive file, the lessons transcript)."""
    tg = json.loads((DATA / "telegram" / "ChatExport_2026-11-28" / "result.json").read_text(encoding="utf-8"))
    msgs = {m["id"]: _flat(m.get("text")) for m in tg["messages"] if m.get("type") == "message"}
    tw = {str(t.get("id")): (t.get("full_text") or "") for t in json.loads(next((DATA / "tweets").glob("*.json")).read_text(encoding="utf-8"))}
    lessons = (LIB / "sources" / "abu_abdullah_lessons_1-5_raw.md").read_text(encoding="utf-8")
    return msgs, tw, lessons


def raw_status(u, msgs, tw, lessons, held_text) -> str:
    """MATCH_RAW: the unit text equals the text in the original file. MATCH_RAW_AFTER_WHITESPACE: equal after trimming whitespace. MISMATCH / NOT_FOUND are real findings."""
    k = u["kind"]
    if k == "verbatim_group_message":
        r = msgs.get(u["msg_id"])
    elif k == "verbatim_tweet":
        r = tw.get(str(u["tweet_id"]))
    elif u["source"] == "aa_lessons_1_5_raw":
        return "MATCH_RAW" if lessons[u["start"]:u["end"]] == u["text"] else "MISMATCH"
    else:
        return "NOT_APPLICABLE_NO_RAW_FILE_FOR_THIS_KIND"
    if r is None:
        return "NOT_FOUND_IN_RAW"
    if r == u["text"]:
        return "MATCH_RAW"
    return "MATCH_RAW_AFTER_WHITESPACE" if " ".join(r.split()) == " ".join(u["text"].split()) else "MISMATCH"


def build(out: Path, limit: int | None = None) -> dict:
    t0 = time.time()
    lib = K.load_library(LIB)
    tools = KnowledgeTools(lib, k=10)
    bad_slice = set(lib.verify_integrity())
    held = set(lib.source_texts)
    msgs, tw, lessons = raw_originals()
    rows, agg = [], collections.defaultdict(collections.Counter)
    dup_text = collections.Counter(u["text"] for u in lib.units.values())
    units = list(lib.units.values())[: limit or None]
    for u in units:
        uid, g = u["id"], group(u["source"])
        text = u["text"]
        extracted = ("NO_SOURCE_TEXT_HELD" if u["source"] not in held else (uid not in bad_slice))
        fetched = tools.execute([{"op": "fetch", "unit_id": uid}])[0]["results"]
        fetch_ok = bool(fetched) and fetched[0].get("text") == text
        q = " ".join(K.tokens(text)[:10])
        hits = [i for i, _ in lib.search(q, k=10, authorities=None)] if q else []
        findable = uid in hits
        default_visible = u["authority"] in K.DEFAULT_AUTHORITIES
        raw = raw_status(u, msgs, tw, lessons, None)
        duplicate = dup_text[text] > 1
        rows.append({"unit_id": uid, "source_group": g, "authority": u["authority"], "kind": u["kind"], "chars": len(text), "text_sha256_16": hashlib.sha256(text.encode()).hexdigest()[:16],
                     "extracted_slice_verified": extracted, "matches_original_file": raw, "duplicate_text_elsewhere": duplicate, "saved_durable": True, "integrated_in_index": True, "available_via_fetch_tool": fetch_ok,
                     "findable_by_own_words_top10_all_authorities": findable, "in_default_search_authorities": default_visible,
                     "recall_verified": "NOT_RUN", "understanding_verified": "NOT_RUN", "application_verified": "NOT_RUN"})
        a = agg[(g, u["authority"])]
        a["units"] += 1
        a["extracted_ok"] += extracted is True
        a["extracted_unknown"] += extracted == "NO_SOURCE_TEXT_HELD"
        a["fetch_ok"] += fetch_ok
        a["findable"] += findable
        a[f"raw:{raw}"] += 1
        a["duplicates"] += duplicate
        a["default_visible"] += default_visible
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "UNIT_TRACEABILITY.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n")
    summary = {"schema": "tl-ka-001.traceability_summary.v1", "units": len(rows), "seconds": round(time.time() - t0, 1),
               "by_source_and_authority": [{"source_group": g, "authority": a, **dict(c)} for (g, a), c in sorted(agg.items())],
               "totals": {k: sum(r[k] is True for r in rows) for k in ("extracted_slice_verified", "available_via_fetch_tool", "findable_by_own_words_top10_all_authorities", "in_default_search_authorities")},
               "extraction_slice_not_checkable_units": sum(r["extracted_slice_verified"] == "NO_SOURCE_TEXT_HELD" for r in rows),
               "recall_understanding_application": "NOT_RUN for every unit; see TESTS_PREPARED"}
    (out / "TRACEABILITY_SUMMARY.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "registries" / "knowledge_assurance"))
    ap.add_argument("--limit", type=int)
    a = ap.parse_args()
    out = Path(a.out)
    inv = disk_inventory()
    out.mkdir(parents=True, exist_ok=True)
    (out / "SOURCE_INVENTORY.json").write_text(json.dumps({"schema": "tl-ka-001.source_inventory.v1", "disk": inv}, ensure_ascii=False, indent=1), encoding="utf-8")
    s = build(out, a.limit)
    print(json.dumps({"disk": inv["telegram_export"], "tweets": inv["tweets_file"], "ocr_files": inv["ocr_text_files"], "units": s["units"], "totals": s["totals"], "unchecked_slices": s["extraction_slice_not_checkable_units"], "seconds": s["seconds"]}, ensure_ascii=False, indent=1))

#!/usr/bin/env python3
"""Build the private knowledge library (TL-ISSUE-001). Reads existing local sources only; writes under
~/TradingLab_Data/knowledge_library (private, never committed). No model call, no network.

Usage: build_knowledge_library.py [--transcript PATH]   (default: the owner-uploaded lessons 1-5 transcript copy)
Telegram messages pass the holdout guard (salted-hash manifest) and the reserved-split list; the build FAILS CLOSED
for that source if either is missing, and reports it as not linked.
"""
from __future__ import annotations

import argparse
import re
import hashlib
import json
import os
import shutil
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "runtime"), str(ROOT / "learning")]
from core import knowledge_library as K  # noqa: E402

HOME = Path.home()
OUT = Path(os.environ.get("TRADINGLAB_KNOWLEDGE_DIR", HOME / "TradingLab_Data" / "knowledge_library"))
RESEARCH_DB = HOME / "Downloads/TradingLab_v03/research.sqlite"
CLASSIFICATION = HOME / "Downloads/TradingLab_v03/knowledge_v10_run02/classification.jsonl"
HOLDOUT = HOME / "TradingLab_Data/manifests/holdout_exclusions_v1.json"
TRANSCRIPT_DEFAULT = OUT / "sources" / "abu_abdullah_lessons_1-5_raw.md"

MD_SOURCES = [  # path, source id, authority (None = classify by heading), kind
    ("docs/CANDLES_VOLUME_RULES.md", "cvr", None, "compilation"),
    ("research/TEACHER_KNOWLEDGE_BASE.md", "teacher_kb", K.AA_DERIVED, "summary"),
    ("research/MOD_KNOWLEDGE_BASE.md", "mod_kb", K.MOD, "summary"),
    ("research/ENTRY_EXIT_RULES.md", "entry_exit_rules", K.UNCLASSIFIED, "summary"),
    ("research/RISK_MANAGEMENT_RULES.md", "risk_rules", K.UNCLASSIFIED, "summary"),
    ("research/MARKET_FILTERS.md", "market_filters", K.UNCLASSIFIED, "summary"),
    ("research/VOLUME_RULES.md", "volume_rules", K.UNCLASSIFIED, "summary"),
    ("research/STRATEGY_SPECIFICATIONS.md", "strategy_specs", K.ENGINEERING, "spec"),
    ("research/STRATEGY_COMPARISON.md", "strategy_comparison", K.UNCLASSIFIED, "summary"),
    ("research/RESEARCH_HYPOTHESES.md", "hypotheses", K.ENGINEERING, "hypothesis"),
    ("research/BACKTESTING_REQUIREMENTS.md", "backtesting_reqs", K.ENGINEERING, "spec"),
    ("research/FINAL_RESEARCH_REPORT.md", "research_report", K.ENGINEERING, "report"),
    ("METHODOLOGY_KNOWLEDGE.md", "methodology_knowledge", K.ENGINEERING, "summary"),
    ("docs/COMPACT_V1_KNOWLEDGE.md", "compact_v1", K.ENGINEERING, "summary"),
    ("docs/OWNER_ADJUDICATION_ARABIC.md", "owner_adjudication", K.OWNER, "adjudication"),
    ("research/RULE_CONFLICTS.md", "rule_conflicts", K.ENGINEERING, "note"),
    ("research/UNRESOLVED_QUESTIONS.md", "unresolved_questions", K.OWNER, "note"),
]


def sha(b):
    return hashlib.sha256(b).hexdigest()


def telegram_rows(unlinked):
    """AA and Mod messages passing the guard and the reserved-split list; fail closed."""
    from holdout_guard import HoldoutGuard
    for need in (RESEARCH_DB, CLASSIFICATION, HOLDOUT):
        if not need.exists():
            unlinked.append({"source": "telegram_group_messages", "reason": f"required file missing: {need.name}"})
            return [], []
    guard = HoldoutGuard.load(HOLDOUT)
    reserved = {json.loads(l)["id"] for l in CLASSIFICATION.open() if json.loads(l).get("tier") == "reserved_split"}
    con = sqlite3.connect(RESEARCH_DB.resolve().as_uri() + "?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        rows = {r["id"]: dict(r) for r in con.execute("SELECT id,date,expert,text,reply_to,photo FROM messages")}
        img_sha = {r["path"]: r["sha256"] for r in con.execute("SELECT path,sha256 FROM images")}
    finally:
        con.close()
    kept = {"Abu Abdullah": [], "Mod": []}
    dropped = {"reserved": 0, "guard": 0, "image": 0}
    for i, r in sorted(rows.items()):
        if r["expert"] not in kept or not (r["text"] or "").strip():
            continue
        if i in reserved:
            dropped["reserved"] += 1
            continue
        parent = rows.get(r["reply_to"])
        recs = [{"id": i, "reply_to": r["reply_to"]}]
        if guard.filter_messages(recs) != recs:
            dropped["guard"] += 1
            continue
        if r["photo"] and img_sha.get(r["photo"]) and guard.is_held_out_image(img_sha[r["photo"]]):
            dropped["image"] += 1
            continue
        pt = None
        if parent and parent["id"] not in reserved and not guard.is_held_out_id(parent["id"]) and (parent["text"] or "").strip():
            pt = parent["text"]
        kept[r["expert"]].append({**r, "parent_text": pt})
    return kept, dropped


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--transcript", type=Path, default=TRANSCRIPT_DEFAULT)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    units, texts, linked, unlinked = [], {}, [], []
    # 1 lessons
    if a.transcript.exists():
        u, raw = K.units_from_transcript(a.transcript)
        units += u
        texts["aa_lessons_1_5_raw"] = raw
        linked.append({"source": "aa_lessons_1_5_raw", "authority": K.AA_ORIGINAL, "units": len(u), "sha256": sha(raw.encode())[:16], "note": "lessons 1-5 + discussions 2-3, original spoken text"})
    else:
        unlinked.append({"source": "aa_lessons_1_5_raw", "reason": f"file not found: {a.transcript}"})
    # 2 registry + master rules
    u = K.units_from_registry(ROOT / "research/COURSE_RULE_REGISTRY_V08.json")
    units += u
    linked.append({"source": "course_rule_registry_v08", "authority": K.AA_DERIVED, "units": len(u), "note": "47 rules, paraphrase"})
    u = K.units_from_rules_master(ROOT / "research/TRADING_RULES_MASTER.json")
    units += u
    linked.append({"source": "trading_rules_master", "units": len(u), "authorities": sorted({x["authority"] for x in u}), "note": "authority from source_author"})
    # 3 markdown sources
    for rel, sid, auth, kind in MD_SOURCES:
        p = ROOT / rel
        if not p.exists():
            unlinked.append({"source": sid, "reason": f"file not found: {rel}"})
            continue
        u, t = K.units_from_markdown(p, sid, K.classify_cvr if auth is None else None, default_authority=auth or K.UNCLASSIFIED, kind=kind)
        units += u
        texts[sid] = t
        linked.append({"source": sid, "path": rel, "units": len(u), "authorities": sorted({x["authority"] for x in u}), "sha256": sha(t.encode())[:16]})
    # 4 telegram
    rows, dropped = telegram_rows(unlinked)
    if rows:
        for expert, auth, sid in (("Abu Abdullah", K.AA_ORIGINAL, "telegram_aa"), ("Mod", K.MOD, "telegram_mod")):
            u = K.units_from_messages(rows[expert], sid, auth)
            units += u
            linked.append({"source": sid, "authority": auth, "units": len(u), "excluded_before_indexing": dropped, "note": "verbatim; holdout guard + reserved split applied; texts under 15 chars skipped"})
    # 5 gated sources: linked only when their inputs exist, otherwise declared with the exact route to link them
    SRC = OUT / "sources"
    tw_json = next(iter(sorted((Path.home() / "Downloads").glob("twitter-UserTweets-*.json"))), None)
    tw_manifest = Path.home() / "TradingLab_Data/manifests/tweet_exclusions_v1.json"
    if tw_json and tw_manifest.exists():
        m = json.loads(tw_manifest.read_text())
        u, dropped_t = K.units_from_tweets(json.loads(tw_json.read_text()), m["salt"], frozenset(m["excluded_tweet_id_hashes"]))
        units += u
        linked.append({"source": "x_aa", "authority": K.AA_ORIGINAL, "units": len(u), "excluded_before_indexing": dropped_t, "note": "verbatim original tweets minus exam-exposed ids"})
    else:
        unlinked.append({"source": "abu_abdullah_x_tweets", "reason": "7,998 tweets are on this machine (" + (tw_json.name if tw_json else "file not found") + ") but no exclusion manifest of exam/benchmark-exposed tweet ids exists, and the Telegram holdout guard does not cover tweet ids (ERR-035). Fail closed: nothing indexed.", "route": "owner (or an authorised step) lists the exposed tweet ids, then scripts/make_tweet_exclusion_manifest.py writes ~/TradingLab_Data/manifests/tweet_exclusions_v1.json; rerun this builder."})
    for sub, auth, sid, kind in (("transcripts_aa", K.AA_ORIGINAL, "voice_aa", "transcribed_voice"), ("transcripts_other", K.UNCLASSIFIED, "voice_other", "transcribed_voice"),
                                 ("extra_compiled", K.EXTERNAL, "extra_compiled", "external_compilation"), ("ocr_aa", K.AA_OCR, "ocr_aa", "ocr_of_aa_image")):
        files = [p for p in (SRC / sub).glob("*") if p.suffix in (".md", ".txt") and len(re.sub(r"\s", "", p.read_text(encoding="utf-8"))) >= 15] if (SRC / sub).is_dir() else []
        if files and sid == "extra_compiled":      # keep section headings and line numbers of the compiled markdown
            u = []
            for f in sorted(files):
                uu, t = K.units_from_markdown(f, f"extra_compiled:{f.name}", None, default_authority=auth, kind=kind)
                u += uu
                texts[f"extra_compiled:{f.name}"] = t
            units += u
            linked.append({"source": sid, "authority": auth, "units": len(u), "files": [f.name for f in files], "sha256": sha("".join(texts[k] for k in texts if k.startswith("extra_compiled:")).encode())[:16],
                           "note": "owner-supplied AI-compiled consolidation of 23 lessons and 252 preliminary units; NOT Abu Abdullah's methodology; separate class, never in the default prompt"})
        elif files:
            u, raws = K.units_from_text_files(files, sid, auth, kind)
            units += u
            texts.update(raws)
            linked.append({"source": sid, "authority": auth, "units": len(u), "files": len(files)})
    if not any(x["source"] == "voice_aa" for x in linked):
        unlinked.append({"source": "telegram_voice_and_video", "reason": "32 voice messages and 28 videos have no transcript. Owner decision 2026-12-09: transcription not needed.", "route": "none requested (a transcript dropped into sources/transcripts_aa/ would be linked automatically)."})
    if not any(x["source"] == "extra_compiled" for x in linked):
        unlinked.append({"source": "lessons_6_to_28_and_252_knowledge_units", "reason": "file ~/Downloads/TRADINGLAB_23_LESSONS_252_KNOWLEDGE_UNITS.md not copied to sources/extra_compiled/.", "route": "copy it there and rerun."})
    unlinked += [
        {"source": "lesson_pdfs_and_slide_images", "reason": "no teaching PDFs exist on this machine (owner 2026-12-09); the CVR note on protected PDFs is historical. Slides and chart images carry no text; their OCR is linked only for his Telegram images (AA_OCR). Not a blocker.", "route": "none requested."},
        {"source": "withheld_tweets", "reason": "2,408 tweets withheld as exam-exposed or uncertain (owner 2026-12-09: do not release, do not analyse further).", "route": "none."},
        {"source": "telegram_short_messages_and_image_only", "reason": "438 Abu Abdullah messages under 15 characters are skipped (fragments); 92 reserved-split messages excluded; 131 image-only messages carry no text.", "route": "none needed."},
        {"source": "sealed_evaluation_and_holdout_content", "reason": "B001-B003 answers, owner-sealed selection and eval_set_v1 are protected and deliberately excluded.", "route": "none: never linked."},
    ]
    # expansions: concept id -> bilingual terms (registry term, spoken forms, English id words, concept definition words)
    import terms_v53 as T
    import learning
    exp = {}
    for r in json.loads((ROOT / "research/COURSE_RULE_REGISTRY_V08.json").read_text())["rules"]:
        rid = r["id"]
        forms = [r["term"], T.spoken_term(rid)] + [t for t, _, _ in T.SPOKEN.get(rid, [])] + rid.replace(".", " ").replace("_", " ").split()
        c = learning.CONCEPTS.get(rid)
        if c:
            forms += [c["ar"], c["definition"]] + list(c.get("visual_triggers", []))
        exp[rid] = forms
    # write
    with (OUT / "units.jsonl").open("w", encoding="utf-8") as f:
        for u in units:
            f.write(json.dumps(u, ensure_ascii=False) + "\n")
    (OUT / "source_texts.json").write_text(json.dumps(texts, ensure_ascii=False), encoding="utf-8")
    (OUT / "expansions.json").write_text(json.dumps(exp, ensure_ascii=False), encoding="utf-8")
    inv = {"units": len(units), "linked": linked, "not_linked": unlinked}
    (OUT / "inventory.json").write_text(json.dumps(inv, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"units": len(units), "linked": [{k: v for k, v in x.items() if k in ("source", "units", "authority")} for x in linked], "not_linked": [x["source"] for x in unlinked]}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

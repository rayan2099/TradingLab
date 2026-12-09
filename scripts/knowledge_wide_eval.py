#!/usr/bin/env python3
"""TL-ISSUE-001 wide independent retrieval sample + source coverage. Aggregate output only.

Independent gold: every claim in docs/CANDLES_VOLUME_RULES.md that cites group messages (`g#id`). The citation was written
by earlier work, not by the index build. Task: from the claim's own wording, find at least one cited ORIGINAL message among the
returned units, candidates restricted to the verbatim Telegram units (the derived CVR/registry units are excluded, so a
derived claim cannot find itself). Claims whose cited ids are not indexed (held out, reserved, under 15 characters) are
reported separately and excluded from the denominator."""
from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "runtime")]
from core import knowledge_library as K  # noqa: E402

HOME = Path.home()
LIB_DIR = Path(os.environ.get("TRADINGLAB_KNOWLEDGE_DIR", HOME / "TradingLab_Data/knowledge_library"))
REF = re.compile(r"g#\s*([0-9][0-9,\s–\-]*)")


def parse_ids(s):
    ids = set()
    for part in re.split(r"[,\s]+", s.strip(" ,")):
        if not part:
            continue
        m = re.fullmatch(r"(\d+)[–\-](\d+)", part)
        if m and 0 < int(m.group(2)) - int(m.group(1)) <= 30:
            ids |= set(range(int(m.group(1)), int(m.group(2)) + 1))
        elif part.isdigit():
            ids.add(int(part))
    return ids


def main():
    lib = K.load_library(LIB_DIR)
    msg_unit = {u["msg_id"]: uid for uid, u in lib.units.items() if u["kind"] == "verbatim_group_message"}
    lines = (ROOT / "docs/CANDLES_VOLUME_RULES.md").read_text(encoding="utf-8").split("\n")
    unit_by_line = {}
    for u in lib.units.values():
        if u["source"] == "cvr":
            for n in range(u["line"], u["line_end"] + 1):
                unit_by_line.setdefault(n, u)
    claims, skipped = [], Counter()
    for n, line in enumerate(lines, 1):
        ids = set()
        for m in REF.finditer(line):
            ids |= parse_ids(m.group(1))
        if not ids:
            continue
        cu = unit_by_line.get(n)
        auth = cu["authority"] if cu else "UNKNOWN"
        indexed = {i for i in ids if i in msg_unit}
        q = REF.sub(" ", re.sub(r"[`|*_>#]", " ", line))
        if len(K.tokens(q)) < 4:
            skipped["claim_too_short"] += 1
            continue
        if not indexed:
            skipped["no_cited_message_indexed"] += 1
            continue
        claims.append({"line": n, "auth": auth, "q": q, "gold": {msg_unit[i] for i in indexed}, "n_cited": len(ids), "n_indexed": len(indexed)})
    res = defaultdict(lambda: Counter())
    rr = []
    prov = Counter()
    for c in claims:
        ranked = [uid for uid, _ in lib.search(c["q"], k=60, authorities=None, per_group_cap=60) if lib.units[uid]["kind"] == "verbatim_group_message"]
        rank = next((i + 1 for i, uid in enumerate(ranked) if uid in c["gold"]), None)
        own = unit_by_line[c["line"]]["id"]
        top = [uid for uid, _ in lib.search(c["q"], k=5, authorities=None, per_group_cap=5)]
        via = set()
        for uid in top:
            via |= {u["id"] for u in lib.provenance(uid)[0]}
        via_loo = set()
        for uid in top:
            if uid != own:
                via_loo |= {u["id"] for u in lib.provenance(uid)[0]}
        prov["n"] += 1
        prov["own_unit_in_top5"] += own in top
        prov["gold_via_provenance_of_top5"] += bool(c["gold"] & via)
        prov["gold_via_provenance_of_top5_own_unit_excluded"] += bool(c["gold"] & via_loo)
        for tag in ("ALL", c["auth"]):
            r = res[tag]
            r["n"] += 1
            for k in (1, 5, 10, 25):
                r[f"hit@{k}"] += bool(rank and rank <= k)
        rr.append(1 / rank if rank else 0)
    out = {"claims_with_cited_messages": len(claims) + sum(skipped.values()), "evaluated": len(claims), "excluded": dict(skipped),
           "mrr": round(sum(rr) / max(1, len(rr)), 3),
           "by_claim_authority": {t: {**dict(v), **{f"recall@{k}": round(v[f'hit@{k}'] / v['n'], 3) for k in (1, 5, 10, 25)}} for t, v in res.items()}}

    # source coverage: original sources, by count and by characters
    con = sqlite3.connect(HOME.joinpath("Downloads/TradingLab_v03/research.sqlite").as_uri() + "?mode=ro", uri=True)
    cov = {}
    for expert in ("Abu Abdullah", "Mod"):
        rows = con.execute("SELECT id,text,photo FROM messages WHERE expert=?", (expert,)).fetchall()
        textual = [r for r in rows if (r[1] or "").strip()]
        indexed = [r for r in textual if r[0] in msg_unit]
        cov[expert] = {"messages": len(rows), "with_text": len(textual), "indexed": len(indexed),
                       "text_chars": sum(len(r[1]) for r in textual), "indexed_chars": sum(len(r[1]) for r in indexed),
                       "not_indexed_under_15_chars": sum(1 for r in textual if len(r[1].strip()) < 15),
                       "not_indexed_other_reason_reserved_or_held_out": sum(1 for r in textual if len(r[1].strip()) >= 15 and r[0] not in msg_unit),
                       "image_messages": sum(1 for r in rows if r[2]), "image_only_no_text": sum(1 for r in rows if r[2] and not (r[1] or "").strip())}
    out["provenance_path"] = dict(prov)
    out["telegram_coverage"] = cov
    tp = ROOT.parent / "x"  # placeholder not used
    texts = lib.source_texts
    lesson = texts.get("aa_lessons_1_5_raw", "")
    spans = sorted((u["start"], u["end"]) for u in lib.units.values() if u["source"] == "aa_lessons_1_5_raw")
    covered = sum(b - a for a, b in spans)
    out["lesson_transcript_coverage"] = {"chars": len(lesson), "non_whitespace_chars": len(re.sub(r"\s", "", lesson)), "chars_inside_units": covered, "unit_span_share": round(covered / max(1, len(lesson)), 4)}
    (ROOT / "registries/knowledge_wide_eval.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

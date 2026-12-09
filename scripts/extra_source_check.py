#!/usr/bin/env python3
"""TL-ISSUE-001: measures for the owner-supplied 23-lessons / 252-units compilation (separate class EXTERNAL_COMPILED). Aggregate only."""
import json, os, re, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT)]
from core import knowledge_library as K

LIB = Path.home() / "TradingLab_Data/knowledge_library"
lib = K.load_library(LIB)
src = next(k for k in lib.source_texts if k.startswith("extra_compiled:"))
text = lib.source_texts[src]
units = [u for u in lib.units.values() if u["source"] == src]
cov = sum(len(re.sub(r"\s", "", u["text"])) for u in units)
tot = len(re.sub(r"\s", "", text))
ids = sorted(set(re.findall(r"RAY-(?:L|CASE-|EXP-)?\d{1,3}", text)))
found = 0
for i in ids:
    hits = [x for x, _ in lib.search(i, k=10, authorities=None, per_group_cap=10) if lib.units[x]["source"] == src]
    found += any(i in lib.units[h]["text"] for h in hits)
# how much of the compilation repeats Abu Abdullah's own verbatim words (6-word shingles)
def sh(t):
    w = K.tokens(t)
    return {tuple(w[i:i + 6]) for i in range(len(w) - 5)}
aa = set()
for u in lib.units.values():
    if u["authority"] == K.AA_ORIGINAL:
        aa |= sh(u["text"])
mine = [sh(u["text"]) for u in units]
quoted = sum(1 for s in mine if s and len(s & aa) / len(s) >= 0.5)
auth = Counter(u["authority"] for u in units)
out = {"file_chars": len(text), "units": len(units), "authorities": dict(auth), "non_whitespace_chars_inside_units_pct": round(100 * cov / tot, 2),
       "identifiers_in_file": len(ids), "identifiers_found_by_search": found, "identifier_findable_pct": round(100 * found / len(ids), 1),
       "units_with_half_or_more_of_their_6word_shingles_in_AA_verbatim": quoted, "units_total": len(units),
       "mixed_in_default_prompt_or_default_search": 0 if all(a == K.EXTERNAL for a in auth) else "check",
       "integrity_mismatches_for_this_source": len([m for m in lib.verify_integrity() if src in str(m)])}
(ROOT / "registries/extra_source_check.json").write_text(json.dumps(out, indent=1))
print(json.dumps(out, indent=1))

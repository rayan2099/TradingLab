"""TL-KI-002: merge the 299 articulated units into the PRODUCTION knowledge library index.

This makes the production agent's `load_library(~/TradingLab_Data/knowledge_library)` return the
articulated units too (authority AA_DERIVED for 47, SECONDARY_RESEARCH for 252), without a code change.
Backs up the production index first.
"""
from __future__ import annotations
import json, shutil
from pathlib import Path

PROD = Path.home() / "TradingLab_Data" / "knowledge_library"
ART = Path.home() / "TradingLab_Data" / "knowledge_library_articulated"


def main() -> None:
    bak = PROD / "units.jsonl.bak_tl_ki_002"
    if not bak.exists():
        shutil.copy2(PROD / "units.jsonl", bak)

    # load existing + articulated, dedupe by id (production wins)
    existing = [json.loads(l) for l in (PROD / "units.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    seen = {u["id"] for u in existing}
    art = [json.loads(l) for l in (ART / "units.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    added = [u for u in art if u["id"] not in seen]
    with open(PROD / "units.jsonl", "a", encoding="utf-8") as f:
        for u in added:
            f.write(json.dumps(u, ensure_ascii=False) + "\n")

    # merge source_texts
    texts = json.load(open(PROD / "source_texts.json", encoding="utf-8"))
    atexts = json.load(open(ART / "source_texts.json", encoding="utf-8"))
    texts.update(atexts)
    json.dump(texts, open(PROD / "source_texts.json", "w", encoding="utf-8"), ensure_ascii=False)

    print(json.dumps({"backup": str(bak), "production_existing": len(existing), "articulated_added": len(added), "total_now": len(existing) + len(added)}, ensure_ascii=False))


if __name__ == "__main__":
    main()

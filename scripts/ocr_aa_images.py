#!/usr/bin/env python3
"""TL-ISSUE-001: local free OCR (tesseract, Arabic+English; no download, no spend) of Abu Abdullah's Telegram images.
Skips held-out and reserved-split images/messages. Output (private, not committed): ~/TradingLab_Data/knowledge_library/sources/ocr_aa/<message_id>.txt
Machine-read text of his chart annotations: it may contain OCR errors and is NOT verbatim; the builder labels it AA_OCR."""
import hashlib, json, sqlite3, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runtime")]
from holdout_guard import HoldoutGuard  # noqa: E402

H = Path.home()
EXPORT = H / "TradingLab_Data/telegram/ChatExport_2026-11-28"
OUT = H / "TradingLab_Data/knowledge_library/sources/ocr_aa"
limit = int(sys.argv[1]) if len(sys.argv) > 1 else 10**9
guard = HoldoutGuard.load(H / "TradingLab_Data/manifests/holdout_exclusions_v1.json")
reserved = {json.loads(l)["id"] for l in (H / "Downloads/TradingLab_v03/knowledge_v10_run02/classification.jsonl").open() if json.loads(l).get("tier") == "reserved_split"}
con = sqlite3.connect((H / "Downloads/TradingLab_v03/research.sqlite").as_uri() + "?mode=ro", uri=True)
rows = [r for r in con.execute("SELECT id,photo FROM messages WHERE expert='Abu Abdullah' AND photo IS NOT NULL AND photo!='' ORDER BY id")]
OUT.mkdir(parents=True, exist_ok=True)
skipped = {"held_out_id": 0, "reserved": 0, "held_out_image": 0, "missing_file": 0}
todo = []
for mid, ph in rows:
    p = EXPORT / ph
    if guard.is_held_out_id(mid):
        skipped["held_out_id"] += 1
    elif mid in reserved:
        skipped["reserved"] += 1
    elif not p.exists():
        skipped["missing_file"] += 1
    elif guard.is_held_out_image(hashlib.sha256(p.read_bytes()).hexdigest()):
        skipped["held_out_image"] += 1
    else:
        todo.append((mid, p))
todo = todo[:limit]


def run(a):
    mid, p = a
    f = OUT / f"{mid}.txt"
    if f.exists():
        return mid, f.stat().st_size
    r = subprocess.run(["tesseract", str(p), "-", "-l", "ara+eng", "--psm", "6"], capture_output=True, text=True)
    f.write_text(r.stdout, encoding="utf-8")
    return mid, len(r.stdout.strip())


with ThreadPoolExecutor(4) as ex:
    res = list(ex.map(run, todo))
print(json.dumps({"images_total": len(rows), "ocr_run": len(res), "skipped": skipped, "with_15_plus_chars": sum(1 for _, n in res if n >= 15)}))

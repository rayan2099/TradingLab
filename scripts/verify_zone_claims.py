"""Check proposed zones (JSON list in the core/zone_verifier schema) against one development symbol and cutoff.

  python scripts/verify_zone_claims.py SYMBOL "YYYY-MM-DD HH:MM" claims.json     # time is US Eastern
Research use only: the result cannot make a zone count for V1 and never edits an examination record.
"""
from __future__ import annotations

import json
import sys
import tempfile
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for p in (REPO, REPO / "scripts", REPO / "runtime", REPO / "practice", REPO / "terminal"):
    sys.path.insert(0, str(p))

import historical_dataset as hd  # noqa: E402
import run_dev_research_01 as run01  # noqa: E402
from core.role_b_file_exchange import ET, Lab  # noqa: E402
from core.zone_verifier import verify_zone  # noqa: E402

EXPORT = hd.DATA / "telegram" / "ChatExport_2026-11-28" / "result.json"


def main(symbol: str, when: str, claims_path: Path) -> list:
    if symbol not in hd.partitions()[1]:
        raise SystemExit("development-partition symbols only")
    cutoff = int(datetime.strptime(when, "%Y-%m-%d %H:%M").replace(tzinfo=ET).timestamp() * 1000)
    if datetime.fromtimestamp(cutoff / 1000, ET).date() > hd.DEV_LAST:
        raise SystemExit("development date window only")
    authors = ({m["id"]: str(m.get("from")) for m in json.loads(EXPORT.read_text())["messages"]}
               if EXPORT.is_file() else None)
    with tempfile.TemporaryDirectory() as tmp:
        lab = Lab([run01._entry(symbol)], cutoff, Path(tmp) / "journal.jsonl", discovery_mode=True)
        frames = {f: lab.chart(f"US:{symbol}", f, 500)["bars"] for f in (1440, 60, 15)}
    return [verify_zone(c, frames, cutoff, authors) for c in json.loads(claims_path.read_text(encoding="utf-8"))]


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    print(json.dumps(main(sys.argv[1], sys.argv[2], Path(sys.argv[3])), ensure_ascii=False, indent=1))

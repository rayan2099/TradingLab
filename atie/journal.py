"""Hash-chained append-only journal (JSONL). Every observation, model call summary, decision, refusal, fill, exit and outcome is recorded."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List


class Journal:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.prev, self.seq = "0" * 64, 0
        self.rows: List[Dict[str, Any]] = []

    def append(self, kind: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        self.seq += 1
        body = {"seq": self.seq, "kind": kind, "prev": self.prev, "payload": payload}
        h = hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()
        row = {**body, "hash": h}
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
        self.prev = h
        self.rows.append(row)
        return row

    @staticmethod
    def verify(path: Path) -> bool:
        prev = "0" * 64
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            body = {k: r[k] for k in ("seq", "kind", "prev", "payload")}
            if r["prev"] != prev or hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest() != r["hash"]:
                return False
            prev = r["hash"]
        return True

    def recent(self, kind: str, n: int) -> List[Dict[str, Any]]:
        return [r["payload"] for r in self.rows if r["kind"] == kind][-n:]

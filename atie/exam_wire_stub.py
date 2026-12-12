"""Local, inference-disabled stand-in for the EXAMINER side of the TL-INT-48 wire contract (the authoritative lock owner), used to test the adapter. It implements the lock semantics of PROTOCOL.md:
durable unique (alias, stage) records, idempotent byte-identical retries, CONFLICT for changed bytes, receipts only after commit, the comparison card bound to the saved method digest."""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Optional

from atie.exam_wire import Schemas, WireError, error_bytes, sha, strict_parse, top_members


class ExaminerStub:
    def __init__(self, root: Path, schemas: Optional[Schemas] = None):
        self.root, self.schemas = Path(root), schemas or Schemas()
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def _p(self, alias: str, name: str) -> Path:
        d = self.root / alias
        d.mkdir(parents=True, exist_ok=True)
        return d / name

    def _commit_once(self, alias: str, name: str, record: bytes) -> bool:
        try:
            fd = os.open(self._p(alias, name), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o444)
        except FileExistsError:
            return False
        with os.fdopen(fd, "wb") as fh:
            fh.write(record)
            fh.flush()
            os.fsync(fh.fileno())
        return True

    def _validate_evidence(self, alias: str, evidence: bytes) -> None:
        if not evidence.endswith(b"\n") or b"\r" in evidence or b"\n\n" in evidence:
            raise WireError("DIGEST", "evidence stream framing")
        pending = {}
        for seq, line in enumerate(evidence[:-1].split(b"\n"), 1):
            e = self.schemas.check("event", strict_parse(line), "DIGEST")
            if e["alias"] != alias or e["seq"] != seq:
                raise WireError("DIGEST", "event alias or sequence")
            if e["kind"].endswith("_request"):
                if pending:
                    raise WireError("STATE", "request while another is outstanding")
                pending[e["request_id"]] = 1
            elif e["kind"] != "item":
                pending.pop(e["request_id"], None)
        if pending:
            raise WireError("STATE", "a request has no terminal event")

    def lock_method(self, alias: str, submit_bytes: bytes, evidence_bytes: bytes) -> bytes:
        try:
            with self._lock:
                existing = self._p(alias, "method.lock")
                if existing.exists():                                       # check for a committed record BEFORE the current state
                    rec = json.loads(existing.read_bytes())
                    return bytes.fromhex(rec["ack_hex"]) if bytes.fromhex(rec["submit_hex"]) == submit_bytes else error_bytes("CONFLICT")
                sub = self.schemas.check("methodSubmit", strict_parse(submit_bytes))
                if sub["alias"] != alias or sub["response"]["id"] != alias:
                    raise WireError("ISOLATION", "alias")
                self._validate_evidence(alias, evidence_bytes)
                if sha(evidence_bytes) != sub["evidence_log_digest"]:
                    raise WireError("DIGEST", "evidence log digest")
                s, e = top_members(submit_bytes)["response"]
                md = sha(submit_bytes[s:e])
                ack = json.dumps({"alias": alias, "stage": "method", "status": "LOCKED", "method_digest": md, "evidence_log_digest": sub["evidence_log_digest"]}, separators=(",", ":")).encode()
                rec = json.dumps({"submit_hex": submit_bytes.hex(), "ack_hex": ack.hex(), "method_digest": md}).encode()
                if not self._commit_once(alias, "method.lock", rec):
                    raise WireError("CONFLICT", "concurrent commit")
                return ack
        except WireError as ex:
            return ex.wire()

    def comparison_card(self, alias: str, instructions: str) -> Optional[bytes]:
        p = self._p(alias, "method.lock")
        if not p.exists():
            return None
        md = json.loads(p.read_bytes())["method_digest"]
        return json.dumps({"alias": alias, "stage": "comparison", "method_digest": md, "instructions": instructions}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

    def lock_comparison(self, alias: str, submit_bytes: bytes) -> bytes:
        try:
            with self._lock:
                existing = self._p(alias, "comparison.lock")
                if existing.exists():
                    rec = json.loads(existing.read_bytes())
                    return bytes.fromhex(rec["final_hex"]) if bytes.fromhex(rec["submit_hex"]) == submit_bytes else error_bytes("CONFLICT")
                m = self._p(alias, "method.lock")
                if not m.exists():
                    raise WireError("STATE", "no method lock")
                md = json.loads(m.read_bytes())["method_digest"]
                sub = self.schemas.check("comparisonSubmit", strict_parse(submit_bytes))
                if sub["alias"] != alias or sub["response"]["id"] != alias or sub["method_digest"] != md:
                    raise WireError("DIGEST", "alias or method digest")
                s, e = top_members(submit_bytes)["response"]
                cd = sha(submit_bytes[s:e])
                final = json.dumps({"alias": alias, "status": "CLOSED", "method_digest": md, "comparison_digest": cd}, separators=(",", ":")).encode()
                if not self._commit_once(alias, "comparison.lock", json.dumps({"submit_hex": submit_bytes.hex(), "final_hex": final.hex()}).encode()):
                    raise WireError("CONFLICT", "concurrent commit")
                return final
        except WireError as ex:
            return ex.wire()


def run_exchange(adapter, stub: ExaminerStub, routing_bytes: bytes, item_bytes: bytes, card_instructions: str):
    """Examiner-side driver: routing+item -> methodSubmit -> methodAck -> comparisonCard -> comparisonSubmit -> finalAck. Returns the byte strings exchanged."""
    ms = adapter.open(routing_bytes, item_bytes)
    ev = adapter.store.evidence_bytes()
    ack = stub.lock_method(adapter.alias, ms, ev)
    err = adapter.on_method_ack(ack)
    card = stub.comparison_card(adapter.alias, card_instructions)
    cs = adapter.on_comparison_card(card)
    final = stub.lock_comparison(adapter.alias, cs)
    err2 = adapter.on_final_ack(final)
    return {"methodSubmit": ms, "methodAck": ack, "comparisonCard": card, "comparisonSubmit": cs, "finalAck": final, "errors": [err, err2]}

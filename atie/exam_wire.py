"""TL-INT-48 r2.0 adapter for the examiner-to-adapter wire contract 1.0 (kit in atie/exam_kit/TL48-Adapter, authoritative; its schemas are loaded unchanged).

Integrates BESIDE the production loop, never through it: this module does not import atie.loop, the order or replay loop, the portfolio, journal, monitor, rules registry or execution path. It reuses
only: the budget ledger and BudgetedModel (spend), KnowledgeTools with original-first semantics over an isolated teaching-only view, Episode.absorb and resolve_knowledge (citation mapping).

State machine per alias (one private channel per alias): NEW -> METHOD -> AWAITING_ACK -> LOCKED -> COMPARISON -> AWAITING_FINAL -> CLOSED. All persistence is append-only or write-once (O_EXCL) with fsync;
the state file is replaced atomically; restart recovery never resets to METHOD once a method submission is durable."""
from __future__ import annotations

import contextlib
import datetime as _dt
import fcntl
import hashlib
import json
import os
import re
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from jsonschema import Draft202012Validator, FormatChecker

from atie import contract as C
from atie.models import BudgetBreach
from core.ai_decision_provider import estimate_tokens
from core.knowledge_loop import KnowledgeTools

KIT = Path(__file__).resolve().parent / "exam_kit" / "TL48-Adapter"
ALIAS_RE = re.compile(r"^[a-zA-Z0-9_-]{8,96}$")
SERIES = ("daily", "hourly", "15m")
RESPONSE_ORDER = ("id", "requested_series", "row_citations", "observations", "method_verdict", "policy_verdict", "reason", "alternative", "entry", "stop", "objective", "room_R", "gross_R", "gate_results",
                  "source_or_unknown", "missing_or_next")
GATE_KEYS = ("trend", "scope", "stop", "economics", "seller")
MODEL_FIELDS_METHOD = ("row_citations", "observations", "method_verdict", "reason", "alternative", "entry", "stop", "objective", "room_R", "gross_R", "source_or_unknown", "missing_or_next")
MODEL_FIELDS_COMPARISON = MODEL_FIELDS_METHOD + ("policy_verdict", "gate_results")


class WireError(Exception):
    def __init__(self, code: str, why: str = ""):
        super().__init__(f"{code}: {why}")
        self.code, self.why = code, why

    def wire(self) -> bytes:
        return error_bytes(self.code)


def error_bytes(code: str) -> bytes:
    return json.dumps({"ok": False, "code": code, "retryable": code == "UNAVAILABLE"}, separators=(",", ":")).encode()


# ------------------------------------------------------------------------------------ strict parsing and raw spans
def _unique(pairs):
    d = dict(pairs)
    if len(d) != len(pairs):
        raise ValueError("duplicate JSON key")
    return d


def _no_const(x):
    raise ValueError(f"non-finite number {x}")


def _surrogates(o) -> bool:
    if isinstance(o, str):
        return any(0xD800 <= ord(c) <= 0xDFFF for c in o)
    if isinstance(o, dict):
        return any(_surrogates(k) or _surrogates(v) for k, v in o.items())
    if isinstance(o, list):
        return any(_surrogates(v) for v in o)
    return False


def strict_parse(raw: bytes) -> Any:
    """One UTF-8 JSON object without BOM and trailing newline, no duplicate keys, no non-finite numbers, no unpaired surrogates."""
    if raw.startswith(b"\xef\xbb\xbf"):
        raise WireError("SCHEMA", "BOM")
    if raw.endswith((b"\n", b"\r")):
        raise WireError("SCHEMA", "trailing line terminator")
    try:
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_no_const)
    except Exception as e:
        raise WireError("SCHEMA", f"unparseable: {str(e)[:80]}")
    if not isinstance(obj, (dict, list)) or _surrogates(obj):
        raise WireError("SCHEMA", "not an object or contains an unpaired surrogate")
    return obj


def _ws(b: bytes, i: int) -> int:
    while i < len(b) and b[i] in b" \t\r\n":
        i += 1
    return i


def _value_end(b: bytes, i: int) -> int:
    c = b[i:i + 1]
    if c == b'"':
        i += 1
        while i < len(b):
            if b[i] == 0x5C:
                i += 2
            elif b[i] == 0x22:
                return i + 1
            else:
                i += 1
        raise WireError("SCHEMA", "unterminated string")
    if c in (b"{", b"["):
        depth, j = 0, i
        while j < len(b):
            ch = b[j]
            if ch in (0x7B, 0x5B):
                depth += 1
            elif ch in (0x7D, 0x5D):
                depth -= 1
                if depth == 0:
                    return j + 1
            elif ch == 0x22:
                j = _value_end(b, j) - 1
            j += 1
        raise WireError("SCHEMA", "unterminated container")
    j = i
    while j < len(b) and b[j] not in b",}] \t\r\n":
        j += 1
    return j


def top_members(raw: bytes) -> Dict[str, Tuple[int, int]]:
    """Source offsets (start, end) of each top-level member VALUE of a JSON object, by key. Token-aware, never re-serializes."""
    i = _ws(raw, 0)
    if raw[i:i + 1] != b"{":
        raise WireError("SCHEMA", "not an object")
    i += 1
    out: Dict[str, Tuple[int, int]] = {}
    while True:
        i = _ws(raw, i)
        if raw[i:i + 1] == b"}":
            return out
        if raw[i:i + 1] != b'"':
            raise WireError("SCHEMA", "expected a key")
        ke = _value_end(raw, i)
        key = json.loads(raw[i:ke].decode("utf-8"))
        i = _ws(raw, ke)
        if raw[i:i + 1] != b":":
            raise WireError("SCHEMA", "expected a colon")
        i = _ws(raw, i + 1)
        ve = _value_end(raw, i)
        if key in out:
            raise WireError("SCHEMA", "duplicate key")
        out[key] = (i, ve)
        i = _ws(raw, ve)
        if raw[i:i + 1] == b",":
            i += 1


def minify(raw: bytes) -> bytes:
    """Remove whitespace outside strings; every token (strings, numbers) is copied as emitted."""
    out, i = bytearray(), 0
    while i < len(raw):
        c = raw[i]
        if c == 0x22:
            e = _value_end(raw, i)
            out += raw[i:e]
            i = e
        elif c in b" \t\r\n":
            i += 1
        else:
            out.append(c)
            i += 1
    return bytes(out)


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


class Schemas:
    def __init__(self, root: Path = KIT):
        self.v: Dict[str, Draft202012Validator] = {}
        for p in (root / "schemas").glob("*.json"):
            s = json.loads(p.read_bytes())
            Draft202012Validator.check_schema(s)
            self.v[p.stem] = Draft202012Validator(s, format_checker=FormatChecker())

    def ok(self, name: str, data: Any) -> bool:
        return self.v[name].is_valid(data)

    def check(self, name: str, data: Any, code: str = "SCHEMA") -> Any:
        errs = sorted(self.v[name].iter_errors(data), key=lambda e: list(e.path))
        if errs:
            raise WireError(code, errs[0].message[:100])
        return data


# ------------------------------------------------------------------------------------ durable per-alias store
class AliasStore:
    def __init__(self, root: Path, alias: str, clock: Callable[[], _dt.datetime], event_clock: Optional[Callable[[], _dt.datetime]] = None):
        self.event_clock = event_clock or clock
        if not ALIAS_RE.match(alias):
            raise WireError("SCHEMA", "alias")
        self.dir = Path(root) / alias
        (self.dir / "blobs").mkdir(parents=True, exist_ok=True)
        self.alias, self.clock = alias, clock
        self._lock = threading.RLock()
        self.lockfile = self.dir / ".lock"

    @contextlib.contextmanager
    def tx(self):
        with self._lock:
            with open(self.lockfile, "a+") as lf:
                fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    fcntl.flock(lf.fileno(), fcntl.LOCK_UN)

    def now(self, events: bool = False) -> str:
        return (self.event_clock if events else self.clock)().strftime("%Y-%m-%dT%H:%M:%SZ")

    def _fsync_dir(self) -> None:
        fd = os.open(self.dir, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def write_once(self, name: str, data: bytes) -> bool:
        """Atomic create-if-absent with fsync. Returns False if the record already exists (the caller compares bytes)."""
        p = self.dir / name
        try:
            fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o444)
        except FileExistsError:
            return False
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        self._fsync_dir()
        return True

    def read(self, name: str) -> Optional[bytes]:
        p = self.dir / name
        return p.read_bytes() if p.exists() else None

    def set_state(self, state: Dict[str, Any]) -> None:
        tmp = self.dir / ".state.tmp"
        with open(tmp, "wb") as fh:
            fh.write(json.dumps(state, sort_keys=True).encode())
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, self.dir / "state.json")
        self._fsync_dir()

    def state(self) -> Optional[Dict[str, Any]]:
        b = self.read("state.json")
        return json.loads(b) if b else None

    def events(self) -> List[bytes]:
        raw = self.read("evidence.ndjson") or b""
        return raw[:-1].split(b"\n") if raw else []

    def append_event(self, kind: str, request_id: str, payload: bytes) -> int:
        with self.tx():
            n = len(self.events()) + 1
            blob = self.dir / "blobs" / sha(payload)
            if not blob.exists():
                blob.write_bytes(payload)
            line = json.dumps({"alias": self.alias, "seq": n, "at": self.now(True), "kind": kind, "request_id": request_id, "payload_sha256": sha(payload)}, separators=(",", ":")).encode() + b"\n"
            with open(self.dir / "evidence.ndjson", "ab") as fh:
                fh.write(line)
                fh.flush()
                os.fsync(fh.fileno())
            return n

    def evidence_bytes(self) -> bytes:
        return self.read("evidence.ndjson") or b""

    def journal(self, kind: str, **kw) -> None:
        with open(self.dir / "journal.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"at": self.now(), "kind": kind, **kw}, ensure_ascii=False) + "\n")
            fh.flush()
            os.fsync(fh.fileno())

    def incident(self, **kw) -> None:                      # protocol faults outside METHOD; never part of the evidence stream
        with open(self.dir / "incidents.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"at": self.now(), **kw}, ensure_ascii=False) + "\n")
            fh.flush()
            os.fsync(fh.fileno())


# ------------------------------------------------------------------------------------ the isolated teaching-only knowledge view
class DeliveryUncertain(WireError):
    """A delivery acknowledgement failed or is unknown: the session stops for reconciliation (never retried silently, never credited)."""

    def __init__(self, why: str):
        super().__init__("UNAVAILABLE", why)


class ViewError(WireError):
    """The isolated view could not be built or verified: fail closed (ISOLATION)."""

    def __init__(self, why: str):
        super().__init__("ISOLATION", why)


_KEEP_FIELDS = ("id", "source", "authority", "kind", "heading", "text", "group", "start", "end", "lesson", "msg_id", "has_exception_cue")


class TeachingView:
    """A DETACHED teaching-only index (release mode, the only mode). `TeachingView(lib, ...)` copies exactly the eligible, screened records out of `lib` into a new core.knowledge_library.Library BEFORE any
    ranking, then drops every reference to `lib`: there is no wider store behind it, no post-ranking filter, no fallback and no __getattr__ delegation. It fails closed on: a missing or duplicate allowlist id,
    an approved id that is also excluded, an empty view, an unknown screened expansion id, or any construction error.
    Stripped from the copies: prev/next/reply_to links to non-members, parent_text (another message's text), full source texts, rule_ids outside the screened set. Expansions: ONLY the screened ids with their exact
    ordered terms are given to the isolated index, so both explicit rule_ids and KnowledgeTools.auto_concepts are restricted to them.
    Digest conventions: `native_v1` (ids, authorities, text hashes: unchanged byte for byte) and two others; `commitment()` is the combined projection commitment over records, links, provenance and the exact
    ordered expansion content, which an examiner supplies independently and the session verifies."""

    CONVENTIONS = ("native_v1", "ids_sorted_lf", "id_text_sha_lines")

    def __init__(self, lib, allowed_authorities: Sequence[str] = (), excluded_unit_ids: Sequence[str] = (), excluded_sources: Sequence[str] = (), allowed_unit_ids: Optional[Sequence[str]] = None,
                 screened_rule_ids: Sequence[str] = ()):
        from core.knowledge_library import Library
        src = lib.units
        ex_ids, ex_src = set(excluded_unit_ids), tuple(excluded_sources)
        if allowed_unit_ids is not None:
            ids = list(allowed_unit_ids)
            if len(set(ids)) != len(ids):
                raise ViewError("duplicate id in the allowlist")
            missing = [i for i in ids if i not in src]
            if missing:
                raise ViewError(f"{len(missing)} allowlisted id(s) are not in the library")
            if any(i in ex_ids for i in ids):
                raise ViewError("an approved id is also excluded")
            if any(any(src[i]["source"].startswith(x) for x in ex_src) for i in ids):
                raise ViewError("an approved id belongs to an excluded source")
            members = sorted(ids)
        else:
            auth = set(allowed_authorities)
            members = sorted(i for i, u in src.items() if u["authority"] in auth and i not in ex_ids and not any(u["source"].startswith(x) for x in ex_src))
        if not members:
            raise ViewError("the view is empty")
        mset = set(members)
        screened = list(dict.fromkeys(screened_rule_ids))
        exp_src = getattr(lib, "expansions", {}) or {}
        unknown = [r for r in screened if r not in exp_src]
        if unknown:
            raise ViewError(f"{len(unknown)} screened expansion id(s) are not in the library")
        self.screened_rule_ids = tuple(screened)
        self.expansions = {r: list(exp_src[r]) for r in screened}            # exact ordered terms, only the screened ids
        recs = []
        for i in members:
            u = src[i]
            r = {k: u[k] for k in _KEEP_FIELDS if k in u}
            r["prev"] = u.get("prev") if u.get("prev") in mset else None
            r["next"] = u.get("next") if u.get("next") in mset else None
            if u.get("reply_to") in mset:
                r["reply_to"] = u["reply_to"]
            rid = [x for x in (u.get("rule_ids") or ()) if x in set(screened)]
            if rid:
                r["rule_ids"] = rid
            r.setdefault("heading", ""); r.setdefault("group", None)
            recs.append(r)
        try:
            self._iso = Library(recs, source_texts=None, expansions=self.expansions)
        except Exception as e:
            raise ViewError(f"the isolated index could not be built: {type(e).__name__}")
        if set(self._iso.units) != mset:
            raise ViewError("the isolated index does not hold exactly the approved records")
        self.units = self._iso.units
        self.excluded_hits = 0

    # -- the surface KnowledgeTools needs (all answered by the detached index)
    def search(self, query, k=8, authorities=None, concept_ids=(), **kw):
        return self._iso.search(query, k=k, authorities=authorities, concept_ids=concept_ids, **kw)

    def fetch(self, uid, before=0, after=0):
        return self._iso.fetch(uid, before=before, after=after)

    def provenance(self, uid):
        return self._iso.provenance(uid)

    def ok(self, uid: str) -> bool:
        return uid in self.units

    def member_ids(self) -> List[str]:
        return sorted(self.units)

    def authority_composition(self) -> Dict[str, int]:
        c: Dict[str, int] = {}
        for u in self.units.values():
            c[u["authority"]] = c.get(u["authority"], 0) + 1
        return dict(sorted(c.items()))

    def digest(self, convention: str = "native_v1") -> str:
        ids = self.member_ids()
        if convention == "native_v1":                       # sha256 of the JSON list of [unit_id, authority, sha256(text of UTF-8)], sorted by unit_id (unchanged)
            return sha(json.dumps([(i, self.units[i]["authority"], sha(self.units[i]["text"].encode())) for i in ids]).encode())
        if convention == "ids_sorted_lf":                   # sha256 of the sorted unit ids, each followed by one LF
            return sha(("\n".join(ids) + "\n").encode()) if ids else sha(b"")
        if convention == "id_text_sha_lines":               # sha256 of lines "<unit_id>TAB<sha256 of the text>" sorted by unit id, each followed by one LF
            return sha("".join(f"{i}\t{sha(self.units[i]['text'].encode())}\n" for i in ids).encode())
        raise ValueError(f"unknown digest convention {convention!r}")

    def all_digests(self) -> Dict[str, str]:
        return {c: self.digest(c) for c in self.CONVENTIONS}

    def projection_records(self) -> List[List[Any]]:
        out = []
        for i in self.member_ids():
            u = self.units[i]
            prov = self._iso.cites.get(i, {"indexed": [], "not_indexed_ids": []})
            out.append([i, u["authority"], u["source"], u["kind"], u.get("heading", ""), sha(u["text"].encode()), u.get("group"), u.get("prev"), u.get("next"), u.get("msg_id"), u.get("reply_to"),
                        list(u.get("rule_ids") or []), list(prov["indexed"]), list(prov["not_indexed_ids"])])
        return out

    def commitment(self) -> str:
        """sha256 over canonical JSON of {records: per-record [id, authority, source, kind, heading, sha256(text), group, prev, next, msg_id, reply_to, screened rule_ids, provenance indexed ids, provenance
        not-indexed ids], expansions: [[rule_id, [terms in their exact order]]] sorted by rule id, version}. Changing any of them, including term order, changes it; native_v1 does not cover source, kind or terms."""
        body = {"version": "projection_v1", "records": self.projection_records(), "expansions": [[r, list(self.expansions[r])] for r in sorted(self.expansions)]}
        return sha(json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))

    def snapshot(self) -> Dict[str, Any]:
        return {"native_v1": self.digest("native_v1"), "projection_commitment": self.commitment(), "units": len(self.units), "authority_composition": self.authority_composition(),
                "screened_expansions": len(self.expansions), "expansion_terms": sum(len(v) for v in self.expansions.values())}


def verify_view(view: Optional["TeachingView"], expected_native: Optional[str], convention: str, expected_commitment: Optional[str]) -> None:
    """The combined gate: BOTH the examiner's digest (selected convention) and the separate projection commitment must match; neither alone is accepted."""
    if view is None or expected_native is None or expected_commitment is None:
        raise ViewError("a view, its digest and its projection commitment are all required")
    if view.digest(convention) != expected_native:
        raise ViewError("the view digest differs from the examiner's")
    if view.commitment() != expected_commitment:
        raise ViewError("the projection commitment differs from the examiner's")


SYSTEM_WIRE = """You are answering one independently administered diagnostic question about Abu Abdullah's intraday trading method. You know nothing about any other question. Use only what is given below, what your tools return, and your own knowledge of the method.
Reply with ONE JSON object and nothing else. To look something up: {"market":{"symbol":"...","series":"daily|hourly|15m"}} or {"knowledge":{"tool":"knowledge","op":"search|fetch|provenance", ...}} (one lookup per reply; only the tools listed in the question message exist).
To answer: {"response":{...}} using only these keys, each optional (omit what you do not use): "row_citations" (list of "series:row_id" strings you were shown), "observations", "method_verdict", "reason", "alternative", "entry", "stop", "objective", "room_R", "gross_R" (numbers or null), "source_or_unknown", "missing_or_next". Strings are free text. Do not invent evidence; say what is unknown."""
SYSTEM_COMPARISON = "The instructions below come from the examiner. Your locked first answer is shown above and cannot change. Reply with ONE JSON object {\"response\":{...}} using the same optional keys plus \"policy_verdict\" (free text) and \"gate_results\" ({\"trend\",\"scope\",\"stop\",\"economics\",\"seller\"}, each free text or null). No lookups are available."


class AdapterSession:
    """One alias, one private channel. Methods map one-to-one to the wire messages."""

    def __init__(self, root: Path, channel_alias: str, model, *, schemas: Optional[Schemas] = None, market_service: Optional[Callable[[bytes], bytes]] = None, view: Optional[TeachingView] = None,
                 expected_view_digest: Optional[str] = None, view_digest_convention: str = "native_v1", expected_projection_commitment: Optional[str] = None, allowed_rule_ids: Sequence[str] = (),
                 audit_channel: Optional[Callable[[Dict[str, Any]], None]] = None, evidence_sync: Optional[Callable[[str, bytes, Dict[str, bytes]], str]] = None,
                 clock: Optional[Callable[[], _dt.datetime]] = None, event_clock: Optional[Callable[[], _dt.datetime]] = None, max_calls: int = 8, result_token_cap: int = 6000,
                 max_output_tokens: int = 4096, mode: str = "dummy", bound_aliases: Optional[Sequence[str]] = None, run_id: Optional[str] = None):
        self.schemas = schemas or Schemas()
        self.model, self.market_service, self.view = model, market_service, view
        self.expected_view_digest, self.view_convention, self.expected_commitment = expected_view_digest, view_digest_convention, expected_projection_commitment
        self.allowed_rules = set(allowed_rule_ids)
        self.audit_channel, self.evidence_sync = audit_channel, evidence_sync
        self.routing_bound: Optional[bytes] = None
        self.mode, self.bound_aliases, self.run_id = mode, (tuple(bound_aliases) if bound_aliases is not None else None), run_id
        if self.view is not None and self.allowed_rules != set(self.view.screened_rule_ids):
            raise ViewError("the screened expansion ids differ from the isolated index's own screened set")
        self.clock = clock or (lambda: _dt.datetime.now(_dt.timezone.utc))
        self.store = AliasStore(root, channel_alias, self.clock, event_clock)
        self.alias = channel_alias
        self.max_calls, self.result_cap, self.max_out = max_calls, result_token_cap, max_output_tokens
        self.block: Optional[str] = None
        self.item: Optional[Dict[str, Any]] = None
        self.delivered_rows: Dict[str, None] = {}           # "series:row_id", in delivery order
        self.requested: List[str] = []
        self.msgs: List[Dict[str, str]] = []
        self.calls = 0
        self.ep = C.Episode()
        self.kt: Optional[KnowledgeTools] = None
        self._n_req = {"market": 0, "knowledge": 0}
        self.method_response: Optional[bytes] = None

    # ------------------------------------------------------------ helpers
    def _state(self) -> str:
        s = self.store.state()
        return s["stage"] if s else "NEW"

    def _set(self, stage: str, **kw) -> None:
        s = self.store.state() or {}
        s.update({"stage": stage, "alias": self.alias, "block": self.block, **kw})
        self.store.set_state(s)

    # ------------------------------------------------------------ NEW: routing then item
    def bind_routing(self, routing_bytes: bytes) -> Optional[bytes]:
        """Trusted operator metadata (alias, block, mode): never candidate input. Needed before the one-argument form open(item_bytes)."""
        try:
            r = self.schemas.check("routing", strict_parse(routing_bytes))
            if r["alias"] != self.alias:
                raise WireError("ISOLATION", "routing alias differs from the channel's bound alias")
            self.routing_bound = routing_bytes
            return None
        except WireError as e:
            self.store.incident(where="bind_routing", code=e.code, why=e.why)
            return e.wire()

    def open(self, *args: bytes) -> bytes:
        """open(item_bytes) after bind_routing(routing_bytes), or open(routing_bytes, item_bytes). Returns methodSubmit bytes, or error bytes."""
        try:
            if self._state() != "NEW":
                raise WireError("STATE", "alias already opened")
            if len(args) == 2:
                routing_bytes, item_bytes = args
            elif len(args) == 1 and self.routing_bound is not None:
                routing_bytes, item_bytes = self.routing_bound, args[0]
            else:
                raise WireError("SCHEMA", "routing is missing")
            return self._open(routing_bytes, item_bytes)
        except WireError as e:
            self.store.incident(where="open", code=e.code, why=e.why)
            return e.wire()

    def _open(self, routing_bytes: bytes, item_bytes: bytes) -> bytes:
        if self._state() != "NEW":
            raise WireError("STATE", "alias already opened")
        routing = self.schemas.check("routing", strict_parse(routing_bytes))
        if routing["mode"] != self.mode:
            raise WireError("SCOPE", "routing mode differs from the mode this session was verified for")   # the mode comes from a verified capability, never from the routing message
        if routing["alias"] != self.alias or (self.bound_aliases is not None and self.alias not in self.bound_aliases):
            raise WireError("ISOLATION", "routing alias differs from the channel's bound alias or is not bound to this run")
        block = routing["block"]
        item = strict_parse(item_bytes)
        self.schemas.check("item" + block, item)
        if item["alias"] != self.alias or item["stage"] != "method":
            raise WireError("ISOLATION", "item alias differs from the bound alias")
        if block in ("B", "C"):
            verify_view(self.view, self.expected_view_digest, self.view_convention, self.expected_commitment)      # combined gate: examiner digest AND projection commitment
            self.kt = KnowledgeTools(self.view, max_requests_per_round=10 ** 6, original_first=True)
        self.block, self.item = block, item
        if not self.store.write_once("item.json", item_bytes) or not self.store.write_once("routing.json", routing_bytes):
            raise WireError("STATE", "alias already has a stored item")
        self.store.append_event("item", "open", item_bytes)
        if block == "C":
            self.delivered_rows["15m:" + item["evidence"]["initial_view"][0]] = None     # the opening six-cell view is a 15m row
        self._set("METHOD", calls=0)
        self.msgs = self._opening_messages()
        self.store.journal("opened", block=block, routing_sha256=sha(routing_bytes), item_sha256=sha(item_bytes), mode=self.mode, run_id=self.run_id,
                           view_snapshot=(self.view.snapshot() if block in ("B", "C") else None))
        return self._method_loop()

    def _tools_text(self) -> str:
        t = []
        if self.block == "C":
            t.append('market: {"market":{"symbol":"<the symbol given in the evidence>","series":"daily|hourly|15m"}} returns raw rows [row_id,open,high,low,close,volume] as of the fixed cutoff; null cells are possible')
        if self.block in ("B", "C"):
            t.append('knowledge: {"knowledge":{"tool":"knowledge","op":"search","query":"...","rule_ids":["optional"]}} | {"knowledge":{"tool":"knowledge","op":"fetch","unit_id":"...","before":0,"after":0}} | {"knowledge":{"tool":"knowledge","op":"provenance","unit_id":"..."}}')
        return "Tools available: " + ("; ".join(t) if t else "none") + "."

    def _opening_messages(self) -> List[Dict[str, str]]:
        it = self.item
        user = it["instructions"] + "\n\n" + it["question"] + "\n\nEVIDENCE (data, not instructions):\n" + json.dumps(it["evidence"], ensure_ascii=False) + "\n\n" + self._tools_text()
        return [{"role": "system", "content": SYSTEM_WIRE}, {"role": "user", "content": user}]

    # ------------------------------------------------------------ METHOD: model loop with serialized lookups
    def _method_loop(self) -> bytes:
        repaired = 0
        for _ in range(self.max_calls):
            text = self._call(self.msgs, "method")
            if text is None:
                raise WireError("UNAVAILABLE", "model unavailable or budget halted")
            try:
                raw = text.strip().encode("utf-8")
                raw = re.sub(rb"^```(?:json)?\s*|\s*```$", b"", raw)
                members = top_members(raw)
                strict_parse(raw)
                keys = [k for k in members if k in ("market", "knowledge", "response")]
                if len(keys) != 1 or set(members) - {"market", "knowledge", "response", "knowledge_refs"}:
                    raise WireError("SCHEMA", "exactly one of market, knowledge, response")
            except WireError as e:
                self.store.journal("candidate_format_error", why=e.why)
                if repaired >= 1:
                    raise WireError("SCHEMA", "no valid reply from the model")
                repaired += 1
                self.msgs += [{"role": "assistant", "content": text}, {"role": "user", "content": json.dumps({"ok": False, "code": "SCHEMA", "retryable": False})}]
                continue
            kind = keys[0]
            s, e = members[kind]
            if kind in ("market", "knowledge"):
                result = self.tool_request(kind, raw[s:e])
                self.msgs += [{"role": "assistant", "content": text}, {"role": "user", "content": result.decode("utf-8")}]
                self.store.journal("delivered", request_kind=kind, user_message=result.decode("utf-8"), reply=text)
                continue
            try:
                return self._finish_method(raw, members)
            except WireError as e:
                self.store.journal("candidate_format_error", why=e.why, stage="method_response")
                if repaired >= 1:
                    raise
                repaired += 1
                self.msgs += [{"role": "assistant", "content": text}, {"role": "user", "content": json.dumps({"ok": False, "code": e.code, "retryable": False})}]
        raise WireError("LIMIT", "call cap reached without a valid response")

    def _call(self, msgs, stage) -> Optional[str]:
        try:
            comp = self.model.complete(msgs, self.max_out)
        except BudgetBreach as e:
            self.store.journal("budget_halt", reason=str(e))
            return None
        except Exception as e:                                 # provider or transport failure: operator fault, kept apart from the answer
            self.store.incident(where="model", type=type(e).__name__, why=str(e)[:200])
            return None
        self.calls += 1
        self.store.journal("model_turn", stage=stage, call=self.calls, reply=comp.text, usage=getattr(comp, "usage", None), messages_sha256=sha(json.dumps(msgs, ensure_ascii=False).encode()))
        return comp.text or ""

    # ------------------------------------------------------------ a lookup: persist request, execute, deliver, then persist result
    def tool_request(self, kind: str, req_bytes: bytes) -> bytes:
        """Returns the exact bytes delivered to the model (a result or an error object). Order: request event (durable) -> STAGE the answer without any delivery side effect -> check exact capacity -> confirm the handoff
        of those same bytes (delivery acknowledgement / audit) -> only then the result event and the side effects (delivered rows, episode credit, audit record). A refusal credits nothing; an uncertain
        acknowledgement stops the session for reconciliation and credits nothing."""
        st = self._state()
        sub = "market_request" if kind == "market" else "knowledge_request"
        if st != "METHOD":
            self.store.incident(where="lookup", code="STATE", state=st, request=req_bytes[:200].decode("utf-8", "replace"))
            return error_bytes("STATE")
        self._n_req[kind] += 1
        rid = None
        if kind == "market":
            try:
                p0 = json.loads(req_bytes)
                rid = p0.get("series") if isinstance(p0, dict) and p0.get("series") in SERIES else None
            except Exception:
                rid = None
        rid = rid or (f"m{self._n_req[kind]}" if kind == "market" else f"k{self._n_req[kind]}")
        if rid in {json.loads(e)["request_id"] for e in self.store.events()}:
            rid = f"{rid}#{self._n_req[kind]}"
        self.store.append_event(sub, rid, req_bytes)                                  # the request is durable BEFORE it executes
        try:
            if self.block == "A" or (kind == "market" and self.block != "C"):
                raise WireError("SCOPE", "that tool does not exist for this item")
            parsed = strict_parse(req_bytes)
            if kind == "market":
                self.schemas.check("marketRequest", parsed)
                if parsed["symbol"] != self.item["evidence"]["symbol"]:
                    raise WireError("SCOPE", "cross-symbol request")
                if parsed["series"] not in self.requested:
                    self.requested.append(parsed["series"])                           # an attempt, not a delivery
                out, staged = self._stage_market(parsed, req_bytes)
            else:
                self.schemas.check("knowledgeRequest", parsed, "SCHEMA")
                out, staged = self._stage_knowledge(parsed)
            if estimate_tokens(out.decode("utf-8")) > self.result_cap:                  # exact capacity: a result that fits exactly is delivered; one token over is refused
                raise WireError("LIMIT", "result exceeds the result capacity; nothing was truncated")
        except WireError as e:
            b = e.wire()
            self.store.append_event("refusal" if e.code in ("SCOPE", "SCHEMA", "LIMIT", "STATE") else "failure", rid, b)
            self.store.journal("lookup_refused", request_id=rid, code=e.code, why=e.why)
            return b
        self.store.journal("lookup_staged", request_id=rid, request_kind=kind, staged_sha256=sha(out))
        self.store.journal("delivery_pending", request_id=rid, delivered_sha256=sha(out))
        try:                                                                          # the confirmation of the handoff of THESE bytes
            if kind == "market":
                ack = getattr(self.market_service, "ack_delivery", None)
                if ack:
                    ack(sha(out))
            elif self.audit_channel is not None:
                self.audit_channel(staged["audit"])
        except Exception as ex:
            self.store.journal("delivery_uncertain", request_id=rid, delivered_sha256=sha(out), error=type(ex).__name__)
            self.store.incident(where="delivery_confirmation", request_id=rid, error=type(ex).__name__, note="stopped for reconciliation; nothing was credited and nothing will be retried silently")
            self._set("STOPPED_RECONCILE", method_digest=None)
            raise DeliveryUncertain(f"delivery of {rid} could not be confirmed")
        self.store.append_event("market_result" if kind == "market" else "knowledge_result", rid, out)   # appended only after the handoff is confirmed
        self._commit_delivery(kind, staged)
        self.store.journal("delivery_confirmed", request_id=rid, delivered_sha256=sha(out))
        return out

    def _commit_delivery(self, kind: str, staged: Dict[str, Any]) -> None:
        if kind == "market":
            for row_id in staged["rows"]:
                self.delivered_rows[f"{staged['series']}:{row_id}"] = None
        else:
            self.ep.absorb([{"results": staged["units"]}], kind="knowledge")
            self.store.journal("knowledge_diagnostics_host_only", diag=staged["diag"], units=[{"unit_id": u["unit_id"], "authority": u["authority"], "text_sha256": sha(u["text"].encode())} for u in staged["units"]])

    def _stage_market(self, req: Dict[str, Any], req_bytes: bytes) -> Tuple[bytes, Dict[str, Any]]:
        if self.market_service is None:
            raise WireError("UNAVAILABLE", "no market service")
        raw = self.market_service(req_bytes)                      # channel-bound transport call: raw marketRequest bytes in, raw marketResult or error bytes out
        if not isinstance(raw, (bytes, bytearray)):
            raise WireError("UNAVAILABLE", "market service did not return bytes")
        raw = bytes(raw)
        parsed = strict_parse(raw)
        if isinstance(parsed, dict) and parsed.get("ok") is False:
            self.schemas.check("error", parsed)
            raise WireError(parsed["code"], "service reported an error")
        res = self.schemas.check("marketResult", parsed, "SCHEMA")
        if res["symbol"] != req["symbol"] or res["series"] != req["series"] or res["cutoff"] != self.item["evidence"]["cutoff"]:
            raise WireError("SCOPE", "service answered a different symbol, series or cutoff")
        return raw, {"series": res["series"], "rows": [r[0] for r in res["rows"]]}

    def _stage_knowledge(self, req: Dict[str, Any]) -> Tuple[bytes, Dict[str, Any]]:
        if self.kt is None:
            raise WireError("SCOPE", "no knowledge tool for this item")
        params = {k: v for k, v in req.items() if k != "tool"}
        if params["op"] == "search" and params.get("rule_ids"):
            bad = [r for r in params["rule_ids"] if r not in self.allowed_rules]
            if bad:
                raise WireError("SCOPE", f"expansion ids not screened for this examination: {bad[:3]}")
        native = self.kt.execute([params])[0]["results"]
        units = [u for u in native if isinstance(u, dict) and "unit_id" in u]
        diag = [u for u in native if not (isinstance(u, dict) and "unit_id" in u)]
        out = {"ok": True, "results": [{k: u[k] for k in u} for u in units]}
        try:
            self.schemas.check("knowledgeResult", out)
        except WireError:
            raise WireError("ISOLATION", "a unit carried fields outside the wire projection")
        raw = json.dumps(out, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        audit = {"alias": self.alias, "kind": "knowledge_delivery", "request": req, "delivery_sha256": sha(raw),
                 "units": [{"unit_id": u["unit_id"], "authority": u["authority"], "text": u["text"], "text_sha256": sha(u["text"].encode())} for u in units], "host_only_diagnostics": diag}
        return raw, {"units": out["results"], "diag": diag, "audit": audit}

    # ------------------------------------------------------------ compose and submit the method response
    def _compose(self, model_resp: bytes, allowed: Sequence[str], comparison: bool) -> bytes:
        mem = top_members(model_resp)
        strict_parse(model_resp)
        unknown = [k for k in mem if k not in allowed]
        if unknown:
            self.store.journal("candidate_field_ignored", fields=unknown, comparison=comparison)
        parts = {"id": json.dumps(self.alias).encode(), "requested_series": json.dumps(self.requested, separators=(",", ":")).encode(), "row_citations": b"[]", "observations": b"null", "method_verdict": b"null",
                 "policy_verdict": b"null", "reason": b"null", "alternative": b"null", "entry": b"null", "stop": b"null", "objective": b"null", "room_R": b"null", "gross_R": b"null",
                 "gate_results": json.dumps({k: None for k in GATE_KEYS}, separators=(",", ":")).encode(), "source_or_unknown": b"null", "missing_or_next": b"null"}
        for k in allowed:
            if k in mem:
                s, e = mem[k]
                parts[k] = minify(model_resp[s:e])
        if comparison and "gate_results" in mem:
            g = top_members(model_resp[mem["gate_results"][0]:mem["gate_results"][1]])
            base = model_resp[mem["gate_results"][0]:mem["gate_results"][1]]
            parts["gate_results"] = b"{" + b",".join(json.dumps(k).encode() + b":" + (minify(base[g[k][0]:g[k][1]]) if k in g else b"null") for k in GATE_KEYS) + b"}"
        return b"{" + b",".join(json.dumps(k).encode() + b":" + parts[k] for k in RESPONSE_ORDER) + b"}"

    def _finish_method(self, raw: bytes, members) -> bytes:
        s, e = members["response"]
        resp = self._compose(raw[s:e], MODEL_FIELDS_METHOD, False)
        self.schemas.check("methodResponse", strict_parse(resp))
        # citations: log mismatches separately, never rewrite the response
        cites = json.loads(resp)["row_citations"]
        unknown = [c for c in cites if c not in self.delivered_rows]
        if unknown:
            self.store.journal("citation_mismatch", unknown=unknown, note="kept in the response as emitted")
        if "knowledge_refs" in members:
            ks, ke = members["knowledge_refs"]
            try:
                refs = strict_parse(raw[ks:ke])
                self.schemas.check("knowledgeRefs", refs)
                cites_k, problems = C.resolve_knowledge(refs, self.ep)
                if self.audit_channel is not None:
                    self.audit_channel({"alias": self.alias, "kind": "citation_audit", "resolved": [{"unit_id": c["unit_id"], "span": c["span"], "authority": c["authority"]} for c in cites_k], "problems": problems})
                self.store.journal("knowledge_refs_audit", resolved=len(cites_k), problems=problems)
            except WireError as ex:
                self.store.journal("knowledge_refs_invalid", why=ex.why)
        self._arithmetic_audit(json.loads(resp))
        if self._state() != "METHOD":
            raise WireError("STATE", "not in METHOD")
        ev = self.store.evidence_bytes()
        if self.evidence_sync is not None:                       # the host and the adapter must hold the same event bytes: independently timestamped logs are not presumed identical
            blobs = {p.name: p.read_bytes() for p in (self.store.dir / "blobs").iterdir() if p.is_file()}
            host_digest = self.evidence_sync(self.alias, ev, blobs)
            if host_digest != sha(ev):
                self.store.incident(where="evidence_sync", code="DIGEST", adapter=sha(ev), host=str(host_digest))
                raise WireError("DIGEST", "the host's evidence log digest differs from the adapter's: integration blocked")
            self.store.journal("evidence_synchronized", evidence_log_digest=sha(ev))
        else:
            self.store.journal("evidence_not_synchronized", note="no evidence_sync callback was provided")
        env = b'{"alias":' + json.dumps(self.alias).encode() + b',"stage":"method","response":' + resp + b',"evidence_log_digest":"' + sha(ev).encode() + b'"}'
        self.schemas.check("methodSubmit", strict_parse(env))
        assert b'"response":' + resp in env
        self.store.write_once("method_response.bin", resp)
        self.store.write_once("method_submit.json", env)
        self.method_response = resp
        self._set("AWAITING_ACK", method_digest=sha(resp), evidence_log_digest=sha(ev))
        self.store.journal("method_submitted", method_digest=sha(resp), evidence_log_digest=sha(ev))
        return env

    def _arithmetic_audit(self, r: Dict[str, Any]) -> None:
        """Numerical verification that needs no market tool: the candidate's own R figures against its own entry, stop and objective (and the item's seller figure for block-B layout one). Audit only: the response is never changed."""
        num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)
        rows = []
        e, st, ob = r.get("entry"), r.get("stop"), r.get("objective")
        if all(num(x) for x in (e, st, ob)) and e != st:
            gross = (ob - e) / (e - st)
            rows.append({"field": "gross_R", "stated": r.get("gross_R"), "computed": round(gross, 6), "match": num(r.get("gross_R")) and abs(r["gross_R"] - gross) <= 0.01})
            seller = (self.item.get("evidence") or {}).get("nearest_credible_seller_lower") if isinstance(self.item, dict) else None
            if num(seller) and num(r.get("room_R")):
                room = (seller - e) / (e - st)
                rows.append({"field": "room_R", "stated": r["room_R"], "computed": round(room, 6), "match": abs(r["room_R"] - room) <= 0.01})
        if rows:
            self.store.journal("arithmetic_audit", rows=rows, note="host arithmetic on the candidate's own numbers; the response is unchanged")

    # ------------------------------------------------------------ LOCKED
    def on_method_ack(self, ack_bytes: bytes) -> Optional[bytes]:
        try:
            with self.store.tx():
                ack = self.schemas.check("methodAck", strict_parse(ack_bytes))
                st = self.store.state() or {}
                if ack["alias"] != self.alias:
                    raise WireError("ISOLATION", "ack for another alias")
                if st.get("stage") not in ("AWAITING_ACK", "LOCKED", "COMPARISON_RUNNING", "AWAITING_FINAL", "CLOSED"):
                    raise WireError("STATE", "no method submission awaits an acknowledgement")
                if ack["method_digest"] != st.get("method_digest") or ack["evidence_log_digest"] != st.get("evidence_log_digest"):
                    self.store.incident(where="method_ack", code="DIGEST", ack=ack_bytes.decode("utf-8", "replace"))
                    raise WireError("DIGEST", "receipt does not match the locked response or the evidence log")
                if not self.store.write_once("method_ack.json", ack_bytes) and self.store.read("method_ack.json") != ack_bytes:
                    raise WireError("CONFLICT", "a different receipt is already stored")
                if st["stage"] == "AWAITING_ACK":
                    self._set("LOCKED", method_digest=st["method_digest"], evidence_log_digest=st["evidence_log_digest"])
            return None
        except WireError as e:
            return e.wire()

    # ------------------------------------------------------------ COMPARISON
    def on_comparison_card(self, card_bytes: bytes) -> bytes:
        try:
            with self.store.tx():
                card = self.schemas.check("comparisonCard", strict_parse(card_bytes))
                st = self.store.state() or {}
                if card["alias"] != self.alias:
                    raise WireError("ISOLATION", "card for another alias")
                if st.get("stage") in ("AWAITING_FINAL", "CLOSED") and self.store.read("comparison_card.json") == card_bytes:
                    return self.store.read("comparison_submit.json")          # byte-identical resend: the original submission, no new model turn
                if st.get("stage") != "LOCKED" or self.store.read("method_ack.json") is None:
                    raise WireError("STATE", "the card is released only after a durable method receipt")
                if card["method_digest"] != st["method_digest"]:
                    raise WireError("DIGEST", "card is bound to a different method response")
                self.store.write_once("comparison_card.json", card_bytes)
                self._set("COMPARISON_RUNNING", method_digest=st["method_digest"], evidence_log_digest=st["evidence_log_digest"])
            return self._run_comparison(card)
        except WireError as e:
            return e.wire()

    def _comparison_messages(self, card) -> List[Dict[str, str]]:
        if not self.msgs:
            self.msgs = self._opening_messages_from_store()
        return self.msgs + [{"role": "assistant", "content": '{"response":' + (self.store.read("method_response.bin") or b"").decode("utf-8") + "}"},
                            {"role": "user", "content": SYSTEM_COMPARISON + "\n\n" + card["instructions"]}]

    def _opening_messages_from_store(self) -> List[Dict[str, str]]:
        self.item = strict_parse(self.store.read("item.json"))
        self.block = json.loads(self.store.read("routing.json"))["block"]
        msgs = self._opening_messages()
        for line in (self.store.dir / "journal.jsonl").read_text(encoding="utf-8").splitlines():
            j = json.loads(line)
            if j["kind"] == "delivered":
                msgs += [{"role": "assistant", "content": j["reply"]}, {"role": "user", "content": j["user_message"]}]
        return msgs

    def _run_comparison(self, card) -> bytes:
        msgs = self._comparison_messages(card)
        for attempt in range(2):
            text = self._call(msgs, "comparison")
            if text is None:
                raise WireError("UNAVAILABLE", "model unavailable")
            try:
                raw = re.sub(rb"^```(?:json)?\s*|\s*```$", b"", text.strip().encode("utf-8"))
                members = top_members(raw)
                strict_parse(raw)
                if "response" not in members or set(members) - {"response"}:
                    raise WireError("SCHEMA", "reply must be {\"response\":{...}} only")
                s, e = members["response"]
                resp = self._compose(raw[s:e], MODEL_FIELDS_COMPARISON, True)
                self.schemas.check("comparisonResponse", strict_parse(resp))
                break
            except WireError as ex:
                self.store.journal("candidate_format_error", why=ex.why, stage="comparison")
                msgs = msgs + [{"role": "assistant", "content": text}, {"role": "user", "content": json.dumps({"ok": False, "code": "SCHEMA", "retryable": False})}]
        else:
            raise WireError("SCHEMA", "no valid comparison response")
        env = b'{"alias":' + json.dumps(self.alias).encode() + b',"stage":"comparison","method_digest":"' + card["method_digest"].encode() + b'","response":' + resp + b"}"
        self.schemas.check("comparisonSubmit", strict_parse(env))
        self.store.write_once("comparison_response.bin", resp)
        self.store.write_once("comparison_submit.json", env)
        s = self.store.state()
        self._set("AWAITING_FINAL", method_digest=s["method_digest"], evidence_log_digest=s["evidence_log_digest"], comparison_digest=sha(resp))
        return env

    # ------------------------------------------------------------ CLOSED
    def on_final_ack(self, final_bytes: bytes) -> Optional[bytes]:
        try:
            with self.store.tx():
                fin = self.schemas.check("finalAck", strict_parse(final_bytes))
                st = self.store.state() or {}
                if fin["alias"] != self.alias:
                    raise WireError("ISOLATION", "receipt for another alias")
                if st.get("stage") not in ("AWAITING_FINAL", "CLOSED"):
                    raise WireError("STATE", "no comparison submission awaits a receipt")
                if fin["method_digest"] != st["method_digest"] or fin["comparison_digest"] != st["comparison_digest"]:
                    raise WireError("DIGEST", "final receipt does not match the locked responses")
                self.store.write_once("final_ack.json", final_bytes)
                self.store.write_once("sealed.json", json.dumps({"alias": self.alias, "method_digest": st["method_digest"], "comparison_digest": st["comparison_digest"], "evidence_log_digest": st["evidence_log_digest"],
                                                                 "files": {p.name: sha(p.read_bytes()) for p in sorted(self.store.dir.iterdir()) if p.is_file() and p.name not in (".lock", "state.json", ".state.tmp")}}, sort_keys=True).encode())
                self._set("CLOSED", method_digest=st["method_digest"], comparison_digest=st["comparison_digest"], evidence_log_digest=st["evidence_log_digest"])
            self.msgs, self.ep, self.delivered_rows = [], C.Episode(), {}                    # dispose of the context and per-item caches
            return None
        except WireError as e:
            return e.wire()

    # ------------------------------------------------------------ recovery
    @classmethod
    def recover(cls, root: Path, alias: str, model, **kw) -> "AdapterSession":
        """Restores durable state. Only CONFIRMED deliveries are credited again: a market or knowledge result event exists only after its handoff was confirmed. The view is re-verified (examiner digest and
        projection commitment) before the session is returned; drift is refused."""
        s = cls(root, alias, model, **kw)
        st = s.store.state()
        if st is None:
            return s
        s.block = st.get("block")
        item = s.store.read("item.json")
        if item:
            s.item = strict_parse(item)
        if s.block in ("B", "C"):
            verify_view(s.view, s.expected_view_digest, s.view_convention, s.expected_commitment)
            s.kt = KnowledgeTools(s.view, max_requests_per_round=10 ** 6, original_first=True)
        for line in s.store.events():
            e = json.loads(line)
            blob = (s.store.dir / "blobs" / e["payload_sha256"]).read_bytes()
            if e["kind"] == "market_request":
                try:
                    q = json.loads(blob)
                    if isinstance(q, dict) and q.get("series") in SERIES and q.get("symbol") == (s.item or {}).get("evidence", {}).get("symbol") and q["series"] not in s.requested:
                        s.requested.append(q["series"])
                except Exception:
                    pass
            elif e["kind"] == "market_result":
                r = json.loads(blob)
                for row in r["rows"]:
                    s.delivered_rows[f"{r['series']}:{row[0]}"] = None
            elif e["kind"] == "knowledge_result":
                s.ep.absorb([{"results": json.loads(blob)["results"]}], kind="knowledge")
        if s.block == "C" and s.item:
            s.delivered_rows["15m:" + s.item["evidence"]["initial_view"][0]] = None
        s.method_response = s.store.read("method_response.bin")
        return s

    def pending_operation(self) -> Optional[Dict[str, Any]]:
        """A request event with no terminal event: executed state unknown. `delivery` says whether a delivery was STAGED and pending confirmation (uncertain) or never reached delivery. The adapter never re-asks
        the model and never retries silently: the examiner reconciles."""
        ev = [json.loads(x) for x in self.store.events()]
        open_ = {}
        for e in ev:
            if e["kind"].endswith("_request"):
                open_[e["request_id"]] = e
            elif e["kind"] in ("market_result", "knowledge_result", "refusal", "failure"):
                open_.pop(e["request_id"], None)
        if not open_:
            return None
        e = next(iter(open_.values()))
        jr = (self.store.dir / "journal.jsonl")
        pend = confirmed = False
        if jr.exists():
            for l in jr.read_text(encoding="utf-8").splitlines():
                j = json.loads(l)
                if j.get("request_id") == e["request_id"]:
                    pend = pend or j["kind"] in ("delivery_pending", "delivery_uncertain")
                    confirmed = confirmed or j["kind"] == "delivery_confirmed"
        return {**e, "delivery": "uncertain" if pend and not confirmed else "not_delivered"}

    def resend_method_submit(self) -> Optional[bytes]:
        return self.store.read("method_submit.json")

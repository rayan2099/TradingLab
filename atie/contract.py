"""ATIE agent response contract `atie_v1` (smaller than v3_role_aware) and the host-side resolution of everything derivable.

The MODEL says: what it understands, what it investigated, whether it wants to enter or manage, and WHY, in its own words and Arabic
pre-trade narrative. It cites knowledge by `unit_id` (optionally a character `span` inside that unit) and facts by candle ids it saw.

The HOST derives and never asks for: the decision label, rule roles, status vocabularies, authority labels, source quotations (rendered
from the library), citation rendering, evidence-id formatting, sizing, costs, times and cutoff. The host never fabricates a judgment:
a missing mandatory field turns an ENTER into a recorded refusal, it is not filled in. Parsing is strict (duplicate keys, NaN and
unknown keys fail closed)."""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

from atie.methodology import BULL_PATTERNS, BUYER_ZONES
from core.ai_decision_provider import ROLE_STATUSES, RULE_ROLE_REGISTRY, reject_constant, unique_object

SCHEMA = "atie_v1"
TOP_TOOLS = {"requests"}
TOP_DECISION = {"summary", "focus", "entries", "manage", "uncertainty", "notes_for_next_tick", "observations"}
ENTRY_KEYS = {"symbol", "entry", "stop", "target", "hypothesis", "evidence_ids", "knowledge_refs", "rule_assessments", "pretrade"}
MANAGE_KEYS = {"position_id", "action", "new_stop", "reason"}
MANAGE_ACTIONS = {"HOLD", "EXIT", "TIGHTEN_STOP"}
UNCERTAINTY_KINDS = {"NONE", "MISSING_EVIDENCE", "UNRESOLVED_CONFLICT", "CONFIRMED_NEGATIVE"}
CANDLE_ID = re.compile(r"\b(?:5m|15m|60m):\d{4}-\d{2}-\d{2}T\d{2}:\d{2}\b|\b1d:\d{4}-\d{2}-\d{2}\b|\b1w:\d{4}-\d{2}-\d{2}\b")
FENCE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.S)


# Owner instruction TL-MAC-001 (2026-12-13): no single zone or pattern is exclusive. ENTER needs method.stop and the two owner execution disqualifiers assessed, plus ONE buy zone and ONE bullish
# pattern of the agent's choice from atie/methodology.py, each assessed present and then verified against market data. core/rule_roles.py (the V1 pipelines) is unchanged.
MANDATORY_FOR_ENTER = ("method.stop", "zone.downtrend", "zone.seller")
ALTERNATIVE_IDS = tuple(sorted(set(BUYER_ZONES) | set(BULL_PATTERNS) | {"zone.opposite"}))      # listing one of these as absent says nothing against a different one
POLICY_DISQUALIFIERS = ("zone.downtrend", "zone.seller")                                        # owner execution restrictions, not the teacher's qualification
PRESENT = ("MET", "OBSERVED")


class ContractError(ValueError):
    pass


TRANSPORT_ARTIFACT_KEY, TRANSPORT_ARTIFACT_VALUE = "type", "json_object"


def parse_reply(text: str) -> Tuple[str, Dict[str, Any]]:
    form, obj, _ = parse_reply_ex(text)
    return form, obj


def parse_reply_ex(text: str) -> Tuple[str, Dict[str, Any], List[str]]:
    """Return ('tools'|'decision', obj, notes). Raise ContractError on anything malformed (fail closed).
    The only tolerated deviation is EXACTLY the echo of the provider's response-format setting: a top-level key "type" whose value is exactly the string
    "json_object" (ATIE-001-LIVE-001: 5 of 6 malformed replies). It carries no analysis, is removed and reported in `notes`; the raw reply is kept by the
    caller. Any other unknown key, any other value under "type", or a nested occurrence still fails closed."""
    notes: List[str] = []
    t = (text or "").strip()
    m = FENCE.match(t)
    if m:
        t = m.group(1)
    if not t:
        raise ContractError("empty reply")
    try:
        obj = json.loads(t, object_pairs_hook=unique_object, parse_constant=reject_constant)
    except Exception as e:                                   # duplicate keys, NaN, bad JSON
        raise ContractError(f"unparseable reply: {str(e)[:120]}")
    if not isinstance(obj, dict):
        raise ContractError("reply is not a JSON object")
    if obj.get(TRANSPORT_ARTIFACT_KEY) == TRANSPORT_ARTIFACT_VALUE and isinstance(obj.get(TRANSPORT_ARTIFACT_KEY), str):
        obj = {k: v for k, v in obj.items() if k != TRANSPORT_ARTIFACT_KEY}
        notes.append('removed top-level {"type":"json_object"} (response-format echo)')
    keys = set(obj)
    if "requests" in keys:
        if keys - TOP_TOOLS:
            raise ContractError(f"tool reply has extra keys {sorted(keys - TOP_TOOLS)}; ask or decide, not both")
        if not isinstance(obj["requests"], list) or not obj["requests"]:
            raise ContractError("requests must be a non-empty list")
        return "tools", obj, notes
    if keys - TOP_DECISION:
        raise ContractError(f"unknown keys {sorted(keys - TOP_DECISION)}")
    for k in ("summary",):
        if not isinstance(obj.get(k), str) or not obj[k].strip():
            raise ContractError("summary is required")
    for e in obj.get("entries") or []:
        if not isinstance(e, dict) or set(e) - ENTRY_KEYS:
            raise ContractError(f"entry has unknown keys {sorted(set(e) - ENTRY_KEYS) if isinstance(e, dict) else 'not an object'}")
        for k in ("symbol", "entry", "stop", "target", "hypothesis"):
            if k not in e:
                raise ContractError(f"entry missing {k}")
        for k in ("entry", "stop", "target"):
            if not isinstance(e[k], (int, float)) or isinstance(e[k], bool):
                raise ContractError(f"entry.{k} must be a number")
    if "observations" in obj:
        if not isinstance(obj["observations"], list) or len(obj["observations"]) > 40:
            raise ContractError("observations must be a list of at most 40 items")
    for mg in obj.get("manage") or []:
        if not isinstance(mg, dict) or set(mg) - MANAGE_KEYS or mg.get("action") not in MANAGE_ACTIONS or "position_id" not in mg:
            raise ContractError("manage item malformed (position_id, action in HOLD|EXIT|TIGHTEN_STOP, optional new_stop, reason)")
    u = obj.get("uncertainty")
    if u is not None and (not isinstance(u, dict) or u.get("kind") not in UNCERTAINTY_KINDS):
        raise ContractError("uncertainty.kind must be one of " + "|".join(sorted(UNCERTAINTY_KINDS)))
    return "decision", obj, notes


class Episode:
    """What the model has actually been shown this tick: the only ground for evidence ids and knowledge citations."""

    def __init__(self):
        self.candle_ids: set = set()
        self.candle_ids_by_symbol: Dict[str, set] = {}      # ids shown FOR a symbol (a candle id carries no symbol; the same id exists on every symbol)
        self.event_symbols: Dict[str, str] = {}             # event_id -> symbol of the events delivered or pulled
        self.units: Dict[str, Dict[str, Any]] = {}          # unit_id -> record (exact text as delivered)
        self.retrieved_after_brief: set = set()

    def absorb(self, obj: Any, *, kind: str = "market", symbol: Optional[str] = None) -> None:
        text = json.dumps(obj, ensure_ascii=False)
        ids = CANDLE_ID.findall(text)
        self.candle_ids.update(ids)
        if symbol is not None:
            self.candle_ids_by_symbol.setdefault(symbol, set()).update(ids)
        if kind == "events":
            for e in obj if isinstance(obj, list) else []:
                if isinstance(e, dict) and "event_id" in e and "symbol" in e:
                    self.event_symbols[e["event_id"]] = e["symbol"]
                    self.candle_ids_by_symbol.setdefault(e["symbol"], set()).update(CANDLE_ID.findall(json.dumps(e, ensure_ascii=False)))
        if kind == "knowledge":
            for r in obj if isinstance(obj, list) else [obj]:
                for u in (r.get("results") or []) if isinstance(r, dict) else []:
                    if isinstance(u, dict) and "unit_id" in u and "text" in u:
                        self.units[u["unit_id"]] = u


def resolve_knowledge(refs: Optional[List[Dict[str, Any]]], ep: Episode) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Host rendering. Returns (rendered citations, problems). An id that was neither delivered nor retrieved fails closed; the exact
    passage always comes from the delivered record, never from the model. Semantic support is NOT judged here."""
    out, problems = [], []
    for r in refs or []:
        if not isinstance(r, dict) or "unit_id" not in r or set(r) - {"unit_id", "span", "claim"}:
            problems.append(f"knowledge ref malformed: {r!r}"[:120]); continue
        u = ep.units.get(r["unit_id"])
        if u is None:
            problems.append(f"unit {r['unit_id']} was not delivered or retrieved in this episode"); continue
        text, span_text, span = u["text"], u["text"], None
        sp = r.get("span")
        if sp is not None:
            if not (isinstance(sp, list) and len(sp) == 2 and all(isinstance(i, int) for i in sp) and 0 <= sp[0] < sp[1] <= len(text)):
                problems.append(f"unit {r['unit_id']}: span {sp!r} is outside the unit text (length {len(text)})"); continue
            span, span_text = sp, text[sp[0]:sp[1]]
        out.append({"unit_id": r["unit_id"], "authority": u.get("authority"), "source": u.get("source"), "span": span, "passage": span_text,
                    "claim": r.get("claim"), "mechanical_validity": "VALID_DELIVERED_UNIT", "semantic_support": "UNREVIEWED"})
    return out, problems


def check_assessments(items: Optional[List[Dict[str, Any]]]) -> Tuple[List[Dict[str, Any]], List[str], List[str]]:
    """Host-assigned roles. Returns (rows, blocking_problems, warnings). Unknown rule id or a bad status on a REQUIREMENT/DISQUALIFIER blocks;
    the same slip on an OBSERVATION is a recorded warning (TL-ISSUE-003 semantics)."""
    rows, block, warn = [], [], []
    for it in items or []:
        if not isinstance(it, dict) or set(it) - {"rule_id", "status"}:
            block.append(f"assessment malformed: {it!r}"[:100]); continue
        reg = RULE_ROLE_REGISTRY.get(it.get("rule_id"))
        if reg is None:
            block.append(f"unknown rule_id {it.get('rule_id')!r}"); continue
        st = str(it.get("status", "")).upper()
        ok = st in ROLE_STATUSES[reg["role"]] or (it["rule_id"] in ALTERNATIVE_IDS and st in PRESENT)
        if not ok:
            (warn if reg["role"] == "OBSERVATION" or it["rule_id"] in ALTERNATIVE_IDS else block).append(f"{it['rule_id']}: status {st!r} is outside the {reg['role']} vocabulary")
        rows.append({"rule_id": it["rule_id"], "role": reg["role"], "status": st, "status_valid": ok})
    return rows, block, warn


def entry_blockers(rows: List[Dict[str, Any]], zone_rule: Optional[str] = None, pattern_rule: Optional[str] = None) -> List[str]:
    """Role semantics for ENTER, from what the model itself asserted. The host adds nothing: no assessed rule means no ENTER. `zone_rule` and `pattern_rule` are the ones the agent put in its
    pretrade zone and trigger; they must be assessed present. Other zones or patterns listed as absent do not count against the chosen one."""
    out = []
    status = {r["rule_id"]: r["status"] for r in rows}
    for rid in MANDATORY_FOR_ENTER:
        if rid not in status:
            out.append(f"mandatory {RULE_ROLE_REGISTRY[rid]['role']} {rid} was not evaluated; an omitted rule never passes")
    for what, rid, allowed in (("buy zone", zone_rule, BUYER_ZONES), ("bullish pattern", pattern_rule, BULL_PATTERNS)):
        if not isinstance(rid, str) or rid not in allowed:
            out.append(f"no supported {what} chosen ({rid!r}); choose one of {sorted(allowed)}")
        elif status.get(rid) not in PRESENT:
            out.append(f"mandatory assessment: your chosen {what} {rid} must be listed MET or OBSERVED (it is {status.get(rid)!r})")
    if not any(r["status"] in PRESENT for r in rows):
        out.append("no rule assessed MET or OBSERVED: the model cited nothing that supports the entry")
    for r in rows:
        if r["role"] == "REQUIREMENT" and r["status"] not in PRESENT and r["rule_id"] not in ALTERNATIVE_IDS:
            out.append(f"{r['rule_id']} REQUIREMENT is {r['status']}")
        if r["role"] == "DISQUALIFIER" and r["status"] != "ABSENT":
            out.append(f"{r['rule_id']} DISQUALIFIER is {r['status']}")
    return out

"""Context-efficient opening brief (owner assignment 2026-12-13, "Context Efficiency Correction").

Measured on the preserved ATIE-002A-LIVE-002 records: late in a run the system prompt plus brief was about 14,900 estimated tokens of a 28,181 limit, and more than half of it was the last five decisions
repeated whole (summaries that restate each other, and one full record per structural claim that `symbol_context` already re-measures for every symbol).

Rules this module follows:
- Nothing is rewritten or summarised. Text is either shown verbatim or omitted WHOLE, and every omission is named with the exact call that returns the original (`journal` tool, by tick).
- Every symbol's newest statement in the memory window stays verbatim, as do the newest decision, unresolved investigations, and any earlier structural claim that is no longer true.
- Events are only factored: fields identical for every event of one kind and frame move to events.legend["<kind>|<frame>"]. `expand_events` restores the original objects exactly.
Portfolio, risk state, symbol_context and the event batch are never dropped."""
from __future__ import annotations

import json
import re
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from atie import context as CTX

UNRESOLVED = ("MISSING_EVIDENCE", "UNRESOLVED_CONFLICT")
CLAIMS_KEY = "claims_restated_with_the_current_host_value"


def _symbols_in(text: Any, universe: Iterable[str]) -> Set[str]:
    s = text if isinstance(text, str) else json.dumps(text, ensure_ascii=False)
    return {u for u in universe if re.search(r"(?<![A-Za-z])" + re.escape(u) + r"(?![A-Za-z])", s or "")}


def memory_view(decisions: List[Dict[str, Any]], *, data, cutoff_ms: int, already_reported: Optional[List[Dict[str, Any]]] = None) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """(rows oldest first, omissions). `decisions` are full journal payloads, oldest first; `already_reported` is the brief's claims_contradicted_or_rejected_last_tick."""
    universe = list(data.symbols)
    rows: List[Dict[str, Any]] = []
    covered: Set[str] = set()                                    # symbols whose newest statement is already kept
    unresolved_covered: Set[str] = set()
    claim_seen: Set[Tuple[Any, Any]] = {(c.get("symbol"), c.get("frame")) for c in already_reported or [] if c.get("kind") == "structure_state"}
    same_as_now = duplicated = uncheckable = 0
    for age, d in enumerate(reversed(decisions)):
        latest = age == 0
        row: Dict[str, Any] = {"tick": d.get("tick")}
        omitted: List[str] = []
        notes, summary = d.get("notes"), d.get("summary")
        keep_notes = latest or bool(_symbols_in(notes or "", universe) - covered)
        if notes:
            if keep_notes:
                row["notes"] = notes
                covered |= _symbols_in(notes, universe)
            else:
                omitted.append("notes")
        if summary:
            if latest or _symbols_in(summary, universe) - covered:
                row["summary"] = summary
                covered |= _symbols_in(summary, universe)
            else:
                omitted.append("summary")
        unc = d.get("uncertainty") or {}
        inv = d.get("investigation") or {}
        if unc.get("kind") in UNRESOLVED or inv.get("complete") is False:
            syms = _symbols_in(unc.get("missing") or [], universe) or set(d.get("focus") or []) & set(universe)
            if latest or not syms or syms - unresolved_covered:
                row["unresolved"] = {"kind": unc.get("kind"), "missing": unc.get("missing") or []}
                if inv.get("complete") is False:
                    row["unresolved"]["investigation_incomplete"] = inv.get("reason")
                unresolved_covered |= syms
        claims = [c for c in (d.get("observations_checked") or []) if c.get("kind") == "structure_state"][:12]
        shown = []
        for c in CTX.restate_claims(claims, data=data, cutoff_ms=cutoff_ms):
            key = (c.get("symbol"), c.get("frame"))
            if key in claim_seen:
                duplicated += 1                                   # a newer claim for the same symbol and frame, or the contradiction list of this brief, already covers it
                continue
            claim_seen.add(key)
            if c.get("still_true") is True:
                same_as_now += 1                                  # identical to symbol_context at this cutoff
            elif c.get("still_true") is None:
                uncheckable += 1                                  # a frame the host does not measure, or a value that is not a label
            else:
                shown.append({k: c[k] for k in ("symbol", "frame", "value", "host_value_now", "still_true", "verdict") if k in c})
        if shown:
            row[CLAIMS_KEY] = shown
        if omitted:
            row["omitted"] = omitted
        rows.append(row)
    rows.reverse()
    return rows, {"claims_equal_to_symbol_context": same_as_now, "claims_superseded_or_already_listed": duplicated, "claims_the_host_cannot_check": uncheckable,
                  "rows_with_omitted_text": sum(1 for r in rows if r.get("omitted"))}


MEMORY_NOTE = ("Your newest decision is shown whole. Earlier ones show a text only where it is your newest statement about a symbol; `omitted` names what is not repeated. Nothing is summarised or edited. "
               "Any of it, with every claim and its check, is returned unchanged by {\"tool\":\"journal\",\"op\":\"get\",\"tick\":\"<tick>\"}. Structural claims appear only when no longer true.")


def drop_for_reserve(rows: List[Dict[str, Any]], step: int) -> bool:
    """One more whole item left out when the opening would still eat the investigation reserve: earlier summaries, then earlier notes, then earlier claim rows, oldest first. The newest row,
    unresolved investigations and positions are never dropped. Returns False when nothing optional is left."""
    for key in ("summary", "notes", CLAIMS_KEY):
        for row in rows[:-1]:
            if key in row:
                del row[key]
                row.setdefault("omitted", []).append("claims" if key == CLAIMS_KEY else key)
                return True
    return False


def event_key(e: Dict[str, Any]) -> str:
    return f"{e.get('kind')}|{(e.get('facts') or {}).get('frame')}"


def compact_events(batch: List[Dict[str, Any]], tick_ms: int) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Moves per-kind constants (how it was computed, which rule text) into one legend. Every event id, symbol, candle id and measured number stays on the event."""
    out, legend = [], {}
    for e in batch:
        c = dict(e)
        key = event_key(e)
        constant: Dict[str, Any] = {}
        prov = e.get("provenance")
        if isinstance(prov, dict) and "op" in prov:
            constant["op"] = prov["op"]
        facts = e.get("facts")
        if isinstance(facts, dict):
            f = dict(facts)
            for k in ("rule_applied", "note"):
                if isinstance(f.get(k), str):
                    constant[k] = f.pop(k)
            c["facts"] = f
        if key in legend and legend[key] != constant:            # not actually constant: leave this event whole, marked so that no legend entry is applied to it
            out.append({**e, "whole": True})
            continue
        legend[key] = constant
        if isinstance(prov, dict) and "op" in prov:
            del c["provenance"]
            if prov.get("cutoff_ms") != tick_ms:
                c["cutoff_ms"] = prov.get("cutoff_ms")
        out.append(c)
    return out, {k: v for k, v in legend.items() if v}


def expand_events(compact: List[Dict[str, Any]], legend: Dict[str, Any], tick_ms: int) -> List[Dict[str, Any]]:
    out = []
    for c in compact:
        e = dict(c)
        if e.pop("whole", False):
            out.append(e)
            continue
        constant = dict(legend.get(event_key(e)) or {})
        if "op" in constant:
            e["provenance"] = {"op": constant.pop("op"), "cutoff_ms": e.pop("cutoff_ms", tick_ms)}
        if constant:
            e["facts"] = {**e.get("facts", {}), **constant}
        out.append(e)
    return out

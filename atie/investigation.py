"""Production-path investigation facts (owner assignment 2026-12-12, after the TL-INT-48 sitting).

This module adds NO trading rule, NO required tool and NO signal. It reuses what the loop already has (the Episode of what the model was shown, the ToolHost request log, the brief's event batch)
and does three neutral things:
1. `coverage`: which symbols a terminal decision rests on (focus, entries, held symbols it manages) for which the model requested NO market evidence this tick, and whether any knowledge was retrieved.
2. `follow_up_text`: the single neutral follow-up offered when a terminal decision names symbols it never examined and tool rounds remain. It states facts, says that nothing is required and that no conclusion is suggested.
3. `decision_basis`: a measurement label for every decision so a replay can count justified abstention separately from abstention that rested on nothing the agent looked at.
Nothing here changes a price, a risk limit or a methodological rule, and nothing here can force an entry."""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Set

MARKET_EVIDENCE_TOOLS = ("market", "area_history")


def examined_symbols(request_log: Iterable[Dict[str, Any]]) -> Dict[str, List[str]]:
    """symbol -> frames/ops the model actually received market evidence for THIS tick through its own requests (an answer refused for size or failed does not count; candle ids that only
    appeared inside a delivered event are not a request and are reported separately)."""
    out: Dict[str, Set[str]] = {}
    for r in request_log:
        if r.get("tool") in MARKET_EVIDENCE_TOOLS and r.get("ok") and not r.get("refused") and r.get("symbol"):
            out.setdefault(str(r["symbol"]), set()).add(str(r.get("frame") or r.get("op") or "?"))
    return {s: sorted(f) for s, f in out.items()}


def decision_symbols(decision: Dict[str, Any], universe: Iterable[str]) -> List[str]:
    uni = set(universe)
    syms: List[str] = []
    for s in decision.get("focus") or []:
        if isinstance(s, str) and s in uni and s not in syms:
            syms.append(s)
    for e in decision.get("entries") or []:
        s = e.get("symbol") if isinstance(e, dict) else None
        if isinstance(s, str) and s in uni and s not in syms:
            syms.append(s)
    return syms


def coverage(decision: Dict[str, Any], request_log: List[Dict[str, Any]], universe: Iterable[str]) -> Dict[str, Any]:
    ex = examined_symbols(request_log)
    syms = decision_symbols(decision, universe)
    knowledge = sum(1 for r in request_log if r.get("tool") == "knowledge" and r.get("ok"))
    return {"symbols_named": syms, "examined_frames": {s: ex.get(s, []) for s in syms}, "named_without_market_evidence": [s for s in syms if s not in ex],
            "knowledge_requests_answered": knowledge, "market_requests": sum(1 for r in request_log if r.get("tool") in MARKET_EVIDENCE_TOOLS), "tool_requests": len(request_log)}


def follow_up_text(cov: Dict[str, Any], rounds_left: int, entry_without_knowledge: bool) -> Optional[str]:
    """One neutral message, or None when there is nothing factual to report. Never says what to conclude, never requires a tool."""
    parts: List[str] = []
    if cov["named_without_market_evidence"]:
        parts.append("your decision names " + ", ".join(cov["named_without_market_evidence"]) + " but this tick you requested no market evidence for it (frames you did retrieve: "
                     + (json_frames(cov["examined_frames"]) or "none for any symbol") + ")")
    if entry_without_knowledge:
        parts.append("your decision proposes an entry and no knowledge request was answered this tick; the rules you assess are cited by unit_id only when you have been shown the unit")
    if not parts:
        return None
    return ("COVERAGE_FACTS: " + "; ".join(parts) + f". You have {rounds_left} tool round(s) left. If your tools can supply what a conclusion on these symbols rests on, request it now (form A). "
            "If you judge nothing more is needed or obtainable, reply again with form B and say why in the summary. This is a statement of what was requested, not a suggestion about any conclusion; not trading remains a valid decision.")


def json_frames(frames: Dict[str, List[str]]) -> str:
    return "; ".join(f"{s}: {','.join(f)}" for s, f in frames.items() if f)


def decision_basis(decision: Dict[str, Any], cov: Dict[str, Any], tool_rounds: int, repaired_entry: bool, nudged: bool, delivered_event_symbols: Iterable[str] = ()) -> Dict[str, Any]:
    """A MEASUREMENT label (not a verdict, never a gate). Labels:
    ENTRY_PROPOSED; INVESTIGATION_PENDING (the agent itself declared MISSING_EVIDENCE or UNRESOLVED_CONFLICT); NO_TRADE_EVIDENCED (it examined every symbol it named, or named none and examined something);
    NO_TRADE_FOCUS_NOT_EXAMINED (it named a symbol it requested no market evidence for); NO_TRADE_ON_BRIEF_ONLY (it named nothing and requested nothing: the decision rests on the brief's own measurements)."""
    kind = (decision.get("uncertainty") or {}).get("kind")
    if decision.get("entries"):
        label = "ENTRY_PROPOSED"
    elif kind in ("MISSING_EVIDENCE", "UNRESOLVED_CONFLICT"):
        label = "INVESTIGATION_PENDING"
    elif cov["named_without_market_evidence"]:
        label = "NO_TRADE_FOCUS_NOT_EXAMINED"
    elif cov["market_requests"] or cov["symbols_named"]:
        label = "NO_TRADE_EVIDENCED"
    else:
        label = "NO_TRADE_ON_BRIEF_ONLY"
    unattended = sorted(set(delivered_event_symbols) - set(cov["symbols_named"]) - set(cov["examined_frames"]) )
    return {"label": label, "uncertainty_kind": kind, "tool_rounds": tool_rounds, "symbols_named": cov["symbols_named"], "named_without_market_evidence": cov["named_without_market_evidence"],
            "knowledge_requests_answered": cov["knowledge_requests_answered"], "market_requests": cov["market_requests"], "coverage_follow_up_offered": nudged, "entry_repair_offered": repaired_entry,
            "delivered_event_symbols_not_named_or_examined": unattended}

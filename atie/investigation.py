"""Production-path investigation facts (owner assignment 2026-12-12, after the TL-INT-48 sitting).

This module adds NO trading rule, NO required tool and NO signal. It reuses what the loop already has (the Episode of what the model was shown, the ToolHost request log, the brief's event batch)
and does three neutral things:
1. `coverage`: which symbols a terminal decision rests on (focus, entries, held symbols it manages) for which the model requested NO market evidence this tick, and whether any knowledge was retrieved.
2. `follow_up_text`: the single neutral follow-up offered when a terminal decision names symbols it never examined and tool rounds remain. It states facts, says that nothing is required and that no conclusion is suggested.
3. `decision_basis`: a measurement label for every decision so a replay can count justified abstention separately from abstention that rested on nothing the agent looked at.
Nothing here changes a price, a risk limit or a methodological rule, and nothing here can force an entry."""
from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional, Set

MARKET_EVIDENCE_TOOLS = ("market", "area_history")
LEVEL_OPS = ("areas", "pivots", "nearby", "candles", "swings_multi", "breaks")       # ops that return price levels (area_history counts too)
HIGHER_FRAMES = (60, 1440)

# Phrases that state a level or target is ABSENT or LIMITED, or that rest a conclusion on a higher-timeframe level. A text heuristic: it only decides whether to STATE which frames were requested;
# it never judges the claim, never gates and never changes a decision. It can miss phrasings (English and a few Arabic ones are covered).
_NOUN = r"(?:swing highs?|swing lows?|seller areas?|buyer areas?|resistance|support|target|supply|(?:cited|measured|market) levels?|levels? (?:at or )?(?:above|below)|higher[- ]time ?frame zones?)"
_CLAIMS = [re.compile(p, re.I) for p in (
    r"\b(?:no|not any|without|lacks?|lacking|only)\b[^;]{0,80}?\b" + _NOUN + r"\b",
    r"\b" + _NOUN + r"\b[^;]{0,60}?\b(?:not establishable|not available|not found|does not exist|cannot be (?:established|cited|found))\b",
    r"\b(?:daily|1d|weekly)\b[^;]{0,40}?\b(?:swing highs?|swing lows?|seller areas?|buyer areas?|resistance|support|target|levels?)\b",
    r"\b(?:swing highs?|swing lows?|seller areas?|buyer areas?|resistance|support|target|levels?)\b[^;]{0,40}?\b(?:on|in) the (?:daily|weekly|higher[- ]time ?frame)\b",
    r"\u0644\u0627 (?:\u064a\u0648\u062c\u062f|\u062a\u0648\u062c\u062f)[^;\u061b]{0,60}(?:\u0647\u062f\u0641|\u0645\u0642\u0627\u0648\u0645\u0629|\u0642\u0645\u0629|\u0645\u0633\u062a\u0648\u0649|\u0645\u0646\u0637\u0642\u0629)")]
_CLAUSE = re.compile(r"(?<!\d)\.|\.(?!\d)|;|\n|؛")


def level_claims(decision: Dict[str, Any], request_log: List[Dict[str, Any]], universe: Iterable[str]) -> List[Dict[str, Any]]:
    """Symbols for which the decision text states a missing or limiting level (or leans on a higher-timeframe level) while THIS review requested no level search on the daily frame."""
    uni = list(universe)
    named = decision_symbols(decision, uni)
    unc = decision.get("uncertainty") or {}
    texts = [str(decision.get("summary") or "")] + [str(x) for x in (unc.get("missing") or [] if isinstance(unc.get("missing"), list) else [unc.get("missing") or ""])]
    syms: List[str] = []
    for text in texts:
        for clause in _CLAUSE.split(text):
            if not any(p.search(clause) for p in _CLAIMS):
                continue
            here = [s for s in uni if re.search(r"\b" + re.escape(s) + r"\b", clause)] or named[:1]
            syms += [s for s in here if s not in syms]
    out = []
    for s in syms:
        got = sorted({r.get("frame") for r in request_log if r.get("symbol") == s and r.get("ok") and not r.get("refused") and isinstance(r.get("frame"), int)
                      and (r.get("tool") == "area_history" or (r.get("tool") == "market" and r.get("op") in LEVEL_OPS))})
        if 1440 not in got and 10080 not in got:
            out.append({"symbol": s, "level_search_frames": got, "frames_not_searched": [f for f in HIGHER_FRAMES if f not in got]})
    return out


def _frame(f: int) -> str:
    return {5: "5m", 15: "15m", 60: "60m", 1440: "daily", 10080: "weekly"}.get(f, str(f))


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
            "level_claims_without_higher_frame_search": level_claims(decision, request_log, universe), "knowledge_requests_answered": knowledge, "market_requests": sum(1 for r in request_log if r.get("tool") in MARKET_EVIDENCE_TOOLS), "tool_requests": len(request_log)}


def follow_up_text(cov: Dict[str, Any], rounds_left: int, entry_without_knowledge: bool) -> Optional[str]:
    """One neutral message, or None when there is nothing factual to report. Never says what to conclude, never requires a tool."""
    parts: List[str] = []
    if cov["named_without_market_evidence"]:
        parts.append("your decision names " + ", ".join(cov["named_without_market_evidence"]) + " but this tick you requested no market evidence for it (frames you did retrieve: "
                     + (json_frames(cov["examined_frames"]) or "none for any symbol") + ")")
    for c in cov.get("level_claims_without_higher_frame_search") or []:
        parts.append(f"your decision says a price level or target is missing or limited for {c['symbol']}; your level searches for {c['symbol']} this review covered "
                     + (", ".join(_frame(f) for f in c["level_search_frames"]) or "no frame") + " and none on " + ", ".join(_frame(f) for f in c["frames_not_searched"]))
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
    NO_TRADE_LEVEL_CLAIM_NOT_SEARCHED (its text states a missing or limiting level for a symbol whose daily levels it did not request this review);
    NO_TRADE_FOCUS_NOT_EXAMINED (it named a symbol it requested no market evidence for); NO_TRADE_ON_BRIEF_ONLY (it named nothing and requested nothing: the decision rests on the brief's own measurements)."""
    kind = (decision.get("uncertainty") or {}).get("kind")
    if decision.get("entries"):
        label = "ENTRY_PROPOSED"
    elif kind in ("MISSING_EVIDENCE", "UNRESOLVED_CONFLICT"):
        label = "INVESTIGATION_PENDING"
    elif cov["named_without_market_evidence"]:
        label = "NO_TRADE_FOCUS_NOT_EXAMINED"
    elif cov.get("level_claims_without_higher_frame_search"):
        label = "NO_TRADE_LEVEL_CLAIM_NOT_SEARCHED"
    elif cov["market_requests"] or cov["symbols_named"]:
        label = "NO_TRADE_EVIDENCED"
    else:
        label = "NO_TRADE_ON_BRIEF_ONLY"
    unattended = sorted(set(delivered_event_symbols) - set(cov["symbols_named"]) - set(cov["examined_frames"]) )
    return {"label": label, "uncertainty_kind": kind, "tool_rounds": tool_rounds, "symbols_named": cov["symbols_named"], "named_without_market_evidence": cov["named_without_market_evidence"],
            "level_claims_without_higher_frame_search": cov.get("level_claims_without_higher_frame_search") or [], "knowledge_requests_answered": cov["knowledge_requests_answered"], "market_requests": cov["market_requests"], "coverage_follow_up_offered": nudged, "entry_repair_offered": repaired_entry,
            "delivered_event_symbols_not_named_or_examined": unattended}

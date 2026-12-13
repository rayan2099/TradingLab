"""Contextual-intelligence correction (owner 2026-12-12, after the ATIE-002A-LIVE-001 findings at calls 46, 95, 98).

Root causes (docs/atie/CONTEXTUAL_INTELLIGENCE_CORRECTION.md): structural states were carried between ticks as free text in the agent's own notes ("from memory"), with no host record of
what was measured for which symbol, frame and cutoff; one ungrouped "universe scan" sentence lumped NVDA with AMZN and GOOGL and then propagated through three ticks; an event for one symbol
was attributed to another; evidence ids were checked against ids shown for ANY symbol; and the agent declared MISSING_EVIDENCE with tool rounds left instead of investigating.

What this module provides, all host-side and neutral, none of it a trading rule and none of it a substitute for the agent's judgement:
1. `measure_structure`: the host's own D-116 measurement for a symbol and frame at a cutoff, through the existing `structure` op (same code the agent's tool calls reach).
2. `structure_context`: that measurement for every symbol on the approved frames (60m and daily), with `as_of`, shown in every brief, with `changed_since_last_brief`.
3. `check_observations`: the agent's STRUCTURED observations (symbol, frame, kind, value, status confirmed|hypothesis|unresolved, source tool|event|brief|memory|inference) are checked deterministically:
   cross-symbol event attribution is rejected; a confirmed structural value or candle number is compared with the host's measurement; a 'confirmed' claim sourced from memory or inference is downgraded to a hypothesis.
4. `restate_claims`: stored claims are re-evaluated against the CURRENT host measurement whenever they are shown again, so a stale claim is visibly stale and a contradicted claim is visibly contradicted."""
from __future__ import annotations

import math
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

from core import perception as PERC
from core.market_tools import MarketView

STATUSES = ("confirmed", "hypothesis", "unresolved")
SOURCES = ("tool", "event", "brief", "memory", "inference")
KINDS = ("structure_state", "candle_value")
CANDLE_FIELDS = ("o", "h", "l", "c", "v")
STRUCTURE_FRAMES = (60, 1440)
TICK = 0.005
STRUCTURE_LABELS = ("ESTABLISHED_UP", "ESTABLISHED_DOWN", "CORRECTIVE_IN_UPTREND", "UNDETERMINED", "INSUFFICIENT")     # core/structural_trend.STATES
_NUMBER = re.compile(r"^\s*-?\d+(?:\.\d+)?\s*$")
_LABEL_DETAIL = re.compile(r"^(?:[\s_(),;:./\-→>]|\d|HH|HL|LH|LL|last close)*$", re.I)     # what may follow a label: swing names and numbers only, never words that could qualify or reverse it


def as_number(v: Any) -> Optional[float]:
    """A finite number, or a string that is nothing but one. Anything else (bool, prose, several numbers, thousands separators) is None."""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v) if math.isfinite(v) else None
    return float(v) if isinstance(v, str) and _NUMBER.match(v) else None


def parse_structure_label(v: Any) -> Tuple[Optional[str], str]:
    """(label, "ok") for a recognised label, alone or followed only by swing detail; (None, "ambiguous") for a label with any other text; (None, "malformed") otherwise."""
    if not isinstance(v, str):
        return None, "malformed"
    t = v.strip()
    for lab in sorted(STRUCTURE_LABELS, key=len, reverse=True):
        if t.upper().startswith(lab):
            rest = t[len(lab):]
            if not rest:
                return lab, "ok"
            if rest[0] in " _(,;:" and _LABEL_DETAIL.match(rest):
                return lab, "ok"
            return None, "ambiguous"
    return None, "malformed"


def measure_structure(data, symbol: str, cutoff_ms: int, frame: int) -> Optional[str]:
    v = MarketView(data.frames_at(symbol, cutoff_ms), symbol, cutoff_ms)
    r = v.execute([{"op": "structure", "frame": frame}])[0]["results"][0]
    return (r.get("result") or {}).get("state")


def structure_context(data, cutoff_ms: int, previous: Optional[Dict[str, Dict[str, str]]] = None) -> Dict[str, Dict[str, Any]]:
    out = {}
    for s in sorted(data.symbols):
        row = {}
        for f in STRUCTURE_FRAMES:
            try:
                state = measure_structure(data, s, cutoff_ms, f)
            except Exception:
                state = None
            key = "60m" if f == 60 else "1d"
            prev = ((previous or {}).get(s) or {}).get(key)
            row[key] = state
            if previous is not None and prev is not None and prev != state:
                row.setdefault("changed_since_last_brief", {})[key] = {"from": prev, "to": state}
        out[s] = row
    return out


def validate_observation_shape(o: Any) -> Optional[str]:
    if not isinstance(o, dict):
        return "observation must be an object"
    allowed = {"symbol", "frame", "kind", "value", "status", "source", "source_ref", "candle", "field", "evidence"}
    if set(o) - allowed:
        return f"observation has unknown keys {sorted(set(o) - allowed)}"
    if not isinstance(o.get("symbol"), str) or o.get("frame") not in (15, 60, 1440) or o.get("kind") not in KINDS or o.get("status") not in STATUSES or o.get("source") not in SOURCES:
        return "observation needs symbol, frame (15|60|1440), kind (structure_state|candle_value), status (confirmed|hypothesis|unresolved) and source (tool|event|brief|memory|inference)"
    if o["kind"] == "candle_value" and (not isinstance(o.get("candle"), str) or o.get("field") not in CANDLE_FIELDS):
        return "candle_value needs candle (a candle id) and field (o|h|l|c|v)"
    if "value" not in o:
        return "observation needs value"
    return None


def check_observations(obs: List[Dict[str, Any]], *, data, cutoff_ms: int, universe: List[str], shown_events: Dict[str, str]) -> List[Dict[str, Any]]:
    """shown_events: event_id -> symbol of the events delivered to the agent this tick (or pulled). Returns one verdict per observation; never raises on model-shaped content."""
    res = []
    for o in obs or []:
        bad = validate_observation_shape(o)
        if bad:
            res.append({"observation": o if isinstance(o, dict) else str(o)[:80], "verdict": "malformed", "why": bad})
            continue
        r: Dict[str, Any] = {"observation": o, "verdict": "unverified", "declared_status": o["status"], "effective_status": o["status"]}
        sym = o["symbol"]
        if sym not in universe:
            r.update(verdict="rejected_unknown_symbol", why=f"{sym!r} is not in the universe")
            res.append(r); continue
        if o["source"] == "event":
            ref = o.get("source_ref")
            if ref not in shown_events:
                r.update(verdict="rejected_unknown_event", why=f"event {ref!r} was not delivered to you this tick", effective_status="unresolved")
                res.append(r); continue
            if shown_events[ref] != sym:
                r.update(verdict="rejected_cross_symbol_attribution", why=f"event {ref} belongs to {shown_events[ref]}, not {sym}", effective_status="unresolved")
                res.append(r); continue
        if o["status"] == "confirmed" and o["source"] in ("memory", "inference"):
            r.update(effective_status="hypothesis", note="a confirmed fact needs a measurement from a tool, an event or the brief this tick; a memory or an inference is a hypothesis")
        try:
            if o["kind"] == "structure_state":
                if o["frame"] not in STRUCTURE_FRAMES:
                    r.update(verdict="unverifiable", why="D-116 is approved on 60m and daily only")
                else:
                    label, how = parse_structure_label(o["value"])
                    if label is None:
                        r.update(verdict="unverifiable" if how == "ambiguous" else "malformed", effective_status="unresolved",
                                 why=("a structure label followed by other text the host will not interpret" if how == "ambiguous" else "not a structure label") + f"; give one of {', '.join(STRUCTURE_LABELS)}")
                    else:
                        host = measure_structure(data, sym, cutoff_ms, o["frame"])
                        r["host_value"] = host
                        r["parsed_value"] = label
                        r["verdict"] = "verified" if host == label else "contradicted"
                        ev = o.get("evidence")
                        if r["verdict"] == "contradicted" and isinstance(ev, list) and len(ev) >= 2 and all(isinstance(x, str) for x in ev):
                            seen = {PERC.candle_id(b, o["frame"]) for b in data.frames_at(sym, cutoff_ms).get(o["frame"], [])} if data is not None else set()
                            if seen and all(x in seen for x in ev):                # the agent disputes the CLASSIFICATION and names the closed candles it reads it from
                                r.update(verdict="challenged", challenge_evidence=ev, why="your reading differs from the D-116 classification and cites visible candles; recorded as a challenge")
            else:
                bars = data.frames_at(sym, cutoff_ms).get(o["frame"], [])
                from core import perception as PERC
                found = next((b for b in bars if PERC.candle_id(b, o["frame"]) == o["candle"]), None)
                if found is None:
                    r.update(verdict="rejected_candle_not_visible", why=f"{o['candle']} is not a closed {o['frame']}m candle of {sym} at this cutoff")
                else:
                    host = found[o["field"]]
                    r["host_value"] = host
                    num = as_number(o["value"])
                    if num is None:
                        r.update(verdict="malformed", effective_status="unresolved", why="a candle value must be one number")
                    else:
                        r["parsed_value"] = num
                        r["verdict"] = "verified" if abs(num - float(host)) <= max(TICK, 1e-6 * abs(host)) else "contradicted"
        except Exception as e:                                   # a failed measurement is reported, never turned into a verdict
            r.update(verdict="unverifiable", why=f"{type(e).__name__}")
        if r["verdict"] == "contradicted":
            r["effective_status"] = "unresolved" if o["status"] == "confirmed" else o["status"]
        res.append(r)
    return res


def restate_claims(stored: List[Dict[str, Any]], *, data, cutoff_ms: int) -> List[Dict[str, Any]]:
    """Stored (earlier) structural claims shown again with the CURRENT host value: `still_true` false means the claim is stale or was wrong; it is never silently carried."""
    out = []
    for c in stored:
        row = {k: c.get(k) for k in ("tick", "symbol", "frame", "kind", "value", "declared_status", "effective_status", "verdict", "source")}
        if c.get("kind") == "structure_state" and c.get("frame") in STRUCTURE_FRAMES and c.get("symbol") in getattr(data, "symbols", []):
            try:
                now = measure_structure(data, c["symbol"], cutoff_ms, c["frame"])
                label = parse_structure_label(c.get("value"))[0]
                row["host_value_now"], row["still_true"] = now, (None if label is None else now == label)
            except Exception:
                row["host_value_now"], row["still_true"] = None, None
        out.append(row)
    return out

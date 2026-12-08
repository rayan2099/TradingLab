"""Structural higher-timeframe trend fact for validation (owner V1 operational definition, D-116).

Owner-approved V1 operational definition (2026-12-08), not an independently teacher-certified rule:
- Swing points are the locked causal 1-neighbour pivots (`deterministic_engine.causal_pivots_k1`):
  a pivot is confirmed only once the next bar has closed at or before the cutoff. No new sensitivity
  parameter is introduced; the existing 80-bar trend window is kept.
- ESTABLISHED_DOWN: the last two confirmed swing highs AND the last two confirmed swing lows descend.
- ESTABLISHED_UP: the last two confirmed swing highs AND lows ascend, and no close has broken below the
  last confirmed swing low.
- CORRECTIVE_IN_UPTREND: upward structure established as above, the latest confirmed swing is the
  higher high, and price is now below it. A declining leg alone never makes a downtrend.
- UNDETERMINED: mixed or equal swings, or an established upward structure whose last confirmed swing
  low has been broken on close without a confirmed bearish reversal (contradictory evidence).
- INSUFFICIENT: fewer than two confirmed swing highs or fewer than two confirmed swing lows.
There is no directional fallback from first and last closes. The absence of a downtrend never implies
an uptrend. These facts are host-side only: they are never written into a model-visible packet.
"""
from __future__ import annotations

from typing import Any, Dict, List, Sequence

from core.deterministic_engine import causal_pivots_k1

DEFINITION_ID = "owner_v1_structural_trend_D-116"
TREND_WINDOW = 80  # existing host trend window (unchanged)
UP_STRUCTURE = ("ESTABLISHED_UP", "CORRECTIVE_IN_UPTREND")
STATES = ("ESTABLISHED_UP", "ESTABLISHED_DOWN", "CORRECTIVE_IN_UPTREND", "UNDETERMINED", "INSUFFICIENT")


def _sw(p: Dict[str, Any]) -> Dict[str, Any]:
    return {"t": p["t"], "price": p["price"], "known_at": p["known_at"]}


def classify_structure(bars: Sequence[Dict[str, Any]], cutoff_ms: int) -> Dict[str, Any]:
    """Classify one timeframe from confirmed causal pivots only."""
    closed = [b for b in bars if b["end"] <= cutoff_ms][-TREND_WINDOW:]
    out: Dict[str, Any] = {"bars": len(closed), "swing_highs": [], "swing_lows": []}
    if len(closed) < 3:
        return {**out, "state": "INSUFFICIENT", "reason": "fewer than 3 closed bars"}
    piv = causal_pivots_k1(closed, cutoff_ms)
    hs = [p for p in piv["highs"] if p["known_at"] <= cutoff_ms]
    ls = [p for p in piv["lows"] if p["known_at"] <= cutoff_ms]
    out["swing_highs"] = [_sw(p) for p in hs[-2:]]
    out["swing_lows"] = [_sw(p) for p in ls[-2:]]
    if len(hs) < 2 or len(ls) < 2:
        return {**out, "state": "INSUFFICIENT",
                "reason": f"confirmed swing highs={len(hs)}, lows={len(ls)}; two of each are required"}
    h1, h2, l1, l2 = hs[-2]["price"], hs[-1]["price"], ls[-2]["price"], ls[-1]["price"]
    last_close = closed[-1]["c"]
    out["last_close"] = last_close
    if h2 < h1 and l2 < l1:
        return {**out, "state": "ESTABLISHED_DOWN", "reason": "lower high and lower low among confirmed swings"}
    if h2 > h1 and l2 > l1:
        if last_close < l2:
            return {**out, "state": "UNDETERMINED",
                    "reason": "upward structure, but the last confirmed swing low is broken on close without a confirmed lower high"}
        if hs[-1]["t"] > ls[-1]["t"] and last_close < h2:
            return {**out, "state": "CORRECTIVE_IN_UPTREND",
                    "reason": "declining leg after a confirmed higher high; no confirmed lower high or lower low"}
        return {**out, "state": "ESTABLISHED_UP", "reason": "higher high and higher low among confirmed swings"}
    return {**out, "state": "UNDETERMINED", "reason": "mixed or equal confirmed swings"}


def build_host_structural_facts(frames: Dict[int, List[Dict[str, Any]]], cutoff_ms: int) -> Dict[str, Any]:
    """Host-only facts for the validator. Never place this object in a model-visible packet."""
    return {
        "definition": DEFINITION_ID,
        "pivot_rule": "causal_pivots_k1 (locked; confirmed after the next bar closes)",
        "cutoff_ms": int(cutoff_ms),
        "frames": {
            "daily": classify_structure(frames.get(1440, []), cutoff_ms),
            "60m": classify_structure(frames.get(60, []), cutoff_ms),
        },
    }


def downtrend_fact(host_facts: Dict[str, Any], frame: str | None = None) -> str:
    """'present' | 'clear' | 'unknown' for an established HTF downtrend (any frame unless one is named)."""
    frames = (host_facts or {}).get("frames") or {}
    states = [((frames.get(frame) or {}).get("state"))] if frame else [(v or {}).get("state") for v in frames.values()]
    if not states or any(s is None for s in states):
        return "unknown"
    if "ESTABLISHED_DOWN" in states:
        return "present"
    return "clear" if all(s in UP_STRUCTURE for s in states) else "unknown"


def uptrend_fact(host_facts: Dict[str, Any]) -> str:
    """'present' if any frame has established upward structure, 'absent' if none could, else 'unknown'."""
    states = [(v or {}).get("state") for v in ((host_facts or {}).get("frames") or {}).values()]
    if any(s in UP_STRUCTURE for s in states):
        return "present"
    return "absent" if states and all(s in ("ESTABLISHED_DOWN", "UNDETERMINED") for s in states) else "unknown"

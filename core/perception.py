"""Computed observations from closed candles: measurements and candidates, never a judgment.

Reuses the existing geometry (`runtime/methodology_v12.mother_sequence` and `engulf`, `practice/engine.swings`,
the teacher's per-timeframe change thresholds in `runtime/terms_v53`). It deliberately does not call the V1 engine,
the structural trend classifier or the engine zone detectors: those apply restrictions and drop what fails them.
`core/ai_decision_provider.build_blinded_ai_payload` is not reused for the same reason (it sends trend labels, only
surviving zones and rule labels).

Every item names the candles it was computed from. "fact" items are arithmetic on printed prices. "candidate" items
come from a stated construction rule and are not validated support, resistance or anything else.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Sequence
from zoneinfo import ZoneInfo

from core import deterministic_engine as _engine_paths  # noqa: F401  (puts runtime/ on sys.path)
from methodology_v12 import Candle, engulf, mother_sequence
from practice.engine import swings
from terms_v53 import THRESHOLD

ET = ZoneInfo("America/New_York")
SCHEMA = "tradinglab.observations.v1"
# Engineering display parameters, not methodology. They limit size; they are reported with every output.
PARAMS = {
    "sequence_window_candles": {15: 80, 5: 80},   # same span as the charts, so any shown candle can be a mother
    "relation_window_candles": 24,
    "pivot_widths": [1, 2, 3],                    # candles on each side
    "area_lookback_candles": 120,
    "volume_lookback_candles": 10,                # "higher volume than the previous N"
    "area_max_distance_pct": 10.0,                # candidate areas farther from the last close are counted, not listed
}
NOT_COMPUTED = ["weekly chart", "moving averages", "Fibonacci levels", "divergence", "sloping lines",
                "which swings or areas matter", "direction of the market"]


def candle_id(bar: Dict[str, Any], frame: int) -> str:
    t = datetime.fromtimestamp(bar["t"] / 1000.0, tz=ET)
    return f"1d:{t:%Y-%m-%d}" if frame == 1440 else f"{frame}m:{t:%Y-%m-%dT%H:%M}"


def _day(bar: Dict[str, Any]) -> str:
    return datetime.fromtimestamp(bar["t"] / 1000.0, tz=ET).date().isoformat()


def _candle(b: Dict[str, Any]) -> Candle:
    return Candle(b["o"], b["h"], b["l"], b["c"], closed=True,
                  session="auction" if b.get("short_session_bar") else "regular")


def _pct(part: float, whole: float) -> float:
    return round(part / whole * 100.0, 3)


def mother_sequences(bars: Sequence[Dict[str, Any]], frame: int) -> Dict[str, Any]:
    """Every mother candidate (next candle inside it) in the window, followed to the cutoff."""
    n, rows, no_inside = len(bars), [], 0
    window = PARAMS["sequence_window_candles"].get(frame, 40)
    for m in range(max(0, n - window), n - 1):
        res = mother_sequence([_candle(b) for b in bars[m:]])
        if res.get("state") == "invalid":
            no_inside += 1
            continue
        mother = bars[m]
        end = m + res["index"] if res.get("state") == "complete" else n - 1
        seq = bars[m:end + 1]
        item: Dict[str, Any] = {"mother": candle_id(mother, frame), "mother_high": mother["h"], "mother_low": mother["l"]}
        if res.get("state") == "unknown":
            rows.append({**item, "state": "not_evaluable", "why": "a short or auction candle is in the sequence"})
            continue
        immediate = []
        for b in bars[m + 1:end + 1]:
            if b["l"] >= mother["l"] and b["h"] <= mother["h"]:
                immediate.append(candle_id(b, frame))
            else:
                break
        sweep = next((b for b in seq[1:] if b["l"] < mother["l"]), None)
        low_bar = min(seq, key=lambda b: b["l"])
        confirm = bars[end] if res["state"] == "complete" else None
        item.update({
            "state": "complete" if confirm else "incomplete",
            # "swept" = the mother's low was broken; with a close above this is the fakey shape, without it an inside bar
            "shape": "swept_low" if sweep else "low_not_broken",
            "immediate_inside": immediate,
            "first_sweep": candle_id(sweep, frame) if sweep else None,
            "lowest_low": low_bar["l"], "lowest_low_candle": candle_id(low_bar, frame),
            "confirm_candle": candle_id(confirm, frame) if confirm else None,
            "confirm_close": confirm["c"] if confirm else None,
            "close_above_mother_high_by": round(confirm["c"] - mother["h"], 4) if confirm else None,
            "line_risk_pct": _pct(mother["h"] - low_bar["l"], mother["h"]),
            "confirm_close_risk_pct": _pct(confirm["c"] - low_bar["l"], confirm["c"]) if confirm else None,
            "candles": len(seq),
            "crosses_session": _day(mother) != _day(seq[-1]),
            "sweep_and_close_same_candle": bool(confirm and sweep is confirm),
            "completed_candles_before_cutoff": n - 1 - end if confirm else None,
        })
        rows.append(item)
    return {"kind": "fact", "rule_applied": "methodology_v12.mother_sequence; no length, session or freshness filter",
            "invalidation_applied": "none: an incomplete sequence stays listed",
            "window_candles": min(window, n), "candidates_without_immediate_inside": no_inside,
            "sequences": table(rows)}


def candle_relations(bars: Sequence[Dict[str, Any]], frame: int) -> List[Dict[str, Any]]:
    out = []
    for i in range(max(1, len(bars) - PARAMS["relation_window_candles"]), len(bars)):
        a, b = bars[i - 1], bars[i]
        eng = engulf(_candle(a), _candle(b))
        relation = ("inside_previous" if b["h"] <= a["h"] and b["l"] >= a["l"]
                    else "outside_previous" if b["h"] >= a["h"] and b["l"] <= a["l"] else None)
        out.append({"candle": candle_id(b, frame), "close_change_pct": _pct(b["c"] - a["c"], a["c"]),
                    "open_gap_pct": _pct(b["o"] - a["c"], a["c"]), "range_relation": relation,
                    "opposite_colour_containment": f"{eng['pattern'][7:]}_{eng['quality']}" if eng else None})
    return out


def pivot_candidates(bars: Sequence[Dict[str, Any]], frame: int, widths: Sequence[int] = None,
                     lookback: int = None) -> List[Dict[str, Any]]:
    """Causal swing points: confirmed only by candles that have closed. Widest confirmed width is reported.
    `widths` and `lookback` default to PARAMS (unchanged behaviour); a caller may supply its own (TL-ISSUE-002)."""
    bars = list(bars)[-(lookback or PARAMS["area_lookback_candles"]):]
    found: Dict[Any, Dict[str, Any]] = {}
    for k in (widths or PARAMS["pivot_widths"]):
        highs, lows = swings(bars, k)
        for side, idx in (("high", highs), ("low", lows)):
            for i in idx:
                key = (i, side)
                if key not in found:
                    found[key] = {"candle": candle_id(bars[i], frame), "side": side,
                                  "price": bars[i]["h" if side == "high" else "l"],
                                  "known_after_candle": candle_id(bars[i + k], frame)}
                found[key]["widest_k"] = k
    out = []
    for (i, side), item in sorted(found.items()):
        later, price = bars[i + 1:], item["price"]
        if side == "low":
            swept = next((b for b in later if b["l"] < price), None)
            item["first_later_low_below"] = candle_id(swept, frame) if swept else None
            item["that_candle_closed_back_above"] = bool(swept and swept["c"] > price)
        else:
            above = next((b for b in later if b["c"] > price), None)
            item["first_later_close_above"] = candle_id(above, frame) if above else None
        out.append(item)
    return out


def _history(bars, i, frame) -> Dict[str, Any]:
    lo, hi, later = bars[i]["l"], bars[i]["h"], range(i + 1, len(bars))
    up = next((j for j in later if bars[j]["c"] > hi), None)
    down = next((j for j in later if bars[j]["c"] < lo), None)
    after_up = range(up + 1, len(bars)) if up is not None else range(0)
    after_down = range(down + 1, len(bars)) if down is not None else range(0)
    lost = next((j for j in after_up if bars[j]["c"] < lo), None)
    regained = next((j for j in after_down if bars[j]["c"] > hi), None)
    name = lambda j: candle_id(bars[j], frame) if j is not None else None
    return {"first_close_above": name(up), "first_close_below_after_that": name(lost),
            "first_close_below": name(down), "first_close_above_after_that": name(regained),
            "candles_touching_after_close_above": sum(bars[j]["l"] <= hi and bars[j]["h"] >= lo for j in after_up),
            "candles_reaching_from_below": sum(bars[j]["h"] >= lo and bars[j]["c"] <= hi and bars[j]["o"] < lo
                                               for j in later)}


def candidate_areas(bars: Sequence[Dict[str, Any]], frame: int, last_close: float,
                    pivots: Sequence[Dict[str, Any]], lookback: int = None, max_distance_pct: float = None,
                    volume_lookback: int = None) -> Dict[str, Any]:
    """Origin candles from stated constructions, with their full close history. Nothing is dropped for being broken.
    The three optional arguments default to PARAMS (unchanged behaviour); a caller may supply its own (TL-ISSUE-002)."""
    bars = list(bars)[-(lookback or PARAMS["area_lookback_candles"]):]
    max_distance_pct = PARAMS["area_max_distance_pct"] if max_distance_pct is None else max_distance_pct
    index = {candle_id(b, frame): i for i, b in enumerate(bars)}
    origins: Dict[int, List[str]] = {}
    for p in pivots:
        origins.setdefault(index[p["candle"]], []).append(f"swing_{p['side']}_k{p['widest_k']}")
    threshold, look = THRESHOLD[frame], (volume_lookback or PARAMS["volume_lookback_candles"])
    for i in range(1, len(bars)):
        change = (bars[i]["c"] - bars[i - 1]["c"]) / bars[i - 1]["c"] * 100.0
        if abs(change) >= threshold:
            origins.setdefault(i, []).append(f"close_change_{'up' if change > 0 else 'down'}_ge_{threshold:g}pct")
        if i >= look and bars[i]["v"] > max(b["v"] for b in bars[i - look:i]):
            origins.setdefault(i, []).append(f"volume_above_previous_{look}")
    areas, omitted = [], 0
    for i in sorted(origins):
        b = bars[i]
        distance = 0.0 if b["l"] <= last_close <= b["h"] else min(abs(last_close - b["l"]), abs(last_close - b["h"]))
        if distance / last_close * 100.0 > max_distance_pct:
            omitted += 1
            continue
        position = "below_price" if b["h"] < last_close else "above_price" if b["l"] > last_close else "contains_price"
        areas.append({"origin_candle": candle_id(b, frame), "origins": origins[i],
                      "low": b["l"], "open": b["o"], "close": b["c"], "high": b["h"],
                      "position_vs_last_close": position,
                      "candidate_side": {"below_price": "buyer", "above_price": "seller"}.get(position, "either"),
                      "distance_pct": _pct(distance, last_close), **_history(bars, i, frame)})
    return {"kind": "candidate", "note": "an origin candle is not a validated zone; choose boundaries and relevance "
            "yourself", "listed": len(areas), "omitted_by_distance": omitted, "areas": table(areas)}


def table(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Same rows with the column names written once (about half the size)."""
    columns: List[str] = []
    for r in rows:
        columns += [k for k in r if k not in columns]
    return {"columns": columns, "rows": [[r.get(k) for k in columns] for r in rows]}


def rows_of(tab: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [dict(zip(tab["columns"], r)) for r in tab["rows"]]


def observe(frames: Dict[int, Sequence[Dict[str, Any]]], symbol: str, cutoff_ms: int) -> Dict[str, Any]:
    """frames: closed bars per timeframe in minutes (5, 15, 60, 1440). Bars after the cutoff are ignored."""
    closed = {f: [b for b in frames.get(f, []) if b["end"] <= cutoff_ms] for f in (5, 15, 60, 1440)}
    lower = closed[15] or closed[5]
    if not lower:
        raise ValueError("no closed lower-timeframe candle at the cutoff")
    last_close = lower[-1]["c"]
    higher = {}
    for f in (1440, 60):
        piv = pivot_candidates(closed[f], f)
        higher["1d" if f == 1440 else "60m"] = {
            "candles_available": len(closed[f]),
            "swing_points": {"kind": "fact", "note": "geometric swing points at the stated width, not tops or bottoms "
                             "in any method's sense", "points": table(piv)},
            "candidate_areas": candidate_areas(closed[f], f, last_close, piv)}
    return {
        "schema": SCHEMA, "symbol": symbol, "cutoff_ms": int(cutoff_ms),
        "cutoff_et": f"{datetime.fromtimestamp(cutoff_ms / 1000.0, tz=ET):%Y-%m-%d %H:%M}",
        "candle_id_format": "timeframe:candle start time, US Eastern",
        "last_closed_price": last_close,
        "how_to_use": "Computed from the closed candles you can request. Check them against the candles; you may "
                      "dispute any of them. They say nothing about whether to trade.",
        "parameters": PARAMS, "not_computed": NOT_COMPUTED,
        "lower_timeframes": {f"{f}m": {"mother_sequences": mother_sequences(closed[f], f),
                                       "candle_relations": {"kind": "fact", **table(candle_relations(closed[f], f))}}
                             for f in (15, 5) if closed[f]},
        "higher_timeframes": higher,
    }


def observe_lab(lab: Any, symbol: str) -> Dict[str, Any]:
    """Observations from exactly the closed bars the replay Lab serves at its cutoff."""
    frames = {f: lab.chart(symbol, frame=f, limit=500)["bars"] for f in (5, 15, 60, 1440)}
    return observe(frames, symbol, lab.cutoff)

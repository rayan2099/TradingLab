"""Chronology of one candidate origin-candle area: departure, returns and invalidation facts, in time order. Reuses the closed bars and candle ids of MarketView; it adds no
threshold and no verdict. Which area is a buyer zone, whether a return is a retest in his sense, and whether anything is invalidated are the agent's judgements
(candidate identification stays separate from methodological confirmation and from execution eligibility)."""
from __future__ import annotations

from typing import Any, Dict, List

from core.market_tools import MarketView


def _rel(c: float, lo: float, hi: float) -> str:
    return "above" if c > hi else "below" if c < lo else "inside"


def area_history(bars: List[Dict[str, Any]], frame: int, origin: str, offset: int = 0, limit: int = 30) -> Dict[str, Any]:
    cid = MarketView.cid                      # weekly ids are "1w:<first day>", not the intraday form
    idx = {cid(b, frame): i for i, b in enumerate(bars)}
    if origin not in idx:
        raise ValueError(f"origin candle {origin!r} is not among the {len(bars)} closed {frame}m candles held at this cutoff")
    i0 = idx[origin]
    o = bars[i0]
    lo, hi = o["l"], o["h"]
    prev_rel, prev_touch, rows = None, False, []
    first_out, first_out_dir = None, None
    for j in range(i0 + 1, len(bars)):
        b = bars[j]
        rel, touch = _rel(b["c"], lo, hi), b["l"] <= hi and b["h"] >= lo
        kinds = []
        if rel != prev_rel and not (prev_rel is None and rel == "inside"):
            kinds.append(f"close_{rel}_range" if prev_rel is None else f"close_moved_{prev_rel}_to_{rel}")
        if touch and not prev_touch and prev_rel in ("above", "below"):
            kinds.append(f"range_reentered_after_close_{prev_rel}")
        if kinds:
            rows.append({"candle": cid(b, frame), "facts": kinds, "o": b["o"], "h": b["h"], "l": b["l"], "c": b["c"], "v": b["v"]})
            if first_out is None and rel in ("above", "below"):
                first_out, first_out_dir = cid(b, frame), rel
        prev_rel, prev_touch = (rel if rel != "inside" or prev_rel is not None else None), touch
    sel = rows[offset:offset + limit]
    return {"kind": "fact", "origin": origin, "frame": frame,
            "origin_candle": {"o": o["o"], "h": hi, "l": lo, "c": o["c"], "v": o["v"], "direction": "down_close" if o["c"] < o["o"] else "up_close" if o["c"] > o["o"] else "unchanged"},
            "departure": {"first_close_outside_range": first_out, "direction": first_out_dir},
            "closes_after_origin": len(bars) - 1 - i0, "chronology_rows_total": len(rows), "offset": offset, "limit": limit, "chronology": sel,
            "note": "facts only, in time order: closes relative to the origin candle's range and re-entries of the range after a close outside it. Whether this is a zone, a retest, "
                    "a confirmation or an invalidation in his sense is yours to judge; nothing here is a signal."}

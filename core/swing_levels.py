"""TL-ISSUE-002 final remediation: candidate swing highs and lows at several widths ("levels"), the relations between them, and the evidence for each
(time, price, confirming candle, what later closes did to it).

What is and is not claimed
  fact        each swing is a plain geometric pivot: a candle whose high (low) is >= (<=) every high (low) within `width` candles on both sides, confirmed
              only after `width` later candles have closed. The relations (higher, lower, equal) are arithmetic.
  candidate   which of them are "structural" or "internal" is NOT defined in his words (searched; "internal bottoms" appear without a definition), so no
              swing is labelled structural or internal. A swing confirmed at a larger width is simply reported with its widest width.
  operational_definition_applied_outside_its_approval
              `state_from_swings` applies the owner's D-116 text (core/structural_trend.py docstring) to pivots of any width. D-116 is approved for the
              width-1 pivots on the daily and 60m frames only; other widths are an engineering extension and are labelled so.
`state_from_swings` is written from the D-116 TEXT, independently of core.structural_trend.classify_structure, so that the two can be compared.
"""
from __future__ import annotations

from typing import Any, Callable, Dict, List, Sequence

from practice.engine import swings as _swings

TREND_WINDOW = 80      # the D-116 window (core.structural_trend.TREND_WINDOW); engineering default for the per-width state


def state_from_swings(bars: Sequence[Dict[str, Any]], width: int) -> Dict[str, Any]:
    """D-116 states re-derived from its text for pivots of `width`, over the last TREND_WINDOW closed bars. Independent of classify_structure."""
    w = list(bars)[-TREND_WINDOW:]
    if len(w) < 3:
        return {"state": "INSUFFICIENT", "reason": "fewer than 3 closed bars"}
    hi, lo = _swings(w, width)
    if len(hi) < 2 or len(lo) < 2:
        return {"state": "INSUFFICIENT", "reason": f"confirmed swing highs={len(hi)}, lows={len(lo)}; two of each are required"}
    h1, h2 = w[hi[-2]]["h"], w[hi[-1]]["h"]
    l1, l2 = w[lo[-2]]["l"], w[lo[-1]]["l"]
    last_close = w[-1]["c"]
    if h2 < h1 and l2 < l1:
        return {"state": "ESTABLISHED_DOWN", "reason": "lower high and lower low among confirmed swings"}
    if h2 > h1 and l2 > l1:
        if last_close < l2:
            return {"state": "UNDETERMINED", "reason": "upward structure, but the last confirmed swing low is broken on close without a confirmed lower high"}
        if hi[-1] > lo[-1] and last_close < h2:
            return {"state": "CORRECTIVE_IN_UPTREND", "reason": "declining leg after a confirmed higher high; no confirmed lower high or lower low"}
        return {"state": "ESTABLISHED_UP", "reason": "higher high and higher low among confirmed swings"}
    return {"state": "UNDETERMINED", "reason": "mixed or equal confirmed swings"}


def _rel(price: float, prev: float, side: str) -> Dict[str, Any]:
    diff = round((price - prev) / prev * 100.0, 3) if prev else None
    if price > prev:
        name = "higher_high" if side == "high" else "higher_low"
    elif price < prev:
        name = "lower_high" if side == "high" else "lower_low"
    else:
        name = "equal_high" if side == "high" else "equal_low"
    return {"relation_to_previous_same_side": name, "change_pct": diff}


def swing_levels(bars: Sequence[Dict[str, Any]], cid: Callable[[Dict[str, Any]], str], widths: Sequence[int], lookback: int, per_side: int) -> Dict[str, Any]:
    """Per width: the last `per_side` confirmed swing highs and lows within the last `lookback` closed bars, with relations and evidence."""
    w = list(bars)[-lookback:]
    n = len(w)
    out: Dict[str, Any] = {}
    # widest width at which each (index, side) is confirmed, over ALL requested widths
    widest: Dict[Any, int] = {}
    per: Dict[int, Any] = {}
    for k in sorted(set(widths)):
        hi, lo = _swings(w, k)
        per[k] = (hi, lo)
        for i in hi:
            widest[(i, "high")] = k
        for i in lo:
            widest[(i, "low")] = k
    for k in sorted(per):
        hi, lo = per[k]
        sides = {}
        for side, idxs in (("high", hi), ("low", lo)):
            rows = []
            key = "h" if side == "high" else "l"
            for pos, i in enumerate(idxs):
                price = w[i][key]
                row: Dict[str, Any] = {"candle": cid(w[i]), "price": price, "confirmed_after": cid(w[i + k]), "widest_width_confirmed": widest[(i, side)]}
                if pos > 0:
                    prev_i = idxs[pos - 1]
                    row.update(_rel(price, w[prev_i][key], side))
                    row["candles_since_previous_same_side"] = i - prev_i
                opp = [j for j in (lo if side == "high" else hi) if j < i]
                if opp:
                    j = opp[-1]
                    base = w[j]["l"] if side == "high" else w[j]["h"]
                    row["move_from_previous_opposite_swing_pct"] = round((price - base) / base * 100.0, 3) if base else None
                    row["previous_opposite_swing"] = cid(w[j])
                later = w[i + 1:]
                if side == "high":
                    br = next((b for b in later if b["c"] > price), None)
                    row["first_later_close_above"] = cid(br) if br else None
                else:
                    br = next((b for b in later if b["c"] < price), None)
                    row["first_later_close_below"] = cid(br) if br else None
                row["still_unbroken_on_close"] = br is None
                rows.append(row)
            sides[side + "s"] = rows[-per_side:]
            sides[side + "s_total_in_lookback"] = len(rows)
        sides["d116_rule_state_on_last_80_bars"] = state_from_swings(bars, k)
        sides["d116_rule_status"] = ("owner-approved D-116 operational definition (width 1; daily and 60m frames)" if k == 1 else
                                     "the D-116 rule applied to wider pivots: engineering extension, no owner approval")
        out[f"width_{k}"] = sides
    out["_note"] = {"candles_in_lookback": n}
    return out

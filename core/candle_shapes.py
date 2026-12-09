"""TL-ISSUE-002 final remediation: candle-shape facts, descriptors and candidates (doji, pin bar, shooting star, spinning top, base candle,
marubozu, failed bearish engulfing) taken from Abu Abdullah's own wording, with their price context, completion rule and confirmation or
negation evidence at the cutoff.

Nothing here is a trading rule. Three kinds of content are kept apart in every answer:
  fact        arithmetic on the candle (body, wick shares of the range, comparisons such as lower wick > body, exact zero wicks)
  descriptor  a relation his words state WITHOUT a number ("long lower wick versus the body", "body <= wicks"): reported as a plain comparison
  engineering_candidate_not_methodologically_approved
              a shape flag that needs a number he never gave ("long", "small", "roughly equal"). The number is an engineering display
              parameter (SHAPE_PARAMS), echoed in every answer, overridable by the requester, and never attributed to him.
The completion rule and the confirming candle come from his text (source ids below); whether a shape is valid, tradable or strong is not decided.
"""
from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

# Engineering display parameters. NOT from the teacher: his text gives none of these numbers (cvr:L400 says the doji body/wick ratio is a parameter).
SHAPE_PARAMS: Dict[str, float] = {
    "pin_lower_wick_to_body_min": 2.0,     # "long lower wick versus the body"
    "pin_upper_wick_share_max": 0.15,      # "very small or no upper wick" (share of the candle range)
    "doji_body_share_max": 0.10,           # "small body compared with the wicks"
    "spin_body_share_max": 0.30,           # "small body"
    "spin_wick_share_min": 0.25,           # both wicks present
    "spin_wick_diff_share_max": 0.25,      # "two roughly equal wicks"
}
PARAM_LABEL = "engineering display parameters, not from the teacher and not methodologically approved; override with params={...}"

# Shape kind -> his description, completion rule, direction and where it is written. Quoted ids are library unit ids.
SPEC: Dict[str, Dict[str, Any]] = {
    "pin_bar": {
        "ar": "البين بار", "direction": "bullish_support",
        "description": "long lower wick versus the body, very small or no upper wick, body at the top; the colour of the body does not matter",
        "completion_rule": "the buyer's strength is judged by a close above the pin bar; no entry without that completion; the stop is the lowest point (his entry and stop rules)",
        "confirm": "close_above_high", "negate": "close_below_low",
        "sources": ["AAL.L3.011.03", "AAL.L3.011.04", "MSG.4682", "REG.pattern.pin", "cvr:L190"]},
    "shooting_star": {
        "ar": "الشهاب الساقط", "direction": "bearish_warning",
        "description": "long upper wick, small body at the bottom",
        "completion_rule": "needs confirmation: a close below it (MSG.2423); it is also his exit signal for a long (MSG.3921)",
        "confirm": "close_below_low", "negate": "close_above_high",
        "sources": ["MSG.2569", "MSG.2423", "MSG.3921", "REG.pattern.shooting"]},
    "doji": {
        "ar": "الدوجي", "direction": "either_by_location",
        "description": "small body compared with the wicks; the weakest candle on its own; its range is low of wick to high of wick",
        "completion_rule": "a doji in a buyer zone then a close above it (bullish) or in a seller zone then a close below it (bearish); no entry on the shape alone",
        "confirm": "close_above_high_if_buyer_zone_else_close_below_low_if_seller_zone", "negate": "the opposite close",
        "sources": ["REG.pattern.doji_bull", "REG.pattern.doji_bear", "cvr:L400", "cvr:L56", "MSG.1992"]},
    "spinning_top": {
        "ar": "المغزل", "direction": "bullish_support",
        "description": "two roughly equal wicks and a small body",
        "completion_rule": "a spinning top, then a close above it (his pattern 5)",
        "confirm": "close_above_high", "negate": "close_below_low",
        "sources": ["cvr:L56", "cvr:L170"]},
    "base_candle": {
        "ar": "الشمعة البيس", "direction": "none",
        "description": "body no larger than the wicks (stated as a comparison, no number)",
        "completion_rule": "none stated in the cited unit", "confirm": None, "negate": None, "sources": ["cvr:L56"]},
    "marubozu": {
        "ar": "المربوزو", "direction": "none",
        "description": "named only; read here as a candle with no wick at either end (exact arithmetic)",
        "completion_rule": "none stated in the cited unit", "confirm": None, "negate": None, "sources": ["cvr:L56"]},
}


def geometry(b: Dict[str, Any], prev: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Pure arithmetic on one candle. Shares are fractions of the high-low range; None when the range is zero."""
    o, h, l, c = b["o"], b["h"], b["l"], b["c"]
    rng = h - l
    body, upper, lower = abs(c - o), h - max(o, c), min(o, c) - l
    g: Dict[str, Any] = {"range": round(rng, 6), "body": round(body, 6), "upper_wick": round(upper, 6), "lower_wick": round(lower, 6),
                         "color": "up" if c > o else "down" if c < o else "flat"}
    if rng > 0:
        g.update({"body_share": round(body / rng, 4), "upper_wick_share": round(upper / rng, 4), "lower_wick_share": round(lower / rng, 4),
                  "body_middle_position": round(((o + c) / 2 - l) / rng, 4)})      # 0 = at the low, 1 = at the high
    else:
        g.update({"body_share": None, "upper_wick_share": None, "lower_wick_share": None, "body_middle_position": None})
    g["_exact"] = {"range": rng, "body": body, "upper": upper, "lower": lower, "mid": ((o + c) / 2 - l) / rng if rng > 0 else None}   # decisions use these, never the rounded display values
    g["lower_wick_to_body"] = round(lower / body, 3) if body > 0 else None
    g["upper_wick_to_body"] = round(upper / body, 3) if body > 0 else None
    if prev is not None and prev.get("c"):
        g["change_from_prev_close_pct"] = round((c - prev["c"]) / prev["c"] * 100.0, 3)
    return g


def relations(g: Dict[str, Any]) -> Dict[str, bool]:
    """Comparisons his words state without a number. Exact arithmetic, no tolerance."""
    e = g["_exact"]
    return {"lower_wick_gt_body": e["lower"] > e["body"], "upper_wick_gt_body": e["upper"] > e["body"],
            "lower_wick_gt_upper_wick": e["lower"] > e["upper"], "upper_wick_gt_lower_wick": e["upper"] > e["lower"],
            "body_le_both_wicks": e["body"] <= e["upper"] and e["body"] <= e["lower"],
            "no_upper_wick": e["upper"] == 0, "no_lower_wick": e["lower"] == 0}


def candidates(g: Dict[str, Any], params: Optional[Dict[str, float]] = None) -> List[Dict[str, Any]]:
    """Shape flags. pin_bar / shooting_star / doji / spinning_top use engineering parameters; base_candle and marubozu use only exact comparisons."""
    p = {**SHAPE_PARAMS, **(params or {})}
    out: List[Dict[str, Any]] = []
    r = relations(g)
    e = g["_exact"]
    if e["range"] > 0:
        rng, body, up, lo, mid = e["range"], e["body"], e["upper"], e["lower"], e["mid"]
        bsh, ush, lsh = body / rng, up / rng, lo / rng
        if lo >= p["pin_lower_wick_to_body_min"] * body and ush <= p["pin_upper_wick_share_max"] and mid >= 0.5 and lo > up:
            out.append({"kind": "pin_bar", "basis": "engineering_candidate_not_methodologically_approved"})
        if up >= p["pin_lower_wick_to_body_min"] * body and lsh <= p["pin_upper_wick_share_max"] and mid <= 0.5 and up > lo:
            out.append({"kind": "shooting_star", "basis": "engineering_candidate_not_methodologically_approved"})
        if bsh <= p["doji_body_share_max"]:
            out.append({"kind": "doji", "basis": "engineering_candidate_not_methodologically_approved"})
        if bsh <= p["spin_body_share_max"] and ush >= p["spin_wick_share_min"] and lsh >= p["spin_wick_share_min"] and abs(ush - lsh) <= p["spin_wick_diff_share_max"]:
            out.append({"kind": "spinning_top", "basis": "engineering_candidate_not_methodologically_approved"})
        if r["body_le_both_wicks"]:
            out.append({"kind": "base_candle", "basis": "descriptor_from_his_comparison_no_number"})
        if r["no_upper_wick"] and r["no_lower_wick"]:
            out.append({"kind": "marubozu", "basis": "exact_arithmetic_no_wicks"})
    return out


def follow_up(bars: List[Dict[str, Any]], i: int, consecutive: Callable[[Dict[str, Any], Dict[str, Any]], bool], lookahead: int) -> Dict[str, Any]:
    """What the candles AFTER bars[i] that are already closed at the cutoff did to this candle's high and low. Stops at a session break."""
    h, l = bars[i]["h"], bars[i]["l"]
    seq, first_above, first_below = [], None, None
    j = i
    while j + 1 < len(bars) and consecutive(bars[j], bars[j + 1]):
        j += 1
        c = bars[j]["c"]
        rel = "close_above_high" if c > h else "close_below_low" if c < l else "close_inside_range"
        if len(seq) < lookahead:
            seq.append({"idx": j, "relation": rel})
        if rel == "close_above_high" and first_above is None:
            first_above = j
        if rel == "close_below_low" and first_below is None:
            first_below = j
    return {"following": seq, "first_close_above_high_idx": first_above, "first_close_below_low_idx": first_below, "candles_after_in_session": j - i}


def completion(kind: str, fu: Dict[str, Any], buyer_zone: bool, seller_zone: bool) -> Dict[str, Any]:
    """Completion state from the follow-up facts. 'pending' means no completing close yet at the cutoff, not 'failed'."""
    a, b = fu["first_close_above_high_idx"], fu["first_close_below_low_idx"]
    spec = SPEC[kind]
    if spec["confirm"] is None:
        return {"state": "no_rule_stated", "rule": spec["completion_rule"]}
    if kind == "doji":
        want = "above" if buyer_zone and not seller_zone else "below" if seller_zone and not buyer_zone else None
        if want is None:
            return {"state": "location_decides_direction", "rule": spec["completion_rule"], "first_close_above_idx": a, "first_close_below_idx": b,
                    "note": "the doji sits in no candidate area or in both kinds, so which close would complete it is not decided here"}
        conf, neg = (a, b) if want == "above" else (b, a)
    elif spec["confirm"] == "close_above_high":
        conf, neg = a, b
    else:
        conf, neg = b, a
    if conf is not None and (neg is None or conf < neg):
        state = "confirmed"
    elif neg is not None and (conf is None or neg < conf):
        state = "negated"
    else:
        state = "pending"
    return {"state": state, "rule": spec["completion_rule"], "confirming_close_idx": conf if state == "confirmed" else None,
            "negating_close_idx": neg if state == "negated" else None}

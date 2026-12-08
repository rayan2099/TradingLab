"""Research-grade, offline check of a zone that someone (a model, a person) proposes, against causal raw OHLCV.

It is separate from the active execution validator: nothing in the engine, the decision guard or
`map_declared_zones` imports it, and its result cannot make a zone count for V1.

A zone is never wrong merely because the engine does not list it. The result holds component findings and one
category, derived in this fixed order:
  6 insufficient_evidence          a required field is missing, or the zone type cannot be checked from candles
  5 factually_contradicted         a cited candle, price or chronology does not match the closed candles
  4 potential_engine_defect        meets the engine's own construction rule but is not in its inventory
  2 verified_unresolved            numbers check out; an open methodological question or no teacher reference remains
  3 valid_outside_v1_scope         numbers and reference check out; the type or timeframe is not part of V1
  1 verified_and_supported         numbers check out, in V1 scope, registry rule attributed to the teacher
"Supported" means a course-registry entry covers that zone type. It is not teacher certification.
While expert questions on swing highs are open (OPEN_BY_TYPE), no V1 zone type can reach category 1.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.deterministic_engine import detect_broken_high_buyer_zones, detect_unbroken_seller_zones
from core.historical_investigation import ZONE_MATCH_TOL, decorate
from core.perception import candle_id
from terms_v53 import THRESHOLD

FRAMES = {"daily": 1440, "60m": 60, "15m": 15}
CATEGORIES = {1: "verified_and_supported", 2: "verified_unresolved", 3: "valid_outside_v1_scope",
              4: "potential_engine_defect", 5: "factually_contradicted", 6: "insufficient_evidence"}
# zone type -> (side it normally takes, registry rule ids that cover it)
TYPES = {"prior_high": ("seller", {"zone.prior_high"}), "broken_high": ("buyer", {"zone.broken_high"}),
         "prior_low": ("buyer", {"zone.prior_low"}), "broken_low": ("seller", {"zone.broken_low"}),
         "buying_candle": ("buyer", {"candle.prominent_buy"}), "selling_candle": ("seller", {"candle.sell"}),
         "volume_candle": (None, {"volume.definition", "volume.high", "volume.range"})}
UNCHECKABLE = {"fibonacci", "trend_line", "other"}   # need anchors or judgment this schema does not carry
REQUIRED = ("side", "zone_type", "timeframe", "formation_candles", "lo", "hi", "known_after_candle",
            "invalidation", "references", "uncertainty")
# Open methodological questions that touch a type whatever its numbers say (docs/EXPERT_QUESTIONS_ARABIC.md).
# Remove an entry only when a sourced answer or an owner ruling closes it.
OPEN_BY_TYPE = {"prior_high": ("expert_q1_which_highs_are_seller_zones", "expert_q2_what_makes_a_top"),
                "broken_high": ("expert_q2_what_makes_a_top",),
                "prior_low": ("expert_q2_what_makes_a_top",), "broken_low": ("expert_q2_what_makes_a_top",)}
PRICE_TOL = 0.0005   # relative: a boundary must be a printed price
ENGINE_LOOKBACK = 120
_REGISTRY = {r["id"]: r for r in json.loads(
    (Path(__file__).resolve().parents[1] / "runtime" / "COURSE_RULE_REGISTRY_V08.json").read_text(
        encoding="utf-8"))["rules"]}


def _result(category: int, claim: Dict[str, Any], **parts: Any) -> Dict[str, Any]:
    return {"zone_id": claim.get("id"), "category": category, "category_name": CATEGORIES[category],
            "counts_as_analytical_error": category == 5, "affects_v1_execution": False, **parts}


def _missing(claim: Dict[str, Any]) -> List[str]:
    missing = [k for k in REQUIRED if claim.get(k) in (None, "", [])
               and not (k == "references" and claim.get(k) == [])]
    unc = claim.get("uncertainty")
    if "uncertainty" not in missing and not (isinstance(unc, dict) and unc.get("level") in ("low", "medium", "high")
                                             and str(unc.get("note", "")).strip()):
        missing.append("uncertainty.level_and_note")
    inv = claim.get("invalidation")
    if "invalidation" not in missing and not (isinstance(inv, dict) and inv.get("status") in ("none", "closed_through")):
        missing.append("invalidation.status")
    if claim.get("zone_type") in ("broken_high", "broken_low") and not claim.get("breakout_candle"):
        missing.append("breakout_candle")
    if claim.get("timeframe") not in (None, *FRAMES):
        missing.append("timeframe_checkable (daily, 60m or 15m)")
    for key in ("formation_candles", "references", "retest_candles"):
        if claim.get(key) is not None and not (isinstance(claim[key], list)
                                               and all(isinstance(x, str) for x in claim[key])):
            missing.append(f"{key}_as_a_list_of_ids")
    for key in ("lo", "hi"):
        if key not in missing and not isinstance(claim.get(key), (int, float)):
            missing.append(f"{key}_numeric")
    return missing


def verify_zone(claim: Dict[str, Any], frames: Dict[int, List[Dict[str, Any]]], cutoff_ms: int,
                authors: Optional[Dict[int, str]] = None) -> Dict[str, Any]:
    """`frames` are raw bars by minutes; only those closed by `cutoff_ms` are ever read.
    `authors` maps group message ids to author names, so a "Mod" citation is never counted as support."""
    missing = _missing(claim)
    ztype = claim.get("zone_type")
    if ztype in UNCHECKABLE or (ztype and ztype not in TYPES):
        missing.append(f"zone_type_not_checkable:{ztype}")
    if missing:
        return _result(6, claim, missing=missing)

    frame = FRAMES[claim["timeframe"]]
    bars = [decorate(b) for b in frames.get(frame, []) if b["end"] <= cutoff_ms]
    index = {candle_id(b, frame): i for i, b in enumerate(bars)}
    side, lo, hi = claim["side"], float(claim["lo"]), float(claim["hi"])
    wrong: List[str] = []
    open_points: List[str] = []

    cited = list(claim["formation_candles"]) + [claim["known_after_candle"]]
    cited += [c for c in (claim.get("breakout_candle"),) if c] + list(claim.get("retest_candles") or [])
    cited += list(claim["invalidation"].get("candles") or [])
    absent = sorted({c for c in cited if c not in index})
    if absent:
        return _result(5, claim, contradictions=[f"candle_not_closed_by_the_cutoff:{c}" for c in absent])
    if lo > hi:
        return _result(5, claim, contradictions=["lower_boundary_above_upper"])
    if lo == hi:   # the engine does list these (candle closing at its high): a level, not an area
        open_points.append("zero_width_level")

    formation = sorted(index[c] for c in claim["formation_candles"])
    printed = [bars[i][k] for i in formation for k in "ohlc"]
    for name, value in (("lo", lo), ("hi", hi)):
        if not any(abs(value - p) <= p * PRICE_TOL for p in printed):
            wrong.append(f"{name}_is_not_a_price_of_the_formation_candles")
    lows_type = ztype in ("prior_low", "broken_low")
    pivot = (min if lows_type else max)(formation, key=lambda i: bars[i]["l" if lows_type else "h"])
    ref = bars[pivot]
    same = lambda a, b: abs(a - b) <= b * PRICE_TOL
    convention = ("low_to_high" if same(lo, ref["l"]) and same(hi, ref["h"])
                  else "body_top_to_high" if same(lo, max(ref["o"], ref["c"])) and same(hi, ref["h"])
                  else "low_to_close" if same(lo, ref["l"]) and same(hi, ref["c"]) else "other_printed_prices")
    if convention == "other_printed_prices" or len(formation) > 1:
        open_points.append("boundary_convention_not_in_source")
    known = index[claim["known_after_candle"]]
    if known < formation[-1]:
        wrong.append("known_after_candle_precedes_formation")

    is_swing = None
    if ztype in ("prior_high", "broken_high", "prior_low", "broken_low"):
        key = "l" if lows_type else "h"
        around = [bars[j][key] for j in (pivot - 1, pivot + 1) if 0 <= j < len(bars)]
        is_swing = len(around) == 2 and (ref[key] <= min(around) if lows_type else ref[key] >= max(around))
        if not is_swing:
            open_points.append("not_a_width1_swing_what_counts_as_a_top_is_open")
        elif known < pivot + 1:
            wrong.append("a_swing_is_not_knowable_before_the_next_candle_closes")
    elif pivot == 0:
        open_points.append("no_previous_close_to_classify_the_candle")
    else:
        change = (ref["c"] / bars[pivot - 1]["c"] - 1.0) * 100.0
        if ztype == "buying_candle" and change < THRESHOLD[frame]:
            wrong.append(f"change_{change:.2f}pct_is_below_the_buying_candle_threshold")
        if ztype == "selling_candle" and change > -THRESHOLD[frame]:
            wrong.append(f"change_{change:.2f}pct_is_not_a_selling_candle")
        if ztype == "volume_candle" and ref["v"] <= max(b["v"] for b in bars[max(0, pivot - 10):pivot]):
            open_points.append("volume_not_above_the_previous_10_candles_definition_is_visual")

    start = pivot + 1
    if ztype in ("broken_high", "broken_low"):
        brk = index[claim["breakout_candle"]]
        beyond = bars[brk]["c"] < ref["l"] if ztype == "broken_low" else bars[brk]["c"] > ref["h"]
        if brk <= pivot or not beyond:
            wrong.append("breakout_candle_does_not_close_beyond_the_formation_candle")
        start = brk + 1
    elif claim.get("breakout_candle"):
        open_points.append("breakout_cited_for_a_type_without_one")
    for c in claim.get("retest_candles") or []:
        i = index[c]
        if i < start or not (bars[i]["l"] <= hi and bars[i]["h"] >= lo):
            wrong.append(f"not_a_retest:{c}")

    through = [i for i in range(start, len(bars)) if (bars[i]["c"] < lo if side == "buyer" else bars[i]["c"] > hi)]
    declared = claim["invalidation"]
    if declared["status"] == "none" and through:
        wrong.append(f"denies_a_close_through_the_zone:{candle_id(bars[through[0]], frame)}")
    if declared["status"] == "closed_through":
        if not through:
            wrong.append("declares_a_close_through_that_did_not_happen")
        for c in declared.get("candles") or []:
            if index[c] not in through:
                wrong.append(f"cited_candle_did_not_close_through:{c}")
        open_points.append("closed_through_earlier_whether_a_reclaim_restores_it_is_open")
    normal_side, rules = TYPES[ztype]
    if side not in ("buyer", "seller"):
        wrong.append("side_must_be_buyer_or_seller")
    elif normal_side and side != normal_side:
        open_points.append("side_differs_from_the_registry_reading_of_this_type")

    refs = [str(r) for r in claim["references"]]
    mod_cited = [r for r in refs if r.startswith("g#") and r[2:].isdigit()
                 and str((authors or {}).get(int(r[2:]), "")).startswith("Mod")]
    supported = any(r in rules and r in _REGISTRY and _REGISTRY[r].get("expert") == "Abu Abdullah" for r in refs)
    facts = {"boundary_convention": convention, "is_width1_swing": is_swing,
             "closes_through_zone": [candle_id(bars[i], frame) for i in through][:5],
             "close_through_count": len(through)}
    reference = {"teacher_registry_rule_covers_type": supported, "cited": refs, "mod_messages_not_counted": mod_cited,
                 "free_references_not_verified": [r for r in refs if r not in _REGISTRY]}
    in_scope = claim["timeframe"] in ("60m", "daily") and (ztype, side) in (("broken_high", "buyer"),
                                                                           ("prior_high", "seller"))
    parts = {"facts": facts, "reference": reference, "v1_scope": in_scope, "open_points": open_points,
             "claimant_uncertainty": claim["uncertainty"], "engine_inventory": None, "engine_limit": None}
    if wrong:
        return _result(5, claim, contradictions=wrong, **parts)

    if in_scope:
        detect = detect_broken_high_buyer_zones if ztype == "broken_high" else detect_unbroken_seller_zones
        label = claim["timeframe"]
        match = lambda zones: any(abs(z["lo"] - lo) <= lo * ZONE_MATCH_TOL and abs(z["hi"] - hi) <= hi * ZONE_MATCH_TOL
                                  for z in zones)
        listed = match(detect(bars[-ENGINE_LOOKBACK:], label, cutoff_ms))
        parts["engine_inventory"] = listed
        if not listed and match(detect(bars, label, cutoff_ms)):
            parts["engine_limit"] = f"outside_the_{ENGINE_LOOKBACK}_candle_lookback"
            return _result(4, claim, **parts)
        if not listed:
            expected = "low_to_high" if ztype == "broken_high" else "body_top_to_high"
            open_points.append("boundaries_differ_from_the_engine_convention" if convention != expected
                               else "engine_also_requires_departure_or_a_later_break")
    open_points.extend(OPEN_BY_TYPE.get(ztype, ()))
    if open_points or not supported:
        if not supported:
            open_points.append("no_teacher_registry_reference_for_this_type")
        return _result(2, claim, **parts)
    return _result(1 if in_scope else 3, claim, **parts)


def claim_from_engine(zone: Dict[str, Any], bars: List[Dict[str, Any]], frame: int, cutoff_ms: int) -> Dict[str, Any]:
    """An engine zone written in the claim schema (round-trip check and an example of the schema)."""
    closed = [decorate(b) for b in bars if b["end"] <= cutoff_ms]
    broken = zone["kind"] == "broken_high"
    body = lambda b: b["l"] if broken else max(b["o"], b["c"])
    i = next(j for j, b in enumerate(closed) if b["h"] == zone["hi"] and body(b) == zone["lo"])
    claim = {"id": f"engine-{zone['kind']}", "side": "buyer" if broken else "seller", "zone_type": zone["kind"],
             "timeframe": zone["timeframe"], "formation_candles": [candle_id(closed[i], frame)],
             "lo": zone["lo"], "hi": zone["hi"], "known_after_candle": candle_id(closed[i + 1], frame),
             "invalidation": {"status": "none", "candles": []}, "references": [f"zone.{zone['kind']}"],
             "uncertainty": {"level": "medium", "note": "engine construction rule, not a judgment of relevance"}}
    if broken:
        claim["breakout_candle"] = candle_id(next(b for b in closed[i + 2:] if b["c"] > zone["hi"]), frame)
    return claim

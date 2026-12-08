"""V2-HYPOTHESIS-01 research signals: the V1 gates with switches. Research only; nothing active imports this.

With every switch at its default, `evaluate` returns the same `V1Observation` as `evaluate_v1_setup`
(`scripts/v2_experiment.py parity` checks every development close). All inputs are closed candles up to the cutoff.
It imports the frozen engine, which loads `runtime/ptdp.py` at import time and never calls it.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence

from core import deterministic_engine as de
from core.structural_trend import TREND_WINDOW, UP_STRUCTURE
from methodology_v12 import Candle, mother_sequence

MAX_ENUMERATED = 80  # the observation layer's existing window (core/perception.py PARAMS)


@dataclass(frozen=True)
class PatternRule:
    min_len: int = 4
    max_len: int = 10
    cross_session: bool = False
    separate_sweep: bool = False   # True: the mother low must break before the confirmation candle
    every_mother: bool = False     # False: V1's choice, the shortest match only


@dataclass(frozen=True)
class ZoneRule:
    seller_k: int = 1
    buyer_k: int = 1
    reclaim: bool = False


V1_PATTERN, V1_ZONES = PatternRule(), ZoneRule()


def _hhmm(ms: int) -> int:
    t = datetime.fromtimestamp(ms / 1000.0, tz=de.ET)
    return t.hour * 60 + t.minute


def _joins(a: Dict[str, Any], b: Dict[str, Any], step: int) -> bool:
    if a.get("short_session_bar") or b.get("short_session_bar") or a["end"] - a["t"] != step or b["end"] - b["t"] != step:
        return False
    if a["et_date"] == b["et_date"]:
        return a["end"] == b["t"]
    return a["et_date"] < b["et_date"] and _hhmm(a["end"]) == 960 and _hhmm(b["t"]) == 570


def completed_mothers(bars: Sequence[Dict[str, Any]], frame: int) -> List[Dict[str, Any]]:
    """Every mother whose fakey completes on the last bar, shortest first (3 to 80 candles, may cross sessions)."""
    step, n, out = de.FRAME_STEPS_MS[frame], len(bars), []
    if n < 3:
        return out
    last, highest_between = bars[-1], float("-inf")
    for length in range(2, min(MAX_ENUMERATED, n) + 1):
        s = n - length
        if not _joins(bars[s], bars[s + 1], step):
            break
        if length < 3:
            continue
        highest_between = max(highest_between, bars[s + 1]["c"])
        high = bars[s]["h"]
        # necessary for completion on the last bar: no earlier close above the mother high, and the last one is above
        if not (highest_between <= high < last["c"]):
            continue
        seq = list(bars[s:])
        ms = mother_sequence([Candle(b["o"], b["h"], b["l"], b["c"], closed=True, session="regular") for b in seq])
        if ms.get("state") != "complete" or ms.get("pattern") != "fakey" or ms.get("index") != length - 1:
            continue
        low_at = min(range(length), key=lambda i: seq[i]["l"])
        out.append({"len": length, "seq": seq, "mother_high": float(ms["reference"]),
                    "observed_low": float(ms["observed_low"]), "inside_count": int(ms["inside_count"]),
                    "cross": seq[0]["et_date"] != seq[-1]["et_date"],
                    "separate_sweep": any(b["l"] < seq[0]["l"] for b in seq[1:-1]),
                    "low_t": seq[low_at]["t"], "candles_after_low": length - 1 - low_at})
    return out


def select(mothers: Sequence[Dict[str, Any]], rule: PatternRule) -> List[Dict[str, Any]]:
    kept = [m for m in mothers if rule.min_len <= m["len"] <= rule.max_len
            and (rule.cross_session or not m["cross"]) and (not rule.separate_sweep or m["separate_sweep"])]
    return kept if rule.every_mother else kept[:1]


def _pivot_highs(closed: Sequence[Dict[str, Any]], k: int) -> List[int]:
    return [i for i in range(k, len(closed) - k)
            if closed[i]["h"] >= max(b["h"] for b in [*closed[i - k:i], *closed[i + 1:i + k + 1]])]


def buyer_zones(bars, label: str, cutoff_ms: int, k: int = 1, reclaim: bool = False) -> List[Dict[str, Any]]:
    """`detect_broken_high_buyer_zones` with pivot width k and, optionally, reclaimed zones."""
    closed = [b for b in bars if b["end"] <= cutoff_ms]
    if len(closed) < 5:
        return []
    n, out = len(closed), []
    for i in _pivot_highs(closed, k):
        lo, hi = closed[i]["l"], closed[i]["h"]
        brk = next((j for j in range(i + k + 1, n) if closed[j]["c"] > hi), None)
        reclaimed = False
        while brk is not None:
            lost = next((j for j in range(brk + 1, n) if closed[j]["c"] < lo), None)
            if lost is None or not reclaim:
                break
            brk, reclaimed = next((j for j in range(lost + 1, n) if closed[j]["c"] > hi), None), True
        if brk is None:
            continue
        dep = next((d for d in range(brk + 1, n) if closed[d]["h"] > hi), None)
        if dep is None or any(closed[j]["c"] < lo for j in range(brk + 1, n)):
            continue
        zone = {"kind": "broken_high", "rule_id": "zone.broken_high", "type_ar": "قمة مخترقة", "timeframe": label,
                "timeframe_spoken": "على الساعة" if label == "60m" else "على اليومي", "lo": lo, "hi": hi,
                "formed": closed[i]["et_date"], "pivot_t": closed[i]["t"], "known_at": closed[i + k]["end"],
                "broken_at": closed[brk]["end"], "departed_at": closed[dep]["end"],
                "htf_retested": any(closed[r]["l"] <= hi and closed[r]["c"] >= lo for r in range(dep, n))}
        if reclaimed:
            zone["touch_from"] = closed[dep]["end"]  # reclaim, then departure, then the retest
        out.append(zone)
    return out


def seller_zones(bars, label: str, cutoff_ms: int, k: int = 1) -> List[Dict[str, Any]]:
    """`detect_unbroken_seller_zones` with pivot width k (known only after the k-th later candle closes)."""
    closed = [b for b in bars if b["end"] <= cutoff_ms]
    if len(closed) < 4:
        return []
    out = []
    for i in _pivot_highs(closed, k):
        b = closed[i]
        if any(closed[j]["c"] > b["h"] for j in range(i + k + 1, len(closed))):
            continue
        out.append({"kind": "prior_high", "rule_id": "zone.prior_high", "type_ar": "قمة سابقة", "timeframe": label,
                    "lo": max(b["o"], b["c"]), "hi": b["h"], "formed": b["et_date"], "known_at": closed[i + k]["end"]})
    return out


def zone_sets(h1, daily, cutoff_ms: int, rule: ZoneRule):
    buyers = (buyer_zones(h1[-120:], "60m", cutoff_ms, rule.buyer_k, rule.reclaim)
              + buyer_zones(daily[-120:], "daily", cutoff_ms, rule.buyer_k, rule.reclaim))
    sellers = (seller_zones(h1[-120:], "60m", cutoff_ms, rule.seller_k)
               + seller_zones(daily[-120:], "daily", cutoff_ms, rule.seller_k))
    return buyers, sellers


def legacy_trends(h1, daily) -> Dict[str, str]:
    return {"daily": de.zones_trend(daily[-80:], lookback=1)["dir"] if len(daily) >= 5 else "unknown",
            "60m": de.zones_trend(h1[-80:], lookback=1)["dir"] if len(h1) >= 5 else "unknown"}


def gate_facts(mother: Dict[str, Any], buyers, sellers, legacy: Dict[str, str]) -> Dict[str, Any]:
    """The V1 arithmetic for one mother, as separate pass/fail facts."""
    seq = mother["seq"]
    entry, stop, mother_high = float(seq[-1]["c"]), mother["observed_low"], mother["mother_high"]
    pattern_stop_pct = ((mother_high - stop) / mother_high * 100.0) if mother_high > 0 else 999.0
    stop_pct = ((entry - stop) / entry * 100.0) if entry > 0 else 999.0
    risk = entry - stop
    touched = [z for z in buyers if de._touch_recent_bars(
        z, seq, tol=0.0, min_bar_start_ms=z.get("touch_from", z.get("broken_at")))]
    zone = max(touched, key=lambda z: z["hi"]) if touched else None
    inside = [z for z in sellers if z["lo"] <= entry <= z["hi"]]
    conflicting = ([z for z in sellers if z["lo"] <= zone["hi"] and z["hi"] >= zone["lo"]] if zone is not None else [])
    above = sorted((z for z in sellers if z["lo"] > entry), key=lambda z: z["lo"])
    nearest = above[0] if above else None
    rr = ((nearest["lo"] - entry) / risk) if (nearest and risk > 0) else None
    width = ((zone["hi"] - zone["lo"]) / zone["hi"] * 100.0) if zone is not None and zone["hi"] > 0 else 0.0
    return {"entry": entry, "stop": stop, "risk": risk, "pattern_stop_pct": pattern_stop_pct, "stop_pct": stop_pct,
            "buyer_zone": zone, "buyer_zones_touched": len(touched), "nearest": nearest, "rr": rr, "above": above,
            "stop_pattern": risk <= 0 or pattern_stop_pct > 3.0, "stop_exec": stop_pct > 3.0,
            "no_bz": zone is None, "below_bz": zone is not None and entry < zone["lo"],
            "legacy_down": "down" in legacy.values(), "inside_seller": bool(inside), "conflicting": bool(conflicting),
            "clearance": nearest is not None and rr is not None and rr < 2.0, "wide": width > 8.0}


def _opposing(f: Dict[str, Any]) -> List[Dict[str, Any]]:
    out = []
    if f["legacy_down"] or f["inside_seller"]:
        out.append({"factor_ar": "وجود سلبية على الفاصل الأكبر أو تداخل نقطة الدخول مع منطقة بائعين",
                    "kind": "timeframe_conflict", "blocking": True, "why_not_blocking_ar": ""})
    if f["conflicting"]:
        out.append({"factor_ar": "وجود منطقة بائع غير مخترقة متداخلة داخل منطقة المشتري (سياسة هندسية V1)",
                    "kind": "seller_zone", "blocking": True, "why_not_blocking_ar": ""})
    if f["clearance"]:
        out.append({"factor_ar": f"منطقة بائع عند {f['nearest']['lo']:.2f} أقرب من {2.0:g}R (سياسة هندسية)",
                    "kind": "seller_zone", "blocking": True, "why_not_blocking_ar": ""})
    return out


def engine_disqualifiers(f: Dict[str, Any]) -> List[str]:
    codes = (("STOP_GT_3.0PCT", f["stop_pattern"]), ("EXECUTION_STOP_RISK_GT_3.0PCT", f["stop_exec"]),
             ("NO_RETESTED_BROKEN_HIGH_BUYER_ZONE", f["no_bz"]), ("CONFIRM_CLOSE_BELOW_BUYER_ZONE", f["below_bz"]),
             ("HTF_NEGATIVITY_PRESENT", f["legacy_down"] or f["inside_seller"]),
             ("CONFLICTING_SELLER_INSIDE_BUYER_ZONE", f["conflicting"]),
             ("OPPOSING_SELLER_LT_2R_POLICY", f["clearance"]))
    return [code for code, hit in codes if hit]


def evaluate(symbol: str, frames, cutoff_ms: int, ltf_frame: int = 15,
             pattern_rule: PatternRule = V1_PATTERN, zone_rule: ZoneRule = V1_ZONES) -> de.V1Observation:
    """V1Observation for the first selected mother. With default rules this must equal `evaluate_v1_setup`."""
    ltf = [b for b in frames.get(ltf_frame, []) if b["end"] <= cutoff_ms]
    h1 = [b for b in frames.get(60, []) if b["end"] <= cutoff_ms]
    daily = [b for b in frames.get(1440, []) if b["end"] <= cutoff_ms]
    blank = dict(htf_trends={}, buyer_zone=None, seller_zone=None, pattern=None, entry_ref=None, stop_ref=None,
                 stop_pct=None, target_ref=None, rr_to_seller=None, opposing_evidence=(), rule_ids=())
    base = dict(symbol=symbol, cutoff_ms=cutoff_ms, ltf_frame=ltf_frame, eligible=False)
    missing = []
    if len(daily) < 10 and len(h1) < 10:
        missing.append("insufficient_htf_history")
    if not ltf or ltf[-1]["end"] != cutoff_ms:
        missing.append("no_closed_ltf_bar_at_cutoff")
    if missing:
        return de.V1Observation(**base, **blank, status="ABSTAIN", reason_code=missing[0], disqualifiers=(),
                                missing_evidence=tuple(missing))
    chosen = select(completed_mothers(ltf, ltf_frame), pattern_rule)
    if not chosen:
        return de.V1Observation(**base, **blank, status="NO_CANDIDATE", reason_code="no_completed_bullish_fakey",
                                disqualifiers=(), missing_evidence=())
    m = chosen[0]
    legacy = legacy_trends(h1, daily)
    f = gate_facts(m, *zone_sets(h1, daily, cutoff_ms, zone_rule), legacy)
    seq = m["seq"]
    cand = {"frame": ltf_frame, "previous_t": seq[0]["t"], "t": seq[-1]["t"], "known_at": seq[-1]["end"],
            "pattern": "fakey", "reference": m["mother_high"], "course_rule": "pattern.fakey"}
    # qualification_v5 rejects any session boundary, so it is only consulted for same-session sequences
    q = None if m["cross"] else de.evaluate_canonical_candidate({ltf_frame: ltf}, cutoff_ms, cand)
    pattern = {"candidate": cand, "qualification_v5": q, "sequence_bars": seq, "mother_high": m["mother_high"],
               "observed_low": m["observed_low"], "inside_count": m["inside_count"], "entry_ref": f["entry"],
               "stop_ref": f["stop"]}
    target = f["entry"] + 2.0 * f["risk"] if f["risk"] > 0 else None
    common = dict(htf_trends=legacy, buyer_zone=f["buyer_zone"], seller_zone=f["nearest"], pattern=pattern,
                  entry_ref=round(f["entry"], 4), stop_ref=round(f["stop"], 4), stop_pct=round(f["stop_pct"], 4),
                  target_ref=round(target, 4) if target else None,
                  rr_to_seller=round(f["rr"], 3) if f["rr"] is not None else None,
                  opposing_evidence=tuple(_opposing(f)), pattern_stop_pct=round(f["pattern_stop_pct"], 4))
    dq = engine_disqualifiers(f)
    if not dq and f["buyer_zone"] is not None and f["wide"]:
        return de.V1Observation(
            **base, **common, status="ABSTAIN", reason_code="UNRESOLVED_EXTREME_ZONE_AMBIGUITY", disqualifiers=(),
            missing_evidence=("unresolved_extreme_zone_width_ambiguity",),
            rule_ids=("pattern.fakey", "zone.broken_high", "method.stop"),
            notes=("Engineering uncertainty ABSTAIN: no teacher numeric max HTF zone width exists; "
                   "extreme zone width escalates as unresolved ambiguity rather than forced rejection.",))
    return de.V1Observation(
        **{**base, "eligible": not dq}, **common, status="QUALIFIED" if not dq else "REJECTED",
        reason_code="v1_bullish_fakey_qualified" if not dq else dq[0], disqualifiers=tuple(dq), missing_evidence=(),
        rule_ids=("pattern.fakey", "zone.broken_high", "method.stop", "method.entry"),
        notes=("Approved V1 engineering policies applied (inner-SZ ban, confirm>=bz.lo, independent execution risk limit, "
               "2R clearance/target, protective touch stop) without asserting engineering limits as teacher rules.",))


# --- trend settings ---------------------------------------------------------------------------------------------
# `pivots`, `classify` and ALIGN are the definitions of scripts/trend_sensitivity.py (equality is tested). They are
# repeated because that script imports the replay server, which research outcome code must not load.
def pivots(bars, k):
    highs, lows = [], []
    for i in range(k, len(bars) - k):
        side = bars[i - k:i] + bars[i + 1:i + k + 1]
        if bars[i]["h"] >= max(b["h"] for b in side):
            highs.append((i, bars[i]["h"]))
        if bars[i]["l"] <= min(b["l"] for b in side):
            lows.append((i, bars[i]["l"]))
    return highs, lows


def classify(bars, k):
    bars = bars[-TREND_WINDOW:]
    highs, lows = pivots(bars, k)
    if len(highs) < 2 or len(lows) < 2:
        return "INSUFFICIENT"
    (_, h1), (ih, h2), (_, l1), (il, l2) = highs[-2], highs[-1], lows[-2], lows[-1]
    close = bars[-1]["c"]
    if h2 < h1 and l2 < l1:
        return "ESTABLISHED_DOWN"
    if h2 > h1 and l2 > l1:
        if close < l2:
            return "UNDETERMINED"
        return "CORRECTIVE_IN_UPTREND" if ih > il and close < h2 else "ESTABLISHED_UP"
    return "UNDETERMINED"


ALIGN = {
    "strict_both": lambda d, h: d in UP_STRUCTURE and h in UP_STRUCTURE,
    "daily_up_60m_not_down": lambda d, h: d in UP_STRUCTURE and h != "ESTABLISHED_DOWN",
    "daily_up_60m_info_only": lambda d, h: d in UP_STRUCTURE,
}


def trend_states(h1, daily) -> Dict[int, tuple]:
    return {k: (classify(daily, k), classify(h1, k)) for k in (1, 2, 3)}


def blockers(f: Dict[str, Any], states: Dict[int, tuple], trend: str, clearance: bool = True) -> List[str]:
    """Why a mother is not eligible. trend: "V1" (legacy label gate + D-117), "ENGINE" (engine only), or
    "<alignment>:<k>" (that structural rule replaces both trend gates, as in the trend sensitivity study)."""
    out = [name for name, hit in (("pattern_stop_gt_3pct", f["stop_pattern"]), ("execution_stop_gt_3pct", f["stop_exec"]),
                                  ("no_retested_buyer_zone", f["no_bz"]), ("close_below_buyer_zone", f["below_bz"]),
                                  ("entry_inside_seller", f["inside_seller"]), ("seller_inside_buyer_zone", f["conflicting"]),
                                  ("seller_nearer_than_2R", clearance and f["clearance"])) if hit]
    if trend in ("V1", "ENGINE"):
        if f["legacy_down"]:
            out.append("legacy_trend_down")
        if trend == "V1" and not ALIGN["strict_both"](*states[1]):
            out.append("d117_structure_not_up")
    else:
        name, k = trend.split(":")
        if not ALIGN[name](*states[int(k)]):
            out.append("structure_rule_not_met")
    if not out and f["wide"]:
        out.append("zone_wider_than_8pct_abstain")
    return out

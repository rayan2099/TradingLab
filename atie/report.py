"""Assemble the PTDP v1.0 pre-trade report for an ENTER from (a) what the MODEL wrote and (b) what the HOST can compute.

HOST fills only mechanical fields: header, times, price numbers echoed from the model, costs, sizing, orders, methodology refs for rule ids
the model cited (registry term and source), templated cancel and gap-risk statements that contain no market judgment.
MODEL supplies every analytical sentence (Arabic): trend, zone state and why, trigger description, opposing evidence, golden-rule statement,
scenarios, reasons, invalidation. If a required model field is missing the report is NOT completed on the model's behalf: it becomes
`insufficient_data` (no permit) and the reason is recorded."""
from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

_RT = str(Path(__file__).resolve().parents[1] / "runtime")
if _RT not in sys.path:
    sys.path.insert(0, _RT)

import terms_v53 as T  # noqa: E402
from evidence_v52 import RULE_BY_ID  # noqa: E402
from ptdp import APPROVAL_QUESTION_AR, size_for_risk  # noqa: E402
from ptdp_builder import _ref, tf_ar  # noqa: E402

ET = ZoneInfo("America/New_York")
ZONE_STATES = ("بكر", "مختبرة", "مخترقة", "ملغاة")
OPP_KINDS = {"seller_zone", "unresolved_negative", "timeframe_conflict", "volume_liquidity", "incomplete_pattern", "unconfirmed_break", "spread", "news_gap", "other"}
REQUIRED_PRETRADE = ("trend_ar", "zone", "trigger", "golden_rule", "opposing", "stop_reason_ar", "target_rationale_ar", "scenarios", "reasons_ar", "invalidate_if_ar")


def iso_et(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000.0, ET).isoformat()


def missing_fields(pt: Optional[Dict[str, Any]]) -> List[str]:
    if not isinstance(pt, dict):
        return ["pretrade"]
    miss = [k for k in REQUIRED_PRETRADE if not pt.get(k)]
    z, tg, g, sc = pt.get("zone") or {}, pt.get("trigger") or {}, pt.get("golden_rule") or {}, pt.get("scenarios") or {}
    miss += [f"zone.{k}" for k in ("lo", "hi", "rule_id", "type_ar", "timeframe", "state", "why_ar", "state_evidence_ar") if z.get(k) in (None, "")]
    miss += [f"trigger.{k}" for k in ("rule_id", "tf", "at", "level", "candles", "detail_ar", "pattern_low", "relation_ar") if tg.get(k) in (None, "", [])]
    miss += [f"golden_rule.{k}" for k in ("kind", "factor_ar", "how_ar") if not g.get(k)]
    miss += [f"scenarios.{k}" for k in ("positive_ar", "negative_ar", "neutral_ar") if not sc.get(k)]
    return miss


def verify_trigger(tg: Dict[str, Any], bars15: List[Dict[str, Any]], cutoff_ms: int) -> List[str]:
    """Host-checked facts about the trigger the model describes: the candles exist and are closed, and the last one closed above the level."""
    errs = []
    if tg.get("tf") != 15:
        return ["trigger.tf must be 15 in ATIE-001"]
    by_end = {iso_et(b["end"]): b for b in bars15 if b["end"] <= cutoff_ms}
    last = None
    for c in tg.get("candles") or []:
        b = by_end.get(c)
        if b is None:
            errs.append(f"trigger candle {c} is not a closed 15m bar at the cutoff")
        last = b or last
    if tg.get("at") not in by_end:
        errs.append(f"trigger.at {tg.get('at')} is not a closed 15m bar end at the cutoff")
    elif by_end[tg["at"]]["c"] <= float(tg["level"]):
        errs.append("trigger bar did not close above the stated level")
    return errs


def assemble(*, report_id: str, protocol: str, symbol: str, plan: Dict[str, Any], pt: Dict[str, Any], analysis_ms: int, equity: float, cash: float,
             costs: Dict[str, float], max_risk_pct: float, rule_ids: List[str], chart_to: str, valid_minutes: int = 30) -> Tuple[Dict[str, Any], List[str]]:
    miss = missing_fields(pt)
    now_iso = iso_et(analysis_ms)
    base = {"schema": "tradinglab.ptdp.v1", "report_id": report_id, "mode": "historical_experiment", "experimental_protocol": protocol,
            "agent": {"name": "atie-001 agent", "model": None, "version": "atie_v1"},
            "header": {"asset_name": symbol, "symbol": symbol, "market": "US", "price": plan["entry"], "currency": "USD", "analysis_time": now_iso,
                       "timezone": "America/New_York", "data_cutoff": now_iso, "data_source": "Alpaca SIP historical bars (offline replay)",
                       "market_status": "مفتوح", "opportunity_type": "شراء", "side": "long", "pattern_status": "مكتمل"},
            "methodology_refs": [], "evidence": {"charts": [{"timeframe": "15m", "to": chart_to, "ref": "closed bars"}], "notes": "تقرير من وكيل مستقل، الأرقام من الشموع المغلقة فقط"}}
    if miss:
        base["header"]["pattern_status"] = "غير موجود"
        base["decision"] = {"status": "insufficient_data", "reasons_ar": ["بيانات التقرير ناقصة، لم يكملها النظام نيابة عن الوكيل"]}
        return base, miss
    z, tg, g = pt["zone"], pt["trigger"], pt["golden_rule"]
    rid = tg["rule_id"]
    if rid not in RULE_BY_ID:
        base["decision"] = {"status": "insufficient_data", "reasons_ar": ["قاعدة الدخول غير موجودة في السجل"]}
        return base, [f"trigger.rule_id {rid!r} is not in the course rule registry"]
    tfs, name = tf_ar(tg["tf"]), T.spoken_term(rid)
    entry, stop, target = float(plan["entry"]), float(plan["stop"]), float(plan["target"])
    qty = size_for_risk(entry, stop, equity, costs, max_risk_pct)
    fee_rate = costs.get("commission_pct", 0.0) + costs.get("slippage_pct", 0.0)
    qty = min(qty, max(0.0, cash / (entry * (1 + fee_rate)))) if cash is not None else qty
    cited, seen = [], set()
    for r in [rid] + [x for x in rule_ids if x != rid]:
        if r in RULE_BY_ID and r not in seen:
            seen.add(r); cited.append(_ref(r, "قاعدة استشهد بها الوكيل في تحليله"))
    if z.get("rule_id") in RULE_BY_ID and z["rule_id"] not in seen:
        cited.append(_ref(z["rule_id"], "منطقة استشهد بها الوكيل"))
    cited.append(_ref("method.stop", pt["stop_reason_ar"]))
    pos = {"present": True, "factor_ar": g["factor_ar"], "how_ar": g["how_ar"], "at": tg["at"], "level": tg["level"], "by_close": True, "complete": True}
    neg = {"present": False, "how_ar": "الوكيل لم يعتمد على هذا الجانب"}
    gr = {"positive": pos, "negation_of_negative": neg} if g["kind"] == "positive" else {"positive": neg, "negation_of_negative": pos}
    opp = []
    for o in pt["opposing"]:
        kind = o.get("kind") if o.get("kind") in OPP_KINDS else "other"
        opp.append({"factor_ar": o.get("factor_ar", ""), "kind": kind, "blocking": bool(o.get("blocking")), "why_not_blocking_ar": o.get("why_not_blocking_ar", "")})
    base.update({
        "htf": {"trend_ar": pt["trend_ar"], "timeframe": z["timeframe"],
                "buyer_zone": {"lo": z["lo"], "hi": z["hi"], "type_ar": z["type_ar"], "rule_id": z["rule_id"], "timeframe": z["timeframe"], "formed": z.get("formed", ""), "why_ar": z["why_ar"]},
                "seller_zone": pt.get("seller_zone"), "zone_state": z["state"], "zone_state_evidence_ar": z["state_evidence_ar"], "why_here_ar": z["why_ar"]},
        "golden_rule": gr,
        "entry_trigger": {"rule_id": rid, "timeframe": f"{tg['tf']}m", "at": tg["at"], "level": tg["level"], "description_ar": f"{name} {tfs}. {tg['detail_ar']}"},
        "patterns": [{"rule_id": rid, "name_ar": name, "timeframe": f"{tg['tf']}m", "candles": list(tg["candles"]), "levels": {"line": tg["level"], "pattern_low": tg["pattern_low"]},
                      "confirm_level": tg["level"], "invalidation_level": tg["pattern_low"], "volume_ar": tg.get("volume_ar") or T.VOLUME_NOTE_AR, "relation_to_htf_ar": tg["relation_ar"]}],
        "confluence_ar": pt.get("confluence_ar") or "نموذج واحد حسب تحليل الوكيل",
        "opposing_evidence": opp,
        "execution_plan": {"capital": round(equity, 4), "orders": [{"price": entry, "qty": qty if qty > 0 else 0.0, "type": "next_open", "validity_ar": "أمر واحد عند فتح الشمعة التالية"}],
                           "allocation_rationale_ar": "", "cancel_conditions_ar": f"نلغي إذا فتح السعر تحت {stop:.2f} أو انتهت صلاحية الفرصة"},
        "risk": {"stop": {"level": stop, "reason_ar": pt["stop_reason_ar"], "confirm_timeframe": f"{tg['tf']}m", "mechanism": "touch"}, "costs": costs,
                 "gap_risk_ar": "الوقف بالملامسة، لكن الفجوة عند الافتتاح ممكن تتجاوز الوقف وتزيد الخسارة", "portfolio_impact_ar": "المخاطرة محسوبة من رأس المال الحالي"},
        "targets": {"first": {"price": target, "rationale_ar": pt["target_rationale_ar"], "exit_fraction": 1.0}, "next": [], "management_ar": "الخروج بالكمية كلها عند الهدف أو حسب إدارة الوكيل"},
        "scenarios": {"positive_ar": pt["scenarios"]["positive_ar"], "negative_ar": pt["scenarios"]["negative_ar"], "neutral_ar": pt["scenarios"]["neutral_ar"],
                      "partial_fill_ar": "أمر واحد فقط، لا تنفيذ جزئي"},
        "methodology_refs": cited,
        "decision": {"status": "rejected" if any(o["blocking"] for o in opp) else "complete_awaiting_approval", "reasons_ar": list(pt["reasons_ar"]),
                     "valid_until": (datetime.fromisoformat(now_iso) + timedelta(minutes=valid_minutes)).isoformat(), "invalidate_if_ar": pt["invalidate_if_ar"],
                     "approval_question_ar": APPROVAL_QUESTION_AR},
    })
    return base, []

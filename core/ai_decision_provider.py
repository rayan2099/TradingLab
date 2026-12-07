"""Offline-prepared genuine AI DecisionProvider for V1 Bullish Fakey reasoning.

Key design guarantees:
1. Blinded Observation Input: the AI receives ONLY verified causal market observations,
   HTF structure, buyer/seller zones, pattern measurements, volume rank evidence,
   factual opposing distances, and Abu Abdullah's methodology rules/sources.
   It NEVER receives expected answers, ground-truth labels, or deterministic final
   qualification verdicts (`eligible`, `QUALIFIED`/`REJECTED`, or `disqualifiers`).
2. Strict Spending & Network Safeguards: defaults to offline/replay mode (`allow_network=False`,
   `max_budget_usd=0.0`). Any live call attempt without explicit authorization raises
   `InferenceAuthorizationError`.
3. Non-Overridable Deterministic & PTDP Safety: raw AI predictions are preserved separately
   from gated decisions; deterministic V1 disqualifiers, citation/evidence failures,
   Arabic/terminology checks, contradictions, and PTDP cannot be overridden by the AI.
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Protocol, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
for p in (str(REPO_ROOT), str(REPO_ROOT / "runtime"), str(REPO_ROOT / "learning")):
    if p not in sys.path:
        sys.path.insert(0, p)

import terms_v53 as T  # noqa: E402
from chart_v53 import volume_rank  # noqa: E402
from core.deterministic_engine import (  # noqa: E402
    DecisionResult,
    V1Observation,
    causal_pivots_k1,
    detect_broken_high_buyer_zones,
    detect_unbroken_seller_zones,
    ms_to_utc_iso,
    scan_bullish_fakey_at,
)
from core.response_parser import parse_model_response  # noqa: E402
from evidence_v52 import RULE_BY_ID  # noqa: E402
from g1_recovery import reject_constant, unique_object  # noqa: E402
from zones import trend as zones_trend  # noqa: E402

V1_METHODOLOGY_RULE_IDS: Tuple[str, ...] = (
    "zone.buyer",
    "zone.broken_high",
    "zone.seller",
    "zone.prior_high",
    "zone.uptrend",
    "zone.downtrend",
    "zone.opposite",
    "pattern.fakey",
    "method.entry",
    "method.stop",
    "volume.definition",
)

PROPOSED_INFERENCE_SPEC: Dict[str, Any] = {
    "model_id": "deepseek-chat",
    "fallback_model_id": None,
    "endpoint": "https://api.deepseek.com/chat/completions",
    "endpoint_capabilities": {
        "thinking_disabled_mode": True,
        "json_object_response_format": True,
        "text_only_verified_observations": True,
        "note": "Repository baselines (CURRENT_STATE.md / ARCHITECTURE.md) use non-thinking JSON mode on structured deterministic facts rather than raw pixel vision.",
    },
    "max_requests": 40,
    "max_input_tokens_per_request": 5500,
    "max_output_tokens_per_request": 1200,
    "pricing_usd_per_1m": {"input_cache_miss": 0.28, "output": 0.42},
    "worst_case_cost_usd": round((40 * 5500 / 1_000_000.0) * 0.28 + (40 * 1200 / 1_000_000.0) * 0.42, 4),
    "current_authorized_budget_usd": 0.0,
}


class InferenceAuthorizationError(PermissionError):
    """Raised when live inference is attempted without explicit owner authorization/budget."""


class InferenceTransport(Protocol):
    """Pluggable transport returning raw OpenAI-compatible JSON envelope string."""

    def complete(self, request_payload: Dict[str, Any]) -> str:
        ...


class DisabledNetworkTransport:
    """Default offline guard preventing accidental paid inference."""

    def complete(self, request_payload: Dict[str, Any]) -> str:
        raise InferenceAuthorizationError(
            "Live inference is disabled (current spending authorization = $0.00). "
            "Supply an explicit OfflineReplayTransport or owner-authorized live transport."
        )


class OfflineReplayTransport:
    """Deterministic offline transport for recorded or mock OpenAI-compatible JSON envelopes."""

    def __init__(self, responses_by_key: Dict[str, str]) -> None:
        self._responses = dict(responses_by_key)
        self.calls: List[Dict[str, Any]] = []

    def complete(self, request_payload: Dict[str, Any]) -> str:
        self.calls.append(request_payload)
        key = request_payload.get("case_key", "")
        if key not in self._responses:
            raise KeyError(f"No offline replay response recorded for case_key={key!r}")
        return self._responses[key]


def _methodology_bundle() -> List[Dict[str, Any]]:
    """Extract authoritative V1 rule definitions & source provenance from COURSE_RULE_REGISTRY_V08.json."""
    out: List[Dict[str, Any]] = []
    for rid in V1_METHODOLOGY_RULE_IDS:
        r = RULE_BY_ID[rid]
        out.append(
            {
                "rule_id": rid,
                "term": r["term"],
                "spoken_term": T.spoken_term(rid),
                "kind": r.get("kind"),
                "condition": r.get("condition"),
                "qualification": r.get("qualification"),
                "source": r.get("source"),
                "classification": "teacher_rule",
            }
        )
    return out


def build_blinded_ai_payload(
    symbol: str,
    frames: Dict[int, List[Dict[str, Any]]],
    cutoff_ms: int,
    *,
    ltf_frame: int = 15,
    costs: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """Construct strictly causal, verdict-free observations for genuine AI interpretation.

    Does NOT include `V1Observation.eligible`, `status`, `disqualifiers`, or ground truth.
    """
    ltf_bars = [b for b in frames.get(ltf_frame, []) if b["end"] <= cutoff_ms]
    h1_bars = [b for b in frames.get(60, []) if b["end"] <= cutoff_ms]
    d_bars = [b for b in frames.get(1440, []) if b["end"] <= cutoff_ms]

    evidence_index: Dict[str, Dict[str, Any]] = {}

    d_trend = zones_trend(d_bars[-80:], lookback=1) if len(d_bars) >= 5 else {"dir": "insufficient", "note": "fewer than 5 closed daily bars"}
    h1_trend = zones_trend(h1_bars[-80:], lookback=1) if len(h1_bars) >= 5 else {"dir": "insufficient", "note": "fewer than 5 closed 60m bars"}

    d_piv = causal_pivots_k1(d_bars[-80:], cutoff_ms) if len(d_bars) >= 3 else {"highs": [], "lows": []}
    h1_piv = causal_pivots_k1(h1_bars[-80:], cutoff_ms) if len(h1_bars) >= 3 else {"highs": [], "lows": []}

    bz_raw = (
        detect_broken_high_buyer_zones(h1_bars[-120:], "60m", cutoff_ms)
        + detect_broken_high_buyer_zones(d_bars[-120:], "daily", cutoff_ms)
    )
    buyer_zones: List[Dict[str, Any]] = []
    recent_ltf = ltf_bars[-12:]
    for idx, z in enumerate(bz_raw[-8:], 1):
        eid = f"BZ-{idx}"
        touched = any(b["l"] <= z["hi"] * 1.002 and b["c"] >= z["lo"] * 0.995 for b in recent_ltf)
        width_pct = round((z["hi"] - z["lo"]) / z["hi"] * 100.0, 3) if z["hi"] > 0 else None
        item = {
            "evidence_id": eid,
            "kind": "broken_high",
            "rule_id": "zone.broken_high",
            "timeframe": z["timeframe"],
            "lo": z["lo"],
            "hi": z["hi"],
            "width_pct": width_pct,
            "formed": z["formed"],
            "broken_at": ms_to_utc_iso(z["broken_at"]),
            "departed_at": ms_to_utc_iso(z["departed_at"]),
            "htf_retested": z["htf_retested"],
            "touched_by_recent_ltf": touched,
        }
        buyer_zones.append(item)
        evidence_index[eid] = item

    sz_raw = (
        detect_unbroken_seller_zones(h1_bars[-120:], "60m", cutoff_ms)
        + detect_unbroken_seller_zones(d_bars[-120:], "daily", cutoff_ms)
    )
    seller_zones: List[Dict[str, Any]] = []
    last_close = ltf_bars[-1]["c"] if ltf_bars else None
    for idx, z in enumerate(sz_raw[-10:], 1):
        eid = f"SZ-{idx}"
        dist_pct = round((z["lo"] - last_close) / last_close * 100.0, 3) if last_close else None
        item = {
            "evidence_id": eid,
            "kind": z["kind"],
            "rule_id": z["rule_id"],
            "timeframe": z["timeframe"],
            "lo": z["lo"],
            "hi": z["hi"],
            "formed": z["formed"],
            "distance_from_last_close_pct": dist_pct,
        }
        seller_zones.append(item)
        evidence_index[eid] = item

    fakey = scan_bullish_fakey_at(frames, ltf_frame, cutoff_ms)
    pattern_payload: Optional[Dict[str, Any]] = None
    volume_payload: List[Dict[str, Any]] = []
    opposing_facts: Dict[str, Any] = {}

    if fakey is not None:
        seq = fakey["sequence_bars"]
        pat_id = "PAT-FAKEY-1"
        entry_ref = fakey["entry_ref"]
        stop_ref = fakey["stop_ref"]
        risk_unit = entry_ref - stop_ref
        stop_pct = round((risk_unit / entry_ref) * 100.0, 4) if entry_ref > 0 else None
        pattern_payload = {
            "evidence_id": pat_id,
            "pattern": "bullish_fakey",
            "rule_id": "pattern.fakey",
            "timeframe": f"{ltf_frame}m",
            "mother_high": fakey["mother_high"],
            "observed_low": stop_ref,
            "confirm_close": entry_ref,
            "inside_count": fakey["inside_count"],
            "stop_distance_pct": stop_pct,
            "candles": [
                {
                    "t_iso": b["t_iso"],
                    "end_iso": b["end_iso"],
                    "o": b["o"],
                    "h": b["h"],
                    "l": b["l"],
                    "c": b["c"],
                    "v": b["v"],
                }
                for b in seq
            ],
        }
        evidence_index[pat_id] = pattern_payload

        start_idx = len(ltf_bars) - len(seq)
        for k, b in enumerate(seq):
            g_idx = start_idx + k
            vr = volume_rank(ltf_bars, g_idx, lookback=20)
            veid = f"VOL-{k + 1}"
            vitem = {
                "evidence_id": veid,
                "t_iso": b["t_iso"],
                "volume": b["v"],
                "rank_vs_prior_20": vr,
                "note": "Relative volume rank from single-feed historical bars; not visually calibrated.",
            }
            volume_payload.append(vitem)
            evidence_index[veid] = vitem

        above_sellers = sorted((z for z in seller_zones if z["lo"] > entry_ref), key=lambda z: z["lo"])
        nearest_seller = above_sellers[0] if above_sellers else None
        rr_to_seller = (
            round((nearest_seller["lo"] - entry_ref) / risk_unit, 3)
            if nearest_seller and risk_unit > 0
            else None
        )
        friction_pct = ((costs or {}).get("commission_pct", 0.0015) * 2.0 + (costs or {}).get("slippage_pct", 0.0005) * 2.0) * 100.0
        opposing_facts = {
            "nearest_seller_above": nearest_seller,
            "rr_to_nearest_seller": rr_to_seller,
            "inside_seller_zone_ids": [z["evidence_id"] for z in seller_zones if z["lo"] <= entry_ref <= z["hi"]],
            "round_trip_cost_pct_est": round(friction_pct, 4),
            "engineering_policies": {
                "v1_max_pattern_stop_pct": 3.0,
                "opposing_clearance_2r_policy": {
                    "min_rr": 2.0,
                    "classification": "engineering_policy_not_teacher_confirmed",
                },
            },
        }

    recent_bars_summary = [
        {"t_iso": b["t_iso"], "o": b["o"], "h": b["h"], "l": b["l"], "c": b["c"], "v": b["v"]}
        for b in ltf_bars[-20:]
    ]
    evidence_index["MKT-OBS"] = {
        "symbol": symbol,
        "cutoff_iso": ms_to_utc_iso(cutoff_ms),
        "daily_bars_count": len(d_bars),
        "h1_bars_count": len(h1_bars),
        "ltf_bars_count": len(ltf_bars),
    }

    return {
        "symbol": symbol,
        "cutoff_iso": ms_to_utc_iso(cutoff_ms),
        "ltf_frame": f"{ltf_frame}m",
        "data_counts": {
            "daily_closed_bars": len(d_bars),
            "h1_closed_bars": len(h1_bars),
            "ltf_closed_bars": len(ltf_bars),
        },
        "htf_structure": {
            "daily_trend": d_trend,
            "h1_trend": h1_trend,
            "daily_recent_pivots_k1": {
                "highs": d_piv["highs"][-4:],
                "lows": d_piv["lows"][-4:],
            },
            "h1_recent_pivots_k1": {
                "highs": h1_piv["highs"][-4:],
                "lows": h1_piv["lows"][-4:],
            },
        },
        "buyer_zones": buyer_zones,
        "seller_zones": seller_zones,
        "completed_pattern": pattern_payload,
        "volume_evidence": volume_payload,
        "opposing_facts": opposing_facts,
        "recent_ltf_bars": recent_bars_summary,
        "methodology_knowledge": _methodology_bundle(),
        "evidence_index": evidence_index,
    }


AI_OUTPUT_SCHEMA: Dict[str, Any] = {
    "required_fields": [
        "verified_observations",
        "methodological_interpretation",
        "mandatory_rule_evaluation",
        "disqualifying_conditions",
        "contradiction_check",
        "decision",
        "supporting_evidence_ids",
        "supporting_rule_ids",
        "proposed_levels",
        "explanation_ar",
    ],
    "allowed_decisions": ["ENTER", "NO_TRADE", "ABSTAIN"],
}


def build_ai_prompt(blinded_payload: Dict[str, Any]) -> str:
    """Build the blinded V1 methodological prompt (contains zero verdict/label leakage)."""
    prompt_body = {k: v for k, v in blinded_payload.items() if k != "evidence_index"}
    return (
        "You are TradingLab's methodological analyst applying Ahmed Abu Abdullah's V1 trading methodology.\n"
        "Scope: Long-only, completed 5m/15m Bullish Fakey at a valid higher-timeframe (60m/daily) broken-high buyer zone, "
        "with HTF negativity checks, opposing-zone review, and <= 3.0% pattern stop distance.\n"
        "Distinguish teacher-confirmed rules from engineering policies (the 2R opposing-seller clearance check is an engineering policy).\n"
        "Rules:\n"
        "1. Rely ONLY on the supplied causal verified observations. Do NOT invent prices, candles, or rule IDs.\n"
        "2. If mandatory evidence (such as sufficient HTF bars) is missing, decide ABSTAIN.\n"
        "3. If a disqualifying condition or contradiction is present, decide NO_TRADE.\n"
        "4. Write explanation_ar in Abu Abdullah's Arabic terminology.\n"
        "5. Return ONE JSON object matching these required keys exactly: "
        f"{json.dumps(AI_OUTPUT_SCHEMA['required_fields'])}.\n\n"
        f"VERIFIED_OBSERVATIONS_JSON:\n{json.dumps(prompt_body, ensure_ascii=False)}"
    )


@dataclass(frozen=True)
class AIValidationReport:
    raw_text: str
    raw_decision: str
    gated_decision: str
    valid_schema: bool
    errors: Tuple[str, ...]
    parsed_json: Optional[Dict[str, Any]]
    gate_overrode_ai: bool
    override_reason: Optional[str]


def validate_and_gate_ai_response(
    raw_response_body: str,
    blinded_payload: Dict[str, Any],
    deterministic_obs: V1Observation,
) -> Tuple[DecisionResult, AIValidationReport]:
    """Parse raw AI response, verify citations/evidence/Arabic/contradictions, and enforce deterministic authority."""
    parsed = parse_model_response(raw_response_body)
    errors: List[str] = []
    obj: Optional[Dict[str, Any]] = None

    # Strict duplicate-key / non-finite check on the extracted assistant JSON if available
    if parsed.parsed_json is not None:
        cleaned = parsed.raw_text.strip()
        if cleaned.startswith("```"):
            lines = cleaned.splitlines()
            cleaned = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:]).strip()
        try:
            obj = json.loads(cleaned, object_pairs_hook=unique_object, parse_constant=reject_constant)
        except Exception as exc:
            errors.append(f"strict_json_error:{exc}")
            obj = None
    else:
        errors.append(parsed.parse_error or "parse_failed")

    if obj is None or not isinstance(obj, dict):
        report = AIValidationReport(
            raw_text=parsed.raw_text,
            raw_decision="PARSE_ERROR",
            gated_decision="ABSTAIN",
            valid_schema=False,
            errors=tuple(errors),
            parsed_json=None,
            gate_overrode_ai=False,
            override_reason="malformed_or_unparseable_ai_response",
        )
        return (
            DecisionResult(
                decision="ABSTAIN",
                decision_source="ai_decision_provider",
                ai_verified=False,
                reason="ai_parse_error",
                reason_ar="تعذر قراءة رد نموذج الذكاء الاصطناعي بشكل سليم — الامتناع عن القرار",
                rule_ids=(),
                parsed_model_response=report,
            ),
            report,
        )

    missing_keys = [k for k in AI_OUTPUT_SCHEMA["required_fields"] if k not in obj]
    if missing_keys:
        errors.append(f"missing_required_keys:{','.join(missing_keys)}")

    raw_dec = str(obj.get("decision", "")).upper().strip()
    if raw_dec not in ("ENTER", "NO_TRADE", "ABSTAIN"):
        errors.append(f"invalid_decision:{raw_dec}")
        raw_dec = "INVALID"

    # Evidence ID & Rule ID verification
    ev_index = blinded_payload.get("evidence_index", {})
    sup_ev = obj.get("supporting_evidence_ids") or []
    if not isinstance(sup_ev, list) or any(eid not in ev_index for eid in sup_ev):
        bad_ev = [eid for eid in (sup_ev if isinstance(sup_ev, list) else []) if eid not in ev_index]
        errors.append(f"unknown_evidence_ids:{bad_ev}")

    sup_rules = obj.get("supporting_rule_ids") or []
    if not isinstance(sup_rules, list) or any(rid not in RULE_BY_ID for rid in sup_rules):
        bad_rules = [rid for rid in (sup_rules if isinstance(sup_rules, list) else []) if rid not in RULE_BY_ID]
        errors.append(f"unknown_rule_ids:{bad_rules}")

    expl_ar = str(obj.get("explanation_ar") or "")
    if not expl_ar.strip() or T.arabic_ratio(expl_ar) < 0.6:
        errors.append("arabic_explanation_invalid")

    contradiction = (obj.get("contradiction_check") or {}).get("has_contradiction") is True
    disq_list = obj.get("disqualifying_conditions") or []
    has_blocking_disq = any(isinstance(d, dict) and str(d.get("severity", "")).upper() == "BLOCKING" for d in disq_list)

    if raw_dec == "ENTER":
        if not sup_ev or not sup_rules:
            errors.append("enter_missing_supporting_citations")
        if contradiction:
            errors.append("enter_with_active_contradiction")
        if has_blocking_disq:
            errors.append("enter_with_blocking_disqualifier")

    valid_schema = not errors
    gated_dec = raw_dec if raw_dec in ("ENTER", "NO_TRADE", "ABSTAIN") else "ABSTAIN"
    overrode = False
    override_reason: Optional[str] = None

    if not valid_schema and gated_dec == "ENTER":
        gated_dec = "NO_TRADE"
        overrode = True
        override_reason = f"ai_validation_failed:{','.join(errors)}"

    # Non-overridable deterministic safety check
    if gated_dec == "ENTER":
        if deterministic_obs.status == "ABSTAIN":
            gated_dec = "ABSTAIN"
            overrode = True
            override_reason = f"deterministic_insufficient_data:{deterministic_obs.reason_code}"
        elif not deterministic_obs.eligible:
            gated_dec = "NO_TRADE"
            overrode = True
            override_reason = f"deterministic_disqualifier_override:{','.join(deterministic_obs.disqualifiers) or deterministic_obs.reason_code}"

    # If AI rejects or abstains even when deterministic_obs.eligible is True, respect AI judgment!
    levels = obj.get("proposed_levels") or {}
    entry = deterministic_obs.entry_ref if gated_dec == "ENTER" else None
    stop = deterministic_obs.stop_ref if gated_dec == "ENTER" else None
    target = deterministic_obs.target_ref if gated_dec == "ENTER" else None
    if gated_dec == "ENTER" and isinstance(levels, dict):
        # Verify AI proposed stop/entry do not violate deterministic bounds
        p_entry = levels.get("entry")
        p_stop = levels.get("stop")
        if isinstance(p_entry, (int, float)) and isinstance(p_stop, (int, float)):
            if p_stop <= 0 or p_stop >= p_entry or ((p_entry - p_stop) / p_entry * 100.0) > 3.0:
                gated_dec = "NO_TRADE"
                overrode = True
                override_reason = "ai_proposed_levels_violate_3pct_or_order"
                entry = stop = target = None

    report = AIValidationReport(
        raw_text=parsed.raw_text,
        raw_decision=raw_dec,
        gated_decision=gated_dec,
        valid_schema=valid_schema,
        errors=tuple(errors),
        parsed_json=obj,
        gate_overrode_ai=overrode,
        override_reason=override_reason,
    )

    valid_rule_ids = tuple(rid for rid in sup_rules if rid in RULE_BY_ID) if isinstance(sup_rules, list) else ()
    reason_text = override_reason if overrode else f"ai_{gated_dec.lower()}"
    res = DecisionResult(
        decision=gated_dec,
        decision_source="ai_decision_provider",
        ai_verified=valid_schema and not overrode,
        reason=reason_text,
        reason_ar=expl_ar if expl_ar.strip() and T.arabic_ratio(expl_ar) >= 0.6 else "قرار مرفوض من بوابة التحقق الحتمية",
        rule_ids=valid_rule_ids or deterministic_obs.rule_ids,
        entry=entry,
        stop=stop,
        target=target,
        parsed_model_response=report,
    )
    return res, report


class AIDecisionProvider:
    """DecisionProvider backed by an AI model transport + strict offline/deterministic gating."""

    source_id = "ai_decision_provider"

    def __init__(
        self,
        *,
        transport: Optional[InferenceTransport] = None,
        allow_network: bool = False,
        max_budget_usd: float = 0.0,
        max_requests: int = 40,
        model_id: str = PROPOSED_INFERENCE_SPEC["model_id"],
        frame_lookup: Optional[Any] = None,
    ) -> None:
        self.allow_network = allow_network
        self.max_budget_usd = float(max_budget_usd)
        self.max_requests = int(max_requests)
        self.model_id = model_id
        self.transport: InferenceTransport = transport or DisabledNetworkTransport()
        self.frame_lookup = frame_lookup
        self.requests_used = 0
        self.audit_log: List[Dict[str, Any]] = []

    def decide_with_frames(
        self,
        obs: V1Observation,
        frames: Dict[int, List[Dict[str, Any]]],
        *,
        case_key: Optional[str] = None,
    ) -> DecisionResult:
        if isinstance(self.transport, DisabledNetworkTransport) and (not self.allow_network or self.max_budget_usd <= 0.0):
            raise InferenceAuthorizationError(
                "Offline mode active (allow_network=False, max_budget_usd=$0.00). "
                "Cannot execute live inference without explicit authorization."
            )
        if self.requests_used >= self.max_requests:
            raise InferenceAuthorizationError(f"Request ceiling reached ({self.requests_used}/{self.max_requests})")

        blinded = build_blinded_ai_payload(obs.symbol, frames, obs.cutoff_ms, ltf_frame=obs.ltf_frame)
        prompt = build_ai_prompt(blinded)
        req_payload = {
            "case_key": case_key or f"{obs.symbol}:{obs.cutoff_ms}",
            "model": self.model_id,
            "thinking": {"type": "disabled"},
            "response_format": {"type": "json_object"},
            "max_tokens": PROPOSED_INFERENCE_SPEC["max_output_tokens_per_request"],
            "messages": [{"role": "user", "content": prompt}],
        }
        self.requests_used += 1
        raw_body = self.transport.complete(req_payload)
        decision, report = validate_and_gate_ai_response(raw_body, blinded, obs)
        self.audit_log.append(
            {
                "case_key": req_payload["case_key"],
                "symbol": obs.symbol,
                "cutoff_ms": obs.cutoff_ms,
                "raw_ai_decision": report.raw_decision,
                "gated_decision": report.gated_decision,
                "deterministic_status": obs.status,
                "deterministic_eligible": obs.eligible,
                "gate_overrode_ai": report.gate_overrode_ai,
                "override_reason": report.override_reason,
                "valid_schema": report.valid_schema,
                "errors": list(report.errors),
            }
        )
        return decision

    def decide(self, obs: V1Observation) -> DecisionResult:
        if self.frame_lookup is None:
            raise RuntimeError("AIDecisionProvider.decide requires frame_lookup(obs) or calling decide_with_frames(obs, frames)")
        frames = self.frame_lookup(obs)
        return self.decide_with_frames(obs, frames)

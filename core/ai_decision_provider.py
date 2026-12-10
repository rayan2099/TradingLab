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

import contextlib
import copy
import fcntl
import json
import math
import os
import sys
import tempfile
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Protocol, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
for p in (str(REPO_ROOT), str(REPO_ROOT / "runtime"), str(REPO_ROOT / "learning")):
    if p not in sys.path:
        sys.path.insert(0, p)

import terms_v53 as T  # noqa: E402
from chart_v53 import volume_rank  # noqa: E402
from core.structural_trend import downtrend_fact, uptrend_fact  # noqa: E402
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
from entail import VERDICTS as ENTAIL_VERDICTS  # noqa: E402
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
    "model_id": "deepseek-flash",
    "model_version_note": "DeepSeek-V4.1-Flash-1017 (current generation replacing legacy deepseek-chat; matches 2026-12-02 V5.1-V5.3 repo runs). Confirmed via 1-call preflight.",
    "model_id_unverified_until_preflight": True,
    "model_id_verification_plan": "Run 1-call preflight against /chat/completions when authorized to verify active model ID (deepseek-flash vs deepseek-chat alias) and observed server usage before any scored exam.",
    "fallback_model_id": None,
    "no_automatic_paid_fallback": True,
    "endpoint": "https://api.deepseek.com/chat/completions",
    "endpoint_capabilities": {
        "context_window_tokens": 1_000_000,
        "non_thinking_default_max_tokens": 8192,
        "thinking_disabled_mode": True,
        "json_object_response_format": True,
        "text_only_verified_observations": True,
        "parser_mode": "openai_chat_completions_json_not_inkling_g1",
        "note": "Uses DeepSeek OpenAI-compatible JSON parsing (separate from learning/g1_recovery.py Inkling tokens) and structured deterministic facts rather than raw pixel vision.",
    },
    "tokenizer_note": (
        "DeepSeek uses a custom proprietary BPE tokenizer (exact billed counts returned only by server `usage` JSON "
        "or official deepseek_tokenizer.zip). Offline `estimate_tokens()` values are conservative heuristic bounds, NOT exact tokenizer counts."
    ),
    "preflight_calls": 1,
    "scored_exam_calls": 30,
    "retry_allowance": 9,
    "max_requests": 40,
    "max_input_tokens_per_request": 9000,
    "max_output_tokens_per_request": 1200,
    "pricing_schedule_verified_date": "2026-12-07",
    "pricing_source": "api-docs.deepseek.com (Peak 01:00-04:00 & 06:00-10:00 UTC Mon-Fri = 2x Off-Peak)",
    "pricing_tiers_usd_per_1m": {
        "deepseek-flash": {
            "off_peak": {"input_cache_hit": 0.003, "input_cache_miss": 0.15, "output": 0.60},
            "peak": {"input_cache_hit": 0.006, "input_cache_miss": 0.30, "output": 1.20},
        },
        "deepseek-v4-pro": {
            "off_peak": {"input_cache_hit": 0.022, "input_cache_miss": 0.66, "output": 1.98},
            "peak": {"input_cache_hit": 0.044, "input_cache_miss": 1.32, "output": 3.96},
        },
    },
    # Worst-case ledger billing assumes 100% cache-miss Peak rates so no Peak-hour run can underbudget.
    "pricing_usd_per_1m": {"input_cache_miss": 0.30, "output": 1.20},
    "worst_case_cost_usd": round((40 * 8500 / 1_000_000.0) * 0.30 + (40 * 1200 / 1_000_000.0) * 1.20, 4),
    "owner_proposed_max_authorization_usd": 0.20,
    "operational_envelope_usd": 0.1596,
    "current_authorized_budget_usd": 0.0,
}


def estimate_tokens(text: str) -> int:
    """Conservative heuristic upper bound for JSON/English/Arabic payloads (NOT exact DeepSeek BPE)."""
    if not text:
        return 0
    non_ascii = sum(1 for ch in text if ord(ch) > 127)
    ascii_chars = len(text) - non_ascii
    # Conservative vs DeepSeek BPE (~0.3 tok/English char): treats multi-byte Arabic defensively.
    by_chars = math.ceil(ascii_chars / 3.2 + non_ascii * 1.1)
    by_bytes = math.ceil(len(text.encode("utf-8")) / 2.5)
    return max(by_chars, by_bytes, 1)


@dataclass(frozen=True)
class DeepSeekParsedResponse:
    """Provider-specific DeepSeek OpenAI-compatible response parse (NOT Inkling G1)."""

    raw_response_body: str
    raw_content: str
    reasoning_content: Optional[str]
    finish_reason: Optional[str]
    model: Optional[str]
    usage: Dict[str, Any]
    parsed_json: Optional[Dict[str, Any]]
    decision: str
    parse_error: Optional[str]


def parse_deepseek_response(raw_response_body: str) -> DeepSeekParsedResponse:
    """Strictly parse DeepSeek Chat Completions OpenAI-JSON envelope.

    Explicitly separate from learning/g1_recovery.py (which targets Inkling G1
    `<|message_model|>` / `<|content_thinking|>` tokens). Fails closed on
    finish_reason != 'stop' (e.g. 'length' truncation), non-object JSON,
    duplicate keys, non-finite numbers, or stray Inkling control tokens.
    """
    try:
        envelope = json.loads(raw_response_body, object_pairs_hook=unique_object, parse_constant=reject_constant)
    except Exception as exc:
        return DeepSeekParsedResponse(
            raw_response_body=raw_response_body,
            raw_content=raw_response_body,
            reasoning_content=None,
            finish_reason=None,
            model=None,
            usage={},
            parsed_json=None,
            decision="PARSE_ERROR",
            parse_error=f"envelope_json_error:{exc}",
        )

    if not isinstance(envelope, dict) or not isinstance(envelope.get("choices"), list) or not envelope["choices"]:
        return DeepSeekParsedResponse(
            raw_response_body=raw_response_body,
            raw_content=raw_response_body,
            reasoning_content=None,
            finish_reason=None,
            model=envelope.get("model") if isinstance(envelope, dict) else None,
            usage=envelope.get("usage", {}) if isinstance(envelope, dict) else {},
            parsed_json=None,
            decision="PARSE_ERROR",
            parse_error="missing_or_empty_choices",
        )

    choice = envelope["choices"][0]
    finish_reason = choice.get("finish_reason")
    msg = choice.get("message") if isinstance(choice, dict) else None
    if not isinstance(msg, dict) or not isinstance(msg.get("content"), str):
        return DeepSeekParsedResponse(
            raw_response_body=raw_response_body,
            raw_content="",
            reasoning_content=None,
            finish_reason=finish_reason,
            model=envelope.get("model"),
            usage=envelope.get("usage") or {},
            parsed_json=None,
            decision="PARSE_ERROR",
            parse_error="missing_assistant_message_content",
        )

    content = msg["content"]
    reasoning_content = msg.get("reasoning_content")
    usage = envelope.get("usage") if isinstance(envelope.get("usage"), dict) else {}
    model = envelope.get("model")

    if finish_reason not in (None, "stop"):
        return DeepSeekParsedResponse(
            raw_response_body=raw_response_body,
            raw_content=content,
            reasoning_content=reasoning_content,
            finish_reason=finish_reason,
            model=model,
            usage=usage,
            parsed_json=None,
            decision="PARSE_ERROR",
            parse_error=f"deepseek_incomplete_finish_reason:{finish_reason}",
        )

    if "<|message_model|>" in content or "<|content_thinking|>" in content:
        return DeepSeekParsedResponse(
            raw_response_body=raw_response_body,
            raw_content=content,
            reasoning_content=reasoning_content,
            finish_reason=finish_reason,
            model=model,
            usage=usage,
            parsed_json=None,
            decision="PARSE_ERROR",
            parse_error="unexpected_inkling_g1_tokens_in_deepseek_response",
        )

    cleaned = content.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        cleaned = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:]).strip()

    try:
        obj = json.loads(cleaned, object_pairs_hook=unique_object, parse_constant=reject_constant)
        if not isinstance(obj, dict):
            raise ValueError("top-level JSON must be an object")
    except Exception as exc:
        return DeepSeekParsedResponse(
            raw_response_body=raw_response_body,
            raw_content=content,
            reasoning_content=reasoning_content,
            finish_reason=finish_reason,
            model=model,
            usage=usage,
            parsed_json=None,
            decision="PARSE_ERROR",
            parse_error=f"content_json_error:{exc}",
        )

    raw_dec = str(obj.get("decision", "")).upper().strip()
    dec = raw_dec if raw_dec in ("ENTER", "NO_TRADE", "ABSTAIN") else "INVALID"
    return DeepSeekParsedResponse(
        raw_response_body=raw_response_body,
        raw_content=content,
        reasoning_content=reasoning_content,
        finish_reason=finish_reason,
        model=model,
        usage=usage,
        parsed_json=obj,
        decision=dec,
        parse_error=None if dec != "INVALID" else f"invalid_decision:{raw_dec}",
    )


class BudgetReservationLedger:
    """Concurrency-safe persistent pre-call budget & single-use authorization ledger.

    Uses fcntl exclusive file locks + atomic temp-file replacement so concurrent threads
    or processes cannot race past budget/request caps, prevents replay of consumed
    authorization IDs, keeps preflight / scored_exam / retry counts and caps strictly
    separated, and bills interrupted/unsettled reservations conservatively.
    """

    def __init__(
        self,
        ledger_path: Optional[Path] = None,
        *,
        phase_request_caps: Optional[Dict[str, int]] = None,
    ) -> None:
        self.ledger_path = Path(ledger_path) if ledger_path is not None else None
        self._mem_lock = threading.RLock()
        self.default_phase_caps = dict(phase_request_caps) if phase_request_caps is not None else {}
        self.state: Dict[str, Any] = {
            "schema": "tradinglab.inference_budget_ledger.v2",
            "active_authorization_id": None,
            "consumed_authorization_ids": [],
            "max_budget_usd": 0.0,
            "max_requests": 0,
            "phase_request_caps": self.default_phase_caps,
            "reserved_usd": 0.0,
            "committed_usd": 0.0,
            "requests_reserved": 0,
            "requests_committed": 0,
            "phase_counts": {"preflight": 0, "scored_exam": 0, "retry": 0},
            "phase_reserved": {"preflight": 0, "scored_exam": 0, "retry": 0},
            "reservations": {},
            "entries": [],
        }
        if self.ledger_path is not None and self.ledger_path.exists():
            with self._locked_transaction(write=False):
                pass

    @contextlib.contextmanager
    def _locked_transaction(self, *, write: bool = True):
        with self._mem_lock:
            if self.ledger_path is None:
                yield
                return
            self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
            lock_path = self.ledger_path.with_suffix(self.ledger_path.suffix + ".lock")
            with lock_path.open("a+", encoding="utf-8") as lf:
                fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
                try:
                    if self.ledger_path.exists():
                        self.state = json.loads(self.ledger_path.read_text(encoding="utf-8"))
                    yield
                    if write:
                        payload = json.dumps(self.state, indent=2, ensure_ascii=False)
                        fd, tmp_name = tempfile.mkstemp(
                            dir=str(self.ledger_path.parent),
                            prefix=".ledger_",
                            suffix=".tmp",
                        )
                        try:
                            with os.fdopen(fd, "w", encoding="utf-8") as tf:
                                tf.write(payload)
                                tf.flush()
                                os.fsync(tf.fileno())
                            os.replace(tmp_name, self.ledger_path)
                        finally:
                            if os.path.exists(tmp_name):
                                os.unlink(tmp_name)
                finally:
                    fcntl.flock(lf.fileno(), fcntl.LOCK_UN)

    def _bind_in_lock(
        self,
        authorization_id: str,
        max_budget_usd: float,
        max_requests: int,
        phase_request_caps: Optional[Dict[str, int]] = None,
    ) -> None:
        if not authorization_id or not authorization_id.strip():
            raise InferenceAuthorizationError("Paid inference requires a non-empty single-use authorization_id.")
        if authorization_id in self.state.get("consumed_authorization_ids", []):
            raise InferenceAuthorizationError(f"Authorization ID {authorization_id!r} was already consumed (replay blocked).")
        active = self.state.get("active_authorization_id")
        if active is None:
            self.state["active_authorization_id"] = authorization_id
            self.state["max_budget_usd"] = float(max_budget_usd)
            self.state["max_requests"] = int(max_requests)
            if phase_request_caps is not None:
                self.state["phase_request_caps"] = dict(phase_request_caps)
        elif active != authorization_id:
            raise InferenceAuthorizationError(
                f"Active authorization {active!r} still open; close/consume it before binding {authorization_id!r}."
            )

    def bind_authorization(
        self,
        authorization_id: str,
        max_budget_usd: float,
        max_requests: int,
        phase_request_caps: Optional[Dict[str, int]] = None,
    ) -> None:
        with self._locked_transaction(write=True):
            self._bind_in_lock(authorization_id, max_budget_usd, max_requests, phase_request_caps)

    def close_authorization(self) -> None:
        with self._locked_transaction(write=True):
            active = self.state.get("active_authorization_id")
            if active and active not in self.state["consumed_authorization_ids"]:
                self.state["consumed_authorization_ids"].append(active)
            self.state["active_authorization_id"] = None

    def reserve_call(
        self,
        *,
        authorization_id: str,
        case_key: str,
        phase: str,
        estimated_input_tokens: int,
        max_output_tokens: int,
        pricing: Dict[str, float],
        max_budget_usd: float,
        max_requests: int,
    ) -> Tuple[str, float]:
        if phase not in ("preflight", "scored_exam", "retry"):
            raise ValueError(f"Invalid inference phase: {phase!r}")
        with self._locked_transaction(write=True):
            self._bind_in_lock(authorization_id, max_budget_usd, max_requests)
            worst_usd = (
                (estimated_input_tokens / 1_000_000.0) * float(pricing.get("input_cache_miss", 0.30))
                + (max_output_tokens / 1_000_000.0) * float(pricing.get("output", 1.20))
            )
            total_req = int(self.state["requests_committed"]) + int(self.state["requests_reserved"]) + 1
            if total_req > int(self.state["max_requests"]):
                raise InferenceAuthorizationError(
                    f"Persistent request ceiling reached ({total_req - 1}/{self.state['max_requests']})"
                )
            caps = self.state.get("phase_request_caps") or self.default_phase_caps
            if phase in caps:
                used_phase = int(self.state["phase_counts"].get(phase, 0)) + int(self.state.get("phase_reserved", {}).get(phase, 0))
                if used_phase + 1 > int(caps[phase]):
                    raise InferenceAuthorizationError(
                        f"Phase ceiling reached for {phase!r}: {used_phase}/{caps[phase]} (retries/preflight cannot exceed their quota)"
                    )
            projected_usd = float(self.state["committed_usd"]) + float(self.state["reserved_usd"]) + worst_usd
            if projected_usd > float(self.state["max_budget_usd"]) + 1e-12:
                raise InferenceAuthorizationError(
                    f"Persistent budget ceiling exceeded: projected ${projected_usd:.6f} > ${self.state['max_budget_usd']:.6f}"
                )
            res_id = f"res_{uuid.uuid4().hex[:12]}"
            self.state["reserved_usd"] = round(float(self.state["reserved_usd"]) + worst_usd, 8)
            self.state["requests_reserved"] = int(self.state["requests_reserved"]) + 1
            pr = self.state.setdefault("phase_reserved", {"preflight": 0, "scored_exam": 0, "retry": 0})
            pr[phase] = int(pr.get(phase, 0)) + 1
            self.state["reservations"][res_id] = {
                "case_key": case_key,
                "phase": phase,
                "worst_usd": round(worst_usd, 8),
                "reserved_at_utc": datetime.now(timezone.utc).isoformat(),
            }
            return res_id, worst_usd

    def settle_call(
        self,
        res_id: str,
        *,
        usage: Optional[Dict[str, Any]],
        pricing: Dict[str, float],
        success: bool,
    ) -> float:
        with self._locked_transaction(write=True):
            res = self.state["reservations"].pop(res_id, None)
            if res is None:
                return 0.0
            worst_usd = float(res["worst_usd"])
            phase = res["phase"]
            self.state["reserved_usd"] = max(0.0, round(float(self.state["reserved_usd"]) - worst_usd, 8))
            self.state["requests_reserved"] = max(0, int(self.state["requests_reserved"]) - 1)
            pr = self.state.setdefault("phase_reserved", {"preflight": 0, "scored_exam": 0, "retry": 0})
            pr[phase] = max(0, int(pr.get(phase, 0)) - 1)
            if usage and isinstance(usage.get("prompt_tokens"), (int, float)) and isinstance(usage.get("completion_tokens"), (int, float)):
                actual_usd = (
                    (float(usage["prompt_tokens"]) / 1_000_000.0) * float(pricing.get("input_cache_miss", 0.30))
                    + (float(usage["completion_tokens"]) / 1_000_000.0) * float(pricing.get("output", 1.20))
                )
            else:
                # Conservative: if interrupted/missing usage, commit worst_usd so interrupted runs never leak budget.
                actual_usd = worst_usd
            self.state["committed_usd"] = round(float(self.state["committed_usd"]) + actual_usd, 8)
            self.state["requests_committed"] = int(self.state["requests_committed"]) + 1
            self.state["phase_counts"][phase] = int(self.state["phase_counts"].get(phase, 0)) + 1
            self.state["entries"].append(
                {
                    "reservation_id": res_id,
                    "case_key": res["case_key"],
                    "phase": phase,
                    "success": success,
                    "worst_usd": worst_usd,
                    "settled_usd": round(actual_usd, 8),
                    "usage": usage or {},
                    "settled_at_utc": datetime.now(timezone.utc).isoformat(),
                }
            )
            return actual_usd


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
    recent_ltf_range = (
        {
            "bars_count": len(recent_ltf),
            "min_low": min(b["l"] for b in recent_ltf),
            "max_high": max(b["h"] for b in recent_ltf),
            "min_close": min(b["c"] for b in recent_ltf),
            "max_close": max(b["c"] for b in recent_ltf),
            "first_t_iso": recent_ltf[0]["t_iso"],
            "last_end_iso": recent_ltf[-1]["end_iso"],
        }
        if recent_ltf
        else None
    )
    last_close = ltf_bars[-1]["c"] if ltf_bars else None

    def _zone_dist_key(z: Dict[str, Any]) -> float:
        if last_close is None:
            return 0.0
        if z["lo"] <= last_close <= z["hi"]:
            return 0.0
        return min(abs(last_close - z["lo"]), abs(last_close - z["hi"]))

    bz_selected = sorted(bz_raw, key=_zone_dist_key)[:12] if last_close is not None else bz_raw[-12:]
    for idx, z in enumerate(bz_selected, 1):
        eid = f"BZ-{idx}"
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
        }
        buyer_zones.append(item)
        evidence_index[eid] = item

    sz_raw = (
        detect_unbroken_seller_zones(h1_bars[-120:], "60m", cutoff_ms)
        + detect_unbroken_seller_zones(d_bars[-120:], "daily", cutoff_ms)
    )
    seller_zones: List[Dict[str, Any]] = []
    sz_selected = sorted(sz_raw, key=_zone_dist_key)[:12] if last_close is not None else sz_raw[-12:]
    for idx, z in enumerate(sz_selected, 1):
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
        mother_high = fakey["mother_high"]
        risk_unit = entry_ref - stop_ref
        stop_confirm_pct = round((risk_unit / entry_ref) * 100.0, 4) if entry_ref > 0 else None
        stop_mother_pct = round(((mother_high - stop_ref) / mother_high) * 100.0, 4) if mother_high > 0 else None
        pattern_payload = {
            "evidence_id": pat_id,
            "pattern": "bullish_fakey",
            "rule_id": "pattern.fakey",
            "timeframe": f"{ltf_frame}m",
            "mother_high": mother_high,
            "observed_low": stop_ref,
            "confirm_close": entry_ref,
            "inside_count": fakey["inside_count"],
            "stop_distance_from_confirm_close_pct": stop_confirm_pct,
            "stop_distance_from_mother_high_pct": stop_mother_pct,
            "stop_distance_pct": stop_confirm_pct,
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
        "recent_ltf_range": recent_ltf_range,
        "recent_ltf_bars": recent_bars_summary,
        "methodology_knowledge": _methodology_bundle(),
        "evidence_index": evidence_index,
    }


CONTRACT_V2 = "v2_polarity"            # earlier role-aware revision: still accepted (historical_investigation, structural-trend tests)
CONTRACT_V3 = "v3_role_aware"          # TL-ISSUE-003: the contract of the developed path (v2 + knowledge provenance, zone stages, uncertainty basis)
ROLE_AWARE_CONTRACTS = (CONTRACT_V2, CONTRACT_V3)

# Host-owned rule roles, statuses and questions now live in ONE registry (core/rule_roles.py); this module only reads it.
from core.rule_roles import (ROLE_STATUSES, RULE_QUESTIONS, RULE_SEMANTICS, build_registry as _build_rule_registry,  # noqa: E402
                             register_outside_scope as _register_outside_scope, rule_role)
_register_outside_scope(RULE_BY_ID)
RULE_ROLE_REGISTRY = _build_rule_registry(RULE_BY_ID)

V3_EXTRA_REQUIRED_FIELDS = ("zone_assessment", "uncertainty_basis", "supporting_knowledge_unit_ids")
ZONE_STAGES = ("NONE", "CANDIDATE_AREA", "CONFIRMED_METHODOLOGICAL_ZONE", "V1_QUALIFIED_BUYER_ZONE")
UNCERTAINTY_KINDS = ("NONE", "CONFIRMED_DISQUALIFIER", "CONFIRMED_REQUIREMENT_NOT_MET", "UNCONFIRMED_PATTERN", "INSUFFICIENT_HISTORY",
                     "UNDETERMINED_STRUCTURE", "CONFLICTING_OBSERVATIONS", "IRRELEVANT_MISSING")
_UNRESOLVED_KINDS = frozenset({"UNCONFIRMED_PATTERN", "INSUFFICIENT_HISTORY", "UNDETERMINED_STRUCTURE", "CONFLICTING_OBSERVATIONS"})


def format_rule_roles_table() -> str:
    """Compact host-owned role + question table placed in decision packets."""
    return json.dumps(
        {rid: [v[0], RULE_QUESTIONS.get(rid, "")] for rid, v in sorted(RULE_SEMANTICS.items())},
        ensure_ascii=False,
    )


def _fact_htf_downtrend(payload: Dict[str, Any]) -> str:
    htf = payload.get("htf_structure") or {}
    dirs = [(htf.get(k) or {}).get("dir") for k in ("daily_trend", "h1_trend")]
    if "down" in dirs:
        return "present"
    return "clear" if all(d in ("up", "sideways") for d in dirs) else "unknown"


def _fact_seller_obstruction(payload: Dict[str, Any]) -> str:
    opposing = payload.get("opposing_facts") or {}
    if not opposing:
        return "unknown"
    rr = opposing.get("rr_to_nearest_seller")
    if opposing.get("inside_seller_zone_ids") or (rr is not None and rr < 2.0):
        return "present"
    return "clear"


# Verified payload facts that an ABSENT claim must not contradict ("present") or outrun ("unknown").
HOST_FACT_CHECKS = {
    "zone.downtrend": _fact_htf_downtrend,
    "zone.seller": _fact_seller_obstruction,
}


AI_OUTPUT_SCHEMA: Dict[str, Any] = {
    "required_fields": [
        "verified_observations",
        "methodological_interpretation",
        "mandatory_rule_evaluation",
        "opposing_evidence",
        "disqualifying_conditions",
        "contradiction_check",
        "decision",
        "supporting_evidence_ids",
        "supporting_rule_ids",
        "proposed_levels",
        "explanation_ar",
    ],
    "allowed_decisions": ["ENTER", "NO_TRADE", "ABSTAIN"],
    "nested_contract_lines": (
        "{",
        '  "verified_observations": {"htf_structure": str, "buyer_zone_id": "BZ-1"|null, "seller_zone_id": "SZ-1"|null, "pattern_id": "PAT-FAKEY-1"|null, "volume_assessment": str},',
        '  "methodological_interpretation": {"htf_context_summary": str, "zone_quality_assessment": str, "pattern_context_assessment": str},',
        '  "mandatory_rule_evaluation": [{"rule_id": str, "status": "MET"|"NOT_MET"|"INSUFFICIENT"|"NA", "evidence_ids": [str], "basis": str}],',
        '  "opposing_evidence": [{"kind": str, "evidence_ids": [str], "detail": str}],',
        '  "disqualifying_conditions": [{"code": str, "severity": "BLOCKING"|"WARNING", "detail": str}],',
        '  "contradiction_check": {"has_contradiction": false|true, "notes": str},',
        '  "decision": "ENTER"|"NO_TRADE"|"ABSTAIN",',
        '  "supporting_evidence_ids": [str],',
        '  "supporting_rule_ids": [str],',
        '  "proposed_levels": {"entry": float|null, "stop": float|null, "target": float|null},',
        '  "explanation_ar": "شرح واضح باللغة العربية فقط وفق مصطلحات منهجية أبو عبدالله"',
        "}",
    ),
}


def format_ai_output_contract() -> str:
    """Return the canonical 11-key JSON output contract skeleton."""
    return "\n".join(AI_OUTPUT_SCHEMA["nested_contract_lines"])


def _role_vocabulary_text() -> str:
    return (
        "Rule status semantics (host table `rule_roles` = {rule_id: [role, question]}; the status answers that question; copy the role, do not change it; "
        "a role can never be downgraded):\n"
        "- ENTER requires zone.broken_high, pattern.fakey, method.stop MET and zone.downtrend, zone.seller ABSENT, each with evidence_ids.\n"
        f"- REQUIREMENT rules: status {' | '.join(('MET', 'NOT_MET', 'INSUFFICIENT'))}. MET = satisfied; NOT_MET = not satisfied; INSUFFICIENT = cannot verify. ENTER needs MET.\n"
        f"- DISQUALIFIER rules: status {' | '.join(('PRESENT', 'ABSENT', 'INSUFFICIENT'))}. PRESENT = the blocking condition exists (blocks ENTER); ABSENT = it does not exist; "
        "INSUFFICIENT = cannot verify (ENTER not allowed). Ask 'is the blocking condition present?', never MET/NOT_MET, never NA.\n"
        f"- OBSERVATION rules: status {' | '.join(('OBSERVED', 'NOT_OBSERVED', 'INSUFFICIENT', 'NA'))}. Context only: an observation can neither qualify nor block, "
        "and it never replaces a REQUIREMENT or a DISQUALIFIER (volume.definition is an observation; volume.below is a disqualifier)."
    )


def format_ai_output_contract_v2() -> str:
    """Polarity-aware contract: same 11 keys + `contract_version`, role-typed rule statuses (vocabulary from core/rule_roles.py)."""
    base = format_ai_output_contract().replace(
        '  "mandatory_rule_evaluation": [{"rule_id": str, "status": "MET"|"NOT_MET"|"INSUFFICIENT"|"NA", "evidence_ids": [str], "basis": str}],',
        '  "contract_version": "v2_polarity",\n'
        '  "mandatory_rule_evaluation": [{"rule_id": str, "role": "REQUIREMENT"|"DISQUALIFIER"|"OBSERVATION", "status": <by role>, "evidence_ids": [str], "basis": str}],',
    )
    return base + "\n" + _role_vocabulary_text() + "\nrule_roles=" + format_rule_roles_table()


def format_ai_output_contract_v3() -> str:
    """The contract of the developed path (TL-ISSUE-003): v2 role vocabulary plus knowledge provenance, zone stage and uncertainty basis."""
    base = format_ai_output_contract().replace(
        '  "mandatory_rule_evaluation": [{"rule_id": str, "status": "MET"|"NOT_MET"|"INSUFFICIENT"|"NA", "evidence_ids": [str], "basis": str}],',
        '  "contract_version": "v3_role_aware",\n'
        '  "mandatory_rule_evaluation": [{"rule_id": str, "role": "REQUIREMENT"|"DISQUALIFIER"|"OBSERVATION", "status": <by role>, "evidence_ids": [str], "basis": str}],\n'
        '  "zone_assessment": {"stage": "NONE"|"CANDIDATE_AREA"|"CONFIRMED_METHODOLOGICAL_ZONE"|"V1_QUALIFIED_BUYER_ZONE", "zone_id": "BZ-1"|null, '
        '"breakout_evidence_ids": [str], "departure_evidence_ids": [str], "retest_evidence_ids": [str]},\n'
        '  "uncertainty_basis": {"kind": "NONE"|"CONFIRMED_DISQUALIFIER"|"CONFIRMED_REQUIREMENT_NOT_MET"|"UNCONFIRMED_PATTERN"|"INSUFFICIENT_HISTORY"|'
        '"UNDETERMINED_STRUCTURE"|"CONFLICTING_OBSERVATIONS"|"IRRELEVANT_MISSING", "detail": str},\n'
        '  "supporting_knowledge_unit_ids": [str],\n'
        '  "knowledge_citations": [{"unit_id": str, "authority": "AA_ORIGINAL"|"AA_DERIVED"|str, "quote": str}],',
    )
    rules = (
        "\nDecision semantics:\n"
        "- NO_TRADE = enough evidence that an entry is NOT justified: a DISQUALIFIER is PRESENT (uncertainty_basis.kind CONFIRMED_DISQUALIFIER), or every applicable item is resolved "
        "and a REQUIREMENT is NOT_MET (CONFIRMED_REQUIREMENT_NOT_MET). A confirmed disqualifier justifies NO_TRADE even when other items are unknown.\n"
        "- ABSTAIN = material information is missing, uncertain or contradictory and no disqualifier is confirmed (kinds UNCONFIRMED_PATTERN, INSUFFICIENT_HISTORY, UNDETERMINED_STRUCTURE, "
        "CONFLICTING_OBSERVATIONS). Do not turn uncertainty into a confirmed rejection. Missing information that does not affect any applicable rule is IRRELEVANT_MISSING.\n"
        "Zone stages: CANDIDATE_AREA = a market area from the observations (not a zone); CONFIRMED_METHODOLOGICAL_ZONE = a zone confirmed under the methodology but not the V1 buyer zone; "
        "V1_QUALIFIED_BUYER_ZONE = a broken-high buyer zone with breakout, departure and retest evidence (BZ-n with broken_at, departed_at, htf_retested true). Never call a candidate a V1 zone; "
        "ENTER needs V1_QUALIFIED_BUYER_ZONE with breakout_evidence_ids, departure_evidence_ids and retest_evidence_ids.\n"
        "Knowledge: cite a retrieved unit only in supporting_knowledge_unit_ids / knowledge_citations (unit_id, its authority exactly as delivered, and a verbatim quote that supports the claim); "
        "never as rule_ids or evidence_ids; keep AA_ORIGINAL (his words) apart from AA_DERIVED and other authorities. Citing nothing is allowed."
    )
    return base + "\n" + _role_vocabulary_text() + rules + "\nrule_roles=" + format_rule_roles_table()


def _evaluate_rules(obj: Dict[str, Any], ev_index: Dict[str, Any]) -> Dict[str, Any]:
    """Role-checked view of mandatory_rule_evaluation: statuses per rule, evidence-cited rules, malformed items, conflicts."""
    items = obj.get("mandatory_rule_evaluation")
    out: Dict[str, Any] = {"seen": {}, "cited": set(), "bad": [], "conflicts": [], "not_a_list": not isinstance(items, list), "roles": {}, "warnings": []}
    if out["not_a_list"]:
        return out
    for it in items:
        if not isinstance(it, dict) or it.get("rule_id") not in RULE_BY_ID:
            out["bad"].append("unknown_rule_or_nonobject")
            continue
        rid = it["rule_id"]
        try:
            role = rule_role(rid)
        except KeyError:
            out["bad"].append(f"{rid}:not_in_rule_role_registry")
            continue
        claimed = it.get("role")
        if claimed is not None and str(claimed).upper().strip() != role:
            out["bad"].append(f"{rid}:role_mismatch(host={role})")
        st = str(it.get("status", "")).upper().strip()
        if st not in ROLE_STATUSES[role]:
            if role == "OBSERVATION":
                # An observation can neither qualify nor block, so an out-of-vocabulary status on it carries no decision weight: a recorded, non-blocking warning.
                # (On a REQUIREMENT or DISQUALIFIER the same slip is a blocking error: the status could otherwise stand in for MET or ABSENT.)
                out["warnings"].append(f"{rid}:observation_status_{st or 'EMPTY'}_outside_vocabulary_ignored")
                continue
            out["bad"].append(f"{rid}:status_{st or 'EMPTY'}_invalid_for_{role}")
            continue
        eids = it.get("evidence_ids") or []
        if not isinstance(eids, list) or any(e not in ev_index for e in eids):
            out["bad"].append(f"{rid}:unknown_evidence_id")
        elif eids:
            out["cited"].add(rid)
        if rid in out["seen"] and out["seen"][rid] != st:
            out["conflicts"].append(rid)
        out["seen"][rid] = st
        out["roles"][rid] = role
    return out


def _host_fact_for(rid: str, blinded_payload: Dict[str, Any], host_facts: Optional[Dict[str, Any]]) -> Optional[str]:
    if rid == "zone.downtrend" and host_facts is not None:
        return downtrend_fact(host_facts)
    chk = HOST_FACT_CHECKS.get(rid)
    return chk(blinded_payload) if chk else None


def _completeness_v2(
    obj: Dict[str, Any],
    dec: str,
    ev_index: Dict[str, Any],
    contradiction: bool,
    has_blocking_disq: bool,
    blinded_payload: Dict[str, Any],
    host_facts: Optional[Dict[str, Any]] = None,
    contract: str = CONTRACT_V2,
    host_verified_absence: Optional[bool] = None,
) -> Tuple[str, str]:
    """Role-aware completeness check. Returns (verdict, detail).

    ENTER needs every applicable REQUIREMENT MET, every applicable DISQUALIFIER demonstrably ABSENT, evidence, and no unresolved contradiction. An OBSERVATION never
    qualifies and never blocks. INSUFFICIENT is never read as ABSENT, NA never as ABSENT, NOT_MET never as ABSENT: a status outside the role vocabulary is an error.
    Under v3 a DISQUALIFIER the model did not list is accepted as absent ONLY when the host-verified fact says 'clear' (an independent check, never the model's silence alone).
    """
    if host_verified_absence is None:
        host_verified_absence = contract == CONTRACT_V3
    ev = _evaluate_rules(obj, ev_index)
    if ev["not_a_list"]:
        return "overclaim", "mandatory_rule_evaluation must be a list under a role-aware contract"
    seen, cited = ev["seen"], ev["cited"]
    if ev["bad"]:
        return "overclaim", "invalid role-aware rule items: " + "; ".join(sorted(set(ev["bad"])))
    if ev["conflicts"]:
        return "contradicts", f"conflicting statuses for rule(s): {sorted(set(ev['conflicts']))}"
    # Payload consistency: a disqualifier cannot be declared ABSENT against observed facts.
    facts = {rid: _host_fact_for(rid, blinded_payload, host_facts) for rid in HOST_FACT_CHECKS}
    refuted = sorted(rid for rid, f in facts.items() if seen.get(rid) == "ABSENT" and f == "present")
    if refuted:
        return "contradicts", f"declared ABSENT but verified observations show the condition: {refuted}"
    if dec != "ENTER":
        return "ok", f"{dec} role-aware completeness check passed"
    if contradiction:
        return "contradicts", "ENTER despite contradiction_check.has_contradiction=True"
    if has_blocking_disq:
        return "contradicts", "ENTER despite BLOCKING disqualifying_condition"
    present = sorted(r for r, s in seen.items() if ev["roles"][r] == "DISQUALIFIER" and s == "PRESENT")
    if present:
        return "contradicts", f"ENTER despite disqualifying condition(s) PRESENT: {present}"
    unmet = sorted(r for r, s in seen.items() if ev["roles"][r] == "REQUIREMENT" and s != "MET")
    if unmet:
        return "contradicts", f"ENTER despite unmet/unverified requirement(s): {unmet}"
    # Unknown is never proof of absence, whether or not the rule is mandatory to list.
    unverified = sorted(r for r, s in seen.items() if ev["roles"][r] == "DISQUALIFIER" and s != "ABSENT")
    unverified += sorted(r for r, f in facts.items() if seen.get(r) == "ABSENT" and f == "unknown")
    if unverified:
        return "overclaim", f"ENTER with unverifiable disqualifier check(s): {unverified}"
    missing: List[str] = []
    host_verified: List[str] = []
    for rid, (role, needed) in sorted(RULE_SEMANTICS.items()):
        if not needed:
            continue
        want = "MET" if role == "REQUIREMENT" else "ABSENT"
        if seen.get(rid) == want:
            if rid not in cited:
                missing.append(f"{rid}({want} without evidence_ids)")
            continue
        if seen.get(rid) is None and role == "DISQUALIFIER" and host_verified_absence and facts.get(rid) == "clear":
            host_verified.append(rid)
            continue
        missing.append(f"{rid}(need {want}, got {seen.get(rid, 'MISSING')})")
    if missing:
        return "overclaim", f"ENTER lacks explicit passing evaluation for: {missing}"
    tail = f"; host-verified absence for unlisted disqualifier(s): {host_verified}" if host_verified else ""
    if ev["warnings"]:
        tail += f"; non-blocking observation warnings: {sorted(ev['warnings'])}"
    return "ok", "role-aware mandatory rules complete and consistent" + tail


def _zone_stage_gate(obj: Dict[str, Any], dec: str, ev_index: Dict[str, Any], blinded_payload: Dict[str, Any]) -> Tuple[str, str]:
    """v3: a zone claim must carry its stage; only a V1-qualified broken-high buyer zone with breakout, departure and retest evidence may support ENTER."""
    za = obj.get("zone_assessment")
    if not isinstance(za, dict) or za.get("stage") not in ZONE_STAGES:
        return "overclaim", f"zone_assessment.stage must be one of {list(ZONE_STAGES)}"
    stage = za["stage"]
    if stage == "V1_QUALIFIED_BUYER_ZONE":
        zid = za.get("zone_id")
        zone = next((z for z in blinded_payload.get("buyer_zones", []) if z.get("evidence_id") == zid), None)
        if zone is None:
            return "contradicts", f"V1_QUALIFIED_BUYER_ZONE claims zone_id {zid!r} that is not a host buyer zone"
        if not (zone.get("kind") == "broken_high" and zone.get("broken_at") and zone.get("departed_at") and zone.get("htf_retested") is True):
            return "contradicts", f"host zone {zid} lacks verified breakout, departure and retest (kind={zone.get('kind')}, broken_at={zone.get('broken_at')}, departed_at={zone.get('departed_at')}, htf_retested={zone.get('htf_retested')})"
        for k in ("breakout_evidence_ids", "departure_evidence_ids", "retest_evidence_ids"):
            v = za.get(k)
            if not isinstance(v, list) or not v or any(e not in ev_index for e in v):
                return "overclaim", f"V1_QUALIFIED_BUYER_ZONE needs non-empty known evidence ids in {k}"
    if dec == "ENTER" and stage != "V1_QUALIFIED_BUYER_ZONE":
        return "contradicts", f"ENTER needs zone stage V1_QUALIFIED_BUYER_ZONE, got {stage}"
    return "ok", f"zone stage {stage} consistent"


def _norm_text(t: Any) -> str:
    return " ".join(str(t or "").split())


def _knowledge_gate(obj: Dict[str, Any], delivered: Optional[Dict[str, Dict[str, Any]]]) -> Tuple[str, str]:
    """v3: every cited knowledge unit must exist, have been delivered or retrieved, carry its true authority, and contain the quoted passage.
    Mechanical support only: whether the passage means what the model claims stays with the independent verifier. No citation quota."""
    ids = obj.get("supporting_knowledge_unit_ids")
    if not isinstance(ids, list) or any(not isinstance(i, str) for i in ids):
        return "overclaim", "supporting_knowledge_unit_ids must be a list of strings (empty is allowed)"
    cits = obj.get("knowledge_citations", [])
    if not isinstance(cits, list) or any(not isinstance(c, dict) for c in cits):
        return "overclaim", "knowledge_citations must be a list of objects"
    if not ids and not cits:
        return "ok", "no knowledge cited"
    if delivered is None:
        return "overclaim", "knowledge cited but the delivered or retrieved units are unknown to the validator: cannot verify"
    problems: List[str] = []
    for uid in ids:
        if uid in RULE_BY_ID or uid in ("MKT-OBS",) or uid.startswith(("BZ-", "SZ-", "VOL-", "PAT-")):
            problems.append(f"{uid}:not_a_knowledge_unit_id")
        elif uid not in delivered:
            problems.append(f"{uid}:not_delivered_or_retrieved")
    cited_ids = set()
    for c in cits:
        uid = c.get("unit_id")
        cited_ids.add(uid)
        u = delivered.get(uid)
        if u is None:
            problems.append(f"{uid}:citation_unit_not_delivered_or_retrieved")
            continue
        if str(c.get("authority", "")) != str(u.get("authority", "")):
            problems.append(f"{uid}:authority_misidentified(claimed={c.get('authority')!r}, actual={u.get('authority')!r})")
        q = _norm_text(c.get("quote"))
        if not q:
            problems.append(f"{uid}:empty_quote")
        elif q not in _norm_text(u.get("text")):
            problems.append(f"{uid}:quote_not_in_unit")
        if uid not in ids:
            problems.append(f"{uid}:citation_not_listed_in_supporting_knowledge_unit_ids")
    uncited = [i for i in ids if i not in cited_ids]
    if uncited:
        problems.append(f"listed_without_quote:{uncited}")
    if problems:
        return "contradicts" if any("not_delivered" in p or "authority_misidentified" in p or "quote_not_in_unit" in p for p in problems) else "overclaim", "; ".join(problems)
    return "ok", f"{len(ids)} knowledge unit(s) cited, delivered, correctly attributed and quoted"


def _uncertainty_semantics(obj: Dict[str, Any], dec: str, seen: Dict[str, str], roles: Dict[str, str], blinded_payload: Dict[str, Any],
                           host_facts: Optional[Dict[str, Any]], has_blocking_disq: bool, contradiction: bool) -> Tuple[str, str, str]:
    """v3: NO_TRADE = enough evidence that entry is not justified; ABSTAIN = material information missing, uncertain or contradictory.
    Returns (verdict, detail, expected_decision). A confirmed disqualifier justifies NO_TRADE despite other unknowns; with no confirmed disqualifier and unresolved
    required evidence uncertainty is never converted into a confirmed rejection. Neither outcome can enter."""
    ub = obj.get("uncertainty_basis")
    if not isinstance(ub, dict) or ub.get("kind") not in UNCERTAINTY_KINDS:
        return "overclaim", f"uncertainty_basis.kind must be one of {list(UNCERTAINTY_KINDS)}", "ABSTAIN"
    kind = ub["kind"]
    host_present = any(_host_fact_for(r, blinded_payload, host_facts) == "present" for r in HOST_FACT_CHECKS)
    confirmed_disq = host_present or has_blocking_disq or any(roles.get(r) == "DISQUALIFIER" and s == "PRESENT" for r, s in seen.items())
    unresolved = (kind in _UNRESOLVED_KINDS or contradiction
                  or any(roles.get(r) in ("REQUIREMENT", "DISQUALIFIER") and s == "INSUFFICIENT" for r, s in seen.items())
                  or any(_host_fact_for(r, blinded_payload, host_facts) == "unknown" for r in HOST_FACT_CHECKS))
    failed_req = any(roles.get(r) == "REQUIREMENT" and s == "NOT_MET" for r, s in seen.items())
    if confirmed_disq:
        expected = "NO_TRADE"
    elif unresolved:
        expected = "ABSTAIN"
    elif failed_req:
        expected = "NO_TRADE"
    else:
        expected = "ENTER"
    if kind == "CONFIRMED_DISQUALIFIER" and not confirmed_disq:
        return "overclaim", "uncertainty_basis claims CONFIRMED_DISQUALIFIER but no disqualifier is PRESENT or BLOCKING", expected if expected != "ENTER" else dec
    if kind == "CONFIRMED_REQUIREMENT_NOT_MET" and not failed_req:
        return "overclaim", "uncertainty_basis claims CONFIRMED_REQUIREMENT_NOT_MET but no requirement is NOT_MET", expected if expected != "ENTER" else dec
    if dec == expected:
        return "ok", f"{dec} consistent with the rule evaluation (basis {kind})", expected
    if dec == "ENTER":
        return "contradicts", f"ENTER but the rule evaluation supports {expected} (basis {kind})", expected
    if dec == "NO_TRADE" and expected == "ABSTAIN":
        return "overclaim", "NO_TRADE without a confirmed disqualifier while required evidence is unresolved: uncertainty converted into a confirmed rejection", expected
    if dec == "ABSTAIN" and expected == "NO_TRADE":
        return "overclaim", "ABSTAIN although a confirmed disqualifier (or a fully resolved unmet requirement) justifies NO_TRADE", expected
    if dec == "ABSTAIN" and expected == "ENTER":
        return "overclaim", "ABSTAIN without any unresolved, contradictory or missing material information", "ABSTAIN"
    return "overclaim", f"{dec} is inconsistent with the rule evaluation ({expected})", expected


PERCEPTION_MAX_INPUT_TOKENS = 31000   # owner-approved bound for the perception path only (bound approval, not a paid-call authorization)


def build_ai_prompt(blinded_payload: Dict[str, Any], knowledge: Optional[Dict[str, Any]] = None,
                    observations: Optional[Dict[str, Any]] = None, contract: str = "legacy") -> str:
    """Build the blinded V1 methodological prompt (contains zero verdict/label leakage).

    `knowledge` (TL-ISSUE-001) is an optional retrieved-knowledge block from `core.knowledge_library.knowledge_context`.
    With `knowledge=None` the prompt is byte-identical to the frozen V1 prompt.
    `contract="role_aware"` (TL-ISSUE-003, the developed path) swaps the single-vocabulary output contract for the role-aware v3 contract and its decision semantics;
    the default "legacy" keeps the frozen V1 prompt byte for byte (comparison reference only).
    """
    role_aware = contract == "role_aware"
    if contract not in ("legacy", "role_aware"):
        raise ValueError("contract must be 'legacy' or 'role_aware'")
    prompt_body = {k: v for k, v in blinded_payload.items() if k != "evidence_index"}
    base = (
        "You are TradingLab's methodological analyst applying Ahmed Abu Abdullah's V1 trading methodology.\n"
        "Scope: Long-only, completed 5m/15m Bullish Fakey inside a valid higher-timeframe (60m/daily) broken-high buyer zone, "
        "with HTF negativity checks, opposing-zone review, and <= 3.0% stop distance.\n"
        "Conventions:\n"
        "- Teacher pattern-stop % is measured from mother_high down to observed_low (<= 3.0%); execution entry-risk from confirm_close is also checked independently.\n"
        "- Reject entry (NO_TRADE) if confirm_close remains below buyer_zone.lo (wick sweeps that close back inside remain valid), if an unbroken seller zone overlaps inside the relevant buyer zone, if HTF is in downtrend, or if opposing clearance violates the 2R engineering policy.\n"
        "- Do NOT reject solely due to zone calendar age or non-down sideways HTF with an intact broken-high zone; do NOT invent a numeric max HTF zone width — decide ABSTAIN if insufficient HTF bars exist OR extreme zone width creates unresolved methodological ambiguity.\n"
        "- Distinguish teacher-confirmed rules from engineering policies.\n"
        "Rules:\n"
        "1. Rely ONLY on the supplied causal verified observations. Do NOT invent prices, candles, or rule IDs.\n"
        + ("2. NO_TRADE only when the evidence justifies rejecting the entry (a confirmed disqualifier, or every applicable item resolved with a requirement not met). "
           "ABSTAIN when material information is missing, uncertain or contradictory and no disqualifier is confirmed.\n"
           "3. A confirmed disqualifier decides NO_TRADE even if other items are unknown. Never turn uncertainty into a confirmed rejection.\n"
           if role_aware else
           "2. If mandatory evidence is missing or unresolved ambiguity blocks judgment, decide ABSTAIN.\n"
           "3. If a disqualifying condition or contradiction is present, decide NO_TRADE.\n") +

        "4. Explicitly record opposing_evidence even when non-blocking, plus explanation_ar strictly in Arabic (>=60% Arabic letters) using Abu Abdullah's Arabic terminology.\n"
        "5. Cite ONLY observed evidence_ids (`BZ-*`, `SZ-*`, `PAT-FAKEY-1`, `VOL-*`, or `MKT-OBS`) and rule_ids from methodology_knowledge.\n"
        f"6. Return ONE JSON object matching required keys {json.dumps(AI_OUTPUT_SCHEMA['required_fields'] + (list(V3_EXTRA_REQUIRED_FIELDS) + ['contract_version'] if role_aware else []))} and this exact contract:\n"
        f"{format_ai_output_contract_v3() if role_aware else format_ai_output_contract()}\n\n"
        f"VERIFIED_OBSERVATIONS_JSON:\n{json.dumps(prompt_body, ensure_ascii=False)}"
    )
    if knowledge is None and observations is None:
        return base
    if knowledge is not None:
        base = _with_knowledge(base, knowledge, role_aware)
    if observations is not None:
        base += (
            "\n\nPERCEPTION_JSON (TL-ISSUE-002: computed from the same closed candles. 'fact' items are arithmetic on printed prices; "
            "'candidate' items come from a stated construction and are not validated zones; 'structure' sections are the owner's V1 operational "
            "definition, not a teacher rule. Treat them as supplied causal observations (cite MKT-OBS); they are not a verdict and you may dispute "
            "them against the candles. section_manifest lists every computed section and whether it is included here.)\n"
            + json.dumps(observations, ensure_ascii=False, separators=(",", ":"))
        )
    return base


def _with_knowledge(base: str, knowledge: Dict[str, Any], role_aware: bool = False) -> str:
    cite = ("Do NOT cite unit_ids as rule_ids or evidence_ids; cite only rule_ids from methodology_knowledge."
            if not role_aware else
            "Do NOT cite unit_ids as rule_ids or evidence_ids; cite retrieved units only in supporting_knowledge_unit_ids / knowledge_citations (exact authority and a verbatim quote); "
            "cite rule_ids only from methodology_knowledge.")
    return (
        base
        + "\n\nRETRIEVED_KNOWLEDGE_JSON (exact passages from the methodology library, grouped by authority; AA_ORIGINAL is Abu Abdullah's own "
        "words, AA_DERIVED is a project compilation or paraphrase of them, other authorities are not his rules). These passages are context: "
        f"use them to apply his conditions and exceptions faithfully. {cite} If a passage conflicts with host-verified observations, the observations win.\n"
        + json.dumps(knowledge, ensure_ascii=False)
    )


@dataclass(frozen=True)
class AIValidationReport:
    raw_response_body: str
    raw_text: str
    raw_decision: str
    gated_decision: str
    valid_schema: bool
    entailment_overall: str
    entailment_gates: Dict[str, Dict[str, Any]]
    errors: Tuple[str, ...]
    parsed_json: Optional[Dict[str, Any]]
    usage: Dict[str, Any]
    finish_reason: Optional[str]
    gate_overrode_ai: bool
    override_reason: Optional[str]


def _frame_hint(text: str) -> Optional[str]:
    s = str(text).upper()
    if "60M" in s or "60 M" in s or "H1" in s or "HOURLY" in s or "1H" in s:
        return "60m"
    if "DAILY" in s or "1D" in s:
        return "daily"
    return None


def _trend_gate(obj: Dict[str, Any], host_facts: Optional[Dict[str, Any]]) -> Tuple[str, str]:
    """Check every trend assertion against confirmed structural swings, whatever the decision (D-116).

    Symmetric: PRESENT and ABSENT downtrend claims, OBSERVED and NOT_OBSERVED uptrend claims, and
    downtrend codes in disqualifying_conditions / opposing_evidence. INSUFFICIENT and NA assert nothing.
    Unsupported -> overclaim; refuted by the structure -> contradicts. Never changes the decision.
    """
    if host_facts is None:
        return "overclaim", "host structural trend facts missing; trend claims cannot be verified"
    problems: List[Tuple[str, str]] = []
    items = obj.get("mandatory_rule_evaluation") if isinstance(obj.get("mandatory_rule_evaluation"), list) else []
    for it in items:
        if not isinstance(it, dict):
            continue
        rid, st = it.get("rule_id"), str(it.get("status", "")).upper().strip()
        if rid == "zone.downtrend" and st in ("PRESENT", "ABSENT"):
            f = downtrend_fact(host_facts)
            if st == "PRESENT" and f != "present":
                problems.append(("contradicts" if f == "clear" else "overclaim", f"zone.downtrend PRESENT but structural fact is {f}"))
            if st == "ABSENT" and f != "clear":
                problems.append(("contradicts" if f == "present" else "overclaim", f"zone.downtrend ABSENT but structural fact is {f}"))
        if rid == "zone.uptrend" and st in ("OBSERVED", "NOT_OBSERVED"):
            f = uptrend_fact(host_facts)
            if st == "OBSERVED" and f != "present":
                problems.append(("contradicts" if f == "absent" else "overclaim", f"zone.uptrend OBSERVED but structural fact is {f}"))
            if st == "NOT_OBSERVED" and f == "present" and all(
                (v or {}).get("state") in ("ESTABLISHED_UP", "CORRECTIVE_IN_UPTREND") for v in host_facts["frames"].values()):
                problems.append(("contradicts", "zone.uptrend NOT_OBSERVED but every frame has confirmed upward structure"))
    claims = []
    for key, field_ in (("disqualifying_conditions", "code"), ("opposing_evidence", "kind")):
        for d in obj.get(key) if isinstance(obj.get(key), list) else []:
            if isinstance(d, dict) and "DOWNTREND" in str(d.get(field_, "")).upper():
                claims.append((f"{key}.{d.get(field_)}", _frame_hint(d.get(field_, ""))))
    for label, frame in claims:
        f = downtrend_fact(host_facts, frame)
        if f != "present":
            problems.append(("contradicts" if f == "clear" else "overclaim",
                             f"{label} asserts a downtrend{' on ' + frame if frame else ''} but structural fact is {f}"))
    if not problems:
        return "ok", "trend assertions consistent with confirmed structural swings"
    verdict = "contradicts" if any(v == "contradicts" for v, _ in problems) else "overclaim"
    states = {k: (v or {}).get("state") for k, v in host_facts["frames"].items()}
    return verdict, "; ".join(d for _, d in problems) + f" (host structure: {states})"


def validate_ai_entailment(
    obj: Dict[str, Any],
    blinded_payload: Dict[str, Any],
    host_facts: Optional[Dict[str, Any]] = None,
    *,
    check_trend: bool = False,
    delivered_knowledge: Optional[Dict[str, Dict[str, Any]]] = None,
    host_verified_absence: Optional[bool] = None,
) -> Dict[str, Any]:
    """Verify mechanical evidence-entailment of AI claims against blinded causal observations.

    Aligns directly with runtime/entail.py verdicts ('ok', 'overclaim', 'contradicts',
    'unverifiable') and fails closed whenever any gate returns 'overclaim' or 'contradicts'.
    """
    ev_index = blinded_payload.get("evidence_index", {})
    counts = blinded_payload.get("data_counts", {})
    buyer_zones = blinded_payload.get("buyer_zones", [])
    bz_by_id = {z["evidence_id"]: z for z in buyer_zones}
    seller_zones = blinded_payload.get("seller_zones", [])
    sz_by_id = {z["evidence_id"]: z for z in seller_zones}
    pattern = blinded_payload.get("completed_pattern")
    recent_ltf = blinded_payload.get("recent_ltf_bars", [])
    opposing = blinded_payload.get("opposing_facts", {})

    dec = str(obj.get("decision", "")).upper().strip()
    sup_ev = obj.get("supporting_evidence_ids") if isinstance(obj.get("supporting_evidence_ids"), list) else []
    sup_rules = obj.get("supporting_rule_ids") if isinstance(obj.get("supporting_rule_ids"), list) else []
    vobs = obj.get("verified_observations") if isinstance(obj.get("verified_observations"), dict) else {}
    mrules = obj.get("mandatory_rule_evaluation") if isinstance(obj.get("mandatory_rule_evaluation"), list) else []
    levels = obj.get("proposed_levels") if isinstance(obj.get("proposed_levels"), dict) else {}
    cc_raw = obj.get("contradiction_check")
    contradiction = cc_raw.get("has_contradiction") is True if isinstance(cc_raw, dict) else False
    disq_list = obj.get("disqualifying_conditions") if isinstance(obj.get("disqualifying_conditions"), list) else []
    has_blocking_disq = any(isinstance(d, dict) and str(d.get("severity", "")).upper() == "BLOCKING" for d in disq_list)

    def _gate(verdict: str, gate: str, detail: str) -> Dict[str, Any]:
        assert verdict in ENTAIL_VERDICTS
        return {"gate": gate, "state": dec, "verdict": verdict, "detail": detail}

    gates: Dict[str, Dict[str, Any]] = {}

    # 1. HTF sufficiency
    has_htf = (counts.get("h1_closed_bars", 0) >= 10) or (counts.get("daily_closed_bars", 0) >= 10)
    if dec == "ENTER" and not has_htf:
        gates["htf_sufficiency"] = _gate("contradicts", "htf_sufficiency", "ENTER claimed with <10 closed 60m and <10 closed daily bars")
    else:
        gates["htf_sufficiency"] = _gate("ok", "htf_sufficiency", "HTF bar count consistent with decision")

    # 2. Zone contact & citation entailment
    cited_bz = [eid for eid in sup_ev if str(eid).startswith("BZ-")]
    obs_bz = vobs.get("buyer_zone_id")
    if dec == "ENTER":
        if not cited_bz or any(eid not in bz_by_id for eid in cited_bz):
            gates["zone"] = _gate("overclaim", "zone", f"ENTER missing valid BZ-* citation: cited={cited_bz}")
        elif obs_bz and obs_bz not in bz_by_id:
            gates["zone"] = _gate("overclaim", "zone", f"verified_observations.buyer_zone_id={obs_bz!r} not in observed buyer_zones")
        else:
            touched_any = False
            check_bars = recent_ltf[-12:]
            for bz_id in cited_bz:
                z = bz_by_id[bz_id]
                if z.get("htf_retested") or any(b["l"] <= z["hi"] * 1.002 and b["h"] >= z["lo"] * 0.995 for b in check_bars):
                    touched_any = True
                    break
            if not touched_any:
                gates["zone"] = _gate("overclaim", "zone", f"cited buyer zone(s) {cited_bz} never touched by HTF or recent LTF bars")
            else:
                gates["zone"] = _gate("unverifiable", "zone", "buyer zone contact present; zone quality remains expert adjudication")
    else:
        bad_bz = [eid for eid in cited_bz if eid not in bz_by_id]
        if bad_bz:
            gates["zone"] = _gate("overclaim", "zone", f"non-existent buyer zone IDs cited: {bad_bz}")
        else:
            gates["zone"] = _gate("ok", "zone", f"{dec} zone claims consistent with observations")

    # 3. Pattern entailment
    pat_rule_met = any(
        isinstance(item, dict) and item.get("rule_id") == "pattern.fakey" and str(item.get("status", "")).upper() == "MET"
        for item in mrules
    )
    if pat_rule_met and pattern is None:
        gates["pattern"] = _gate("contradicts", "pattern", "mandatory_rule_evaluation marks pattern.fakey MET when completed_pattern is None")
    elif dec == "ENTER":
        if pattern is None:
            gates["pattern"] = _gate("contradicts", "pattern", "ENTER claimed with no completed_pattern in blinded observations")
        elif "PAT-FAKEY-1" not in sup_ev or vobs.get("pattern_id") != "PAT-FAKEY-1":
            gates["pattern"] = _gate("overclaim", "pattern", "ENTER must cite PAT-FAKEY-1 in supporting_evidence_ids and verified_observations.pattern_id")
        elif not pat_rule_met:
            gates["pattern"] = _gate("overclaim", "pattern", "ENTER must mark pattern.fakey MET in mandatory_rule_evaluation")
        else:
            gates["pattern"] = _gate("ok", "pattern", "PAT-FAKEY-1 present and cited consistently")
    else:
        gates["pattern"] = _gate("ok", "pattern", f"{dec} pattern claims consistent with observations")

    # 4. Obstruction / opposing seller zone entailment
    cited_sz = [eid for eid in sup_ev if str(eid).startswith("SZ-")]
    inside_sz = opposing.get("inside_seller_zone_ids") or []
    if any(eid not in sz_by_id for eid in cited_sz):
        gates["obstruction"] = _gate("overclaim", "obstruction", f"unknown seller zone IDs cited: {cited_sz}")
    elif dec == "ENTER" and inside_sz:
        gates["obstruction"] = _gate("contradicts", "obstruction", f"ENTER claimed while confirm_close sits inside unbroken seller zone(s) {inside_sz}")
    elif dec == "ENTER":
        gates["obstruction"] = _gate("unverifiable", "obstruction", "opposing zone clearance is an expert/policy interpretation")
    else:
        gates["obstruction"] = _gate("ok", "obstruction", f"{dec} obstruction claims consistent")

    # 5. Numerical & levels accuracy verification (0.5% tolerance + 3% stop rule)
    p_entry = levels.get("entry")
    p_stop = levels.get("stop")
    if dec == "ENTER":
        if not isinstance(p_entry, (int, float)) or not isinstance(p_stop, (int, float)) or isinstance(p_entry, bool) or isinstance(p_stop, bool):
            gates["levels"] = _gate("contradicts", "levels", "ENTER missing numeric proposed_levels.entry/stop")
        elif p_stop <= 0 or p_stop >= p_entry or ((p_entry - p_stop) / p_entry * 100.0) > 3.0:
            gates["levels"] = _gate("contradicts", "levels", f"proposed levels violate ordering or >3% stop limit (entry={p_entry}, stop={p_stop})")
        elif pattern is not None:
            obs_entry = float(pattern["confirm_close"])
            obs_stop = float(pattern["observed_low"])
            err_e = abs(float(p_entry) - obs_entry) / obs_entry if obs_entry > 0 else 1.0
            err_s = abs(float(p_stop) - obs_stop) / obs_stop if obs_stop > 0 else 1.0
            if err_e > 0.005 or err_s > 0.005:
                gates["levels"] = _gate(
                    "contradicts",
                    "levels",
                    f"proposed_levels deviate >0.5% from observed pattern (entry {p_entry} vs {obs_entry}, stop {p_stop} vs {obs_stop})",
                )
            else:
                gates["levels"] = _gate("ok", "levels", "proposed entry/stop match observed pattern within 0.5% and <=3% stop limit")
        else:
            gates["levels"] = _gate("contradicts", "levels", "ENTER levels proposed without completed_pattern")
    else:
        gates["levels"] = _gate("ok", "levels", f"no numeric entry commitment on {dec}")

    # 6. Mandatory rule completeness & logical consistency
    bad_mrule = False
    has_unmet_mrule = False
    met_rule_ids = set()
    cv = obj.get("contract_version")
    if cv in ROLE_AWARE_CONTRACTS:
        v2_verdict, v2_detail = _completeness_v2(obj, dec, ev_index, contradiction, has_blocking_disq, blinded_payload, host_facts, contract=cv, host_verified_absence=host_verified_absence)
        gates["completeness"] = _gate(v2_verdict, "completeness", v2_detail)
        mrules = []
    if cv == CONTRACT_V3:
        zv, zd = _zone_stage_gate(obj, dec, ev_index, blinded_payload)
        gates["zone_stage"] = _gate(zv, "zone_stage", zd)
        kv, kd = _knowledge_gate(obj, delivered_knowledge)
        gates["knowledge"] = _gate(kv, "knowledge", kd)
        ev3 = _evaluate_rules(obj, ev_index)
        if ev3["bad"] or ev3["conflicts"] or ev3["not_a_list"]:
            uv, ud, ue = "overclaim", "rule evaluation malformed: uncertainty semantics cannot be established", "ABSTAIN"
        else:
            uv, ud, ue = _uncertainty_semantics(obj, dec, ev3["seen"], ev3["roles"], blinded_payload, host_facts, has_blocking_disq, contradiction)
        gates["uncertainty"] = _gate(uv, "uncertainty", ud)
        gates["uncertainty"]["expected_decision"] = ue
    for item in mrules:
        if not isinstance(item, dict) or item.get("rule_id") not in RULE_BY_ID:
            bad_mrule = True
            continue
        st = str(item.get("status", "")).upper().strip()
        if st not in ("MET", "NOT_MET", "INSUFFICIENT", "NA"):
            bad_mrule = True
            continue
        eids = item.get("evidence_ids") or []
        if not isinstance(eids, list) or any(eid not in ev_index for eid in eids):
            bad_mrule = True
        if st == "MET":
            met_rule_ids.add(item["rule_id"])
        elif st in ("NOT_MET", "INSUFFICIENT"):
            has_unmet_mrule = True

    if cv in ROLE_AWARE_CONTRACTS:
        pass
    elif bad_mrule:
        gates["completeness"] = _gate("overclaim", "completeness", "mandatory_rule_evaluation contains unknown rule_id, status, or evidence_id")
    elif dec == "ENTER":
        required_met = {"zone.broken_high", "pattern.fakey", "method.stop"}
        if contradiction:
            gates["completeness"] = _gate("contradicts", "completeness", "ENTER despite contradiction_check.has_contradiction=True")
        elif has_blocking_disq:
            gates["completeness"] = _gate("contradicts", "completeness", "ENTER despite BLOCKING disqualifying_condition")
        elif has_unmet_mrule:
            gates["completeness"] = _gate("contradicts", "completeness", "ENTER despite NOT_MET/INSUFFICIENT item in mandatory_rule_evaluation")
        elif not required_met.issubset(met_rule_ids):
            missing_r = sorted(required_met - met_rule_ids)
            gates["completeness"] = _gate("overclaim", "completeness", f"ENTER missing mandatory MET rules: {missing_r}")
        else:
            gates["completeness"] = _gate("ok", "completeness", "mandatory rules complete and logically consistent")
    else:
        gates["completeness"] = _gate("ok", "completeness", f"{dec} completeness check passed")

    # 7. Volume evidence provenance
    cited_vol = [eid for eid in sup_ev if str(eid).startswith("VOL-")]
    if any(eid not in ev_index for eid in cited_vol):
        gates["volume"] = _gate("overclaim", "volume", f"unknown volume evidence IDs cited: {cited_vol}")
    elif cited_vol:
        gates["volume"] = _gate("unverifiable", "volume", "single-feed relative volume ranks are not visually calibrated")
    else:
        gates["volume"] = _gate("ok", "volume", "volume citations consistent")

    # 8. Structural trend assertions (D-116): checked for every decision when requested.
    if check_trend or host_facts is not None:
        t_verdict, t_detail = _trend_gate(obj, host_facts)
        gates["trend"] = _gate(t_verdict, "trend", t_detail)

    failed_gates = [name for name, g in gates.items() if g["verdict"] in ("overclaim", "contradicts")]
    return {
        "overall": "fail" if failed_gates else "pass",
        "failed_gates": failed_gates,
        "gates": gates,
    }


def validate_and_gate_ai_response(
    raw_response_body: str,
    blinded_payload: Dict[str, Any],
    deterministic_obs: V1Observation,
    *,
    require_contract_v2: bool = False,
    host_facts: Optional[Dict[str, Any]] = None,
    require_role_aware: bool = False,
    delivered_knowledge: Optional[Dict[str, Dict[str, Any]]] = None,
    host_verified_absence: Optional[bool] = None,
) -> Tuple[DecisionResult, AIValidationReport]:
    """Parse raw DeepSeek response, run entailment checks, preserve raw output, and enforce deterministic authority."""
    parsed = parse_deepseek_response(raw_response_body)
    errors: List[str] = []
    obj: Optional[Dict[str, Any]] = parsed.parsed_json

    if obj is None or parsed.parse_error is not None:
        errors.append(parsed.parse_error or "parse_failed")
        report = AIValidationReport(
            raw_response_body=parsed.raw_response_body,
            raw_text=parsed.raw_content,
            raw_decision="PARSE_ERROR",
            gated_decision="ABSTAIN",
            valid_schema=False,
            entailment_overall="fail",
            entailment_gates={},
            errors=tuple(errors),
            parsed_json=None,
            usage=parsed.usage,
            finish_reason=parsed.finish_reason,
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
    if obj.get("contract_version") == CONTRACT_V3:
        missing_keys += [k for k in V3_EXTRA_REQUIRED_FIELDS if k not in obj]
    if missing_keys:
        errors.append(f"missing_required_keys:{','.join(missing_keys)}")
    if require_contract_v2 and obj.get("contract_version") != CONTRACT_V2:
        errors.append(f"contract_version_missing_or_invalid:{obj.get('contract_version')!r}")
    if require_role_aware and obj.get("contract_version") not in ROLE_AWARE_CONTRACTS:
        errors.append(f"contract_version_missing_or_invalid:{obj.get('contract_version')!r}")

    raw_dec = parsed.decision
    if raw_dec not in ("ENTER", "NO_TRADE", "ABSTAIN"):
        errors.append(f"invalid_decision:{raw_dec}")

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

    cc_raw = obj.get("contradiction_check")
    if not isinstance(cc_raw, dict):
        errors.append("invalid_contradiction_check_type")
        contradiction = True
    else:
        contradiction = cc_raw.get("has_contradiction") is True
    disq_raw = obj.get("disqualifying_conditions")
    if disq_raw is not None and not isinstance(disq_raw, list):
        errors.append("invalid_disqualifying_conditions_type")
        disq_list = []
    else:
        disq_list = disq_raw or []
    if not isinstance(obj.get("verified_observations"), dict):
        errors.append("invalid_verified_observations_type")
    if not isinstance(obj.get("methodological_interpretation"), dict):
        errors.append("invalid_methodological_interpretation_type")
    if not isinstance(obj.get("mandatory_rule_evaluation"), list):
        errors.append("invalid_mandatory_rule_evaluation_type")
    if not isinstance(obj.get("opposing_evidence"), list):
        errors.append("invalid_opposing_evidence_type")
    if not isinstance(obj.get("proposed_levels"), dict):
        errors.append("invalid_proposed_levels_type")
    has_blocking_disq = any(isinstance(d, dict) and str(d.get("severity", "")).upper() == "BLOCKING" for d in disq_list)

    if raw_dec == "ENTER":
        if not sup_ev or not sup_rules:
            errors.append("enter_missing_supporting_citations")
        if contradiction:
            errors.append("enter_with_active_contradiction")
        if has_blocking_disq:
            errors.append("enter_with_blocking_disqualifier")

    # Contract v2 requires host structural facts: without them trend claims fail closed.
    entailment = validate_ai_entailment(obj, blinded_payload, host_facts, check_trend=require_contract_v2, delivered_knowledge=delivered_knowledge,
                                           host_verified_absence=host_verified_absence)
    if entailment["overall"] != "pass":
        for fg in entailment["failed_gates"]:
            errors.append(f"entailment_{entailment['gates'][fg]['verdict']}:{fg}:{entailment['gates'][fg]['detail']}")

    type_errs = [e for e in errors if e.startswith("invalid_") and e.endswith("_type")]
    valid_schema = (not missing_keys) and not any(e.startswith("contract_version_missing") for e in errors)
    valid_schema = valid_schema and (not type_errs) and raw_dec in ("ENTER", "NO_TRADE", "ABSTAIN") and "arabic_explanation_invalid" not in errors and "unknown_evidence_ids" not in ",".join(errors) and "unknown_rule_ids" not in ",".join(errors)
    all_valid = not errors
    gated_dec = raw_dec if raw_dec in ("ENTER", "NO_TRADE", "ABSTAIN") else "ABSTAIN"
    overrode = False
    override_reason: Optional[str] = None

    # Non-overridable deterministic & entailment safety checks:
    # insufficient HTF evidence ALWAYS takes precedence to ABSTAIN when AI tries ENTER
    if gated_dec == "ENTER" and deterministic_obs.status == "ABSTAIN":
        gated_dec = "ABSTAIN"
        overrode = True
        override_reason = f"deterministic_insufficient_data:{deterministic_obs.reason_code}"
    elif not all_valid and gated_dec == "ENTER":
        unc = entailment["gates"].get("uncertainty")
        # v3 uncertainty semantics: an invalid ENTER whose rule evaluation leaves material information unresolved is ABSTAIN, not a confirmed rejection.
        gated_dec = unc["expected_decision"] if unc and unc["expected_decision"] in ("NO_TRADE", "ABSTAIN") else "NO_TRADE"
        overrode = True
        override_reason = f"ai_validation_or_entailment_failed:{';'.join(errors)}"
    elif gated_dec == "ENTER" and not deterministic_obs.eligible:
        gated_dec = "NO_TRADE"
        overrode = True
        override_reason = f"deterministic_disqualifier_override:{','.join(deterministic_obs.disqualifiers) or deterministic_obs.reason_code}"
    elif gated_dec == "ENTER" and host_facts is not None and downtrend_fact(host_facts) != "clear":
        # D-116: ENTER needs confirmed absence of an established downtrend on every HTF frame.
        f = downtrend_fact(host_facts)
        gated_dec = "NO_TRADE" if f == "present" else "ABSTAIN"
        overrode = True
        override_reason = f"structural_trend_not_clear:{f}"
    # v3 uncertainty semantics: re-class a non-entering decision between NO_TRADE and ABSTAIN when the rule evaluation says so. Never produces ENTER.
    unc = entailment["gates"].get("uncertainty")
    if gated_dec in ("NO_TRADE", "ABSTAIN") and unc and unc["verdict"] in ("overclaim", "contradicts") and unc["expected_decision"] in ("NO_TRADE", "ABSTAIN") \
            and unc["expected_decision"] != gated_dec:
        override_reason = f"uncertainty_semantics:{gated_dec}->{unc['expected_decision']}:{unc['detail']}"
        gated_dec = unc["expected_decision"]
        overrode = True
    # Nothing above can turn NO_TRADE or ABSTAIN into ENTER.

    # If AI rejects or abstains and all schema/entailment checks pass, respect AI judgment
    entry = deterministic_obs.entry_ref if gated_dec == "ENTER" else None
    stop = deterministic_obs.stop_ref if gated_dec == "ENTER" else None
    target = deterministic_obs.target_ref if gated_dec == "ENTER" else None

    report = AIValidationReport(
        raw_response_body=parsed.raw_response_body,
        raw_text=parsed.raw_content,
        raw_decision=raw_dec,
        gated_decision=gated_dec,
        valid_schema=valid_schema,
        entailment_overall=entailment["overall"],
        entailment_gates=entailment["gates"],
        errors=tuple(errors),
        parsed_json=obj,
        usage=parsed.usage,
        finish_reason=parsed.finish_reason,
        gate_overrode_ai=overrode,
        override_reason=override_reason,
    )

    valid_rule_ids = tuple(rid for rid in sup_rules if rid in RULE_BY_ID) if isinstance(sup_rules, list) else ()
    reason_text = override_reason if overrode else f"ai_{gated_dec.lower()}"
    res = DecisionResult(
        decision=gated_dec,
        decision_source="ai_decision_provider",
        ai_verified=all_valid and not overrode,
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
    """DecisionProvider backed by an AI model transport + persistent budget guard + deterministic gate."""

    source_id = "ai_decision_provider"

    def __init__(
        self,
        *,
        transport: Optional[InferenceTransport] = None,
        allow_network: bool = False,
        max_budget_usd: float = 0.0,
        max_requests: int = 40,
        max_input_tokens: Optional[int] = None,
        model_id: str = PROPOSED_INFERENCE_SPEC["model_id"],
        frame_lookup: Optional[Any] = None,
        ledger: Optional[BudgetReservationLedger] = None,
        authorization_id: Optional[str] = None,
        phase: str = "scored_exam",
        knowledge_library: Optional[Any] = None,
        knowledge_budget_tokens: int = 3000,
        perception: Optional[bool] = None,
        observation_budget_tokens: Optional[int] = None,
        legacy_perception_ack: Optional[str] = None,
    ) -> None:
        # TL-ISSUE-002 final remediation: the developed path receives the perception observations by default. Running WITHOUT them (the
        # frozen V1 reference, or a regression comparison) must be asked for explicitly and say why; an unexplained opt-out is refused.
        if perception is None:
            perception = True
        if not perception and not (legacy_perception_ack and str(legacy_perception_ack).strip()):
            raise ValueError("perception=False (the old, observation-free prompt) needs legacy_perception_ack='<why>'; the developed path uses perception by default")
        self.legacy_perception_ack = legacy_perception_ack if not perception else None
        self.perception = bool(perception)
        self._contract = "role_aware" if self.perception else "legacy"      # TL-ISSUE-003: the developed path uses the role-aware v3 contract
        self.observation_budget_tokens = observation_budget_tokens
        self.knowledge_library = knowledge_library
        self.knowledge_budget_tokens = int(knowledge_budget_tokens)
        self.allow_network = allow_network
        self.max_budget_usd = float(max_budget_usd)
        self.max_requests = int(max_requests)
        # Owner decision 2026-12-09T18:59Z (TL-ISSUE-002): the isolated perception path uses 31,000 (owner thread message 2026-12-09T19:39Z); every other path keeps the frozen
        # 9,000 of PROPOSED_INFERENCE_SPEC (not edited). An explicit value always wins.
        self.max_input_tokens = int(max_input_tokens if max_input_tokens is not None
                                    else (PERCEPTION_MAX_INPUT_TOKENS if perception else PROPOSED_INFERENCE_SPEC["max_input_tokens_per_request"]))
        self.model_id = model_id
        self.transport: InferenceTransport = transport or DisabledNetworkTransport()
        self.frame_lookup = frame_lookup
        self.ledger = ledger
        self.authorization_id = authorization_id
        self.phase = phase
        self.requests_used = 0
        self.audit_log: List[Dict[str, Any]] = []

    def decide_with_frames(
        self,
        obs: V1Observation,
        frames: Dict[int, List[Dict[str, Any]]],
        *,
        case_key: Optional[str] = None,
        phase: Optional[str] = None,
    ) -> DecisionResult:
        if isinstance(self.transport, DisabledNetworkTransport) and (not self.allow_network or self.max_budget_usd <= 0.0):
            raise InferenceAuthorizationError(
                "Offline mode active (allow_network=False, max_budget_usd=$0.00). "
                "Cannot execute live inference without explicit authorization."
            )
        if self.requests_used >= self.max_requests:
            raise InferenceAuthorizationError(f"Request ceiling reached ({self.requests_used}/{self.max_requests})")

        blinded = build_blinded_ai_payload(obs.symbol, frames, obs.cutoff_ms, ltf_frame=obs.ltf_frame)
        knowledge = None
        view = None
        manifest_reserve = 0
        preamble = 0
        bind = getattr(self.transport, "bind_market", None)
        if self.perception:
            # The manifest of every computed section is the guarantee against silent loss, so its cost (measured on the real prompt) is
            # reserved before knowledge. At a roomy bound the knowledge budget is unchanged; at a tight bound the reserve comes out of
            # knowledge, and the audit log says so.
            from core.market_tools import MarketView, pack_observations
            view = MarketView(frames, obs.symbol, obs.cutoff_ms)
            if callable(bind):
                bind(view)
            pack0 = pack_observations(view, 0, estimate_tokens, with_ops_hint=callable(bind))
            added = estimate_tokens(build_ai_prompt(blinded, observations=pack0["block"], contract=self._contract)) - estimate_tokens(build_ai_prompt(blinded, contract=self._contract))
            preamble = added - pack0["tokens"]
            manifest_reserve = added + 40
        overhead_fn = getattr(self.transport, "overhead_tokens", None)
        loop_overhead = int(overhead_fn(estimate_tokens)) if callable(overhead_fn) else 0   # a request loop appends its tool protocol after this bound is checked
        reserve = manifest_reserve + loop_overhead
        if self.knowledge_library is not None:
            from core.knowledge_library import knowledge_context
            # The input-token bound is the owner's cost envelope and is NOT raised here: knowledge gets what is left of it.
            budget = min(self.max_input_tokens - reserve - estimate_tokens(build_ai_prompt(blinded, contract=self._contract)), self.knowledge_budget_tokens)
            for _ in range(8):
                if budget <= 200:
                    knowledge = None
                    break
                knowledge = knowledge_context(self.knowledge_library, blinded, budget_tokens=budget, token_fn=estimate_tokens)
                over = estimate_tokens(build_ai_prompt(blinded, knowledge=knowledge, contract=self._contract)) + reserve - self.max_input_tokens
                if over <= 0:
                    break
                budget -= over + 60
            else:
                knowledge = None
            if knowledge is None:
                self.knowledge_skipped_no_room = getattr(self, "knowledge_skipped_no_room", 0) + 1
        packed = None
        perception_skipped = False
        if self.perception:
            # Order of claims on the input-token bound: V1 prompt, then knowledge (exactly as without perception when the bound is roomy),
            # then perception sections that fit WHOLE. The manifest of all sections is always sent; omitted sections are named, never cut.
            room = self.max_input_tokens - loop_overhead - estimate_tokens(build_ai_prompt(blinded, knowledge=knowledge, contract=self._contract)) - preamble
            if self.observation_budget_tokens is not None:
                room = min(room, int(self.observation_budget_tokens))
            budget = room
            for _ in range(8):
                packed = pack_observations(view, max(budget, 0), estimate_tokens, with_ops_hint=callable(bind))
                over = estimate_tokens(build_ai_prompt(blinded, knowledge=knowledge, observations=packed["block"], contract=self._contract)) + loop_overhead - self.max_input_tokens
                if over <= 0:
                    break
                budget -= over + 20
            else:
                packed = None
                self.perception_skipped_no_room = getattr(self, "perception_skipped_no_room", 0) + 1
                perception_skipped = True
        prompt = build_ai_prompt(blinded, knowledge=knowledge, observations=packed["block"] if packed else None, contract=self._contract)
        eff_case_key = case_key or f"{obs.symbol}:{obs.cutoff_ms}"
        eff_phase = phase or self.phase
        est_in_tokens = estimate_tokens(prompt)
        if est_in_tokens > self.max_input_tokens:
            raise InferenceAuthorizationError(
                f"Input-token bound exceeded for {eff_case_key}: heuristic={est_in_tokens} > max_input_tokens={self.max_input_tokens}"
            )
        max_out_tokens = PROPOSED_INFERENCE_SPEC["max_output_tokens_per_request"]

        res_id: Optional[str] = None
        if self.ledger is not None:
            if not self.authorization_id:
                raise InferenceAuthorizationError("BudgetReservationLedger requires explicit single-use authorization_id.")
            res_id, _ = self.ledger.reserve_call(
                authorization_id=self.authorization_id,
                case_key=eff_case_key,
                phase=eff_phase,
                estimated_input_tokens=est_in_tokens,
                max_output_tokens=max_out_tokens,
                pricing=PROPOSED_INFERENCE_SPEC["pricing_usd_per_1m"],
                max_budget_usd=self.max_budget_usd,
                max_requests=self.max_requests,
            )

        req_payload = {
            "case_key": eff_case_key,
            "phase": eff_phase,
            "model": self.model_id,
            "thinking": {"type": "disabled"},
            "response_format": {"type": "json_object"},
            "max_tokens": max_out_tokens,
            "estimated_input_tokens": est_in_tokens,
            "messages": [{"role": "user", "content": prompt}],
        }
        self.requests_used += 1
        try:
            raw_body = self.transport.complete(req_payload)
        except Exception:
            if self.ledger is not None and res_id is not None:
                self.ledger.settle_call(res_id, usage=None, pricing=PROPOSED_INFERENCE_SPEC["pricing_usd_per_1m"], success=False)
            raise

        delivered = None
        if self.perception:
            delivered = {u["unit_id"]: {"authority": u.get("authority"), "text": u.get("text", "")} for u in ((knowledge or {}).get("units") or [])}
            delivered.update(getattr(self.transport, "retrieved_units", {}) or {})
        decision, report = validate_and_gate_ai_response(raw_body, blinded, obs, require_role_aware=self.perception, delivered_knowledge=delivered)
        if self.ledger is not None and res_id is not None:
            self.ledger.settle_call(
                res_id,
                usage=report.usage,
                pricing=PROPOSED_INFERENCE_SPEC["pricing_usd_per_1m"],
                success=report.valid_schema,
            )

        audit_entry = (
            {
                "case_key": eff_case_key,
                "phase": eff_phase,
                "symbol": obs.symbol,
                "cutoff_ms": obs.cutoff_ms,
                "estimated_input_tokens": est_in_tokens,
                "usage": report.usage,
                "finish_reason": report.finish_reason,
                "raw_response_body": report.raw_response_body,
                "raw_ai_decision": report.raw_decision,
                "gated_decision": report.gated_decision,
                "deterministic_status": obs.status,
                "deterministic_eligible": obs.eligible,
                "entailment_overall": report.entailment_overall,
                "gate_overrode_ai": report.gate_overrode_ai,
                "override_reason": report.override_reason,
                "valid_schema": report.valid_schema,
                "errors": list(report.errors),
            }
        )
        if knowledge is not None:
            audit_entry["knowledge_unit_ids"] = [u["unit_id"] for u in knowledge["units"]]
            audit_entry["knowledge_omitted_unit_ids"] = list(knowledge["omitted_unit_ids"])
        if not self.perception:
            audit_entry["legacy_perception_ack"] = self.legacy_perception_ack      # the observation-free prompt was explicitly requested
        if self.perception and perception_skipped:
            audit_entry["perception_skipped_no_room"] = True      # never silent: the audit log says the block did not fit at all
        if packed is not None:
            audit_entry["perception_sections_delivered"] = list(packed["delivered"])
            audit_entry["perception_sections_omitted"] = list(packed["omitted"])
            audit_entry["perception_full_sha256"] = packed["full_sha256"]
            audit_entry["perception_tokens_delivered"] = packed["tokens"]
            audit_entry["perception_tokens_full"] = packed["full_tokens"]
            audit_entry["perception_manifest_reserve_tokens"] = manifest_reserve
            audit_entry["request_loop_overhead_tokens"] = loop_overhead
        self.audit_log.append(audit_entry)
        return decision

    def decide(self, obs: V1Observation) -> DecisionResult:
        if self.frame_lookup is None:
            raise RuntimeError("AIDecisionProvider.decide requires frame_lookup(obs) or calling decide_with_frames(obs, frames)")
        frames = self.frame_lookup(obs)
        return self.decide_with_frames(obs, frames)


def validate_preflight_contract(raw_response_body: str, expected_model_prefix: str = "deepseek") -> Dict[str, Any]:
    """Confirm the DeepSeek response contract & server usage fields on a preflight call."""
    parsed = parse_deepseek_response(raw_response_body)
    envelope: Dict[str, Any] = {}
    content = ""
    try:
        envelope = json.loads(raw_response_body, object_pairs_hook=unique_object, parse_constant=reject_constant)
        choice = (envelope.get("choices") or [{}])[0]
        content = (choice.get("message") or {}).get("content") or ""
        cleaned = content.strip()
        if cleaned.startswith("```"):
            lines = cleaned.splitlines()
            if len(lines) >= 2:
                cleaned = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:]).strip()
            else:
                cleaned = cleaned.strip("`").removeprefix("json").strip()
        obj = json.loads(cleaned, object_pairs_hook=unique_object, parse_constant=reject_constant)
    except Exception as exc:
        return {
            "ok": False,
            "reason": f"preflight_json_error:{exc}",
            "finish_reason": parsed.finish_reason,
            "usage": envelope.get("usage") if isinstance(envelope, dict) else None,
            "raw_content": content[:500],
            "raw_response_body": raw_response_body[:1000],
        }

    if choice.get("finish_reason") not in (None, "stop"):
        return {
            "ok": False,
            "reason": f"preflight_truncated:{choice.get('finish_reason')}",
            "usage": envelope.get("usage"),
            "raw_content": content[:500],
        }
    usage = envelope.get("usage")
    if not isinstance(usage, dict) or not isinstance(usage.get("prompt_tokens"), int) or not isinstance(usage.get("completion_tokens"), int):
        return {"ok": False, "reason": "preflight_missing_authoritative_usage", "raw_content": content[:500]}
    model_seen = str(envelope.get("model") or "")
    if model_seen and expected_model_prefix and expected_model_prefix not in model_seen.lower():
        return {"ok": False, "reason": f"preflight_unexpected_model:{model_seen}", "usage": usage}
    has_contract = (obj.get("ok") is True) or all(k in obj for k in AI_OUTPUT_SCHEMA["required_fields"])
    if not has_contract:
        return {"ok": False, "reason": "preflight_contract_keys_missing", "usage": usage, "raw_content": content[:500]}
    return {"ok": True, "model": model_seen, "usage": usage, "payload": obj, "raw_content": content[:500]}


def run_scored_examination(
    *,
    cases: Sequence[Dict[str, Any]],
    provider: AIDecisionProvider,
    preflight_case_prompt: str = 'Return a JSON object with ok true.',
    allow_retries: bool = True,
) -> Dict[str, Any]:
    """Execute preflight + primary scored examination + optional non-overwriting retries.

    Guarantees:
    - Enforces BudgetReservationLedger & operational ceiling <= $0.1596 (max owner cap $0.20).
    - Preflight contract must pass BEFORE any exam case runs.
    - Failed/malformed primary answers are preserved immutably in primary_results;
      retries execute in phase='retry' and are stored separately in retry_diagnostics.
    """
    from core.qualification_scorer import score_qualification_run

    if isinstance(provider.transport, DisabledNetworkTransport) and (not provider.allow_network or provider.max_budget_usd <= 0.0):
        raise InferenceAuthorizationError("Offline mode active (current authorization = $0.00). Exam refused.")
    if provider.max_budget_usd > float(PROPOSED_INFERENCE_SPEC["owner_proposed_max_authorization_usd"]) + 1e-12:
        raise InferenceAuthorizationError(
            f"Requested budget ${provider.max_budget_usd:.4f} exceeds $0.20 proposed ceiling."
        )

    pricing = PROPOSED_INFERENCE_SPEC["pricing_usd_per_1m"]
    # 1) Preflight contract confirmation (phase='preflight')
    pf_est = estimate_tokens(preflight_case_prompt)
    if pf_est > provider.max_input_tokens:
        raise InferenceAuthorizationError("Preflight prompt exceeds max_input_tokens")
    pf_res_id: Optional[str] = None
    if provider.ledger is not None:
        if not provider.authorization_id:
            raise InferenceAuthorizationError("authorization_id required")
        pf_res_id, _ = provider.ledger.reserve_call(
            authorization_id=provider.authorization_id,
            case_key="PREFLIGHT",
            phase="preflight",
            estimated_input_tokens=pf_est,
            max_output_tokens=256,
            pricing=pricing,
            max_budget_usd=provider.max_budget_usd,
            max_requests=provider.max_requests,
        )
    pf_req = {
        "case_key": "PREFLIGHT",
        "phase": "preflight",
        "model": provider.model_id,
        "thinking": {"type": "disabled"},
        "response_format": {"type": "json_object"},
        "max_tokens": 256,
        "messages": [{"role": "user", "content": preflight_case_prompt}],
    }
    try:
        pf_raw = provider.transport.complete(pf_req)
    except Exception:
        if provider.ledger is not None and pf_res_id is not None:
            provider.ledger.settle_call(pf_res_id, usage=None, pricing=pricing, success=False)
        raise
    pf_check = validate_preflight_contract(pf_raw)
    if provider.ledger is not None and pf_res_id is not None:
        provider.ledger.settle_call(pf_res_id, usage=pf_check.get("usage"), pricing=pricing, success=bool(pf_check.get("ok")))
    if not pf_check.get("ok"):
        raise RuntimeError(f"Preflight contract failed before scored exam: {pf_check}")

    # 2) Primary scored examination (phase='scored_exam', NEVER overwritten by retries)
    primary_results: List[Dict[str, Any]] = []
    failed_indices: List[int] = []
    token_totals = {"preflight": dict(pf_check.get("usage") or {}), "scored_exam": {"prompt_tokens": 0, "completion_tokens": 0}, "retry": {"prompt_tokens": 0, "completion_tokens": 0}}

    for idx, c in enumerate(cases):
        obs: V1Observation = c["obs"]
        frames = c["frames"]
        cid = c["case_id"]
        dec = provider.decide_with_frames(obs, frames, case_key=cid, phase="scored_exam")
        rep: AIValidationReport = dec.parsed_model_response
        u = rep.usage or {}
        token_totals["scored_exam"]["prompt_tokens"] += int(u.get("prompt_tokens") or 0)
        token_totals["scored_exam"]["completion_tokens"] += int(u.get("completion_tokens") or 0)
        row = {
            "case_id": cid,
            "label_provenance": c.get("label_provenance", "unresolved_development"),
            "teacher_verdict": c.get("teacher_verdict", ""),
            "deterministic_decision": c.get("deterministic_decision"),
            "raw_decision": rep.raw_decision,
            "gated_decision": rep.gated_decision,
            "valid_schema": rep.valid_schema,
            "citations_valid": not any("unknown_evidence_ids" in e or "unknown_rule_ids" in e for e in rep.errors),
            "entailment_overall": rep.entailment_overall,
            "entailment_gates": rep.entailment_gates,
            "arabic_valid": "arabic_explanation_invalid" not in rep.errors,
            "unsupported_enter_survived_gate": (rep.gated_decision == "ENTER" and (not rep.valid_schema or rep.entailment_overall != "pass")),
            "malformed": rep.raw_decision in ("PARSE_ERROR", "INVALID"),
            "errors": list(rep.errors),
            "usage": u,
        }
        primary_results.append(row)
        if row["malformed"] or not row["valid_schema"]:
            failed_indices.append(idx)

    # 3) Optional diagnostic retries in separate 'retry' phase (DOES NOT mutate primary_results)
    retry_diagnostics: List[Dict[str, Any]] = []
    if allow_retries and failed_indices:
        max_retries = int(PROPOSED_INFERENCE_SPEC["retry_allowance"])
        for idx in failed_indices[:max_retries]:
            c = cases[idx]
            try:
                dec_r = provider.decide_with_frames(c["obs"], c["frames"], case_key=c["case_id"], phase="retry")
                rep_r: AIValidationReport = dec_r.parsed_model_response
                ur = rep_r.usage or {}
                token_totals["retry"]["prompt_tokens"] += int(ur.get("prompt_tokens") or 0)
                token_totals["retry"]["completion_tokens"] += int(ur.get("completion_tokens") or 0)
                retry_diagnostics.append({
                    "case_id": c["case_id"],
                    "primary_raw_decision": primary_results[idx]["raw_decision"],
                    "retry_raw_decision": rep_r.raw_decision,
                    "retry_valid_schema": rep_r.valid_schema,
                    "retry_entailment_overall": rep_r.entailment_overall,
                    "errors": list(rep_r.errors),
                })
            except InferenceAuthorizationError:
                break

    # 4) Comprehensive Task 5 examination report (separating independent vs development labels)
    # Build two separate scorecard views if teacher_verdict is supplied vs deterministic_control comparison
    primary_for_ctrl = [{**r, "teacher_verdict": r.get("deterministic_decision") or ""} for r in primary_results]
    vs_control_summary = score_qualification_run(primary_for_ctrl)
    independently_labeled = [r for r in primary_results if str(r.get("teacher_verdict") or "").upper() in ("ENTER", "NO_TRADE", "ABSTAIN") and r.get("label_provenance") == "independent_teacher_verified"]
    vs_independent_summary = score_qualification_run(independently_labeled) if independently_labeled else {"status": "pending_independent_teacher_labels", "n_independent": 0}

    contradictions_count = sum(
        1 for r in primary_results
        if any("contradicts" in e or "enter_with_active_contradiction" in e for e in r["errors"])
    )
    unsupported_citations_count = sum(
        1 for r in primary_results
        if any("unknown_evidence_ids" in e or "unknown_rule_ids" in e or "overclaim" in e or "enter_missing_supporting_citations" in e for e in r["errors"])
    )
    numerical_errors_count = sum(
        1 for r in primary_results
        if (r["entailment_gates"].get("levels", {}).get("verdict") in ("overclaim", "contradicts"))
    )
    malformed_count = sum(1 for r in primary_results if r["malformed"])

    cm_raw = vs_control_summary.get("raw_confusion_matrix", {})
    raw_per_cls = cm_raw.get("per_class", {})
    ledger_state = provider.ledger.state if provider.ledger is not None else {}
    return {
        "certification_status": "INITIAL_DEVELOPMENT_EXAM_NOT_FINAL_CERTIFICATION",
        "preflight": pf_check,
        "primary_cases_count": len(primary_results),
        "primary_results": primary_results,
        "retry_diagnostics": retry_diagnostics,
        "vs_deterministic_control": vs_control_summary,
        "vs_independent_teacher_labels": vs_independent_summary,
        "error_telemetry": {
            "logical_contradictions_count": contradictions_count,
            "unsupported_evidence_claims_count": unsupported_citations_count,
            "numerical_errors_count": numerical_errors_count,
            "malformed_responses_count": malformed_count,
            "appropriate_abstentions_vs_control": (raw_per_cls.get("ABSTAIN") or {}).get("tp"),
            "positive_recognition_vs_control": (raw_per_cls.get("ENTER") or {}),
            "false_positives_vs_control": (cm_raw.get("matrix", {}).get("NO_TRADE", {}).get("ENTER", 0) + cm_raw.get("matrix", {}).get("ABSTAIN", {}).get("ENTER", 0)),
            "false_negatives_vs_control": (raw_per_cls.get("ENTER") or {}).get("fn"),
        },
        "token_consumption_by_phase": token_totals,
        "actual_api_expenditure_usd": ledger_state.get("committed_usd"),
        "ledger_phase_counts": ledger_state.get("phase_counts"),
    }


_MRE_STATUS_ALIASES: Dict[str, str] = {
    "MET": "MET",
    "PASS": "MET",
    "PASSED": "MET",
    "PASS_WITH_NOTE": "MET",
    "NOT_MET": "NOT_MET",
    "FAIL": "NOT_MET",
    "INSUFFICIENT": "INSUFFICIENT",
    "UNVERIFIABLE": "INSUFFICIENT",
    "TRIGGERED_ABSTAIN": "INSUFFICIENT",
    "NA": "NA",
    "NON_BLOCKING": "NA",
    "CONTEXT_ONLY": "NA",
    "NOT_PRESENT": "NA",
}


def normalize_a02_submission_lossless(raw_obj: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
    """Deterministically normalize structural/key aliases for offline diagnostic analysis only.

    Guarantees:
    - Adds zero new evidence, alters no prices, and never changes `decision`.
    - Retains failures when structured fields or rule evaluations are missing or unstructured.
    """
    if not isinstance(raw_obj, dict):
        raise ValueError("Submission root must be a JSON object")

    obj = copy.deepcopy(raw_obj)
    notes: List[str] = []

    vo = obj.get("verified_observations")
    if isinstance(vo, list):
        mapped: Dict[str, Any] = {}
        for item in vo:
            if not isinstance(item, dict):
                continue
            cat = str(item.get("category") or f"item_{len(mapped)}")
            mapped[cat] = item
            eids = item.get("evidence_ids") if isinstance(item.get("evidence_ids"), list) else []
            if cat == "buyer_zones" and "buyer_zone_id" not in mapped:
                bz = [str(e) for e in eids if str(e).startswith("BZ-")]
                if bz:
                    mapped["buyer_zone_id"] = bz[0]
            if "pattern" in cat and "pattern_id" not in mapped:
                pt = [str(e) for e in eids if str(e).startswith("PAT-")]
                if pt:
                    mapped["pattern_id"] = pt[0]
            if "seller" in cat and "seller_zone_id" not in mapped:
                sz = [str(e) for e in eids if str(e).startswith("SZ-")]
                if sz:
                    mapped["seller_zone_id"] = sz[0]
        obj["verified_observations"] = mapped
        notes.append("verified_observations:list_to_dict_alias")
    elif isinstance(vo, dict):
        if "buyer_zone_id" not in vo:
            abz = vo.get("active_buyer_zone")
            if isinstance(abz, dict) and abz.get("evidence_id"):
                vo["buyer_zone_id"] = abz["evidence_id"]
                notes.append("verified_observations:aliased_active_buyer_zone_id")
        if "pattern_id" not in vo:
            cp = vo.get("completed_pattern") or vo.get("ltf_pattern")
            if isinstance(cp, dict) and cp.get("evidence_id"):
                vo["pattern_id"] = cp["evidence_id"]
                notes.append("verified_observations:aliased_pattern_id")
        if "seller_zone_id" not in vo:
            osz = vo.get("overhead_seller_zones") or vo.get("seller_zones_and_rr")
            if isinstance(osz, dict) and isinstance(osz.get("nearest_seller_above"), dict):
                if osz["nearest_seller_above"].get("evidence_id"):
                    vo["seller_zone_id"] = osz["nearest_seller_above"]["evidence_id"]
                    notes.append("verified_observations:aliased_seller_zone_id")

    if isinstance(obj.get("methodological_interpretation"), str):
        obj["methodological_interpretation"] = {"summary": obj["methodological_interpretation"]}
        notes.append("methodological_interpretation:str_to_dict_wrap")

    dc = obj.get("disqualifying_conditions")
    if isinstance(dc, dict):
        dc_list: List[Dict[str, str]] = []
        for k, v in dc.items():
            if not isinstance(v, list):
                continue
            sev = "BLOCKING" if ("hard" in k.lower() and "abstain" not in k.lower()) else "WARNING"
            for txt in v:
                dc_list.append({"code": k.upper(), "severity": sev, "detail": str(txt)})
        obj["disqualifying_conditions"] = dc_list
        notes.append("disqualifying_conditions:dict_to_list_alias")

    cc = obj.get("contradiction_check")
    if isinstance(cc, str):
        obj["contradiction_check"] = {"notes": cc}
        notes.append("contradiction_check:str_to_dict_without_fabricated_bool")
    elif isinstance(cc, dict) and "has_contradiction" not in cc:
        st = str(cc.get("status", "")).upper()
        if st == "NO_CONTRADICTION" or st.startswith("NO_DATA_CONTRADICTION") or cc.get("payload_vs_charts_consistent") is True:
            cc["has_contradiction"] = False
            notes.append("contradiction_check:explicit_status_to_bool")

    pl = obj.get("proposed_levels")
    if isinstance(pl, dict):
        if pl.get("entry") is None and isinstance(pl.get("entry_immediate"), (int, float)) and not isinstance(pl.get("entry_immediate"), bool):
            pl["entry"] = pl["entry_immediate"]
            notes.append("proposed_levels:entry_immediate_alias")
        if pl.get("stop") is None and isinstance(pl.get("stop_loss"), (int, float)) and not isinstance(pl.get("stop_loss"), bool):
            pl["stop"] = pl["stop_loss"]
            notes.append("proposed_levels:stop_loss_alias")
        if pl.get("target") is None and isinstance(pl.get("target_1"), (int, float)) and not isinstance(pl.get("target_1"), bool):
            pl["target"] = pl["target_1"]
            notes.append("proposed_levels:target_1_alias")

    mre = obj.get("mandatory_rule_evaluation")
    raw_items: List[Any] = []
    if isinstance(mre, dict):
        for gk, gv in mre.items():
            if isinstance(gv, dict):
                it = dict(gv)
                it.setdefault("_gate", gk)
                raw_items.append(it)
            else:
                raw_items.append({"_gate": gk, "_unstructured": gv})
        notes.append("mandatory_rule_evaluation:dict_to_list_alias")
    elif isinstance(mre, list):
        raw_items = list(mre)

    if isinstance(mre, (dict, list)):
        norm_mre: List[Dict[str, Any]] = []
        op_checks: List[Dict[str, Any]] = []
        for it in raw_items:
            if not isinstance(it, dict) or "_unstructured" in it:
                # Retain failure on unstructured prose entries rather than guessing rule_ids.
                norm_mre.append({"gate": it.get("_gate") if isinstance(it, dict) else None, "raw_unstructured": str(it)})
                notes.append("mandatory_rule_evaluation:retained_unstructured_entry")
                continue
            rids: List[str] = []
            if it.get("rule_id"):
                rids = [str(it["rule_id"])]
            elif isinstance(it.get("rule_ids"), list) and it["rule_ids"]:
                rids = [str(x) for x in it["rule_ids"]]
            st_raw = str(it.get("status", "")).upper().strip()
            st_norm = _MRE_STATUS_ALIASES.get(st_raw, st_raw)
            if isinstance(it.get("evidence_ids"), list):
                eids = list(it["evidence_ids"])
            elif it.get("evidence_id"):
                eids = [str(it["evidence_id"])]
            else:
                eids = []
            basis = str(it.get("basis") or it.get("detail") or "")
            if not rids:
                # Operational/history completeness gates have no COURSE_RULE_REGISTRY rule_id; relocate verbatim.
                op_checks.append(
                    {"gate": it.get("gate") or it.get("_gate"), "status": st_norm, "evidence_ids": eids, "detail": basis}
                )
                notes.append("mandatory_rule_evaluation:moved_non_registry_operational_check")
                continue
            for rid in rids:
                norm_mre.append({"rule_id": rid, "status": st_norm, "evidence_ids": eids, "basis": basis})
        if op_checks and isinstance(obj.get("verified_observations"), dict):
            obj["verified_observations"]["operational_checks"] = op_checks
        obj["mandatory_rule_evaluation"] = norm_mre

    return obj, notes

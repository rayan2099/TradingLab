"""Single-turn raw model output capture and strict JSON schema parser prior to PTDP gating."""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Dict, Optional


@dataclass(frozen=True)
class ParsedModelResponse:
    raw_text: str
    parsed_json: Optional[Dict[str, Any]]
    decision: str
    parse_error: Optional[str]


def parse_model_response(raw_response_body: str) -> ParsedModelResponse:
    """
    Captures raw HTTP response text verbatim before any deterministic safety gate
    and parses the assistant's structured JSON payload.
    """
    try:
        envelope = json.loads(raw_response_body)
        content = envelope["choices"][0]["message"]["content"]
    except Exception as exc:
        return ParsedModelResponse(
            raw_text=raw_response_body,
            parsed_json=None,
            decision="PARSE_ERROR",
            parse_error=f"envelope_error: {exc}",
        )

    cleaned = content.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        cleaned = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:]).strip()

    try:
        obj = json.loads(cleaned)
        if not isinstance(obj, dict):
            raise ValueError("top-level JSON must be an object")
    except Exception as exc:
        return ParsedModelResponse(
            raw_text=content,
            parsed_json=None,
            decision="PARSE_ERROR",
            parse_error=f"json_error: {exc}",
        )

    raw_dec = str(obj.get("decision", "")).upper()
    decision = raw_dec if raw_dec in {"POSITIVE", "NEGATIVE", "ABSTAIN"} else "INVALID_DECISION"
    return ParsedModelResponse(
        raw_text=content,
        parsed_json=obj,
        decision=decision,
        parse_error=None if decision in {"POSITIVE", "NEGATIVE", "ABSTAIN"} else f"invalid_decision:{raw_dec}",
    )

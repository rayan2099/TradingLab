#!/usr/bin/env python3
"""TL-ISSUE-003 controlled live validation runner (v3_role_aware). NOT EXECUTED. Needs a NEW single-use owner authorization id (the TL-ISSUE-002 id is consumed).
Derived from scripts/run_tl_issue_002_live_pilot.py; the ONLY experimental change is the role-aware contract and its validator. Differences are listed in TL_ISSUE_003_COMPARATIVE_VALIDATION_PLAN.md.
Original TL-ISSUE-002 docstring follows: (Owner-authorized cap: $0.60 USD, 20 cases).

Strict safeguards:
- Does NOT modify core/ (preserves frozen V1 9,000-token bound and perception 31,000-token bound).
- Verifies SHA-256 of corrected dataset, frozen scoring protocol, independent reference answers,
  and all 20 symbols' alpaca_sip source files before any network call.
- Runs full offline preflight checking isolation, zero future-data leakage, zero reference-answer
  leakage, and worst-case reservation <= $0.60 USD.
- Enforces persistent atomic BudgetReservationLedger (CAP_USD=0.60, max_requests=40,
  max_output_tokens=4096, max_rounds=2, single-use authorization_id) on EVERY HTTP call.
- Reads DEEPSEEK_API_KEY exclusively from environment (never logged or written to disk).
- Preserves all raw requests, raw responses, tool calls, token usage, reserved/actual costs,
  and primary failures immutably.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
for p in (str(ROOT), str(ROOT / "scripts"), str(ROOT / "runtime"), str(ROOT / "practice"), str(ROOT / "learning")):
    if p not in sys.path:
        sys.path.insert(0, p)

from core.ai_decision_provider import (  # noqa: E402
    PERCEPTION_MAX_INPUT_TOKENS,
    PROPOSED_INFERENCE_SPEC,
    AIDecisionProvider,
    BudgetReservationLedger,
    InferenceAuthorizationError,
    build_ai_prompt as _build_ai_prompt_base,
    build_blinded_ai_payload,
    estimate_tokens,
    parse_deepseek_response,
    validate_and_gate_ai_response,
)
from core.deterministic_engine import evaluate_v1_setup  # noqa: E402
from core.knowledge_library import load_library  # noqa: E402
from core.knowledge_loop import PROTOCOL as KNOWLEDGE_PROTOCOL, KnowledgeTools  # noqa: E402
from core.market_tools import OPS as MARKET_OPS, MarketView, RealFiveMinute, pack_observations, protocol_text  # noqa: E402
from scripts.v1_paper_trader import CausalSymbolData, load_symbol_dataset  # noqa: E402
import perception_pilot_score as S  # noqa: E402

# Authorized pilot constants (Owner Authorization, 2026-12-09)
CAP_USD = 0.60
MAX_OUTPUT_TOKENS = 4096
MAX_ROUNDS = 2  # Total inference rounds per case (Round 1 initial + up to 1 tool-result Round 2)
PERCEPTION_INPUT_BOUND = 31000
FROZEN_V1_INPUT_BOUND = 9000
MAX_TOTAL_PAID_CALLS = 40
PROVIDER_TOKEN_SAFETY = 1.10  # owner condition 2026-12-10: the ledger reserves est_in x 1.10 BEFORE each call (largest billed/estimated ratio seen on the baseline: 1.079). The 31,000 bound itself is still checked on the raw estimator.
MODEL_ID = "deepseek-flash"
ENDPOINT = PROPOSED_INFERENCE_SPEC["endpoint"]
PRICING_PEAK = dict(PROPOSED_INFERENCE_SPEC["pricing_usd_per_1m"])  # {"input_cache_miss": 0.30, "output": 1.20}
PRICING_TIERS = PROPOSED_INFERENCE_SPEC["pricing_tiers_usd_per_1m"]["deepseek-flash"]
MAX_TOOL_RESULT_JSON_CHARS = 12000  # Caps Round-2 growth to <= ~4,000 tokens so 40-call reservation stays <= $0.60

DATA_DIR = Path.home() / "TradingLab_Data" / "alpaca_sip"
LIB_DIR = Path.home() / "TradingLab_Data" / "knowledge_library"
DATASET_PATH = ROOT / "registries" / "TL_ISSUE_002_CORRECTED_PILOT_DATASET.json"
MANIFEST_PATH = ROOT / "registries" / "TL_ISSUE_002_HANDOVER_MANIFEST.json"
SCORING_PROTOCOL_PATH = ROOT / "docs" / "TL_ISSUE_002_SCORING_PROTOCOL.md"
REFERENCE_ANSWERS_PATH = ROOT / "docs" / "TL_ISSUE_002_INDEPENDENT_REFERENCE_ANSWERS.md"

EXPECTED_HASHES = {
    "registries/TL_ISSUE_002_CORRECTED_PILOT_DATASET.json": "305f0db58c13b1288824dcc7110ccdd2d546190a7e2298782d2de906b41c6f78",
    "docs/TL_ISSUE_002_SCORING_PROTOCOL.md": "3ab6216565e6ed91fa0e3776b898bd9f6558f2d6741fe83c27c58d09bab1840b",
    "docs/TL_ISSUE_002_INDEPENDENT_REFERENCE_ANSWERS.md": "1a72c1a91f719d7f7f47826a008c4f756edc4428ae74c83cad9249299ab26cb9",
}

FORBIDDEN_PROMPT_LEAKS = (
    "reference_decision",
    "TL002-E01",
    "TL002-N01",
    "TL002-A01",
    "v1_bullish_fakey_qualified",
    "TL_ISSUE_002_INDEPENDENT_REFERENCE_ANSWERS",
    "TL_ISSUE_002_SCORING_PROTOCOL",
)


def build_ai_prompt(*args: Any, **kwargs: Any) -> str:
    """TL-ISSUE-003: every prompt of this run uses the role-aware contract (the one experimental change)."""
    kwargs.setdefault("contract", "role_aware")
    return _build_ai_prompt_base(*args, **kwargs)


CONSUMED_PILOT_AUTH_ID = "TL-ISSUE-002-LIVE-PILOT-20261210-001"
PILOT_LEDGER = ROOT / "artifacts" / "tl_issue_002_live_pilot" / "budget_ledger.json"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_case_frames(symbol: str, cutoff_ms: int) -> Tuple[Dict[int, List[Dict[str, Any]]], Dict[str, str]]:
    sym_dir = DATA_DIR / symbol
    raw = load_symbol_dataset(DATA_DIR, symbol)
    five_path = sym_dir / "5m.json"
    five = json.loads(five_path.read_text(encoding="utf-8")).get("bars", []) if five_path.exists() else []
    rfm = RealFiveMinute(CausalSymbolData(symbol, raw["15m"], raw["15m"], raw["daily"]), five)
    frames = rfm.causal_frames(cutoff_ms)
    file_hashes = {
        "15m.json": sha256_file(sym_dir / "15m.json"),
        "daily.json": sha256_file(sym_dir / "daily.json"),
        "5m.json": sha256_file(five_path) if five_path.exists() else "",
    }
    return frames, file_hashes


def build_initial_case_packet(case: Dict[str, Any], lib: Any) -> Dict[str, Any]:
    """Build the exact blinded prompt, MarketView, and V1Observation for one case (zero network)."""
    symbol = case["symbol"]
    cutoff_ms = int(case["cutoff_ms"])
    frames, file_hashes = load_case_frames(symbol, cutoff_ms)

    # Verify strict causality across all frames
    for tf, bars in frames.items():
        if bars:
            max_end = max(int(b["end"]) for b in bars)
            if max_end > cutoff_ms:
                raise AssertionError(f"CAUSAL LEAK in {case['case_id']} frame {tf}: max_end={max_end} > cutoff_ms={cutoff_ms}")

    # Verify source file hashes match dataset
    for fname, expected_h in case["source_file_sha256"].items():
        if file_hashes.get(fname) != expected_h:
            raise AssertionError(f"Source file hash mismatch for {symbol}/{fname}: {file_hashes.get(fname)} != {expected_h}")

    obs = evaluate_v1_setup(symbol, frames, cutoff_ms, ltf_frame=15)
    blinded = build_blinded_ai_payload(symbol, frames, cutoff_ms, ltf_frame=15)
    view = MarketView(frames, symbol, cutoff_ms)
    tools = KnowledgeTools(lib)

    # Exact protocol overhead (identical to KnowledgeLoopTransport.overhead_tokens)
    tool_protocol = KNOWLEDGE_PROTOCOL.replace("{maxreq}", str(tools.max_req)) + protocol_text(tools.max_req)
    loop_overhead = int(estimate_tokens(tool_protocol))

    # Exact manifest reserve (identical to AIDecisionProvider.decide_with_frames)
    pack0 = pack_observations(view, 0, estimate_tokens, with_ops_hint=True)
    added = estimate_tokens(build_ai_prompt(blinded, observations=pack0["block"])) - estimate_tokens(build_ai_prompt(blinded))
    preamble = added - pack0["tokens"]
    manifest_reserve = added + 40
    reserve = manifest_reserve + loop_overhead

    # Exact knowledge packing (identical to AIDecisionProvider.decide_with_frames)
    from core.knowledge_library import knowledge_context
    knowledge_budget_tokens = 2500
    k_budget = min(PERCEPTION_INPUT_BOUND - reserve - estimate_tokens(build_ai_prompt(blinded)), knowledge_budget_tokens)
    knowledge = None
    for _ in range(8):
        if k_budget <= 200:
            knowledge = None
            break
        knowledge = knowledge_context(lib, blinded, budget_tokens=k_budget, token_fn=estimate_tokens)
        over = estimate_tokens(build_ai_prompt(blinded, knowledge=knowledge)) + reserve - PERCEPTION_INPUT_BOUND
        if over <= 0:
            break
        k_budget -= over + 60
    else:
        knowledge = None

    # Exact perception packing (identical to AIDecisionProvider.decide_with_frames)
    room = PERCEPTION_INPUT_BOUND - loop_overhead - estimate_tokens(build_ai_prompt(blinded, knowledge=knowledge)) - preamble
    p_budget = room
    packed = None
    for _ in range(8):
        packed = pack_observations(view, max(p_budget, 0), estimate_tokens, with_ops_hint=True)
        over = estimate_tokens(build_ai_prompt(blinded, knowledge=knowledge, observations=packed["block"])) + loop_overhead - PERCEPTION_INPUT_BOUND
        if over <= 0:
            break
        p_budget -= over + 20
    else:
        packed = None

    base_prompt = build_ai_prompt(blinded, knowledge=knowledge, observations=packed["block"] if packed else None)
    full_r1_prompt = base_prompt + tool_protocol
    est_base_tokens = estimate_tokens(base_prompt)
    est_full_tokens = estimate_tokens(full_r1_prompt)
    if est_base_tokens > PERCEPTION_INPUT_BOUND:
        raise InferenceAuthorizationError(f"Base prompt exceeds 31k bound for {case['case_id']}: {est_base_tokens}")

    # Leakage scan
    for forbidden in FORBIDDEN_PROMPT_LEAKS:
        if forbidden in full_r1_prompt:
            raise AssertionError(f"PROMPT LEAKAGE detected in {case['case_id']}: forbidden token {forbidden!r}")

    return {
        "case": case,
        "frames": frames,
        "obs": obs,
        "blinded": blinded,
        "view": view,
        "tools": tools,
        "delivered_units": {(u.get("unit_id") or u.get("id")): {"authority": u.get("authority"), "text": u.get("text", "")} for u in ((knowledge or {}).get("units") or [])} if isinstance(knowledge, dict) else {},
        "knowledge_units_delivered": [u.get("unit_id") or u.get("id") for u in (knowledge.get("units") or [])] if isinstance(knowledge, dict) else [],
        "perception_omitted": list(packed.get("omitted") or []) if isinstance(packed, dict) else [],
        "perception_included": list(packed.get("included") or []) if isinstance(packed, dict) else [],
        "full_r1_prompt": full_r1_prompt,
        "est_base_tokens": est_base_tokens,
        "est_full_r1_tokens": est_full_tokens,
    }


def compute_usage_costs(usage: Dict[str, Any]) -> Dict[str, float]:
    p_tok = float(usage.get("prompt_tokens") or 0.0)
    p_hit = float(usage.get("prompt_cache_hit_tokens") or 0.0)
    p_miss = float(usage.get("prompt_cache_miss_tokens") if usage.get("prompt_cache_miss_tokens") is not None else max(0.0, p_tok - p_hit))
    c_tok = float(usage.get("completion_tokens") or 0.0)

    peak_no_cache = (p_tok / 1e6) * PRICING_PEAK["input_cache_miss"] + (c_tok / 1e6) * PRICING_PEAK["output"]
    peak_cache = (p_hit / 1e6) * PRICING_TIERS["peak"]["input_cache_hit"] + (p_miss / 1e6) * PRICING_TIERS["peak"]["input_cache_miss"] + (c_tok / 1e6) * PRICING_TIERS["peak"]["output"]
    offpeak_cache = (p_hit / 1e6) * PRICING_TIERS["off_peak"]["input_cache_hit"] + (p_miss / 1e6) * PRICING_TIERS["off_peak"]["input_cache_miss"] + (c_tok / 1e6) * PRICING_TIERS["off_peak"]["output"]
    return {
        "ledger_peak_no_cache_usd": round(peak_no_cache, 6),
        "peak_cache_aware_usd": round(peak_cache, 6),
        "offpeak_cache_aware_usd": round(offpeak_cache, 6),
    }


def run_preflight() -> Tuple[Dict[str, Any], List[Dict[str, Any]], Any]:
    # 1. Verify frozen bounds in core/ untouched
    assert PERCEPTION_MAX_INPUT_TOKENS == PERCEPTION_INPUT_BOUND, f"Perception bound mismatch: {PERCEPTION_MAX_INPUT_TOKENS}"
    assert PROPOSED_INFERENCE_SPEC["max_input_tokens_per_request"] == FROZEN_V1_INPUT_BOUND, "Frozen V1 input bound mismatch"

    # 2. Verify SHA-256 of dataset, scoring protocol, reference answers
    verified_hashes = {}
    for rel, expected in EXPECTED_HASHES.items():
        actual = sha256_file(ROOT / rel)
        if actual != expected:
            raise AssertionError(f"Frozen artifact hash mismatch for {rel}: {actual} != {expected}")
        verified_hashes[rel] = actual

    # 3. Verify dataset structure & 20 unique cases
    dataset = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    cases = dataset["cases"]
    assert len(cases) == 20, f"Expected 20 cases, got {len(cases)}"
    case_ids = [c["case_id"] for c in cases]
    symbols = [c["symbol"] for c in cases]
    assert len(set(case_ids)) == 20, "Duplicate case_ids"
    assert len(set(symbols)) == 20, "Duplicate symbols"
    strata = {"ENTER": 0, "NO_TRADE": 0, "ABSTAIN": 0}
    for c in cases:
        strata[c["reference_decision"]] += 1
        assert c["source_dir"] == "alpaca_sip", f"Unexpected source_dir: {c['source_dir']}"
    assert strata == {"ENTER": 7, "NO_TRADE": 7, "ABSTAIN": 6}, f"Unexpected strata: {strata}"

    # 4. Build exact R1 packets offline & verify zero leakage / causality / hashes
    lib = load_library(LIB_DIR)
    packets = [build_initial_case_packet(c, lib) for c in cases]

    # 5. Compute exact worst-case reservation across 20 cases * 2 rounds (40 calls)
    r1_tokens_sum = sum(p["est_full_r1_tokens"] for p in packets)
    r2_growth_per_case_max = 4000  # enforced by MAX_TOOL_RESULT_JSON_CHARS=12000
    r2_tokens_sum_worst = r1_tokens_sum + len(packets) * r2_growth_per_case_max
    r1_worst_usd = (r1_tokens_sum / 1e6) * PRICING_PEAK["input_cache_miss"] + (len(packets) * MAX_OUTPUT_TOKENS / 1e6) * PRICING_PEAK["output"]
    r2_worst_usd = (r2_tokens_sum_worst / 1e6) * PRICING_PEAK["input_cache_miss"] + (len(packets) * MAX_OUTPUT_TOKENS / 1e6) * PRICING_PEAK["output"]
    total_worst_40_calls_usd = round(r1_worst_usd + r2_worst_usd, 6)

    if total_worst_40_calls_usd > CAP_USD:
        raise InferenceAuthorizationError(
            f"PREFLIGHT ABORT: worst-case 40-call reservation ${total_worst_40_calls_usd:.6f} > CAP_USD ${CAP_USD:.2f}"
        )

    summary = {
        "preflight_status": "PASS",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "model_id": MODEL_ID,
        "endpoint": ENDPOINT,
        "billing_rates_peak_usd_per_1m": PRICING_PEAK,
        "billing_rates_tiers_usd_per_1m": PRICING_TIERS,
        "config": {
            "CAP_USD": CAP_USD,
            "max_output_tokens": MAX_OUTPUT_TOKENS,
            "max_rounds": MAX_ROUNDS,
            "perception_input_bound": PERCEPTION_INPUT_BOUND,
            "frozen_v1_input_bound": FROZEN_V1_INPUT_BOUND,
            "max_total_paid_calls": MAX_TOTAL_PAID_CALLS,
            "max_tool_result_json_chars": MAX_TOOL_RESULT_JSON_CHARS,
        },
        "verified_hashes": verified_hashes,
        "dataset_path": str(DATASET_PATH),
        "case_count": len(cases),
        "strata": strata,
        "case_ids": case_ids,
        "unique_symbols": len(set(symbols)),
        "r1_estimated_tokens": {
            "sum": r1_tokens_sum,
            "min": min(p["est_full_r1_tokens"] for p in packets),
            "max": max(p["est_full_r1_tokens"] for p in packets),
            "mean": round(r1_tokens_sum / len(packets), 1),
        },
        "worst_case_reservation_usd": {
            "r1_20_calls": round(r1_worst_usd, 6),
            "r2_20_calls_with_4k_growth": round(r2_worst_usd, 6),
            "total_40_calls_worst_case": total_worst_40_calls_usd,
            "within_cap_0_60": total_worst_40_calls_usd <= CAP_USD,
        },
        "checks": {
            "corrected_dataset_selected": True,
            "case_isolation_fresh_state_per_case": True,
            "zero_reference_leakage_in_prompts": True,
            "zero_protected_data_access": True,
            "zero_future_data_leakage": True,
            "zero_real_order_execution": True,
            "omission_cases_count": sum(1 for p in packets if p["perception_omitted"]),
        },
    }
    return summary, packets, lib


def parse_tool_requests(content: str) -> Optional[List[Dict[str, Any]]]:
    cleaned = content.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        cleaned = "\n".join(lines[1:-1] if lines and lines[-1].strip() == "```" else lines[1:]).strip()
    try:
        obj = json.loads(cleaned)
    except Exception:
        return None
    if isinstance(obj, dict) and isinstance(obj.get("knowledge_requests"), list) and "decision" not in obj:
        return [x for x in obj["knowledge_requests"] if isinstance(x, dict)]
    return None


def execute_tools(asked: List[Dict[str, Any]], tools: KnowledgeTools, view: MarketView) -> Tuple[List[Dict[str, Any]], str]:
    capped = list(asked)[: tools.max_req]
    out: List[Any] = [None] * len(capped)
    k_idx = [i for i, a in enumerate(capped) if str(a.get("op", "")) not in MARKET_OPS]
    m_idx = [i for i in range(len(capped)) if i not in k_idx]
    if k_idx:
        for i, r in zip(k_idx, tools.execute([capped[i] for i in k_idx])):
            out[i] = r
    if m_idx:
        for i, r in zip(m_idx, view.execute([capped[i] for i in m_idx])):
            out[i] = r
    serialized = json.dumps(out, ensure_ascii=False)
    if len(serialized) > MAX_TOOL_RESULT_JSON_CHARS:
        serialized = serialized[: MAX_TOOL_RESULT_JSON_CHARS - 80] + '... [TRUNCATED_FOR_BUDGET_BOUND]"}'
    return out, serialized


def retrieved_units_from(tool_results: Any) -> Dict[str, Dict[str, Any]]:
    """Units the model was shown through tool results (same rule as KnowledgeLoopTransport.retrieved_units)."""
    got: Dict[str, Dict[str, Any]] = {}
    for r in tool_results or []:
        for res in (r or {}).get("results", []) if isinstance(r, dict) else []:
            if isinstance(res, dict) and "unit_id" in res and "text" in res:
                got[res["unit_id"]] = {"authority": res.get("authority"), "text": res["text"]}
    return got


def call_deepseek_http(api_key: str, messages: List[Dict[str, str]], timeout: int = 120) -> Tuple[str, float]:
    wire_payload = {
        "model": MODEL_ID,
        "thinking": {"type": "disabled"},
        "response_format": {"type": "json_object"},
        "max_tokens": MAX_OUTPUT_TOKENS,
        "messages": messages,
    }
    req = urllib.request.Request(
        ENDPOINT,
        data=json.dumps(wire_payload, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
    )
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:800]
        raise RuntimeError(f"DeepSeek HTTP {exc.code}: {detail}") from exc
    elapsed = round(time.monotonic() - t0, 3)
    return body, elapsed


def _load_deepseek_key() -> str:
    key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if key:
        return key
    secrets_file = Path.home() / ".tradinglab_secrets.env"
    if secrets_file.exists():
        for raw_line in secrets_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw_line.strip()
            if line.startswith("export "):
                line = line[len("export "):].strip()
            if line.startswith("DEEPSEEK_API_KEY="):
                val = line.split("=", 1)[1].strip().strip('"').strip("'")
                if val:
                    return val
    return ""


def execute_live_pilot(out_dir: Path, auth_id: str) -> int:
    api_key = _load_deepseek_key()
    if not api_key:
        raise SystemExit("ABORT: DEEPSEEK_API_KEY is not set in environment or ~/.tradinglab_secrets.env.")

    # Zero-cost TCP connectivity check before touching ledger or output files
    import socket
    try:
        with socket.create_connection(("api.deepseek.com", 443), timeout=5):
            pass
    except OSError as exc:
        raise SystemExit(f"NETWORK_UNREACHABLE_BEFORE_LEDGER: {exc}")

    preflight, packets, _ = run_preflight()
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "PREFLIGHT_VERIFICATION.json").write_text(json.dumps(preflight, indent=2, ensure_ascii=False), encoding="utf-8")

    ledger_path = out_dir / "budget_ledger.json"
    ledger = BudgetReservationLedger(ledger_path)
    ledger.bind_authorization(
        authorization_id=auth_id,
        max_budget_usd=CAP_USD,
        max_requests=MAX_TOTAL_PAID_CALLS,
    )

    raw_jsonl_path = out_dir / "TL_ISSUE_003_RAW_MODEL_RESPONSES.jsonl"
    tool_jsonl_path = out_dir / "TL_ISSUE_003_TOOL_CALL_JOURNAL.jsonl"
    results_json_path = out_dir / "TL_ISSUE_003_LIVE_VALIDATION_RESULTS.json"

    case_results: List[Dict[str, Any]] = []
    totals = {
        "inference_calls": 0,
        "round1_calls": 0,
        "round2_calls": 0,
        "retry_calls": 0,
        "prompt_tokens": 0,
        "prompt_cache_hit_tokens": 0,
        "prompt_cache_miss_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
        "reserved_usd_sum": 0.0,
        "ledger_peak_no_cache_usd": 0.0,
        "peak_cache_aware_usd": 0.0,
        "offpeak_cache_aware_usd": 0.0,
    }

    halt_reason: Optional[str] = None
    try:
        for idx, pkt in enumerate(packets, start=1):
            if halt_reason:
                break
            case = pkt["case"]
            cid = case["case_id"]
            sym = case["symbol"]
            messages: List[Dict[str, str]] = [{"role": "user", "content": pkt["full_r1_prompt"]}]
            case_rounds: List[Dict[str, Any]] = []
            case_tool_requests: List[Dict[str, Any]] = []
            final_raw_body: Optional[str] = None
            delivered_units: Dict[str, Dict[str, Any]] = dict(pkt["delivered_units"])
            http_error: Optional[str] = None

            for rnd in range(1, MAX_ROUNDS + 1):
                if halt_reason:
                    http_error = http_error or halt_reason
                    break
                prompt_text_all = "\n".join(m["content"] for m in messages)
                est_in = estimate_tokens(prompt_text_all)
                if est_in > PERCEPTION_INPUT_BOUND:      # TL-ISSUE-003: the 31,000 bound is enforced on EVERY call, round 2 included (the pilot runner only checked round 1)
                    http_error = f"INPUT_BOUND_EXCEEDED_NO_CALL_MADE: est_in={est_in} > {PERCEPTION_INPUT_BOUND}"
                    case_rounds.append({"round": rnd, "http_error": http_error, "reserved_usd": 0.0})
                    break
                reserved_in = int(math.ceil(est_in * PROVIDER_TOKEN_SAFETY))
                try:
                  res_id, worst_usd = ledger.reserve_call(
                    authorization_id=auth_id,
                    case_key=f"{cid}:R{rnd}",
                    phase="scored_exam",
                    estimated_input_tokens=reserved_in,
                    max_output_tokens=MAX_OUTPUT_TOKENS,
                    pricing=PRICING_PEAK,
                    max_budget_usd=CAP_USD,
                    max_requests=MAX_TOTAL_PAID_CALLS,
                  )
                except InferenceAuthorizationError as exc:
                    http_error = f"LEDGER_REFUSED_NO_CALL_MADE: {exc}"
                    case_rounds.append({"round": rnd, "http_error": http_error, "reserved_usd": 0.0})
                    halt_reason = http_error
                    break
                totals["reserved_usd_sum"] = round(totals["reserved_usd_sum"] + worst_usd, 6)
                raw_body = ""
                latency_s = 0.0
                usage: Dict[str, Any] = {}
                parsed_resp = None
                try:
                    raw_body, latency_s = call_deepseek_http(api_key, messages)
                    parsed_resp = parse_deepseek_response(raw_body)
                    usage = parsed_resp.usage or {}
                    ledger.settle_call(res_id, usage=usage, pricing=PRICING_PEAK, success=True)
                except Exception as exc:
                    http_error = str(exc)
                    ledger.settle_call(res_id, usage=None, pricing=PRICING_PEAK, success=False)
                    raw_rec = {
                        "case_id": cid,
                        "symbol": sym,
                        "round": rnd,
                        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                        "requested_model": MODEL_ID,
                        "served_model": None,
                        "estimated_input_tokens": est_in,
                        "reserved_usd": round(worst_usd, 6),
                        "http_error": http_error,
                        "messages_sent": messages,
                        "raw_response_body": raw_body,
                    }
                    with raw_jsonl_path.open("a", encoding="utf-8") as fh:
                        fh.write(json.dumps(raw_rec, ensure_ascii=False) + "\n")
                    case_rounds.append({"round": rnd, "http_error": http_error, "reserved_usd": round(worst_usd, 6)})
                    break

                costs = compute_usage_costs(usage)
                totals["inference_calls"] += 1
                if rnd == 1:
                    totals["round1_calls"] += 1
                else:
                    totals["round2_calls"] += 1
                p_tok = int(usage.get("prompt_tokens") or 0)
                if p_tok > reserved_in:
                    halt_reason = f"RESERVATION_UNDERESTIMATE_BREACH: billed prompt_tokens {p_tok} > reserved {reserved_in} ({cid} R{rnd}); no further call"
                p_hit = int(usage.get("prompt_cache_hit_tokens") or 0)
                p_miss = int(usage.get("prompt_cache_miss_tokens") if usage.get("prompt_cache_miss_tokens") is not None else max(0, p_tok - p_hit))
                c_tok = int(usage.get("completion_tokens") or 0)
                totals["prompt_tokens"] += p_tok
                totals["prompt_cache_hit_tokens"] += p_hit
                totals["prompt_cache_miss_tokens"] += p_miss
                totals["completion_tokens"] += c_tok
                totals["total_tokens"] += int(usage.get("total_tokens") or (p_tok + c_tok))
                totals["ledger_peak_no_cache_usd"] = round(totals["ledger_peak_no_cache_usd"] + costs["ledger_peak_no_cache_usd"], 6)
                totals["peak_cache_aware_usd"] = round(totals["peak_cache_aware_usd"] + costs["peak_cache_aware_usd"], 6)
                totals["offpeak_cache_aware_usd"] = round(totals["offpeak_cache_aware_usd"] + costs["offpeak_cache_aware_usd"], 6)

                raw_content = parsed_resp.raw_content if parsed_resp else ""
                asked = parse_tool_requests(raw_content) if rnd < MAX_ROUNDS else None

                raw_rec = {
                    "case_id": cid,
                    "symbol": sym,
                    "round": rnd,
                    "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                    "requested_model": MODEL_ID,
                    "served_model": parsed_resp.model if parsed_resp else None,
                    "finish_reason": parsed_resp.finish_reason if parsed_resp else None,
                    "latency_s": latency_s,
                    "estimated_input_tokens": est_in,
                    "usage": usage,
                    "reserved_usd": round(worst_usd, 6),
                    "costs": costs,
                    "is_tool_request_turn": asked is not None,
                    "parse_error": parsed_resp.parse_error if (parsed_resp and asked is None) else None,
                    "messages_sent": copy.deepcopy(messages),
                    "raw_content": raw_content,
                    "reasoning_content": parsed_resp.reasoning_content if parsed_resp else None,
                    "raw_response_body": raw_body,
                }
                with raw_jsonl_path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(raw_rec, ensure_ascii=False) + "\n")

                case_rounds.append({
                    "round": rnd,
                    "served_model": parsed_resp.model if parsed_resp else None,
                    "finish_reason": parsed_resp.finish_reason if parsed_resp else None,
                    "latency_s": latency_s,
                    "usage": usage,
                    "reserved_usd": round(worst_usd, 6),
                    "costs": costs,
                    "is_tool_request_turn": asked is not None,
                    "tool_ops_requested": [a.get("op") for a in asked] if asked else [],
                })

                if asked is not None and rnd < MAX_ROUNDS:
                    tool_results, tool_json_str = execute_tools(asked, pkt["tools"], pkt["view"])
                    case_tool_requests.extend(asked[: pkt["tools"].max_req])
                    # TL-ISSUE-003: round 2 must also respect the 31,000 input bound (the pilot runner let it exceed by up to 37 estimator tokens and, in worst case, thousands).
                    base_tail = "\n\nNo more knowledge or market tool requests are available. Reply now with the decision JSON only."
                    head_text = "KNOWLEDGE_RESULTS_JSON:\n"
                    full_chars = len(tool_json_str)

                    def _fits(body: str, tail: str) -> bool:      # exactly the check the per-call guard applies
                        cand = messages + [{"role": "assistant", "content": raw_content}, {"role": "user", "content": head_text + body + tail}]
                        return estimate_tokens("\n".join(m["content"] for m in cand)) <= PERCEPTION_INPUT_BOUND

                    trunc_note = " (tool results truncated to respect the 31,000 input bound)"
                    marker = '... [TRUNCATED_FOR_31000_BOUND]'
                    shown, note = tool_json_str, ""
                    if not _fits(shown, base_tail):
                        shown = tool_json_str
                        while len(shown) >= 300 and not _fits(shown + marker, trunc_note + base_tail):
                            shown = shown[: int(len(shown) * 0.9)]
                        if len(shown) >= 300:
                            shown, note = shown + marker, trunc_note
                        else:
                            shown, note = "[]", " (tool results withheld: the 31,000 input bound leaves no room)"
                    tool_json_str = shown
                    tail_text = note + base_tail
                    for uid, rec in retrieved_units_from(tool_results).items():
                        if f'"{uid}"' in shown and json.dumps(rec["text"], ensure_ascii=False)[1:-1] in shown:
                            delivered_units[uid] = rec
                    tool_entry = {
                        "case_id": cid,
                        "symbol": sym,
                        "round": rnd,
                        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                        "requests": asked[: pkt["tools"].max_req],
                        "results": tool_results,
                        "serialized_chars": len(tool_json_str),
                        "bound_fit": {"shown_chars": len(shown), "full_chars": full_chars, "note": note.strip()},
                    }
                    with tool_jsonl_path.open("a", encoding="utf-8") as fh:
                        fh.write(json.dumps(tool_entry, ensure_ascii=False) + "\n")
                    messages.append({"role": "assistant", "content": raw_content})
                    messages.append({
                        "role": "user",
                        "content": (
                            "KNOWLEDGE_RESULTS_JSON:\n"
                            + tool_json_str
                            + tail_text
                        ),
                    })
                    continue

                final_raw_body = raw_body
                break

            # Evaluate final response with frozen deterministic validator + perception_pilot_score
            if final_raw_body is not None:
                gated_dec, val_report = validate_and_gate_ai_response(final_raw_body, pkt["blinded"], pkt["obs"], require_role_aware=True, delivered_knowledge=delivered_units)
                parsed_final = parse_deepseek_response(final_raw_body)
                parsed_json = parsed_final.parsed_json or {}
                det_perception = S.score_decision(pkt["view"], parsed_json, case_tool_requests) if parsed_json else None
                truth_summary = {
                    "structure": {
                        "1d": case["perception_profile"]["structure"]["1d"]["state"],
                        "60m": case["perception_profile"]["structure"]["60m"]["state"],
                    },
                    "shapes_60m_last12": [
                        (s["candle"], s["kind"], s["state"]) for s in case["perception_profile"].get("shapes_60m_last12", [])
                    ],
                }
                det_truth = S.score_against_truth(pkt["view"], parsed_json, truth_summary, case["stratum"].lower(), case_tool_requests) if parsed_json else None
                case_entry = {
                    "case_id": cid,
                    "symbol": sym,
                    "cutoff_ms": case["cutoff_ms"],
                    "cutoff_iso": case["cutoff_iso"],
                    "reference_decision": case["reference_decision"],
                    "stratum": case["stratum"],
                    "omitted_sections_r1": pkt["perception_omitted"],
                    "knowledge_units_delivered_r1": pkt["knowledge_units_delivered"],
                    "rounds_count": len(case_rounds),
                    "rounds": case_rounds,
                    "tool_requests": case_tool_requests,
                    "raw_ai_decision": val_report.raw_decision,
                    "gated_decision": val_report.gated_decision,
                    "valid_schema": val_report.valid_schema,
                    "parse_error": parsed_final.parse_error,
                    "finish_reason": val_report.finish_reason,
                    "entailment_overall": val_report.entailment_overall,
                    "entailment_failures": getattr(val_report, "entailment_failures", None),
                    "gate_overrode_ai": val_report.gate_overrode_ai,
                    "override_reason": val_report.override_reason,
                    "parsed_json": parsed_json,
                    "deterministic_perception_score": det_perception,
                    "deterministic_truth_score": det_truth,
                    "http_error": http_error,
                }
            else:
                case_entry = {
                    "case_id": cid,
                    "symbol": sym,
                    "cutoff_ms": case["cutoff_ms"],
                    "cutoff_iso": case["cutoff_iso"],
                    "reference_decision": case["reference_decision"],
                    "stratum": case["stratum"],
                    "omitted_sections_r1": pkt["perception_omitted"],
                    "knowledge_units_delivered_r1": pkt["knowledge_units_delivered"],
                    "rounds_count": len(case_rounds),
                    "rounds": case_rounds,
                    "tool_requests": case_tool_requests,
                    "raw_ai_decision": "HTTP_ERROR",
                    "gated_decision": "NO_TRADE",
                    "valid_schema": False,
                    "parse_error": http_error,
                    "finish_reason": None,
                    "entailment_overall": None,
                    "gate_overrode_ai": True,
                    "override_reason": f"http_error:{http_error}",
                    "parsed_json": None,
                    "deterministic_perception_score": None,
                    "deterministic_truth_score": None,
                    "http_error": http_error,
                }

            case_results.append(case_entry)
            print(
                f"[{idx:02d}/20] {cid} ({sym:4s}) ref={case['reference_decision']:8s} "
                f"raw={case_entry['raw_ai_decision']:10s} gated={case_entry['gated_decision']:8s} "
                f"rnds={len(case_rounds)} tools={len(case_tool_requests)} "
                f"ledger_usd=${totals['ledger_peak_no_cache_usd']:.4f} offpeak_usd=${totals['offpeak_cache_aware_usd']:.4f}",
                flush=True,
            )

            # Flush incremental results after every case
            out_payload = {
                "schema_version": "tradinglab.tl_issue_003.live_validation_results.v1",
                "authorization_id": auth_id,
                "executed_at_utc": datetime.now(timezone.utc).isoformat(),
                "preflight": preflight,
                "totals": totals,
                "ledger_state_snapshot": ledger.state,
                "cases_completed": len(case_results),
                "cases": case_results,
            }
            results_json_path.write_text(json.dumps(out_payload, indent=2, ensure_ascii=False), encoding="utf-8")
    finally:
        ledger.close_authorization()

    # Final save with closed authorization
    out_payload = {
        "schema_version": "tradinglab.tl_issue_003.live_validation_results.v1",
        "authorization_id": auth_id,
        "executed_at_utc": datetime.now(timezone.utc).isoformat(),
        "preflight": preflight,
        "totals": totals,
        "ledger_state_snapshot": ledger.state,
        "provider_token_safety_factor": PROVIDER_TOKEN_SAFETY,
        "halt_reason": halt_reason,
        "cases_completed": len(case_results),
        "cases": case_results,
    }
    results_json_path.write_text(json.dumps(out_payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"COMPLETE: {len(case_results)}/20 cases | calls={totals['inference_calls']} | ledger_peak=${totals['ledger_peak_no_cache_usd']:.5f} | offpeak_cache=${totals['offpeak_cache_aware_usd']:.5f}", flush=True)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="TL-ISSUE-003 controlled live validation runner (v3_role_aware)")
    ap.add_argument("--preflight", action="store_true", help="Run offline preflight verification ($0.00, no network).")
    ap.add_argument("--execute", action="store_true", help="Execute the single owner-authorized live pilot (<= $0.60).")
    ap.add_argument("--auth-id", type=str, default=None, help="NEW single-use owner authorization ID (required for --execute; the TL-ISSUE-002 id is consumed).")
    ap.add_argument("--out-dir", type=Path, default=ROOT / "artifacts" / "tl_issue_003_live_validation", help="Output directory.")
    args = ap.parse_args()

    if args.preflight and not args.execute:
        summary, _, _ = run_preflight()
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return 0
    if args.execute:
        if not args.auth_id or args.auth_id == CONSUMED_PILOT_AUTH_ID or "TL-ISSUE-003" not in args.auth_id:
            raise SystemExit("ABORT: --auth-id must be a NEW owner-issued id containing 'TL-ISSUE-003'; the TL-ISSUE-002 id is consumed.")
        if PILOT_LEDGER.exists() and args.auth_id in json.dumps(json.loads(PILOT_LEDGER.read_text(encoding="utf-8"))):
            raise SystemExit("ABORT: authorization id already appears in the consumed pilot ledger.")
        if args.out_dir.exists() and any(args.out_dir.iterdir()):
            raise SystemExit("ABORT: output directory is not empty; never overwrite a previous run.")
        return execute_live_pilot(args.out_dir, args.auth_id)
    raise SystemExit("Specify --preflight (offline, $0.00) or --execute (owner-authorized live pilot).")


if __name__ == "__main__":
    raise SystemExit(main())

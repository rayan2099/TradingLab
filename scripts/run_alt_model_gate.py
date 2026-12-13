#!/usr/bin/env python3
"""Final alternative-model development-only feasibility gate (max 3 Role B invocations, $0.00).

Uses opaque synthetic DEVELOPMENT cases only (never A01/A02/TL-EXAM data), a single-turn
compact decision packet (charts + causal OHLCV + HTF/LTF context + rule excerpts +
missing-data indicators + complete nested JSON contract), strict served-model verification
from transcript telemetry, stop-on-material-violation, and no retries/model switching.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

REPO_ROOT = (Path.home() / "TradingLab_Master/01_Repository")
for _p in (str(REPO_ROOT), str(REPO_ROOT / "runtime"), str(REPO_ROOT / "practice"), str(REPO_ROOT / "terminal")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from core.ai_decision_provider import (  # noqa: E402
    AI_OUTPUT_SCHEMA,
    build_blinded_ai_payload,
    format_ai_output_contract_v2,
    validate_and_gate_ai_response,
)
from core.deterministic_engine import evaluate_v1_setup  # noqa: E402
from core.pilot_a01 import ROLE_B_PROJECT_ID, RoleBController  # noqa: E402
from core.role_b_file_exchange import atomic_write_json, validate_compact_packet_safety  # noqa: E402
from core.role_b_isolation import ensure_role_b_context, lock_inputs_readonly, unlock_inputs_for_staging  # noqa: E402
from core.test_v1_integration import (  # noqa: E402
    _build_synthetic_fakey_market,
    _daily_bar,
    _full_15m_session,
)
from v1_paper_trader import CausalSymbolData as _CSD  # noqa: E402
from render import render as render_chart_png  # noqa: E402

REQUESTED_MODEL = "claude-sonnet-5-5-medium"
LIMITS = {"latency_s": 120.0, "tools": 12, "output_tokens": 4000, "new_input_tokens": 50000}
RULE_IDS = (
    "zone.broken_high", "zone.opposite", "zone.uptrend", "zone.downtrend", "zone.prior_high",
    "zone.seller", "pattern.fakey", "method.entry", "method.stop", "volume.definition",
)


def _charts(frames: Dict[int, List[Dict[str, Any]]], out_dir: Path, prefix: str) -> List[str]:
    names: List[str] = []
    for frame in (1440, 60, 15):
        rows = []
        for b in frames.get(frame, [])[-60:]:
            item = {k: float(b[k]) for k in ("o", "h", "l", "c", "v")}
            if frame == 1440:
                item["d"] = b["et_date"]
            else:
                item["et"] = datetime.fromtimestamp(b["t"] / 1000.0, tz=timezone.utc)
            rows.append(item)
        if rows:
            fn = f"{prefix}_{'daily' if frame == 1440 else str(frame) + 'm'}.png"
            render_chart_png(rows, str(out_dir / fn), f"{prefix} | {frame}m closed")
            names.append(fn)
    return names


def _ohlcv(bars: List[Dict[str, Any]], n: int) -> List[Dict[str, Any]]:
    return [
        {"t": b.get("t_iso") or b.get("et_date"), "o": b["o"], "h": b["h"], "l": b["l"], "c": b["c"], "v": b["v"]}
        for b in bars[-n:]
    ]


def build_cases() -> List[Dict[str, Any]]:
    cases: List[Dict[str, Any]] = []
    # 1 valid fakey, 2 visually convincing but invalid (60m/daily downtrend), 3 insufficient HTF
    m1, c1 = _build_synthetic_fakey_market("ALT1", start=date(2026, 4, 1))
    m2, c2 = _build_synthetic_fakey_market("ALT2", start=date(2026, 3, 1), downtrend_htf=True)
    d = date(2026, 4, 20)
    b15 = _full_15m_session(d)
    m3 = _CSD("ALT3", b15, b15, [_daily_bar(d, 100, 101, 99, 100)], ltf_frame=15)
    c3 = m3.bars_15m[-1]["end"]
    for cid, sym, mkt, cut, expected in (
        ("ALT-DEV-1", "ALT1", m1, c1, "ENTER"),
        ("ALT-DEV-2", "ALT2", m2, c2, "NO_TRADE"),
        ("ALT-DEV-3", "ALT3", m3, c3, "ABSTAIN"),
    ):
        frames = mkt.causal_frames(cut)
        obs = evaluate_v1_setup(sym, frames, cut, ltf_frame=15)
        cases.append({"case_id": cid, "symbol": sym, "frames": frames, "cutoff": cut, "expected": expected, "obs": obs})
    return cases


def stage(ctx, cases) -> Dict[str, Any]:
    rules = json.loads((REPO_ROOT / "research/COURSE_RULE_REGISTRY_V08.json").read_text(encoding="utf-8"))
    rmap = {str(r["id"]): r for r in rules.get("rules", []) if isinstance(r, dict) and r.get("id")}
    digest = [
        {k: rmap[i].get(k) for k in ("id", "term", "condition", "qualification")} for i in RULE_IDS if i in rmap
    ]
    compact = (REPO_ROOT / "docs/COMPACT_V1_KNOWLEDGE.md").read_text(encoding="utf-8")
    in_dir = ctx.inputs_dir / "alt_gate"
    sub_dir = ctx.submissions_dir / "alt_gate"
    ctx.inputs_dir.chmod(0o755)
    unlock_inputs_for_staging(in_dir)
    in_dir.mkdir(parents=True, exist_ok=True)
    sub_dir.mkdir(parents=True, exist_ok=True)
    staged = {}
    for c in cases:
        cid = c["case_id"]
        blinded = build_blinded_ai_payload(cid, c["frames"], c["cutoff"], ltf_frame=15)
        evidence_index = blinded["evidence_index"]
        obs_payload = {k: v for k, v in blinded.items() if k not in ("evidence_index", "methodology_knowledge")}
        counts = blinded["data_counts"]
        chart_names = _charts(c["frames"], in_dir, cid.replace("-", "_"))
        packet = {
            "schema": "tradinglab.alt_gate_decision_packet.v1",
            "case_id": cid,
            "cutoff_iso": blinded["cutoff_iso"],
            "cutoff_ms": c["cutoff"],
            "charts": chart_names,
            "causal_ohlcv": {
                "daily_last_12": _ohlcv(c["frames"].get(1440, []), 12),
                "h1_last_16": _ohlcv(c["frames"].get(60, []), 16),
                "m15_last_24": _ohlcv(c["frames"].get(15, []), 24),
            },
            "missing_data_indicators": {
                "daily_closed_bars": counts["daily_closed_bars"],
                "h1_closed_bars": counts["h1_closed_bars"],
                "ltf_closed_bars": counts["ltf_closed_bars"],
                "discontinuities": [],
                "note": "bar counts are authoritative; fewer than 10 closed daily AND 60m bars means insufficient HTF history",
            },
            "verified_observations": obs_payload,
            "methodology": {"compact_rules_markdown": compact, "relevant_rules_digest": digest},
            "output_contract": {
                "required_fields": AI_OUTPUT_SCHEMA["required_fields"],
                "nested_schema": format_ai_output_contract_v2(),
                "allowed_decisions": AI_OUTPUT_SCHEMA["allowed_decisions"],
                "citable_evidence_ids": sorted(evidence_index.keys()),
            },
        }
        validate_compact_packet_safety({"cutoff_ms": c["cutoff"], **{k: v for k, v in packet.items() if k != "cutoff_ms"}}, c["cutoff"])
        atomic_write_json(in_dir / f"{cid}.json", packet)
        staged[cid] = {"blinded": blinded, "charts": chart_names}
    lock_inputs_readonly(in_dir)
    ctx.inputs_dir.chmod(0o555)
    return staged


def evaluate_limits(inv: Dict[str, Any]) -> Dict[str, Any]:
    tools = (inv.get("security_audit") or {}).get("tool_calls_count") or 0
    row = {
        "latency_s": inv.get("latency_seconds"),
        "tools": tools,
        "output_tokens": inv.get("output_tokens", 0),
        "new_input_tokens": inv.get("input_tokens", 0),
        "cache_read_tokens": inv.get("cache_read_tokens", 0),
    }
    row["violations"] = [
        k for k in ("latency_s", "tools", "output_tokens", "new_input_tokens")
        if row[k] is not None and row[k] > LIMITS[k]
    ]
    return row


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", action="store_true")
    args = ap.parse_args()
    ctx = ensure_role_b_context()
    out_root = ctx.pilot_root / "owner_sealed_alt_gate"
    # The 2026-12-08 gate is frozen (run with this script at 58f7f79, legacy contract). Staging
    # again would overwrite its packets and key, and --run would delete its submissions.
    if (out_root / "alt_gate_results.json").exists():
        raise SystemExit("Refusing to run: frozen alt-gate results exist; artifacts are never overwritten.")
    out_root.mkdir(parents=True, exist_ok=True)
    cases = build_cases()
    staged = stage(ctx, cases)
    key = {c["case_id"]: {"expected": c["expected"], "deterministic_status": c["obs"].status, "symbol": c["symbol"]} for c in cases}
    atomic_write_json(out_root / "dev_key.json", key)
    if not args.run:
        print(json.dumps({"staged": list(staged), "key": key}, indent=2))
        return 0

    ctrl = RoleBController(
        max_calls=3,
        timeout_seconds=int(LIMITS["latency_s"]),
        requested_model=REQUESTED_MODEL,
        project_id=ROLE_B_PROJECT_ID,
        workspace_dir=ctx.workspace_dir,
    )
    in_dir = ctx.inputs_dir / "alt_gate"
    sub_dir = ctx.submissions_dir / "alt_gate"
    results: List[Dict[str, Any]] = []
    stopped_reason = None
    for c in cases:
        cid = c["case_id"]
        sub_file = sub_dir / f"{cid}_decision.json"
        if sub_file.exists():
            sub_file.unlink()
        pngs = [str(in_dir / fn) for fn in staged[cid]["charts"]]
        prompt = (
            "You are TradingLab Role B applying Abu Abdullah's V1 methodology.\n"
            f"ISOLATION: read ONLY `{in_dir / (cid + '.json')}` (a complete decision packet: causal OHLCV, observations, rules, "
            f"missing-data indicators and the exact output contract) and these chart images: {json.dumps(pngs)}. "
            f"Write ONLY `{sub_file}` using write_file. No run_command, no subagents, no other files.\n"
            "Decide ENTER, NO_TRADE or ABSTAIN from the packet and the charts alone. Cite only evidence ids listed in "
            "`output_contract.citable_evidence_ids` and registry rule ids. For `mandatory_rule_evaluation` use the exact list-of-objects "
            "contract. Keep explanation_ar concise (<=90 words, Arabic). Write exactly one JSON file matching the nested schema, then "
            f"reply with only {{\"case_id\": \"{cid}\", \"submitted\": true}}."
        )
        t0 = time.time()
        inv = ctrl.invoke_once(f"ALTGATE_{cid}", f"Alt gate {cid}", prompt)
        cid_conv = inv.get("conversation_id")
        post_state = None
        if cid_conv:
            try:
                post_state = ctrl._ls_post("GetConversation", {"conversationId": cid_conv})
            except Exception as exc:  # noqa: BLE001
                post_state = {"error": str(exc)}
            # preserve raw transcript telemetry (complete, including failures)
            tsrc = Path.home() / ".gemini/antigravity/brain" / cid_conv / ".system_generated/logs/transcript.jsonl"
            if tsrc.is_file():
                shutil.copyfile(tsrc, out_root / f"{cid}_transcript.jsonl")
        observed = inv.get("observed_models") or []
        model_ok = bool(observed) and all(m.lower().startswith("claude-sonnet-5-5") for m in observed)
        lim = evaluate_limits(inv)
        row: Dict[str, Any] = {
            "case_id": cid,
            "expected": c["expected"],
            "status": inv.get("status"),
            "error": inv.get("error"),
            "requested_model": REQUESTED_MODEL,
            "observed_models": observed,
            "served_model_verified": model_ok,
            "limits": lim,
            "security": inv.get("security_audit"),
            "post_run_conversation_state": post_state,
            "wall_clock_s": round(time.time() - t0, 3),
        }
        if sub_file.is_file():
            raw_text = sub_file.read_text(encoding="utf-8")
            env = json.dumps({"model": "alt", "choices": [{"finish_reason": "stop", "message": {"content": raw_text}}]}, ensure_ascii=False)
            res, rep = validate_and_gate_ai_response(env, staged[cid]["blinded"], c["obs"], require_contract_v2=True)
            row.update(
                {
                    "raw_decision": rep.raw_decision,
                    "gated_decision": res.decision,
                    "decision_correct": rep.raw_decision == c["expected"],
                    "valid_schema": rep.valid_schema,
                    "entailment": rep.entailment_overall,
                    "errors": list(rep.errors),
                }
            )
        else:
            row.update({"raw_decision": None, "decision_correct": False, "valid_schema": False, "entailment": "missing", "errors": ["no_submission_file"]})
        results.append(row)
        try:
            if cid_conv:
                ctrl.archive_conversation(cid_conv)
        except Exception:
            pass
        if not model_ok:
            stopped_reason = f"served model mismatch / unverified: {observed}"
            break
        if lim["violations"]:
            stopped_reason = f"material acceptance-limit violation on {cid}: {lim['violations']}"
            break
        if inv.get("status") != "completed":
            stopped_reason = f"invocation status {inv.get('status')}"
            break

    n_pass = sum(
        1 for r in results
        if r.get("decision_correct") and r.get("valid_schema") and r.get("entailment") == "pass"
        and not r["limits"]["violations"] and (r.get("security") or {}).get("security_passed") and r["served_model_verified"]
    )
    summary = {
        "schema": "tradinglab.alt_model_dev_gate.v1",
        "executed_at_utc": datetime.now(timezone.utc).isoformat(),
        "requested_model": REQUESTED_MODEL,
        "invocations_made": len(results),
        "stopped_reason": stopped_reason,
        "gate_passed": len(results) == 3 and n_pass == 3,
        "cases_fully_passing": n_pass,
        "ledger": ctrl.invocation_ledger,
        "results": results,
    }
    atomic_write_json(out_root / "alt_gate_results.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

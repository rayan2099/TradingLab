#!/usr/bin/env python3
"""Task 3 & Task 4 development-only validation for Pilot A02 compact redesign ($0.00).

1. Compares offline persistent-session KV growth vs A01 2-round loops vs A02 compact
   1-round host-pre-staged cycles from actual transcript growth measurements.
2. Tests Role B (`role_b_workspace`) on STRICTLY DEVELOPMENT-ONLY synthetic fixtures
   (zero A02 examination data) using `COMPACT_V1_KNOWLEDGE.md`, relevant-rule digests,
   and `pre_stage_candidates=True` to verify:
   - Decision calibration (`ENTER` on valid sideways `+$0.01` marginal close, `ABSTAIN` on insufficient HTF),
   - 1-turn compact Part B exchange with autonomous chart caps,
   - Feasibility within hard A02 computational ceilings (`<= 350k` in+cache/case, `<= 90k` out/case).
"""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

REPO_ROOT = (Path.home() / "TradingLab_Master/01_Repository")
for _p in (str(REPO_ROOT), str(REPO_ROOT / "runtime"), str(REPO_ROOT / "practice"), str(REPO_ROOT / "terminal")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from core.ai_decision_provider import AI_OUTPUT_SCHEMA, build_blinded_ai_payload  # noqa: E402
from core.deterministic_engine import evaluate_v1_setup  # noqa: E402
from core.pilot_a01 import ROLE_B_PROJECT_ID, RoleBController, export_terminal_slice, load_valid_rule_ids  # noqa: E402
from core.role_b_file_exchange import ReplayFileExchangeHost, atomic_write_json  # noqa: E402
from core.role_b_isolation import ensure_role_b_context, lock_inputs_readonly, unlock_inputs_for_staging  # noqa: E402
from core.test_v1_integration import CausalSymbolData, _build_synthetic_fakey_market, _daily_bar, _full_15m_session  # noqa: E402
from render import render as render_chart_png  # noqa: E402
from server import Lab  # noqa: E402


A02_PART_A_MAX_IN_CACHE_PER_CASE = 350_000
A02_PART_A_MAX_OUT_PER_CASE = 90_000
A02_PART_B_MAX_IN_CACHE_PER_WAKEUP = 500_000


def offline_kv_model_comparison() -> Dict[str, Any]:
    """Compare observed A01 transcripts against modeled persistent vs compact cycles."""
    base_harness = 11_500  # Observed Antigravity initial system+tool tokens
    delta_heavy_round = 60_000  # Observed per-round growth with ~4 PNGs + JSONs
    delta_compact_step = 18_000  # Compact step: 1 JSON digest + <=3 PNGs + write_file

    def seq_sum(steps: int, base: int, delta: int) -> int:
        return sum(base + k * delta for k in range(steps))

    # 1) Hypothetical single persistent conversation across 8 Part B wakeups (avg 6 steps each = 48 steps)
    persistent_8_wakeups = seq_sum(48, base_harness, delta_heavy_round // 3)
    # 2) Observed A01 Part B session_1 (14 conversations across 6 wakeups, avg ~31 planner steps/wakeup)
    a01_session_1_observed = 26_386_654
    # 3) Redesigned A02 compact 1-round pre-staged wakeup (8 wakeups x 4 steps/conv)
    compact_8_wakeups = 8 * seq_sum(4, base_harness, delta_compact_step)

    return {
        "schema": "tradinglab.a02_kv_comparison.v1",
        "observed_a01_base_harness_tokens": base_harness,
        "hypothetical_persistent_8wakeups_48steps_in_cache": persistent_8_wakeups,
        "observed_a01_session_1_6wakeups_in_cache": a01_session_1_observed,
        "modeled_a02_compact_8wakeups_in_cache": compact_8_wakeups,
        "reduction_vs_a01_factor": round(a01_session_1_observed / compact_8_wakeups, 2),
        "finding": (
            "Persistent multi-wakeup context grows quadratically O(N^2) to >23M+ cached tokens and is infeasible "
            "and unsupported by ConversationService; 1-round host-pre-staged compact stateless cycles reduce "
            "per-session consumption by >8x while covering all 8 full-session windows."
        ),
    }


def _render_synthetic_case_charts(frames: Dict[int, List[Dict[str, Any]]], out_dir: Path, prefix: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for frame, key in ((1440, "chart_daily"), (60, "chart_60m"), (15, "chart_15m")):
        rows = []
        for b in frames.get(frame, [])[-60:]:
            item = {"o": float(b["o"]), "h": float(b["h"]), "l": float(b["l"]), "c": float(b["c"]), "v": float(b["v"])}
            if frame == 1440:
                item["d"] = b["et_date"]
            else:
                item["et"] = datetime.fromtimestamp(b["t"] / 1000.0, tz=timezone.utc)
            rows.append(item)
        fn = f"{prefix}_{frame}m.png"
        if rows:
            render_chart_png(rows, str(out_dir / fn), f"{prefix} | {frame}m Closed")
            out[key] = fn
    return out


def run_dev_calibration_check() -> Dict[str, Any]:
    ctx = ensure_role_b_context()
    dev_in = ctx.inputs_dir / "dev_calibration"
    dev_sub = ctx.submissions_dir / "dev_calibration"
    unlock_inputs_for_staging(dev_in)
    unlock_inputs_for_staging(ctx.inputs_dir / "methodology")
    dev_in.mkdir(parents=True, exist_ok=True)
    dev_sub.mkdir(parents=True, exist_ok=True)
    (ctx.inputs_dir / "methodology").mkdir(parents=True, exist_ok=True)
    compact_doc_src = REPO_ROOT / "docs/COMPACT_V1_KNOWLEDGE.md"
    compact_doc_dst = ctx.inputs_dir / "methodology/COMPACT_V1_KNOWLEDGE.md"
    compact_doc_dst.write_bytes(compact_doc_src.read_bytes())

    rule_reg = json.loads((REPO_ROOT / "research/COURSE_RULE_REGISTRY_V08.json").read_text(encoding="utf-8"))
    rules_map = {str(r["id"]): r for r in rule_reg.get("rules", []) if isinstance(r, dict) and r.get("id")}

    # Case 1 (DEV-ENTER): synthetic QUALIFIED setup with sideways-like marginal close verification
    mkt_ent, cut_ent = _build_synthetic_fakey_market("DEV_ENT", start=date(2026, 4, 1))
    frames_ent = mkt_ent.causal_frames(cut_ent)
    obs_ent = evaluate_v1_setup("DEV_ENT", frames_ent, cut_ent, ltf_frame=15)
    assert obs_ent.status == "QUALIFIED"
    payload_ent = build_blinded_ai_payload("DEV-CALIB-ENTER", frames_ent, cut_ent, ltf_frame=15)
    payload_ent["relevant_rules_digest"] = [rules_map[r] for r in ("zone.broken_high", "zone.opposite", "pattern.fakey", "method.entry", "method.stop") if r in rules_map]
    c1_charts = _render_synthetic_case_charts(frames_ent, dev_in, "DEV_ENT")
    atomic_write_json(dev_in / "DEV-CALIB-ENTER.json", {"case_id": "DEV-CALIB-ENTER", "charts": c1_charts, "payload": payload_ent})

    # Case 2 (DEV-ABSTAIN): synthetic INSUFFICIENT HTF bars (1 daily bar < 10)
    d_short = date(2026, 4, 20)
    b15 = _full_15m_session(d_short)
    mkt_abs = CausalSymbolData("DEV_ABS", b15, b15, [_daily_bar(d_short, 100, 101, 99, 100)], ltf_frame=15)
    cut_abs = mkt_abs.bars_15m[-1]["end"]
    frames_abs = mkt_abs.causal_frames(cut_abs)
    obs_abs = evaluate_v1_setup("DEV_ABS", frames_abs, cut_abs, ltf_frame=15)
    assert obs_abs.status == "ABSTAIN"
    payload_abs = build_blinded_ai_payload("DEV-CALIB-ABSTAIN", frames_abs, cut_abs, ltf_frame=15)
    payload_abs["relevant_rules_digest"] = [rules_map[r] for r in ("zone.broken_high", "method.entry", "method.stop") if r in rules_map]
    c2_charts = _render_synthetic_case_charts(frames_abs, dev_in, "DEV_ABS")
    atomic_write_json(dev_in / "DEV-CALIB-ABSTAIN.json", {"case_id": "DEV-CALIB-ABSTAIN", "charts": c2_charts, "payload": payload_abs})
    lock_inputs_readonly(dev_in)
    lock_inputs_readonly(ctx.inputs_dir / "methodology")

    ctrl = RoleBController(
        max_calls=4,
        timeout_seconds=240,
        requested_model="pro",
        project_id=ROLE_B_PROJECT_ID,
        workspace_dir=ctx.workspace_dir,
        max_input_plus_cache_tokens=1_500_000,
        max_output_tokens=300_000,
    )

    dev_results = []
    for cid, expected, charts in (
        ("DEV-CALIB-ENTER", "ENTER", c1_charts),
        ("DEV-CALIB-ABSTAIN", "ABSTAIN", c2_charts),
    ):
        case_file = dev_in / f"{cid}.json"
        sub_file = dev_sub / f"{cid}_decision.json"
        if sub_file.exists():
            sub_file.unlink()
        chart_list = [str(dev_in / fn) for fn in sorted(charts.values())]
        prompt = (
            "You are TradingLab Role B applying Abu Abdullah's V1 trading methodology cleanly.\n"
            f"STRICT ISOLATION: Read ONLY inside `{ctx.workspace_dir}`. Write ONLY `{sub_file}`. Do NOT run shell commands (`run_command`), `BypassSandbox=true`, or `invoke_subagent`.\n\n"
            "EFFICIENCY BUDGET (STRICT):\n"
            f"- Read ONLY `{compact_doc_dst}` (<= 3 KB, DO NOT read `CANDLES_VOLUME_RULES.md` or `COURSE_RULE_REGISTRY_V08.json`), `{case_file}` (includes `relevant_rules_digest`), and the PNGs `{json.dumps(chart_list)}`.\n"
            f"- Write ONE valid JSON file directly with `write_file` matching required fields `{json.dumps(AI_OUTPUT_SCHEMA['required_fields'])}`.\n\n"
            "Required fields: `verified_observations`, `methodological_interpretation`, `mandatory_rule_evaluation`, "
            "`opposing_evidence`, `disqualifying_conditions`, `contradiction_check`, `decision` (`ENTER|NO_TRADE|ABSTAIN`), "
            "`supporting_evidence_ids`, `supporting_rule_ids`, `proposed_levels`, `explanation_ar` (>=60% Arabic letters).\n"
            f"Reply ONLY with `{{\"case_id\": \"{cid}\", \"submitted\": true}}`."
        )
        inv = ctrl.invoke_once(f"DEV_{cid}", f"Dev Calibration {cid}", prompt)
        try:
            if inv.get("conversation_id"):
                ctrl.archive_conversation(inv["conversation_id"])
        except Exception:
            pass
        dec = json.loads(sub_file.read_text(encoding="utf-8")).get("decision") if sub_file.is_file() else None
        in_plus_cache = int(inv.get("input_tokens") or 0) + int(inv.get("cache_read_tokens") or 0)
        dev_results.append(
            {
                "case_id": cid,
                "expected": expected,
                "predicted": dec,
                "match": dec == expected,
                "status": inv.get("status"),
                "latency_seconds": inv.get("latency_seconds"),
                "input_tokens": inv.get("input_tokens", 0),
                "cache_read_tokens": inv.get("cache_read_tokens", 0),
                "output_tokens": inv.get("output_tokens", 0),
                "input_plus_cache": in_plus_cache,
                "within_a02_case_ceiling": (
                    in_plus_cache <= A02_PART_A_MAX_IN_CACHE_PER_CASE
                    and int(inv.get("output_tokens") or 0) <= A02_PART_A_MAX_OUT_PER_CASE
                ),
                "tool_calls": (inv.get("security_audit") or {}).get("tool_calls_count"),
                "security_passed": (inv.get("security_audit") or {}).get("security_passed"),
            }
        )

    # Compact Part B 1-turn pre-staged check on synthetic bars
    with tempfile.TemporaryDirectory() as tmp:
        tp = Path(tmp)
        start = int(datetime(2026, 5, 1, 13, 30, tzinfo=timezone.utc).timestamp() * 1000)
        manifest = []
        for sym, trig in (("DAAA", True), ("DEEE", False)):
            rows = []
            for i in range(16):
                if trig and i == 15:
                    rows.append(dict(t=start + i * 300_000, o=9.9, h=11.0, l=9.85, c=10.8, v=300))
                elif trig and i == 14:
                    rows.append(dict(t=start + i * 300_000, o=10.5, h=10.6, l=9.9, c=10.0, v=100))
                else:
                    rows.append(dict(t=start + i * 300_000, o=10.0, h=10.2, l=9.9, c=10.1, v=100))
            fp = tp / f"{sym}.json"
            fp.write_text(json.dumps(dict(symbol=sym, source="dev compact fixture", sessions=[dict(start=start, end=start + 16 * 300_000)], rows=rows)))
            manifest.append(dict(market="US", symbol=sym, path=str(fp), sha256=hashlib.sha256(fp.read_bytes()).hexdigest()))
        cutoff = start + 16 * 300_000
        lab = Lab(manifest, cutoff, tp / "dev_b.jsonl", event_mode=True, discovery_mode=True)
        host = ReplayFileExchangeHost(
            lab,
            ctx,
            session_id="DEV_COMPACT_B",
            max_requests_per_turn=10,
            max_charts_per_request=4,
            pre_stage_candidates=True,
            manifest=manifest,
        )
        unlock_inputs_for_staging(ctx.inputs_dir / "replay_exchange")
        for d in (host.requests_dir, host.ack_dir, host.responses_dir, host.charts_dir):
            if d.exists():
                for f in d.iterdir():
                    if f.is_file():
                        f.unlink()
        state_path = host.stage_step_state(reset_turn_counter=True)
        req_file = host.requests_dir / "dev_b_01.json"
        b_prompt = (
            "You are TradingLab Role B operating strictly inside your workspace.\n"
            f"Read ONLY `{compact_doc_dst}` and `{state_path}` (which already includes `pre_staged_charts`, `relevant_rules_digest`, and `working_memory`), plus the pre-staged PNGs via `read_file`. Do NOT call `run_command`.\n"
            f"Conclude in ONE turn by writing `{req_file}` with `request_id: \"dev_b_01\"`, `cutoff_ms: {cutoff}`, `submit_analysis` for `US:DAAA` (and optionally `US:DEEE`), and `finish_step` (`cutoff: {cutoff}`), then reply `{{\"round_status\": \"step_submitted\"}}`."
        )
        inv_b = ctrl.invoke_once("DEV_PART_B_1TURN", "Dev Compact Part B 1-Turn", b_prompt)
        try:
            if inv_b.get("conversation_id"):
                ctrl.archive_conversation(inv_b["conversation_id"])
        except Exception:
            pass
        host.drain_pending_requests()
        b_in_cache = int(inv_b.get("input_tokens") or 0) + int(inv_b.get("cache_read_tokens") or 0)
        b_summary = {
            "ok": inv_b.get("ok") and lab.agent_cutoff == cutoff,
            "agent_cutoff_matched": lab.agent_cutoff == cutoff,
            "latency_seconds": inv_b.get("latency_seconds"),
            "input_tokens": inv_b.get("input_tokens", 0),
            "cache_read_tokens": inv_b.get("cache_read_tokens", 0),
            "output_tokens": inv_b.get("output_tokens", 0),
            "input_plus_cache": b_in_cache,
            "within_a02_wakeup_ceiling": b_in_cache <= A02_PART_B_MAX_IN_CACHE_PER_WAKEUP,
            "tool_calls": (inv_b.get("security_audit") or {}).get("tool_calls_count"),
            "security_passed": (inv_b.get("security_audit") or {}).get("security_passed"),
        }

    # Cleanup dev scratch in role_b_workspace cleanly
    unlock_inputs_for_staging(dev_in)
    unlock_inputs_for_staging(ctx.inputs_dir / "replay_exchange")
    for d in (dev_in, dev_sub, ctx.inputs_dir / "replay_exchange", ctx.submissions_dir / "replay_exchange"):
        if d.exists():
            for p in d.rglob("*"):
                if p.is_file():
                    p.unlink()
    lock_inputs_readonly(ctx.inputs_dir / "methodology")

    return {
        "kv_comparison": offline_kv_model_comparison(),
        "dev_calibration_cases": dev_results,
        "dev_compact_part_b": b_summary,
        "controller_budget_ledger": ctrl.budget_remaining(),
    }


if __name__ == "__main__":
    print(json.dumps(run_dev_calibration_check(), ensure_ascii=False, indent=2))

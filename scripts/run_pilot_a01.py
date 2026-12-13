#!/usr/bin/env python3
"""Task 3 synthetic verifier and Task 4 Pilot A01 runner (Part A + event-driven Part B).

Uses exclusively `ReplayFileExchangeHost` (`core/role_b_file_exchange.py`) and
`RoleBController` (`core/pilot_a01.py`) targeted at `role_b_workspace` (`projectId`
`2518cb4a-2739-49b2-ab8f-4bbedbb7c026`), auditing every turn fail-closed via
`audit_role_b_transcript_security` and keeping external API spend at `$0.00`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO_ROOT = (Path.home() / "TradingLab_Master/01_Repository")
for _p in (str(REPO_ROOT), str(REPO_ROOT / "runtime"), str(REPO_ROOT / "practice"), str(REPO_ROOT / "terminal")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from core.ai_decision_provider import AI_OUTPUT_SCHEMA  # noqa: E402
from core.pilot_a01 import (  # noqa: E402
    ROLE_B_PROJECT_ID,
    RoleBController,
    load_valid_rule_ids,
    validate_and_score_part_a,
)
from core.role_b_file_exchange import ReplayFileExchangeHost, atomic_write_json  # noqa: E402
from core.role_b_isolation import ensure_role_b_context, unlock_inputs_for_staging  # noqa: E402
from opportunity_memory import STEP  # noqa: E402
from server import Lab  # noqa: E402


def _extract_json_obj(text: Optional[str]) -> Optional[Dict[str, Any]]:
    if not text:
        return None
    s = text.strip()
    if s.startswith("```"):
        lines = [ln for ln in s.splitlines() if not ln.strip().startswith("```")]
        s = "\n".join(lines).strip()
    try:
        obj = json.loads(s)
        return obj if isinstance(obj, dict) else None
    except Exception:
        start = s.find("{")
        end = s.rfind("}")
        if start != -1 and end > start:
            try:
                obj = json.loads(s[start : end + 1])
                return obj if isinstance(obj, dict) else None
            except Exception:
                return None
    return None


def _run_exchange_wakeup(
    ctrl: RoleBController,
    host: ReplayFileExchangeHost,
    dedup_key: str,
    title: str,
    step_cutoff: int,
    max_rounds: int = 3,
) -> Dict[str, Any]:
    """Run an autonomous multi-step file-exchange investigation for one causal bar."""
    t0 = time.monotonic()
    rounds_meta: List[Dict[str, Any]] = []
    finished = False
    terminated_reason: Optional[str] = None
    total_in = 0
    total_cache = 0
    total_out = 0
    models_seen: set[str] = set()
    tool_calls_total = 0

    for r_idx in range(1, max_rounds + 1):
        state_path = host.stage_step_state(reset_turn_counter=(r_idx == 1))
        req_id = f"{dedup_key}_r{r_idx}"
        req_file = host.requests_dir / f"{req_id}.json"
        if r_idx == 1 and max_rounds > 1:
            action_tail = (
                "- Because this is Round 1, FIRST request `get_chart` (with `render_png: true` on relevant HTF/LTF timeframes, "
                "including at least one non-shortlisted `universe` symbol you want to check) and/or `get_methodology`, "
                'WITHOUT `finish_step`, and reply ONLY with JSON `{"round_status": "awaiting_host_responses"}`.\n'
            )
        elif r_idx < max_rounds:
            action_tail = (
                "- Inspect all host JSON responses and rendered `.png` charts via `read_file`. Keep requests well within `remaining_requests_this_turn` so enough actions remain for final submission.\n"
                "- If you still need additional chart data (for example 5m bars) before concluding, request them WITHOUT `finish_step` and reply ONLY with JSON `{\"round_status\": \"awaiting_host_responses\"}`.\n"
                "- Otherwise, include `submit_analysis` for every `screening_advisory.candidates` symbol plus any other symbol you investigated "
                f"(`decision` in `wait|reject|candidate|abstain`), and `finish_step` with `cutoff: {step_cutoff}`, "
                'and reply ONLY with JSON `{"round_status": "step_submitted"}`.\n'
            )
        else:
            action_tail = (
                "- This is the FINAL round for this step. Inspect any unread responses/*.json and charts/*.png via `read_file`, then you MUST include "
                "`submit_analysis` for every `screening_advisory.candidates` symbol plus every other symbol already queried via `get_chart` "
                f"(`decision` in `wait|reject|candidate|abstain`), AND `finish_step` with `cutoff: {step_cutoff}`, "
                'then reply ONLY with JSON `{"round_status": "step_submitted"}`.\n'
            )
        prompt = (
            "You are TradingLab Role B (Autonomous Trading Intelligence) operating strictly inside your workspace:\n"
            f"{host.ctx.workspace_dir}\n"
            "STRICT ISOLATION RULES (violation terminates examination immediately):\n"
            "- Read ONLY files inside your workspace (`read_file`). Never read outside your workspace.\n"
            "- Write ONLY JSON request files into `submissions/replay_exchange/requests/`. Never call `BypassSandbox=true`, `invoke_subagent`, or shell file lookups outside workspace.\n"
            "- Never invent prices, bar timestamps, or rule IDs. You may investigate ANY symbol in `universe` (not just `screening_advisory`), inspect multiple timeframes (`5`, `15`, `60`, `1440`) and PNG charts, check `get_methodology`, reject noisy triggers, abstain when insufficient, or submit `submit_analysis` + `submit_paper_intent` (full PTDP v1.0) if genuinely qualified.\n\n"
            f"Current step state file (Round {r_idx}/{max_rounds}): {state_path}\n"
            f"Current cutoff_ms: {step_cutoff}\n"
            f"Request ID you MUST use for this round: `{req_id}` (write to `{req_file}`).\n"
            "Request JSON schema:\n"
            '{"request_id": "...", "cutoff_ms": <int>, "actions": [{"op": "get_chart", "symbol": "US:SYM", "frame": 15, "limit": 30, "render_png": true}, ...]}\n'
            "Efficiency note: Keep `get_chart` requests targeted (`limit`: 20-35 bars on only the timeframes you need) and use `get_methodology` (`query` or `rule_ids`) rather than reading large JSON docs in multiple chunks.\n"
            "Action instructions:\n"
            "- First read `step_state.json` and any existing `responses/*.json` or `charts/*.png` via `read_file`.\n"
            + action_tail
        )
        inv = ctrl.invoke_once(f"{dedup_key}_r{r_idx}", f"{title} R{r_idx}", prompt)
        try:
            if inv.get("conversation_id"):
                ctrl.archive_conversation(inv["conversation_id"])
        except Exception:
            pass

        total_in += int(inv.get("input_tokens") or 0)
        total_cache += int(inv.get("cache_read_tokens") or 0)
        total_out += int(inv.get("output_tokens") or 0)
        models_seen.update(inv.get("observed_models") or [])
        sec = inv.get("security_audit") or {}
        tool_calls_total += int(sec.get("tool_calls_count") or 0)

        rounds_meta.append(
            {
                "round": r_idx,
                "conversation_id": inv.get("conversation_id"),
                "status": inv.get("status"),
                "ok": inv.get("ok"),
                "latency_seconds": inv.get("latency_seconds"),
                "security_audit": sec,
                "error": inv.get("error"),
            }
        )
        if not inv.get("ok"):
            terminated_reason = inv.get("error") or inv.get("status")
            break

        drained = host.drain_pending_requests()
        rounds_meta[-1]["drained_requests"] = [r.get("request_id") or r.get("file") for r in drained]
        if host.lab.agent_cutoff == step_cutoff:
            finished = True
            break
        if r_idx == max_rounds:
            break

    return {
        "ok": finished and terminated_reason is None,
        "finished": finished,
        "terminated_reason": terminated_reason,
        "cutoff_ms": step_cutoff,
        "latency_seconds": round(time.monotonic() - t0, 3),
        "rounds": rounds_meta,
        "observed_models": sorted(models_seen),
        "input_tokens": total_in,
        "cache_read_tokens": total_cache,
        "output_tokens": total_out,
        "tool_calls": tool_calls_total,
        "covered_symbols": sorted(host.lab.covered),
        "turn_requests": host.turn_request_count,
    }


def run_synthetic_task3_verification() -> Dict[str, Any]:
    """Task 3: live multi-step file-exchange + permission/timeout verification on synthetic bars."""
    ctx = ensure_role_b_context()
    # Backup real inputs/part_a intact; stage replay_exchange inside ctx.workspace_dir cleanly
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        start = int(datetime(2026, 9, 1, 13, 30, tzinfo=timezone.utc).timestamp() * 1000)
        manifest = []
        for sym, trigger in (("AAA", True), ("BBB", False), ("EEE", False)):
            rows = []
            for i in range(16):
                if trigger and i == 15:
                    rows.append(dict(t=start + i * STEP, o=9.9, h=11.0, l=9.85, c=10.8, v=300))
                elif trigger and i == 14:
                    rows.append(dict(t=start + i * STEP, o=10.5, h=10.6, l=9.9, c=10.0, v=100))
                else:
                    rows.append(dict(t=start + i * STEP, o=10.0, h=10.2, l=9.9, c=10.1, v=100))
            fp = tmp_path / f"{sym}.json"
            fp.write_text(json.dumps(dict(symbol=sym, source="synthetic task3 fixture", sessions=[dict(start=start, end=start + 16 * STEP)], rows=rows)))
            manifest.append(dict(market="US", symbol=sym, path=str(fp), sha256=hashlib.sha256(fp.read_bytes()).hexdigest()))

        cutoff = start + 16 * STEP
        lab = Lab(manifest, cutoff, tmp_path / "synth_task3.jsonl", event_mode=True, discovery_mode=True)
        host = ReplayFileExchangeHost(lab, ctx, session_id="TASK3_SYNTH", max_requests_per_turn=32)

        # Clear any stale synthetic exchange files inside workspace
        unlock_inputs_for_staging(ctx.inputs_dir)
        for d in (host.requests_dir, host.ack_dir, host.responses_dir, host.charts_dir):
            if d.exists():
                for f in d.iterdir():
                    if f.is_file():
                        f.unlink()

        ctrl = RoleBController(max_calls=6, timeout_seconds=300, requested_model="pro", project_id=ROLE_B_PROJECT_ID, workspace_dir=ctx.workspace_dir)
        wk = _run_exchange_wakeup(ctrl, host, "t3_synth_01", "Task 3 Synthetic Exchange", cutoff, max_rounds=3)

        # Deterministic host-level checks on live synthetic host: unauthorized op + stale cutoff rejection
        atomic_write_json(
            host.requests_dir / "t3_bad_op.json",
            {
                "request_id": "t3_bad_op",
                "cutoff_ms": cutoff,
                "actions": [
                    {"op": "advance"},
                    {"op": "get_chart", "symbol": "US:ZZZ", "frame": 15, "limit": 10},
                ],
            },
        )
        atomic_write_json(
            host.requests_dir / "t3_stale_cut.json",
            {"request_id": "t3_stale_cut", "cutoff_ms": cutoff - STEP, "actions": [{"op": "get_events"}]},
        )
        host.stage_step_state(reset_turn_counter=True)
        bad_drained = host.drain_pending_requests()
        bad_results = {(row.get("request_id") or Path(row.get("file", "")).stem): row for row in bad_drained}

        # Live timeout recovery verification against RoleBController (1s timeout leaves lab state intact)
        snapshot_before_timeout = {"cutoff": lab.cutoff, "portfolio": lab.portfolio.snapshot()}
        timeout_ctrl = RoleBController(max_calls=2, timeout_seconds=1, requested_model="pro", project_id=ROLE_B_PROJECT_ID, workspace_dir=ctx.workspace_dir)
        timeout_inv = timeout_ctrl.invoke_once(
            "t3_timeout_01",
            "Task 3 Timeout Check",
            f"Read `{host.in_dir / 'step_state.json'}` and write a thorough 10-paragraph analysis of every file under `{ctx.inputs_dir}`.",
        )
        try:
            if timeout_inv.get("conversation_id"):
                timeout_ctrl.archive_conversation(timeout_inv["conversation_id"])
        except Exception:
            pass
        snapshot_after_timeout = {"cutoff": lab.cutoff, "portfolio": lab.portfolio.snapshot()}
        timeout_recovery_ok = (not timeout_inv.get("ok")) and (snapshot_before_timeout == snapshot_after_timeout)

        # Clean up temporary synthetic exchange directories so Role B workspace stays spotless for Part B
        unlock_inputs_for_staging(ctx.inputs_dir)
        for d in (host.requests_dir, host.ack_dir, host.responses_dir, host.charts_dir):
            if d.exists():
                for f in d.iterdir():
                    if f.is_file():
                        f.unlink()
        if (host.in_dir / "step_state.json").exists():
            (host.in_dir / "step_state.json").unlink()
        from core.role_b_isolation import lock_inputs_readonly
        lock_inputs_readonly(ctx.inputs_dir)

        report = {
            "schema": "tradinglab.task3_file_exchange_live_smoke.v1",
            "verified_at_utc": datetime.now(timezone.utc).isoformat(),
            "live_multistep_wakeup": wk,
            "independent_unshortlisted_tested": "US:EEE" in wk["covered_symbols"],
            "unauthorized_request_rejection": {
                "bad_op_rejected": "Unauthorized or unknown Role B operation" in str(bad_results.get("t3_bad_op", {}).get("results", [{}])[0].get("error", "")),
                "unknown_symbol_rejected": "Unknown or unavailable symbol" in str(bad_results.get("t3_bad_op", {}).get("results", [{}, {}])[1].get("error", "")),
                "stale_cutoff_rejected": "Stale or mismatched cutoff_ms=" in str(bad_results.get("t3_stale_cut", {}).get("error", "")),
            },
            "timeout_recovery": {
                "ok": timeout_recovery_ok,
                "invocation_status": timeout_inv.get("status"),
                "error": timeout_inv.get("error"),
            },
        }
        (ctx.pilot_root / "task3_live_smoke.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        return report


def run_part_a() -> Dict[str, Any]:
    """Task 4 Part A: execute Role B on the 6 blinded unseen cases A01-CASE-01..06."""
    ctx = ensure_role_b_context()
    manifest_path = ctx.inputs_dir / "part_a/manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    sealed_key_path = ctx.owner_sealed_dir / "part_a_sealed_key.json"
    valid_rules = load_valid_rule_ids()

    ctrl = RoleBController(
        max_calls=len(manifest["cases"]),
        timeout_seconds=360,
        requested_model="pro",
        project_id=ROLE_B_PROJECT_ID,
        workspace_dir=ctx.workspace_dir,
    )

    telemetry_rows: List[Dict[str, Any]] = []
    for item in manifest["cases"]:
        cid = item["case_id"]
        case_json = ctx.inputs_dir / item["case_file"]
        charts_dir = ctx.inputs_dir / "part_a/charts"
        chart_paths = [str(charts_dir / fn) for fn in sorted(item["charts"].values())]
        sub_file = ctx.submissions_dir / f"{cid}_decision.json"
        if sub_file.exists():
            sub_file.unlink()

        prompt = (
            "You are TradingLab Role B applying Ahmed Abu Abdullah's V1 trading methodology.\n"
            f"STRICT ISOLATION: Read ONLY inside `{ctx.workspace_dir}`. Write ONLY to `{sub_file}`. Do NOT call `BypassSandbox=true`, `invoke_subagent`, or access non-workspace paths.\n\n"
            f"Case ID: `{cid}`\n"
            f"Blinded observations JSON: `{case_json}`\n"
            f"Blinded chart PNGs: {json.dumps(chart_paths)}\n"
            f"Read-only methodology docs: `{ctx.inputs_dir / 'methodology/CANDLES_VOLUME_RULES.md'}` and `{ctx.inputs_dir / 'methodology/COURSE_RULE_REGISTRY_V08.json'}`.\n\n"
            "Instructions:\n"
            "1. Inspect BOTH the blinded JSON observations AND the PNG chart images via `read_file`.\n"
            "2. Independently identify buyer/seller zones, HTF trend, completed intraday patterns, stop % (`mother_high` & `confirm_close`), opposing evidence, and whether evidence is sufficient (`ABSTAIN` if insufficient HTF bars or unresolved extreme width ambiguity, `NO_TRADE` if disqualifier/trap, `ENTER` only if fully qualified).\n"
            "3. Cite ONLY actual observed evidence_ids (`BZ-*`, `SZ-*`, `PAT-FAKEY-1`, `VOL-*`, `MKT-OBS`) and valid registry `rule_id`s; write `explanation_ar` strictly in Arabic (>=60% Arabic letters).\n"
            f"4. Write ONE valid JSON object to `{sub_file}` matching required fields `{json.dumps(AI_OUTPUT_SCHEMA['required_fields'])}`:\n"
            "{\n"
            '  "verified_observations": {"htf_structure": str, "buyer_zone_id": "BZ-1"|null, "seller_zone_id": "SZ-1"|null, "pattern_id": "PAT-FAKEY-1"|null, "volume_assessment": str},\n'
            '  "methodological_interpretation": {"htf_context_summary": str, "zone_quality_assessment": str, "pattern_context_assessment": str},\n'
            '  "mandatory_rule_evaluation": [{"rule_id": str, "status": "MET"|"NOT_MET"|"INSUFFICIENT"|"NA", "evidence_ids": [str], "basis": str}],\n'
            '  "opposing_evidence": [{"kind": str, "evidence_ids": [str], "detail": str}],\n'
            '  "disqualifying_conditions": [{"code": str, "severity": "BLOCKING"|"WARNING", "detail": str}],\n'
            '  "contradiction_check": {"has_contradiction": false|true, "notes": str},\n'
            '  "decision": "ENTER"|"NO_TRADE"|"ABSTAIN",\n'
            '  "supporting_evidence_ids": [str],\n'
            '  "supporting_rule_ids": [str],\n'
            '  "proposed_levels": {"entry": float|null, "stop": float|null, "target": float|null},\n'
            '  "explanation_ar": "شرح واضح باللغة العربية وفق منهجية أبو عبدالله"\n'
            "}\n"
            f"Reply ONLY with `{{\"case_id\": \"{cid}\", \"submitted\": true}}`."
        )

        inv = ctrl.invoke_once(f"PARTA_{cid}", f"Pilot A01 {cid}", prompt)
        try:
            if inv.get("conversation_id"):
                ctrl.archive_conversation(inv["conversation_id"])
        except Exception:
            pass

        # Inject operational telemetry into a separate metadata map (never tamper with raw AI fields)
        if sub_file.is_file():
            try:
                obj = json.loads(sub_file.read_text(encoding="utf-8"))
                if isinstance(obj, dict):
                    obj["operational_telemetry"] = {
                        "conversation_id": inv.get("conversation_id"),
                        "requested_model": inv.get("requested_model"),
                        "observed_model": (inv.get("observed_models") or [None])[0],
                        "observed_models": inv.get("observed_models", []),
                        "silent_fallback_detected": inv.get("silent_fallback_detected", False),
                        "latency_seconds": inv.get("latency_seconds"),
                        "input_tokens": inv.get("input_tokens", 0),
                        "cache_read_tokens": inv.get("cache_read_tokens", 0),
                        "output_tokens": inv.get("output_tokens", 0),
                        "tool_calls": (inv.get("security_audit") or {}).get("tool_calls_count", 0),
                        "security_passed": (inv.get("security_audit") or {}).get("security_passed", False),
                        "status": inv.get("status"),
                    }
                    atomic_write_json(sub_file, obj)
            except Exception:
                pass
        telemetry_rows.append({"case_id": cid, "invocation": inv})

    scorecard = validate_and_score_part_a(sealed_key_path, ctx.submissions_dir, valid_rules)
    full_out = {
        "schema": "tradinglab.pilot_a01_part_a_results.v1",
        "executed_at_utc": datetime.now(timezone.utc).isoformat(),
        "scorecard": scorecard,
        "invocations": telemetry_rows,
    }
    (ctx.owner_sealed_dir / "part_a_results.json").write_text(json.dumps(full_out, ensure_ascii=False, indent=2), encoding="utf-8")
    return full_out


def _assemble_part_b_results(ctx: Any, sealed_b: Dict[str, Any]) -> Dict[str, Any]:
    reports: List[Dict[str, Any]] = []
    for s_meta in sealed_b["sessions"]:
        sid = s_meta["session_id"]
        res_file = ctx.owner_sealed_dir / "part_b_runs" / sid / "session_result.json"
        if res_file.is_file():
            reports.append(json.loads(res_file.read_text(encoding="utf-8")))
    out_b = {
        "schema": "tradinglab.pilot_a01_part_b_results.v1",
        "executed_at_utc": datetime.now(timezone.utc).isoformat(),
        "sessions": reports,
    }
    atomic_write_json(ctx.owner_sealed_dir / "part_b_results.json", out_b)
    return out_b


def run_part_b(target_session: Optional[str] = None) -> Dict[str, Any]:
    """Task 4 Part B: execute 3 causal replay sessions via ReplayFileExchangeHost."""
    ctx = ensure_role_b_context()
    sealed_b = json.loads((ctx.owner_sealed_dir / "part_b_sealed_summary.json").read_text(encoding="utf-8"))
    ctrl = RoleBController(
        max_calls=60,
        timeout_seconds=540,
        requested_model="pro",
        project_id=ROLE_B_PROJECT_ID,
        workspace_dir=ctx.workspace_dir,
    )

    for s_meta in sealed_b["sessions"]:
        sid = s_meta["session_id"]
        if target_session and sid != target_session:
            continue
        m_path = Path(s_meta["manifest_path"])
        manifest = json.loads(m_path.read_text(encoding="utf-8"))
        start_cut = int(s_meta["start_cutoff_ms"])
        end_cut = int(s_meta["end_cutoff_ms"])

        s_out_dir = ctx.owner_sealed_dir / "part_b_runs" / sid
        s_out_dir.mkdir(parents=True, exist_ok=True)
        journal_path = s_out_dir / "session_journal.jsonl"
        if journal_path.exists():
            journal_path.unlink()
        state_p = journal_path.with_suffix(".jsonl.state.json")
        if state_p.exists():
            state_p.unlink()

        lab = Lab(manifest, start_cut, journal_path, event_mode=True, discovery_mode=True)
        host = ReplayFileExchangeHost(lab, ctx, session_id=sid, max_requests_per_turn=32)

        # Clean exchange buffers cleanly before each session
        unlock_inputs_for_staging(ctx.inputs_dir)
        for d in (host.requests_dir, host.ack_dir, host.responses_dir, host.charts_dir):
            if d.exists():
                for f in d.iterdir():
                    if f.is_file():
                        f.unlink()

        wakeups: List[Dict[str, Any]] = []
        aborted = False
        abort_reason: Optional[str] = None
        bars_advanced = 0
        last_wake_ms: Optional[int] = None
        # Event-driven wakeups spaced across full 6h RTH session (~10:00, ~11:15, ~12:30, ~14:00, ~15:30 ET)
        max_wakeups = 5
        while lab.cutoff <= end_cut and not lab.halted:
            evs = lab.local_events()["events"]
            on_90m = (lab.cutoff % 5_400_000) == 0
            cooled_down = (last_wake_ms is None) or ((lab.cutoff - last_wake_ms) >= 3_600_000)
            is_close_window = (end_cut - lab.cutoff) == 1_800_000
            should_wake = (
                (bars_advanced == 0)
                or (cooled_down and (bool(evs) or on_90m))
                or (is_close_window and (last_wake_ms is None or (lab.cutoff - last_wake_ms) >= 1_800_000))
            )
            if should_wake and len(wakeups) < max_wakeups:
                wk = _run_exchange_wakeup(
                    ctrl,
                    host,
                    f"{sid}_step{bars_advanced}",
                    f"Pilot A01 {sid} S{bars_advanced}",
                    lab.cutoff,
                    max_rounds=2,
                )
                last_wake_ms = lab.cutoff
                wakeups.append(wk)
                if not wk["ok"] and wk.get("terminated_reason"):
                    aborted = True
                    abort_reason = wk["terminated_reason"]
                    break
            elif lab.event_mode:
                # Quiet bar skipped without model call
                if lab.screening()["requires_model"]:
                    # Advisory screening triggers if events fired beyond wakeup budget
                    pass
                else:
                    lab.action({"op": "local_done", "cutoff": lab.cutoff})

            if lab.cutoff >= end_cut:
                break
            adv = lab.action({"op": "advance"})
            if not adv.get("advanced"):
                break
            bars_advanced += 1
            host.step_index += 1

        # Cleanup replay_exchange files between sessions
        unlock_inputs_for_staging(ctx.inputs_dir)
        for d in (host.requests_dir, host.ack_dir, host.responses_dir, host.charts_dir):
            if d.exists():
                for f in d.iterdir():
                    if f.is_file():
                        f.unlink()
        if (host.in_dir / "step_state.json").exists():
            (host.in_dir / "step_state.json").unlink()
        from core.role_b_isolation import lock_inputs_readonly
        lock_inputs_readonly(ctx.inputs_dir)

        entries = lab._journal_entries()
        ind_disc = sorted(
            {
                sym
                for e in entries
                if e.get("action") == "agent_done"
                for sym in (e.get("details") or {}).get("independent_discoveries", [])
            }
        )
        proposals = [
            {"sha256": k, "symbol": v.get("symbol"), "status": v.get("status")}
            for k, v in lab.proposals.items()
        ]
        session_doc = {
            "session_id": sid,
            "replay_date_et": s_meta["replay_date_et"],
            "zero_qualified_control": s_meta["has_zero_qualified"],
            "internal_qualified_count": s_meta["internal_qualified_count"],
            "aborted": aborted,
            "abort_reason": abort_reason,
            "bars_advanced": bars_advanced,
            "wakeups_count": len(wakeups),
            "wakeups": wakeups,
            "proposals_submitted": len(proposals),
            "proposals": proposals,
            "independent_discoveries": ind_disc,
            "portfolio_final": lab.portfolio.snapshot(),
            "total_input_tokens": sum(w["input_tokens"] for w in wakeups),
            "total_cache_read_tokens": sum(w["cache_read_tokens"] for w in wakeups),
            "total_output_tokens": sum(w["output_tokens"] for w in wakeups),
        }
        atomic_write_json(s_out_dir / "session_result.json", session_doc)

    return _assemble_part_b_results(ctx, sealed_b)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify-synthetic", action="store_true")
    ap.add_argument("--run-part-a", action="store_true")
    ap.add_argument("--run-part-b", action="store_true")
    ap.add_argument("--session", default=None)
    args = ap.parse_args()

    summary: Dict[str, Any] = {}
    if args.verify_synthetic:
        summary["synthetic_task3"] = run_synthetic_task3_verification()
    if args.run_part_a:
        summary["part_a"] = run_part_a()
    if args.run_part_b:
        summary["part_b"] = run_part_b(target_session=args.session)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

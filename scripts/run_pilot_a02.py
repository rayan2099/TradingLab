#!/usr/bin/env python3
"""Controlled Pilot A02 runner (compact 1-turn packet + full-session Part B wakeup coverage, $0.00).

Preserves all A01 artifacts (`owner_sealed/`, `inputs/part_a/`, `submissions/A01-*`),
writes exclusively to `owner_sealed_a02/` and `submissions/a02_part_a/` + `a02_replay_exchange/`.
Reports raw vs gated decisions, complete token telemetry (including timeouts/aborts),
and independent AI investigation coverage separately from replay bar completion.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

REPO_ROOT = (Path.home() / "TradingLab_Master/01_Repository")
for _p in (str(REPO_ROOT), str(REPO_ROOT / "runtime"), str(REPO_ROOT / "practice"), str(REPO_ROOT / "terminal")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from core.ai_decision_provider import AI_OUTPUT_SCHEMA, format_ai_output_contract  # noqa: E402
from core.pilot_a01 import (  # noqa: E402
    ROLE_B_PROJECT_ID,
    RoleBController,
    evaluate_normalized_a02_diagnostic,
    load_valid_rule_ids,
    validate_and_score_part_a,
)
from core.role_b_file_exchange import ReplayFileExchangeHost, atomic_write_json  # noqa: E402
from core.role_b_isolation import ensure_role_b_context, lock_inputs_readonly, unlock_inputs_for_staging  # noqa: E402
from server import Lab  # noqa: E402

ET = ZoneInfo("America/New_York")

A02_PART_A_MAX_IN_CACHE = 2_100_000
A02_PART_A_MAX_OUT = 540_000
A02_PART_B_MAX_IN_CACHE_PER_SESSION = 3_600_000
A02_PART_B_MAX_OUT_PER_SESSION = 600_000


def _ensure_parent_writable(parent: Path, target_subdir: str) -> None:
    os.chmod(parent, 0o755)
    sub = parent / target_subdir
    unlock_inputs_for_staging(sub)
    sub.mkdir(parents=True, exist_ok=True)


def _seal_inputs_subdir(parent: Path, target_subdir: str) -> None:
    lock_inputs_readonly(parent / target_subdir)
    os.chmod(parent, 0o555)


def run_a02_pre_exam_checks(ctx: Any, owner_a02: Path) -> Dict[str, Any]:
    """Task 5 pre-flight verification before running any scored A02 inference."""
    in_a02 = ctx.inputs_dir / "a02_part_a"
    manifest = json.loads((in_a02 / "manifest.json").read_text(encoding="utf-8"))
    part_b_sum = json.loads((owner_a02 / "part_b_sealed_summary.json").read_text(encoding="utf-8"))
    # Ensure A01 artifacts remain intact and A02 inputs are strictly read-only & non-empty
    a01_intact = (ctx.owner_sealed_dir / "part_a_results.json").is_file() and (ctx.inputs_dir / "part_a/manifest.json").is_file()
    compact_doc = ctx.inputs_dir / "methodology/COMPACT_V1_KNOWLEDGE.md"
    if not compact_doc.is_file():
        os.chmod(ctx.inputs_dir, 0o755)
        unlock_inputs_for_staging(ctx.inputs_dir / "methodology")
        (ctx.inputs_dir / "methodology").mkdir(parents=True, exist_ok=True)
        compact_doc.write_bytes((REPO_ROOT / "docs/COMPACT_V1_KNOWLEDGE.md").read_bytes())
        lock_inputs_readonly(ctx.inputs_dir / "methodology")
        os.chmod(ctx.inputs_dir, 0o555)

    all_ro = all(not os.access(in_a02 / item["case_file"], os.W_OK) for item in manifest["cases"])
    discs_total = 0
    for s in part_b_sum["sessions"]:
        mp = json.loads(Path(s["manifest_path"]).read_text(encoding="utf-8"))
        discs_total += sum(int(x.get("discontinuities", 0)) for x in mp)

    return {
        "a01_artifacts_intact": a01_intact,
        "a02_part_a_count": len(manifest["cases"]),
        "a02_part_b_sessions": len(part_b_sum["sessions"]),
        "inputs_read_only_verified": all_ro,
        "compact_knowledge_staged": compact_doc.is_file(),
        "part_b_discontinuities_explicitly_tracked": discs_total,
        "role_b_project_id": ROLE_B_PROJECT_ID,
        "enforceable_budgets": {
            "part_a_max_input_plus_cache": A02_PART_A_MAX_IN_CACHE,
            "part_a_max_output": A02_PART_A_MAX_OUT,
            "part_b_session_max_input_plus_cache": A02_PART_B_MAX_IN_CACHE_PER_SESSION,
            "part_b_session_max_output": A02_PART_B_MAX_OUT_PER_SESSION,
        },
    }


def run_a02_part_a() -> Dict[str, Any]:
    """Execute compact single-turn Role B evaluation on the 6 fresh A02 Part A cases."""
    ctx = ensure_role_b_context()
    owner_a02 = ctx.pilot_root / "owner_sealed_a02"
    in_a02 = ctx.inputs_dir / "a02_part_a"
    sub_a02 = ctx.submissions_dir / "a02_part_a"
    sub_a02.mkdir(parents=True, exist_ok=True)

    precheck = run_a02_pre_exam_checks(ctx, owner_a02)
    manifest = json.loads((in_a02 / "manifest.json").read_text(encoding="utf-8"))
    sealed_key_path = owner_a02 / "part_a_sealed_key.json"
    valid_rules = load_valid_rule_ids()
    compact_doc = ctx.inputs_dir / "methodology/COMPACT_V1_KNOWLEDGE.md"

    ctrl = RoleBController(
        max_calls=len(manifest["cases"]),
        timeout_seconds=120,
        requested_model="pro",
        project_id=ROLE_B_PROJECT_ID,
        workspace_dir=ctx.workspace_dir,
        max_input_plus_cache_tokens=A02_PART_A_MAX_IN_CACHE,
        max_output_tokens=A02_PART_A_MAX_OUT,
    )

    telemetry_rows: List[Dict[str, Any]] = []
    for item in manifest["cases"]:
        cid = item["case_id"]
        case_json = in_a02 / item["case_file"]
        charts_dir = in_a02 / "charts"
        chart_paths = [str(charts_dir / fn) for fn in sorted(item["charts"].values())]
        sub_file = sub_a02 / f"{cid}_decision.json"
        if sub_file.exists():
            sub_file.unlink()

        prompt = (
            "You are TradingLab Role B applying Abu Abdullah's V1 methodology.\n"
            f"STRICT ISOLATION: Read ONLY inside `{ctx.workspace_dir}`. Write ONLY `{sub_file}`. Do NOT call `run_command`, `BypassSandbox=true`, or `invoke_subagent`.\n\n"
            "EFFICIENCY & COMPETENCE DIRECTIVE:\n"
            f"1. Read ONLY `{compact_doc}` (<=3 KB corrective V1 rules — DO NOT read `CANDLES_VOLUME_RULES.md` or `COURSE_RULE_REGISTRY_V08.json`), `{case_json}` (includes `relevant_rules_digest`), and the PNGs `{json.dumps(chart_paths)}` via `read_file`.\n"
            "2. Apply the corrective calibration: distinguish `ABSTAIN` (insufficient HTF/LTF history or clean extreme >8% ambiguity with no hard disqualifier) from `NO_TRADE` (hard disqualifier), accept valid broken-high setups cleanly without inventing extra volume/margin rejections, and verify post-`broken_at` pattern-candle zone location.\n"
            "3. Cite ONLY observed `evidence_ids` and valid registry `rule_id`s; write `explanation_ar` strictly in Arabic (>=60% Arabic letters).\n"
            f"4. Write ONE valid JSON file directly with `write_file` to `{sub_file}` matching required keys `{json.dumps(AI_OUTPUT_SCHEMA['required_fields'])}` and this exact nested schema:\n"
            f"{format_ai_output_contract()}\n"
            f"Reply ONLY with `{{\"case_id\": \"{cid}\", \"submitted\": true}}`."
        )

        try:
            inv = ctrl.invoke_once(f"A02_PARTA_{cid}", f"Pilot A02 {cid}", prompt)
        except RuntimeError as exc:
            inv = {
                "ok": False,
                "status": "budget_exhausted",
                "error": str(exc),
                "latency_seconds": 0.0,
                "input_tokens": 0,
                "cache_read_tokens": 0,
                "output_tokens": 0,
                "security_audit": {"security_passed": True, "violations": [], "tool_calls_count": 0},
            }

        try:
            if inv.get("conversation_id"):
                ctrl.archive_conversation(inv["conversation_id"])
        except Exception:
            pass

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

    scorecard = validate_and_score_part_a(sealed_key_path, sub_a02, valid_rules)
    full_out = {
        "schema": "tradinglab.pilot_a02_part_a_results.v1",
        "executed_at_utc": datetime.now(timezone.utc).isoformat(),
        "pre_exam_gate_audit": precheck,
        "budget_ledger": ctrl.budget_remaining(),
        "scorecard": scorecard,
        "invocations": telemetry_rows,
    }
    atomic_write_json(owner_a02 / "part_a_results.json", full_out)
    return full_out


def _run_compact_wakeup(
    ctrl: RoleBController,
    host: ReplayFileExchangeHost,
    dedup_key: str,
    title: str,
    step_cutoff: int,
    compact_doc: Path,
    max_rounds: int = 2,
) -> Dict[str, Any]:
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

        if r_idx == 1:
            round_note = (
                "- `step_state.json` ALREADY contains `pre_staged_charts` (up to 4 PNGs + bars), `relevant_rules_digest`, `working_memory`, and `universe` discontinuities.\n"
                "- Prefer finishing in THIS SINGLE TURN: read `COMPACT_V1_KNOWLEDGE.md`, `step_state.json`, and the `pre_staged_charts` PNGs via `read_file`, then write ONE request JSON containing `submit_analysis` for all `screening_advisory.candidates` (plus any investigated symbol) and `finish_step` (`cutoff: "
                + str(step_cutoff)
                + '`), and reply `{"round_status": "step_submitted"}`.\n'
                '- ONLY if you explicitly need to inspect an unshortlisted `universe` symbol\'s charts (max `<= 4` `get_chart` calls), write `get_chart` WITHOUT `finish_step` and reply `{"round_status": "awaiting_host_responses"}`.'
            )
        else:
            round_note = (
                f"- FINAL round: read `responses/{dedup_key}_r1.json` + newly rendered PNGs, then write `{req_file}` with `submit_analysis` for evaluated symbols + `finish_step` (`cutoff: {step_cutoff}`), and reply "
                '`{"round_status": "step_submitted"}`.'
            )

        prompt = (
            "You are TradingLab Role B inside strict isolated workspace:\n"
            f"{host.ctx.workspace_dir}\n"
            f"ISOLATION: Read ONLY inside workspace (`read_file`). Write ONLY `{req_file}`. Do NOT call `run_command`, `BypassSandbox=true`, or `invoke_subagent`.\n\n"
            f"Step state: `{state_path}` | Rules: `{compact_doc}` (DO NOT read 69KB `CANDLES_VOLUME_RULES.md`, `PRE_TRADE_DECISION_PROTOCOL.md`, or prior steps).\n"
            f"Cutoff ms: `{step_cutoff}` | Required request_id: `{req_id}`.\n"
            "Request JSON schema MUST be exact:\n"
            '{"request_id": "...", "cutoff_ms": <int>, "actions": [{"op": "submit_analysis", "symbol": "US:SYM", "cutoff": <int>, "decision": "wait|reject|candidate|abstain", "note": "...", "levels": []}, {"op": "finish_step", "cutoff": <int>}]}\n'
            + round_note
        )

        try:
            inv = ctrl.invoke_once(f"{dedup_key}_r{r_idx}", f"{title} R{r_idx}", prompt)
        except RuntimeError as exc:
            inv = {
                "ok": False,
                "status": "budget_exhausted",
                "error": str(exc),
                "latency_seconds": 0.0,
                "input_tokens": 0,
                "cache_read_tokens": 0,
                "output_tokens": 0,
                "security_audit": {"security_passed": True, "violations": [], "tool_calls_count": 0},
            }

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
                "input_tokens": inv.get("input_tokens", 0),
                "cache_read_tokens": inv.get("cache_read_tokens", 0),
                "output_tokens": inv.get("output_tokens", 0),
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


def _hour_bucket(cutoff_ms: int) -> int:
    dt = datetime.fromtimestamp(cutoff_ms / 1000.0, tz=ET)
    # 0 for 10:00 open; buckets 1..6 for hours 10..15
    if dt.hour == 10 and dt.minute == 0:
        return 0
    return max(1, min(6, dt.hour - 9))


def run_a02_part_b(target_session: Optional[str] = None) -> Dict[str, Any]:
    """Execute A02 Part B causal sessions with uniform full-session wakeup coverage."""
    ctx = ensure_role_b_context()
    owner_a02 = ctx.pilot_root / "owner_sealed_a02"
    sealed_b = json.loads((owner_a02 / "part_b_sealed_summary.json").read_text(encoding="utf-8"))
    compact_doc = ctx.inputs_dir / "methodology/COMPACT_V1_KNOWLEDGE.md"

    for s_meta in sealed_b["sessions"]:
        sid = s_meta["session_id"]
        if target_session and sid != target_session:
            continue
        m_path = Path(s_meta["manifest_path"])
        manifest = json.loads(m_path.read_text(encoding="utf-8"))
        start_cut = int(s_meta["start_cutoff_ms"])
        end_cut = int(s_meta["end_cutoff_ms"])

        s_out_dir = owner_a02 / "part_b_runs" / sid
        s_out_dir.mkdir(parents=True, exist_ok=True)
        journal_path = s_out_dir / "session_journal.jsonl"
        for p in (journal_path, journal_path.with_suffix(".jsonl.state.json")):
            if p.exists():
                p.unlink()

        ctrl = RoleBController(
            max_calls=20,
            timeout_seconds=240,
            requested_model="pro",
            project_id=ROLE_B_PROJECT_ID,
            workspace_dir=ctx.workspace_dir,
            max_input_plus_cache_tokens=A02_PART_B_MAX_IN_CACHE_PER_SESSION,
            max_output_tokens=A02_PART_B_MAX_OUT_PER_SESSION,
        )

        lab = Lab(manifest, start_cut, journal_path, event_mode=True, discovery_mode=True)
        host = ReplayFileExchangeHost(
            lab,
            ctx,
            session_id=f"A02_{sid}",
            max_requests_per_turn=10,
            max_charts_per_request=4,
            pre_stage_candidates=True,
            manifest=manifest,
            exchange_name="a02_replay_exchange",
        )

        _ensure_parent_writable(ctx.inputs_dir, "a02_replay_exchange")
        for d in (host.requests_dir, host.ack_dir, host.responses_dir, host.charts_dir):
            if d.exists():
                for f in d.iterdir():
                    if f.is_file():
                        f.unlink()

        wakeups: List[Dict[str, Any]] = []
        woke_buckets: set[int] = set()
        last_wake_ms: Optional[int] = None
        event_bars_total = 0
        bars_advanced = 0
        aborted = False
        abort_reason: Optional[str] = None
        max_wakeups = 12

        while lab.cutoff <= end_cut and not lab.halted:
            evs = lab.local_events()["events"]
            if evs:
                event_bars_total += 1
            scr = lab.screening() if lab.event_mode else {"raw_candidates": []}
            has_cand = bool(scr.get("raw_candidates"))
            bkt = _hour_bucket(lab.cutoff)
            dt_et = datetime.fromtimestamp(lab.cutoff / 1000.0, tz=ET)
            on_15m = (dt_et.minute % 15) == 0
            on_hour_or_close = (dt_et.minute == 0) or (dt_et.hour == 15 and dt_et.minute == 45)
            cooled_30m = (last_wake_ms is None) or ((lab.cutoff - last_wake_ms) >= 1_800_000)

            # Uniform full-session coverage: open, hourly scans through 15:45 ET,
            # plus 15m-aligned screening candidates (>=30m spacing, up to max_wakeups=12).
            should_wake = (
                (bars_advanced == 0)
                or on_hour_or_close
                or (on_15m and has_cand and cooled_30m and len(wakeups) < (max_wakeups - 2))
            )
            if should_wake and len(wakeups) < max_wakeups:
                woke_buckets.add(bkt)
                last_wake_ms = lab.cutoff
                # Keep only active step charts/responses to prevent multi-step file clutter
                _ensure_parent_writable(ctx.inputs_dir, "a02_replay_exchange")
                for d in (host.responses_dir, host.charts_dir):
                    if d.exists():
                        for f in d.iterdir():
                            if f.is_file():
                                f.unlink()
                _seal_inputs_subdir(ctx.inputs_dir, "a02_replay_exchange")
                wk = _run_compact_wakeup(
                    ctrl,
                    host,
                    f"a02_{sid}_s{bars_advanced}",
                    f"Pilot A02 {sid} S{bars_advanced}",
                    lab.cutoff,
                    compact_doc,
                    max_rounds=2,
                )
                wakeups.append(wk)
                if not wk["ok"] and wk.get("terminated_reason"):
                    aborted = True
                    abort_reason = wk["terminated_reason"]
                    break
            elif lab.event_mode and not lab.screening()["requires_model"]:
                lab.action({"op": "local_done", "cutoff": lab.cutoff})

            if lab.cutoff >= end_cut:
                break
            adv = lab.action({"op": "advance"})
            if not adv.get("advanced"):
                break
            bars_advanced += 1
            host.step_index += 1

        # Cleanup a02_replay_exchange files cleanly
        _ensure_parent_writable(ctx.inputs_dir, "a02_replay_exchange")
        for d in (host.requests_dir, host.ack_dir, host.responses_dir, host.charts_dir):
            if d.exists():
                for f in d.iterdir():
                    if f.is_file():
                        f.unlink()
        if (host.in_dir / "step_state.json").exists():
            (host.in_dir / "step_state.json").unlink()
        _seal_inputs_subdir(ctx.inputs_dir, "a02_replay_exchange")

        qual_cuts = list(s_meta.get("internal_qualified_cutoffs") or [])
        woke_cuts = {w["cutoff_ms"] for w in wakeups if w.get("finished")}
        investigated_qual = sum(1 for c in qual_cuts if any(abs(wc - c) <= 900_000 for wc in woke_cuts))
        uninvestigated_qual = len(qual_cuts) - investigated_qual

        entries = lab._journal_entries()
        ind_disc = sorted(
            {
                sym
                for e in entries
                if e.get("action") == "agent_done"
                for sym in (e.get("details") or {}).get("independent_discoveries", [])
            }
        )
        proposals = [{"sha256": k, "symbol": v.get("symbol"), "status": v.get("status")} for k, v in lab.proposals.items()]

        session_doc = {
            "session_id": sid,
            "replay_date_et": s_meta["replay_date_et"],
            "zero_qualified_control": s_meta["has_zero_qualified"],
            "internal_qualified_count": s_meta["internal_qualified_count"],
            "aborted": aborted,
            "abort_reason": abort_reason,
            "replay_completion": {
                "bars_advanced": bars_advanced,
                "replay_completed_to_close": (not aborted) and (lab.cutoff >= end_cut),
            },
            "ai_coverage": {
                "wakeups_count": len(wakeups),
                "wakeups_finished": sum(1 for w in wakeups if w.get("finished")),
                "hourly_buckets_covered": sorted(woke_buckets),
                "hourly_bucket_coverage_ratio": round(len(woke_buckets) / 7.0, 4),
                "event_bars_total": event_bars_total,
                "internal_qualified_investigated": investigated_qual,
                "internal_qualified_uninvestigated": uninvestigated_qual,
            },
            "budget_ledger": ctrl.budget_remaining(),
            "wakeups": wakeups,
            "proposals_submitted": len(proposals),
            "proposals": proposals,
            "independent_discoveries": ind_disc,
            "portfolio_final": lab.portfolio.snapshot(),
            "total_input_tokens": ctrl.total_input_tokens,
            "total_cache_read_tokens": ctrl.total_cache_read_tokens,
            "total_output_tokens": ctrl.total_output_tokens,
        }
        atomic_write_json(s_out_dir / "session_result.json", session_doc)

    # Assemble all completed sessions
    reports = []
    for s_meta in sealed_b["sessions"]:
        rf = owner_a02 / "part_b_runs" / s_meta["session_id"] / "session_result.json"
        if rf.is_file():
            reports.append(json.loads(rf.read_text(encoding="utf-8")))
    out_b = {
        "schema": "tradinglab.pilot_a02_part_b_results.v1",
        "executed_at_utc": datetime.now(timezone.utc).isoformat(),
        "sessions": reports,
    }
    atomic_write_json(owner_a02 / "part_b_results.json", out_b)
    return out_b


def score_existing_a02_part_a() -> Dict[str, Any]:
    """Score existing A02 Part A submission files without re-invoking Role B."""
    ctx = ensure_role_b_context()
    owner_a02 = ctx.pilot_root / "owner_sealed_a02"
    in_a02 = ctx.inputs_dir / "a02_part_a"
    sub_a02 = ctx.submissions_dir / "a02_part_a"
    precheck = run_a02_pre_exam_checks(ctx, owner_a02)
    valid_rules = load_valid_rule_ids()
    scorecard = validate_and_score_part_a(owner_a02 / "part_a_sealed_key.json", sub_a02, valid_rules)
    full_out = {
        "schema": "tradinglab.pilot_a02_part_a_results.v1",
        "executed_at_utc": datetime.now(timezone.utc).isoformat(),
        "pre_exam_gate_audit": precheck,
        "scorecard": scorecard,
    }
    atomic_write_json(owner_a02 / "part_a_results.json", full_out)
    return full_out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-part-a", action="store_true")
    ap.add_argument("--score-part-a", action="store_true")
    ap.add_argument("--diagnostic-normalized-a02", action="store_true")
    ap.add_argument("--run-part-b", action="store_true")
    ap.add_argument("--session", default=None)
    args = ap.parse_args()

    out: Dict[str, Any] = {}
    if args.run_part_a:
        out["part_a"] = run_a02_part_a()
    elif args.score_part_a:
        out["part_a"] = score_existing_a02_part_a()
    elif args.diagnostic_normalized_a02:
        ctx = ensure_role_b_context()
        owner_a02 = ctx.pilot_root / "owner_sealed_a02"
        out["normalized_diagnostic_a02"] = evaluate_normalized_a02_diagnostic(
            owner_a02 / "part_a_sealed_key.json",
            ctx.submissions_dir / "a02_part_a",
        )
    if args.run_part_b:
        out["part_b"] = run_a02_part_b(target_session=args.session)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

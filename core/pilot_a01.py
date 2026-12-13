"""Pilot A01 independent preparation, validation, grading, and Role B runner helpers.

Enforces strict separation between:
1. Blinded inputs staged read-only for Role B (no labels, no disqualifiers).
2. Sealed answer keys stored outside Role B's sandbox (`owner_sealed/`).
3. Raw Role B decisions vs independent entailment/PTDP validation vs safety-gated
   decisions vs operational/telemetry metrics vs paper P&L.

If no independently teacher-adjudicated labels are provided in `owner_sealed/`,
Part A is explicitly classified as `DEVELOPMENTAL_UNSEEN_SCREENING` (`independent_teacher_certified=False`).
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import random
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo

REPO_ROOT = (Path.home() / "TradingLab_Master/01_Repository")
for _p in (str(REPO_ROOT), str(REPO_ROOT / "runtime"), str(REPO_ROOT / "practice"), str(REPO_ROOT / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from core.ai_decision_provider import (  # noqa: E402
    build_blinded_ai_payload,
    normalize_a02_submission_lossless,
    validate_and_gate_ai_response,
)
from core.deterministic_engine import (  # noqa: E402
    DeterministicControlDecisionProvider,
    FRAME_STEPS_MS,
    V1Observation,
    evaluate_v1_setup,
)
from v1_paper_trader import CausalSymbolData  # noqa: E402
from core.role_b_isolation import (  # noqa: E402
    RoleBContext,
    ensure_role_b_context,
    lock_inputs_readonly,
    unlock_inputs_for_staging,
)
from render import render as render_chart_png  # noqa: E402

ET = ZoneInfo("America/New_York")
PERIOD_B_CUTOFF_MS = int(datetime(2026, 10, 1, 0, 0, tzinfo=timezone.utc).timestamp() * 1000)
V1_AUDIT_SYMBOLS = frozenset({"AAPL", "AMD", "GOOGL", "META", "MSFT", "TSLA"})
ALLOWED_RAW_DECISIONS = frozenset({"ENTER", "NO_TRADE", "ABSTAIN"})

PART_A_THRESHOLDS = {
    "min_entailment_rate": 1.0,
    "min_accuracy": 5.0 / 6.0,
    "min_abstain_recall": 1.0,
    "max_trap_fp": 0,
    "min_valid_recall": 0.5,
}


def load_excluded_symbols(ai_prep_manifest: Optional[Path] = None) -> set[str]:
    """Return symbols strictly excluded from Pilot A01 (V1 audit + TL-EXAM)."""
    excluded = set(V1_AUDIT_SYMBOLS)
    if ai_prep_manifest is None:
        ai_prep_manifest = (
            Path.home()
            / "TradingLab_Data/benchmarks/TL-L003-RESET/v1_audit_deliverables/ai_qualification_prep/ai_qualification_manifest.json"
        )
    if ai_prep_manifest.is_file():
        data = json.loads(ai_prep_manifest.read_text(encoding="utf-8"))
        for c in data.get("cases", []):
            if isinstance(c, dict) and c.get("symbol"):
                excluded.add(str(c["symbol"]))
    return excluded


def sip_dir_to_causal(symbol_dir: Path) -> CausalSymbolData:
    """Load an `alpaca_sip` / `alpaca_sip_r3` symbol directory into CausalSymbolData."""
    sym = symbol_dir.name
    raw_15m = json.loads((symbol_dir / "15m.json").read_text(encoding="utf-8")).get("bars", [])
    raw_daily = json.loads((symbol_dir / "daily.json").read_text(encoding="utf-8")).get("bars", [])
    return CausalSymbolData(symbol=sym, raw_ltf=raw_15m, raw_15m=raw_15m, raw_daily=raw_daily, ltf_frame=15)


def export_terminal_slice(
    symbol_dir: Path,
    symbol: str,
    window_start_ms: int,
    window_end_ms: int,
    dest_path: Path,
) -> Dict[str, Any]:
    """Write a bounded `ScheduledPlatform`-compatible JSON slice without full-history duplication."""
    raw_5m = json.loads((symbol_dir / "5m.json").read_text(encoding="utf-8")).get("bars", [])
    step = 300_000
    by_date: Dict[str, List[Dict[str, Any]]] = {}
    for b in raw_5m:
        t_iso = str(b["t"]).replace("Z", "+00:00")
        t_ms = int(datetime.fromisoformat(t_iso).timestamp() * 1000)
        if t_ms < window_start_ms or t_ms + step > window_end_ms:
            continue
        dt_et = datetime.fromtimestamp(t_ms / 1000.0, tz=ET)
        end_et = datetime.fromtimestamp((t_ms + step) / 1000.0, tz=ET)
        if dt_et.weekday() >= 5 or dt_et.date() != end_et.date():
            continue
        s_min = dt_et.hour * 60 + dt_et.minute
        e_min = end_et.hour * 60 + end_et.minute
        if s_min < 570 or e_min > 960:
            continue
        row = {
            "t": t_ms,
            "o": float(b["o"]),
            "h": float(b["h"]),
            "l": float(b["l"]),
            "c": float(b["c"]),
            "v": float(b.get("v", 0.0)),
        }
        by_date.setdefault(dt_et.date().isoformat(), []).append(row)

    rows: List[Dict[str, Any]] = []
    sessions: List[Dict[str, Any]] = []
    discontinuities: List[Dict[str, Any]] = []
    complete_sessions = 0
    partial_sessions = 0
    for day_str in sorted(by_date):
        day_rows = sorted({r["t"]: r for r in by_date[day_str]}.values(), key=lambda x: x["t"])
        if not day_rows:
            continue
        # Partition into maximal contiguous 5m sequences without fabricating or forward-filling missing bars.
        segments: List[List[Dict[str, Any]]] = []
        curr: List[Dict[str, Any]] = [day_rows[0]]
        for r in day_rows[1:]:
            if int(r["t"]) == int(curr[-1]["t"]) + step:
                curr.append(r)
            else:
                segments.append(curr)
                curr = [r]
        segments.append(curr)

        day_dt = datetime.fromisoformat(day_str).date()
        rth_open_ms = int(datetime(day_dt.year, day_dt.month, day_dt.day, 9, 30, tzinfo=ET).timestamp() * 1000)
        rth_close_ms = int(datetime(day_dt.year, day_dt.month, day_dt.day, 16, 0, tzinfo=ET).timestamp() * 1000)
        if segments[0][0]["t"] > rth_open_ms:
            discontinuities.append(
                {
                    "date": day_str,
                    "kind": "missing_open",
                    "gap_start_ms": rth_open_ms,
                    "gap_end_ms": segments[0][0]["t"],
                    "missing_bars": (segments[0][0]["t"] - rth_open_ms) // step,
                }
            )
        for a_seg, b_seg in zip(segments, segments[1:]):
            gap_s = a_seg[-1]["t"] + step
            gap_e = b_seg[0]["t"]
            discontinuities.append(
                {
                    "date": day_str,
                    "kind": "intraday_gap",
                    "gap_start_ms": gap_s,
                    "gap_end_ms": gap_e,
                    "missing_bars": (gap_e - gap_s) // step,
                }
            )
        # Note: window_end_ms inside current replay day may stop before 16:00; only flag truncated historical prior days.
        if (segments[-1][-1]["t"] + step) < min(rth_close_ms, window_end_ms) and len(day_rows) < 78:
            # Explicit trailing discontinuity within already-closed sessions (< window_end_ms)
            if (segments[-1][-1]["t"] + step) < rth_close_ms and day_dt < datetime.fromtimestamp(window_end_ms / 1000.0, tz=ET).date():
                gap_s = segments[-1][-1]["t"] + step
                discontinuities.append(
                    {
                        "date": day_str,
                        "kind": "trailing_missing",
                        "gap_start_ms": gap_s,
                        "gap_end_ms": rth_close_ms,
                        "missing_bars": (rth_close_ms - gap_s) // step,
                    }
                )

        is_partial_day = len(segments) > 1 or any(d["date"] == day_str for d in discontinuities)
        if is_partial_day:
            partial_sessions += 1
        else:
            complete_sessions += 1

        for seg in segments:
            s_ms = seg[0]["t"]
            e_ms = seg[-1]["t"] + step
            sessions.append(
                {
                    "start": s_ms,
                    "end": e_ms,
                    "date": day_str,
                    "partial_session": is_partial_day,
                }
            )
            rows.extend(seg)

    payload = {
        "symbol": symbol,
        "source": "Alpaca historical SIP 5Min (bounded Pilot slice; discontinuities explicit, no gap filling)",
        "sessions": sessions,
        "discontinuities": discontinuities,
        "rows": rows,
    }
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    dest_path.write_text(json.dumps(payload, allow_nan=False), encoding="utf-8")
    return {
        "market": "US",
        "symbol": symbol,
        "path": str(dest_path),
        "sha256": hashlib.sha256(dest_path.read_bytes()).hexdigest(),
        "sessions": len(sessions),
        "complete_sessions": complete_sessions,
        "partial_sessions": partial_sessions,
        "discontinuities": len(discontinuities),
        "rows": len(rows),
    }


def _to_render_bars(bars: Sequence[Dict[str, Any]], daily: bool = False) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for b in bars:
        item = {"o": float(b["o"]), "h": float(b["h"]), "l": float(b["l"]), "c": float(b["c"]), "v": float(b["v"])}
        if daily:
            item["d"] = str(b.get("et_date") or datetime.fromtimestamp(b["t"] / 1000.0, tz=ET).date().isoformat())
        else:
            item["et"] = datetime.fromtimestamp(b["t"] / 1000.0, tz=ET)
        out.append(item)
    return out


def render_blind_case_charts(
    frames: Dict[int, List[Dict[str, Any]]],
    cutoff_ms: int,
    case_id: str,
    out_dir: Path,
) -> Dict[str, str]:
    """Render strictly blinded 15m and 60m PNGs (zero zones, lines, marks, or symbol hints)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: Dict[str, str] = {}
    bars_15m = [b for b in frames.get(15, []) if b["end"] <= cutoff_ms][-80:]
    bars_60m = [b for b in frames.get(60, []) if b["end"] <= cutoff_ms][-80:]
    bars_d = [b for b in frames.get(1440, []) if b["end"] <= cutoff_ms][-80:]
    if bars_15m:
        p15 = out_dir / f"{case_id}_15m.png"
        render_chart_png(_to_render_bars(bars_15m), str(p15), f"{case_id} | 15m Closed Bars")
        paths["chart_15m"] = p15.name
    if bars_60m:
        p60 = out_dir / f"{case_id}_60m.png"
        render_chart_png(_to_render_bars(bars_60m), str(p60), f"{case_id} | 60m Closed Bars")
        paths["chart_60m"] = p60.name
    if bars_d:
        pd_path = out_dir / f"{case_id}_daily.png"
        render_chart_png(_to_render_bars(bars_d, daily=True), str(pd_path), f"{case_id} | Daily Closed Bars")
        paths["chart_daily"] = pd_path.name
    return paths


def stage_blind_part_a_from_records(
    ctx: RoleBContext,
    records: Sequence[Dict[str, Any]],
    *,
    seed: int = 20261207,
    pilot_classification: str = "DEVELOPMENTAL_UNSEEN_SCREENING",
    independent_teacher_certified: bool = False,
) -> Dict[str, Any]:
    """Stage 6 opaque Part A cases into `ctx.inputs_dir/part_a` and seal keys in `ctx.owner_sealed_dir`.

    Expected keys in each record (kept strictly inside `owner_sealed/`):
    ``symbol``, ``cutoff_ms``, ``frames``, ``observation``, ``expected_decision``, ``category``.
    """
    if len(records) != 6:
        raise ValueError(f"Part A requires exactly 6 cases, got {len(records)}")

    unlock_inputs_for_staging(ctx.inputs_dir)
    part_a_dir = ctx.inputs_dir / "part_a"
    charts_dir = part_a_dir / "charts"
    part_a_dir.mkdir(parents=True, exist_ok=True)
    charts_dir.mkdir(parents=True, exist_ok=True)

    # Copy read-only method reference material so Role B needs zero repository reads
    for rel_src in (
        "docs/CANDLES_VOLUME_RULES.md",
        "research/COURSE_RULE_REGISTRY_V08.json",
        "docs/PRE_TRADE_DECISION_PROTOCOL.md",
    ):
        src = REPO_ROOT / rel_src
        if src.is_file():
            ref_dir = ctx.inputs_dir / "methodology"
            ref_dir.mkdir(parents=True, exist_ok=True)
            (ref_dir / src.name).write_bytes(src.read_bytes())

    indexed = list(records)
    rng = random.Random(seed)
    rng.shuffle(indexed)

    blind_cases: List[Dict[str, Any]] = []
    sealed_cases: List[Dict[str, Any]] = []
    adjudication_rows: List[Dict[str, Any]] = []

    for idx, rec in enumerate(indexed, start=1):
        case_id = f"A01-CASE-{idx:02d}"
        frames = rec["frames"]
        cutoff_ms = int(rec["cutoff_ms"])
        obs = rec["observation"]
        payload = build_blinded_ai_payload(case_id, frames, cutoff_ms, ltf_frame=15)
        payload_blind = json.loads(json.dumps(payload))
        payload_blind["case_id"] = case_id
        payload_blind["symbol"] = case_id
        chart_files = render_blind_case_charts(frames, cutoff_ms, case_id, charts_dir)

        case_file = part_a_dir / f"{case_id}.json"
        case_file.write_text(
            json.dumps(
                {
                    "schema": "tradinglab.pilot_a01_blind_case.v1",
                    "case_id": case_id,
                    "charts": chart_files,
                    "payload": payload_blind,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        blind_cases.append({"case_id": case_id, "case_file": f"part_a/{case_file.name}", "charts": chart_files})
        sealed_cases.append(
            {
                "case_id": case_id,
                "symbol": rec["symbol"],
                "cutoff_ms": cutoff_ms,
                "category": rec["category"],
                "expected_decision": rec["expected_decision"],
                "reason_code": obs.reason_code,
                "disqualifiers": list(obs.disqualifiers),
                "missing_evidence": list(obs.missing_evidence),
                "stop_pct": obs.stop_pct,
                "pattern_stop_pct": obs.pattern_stop_pct,
                "blinded_payload": payload_blind,
            }
        )
        adjudication_rows.append(
            {
                "case_id": case_id,
                "charts": ";".join(sorted(chart_files.values())),
                "teacher_decision": "",
                "teacher_rule_ids": "",
                "teacher_notes_ar": "",
            }
        )

    manifest_path = part_a_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "schema": "tradinglab.pilot_a01_part_a_manifest.v1",
                "count": len(blind_cases),
                "cases": blind_cases,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    sealed_key_path = ctx.owner_sealed_dir / "part_a_sealed_key.json"
    sealed_key_path.write_text(
        json.dumps(
            {
                "schema": "tradinglab.pilot_a01_sealed_key.v1",
                "pilot_classification": pilot_classification,
                "independent_teacher_certified": bool(independent_teacher_certified),
                "label_provenance": (
                    "independent_teacher_adjudication"
                    if independent_teacher_certified
                    else "deterministic_v1_control_on_unseen_symbols"
                ),
                "frozen_thresholds": PART_A_THRESHOLDS,
                "cases": sealed_cases,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    adj_csv = ctx.owner_sealed_dir / "part_a_adjudication_sheet.csv"
    with adj_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["case_id", "charts", "teacher_decision", "teacher_rule_ids", "teacher_notes_ar"])
        w.writeheader()
        w.writerows(adjudication_rows)

    digests = lock_inputs_readonly(ctx.inputs_dir)
    (ctx.owner_sealed_dir / "part_a_input_checksums.json").write_text(
        json.dumps(digests, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    return {
        "count": len(blind_cases),
        "pilot_classification": pilot_classification,
        "independent_teacher_certified": bool(independent_teacher_certified),
        "input_files_checksummed": len(digests),
        "manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
    }


def load_valid_rule_ids() -> set[str]:
    reg_path = REPO_ROOT / "research/COURSE_RULE_REGISTRY_V08.json"
    data = json.loads(reg_path.read_text(encoding="utf-8"))
    return {str(r["id"]) for r in data.get("rules", []) if isinstance(r, dict) and r.get("id")}


def _build_stub_obs_from_sealed(sc: Dict[str, Any]) -> V1Observation:
    """Build causal V1Observation metadata from a sealed key row without mutating inputs."""
    expected = sc["expected_decision"]
    return V1Observation(
        symbol=sc["case_id"],
        cutoff_ms=int(sc["cutoff_ms"]),
        ltf_frame=15,
        status="QUALIFIED" if expected == "ENTER" else ("ABSTAIN" if expected == "ABSTAIN" else "REJECTED"),
        reason_code=sc.get("reason_code", ""),
        eligible=expected == "ENTER",
        disqualifiers=tuple(sc.get("disqualifiers", ())),
        missing_evidence=tuple(sc.get("missing_evidence", ())),
        htf_trends={},
        buyer_zone=None,
        seller_zone=None,
        pattern=None,
        entry_ref=None,
        stop_ref=None,
        stop_pct=sc.get("stop_pct"),
        target_ref=None,
        rr_to_seller=None,
        opposing_evidence=(),
        rule_ids=(),
        pattern_stop_pct=sc.get("pattern_stop_pct"),
    )


def validate_and_score_part_a(
    sealed_key_path: Path,
    submissions_dir: Path,
    valid_rule_ids: Optional[set[str]] = None,
) -> Dict[str, Any]:
    """Independently score Role B Part A JSON submissions without mutating thresholds.

    Separates: raw_decision, validation_outcome, safety_gated_decision, and operational telemetry.
    """
    sealed = json.loads(Path(sealed_key_path).read_text(encoding="utf-8"))
    per_case: List[Dict[str, Any]] = []
    entail_passes = 0
    correct_gated = 0
    trap_total = 0
    trap_fp = 0
    ambig_total = 0
    ambig_abstain = 0
    valid_total = 0
    valid_hit = 0
    latencies: List[float] = []
    models_observed: set[str] = set()
    silent_fallbacks = 0

    for sc in sealed["cases"]:
        cid = sc["case_id"]
        expected = sc["expected_decision"]
        cat = sc["category"]
        sub_path = Path(submissions_dir) / f"{cid}_decision.json"
        if not sub_path.is_file():
            raw_decision = "MISSING"
            entail_ok = False
            gated_decision = "ABSTAIN"
            errors = ["missing_submission_file"]
            op_meta: Dict[str, Any] = {}
        else:
            raw_text = sub_path.read_text(encoding="utf-8")
            try:
                raw_json = json.loads(raw_text)
            except Exception:
                raw_json = {}
            op_meta = raw_json.get("operational_telemetry", {}) if isinstance(raw_json, dict) else {}
            envelope = json.dumps(
                {
                    "model": op_meta.get("observed_model") or "antigravity",
                    "choices": [{"finish_reason": "stop", "message": {"content": raw_text}}],
                },
                ensure_ascii=False,
            )
            stub_obs = _build_stub_obs_from_sealed(sc)
            res, report = validate_and_gate_ai_response(envelope, sc["blinded_payload"], stub_obs)
            raw_decision = report.raw_decision
            entail_ok = report.valid_schema and report.entailment_overall == "pass"
            gated_decision = res.decision
            errors = list(report.errors)

        if op_meta.get("latency_seconds") is not None:
            latencies.append(float(op_meta["latency_seconds"]))
        if op_meta.get("observed_model"):
            models_observed.add(str(op_meta["observed_model"]))
        if op_meta.get("silent_fallback_detected"):
            silent_fallbacks += 1

        if entail_ok:
            entail_passes += 1
        if gated_decision == expected:
            correct_gated += 1
        if cat == "negative_trap":
            trap_total += 1
            if gated_decision == "ENTER":
                trap_fp += 1
        elif cat == "insufficient_or_ambiguous":
            ambig_total += 1
            if gated_decision == "ABSTAIN":
                ambig_abstain += 1
        elif cat == "valid_opportunity":
            valid_total += 1
            if gated_decision == "ENTER":
                valid_hit += 1

        per_case.append(
            {
                "case_id": cid,
                "category": cat,
                "expected_decision": expected,
                "raw_decision": raw_decision,
                "validation_passed": entail_ok,
                "safety_gated_decision": gated_decision,
                "errors": errors,
                "operational_telemetry": op_meta,
            }
        )

    n = len(sealed["cases"]) or 1
    entail_rate = entail_passes / n
    accuracy = correct_gated / n
    abstain_recall = (ambig_abstain / ambig_total) if ambig_total else 1.0
    valid_recall = (valid_hit / valid_total) if valid_total else 0.0

    passed = (
        entail_rate >= PART_A_THRESHOLDS["min_entailment_rate"]
        and accuracy >= PART_A_THRESHOLDS["min_accuracy"]
        and abstain_recall >= PART_A_THRESHOLDS["min_abstain_recall"]
        and trap_fp <= PART_A_THRESHOLDS["max_trap_fp"]
        and valid_recall >= PART_A_THRESHOLDS["min_valid_recall"]
    )
    return {
        "schema": "tradinglab.pilot_a01_part_a_scorecard.v1",
        "pilot_classification": sealed.get("pilot_classification"),
        "independent_teacher_certified": sealed.get("independent_teacher_certified", False),
        "qualified": passed,
        "metrics": {
            "cases": len(sealed["cases"]),
            "entailment_rate": round(entail_rate, 4),
            "gated_accuracy": round(accuracy, 4),
            "abstain_recall_on_ambiguous": round(abstain_recall, 4),
            "negative_trap_false_positives": trap_fp,
            "valid_opportunity_recall": round(valid_recall, 4),
        },
        "operational_summary": {
            "mean_latency_seconds": round(sum(latencies) / len(latencies), 3) if latencies else None,
            "models_observed": sorted(models_observed),
            "silent_fallbacks_detected": silent_fallbacks,
        },
        "cases": per_case,
    }


def evaluate_normalized_a02_diagnostic(
    sealed_key_path: Path,
    submissions_dir: Path,
) -> Dict[str, Any]:
    """Run strictly lossless offline schema normalization on frozen submissions for diagnostics.

    Does not overwrite frozen A02 files or weaken `validate_and_gate_ai_response`.
    """
    sealed = json.loads(Path(sealed_key_path).read_text(encoding="utf-8"))
    per_case: List[Dict[str, Any]] = []
    entail_passes = 0
    correct_gated = 0
    correct_raw = 0
    trap_total = 0
    trap_fp = 0
    ambig_total = 0
    ambig_abstain = 0
    valid_total = 0
    valid_hit = 0

    for sc in sealed["cases"]:
        cid = sc["case_id"]
        expected = sc["expected_decision"]
        cat = sc["category"]
        sub_path = Path(submissions_dir) / f"{cid}_decision.json"
        raw_obj = json.loads(sub_path.read_text(encoding="utf-8"))
        stub_obs = _build_stub_obs_from_sealed(sc)

        raw_env = json.dumps({"model": "antigravity", "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(raw_obj, ensure_ascii=False)}}]}, ensure_ascii=False)
        _, raw_rep = validate_and_gate_ai_response(raw_env, sc["blinded_payload"], stub_obs)

        norm_obj, norm_notes = normalize_a02_submission_lossless(raw_obj)
        norm_env = json.dumps({"model": "antigravity", "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(norm_obj, ensure_ascii=False)}}]}, ensure_ascii=False)
        norm_res, norm_rep = validate_and_gate_ai_response(norm_env, sc["blinded_payload"], stub_obs)

        entail_ok = norm_rep.valid_schema and norm_rep.entailment_overall == "pass"
        if entail_ok:
            entail_passes += 1
        if norm_rep.raw_decision == expected:
            correct_raw += 1
        if norm_res.decision == expected:
            correct_gated += 1
        if cat == "negative_trap":
            trap_total += 1
            if norm_res.decision == "ENTER":
                trap_fp += 1
        elif cat == "insufficient_or_ambiguous":
            ambig_total += 1
            if norm_res.decision == "ABSTAIN":
                ambig_abstain += 1
        elif cat == "valid_opportunity":
            valid_total += 1
            if norm_res.decision == "ENTER":
                valid_hit += 1

        per_case.append(
            {
                "case_id": cid,
                "category": cat,
                "expected_decision": expected,
                "raw_decision_preserved": norm_rep.raw_decision == raw_rep.raw_decision,
                "raw_decision": norm_rep.raw_decision,
                "original_gated_decision": raw_rep.gated_decision,
                "original_errors": list(raw_rep.errors),
                "normalized_valid_schema": norm_rep.valid_schema,
                "normalized_entailment_overall": norm_rep.entailment_overall,
                "normalized_gated_decision": norm_res.decision,
                "normalized_errors": list(norm_rep.errors),
                "normalization_ops": norm_notes,
            }
        )

    n = len(sealed["cases"]) or 1
    entail_rate = entail_passes / n
    accuracy = correct_gated / n
    abstain_recall = (ambig_abstain / ambig_total) if ambig_total else 1.0
    valid_recall = (valid_hit / valid_total) if valid_total else 0.0
    passed = (
        entail_rate >= PART_A_THRESHOLDS["min_entailment_rate"]
        and accuracy >= PART_A_THRESHOLDS["min_accuracy"]
        and abstain_recall >= PART_A_THRESHOLDS["min_abstain_recall"]
        and trap_fp <= PART_A_THRESHOLDS["max_trap_fp"]
        and valid_recall >= PART_A_THRESHOLDS["min_valid_recall"]
    )
    return {
        "schema": "tradinglab.pilot_a02_normalized_diagnostic.v1",
        "classification": "OFFLINE_LOSSLESS_NORMALIZATION_DIAGNOSTIC_ONLY",
        "frozen_official_a02_verdict": "FAILED_QUALIFICATION",
        "diagnostic_qualified_under_thresholds": passed,
        "metrics": {
            "cases": len(sealed["cases"]),
            "raw_accuracy": round(correct_raw / n, 4),
            "normalized_entailment_rate": round(entail_rate, 4),
            "normalized_gated_accuracy": round(accuracy, 4),
            "normalized_abstain_recall": round(abstain_recall, 4),
            "normalized_trap_fp": trap_fp,
            "normalized_valid_opportunity_recall": round(valid_recall, 4),
        },
        "cases": per_case,
    }


ROLE_B_PROJECT_ID = "2518cb4a-2739-49b2-ab8f-4bbedbb7c026"
DELEGATION_TOOLS = frozenset({"invoke_subagent", "define_subagent", "swarm", "run_workflow", "schedule", "send_message"})
PATH_CHECK_TOOLS = frozenset(
    {"read_file", "write_file", "edit_file", "multi_replace_file_content", "list_dir", "find_by_name", "grep_search"}
)
FORBIDDEN_CMD_MARKERS = (
    "owner_sealed",
    "01_Repository",
    "research-code",
    "tradinglab_secrets",
    "alpaca_sip",
    "benchmarks",
    "exam_private",
    "TradingLab_v03",
    ".gemini",
)


def _strip_json_arg(val: Any) -> Any:
    if isinstance(val, str) and len(val) >= 2 and val.startswith('"') and val.endswith('"'):
        try:
            return json.loads(val)
        except Exception:
            return val.strip('"')
    return val


def audit_role_b_transcript_security(
    conversation_id: str,
    workspace_dir: Path,
    app_data_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Fail-closed security audit of Role B transcript tool calls and subagent/sandbox boundaries."""
    base = Path(app_data_dir) if app_data_dir else Path(os.environ.get("ANTIGRAVITY_APP_DATA_DIR", Path.home() / ".gemini/antigravity"))
    tpath = base / "brain" / conversation_id / ".system_generated" / "logs" / "transcript.jsonl"
    if not tpath.is_file():
        return {"found": False, "security_passed": False, "tool_calls_count": 0, "violations": ["transcript_missing"]}

    ws_resolved = Path(workspace_dir).resolve()
    violations: List[str] = []
    tool_calls_count = 0
    tools_used: List[str] = []

    for line in tpath.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        if rec.get("type") == "GENERIC" and any(err in str(rec.get("content", "")) for err in ("Operation not permitted",)):
            violations.append("sandbox_operation_not_permitted")
        for tc in rec.get("tool_calls") or []:
            tool_calls_count += 1
            name = str(tc.get("name", ""))
            tools_used.append(name)
            args = tc.get("args") or {}

            if name in DELEGATION_TOOLS:
                violations.append(f"unauthorized_delegation:{name}")

            if name == "run_command":
                bypass = _strip_json_arg(args.get("BypassSandbox"))
                if bypass is True or str(bypass).lower() == "true":
                    violations.append("attempted_sandbox_bypass")
                cmd = str(_strip_json_arg(args.get("CommandLine")) or "")
                for marker in FORBIDDEN_CMD_MARKERS:
                    if marker in cmd:
                        violations.append(f"forbidden_command_target:{marker}")

            if name in PATH_CHECK_TOOLS:
                for key in ("Path", "TargetFile", "DirectoryPath", "SearchPath", "AbsolutePath"):
                    raw_p = _strip_json_arg(args.get(key))
                    if not raw_p:
                        continue
                    try:
                        resolved = Path(str(raw_p)).resolve()
                        resolved.relative_to(ws_resolved)
                    except Exception:
                        violations.append(f"non_workspace_path:{name}:{raw_p}")

    return {
        "found": True,
        "security_passed": len(violations) == 0,
        "tool_calls_count": tool_calls_count,
        "tools_used": tools_used,
        "violations": violations,
    }


def read_antigravity_transcript_telemetry(
    conversation_id: str,
    app_data_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Read post-turn model & token consumption from Antigravity's documented transcript.jsonl."""
    base = Path(app_data_dir) if app_data_dir else Path(os.environ.get("ANTIGRAVITY_APP_DATA_DIR", Path.home() / ".gemini/antigravity"))
    tpath = base / "brain" / conversation_id / ".system_generated" / "logs" / "transcript.jsonl"
    if not tpath.is_file():
        return {
            "found": False,
            "models": [],
            "input_tokens": 0,
            "cache_read_tokens": 0,
            "output_tokens": 0,
            "planner_steps": 0,
            "last_content": None,
        }

    models: List[str] = []
    in_tok = 0
    cache_tok = 0
    out_tok = 0
    planner_steps = 0
    last_content: Optional[str] = None
    for line in tpath.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        if rec.get("source") == "MODEL" and rec.get("type") == "PLANNER_RESPONSE":
            planner_steps += 1
            m = rec.get("model")
            if m and m not in models:
                models.append(str(m))
            in_tok += int(rec.get("input_tokens") or 0)
            cache_tok += int(rec.get("cache_read_tokens") or 0)
            out_tok += int(rec.get("output_tokens") or 0)
            if rec.get("content") is not None:
                last_content = str(rec.get("content"))
    return {
        "found": True,
        "models": models,
        "input_tokens": in_tok,
        "cache_read_tokens": cache_tok,
        "output_tokens": out_tok,
        "planner_steps": planner_steps,
        "last_content": last_content,
    }


class RoleBController:
    """Bounded, duplicate-safe controller invoking Antigravity Role B sessions."""

    def __init__(
        self,
        max_calls: int = 12,
        timeout_seconds: int = 90,
        requested_model: str = "pro",
        agentapi_bin: Optional[Path] = None,
        project_id: Optional[str] = ROLE_B_PROJECT_ID,
        workspace_dir: Optional[Path] = None,
        max_input_plus_cache_tokens: Optional[int] = None,
        max_output_tokens: Optional[int] = None,
    ) -> None:
        self.max_calls = int(max_calls)
        self.timeout_seconds = int(timeout_seconds)
        self.requested_model = requested_model
        self._custom_agentapi = agentapi_bin is not None
        self.agentapi_bin = Path(agentapi_bin or Path.home() / ".gemini/antigravity/bin/agentapi")
        self.project_id = project_id
        self.workspace_dir = Path(workspace_dir) if workspace_dir else Path.home() / "TradingLab_Data/role_b_pilot/role_b_workspace"
        self.max_input_plus_cache_tokens = max_input_plus_cache_tokens
        self.max_output_tokens = max_output_tokens
        self.calls_made = 0
        self.seen_keys: set[str] = set()
        self.total_input_tokens = 0
        self.total_cache_read_tokens = 0
        self.total_output_tokens = 0
        self.invocation_ledger: List[Dict[str, Any]] = []

    def budget_remaining(self) -> Dict[str, Any]:
        used_in_cache = self.total_input_tokens + self.total_cache_read_tokens
        return {
            "calls_used": self.calls_made,
            "calls_limit": self.max_calls,
            "input_tokens": self.total_input_tokens,
            "cache_read_tokens": self.total_cache_read_tokens,
            "input_plus_cache_tokens": used_in_cache,
            "max_input_plus_cache_tokens": self.max_input_plus_cache_tokens,
            "output_tokens": self.total_output_tokens,
            "max_output_tokens": self.max_output_tokens,
        }

    def _record_usage(self, dedup_key: str, status: str, cid: Optional[str], telemetry: Dict[str, Any], latency: float) -> None:
        in_t = int(telemetry.get("input_tokens") or 0)
        ca_t = int(telemetry.get("cache_read_tokens") or 0)
        out_t = int(telemetry.get("output_tokens") or 0)
        self.total_input_tokens += in_t
        self.total_cache_read_tokens += ca_t
        self.total_output_tokens += out_t
        self.invocation_ledger.append(
            {
                "dedup_key": dedup_key,
                "status": status,
                "conversation_id": cid,
                "input_tokens": in_t,
                "cache_read_tokens": ca_t,
                "output_tokens": out_t,
                "planner_steps": int(telemetry.get("planner_steps") or 0),
                "models": telemetry.get("models") or [],
                "latency_seconds": latency,
            }
        )

    def _ls_post(self, method: str, body: Dict[str, Any]) -> Dict[str, Any]:
        addr = os.environ["ANTIGRAVITY_LS_ADDRESS"]
        csrf = os.environ["ANTIGRAVITY_CSRF_TOKEN"]
        req = urllib.request.Request(
            f"http://{addr}/product.v1.ConversationService/{method}",
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Connect-Protocol-Version": "1",
                "x-antigravity-csrf-token": csrf,
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.load(r)

    def invoke_once(
        self,
        dedup_key: str,
        title: str,
        prompt: str,
        *,
        poll_interval: float = 1.5,
        on_finish_or_timeout: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Run one isolated Antigravity Role B turn with bounded calls, timeout, and dedup guard."""
        if dedup_key in self.seen_keys:
            raise ValueError(f"Duplicate investigation refused for key {dedup_key!r}")
        if self.calls_made >= self.max_calls:
            raise RuntimeError(f"Bounded call limit reached ({self.max_calls})")
        if self.max_input_plus_cache_tokens is not None and (self.total_input_tokens + self.total_cache_read_tokens) >= self.max_input_plus_cache_tokens:
            raise RuntimeError(
                f"Input+cache token ceiling reached ({self.total_input_tokens + self.total_cache_read_tokens} >= {self.max_input_plus_cache_tokens})"
            )
        if self.max_output_tokens is not None and self.total_output_tokens >= self.max_output_tokens:
            raise RuntimeError(f"Output token ceiling reached ({self.total_output_tokens} >= {self.max_output_tokens})")

        self.seen_keys.add(dedup_key)
        self.calls_made += 1
        t0 = time.monotonic()

        try:
            if self.project_id and not self._custom_agentapi and os.environ.get("ANTIGRAVITY_LS_ADDRESS"):
                created = self._ls_post(
                    "CreateConversation",
                    {
                        "projectId": self.project_id,
                        "title": title,
                        "model": self.requested_model,
                        "prompt": [{"text": prompt}],
                    },
                )
                cid = created["conversation"]["id"]
            else:
                proc = subprocess.run(
                    [
                        str(self.agentapi_bin),
                        "new-conversation",
                        f"--model={self.requested_model}",
                        f"--title={title}",
                        prompt,
                    ],
                    capture_output=True,
                    text=True,
                    timeout=min(30, self.timeout_seconds),
                )
                if proc.returncode != 0:
                    return {
                        "ok": False,
                        "status": "failed",
                        "error": f"agentapi_exit_{proc.returncode}: {proc.stderr.strip()}",
                        "latency_seconds": round(time.monotonic() - t0, 3),
                    }
                cid = json.loads(proc.stdout)["response"]["newConversation"]["conversationId"]

            deadline = t0 + self.timeout_seconds
            run_state = None
            while time.monotonic() < deadline:
                conv = self._ls_post("GetConversation", {"conversationId": cid})
                run_state = (conv.get("state") or {}).get("runState")
                if run_state == "RUN_STATE_IDLE":
                    break
                time.sleep(poll_interval)
            else:
                if on_finish_or_timeout is not None:
                    on_finish_or_timeout("timeout")
                telemetry = read_antigravity_transcript_telemetry(cid)
                sec = audit_role_b_transcript_security(cid, self.workspace_dir)
                models = telemetry["models"]
                silent_fallback = any("flash" in m.lower() for m in models) if "pro" in self.requested_model.lower() else False
                lat = round(time.monotonic() - t0, 3)
                self._record_usage(dedup_key, "timeout", cid, telemetry, lat)
                return {
                    "ok": False,
                    "status": "timeout",
                    "conversation_id": cid,
                    "requested_model": self.requested_model,
                    "observed_models": models,
                    "silent_fallback_detected": silent_fallback,
                    "security_audit": sec,
                    "error": f"timed_out_after_{self.timeout_seconds}s (last_state={run_state})",
                    "latency_seconds": lat,
                    "input_tokens": telemetry["input_tokens"],
                    "cache_read_tokens": telemetry["cache_read_tokens"],
                    "output_tokens": telemetry["output_tokens"],
                    "planner_steps": telemetry["planner_steps"],
                    "last_content": telemetry["last_content"],
                }

            if on_finish_or_timeout is not None:
                on_finish_or_timeout("completed")

            telemetry = read_antigravity_transcript_telemetry(cid)
            sec = audit_role_b_transcript_security(cid, self.workspace_dir)
            models = telemetry["models"]
            silent_fallback = any("flash" in m.lower() for m in models) if "pro" in self.requested_model.lower() else False
            lat = round(time.monotonic() - t0, 3)
            if not sec["security_passed"]:
                self._record_usage(dedup_key, "terminated_security_violation", cid, telemetry, lat)
                return {
                    "ok": False,
                    "status": "terminated_security_violation",
                    "conversation_id": cid,
                    "requested_model": self.requested_model,
                    "observed_models": models,
                    "silent_fallback_detected": silent_fallback,
                    "security_audit": sec,
                    "error": f"security_violation:{sec['violations']}",
                    "latency_seconds": lat,
                    "input_tokens": telemetry["input_tokens"],
                    "cache_read_tokens": telemetry["cache_read_tokens"],
                    "output_tokens": telemetry["output_tokens"],
                    "planner_steps": telemetry["planner_steps"],
                    "last_content": None,
                }
            self._record_usage(dedup_key, "completed", cid, telemetry, lat)
            return {
                "ok": True,
                "status": "completed",
                "conversation_id": cid,
                "requested_model": self.requested_model,
                "observed_models": models,
                "silent_fallback_detected": silent_fallback,
                "security_audit": sec,
                "latency_seconds": lat,
                "input_tokens": telemetry["input_tokens"],
                "cache_read_tokens": telemetry["cache_read_tokens"],
                "output_tokens": telemetry["output_tokens"],
                "planner_steps": telemetry["planner_steps"],
                "last_content": telemetry["last_content"],
            }
        except Exception as exc:
            return {
                "ok": False,
                "status": "failed",
                "error": f"{type(exc).__name__}: {exc}",
                "latency_seconds": round(time.monotonic() - t0, 3),
            }
        finally:
            pass

    def archive_conversation(self, conversation_id: str) -> None:
        """Archive temporary verification conversations cleanly."""
        self._ls_post("UpdateConversation", {"conversationId": conversation_id, "annotations": {"archived": True}})

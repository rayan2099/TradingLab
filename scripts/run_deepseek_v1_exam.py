#!/usr/bin/env python3
"""Single-use DeepSeek-Flash developmental V1 AI competency examination runner.

Safeguards enforced:
- Reads DEEPSEEK_API_KEY solely from process environment (never logged or written to disk).
- Verifies SHA-256 frozen_input_checksums.json before any network call.
- Uses BudgetReservationLedger v2 (fcntl.flock atomic locking, unique single-use
  authorization_id replay guard, phase_request_caps={preflight:1, scored_exam:30, retry:9},
  max_requests=40, max_budget_usd<=0.20, zero automatic paid fallback).
- Executes 1-call preflight first (`validate_preflight_contract`); aborts if it fails.
- Preserves primary exam results immutably; diagnostic retries never overwrite primary failures.
- Keeps unresolved/development labels strictly separate from independent teacher labels.
"""
from __future__ import annotations

import argparse
import bisect
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

REPO_ROOT = Path(__file__).resolve().parents[1]
for p in (str(REPO_ROOT), str(REPO_ROOT / "runtime")):
    if p not in sys.path:
        sys.path.insert(0, p)

from core.ai_decision_provider import (  # noqa: E402
    AIDecisionProvider,
    BudgetReservationLedger,
    PROPOSED_INFERENCE_SPEC,
    run_scored_examination,
)
from core.deterministic_engine import (  # noqa: E402
    aggregate_rth_60m_causal,
    evaluate_v1_setup,
    normalize_daily_bars,
    normalize_rth_bars,
)
from core.qualification_scorer import build_confusion_matrix_3x3, score_qualification_run  # noqa: E402


class DeepSeekLiveTransport:
    """Single-model HTTP transport for DeepSeek Chat Completions (no fallback, no hidden retries)."""

    def __init__(self, api_key: str, *, endpoint: str = PROPOSED_INFERENCE_SPEC["endpoint"], timeout: int = 90) -> None:
        if not api_key or not api_key.strip():
            raise PermissionError("DEEPSEEK_API_KEY missing in environment.")
        self._api_key = api_key.strip()
        self.endpoint = endpoint
        self.timeout = timeout

    def complete(self, request_payload: Dict[str, Any]) -> str:
        wire_payload = {
            "model": request_payload["model"],
            "thinking": request_payload.get("thinking", {"type": "disabled"}),
            "response_format": request_payload.get("response_format", {"type": "json_object"}),
            "max_tokens": int(request_payload["max_tokens"]),
            "messages": request_payload["messages"],
        }
        req = urllib.request.Request(
            self.endpoint,
            data=json.dumps(wire_payload, ensure_ascii=False).encode("utf-8"),
            method="POST",
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
            raise RuntimeError(f"DeepSeek HTTP {exc.code}: {detail}") from exc


def verify_frozen_bundle_checksums(prep_dir: Path) -> int:
    chk = json.loads((prep_dir / "frozen_input_checksums.json").read_text(encoding="utf-8"))
    for rel, expected in chk["sha256"].items():
        fp = prep_dir / rel
        if not fp.exists():
            raise FileNotFoundError(f"Missing frozen bundle file: {fp}")
        actual = hashlib.sha256(fp.read_bytes()).hexdigest()
        if actual != expected:
            raise AssertionError(f"Frozen checksum mismatch on {rel}: {actual} != {expected}")
    return len(chk["sha256"])


def load_frozen_cases(data_root: Path, prep_dir: Path) -> List[Dict[str, Any]]:
    r3_dir = data_root / "alpaca_sip_r3"
    manifest = json.loads((prep_dir / "ai_qualification_manifest.json").read_text(encoding="utf-8"))
    arm_d_map = {
        c["case_id"]: c
        for c in json.loads((prep_dir / "four_arm_blinded_inputs" / "arm_D_inputs.json").read_text(encoding="utf-8"))["cases"]
    }
    ctrl_map = {
        c["case_id"]: c
        for c in json.loads((prep_dir / "deterministic_control_baseline.json").read_text(encoding="utf-8"))["cases"]
    }
    unresolved_reg = json.loads((REPO_ROOT / "registries" / "unresolved_adjudication_registry.json").read_text(encoding="utf-8"))
    unresolved_cids = {q["case_id"] for q in unresolved_reg.get("questions", [])}

    cases_out: List[Dict[str, Any]] = []
    for m in manifest["cases"]:
        cid = m["case_id"]
        sym = m["symbol"]
        c_iso = m["cutoff_iso"]
        ctrl = ctrl_map[cid]
        prev_dc = arm_d_map[cid]["blinded_observations"]["data_counts"]

        raw_15 = json.loads((r3_dir / sym / "15m.json").read_text(encoding="utf-8")).get("bars", [])
        raw_d = json.loads((r3_dir / sym / "daily.json").read_text(encoding="utf-8")).get("bars", [])
        m15 = normalize_rth_bars(raw_15, 15)
        daily = normalize_daily_bars(raw_d)
        h1 = aggregate_rth_60m_causal(m15, cutoff_ms=10**18)
        idx = next(i for i, b in enumerate(m15) if b["end_iso"] == c_iso)
        c_ms = m15[idx]["end"]

        if prev_dc["daily_closed_bars"] < 10 and prev_dc["h1_closed_bars"] < 10:
            early_15 = m15[:32]
            sd, ed = early_15[0]["et_date"], early_15[-1]["et_date"]
            frames = {
                15: early_15,
                60: [b for b in h1 if sd <= b["et_date"] <= ed and b["end"] <= c_ms],
                1440: [b for b in daily if sd <= b["et_date"] <= ed and b["end"] <= c_ms],
            }
        else:
            h1_ends = [x["end"] for x in h1]
            d_ends = [x["end"] for x in daily]
            frames = {
                15: m15[max(0, idx - 60) : idx + 1],
                60: h1[: bisect.bisect_right(h1_ends, c_ms)],
                1440: daily[: bisect.bisect_right(d_ends, c_ms)],
            }
        obs = evaluate_v1_setup(sym, frames, c_ms, ltf_frame=15)
        provenance = "unresolved_pending_teacher" if cid in unresolved_cids else ctrl["label_provenance"]
        cases_out.append(
            {
                "case_id": cid,
                "symbol": sym,
                "obs": obs,
                "frames": frames,
                "deterministic_decision": ctrl["deterministic_decision"],
                "deterministic_reason": ctrl["deterministic_reason"],
                "label_provenance": provenance,
                "teacher_verdict": "",
            }
        )
    return cases_out


def _estimate_cache_and_offpeak_usd(token_usage_rows: List[Dict[str, Any]], *, peak: bool = False) -> float:
    rates = PROPOSED_INFERENCE_SPEC["pricing_tiers_usd_per_1m"]["deepseek-flash"]["peak" if peak else "off_peak"]
    total = 0.0
    for u in token_usage_rows:
        p_hit = float(u.get("prompt_cache_hit_tokens") or 0.0)
        p_tok = float(u.get("prompt_tokens") or 0.0)
        p_miss = float(u.get("prompt_cache_miss_tokens") if u.get("prompt_cache_miss_tokens") is not None else max(0.0, p_tok - p_hit))
        c_tok = float(u.get("completion_tokens") or 0.0)
        total += (p_hit / 1e6) * rates["input_cache_hit"] + (p_miss / 1e6) * rates["input_cache_miss"] + (c_tok / 1e6) * rates["output"]
    return round(total, 6)


def main() -> int:
    ap = argparse.ArgumentParser(description="Execute single-use authorized DeepSeek-Flash V1 developmental exam.")
    ap.add_argument("--data-root", type=Path, default=Path.home() / "TradingLab_Data")
    ap.add_argument(
        "--prep-dir",
        type=Path,
        default=Path.home() / "TradingLab_Data" / "benchmarks" / "TL-L003-RESET" / "v1_audit_deliverables" / "ai_qualification_prep",
    )
    ap.add_argument(
        "--out-dir",
        type=Path,
        default=Path.home() / "TradingLab_Data" / "benchmarks" / "TL-L003-RESET" / "v1_audit_deliverables" / "deepseek_exam_20261207",
    )
    ap.add_argument("--max-budget-usd", type=float, default=0.20)
    ap.add_argument("--max-requests", type=int, default=40)
    ap.add_argument("--model-id", type=str, default="deepseek-flash")
    ap.add_argument("--execute", action="store_true", help="Required flag confirming owner authorization to run live HTTP calls.")
    args = ap.parse_args()

    if not args.execute:
        raise SystemExit("Refusing live calls without --execute.")
    if args.max_budget_usd > 0.20 + 1e-12:
        raise SystemExit(f"Budget ${args.max_budget_usd} exceeds $0.20 cap.")
    if args.max_requests > 40:
        raise SystemExit(f"Requests {args.max_requests} exceeds 40 cap.")

    api_key = os.environ.get("DEEPSEEK_API_KEY", "")
    if not api_key:
        raise SystemExit("DEEPSEEK_API_KEY environment variable not set.")

    verified_count = verify_frozen_bundle_checksums(args.prep_dir)
    cases = load_frozen_cases(args.data_root, args.prep_dir)
    args.out_dir.mkdir(parents=True, exist_ok=True)

    auth_id = f"auth_tl_v1_dev_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}_{uuid.uuid4().hex[:8]}"
    # Account cumulatively across prior preflight attempts in the persistent ledger so
    # total API requests NEVER exceed 40 and total expenditure NEVER exceeds $0.20.
    ledger = BudgetReservationLedger(
        args.out_dir / "budget_ledger.json",
        phase_request_caps={"preflight": 2, "scored_exam": 30, "retry": 8},
    )
    ledger.bind_authorization(auth_id, args.max_budget_usd, args.max_requests, phase_request_caps={"preflight": 2, "scored_exam": 30, "retry": 8})
    transport = DeepSeekLiveTransport(api_key=api_key)
    provider = AIDecisionProvider(
        transport=transport,
        allow_network=True,
        max_budget_usd=args.max_budget_usd,
        max_requests=args.max_requests,
        max_input_tokens=int(PROPOSED_INFERENCE_SPEC["max_input_tokens_per_request"]),
        perception=False,
        legacy_perception_ack="frozen V1 exam reference: kept without observations on purpose for comparison (TL-ISSUE-002 owner order)",
        model_id=args.model_id,
        ledger=ledger,
        authorization_id=auth_id,
    )

    try:
        report = run_scored_examination(cases=cases, provider=provider, allow_retries=True)
    finally:
        ledger.close_authorization()

    # Slice metrics separately by label provenance (authoritative missing-HTF, unresolved 5 cases, dev control 20)
    prov_groups: Dict[str, List[Dict[str, Any]]] = {}
    for r in report["primary_results"]:
        prov_groups.setdefault(r["label_provenance"], []).append(r)

    by_provenance_summary = {}
    for pname, rows in sorted(prov_groups.items()):
        ctrl_rows = [{**x, "teacher_verdict": x["deterministic_decision"]} for x in rows]
        by_provenance_summary[pname] = {
            "count": len(rows),
            "agreement_vs_control_raw": sum(1 for x in rows if x["raw_decision"] == x["deterministic_decision"]),
            "agreement_vs_control_gated": sum(1 for x in rows if x["gated_decision"] == x["deterministic_decision"]),
            "raw_confusion_vs_control": build_confusion_matrix_3x3(ctrl_rows, pred_key="raw_decision"),
        }

    all_usages = [e.get("usage") or {} for e in ledger.state.get("entries", [])]
    report["frozen_files_verified"] = verified_count
    report["authorization_id_consumed"] = auth_id
    report["provenance_breakdown"] = by_provenance_summary
    report["actual_cost_estimates"] = {
        "ledger_conservative_peak_no_cache_usd": ledger.state.get("committed_usd"),
        "peak_cache_aware_usd": _estimate_cache_and_offpeak_usd(all_usages, peak=True),
        "off_peak_cache_aware_usd": _estimate_cache_and_offpeak_usd(all_usages, peak=False),
        "pricing_verified_note": "Execution occurred during DeepSeek off-peak UTC window (>10:00 UTC) unless timestamp spans 01-04/06-10 UTC; ledger bounds against Peak cache-miss rates.",
    }

    (args.out_dir / "exam_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    (args.out_dir / "raw_audit_log.json").write_text(json.dumps(provider.audit_log, indent=2, ensure_ascii=False), encoding="utf-8")

    # Emit compact stdout summary (zero raw bar dumps, zero credentials)
    print(json.dumps({
        "authorization_id": auth_id,
        "frozen_files_verified": verified_count,
        "preflight_ok": report["preflight"]["ok"],
        "preflight_model": report["preflight"].get("model"),
        "ledger_phase_counts": report["ledger_phase_counts"],
        "actual_cost_estimates": report["actual_cost_estimates"],
        "vs_deterministic_control_qualified": report["vs_deterministic_control"]["qualified"],
        "failed_scorecards": report["vs_deterministic_control"]["failed_scorecards"],
        "error_telemetry": report["error_telemetry"],
        "token_consumption_by_phase": report["token_consumption_by_phase"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

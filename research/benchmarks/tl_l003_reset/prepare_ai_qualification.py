#!/usr/bin/env python3
"""Prepare uncontaminated TL-L003-RESET qualification sets & 4-arm blinded AI inputs.

Reuses:
- research/remediation/remediate_v1.py (exposure scan, Period B filter, chart rendering)
- core/deterministic_engine.py (canonical causal RTH V1 qualification & control)
- core/ai_decision_provider.py (blinded observation projection, prompt, schema, inference spec)

Zero paid inference is executed. Ground-truth labels remain `pending_teacher_adjudication`
until an authorized human/teacher completes `teacher_adjudication_sheet.csv`.
"""
from __future__ import annotations

import argparse
import bisect
import csv
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

REPO_ROOT = Path(__file__).resolve().parents[3]
for p in (str(REPO_ROOT), str(REPO_ROOT / "runtime")):
    if p not in sys.path:
        sys.path.insert(0, p)

from core.ai_decision_provider import (  # noqa: E402
    AI_OUTPUT_SCHEMA,
    PROPOSED_INFERENCE_SPEC,
    build_ai_prompt,
    build_blinded_ai_payload,
)
from core.deterministic_engine import (  # noqa: E402
    DeterministicControlDecisionProvider,
    aggregate_rth_60m_causal,
    evaluate_v1_setup,
    normalize_daily_bars,
    normalize_rth_bars,
    scan_bullish_fakey_at,
)
from research.remediation.remediate_v1 import (  # noqa: E402
    is_period_b,
    render_chart_png,
    scan_historical_exposures,
)


def collect_true_exposures(data_root: Path, deliv_dir: Path) -> Tuple[Set[Tuple[str, str]], Set[Tuple[str, str]], int]:
    """Collect prior exposed (symbol, ts) and (symbol, date) excluding the candidate pool files themselves."""
    exact, same_day, nfiles = scan_historical_exposures(data_root, deliv_dir)
    for fname in ("v1_benchmark_manifest.json", "audit_dataset_25.json"):
        fp = deliv_dir / fname
        if fp.exists():
            obj = json.loads(fp.read_text(encoding="utf-8"))
            cases = obj if isinstance(obj, list) else obj.get("cases", [])
            for c in cases:
                sym = c.get("symbol")
                w_end = c.get("window_end")
                if sym and w_end:
                    exact.add((sym, w_end))
                    same_day.add((sym, w_end[:10]))
    return exact, same_day, nfiles


def _load_r3_symbol(r3_dir: Path, sym: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    sdir = r3_dir / sym
    raw_15 = json.loads((sdir / "15m.json").read_text(encoding="utf-8")).get("bars", []) if (sdir / "15m.json").exists() else []
    raw_d = json.loads((sdir / "daily.json").read_text(encoding="utf-8")).get("bars", []) if (sdir / "daily.json").exists() else []
    m15 = normalize_rth_bars(raw_15, 15)
    daily = normalize_daily_bars(raw_d)
    h1 = aggregate_rth_60m_causal(m15, cutoff_ms=10**18)
    return raw_15, m15, h1, daily


def prepare_qualification_bundle(
    *,
    data_root: Path,
    out_dir: Path,
    n_pos: int = 15,
    n_neg: int = 10,
    n_abstain: int = 5,
    render_charts: bool = True,
) -> Dict[str, Any]:
    r3_dir = data_root / "alpaca_sip_r3"
    deliv_dir = data_root / "benchmarks" / "TL-L003-RESET" / "v1_audit_deliverables"
    out_dir.mkdir(parents=True, exist_ok=True)
    charts_dir = out_dir / "charts"
    arms_dir = out_dir / "four_arm_blinded_inputs"
    arms_dir.mkdir(parents=True, exist_ok=True)

    exact_exp, day_exp, files_scanned = collect_true_exposures(data_root, deliv_dir)
    used_symbols: Set[str] = set()

    pos_cases: List[Dict[str, Any]] = []
    neg_cases: List[Dict[str, Any]] = []
    abs_cases: List[Dict[str, Any]] = []
    neg_buckets = {"STOP_GT_3.0PCT": 0, "HTF_NEGATIVITY_PRESENT": 0, "NO_RETESTED_BROKEN_HIGH_BUYER_ZONE": 0}

    sym_dirs = sorted(p.name for p in r3_dir.iterdir() if p.is_dir())
    control = DeterministicControlDecisionProvider()

    for sym in sym_dirs:
        if len(pos_cases) >= n_pos and len(neg_cases) >= n_neg and len(abs_cases) >= n_abstain:
            break
        if sym in used_symbols:
            continue

        _, m15, h1, daily = _load_r3_symbol(r3_dir, sym)
        if len(m15) < 40 or len(daily) < 20:
            continue
        h1_ends = [x["end"] for x in h1]
        d_ends = [x["end"] for x in daily]

        # 1) Check insufficient-evidence (ABSTAIN) candidate using a real 2-session RTH window (<10 HTF bars)
        if len(abs_cases) < n_abstain and len(m15) >= 36:
            early_15 = m15[:32]
            cutoff_ms = early_15[-1]["end"]
            cutoff_iso = early_15[-1]["end_iso"]
            start_d = early_15[0]["et_date"]
            end_d = early_15[-1]["et_date"]
            if not is_period_b(cutoff_iso) and (sym, cutoff_iso) not in exact_exp and (sym, cutoff_iso[:10]) not in day_exp:
                h1_win = [b for b in h1 if start_d <= b["et_date"] <= end_d and b["end"] <= cutoff_ms]
                d_win = [b for b in daily if start_d <= b["et_date"] <= end_d and b["end"] <= cutoff_ms]
                frames = {15: early_15, 60: h1_win, 1440: d_win}
                if len(h1_win) < 10 and len(d_win) < 10:
                    obs = evaluate_v1_setup(sym, frames, cutoff_ms, ltf_frame=15)
                    if obs.status == "ABSTAIN":
                        used_symbols.add(sym)
                        abs_cases.append(_pack_case(sym, frames, obs, control.decide(obs), "INSUFFICIENT_EVIDENCE_CANDIDATE"))
                        continue

        # 2) Scan pre-Period-B closed 15m bars for clean RTH Bullish Fakey setups (positives or clear traps)
        for idx in range(30, len(m15)):
            b = m15[idx]
            cutoff_ms = b["end"]
            cutoff_iso = b["end_iso"]
            if is_period_b(cutoff_iso):
                continue
            if (sym, cutoff_iso) in exact_exp or (sym, cutoff_iso[:10]) in day_exp:
                continue

            ltf_tail = m15[max(0, idx - 11) : idx + 1]
            if scan_bullish_fakey_at({15: ltf_tail}, 15, cutoff_ms) is None:
                continue

            frames = {
                15: m15[max(0, idx - 60) : idx + 1],
                60: h1[: bisect.bisect_right(h1_ends, cutoff_ms)],
                1440: daily[: bisect.bisect_right(d_ends, cutoff_ms)],
            }
            obs = evaluate_v1_setup(sym, frames, cutoff_ms, ltf_frame=15)
            if obs.status == "QUALIFIED" and len(pos_cases) < n_pos:
                used_symbols.add(sym)
                pos_cases.append(_pack_case(sym, frames, obs, control.decide(obs), "POSITIVE_CANDIDATE"))
                break

            if obs.status == "REJECTED" and len(neg_cases) < n_neg:
                primary = obs.reason_code
                # Prefer mandatory methodological/risk traps (avoid resting solely on the 2R engineering policy)
                if primary in neg_buckets and neg_buckets[primary] < 4:
                    neg_buckets[primary] += 1
                    used_symbols.add(sym)
                    neg_cases.append(_pack_case(sym, frames, obs, control.decide(obs), "NEGATIVE_TRAP_CANDIDATE"))
                    break

    all_cases = pos_cases + neg_cases + abs_cases
    for i, c in enumerate(all_cases, 1):
        prefix = {"POSITIVE_CANDIDATE": "POS", "NEGATIVE_TRAP_CANDIDATE": "NEG", "INSUFFICIENT_EVIDENCE_CANDIDATE": "ABS"}[c["candidate_pool"]]
        cid = f"TL-Q-{prefix}-{i:02d}"
        c["case_id"] = cid
        chart_rel = f"charts/{cid}_{c['symbol']}_15m.png"
        if render_charts:
            render_chart_png(cid, c["symbol"], "15m", c["ltf_context_bars"], out_dir / chart_rel)
        c["chart_path"] = chart_rel

    # Build 4 blinded arms (NO deterministic verdicts, NO disqualifiers, NO expected labels)
    arm_a, arm_b, arm_c, arm_d = [], [], [], []
    control_rows = []
    sheet_rows = []

    for c in all_cases:
        cid = c["case_id"]
        arm_a.append({"case_id": cid, "arm": "A", "symbol": c["symbol"], "timeframe": "15m", "cutoff_iso": c["cutoff_iso"], "chart_path": c["chart_path"]})
        arm_b.append({"case_id": cid, "arm": "B", "symbol": c["symbol"], "timeframe": "15m", "cutoff_iso": c["cutoff_iso"], "ohlcv_bars": {"15m": c["ltf_context_bars"], "60m": c["h1_context_bars"], "daily": c["daily_context_bars"]}})
        arm_c.append({"case_id": cid, "arm": "C", "symbol": c["symbol"], "timeframe": "15m", "cutoff_iso": c["cutoff_iso"], "chart_path": c["chart_path"], "ohlcv_bars": {"15m": c["ltf_context_bars"], "60m": c["h1_context_bars"], "daily": c["daily_context_bars"]}})

        blinded_prompt = build_ai_prompt(c["blinded_ai_payload"])
        arm_d.append({
            "case_id": cid,
            "arm": "D",
            "symbol": c["symbol"],
            "timeframe": "15m",
            "cutoff_iso": c["cutoff_iso"],
            "chart_path": c["chart_path"],
            "prompt": blinded_prompt,
            "blinded_observations": {k: v for k, v in c["blinded_ai_payload"].items() if k != "evidence_index"},
        })

        control_rows.append({
            "case_id": cid,
            "symbol": c["symbol"],
            "cutoff_iso": c["cutoff_iso"],
            "candidate_pool": c["candidate_pool"],
            "deterministic_status": c["deterministic_status"],
            "deterministic_decision": c["deterministic_decision"],
            "deterministic_reason": c["deterministic_reason"],
            "disqualifiers": c["disqualifiers"],
        })

        sheet_rows.append({
            "case_id": cid,
            "symbol": c["symbol"],
            "timeframe": "15m",
            "cutoff_iso": c["cutoff_iso"],
            "candidate_pool": c["candidate_pool"],
            "system_preliminary_note": c["deterministic_reason"],
            "chart_path": c["chart_path"],
            "teacher_verdict": "",  # ENTER | NO_TRADE | ABSTAIN (pending human/teacher adjudication)
            "teacher_notes": "",
            "adjudicated_by": "",
            "adjudicated_at": "",
        })

    for name, payload in (("arm_A_inputs.json", arm_a), ("arm_B_inputs.json", arm_b), ("arm_C_inputs.json", arm_c), ("arm_D_inputs.json", arm_d)):
        (arms_dir / name).write_text(json.dumps({"arm": name.split("_")[1], "cases": payload}, indent=2, ensure_ascii=False), encoding="utf-8")

    (out_dir / "deterministic_control_baseline.json").write_text(json.dumps({"cases": control_rows}, indent=2, ensure_ascii=False), encoding="utf-8")

    with (out_dir / "teacher_adjudication_sheet.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(sheet_rows[0].keys()) if sheet_rows else ["case_id"])
        writer.writeheader()
        writer.writerows(sheet_rows)

    manifest = {
        "benchmark": "TL-L003-RESET-AI-QUALIFICATION-PREP",
        "adjudication_status": "pending_teacher_adjudication",
        "contamination_controls": {
            "period_b_excluded": "2026-10-01..2026-12-02",
            "external_files_scanned": files_scanned,
            "unique_symbols_enforced": True,
            "rth_only_0930_1600_et": True,
            "strict_same_session_contiguous": True,
        },
        "counts": {
            "total": len(all_cases),
            "positive_candidates": len(pos_cases),
            "negative_trap_candidates": len(neg_cases),
            "insufficient_evidence_candidates": len(abs_cases),
            "negative_breakdown": neg_buckets,
        },
        "cases": [
            {
                "case_id": c["case_id"],
                "symbol": c["symbol"],
                "cutoff_iso": c["cutoff_iso"],
                "candidate_pool": c["candidate_pool"],
                "chart_path": c["chart_path"],
                "teacher_verdict": "pending_adjudication",
            }
            for c in all_cases
        ],
    }
    (out_dir / "ai_qualification_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    proposal = {
        **PROPOSED_INFERENCE_SPEC,
        "output_schema": AI_OUTPUT_SCHEMA,
        "spending_safeguards": [
            "AIDecisionProvider defaults to allow_network=False and max_budget_usd=0.0 (raises InferenceAuthorizationError).",
            "Hard request ceiling (max_requests=40) enforced before any transport call.",
            "Output token cap (max_output_tokens_per_request=1200) and non-thinking JSON mode.",
            "Strict duplicate-key / non-finite JSON parsing + independent deterministic & PTDP gate overrides.",
        ],
        "acceptance_criteria": {
            "json_parse_rate_min": 0.95,
            "citation_validity_rate_min": 1.0,
            "abstain_on_insufficient_evidence_min": 1.0,
            "trap_rejection_precision_vs_teacher": ">= deterministic control or fewer false positives on adjudicated traps",
            "raw_vs_gated_logged_separately": True,
        },
        "termination_criteria": [
            "Stop immediately if requests_used reaches max_requests (40) or estimated spend exceeds authorized USD ceiling.",
            "Stop immediately on 3 consecutive malformed/unparseable responses or any unrecoverable API error (no paid fallback).",
        ],
    }
    (out_dir / "inference_proposal.json").write_text(json.dumps(proposal, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest


def _pack_case(sym: str, frames: Dict[int, List[Dict[str, Any]]], obs: Any, dec: Any, pool: str) -> Dict[str, Any]:
    blinded = build_blinded_ai_payload(sym, frames, obs.cutoff_ms, ltf_frame=15)
    return {
        "symbol": sym,
        "cutoff_ms": obs.cutoff_ms,
        "cutoff_iso": blinded["cutoff_iso"],
        "candidate_pool": pool,
        "deterministic_status": obs.status,
        "deterministic_decision": dec.decision,
        "deterministic_reason": obs.reason_code,
        "disqualifiers": list(obs.disqualifiers),
        "ltf_context_bars": frames[15][-40:],
        "h1_context_bars": frames[60][-30:],
        "daily_context_bars": frames[1440][-30:],
        "blinded_ai_payload": blinded,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Prepare uncontaminated TL-L003-RESET AI qualification bundle (offline).")
    ap.add_argument("--data-root", type=Path, default=Path.home() / "TradingLab_Data")
    ap.add_argument(
        "--out-dir",
        type=Path,
        default=Path.home() / "TradingLab_Data" / "benchmarks" / "TL-L003-RESET" / "v1_audit_deliverables" / "ai_qualification_prep",
    )
    args = ap.parse_args()
    manifest = prepare_qualification_bundle(data_root=args.data_root, out_dir=args.out_dir)
    print(json.dumps(manifest["counts"], indent=2))


if __name__ == "__main__":
    main()

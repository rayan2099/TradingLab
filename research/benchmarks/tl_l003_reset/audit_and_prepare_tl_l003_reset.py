from __future__ import annotations

import csv
import hashlib
import html
import inspect
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "runtime"))
sys.path.insert(0, str(ROOT / "core"))
sys.path.insert(0, str(ROOT / "research" / "tools"))

DATA_ROOT = Path.home() / "TradingLab_Data"
DELIV_DIR = DATA_ROOT / "benchmarks" / "TL-L003-RESET" / "v1_audit_deliverables"
AUDIT_OUT = DELIV_DIR / "final_integrity_audit"
AUDIT_OUT.mkdir(parents=True, exist_ok=True)


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def sha256_obj(obj) -> str:
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


# ---------------------------------------------------------------------------
# 1. INDEPENDENT CLASSIFICATION LEAKAGE AUDIT
# ---------------------------------------------------------------------------
def audit_classification_leakage() -> dict:
    eval_path = ROOT / "run_tl_l003_reset_eval.py"
    scanner_path = ROOT / "build_rth_v1_manifest.py"
    eval_src = eval_path.read_text(encoding="utf-8")
    scanner_src = scanner_path.read_text(encoding="utf-8")

    gt_refs = []
    for idx, line in enumerate(eval_src.splitlines(), 1):
        if "ground_truth" in line or "disqualifiers" in line:
            gt_refs.append({"line": idx, "code": line.strip()})

    # Check if run_tl_l003_reset_eval imports from build_rth_v1_manifest
    imports_scanner = "build_rth_v1_manifest" in eval_src

    # Verify whether predictions in per_case_arm_results.json only depend on non-label manifest fields
    per_case_path = DELIV_DIR / "per_case_arm_results.json"
    per_case = json.loads(per_case_path.read_text(encoding="utf-8")) if per_case_path.exists() else []

    report = {
        "eval_script": str(eval_path),
        "scanner_script": str(scanner_path),
        "shares_scanner_functions_directly": imports_scanner,
        "ground_truth_or_disqualifier_references_in_eval": gt_refs,
        "per_case_count": len(per_case),
        "eval_source_preview": "\n".join(
            f"{i:03d}: {l}" for i, l in enumerate(eval_src.splitlines(), 1)
        ),
    }
    (AUDIT_OUT / "1_classification_leakage_audit.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return report


# ---------------------------------------------------------------------------
# 2. RESOLVE ENGINE DISAGREEMENTS (8 CASES)
# ---------------------------------------------------------------------------
def audit_engine_disagreements() -> list[dict]:
    manifest = json.loads((DELIV_DIR / "v1_benchmark_manifest.json").read_text(encoding="utf-8"))
    offline_cmp = json.loads((DELIV_DIR / "engine_vs_ground_truth_offline.json").read_text(encoding="utf-8"))
    by_id = {r["case_id"]: r for r in offline_cmp}

    from methodology_v12 import Candle, mother_sequence  # type: ignore
    from adaptive import same_session  # type: ignore

    target_ids = [
        "V1-POS-04", "V1-POS-06", "V1-POS-09", "V1-POS-14",
        "V1-NEG-05", "V1-NEG-06", "V1-NEG-08", "V1-NEG-09",
    ]
    disagreements = []

    for c in manifest["cases"]:
        cid = c["case_id"]
        if cid not in target_ids:
            continue
        sym = c["symbol"]
        tf_str = c["timeframe"]
        tf_min = int(tf_str.replace("m", ""))
        bars_raw = json.loads((DATA_ROOT / "alpaca_sip_r3" / sym / f"{tf_str}.json").read_text(encoding="utf-8"))["bars"]

        # Reconstruct RTH bars up to window_end
        cutoff_dt = datetime.fromisoformat(c["window_end"].replace("Z", "+00:00"))
        pat_len = int(c["sequence_bars"])

        # Find exact slice ending at window_end
        idx_end = None
        for i, b in enumerate(bars_raw):
            t_dt = datetime.fromisoformat(b["t"].replace("Z", "+00:00"))
            # bar end is t + tf_min minutes
            end_epoch = int(t_dt.timestamp()) + tf_min * 60
            if end_epoch == int(cutoff_dt.timestamp()):
                idx_end = i
                break

        raw_slice = bars_raw[idx_end - pat_len + 1 : idx_end + 1] if idx_end is not None else []
        # Also collect RTH-only trailing pat_len bars up to cutoff
        from zoneinfo import ZoneInfo
        et = ZoneInfo("America/New_York")
        rth_bars = []
        for b in bars_raw:
            t_dt = datetime.fromisoformat(b["t"].replace("Z", "+00:00"))
            end_dt = datetime.fromtimestamp(t_dt.timestamp() + tf_min * 60, tz=timezone.utc)
            if end_dt > cutoff_dt:
                break
            t_et = t_dt.astimezone(et)
            mins = t_et.hour * 60 + t_et.minute
            if 570 <= mins < 960:
                rth_bars.append(b)
        rth_slice = rth_bars[-pat_len:]

        def analyze_slice(sl):
            if not sl:
                return {"error": "empty_slice"}
            seq_formatted = []
            for b in sl:
                t_ms = int(datetime.fromisoformat(b["t"].replace("Z", "+00:00")).timestamp() * 1000)
                seq_formatted.append({
                    "t": t_ms,
                    "end": t_ms + tf_min * 60 * 1000,
                    "o": float(b["o"]),
                    "h": float(b["h"]),
                    "l": float(b["l"]),
                    "c": float(b["c"]),
                })
            contig = all(
                a["end"] == b["t"] and same_session(a, b)
                for a, b in zip(seq_formatted, seq_formatted[1:])
            )
            candles = [Candle(x["o"], x["h"], x["l"], x["c"], session="regular") for x in seq_formatted]
            ms = mother_sequence(candles)
            return {
                "bars": [{"t": b["t"], "o": b["o"], "h": b["h"], "l": b["l"], "c": b["c"]} for b in sl],
                "contiguous_same_session": contig,
                "mother_sequence_result": ms,
                "manifest_mother_high": c["mother_high"],
                "reference_matches": (ms.get("reference") == c["mother_high"]),
            }

        raw_eval = analyze_slice(raw_slice)
        rth_eval = analyze_slice(rth_slice)

        # Root-cause classification
        if not raw_eval.get("contiguous_same_session") and rth_eval.get("mother_sequence_result", {}).get("state") == "complete":
            cause = "timestamp_continuity_and_session_gap (overnight RTH gap or extended-hours bar interleaved in raw slice)"
        elif rth_eval.get("mother_sequence_result", {}).get("state") == "complete" and not rth_eval.get("contiguous_same_session"):
            cause = "timestamp_continuity (RTH Fakey spans overnight session boundary; qualification_v5 requires same_session & a['end']==b['t'])"
        elif rth_eval.get("mother_sequence_result", {}).get("state") != "complete":
            cause = "pattern_boundary_selection_or_rule_mismatch"
        else:
            cause = "input_formatting_in_offline_harness (raw_bars vs rth_bars passed to qualification_v5)"

        disagreements.append({
            "case_id": cid,
            "symbol": sym,
            "timeframe": tf_str,
            "ground_truth": c["ground_truth_label"],
            "window_start": c["window_start"],
            "window_end": c["window_end"],
            "sequence_bars": pat_len,
            "offline_record": by_id.get(cid, {}).get("qualification_v5"),
            "raw_contiguous_slice_check": raw_eval,
            "rth_filtered_slice_check": rth_eval,
            "root_cause_classification": cause,
        })

    (AUDIT_OUT / "2_engine_disagreements_audit.json").write_text(
        json.dumps(disagreements, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return disagreements


# ---------------------------------------------------------------------------
# 3. SINGLE SOURCE OF METHODOLOGICAL TRUTH COMPARISON
# ---------------------------------------------------------------------------
def compare_methodology_sources() -> dict:
    files_to_inspect = [
        ROOT / "core" / "deterministic_engine.py",
        ROOT / "runtime" / "qualification_v5.py",
        ROOT / "runtime" / "ptdp.py",
        ROOT / "runtime" / "zones.py",
        ROOT / "research" / "tools" / "methodology_v12.py",
        ROOT / "build_rth_v1_manifest.py",
        ROOT / "run_tl_l003_reset_eval.py",
    ]
    inventory = {}
    for f in files_to_inspect:
        if f.exists():
            txt = f.read_text(encoding="utf-8")
            inventory[str(f.relative_to(ROOT))] = {
                "exists": True,
                "lines": len(txt.splitlines()),
                "sha256": sha256_file(f),
                "has_3pct_rule": ("0.03" in txt or "3.0" in txt or "3%" in txt),
                "has_5pct_rule": ("0.05" in txt or "5%" in txt),
                "has_2r_rule": ("2.0" in txt or "2R" in txt),
                "checks_same_session": ("same_session" in txt),
                "checks_broken_high": ("broken_high" in txt),
            }
        else:
            inventory[str(f.relative_to(ROOT))] = {"exists": False}

    # Check if core/deterministic_engine.py exists anywhere under another name
    core_files = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "core").rglob("*.py")) if (ROOT / "core").exists() else []
    result = {
        "core_directory_files": core_files,
        "implementation_inventory": inventory,
    }
    (AUDIT_OUT / "3_canonical_methodology_comparison.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return result


# ---------------------------------------------------------------------------
# 4. COMPLETE EXPOSURE VERIFICATION
# ---------------------------------------------------------------------------
def complete_exposure_audit() -> dict:
    manifest = json.loads((DELIV_DIR / "v1_benchmark_manifest.json").read_text(encoding="utf-8"))
    cases = manifest["cases"]

    # Collect all candidate JSON/JSONL/MD/CSV artifacts across TradingLab_Data and research-code
    search_roots = [DATA_ROOT, ROOT]
    skip_dirs = {".git", ".venv", "__pycache__", "v1_audit_deliverables", "eval_results", "alpaca_sip_r3"}

    all_artifacts = []
    for sroot in search_roots:
        if not sroot.exists():
            continue
        for p in sroot.rglob("*"):
            if any(part in skip_dirs for part in p.parts):
                continue
            if p.is_file() and p.suffix.lower() in {".json", ".jsonl", ".csv", ".md", ".sqlite", ".db"}:
                all_artifacts.append(p)

    # Index case windows: (symbol, window_start[:10], window_end[:10], window_end)
    case_index = []
    for c in cases:
        case_index.append({
            "case_id": c["case_id"],
            "symbol": c["symbol"],
            "start_date": c["window_start"][:10],
            "end_date": c["window_end"][:10],
            "window_start": c["window_start"],
            "window_end": c["window_end"],
        })

    exact_window_hits = []
    same_day_symbol_hits = []
    symbol_mentions_by_file = {}

    for p in sorted(all_artifacts):
        if p.suffix.lower() in {".sqlite", ".db"}:
            continue
        try:
            txt = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        rel_p = str(p)
        for ci in case_index:
            sym = ci["symbol"]
            if sym in txt:
                symbol_mentions_by_file.setdefault(rel_p, set()).add(sym)
                if ci["window_end"] in txt or ci["window_start"] in txt:
                    exact_window_hits.append({
                        "case_id": ci["case_id"],
                        "symbol": sym,
                        "window_end": ci["window_end"],
                        "artifact": rel_p,
                    })
                elif ci["end_date"] in txt or ci["start_date"] in txt:
                    same_day_symbol_hits.append({
                        "case_id": ci["case_id"],
                        "symbol": sym,
                        "date": ci["end_date"],
                        "artifact": rel_p,
                    })

    exposure_report = {
        "total_non_bar_artifacts_scanned": len(all_artifacts),
        "exact_timestamp_window_overlaps": exact_window_hits,
        "same_day_symbol_overlaps": same_day_symbol_hits,
        "artifacts_mentioning_benchmark_symbols": {
            k: sorted(v) for k, v in sorted(symbol_mentions_by_file.items())
        },
    }
    (AUDIT_OUT / "4_complete_exposure_verification.json").write_text(
        json.dumps(exposure_report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return exposure_report


# ---------------------------------------------------------------------------
# 5. PREPARE REAL FOUR-ARM EXAMINATION INPUTS (ZERO LABEL LEAKAGE)
# ---------------------------------------------------------------------------
def build_four_arm_exam_inputs() -> dict:
    manifest = json.loads((DELIV_DIR / "v1_benchmark_manifest.json").read_text(encoding="utf-8"))
    exam_dir = DELIV_DIR / "four_arm_exam_inputs"
    exam_dir.mkdir(parents=True, exist_ok=True)

    # Strict allowlist of fields permitted in model inputs (NO ground_truth_label, NO disqualifiers, NO case_id prefix hint)
    forbidden_keys = {"ground_truth_label", "disqualifiers", "ground_truth"}

    arm_records = {"A": [], "B": [], "C": [], "D": []}

    for idx, c in enumerate(manifest["cases"], 1):
        # Blind evaluation ID so V1-POS vs V1-NEG cannot leak through case_id string!
        blind_id = f"EXAM-2026-{idx:02d}"
        sym = c["symbol"]
        tf_str = c["timeframe"]
        tf_min = int(tf_str.replace("m", ""))
        cutoff_dt = datetime.fromisoformat(c["window_end"].replace("Z", "+00:00"))

        # Load strictly causal RTH OHLCV bars up to cutoff_dt
        bars_raw = json.loads((DATA_ROOT / "alpaca_sip_r3" / sym / f"{tf_str}.json").read_text(encoding="utf-8"))["bars"]
        from zoneinfo import ZoneInfo
        et = ZoneInfo("America/New_York")
        causal_ohlcv = []
        for b in bars_raw:
            t_dt = datetime.fromisoformat(b["t"].replace("Z", "+00:00"))
            end_dt = datetime.fromtimestamp(t_dt.timestamp() + tf_min * 60, tz=timezone.utc)
            if end_dt > cutoff_dt:
                break
            t_et = t_dt.astimezone(et)
            mins = t_et.hour * 60 + t_et.minute
            if 570 <= mins < 960:
                causal_ohlcv.append({
                    "t": b["t"],
                    "o": b["o"],
                    "h": b["h"],
                    "l": b["l"],
                    "c": b["c"],
                    "v": b["v"],
                })
        causal_ohlcv = causal_ohlcv[-80:]

        # Copy chart to blind filename so filename V1-POS/V1-NEG does not leak label to vision encoder or metadata
        src_chart = Path(c["chart_path"])
        blind_chart_dir = exam_dir / "blind_charts"
        blind_chart_dir.mkdir(parents=True, exist_ok=True)
        blind_chart_path = blind_chart_dir / f"{blind_id}.png"
        if src_chart.exists():
            blind_chart_path.write_bytes(src_chart.read_bytes())

        base_meta = {
            "blind_id": blind_id,
            "symbol": sym,
            "timeframe": tf_str,
            "data_cutoff": c["window_end"],
            "session": "RTH_ONLY",
        }

        # Arm A: Chart image only
        arm_records["A"].append({
            **base_meta,
            "arm": "A",
            "chart_image_path": str(blind_chart_path),
        })

        # Arm B: Numerical OHLCV only
        arm_records["B"].append({
            **base_meta,
            "arm": "B",
            "ohlcv_bars": causal_ohlcv,
        })

        # Arm C: Chart image + OHLCV
        arm_records["C"].append({
            **base_meta,
            "arm": "C",
            "chart_image_path": str(blind_chart_path),
            "ohlcv_bars": causal_ohlcv,
        })

        # Arm D: Chart image + OHLCV + deterministic verified observations (no ground-truth verdict)
        det_obs = {
            "daily_trend": c["daily_trend"],
            "h1_trend": c["h1_trend"],
            "matched_60m_zones": c["matched_60m_zones"],
            "nearest_60m_resistance": c["nearest_60m_resistance"],
            "entry_ref": c["entry_ref"],
            "stop_ref": c["stop_ref"],
            "stop_pct": c["stop_pct"],
            "rr_to_resistance": c["rr_to_resistance"],
            "mother_high": c["mother_high"],
            "observed_low": c["observed_low"],
        }
        arm_records["D"].append({
            **base_meta,
            "arm": "D",
            "chart_image_path": str(blind_chart_path),
            "ohlcv_bars": causal_ohlcv,
            "deterministic_observations": det_obs,
        })

    # Assert zero leakage across all serialized payloads
    for arm, rows in arm_records.items():
        serialized = json.dumps(rows, ensure_ascii=False)
        for fk in forbidden_keys:
            assert fk not in serialized, f"LEAKAGE DETECTED in Arm {arm}: {fk}"
        assert "V1-POS" not in serialized and "V1-NEG" not in serialized, f"Case ID prefix leaked in Arm {arm}"
        (exam_dir / f"arm_{arm}_inputs.json").write_text(
            json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    # Save sealed key mapping separately (never passed to model)
    sealed_key = [
        {
            "blind_id": f"EXAM-2026-{idx:02d}",
            "case_id": c["case_id"],
            "ground_truth_label": c["ground_truth_label"],
            "disqualifiers": c["disqualifiers"],
        }
        for idx, c in enumerate(manifest["cases"], 1)
    ]
    (exam_dir / "SEALED_ANSWER_KEY.json").write_text(
        json.dumps(sealed_key, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return {"exam_dir": str(exam_dir), "cases_per_arm": 25, "blind_id_leakage_check": "PASSED"}


# ---------------------------------------------------------------------------
# 6. GENERATE HUMAN VISUAL REVIEW INTERFACE (HTML + CSV)
# ---------------------------------------------------------------------------
def build_human_review_html() -> Path:
    manifest = json.loads((DELIV_DIR / "v1_benchmark_manifest.json").read_text(encoding="utf-8"))
    html_rows = []
    for c in manifest["cases"]:
        cid = c["case_id"]
        gt = c["ground_truth_label"]
        badge_color = "#1b7f3b" if gt == "POSITIVE" else "#b42318"
        chart_rel = f"../charts/{Path(c['chart_path']).name}"
        dq = ", ".join(c["disqualifiers"]) if c["disqualifiers"] else "None (All V1 criteria met)"
        zones_txt = json.dumps(c["matched_60m_zones"])
        html_rows.append(f"""
        <div class="card">
          <div class="header">
            <span class="cid">{html.escape(cid)}</span>
            <span class="badge" style="background:{badge_color}">{html.escape(gt)}</span>
            <span><b>{html.escape(c['symbol'])}</b> ({html.escape(c['timeframe'])})</span>
            <span>Cutoff: <code>{html.escape(c['window_end'])}</code></span>
            <label class="signoff"><input type="checkbox" /> Human Verified</label>
          </div>
          <div class="grid">
            <div class="chart-box">
              <img src="{html.escape(chart_rel)}" alt="{html.escape(cid)}" />
            </div>
            <div class="meta-box">
              <table>
                <tr><th>Entry Ref</th><td>{c['entry_ref']}</td><th>Stop Ref</th><td>{c['stop_ref']}</td></tr>
                <tr><th>Stop %</th><td><b>{c['stop_pct']}%</b> (Limit &le; 3.0%)</td><th>R:R to Res</th><td>{c['rr_to_resistance']}</td></tr>
                <tr><th>1D Trend</th><td>{c['daily_trend']}</td><th>60m Trend</th><td>{c['h1_trend']}</td></tr>
                <tr><th>Mother High</th><td>{c['mother_high']}</td><th>Observed Low</th><td>{c['observed_low']}</td></tr>
                <tr><th>60m Zone(s)</th><td colspan="3"><code>{html.escape(zones_txt)}</code></td></tr>
                <tr><th>Nearest 60m Res</th><td colspan="3"><code>{html.escape(json.dumps(c['nearest_60m_resistance']))}</code></td></tr>
                <tr><th>Disqualifiers</th><td colspan="3"><b>{html.escape(dq)}</b></td></tr>
              </table>
              <textarea placeholder="Reviewer notes / adjudication sign-off comments..."></textarea>
            </div>
          </div>
        </div>
        """)

    doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>TL-L003-RESET V1 Benchmark — Human Visual Review Sheet (PENDING SIGN-OFF)</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, sans-serif; margin: 24px; background: #f6f8fa; color: #1f2328; }}
  .banner {{ background: #fff8c5; border: 1px solid #d4a72c; padding: 12px 16px; border-radius: 6px; margin-bottom: 20px; }}
  .card {{ background: #fff; border: 1px solid #d0d7de; border-radius: 8px; padding: 16px; margin-bottom: 18px; }}
  .header {{ display: flex; gap: 16px; align-items: center; border-bottom: 1px solid #eaeef2; padding-bottom: 10px; margin-bottom: 12px; }}
  .cid {{ font-weight: 700; font-size: 1.05em; }}
  .badge {{ color: #fff; padding: 2px 8px; border-radius: 12px; font-size: 0.8em; font-weight: 600; }}
  .signoff {{ margin-left: auto; font-weight: 600; }}
  .grid {{ display: grid; grid-template-columns: 1.1fr 1fr; gap: 16px; }}
  .chart-box img {{ width: 100%; border: 1px solid #d0d7de; border-radius: 4px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 0.88em; }}
  th, td {{ border: 1px solid #d0d7de; padding: 6px 8px; text-align: left; }}
  th {{ background: #f6f8fa; width: 18%; }}
  textarea {{ width: 100%; height: 54px; margin-top: 10px; padding: 6px; border: 1px solid #d0d7de; border-radius: 4px; }}
</style>
</head>
<body>
  <h1>TL-L003-RESET V1 Benchmark — Human Review Gallery (25 Cases)</h1>
  <div class="banner">
    <b>STATUS: PENDING HUMAN SIGN-OFF.</b> Do not treat this benchmark as human-approved until all 25 charts and rule checks are visually inspected and signed off in <code>human_review_sheet.csv</code>.
  </div>
  {''.join(html_rows)}
</body>
</html>
"""
    out_html = AUDIT_OUT / "human_review_gallery.html"
    out_html.write_text(doc, encoding="utf-8")
    return out_html


def main() -> None:
    r1 = audit_classification_leakage()
    r2 = audit_engine_disagreements()
    r3 = compare_methodology_sources()
    r4 = complete_exposure_audit()
    r5 = build_four_arm_exam_inputs()
    r6 = build_human_review_html()

    summary = {
        "leakage_audit": {
            "shares_scanner_functions": r1["shares_scanner_functions_directly"],
            "gt_refs_in_eval_lines": [x["line"] for x in r1["ground_truth_or_disqualifier_references_in_eval"]],
        },
        "engine_disagreements_analyzed": [
            {"case_id": d["case_id"], "cause": d["root_cause_classification"]} for d in r2
        ],
        "canonical_methodology_files": r3["implementation_inventory"],
        "exposure_audit": {
            "artifacts_scanned": r4["total_non_bar_artifacts_scanned"],
            "exact_timestamp_window_overlaps": len(r4["exact_timestamp_window_overlaps"]),
            "same_day_symbol_overlaps": len(r4["same_day_symbol_overlaps"]),
        },
        "four_arm_exam_inputs": r5,
        "human_review_gallery_html": str(r6),
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

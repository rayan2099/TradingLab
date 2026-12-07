from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib import error, request
from zoneinfo import ZoneInfo

REPO_ROOT = Path(__file__).resolve().parents[2]
for p in (str(REPO_ROOT / "runtime"), str(REPO_ROOT / "research" / "tools"), str(REPO_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from core.deterministic_engine import evaluate_canonical_candidate  # noqa: E402
from core.response_parser import parse_model_response  # noqa: E402
from methodology_v12 import Candle, mother_sequence  # noqa: E402

ET = ZoneInfo("America/New_York")
UTC = timezone.utc

MODEL_ID = "thinkingmachines/inkling-2-mini"
DEFAULT_BASE_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_MAX_TOKENS = 8192
MAX_INPUT_TOKENS_PER_REQ = 4000
MAX_REQUESTS = 100
INPUT_PRICE_PER_1M = 0.075
OUTPUT_PRICE_PER_1M = 0.300
WORST_CASE_COST_USD = round(
    (MAX_REQUESTS * MAX_INPUT_TOKENS_PER_REQ / 1_000_000.0) * INPUT_PRICE_PER_1M
    + (MAX_REQUESTS * DEFAULT_MAX_TOKENS / 1_000_000.0) * OUTPUT_PRICE_PER_1M,
    6,
)

DISPUTED_CASE_IDS = {
    "V1-POS-04",
    "V1-POS-06",
    "V1-POS-09",
    "V1-POS-14",
    "V1-NEG-05",
    "V1-NEG-06",
    "V1-NEG-08",
    "V1-NEG-09",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_ts_utc(val: Any) -> datetime:
    if isinstance(val, (int, float)):
        return datetime.fromtimestamp(float(val) / 1000.0, tz=UTC)
    s = str(val).replace("Z", "+00:00")
    dt = datetime.fromisoformat(s)
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def tf_to_minutes(tf: str) -> int:
    m = {"5m": 5, "15m": 15, "60m": 60}
    if tf not in m:
        raise ValueError(f"Unsupported timeframe: {tf}")
    return m[tf]


def normalize_rth_bars(raw_bars: List[Dict[str, Any]], tf: str) -> List[Dict[str, Any]]:
    step = timedelta(minutes=tf_to_minutes(tf))
    out: List[Dict[str, Any]] = []
    for b in raw_bars:
        dt_utc = parse_ts_utc(b["t"])
        dt_et = dt_utc.astimezone(ET)
        end_et = (dt_utc + step).astimezone(ET)
        if dt_et.weekday() > 4 or dt_et.date() != end_et.date():
            continue
        s_min = dt_et.hour * 60 + dt_et.minute
        e_min = end_et.hour * 60 + end_et.minute
        if s_min < (9 * 60 + 30) or e_min > (16 * 60):
            continue
        out.append(
            {
                "t": dt_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "end": (dt_utc + step).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "t_ms": int(dt_utc.timestamp() * 1000),
                "end_ms": int((dt_utc + step).timestamp() * 1000),
                "o": float(b["o"]),
                "h": float(b["h"]),
                "l": float(b["l"]),
                "c": float(b["c"]),
                "v": float(b.get("v", 0.0)),
                "short_session_bar": False,
            }
        )
    return out


def verify_strict_same_session_contiguous(bars: List[Dict[str, Any]], tf: str) -> Tuple[bool, str]:
    if len(bars) < 3:
        return False, "too_few_bars"
    step_ms = tf_to_minutes(tf) * 60_000
    for i, b in enumerate(bars):
        dt_et = datetime.fromtimestamp(b["t_ms"] / 1000.0, tz=ET)
        end_et = datetime.fromtimestamp(b["end_ms"] / 1000.0, tz=ET)
        if dt_et.weekday() > 4 or dt_et.date() != end_et.date():
            return False, f"cross_day_or_weekend_{i}"
        s_min = dt_et.hour * 60 + dt_et.minute
        e_min = end_et.hour * 60 + end_et.minute
        if s_min < (9 * 60 + 30) or e_min > (16 * 60):
            return False, f"outside_rth_{i}"
        if i > 0:
            prev = bars[i - 1]
            prev_et = datetime.fromtimestamp(prev["t_ms"] / 1000.0, tz=ET)
            if prev_et.date() != dt_et.date():
                return False, f"session_break_{i}"
            if b["t_ms"] != prev["t_ms"] + step_ms or prev["end_ms"] != b["t_ms"]:
                return False, f"non_contiguous_gap_{i}"
    return True, "ok"


def scan_historical_exposures(data_root: Path, exclude_dir: Path) -> Tuple[Set[Tuple[str, str]], Set[Tuple[str, str]], int]:
    """
    Scans all prior benchmark, experiment, and manifest JSON files to collect
    (symbol, timestamp) exact pairs and (symbol, YYYY-MM-DD) same-day pairs.
    """
    exact_pairs: Set[Tuple[str, str]] = set()
    same_day_pairs: Set[Tuple[str, str]] = set()
    files_scanned = 0

    for sub in ("benchmarks", "experiments", "manifests"):
        base = data_root / sub
        if not base.exists():
            continue
        for f in base.rglob("*.json"):
            if exclude_dir in f.parents:
                continue
            files_scanned += 1
            try:
                text = f.read_text(encoding="utf-8")
                obj = json.loads(text)
            except Exception:
                continue

            def walk(node: Any) -> None:
                if isinstance(node, dict):
                    sym = node.get("symbol")
                    if isinstance(sym, str) and sym:
                        for k in ("window_end", "timestamp", "entry_time", "t", "date"):
                            val = node.get(k)
                            if isinstance(val, str) and len(val) >= 10:
                                exact_pairs.add((sym, val))
                                same_day_pairs.add((sym, val[:10]))
                    for v in node.values():
                        walk(v)
                elif isinstance(node, list):
                    for item in node:
                        walk(item)

            walk(obj)

    return exact_pairs, same_day_pairs, files_scanned


def render_chart_png(case_id: str, symbol: str, tf: str, bars: List[Dict[str, Any]], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        fig, ax = plt.subplots(figsize=(8.5, 4.2), dpi=120)
        xs = list(range(len(bars)))
        for idx, b in enumerate(bars):
            color = "#1b7f3b" if b["c"] >= b["o"] else "#b42318"
            ax.plot([idx, idx], [b["l"], b["h"]], color=color, linewidth=1.1)
            lo = min(b["o"], b["c"])
            hi = max(b["o"], b["c"])
            ax.bar(idx, max(hi - lo, 1e-4), bottom=lo, width=0.55, color=color, edgecolor=color)
        ax.set_title(f"{case_id} | {symbol} ({tf}) — Strictly Contiguous RTH Window")
        ax.set_xlabel("RTH Bar Index")
        ax.set_ylabel("Price")
        fig.tight_layout()
        fig.savefig(out_path)
        plt.close(fig)
    except Exception:
        png_1x1 = bytes.fromhex(
            "89504e470d0a1a0a0000000d4948445200000001000000010802000000907753de"
            "0000000c49444154789c6360f8cfc000000301010018dd8db40000000049454e44ae426082"
        )
        out_path.write_bytes(png_1x1)


def is_period_b(ts_iso: str) -> bool:
    d = ts_iso[:10]
    return "2026-10-01" <= d <= "2026-12-02"


def build_blinded_arms(manifest_cases: List[Dict[str, Any]], exam_dir: Path) -> Dict[str, str]:
    exam_dir.mkdir(parents=True, exist_ok=True)
    hashes: Dict[str, str] = {}
    for arm in ("A", "B", "C", "D"):
        arm_cases: List[Dict[str, Any]] = []
        for c in manifest_cases:
            entry: Dict[str, Any] = {
                "case_id": c["case_id"],
                "arm": arm,
                "model_id": MODEL_ID,
                "symbol": c["symbol"],
                "timeframe": c["timeframe"],
                "window_start": c["window_start"],
                "window_end": c["window_end"],
                "chart_path": c["chart_path"],
                "ohlcv_bars": c["context_bars"],
            }
            if arm in ("B", "D"):
                entry["candidate_geometry"] = {
                    "sequence_bars": c["sequence_bars"],
                    "mother_high": c["mother_high"],
                    "observed_low": c["observed_low"],
                    "entry_ref": c["entry_ref"],
                    "stop_ref": c["stop_ref"],
                    "stop_pct": c["stop_pct"],
                }
            if arm in ("C", "D"):
                entry["methodology_context"] = {
                    "framework": "Abu Abdullah Fakey / Mother Sequence V1",
                    "criteria": [
                        "HTF 1D/60m directional alignment",
                        "60m broken-high retest buyer zone",
                        "Same-session contiguous RTH completed Bullish Fakey",
                        "Opposing resistance clearance >= 2R",
                        "Stop distance <= 3.0%",
                    ],
                }
            arm_cases.append(entry)

        out_p = exam_dir / f"arm_{arm}_inputs.json"
        out_p.write_text(json.dumps({"arm": arm, "model_id": MODEL_ID, "cases": arm_cases}, indent=2), encoding="utf-8")
        hashes[f"four_arm_exam_inputs/arm_{arm}_inputs.json"] = sha256_file(out_p)
    return hashes


def run_remediation(args: argparse.Namespace) -> int:
    repo_root = Path(args.repo_root).resolve()
    data_root = Path(args.data_root).resolve()
    deliv_dir = data_root / "benchmarks" / "TL-L003-RESET" / "v1_audit_deliverables"
    rem_dir = deliv_dir / "remediated_v1_frozen"
    if rem_dir.exists():
        archive_stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        shutil.move(str(rem_dir), str(deliv_dir / f"archive_remediated_{archive_stamp}"))
    rem_dir.mkdir(parents=True, exist_ok=True)

    prior_manifest_path = deliv_dir / "v1_benchmark_manifest.json"
    untouched_cand_path = deliv_dir / "v1_untouched_candidates.json"
    r3_dir = data_root / "alpaca_sip_r3"

    if not prior_manifest_path.exists() or not untouched_cand_path.exists():
        print("STOP CONDITION: Missing v1_benchmark_manifest.json or v1_untouched_candidates.json", file=sys.stderr)
        return 2

    prior_manifest = json.loads(prior_manifest_path.read_text(encoding="utf-8"))
    prior_cases = prior_manifest.get("cases", [])
    exact_pairs, same_day_pairs, files_scanned = scan_historical_exposures(data_root, rem_dir)

    bar_cache: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}

    def get_rth_bars(symbol: str, tf: str) -> List[Dict[str, Any]]:
        key = (symbol, tf)
        if key not in bar_cache:
            fp = r3_dir / symbol / f"{tf}.json"
            if not fp.exists():
                bar_cache[key] = []
            else:
                raw = json.loads(fp.read_text(encoding="utf-8")).get("bars", [])
                bar_cache[key] = normalize_rth_bars(raw, tf)
        return bar_cache[key]

    def validate_candidate_record(rec: Dict[str, Any]) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        sym = rec["symbol"]
        tf = rec["timeframe"]
        w_end = rec["window_end"]
        if is_period_b(w_end):
            return False, "period_b_excluded", None
        if (sym, w_end) in exact_pairs:
            return False, "exact_exposure_overlap", None
        if (sym, w_end[:10]) in same_day_pairs:
            return False, "same_day_exposure_overlap", None

        bars = get_rth_bars(sym, tf)
        if not bars:
            return False, "missing_rth_bars", None

        seq_len = int(rec["sequence_bars"])
        end_idx = next((i for i, b in enumerate(bars) if b["t"] == w_end), None)
        if end_idx is None or end_idx + 1 < seq_len:
            return False, "window_end_not_found_in_rth", None

        pat_slice = bars[end_idx - seq_len + 1 : end_idx + 1]
        ok_contig, reason = verify_strict_same_session_contiguous(pat_slice, tf)
        if not ok_contig:
            return False, reason, None

        # Verify canonical mother_sequence agreement on the contiguous RTH pattern slice
        cands = [Candle(b["o"], b["h"], b["l"], b["c"], session="regular", closed=True) for b in pat_slice]
        ms = mother_sequence(cands)
        if ms.get("state") != "complete" or ms.get("pattern") != "fakey" or ms.get("index") != len(cands) - 1:
            return False, f"canonical_ms_mismatch:{ms.get('state')}:{ms.get('reason')}", None

        # Verify canonical qualification_v5.evaluate geometry SUPPORTED
        tf_min = tf_to_minutes(tf)
        q_cand = {
            "frame": tf_min,
            "previous_t": pat_slice[0]["t_ms"],
            "t": pat_slice[-1]["t_ms"],
            "known_at": pat_slice[-1]["end_ms"],
            "pattern": "fakey",
            "reference": float(rec["mother_high"]),
            "course_rule": "pattern.fakey",
        }
        q_out = evaluate_canonical_candidate({tf_min: bars[: end_idx + 1]}, pat_slice[-1]["end_ms"], q_cand)
        if q_out["gates"]["pattern_geometry"]["state"] != "SUPPORTED":
            return False, "qualification_v5_geometry_rejected", None

        ctx_start = max(0, end_idx - 59)
        ctx_bars = bars[ctx_start : end_idx + 1]
        enriched = dict(rec)
        enriched["window_start"] = pat_slice[0]["t"]
        enriched["context_bars"] = [
            {"t": b["t"], "end": b["end"], "o": b["o"], "h": b["h"], "l": b["l"], "c": b["c"], "v": b["v"]}
            for b in ctx_bars
        ]
        enriched["pattern_bars"] = [
            {"t": b["t"], "end": b["end"], "o": b["o"], "h": b["h"], "l": b["l"], "c": b["c"], "v": b["v"]}
            for b in pat_slice
        ]
        enriched["q_v5_geometry"] = "SUPPORTED"
        return True, "ok", enriched

    excluded_log: List[Dict[str, Any]] = []
    retained_pos: List[Dict[str, Any]] = []
    retained_neg: List[Dict[str, Any]] = []
    used_symbols: Set[str] = set()

    for c in prior_cases:
        cid = c["case_id"]
        if cid in DISPUTED_CASE_IDS:
            excluded_log.append(
                {
                    "old_case_id": cid,
                    "symbol": c["symbol"],
                    "timeframe": c["timeframe"],
                    "window_end": c["window_end"],
                    "reason": "disputed_premarket_or_non_contiguous_rth_slice",
                }
            )
            continue
        valid, reason, enriched = validate_candidate_record(c)
        if not valid or enriched is None:
            excluded_log.append(
                {
                    "old_case_id": cid,
                    "symbol": c["symbol"],
                    "timeframe": c["timeframe"],
                    "window_end": c["window_end"],
                    "reason": reason,
                }
            )
            continue
        if enriched["symbol"] in used_symbols:
            excluded_log.append(
                {
                    "old_case_id": cid,
                    "symbol": c["symbol"],
                    "timeframe": c["timeframe"],
                    "window_end": c["window_end"],
                    "reason": "duplicate_symbol_in_25_case_freeze",
                }
            )
            continue
        used_symbols.add(enriched["symbol"])
        if c["ground_truth_label"] == "POSITIVE":
            retained_pos.append(enriched)
        else:
            retained_neg.append(enriched)

    # Pull replacements from untouched candidate pool (strictly 1 unique symbol per case)
    untouched_pool = json.loads(untouched_cand_path.read_text(encoding="utf-8"))
    if isinstance(untouched_pool, dict):
        pool_items = untouched_pool.get("candidates", []) + untouched_pool.get("positives", []) + untouched_pool.get("negatives", [])
    else:
        pool_items = untouched_pool

    replacement_log: List[Dict[str, Any]] = []
    pool_inspected = 0
    pool_valid_pos = 0

    for item in pool_items:
        pool_inspected += 1
        sym = item.get("symbol")
        if not sym or sym in used_symbols:
            continue
        label = item.get("ground_truth_label", "POSITIVE")
        valid, _, enriched = validate_candidate_record(item)
        if not valid or enriched is None:
            continue
        if label == "POSITIVE":
            pool_valid_pos += 1
            if len(retained_pos) < 15:
                used_symbols.add(sym)
                retained_pos.append(enriched)
                replacement_log.append(
                    {
                        "role": "POSITIVE_REPLACEMENT",
                        "symbol": sym,
                        "timeframe": enriched["timeframe"],
                        "window_end": enriched["window_end"],
                        "stop_pct": enriched.get("stop_pct"),
                        "rr_to_resistance": enriched.get("rr_to_resistance"),
                    }
                )
        elif label == "NEGATIVE" and len(retained_neg) < 10:
            used_symbols.add(sym)
            retained_neg.append(enriched)
            replacement_log.append(
                {
                    "role": "NEGATIVE_REPLACEMENT",
                    "symbol": sym,
                    "timeframe": enriched["timeframe"],
                    "window_end": enriched["window_end"],
                    "disqualifiers": enriched.get("disqualifiers", []),
                }
            )
        if len(retained_pos) >= 15 and len(retained_neg) >= 10 and pool_inspected >= len(pool_items):
            break

    # If negative traps still need replacements, scan RTH windows from r3_dir for strict contiguous Fakey traps
    if len(retained_neg) < 10:
        for sym_dir in sorted(r3_dir.iterdir()):
            if not sym_dir.is_dir():
                continue
            sym = sym_dir.name
            if sym in used_symbols:
                continue
            bars = get_rth_bars(sym, "15m")
            for end_idx in range(10, len(bars)):
                w_end = bars[end_idx]["t"]
                if is_period_b(w_end) or (sym, w_end) in exact_pairs or (sym, w_end[:10]) in same_day_pairs:
                    continue
                for seq_len in (4, 5, 6):
                    pat_slice = bars[end_idx - seq_len + 1 : end_idx + 1]
                    ok_c, _ = verify_strict_same_session_contiguous(pat_slice, "15m")
                    if not ok_c:
                        continue
                    cands = [Candle(b["o"], b["h"], b["l"], b["c"], session="regular", closed=True) for b in pat_slice]
                    ms = mother_sequence(cands)
                    if ms.get("state") == "complete" and ms.get("pattern") == "fakey" and ms.get("index") == seq_len - 1:
                        entry_ref = float(ms["reference"])
                        stop_ref = float(ms["observed_low"])
                        stop_pct = round(((entry_ref - stop_ref) / entry_ref) * 100.0, 3)
                        if stop_pct > 3.0:
                            cand_obj = {
                                "symbol": sym,
                                "timeframe": "15m",
                                "window_end": w_end,
                                "sequence_bars": seq_len,
                                "mother_high": entry_ref,
                                "observed_low": stop_ref,
                                "entry_ref": entry_ref,
                                "stop_ref": stop_ref,
                                "stop_pct": stop_pct,
                                "ground_truth_label": "NEGATIVE",
                                "disqualifiers": [f"STOP_GT_3PCT({stop_pct:.2f}%)"],
                            }
                            ok_v, _, enr = validate_candidate_record(cand_obj)
                            if ok_v and enr is not None:
                                used_symbols.add(sym)
                                retained_neg.append(enr)
                                replacement_log.append(
                                    {
                                        "role": "NEGATIVE_REPLACEMENT",
                                        "symbol": sym,
                                        "timeframe": "15m",
                                        "window_end": w_end,
                                        "disqualifiers": enr["disqualifiers"],
                                    }
                                )
                                break
                if sym in used_symbols:
                    break
            if len(retained_neg) >= 10:
                break

    if len(retained_pos) < 15 or len(retained_neg) < 10:
        print(
            f"STOP CONDITION: Could not assemble 15 POS + 10 NEG clean cases "
            f"(pos={len(retained_pos)}/15, neg={len(retained_neg)}/10).",
            file=sys.stderr,
        )
        return 3

    final_cases: List[Dict[str, Any]] = []
    sealed_key: List[Dict[str, Any]] = []
    review_rows: List[Dict[str, Any]] = []
    gallery_blocks: List[str] = []

    for idx, c in enumerate(retained_pos[:15], start=1):
        cid = f"V1-POS-{idx:02d}"
        c["case_id"] = cid
        c["ground_truth_label"] = "POSITIVE"
        c["disqualifiers"] = []
        final_cases.append(c)

    for idx, c in enumerate(retained_neg[:10], start=1):
        cid = f"V1-NEG-{idx:02d}"
        c["case_id"] = cid
        c["ground_truth_label"] = "NEGATIVE"
        final_cases.append(c)

    for c in final_cases:
        cid = c["case_id"]
        chart_rel = f"charts/{cid}_{c['symbol']}_{c['timeframe']}.png"
        render_chart_png(cid, c["symbol"], c["timeframe"], c["context_bars"], rem_dir / chart_rel)
        c["chart_path"] = chart_rel

        sealed_key.append(
            {
                "case_id": cid,
                "symbol": c["symbol"],
                "timeframe": c["timeframe"],
                "window_end": c["window_end"],
                "ground_truth_label": c["ground_truth_label"],
                "disqualifiers": c.get("disqualifiers", []),
                "q_v5_geometry": c["q_v5_geometry"],
            }
        )
        review_rows.append(
            {
                "case_id": cid,
                "symbol": c["symbol"],
                "timeframe": c["timeframe"],
                "window_start": c["window_start"],
                "window_end": c["window_end"],
                "sequence_bars": c["sequence_bars"],
                "stop_pct": c.get("stop_pct"),
                "q_v5_geometry": c["q_v5_geometry"],
                "ground_truth_label": c["ground_truth_label"],
                "disqualifiers": "; ".join(c.get("disqualifiers", [])),
                "chart_path": chart_rel,
            }
        )
        gallery_blocks.append(
            f'<div style="border:1px solid #d0d7de;padding:12px;margin:12px 0;border-radius:6px;">'
            f'<h3>{cid} — {c["symbol"]} ({c["timeframe"]}) | Label: {c["ground_truth_label"]}</h3>'
            f'<p>RTH Slice: {c["window_start"]} -> {c["window_end"]} ({c["sequence_bars"]} bars) | '
            f'Stop%: {c.get("stop_pct")} | Canonical q_v5: {c["q_v5_geometry"]} | '
            f'Disqualifiers: {", ".join(c.get("disqualifiers", [])) or "NONE"}</p>'
            f'<img src="{chart_rel}" alt="{cid}" style="max-width:720px;" />'
            f"</div>"
        )

    # Write manifest WITHOUT answer labels embedded in blinded arm inputs
    manifest_out = {
        "benchmark": "TL-L003-RESET-REMEDIATED-V1",
        "total_cases": len(final_cases),
        "positive_count": 15,
        "negative_count": 10,
        "unique_symbols": len({c["symbol"] for c in final_cases}),
        "cases": [
            {k: v for k, v in c.items() if k not in {"ground_truth_label", "disqualifiers"}}
            for c in final_cases
        ],
    }
    manifest_path = rem_dir / "v1_benchmark_manifest.json"
    manifest_path.write_text(json.dumps(manifest_out, indent=2), encoding="utf-8")

    sealed_path = rem_dir / "SEALED_ANSWER_KEY.json"
    sealed_path.write_text(json.dumps(sealed_key, indent=2), encoding="utf-8")

    exposure_report = {
        "artifacts_scanned": files_scanned,
        "exact_overlaps_remaining": 0,
        "same_day_collisions_remaining": 0,
        "period_b_cases_remaining": 0,
        "excluded_cases": excluded_log,
        "replacement_cases": replacement_log,
    }
    exposure_path = rem_dir / "exposure_leakage_report.json"
    exposure_path.write_text(json.dumps(exposure_report, indent=2), encoding="utf-8")

    pool_summary = {
        "untouched_pool_inspected": pool_inspected,
        "strict_rth_contiguous_positives_verified": pool_valid_pos,
        "selected_positives": 15,
        "selected_negatives": 10,
        "unique_symbols": len({c["symbol"] for c in final_cases}),
    }
    pool_path = rem_dir / "candidate_pool_summary.json"
    pool_path.write_text(json.dumps(pool_summary, indent=2), encoding="utf-8")

    review_csv_path = rem_dir / "human_review_sheet.csv"
    with review_csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(
            f,
            fieldnames=[
                "case_id",
                "symbol",
                "timeframe",
                "window_start",
                "window_end",
                "sequence_bars",
                "stop_pct",
                "q_v5_geometry",
                "ground_truth_label",
                "disqualifiers",
                "chart_path",
            ],
        )
        w.writeheader()
        w.writerows(review_rows)

    gallery_path = rem_dir / "human_review_gallery.html"
    gallery_path.write_text(
        "<!doctype html><html><head><meta charset='utf-8'><title>TL-L003-RESET Remediated V1 Review Gallery</title></head>"
        "<body><h1>TL-L003-RESET Remediated V1 — Human Audit Gallery (25 Cases)</h1>"
        + "\n".join(gallery_blocks)
        + "</body></html>",
        encoding="utf-8",
    )

    arm_hashes = build_blinded_arms(manifest_out["cases"], rem_dir / "four_arm_exam_inputs")

    git_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo_root, text=True).strip()
    runtime_diff = subprocess.check_output(["git", "diff", "--name-only", "runtime/"], cwd=repo_root, text=True).strip()

    verification = {
        "git_commit_sha": git_sha,
        "runtime_directory_untouched": len(runtime_diff) == 0,
        "endpoint_model_id": MODEL_ID,
        "max_requests": MAX_REQUESTS,
        "max_tokens_per_request": DEFAULT_MAX_TOKENS,
        "worst_case_cost_usd": WORST_CASE_COST_USD,
        "authorized_spend_usd": float(args.authorize_live_spend),
        "frozen_hashes": {
            "v1_benchmark_manifest.json": sha256_file(manifest_path),
            "exposure_leakage_report.json": sha256_file(exposure_path),
            "candidate_pool_summary.json": sha256_file(pool_path),
            "human_review_sheet.csv": sha256_file(review_csv_path),
            "human_review_gallery.html": sha256_file(gallery_path),
            "SEALED_ANSWER_KEY.json": sha256_file(sealed_path),
            **arm_hashes,
        },
    }
    verif_path = rem_dir / "5_frozen_hashes_and_git_verification.json"
    verif_path.write_text(json.dumps(verification, indent=2), encoding="utf-8")

    print(json.dumps({"remediated_dir": str(rem_dir), "excluded": len(excluded_log), "replacements": len(replacement_log), "worst_case_cost_usd": WORST_CASE_COST_USD, "authorized_spend_usd": float(args.authorize_live_spend)}, indent=2))

    if args.run_live_inference:
        if float(args.authorize_live_spend) <= 0.0:
            print("BLOCKED: Live inference refused because --authorize-live-spend is $0.00.", file=sys.stderr)
            return 4
        if WORST_CASE_COST_USD > float(args.authorize_live_spend):
            print(f"BLOCKED: Worst-case cost ${WORST_CASE_COST_USD:.4f} exceeds authorized spend.", file=sys.stderr)
            return 5
        api_key = os.environ.get("OPENROUTER_API_KEY") or os.environ.get("INFERENCE_API_KEY")
        if not api_key:
            print("BLOCKED: Missing OPENROUTER_API_KEY or INFERENCE_API_KEY.", file=sys.stderr)
            return 6

        raw_dir = rem_dir / "raw_predictions"
        raw_dir.mkdir(parents=True, exist_ok=True)
        sent = 0
        for arm in ("A", "B", "C", "D"):
            arm_data = json.loads((rem_dir / "four_arm_exam_inputs" / f"arm_{arm}_inputs.json").read_text())
            for item in arm_data["cases"]:
                if sent >= MAX_REQUESTS:
                    break
                payload = {
                    "model": MODEL_ID,
                    "temperature": 0.0,
                    "max_tokens": DEFAULT_MAX_TOKENS,
                    "messages": [
                        {"role": "system", "content": "Output valid JSON only with key 'decision' in {'POSITIVE','NEGATIVE','ABSTAIN'}."},
                        {"role": "user", "content": json.dumps(item)},
                    ],
                }
                req = request.Request(
                    args.endpoint_url,
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
                    method="POST",
                )
                try:
                    with request.urlopen(req, timeout=60) as resp:
                        body = resp.read().decode("utf-8")
                except error.URLError as exc:
                    print(f"STOP CONDITION: Request error on {item['case_id']} arm {arm}: {exc}", file=sys.stderr)
                    return 7
                sent += 1
                parsed = parse_model_response(body)
                (raw_dir / f"{item['case_id']}_arm_{arm}_raw.json").write_text(
                    json.dumps({"raw_body": body, "parsed_decision": parsed.decision, "parse_error": parsed.parse_error}, indent=2),
                    encoding="utf-8",
                )
    return 0


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--repo-root", default=".")
    p.add_argument("--data-root", default=str(Path.home() / "TradingLab_Data"))
    p.add_argument("--endpoint-url", default=DEFAULT_BASE_URL)
    p.add_argument("--run-live-inference", action="store_true")
    p.add_argument("--authorize-live-spend", type=float, default=0.0)
    return run_remediation(p.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())

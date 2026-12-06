from __future__ import annotations

import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent
for p in (REPO_ROOT / "research" / "tools", REPO_ROOT / "runtime"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from methodology_v12 import Candle, mother_sequence  # type: ignore
from zones import broken_levels, trend  # type: ignore

DATA_ROOT = Path.home() / "TradingLab_Data"
BENCH_DIR = DATA_ROOT / "benchmarks" / "TL-L003-RESET"
R3_DIR = DATA_ROOT / "alpaca_sip_r3"
MANIFEST_DIR = DATA_ROOT / "manifests"
OUT_DIR = BENCH_DIR / "v1_audit_deliverables"


def load_json_safe(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def parse_ts(val: Any) -> float | None:
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        try:
            return datetime.fromisoformat(val.replace("Z", "+00:00")).timestamp()
        except ValueError:
            return None
    return None


def collect_exposed_windows_and_ids() -> dict[str, Any]:
    exposed_tweet_ids: set[str] = set()
    exposed_chart_files: set[str] = set()
    exposed_windows: list[dict[str, Any]] = []
    sources_audited: list[str] = []

    holdout = load_json_safe(MANIFEST_DIR / "holdout_exclusions_v1.json", {})
    if holdout:
        sources_audited.append(str(MANIFEST_DIR / "holdout_exclusions_v1.json"))
        for _, v in holdout.items():
            if isinstance(v, list):
                for item in v:
                    if isinstance(item, str):
                        exposed_tweet_ids.add(item)
                    elif isinstance(item, dict):
                        for id_key in ("tweet_id", "id", "message_id", "case_id"):
                            if item.get(id_key):
                                exposed_tweet_ids.add(str(item[id_key]))
                        if item.get("symbol") or item.get("start") or item.get("end"):
                            exposed_windows.append(item)

    x_split = load_json_safe(MANIFEST_DIR / "TradingLab_X_split_v71.json", {})
    if isinstance(x_split, dict) and isinstance(x_split.get("records"), list):
        sources_audited.append(str(MANIFEST_DIR / "TradingLab_X_split_v71.json"))
        for rec in x_split["records"]:
            if not isinstance(rec, dict):
                continue
            if rec.get("split") != "sealed_candidate":
                for tid in rec.get("tweet_ids", []):
                    exposed_tweet_ids.add(str(tid))
                if rec.get("filename"):
                    exposed_chart_files.add(str(rec["filename"]))

    for pattern in ("benchmarks/**/*.json", "experiments/**/summary*.json", "experiments/**/manifest*.json"):
        for p in DATA_ROOT.glob(pattern):
            if OUT_DIR in p.parents:
                continue
            payload = load_json_safe(p, None)
            if payload is None:
                continue
            sources_audited.append(str(p))
            cases = payload.get("cases", []) if isinstance(payload, dict) else (payload if isinstance(payload, list) else [])
            for row in cases:
                if not isinstance(row, dict):
                    continue
                sym = row.get("symbol")
                t0 = parse_ts(row.get("window_start") or row.get("start_ts") or row.get("ts"))
                t1 = parse_ts(row.get("window_end") or row.get("end_ts") or row.get("cutoff_ts") or row.get("ts"))
                if sym and (t0 is not None or t1 is not None):
                    exposed_windows.append({
                        "symbol": sym,
                        "start": t0 if t0 is not None else t1,
                        "end": t1 if t1 is not None else t0,
                        "source": str(p),
                        "case_id": row.get("case_id"),
                    })
                if isinstance(row.get("chart_ref"), dict) and row["chart_ref"].get("filename"):
                    exposed_chart_files.add(str(row["chart_ref"]["filename"]))

    return {
        "sources_audited": sources_audited,
        "exposed_tweet_ids_count": len(exposed_tweet_ids),
        "exposed_chart_files_count": len(exposed_chart_files),
        "exposed_windows": exposed_windows,
    }


def is_window_exposed(sym: str, win_start: float, win_end: float, exposed_windows: list[dict[str, Any]]) -> bool:
    for w in exposed_windows:
        if w.get("symbol") != sym:
            continue
        ws = w.get("start")
        we = w.get("end")
        if ws is None or we is None:
            continue
        if max(win_start, ws) <= min(win_end, we):
            return True
    return False


def to_candles(bars: list[dict[str, Any]]) -> list[Candle]:
    out: list[Candle] = []
    for b in bars:
        if b.get("session", "regular") != "regular":
            continue
        out.append(
            Candle(
                o=float(b["o"]),
                h=float(b["h"]),
                l=float(b["l"]),
                c=float(b["c"]),
                session="regular",
                closed=bool(b.get("closed", True)),
            )
        )
    return out


def audit_existing_dataset_25(exposure_ctx: dict[str, Any]) -> list[dict[str, Any]]:
    ds = load_json_safe(BENCH_DIR / "dataset_25.json", {})
    cases = ds.get("cases", []) if isinstance(ds, dict) else []
    audited: list[dict[str, Any]] = []
    exposed_windows = exposure_ctx["exposed_windows"]

    for c in cases:
        if not isinstance(c, dict):
            continue
        cid = c.get("case_id", "UNKNOWN")
        sym = c.get("symbol", "UNKNOWN")
        tf = c.get("timeframe", "15m")
        label = c.get("label", "unknown")
        pattern = c.get("pattern") or c.get("neg_reason") or "unknown"
        stop_pct = float(c.get("stop_pct", 0.0))

        t0 = parse_ts(c.get("window_start") or c.get("ts"))
        t1 = parse_ts(c.get("window_end") or c.get("ts"))
        win_overlap = (
            is_window_exposed(sym, t0 if t0 is not None else 0.0, t1 if t1 is not None else 0.0, exposed_windows)
            if (t0 is not None or t1 is not None)
            else False
        )

        disqualifiers: list[str] = []
        if pattern != "fakey":
            disqualifiers.append(f"NON_FAKEY_PATTERN:{pattern}")
        if stop_pct > 3.0:
            disqualifiers.append(f"STOP_GT_3PCT:{stop_pct:.3f}")
        if win_overlap:
            disqualifiers.append("PRIOR_WINDOW_EXPOSURE")
        if not disqualifiers and label != "positive_candidate":
            disqualifiers.append(f"NEGATIVE_CLASS:{pattern}")

        audited.append({
            "case_id": cid,
            "symbol": sym,
            "timeframe": tf,
            "original_label": label,
            "pattern_or_reason": pattern,
            "stop_pct": stop_pct,
            "window_overlap_detected": win_overlap,
            "v1_strict_fakey_eligible": len(disqualifiers) == 0,
            "disqualifiers": disqualifiers,
        })
    return audited


def scan_alpaca_sip_r3_v1(exposure_ctx: dict[str, Any]) -> dict[str, Any]:
    exposed_windows = exposure_ctx["exposed_windows"]
    r3_manifest = load_json_safe(R3_DIR / "manifest.json", {})
    picked_syms = sorted(r3_manifest.get("symbols", {}).keys()) if isinstance(r3_manifest, dict) else []
    if not picked_syms and R3_DIR.exists():
        picked_syms = sorted(p.name for p in R3_DIR.iterdir() if p.is_dir())

    eligible_positives: list[dict[str, Any]] = []
    candidate_traps_sub3_stop: list[dict[str, Any]] = []
    rejected_negatives: list[dict[str, Any]] = []

    raw_fakey_completions = 0
    excluded_by_window = 0

    for sym in picked_syms:
        sym_dir = R3_DIR / sym
        if not sym_dir.is_dir():
            continue

        daily_bars = load_json_safe(sym_dir / "1d.json", {}).get("bars", [])
        h1_bars = load_json_safe(sym_dir / "60m.json", {}).get("bars", [])
        d_trend = trend(daily_bars[-80:]) if len(daily_bars) >= 15 else {"dir": "unknown"}
        h1_trend = trend(h1_bars[-120:]) if len(h1_bars) >= 15 else {"dir": "unknown"}
        h1_breaks = broken_levels(h1_bars[-120:]) if len(h1_bars) >= 15 else {"broken_highs": []}

        for tf in ("15m", "5m"):
            tf_payload = load_json_safe(sym_dir / f"{tf}.json", {})
            bars = tf_payload.get("bars", []) if isinstance(tf_payload, dict) else []
            if len(bars) < 25:
                continue

            for end_idx in range(20, len(bars), 5):
                window_bars = bars[max(0, end_idx - 60) : end_idx + 1]
                cands = to_candles(window_bars)
                if len(cands) < 4:
                    continue

                ms = mother_sequence(cands[-4:])
                if ms.get("state") != "complete" or ms.get("pattern") != "fakey":
                    continue

                raw_fakey_completions += 1
                last_bar = window_bars[-1]
                entry_px = float(last_bar["c"])
                stop_px = float(min(b["l"] for b in window_bars[-4:]))
                if entry_px <= 0 or stop_px <= 0 or stop_px >= entry_px:
                    continue

                stop_pct = ((entry_px - stop_px) / entry_px) * 100.0
                t_start = parse_ts(window_bars[0].get("t")) or float(max(0, end_idx - 60))
                t_end = parse_ts(last_bar.get("t")) or float(end_idx)

                if is_window_exposed(sym, t_start, t_end, exposed_windows):
                    excluded_by_window += 1
                    continue

                htf_bullish = (d_trend.get("dir") == "up") and (h1_trend.get("dir") in ("up", "sideways"))
                has_broken_high = len(h1_breaks.get("broken_highs", [])) > 0
                stop_ok = stop_pct <= 3.0

                record = {
                    "symbol": sym,
                    "timeframe": tf,
                    "cutoff_index": end_idx,
                    "window_start": window_bars[0].get("t"),
                    "window_end": last_bar.get("t"),
                    "entry_ref": round(entry_px, 4),
                    "stop_ref": round(stop_px, 4),
                    "stop_pct": round(stop_pct, 3),
                    "daily_trend": d_trend.get("dir"),
                    "h1_trend": h1_trend.get("dir"),
                    "h1_broken_high_count": len(h1_breaks.get("broken_highs", [])),
                }

                if htf_bullish and has_broken_high and stop_ok:
                    record["label"] = "positive_v1_candidate"
                    record["requires_human_clearance_and_regime_check"] = True
                    eligible_positives.append(record)
                else:
                    reasons: list[str] = []
                    if not htf_bullish:
                        reasons.append(f"HTF_NOT_ALIGNED(1D={d_trend.get('dir')},60m={h1_trend.get('dir')})")
                    if not has_broken_high:
                        reasons.append("NO_60M_BROKEN_HIGH_BUYER_ZONE")
                    if not stop_ok:
                        reasons.append(f"STOP_GT_3PCT({stop_pct:.3f}%)")
                    record["label"] = "negative_v1"
                    record["disqualifiers"] = reasons
                    rejected_negatives.append(record)
                    if stop_ok:
                        candidate_traps_sub3_stop.append(record)

    return {
        "symbols_scanned": len(picked_syms),
        "raw_fakey_completions": raw_fakey_completions,
        "excluded_by_window_exposure": excluded_by_window,
        "eligible_untouched_v1_positives_count": len(eligible_positives),
        "shortfall_vs_15_target": max(0, 15 - len(eligible_positives)),
        "eligible_positives": eligible_positives,
        "sub3pct_stop_traps_count": len(candidate_traps_sub3_stop),
        "sub3pct_stop_traps": candidate_traps_sub3_stop[:50],
        "rejected_negatives_count": len(rejected_negatives),
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    orig_ds = load_json_safe(BENCH_DIR / "dataset_25.json", {})
    if isinstance(orig_ds, dict) and orig_ds:
        preserved = dict(orig_ds)
        preserved["benchmark_status"] = "DIAGNOSTIC_ONLY_NOT_V1_QUALIFIED"
        (OUT_DIR / "dataset_25_diagnostic_preserved.json").write_text(
            json.dumps(preserved, indent=2), encoding="utf-8"
        )

    exposure_ctx = collect_exposed_windows_and_ids()
    (OUT_DIR / "exposure_leakage_report.json").write_text(
        json.dumps(exposure_ctx, indent=2), encoding="utf-8"
    )

    audit_25 = audit_existing_dataset_25(exposure_ctx)
    (OUT_DIR / "audit_dataset_25.json").write_text(
        json.dumps(audit_25, indent=2), encoding="utf-8"
    )

    scan_res = scan_alpaca_sip_r3_v1(exposure_ctx)
    (OUT_DIR / "v1_untouched_scan.json").write_text(
        json.dumps(scan_res, indent=2), encoding="utf-8"
    )

    manifest = {
        "benchmark": "TL-V1-BULLISH-FAKEY-STRICT",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "inference_executed": False,
        "counts": {
            "eligible_untouched_v1_positives": scan_res["eligible_untouched_v1_positives_count"],
            "target_positive_quota": 15,
            "shortfall": scan_res["shortfall_vs_15_target"],
            "sub3pct_stop_traps_available": scan_res["sub3pct_stop_traps_count"],
        },
        "positives": scan_res["eligible_positives"],
        "negatives_and_traps": scan_res["sub3pct_stop_traps"][:25],
    }
    (OUT_DIR / "v1_benchmark_manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )

    review_csv = OUT_DIR / "human_review_sheet.csv"
    with review_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([
            "candidate_type",
            "symbol",
            "timeframe",
            "window_start",
            "window_end",
            "stop_pct",
            "daily_trend",
            "h1_trend",
            "h1_broken_high_count",
            "human_7pt_verdict",
            "disqualifier_or_notes",
        ])
        for row in manifest["positives"]:
            writer.writerow([
                "POSITIVE_V1_CANDIDATE",
                row["symbol"],
                row["timeframe"],
                row["window_start"],
                row["window_end"],
                row["stop_pct"],
                row["daily_trend"],
                row["h1_trend"],
                row["h1_broken_high_count"],
                "PENDING_HUMAN_REVIEW",
                "Verify opposing-zone clearance and market regime",
            ])
        for row in manifest["negatives_and_traps"]:
            writer.writerow([
                "NEGATIVE_TRAP_OR_FAIL",
                row["symbol"],
                row["timeframe"],
                row["window_start"],
                row["window_end"],
                row["stop_pct"],
                row["daily_trend"],
                row["h1_trend"],
                row["h1_broken_high_count"],
                "REJECTED_NEGATIVE",
                "; ".join(row.get("disqualifiers", [])),
            ])

    print(
        json.dumps(
            {
                "out_dir": str(OUT_DIR),
                "dataset_25_audited_cases": len(audit_25),
                "dataset_25_strict_fakey_eligible": sum(1 for r in audit_25 if r["v1_strict_fakey_eligible"]),
                "untouched_v1_positives_found": scan_res["eligible_untouched_v1_positives_count"],
                "shortfall_vs_15": scan_res["shortfall_vs_15_target"],
                "sub3pct_stop_traps": scan_res["sub3pct_stop_traps_count"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()

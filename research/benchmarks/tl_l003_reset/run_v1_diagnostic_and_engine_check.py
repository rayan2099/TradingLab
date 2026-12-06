from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent
for p in (REPO_ROOT / "research" / "tools", REPO_ROOT / "runtime"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from methodology_v12 import Candle, mother_sequence  # type: ignore
from zones import broken_levels, trend  # type: ignore

DATA_ROOT = Path.home() / "TradingLab_Data"
R3_DIR = DATA_ROOT / "alpaca_sip_r3"
OUT_DIR = DATA_ROOT / "benchmarks" / "TL-L003-RESET" / "v1_audit_deliverables"


def load_json(path: Path, default: Any) -> Any:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def inspect_r3_filenames_and_disqualifiers() -> dict[str, Any]:
    # 1. Check actual filenames inside a sample r3 symbol directory
    sample_files: dict[str, list[str]] = {}
    all_dirs = sorted(p for p in R3_DIR.iterdir() if p.is_dir()) if R3_DIR.exists() else []
    for d in all_dirs[:3]:
        sample_files[d.name] = sorted(f.name for f in d.iterdir() if f.is_file())

    # 2. Tally disqualifier counts from v1_untouched_scan.json
    scan = load_json(OUT_DIR / "v1_untouched_scan.json", {})
    reasons = Counter()
    for row in scan.get("sub3pct_stop_traps", []):
        for r in row.get("disqualifiers", []):
            reasons[r.split("(")[0]] += 1

    # 3. Re-scan across ALL 150 r3_universe picked symbols using a 12-bar mother_sequence tail
    #    (supports multi-bar inside + multi-bar break sequences, not just 4 bars)
    r3_u = load_json(DATA_ROOT / "manifests" / "r3_universe.json", {})
    picked = sorted({r["symbol"] for r in r3_u.get("picked", []) if isinstance(r, dict) and "symbol" in r})
    if not picked:
        picked = [d.name for d in all_dirs]

    exposure = load_json(OUT_DIR / "exposure_leakage_report.json", {})
    exposed_windows = exposure.get("exposed_windows", [])

    def exposed(sym: str, s: float, e: float) -> bool:
        for w in exposed_windows:
            if w.get("symbol") == sym and w.get("start") is not None and w.get("end") is not None:
                if max(s, w["start"]) <= min(e, w["end"]):
                    return True
        return False

    multi_bar_candidates: list[dict[str, Any]] = []
    gate_tally = Counter()

    for sym in picked:
        sdir = R3_DIR / sym
        if not sdir.is_dir():
            continue
        d_bars = load_json(sdir / "1d.json", {}).get("bars", [])
        h1_bars = load_json(sdir / "60m.json", {}).get("bars", [])

        for tf in ("15m", "5m"):
            bars = load_json(sdir / f"{tf}.json", {}).get("bars", [])
            if len(bars) < 30:
                continue

            for end_idx in range(25, len(bars), 5):
                win = bars[max(0, end_idx - 80) : end_idx + 1]
                # Test variable mother-sequence lengths (4..10 bars) ending at end_idx
                matched_ms = None
                matched_len = 0
                for seq_len in range(4, 11):
                    sub = win[-seq_len:]
                    cands = [
                        Candle(
                            o=float(b["o"]),
                            h=float(b["h"]),
                            l=float(b["l"]),
                            c=float(b["c"]),
                            session=b.get("session", "regular"),
                            closed=bool(b.get("closed", True)),
                        )
                        for b in sub
                    ]
                    ms = mother_sequence(cands)
                    if ms.get("state") == "complete" and ms.get("pattern") == "fakey" and ms.get("index") == len(cands) - 1:
                        matched_ms = ms
                        matched_len = seq_len
                        break

                if not matched_ms:
                    continue

                gate_tally["raw_fakey_completed"] += 1
                seq_bars = win[-matched_len:]
                entry_px = float(seq_bars[-1]["c"])
                stop_px = float(min(b["l"] for b in seq_bars))
                if entry_px <= 0 or stop_px <= 0 or stop_px >= entry_px:
                    continue

                stop_pct = ((entry_px - stop_px) / entry_px) * 100.0
                if stop_pct > 3.0:
                    gate_tally["fail_stop_gt_3pct"] += 1
                    continue

                cutoff_t = seq_bars[-1].get("t")
                # Strictly causal HTF slices up to cutoff_t
                d_causal = [b for b in d_bars if str(b.get("t", "")) <= str(cutoff_t)][-80:]
                h1_causal = [b for b in h1_bars if str(b.get("t", "")) <= str(cutoff_t)][-120:]

                d_tr = trend(d_causal).get("dir") if len(d_causal) >= 15 else "unknown"
                h1_tr = trend(h1_causal).get("dir") if len(h1_causal) >= 15 else "unknown"
                h1_brk = broken_levels(h1_causal).get("broken_highs", []) if len(h1_causal) >= 15 else []

                if d_tr != "up" or h1_tr not in ("up", "sideways"):
                    gate_tally["fail_htf_alignment"] += 1
                    continue
                if not h1_brk:
                    gate_tally["fail_no_60m_broken_high"] += 1
                    continue

                gate_tally["pass_all_automated_gates"] += 1
                multi_bar_candidates.append({
                    "symbol": sym,
                    "timeframe": tf,
                    "cutoff_index": end_idx,
                    "sequence_bars": matched_len,
                    "window_start": win[0].get("t"),
                    "window_end": cutoff_t,
                    "entry_ref": round(entry_px, 4),
                    "stop_ref": round(stop_px, 4),
                    "stop_pct": round(stop_pct, 3),
                    "daily_trend": d_tr,
                    "h1_trend": h1_tr,
                    "h1_broken_highs": h1_brk[-3:],
                    "observed_low": matched_ms.get("observed_low"),
                    "reference_high": matched_ms.get("reference"),
                })

    return {
        "r3_dir_count": len(all_dirs),
        "sample_symbol_files": sample_files,
        "prior_sub3_trap_reasons": dict(reasons),
        "multi_bar_gate_tally": dict(gate_tally),
        "multi_bar_v1_candidates_count": len(multi_bar_candidates),
        "multi_bar_v1_candidates": multi_bar_candidates[:30],
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    diag = inspect_r3_filenames_and_disqualifiers()
    (OUT_DIR / "v1_diagnostic_breakdown.json").write_text(
        json.dumps(diag, indent=2), encoding="utf-8"
    )
    print(json.dumps({k: v for k, v in diag.items() if k != "multi_bar_v1_candidates"}, indent=2))
    if diag["multi_bar_v1_candidates"]:
        print("First 5 multi-bar V1 candidates:")
        for row in diag["multi_bar_v1_candidates"][:5]:
            print(
                row["symbol"],
                row["timeframe"],
                f"len={row['sequence_bars']}",
                row["window_end"],
                f"stop%={row['stop_pct']}",
                f"1D={row['daily_trend']}",
                f"60m={row['h1_trend']}",
            )


if __name__ == "__main__":
    main()

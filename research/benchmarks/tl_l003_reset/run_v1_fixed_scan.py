from __future__ import annotations

import csv
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent
for p in (REPO_ROOT / "research" / "tools", REPO_ROOT / "runtime"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from methodology_v12 import Candle, mother_sequence  # type: ignore
from zones import broken_levels, swing_points, trend  # type: ignore

DATA_ROOT = Path.home() / "TradingLab_Data"
R3_DIR = DATA_ROOT / "alpaca_sip_r3"
MANIFEST_DIR = DATA_ROOT / "manifests"
BENCH_DIR = DATA_ROOT / "benchmarks" / "TL-L003-RESET"
OUT_DIR = BENCH_DIR / "v1_audit_deliverables"


def load_json(path: Path, default: Any) -> Any:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def parse_ts(val: Any) -> datetime | None:
    if val is None:
        return None
    if isinstance(val, (int, float)):
        sec = val / 1000.0 if val > 1e11 else float(val)
        return datetime.fromtimestamp(sec, tz=timezone.utc)
    if isinstance(val, str):
        s = val.strip().replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(s)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def resample_15m_to_60m_causal(bars_15m: list[dict[str, Any]], cutoff_dt: datetime) -> list[dict[str, Any]]:
    """Causally aggregate completed regular-session 15m bars into 60m buckets strictly before cutoff_dt."""
    buckets: dict[int, list[tuple[datetime, dict[str, Any]]]] = defaultdict(list)
    for b in bars_15m:
        dt = parse_ts(b.get("t"))
        if dt is None:
            continue
        # A 15m bar starting at dt ends at dt + 15m; bucket starts at floor(epoch / 3600) * 3600
        epoch = int(dt.timestamp())
        b_start = (epoch // 3600) * 3600
        b_end_dt = datetime.fromtimestamp(b_start + 3600, tz=timezone.utc)
        # Only include 60m bars that have completely closed by cutoff_dt
        if b_end_dt <= cutoff_dt:
            buckets[b_start].append((dt, b))

    out: list[dict[str, Any]] = []
    for b_start in sorted(buckets.keys()):
        items = sorted(buckets[b_start], key=lambda x: x[0])
        bs = [x[1] for x in items]
        out.append({
            "t": items[0][1]["t"],
            "o": float(bs[0]["o"]),
            "h": max(float(x["h"]) for x in bs),
            "l": min(float(x["l"]) for x in bs),
            "c": float(bs[-1]["c"]),
            "v": sum(float(x.get("v", 0)) for x in bs),
        })
    return out


def collect_exposed_windows() -> list[dict[str, Any]]:
    exposed: list[dict[str, Any]] = []
    # Check experiments, manifests, and prior benchmark datasets
    exp_root = DATA_ROOT / "experiments"
    if exp_root.exists():
        for ds in exp_root.rglob("dataset.json"):
            data = load_json(ds, {})
            rows = data.get("rows", []) if isinstance(data, dict) else []
            if rows:
                sym = ds.parent.name
                ts_list = [parse_ts(r.get("t")) for r in rows]
                ts_clean = [t for t in ts_list if t is not None]
                if ts_clean:
                    exposed.append({
                        "source": str(ds),
                        "symbol": sym,
                        "start": min(ts_clean).timestamp(),
                        "end": max(ts_clean).timestamp(),
                    })
    d25 = load_json(BENCH_DIR / "dataset_25.json", {})
    for c in d25.get("cases", []):
        s = parse_ts(c.get("window_start") or c.get("t_start"))
        e = parse_ts(c.get("window_end") or c.get("t_end"))
        if c.get("symbol") and s and e:
            exposed.append({
                "source": "dataset_25.json",
                "symbol": c["symbol"],
                "start": s.timestamp(),
                "end": e.timestamp(),
            })
    return exposed


def is_window_exposed(sym: str, start_ts: float, end_ts: float, exposed: list[dict[str, Any]]) -> list[str]:
    hits = []
    for w in exposed:
        if w["symbol"] == sym and max(start_ts, w["start"]) <= min(end_ts, w["end"]):
            hits.append(w["source"])
    return sorted(set(hits))


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    r3_u = load_json(MANIFEST_DIR / "r3_universe.json", {})
    picked = sorted({r["symbol"] for r in r3_u.get("picked", []) if isinstance(r, dict) and "symbol" in r})
    exposed_windows = collect_exposed_windows()

    tally = Counter()
    positives: list[dict[str, Any]] = []
    negatives_sub3_traps: list[dict[str, Any]] = []
    negatives_true_fail: list[dict[str, Any]] = []

    for sym in picked:
        sdir = R3_DIR / sym
        if not sdir.is_dir():
            continue
        daily_bars = load_json(sdir / "daily.json", {}).get("bars", [])
        bars_15m = load_json(sdir / "15m.json", {}).get("bars", [])
        if len(daily_bars) < 20 or len(bars_15m) < 40:
            continue

        # Parse daily timestamps once
        daily_parsed = []
        for b in daily_bars:
            dt = parse_ts(b.get("t"))
            if dt is not None:
                daily_parsed.append((dt, b))

        for tf in ("15m", "5m"):
            bars = bars_15m if tf == "15m" else load_json(sdir / "5m.json", {}).get("bars", [])
            if len(bars) < 40:
                continue

            last_accepted_idx = -50
            for end_idx in range(30, len(bars)):
                if end_idx - last_accepted_idx < 12:
                    continue
                win = bars[max(0, end_idx - 80) : end_idx + 1]
                matched_ms = None
                matched_len = 0
                for seq_len in range(4, 10):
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

                tally["raw_fakey_completed"] += 1
                seq_bars = win[-matched_len:]
                entry_px = float(seq_bars[-1]["c"])
                stop_px = float(min(b["l"] for b in seq_bars))
                if entry_px <= 0 or stop_px <= 0 or stop_px >= entry_px:
                    continue

                stop_pct = ((entry_px - stop_px) / entry_px) * 100.0
                win_start_dt = parse_ts(win[0].get("t"))
                cutoff_dt = parse_ts(seq_bars[-1].get("t"))
                if win_start_dt is None or cutoff_dt is None:
                    continue

                # Strictly causal daily bars: only days strictly before cutoff calendar date
                cutoff_date = cutoff_dt.date()
                d_causal = [b for dt, b in daily_parsed if dt.date() < cutoff_date][-80:]
                # Strictly causal 60m bars aggregated from closed 15m buckets <= cutoff_dt
                h1_causal = resample_15m_to_60m_causal(bars_15m, cutoff_dt)[-120:]

                d_tr = trend(d_causal).get("dir") if len(d_causal) >= 15 else "unknown"
                h1_tr = trend(h1_causal).get("dir") if len(h1_causal) >= 15 else "unknown"
                h1_brk = broken_levels(h1_causal).get("broken_highs", []) if len(h1_causal) >= 15 else []
                d_brk = broken_levels(d_causal).get("broken_highs", []) if len(d_causal) >= 15 else []

                # Buyer-zone check: 60m or 1D broken high retested or supporting below/at signal low
                valid_60m_zones = [
                    z for z in h1_brk
                    if z["retested"] and abs(stop_px - z["price"]) / entry_px <= 0.03
                ]

                # Opposing resistance clearance: nearest 60m/1D swing high above entry >= 2R away
                risk_per_share = entry_px - stop_px
                h1_sw_highs = [
                    h["price"] for h in swing_points(h1_causal).get("highs", [])
                    if h["price"] > entry_px
                ] if len(h1_causal) >= 15 else []
                nearest_res = min(h1_sw_highs) if h1_sw_highs else None
                rr_to_res = ((nearest_res - entry_px) / risk_per_share) if nearest_res else 99.0

                disqualifiers: list[str] = []
                if stop_pct > 3.0:
                    disqualifiers.append(f"STOP_GT_3PCT({stop_pct:.2f}%)")
                if d_tr != "up" or h1_tr not in ("up", "sideways"):
                    disqualifiers.append(f"HTF_NOT_ALIGNED(1D={d_tr},60m={h1_tr})")
                if not valid_60m_zones:
                    disqualifiers.append("NO_60M_BROKEN_HIGH_RETEST_BUYER_ZONE")
                if rr_to_res < 2.0:
                    disqualifiers.append(f"OPPOSING_RESISTANCE_LT_2R({rr_to_res:.2f}R)")

                leak_sources = is_window_exposed(sym, win_start_dt.timestamp(), cutoff_dt.timestamp(), exposed_windows)
                if leak_sources:
                    disqualifiers.append(f"PRIOR_WINDOW_EXPOSURE({','.join(leak_sources)})")

                rec = {
                    "symbol": sym,
                    "timeframe": tf,
                    "cutoff_index": end_idx,
                    "sequence_bars": matched_len,
                    "window_start": win[0].get("t"),
                    "window_end": seq_bars[-1].get("t"),
                    "entry_ref": round(entry_px, 4),
                    "stop_ref": round(stop_px, 4),
                    "stop_pct": round(stop_pct, 3),
                    "daily_trend": d_tr,
                    "h1_trend": h1_tr,
                    "matched_60m_zones": valid_60m_zones[-2:],
                    "nearest_60m_resistance": nearest_res,
                    "rr_to_resistance": round(rr_to_res, 2) if nearest_res else None,
                    "observed_low": matched_ms.get("observed_low"),
                    "mother_high": matched_ms.get("reference"),
                    "disqualifiers": disqualifiers,
                }

                if not disqualifiers:
                    tally["eligible_untouched_v1_positive"] += 1
                    positives.append(rec)
                    last_accepted_idx = end_idx
                else:
                    for dq in disqualifiers:
                        tally[f"dq_{dq.split('(')[0]}"] += 1
                    if stop_pct <= 3.0 and len(negatives_sub3_traps) < 50:
                        negatives_sub3_traps.append(rec)
                    elif stop_pct > 3.0 and len(negatives_true_fail) < 50:
                        negatives_true_fail.append(rec)

    summary = {
        "tally": dict(tally),
        "eligible_untouched_v1_positives_count": len(positives),
        "shortfall_vs_15_target": max(0, 15 - len(positives)),
        "sub3pct_stop_traps_saved": len(negatives_sub3_traps),
        "gt3pct_stop_failures_saved": len(negatives_true_fail),
    }
    (OUT_DIR / "v1_untouched_counts.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (OUT_DIR / "v1_untouched_candidates.json").write_text(
        json.dumps(
            {
                "summary": summary,
                "eligible_positives": positives,
                "negatives_sub3_traps": negatives_sub3_traps,
                "negatives_gt3_failures": negatives_true_fail,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(json.dumps(summary, indent=2))
    if positives:
        print("Sample untouched V1 positives (up to 15):")
        for p in positives[:15]:
            print(
                p["symbol"],
                p["timeframe"],
                p["window_end"],
                f"stop%={p['stop_pct']}",
                f"1D={p['daily_trend']}",
                f"60m={p['h1_trend']}",
                f"RR={p['rr_to_resistance']}",
            )


if __name__ == "__main__":
    main()

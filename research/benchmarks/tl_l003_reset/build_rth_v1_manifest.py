from __future__ import annotations

import csv
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, time, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

REPO_ROOT = Path(__file__).resolve().parent
for p in (REPO_ROOT / "research" / "tools", REPO_ROOT / "runtime"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from methodology_v12 import Candle, mother_sequence  # type: ignore
from qualification_v5 import evaluate as qv5_evaluate  # type: ignore
from ptdp import AccountState, Gate, ReportStore  # type: ignore
from ptdp_builder import build_long_report  # type: ignore
from zones import broken_levels, swing_points, trend  # type: ignore

ET = ZoneInfo("America/New_York")
RTH_OPEN = time(9, 30)
RTH_CLOSE = time(16, 0)

DATA_ROOT = Path.home() / "TradingLab_Data"
R3_DIR = DATA_ROOT / "alpaca_sip_r3"
MANIFEST_DIR = DATA_ROOT / "manifests"
BENCH_DIR = DATA_ROOT / "benchmarks" / "TL-L003-RESET"
OUT_DIR = BENCH_DIR / "v1_audit_deliverables"
CHART_DIR = OUT_DIR / "charts"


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


def is_rth_bar(dt_utc: datetime, tf_minutes: int) -> bool:
    dt_et = dt_utc.astimezone(ET)
    if dt_et.weekday() >= 5:
        return False
    t_start = dt_et.time()
    end_mins = dt_et.hour * 60 + dt_et.minute + tf_minutes
    return t_start >= RTH_OPEN and end_mins <= (16 * 60)


def filter_rth(bars: list[dict[str, Any]], tf_minutes: int) -> list[tuple[datetime, dict[str, Any]]]:
    out = []
    for b in bars:
        dt = parse_ts(b.get("t"))
        if dt is not None and is_rth_bar(dt, tf_minutes):
            out.append((dt, b))
    return out


def precompute_60m_rth(rth_15m: list[tuple[datetime, dict[str, Any]]]) -> list[tuple[float, dict[str, Any]]]:
    """Precompute completed RTH 60m bars once per symbol, tagged with their close UTC epoch."""
    buckets: dict[tuple[Any, int], list[tuple[datetime, dict[str, Any]]]] = defaultdict(list)
    for dt_utc, b in rth_15m:
        dt_et = dt_utc.astimezone(ET)
        mins_from_open = (dt_et.hour * 60 + dt_et.minute) - 570
        if 0 <= mins_from_open < 360:
            buckets[(dt_et.date(), mins_from_open // 60)].append((dt_utc, b))
    out: list[tuple[float, dict[str, Any]]] = []
    for key in sorted(buckets.keys()):
        items = sorted(buckets[key], key=lambda x: x[0])
        if len(items) < 4:
            continue
        bs = [x[1] for x in items]
        close_epoch = items[-1][0].timestamp() + 900.0
        out.append((close_epoch, {
            "t": bs[0]["t"],
            "o": float(bs[0]["o"]),
            "h": max(float(x["h"]) for x in bs),
            "l": min(float(x["l"]) for x in bs),
            "c": float(bs[-1]["c"]),
            "v": sum(float(x.get("v", 0)) for x in bs),
        }))
    return out


def collect_exposed_windows() -> list[dict[str, Any]]:
    exposed: list[dict[str, Any]] = []
    exp_root = DATA_ROOT / "experiments"
    if exp_root.exists():
        for ds in exp_root.rglob("dataset.json"):
            data = load_json(ds, {})
            rows = data.get("rows", []) if isinstance(data, dict) else []
            ts_clean = [t for t in (parse_ts(r.get("t")) for r in rows) if t is not None]
            if ts_clean:
                exposed.append({
                    "source": str(ds.relative_to(DATA_ROOT)),
                    "symbol": ds.parent.name,
                    "start": min(ts_clean).timestamp(),
                    "end": max(ts_clean).timestamp(),
                })
    d25 = load_json(BENCH_DIR / "dataset_25.json", {})
    for c in d25.get("cases", []):
        s = parse_ts(c.get("window_start") or c.get("t_start"))
        e = parse_ts(c.get("window_end") or c.get("t_end"))
        if c.get("symbol") and s and e:
            exposed.append({
                "source": "benchmarks/TL-L003-RESET/dataset_25.json",
                "symbol": c["symbol"],
                "start": s.timestamp(),
                "end": e.timestamp(),
            })
    return exposed


def is_window_exposed(sym: str, start_ts: float, end_ts: float, exposed: list[dict[str, Any]]) -> list[str]:
    return sorted({
        w["source"]
        for w in exposed
        if w["symbol"] == sym and max(start_ts, w["start"]) <= min(end_ts, w["end"])
    })


def render_precutoff_chart(case_id: str, sym: str, tf: str, bars: list[dict[str, Any]], entry_px: float, stop_px: float) -> str:
    CHART_DIR.mkdir(parents=True, exist_ok=True)
    out_path = CHART_DIR / f"{case_id}_{sym}_{tf}.png"
    fig, ax = plt.subplots(figsize=(10, 4.5), dpi=130)
    for idx, b in enumerate(bars):
        o, h, l, c = float(b["o"]), float(b["h"]), float(b["l"]), float(b["c"])
        color = "#16a34a" if c >= o else "#dc2626"
        ax.plot([idx, idx], [l, h], color=color, linewidth=1.0)
        lo_body, hi_body = min(o, c), max(o, c)
        ax.bar(idx, max(hi_body - lo_body, 1e-4), bottom=lo_body, width=0.6, color=color, edgecolor=color)
    ax.axhline(entry_px, color="#2563eb", linestyle="--", linewidth=1.0, label=f"Entry Ref {entry_px:.2f}")
    ax.axhline(stop_px, color="#ea580c", linestyle=":", linewidth=1.0, label=f"Stop Ref {stop_px:.2f}")
    ax.set_title(f"{case_id} | {sym} ({tf} RTH Pre-Cutoff) | Cutoff: {bars[-1]['t']}")
    ax.legend(loc="upper left", fontsize=8)
    ax.grid(alpha=0.2)
    fig.tight_layout()
    fig.savefig(out_path)
    plt.close(fig)
    return str(out_path.relative_to(OUT_DIR))


class StaticProvider:
    def __init__(self, cutoff: str, frames: dict[int, list[dict[str, Any]]]):
        self.cutoff = cutoff
        self._frames = frames

    def read_frame(self, frame: int) -> list[dict[str, Any]]:
        return self._frames.get(frame, [])


def enrich_bars(bars: list[dict[str, Any]], tf_minutes: int) -> list[dict[str, Any]]:
    out = []
    for b in bars:
        dt = parse_ts(b["t"])
        end_iso = datetime.fromtimestamp(dt.timestamp() + tf_minutes * 60, tz=timezone.utc).isoformat().replace("+00:00", "Z") if dt else b["t"]
        out.append({
            "t": b["t"],
            "end": end_iso,
            "o": float(b["o"]),
            "h": float(b["h"]),
            "l": float(b["l"]),
            "c": float(b["c"]),
            "v": float(b.get("v", 0)),
            "session": "regular",
            "closed": True,
            "short_session_bar": False,
        })
    return out


def run_offline_engines(case: dict[str, Any], win_bars: list[dict[str, Any]], h1_bars: list[dict[str, Any]], d_bars: list[dict[str, Any]]) -> dict[str, Any]:
    tf_min = 15 if case["timeframe"] == "15m" else 5
    seq_len = case["sequence_bars"]
    e_win = enrich_bars(win_bars, tf_min)
    e_h1 = enrich_bars(h1_bars, 60)
    e_d = enrich_bars(d_bars, 1440)
    seq = e_win[-seq_len:]
    cutoff = seq[-1]["end"]

    provider = StaticProvider(cutoff, {tf_min: e_win, 60: e_h1, 1440: e_d})
    cand = {
        "symbol": case["symbol"],
        "frame": tf_min,
        "pattern": "fakey",
        "course_rule": "pattern.fakey",
        "previous_t": seq[0]["t"],
        "t": seq[-1]["t"],
        "known_at": cutoff,
        "reference": case["mother_high"] or seq[0]["h"],
    }
    try:
        qv5_res = qv5_evaluate(provider, cand)
        qv5_summary = {
            "status": qv5_res.get("status"),
            "decision": qv5_res.get("decision"),
            "pattern_geometry": qv5_res.get("gates", {}).get("pattern_geometry", {}).get("state"),
            "zone_contacts": len(qv5_res.get("gates", {}).get("zone", {}).get("contacts", [])),
        }
    except Exception as exc:
        qv5_summary = {"status": "error", "error": str(exc)}

    try:
        store = ReportStore(OUT_DIR / "ptdp_journal_offline")
        gate = Gate(store)
        entry_px = case["entry_ref"]
        stop_px = case["stop_ref"]
        target_px = round(entry_px + 2.0 * (entry_px - stop_px), 4)
        report = build_long_report(
            report_id=f"RPT-{case['case_id']}",
            mode="historical_experiment",
            protocol="EXP-V1-AUDIT",
            symbol=case["symbol"],
            asset_name=case["symbol"],
            market="US",
            currency="USD",
            price=entry_px,
            tf_minutes=tf_min,
            zone={"lo": stop_px, "hi": entry_px, "type_ar": "قمة مكسورة معاد اختبارها", "rule_id": "zone.broken_high"},
            pattern_rule="pattern.fakey",
            pattern_bars=seq,
            volume_rank="high",
            seller_zone=None,
            orders=[{"price": entry_px, "shares": 10}],
            stop=stop_px,
            target=target_px,
            cutoff=cutoff,
            now=cutoff,
        )
        acct = AccountState(equity=100000.0, peak_equity=100000.0, cash=100000.0)
        rev = gate.submit(report, acct, now=datetime.fromisoformat(cutoff.replace("Z", "+00:00")))
        ptdp_summary = {"ok": rev.ok, "errors": rev.errors[:3], "warnings": rev.warnings[:3]}
    except Exception as exc:
        ptdp_summary = {"ok": False, "error": str(exc)}

    return {"qualification_v5": qv5_summary, "ptdp_gate": ptdp_summary}


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    r3_u = load_json(MANIFEST_DIR / "r3_universe.json", {})
    picked = sorted({r["symbol"] for r in r3_u.get("picked", []) if isinstance(r, dict) and "symbol" in r})
    exposed_windows = collect_exposed_windows()

    tally = Counter()
    positives_by_sym: dict[str, dict[str, Any]] = {}
    neg_sub3_by_sym: dict[str, dict[str, Any]] = {}
    neg_gt3_by_sym: dict[str, dict[str, Any]] = {}
    win_cache: dict[str, tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]] = {}

    for sym in picked:
        sdir = R3_DIR / sym
        if not sdir.is_dir():
            continue
        daily_bars = load_json(sdir / "daily.json", {}).get("bars", [])
        raw_15m = load_json(sdir / "15m.json", {}).get("bars", [])
        rth_15m = filter_rth(raw_15m, 15)
        if len(daily_bars) < 20 or len(rth_15m) < 40:
            continue

        daily_parsed = [(dt.date(), b) for b in daily_bars if (dt := parse_ts(b.get("t"))) is not None]
        h1_precomp = precompute_60m_rth(rth_15m)

        for tf, tf_min in (("15m", 15), ("5m", 5)):
            rth_pairs = rth_15m if tf == "15m" else filter_rth(load_json(sdir / "5m.json", {}).get("bars", []), 5)
            bars = [b for _, b in rth_pairs]
            if len(bars) < 40:
                continue

            for end_idx in range(30, len(bars)):
                win = bars[max(0, end_idx - 60) : end_idx + 1]
                matched_ms = None
                matched_len = 0
                for seq_len in range(4, 9):
                    sub = win[-seq_len:]
                    cands = [
                        Candle(o=float(b["o"]), h=float(b["h"]), l=float(b["l"]), c=float(b["c"]), session="regular", closed=True)
                        for b in sub
                    ]
                    ms = mother_sequence(cands)
                    if ms.get("state") == "complete" and ms.get("pattern") == "fakey" and ms.get("index") == len(cands) - 1:
                        matched_ms = ms
                        matched_len = seq_len
                        break
                if not matched_ms:
                    continue

                tally["rth_raw_fakey_completed"] += 1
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

                c_date = cutoff_dt.date()
                c_epoch = cutoff_dt.timestamp()
                d_causal = [b for d_dt, b in daily_parsed if d_dt < c_date][-80:]
                h1_causal = [b for ep, b in h1_precomp if ep <= c_epoch][-120:]

                d_tr = trend(d_causal).get("dir") if len(d_causal) >= 15 else "unknown"
                h1_tr = trend(h1_causal).get("dir") if len(h1_causal) >= 15 else "unknown"
                h1_brk = broken_levels(h1_causal).get("broken_highs", []) if len(h1_causal) >= 15 else []
                valid_60m_zones = [
                    z for z in h1_brk
                    if z["retested"] and abs(stop_px - z["price"]) / entry_px <= 0.03
                ]

                risk_per_share = entry_px - stop_px
                h1_sw_highs = [
                    h["price"] for h in swing_points(h1_causal).get("highs", [])
                    if h["price"] > entry_px
                ] if len(h1_causal) >= 15 else []
                nearest_res = min(h1_sw_highs) if h1_sw_highs else None
                rr_to_res = ((nearest_res - entry_px) / risk_per_share) if nearest_res else None

                disqualifiers: list[str] = []
                if stop_pct > 3.0:
                    disqualifiers.append(f"STOP_GT_3PCT({stop_pct:.2f}%)")
                if d_tr != "up" or h1_tr not in ("up", "sideways"):
                    disqualifiers.append(f"HTF_NOT_ALIGNED(1D={d_tr},60m={h1_tr})")
                if not valid_60m_zones:
                    disqualifiers.append("NO_60M_BROKEN_HIGH_RETEST_BUYER_ZONE")
                if rr_to_res is None or rr_to_res < 2.0:
                    disqualifiers.append(f"OPPOSING_RESISTANCE_LT_2R({rr_to_res if rr_to_res is not None else 'NONE'})")

                leak_sources = is_window_exposed(sym, win_start_dt.timestamp(), cutoff_dt.timestamp(), exposed_windows)
                if leak_sources:
                    disqualifiers.append(f"PRIOR_WINDOW_EXPOSURE({','.join(leak_sources)})")

                rec = {
                    "symbol": sym,
                    "timeframe": tf,
                    "session_verified": "RTH_0930_1600_ET",
                    "cutoff_index": end_idx,
                    "sequence_bars": matched_len,
                    "window_start": win[0]["t"],
                    "window_end": seq_bars[-1]["t"],
                    "entry_ref": round(entry_px, 4),
                    "stop_ref": round(stop_px, 4),
                    "stop_pct": round(stop_pct, 3),
                    "daily_trend": d_tr,
                    "h1_trend": h1_tr,
                    "matched_60m_zones": valid_60m_zones[-2:],
                    "nearest_60m_resistance": nearest_res,
                    "rr_to_resistance": round(rr_to_res, 2) if rr_to_res is not None else None,
                    "mother_high": matched_ms.get("reference"),
                    "observed_low": matched_ms.get("observed_low"),
                    "disqualifiers": disqualifiers,
                }

                if not disqualifiers:
                    tally["eligible_untouched_rth_v1_positive"] += 1
                    if sym not in positives_by_sym:
                        positives_by_sym[sym] = rec
                        win_cache[f"POS:{sym}"] = (win, h1_causal, d_causal)
                else:
                    for dq in disqualifiers:
                        tally[f"dq_{dq.split('(')[0]}"] += 1
                    if not leak_sources:
                        if stop_pct <= 3.0 and sym not in positives_by_sym and sym not in neg_sub3_by_sym:
                            neg_sub3_by_sym[sym] = rec
                            win_cache[f"NEG_SUB3:{sym}"] = (win, h1_causal, d_causal)
                        elif stop_pct > 3.0 and sym not in positives_by_sym and sym not in neg_gt3_by_sym:
                            neg_gt3_by_sym[sym] = rec
                            win_cache[f"NEG_GT3:{sym}"] = (win, h1_causal, d_causal)

    selected_pos = list(positives_by_sym.values())[:15]
    selected_neg = list(neg_sub3_by_sym.values())[:5] + list(neg_gt3_by_sym.values())[:5]

    manifest_cases: list[dict[str, Any]] = []
    engine_comparisons: list[dict[str, Any]] = []

    for idx, item in enumerate(selected_pos, 1):
        cid = f"V1-POS-{idx:02d}"
        win, h1_c, d_c = win_cache[f"POS:{item['symbol']}"]
        chart_rel = render_precutoff_chart(cid, item["symbol"], item["timeframe"], win, item["entry_ref"], item["stop_ref"])
        entry = {"case_id": cid, "ground_truth_label": "POSITIVE", "chart_path": chart_rel, **item}
        manifest_cases.append(entry)
        engine_comparisons.append({"case_id": cid, "ground_truth": "POSITIVE", **run_offline_engines(entry, win, h1_c, d_c)})

    for idx, item in enumerate(selected_neg, 1):
        cid = f"V1-NEG-{idx:02d}"
        cache_key = f"NEG_SUB3:{item['symbol']}" if item["stop_pct"] <= 3.0 else f"NEG_GT3:{item['symbol']}"
        win, h1_c, d_c = win_cache[cache_key]
        chart_rel = render_precutoff_chart(cid, item["symbol"], item["timeframe"], win, item["entry_ref"], item["stop_ref"])
        entry = {"case_id": cid, "ground_truth_label": "NEGATIVE", "chart_path": chart_rel, **item}
        manifest_cases.append(entry)
        engine_comparisons.append({"case_id": cid, "ground_truth": "NEGATIVE", **run_offline_engines(entry, win, h1_c, d_c)})

    manifest = {
        "benchmark": "TL-L003-RESET-V1-CLEAN",
        "session_filter": "RTH_0930_1600_ET_ONLY",
        "untouched_rth_v1_positives_total": tally["eligible_untouched_rth_v1_positive"],
        "unique_symbols_with_rth_v1_positive": len(positives_by_sym),
        "selected_positives": len(selected_pos),
        "selected_negatives": len(selected_neg),
        "cases": manifest_cases,
    }
    (OUT_DIR / "v1_benchmark_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (OUT_DIR / "engine_vs_ground_truth_offline.json").write_text(json.dumps(engine_comparisons, indent=2), encoding="utf-8")

    with (OUT_DIR / "human_review_sheet.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([
            "case_id", "ground_truth_label", "symbol", "timeframe", "session_verified",
            "window_start", "window_end", "entry_ref", "stop_ref", "stop_pct",
            "daily_trend", "h1_trend", "rr_to_resistance", "disqualifiers", "chart_path", "human_verdict", "human_notes"
        ])
        for c in manifest_cases:
            w.writerow([
                c["case_id"], c["ground_truth_label"], c["symbol"], c["timeframe"], c["session_verified"],
                c["window_start"], c["window_end"], c["entry_ref"], c["stop_ref"], c["stop_pct"],
                c["daily_trend"], c["h1_trend"], c["rr_to_resistance"], "; ".join(c["disqualifiers"]), c["chart_path"], "", ""
            ])

    print(json.dumps({
        "tally": dict(tally),
        "unique_symbols_with_rth_v1_positive": len(positives_by_sym),
        "manifest_total_cases": len(manifest_cases),
        "manifest_positives": len(selected_pos),
        "manifest_negatives": len(selected_neg),
        "out_dir": str(OUT_DIR),
    }, indent=2))
    for c in manifest_cases:
        print(c["case_id"], c["ground_truth_label"], c["symbol"], c["timeframe"], c["window_end"], f"stop%={c['stop_pct']}", f"RR={c['rr_to_resistance']}", c["disqualifiers"])


if __name__ == "__main__":
    main()

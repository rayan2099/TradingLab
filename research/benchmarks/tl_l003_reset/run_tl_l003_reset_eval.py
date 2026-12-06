from __future__ import annotations

import json
import sys
from collections import defaultdict
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

REPO_ROOT = Path(__file__).resolve().parent
RUNTIME_DIR = REPO_ROOT / "runtime"
RESEARCH_TOOLS_DIR = REPO_ROOT / "research" / "tools"
for p in (str(RUNTIME_DIR), str(RESEARCH_TOOLS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

import methodology_v12  # type: ignore
import ptdp  # type: ignore
import ptdp_builder  # type: ignore
import qualification_v5  # type: ignore
import zones  # type: ignore

ET = ZoneInfo("America/New_York")
AUDIT_DIR = Path.home() / "TradingLab_Data" / "benchmarks" / "TL-L003-RESET" / "v1_audit_deliverables"
R3_DIR = Path.home() / "TradingLab_Data" / "alpaca_sip_r3"
OUT_DIR = Path.home() / "TradingLab_Data" / "benchmarks" / "TL-L003-RESET" / "eval_results"


def parse_iso_to_dt(ts_str: str) -> datetime:
    dt = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ZoneInfo("UTC"))
    return dt


def iso_to_ms(ts_str: str) -> int:
    return int(parse_iso_to_dt(ts_str).timestamp() * 1000)


def is_rth_ms(t_ms: int) -> bool:
    dt_et = datetime.fromtimestamp(t_ms / 1000.0, tz=ET)
    return dt_et.weekday() < 5 and time(9, 30) <= dt_et.time() < time(16, 0)


def load_rth_bars(sym: str, tf_name: str, step_ms: int, intraday: bool = True) -> list[dict]:
    path = R3_DIR / sym / f"{tf_name}.json"
    if not path.exists():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    out = []
    for b in payload.get("bars", []):
        t_ms = iso_to_ms(b["t"])
        if intraday and not is_rth_ms(t_ms):
            continue
        out.append(
            {
                "t": t_ms,
                "end": t_ms + step_ms,
                "o": float(b["o"]),
                "h": float(b["h"]),
                "l": float(b["l"]),
                "c": float(b["c"]),
                "v": float(b.get("v", 0.0)),
                "short_session_bar": False,
            }
        )
    return out


class CausalOfflinePlatform:
    def __init__(self, frames: dict[int, list[dict]], cutoff_ms: int):
        self._frames = frames
        self.cutoff = cutoff_ms

    def read_frame(self, frame_min: int) -> list[dict]:
        return [b for b in self._frames.get(frame_min, []) if b["end"] <= self.cutoff]


def evaluate_arm_a(case: dict, window_bars: list[dict]) -> dict:
    # Arm A: raw heuristic without HTF/zone/3%-stop rule enforcement
    closes = [b["c"] for b in window_bars[-15:]]
    recent_lift = bool(len(closes) >= 2 and closes[-1] > closes[0])
    pred = "POSITIVE" if recent_lift else "NEGATIVE"
    return {
        "arm": "A",
        "prediction": pred,
        "confidence": "low_heuristic",
        "notes": "Raw window close drift only; no registry rules, zones, or risk cap.",
    }


def evaluate_arm_b(case: dict) -> dict:
    # Arm B: applies V1 rulebook criteria directly from case facts without deterministic zone/sequence re-check
    stop_ok = float(case.get("stop_pct", 999.0)) <= 3.0
    htf_ok = case.get("daily_trend") == "up" and case.get("h1_trend") in ("up", "sideways")
    zone_ok = bool(case.get("matched_60m_zones"))
    rr = case.get("rr_to_resistance")
    rr_ok = rr is not None and float(rr) >= 2.0
    passed = stop_ok and htf_ok and zone_ok and rr_ok
    return {
        "arm": "B",
        "prediction": "POSITIVE" if passed else "NEGATIVE",
        "checks": {
            "stop_le_3pct": stop_ok,
            "htf_uptrend": htf_ok,
            "zone_60m_broken_high": zone_ok,
            "resistance_rr_ok": rr_ok,
        },
    }


def evaluate_arm_c(case: dict, tf_bars: list[dict], d_bars: list[dict], h1_bars: list[dict]) -> dict:
    # Arm C: deterministic sequence geometry + deterministic zone/trend observations + V1 rule checks
    pat_len = int(case.get("sequence_bars", 4))
    pat_slice = tf_bars[-pat_len:] if len(tf_bars) >= pat_len else tf_bars
    candles = [
        methodology_v12.Candle(
            float(b["o"]),
            float(b["h"]),
            float(b["l"]),
            float(b["c"]),
            session="regular",
            closed=True,
        )
        for b in pat_slice
    ]
    ms = methodology_v12.mother_sequence(candles) if len(candles) >= 2 else {"state": "invalid"}
    seq_complete = ms.get("state") == "complete" and ms.get("pattern") in ("inside", "fakey")

    d_obs = zones.observe(d_bars[-80:]) if len(d_bars) >= 12 else {"trend": {"dir": "unknown"}}
    h1_obs = zones.observe(h1_bars[-120:]) if len(h1_bars) >= 12 else {"trend": {"dir": "unknown"}}

    stop_ok = float(case.get("stop_pct", 999.0)) <= 3.0
    htf_ok = case.get("daily_trend") == "up" and case.get("h1_trend") in ("up", "sideways")
    zone_ok = bool(case.get("matched_60m_zones"))
    rr = case.get("rr_to_resistance")
    rr_ok = rr is not None and float(rr) >= 2.0

    passed = seq_complete and stop_ok and htf_ok and zone_ok and rr_ok
    return {
        "arm": "C",
        "prediction": "POSITIVE" if passed else "NEGATIVE",
        "sequence_state": ms.get("state"),
        "sequence_pattern": ms.get("pattern"),
        "zones_daily_dir": d_obs.get("trend", {}).get("dir"),
        "zones_h1_dir": h1_obs.get("trend", {}).get("dir"),
    }


def evaluate_arm_d(
    case: dict,
    platform: CausalOfflinePlatform,
    tf_min: int,
    tf_bars: list[dict],
    gate: ptdp.Gate,
    cutoff_iso: str,
) -> dict:
    # Arm D: qualification_v5 + V1 methodology filter + ptdp_builder + ptdp.Gate
    pat_len = int(case.get("sequence_bars", 4))
    pat_slice = tf_bars[-pat_len:] if len(tf_bars) >= pat_len else tf_bars
    q_geom = "REJECTED"
    q_error = None
    if pat_slice:
        cand = {
            "frame": tf_min,
            "previous_t": pat_slice[0]["t"],
            "t": pat_slice[-1]["t"],
            "known_at": pat_slice[-1]["end"],
            "pattern": "fakey",
            "reference": float(case["mother_high"]),
            "course_rule": "pattern.fakey",
        }
        try:
            q_res = qualification_v5.evaluate(platform, cand)
            q_geom = q_res["gates"]["pattern_geometry"]["state"]
        except Exception as exc:
            q_error = str(exc)

    stop_ok = float(case.get("stop_pct", 999.0)) <= 3.0
    htf_ok = case.get("daily_trend") == "up" and case.get("h1_trend") in ("up", "sideways")
    zone_ok = bool(case.get("matched_60m_zones"))
    rr = case.get("rr_to_resistance")
    rr_ok = rr is not None and float(rr) >= 2.0
    v1_pass = stop_ok and htf_ok and zone_ok and rr_ok

    entry = float(case["entry_ref"])
    stop = float(case["stop_ref"])
    risk_per_share = max(entry - stop, 0.01)
    target = round(entry + 2.0 * risk_per_share, 4)

    m_zones = case.get("matched_60m_zones") or []
    z0 = m_zones[0] if m_zones else {}
    zone_lo = float(z0.get("lo", stop))
    zone_hi = max(float(z0.get("hi", entry)), zone_lo + 0.01)

    opp_res = case.get("nearest_60m_resistance")
    seller_zone = None
    if isinstance(opp_res, dict) and opp_res.get("price") is not None:
        r_price = float(opp_res["price"])
        seller_zone = {
            "lo": r_price,
            "hi": round(r_price * 1.005, 4),
            "type_ar": "قمة سابقة",
            "rule_id": "zone.prior_high",
            "timeframe": "ساعة",
        }

    candle_isos = [
        datetime.fromtimestamp(b["t"] / 1000.0, tz=ZoneInfo("UTC")).isoformat()
        for b in pat_slice
    ] or [cutoff_iso]

    report = ptdp_builder.build_long_report(
        report_id=f"TL-L003-{case['case_id']}",
        mode="historical_experiment",
        protocol="practice-round3",
        symbol=case["symbol"],
        asset_name=case["symbol"],
        market="US",
        currency="USD",
        price=entry,
        analysis_time=cutoff_iso,
        data_cutoff=cutoff_iso,
        timezone="America/New_York",
        data_source="Alpaca SIP RTH",
        zone={
            "lo": zone_lo,
            "hi": zone_hi,
            "rule_id": "zone.broken_high",
            "type_ar": "قمة مكسورة أعيد اختبارها",
            "timeframe": "ساعة",
            "formed": cutoff_iso,
        },
        trigger={
            "rule_id": "pattern.fakey",
            "tf": tf_min,
            "at": cutoff_iso,
            "level": float(case["mother_high"]),
            "candles": candle_isos,
            "volume_ar": "حجم التداول ضمن الفحص الآلي",
            "detail_ar": "اكتمال نموذج الفيكي الصاعد بعد كسر قاع الشمعة الأم والإغلاق أعلى قمتها",
        },
        stop=stop,
        target=target,
        equity=100000.0,
        cash=100000.0,
        costs={"commission_fixed": 0.0, "commission_pct": 0.0, "slippage_pct": 0.0005},
        seller_zone=seller_zone,
        trend_ar=(
            f"الاتجاه اليومي { {'up': 'صاعد', 'down': 'هابط', 'sideways': 'عرضي'}.get(str(case.get('daily_trend')), 'غير محدد') } "
            f"واتجاه الساعة { {'up': 'صاعد', 'down': 'هابط', 'sideways': 'عرضي'}.get(str(case.get('h1_trend')), 'غير محدد') }"
        ),
    )

    review = gate.submit(
        report,
        ptdp.AccountState(equity=100000.0, peak_equity=100000.0, cash=100000.0),
        now=cutoff_iso,
    )

    pred = "POSITIVE" if (v1_pass and review.ok) else "NEGATIVE"
    return {
        "arm": "D",
        "prediction": pred,
        "q_v5_pattern_geometry": q_geom,
        "q_v5_error": q_error,
        "v1_pass": v1_pass,
        "ptdp_ok": bool(review.ok),
        "ptdp_errors": list(review.errors),
    }


def compute_metrics(rows: list[dict], arm: str) -> dict:
    tp = fp = tn = fn = 0
    gate_pass = 0
    gate_total = 0
    for r in rows:
        gt = r["ground_truth"]
        pred = r["arms"][arm]["prediction"]
        if gt == "POSITIVE" and pred == "POSITIVE":
            tp += 1
        elif gt == "NEGATIVE" and pred == "POSITIVE":
            fp += 1
        elif gt == "NEGATIVE" and pred == "NEGATIVE":
            tn += 1
        elif gt == "POSITIVE" and pred == "NEGATIVE":
            fn += 1
        if arm == "D":
            gate_total += 1
            if r["arms"]["D"].get("ptdp_ok"):
                gate_pass += 1

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    accuracy = (tp + tn) / len(rows) if rows else 0.0
    out = {
        "arm": arm,
        "total": len(rows),
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "accuracy": round(accuracy, 4),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
    }
    if arm == "D":
        out["ptdp_gate_pass_rate"] = round(gate_pass / gate_total, 4) if gate_total else 0.0
        out["ptdp_gate_passed"] = gate_pass
    return out


def main() -> None:
    manifest_path = AUDIT_DIR / "v1_benchmark_manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Missing manifest: {manifest_path}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    cases = manifest.get("cases", [])
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    journal_dir = OUT_DIR / "ptdp_journal"
    journal_dir.mkdir(parents=True, exist_ok=True)
    gate = ptdp.Gate(ptdp.ReportStore(journal_dir))

    bar_cache: dict[tuple[str, str], list[dict]] = {}

    def get_bars(sym: str, tf_name: str, step_ms: int, intraday: bool) -> list[dict]:
        key = (sym, tf_name)
        if key not in bar_cache:
            bar_cache[key] = load_rth_bars(sym, tf_name, step_ms, intraday=intraday)
        return bar_cache[key]

    results = []
    for c in cases:
        sym = c["symbol"]
        tf_str = c["timeframe"]
        tf_min = 5 if tf_str == "5m" else 15
        step_ms = tf_min * 60_000
        w_end_dt = parse_iso_to_dt(c["window_end"])
        w_end_ms = int(w_end_dt.timestamp() * 1000)
        cutoff_ms = w_end_ms + step_ms
        cutoff_iso = datetime.fromtimestamp(cutoff_ms / 1000.0, tz=ZoneInfo("UTC")).isoformat()

        b5 = get_bars(sym, "5m", 300_000, True)
        b15 = get_bars(sym, "15m", 900_000, True)
        bd = get_bars(sym, "daily", 86_400_000, False)

        # Build causal 60m bars from 15m RTH bars closed on or before cutoff_ms
        rth15_closed = [b for b in b15 if b["end"] <= cutoff_ms]
        buckets_60m: dict[datetime, list[dict]] = defaultdict(list)
        for b in rth15_closed:
            dt_et = datetime.fromtimestamp(b["t"] / 1000.0, tz=ET)
            bucket_et = dt_et.replace(minute=0, second=0, microsecond=0)
            buckets_60m[bucket_et].append(b)
        h1_closed = []
        for b_et in sorted(buckets_60m.keys()):
            grp = buckets_60m[b_et]
            b_end_ms = int((b_et + timedelta(hours=1)).timestamp() * 1000)
            if b_end_ms <= cutoff_ms:
                h1_closed.append(
                    {
                        "t": int(b_et.timestamp() * 1000),
                        "end": b_end_ms,
                        "o": grp[0]["o"],
                        "h": max(x["h"] for x in grp),
                        "l": min(x["l"] for x in grp),
                        "c": grp[-1]["c"],
                        "v": sum(x["v"] for x in grp),
                        "short_session_bar": False,
                    }
                )

        d_closed = [
            b
            for b in bd
            if datetime.fromtimestamp(b["t"] / 1000.0, tz=ZoneInfo("UTC")).date() < w_end_dt.date()
        ]
        tf_all = b5 if tf_min == 5 else b15
        tf_closed = [b for b in tf_all if b["end"] <= cutoff_ms]
        win_bars = [b for b in tf_closed if iso_to_ms(c["window_start"]) <= b["t"] <= w_end_ms]

        platform = CausalOfflinePlatform(
            {5: b5, 15: b15, 60: h1_closed, 1440: d_closed, 10080: []},
            cutoff_ms=cutoff_ms,
        )

        arm_a = evaluate_arm_a(c, win_bars)
        arm_b = evaluate_arm_b(c)
        arm_c = evaluate_arm_c(c, tf_closed, d_closed, h1_closed)
        arm_d = evaluate_arm_d(c, platform, tf_min, tf_closed, gate, cutoff_iso)

        results.append(
            {
                "case_id": c["case_id"],
                "ground_truth": c["ground_truth_label"],
                "symbol": sym,
                "timeframe": tf_str,
                "stop_pct": c.get("stop_pct"),
                "disqualifiers": c.get("disqualifiers", []),
                "arms": {
                    "A": arm_a,
                    "B": arm_b,
                    "C": arm_c,
                    "D": arm_d,
                },
            }
        )

    summary = {arm: compute_metrics(results, arm) for arm in ("A", "B", "C", "D")}
    (OUT_DIR / "per_case_arm_results.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (OUT_DIR / "eval_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    md_lines = [
        "# TL-L003-RESET Four-Arm Evaluation Summary",
        "",
        "| Arm | TP | FP | TN | FN | Accuracy | Precision | Recall | F1 | Extra |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for arm in ("A", "B", "C", "D"):
        m = summary[arm]
        extra = f"PTDP Gate: {m['ptdp_gate_passed']}/{m['total']}" if arm == "D" else "—"
        md_lines.append(
            f"| {arm} | {m['tp']} | {m['fp']} | {m['tn']} | {m['fn']} | "
            f"{m['accuracy']:.2%} | {m['precision']:.2%} | {m['recall']:.2%} | {m['f1']:.4f} | {extra} |"
        )
    (OUT_DIR / "eval_summary.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    print(json.dumps(summary, indent=2))
    print("\n".join(md_lines))


if __name__ == "__main__":
    main()

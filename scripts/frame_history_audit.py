"""TL-ISSUE-002: is the history each frame needs actually present? Reads the real vendor files (never synthesises or aggregates a frame to fill
a gap) and writes registries/frame_history_completeness.json. Windows named by the teacher are his lesson-5 screen set-up (AAL.L5.016.05 to .07,
AA_ORIGINAL); the bar counts are engineering needs of the perception code (core/perception.py PARAMS, the 15m simple 200 average)."""
from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "runtime"), str(ROOT / "practice")]
from core.deterministic_engine import normalize_daily_bars, normalize_rth_bars  # noqa: E402

DATA = Path.home() / "TradingLab_Data" / "alpaca_sip"
# frame: (teacher screen window in calendar days or None, engineering bars needed, why)
NEEDS = {
    "5m": (7, 80, "teacher: 5m screen over one week (AAL.L5.016.05); engineering: mother-sequence window 80 candles"),
    "15m": (91, 200, "teacher: 15m screen over three months with a simple 200 average (AAL.L5.016.06); engineering: 200 candles for the average"),
    "60m": (91, 120, "teacher: 1h three months (AAL.L5.016.07); engineering: area lookback 120 candles"),
    "daily": (365, 120, "teacher: daily one year (AAL.L5.016.07); engineering: area lookback 120 candles"),
    "weekly": (1826, 3, "teacher: weekly five years (AAL.L5.016.07); engineering: swing points need a few weeks"),
}


def load(sym, name):
    fp = DATA / sym / f"{name}.json"
    if not fp.exists():
        return None
    return json.loads(fp.read_text(encoding="utf-8")).get("bars", [])


def audit_symbol(sym):
    out, daily_days = {}, set()
    d_raw = load(sym, "daily")
    d_bars = normalize_daily_bars(d_raw) if d_raw else []
    daily_days = {b["et_date"] for b in d_bars}
    for name in ("5m", "15m", "60m", "daily", "weekly"):
        raw = load(sym, name)
        if raw is None:
            out[name] = {"present": False, "note": "no vendor file; no frame is built to replace it"}
            continue
        if name == "daily":
            bars = d_bars
        elif name == "weekly":
            bars = raw
        else:
            bars = normalize_rth_bars(raw, int(name[:-1]))
        if not bars:
            out[name] = {"present": True, "bars": 0}
            continue
        first = bars[0].get("et_date") or str(bars[0]["t"])[:10]
        last = bars[-1].get("et_date") or str(bars[-1]["t"])[:10]
        span = (datetime.fromisoformat(last) - datetime.fromisoformat(first)).days
        win, need, why = NEEDS[name]
        rec = {"present": True, "bars": len(bars), "first": first, "last": last, "span_days": span, "teacher_window_days": win,
               "teacher_window_covered": span >= win, "engineering_bars_needed": need, "engineering_bars_available": len(bars), "needs_source": why}
        if name in ("5m", "15m", "60m"):
            per = Counter(b["et_date"] for b in bars)
            mode = Counter(per.values()).most_common(1)[0][0]
            half = {b["et_date"] for b in bars if b["end"] and datetime.fromtimestamp(b["end"] / 1000, timezone.utc).astimezone(__import__("core.perception", fromlist=["ET"]).ET).strftime("%H:%M") <= "13:05"}
            short = {d: c for d, c in per.items() if c < mode and d not in half}
            rec.update({"trading_days": len(per), "bars_per_full_day_mode": mode, "half_days_seen": len(half), "days_with_fewer_bars_not_half_days": dict(sorted(short.items())[:12]),
                        "n_days_with_fewer_bars_not_half_days": len(short), "daily_days_missing_in_this_frame": sorted(daily_days - set(per))[:12],
                        "n_daily_days_missing_in_this_frame": len(daily_days - set(per))})
        out[name] = rec
    return out


def main():
    res = {}
    for sym in sorted(p.name for p in DATA.iterdir() if p.is_dir()):
        res[sym] = audit_symbol(sym)
    summary = {}
    for name in NEEDS:
        rows = [r[name] for r in res.values() if r.get(name, {}).get("present") and r[name].get("bars")]
        summary[name] = {"symbols_with_data": len(rows), "symbols_total": len(res), "teacher_window_days": NEEDS[name][0],
                         "symbols_covering_teacher_window": sum(r["teacher_window_covered"] for r in rows),
                         "symbols_with_engineering_bars": sum(r["engineering_bars_available"] >= r["engineering_bars_needed"] for r in rows),
                         "symbols_with_days_missing_vs_daily": sum(bool(r.get("n_daily_days_missing_in_this_frame")) for r in rows),
                         "symbols_with_short_days_not_half_days": sum(bool(r.get("n_days_with_fewer_bars_not_half_days")) for r in rows)}
    out = {"schema": "tradinglab.frame_history_completeness.v1", "data": "~/TradingLab_Data/alpaca_sip (private, not committed)", "summary": summary, "per_symbol": res,
           "reading": "weekly history (52 weeks) is shorter than his five-year screen; the shortfall is reported, and no frame is synthesised or aggregated to cover it; 5m, 15m, 60m and daily cover his windows when the cutoff is at least one window after the first bar"}
    (ROOT / "registries" / "frame_history_completeness.json").write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str))
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()

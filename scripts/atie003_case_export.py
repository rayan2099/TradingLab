"""Examiner evidence export for screen-passed cases (ATIE-003 preparation). CONFIDENTIAL output: never place it where the candidate's tools read, and never commit it (it holds market data).

For each case it rebuilds, from bars at or before the confirmation bar ONLY: the candle chronology of the pattern, an independent check of the teacher's stated fakey sequence (written here, not the
engine's detector), how the buyer zone formed, broke, departed and was retested, every unbroken prior high above the entry over ALL visible history, the stop, the 2R arithmetic, and which review
could have acted and at what next-bar open. The one thing taken from after the decision is that single open. It also draws the daily, 60m and 15m charts, ending at the confirmation bar.

Usage: python3 -IB scripts/atie003_case_export.py DATA_DIR INVENTORY.json OUT_DIR"""
import csv
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "runtime", ROOT / "core", ROOT / "scripts"):
    sys.path.insert(0, str(p))

import matplotlib                                                          # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt                                            # noqa: E402

from atie.context import measure_structure                                 # noqa: E402
from atie.replay import ET, ReplayData, is_tick                            # noqa: E402
from core import deterministic_engine as DE                                # noqa: E402
from core.market_tools import MarketView                                   # noqa: E402
from core.perception import candle_id, rows_of                             # noqa: E402
from v1_paper_trader import CausalSymbolData, load_symbol_dataset          # noqa: E402

SYMS = ["AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL"]
data_dir, inv, out = Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text()), Path(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)
replay = ReplayData(data_dir, SYMS)
markets = {}


def market(s):
    if s not in markets:
        raw = load_symbol_dataset(data_dir, s, ltf_frame=15)
        markets[s] = CausalSymbolData(s, raw["15m"], raw["15m"], raw["daily"], ltf_frame=15)
    return markets[s]


def ts(ms, f=15):
    return datetime.fromtimestamp(ms / 1000.0, ET).strftime("%Y-%m-%d" if f == 1440 else "%m-%d %H:%M")


def bar_row(b, f):
    return {"id": candle_id(b, f), "o": b["o"], "h": b["h"], "l": b["l"], "c": b["c"], "v": b["v"]}


def fakey_check(seq):
    """The teacher's sequence as worded (MSG.2263, TW.2071504941764534369): mother; one or more candles inside its range; its low broken by wick or close; a close above its high. Own code."""
    mother, rest = seq[0], seq[1:]
    inside = 0
    while inside < len(rest) and rest[inside]["h"] <= mother["h"] and rest[inside]["l"] >= mother["l"]:
        inside += 1
    after = rest[inside:]
    sweep = next((i for i, b in enumerate(after) if b["l"] < mother["l"]), None)
    early_close = next((i for i, b in enumerate(rest[:-1]) if b["c"] > mother["h"]), None)
    return {"mother": candle_id(mother, 15), "mother_high": mother["h"], "mother_low": mother["l"], "inside_candles_before_the_break": inside,
            "first_break_of_mother_low": candle_id(after[sweep], 15) if sweep is not None else None, "confirm": candle_id(seq[-1], 15), "confirm_close": seq[-1]["c"],
            "confirm_closes_above_mother_high": seq[-1]["c"] > mother["h"], "a_close_above_mother_high_happened_earlier": early_close is not None,
            "matches_the_worded_sequence": inside >= 1 and sweep is not None and seq[-1]["c"] > mother["h"] and early_close is None,
            "lowest_low_after_mother_through_confirm": min(b["l"] for b in rest)}


def pivots(bars, k):
    for i in range(k, len(bars) - k):
        h = bars[i]["h"]
        if all(h >= bars[j]["h"] for j in range(i - k, i + k + 1) if j != i):
            yield i


def unbroken_highs(bars, f, entry, risk):
    """Every unbroken prior high (one-bar swing) whose top is above the entry, over all visible bars. Zone = body top to wick high, as in the screen."""
    rows = []
    for i in pivots(bars, 1):
        b = bars[i]
        if b["h"] <= entry or any(bars[j]["c"] > b["h"] for j in range(i + 2, len(bars))):
            continue
        k = 1
        while i - k - 1 >= 0 and i + k + 1 < len(bars) and b["h"] >= bars[i - k - 1]["h"] and b["h"] >= bars[i + k + 1]["h"] and k < 20:
            k += 1
        lo = max(b["o"], b["c"])
        rows.append({"frame": f, "candle": candle_id(b, f), "lo": lo, "hi": b["h"], "bars_each_side_lower": k, "entry_inside": lo <= entry <= b["h"], "distance_R": round((lo - entry) / risk, 2)})
    return sorted(rows, key=lambda r: r["lo"])


def zone_history(bars, f, zone, pattern_start_ms):
    i = next(k for k, b in enumerate(bars) if b["t"] == zone["pivot_t"])
    br = next(k for k in range(i + 2, len(bars)) if bars[k]["c"] > zone["hi"])
    left = 0
    while i - left - 1 >= 0 and bars[i - left - 1]["h"] <= zone["hi"] and left < 60:
        left += 1
    after = [b for b in bars[br + 1:] if b["t"] < pattern_start_ms]
    visits, inside = 0, False
    for b in after:
        now = b["l"] <= zone["hi"]
        visits += int(now and not inside)
        inside = now
    return {"frame": f, "origin": candle_id(bars[i], f), "lo": zone["lo"], "hi": zone["hi"], "origin_range_pct": round((zone["hi"] - zone["lo"]) / zone["hi"] * 100, 2),
            "bars_before_origin_all_lower": left, "break_close": candle_id(bars[br], f), "bars_from_origin_to_break": br - i,
            "highest_after_break_before_pattern_pct_above_zone": round((max([b["h"] for b in after] or [zone["hi"]]) / zone["hi"] - 1) * 100, 2),
            "earlier_visits_back_into_zone": visits, "closes_below_zone_low_since_break": sum(1 for b in bars[br + 1:] if b["c"] < zone["lo"])}


def draw(ax, bars, f, lines, spans, title, mark=None):
    for x, b in enumerate(bars):
        up = b["c"] >= b["o"]
        ax.vlines(x, b["l"], b["h"], color="black", linewidth=0.6)
        ax.add_patch(plt.Rectangle((x - 0.35, min(b["o"], b["c"])), 0.7, max(abs(b["c"] - b["o"]), 1e-6), facecolor="white" if up else "black", edgecolor="black", linewidth=0.6))
    lo, hi = min(b["l"] for b in bars), max(b["h"] for b in bars)
    for y, label, color in lines:
        if lo - (hi - lo) * 0.3 <= y <= hi + (hi - lo) * 0.3:
            ax.axhline(y, color=color, linewidth=0.8, linestyle="--")
            ax.text(len(bars) + 0.5, y, label, fontsize=6, color=color, va="center")
    for a, b_, color in spans:
        ax.axhspan(a, b_, color=color, alpha=0.18)
    if mark is not None:
        ax.axvspan(mark[0] - 0.5, mark[1] + 0.5, color="gold", alpha=0.15)
    step = max(1, len(bars) // 8)
    ax.set_xticks(range(0, len(bars), step))
    ax.set_xticklabels([ts(bars[x]["t"], f) for x in range(0, len(bars), step)], fontsize=6)
    ax.tick_params(axis="y", labelsize=6)
    ax.set_title(title, fontsize=8)
    ax.margins(x=0.02)


index = []
for n, c in enumerate(sorted(inv["v1_qualified_cases"], key=lambda c: c["confirmed_at"]), 1):
    sym = c["symbol"]
    m = market(sym)
    t = next(b["end"] for b in m.ltf_bars if datetime.fromtimestamp(b["end"] / 1000.0, ET).strftime("%Y-%m-%d %H:%M") == c["confirmed_at"])
    frames = m.causal_frames(t)
    obs = DE.evaluate_v1_setup(sym, frames, t, ltf_frame=15)
    assert obs.status == "QUALIFIED"
    seq = obs.pattern["sequence_bars"]
    entry, stop, risk = obs.entry_ref, obs.stop_ref, obs.entry_ref - obs.stop_ref
    target = entry + 2 * risk
    htf = {60: frames[60], 1440: frames[1440]}
    touched = []
    for f, label in ((60, "60m"), (1440, "daily")):
        for z in DE.detect_broken_high_buyer_zones(htf[f][-120:], label, t):
            if DE._touch_recent_bars(z, seq, tol=0.0, min_bar_start_ms=z.get("broken_at")):
                touched.append((f, z))
    zones = [zone_history(htf[f], f, z, seq[0]["t"]) for f, z in sorted(touched, key=lambda x: (-x[0], -x[1]["hi"]))]
    chosen = obs.buyer_zone
    sellers = unbroken_highs(htf[60], 60, entry, risk) + unbroken_highs(htf[1440], 1440, entry, risk)
    sellers.sort(key=lambda r: r["lo"])
    view = MarketView(replay.frames_at(sym, t), sym, t)
    areas = []
    for f in (60, 1440):
        res = view.execute([{"op": "areas", "frame": f, "limit": 100}])[0]["results"][0]
        for a in (rows_of(res["areas"]) if res.get("areas") else []):
            if a["high"] > entry and a["low"] <= entry + 2 * risk:
                areas.append({"frame": f, "origin": a["origin_candle"], "low": a["low"], "high": a["high"]})
    d116 = {"1d": measure_structure(replay, sym, t, 1440), "60m": measure_structure(replay, sym, t, 60)}
    # reviews able to act: a wake at the confirmation bar itself, and the first scheduled hourly review at or after it
    day_bars = [b for b in m.ltf_bars if b["end"] >= t]
    review_times = {"wake_at_confirmation": t}
    sched = next((b["end"] for b in day_bars if is_tick(b["end"], 60)), None)
    if sched is not None:
        review_times["scheduled_review"] = sched
    fills = {}
    for name, rt in review_times.items():
        nxt = next((b for b in m.ltf_bars if b["t"] >= rt), None)
        if nxt is None:
            continue
        o = nxt["o"]
        in_time = nxt["t"] - rt <= 30 * 60_000
        need = o + 2 * (o - stop) if o > stop else None
        near = next((s for s in sellers if s["hi"] > o), None)
        level = max((b["h"] for b in m.causal_frames(rt)[1440]), default=0)
        fails = []
        if not in_time:
            fails.append("next bar is the next session: the order expires unfilled")
        if need is None:
            fails.append("open at or below the stop")
        else:
            if (o - stop) / o > 0.03:
                fails.append("stop farther than 3% from the open")
            if level < need:
                fails.append("no visible daily high at or above 2R from the open")
            if near is not None and near["lo"] - o < 2 * (o - stop):
                fails.append(f"unbroken prior high {round((near['lo'] - o) / (o - stop), 2)}R from the open")
        fills[name] = {"review": datetime.fromtimestamp(rt / 1000.0, ET).strftime("%m-%d %H:%M"), "next_open": o, "open_at": ts(nxt["t"]), "price_target_must_reach": round(need, 2) if need else None, "blocks": fails}
    case = {"case": f"C{n:02d}", "symbol": sym, "confirmed_at": c["confirmed_at"], "entry_ref": entry, "stop": stop, "target_2R": round(target, 4),
            "stop_pct": obs.stop_pct, "pattern_stop_pct": obs.pattern_stop_pct, "pattern_candles": [bar_row(b, 15) for b in seq], "fakey_check": fakey_check(seq),
            "screen_zone": {k: chosen.get(k) for k in ("timeframe", "lo", "hi", "formed")}, "zones_retested": zones, "has_a_daily_zone": any(z["frame"] == 1440 for z in zones),
            "unbroken_prior_highs_within_3R": [s for s in sellers if s["distance_R"] < 3][:12], "nearest_prior_high_R": sellers[0]["distance_R"] if sellers else None,
            "candidate_areas_between_entry_and_2R": areas[:12], "d116": d116, "screen_trend": obs.htf_trends, "daily_bars_visible": len(htf[1440]), "fills": fills,
            "screen_policy_gates_failed": c["agent_policy_gates_failed"]}
    d = out / f"{case['case']}_{sym}_{c['confirmed_at'][:10]}"
    d.mkdir(exist_ok=True)
    (d / "case.json").write_text(json.dumps(case, indent=1), encoding="utf-8")
    for name, f, keep in (("bars_15m.csv", 15, 200), ("bars_60m.csv", 60, 200), ("bars_daily.csv", 1440, 260)):
        with (d / name).open("w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["candle_id", "open", "high", "low", "close", "volume"])
            for b in frames[f][-keep:]:
                w.writerow([candle_id(b, f), b["o"], b["h"], b["l"], b["c"], b["v"]])
    lines = [(entry, "confirm close", "blue"), (stop, "stop", "red"), (target, "2R", "green")] + [(s["lo"], f"prior high {s['frame']} {s['distance_R']}R", "purple") for s in sellers[:4]]
    fig, axes = plt.subplots(3, 1, figsize=(10, 11), dpi=90)
    for ax, f, keep in ((axes[0], 1440, 150), (axes[1], 60, 110), (axes[2], 15, max(48, len(seq) + 30))):
        bars = frames[f][-keep:]
        spans = [(z["lo"], z["hi"], "green" if z["frame"] == 1440 else "orange") for z in zones]
        mark = (len(bars) - len(seq), len(bars) - 1) if f == 15 else None
        draw(ax, bars, f, lines, spans, f"{case['case']} {sym} {'daily' if f == 1440 else str(f) + 'm'} up to {c['confirmed_at']} (green daily zone, orange 60m zone)", mark)
    fig.tight_layout()
    fig.savefig(d / "chart.png")
    plt.close(fig)
    index.append({k: case[k] for k in ("case", "symbol", "confirmed_at", "stop_pct", "nearest_prior_high_R", "has_a_daily_zone", "d116", "screen_policy_gates_failed")}
                 | {"fakey_ok": case["fakey_check"]["matches_the_worded_sequence"], "inside": case["fakey_check"]["inside_candles_before_the_break"],
                    "stop_matches_lowest_low": abs(case["fakey_check"]["lowest_low_after_mother_through_confirm"] - stop) < 0.005,
                    "zones": [(z["frame"], z["bars_before_origin_all_lower"], z["highest_after_break_before_pattern_pct_above_zone"], z["earlier_visits_back_into_zone"], z["closes_below_zone_low_since_break"]) for z in zones],
                    "fills": {k: v["blocks"] for k, v in fills.items()}})
(out / "INDEX.json").write_text(json.dumps(index, indent=1), encoding="utf-8")
for r in index:
    print(r["case"], r["symbol"], r["confirmed_at"], "stop%", r["stop_pct"], "fakey", r["fakey_ok"], "inside", r["inside"], "stopOK", r["stop_matches_lowest_low"], "daily_zone", r["has_a_daily_zone"],
          "nearestR", r["nearest_prior_high_R"], "d116", r["d116"]["1d"][:8], r["d116"]["60m"][:8], "zones(f,prom,dep%,visits,closes_below)", r["zones"], "fills", r["fills"])

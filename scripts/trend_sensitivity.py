"""Offline trend-policy sensitivity on development data only. Changes nothing in the active V1 code.

  python scripts/trend_sensitivity.py <scratch_dir>    # prints aggregates; reads the audited development slices
Pivot width k applies to the trend classification only; zones, pattern and risk gates are the unchanged engine.
"""
from __future__ import annotations

import bisect
import hashlib
import json
import statistics as st
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for p in (REPO, REPO / "scripts", REPO / "runtime", REPO / "practice", REPO / "terminal"):
    sys.path.insert(0, str(p))

import historical_dataset as hd  # noqa: E402
from core.deterministic_engine import (detect_unbroken_seller_zones, evaluate_v1_setup,  # noqa: E402
                                       scan_bullish_fakey_at)
from core.historical_investigation import decorate  # noqa: E402
from core.role_b_file_exchange import ET, Lab  # noqa: E402
from core.structural_trend import TREND_WINDOW, UP_STRUCTURE, classify_structure  # noqa: E402

KS = (1, 2, 3)
FEE, SLIP, TARGET_R, HOLD_SESSIONS = 0.0015, 0.0005, 2.0, 3
ALIGN = {
    "strict_both": lambda d, h: d in UP_STRUCTURE and h in UP_STRUCTURE,
    "daily_up_60m_not_down": lambda d, h: d in UP_STRUCTURE and h != "ESTABLISHED_DOWN",
    "daily_up_60m_info_only": lambda d, h: d in UP_STRUCTURE,
}


def pivots(bars, k):
    """k-neighbour causal pivots, equal extremes allowed; known only after bar i+k closes (k=1 is the V1 rule)."""
    highs, lows = [], []
    for i in range(k, len(bars) - k):
        side = bars[i - k:i] + bars[i + 1:i + k + 1]
        if bars[i]["h"] >= max(b["h"] for b in side):
            highs.append((i, bars[i]["h"]))
        if bars[i]["l"] <= min(b["l"] for b in side):
            lows.append((i, bars[i]["l"]))
    return highs, lows


def classify(bars, k):
    """Same decision table as core.structural_trend.classify_structure, with pivot width k."""
    bars = bars[-TREND_WINDOW:]
    highs, lows = pivots(bars, k)
    if len(highs) < 2 or len(lows) < 2:
        return "INSUFFICIENT"
    (_, h1), (ih, h2), (_, l1), (il, l2) = highs[-2], highs[-1], lows[-2], lows[-1]
    close = bars[-1]["c"]
    if h2 < h1 and l2 < l1:
        return "ESTABLISHED_DOWN"
    if h2 > h1 and l2 > l1:
        if close < l2:
            return "UNDETERMINED"
        return "CORRECTIVE_IN_UPTREND" if ih > il and close < h2 else "ESTABLISHED_UP"
    return "UNDETERMINED"


def outcome(m15, start, stop):
    """Next-open fill, stop before target inside a bar, 2R target, time exit, fees and slippage on both sides."""
    if start >= len(m15):
        return None
    fill = m15[start]["o"] * (1 + SLIP)
    risk = fill - stop
    if risk <= 0 or risk / fill > 0.03:
        return "skipped_fill_risk"
    target = fill + TARGET_R * risk
    days = []
    for b in m15[start:]:
        day = b["et_date"]
        if day not in days:
            days.append(day)
        if len(days) > 1 + HOLD_SESSIONS:
            exit_price = prev["c"]
            break
        if b["l"] <= stop:
            exit_price = min(b["o"], stop)
            break
        if b["h"] >= target:
            exit_price = max(b["o"], target)
            break
        prev = b
    else:
        return "unresolved_data_ends"
    exit_price *= 1 - SLIP
    return (exit_price - fill - FEE * (fill + exit_price)) / risk


def main(scratch: Path):
    _, exposed_dates = hd.exposure_ledger()
    _, dev = hd.partitions()
    states = {(k, f): Counter() for k in KS for f in ("daily", "60m")}
    grid = Counter()
    fakey_elig = Counter()
    opp_rows, nontrend_reasons, mismatch = [], Counter(), 0
    stability = {(k, f): {"pivots": 0, "bars": 0, "broken5": 0, "broken20": 0, "tested5": 0, "tested20": 0,
                          "drift": [], "flips": 0, "steps": 0} for k in KS for f in ("daily", "60m")}
    totals = Counter()
    for sym in dev:
        path = hd.OUT / "dev" / "slices" / f"{sym}.json"
        if not path.is_file() or json.loads(path.read_text())["discontinuities"]:
            continue
        entry = {"market": "US", "symbol": sym, "path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        journal = scratch / f"{sym}.jsonl"
        for f in scratch.glob(journal.name + "*"):
            f.unlink()
        lab = Lab([entry], hd._ms(hd.DEV_LAST, 16, 0), journal, discovery_mode=True)
        lab.chart(f"US:{sym}", 5, 1)  # positions the feed at the Lab cutoff before reading whole frames
        full = {f: [decorate(b) for b in lab.feeds[f"US:{sym}"].read_frame(f)] for f in (15, 60, 1440)}
        ends = {f: [b["end"] for b in v] for f, v in full.items()}
        totals["symbols"] += 1
        for k in KS:
            for name, f in (("daily", 1440), ("60m", 60)):
                s, bars = stability[(k, name)], full[f]
                s["bars"] += len(bars)
                highs, lows = pivots(bars, k)
                s["pivots"] += len(highs) + len(lows)
                for points, broke, key in ((highs, lambda b, p: b["h"] > p, "h"), (lows, lambda b, p: b["l"] < p, "l")):
                    for i, price in points:
                        known = i + k
                        s["drift"].append(abs(bars[known]["c"] - price) / price * 100)
                        for n in (5, 20):
                            after = bars[known + 1:known + 1 + n]
                            if len(after) == n:
                                s[f"tested{n}"] += 1
                                s[f"broken{n}"] += any(broke(b, price) for b in after)
                last = None
                for i in range(20, len(bars)):
                    state = classify(bars[max(0, i + 1 - TREND_WINDOW):i + 1], k)
                    if last is not None:
                        s["steps"] += 1
                        s["flips"] += state != last
                    last = state
        for idx, bar in enumerate(full[15]):
            cut = bar["end"]
            when = datetime.fromtimestamp(cut / 1000, ET)
            if not hd.DEV_FIRST <= when.date() <= hd.DEV_LAST or when.date() in exposed_dates:
                continue
            is_grid = (when.hour, when.minute) == (12, 0)
            frames = {f: v[max(0, bisect.bisect_right(ends[f], cut) - 500):bisect.bisect_right(ends[f], cut)]
                      for f, v in full.items()}
            fakey = scan_bullish_fakey_at(frames, 15, cut)
            if not is_grid and fakey is None:
                continue
            read = {k: (classify(frames[1440], k), classify(frames[60], k)) for k in KS}
            mismatch += read[1] != tuple(classify_structure(frames[f], cut)["state"] for f in (1440, 60))
            if is_grid:
                totals["grid"] += 1
                for k, (d, h) in read.items():
                    states[(k, "daily")][d] += 1
                    states[(k, "60m")][h] += 1
                    grid[(k, "daily_only")] += d in UP_STRUCTURE
                    grid[(k, "60m_only")] += h in UP_STRUCTURE
                    for name, rule in ALIGN.items():
                        grid[(k, name)] += rule(d, h)
            if fakey is None:
                continue
            totals["fakey"] += 1
            for k, (d, h) in read.items():
                for name, rule in ALIGN.items():
                    fakey_elig[(k, name)] += rule(d, h)
            obs = evaluate_v1_setup(f"US:{sym}", frames, cut, ltf_frame=15)
            other = [x for x in obs.disqualifiers if x != "HTF_NEGATIVITY_PRESENT"]
            sellers = (detect_unbroken_seller_zones(frames[60][-120:], "60m", cut)
                       + detect_unbroken_seller_zones(frames[1440][-120:], "daily", cut))
            if any(z["lo"] <= fakey["entry_ref"] <= z["hi"] for z in sellers):
                other.append("ENTRY_INSIDE_SELLER_ZONE")
            if obs.status == "ABSTAIN":
                other.append(f"ENGINE_ABSTAIN_{obs.reason_code}")
            nontrend_reasons.update(other)
            if not other:
                opp_rows.append({"sym": sym, "day": when.date().isoformat(), "read": read, "engine_qualified": obs.eligible,
                                 "outcome": outcome(full[15], idx + 1, fakey["stop_ref"])})
    report(totals, mismatch, states, grid, fakey_elig, opp_rows, nontrend_reasons, stability)


def _summ(rows):
    values = [r["outcome"] for r in rows if isinstance(r["outcome"], float)]
    return {"n": len(rows), "resolved": len(values), "wins": sum(v > 0 for v in values),
            "mean_net_R": round(st.mean(values), 2) if values else None,
            "range_net_R": [round(min(values), 2), round(max(values), 2)] if values else None}


def report(totals, mismatch, states, grid, fakey_elig, opps, nontrend, stability):
    out = {"totals": dict(totals), "k1_mismatches_with_active_classifier": mismatch,
           "states_at_midday": {f"k{k} {f}": dict(sorted(c.items())) for (k, f), c in states.items()},
           "midday_eligible": {f"k{k} {n}": v for (k, n), v in sorted(grid.items())},
           "fakey_closes_eligible": {f"k{k} {n}": v for (k, n), v in sorted(fakey_elig.items())},
           "non_trend_exclusions_at_fakey_closes": dict(nontrend.most_common()),
           "opportunities_before_trend": {**_summ(opps), "engine_qualified": sum(o["engine_qualified"] for o in opps),
                                          "distinct_symbols": len({o["sym"] for o in opps}),
                                          "distinct_symbol_days": len({(o["sym"], o["day"]) for o in opps})},
           "configs": {}}
    for k in KS:
        for name, rule in ALIGN.items():
            passed = [o for o in opps if rule(*o["read"][k])]
            why = Counter(f"daily={o['read'][k][0]} 60m={o['read'][k][1]}" for o in opps if not rule(*o["read"][k]))
            out["configs"][f"k{k} {name}"] = {**_summ(passed), "engine_qualified_kept":
                                              sum(o["engine_qualified"] for o in passed), "excluded_by": dict(why)}
    out["pivot_stability"] = {
        f"k{k} {f}": {"pivots_per_100_bars": round(100 * s["pivots"] / s["bars"], 1),
                      "broken_within_5_bars_pct": round(100 * s["broken5"] / max(1, s["tested5"]), 1),
                      "broken_within_20_bars_pct": round(100 * s["broken20"] / max(1, s["tested20"]), 1),
                      "state_changes_per_100_closes": round(100 * s["flips"] / max(1, s["steps"]), 1),
                      "confirmation_delay_bars": k,
                      "median_move_before_confirmation_pct": round(st.median(s["drift"]), 2)}
        for (k, f), s in stability.items()}
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    scratch = Path(sys.argv[1])
    scratch.mkdir(parents=True, exist_ok=True)
    main(scratch)

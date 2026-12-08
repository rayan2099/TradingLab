"""Why the V1 seller-zone definitions exclude so many 15m fakey closes. Development slices only, frozen cases left out.

  python scripts/seller_zone_diagnostic.py <scratch_dir>
Same population as scripts/restriction_tally.py. The engine's zone detector is called unchanged and nothing is
redefined: this only describes the zones that block. No outcome, price after the cutoff or P&L is computed.

Unit: one (close, gate, blocking zone). The three gates select different zones:
  entry_inside   every zone containing the entry price
  inner_buyer    every zone overlapping the buyer zone
  below_2R       the nearest zone above entry, when closer than 2R
"""
from __future__ import annotations

import bisect
import hashlib
import json
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for p in (REPO, REPO / "scripts", REPO / "runtime", REPO / "practice", REPO / "terminal"):
    sys.path.insert(0, str(p))

import eval_set  # noqa: E402
import historical_dataset as hd  # noqa: E402
from core.deterministic_engine import (causal_pivots_k1, detect_unbroken_seller_zones,  # noqa: E402
                                       evaluate_v1_setup, scan_bullish_fakey_at)
from core.historical_investigation import decorate  # noqa: E402
from core.role_b_file_exchange import ET, Lab  # noqa: E402
from terms_v53 import THRESHOLD  # noqa: E402

FRAMES = {"60m": 60, "daily": 1440}


def widest_k(bars, i):
    """Largest k in (1,2,3,5) at which bar i is still a high with k closed candles on each side."""
    best = 1
    for k in (2, 3, 5):
        if i - k < 0 or bars[i]["h"] < max(b["h"] for b in bars[i - k:i + k + 1]):
            return best, False
        if i + k >= len(bars):
            return best, True
        best = k
    return best, False


def describe(zone, bars, m15_closed, pattern_start, entry, risk, session_dates, day):
    """Facts about one engine seller zone at one cutoff. `bars` are the closed bars of the zone's own timeframe."""
    i = next(j for j in range(len(bars)) if bars[j]["et_date"] == zone["formed"] and bars[j]["h"] == zone["hi"]
             and max(bars[j]["o"], bars[j]["c"]) == zone["lo"])
    pivot, later = bars[i], bars[i + 2:]
    sessions = bisect.bisect_left(session_dates, day) - bisect.bisect_left(session_dates, zone["formed"])
    frame = FRAMES[zone["timeframe"]]
    if frame == 60 and pivot["end"] > pattern_start:
        age = "inside_the_pattern_span"
    else:
        age = "same_session" if sessions == 0 else "1_to_5_sessions" if sessions <= 5 else "older_than_5_sessions"
    departed = (zone["hi"] - min((b["l"] for b in bars[i + 1:]), default=zone["hi"])) / zone["hi"] * 100.0
    k, undecided = widest_k(bars, i)
    rr = (zone["lo"] - entry) / risk if risk > 0 else 0.0
    return {
        "key": (zone["timeframe"], pivot["t"]),
        "timeframe": zone["timeframe"],
        "age": age,
        "lower_tf_close_already_above": any(b["c"] > zone["hi"] for b in m15_closed if b["t"] >= pivot["end"]),
        "later_wick_above": any(b["h"] > zone["hi"] for b in later),
        "later_return_into_zone": any(b["h"] >= zone["lo"] for b in later),
        "widest_k": f"k{k}" + ("_too_recent_to_widen" if undecided else ""),
        "only_k1": k == 1 and not undecided,
        "departure_below_teacher_move_pct": departed < THRESHOLD[frame],
        "candle_also_a_k1_low": i > 0 and i + 1 < len(bars) and pivot["l"] <= min(bars[i - 1]["l"], bars[i + 1]["l"]),
        "distance": ("entry_inside" if zone["lo"] <= entry <= zone["hi"] else "below_entry" if zone["hi"] < entry
                     else "under_0.5R" if rr < 0.5 else "0.5_to_1R" if rr < 1 else "1_to_2R" if rr < 2
                     else "2R_or_more"),
        "distance_pct": max(0.0, (zone["lo"] - entry) / entry * 100.0),
        "zone_width_pct": (zone["hi"] - zone["lo"]) / zone["hi"] * 100.0,
    }


ATTRS = ("timeframe", "age", "distance", "widest_k", "lower_tf_close_already_above", "later_wick_above",
         "later_return_into_zone", "departure_below_teacher_move_pct", "candle_also_a_k1_low")


def clusters(zones):
    """Number of separate price areas once overlapping zones (either timeframe) are merged. No tolerance."""
    count, top = 0, None
    for z in sorted(zones, key=lambda z: (z["lo"], z["hi"])):
        if top is None or z["lo"] > top:
            count, top = count + 1, z["hi"]
        else:
            top = max(top, z["hi"])
    return count


def after_peak(zone, bars):
    """Formed after the highest high of the lookback, that is, a later and lower high of the move down from it."""
    peak = max(range(len(bars)), key=lambda i: bars[i]["h"])
    i = next(j for j in range(len(bars)) if bars[j]["et_date"] == zone["formed"] and bars[j]["h"] == zone["hi"]
             and max(bars[j]["o"], bars[j]["c"]) == zone["lo"])
    return i > peak


def main(scratch: Path):
    _, exposed = hd.exposure_ledger()
    _, dev = hd.partitions()
    closes = 0
    frozen = eval_set.frozen_symbol_days()
    if not frozen:
        raise SystemExit("frozen set not found; refusing to count over cases that must be left out")
    funnel, above_rows = defaultdict(list), []
    units = defaultdict(list)          # gate -> [zone facts]
    per_close = defaultdict(list)      # gate -> [[zone facts of one close]]
    density, stacked, both_frames, gate_sets = [], [], Counter(), Counter()
    for sym in dev:
        path = hd.OUT / "dev" / "slices" / f"{sym}.json"
        if not path.is_file() or json.loads(path.read_text())["discontinuities"]:
            continue
        entry_ = {"market": "US", "symbol": sym, "path": str(path),
                  "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        journal = scratch / f"{sym}.jsonl"
        for f in scratch.glob(journal.name + "*"):
            f.unlink()
        lab = Lab([entry_], hd._ms(hd.DEV_LAST, 16, 0), journal, discovery_mode=True)
        lab.chart(f"US:{sym}", 5, 1)
        full = {f: [decorate(b) for b in lab.feeds[f"US:{sym}"].read_frame(f)] for f in (15, 60, 1440)}
        ends = {f: [b["end"] for b in v] for f, v in full.items()}
        session_dates = sorted({b["et_date"] for b in full[15]})
        for bar in full[15]:
            cut = bar["end"]
            when = datetime.fromtimestamp(cut / 1000, ET)
            if not hd.DEV_FIRST <= when.date() <= hd.DEV_LAST or when.date() in exposed or (sym, when.date()) in frozen:
                continue
            frames = {f: v[max(0, bisect.bisect_right(ends[f], cut) - 500):bisect.bisect_right(ends[f], cut)]
                      for f, v in full.items()}
            pat = scan_bullish_fakey_at(frames, 15, cut)
            if not pat:
                continue
            closes += 1
            entry, risk = pat["entry_ref"], pat["entry_ref"] - pat["stop_ref"]
            buyer = evaluate_v1_setup(f"US:{sym}", frames, cut, ltf_frame=15).buyer_zone
            tf_bars = {"60m": frames[60][-120:], "daily": frames[1440][-120:]}
            zones = [z for label, bars in tf_bars.items() for z in detect_unbroken_seller_zones(bars, label, cut)]
            facts = [describe(z, tf_bars[z["timeframe"]], frames[15], pat["candidate"]["previous_t"], entry, risk,
                              session_dates, when.date().isoformat()) for z in zones]
            above = sorted((n for n, z in enumerate(zones) if z["lo"] > entry), key=lambda n: zones[n]["lo"])
            density.append(len(above))
            raw = sum(len(causal_pivots_k1(bars, cut)["highs"]) for bars in tf_bars.values())
            near = [n for n in above if risk > 0 and (zones[n]["lo"] - entry) / risk < 2.0]
            for name, value in (("raw_width1_highs_in_lookback", raw), ("removed_by_a_later_close_above", raw - len(zones)),
                                ("unbroken", len(zones)), ("unbroken_above_entry", len(above)),
                                ("separate_price_areas_above_entry", clusters([zones[n] for n in above])),
                                ("zones_within_2R", len(near)),
                                ("separate_price_areas_within_2R", clusters([zones[n] for n in near]))):
                funnel[name].append(value)
            for n in above:
                rr = (zones[n]["lo"] - entry) / risk if risk > 0 else 0.0
                above_rows.append({**facts[n], "r_band": "under_1R" if rr < 1 else "1_to_2R" if rr < 2
                                   else "2_to_5R" if rr < 5 else "5R_or_more",
                                   "formed_after_the_lookback_peak": after_peak(zones[n], tf_bars[zones[n]["timeframe"]]),
                                   "zero_width": zones[n]["lo"] == zones[n]["hi"],
                                   "overlaps_another_seller": any(
                                       m != n and zones[m]["lo"] <= zones[n]["hi"] and zones[m]["hi"] >= zones[n]["lo"]
                                       for m in range(len(zones)))})
            gates = {"entry_inside": [n for n, z in enumerate(zones) if z["lo"] <= entry <= z["hi"]],
                     "inner_buyer": [n for n, z in enumerate(zones)
                                     if buyer and z["lo"] <= buyer["hi"] and z["hi"] >= buyer["lo"]],
                     "below_2R": above[:1] if above and (zones[above[0]]["lo"] - entry) / risk < 2.0 else []}
            fired = tuple(g for g, v in gates.items() if v)
            gate_sets["+".join(fired) or "no_seller_gate"] += 1
            if gates["below_2R"]:
                stacked.append(sum((zones[n]["lo"] - entry) / risk < 2.0 for n in above))
                top = zones[above[0]]["hi"]
                both_frames[any(z["timeframe"] != zones[above[0]]["timeframe"] and z["hi"] == top
                                for z in zones)] += 1
            for gate, idx in gates.items():
                if not idx:
                    continue
                group = [{**facts[n], "key": (sym,) + facts[n]["key"],
                          "overlaps_buyer_zone": bool(buyer and zones[n]["lo"] <= buyer["hi"]
                                                      and zones[n]["hi"] >= buyer["lo"]),
                          "overlaps_another_seller": any(
                              m != n and zones[m]["lo"] <= zones[n]["hi"] and zones[m]["hi"] >= zones[n]["lo"]
                              for m in range(len(zones)))} for n in idx]
                units[gate] += group
                per_close[gate].append(group)

    def table(rows, keys):
        return {k: dict(Counter(str(r[k]) for r in rows).most_common()) for k in keys}

    out = {"fakey_closes": closes, "gate_combinations": dict(gate_sets.most_common()),
           "unbroken_zones_above_entry_per_close": {"median": statistics.median(density), "max": max(density),
                                                    "closes_with_none": density.count(0)},
           "zones_within_2R_when_2R_blocks": dict(sorted(Counter(stacked).items())),
           "nearest_top_is_the_same_price_on_both_frames": {str(k): v for k, v in both_frames.items()},
           "relevance_per_close_median": {k: statistics.median(v) for k, v in funnel.items()},
           "every_zone_above_entry": {"count": len(above_rows), **table(above_rows, (
               "timeframe", "age", "r_band", "widest_k", "formed_after_the_lookback_peak", "later_wick_above",
               "later_return_into_zone", "lower_tf_close_already_above", "departure_below_teacher_move_pct",
               "overlaps_another_seller", "zero_width"))},
           "gates": {}}
    for gate, rows in units.items():
        groups = per_close[gate]
        out["gates"][gate] = {
            "closes_blocked": len(groups), "close_zone_pairs": len(rows),
            "distinct_zones": len({r["key"] for r in rows}),
            "pairs": table(rows, ATTRS + ("overlaps_buyer_zone", "overlaps_another_seller")),
            "median_distance_pct": round(statistics.median(r["distance_pct"] for r in rows), 3),
            "median_zone_width_pct": round(statistics.median(r["zone_width_pct"] for r in rows), 3),
            "closes_where_every_blocking_zone_is": {
                "below_the_entry_price": sum(all(r["distance"] == "below_entry" for r in g) for g in groups),
                "only_a_k1_high": sum(all(r["only_k1"] for r in g) for g in groups),
                "formed_this_session_or_inside_pattern": sum(
                    all(r["age"] in ("inside_the_pattern_span", "same_session") for r in g) for g in groups),
                "followed_by_a_smaller_fall_than_the_teacher_move": sum(
                    all(r["departure_below_teacher_move_pct"] for r in g) for g in groups),
                "already_closed_above_on_15m": sum(all(r["lower_tf_close_already_above"] for r in g)
                                                   for g in groups)}}
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    out_dir = Path(sys.argv[1])
    out_dir.mkdir(parents=True, exist_ok=True)
    main(out_dir)

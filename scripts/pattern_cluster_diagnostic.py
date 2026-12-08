"""Several mother candles completing on one candle: how they relate. Development data only; frozen cases left out.

  python scripts/pattern_cluster_diagnostic.py <out_dir>      # writes SMR evidence + counts outside the repository
Describes geometry. It selects no mother and proposes no priority rule. No outcome is computed.
"""
from __future__ import annotations

import bisect
import json
import sys
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for p in (REPO, REPO / "scripts", REPO / "runtime", REPO / "practice", REPO / "terminal"):
    sys.path.insert(0, str(p))

import eval_set  # noqa: E402
import historical_dataset as hd  # noqa: E402
import run_dev_research_01 as run01  # noqa: E402
from core.deterministic_engine import scan_bullish_fakey_at  # noqa: E402
from core.historical_investigation import decorate  # noqa: E402
from core.perception import candle_id, mother_sequences, rows_of  # noqa: E402
from core.role_b_file_exchange import ET, Lab  # noqa: E402

WINDOW = 80


def completed_at_last(bars):
    return [r for r in rows_of(mother_sequences(bars, 15)["sequences"])
            if r["state"] == "complete" and r["shape"] == "swept_low" and r["completed_candles_before_cutoff"] == 0]


def relations(rows):
    """Geometry among mothers that complete on the same candle (rows oldest first)."""
    pairs = []
    for i, older in enumerate(rows):
        for newer in rows[i + 1:]:
            within = newer["mother_high"] <= older["mother_high"] and newer["mother_low"] >= older["mother_low"]
            contains = newer["mother_high"] >= older["mother_high"] and newer["mother_low"] <= older["mother_low"]
            pairs.append({
                "older": older["mother"], "newer": newer["mother"],
                "newer_is_an_inside_candle_of_older": newer["mother"] in older["immediate_inside"],
                "price_ranges": "newer_within_older" if within else "newer_contains_older" if contains else "crossing",
                "same_stop": older["lowest_low"] == newer["lowest_low"],
                "same_side_of_3pct": (older["line_risk_pct"] <= 3) == (newer["line_risk_pct"] <= 3)})
    stops = sorted({r["lowest_low"] for r in rows})
    children = {p["newer"] for p in pairs if p["newer_is_an_inside_candle_of_older"]}
    return {"mothers": len(rows), "distinct_stops": len(stops),
            "one_entry_one_stop": len(rows) > 1 and len(stops) == 1,
            "mothers_that_are_inside_candles_of_another": len(children),
            "straddles_3pct": len({r["line_risk_pct"] <= 3 for r in rows}) == 2, "pairs": pairs}


def lab_for(symbol, cutoff, scratch: Path):
    return Lab([run01._entry(symbol)], cutoff, scratch / f"{symbol}-{cutoff}.jsonl", discovery_mode=True)


def smr_evidence(scratch: Path):
    cutoff = int(datetime(2026, 8, 25, 10, 30, tzinfo=ET).timestamp() * 1000)
    lab = lab_for("SMR", cutoff, scratch)
    bars = lab.chart("US:SMR", 15, WINDOW)["bars"]
    rows = completed_at_last(bars)
    frames = {f: [decorate(b) for b in lab.chart("US:SMR", f, 500)["bars"]] for f in (15, 60, 1440)}
    picked = scan_bullish_fakey_at(frames, 15, cutoff)
    return {"sequences": rows, "relations": relations(rows),
            "engine_picks_mother": candle_id(picked["sequence_bars"][0], 15)}


def population(scratch: Path):
    _, ledger = hd.exposure_ledger()
    _, dev = hd.partitions()
    frozen = eval_set.frozen_symbol_days()
    if not frozen:
        raise SystemExit("frozen set not found; refusing to count over cases that must be left out")
    c, sizes, stops, pair_geometry = Counter(), Counter(), Counter(), Counter()
    for sym in dev:
        path = hd.OUT / "dev" / "slices" / f"{sym}.json"
        if not path.is_file() or json.loads(path.read_text())["discontinuities"]:
            continue
        lab = lab_for(sym, hd._ms(hd.DEV_LAST, 16, 0), scratch)
        lab.chart(f"US:{sym}", 5, 1)
        full = {f: [decorate(b) for b in lab.feeds[f"US:{sym}"].read_frame(f)] for f in (15, 60, 1440)}
        ends = {f: [b["end"] for b in v] for f, v in full.items()}
        last_sweep_low = None
        for i, bar in enumerate(full[15]):
            cut = bar["end"]
            day = datetime.fromtimestamp(cut / 1000, ET).date()
            if not hd.DEV_FIRST <= day <= hd.DEV_LAST or day in ledger or (sym, day) in frozen:
                continue
            rows = completed_at_last(full[15][max(0, i + 1 - WINDOW):i + 1])
            if not rows:
                continue
            c["confirming_candles"] += 1
            sizes[min(len(rows), 8)] += 1
            rel = relations(rows)
            low_key = (sym, min((r["lowest_low"], r["lowest_low_candle"]) for r in rows))
            c["same_sweep_low_as_the_previous_confirming_candle"] += low_key == last_sweep_low
            last_sweep_low = low_key
            if len(rows) > 1:
                c["with_two_or_more_mothers"] += 1
                c["one_entry_one_stop"] += rel["one_entry_one_stop"]
                c["straddles_3pct"] += rel["straddles_3pct"]
                c["has_a_mother_that_is_an_inside_candle_of_another"] += bool(
                    rel["mothers_that_are_inside_candles_of_another"])
                stops[min(rel["distinct_stops"], 4)] += 1
                for p in rel["pairs"]:
                    pair_geometry[p["price_ranges"]] += 1
            frames = {f: v[max(0, bisect.bisect_right(ends[f], cut) - 500):bisect.bisect_right(ends[f], cut)]
                      for f, v in full.items()}
            picked = scan_bullish_fakey_at(frames, 15, cut)
            if not picked:
                c["engine_sees_no_fakey_although_a_mother_completes"] += 1
                continue
            c["engine_sees_a_fakey"] += 1
            chosen = candle_id(picked["sequence_bars"][0], 15)
            mine = next((r for r in rows if r["mother"] == chosen), None)
            if mine and len(rows) > 1:
                c["engine_pick_among_several"] += 1
                c["another_mother_falls_on_the_other_side_of_3pct"] += any(
                    (r["line_risk_pct"] <= 3) != (mine["line_risk_pct"] <= 3) for r in rows)
                c["engine_pick_is_the_newest_mother"] += chosen == rows[-1]["mother"]
    return {"frozen_symbol_days_left_out": len(frozen), **c,
            "mothers_per_confirming_candle (8 = 8 or more)": dict(sorted(sizes.items())),
            "distinct_stops_when_several (4 = 4 or more)": dict(sorted(stops.items())),
            "pair_price_ranges": dict(pair_geometry)}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    out = Path(sys.argv[1]).resolve()
    if REPO in out.parents:
        raise SystemExit("write outside the repository")
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        smr = smr_evidence(Path(tmp))
        counts = population(Path(tmp))
    (out / "pattern_clusters.json").write_text(json.dumps({"SMR": smr, "development": counts}, indent=1))
    print(json.dumps(counts, indent=1))
    print("SMR engine picks", smr["engine_picks_mother"])
    for r in smr["sequences"]:
        print(r["mother"], "inside", [x[-5:] for x in r["immediate_inside"]], "sweep", r["first_sweep"][-11:],
              "low", r["lowest_low_candle"][-5:], "confirm", r["confirm_candle"][-5:], r["line_risk_pct"],
              r["candles"], r["crosses_session"])
    print({k: v for k, v in smr["relations"].items() if k != "pairs"})
    print(Counter(p["price_ranges"] for p in smr["relations"]["pairs"]),
          [(p["older"][-11:], p["newer"][-11:]) for p in smr["relations"]["pairs"] if p["newer_is_an_inside_candle_of_older"]])

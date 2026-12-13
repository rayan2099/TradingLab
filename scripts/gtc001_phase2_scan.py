"""GTC-001 Phase 2: broad zone-pattern opportunity scan over permitted local bars.

Enumerates completed patterns (mother_sequence fakey + inside, engulf) and the candidate-zone
origin they retest, then applies the sequential filters with daily and 60m D-116 downtrend
quantified SEPARATELY. Engineering-qualified vs methodological validity are kept distinct.

Read-only, offline, $0. No new data fetch.
"""
from __future__ import annotations
from pathlib import Path
import json, os, collections, sys
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import deterministic_engine as de
from core.perception import observe, rows_of
from core.structural_trend import classify_structure

SYMS = ["AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL"]
DATA = os.path.expanduser("~/TradingLab_Data/alpaca_sip")
LO = "2025-12-08"; HI = "2026-12-02"


def main() -> None:
    counts = collections.Counter()
    reject = collections.Counter()
    zone_pattern = collections.Counter()
    hourly_downtrend_only = 0
    daily_downtrend_only = 0
    both_downtrend = 0
    surviving = []

    for s in SYMS:
        d = os.path.join(DATA, s)
        def load(fn):
            p = os.path.join(d, fn)
            return json.load(open(p)).get("bars", []) if os.path.exists(p) else []
        frames = {5: de.normalize_rth_bars(load("5m.json"), 5), 15: de.normalize_rth_bars(load("15m.json"), 15),
                  60: de.normalize_rth_bars(load("60m.json"), 60), 1440: de.normalize_daily_bars(load("daily.json"))}
        b15 = frames[15]
        window = [b for b in b15 if LO <= (b.get("end_iso") or "")[:10] <= HI]
        for bar in window:
            cutoff = bar["end"]
            obs = observe(frames, s, cutoff)
            # completed mother-sequence patterns (fakey + inside) from perception
            for f in (15,):
                ms = obs["lower_timeframes"].get(f"{f}m", {}).get("mother_sequences", {})
                for seq in rows_of(ms.get("sequences", [])):
                    if seq.get("state") != "complete":
                        continue
                    shape = seq.get("shape", "swept_low")
                    kind = "fakey" if shape == "swept_low" else "inside"
                    # zone origin the entry is near (from candidate_areas)
                    areas = obs["higher_timeframes"]["60m"]["candidate_areas"]
                    zone = "none"
                    for a in rows_of(areas.get("areas", [])):
                        if a.get("position_vs_last_close") == "contains_price":
                            zone = a.get("origins", ["candidate"])[0].split("_")[0]
                            break
                    counts["pattern_complete"] += 1
                    zone_pattern[(zone, kind)] += 1
                    # sequential filters
                    d116d = classify_structure(frames[1440], cutoff)["state"]
                    d116h = classify_structure(frames[60], cutoff)["state"]
                    if d116d == "ESTABLISHED_DOWN" and d116h == "ESTABLISHED_DOWN":
                        both_downtrend += 1; reject["downtrend_both"] += 1; continue
                    if d116d == "ESTABLISHED_DOWN":
                        daily_downtrend_only += 1; reject["downtrend_daily"] += 1; continue
                    if d116h == "ESTABLISHED_DOWN":
                        hourly_downtrend_only += 1; reject["downtrend_hourly"] += 1; continue
                    if zone == "none":
                        reject["no_candidate_zone"] += 1; continue
                    surviving.append({"symbol": s, "cutoff": bar.get("end_iso"), "zone": zone, "pattern": kind,
                                      "daily": d116d, "60m": d116h})
                    reject["survived_filters"] += 1

    print(json.dumps({
        "window": [LO, HI], "symbols": SYMS,
        "pattern_complete": counts["pattern_complete"],
        "zone_pattern_combos": dict(zone_pattern),
        "sequential_rejections": dict(reject),
        "downtrend_split": {"both": both_downtrend, "daily_only": daily_downtrend_only, "hourly_only": hourly_downtrend_only},
        "survivors": len(surviving),
        "engineering_qualified_note": "survivors pass the mechanical filters only; methodological validity is NOT established by survival",
    }, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

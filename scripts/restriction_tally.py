"""Which V1 restrictions exclude 15m setups, on the development slices only. Counts only; no outcomes, no tuning.

  python scripts/restriction_tally.py <scratch_dir>
Same population as scripts/trend_sensitivity.py. The active engine is called unchanged; "without X" removes X's
disqualifier from its result, and the pattern-scope variants only change which closes the scanner looks at.
"""
from __future__ import annotations

import bisect
import hashlib
import json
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
from core.structural_trend import UP_STRUCTURE, classify_structure  # noqa: E402
from methodology_v12 import Candle, engulf, mother_sequence  # noqa: E402

SELLER = ("INSIDE_SELLER", "CONFLICTING_SELLER_INSIDE_BUYER_ZONE", "OPPOSING_SELLER_LT_2R_POLICY")


def any_fakey(bars, i):
    """Shapes completing on bar i for any mother in the previous 19 bars: (same-session lengths, cross-session)."""
    same, cross = [], False
    for n in range(3, 21):
        if i + 1 < n:
            break
        seq = bars[i + 1 - n:i + 1]
        x = mother_sequence([Candle(b["o"], b["h"], b["l"], b["c"], session="regular") for b in seq])
        if x.get("state") == "complete" and x.get("pattern") == "fakey" and x.get("index") == n - 1:
            if seq[0]["et_date"] == seq[-1]["et_date"]:
                same.append(n)
            else:
                cross = True
    return same, cross


def main(scratch: Path):
    _, exposed = hd.exposure_ledger()
    _, dev = hd.partitions()
    rows, scope, seller_age = [], Counter(), Counter()
    for sym in dev:
        path = hd.OUT / "dev" / "slices" / f"{sym}.json"
        if not path.is_file() or json.loads(path.read_text())["discontinuities"]:
            continue
        entry = {"market": "US", "symbol": sym, "path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        journal = scratch / f"{sym}.jsonl"
        for f in scratch.glob(journal.name + "*"):
            f.unlink()
        lab = Lab([entry], hd._ms(hd.DEV_LAST, 16, 0), journal, discovery_mode=True)
        lab.chart(f"US:{sym}", 5, 1)
        full = {f: [decorate(b) for b in lab.feeds[f"US:{sym}"].read_frame(f)] for f in (15, 60, 1440)}
        ends = {f: [b["end"] for b in v] for f, v in full.items()}
        m15 = full[15]
        for i, bar in enumerate(m15):
            cut = bar["end"]
            when = datetime.fromtimestamp(cut / 1000, ET)
            if not hd.DEV_FIRST <= when.date() <= hd.DEV_LAST or when.date() in exposed:
                continue
            frames = {f: v[max(0, bisect.bisect_right(ends[f], cut) - 500):bisect.bisect_right(ends[f], cut)]
                      for f, v in full.items()}
            active = scan_bullish_fakey_at(frames, 15, cut)
            scope["closes_examined"] += 1
            same, cross = any_fakey(m15, i)
            if active:
                scope["active_scanner_fakey"] += 1
            elif 3 in same:
                scope["extra_if_3_bar_allowed"] += 1
            elif any(n > 10 for n in same):
                scope["extra_if_longer_than_10_bars"] += 1
            elif cross and not same:
                scope["extra_if_cross_session"] += 1
            if i and engulf(*[Candle(b["o"], b["h"], b["l"], b["c"], session="regular") for b in m15[i - 1:i + 1]]):
                a = m15[i - 1]
                if a["et_date"] == bar["et_date"] and bar["c"] > bar["o"]:
                    scope["same_session_bullish_engulfing_closes"] += 1
            if not active:
                continue
            obs = evaluate_v1_setup(f"US:{sym}", frames, cut, ltf_frame=15)
            dq = set(obs.disqualifiers)
            sellers = (detect_unbroken_seller_zones(frames[60][-120:], "60m", cut)
                       + detect_unbroken_seller_zones(frames[1440][-120:], "daily", cut))
            entry_px = active["entry_ref"]
            if any(z["lo"] <= entry_px <= z["hi"] for z in sellers):
                dq.add("INSIDE_SELLER")
            # the engine folds "entry inside seller" and legacy trend=down into one code; split them
            if "HTF_NEGATIVITY_PRESENT" in dq:
                dq.discard("HTF_NEGATIVITY_PRESENT")
                if "down" in obs.htf_trends.values():
                    dq.add("LEGACY_TREND_DOWN")
            # the engine applies its width abstain only when nothing else disqualifies; flag it on every row so that
            # removing another gate cannot silently skip it
            bz = obs.buyer_zone
            if bz and (bz["hi"] - bz["lo"]) / bz["hi"] * 100.0 > 8.0:
                dq.add("WIDTH_ABSTAIN")
            up = all(classify_structure(frames[f], cut)["state"] in UP_STRUCTURE for f in (1440, 60))
            if not up:
                dq.add("D117_NOT_BOTH_UP")
            above = sorted((z for z in sellers if z["lo"] > entry_px), key=lambda z: z["lo"])
            if "OPPOSING_SELLER_LT_2R_POLICY" in dq and above:
                days = (datetime.fromisoformat(when.date().isoformat()) - datetime.fromisoformat(above[0]["formed"])).days
                seller_age["same_day" if days == 0 else "1_to_5_days" if days <= 5 else "older"] += 1
                seller_age[f"timeframe_{above[0]['timeframe']}"] += 1
            rows.append(dq)
    trend = {"LEGACY_TREND_DOWN", "D117_NOT_BOTH_UP"}
    passing = lambda drop, with_trend: sum(not (r - set(drop) - (set() if with_trend else trend)) for r in rows)
    groups = {"nothing_removed": (), "2R_clearance": ("OPPOSING_SELLER_LT_2R_POLICY",),
              "seller_inside_buyer_zone": ("CONFLICTING_SELLER_INSIDE_BUYER_ZONE",),
              "entry_inside_seller": ("INSIDE_SELLER",), "all_three_seller_gates": SELLER,
              "buyer_zone": ("NO_RETESTED_BROKEN_HIGH_BUYER_ZONE",),
              "both_stop_limits": ("STOP_GT_3.0PCT", "EXECUTION_STOP_RISK_GT_3.0PCT")}
    print(json.dumps({
        "fakey_closes": len(rows), "pattern_scope": dict(scope),
        "blocked_per_gate": dict(Counter(x for r in rows for x in r).most_common()),
        "sole_blocker_with_trend": dict(Counter(next(iter(r)) for r in rows if len(r) == 1)),
        "sole_blocker_ignoring_trend": dict(Counter(next(iter(r - trend)) for r in rows if len(r - trend) == 1)),
        "pass_if_removed": {k: {"ignoring_trend": passing(v, False), "with_trend_rules": passing(v, True)}
                            for k, v in groups.items()},
        "pass_removing_trend_and_all_sellers": passing(SELLER, False),
        "nearest_seller_when_2R_blocks": dict(seller_age)}, indent=1))


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    main(out)

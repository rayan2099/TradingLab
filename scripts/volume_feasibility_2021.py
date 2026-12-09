#!/usr/bin/env python3
"""Outcome-blind 2021 event counting and matching feasibility (D-134). Counts only.

Reads partition 2021 and the 2020 warm-up, nothing later. Blind assembly never computes a return, excursion or
outcome (tested). Writes a private JSON beside the data and prints the figures the report is built from.
"""
from __future__ import annotations

import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import acquire_volume_study as A  # noqa: E402
from core import volume_study as S  # noqa: E402
from core import volume_study_feasibility as F  # noqa: E402
from core import volume_study_run as R  # noqa: E402

PARTITION, FIRST, LAST = "2021", "2021-01-04", "2021-12-31"
FOLDERS = ("warmup2020", "2021")


def tick(message, started=[time.time()]):
    print(f"[{time.time() - started[0]:7.0f}s] {message}", flush=True)


def universe_checks(stocks, members, events, daily_events):
    import pyarrow.parquet as pq
    universe = {q: v for q, v in json.loads((A.OUT / "universe.json").read_text()).items() if q[:4] == PARTITION}
    assets, actions, later = A.load_reference(A.OUT)
    out = {"quarters": {}}
    series = {}
    for folder in FOLDERS:                                    # nothing after 2021 is read here
        for path in sorted((A.OUT / "daily" / folder).glob("*.parquet")):
            d = pq.read_table(path, columns=["symbol", "t", "c", "v"]).to_pydict()
            for s, t, c, v in zip(d["symbol"], d["t"], d["c"], d["v"]):
                series.setdefault(s, []).append((A.datetime.fromtimestamp(t, A.ET).date().isoformat(), c, v))
    for s in series:
        series[s].sort()
    tick(f"screening data loaded ({len(series)} tickers)")
    for name, first, last, wstart, wend in A.quarters():
        if name[:4] != PARTITION:
            continue
        truncated = {s: [b for b in v if b[0] <= wend] for s, v in series.items()}
        picked, passing = A.screen(wstart, wend, truncated, assets, actions, later)
        out["quarters"][name] = {"window_ends_before_quarter": wend < first, "recomputed_equals_stored": picked == universe[name]["picked"],
                                 "passing_filters": passing, "window": [wstart, wend]}
    # eligibility at the event date
    out["intraday_events_outside_member_quarter"] = sum(o["quarter"] not in members[o["symbol"]] for o in events)
    out["daily_events_outside_member_quarter"] = sum(o["quarter"] not in members[o["symbol"]] for o in daily_events)
    out["daily_events_chronology_violations"] = sum(not (o["reference_date"] < o["departure_date"] < o["session"]) for o in daily_events)
    out["daily_events_reference_in_earlier_quarter"] = sum(R.quarter(o["reference_date"]) != o["quarter"] for o in daily_events)
    first_member = {s: min(q) for s, q in members.items()}
    out["daily_events_reference_before_first_member_quarter"] = sum(R.quarter(o["reference_date"]) < first_member[o["symbol"]] for o in daily_events)
    # identities
    roots = Counter()
    for q in universe:
        seen = {}
        for s in universe[q]["picked"]:
            for t in stocks[s].tickers:
                if t in seen and seen[t] != s:
                    roots[q] += 1
                seen[t] = s
    out["same_company_twice_in_a_quarter"] = dict(roots)
    out["members_with_ticker_change"] = sum(stocks[s].audit.get("pieces", 1) > 1 for s in stocks)
    out["members_total"] = len(stocks)
    # warm-up
    short_daily = short_intraday = 0
    for s, quarters in members.items():
        st = stocks[s]
        for q in quarters:
            first_day = next((d for d in sorted(st.sessions) if R.quarter(d) == q), None)
            if first_day is None:
                out.setdefault("member_quarters_without_intraday", 0)
                out["member_quarters_without_intraday"] += 1
                continue
            before_daily = sum(1 for b in st.daily if b["d"] < first_day)
            before_intraday = sum(1 for d in st.sessions if d < first_day)
            short_daily += before_daily < S.ZONE_LOOKBACK + S.LOOKBACK_DAILY
            short_intraday += before_intraday < S.LOOKBACK_SLOT + 2
    out["member_quarters_with_under_130_prior_daily_candles"] = short_daily
    out["member_quarters_with_under_22_prior_intraday_sessions"] = short_intraday
    out["member_quarters_total"] = sum(len(q) for q in members.values())
    return out


def main():
    tick("loading 2021 partition and warm-up")
    stocks, market, members = R.load(A.OUT, PARTITION)
    tick(f"{len(stocks)} stocks loaded")
    events, daily_events, counts, daily_counts, audit = [], [], Counter(), Counter(), Counter()
    for n, (symbol, stock) in enumerate(sorted(stocks.items()), 1):
        rows, c = R.intraday_observations(stock, market, members[symbol], FIRST, LAST, blind=True)
        drows, dc = R.daily_observations(stock, market, members[symbol], FIRST, LAST, blind=True)
        events += rows
        daily_events += drows
        counts.update(c)
        daily_counts.update(dc)
        audit.update({k: v for k, v in stock.audit.items() if k != "pieces"})
        if n % 25 == 0:
            tick(f"{n}/{len(stocks)} stocks; {len(events)} intraday and {len(daily_events)} daily events")
    audit.update({"market_" + k: v for k, v in market.audit.items() if k != "pieces"})
    tick("matching H1 / H2 / H3")
    high = [o for o in events if o["status"] == "HIGH"]
    low = [o for o in events if o["status"] == "ORDINARY"]
    matched = S.match(high, low, "intraday")
    tick("H1 matched")
    dhigh = [o for o in daily_events if o["status"] == "HIGH"]
    dlow = [o for o in daily_events if o["status"] == "ORDINARY"]
    dmatched = S.match(dhigh, dlow, "daily")
    result = {"counts": dict(counts), "daily_counts": dict(daily_counts), "corporate_actions": dict(audit)}
    zone = lambda z: [m for m in matched if m["event"]["at_zone"] == z]
    result["H1"] = F.diagnostics(matched, low, "intraday")
    result["H2_buyer_zone"] = F.diagnostics(zone(True), [o for o in low if o["at_zone"]], "intraday")
    result["H2_outside"] = F.diagnostics(zone(False), [o for o in low if not o["at_zone"]], "intraday")
    for klass in ("HIGH_ONLY", "MIXED"):
        sub = [m for m in matched if m["event"]["attribution"]["class"] == klass]
        result[f"H1_{klass}"] = F.diagnostics(sub, low, "intraday")
    result["H3"] = F.diagnostics(dmatched, dlow, "daily")
    for klass in ("HIGH_ONLY", "MIXED"):
        sub = [m for m in dmatched if m["event"]["attribution"]["class"] == klass]
        result[f"H3_{klass}"] = F.diagnostics(sub, dlow, "daily")

    def cells(rows, keys):
        return {"|".join(map(str, k)): v for k, v in sorted(Counter(tuple(o[x] if x != "klass" else o["attribution"]["class"] for x in keys)
                                                                 for o in rows).items(), key=str)}
    result["intraday_cells"] = {"status_zone": cells(events, ("status", "at_zone")),
                                "class_status_zone": cells(events, ("klass", "status", "at_zone")),
                                "by_quarter": cells(events, ("quarter", "status")),
                                "by_slot_group": cells([dict(o, slot=min(o["slot"] // 6, 3)) for o in events], ("slot", "status"))}
    result["daily_cells"] = {"status": cells(daily_events, ("status",)), "class_status": cells(daily_events, ("klass", "status")),
                             "by_quarter": cells(daily_events, ("quarter", "status"))}
    result["reference_mix"] = {"|".join(map(str, k)): v for k, v in F.reference_mix(events).items()}
    result["daily_reference_mix"] = {"|".join(map(str, k)): v for k, v in
                                     Counter((o["attribution"]["class"], o["attribution"]["high"], o["attribution"]["ordinary"]) for o in daily_events).items()}
    result["distinct"] = {
        "intraday_sessions": len({o["session"] for o in events}), "intraday_stocks": len({o["symbol"] for o in events}),
        "high_sessions": len({o["session"] for o in high}), "high_stocks": len({o["symbol"] for o in high}),
        "daily_stocks": len({o["symbol"] for o in daily_events}), "daily_high_stocks": len({o["symbol"] for o in dhigh}),
        "wick_below_share_high": sum(o["wick_below"] for o in high) / max(1, len(high)),
        "wick_below_share_ordinary": sum(o["wick_below"] for o in low) / max(1, len(low)),
        "closed_below_on_return_high": sum(o["closed_below_on_return"] for o in dhigh),
        "closed_below_on_return_ordinary": sum(o["closed_below_on_return"] for o in dlow),
        "large_gap_high": sum(o["large_gap"] for o in high), "large_gap_ordinary": sum(o["large_gap"] for o in low),
        "history_under_130_high": sum(o["history_days"] < 130 for o in high), "history_under_130_ordinary": sum(o["history_days"] < 130 for o in low),
        "daily_history_under_130": sum(o["history_days"] < 130 for o in daily_events)}
    cell = Counter((o["status"], o["at_zone"]) for o in events)
    result["adequacy_frozen_thresholds"] = {
        "H1": S.adequate("H1", result["H1"]["matched"], result["H1"]["events"], result["distinct"]["high_sessions"],
                         result["distinct"]["high_stocks"], min(len(high), len(low))),
        "H2": S.adequate("H2", result["H2_buyer_zone"]["matched"] + result["H2_outside"]["matched"], result["H1"]["events"],
                         result["distinct"]["high_sessions"], result["distinct"]["high_stocks"],
                         min(cell.get(k, 0) for k in (("HIGH", True), ("HIGH", False), ("ORDINARY", True), ("ORDINARY", False)))),
        "H3": S.adequate("H3", result["H3"]["matched"], result["H3"]["events"], 0, result["distinct"]["daily_high_stocks"], 0)}
    import pickle
    (A.OUT / "blind_events_2021.pkl").write_bytes(pickle.dumps({"intraday": events, "daily": daily_events}))
    # why events stay unmatched, and how match rates move with the range tolerance (NOT adopted; frozen values stay)
    def quantiles(values):
        values = sorted(values)
        return [round(values[int(q * (len(values) - 1))], 2) for q in (0.05, 0.25, 0.5, 0.75, 0.95)] if values else []
    result["range_atr_quantiles_high_events"] = {
        "matched": quantiles([m["event"]["range_atr"] for m in matched if m["controls"]]),
        "unmatched": quantiles([m["event"]["range_atr"] for m in matched if not m["controls"]]),
        "ordinary_pool": quantiles([o["range_atr"] for o in low[::20]])}
    result["daily_range_atr_quantiles_high_events"] = {
        "matched": quantiles([m["event"]["range_atr"] for m in dmatched if m["controls"]]),
        "unmatched": quantiles([m["event"]["range_atr"] for m in dmatched if not m["controls"]]),
        "ordinary_pool": quantiles([o["range_atr"] for o in dlow])}
    sens = {}
    saved = {k: dict(v) for k, v in S.CALIPERS.items()}
    for factor in (2.0, 3.0):
        for frame, pool, hi in (("intraday", low, high), ("daily", dlow, dhigh)):
            S.CALIPERS[frame]["range_atr"] = ("ratio", factor)
            m2 = S.match(hi, pool, frame)
            d2 = F.diagnostics(m2, pool, frame)
            sens[f"{frame}_range_x{factor}"] = {k: d2[k] for k in ("events", "matched", "strict", "by_step", "worst_smd_after",
                                                                 "effective_control_size", "max_reuse")}
        S.CALIPERS.update({k: dict(v) for k, v in saved.items()})
    result["range_tolerance_sensitivity_not_adopted"] = sens
    tick("universe checks")
    result["universe"] = universe_checks(stocks, members, events, daily_events)
    out = A.OUT / "feasibility_2021.json"
    out.write_text(json.dumps(result, indent=1, default=str))
    tick(f"DONE; private copy at {out.name}")


if __name__ == "__main__":
    main()

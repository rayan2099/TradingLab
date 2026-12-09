"""Assembly and evaluation for H1-H3 (D-133). NOT AUTHORIZED to run on historical data.

There is deliberately no command-line entry point and nothing calls `load` on the real data folder. Verified on
synthetic data only. `load` reads the requested partition and the warm-up before it, never a later one.
"""
from __future__ import annotations

import json
import statistics
from collections import Counter
from datetime import datetime
from pathlib import Path

from core import corporate_actions_check as CA
from core import volume_study as S

PARTITIONS = {"2021": ("warmup2020", "2021"), "2022": ("warmup2020", "2021", "2022"),
              "2023": ("warmup2020", "2021", "2022", "2023")}


def quarter(day):
    return f"{day[:4]}Q{(int(day[5:7]) + 2) // 3}"


def _ratio_of_body(b):
    return abs(b["c"] - b["o"]) / (b["h"] - b["l"]) if b["h"] > b["l"] else 0.0


def _sign(x):
    return (x > 0) - (x < 0)


class Stock:
    """One stock's series. Every rule is a ratio or a comparison inside one series, so adjusting once to the end of
    the loaded data gives the same result as adjusting as of each observation date (tested)."""

    def __init__(self, symbol, daily, five, calendar, splits=(), resets=()):
        end = daily[-1]["d"] if daily else "0000"
        self.symbol, self.resets, self.audit = symbol, list(resets), {}
        self.daily = S.adjust(daily, list(splits), end)
        self.index = {b["d"]: i for i, b in enumerate(self.daily)}
        self.sessions, self.flat, self.at = {}, [], {}
        for d in sorted(five):
            candles, _ = S.candles_15m(S.adjust(five[d], list(splits), end), calendar[d])
            self.sessions[d] = candles
            for c in candles:
                self.at[(d, c["slot"])] = len(self.flat)
                self.flat.append(c)
        self.status = S.volume_status_series(self.flat)

    def liquidity(self, i):
        return statistics.median(b["c"] * b["v"] for b in self.daily[max(0, i - 20):i])

    def spans_reset(self, i, end_day):
        return S.crosses_reset(self.resets, self.daily[max(0, i - S.ZONE_LOOKBACK)]["d"], end_day)


def intraday_observations(stock, market, member_quarters, first, last, blind=False, variants=False):
    """H1/H2 observations: one per confirming candle, with covariates known by then.
    blind=True computes NO return, excursion or outcome: only whether the primary window exists (completeness)."""
    out, counts = [], Counter()
    for d, session in stock.sessions.items():
        i = stock.index.get(d)
        if not first <= d <= last or quarter(d) not in member_quarters or d not in market.sessions or i is None:
            continue
        atr = S.atr(stock.daily, i)
        if atr is None:
            counts["session_excluded_no_history"] += 1
            continue
        if stock.spans_reset(i, d):
            counts["session_excluded_corporate_action_reset"] += 1
            continue
        zones = S.zones(stock.daily[:i])                       # completed days before this session only
        previous_daily = stock.daily[i - 1]["c"]
        spy = market.sessions[d]
        candidates = []
        for r in range(1, len(session)):
            pos = stock.at[(d, r)]
            volume = stock.status[pos]
            counts[f"reference_{volume['status']}"] += 1
            if volume["status"] not in ("HIGH", "ORDINARY", "INSUFFICIENT") or "c" not in session[r]:
                continue
            result = S.confirmation(session, r)
            counts[f"{volume['status']}_{result['state']}"] += 1
            if result["state"] == "CONFIRMED":
                previous = next(session[j]["c"] for j in range(r - 1, -1, -1) if "c" in session[j])
                shape = S.gap_range(session[r], previous)
                hits = S.location(shape["lo"], shape["hi"], zones)
                candidates.append({"trigger": result["slot"], "ref_time": r, "status": volume["status"], "volume": volume,
                                   "result": result, "pos": pos, "shape": shape, "zones": hits, "at_zone": bool(hits),
                                   "previous": previous,
                                   "variants": S.zone_variants(zones, session[r], shape, hits, atr) if variants else None})
        groups = S.attribute(candidates)
        group_of = {}
        for x in candidates:
            group_of.setdefault(x["trigger"], []).append(x)
        for c in S.one_event_per_trigger(candidates):
            r, k, shape = c["ref_time"], c["trigger"], c["shape"]
            ref = session[r]
            state, spy_state = S.horizon_state_15m(session, k), S.horizon_state_15m(spy, k)
            back = stock.flat[c["pos"] - S.RISE_15M] if c["pos"] >= S.RISE_15M else None
            if state != "OK" or spy_state != "OK":
                counts[f"{c['status']}_outcome_{state if state != 'OK' else 'MARKET_' + spy_state}"] += 1
                continue
            if back is None or "c" not in back or "c" not in spy[k]:
                counts["excluded_missing_context"] += 1
                continue
            row = {
                "id": (stock.symbol, d, r), "symbol": stock.symbol, "session": d, "session_index": i,
                "quarter": quarter(d), "slot": r, "status": c["status"], "attribution": groups[k],
                "direction": _sign(ref["c"] - c["previous"]), "at_zone": c["at_zone"],
                "range_atr": (shape["hi"] - shape["lo"]) / atr, "body_share": _ratio_of_body(ref),
                "atr_pct": atr / previous_daily, "prior_move_atr": (ref["c"] - back["c"]) / atr,
                "market_from_open": spy[k]["c"] / spy[0]["o"] - 1, "liquidity": stock.liquidity(i),
                "delay": k - r, "wick_below": c["result"]["wick_below"], "volume": c["volume"], "zones": c["zones"],
                "history_days": i, "large_gap": shape["gap_size"] >= S.GAP_FLAG_CANDLE_ATR * atr}
            if variants:                                  # diagnostic zone definitions Z1-Z3; Z0 is the frozen one
                row["zv"] = c["variants"]
                row["attr_z"] = {z: {"high_at_zone": sum(bool(x["variants"][z]) for x in group_of[k] if x["status"] == "HIGH"),
                                     "ordinary_at_zone": sum(bool(x["variants"][z]) for x in group_of[k] if x["status"] == "ORDINARY")}
                                 for z in ("Z0", "Z1", "Z2", "Z3")}
            if blind and c["status"] == "ORDINARY":
                row.update(zones=len(c["zones"]), volume={"status": "ORDINARY"})      # keeps memory small for controls
            if not blind:
                horizon, spy_horizon = S.horizon_15m(session, k), S.horizon_15m(spy, k)
                row.update(outcome=S.outcome(horizon["ret"], spy_horizon["ret"], atr, previous_daily),
                           ret=horizon["ret"], best=horizon["best"], worst=horizon["worst"])
            out.append(row)
    return out, counts


def daily_observations(stock, market, member_quarters, first, last, blind=False):
    """H3 observations: the first return to a reference candle, one per return day."""
    days, candidates, counts = stock.daily, [], Counter()
    for r in range(1, len(days)):
        volume = S.volume_status_daily(days, r)
        for found in S.returns_to(days, r):
            counts["repeat_returns" if found["rank"] > 1 else f"first_returns_{volume['status']}"] += 1
            if found["rank"] == 1:
                candidates.append({"trigger": found["index"], "ref_time": r, "status": volume["status"],
                                   "volume": volume, "found": found})
    groups = S.attribute(candidates)
    out = []
    for c in S.one_event_per_trigger(candidates):
        j, r = c["trigger"], c["ref_time"]
        d = days[j]["d"]
        if not first <= d <= last or quarter(d) not in member_quarters:
            continue
        atr_ref, atr_now = S.atr(days, r), S.atr(days, j)
        m = market.index.get(d)
        if atr_ref is None or atr_now is None or m is None or r < S.RISE_DAILY or m < 10:
            counts["excluded_no_history"] += 1
            continue
        if stock.spans_reset(r, d):
            counts["excluded_corporate_action_reset"] += 1
            continue
        state, spy_state = S.horizon_state_daily(days, j), S.horizon_state_daily(market.daily, m)
        if state != "OK" or spy_state != "OK" or stock.spans_reset(r, days[j + S.HORIZON_DAILY]["d"]):
            counts[f"{c['status']}_outcome_MISSING"] += 1
            continue
        ref = days[r]
        shape = S.gap_range(ref, days[r - 1]["c"])
        found = c["found"]
        row = {
            "id": (stock.symbol, d), "symbol": stock.symbol, "session": d, "session_index": m, "quarter": quarter(d),
            "year": d[:4], "status": c["status"], "attribution": groups[j],
            "direction": _sign(ref["c"] - days[r - 1]["c"]),
            "range_atr": (shape["hi"] - shape["lo"]) / atr_ref, "body_share": _ratio_of_body(ref),
            "atr_pct": atr_now / days[j - 1]["c"], "prior_move_atr": (ref["c"] - days[r - S.RISE_DAILY]["c"]) / atr_ref,
            "market_prior_10": market.daily[m]["c"] / market.daily[m - 10]["c"] - 1, "liquidity": stock.liquidity(j),
            "departure_pct": found["departure_pct"], "age": found["age"], "reference_date": ref["d"],
            "departure_date": days[found["departure_index"]]["d"], "closed_below_on_return": found["closed_below_on_return"],
            "volume": c["volume"], "history_days": r}
        if not blind:
            horizon, spy = S.horizon_daily(days, j), S.horizon_daily(market.daily, m)
            row.update(outcome=S.outcome(horizon["ret"], spy["ret"], atr_now, days[j - 1]["c"]), ret=horizon["ret"],
                       regular_log=horizon["regular_log"], overnight_log=horizon["overnight_log"])
        out.append(row)
    return out, counts


def _cluster(name):
    return {"session": lambda o: o["session"], "block": lambda o: o["session_index"] // S.H3_BLOCK,
            "symbol": lambda o: o["symbol"]}[name]


def robust(matched, estimate, interaction, cluster):
    """Same sign without the 5% of clusters that help most, in all quarters but one, and (H1, H3) in 60% of stocks."""
    sign = _sign(estimate)
    cells = S.matched_cells(matched, interaction, cluster)
    contribution = sorted(range(len(cells)), key=lambda c: -sign * (cells[c][0] - cells[c][2]
                                                                    - (cells[c][4] - cells[c][6] if interaction else 0)))
    drop = set(contribution[:max(1, len(cells) // 20)])
    kept = [c for k, c in enumerate(cells) if k not in drop]
    import numpy as np
    without = S._estimate(list(np.array(kept).sum(axis=0)), interaction) if kept else None
    quarters = sorted({m["event"]["quarter"] for m in matched})
    per_quarter = [S.bootstrap_effect([m for m in matched if m["event"]["quarter"] == q], interaction, cluster, n=1)
                   for q in quarters]
    same = sum(1 for r in per_quarter if r and _sign(r["estimate"]) == sign)
    checks = {"without_best_clusters": without, "quarters_same_sign": same, "quarters": len(quarters)}
    ok = without is not None and _sign(without) == sign and same >= len(quarters) - 1
    if not interaction:
        rows = S.paired_differences(matched)
        groups = {}
        for r in rows:
            groups.setdefault(r["symbol"], []).append(r["diff"])
        big = [statistics.fmean(v) for v in groups.values() if len(v) >= 10]
        checks["share_of_stocks_same_sign"] = sum(_sign(x) == sign for x in big) / len(big) if big else None
        ok = ok and bool(big) and checks["share_of_stocks_same_sign"] >= 0.60
    return ok, checks


def evaluate(intraday, daily, resamples=S.BOOTSTRAP_N):
    """Needs outcomes: refuses blind observations."""
    if any("outcome" not in o for o in intraday + daily):
        raise ValueError("observations are outcome-blind")
    high = lambda rows: [o for o in rows if o["status"] == "HIGH"]
    low = lambda rows: [o for o in rows if o["status"] == "ORDINARY"]
    matched = {"H1": S.match(high(intraday), low(intraday), "intraday")}
    matched["H2"] = matched["H1"]
    matched["H3"] = S.match(high(daily), low(daily), "daily")
    results = {}
    for name in ("H1", "H2", "H3"):
        interaction, cluster = name == "H2", "block" if name == "H3" else "session"
        rows = S.paired_differences(matched[name])
        source = daily if name == "H3" else intraday
        cells = Counter((o["status"], o["at_zone"] if interaction else None) for o in source)
        expected = 4 if interaction else 2
        entry = {"events": len(matched[name]), "matched": len(rows), "cells": {f"{k[0]}|{k[1]}": v
                                                                              for k, v in sorted(cells.items(), key=str)}}
        entry["sized"] = S.adequate(name, len(rows), len(matched[name]), len({r["session"] for r in rows}),
                                    len({r["symbol"] for r in rows}), min(cells.values()) if len(cells) == expected else 0)
        main = S.bootstrap_effect(matched[name], interaction, _cluster(cluster), n=resamples)
        entry["estimate"], entry["interval"] = (main["estimate"], main) if main else (None, None)
        if main:
            entry["symbol_check"] = S.bootstrap_effect(matched[name], interaction, _cluster("symbol"), n=resamples)
            entry["robust"], entry["robustness"] = robust(matched[name], main["estimate"], interaction, _cluster(cluster))
        results[name] = entry
    adjusted = S.holm({k: v["interval"]["p"] if v["interval"] else 1.0 for k, v in results.items()})
    for name, entry in results.items():
        entry["adjusted_p"] = adjusted[name]
        if entry["estimate"] is None:
            entry["verdict"] = "INCONCLUSIVE (no matched events)"
            continue
        wide = max(entry["interval"]["high"], entry["symbol_check"]["high"] if entry["symbol_check"] else -9), \
            min(entry["interval"]["low"], entry["symbol_check"]["low"] if entry["symbol_check"] else 9)
        entry["verdict"] = S.verdict(name, entry["estimate"], wide[1], wide[0], adjusted[name], entry["sized"], entry["robust"])
    return results


def load(root, partition):
    """Read bars for `partition` plus earlier ones. Returns (stocks, market, member quarters by symbol)."""
    import pyarrow.parquet as pq
    from zoneinfo import ZoneInfo
    import gzip
    root, folders = Path(root), PARTITIONS[partition]
    eastern = ZoneInfo("America/New_York")

    def gz(name):
        return json.loads(gzip.decompress((root / "reference" / name).read_bytes()))

    last_day = f"{partition}-12-31"
    calendar = {c["date"]: int(c["close"][:2]) * 60 + int(c["close"][-2:])
                for c in gz("calendar.json.gz") if c["date"] <= last_day}
    actions = {}
    for folder in folders:
        for kind, items in gz(f"actions_{folder}.json.gz").items():
            actions.setdefault(kind, []).extend(items)
    universe = {q: v for q, v in json.loads((root / "universe.json").read_text()).items() if q[:4] == partition}
    members = {}
    for q, entry in universe.items():
        for s in entry["picked"]:
            members.setdefault(s, set()).add(q)
    renames = [(a["old_symbol"], a["new_symbol"], a["process_date"]) for a in actions.get("name_changes", [])
               if a.get("old_symbol") != a.get("new_symbol")]

    def chain(symbol):
        """(ticker, from, until) pieces for one company: earlier names before, later names after."""
        pieces, ticker, until = [], symbol, "9999"
        for old, new, day in sorted(renames, key=lambda x: x[2], reverse=True):
            if new == ticker and day < until:
                pieces.append((ticker, day, until))
                ticker, until = old, day
        pieces.append((ticker, "0000", until))
        ticker = symbol
        for old, new, day in sorted(renames, key=lambda x: x[2]):
            if old == ticker:
                pieces = [(t, a, min(b, day)) for t, a, b in pieces]
                pieces.append((new, day, "9999"))
                ticker = new
        return pieces

    wanted = {t for s in list(members) + ["SPY"] for t, _, _ in chain(s)}
    daily, five = {}, {}
    for folder in folders:
        for path in sorted((root / "daily" / folder).glob("*.parquet")):
            d = pq.read_table(path).to_pydict()
            for row in zip(d["symbol"], d["t"], d["o"], d["h"], d["l"], d["c"], d["v"]):
                if row[0] in wanted:
                    day = datetime.fromtimestamp(row[1], eastern).date().isoformat()
                    daily.setdefault(row[0], {})[day] = dict(zip("ohlcv", row[2:]), d=day)
        for path in sorted((root / "intraday" / folder).glob("*.parquet")):
            if path.name.split(".")[0] not in wanted:
                continue
            d = pq.read_table(path).to_pydict()
            for row in zip(d["symbol"], d["t"], d["o"], d["h"], d["l"], d["c"], d["v"]):
                at = datetime.fromtimestamp(row[1], eastern)
                day = at.date().isoformat()
                five.setdefault(row[0], {}).setdefault(day, {})[at.hour * 60 + at.minute] = dict(
                    zip("ohlcv", row[2:]), d=day, m=at.hour * 60 + at.minute)

    def build(symbol):
        pieces = chain(symbol)
        tickers = {t for t, _, _ in pieces}
        days, bars = {}, {}
        for ticker, start, until in pieces:
            days.update({d: b for d, b in daily.get(ticker, {}).items() if start <= d < until})
            bars.update({d: list(m.values()) for d, m in five.get(ticker, {}).items()
                         if start <= d < until and d in calendar})
        records = [("split", a["ex_date"], float(a["new_rate"]) / float(a["old_rate"]))
                   for k in ("forward_splits", "reverse_splits") for a in actions.get(k, []) if a["symbol"] in tickers]
        records += [("split", a["ex_date"], 1 + float(a["rate"])) for a in actions.get("stock_dividends", [])
                    if a["symbol"] in tickers]
        records += [("reset", a["ex_date"], None) for a in actions.get("spin_offs", []) if a.get("source_symbol") in tickers]
        records += [("reset", a["effective_date"], None) for a in actions.get("unit_splits", [])
                    if a.get("old_symbol") in tickers]
        series = [days[d] for d in sorted(days)]
        # a renamed company is one series: its junction must be continuous, or it is treated as a reset
        reviewed = CA.review(series, records, junctions=[start for _, start, _ in pieces if start != "0000"])
        stock = Stock(symbol, series, bars, calendar, reviewed["splits"], reviewed["resets"])
        stock.audit = dict(reviewed["counts"], pieces=len(pieces))
        stock.root, stock.tickers = pieces[0][0], tickers
        return stock

    return {s: build(s) for s in sorted(members)}, build("SPY"), members

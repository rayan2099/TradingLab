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
        self.symbol, self.resets = symbol, list(resets)
        self.daily = S.adjust(daily, list(splits), end)
        self.index = {b["d"]: i for i, b in enumerate(self.daily)}
        self.sessions, self.flat, self.at = {}, [], {}
        for d in sorted(five):
            candles, _ = S.candles_15m(S.adjust(five[d], list(splits), end), calendar[d])
            self.sessions[d] = candles
            for c in candles:
                self.at[(d, c["slot"])] = len(self.flat)
                self.flat.append(c)

    def liquidity(self, i):
        return statistics.median(b["c"] * b["v"] for b in self.daily[max(0, i - 20):i])

    def spans_reset(self, i, end_day):
        return S.crosses_reset(self.resets, self.daily[max(0, i - S.ZONE_LOOKBACK)]["d"], end_day)


def intraday_observations(stock, market, member_quarters, first, last):
    """H1/H2 observations: one per confirming candle, with covariates known by then and the outcome after it."""
    out, counts = [], Counter()
    for d, session in stock.sessions.items():
        i = stock.index.get(d)
        if not first <= d <= last or quarter(d) not in member_quarters or d not in market.sessions or i is None:
            continue
        atr = S.atr(stock.daily, i)
        if atr is None or stock.spans_reset(i, d):
            counts["excluded_no_history_or_reset"] += 1
            continue
        zones = S.zones(stock.daily[:i])                       # completed days before this session only
        previous_daily = stock.daily[i - 1]["c"]
        spy = market.sessions[d]
        candidates = []
        for r in range(1, len(session)):
            pos = stock.at[(d, r)]
            volume = S.volume_status_15m(stock.flat, pos)
            if volume["status"] not in ("HIGH", "ORDINARY"):
                counts[f"reference_{volume['status']}"] += 1
                continue
            result = S.confirmation(session, r)
            counts[f"{volume['status']}_{result['state']}"] += 1
            if result["state"] == "CONFIRMED":
                candidates.append({"trigger": result["slot"], "ref_time": r, "status": volume["status"],
                                   "volume": volume, "result": result, "pos": pos})
        for c in S.one_event_per_trigger(candidates):
            r, k = c["ref_time"], c["trigger"]
            ref = session[r]
            previous = next(session[j]["c"] for j in range(r - 1, -1, -1) if "c" in session[j])
            shape = S.gap_range(ref, previous)
            horizon = S.horizon_15m(session, k)
            spy_horizon = S.horizon_15m(spy, k)
            if horizon["state"] != "OK" or spy_horizon["state"] != "OK":
                state = horizon["state"] if horizon["state"] != "OK" else "MARKET_MISSING"
                counts[f"{c['status']}_outcome_{state}"] += 1
                continue
            back = stock.flat[c["pos"] - S.RISE_15M] if c["pos"] >= S.RISE_15M else None
            if back is None or "c" not in back or "o" not in spy[0] or "c" not in spy[k]:
                counts["excluded_missing_context"] += 1
                continue
            hits = S.location(shape["lo"], shape["hi"], zones)
            out.append({
                "symbol": stock.symbol, "session": d, "session_index": i, "quarter": quarter(d), "slot": r,
                "status": c["status"], "direction": _sign(ref["c"] - previous), "at_zone": bool(hits),
                "range_atr": (shape["hi"] - shape["lo"]) / atr, "body_share": _ratio_of_body(ref),
                "atr_pct": atr / previous_daily, "prior_move_atr": (ref["c"] - back["c"]) / atr,
                "market_from_open": spy[k]["c"] / spy[0]["o"] - 1, "liquidity": stock.liquidity(i),
                "delay": k - r, "outcome": S.outcome(horizon["ret"], spy_horizon["ret"], atr, previous_daily),
                "ret": horizon["ret"], "best": horizon["best"], "worst": horizon["worst"],
                "wick_below": c["result"]["wick_below"], "volume": c["volume"], "zones": hits,
                "large_gap": shape["gap_size"] >= S.GAP_FLAG_CANDLE_ATR * atr})
    return out, counts


def daily_observations(stock, market, member_quarters, first, last):
    """H3 observations: the first return to a reference candle, one per return day."""
    days, candidates, counts = stock.daily, [], Counter()
    for r in range(1, len(days)):
        volume = S.volume_status_daily(days, r)
        if volume["status"] == "INSUFFICIENT":
            continue
        for found in S.returns_to(days, r):
            counts["repeat_returns" if found["rank"] > 1 else "first_returns"] += 1
            if found["rank"] == 1:
                candidates.append({"trigger": found["index"], "ref_time": r, "status": volume["status"],
                                   "volume": volume, "found": found})
    out = []
    for c in S.one_event_per_trigger(candidates):
        j, r = c["trigger"], c["ref_time"]
        d = days[j]["d"]
        if not first <= d <= last or quarter(d) not in member_quarters:
            continue
        atr_ref, atr_now = S.atr(days, r), S.atr(days, j)
        m = market.index.get(d)
        if atr_ref is None or atr_now is None or m is None or r < S.RISE_DAILY or m < 10 or stock.spans_reset(r, d):
            counts["excluded_no_history_or_reset"] += 1
            continue
        horizon = S.horizon_daily(days, j)
        spy = S.horizon_daily(market.daily, m)
        if horizon["state"] != "OK" or spy["state"] != "OK" or stock.spans_reset(r, days[j + S.HORIZON_DAILY]["d"]):
            counts[f"{c['status']}_outcome_MISSING"] += 1
            continue
        ref = days[r]
        shape = S.gap_range(ref, days[r - 1]["c"])
        found = c["found"]
        out.append({
            "symbol": stock.symbol, "session": d, "session_index": m, "quarter": quarter(d), "year": d[:4],
            "status": c["status"], "direction": _sign(ref["c"] - days[r - 1]["c"]),
            "range_atr": (shape["hi"] - shape["lo"]) / atr_ref, "body_share": _ratio_of_body(ref),
            "atr_pct": atr_now / days[j - 1]["c"], "prior_move_atr": (ref["c"] - days[r - S.RISE_DAILY]["c"]) / atr_ref,
            "market_prior_10": market.daily[m]["c"] / market.daily[m - 10]["c"] - 1, "liquidity": stock.liquidity(j),
            "departure_pct": found["departure_pct"], "age": found["age"],
            "outcome": S.outcome(horizon["ret"], spy["ret"], atr_now, days[j - 1]["c"]),
            "ret": horizon["ret"], "regular_log": horizon["regular_log"], "overnight_log": horizon["overnight_log"],
            "closed_below_on_return": found["closed_below_on_return"], "volume": c["volume"]})
    return out, counts


def robust(rows, estimate, by_symbol):
    """Same sign without the 5% of sessions that help most, in 3 of 4 quarters, and (not H2) in 60% of stocks."""
    interaction = not by_symbol
    sign = _sign(estimate)
    totals = Counter()
    for r in rows:
        weight = 1 if (r["at_zone"] or not interaction) else -1
        totals[r["session"]] += sign * weight * r["diff"]
    best = {s for s, _ in totals.most_common(max(1, len(totals) // 20))}
    checks = {"without_best_sessions": S.effect([r for r in rows if r["session"] not in best], interaction)}
    quarters = sorted({quarter(r["session"]) for r in rows})
    per_quarter = [S.effect([r for r in rows if quarter(r["session"]) == q], interaction) for q in quarters]
    checks["quarters_same_sign"] = sum(1 for x in per_quarter if x is not None and _sign(x) == sign)
    ok = (checks["without_best_sessions"] is not None and _sign(checks["without_best_sessions"]) == sign
          and checks["quarters_same_sign"] >= len(quarters) - 1)
    if by_symbol:
        groups = {}
        for r in rows:
            groups.setdefault(r["symbol"], []).append(r["diff"])
        big = [statistics.fmean(v) for v in groups.values() if len(v) >= 10]
        checks["share_of_stocks_same_sign"] = sum(_sign(x) == sign for x in big) / len(big) if big else None
        ok = ok and bool(big) and checks["share_of_stocks_same_sign"] >= 0.60
    return ok, checks


def evaluate(intraday, daily, resamples=S.BOOTSTRAP_N):
    results = {}
    matched = {"H1": S.match([o for o in intraday if o["status"] == "HIGH"],
                             [o for o in intraday if o["status"] == "ORDINARY"], "intraday")}
    matched["H2"] = matched["H1"]
    matched["H3"] = S.match([o for o in daily if o["status"] == "HIGH"],
                            [o for o in daily if o["status"] == "ORDINARY"], "daily")
    for name in ("H1", "H2", "H3"):
        interaction = name == "H2"
        rows = S.paired_differences(matched[name])
        estimate = S.effect(rows, interaction)
        source = daily if name == "H3" else intraday
        cells = Counter((o["status"], o["at_zone"] if interaction else None) for o in source)
        expected = 4 if interaction else 2
        entry = {"events": len(matched[name]), "matched": len(rows), "estimate": estimate,
                 "cells": {f"{k[0]}|{k[1]}": v for k, v in sorted(cells.items(), key=str)}}
        entry["sized"] = S.adequate(name, len(rows), len(matched[name]), len({r["session"] for r in rows}),
                                    len({r["symbol"] for r in rows}), min(cells.values()) if len(cells) == expected else 0)
        if estimate is not None:
            entry["interval"] = S.cluster_bootstrap(rows, "block" if name == "H3" else "session", interaction, n=resamples)
            entry["symbol_check"] = S.cluster_bootstrap(rows, "symbol", interaction, n=resamples)
            entry["robust"], entry["robustness"] = robust(rows, estimate, by_symbol=not interaction)
        results[name] = entry
    adjusted = S.holm({k: v["interval"]["p"] if "interval" in v else 1.0 for k, v in results.items()})
    for name, entry in results.items():
        entry["adjusted_p"] = adjusted[name]
        if entry["estimate"] is None:
            entry["verdict"] = "INCONCLUSIVE (no matched events)"
        else:
            entry["verdict"] = S.verdict(name, entry["estimate"], entry["interval"]["low"], entry["interval"]["high"],
                                         adjusted[name], entry["sized"], entry["robust"])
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
        splits = [(a["ex_date"], float(a["new_rate"]) / float(a["old_rate"]))
                  for k in ("forward_splits", "reverse_splits") for a in actions.get(k, []) if a["symbol"] in tickers]
        splits += [(a["ex_date"], 1 + float(a["rate"])) for a in actions.get("stock_dividends", []) if a["symbol"] in tickers]
        resets = [a["ex_date"] for a in actions.get("spin_offs", []) if a.get("source_symbol") in tickers]
        resets += [a["effective_date"] for a in actions.get("unit_splits", []) if a.get("old_symbol") in tickers]
        return Stock(symbol, [days[d] for d in sorted(days)], bars, calendar, splits, resets)

    return {s: build(s) for s in sorted(members)}, build("SPY"), members

"""Deterministic definitions for the volume and zone-location event study (D-133; specification sections 3 to 7).

Pure functions on bars passed in by the caller. Nothing here reads the data folder, and there is NO runner:
running H1-H3 on historical data is not authorized. Every number is an engineering choice, except that the
3% daily buying/selling candle is the teacher's figure. Verified on synthetic data only.

Bars: dicts with o, h, l, c, v and d (ISO date). Intraday 5-minute bars also have m (minute of day, New York).
Series passed to any function must already be split-adjusted AS OF the observation date (see `adjust`).
"""
from __future__ import annotations

import math
import random
import statistics

OPEN_MINUTE, FULL_CLOSE = 570, 960                 # 09:30, 16:00
LOOKBACK_15M, LOOKBACK_SLOT, MAX_REACH = 20, 20, 30  # candles, sessions, sessions
LOOKBACK_DAILY = 10
CONFIRM_MAX, HORIZON_15M, HORIZON_DAILY = 26, 4, 5
SWING_K, ZONE_LOOKBACK, DEPARTURE = 3, 120, 0.03
TEACHER_CANDLE = 0.03                              # teacher's daily buying/selling candle; NOT the departure rule
H3_MAX_AGE = 120
RISE_15M, RISE_DAILY = 20, 10
ATR_N, GAP_FLAG_CANDLE_ATR, GAP_FLAG_OPEN_ATR = 14, 0.5, 1.0
WINSOR = 5.0                                       # ATR units
BOOTSTRAP_N, SEED, H3_BLOCK = 10_000, 20261208, 10
MIN_EFFECT = {"H1": 0.05, "H2": 0.05, "H3": 0.15}  # ATR units


# ------------------------------------------------------------------ corporate actions

def adjust(bars, splits, asof):
    """Re-base bars to the share basis of `asof`, using only splits already effective then.
    splits: (ex_date, new shares per old share). A stock dividend of r is (ex_date, 1 + r)."""
    out = []
    for b in bars:
        f = math.prod(rate for ex, rate in splits if b["d"] < ex <= asof)
        out.append(dict(b, o=b["o"] / f, h=b["h"] / f, l=b["l"] / f, c=b["c"] / f, v=b["v"] * f))
    return out


def crosses_reset(resets, first_day, last_day):
    """Spin-offs and unit splits cannot be adjusted: any observation spanning one is excluded and counted."""
    return any(first_day < ex <= last_day for ex in resets)


# ------------------------------------------------------------------ candles

def candles_15m(five, close_minute=FULL_CLOSE):
    """One session's 5-minute bars -> 15-minute candles. Bars at or after the close (closing auction,
    after hours) are returned separately and never merged into a regular candle."""
    regular, after = {}, []
    for b in sorted(five, key=lambda b: b["m"]):
        if b["m"] >= close_minute:
            after.append(b)
        elif b["m"] >= OPEN_MINUTE:
            regular.setdefault((b["m"] - OPEN_MINUTE) // 15, []).append(b)
    half = close_minute < FULL_CLOSE
    out = []
    for slot in range((close_minute - OPEN_MINUTE) // 15):
        part = regular.get(slot, [])
        c = {"d": five[0]["d"], "slot": slot, "complete": len(part) == 3, "half": half, "auction": slot == 0}
        if part:
            c.update(o=part[0]["o"], h=max(b["h"] for b in part), l=min(b["l"] for b in part),
                     c=part[-1]["c"], v=sum(b["v"] for b in part))
        c["eligible"] = c["complete"] and not half and slot != 0
        out.append(c)
    return out, after


def volume_status_15m(candles, i):
    """candles: one stock's 15m candles in time order. HIGH needs both A and B; ORDINARY is computable and not HIGH."""
    x = candles[i]
    if not x["eligible"]:
        return {"status": "NOT_ELIGIBLE"}
    days, same_slot, previous = [x["d"]], [], []
    for b in reversed(candles[:i]):
        if not b["half"] and b["d"] not in days:
            if len(days) > MAX_REACH:
                break
            days.append(b["d"])
        if b["eligible"]:
            if len(previous) < LOOKBACK_15M:
                previous.append(b["v"])
            if b["slot"] == x["slot"] and b["d"] != x["d"] and len(same_slot) < LOOKBACK_SLOT:
                same_slot.append(b["v"])
        if len(previous) == LOOKBACK_15M and len(same_slot) == LOOKBACK_SLOT:
            break
    if len(previous) < LOOKBACK_15M or len(same_slot) < LOOKBACK_SLOT:
        return {"status": "INSUFFICIENT"}
    a, b_ = x["v"] > max(previous), x["v"] > max(same_slot)
    return {"status": "HIGH" if a and b_ else "ORDINARY", "above_previous_20": a, "above_same_slot_20": b_,
            "rel_max_previous": x["v"] / max(previous), "rel_median_previous": x["v"] / statistics.median(previous),
            "rel_max_slot": x["v"] / max(same_slot), "rel_median_slot": x["v"] / statistics.median(same_slot)}


def volume_status_daily(days, i):
    if i < LOOKBACK_DAILY:
        return {"status": "INSUFFICIENT"}
    previous = [b["v"] for b in days[i - LOOKBACK_DAILY:i]]
    return {"status": "HIGH" if days[i]["v"] > max(previous) else "ORDINARY",
            "rel_max_previous": days[i]["v"] / max(previous),
            "rel_median_previous": days[i]["v"] / statistics.median(previous)}


def gap_range(bar, previous_close):
    """Raw range kept; `lo`/`hi` extend to the previous completed close when it lies outside. Not executable prices."""
    direction = "up" if previous_close < bar["l"] else "down" if previous_close > bar["h"] else "none"
    size = {"up": bar["l"] - previous_close, "down": previous_close - bar["h"], "none": 0.0}[direction]
    return {"raw_lo": bar["l"], "raw_hi": bar["h"], "raw_range": bar["h"] - bar["l"], "previous_close": previous_close,
            "lo": min(bar["l"], previous_close), "hi": max(bar["h"], previous_close),
            "gap": direction, "gap_size": size, "gap_pct": size / previous_close}


def atr(days, i, n=ATR_N):
    """Mean true range of the n completed daily candles before index i, in price units."""
    if i < n + 1:
        return None
    return statistics.fmean(max(days[j]["h"], days[j - 1]["c"]) - min(days[j]["l"], days[j - 1]["c"])
                            for j in range(i - n, i))


def direction_of(closes, i, n):
    """rise / fall / flat: close of candle i against the close n candles earlier."""
    if i < n:
        return None
    return "rise" if closes[i] > closes[i - n] else "fall" if closes[i] < closes[i - n] else "flat"


# ------------------------------------------------------------------ H1 / H2 confirmation

def confirmation(session, r):
    """session: one day's 15m candles by slot; r: slot of the reference candle (1 or later)."""
    previous = next((session[k]["c"] for k in range(r - 1, -1, -1) if "c" in session[k]), None)
    if previous is None or "c" not in session[r]:
        return {"state": "INCOMPLETE", "wick_below": False}
    ref = gap_range(session[r], previous)
    wick = False
    for k in range(r + 1, min(len(session), r + 1 + CONFIRM_MAX)):
        x = session[k]
        if not x["complete"]:
            return {"state": "INCOMPLETE", "wick_below": wick}
        if x["c"] > ref["hi"]:
            return {"state": "CONFIRMED", "slot": k, "delay": k - r, "wick_below": wick or x["l"] < ref["lo"]}
        if x["c"] < ref["lo"]:
            return {"state": "INVALIDATED", "slot": k, "wick_below": wick}
        wick = wick or x["l"] < ref["lo"]
    return {"state": "EXPIRED", "wick_below": wick}


def one_event_per_trigger(candidates):
    """One event per confirming (or return) candle: HIGH if any of its references is HIGH, taking the latest HIGH
    reference; otherwise the latest ORDINARY one. candidates: dicts with trigger, ref_time, status."""
    best = {}
    for c in candidates:
        if c["status"] not in ("HIGH", "ORDINARY"):
            continue
        key, rank = c["trigger"], (c["status"] == "HIGH", c["ref_time"])
        if key not in best or rank > (best[key]["status"] == "HIGH", best[key]["ref_time"]):
            best[key] = c
    return [best[k] for k in sorted(best)]


def horizon_15m(session, k):
    """Primary horizon: candles k+1..k+4 of the same session. Entry at the next open (achievable proxy)."""
    window = session[k + 1:k + 1 + HORIZON_15M]
    if len(window) < HORIZON_15M:
        return {"state": "TOO_LATE"}
    if not all(x["complete"] for x in window):
        return {"state": "MISSING"}
    entry = window[0]["o"]
    return {"state": "OK", "entry": entry, "ret": window[-1]["c"] / entry - 1,
            "ret_from_observed_close": window[-1]["c"] / session[k]["c"] - 1,
            "best": max(x["h"] for x in window) / entry - 1, "worst": min(x["l"] for x in window) / entry - 1}


def horizon_daily(days, j):
    """Five daily candles after return day j. Entry at next open; overnight and regular parts kept apart."""
    window = days[j + 1:j + 1 + HORIZON_DAILY]
    if len(window) < HORIZON_DAILY:
        return {"state": "MISSING"}
    entry = window[0]["o"]
    return {"state": "OK", "entry": entry, "ret": window[-1]["c"] / entry - 1,
            "regular_log": sum(math.log(x["c"] / x["o"]) for x in window),
            "overnight_log": sum(math.log(b["o"] / a["c"]) for a, b in zip(window, window[1:])),
            "gap_before_entry_log": math.log(entry / days[j]["c"]),
            "best": max(x["h"] for x in window) / entry - 1, "worst": min(x["l"] for x in window) / entry - 1}


def outcome(stock_return, market_return, atr_price, reference_close):
    """Primary measure: return minus SPY's over the same candles, in units of the stock's prior 14-day ATR."""
    return (stock_return - market_return) / (atr_price / reference_close)


# ------------------------------------------------------------------ zones (daily, completed candles only)

def _swing(days, i, side):
    """side +1: swing low (buyer); -1: swing high. Needs SWING_K completed candles on both sides."""
    if i < SWING_K or i + SWING_K >= len(days):
        return False
    window = days[i - SWING_K:i + SWING_K + 1]
    return days[i]["l"] <= min(b["l"] for b in window) if side > 0 else days[i]["h"] >= max(b["h"] for b in window)


def zones(days_before, side=1):
    """Zones fully identifiable from `days_before` (completed daily candles before the session under study).
    side +1 buyer zones, -1 seller zones. Types (teacher's ideas): prior bottom/top, broken top/bottom,
    buying/selling candle of 3%, breached selling/buying candle. Volume-candle zones are excluded on purpose.
    Each needs a 3% departure close beyond the zone (engineering) and dies on a close through its far edge."""
    n, out = len(days_before), []
    d = days_before
    beyond = (lambda close, level: close > level) if side > 0 else (lambda close, level: close < level)
    for i in range(max(1, n - ZONE_LOOKBACK), n):
        r = gap_range(d[i], d[i - 1]["c"])
        lo, hi = r["lo"], r["hi"]
        near, far = (hi, lo) if side > 0 else (lo, hi)
        change = d[i]["c"] / d[i - 1]["c"] - 1
        made = []                                   # (type, near edge, index the idea is complete)
        if _swing(d, i, side):
            made.append(("prior_low" if side > 0 else "prior_high", near, i + SWING_K))
        if side * change >= TEACHER_CANDLE:
            made.append(("buying_candle" if side > 0 else "selling_candle", d[i]["c"], i))
        through = next((j for j in range(i + 1, n) if beyond(d[j]["c"], near)), None)
        if through is not None:
            if _swing(d, i, -side):
                made.append(("broken_high" if side > 0 else "broken_low", near, max(through, i + SWING_K)))
            if -side * change >= TEACHER_CANDLE:
                made.append(("broken_selling" if side > 0 else "broken_buying", near, through))
        for kind, edge, complete in made:
            zlo, zhi = sorted((far, edge))
            broken = kind.startswith("broken")
            start = through if broken else i
            left = next((j for j in range(start, n) if beyond(d[j]["c"], edge * (1 + side * DEPARTURE))), None)
            if left is None:
                continue
            known = max(complete, left)
            if any(beyond(far, d[j]["c"]) for j in range(start + 1, n)):
                continue                            # invalidated by a completed close through the far edge
            visits, inside = 0, False
            for j in range(known + 1, n):
                now = d[j]["l"] <= zhi if side > 0 else d[j]["h"] >= zlo
                visits, inside = visits + (now and not inside), now
            out.append({"type": kind, "lo": zlo, "hi": zhi, "origin": d[i]["d"], "known_at_close_of": d[known]["d"],
                        "age": n - i, "prior_visits": visits, "invalidated": False})
    return out


def location(range_lo, range_hi, zone_list):
    """Zones overlapping the reference candle's defined range, with the share of that range inside each."""
    hits = []
    for z in zone_list:
        overlap = min(range_hi, z["hi"]) - max(range_lo, z["lo"])
        if overlap >= 0:
            width = range_hi - range_lo
            hits.append(dict(z, overlap=overlap / width if width else 1.0))
    return hits


# ------------------------------------------------------------------ H3 returns

def returns_to(days, r):
    """Departures and returns for reference candle r (index >= 1). Departure: close 3% above the upper boundary.
    Return: first later candle whose low reaches the upper boundary. A close below the lower boundary before a
    return ends the candidate. The return candle's own close is recorded, never used to accept or reject it."""
    ref = gap_range(days[r], days[r - 1]["c"])
    found, departed = [], None
    for j in range(r + 1, min(len(days), r + 1 + H3_MAX_AGE)):
        x = days[j]
        if departed is not None and x["l"] <= ref["hi"]:
            below = x["c"] < ref["lo"]
            found.append({"index": j, "age": j - r, "departure_index": departed, "rank": len(found) + 1,
                          "departure_pct": max(b["c"] for b in days[departed:j]) / ref["hi"] - 1,
                          "closed_below_on_return": below})
            departed = None
            if below:
                break
            continue
        if x["c"] < ref["lo"]:
            break
        if departed is None and x["c"] >= ref["hi"] * (1 + DEPARTURE):
            departed = j
    return found


# ------------------------------------------------------------------ matching

EXACT = {"intraday": ("symbol", "quarter", "direction", "at_zone"), "daily": ("direction",)}
# name: (kind, tolerance). ratio = within a factor; diff = absolute difference.
CALIPERS = {
    "intraday": {"slot": ("diff", 0), "range_atr": ("ratio", 1.5), "body_share": ("diff", 0.25),
                 "atr_pct": ("ratio", 1.5), "prior_move_atr": ("diff", 1.0), "market_from_open": ("diff", 0.005),
                 "liquidity": ("ratio", 3.0), "delay": ("diff", 2)},
    "daily": {"range_atr": ("ratio", 1.5), "body_share": ("diff", 0.25), "atr_pct": ("ratio", 1.5),
              "prior_move_atr": ("diff", 1.5), "market_prior_10": ("diff", 0.02), "liquidity": ("ratio", 3.0),
              "departure_pct": ("diff", 0.05), "age": ("diff", 30)},
}
# applied in order, cumulatively, only while no control is found. Candle shape, direction and zone never relax.
RELAX = {"intraday": ({}, {"liquidity": None}, {"slot": ("diff", 2)}, {"market_from_open": None}, {"atr_pct": None}),
         "daily": ({"_same": ("symbol", "quarter")}, {"_same": ("symbol", "year")}, {"_same": ("quarter",)})}
MAX_CONTROLS = 5


def _distance(e, c, calipers):
    total = 0.0
    for name, (kind, tol) in calipers.items():
        a, b = e[name], c[name]
        if kind == "ratio":
            if a <= 0 or b <= 0:
                return None
            gap, limit = abs(math.log(a / b)), math.log(tol)
        else:
            gap, limit = abs(a - b), tol
        if gap > limit + 1e-12:
            return None
        total += gap / limit if limit else 0.0
    return total


def match(events, controls, frame):
    """Up to five nearest ORDINARY controls per HIGH event, from other sessions. Uses only listed covariates."""
    index = {}
    for c in controls:
        index.setdefault(tuple(c[k] for k in EXACT[frame]), []).append(c)
    results = []
    for e in events:
        pool = index.get(tuple(e[k] for k in EXACT[frame]), [])
        calipers, chosen, step = dict(CALIPERS[frame]), [], 0
        for step, change in enumerate(RELAX[frame]):
            same = change.get("_same", ())
            for name, rule in change.items():
                if name != "_same":
                    if rule is None:
                        calipers.pop(name, None)
                    else:
                        calipers[name] = rule
            scored = []
            for c in pool:
                if c["session"] == e["session"] or any(c[k] != e[k] for k in same):
                    continue
                if (frame == "daily" and c["symbol"] == e["symbol"]
                        and abs(c["session_index"] - e["session_index"]) <= HORIZON_DAILY):
                    continue                        # the two outcome windows would overlap
                dist = _distance(e, c, calipers)
                if dist is not None:
                    scored.append((dist, c["session"], c["symbol"], c.get("slot", 0), c))
            if scored:
                chosen = [s[-1] for s in sorted(scored, key=lambda s: s[:4])[:MAX_CONTROLS]]
                break
        results.append({"event": e, "controls": chosen, "relaxation_step": step if chosen else None})
    return results


def standardised_difference(a, b):
    if len(a) < 2 or len(b) < 2:
        return None
    pooled = math.sqrt((statistics.variance(a) + statistics.variance(b)) / 2)
    return (statistics.fmean(a) - statistics.fmean(b)) / pooled if pooled else 0.0


# ------------------------------------------------------------------ statistics

def clip(x):
    return max(-WINSOR, min(WINSOR, x))


def paired_differences(matched):
    """(difference, cluster key fields) for every matched event; unmatched events are counted by the caller."""
    return [{"diff": clip(m["event"]["outcome"]) - statistics.fmean(clip(c["outcome"]) for c in m["controls"]),
             "session": m["event"]["session"], "symbol": m["event"]["symbol"], "at_zone": m["event"].get("at_zone"),
             "block": m["event"].get("session_index", 0) // H3_BLOCK}
            for m in matched if m["controls"]]


def effect(rows, interaction=False):
    """H1/H3: mean matched difference. H2: that mean at buyer zones minus the mean outside them."""
    if not interaction:
        return statistics.fmean(r["diff"] for r in rows) if rows else None
    inside = [r["diff"] for r in rows if r["at_zone"]]
    outside = [r["diff"] for r in rows if not r["at_zone"]]
    return statistics.fmean(inside) - statistics.fmean(outside) if inside and outside else None


def cluster_bootstrap(rows, cluster, interaction=False, n=BOOTSTRAP_N, seed=SEED):
    """Resample whole clusters (sessions; 10-session blocks for H3; symbols as a check)."""
    groups = {}
    for r in rows:
        groups.setdefault(r[cluster], []).append(r)
    cells = []                                       # per cluster: sum and count, inside and outside
    for key in sorted(groups):
        cell = [0.0, 0, 0.0, 0]
        for r in groups[key]:
            at = 0 if (r["at_zone"] or not interaction) else 2
            cell[at] += r["diff"]
            cell[at + 1] += 1
        cells.append(cell)
    rng, draws = random.Random(seed), []
    for _ in range(n):
        s = [0.0, 0, 0.0, 0]
        for cell in rng.choices(cells, k=len(cells)):
            for j in range(4):
                s[j] += cell[j]
        if s[1] and (s[3] or not interaction):
            draws.append(s[0] / s[1] - (s[2] / s[3] if interaction else 0.0))
    draws.sort()
    below, above = sum(x <= 0 for x in draws), sum(x >= 0 for x in draws)
    return {"low": draws[int(0.025 * (len(draws) - 1))], "high": draws[int(math.ceil(0.975 * (len(draws) - 1)))],
            "p": min(1.0, max(2 * min(below, above) / len(draws), 1 / len(draws)))}


def holm(p_values):
    """{name: p} -> {name: adjusted p}, step-down over all hypotheses."""
    running, out = 0.0, {}
    for i, (name, p) in enumerate(sorted(p_values.items(), key=lambda kv: kv[1])):
        running = max(running, min(1.0, (len(p_values) - i) * p))
        out[name] = running
    return out


def adequate(name, matched_events, events, distinct_sessions, distinct_symbols, smallest_cell):
    rate_ok = events and matched_events / events >= 0.70
    if name == "H3":
        return bool(rate_ok and matched_events >= 300 and distinct_symbols >= 60)
    return bool(rate_ok and smallest_cell >= 1000 and distinct_sessions >= 100)


def verdict(name, estimate, low, high, adjusted_p, sized, robust):
    m = MIN_EFFECT[name]
    if not sized:
        return "INCONCLUSIVE (sample or matching inadequate)"
    if adjusted_p < 0.05 and abs(estimate) >= m:
        return "SUPPORTED IN THIS SAMPLE" if robust else "NOT ROBUST"
    if adjusted_p < 0.05:
        return "DIFFERENCE BELOW MEANINGFUL SIZE"
    if -m < low and high < m:
        return "NO MEANINGFUL DIFFERENCE DETECTED"
    return "INCONCLUSIVE"

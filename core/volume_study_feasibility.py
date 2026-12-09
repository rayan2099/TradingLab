"""Outcome-blind feasibility measures for the volume study (D-134): attribution tables and matching diagnostics.
Reads no outcome. Pure functions on observations and match results."""
from __future__ import annotations

import math
import statistics
from collections import Counter

from core import volume_study as S

COVARIATES = {
    "intraday": [("log range / ATR", lambda o: math.log(o["range_atr"])), ("body share", lambda o: o["body_share"]),
                 ("log ATR %", lambda o: math.log(o["atr_pct"])), ("prior move / ATR", lambda o: o["prior_move_atr"]),
                 ("SPY open to confirmation", lambda o: o["market_from_open"]),
                 ("log liquidity", lambda o: math.log(o["liquidity"])), ("confirmation delay", lambda o: o["delay"]),
                 ("time slot", lambda o: o["slot"]), ("direction", lambda o: o["direction"])],
    "daily": [("log range / ATR", lambda o: math.log(o["range_atr"])), ("body share", lambda o: o["body_share"]),
              ("log ATR %", lambda o: math.log(o["atr_pct"])), ("prior move / ATR", lambda o: o["prior_move_atr"]),
              ("SPY prior 10 days", lambda o: o["market_prior_10"]), ("log liquidity", lambda o: math.log(o["liquidity"])),
              ("departure size", lambda o: o["departure_pct"]), ("age", lambda o: o["age"]),
              ("direction", lambda o: o["direction"])]}
STEP_NAMES = {"intraday": ["strict", "drop liquidity", "slot +-2", "drop market", "drop volatility"],
              "daily": ["same stock and quarter", "same stock and year", "same quarter, any stock"]}


def _weighted(values, weights):
    total = sum(weights)
    mean = sum(v * w for v, w in zip(values, weights)) / total
    return mean, sum(w * (v - mean) ** 2 for v, w in zip(values, weights)) / total


def smd(event_values, control_values, control_weights):
    """Standardised difference of means; controls weighted by how often matching used them."""
    if len(event_values) < 2 or not control_values:
        return None
    me, ve = statistics.fmean(event_values), statistics.pvariance(event_values)
    mc, vc = _weighted(control_values, control_weights)
    pooled = math.sqrt((ve + vc) / 2)
    return (me - mc) / pooled if pooled else 0.0


def diagnostics(matched, pool, frame):
    """matched: output of `match` (any subset of strata). pool: every ORDINARY observation of those strata."""
    events = [m["event"] for m in matched]
    got = [m for m in matched if m["controls"]]
    weights, uses, objects = Counter(), Counter(), {}
    for m in got:
        for c in m["controls"]:
            weights[c["id"]] += 1 / len(m["controls"])
            uses[c["id"]] += 1
            objects[c["id"]] = c
    steps = Counter(m["relaxation_step"] for m in got)
    w = list(weights.values())
    reuse = Counter("1" if u == 1 else "2" if u == 2 else "3-5" if u <= 5 else "6-10" if u <= 10 else ">10"
                    for u in uses.values())
    ids = list(objects)
    table = []
    for name, f in COVARIATES[frame]:
        ev = [f(m["event"]) for m in got]
        after = smd(ev, [f(objects[i]) for i in ids], [weights[i] for i in ids]) if got else None
        before = smd([f(e) for e in events], [f(c) for c in pool], [1.0] * len(pool)) if pool else None
        table.append({"covariate": name, "before": before, "after": after})
    worst = max((abs(t["after"]) for t in table if t["after"] is not None), default=None)
    return {"events": len(events), "matched": len(got), "unmatched": len(events) - len(got),
            "strict": steps.get(0, 0),
            "strict_with_5_controls": sum(1 for m in got if m["relaxation_step"] == 0 and len(m["controls"]) == S.MAX_CONTROLS),
            "by_step": {STEP_NAMES[frame][k]: v for k, v in sorted(steps.items())},
            "controls_per_event": statistics.fmean(len(m["controls"]) for m in got) if got else None,
            "unique_controls": len(uses), "pool_size": len(pool), "reuse": dict(reuse), "max_reuse": max(uses.values(), default=0),
            "effective_control_size": (sum(w) ** 2 / sum(x * x for x in w)) if w else 0.0,
            "smd": table, "worst_smd_after": worst,
            "smd_above_0.1": sum(1 for t in table if t["after"] is not None and abs(t["after"]) > 0.1),
            "smd_above_0.25": sum(1 for t in table if t["after"] is not None and abs(t["after"]) > 0.25)}


def attribution_counts(rows, zones=True):
    """Events by attribution class, volume group, zone status; plus per-reference zone mixes for H2."""
    out = Counter()
    for o in rows:
        a = o["attribution"]
        out[(a["class"], o["status"], o.get("at_zone") if zones else None)] += 1
    return out


def reference_mix(rows):
    """Every reference of each event, split by volume and zone status (H2: keep each reference's relationship)."""
    mix = Counter()
    for o in rows:
        a = o["attribution"]
        mix[(a["class"], f"high at zone {a['high_at_zone']}/{a['high']}", f"ordinary at zone {a['ordinary_at_zone']}/{a['ordinary']}")] += 1
    simple = Counter()
    for o in rows:
        a = o["attribution"]
        simple[(a["class"], a["high_at_zone"] > 0, a["high"] - a["high_at_zone"] > 0,
                a["ordinary_at_zone"] > 0, a["ordinary"] - a["ordinary_at_zone"] > 0)] += 1
    return simple

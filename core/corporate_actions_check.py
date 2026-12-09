"""Does the price series actually show each recorded corporate action? (D-134; outcome-blind data integrity.)

A split is applied only when the unadjusted prices show it on the recorded day (or within five sessions of it).
Everything else that could corrupt a window becomes a reset: observations spanning one are excluded and counted.
Ratios too small to tell from an ordinary overnight move cannot be verified, and are treated as unresolved.
"""
from __future__ import annotations

import math
import statistics
from collections import Counter

SHIFT_SESSIONS = 5
STANDARD = (2, 2.5, 3, 4, 5, 6, 8, 10, 15, 20, 25, 30, 50, 100)   # unrecorded splits are looked for at these ratios
RATIO_TOLERANCE = 0.04


def overnight_sigma(days, i, n=60):
    """Robust spread of ordinary overnight log moves (open against previous close) before index i."""
    moves = [abs(math.log(days[j]["o"] / days[j - 1]["c"])) for j in range(max(1, i - n), i)]
    return max(0.02, 1.4826 * statistics.median(moves)) if moves else 0.05


def _gap(days, j):
    return math.log(days[j - 1]["c"] / days[j]["o"])        # positive when price fell overnight


def classify_split(days, index, rate):
    """rate = new shares per old share (2.0 forward 2:1, 0.2 reverse 1:5). Returns (status, session index of the jump)."""
    if index < 2 or index >= len(days):
        return "NO_DATA", None
    sigma, target = overnight_sigma(days, index), math.log(rate)
    tolerance = max(3 * sigma, 0.10 * abs(target))
    if abs(target) <= 3 * sigma:
        return "AMBIGUOUS_SMALL", None                       # indistinguishable from an ordinary overnight move
    if abs(_gap(days, index) - target) <= tolerance:
        return "CONFIRMED", index
    for shift in range(1, SHIFT_SESSIONS + 1):
        for j in (index - shift, index + shift):
            if 2 <= j < len(days) and abs(_gap(days, j) - target) <= tolerance:
                return "MISDATED", j
    return ("NO_PRICE_CHANGE" if abs(_gap(days, index)) <= 3 * sigma else "MISMATCH"), None


def unrecorded_jumps(days, recorded):
    """Overnight jumps that look like a split at a standard ratio, with matching volume, and no record nearby.
    Ratios below 2 cannot be told from genuine moves and are not searched."""
    found = []
    for i in range(11, len(days)):
        if any(abs(i - r) <= SHIFT_SESSIONS for r in recorded):
            continue
        gap, sigma = _gap(days, i), overnight_sigma(days, i)
        if abs(gap) <= 3 * sigma:
            continue
        volume = days[i]["v"] / max(1.0, statistics.median(d["v"] for d in days[i - 10:i]))
        for k in STANDARD:
            if abs(gap - math.log(k)) <= RATIO_TOLERANCE and volume >= 0.5 * k:        # forward: price down, volume up
                found.append(i)
                break
            if abs(gap + math.log(k)) <= RATIO_TOLERANCE and volume <= 2.0 / k:       # reverse: price up, volume down
                found.append(i)
                break
    return found


def review(days, records, junctions=()):
    """days: one company's daily bars in order. records: (kind, ex_date, rate); kind 'split' or 'reset'.
    Returns {"splits": [(date, rate)], "resets": [dates], "counts": Counter}."""
    index = {d["d"]: i for i, d in enumerate(days)}
    splits, resets, counts, recorded = [], [], Counter(), []
    for kind, day, rate in sorted(records, key=lambda r: r[1]):
        i = index.get(day)
        if kind == "reset":
            resets.append(day)
            counts["reset_spin_off_or_unit_split"] += 1
            continue
        if i is None:
            later = next((j for j, d in enumerate(days) if d["d"] > day), None)
            i = later
        size = "small" if abs(math.log(rate)) < math.log(1.5) else "medium" if abs(math.log(rate)) < math.log(3) else "large"
        status, jump = classify_split(days, i, rate) if i is not None else ("NO_DATA", None)
        counts[f"{status}_{'forward' if rate > 1 else 'reverse'}_{size}"] += 1
        recorded.append(i if i is not None else -99)
        if status in ("CONFIRMED", "MISDATED"):
            splits.append((days[jump]["d"], rate))
        elif status != "NO_DATA":
            resets.append(day)
    for i in unrecorded_jumps(days, recorded):
        resets.append(days[i]["d"])
        counts["UNRECORDED_split_like_jump"] += 1
    for day in junctions:
        i = index.get(day)
        if i and i >= 1 and abs(math.log(days[i]["o"] / days[i - 1]["c"])) > 0.25:
            resets.append(day)
            counts["ticker_change_junction_discontinuity"] += 1
    return {"splits": splits, "resets": sorted(set(resets)), "counts": counts}

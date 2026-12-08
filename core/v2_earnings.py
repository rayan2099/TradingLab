"""D-128: "no stock that has not announced stays in the portfolio overnight" as an exit rule on research trades.

Standard library only; creates no position or order. Source: the teacher's statement g#7445 (his own practice).
"Announcement season" is not defined by the source. The engineering definition used here: a stock is PENDING at the
close of a session when a fiscal quarter has ended and that quarter's results are not yet public at 16:00 ET.
"""
from __future__ import annotations

import calendar
from datetime import date
from typing import Any, Dict, Iterable, Optional, Sequence, Tuple

from core import v2_audit as va

SESSION_CLOSE_UNKNOWN = ("before_open", "after_close")   # the two bounds when the hour is not known


def month_end(label: str) -> str:
    """'Jun/2026' -> '2026-06-30'."""
    month, year = label.split("/")
    m = list(calendar.month_abbr).index(month)
    return date(int(year), m, calendar.monthrange(int(year), m)[1]).isoformat()


def pending(day: str, releases: Iterable[Tuple[str, str, Optional[str]]], unknown_time: str) -> bool:
    """releases: (period_end, release_date, timing) with timing "before_open", "after_close" or None.
    Only releases already public at the 16:00 close of `day` count, so no later information is used."""
    for period_end, released, timing in releases:
        if day < period_end:
            continue
        timing = timing or unknown_time
        public = released < day or (released == day and timing == "before_open")
        if not public:
            return True
    return False


def restrict(path: Sequence[Dict[str, Any]], stop: float, anchor_slip: float) -> Dict[str, Any]:
    """path candles carry "pending" for their session. Same walk as the original; on the first pending session
    reached, a position still open is sold at the open of that session's last 5m candle."""
    flat_day = next((b["et_date"] for b in path if b["pending"]), None)
    hold = va.walk(path, stop, anchor_slip)
    if flat_day is None or hold["status"] == "skipped_fill_risk" or not path:
        return {**hold, "restricted": False}
    today = [b for b in path if b["et_date"] == flat_day]
    last = today[-1]
    if hold["status"] == "complete" and hold["exit_end"] <= last["t"]:
        return {**hold, "restricted": False}
    if not last.get("closes_session", False):
        return {**hold, "restricted": False}          # the data ends inside the session: leave as it was
    if last is path[0]:
        return {"status": "skipped_no_time", "restricted": True}
    held = [b for b in path if b["t"] <= last["t"]]
    entry = path[0]["o"]
    fill = entry * (1 + anchor_slip)
    risk = fill - stop
    price = last["o"]
    target = fill + va.TARGET_R * risk
    changed = not (hold["status"] == "complete" and hold["exit_end"] == last["end"] and hold["exit"] == price)
    reason = "gap_stop" if price <= stop else "gap_target" if price >= target else "session_exit"
    return {"status": "complete", "reason": reason, "ambiguous_bar": False, "entry": entry, "fill": fill,
            "risk": risk, "target": target, "stop": stop, "exit": price, "exit_end": last["end"],
            "entry_date": path[0]["et_date"], "exit_date": flat_day,
            "exit_kind": va.exit_kind(held, last, price, stop, target, reason),
            **va.segments(held, entry, price, last), "restricted": changed}

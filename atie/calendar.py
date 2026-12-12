"""NYSE regular-session calendar for the ATIE data layer (explicit table, fail closed outside its coverage).

Why it exists: ATIE-001 treated 09:30-16:00 ET as the regular session on every weekday, so on the 2026-11-27 early close (13:00) the
post-close prints from 13:00 onward were shown as regular-session bars (see docs/atie/ATIE_001_ERRATUM_EARLY_CLOSE.md).
Source: the NYSE holiday and early-close schedule for 2025 and 2026 (Thanksgiving, day after Thanksgiving 13:00, Christmas Eve 13:00,
Good Friday etc.). It is an explicit table, not inferred from volume. Years outside the table raise: extend it from the published schedule first.
The table is cross-checked against the vendor files by the tests (no bar of a holiday exists; early-close days end extended hours at 16:45 ET)."""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional, Tuple
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
OPEN_MIN, FULL_CLOSE_MIN, EARLY_CLOSE_MIN = 570, 960, 780

HOLIDAYS = {
    2025: ["2025-01-01", "2025-01-09", "2025-01-20", "2025-02-17", "2025-04-18", "2025-05-26", "2025-06-19", "2025-07-04", "2025-09-01", "2025-11-27", "2025-12-25"],
    2026: ["2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25", "2026-06-19", "2026-07-03", "2026-09-07", "2026-11-26", "2026-12-25"],
}
EARLY_CLOSES = {
    2025: ["2025-07-03", "2025-11-28", "2025-12-24"],
    2026: ["2026-11-27", "2026-12-24"],
}


def session_minutes(d: str) -> Optional[Tuple[int, int]]:
    """(open, close) in minutes after midnight ET, or None when the exchange is closed (weekend or holiday). Raises for years outside the table."""
    dt = date.fromisoformat(d)
    if dt.year not in HOLIDAYS:
        raise ValueError(f"exchange calendar has no table for {dt.year}; extend atie/calendar.py from the published schedule")
    if dt.weekday() >= 5 or d in HOLIDAYS[dt.year]:
        return None
    return (OPEN_MIN, EARLY_CLOSE_MIN if d in EARLY_CLOSES[dt.year] else FULL_CLOSE_MIN)


def is_early_close(d: str) -> bool:
    s = session_minutes(d)
    return bool(s and s[1] == EARLY_CLOSE_MIN)


def expected_bars(d: str, frame_min: int = 15) -> int:
    s = session_minutes(d)
    return 0 if s is None else (s[1] - s[0]) // frame_min


def in_session(t_ms: int, end_ms: int) -> bool:
    """True when the bar [t, end] lies wholly inside the regular session of its ET date. Pre-market, post-close and holiday prints are False."""
    a, b = datetime.fromtimestamp(t_ms / 1000.0, ET), datetime.fromtimestamp(end_ms / 1000.0, ET)
    if a.date() != b.date():
        return False
    s = session_minutes(a.date().isoformat())
    if s is None:
        return False
    return s[0] <= a.hour * 60 + a.minute and b.hour * 60 + b.minute <= s[1]


def session_close_ms(d: str) -> int:
    s = session_minutes(d)
    if s is None:
        raise ValueError(f"{d} is not a trading day")
    y, m, dd = map(int, d.split("-"))
    return int(datetime(y, m, dd, s[1] // 60, s[1] % 60, tzinfo=ET).timestamp() * 1000)

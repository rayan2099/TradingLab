"""Synthetic market and library for offline readiness checks. Plumbing only: these numbers say nothing about any strategy."""
from __future__ import annotations

import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")


def _iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sessions(start="2026-03-02", days=40):
    d = datetime.fromisoformat(start).date()
    out = []
    while len(out) < days:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def make_symbol(root: Path, symbol: str, seed: int, days=40, drift=0.0, vol=0.002, gap_day=None, gap_pct=0.0, base=100.0):
    rng = random.Random(seed)
    price, bars15, daily = base, [], []
    for di, day in enumerate(sessions(days=days)):
        o_day = price * (1 + (gap_pct if gap_day == di else 0.0))
        price = o_day
        hi, lo, vsum, first_o = -1e9, 1e9, 0.0, None
        t = datetime(day.year, day.month, day.day, 9, 30, tzinfo=ET)
        for k in range(26):
            o = price
            c = max(1.0, o * (1 + drift + rng.gauss(0, vol)))
            h, l = max(o, c) * (1 + abs(rng.gauss(0, vol / 3))), min(o, c) * (1 - abs(rng.gauss(0, vol / 3)))
            v = 10000 + rng.randrange(5000)
            bars15.append({"t": _iso(t), "o": round(o, 4), "h": round(h, 4), "l": round(l, 4), "c": round(c, 4), "v": v})
            first_o = o if first_o is None else first_o
            hi, lo, vsum, price = max(hi, h), min(lo, l), vsum + v, c
            t += timedelta(minutes=15)
        daily.append({"t": _iso(datetime(day.year, day.month, day.day, 9, 30, tzinfo=ET)), "o": round(first_o, 4), "h": round(hi, 4), "l": round(lo, 4), "c": round(price, 4), "v": vsum})
    d = root / symbol
    d.mkdir(parents=True, exist_ok=True)
    (d / "15m.json").write_text(json.dumps({"bars": bars15}))
    (d / "daily.json").write_text(json.dumps({"bars": daily}))
    return bars15


class FakeLibrary:
    def __init__(self):
        self.units = {"cvr:L1": {"id": "cvr:L1", "authority": "AA_DERIVED", "kind": "rule", "source": "cvr", "heading": "h", "text": "A buyer zone is where price rose away from a base."},
                      "cvr:L2": {"id": "cvr:L2", "authority": "AA_DERIVED", "kind": "rule", "source": "cvr", "heading": "h2", "text": "Do not enter against a broken zone."}}

    expansions = {}

    def search(self, query, k=5, authorities=None, concept_ids=()):
        return [(u, 1.0) for u in list(self.units)[:k] if authorities is None or self.units[u]["authority"] in authorities]

    def fetch(self, uid, before=0, after=0):
        return [self.units[uid]]

    def provenance(self, uid):
        return [self.units[uid]], []

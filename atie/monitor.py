"""ATIE-002 event-driven observation layer (offline, default OFF, never wired into the live loop).

At each completed 15m bar it reads existing MarketView ops for every symbol and emits NEUTRAL, FACTUAL events. An event says what was measured, with the
op, parameters and cutoff that produced it. It never carries an entry, stop, target, side, score or validity statement, and never says a trade is valid.
The agent decides what to investigate; the ledger records discovery, delivery, investigation, qualification and execution separately, so event-assisted
discovery is never counted as unaided model discovery."""
from __future__ import annotations

import collections
import hashlib
import json
from typing import Any, Dict, List, Optional

from core.market_tools import MarketView

FORBIDDEN_KEYS = {"entry", "stop", "target", "side", "action", "signal", "score", "valid", "buy", "sell", "qty", "recommendation"}
LABEL = "neutral measurement; not a trade signal; says nothing about whether any trade is valid"
VOLUME_LOOKBACK = 20          # the op's own parameter (op default is teacher-view lookback); rank 1 is the op's definition, no multiplier is applied
STRUCTURE_FRAME = 60          # D-116 is approved for 60m and daily only


class Monitor:
    def __init__(self, data, queue_max: int = 40, freshness_ms: int = 4 * 3600_000):
        self.data, self.queue_max, self.fresh = data, queue_max, freshness_ms
        self.queue: "collections.OrderedDict[str, Dict[str, Any]]" = collections.OrderedDict()
        self.ledger: Dict[str, Dict[str, Any]] = {}
        self.last_state: Dict[str, str] = {}
        self.seen = set()
        self.stats = collections.Counter()

    # ---- observation ----
    def _event(self, sym: str, kind: str, candle: str, t: int, facts: Dict[str, Any], op: Dict[str, Any]) -> Dict[str, Any]:
        eid = hashlib.sha1(f"{sym}|{kind}|{candle}".encode()).hexdigest()[:12]
        return {"event_id": eid, "symbol": sym, "kind": kind, "candle": candle, "observed_at_ms": t, "facts": facts,
                "provenance": {"op": op, "cutoff_ms": t}, "label": LABEL}

    def observe(self, t: int) -> List[Dict[str, Any]]:
        """Called once per completed 15m bar time t (the cutoff). Reads only data closed at or before t."""
        new = []
        for sym, bar in self.data.bars_ending_at(t):
            v = MarketView(self.data.frames_at(sym, t), sym, t)
            try:
                vol = v.execute([{"op": "volume", "frame": 15, "lookback": VOLUME_LOOKBACK, "n": 1}])[0]["results"][0]
                rows = (vol.get("candles") or {}).get("rows") or []
                if rows and rows[-1][2] == 1:
                    c = rows[-1]
                    new.append(self._event(sym, "volume_rank_1", c[0], t, {"v": c[1], "rank": c[2], "of": c[3], "lookback": VOLUME_LOOKBACK},
                                           {"tool": "market", "op": "volume", "frame": 15, "lookback": VOLUME_LOOKBACK}))
            except Exception as e:                              # a failed read is counted, never turned into an event
                self.stats["read_errors"] += 1
            try:
                st = v.execute([{"op": "structure", "frame": STRUCTURE_FRAME}])[0]["results"][0]
                state = (st.get("result") or {}).get("state")
                if state is not None:
                    prev = self.last_state.get(sym)
                    self.last_state[sym] = state
                    if prev is not None and prev != state:
                        new.append(self._event(sym, "d116_state_change", f"60m@{t}", t, {"from": prev, "to": state, "frame": STRUCTURE_FRAME,
                                               "definition": "D-116 operational definition, approved for 60m and daily"},
                                               {"tool": "market", "op": "structure", "frame": STRUCTURE_FRAME}))
            except Exception:
                self.stats["read_errors"] += 1
        for e in new:
            self._enqueue(e, t)
        self.expire(t)
        return new

    # ---- queue and ledger ----
    def _enqueue(self, e: Dict[str, Any], t: int) -> None:
        self.stats["events_observed"] += 1
        if e["event_id"] in self.seen:
            self.stats["duplicates_dropped"] += 1
            return
        self.seen.add(e["event_id"])
        self.ledger[e["event_id"]] = {"discovered_ms": t, "delivered_ms": None, "first_investigated_ms": None, "qualified": None, "executed": None, "disposition": "queued"}
        self.queue[e["event_id"]] = e
        while len(self.queue) > self.queue_max:
            old, _ = self.queue.popitem(last=False)
            self.ledger[old]["disposition"] = "evicted_unseen" if self.ledger[old]["delivered_ms"] is None else "evicted_after_delivery"
            self.stats["missed_evicted"] += 1 if self.ledger[old]["delivered_ms"] is None else 0

    def expire(self, t: int) -> None:
        for eid in [k for k, e in self.queue.items() if t - e["observed_at_ms"] > self.fresh]:
            self.queue.pop(eid)
            led = self.ledger[eid]
            if led["delivered_ms"] is None:
                led["disposition"] = "expired_unseen"
                self.stats["missed_expired"] += 1
            else:
                led["disposition"] = "expired_after_delivery"

    def deliver(self, t: int, limit: int = 10) -> List[Dict[str, Any]]:
        """What the agent is shown at a tick: fresh events, newest first, with age. Delivery is recorded; nothing here ranks or recommends."""
        out = []
        for eid, e in reversed(list(self.queue.items())):
            if len(out) >= limit:
                break
            led = self.ledger[eid]
            if led["delivered_ms"] is None:
                led["delivered_ms"] = t
            out.append({**e, "age_min": (t - e["observed_at_ms"]) // 60000})
        self.stats["events_delivered"] += len(out)
        return out

    def mark_investigated(self, eid: str, t: int, discovery: str) -> None:
        """discovery: 'event_assisted' (agent looked because of the event) or 'agent_initiated' (it had already looked at that symbol itself)."""
        led = self.ledger.get(eid)
        if led and led["first_investigated_ms"] is None:
            led["first_investigated_ms"] = t
            led["discovery"] = discovery
            led["latency_min"] = (t - led["discovered_ms"]) // 60000

    def mark_outcome(self, eid: str, qualified: Optional[bool] = None, executed: Optional[bool] = None) -> None:
        led = self.ledger.get(eid)
        if led:
            if qualified is not None:
                led["qualified"] = qualified
            if executed is not None:
                led["executed"] = executed

    def report(self) -> Dict[str, Any]:
        L = list(self.ledger.values())
        inv = [x for x in L if x["first_investigated_ms"] is not None]
        lat = sorted(x["latency_min"] for x in inv)
        return {"events_observed": self.stats["events_observed"], "unique_events": len(L), "duplicates_dropped": self.stats["duplicates_dropped"],
                "delivered": sum(1 for x in L if x["delivered_ms"] is not None), "investigated": len(inv),
                "missed_expired_unseen": self.stats["missed_expired"], "missed_evicted_unseen": self.stats["missed_evicted"],
                "read_errors": self.stats["read_errors"],
                "investigation_latency_min_median": lat[len(lat) // 2] if lat else None,
                "stages_kept_separate": ["discovered", "delivered", "first_investigated", "qualified", "executed"],
                "discovery_split": dict(collections.Counter(x.get("discovery") for x in inv)),
                "note": "event_assisted discovery is a system-assisted measurement, not unaided model discovery"}


def assert_neutral(event: Dict[str, Any]) -> None:
    """Raises if an event carries any trade-shaped key anywhere, or wording that states validity."""
    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if str(k).lower() in FORBIDDEN_KEYS:
                    raise ValueError(f"forbidden key {k!r} in event")
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(event)

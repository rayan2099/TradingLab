"""ATIE-002 event-driven observation layer. Default OFF (config.monitor.enabled).

At every completed 15m bar it reads existing MarketView ops and core.perception for EVERY authorized symbol and emits NEUTRAL, FACTUAL events. An event says what
was measured, with the op, parameters and cutoff that produced it. It never carries an entry, stop, target, side-to-trade, score or validity statement, and never
says a trade is valid. No numeric threshold is introduced here: every number is an op parameter or an op's own definition. The agent decides what to investigate;
the ledger keeps discovery, delivery, investigation, qualification and execution separate, so event-assisted discovery is never counted as unaided model discovery."""
from __future__ import annotations

import bisect
import collections
import hashlib
from typing import Any, Dict, List, Optional

from core import perception as PERC
from core.market_tools import MarketView
from core.perception import rows_of

FORBIDDEN_KEYS = {"entry", "stop", "target", "side", "action", "signal", "score", "valid", "buy", "sell", "qty", "recommendation"}
NOTE = "neutral measurements, not trade signals; they say nothing about whether any trade is valid. Investigate, interpret and decide yourself."
VOLUME_LOOKBACK = 20          # the op's own parameter; rank 1 is the op's definition, no multiplier is applied
STRUCTURE_FRAMES = (60, 1440)  # D-116 is approved for 60m and daily only
AREA_FRAMES = (1440, 60)       # higher frames the course uses for zones; origin candles come from core.perception.candidate_areas (no new definition)
# What may wake the agent between scheduled ticks is an inference-economy setting, not a methodological ranking; every kind is still queued and delivered at the next tick.
DEFAULT_WAKE_KINDS = ("mother_sequence_completed_swept_low", "closed_below_area_low_after_close_above", "d116_state_change", "held_close_below_stated_reference")
# Area crossings and range touches fire at almost every bar (measured: they exhausted the daily wake cap on every full day); they are delivered in scheduled batches and by the `events` pull.


def _side(c: float, lo: float, hi: float) -> str:
    return "above" if c > hi else "below" if c < lo else "inside"


class Monitor:
    def __init__(self, data, queue_max: int = 40, freshness_ms: int = 4 * 3600_000, wake_kinds=DEFAULT_WAKE_KINDS, log_only_kinds=()):
        self.data, self.queue_max, self.fresh, self.wake_kinds = data, queue_max, freshness_ms, set(wake_kinds)
        self.log_only = set(log_only_kinds)
        self._et = sorted(getattr(data, "event_times", []))           # in-session bar ends: freshness is counted along this clock, so overnight and weekends do not age an event
        self.fresh_min = freshness_ms // 60_000
        self.queue: "collections.OrderedDict[str, Dict[str, Any]]" = collections.OrderedDict()
        self.ledger: Dict[str, Dict[str, Any]] = {}
        self.last_state: Dict[str, str] = {}
        self.area_state: Dict[Any, str] = {}
        self.touch_open: Dict[Any, bool] = {}
        self.seen = set()
        self.stats = collections.Counter()
        self.coverage = collections.Counter()           # symbol-bars observed vs expected

    # ---- event construction ----
    def _event(self, sym: str, kind: str, candle: str, t: int, facts: Dict[str, Any], op: Dict[str, Any]) -> Dict[str, Any]:
        eid = hashlib.sha1(f"{sym}|{kind}|{candle}|{facts.get('frame', '')}|{facts.get('reference_name', '')}".encode()).hexdigest()[:12]
        return {"event_id": eid, "symbol": sym, "kind": kind, "candle": candle, "observed_at_ms": t, "facts": facts, "provenance": {"op": op, "cutoff_ms": t}}

    # ---- observation ----
    def observe(self, t: int, watch: Optional[Dict[str, Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
        """Called once per completed 15m bar time t (the cutoff). Reads only data closed at or before t. `watch`: symbol -> references the AGENT itself stated for a
        held or pending hypothesis (zone_lo, pattern_low, level): the monitor only reports closes relative to those numbers."""
        new: List[Dict[str, Any]] = []
        due = self.data.bars_ending_at(t)
        self.coverage["symbol_bars_expected"] += len(self.data.symbols) if due else 0
        for sym, bar in due:
            self.coverage["symbol_bars_observed"] += 1
            try:
                frames = self.data.frames_at(sym, t)
                v = MarketView(frames, sym, t)
            except Exception:
                self.stats["read_errors"] += 1
                continue
            for fn in (self._volume, self._structure, self._mother, self._areas, self._watch):
                try:
                    new += fn(sym, bar, frames, v, t, watch or {})
                except Exception:                                   # a failed read is counted, never turned into an event
                    self.stats["read_errors"] += 1
        for e in new:
            self._enqueue(e, t)
        self.expire(t)
        return new

    def _cid(self, b: Dict[str, Any], frame: int) -> str:
        return PERC.candle_id(b, frame)

    def _volume(self, sym, bar, frames, v, t, watch):
        out = []
        for f in (15, 60):
            bars = frames.get(f) or []
            if not bars or bars[-1]["end"] != t:
                continue
            vol = v.execute([{"op": "volume", "frame": f, "lookback": VOLUME_LOOKBACK, "n": 1}])[0]["results"][0]
            rows = (vol.get("candles") or {}).get("rows") or []
            if rows and rows[-1][2] == 1:
                c = rows[-1]
                out.append(self._event(sym, "volume_rank_1", c[0], t, {"frame": f, "v": c[1], "rank": c[2], "of": c[3], "lookback": VOLUME_LOOKBACK},
                                       {"tool": "market", "op": "volume", "frame": f, "lookback": VOLUME_LOOKBACK}))
        return out

    def _structure(self, sym, bar, frames, v, t, watch):
        out = []
        for f in STRUCTURE_FRAMES:
            bars = frames.get(f) or []
            if not bars or bars[-1]["end"] > t:
                continue
            st = v.execute([{"op": "structure", "frame": f}])[0]["results"][0]
            state = (st.get("result") or {}).get("state")
            if state is None:
                continue
            key = f"{sym}|{f}"
            prev, self.last_state[key] = self.last_state.get(key), state
            if prev is not None and prev != state:
                out.append(self._event(sym, "d116_state_change", f"{f}m@{t}" if f != 1440 else f"1d@{t}", t,
                                       {"from": prev, "to": state, "frame": f, "definition": "D-116 owner-approved operational definition (60m and daily); not teacher-certified"},
                                       {"tool": "market", "op": "structure", "frame": f}))
        return out

    def _mother(self, sym, bar, frames, v, t, watch):
        out = []
        for f in (15, 60):
            bars = frames.get(f) or []
            if len(bars) < 3 or bars[-1]["end"] != t:
                continue
            last_id = self._cid(bars[-1], f)
            for r in rows_of(PERC.mother_sequences(bars, f)["sequences"]):
                if r.get("state") == "complete" and r.get("confirm_candle") == last_id:
                    kind = "mother_sequence_completed_swept_low" if r["shape"] == "swept_low" else "mother_sequence_completed_low_not_broken"
                    out.append(self._event(sym, kind, last_id, t, {"frame": f, "mother": r["mother"], "mother_high": r["mother_high"], "mother_low": r["mother_low"],
                                                                    "immediate_inside": r["immediate_inside"], "first_sweep": r["first_sweep"], "lowest_low": r["lowest_low"],
                                                                    "confirm_close": r["confirm_close"], "close_above_mother_high_by": r["close_above_mother_high_by"],
                                                                    "line_risk_pct": r["line_risk_pct"], "sweep_and_close_same_candle": r["sweep_and_close_same_candle"],
                                                                    "rule_applied": "methodology_v12.mother_sequence (swept_low = the mother's low was broken; bullish fakey shape in his sense is yours to judge)"},
                                           {"tool": "core.perception", "fn": "mother_sequences", "frame": f}))
        return out

    AREA_LIST = 5          # presentation bound per event (the full count is always stated); not a methodological threshold

    def _areas(self, sym, bar, frames, v, t, watch):
        """Candidate areas (origin candles from core.perception: swing points, close-change candles, volume candles) on 1d and 60m: where the latest closed 15m bar stands
        relative to each area's [low, high], reported when it CHANGES, and a range touch after a close above. Simultaneous changes are ONE event per kind and frame,
        listing the nearest areas first and stating the full count. Whether any area is a zone is the agent's judgement."""
        out, b = [], (frames.get(15) or [None])[-1]
        if b is None:
            return out
        cid = self._cid(b, 15)
        bar_f = {"candle": cid, "o": b["o"], "h": b["h"], "l": b["l"], "c": b["c"], "v": b["v"]}
        for f in AREA_FRAMES:
            res = v.execute([{"op": "areas", "frame": f, "limit": 60}])[0]["results"][0]
            groups: Dict[str, List[Dict[str, Any]]] = collections.defaultdict(list)
            for a in rows_of(res["areas"]) if res.get("areas") else []:
                key = (sym, f, a["origin_candle"])
                now = _side(b["c"], a["low"], a["high"])
                prev = self.area_state.get(key)
                self.area_state[key] = now
                touching = b["l"] <= a["high"] and b["h"] >= a["low"]
                was_open = self.touch_open.get(key, False)
                self.touch_open[key] = touching
                if prev is None:
                    continue                                          # baseline: no event for what was already true when observation began
                row = {k: a[k] for k in ("origin_candle", "origins", "low", "high", "candidate_side", "distance_pct", "first_close_above", "first_close_below_after_that",
                                         "first_close_below", "first_close_above_after_that", "candles_touching_after_close_above")}
                row["previous_close_relation"] = prev
                if now != prev:
                    kind = {"above": "closed_above_area_high", "below": "closed_below_area_low", "inside": "closed_inside_area"}[now]
                    if now == "below" and prev == "above":
                        kind = "closed_below_area_low_after_close_above"
                    groups[kind].append(row)
                elif now == "above" and touching and not was_open:
                    groups["range_touched_area_after_close_above"].append(row)
            for kind, rows in groups.items():
                rows.sort(key=lambda r: r["distance_pct"])
                out.append(self._event(sym, kind, cid, t, {"frame": f, "bar": bar_f, "areas_total": len(rows), "areas_listed": min(len(rows), self.AREA_LIST),
                                                           "areas": rows[:self.AREA_LIST], "area_frame_ref": f"{f}",
                                                           "note": "area = origin candle range from stated constructions, not a validated zone; listed nearest to the close first"},
                                       {"tool": "market", "op": "areas", "frame": f}))
        return out

    def _watch(self, sym, bar, frames, v, t, watch):
        refs = watch.get(sym)
        if not refs:
            return []
        b = (frames.get(15) or [None])[-1]
        out = []
        for name in ("zone_lo", "pattern_low", "level"):
            val = refs.get(name)
            if isinstance(val, (int, float)) and b is not None and b["c"] < val:
                cid = self._cid(b, 15)
                out.append(self._event(sym, "held_close_below_stated_reference", cid, t, {"reference_name": name, "reference_value": val, "close": b["c"], "bar": cid,
                                                                                         "source": "a number the agent itself stated in its own pretrade report"},
                                       {"tool": "host", "fn": "watch_stated_reference"}))
        return out

    # ---- queue and ledger ----
    def _enqueue(self, e: Dict[str, Any], t: int) -> None:
        self.stats["events_observed"] += 1
        if e["kind"] in self.log_only:                       # counted, never queued: a configured choice to keep the queue for what the owner wants the agent to see
            self.stats["log_only_" + e["kind"]] += 1
            return
        if e["event_id"] in self.seen:
            self.stats["duplicates_dropped"] += 1
            return
        self.seen.add(e["event_id"])
        self.ledger[e["event_id"]] = {"symbol": e["symbol"], "kind": e["kind"], "frame": e["facts"].get("frame"), "discovered_ms": t, "delivered_ms": None, "first_investigated_ms": None, "qualified": None,
                                      "executed": None, "disposition": "queued"}
        self.queue[e["event_id"]] = e
        while len(self.queue) > self.queue_max:
            old, _ = self.queue.popitem(last=False)
            led = self.ledger[old]
            if led["delivered_ms"] is None:
                led["disposition"] = "evicted_unseen"
                self.stats["missed_evicted"] += 1
            else:
                led["disposition"] = "evicted_after_delivery"

    def age_session_min(self, observed: int, t: int) -> int:
        """Minutes of IN-SESSION 15m bars between two cutoffs (15 per bar of the replay clock). An event seen on the closing bar is 15 minutes old at the next session's first bar."""
        return 15 * (bisect.bisect_right(self._et, t) - bisect.bisect_right(self._et, observed))

    def expire(self, t: int, force: bool = False) -> None:
        for eid in [k for k, e in self.queue.items() if force or self.age_session_min(e["observed_at_ms"], t) > self.fresh_min]:
            self.queue.pop(eid)
            led = self.ledger[eid]
            if led["delivered_ms"] is None:
                led["disposition"] = "expired_unseen_budget_blocked" if led.get("blocked") else "expired_unseen"
                self.stats["missed_expired_budget_blocked" if led.get("blocked") else "missed_expired"] += 1
            elif led["first_investigated_ms"] is None:
                led["disposition"] = "delivered_not_investigated"
                self.stats["delivered_not_investigated"] += 1
            else:
                led["disposition"] = "expired_after_investigation"

    def undelivered(self) -> List[Dict[str, Any]]:
        return [e for k, e in self.queue.items() if self.ledger[k]["delivered_ms"] is None]

    def wake_candidates(self) -> List[Dict[str, Any]]:
        return [e for e in self.undelivered() if e["kind"] in self.wake_kinds]

    def deliver(self, t: int, limit: int = 8, per_symbol: int = 3) -> List[Dict[str, Any]]:
        """One bounded batch of not-yet-delivered fresh events, newest first. Nothing here ranks or recommends. Events beyond the batch stay queued."""
        out, per = [], collections.Counter()
        # display order only: events of the kinds that may wake the agent first, then newest first. This is not a ranking of trade quality and not a recommendation.
        order = sorted(reversed(self.undelivered()), key=lambda e: e["kind"] not in self.wake_kinds)
        for e in order:
            if len(out) >= limit:
                break
            if per[e["symbol"]] >= per_symbol:
                continue
            per[e["symbol"]] += 1
            self.ledger[e["event_id"]]["delivered_ms"] = t
            out.append({"event_id": e["event_id"], "symbol": e["symbol"], "kind": e["kind"], "candle": e["candle"], "age_session_min": self.age_session_min(e["observed_at_ms"], t),
                        "facts": e["facts"], "provenance": e["provenance"]})
        self.stats["events_delivered"] += len(out)
        return out

    def browse(self, t: int, symbol: Optional[str] = None, kind: Optional[str] = None, offset: int = 0, limit: int = 10) -> Dict[str, Any]:
        """On-demand view of the fresh queue (the agent pulls what the bounded batch could not show). Returned events count as delivered."""
        rows = [e for e in reversed(list(self.queue.values())) if (symbol is None or e["symbol"] == symbol) and (kind is None or e["kind"] == kind)]
        sel = rows[offset:offset + limit]
        for e in sel:
            led = self.ledger[e["event_id"]]
            if led["delivered_ms"] is None:
                led["delivered_ms"] = t
                self.stats["events_delivered"] += 1
        counts = collections.Counter(e["kind"] for e in self.queue.values())
        return {"ok": True, "queue_total": len(self.queue), "matching": len(rows), "offset": offset, "limit": limit, "kinds_in_queue": dict(counts),
                "events": [{"event_id": e["event_id"], "symbol": e["symbol"], "kind": e["kind"], "candle": e["candle"], "age_session_min": self.age_session_min(e["observed_at_ms"], t),
                            "facts": e["facts"], "provenance": e["provenance"]} for e in sel], "note": NOTE}

    def note_blocked(self, reason: str) -> int:
        n = 0
        for e in self.undelivered():
            led = self.ledger[e["event_id"]]
            if not led.get("blocked"):
                led["blocked"] = reason
                n += 1
        self.stats["events_blocked_by_budget_or_limit"] += n
        return n

    def mark_investigated(self, eid: str, t: int, how: str = "examined_after_delivery") -> None:
        """Stage 'first_investigated' = the agent requested market data for this event's SYMBOL in the same call that delivered the event. It does not show the agent used or understood the
        event, and it is not a claim about who discovered what."""
        led = self.ledger.get(eid)
        if led and led["first_investigated_ms"] is None:
            led["first_investigated_ms"], led["discovery"] = t, how
            led["latency_min"] = self.age_session_min(led["discovered_ms"], t)

    def note_symbol_examined_before_delivery(self, sym: str, t: int) -> int:
        """The agent examined a symbol while events for it were still undelivered. Recorded as a fact; nothing is withdrawn and nothing is credited."""
        n = 0
        for e in self.undelivered():
            led = self.ledger[e["event_id"]]
            if e["symbol"] == sym and led.get("symbol_examined_before_delivery_ms") is None:
                led["symbol_examined_before_delivery_ms"] = t
                n += 1
        self.stats["events_whose_symbol_was_examined_before_delivery"] += n
        return n

    def mark_symbol_outcome(self, sym: str, qualified: Optional[bool] = None, executed: Optional[bool] = None) -> None:
        for led in self.ledger.values():
            if led["symbol"] == sym and led["first_investigated_ms"] is not None:
                if qualified is not None and led["qualified"] is None:
                    led["qualified"] = qualified
                if executed is not None and led["qualified"] and led["executed"] is None:
                    led["executed"] = executed

    def report(self) -> Dict[str, Any]:
        L = list(self.ledger.values())
        inv = [x for x in L if x["first_investigated_ms"] is not None]
        lat = sorted(x["latency_min"] for x in inv)
        disp = collections.Counter(x["disposition"] for x in L)
        by_kind = collections.Counter(x["kind"] for x in L)
        exp, obs = self.coverage["symbol_bars_expected"], self.coverage["symbol_bars_observed"]
        return {"coverage": {"symbol_bars_expected": exp, "symbol_bars_observed": obs, "share": round(obs / exp, 4) if exp else None},
                "events_observed": self.stats["events_observed"], "observed_not_queued_by_config": {k[9:]: v for k, v in self.stats.items() if k.startswith("log_only_")}, "unique_events": len(L), "duplicates_dropped": self.stats["duplicates_dropped"], "by_kind": dict(by_kind),
                "delivered": sum(1 for x in L if x["delivered_ms"] is not None), "investigated": len(inv),
                "missed_expired_unseen": self.stats["missed_expired"], "missed_expired_budget_blocked": self.stats["missed_expired_budget_blocked"],
                "missed_evicted_unseen": self.stats["missed_evicted"], "delivered_not_investigated": self.stats["delivered_not_investigated"],
                "blocked_by_budget_or_limit": self.stats["events_blocked_by_budget_or_limit"], "read_errors": self.stats["read_errors"],
                "dispositions_at_report": dict(disp),
                "investigation_latency_min": {"median": lat[len(lat) // 2] if lat else None, "max": lat[-1] if lat else None, "n": len(lat)},
                "stages_kept_separate": ["discovered", "delivered", "first_investigated", "qualified", "executed"],
                "delivered_by_kind_and_frame": {f"{k}|{f}": n for (k, f), n in collections.Counter((x["kind"], x["frame"]) for x in L if x["delivered_ms"] is not None).items()},
                "qualified": sum(1 for x in L if x["qualified"]), "executed": sum(1 for x in L if x["executed"]),
                "symbol_examination_split": {"examined_in_the_call_that_delivered_the_event": len(inv),
                                             "events_whose_symbol_was_examined_before_delivery": self.stats["events_whose_symbol_was_examined_before_delivery"]},
                "note": "'investigated' means the symbol was examined in the call that delivered the event; it is a system-assisted measurement and never evidence of unaided discovery or of understanding"}


def assert_neutral(event: Dict[str, Any]) -> None:
    """Raises if an event carries a trade-shaped key anywhere. (The `area.candidate_side` key is allowed: it is the area's position relative to price, not a trade side.)"""
    def walk(o, path=""):
        if isinstance(o, dict):
            for k, v in o.items():
                if str(k).lower() in FORBIDDEN_KEYS:
                    raise ValueError(f"forbidden key {k!r} in event")
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(event)

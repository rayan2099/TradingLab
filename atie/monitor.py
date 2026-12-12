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
NOTE = "neutral measurements, not trade signals; they say nothing about whether any trade is valid. Investigate, interpret and decide yourself. delivery_class is only the order events are shown in, never a confirmation or a quality ranking. Superseded, invalidated and stale events and generic area crossings are not pushed: pull them with the events tool (scope history or log)."
VOLUME_LOOKBACK = 20          # the op's own parameter; rank 1 is the op's definition, no multiplier is applied
STRUCTURE_FRAMES = (60, 1440)  # D-116 is approved for 60m and daily only
AREA_FRAMES = (1440, 60)       # higher frames the course uses for zones; origin candles come from core.perception.candidate_areas (no new definition)
# What may wake the agent between scheduled ticks is an inference-economy setting, not a methodological ranking; every kind is still queued and delivered at the next tick.
DEFAULT_WAKE_KINDS = ("mother_sequence_completed_swept_low", "closed_below_area_low_after_close_above", "d116_state_change", "held_close_below_stated_reference", "tracked_candidate_invalidated")
# Area crossings and range touches fire at almost every bar (measured: they exhausted the daily wake cap on every full day); they are delivered in scheduled batches and by the `events` pull.


# Delivery classes: an ORDER for bounded delivery, chosen by the owner's 2026-12-12 correction. A class is not a quality ranking, not a confirmation and not a recommendation.
CLASS_RANK = {"position_material": 0, "invalidation": 1, "completed_fakey_candidate": 2, "other_methodological": 3, "volume": 4, "area_routine": 5}
KIND_CLASS = {"held_close_below_stated_reference": "invalidation", "closed_below_area_low_after_close_above": "invalidation", "tracked_candidate_invalidated": "invalidation",
              "mother_sequence_completed_swept_low": "completed_fakey_candidate",
              "mother_sequence_completed_low_not_broken": "other_methodological", "d116_state_change": "other_methodological",
              "volume_rank_1": "volume"}
HIGH_PRIORITY_RANK = 2          # classes 0..2 are the ones whose accounting must be complete
SUPERSEDE_KINDS = ("d116_state_change", "volume_rank_1")     # a newer event of the same kind, symbol and frame replaces the older as the CURRENT state; the older stays retrievable
INVALIDATION_REF = {"mother_sequence_completed_swept_low": "lowest_low", "mother_sequence_completed_low_not_broken": "mother_low"}   # the event's OWN stated number


def _side(c: float, lo: float, hi: float) -> str:
    return "above" if c > hi else "below" if c < lo else "inside"


class Monitor:
    def __init__(self, data, queue_max: int = 40, freshness_ms: int = 4 * 3600_000, wake_kinds=DEFAULT_WAKE_KINDS, log_only_kinds=(), log_max: int = 200_000):
        self.data, self.queue_max, self.fresh, self.wake_kinds = data, queue_max, freshness_ms, set(wake_kinds)
        self.log_only = set(log_only_kinds)
        self.log_max = log_max
        self.log: List[Dict[str, Any]] = []                      # log-only observations: kept and retrievable, never queued for proactive delivery
        self.store: Dict[str, Dict[str, Any]] = {}               # every queued event, kept after it leaves the queue (history stays retrievable)
        self.held: set = set()
        self.generated = collections.Counter()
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
    def observe(self, t: int, watch: Optional[Dict[str, Dict[str, Any]]] = None, held=()) -> List[Dict[str, Any]]:
        """Called once per completed 15m bar time t (the cutoff). Reads only data closed at or before t. `watch`: symbol -> references the AGENT itself stated for a
        held or pending hypothesis (zone_lo, pattern_low, level): the monitor only reports closes relative to those numbers."""
        new: List[Dict[str, Any]] = []
        self.held = set(held) | set((watch or {}).keys())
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
            self._lifecycle(sym, frames, t)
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
    def klass(self, e: Dict[str, Any]) -> str:
        if e["symbol"] in self.held:
            return "position_material"                         # any development on a symbol with an open or pending position of the agent
        return KIND_CLASS.get(e["kind"], "area_routine")

    def _enqueue(self, e: Dict[str, Any], t: int) -> None:
        self.stats["events_observed"] += 1
        self.generated[e["kind"]] += 1
        if e["kind"] in self.log_only and e["symbol"] not in self.held:     # a held symbol's events are material to the open position and are queued
            self.stats["log_only_" + e["kind"]] += 1
            if len(self.log) < self.log_max:
                self.log.append(e)
            else:
                self.stats["log_overflow_not_kept"] += 1
            return
        if e["event_id"] in self.seen:
            self.stats["duplicates_dropped"] += 1
            return
        self.seen.add(e["event_id"])
        cls = self.klass(e)
        self.ledger[e["event_id"]] = {"symbol": e["symbol"], "kind": e["kind"], "frame": e["facts"].get("frame"), "class": cls, "discovered_ms": t, "delivered_ms": None,
                                      "first_investigated_ms": None, "qualified": None, "executed": None, "disposition": "queued", "state": "actionable", "state_reason": None,
                                      "skips": 0, "last_skip_reason": None, "terminal_reason": None}
        self.queue[e["event_id"]] = e
        self.store[e["event_id"]] = e
        if e["kind"] in SUPERSEDE_KINDS:
            for k, o in list(self.queue.items()):
                lo = self.ledger[k]
                if k != e["event_id"] and o["symbol"] == e["symbol"] and o["kind"] == e["kind"] and o["facts"].get("frame") == e["facts"].get("frame") and lo["state"] == "actionable":
                    self._retire(k, "superseded", f"a newer {e['kind']} for the same symbol and frame was observed ({e['event_id']}); the older stays retrievable", t)
        while len(self.queue) > self.queue_max:
            worst = max(self.queue, key=lambda k: (CLASS_RANK[self.ledger[k]["class"]], -self.queue[k]["observed_at_ms"]))      # lowest class first, oldest first
            self._retire(worst, "historical", "evicted: queue capacity reached; the lowest-priority, oldest event leaves first", t, evicted=True)

    def _retire(self, eid: str, state: str, reason: str, t: int, evicted: bool = False) -> None:
        """Remove from the delivery queue; the event stays in `store`/ledger with its exact reason and remains retrievable. Nothing disappears silently."""
        self.queue.pop(eid, None)
        led = self.ledger[eid]
        if led["state"] == "actionable":
            led["state"], led["state_reason"] = state, reason
        led["retired_ms"] = t
        if led["delivered_ms"] is None:
            tag = {"superseded": "superseded_before_delivery", "invalidated": "invalidated_before_delivery"}.get(state, "evicted_unseen" if evicted else "expired_unseen")
            why = reason
            if state in ("superseded", "invalidated"):
                pass
            elif led.get("blocked"):
                tag, why = ("evicted_unseen" if evicted else "expired_unseen_budget_blocked"), f"{reason}; last wake blocked by {led['blocked']}"
            elif led["last_skip_reason"] and state == "historical":
                why = f"{reason}; skipped {led['skips']} time(s), last reason: {led['last_skip_reason']}"
            elif state == "historical":
                why = f"{reason}; no delivery opportunity (scheduled review or wake) occurred while it was fresh" if not evicted else reason
            led["disposition"], led["terminal_reason"] = tag, why
            self.stats[{"superseded_before_delivery": "superseded_unseen", "invalidated_before_delivery": "invalidated_unseen", "evicted_unseen": "missed_evicted"}.get(tag, "missed_expired_budget_blocked" if tag == "expired_unseen_budget_blocked" else "missed_expired")] += 1
        else:
            led["disposition"] = "delivered_not_investigated" if led["first_investigated_ms"] is None else "expired_after_investigation"
            led["terminal_reason"] = reason
            if led["first_investigated_ms"] is None:
                self.stats["delivered_not_investigated"] += 1

    def _lifecycle(self, sym: str, frames: Dict[int, Any], t: int) -> None:
        """Mechanical state of queued pattern candidates: a LATER closed 15m bar whose close is below the event's own stated low marks it invalidated (a fact about a number the event
        itself carries; whether the pattern is methodologically invalid is the agent's judgement)."""
        bars = frames.get(15) or []
        if not bars or bars[-1]["end"] != t:
            return
        c, cid = bars[-1]["c"], self._cid(bars[-1], 15)
        for k, e in list(self.queue.items()):
            ref = INVALIDATION_REF.get(e["kind"])
            if e["symbol"] != sym or ref is None or e["observed_at_ms"] >= t or self.ledger[k]["state"] != "actionable":
                continue
            lvl = e["facts"].get(ref)
            if isinstance(lvl, (int, float)) and c < lvl:
                led = self.ledger[k]
                tracked = led["delivered_ms"] is not None or sym in self.held         # shown to the agent earlier, or the symbol has an open or pending position
                self._retire(k, "invalidated", f"a later closed 15m bar ({cid}) closed at {c} below the event's own {ref} {lvl} (a fact, not a methodological ruling)", t)
                if tracked:
                    # owner decision 2026-12-12: an invalidated candidate is not pushed as an opportunity, but an invalidation that touches something the agent was shown or holds is an ALERT
                    self.stats["tracked_invalidation_alerts"] += 1
                    self._enqueue(self._event(sym, "tracked_candidate_invalidated", cid, t,
                                              {"frame": 15, "reference_name": k, "original_event_id": k, "original_kind": e["kind"], "original_candle": e["candle"], "reference": ref, "reference_value": lvl,
                                               "close": c, "closing_bar": cid, "original_was_delivered": led["delivered_ms"] is not None, "symbol_held_or_pending": sym in self.held,
                                               "note": "a measured fact about the event's own stated number, not a ruling on the pattern or on any position"},
                                              {"tool": "host", "fn": "lifecycle_invalidation_check"}), t)

    def age_session_min(self, observed: int, t: int) -> int:
        """Minutes of IN-SESSION 15m bars between two cutoffs (15 per bar of the replay clock). An event seen on the closing bar is 15 minutes old at the next session's first bar."""
        return 15 * (bisect.bisect_right(self._et, t) - bisect.bisect_right(self._et, observed))

    def expire(self, t: int, force: bool = False) -> None:
        for eid in [k for k, e in self.queue.items() if force or self.age_session_min(e["observed_at_ms"], t) > self.fresh_min]:
            self._retire(eid, "historical", "run ended with the event still queued" if force else f"freshness of {self.fresh_min} in-session minutes elapsed (now a historical observation, still retrievable)", t)

    def retrievable_counts(self) -> Dict[str, int]:
        c = collections.Counter(self.ledger[k]["state"] for k in self.store if k not in self.queue)
        return {"history_total": sum(c.values()), "history_superseded": c["superseded"], "history_invalidated": c["invalidated"], "history_historical": c["historical"], "log_only_observations": len(self.log)}

    def undelivered(self) -> List[Dict[str, Any]]:
        return [e for k, e in self.queue.items() if self.ledger[k]["delivered_ms"] is None and self.ledger[k]["state"] == "actionable"]

    def wake_candidates(self) -> List[Dict[str, Any]]:
        return [e for e in self.undelivered() if e["kind"] in self.wake_kinds or self.ledger[e["event_id"]]["class"] == "position_material"]

    def note_wake_deferred(self, reason: str) -> None:
        for e in self.wake_candidates():
            led = self.ledger[e["event_id"]]
            led["last_skip_reason"] = f"wake_deferred_{reason} (still delivered at the next scheduled review or wake)"

    def _view(self, e: Dict[str, Any], t: int, extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        led = self.ledger[e["event_id"]]
        out = {"event_id": e["event_id"], "symbol": e["symbol"], "kind": e["kind"], "candle": e["candle"], "delivery_class": led["class"], "state": led["state"],
               "age_session_min": self.age_session_min(e["observed_at_ms"], t), "facts": e["facts"], "provenance": e["provenance"]}
        if led["state_reason"]:
            out["state_reason"] = led["state_reason"]
        if extra:
            out.update(extra)
        return out

    def deliver(self, t: int, limit: int = 8, per_symbol: int = 3) -> List[Dict[str, Any]]:
        """One bounded batch of not-yet-delivered ACTIONABLE events in class order (position-material, invalidation, completed Fakey candidates, other methodological, volume), newest first
        inside a class. The per-symbol cap applies to the classes below 'completed_fakey_candidate' only. This is a delivery order, not a ranking of trade quality and not a recommendation.
        Events that do not fit stay queued and carry the exact reason they were skipped."""
        out, per, skipped = [], collections.Counter(), []
        order = sorted(reversed(self.undelivered()), key=lambda e: CLASS_RANK[self.ledger[e["event_id"]]["class"]])
        for e in order:
            led = self.ledger[e["event_id"]]
            if len(out) >= limit:
                led["skips"] += 1; led["last_skip_reason"] = "batch_full: the bounded batch was filled by events of the same or a higher delivery class"
                continue
            if CLASS_RANK[led["class"]] > HIGH_PRIORITY_RANK and per[e["symbol"]] >= per_symbol:
                led["skips"] += 1; led["last_skip_reason"] = "per_symbol_cap: the batch already holds the per-symbol maximum for this symbol"
                continue
            if CLASS_RANK[led["class"]] > HIGH_PRIORITY_RANK:
                per[e["symbol"]] += 1
            led["delivered_ms"], led["delivery_wait_min"], led["delivered_via"] = t, self.age_session_min(led["discovered_ms"], t), "batch"
            out.append(e)
        by_bar = collections.defaultdict(list)
        for e in out:
            by_bar[(e["symbol"], e["observed_at_ms"])].append(e["event_id"])
        self.stats["events_delivered"] += len(out)
        return [self._view(e, t, {"same_symbol_same_bar_event_ids": [i for i in by_bar[(e["symbol"], e["observed_at_ms"])] if i != e["event_id"]]}) for e in out]

    def browse(self, t: int, symbol: Optional[str] = None, kind: Optional[str] = None, offset: int = 0, limit: int = 10, scope: str = "queue", state: Optional[str] = None) -> Dict[str, Any]:
        """On-demand retrieval. scope 'queue' = fresh actionable events not shown yet (returned ones count as delivered); 'history' = every queued event that has left the queue (superseded,
        invalidated, expired, evicted), with its exact state and reason; 'log' = the log-only observations (generic area crossings and touches). History and log reads are not deliveries."""
        if scope not in ("queue", "history", "log"):
            raise ValueError("scope must be queue, history or log")
        if scope == "log":
            pool = list(reversed(self.log))
        elif scope == "history":
            pool = [e for k, e in reversed(list(self.store.items())) if k not in self.queue]
        else:
            pool = [e for e in reversed(list(self.queue.values()))]
        rows = [e for e in pool if (symbol is None or e["symbol"] == symbol) and (kind is None or e["kind"] == kind)
                and (state is None or scope == "log" or self.ledger[e["event_id"]]["state"] == state)]
        sel = rows[offset:offset + limit]
        if scope == "queue":
            sel_actionable = [e for e in sel if self.ledger[e["event_id"]]["state"] == "actionable"]
            for e in sel_actionable:
                led = self.ledger[e["event_id"]]
                if led["delivered_ms"] is None:
                    led["delivered_ms"], led["delivery_wait_min"], led["delivered_via"] = t, self.age_session_min(led["discovered_ms"], t), "pull_tool"
                    self.stats["events_delivered"] += 1
        counts = collections.Counter(e["kind"] for e in pool)
        if scope == "log":
            ev = [{"event_id": e["event_id"], "symbol": e["symbol"], "kind": e["kind"], "candle": e["candle"], "age_session_min": self.age_session_min(e["observed_at_ms"], t),
                   "facts": e["facts"], "provenance": e["provenance"], "state": "log_only_observation"} for e in sel]
        else:
            ev = [self._view(e, t) for e in sel]
        return {"ok": True, "scope": scope, "pool_total": len(pool), "matching": len(rows), "offset": offset, "limit": limit, "kinds_in_pool": dict(counts), "events": ev, "note": NOTE}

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
                "by_kind_table": self._table(lambda x: x["kind"]), "by_class_table": self._table(lambda x: x["class"]),
                "high_priority_accounting": self._high_priority(),
                "log_only_observations_kept": len(self.log), "log_overflow_not_kept": self.stats["log_overflow_not_kept"],
                "symbol_examination_split": {"examined_in_the_call_that_delivered_the_event": len(inv),
                                             "events_whose_symbol_was_examined_before_delivery": self.stats["events_whose_symbol_was_examined_before_delivery"]},
                "note": "'investigated' means the symbol was examined in the call that delivered the event; it is a system-assisted measurement and never evidence of unaided discovery or of understanding"}


    def _table(self, keyf) -> Dict[str, Dict[str, Any]]:
        rows: Dict[str, Dict[str, Any]] = {}
        for k, x in self.ledger.items():
            r = rows.setdefault(keyf(x), collections.Counter())
            r["queued"] += 1
            r["delivered"] += x["delivered_ms"] is not None
            r["delivered_in_a_review_or_wake_batch"] += x.get("delivered_via") == "batch"
            r["delivered_by_the_agents_own_pull"] += x.get("delivered_via") == "pull_tool"
            r["investigated"] += x["first_investigated_ms"] is not None
            r["superseded"] += x["state"] == "superseded"
            r["invalidated"] += x["state"] == "invalidated"
            d = x["disposition"]
            r["expired_unseen"] += d in ("expired_unseen", "expired_unseen_budget_blocked")
            r["evicted_unseen"] += d == "evicted_unseen"
            r["still_queued"] += d == "queued"
        for kind, n in self.generated.items():
            if keyf is not None and keyf({"kind": kind, "class": KIND_CLASS.get(kind, "area_routine")}) == kind:
                rows.setdefault(kind, collections.Counter())["generated"] = n
                if kind in self.log_only:
                    rows[kind]["log_only_not_queued"] = self.stats["log_only_" + kind]
        return {k: dict(v) for k, v in sorted(rows.items())}

    def _high_priority(self) -> Dict[str, Any]:
        hp = {k: x for k, x in self.ledger.items() if CLASS_RANK[x["class"]] <= HIGH_PRIORITY_RANK}
        unaccounted = [k for k, x in hp.items() if x["disposition"] == "queued" or not x["terminal_reason"] and x["delivered_ms"] is None]
        waits = sorted(x["delivery_wait_min"] for x in hp.values() if x.get("delivery_wait_min") is not None)
        reasons = collections.Counter((x["disposition"], (x["terminal_reason"] or "")[:60]) for x in hp.values() if x["delivered_ms"] is None)
        return {"classes": [c for c, r in CLASS_RANK.items() if r <= HIGH_PRIORITY_RANK], "events": len(hp), "delivered": sum(1 for x in hp.values() if x["delivered_ms"] is not None),
                "not_delivered_with_exact_reason": sum(1 for x in hp.values() if x["delivered_ms"] is None and x["terminal_reason"]),
                "unaccounted": len(unaccounted), "accounting_complete": not unaccounted,
                "delivery_wait_in_session_min": {"median": waits[len(waits) // 2] if waits else None, "max": waits[-1] if waits else None, "n": len(waits)},
                "undelivered_reasons": {f"{d}: {r}": n for (d, r), n in reasons.items()},
                "statement": "accounting means every high-priority event has exactly one recorded outcome with its reason; it does not mean every event was delivered"}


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

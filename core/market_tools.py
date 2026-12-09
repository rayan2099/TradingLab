"""TL-ISSUE-002: market perception the agent can read and ask for. Isolated and opt-in: nothing here changes the frozen
V1 engine, schema, validator or prompt (`build_ai_prompt(..., observations=None)` stays byte-identical).

Every number comes from closed candles at or before the cutoff. Each answer says what KIND it is:
  fact        arithmetic on printed prices (a gap size, an RSI at a candle, a level from two anchors the caller named)
  candidate   a stated construction, not validated support, resistance or anything else
  operational_definition   the owner's engineering definition D-116 (structural trend), not teacher-certified
Nothing here is a verdict. Where Abu Abdullah gave no number (moving-average period, RSI period, volume classes, which swings
are structural or internal, Fibonacci anchors) the caller must supply it and the answer echoes it; there is no hidden
default for those. Engineering display limits (rows per answer) never drop data silently: every answer reports
rows_total, rows_returned and next_offset.

Reused (not rebuilt): core.perception (mother sequences, relations, pivots, candidate areas, origin history),
core.structural_trend (D-116), practice.engine (swings, RSI, weekly_from_daily), practice.forward (sma),
runtime.chart_v53 (teacher candle classes, volume rank), core.volume_study (gap_range).
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Sequence

from core import deterministic_engine as _engine_paths  # noqa: F401  (puts runtime/ and practice/ on sys.path)
from core import perception as P
from core.perception import ET, candle_id, table
from core.structural_trend import DEFINITION_ID, classify_structure
from core.volume_study import gap_range
from practice.engine import rsi as _rsi
from practice.engine import weekly_from_daily
from practice.forward import sma as _sma
from chart_v53 import VOLUME_LOOKBACK as TEACHER_VIEW_VOLUME_LOOKBACK  # noqa: E402
from chart_v53 import classify as teacher_classes, volume_rank  # noqa: E402
from terms_v53 import THRESHOLD, THRESHOLD_SOURCE  # noqa: E402

SCHEMA = "tradinglab.market_tools.v1"
FRAMES = (5, 15, 60, 1440, 10080)
FRAME_NAME = {5: "5m", 15: "15m", 60: "60m", 1440: "1d", 10080: "1w"}
APPROVED_FRAMES = (60, 1440)   # D-116 and the host facts use the daily and 60-minute frames only
STRUCTURE_LABEL = {"definition": DEFINITION_ID, "kind": "operational_definition",
                   "status": "owner-approved V1 operational definition (D-116) for the 60m and daily frames; not teacher-certified; a declining leg alone is never a downtrend"}
STRUCTURE_LABEL_OUTSIDE = {"definition": DEFINITION_ID, "kind": "operational_definition",
                           "status": "the D-116 rule applied OUTSIDE its approved frames (it is approved for 60m and daily only); no owner approval for this frame; not teacher-certified"}


def structure_label(frame: int) -> Dict[str, Any]:
    return STRUCTURE_LABEL if frame in APPROVED_FRAMES else STRUCTURE_LABEL_OUTSIDE

OPS: Dict[str, Dict[str, Any]] = {
    "describe": {"params": {}, "what": "frames available, candle counts, data gaps, op list"},
    "observations": {"params": {"sections": "optional list of section names; omit for the manifest"}, "what": "computed observations.v1 sections"},
    "candles": {"params": {"frame": "5|15|60|1440|10080", "n": "1..200 (40)", "end_id": "candle id (latest)", "offset": "0"}, "what": "raw closed OHLCV with candle ids, plus body and wick shares of the range (arithmetic, no shape class)"},
    "structure": {"params": {"frame": "any"}, "what": "D-116 structural trend state with its swings (operational definition)"},
    "pivots": {"params": {"frame": "any", "width": "candles each side (1)", "lookback": "candles (120)", "offset": "0", "limit": "60"}, "what": "causal swing highs/lows and what price did after them"},
    "areas": {"params": {"frame": "any", "lookback": "120", "max_distance_pct": "10", "pivot_widths": "[1,2,3]", "volume_lookback": "10", "offset": "0", "limit": "40"}, "what": "candidate origin candles with their full close history"},
    "gaps": {"params": {"frame": "any", "n": "20", "offset": "0"}, "what": "open gaps, range gaps and the candle classes recorded in the CVR compilation, per candle"},
    "volume": {"params": {"frame": "any", "lookbacks": "optional list", "same_slot_days": "optional", "lookback": f"candles before (engineering default {TEACHER_VIEW_VOLUME_LOOKBACK})", "n": "20", "offset": "0"}, "what": "volume rank among the previous candles; no class is assigned"},
    "breaks": {"params": {"frame": "any", "level": "price (required)", "lookback": "120"}, "what": "closes across a price, failed breaks (wick across, close back) and later touches"},
    "candle_history": {"params": {"frame": "any", "candle_id": "required"}, "what": "what price did after one candle's range: closes above/below, return touches"},
    "nearby": {"params": {"frame": "any", "width": "1", "n": "3"}, "what": "nearest swing points and candidate areas above and below the last close"},
    "shapes": {"params": {"frame": "required (5, 15, 60, 1440)", "n": "40", "kinds": "optional", "params": "engineering overrides", "lookahead": "3", "prior_n": "5", "position_n": "20", "volume_lookback": "20"},
               "what": "candle shapes from his wording (pin bar, shooting star, doji, spinning top, base candle, marubozu, engulfing and its failure): geometry, price context, completion rule, confirming or negating close at the cutoff; numeric shape flags are engineering candidates, labelled as such"},
    "swings": {"params": {"frame": "required (any)", "widths": "[1,2,3] engineering default", "lookback": "120", "per_side": "6"},
               "what": "candidate swing highs and lows at several widths with their relations (higher, lower, equal), evidence (candle, price, confirming candle, later closes beyond them) and the D-116 rule state per width; no swing is called structural or internal"},
    "sma": {"params": {"frame": "any", "period": "required unless preset", "preset": "AAL.L5.016.06", "n": "5"}, "what": "simple moving average of closes; period is yours, or preset='AAL.L5.016.06' for his stated 15m simple 200"},
    "rsi": {"params": {"frame": "any", "period": "required", "n": "5"}, "what": "RSI of closes (period not defined by the teacher)"},
    "divergence_inputs": {"params": {"frame": "any", "period": "required", "width": "1", "n_pivots": "4"}, "what": "price and RSI at the latest swing points; divergence itself is not computed"},
    "fib": {"params": {"frame": "any", "high_candle": "id", "low_candle": "id", "ratios": "[0,50,61.8,100] (registry zone.fib)"}, "what": "levels from two anchors the caller names; 0 at the top, 100 at the bottom"},
    "patterns": {"params": {"frame": "5|15|60", "n": "candles back (80)"}, "what": "the old engines' candle-pattern detectors: engulfing, above-sell, below-buy, broken-buy, false break, false breakout"},
    "weekly": {"params": {"n": "12"}, "what": "completed weekly candles derived from closed daily candles; the partial current week is listed apart"},
}
# Ops whose numbers the teacher did not define: the caller must supply them.
REQUIRED = {"shapes": ["frame"], "swings": ["frame"], "breaks": ["level"], "candle_history": ["candle_id"], "sma": ["period"], "rsi": ["period"], "divergence_inputs": ["period"],
            "fib": ["high_candle", "low_candle"]}


def digest(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str).encode()).hexdigest()


def protocol_text(max_requests: int) -> str:
    ops = "; ".join(f"{k}({', '.join(v['params']) or '-'})" for k, v in OPS.items())
    return ("\n\nMARKET_TOOLS: besides knowledge, you may ask for more of the market as it stood at the cutoff (closed candles only). Reply with ONLY "
            '{"knowledge_requests":[{"op":"candles","frame":15,"n":40},{"op":"breaks","frame":60,"level":123.4}, ...]} '
            f"(at most {max_requests} requests per round, shared with knowledge requests). Ops: {ops}. Answers say fact, candidate or "
            "operational_definition, echo every parameter and report rows_total and next_offset. Numbers the teacher did not define "
            "(moving-average or RSI period, volume classes, which swings are structural, Fibonacci anchors) are yours to choose and state.")


class MarketView:
    """Closed candles at one cutoff, with the on-demand ops. Bars after the cutoff are dropped on construction."""

    def __init__(self, frames: Dict[int, Sequence[Dict[str, Any]]], symbol: str, cutoff_ms: int):
        self.symbol, self.cutoff = symbol, int(cutoff_ms)
        norm = lambda b: b if ("et_date" in b and "short_session_bar" in b) else {
            "short_session_bar": False, **b, "et_date": b.get("et_date") or datetime.fromtimestamp(b["t"] / 1000.0, ET).date().isoformat()}
        self.frames: Dict[int, List[Dict[str, Any]]] = {f: [norm(b) for b in frames.get(f, []) if b["end"] <= self.cutoff] for f in (5, 15, 60, 1440)}
        self.weeks, self.partial_week = self._weekly()
        self.frames[10080] = self.weeks
        self._index: Dict[int, Dict[str, int]] = {}
        self._obs: Optional[Dict[str, Any]] = None

    # ----- construction helpers -------------------------------------------------
    def _weekly(self):
        daily = self.frames[1440]
        if not daily:
            return [], None
        days = []
        for b in daily:
            d = datetime.fromtimestamp(b["t"] / 1000.0, ET).date()
            days.append({"d": d, "o": b["o"], "h": b["h"], "l": b["l"], "c": b["c"], "v": b["v"], "_t": b["t"], "_end": b["end"]})
        by_date = {x["d"]: x for x in days}
        cutoff_key = datetime.fromtimestamp(self.cutoff / 1000.0, ET).date().isocalendar()[:2]
        out, partial = [], None
        for w in weekly_from_daily(days):
            first, last = by_date[w["d"]], by_date[w["d_last"]]
            bar = {"t": first["_t"], "end": last["_end"], "o": w["o"], "h": w["h"], "l": w["l"], "c": w["c"], "v": w["v"],
                   "d0": w["d"].isoformat(), "et_date": w["d"].isoformat(), "days": sum(1 for x in days if x["d"].isocalendar()[:2] == w["key"])}
            complete = cutoff_key > w["key"] or (w["d_last"].weekday() == 4)
            if complete:
                out.append(bar)
            else:
                partial = bar
        return out, partial

    @staticmethod
    def cid(bar: Dict[str, Any], frame: int) -> str:
        return f"1w:{bar['d0']}" if frame == 10080 else candle_id(bar, frame)

    def bars(self, frame: int) -> List[Dict[str, Any]]:
        if frame not in FRAMES:
            raise ValueError(f"frame must be one of {list(FRAMES)}")
        return self.frames[frame]

    def index(self, frame: int) -> Dict[str, int]:
        if frame not in self._index:
            self._index[frame] = {self.cid(b, frame): i for i, b in enumerate(self.bars(frame))}
        return self._index[frame]

    def _need(self, frame: int, count: int = 1):
        n = len(self.bars(frame))
        if n < count:
            return {"data_gap": f"{FRAME_NAME[frame]}: {n} closed candles in the supplied data, {count} needed",
                    "kind": "data_missing", "candles_available": n}
        return None

    # ----- generic answer shape --------------------------------------------------
    def _answer(self, op, params, kind, body, **extra):
        return {"op": op, "ok": True, "kind": kind, "symbol": self.symbol, "cutoff_ms": self.cutoff, "params": params, **extra, **body}

    @staticmethod
    def _page(rows: List[Dict[str, Any]], offset: int, limit: int):
        offset = max(0, int(offset))
        sel = rows[offset:offset + limit]
        nxt = offset + limit if offset + limit < len(rows) else None
        return sel, {"rows_total": len(rows), "rows_returned": len(sel), "offset": offset, "next_offset": nxt}

    def _int(self, params, key, default, lo, hi):
        v = params.get(key, default)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or int(v) != v or not lo <= int(v) <= hi:
            raise ValueError(f"{key} must be an integer in [{lo}, {hi}]")
        return int(v)

    def _frame(self, params) -> int:
        f = params.get("frame", 15)
        if f not in FRAMES:
            raise ValueError(f"frame must be one of {list(FRAMES)}")
        return int(f)

    # ----- ops -------------------------------------------------------------------
    def op_describe(self, params):
        frames = {}
        for f in FRAMES:
            b = self.bars(f)
            frames[FRAME_NAME[f]] = {"candles": len(b), "first": self.cid(b[0], f) if b else None, "last": self.cid(b[-1], f) if b else None}
        gaps = [f"{FRAME_NAME[f]}: no closed candles supplied" for f in FRAMES if not self.bars(f)]
        gaps += [f"{FRAME_NAME[f]}: only {len(self.bars(f))} closed candle(s) supplied, fewer than the 3 any swing or structure needs" for f in FRAMES if 0 < len(self.bars(f)) < 3]
        return self._answer("describe", {}, "fact", {"frames": frames, "data_gaps": gaps, "ops": OPS,
                            "partial_current_week": ({"first_day": self.partial_week["d0"], "days": self.partial_week["days"], "note": "excluded from the 1w frame until the week is complete"}
                                                     if self.partial_week else None),
                            "candle_class_thresholds_pct": {FRAME_NAME[f]: THRESHOLD[f] for f in FRAMES},
                            "candle_class_threshold_authority": "AA_DERIVED: figures recorded in the project's compilation of his lessons (CVR sections 1.1, 1.2, 3.1; library units cvr:L34, cvr:L43, cvr:L170), not verbatim lesson text; check against the lesson before relying on them",
                            "candle_class_threshold_source": {FRAME_NAME[f]: THRESHOLD_SOURCE[f] for f in FRAMES}})

    def op_candles(self, params):
        f = self._frame(params)
        gap = self._need(f)
        if gap:
            return self._answer("candles", {"frame": f}, "fact", gap)
        n = self._int(params, "n", 40, 1, 200)
        bars = self.bars(f)
        end = len(bars)
        if params.get("end_id") is not None:
            end = self.index(f).get(str(params["end_id"]), -1) + 1
            if end <= 0:
                raise ValueError("end_id is not a closed candle at the cutoff")
        offset = self._int(params, "offset", 0, 0, 10 ** 6)
        stop = end - offset
        view = bars[max(0, stop - n):stop]
        def geo(b):
            rng = b["h"] - b["l"]
            if rng <= 0:
                return [None, None, None]
            return [round((abs(b["c"] - b["o"])) / rng * 100, 2), round((b["h"] - max(b["o"], b["c"])) / rng * 100, 2), round((min(b["o"], b["c"]) - b["l"]) / rng * 100, 2)]
        rows = [{"candle": self.cid(b, f), "o": b["o"], "h": b["h"], "l": b["l"], "c": b["c"], "v": b["v"],
                 "body_pct_of_range": geo(b)[0], "upper_wick_pct_of_range": geo(b)[1], "lower_wick_pct_of_range": geo(b)[2],
                 "short_session": bool(b.get("short_session_bar"))} for b in view]
        return self._answer("candles", {"frame": f, "n": n, "end_id": params.get("end_id"), "offset": offset}, "fact",
                            {"candles": table(rows), "rows_total": len(bars), "rows_returned": len(rows),
                             "next_offset": offset + n if stop - n > 0 else None, "order": "oldest first; offset counts back from end_id"})

    def op_structure(self, params):
        f = self._frame(params)
        gap = self._need(f, 3)
        if gap:
            return self._answer("structure", {"frame": f}, "operational_definition", gap, label=structure_label(f))
        res = classify_structure(self.bars(f), self.cutoff)
        name = lambda sw: [{"candle": self.cid({"t": s["t"]}, f) if f != 10080 else self._wk_id(s["t"]), "price": s["price"], "known_after_ms": s["known_at"]} for s in sw]
        out = {k: v for k, v in res.items() if k not in ("swing_highs", "swing_lows")}
        out["swing_highs"], out["swing_lows"] = name(res["swing_highs"]), name(res["swing_lows"])
        return self._answer("structure", {"frame": f}, "operational_definition", {"result": out}, label=structure_label(f))

    def _wk_id(self, t):
        return next((self.cid(b, 10080) for b in self.weeks if b["t"] == t), None)

    def _pivots(self, f, widths, lookback):
        return P.pivot_candidates(self.bars(f), f, widths=widths, lookback=lookback)

    def op_pivots(self, params):
        f = self._frame(params)
        gap = self._need(f, 3)
        if gap:
            return self._answer("pivots", {"frame": f}, "fact", gap)
        width = self._int(params, "width", 1, 1, 10)
        lookback = self._int(params, "lookback", P.PARAMS["area_lookback_candles"], 3, 2000)
        offset, limit = self._int(params, "offset", 0, 0, 10 ** 6), self._int(params, "limit", 60, 1, 200)
        piv = self._pivots(f, [width], lookback)
        rows = P.rows_of(table(piv)) if piv else []
        sel, pg = self._page(rows, offset, limit)
        return self._answer("pivots", {"frame": f, "width": width, "lookback": lookback, "offset": offset, "limit": limit}, "fact",
                            {"note": "geometric swing points at the stated width; not tops or bottoms in any method's sense; "
                                     "which of them are structural or internal is not defined by the teacher and is not decided here",
                             "points": table(sel), **pg})

    def op_areas(self, params):
        f = self._frame(params)
        gap = self._need(f, 3)
        if gap:
            return self._answer("areas", {"frame": f}, "candidate", gap)
        lookback = self._int(params, "lookback", P.PARAMS["area_lookback_candles"], 3, 2000)
        dist = params.get("max_distance_pct", P.PARAMS["area_max_distance_pct"])
        if isinstance(dist, bool) or not isinstance(dist, (int, float)) or dist < 0:
            raise ValueError("max_distance_pct must be a number >= 0")
        widths = params.get("pivot_widths", P.PARAMS["pivot_widths"])
        if not isinstance(widths, list) or not widths or not all(isinstance(w, int) and 1 <= w <= 10 for w in widths):
            raise ValueError("pivot_widths must be a list of integers in [1, 10]")
        vlook = self._int(params, "volume_lookback", P.PARAMS["volume_lookback_candles"], 2, 400)
        offset, limit = self._int(params, "offset", 0, 0, 10 ** 6), self._int(params, "limit", 40, 1, 200)
        bars = self.bars(f)
        last = (self.bars(15) or self.bars(5) or bars)[-1]["c"]
        piv = self._pivots(f, widths, lookback)
        res = P.candidate_areas(bars, f, last, piv, lookback=lookback, max_distance_pct=dist, volume_lookback=vlook)
        sel, pg = self._page(P.rows_of(res["areas"]), offset, limit)
        return self._answer("areas", {"frame": f, "lookback": lookback, "max_distance_pct": dist, "pivot_widths": widths, "volume_lookback": vlook, "offset": offset, "limit": limit},
                            "candidate", {"note": res["note"], "last_close_used": last, "omitted_by_distance": res["omitted_by_distance"], "areas": table(sel), **pg})

    def op_gaps(self, params):
        f = self._frame(params)
        gap = self._need(f, 2)
        if gap:
            return self._answer("gaps", {"frame": f}, "fact", gap)
        n = self._int(params, "n", 20, 1, 200)
        offset = self._int(params, "offset", 0, 0, 10 ** 6)
        bars = self.bars(f)
        rows = []
        for i in range(1, len(bars)):
            a, b = bars[i - 1], bars[i]
            chg, classes = teacher_classes(a, b, f)
            g = gap_range(b, a["c"])
            rows.append({"candle": self.cid(b, f), "open_vs_prev_close_pct": P._pct(b["o"] - a["c"], a["c"]),
                         "open_vs_prev_range": "above_prev_high" if b["o"] > a["h"] else "below_prev_low" if b["o"] < a["l"] else "inside_prev_range",
                         "range_excludes_prev_close": g["gap"], "range_gap_pct": round(g["gap_pct"] * 100, 3),
                         "open_to_close_pct": P._pct(b["c"] - b["o"], b["o"]), "close_change_pct": chg,
                         "first_of_session": P._day(a) != P._day(b) if f < 1440 else None,
                         "candle_classes_cvr": classes})
        stop = len(rows) - offset
        sel = rows[max(0, stop - n):stop]
        return self._answer("gaps", {"frame": f, "n": n, "offset": offset}, "fact",
                            {"note": f"candle_classes_cvr use the {THRESHOLD[f]:g}% figure the project's CVR compilation (AA_DERIVED, {THRESHOLD_SOURCE[f]}) records for this frame; candle classes are candidates, not trade signals",
                             "candles": table(sel), "rows_total": len(rows), "rows_returned": len(sel), "next_offset": offset + n if stop - n > 0 else None})

    def op_volume(self, params):
        f = self._frame(params)
        gap = self._need(f, 2)
        if gap:
            return self._answer("volume", {"frame": f}, "fact", gap)
        look = self._int(params, "lookback", TEACHER_VIEW_VOLUME_LOOKBACK, 2, 400)
        lbs = params.get("lookbacks")
        if lbs is not None and (not isinstance(lbs, list) or not lbs or not all(isinstance(x, int) and not isinstance(x, bool) and 2 <= x <= 400 for x in lbs)):
            raise ValueError("lookbacks must be a list of integers in [2, 400]")
        slot_days = params.get("same_slot_days")
        if slot_days is not None and (isinstance(slot_days, bool) or not isinstance(slot_days, int) or not 1 <= slot_days <= 120):
            raise ValueError("same_slot_days must be an integer in [1, 120]")
        n = self._int(params, "n", 20, 1, 200)
        offset = self._int(params, "offset", 0, 0, 10 ** 6)
        bars = self.bars(f)
        stop = len(bars) - offset
        slot = lambda b: datetime.fromtimestamp(b["t"] / 1000.0, ET).strftime("%H:%M")
        rows = []
        for i in range(max(1, stop - n), stop):
            r = volume_rank(bars, i, look)
            row = {"candle": self.cid(bars[i], f), "v": bars[i]["v"], "rank": r["rank"] if r else None, "of": r["of"] if r else None,
                   "ratio_to_prior_max": r["ratio_to_prior_max"] if r else None, "ratio_to_previous_candle": round(bars[i]["v"] / bars[i - 1]["v"], 3) if bars[i - 1]["v"] else None}
            if lbs:
                row["rank_by_lookback"] = {str(L): [x["rank"], x["of"]] for L in lbs for x in [volume_rank(bars, i, L)] if x}
            win = [x["v"] for x in bars[max(0, i - look):i]]
            if win:
                row["share_of_prior_below"] = round(sum(v < bars[i]["v"] for v in win) / len(win), 3)
            if slot_days and f in (5, 15, 60):
                tod = slot(bars[i])
                same = [x["v"] for x in bars[:i] if slot(x) == tod][-slot_days:]
                if same:
                    srt = sorted(same)
                    med = srt[len(srt) // 2] if len(srt) % 2 else (srt[len(srt) // 2 - 1] + srt[len(srt) // 2]) / 2
                    row["same_time_of_day"] = {"time": tod, "previous_days_used": len(same), "rank": 1 + sum(v > bars[i]["v"] for v in same), "of": len(same) + 1,
                                               "ratio_to_median": round(bars[i]["v"] / med, 3) if med else None}
            rows.append(row)
        dist = None
        prior = [x["v"] for x in bars[max(0, len(bars) - 1 - look):len(bars) - 1]]
        if len(prior) >= 2:
            srt = sorted(prior)
            q = lambda p: srt[min(len(srt) - 1, int(p * (len(srt) - 1) + 0.5))]
            dist = {"window_candles": len(prior), "min": srt[0], "p25": q(0.25), "median": q(0.5), "p75": q(0.75), "p90": q(0.9), "max": srt[-1], "mean": round(sum(prior) / len(prior), 1),
                    "latest_candle": self.cid(bars[-1], f), "latest_volume": bars[-1]["v"], "note": "the latest candle against the distribution of the candles before it"}
        return self._answer("volume", {"frame": f, "lookback": look, "lookbacks": lbs, "same_slot_days": slot_days, "n": n, "offset": offset}, "fact",
                            {"note": "rank 1 = highest volume among this candle and up to `lookback` candles before it. The teacher judges high (العالي) and very high "
                                     "(العالي جداً) by eye against the earlier candles and their context (AAL.L4.014.04); no numeric class or multiplier exists, so none is assigned. "
                                     "Lookbacks and same-time-of-day windows are yours to choose; they are measurements to support that visual comparison.",
                             "candles": table(rows), "distribution_of_prior_candles": dist, "rows_total": len(bars), "rows_returned": len(rows), "next_offset": offset + n if stop - n > 1 else None})

    def op_breaks(self, params):
        f = self._frame(params)
        gap = self._need(f, 2)
        if gap:
            return self._answer("breaks", {"frame": f}, "fact", gap)
        level = params.get("level")
        if isinstance(level, bool) or not isinstance(level, (int, float)) or not level > 0:
            raise ValueError("level must be a positive price")
        look = self._int(params, "lookback", 120, 2, 2000)
        bars = self.bars(f)[-look:]
        side = lambda b: "above" if b["c"] > level else "below" if b["c"] < level else "on"
        crossings, wick_up, wick_down, touches = [], [], [], []
        first_above = first_below = None
        prev = None
        for b in bars:
            s = side(b)
            if first_above is None and s == "above":
                first_above = self.cid(b, f)
            if first_below is None and s == "below":
                first_below = self.cid(b, f)
            if prev is not None and s != prev and s != "on" and prev != "on":
                crossings.append({"candle": self.cid(b, f), "from": prev, "to": s})
            if b["h"] > level and b["c"] <= level and (prev in (None, "below", "on")):
                wick_up.append(self.cid(b, f))
            if b["l"] < level and b["c"] >= level and (prev in (None, "above", "on")):
                wick_down.append(self.cid(b, f))
            if first_above is not None and self.cid(b, f) != first_above and b["l"] <= level <= b["h"]:
                touches.append({"candle": self.cid(b, f), "closed": s})
            prev = s
        return self._answer("breaks", {"frame": f, "level": level, "lookback": look}, "fact",
                            {"candles_checked": len(bars), "first_close_above": first_above, "first_close_below": first_below,
                             "close_side_changes": table(crossings),
                             "wick_above_level_close_not_above": wick_up, "wick_below_level_close_not_below": wick_down,
                             "range_touches_after_first_close_above": table(touches),
                             "note": "price facts relative to the level you named; whether any of it is a break, false break or retest in his sense is yours to judge"})

    def op_candle_history(self, params):
        f = self._frame(params)
        cid = str(params.get("candle_id", ""))
        i = self.index(f).get(cid)
        if i is None:
            raise ValueError("candle_id is not a closed candle at the cutoff")
        b = self.bars(f)[i]
        return self._answer("candle_history", {"frame": f, "candle_id": cid}, "fact",
                            {"candle": {"o": b["o"], "h": b["h"], "l": b["l"], "c": b["c"], "v": b["v"]}, "history": P._history(self.bars(f), i, f)})

    def op_nearby(self, params):
        f = self._frame(params)
        gap = self._need(f, 3)
        if gap:
            return self._answer("nearby", {"frame": f}, "candidate", gap)
        width, n = self._int(params, "width", 1, 1, 10), self._int(params, "n", 3, 1, 20)
        last = (self.bars(15) or self.bars(5) or self.bars(f))[-1]["c"]
        piv = self._pivots(f, [width], P.PARAMS["area_lookback_candles"])
        highs = sorted((p for p in piv if p["side"] == "high" and p["price"] > last), key=lambda p: p["price"])[:n]
        lows = sorted((p for p in piv if p["side"] == "low" and p["price"] < last), key=lambda p: -p["price"])[:n]
        areas = P.rows_of(P.candidate_areas(self.bars(f), f, last, self._pivots(f, P.PARAMS["pivot_widths"], None))["areas"])
        above = sorted((a for a in areas if a["position_vs_last_close"] == "above_price"), key=lambda a: a["distance_pct"])[:n]
        below = sorted((a for a in areas if a["position_vs_last_close"] == "below_price"), key=lambda a: a["distance_pct"])[:n]
        inside = [a for a in areas if a["position_vs_last_close"] == "contains_price"][:n]
        pct = lambda p: round((p - last) / last * 100, 3)
        return self._answer("nearby", {"frame": f, "width": width, "n": n}, "candidate",
                            {"last_close": last, "swing_highs_above": [{"candle": p["candle"], "price": p["price"], "pct_from_close": pct(p["price"])} for p in highs],
                             "swing_lows_below": [{"candle": p["candle"], "price": p["price"], "pct_from_close": pct(p["price"])} for p in lows],
                             "candidate_areas_above": table(above), "candidate_areas_below": table(below), "candidate_areas_containing_close": table(inside),
                             "note": "nearest geometric swing points and origin-candle areas; obstacles and opposing zones are yours to select"})

    def _closes(self, f):
        return [b["c"] for b in self.bars(f)]

    def _period(self, params):
        p = params.get("period")
        if isinstance(p, bool) or not isinstance(p, int) or not 2 <= p <= 400:
            raise ValueError("period is required: an integer in [2, 400] (the teacher did not define one)")
        return p

    def op_sma(self, params):
        if params.get("preset") == TEACHER_SMA_PRESET["id"]:
            params = {**params, "frame": TEACHER_SMA_PRESET["frame"], "period": TEACHER_SMA_PRESET["period"]}
        f, p = self._frame(params), self._period(params)
        n = self._int(params, "n", 5, 1, 200)
        gap = self._need(f, p)
        if gap:
            return self._answer("sma", {"frame": f, "period": p}, "fact", gap)
        bars, closes = self.bars(f), self._closes(f)
        rows = [{"candle": self.cid(bars[i - 1], f), "sma": round(_sma(closes[:i], p), 6)} for i in range(max(p, len(bars) - n + 1), len(bars) + 1)]
        return self._answer("sma", {"frame": f, "period": p, "n": n}, "fact", {"values": table(rows), "last_close": closes[-1],
                            "teacher_reference": {"15m_simple_200": TEACHER_SMA_PRESET, "also": "MSG.4632 pairs 15m 200, 1h 100, daily 50 (type not stated); MSG.7103 tells students not to spend effort on averages. Pass preset='AAL.L5.016.06' for his stated 15m simple 200; other frames and periods are yours to choose, with no default.", "note": "arithmetic mean of the last `period` closes ending at each candle"}})

    def op_rsi(self, params):
        f, p = self._frame(params), self._period(params)
        n = self._int(params, "n", 5, 1, 200)
        gap = self._need(f, p + 1)
        if gap:
            return self._answer("rsi", {"frame": f, "period": p}, "fact", gap)
        bars, closes = self.bars(f), self._closes(f)
        rows = [{"candle": self.cid(bars[i - 1], f), "rsi": round(_rsi(closes[:i], p), 4)} for i in range(max(p + 1, len(bars) - n + 1), len(bars) + 1)]
        return self._answer("rsi", {"frame": f, "period": p, "n": n}, "fact", {"values": table(rows),
                            "note": "simple-average RSI over the last `period` closes (practice.engine.rsi); the period is yours"})

    def op_divergence_inputs(self, params):
        f, p = self._frame(params), self._period(params)
        width, k = self._int(params, "width", 1, 1, 10), self._int(params, "n_pivots", 4, 1, 20)
        gap = self._need(f, p + 3)
        if gap:
            return self._answer("divergence_inputs", {"frame": f, "period": p}, "fact", gap)
        bars, closes, idx = self.bars(f), self._closes(f), self.index(f)
        piv = self._pivots(f, [width], None)
        out = {}
        for side in ("high", "low"):
            rows = []
            for pv in [x for x in piv if x["side"] == side][-k:]:
                i = idx[pv["candle"]]
                rows.append({"candle": pv["candle"], "price": pv["price"], "rsi": (round(_rsi(closes[:i + 1], p), 4) if i + 1 > p else None)})
            out[f"swing_{side}s"] = table(rows)
        return self._answer("divergence_inputs", {"frame": f, "period": p, "width": width, "n_pivots": k}, "fact",
                            {**out, "registry": "pattern.div_bear: higher price high with RSI high equal or lower; pattern.div_bull: lower price low with RSI low higher "
                                                "(COURSE_RULE_REGISTRY_V08, source_interpretation, not empirically validated)",
                             "note": "price and RSI at the swing candles. Divergence is not computed or judged here."})

    def op_fib(self, params):
        f = self._frame(params)
        hc, lc = str(params.get("high_candle", "")), str(params.get("low_candle", ""))
        idx, bars = self.index(f), self.bars(f)
        if hc not in idx or lc not in idx:
            raise ValueError("high_candle and low_candle must be closed candle ids at the cutoff")
        ratios = params.get("ratios", [0, 50, 61.8, 100])
        if not isinstance(ratios, list) or not ratios or not all(isinstance(r, (int, float)) and not isinstance(r, bool) and 0 <= r <= 200 for r in ratios):
            raise ValueError("ratios must be a list of numbers in [0, 200]")
        top, bottom = bars[idx[hc]]["h"], bars[idx[lc]]["l"]
        if not top > bottom:
            raise ValueError("the high candle's high must be above the low candle's low")
        levels = [{"ratio_pct": r, "price": round(top - (top - bottom) * r / 100.0, 6)} for r in ratios]
        return self._answer("fib", {"frame": f, "high_candle": hc, "low_candle": lc, "ratios": ratios}, "fact",
                            {"top": top, "bottom": bottom, "anchor_order": "high_candle first" if idx[hc] < idx[lc] else "low_candle first",
                             "levels": table(levels),
                             "note": "0 at the top and 100 at the bottom, 50 and 61.8 as taught (registry zone.fib, source_interpretation). Choosing the anchor swings is yours; "
                                     "no rule for it was given."})

    def op_patterns(self, params):
        f = self._frame(params)
        if f not in (5, 15, 60):
            return self._answer("patterns", {"frame": f}, "candidate", {"data_gap": "these detectors are session-bound and defined for intraday frames 5, 15 and 60 only", "kind": "function_limit"})
        gap = self._need(f, 3)
        if gap:
            return self._answer("patterns", {"frame": f}, "candidate", gap)
        n = self._int(params, "n", 80, 3, 500)
        from agent import candle as _c, same_session
        from methodology_v12 import engulf
        from reasoning import detect_candle_patterns, detect_false_breaks
        bars = self.bars(f)[-n:]
        found = []
        for a, b in zip(bars, bars[1:]):
            if same_session(a, b) and not (a.get("short_session_bar") or b.get("short_session_bar")):
                e = engulf(_c(a), _c(b))
                if e:
                    found.append({"frame": f, "previous_t": a["t"], "t": b["t"], "known_at": b["end"], **e})
        found += detect_candle_patterns(bars, f) + detect_false_breaks(bars, f)
        rows = [{"pattern": x["pattern"], "frame": FRAME_NAME[f], "first_candle": candle_id({"t": x["previous_t"]}, f), "completed_by": candle_id({"t": x["t"]}, f),
                 "known_after_ms": x["known_at"], "reference_price": x.get("reference"), "prior_level": x.get("prior_level"), "quality": x.get("quality"),
                 "course_rule": x.get("course_rule")} for x in sorted(found, key=lambda x: (x["known_at"], x["pattern"]))]
        return self._answer("patterns", {"frame": f, "n": n}, "candidate",
                            {"note": "completed shapes found by the project's earlier detectors (runtime.reasoning, methodology_v12); candidates, not signals; "
                                     "a shape is listed once its completing candle has closed", "patterns": table(rows), "rows_total": len(rows)})

    def op_shapes(self, params):
        from core import candle_shapes as CS
        f = self._frame(params)
        if f not in (5, 15, 60, 1440):
            return self._answer("shapes", {"frame": f}, "candidate", {"data_gap": "shapes are defined on the 5m, 15m, 60m and daily frames", "kind": "function_limit"})
        gap = self._need(f, 3)
        if gap:
            return self._answer("shapes", {"frame": f}, "candidate", gap)
        n = self._int(params, "n", 40, 1, 400)
        look = self._int(params, "lookahead", 3, 0, 20)
        prior_n = self._int(params, "prior_n", 5, 1, 100)
        pos_n = self._int(params, "position_n", 20, 2, 400)
        vlook = self._int(params, "volume_lookback", TEACHER_VIEW_VOLUME_LOOKBACK, 2, 400)
        offset, limit = self._int(params, "offset", 0, 0, 10 ** 6), self._int(params, "limit", 30, 1, 100)
        over = params.get("params") or {}
        if not isinstance(over, dict) or not all(k in CS.SHAPE_PARAMS and isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 for k, v in over.items()):
            raise ValueError(f"params must map {sorted(CS.SHAPE_PARAMS)} to non-negative numbers")
        want = params.get("kinds")
        allowed = list(CS.SPEC) + ["engulf_bull", "engulf_bear"]
        if want is not None and (not isinstance(want, list) or not all(k in allowed for k in want)):
            raise ValueError(f"kinds must be a list drawn from {allowed}")
        from agent import candle as _c, same_session
        from methodology_v12 import engulf
        bars = self.bars(f)
        idx = self.index(f)

        def consecutive(a, b):
            if f == 1440:
                return True
            return same_session(a, b) and not (a.get("short_session_bar") or b.get("short_session_bar"))

        last_px = (self.bars(15) or self.bars(5) or bars)[-1]["c"]
        piv = self._pivots(f, [1, 2, 3], 400)
        res = P.candidate_areas(bars, f, last_px, piv, lookback=min(400, len(bars)), max_distance_pct=10 ** 6, volume_lookback=10)
        areas = []
        for a in P.rows_of(res["areas"]):
            oi = idx.get(a["origin_candle"])
            if oi is not None:
                areas.append({"origin": a["origin_candle"], "origin_idx": oi, "low": a["low"], "high": a["high"], "side": a["candidate_side"]})
        rows = []
        start = max(1, len(bars) - n)
        for i in range(start, len(bars)):
            b, prev = bars[i], bars[i - 1]
            if b.get("short_session_bar"):
                continue
            ok_prev = consecutive(prev, b)
            g = CS.geometry(b, prev if ok_prev else None)
            found = CS.candidates(g, over)
            e = engulf(_c(prev), _c(b)) if ok_prev and not prev.get("short_session_bar") else None
            if e:
                found.append({"kind": e["pattern"], "basis": "methodology_v12.engulf (body or full-range engulfing of the previous candle with opposite colour)", "quality": e["quality"]})
            if want:
                found = [x for x in found if x["kind"] in want]
            if not found:
                continue
            fu = CS.follow_up(bars, i, consecutive, look)
            hit = [a for a in areas if a["origin_idx"] < i and a["low"] <= b["h"] and a["high"] >= b["l"]]
            buyer, seller = any(a["side"] == "buyer" for a in hit), any(a["side"] == "seller" for a in hit)
            before = bars[max(0, i - prior_n - 1)]["c"]
            window = bars[max(0, i - pos_n + 1):i + 1]
            wmax, wmin = max(x["h"] for x in window), min(x["l"] for x in window)
            shapes = []
            for x in found:
                k = x["kind"]
                if k in CS.SPEC:
                    comp = CS.completion(k, fu, buyer, seller)
                elif k == "engulf_bear":
                    ab = fu["first_close_above_high_idx"]
                    comp = {"state": "failed" if ab is not None else "pending_or_holding", "rule": "decision at its own close; if a later candle closes above its high the engulfing has failed (his pattern 8)",
                            "failing_close_idx": ab, "stop_reference_lowest_low_between": round(min(y["l"] for y in bars[i:ab + 1]), 6) if ab is not None else None}
                else:
                    comp = {"state": "complete_at_its_own_close", "rule": "an engulfing is complete at its own close; no later candle is needed (his pattern 7)"}
                for key in ("confirming_close_idx", "negating_close_idx", "failing_close_idx", "first_close_above_idx", "first_close_below_idx"):
                    if comp.get(key) is not None:
                        comp[key.replace("_idx", "")] = self.cid(bars[comp.pop(key)], f)
                shapes.append({**x, "completion": comp})
            rows.append({"candle": self.cid(b, f), "o": b["o"], "h": b["h"], "l": b["l"], "c": b["c"], "v": b["v"],
                         "geometry": {k: v for k, v in g.items() if v is not None and not k.startswith("_")},
                         "relations_true": [k for k, v in CS.relations(g).items() if v],
                         "shapes": shapes,
                         "context": {"change_over_prior_candles_pct": round((bars[i - 1]["c"] - before) / before * 100.0, 3) if before else None,
                                     "close_position_in_window": round((b["c"] - wmin) / (wmax - wmin), 4) if wmax > wmin else None,
                                     "inside_previous_range": bool(ok_prev and b["h"] <= prev["h"] and b["l"] >= prev["l"]),
                                     "volume": (lambda r: {"rank": r["rank"], "of": r["of"], "ratio_to_prior_max": r["ratio_to_prior_max"]} if r else None)(volume_rank(bars, i, vlook)),
                                     "areas_overlapped": [{"origin": a["origin"], "side": a["side"], "low": a["low"], "high": a["high"]} for a in hit][:4],
                                     "areas_overlapped_count": len(hit),
                                     "confirmed_pivot_widths": {"high": [w for w in (1, 2, 3) if i - w >= 0 and i + w < len(bars) and all(b["h"] > bars[j]["h"] for j in range(i - w, i + w + 1) if j != i)],
                                                                "low": [w for w in (1, 2, 3) if i - w >= 0 and i + w < len(bars) and all(b["l"] < bars[j]["l"] for j in range(i - w, i + w + 1) if j != i)]}},
                         "following": [{"candle": self.cid(bars[x["idx"]], f), "relation": x["relation"]} for x in fu["following"]],
                         "candles_after_in_session": fu["candles_after_in_session"]})
        rows.reverse()                                                    # newest first
        sel, pg = self._page(rows, offset, limit)
        kinds = {k: {"ar": v["ar"], "description": v["description"], "completion_rule": v["completion_rule"], "sources": v["sources"]} for k, v in CS.SPEC.items()}
        return self._answer("shapes", {"frame": f, "n": n, "lookahead": look, "prior_n": prior_n, "position_n": pos_n, "volume_lookback": vlook,
                                       "shape_params": {**CS.SHAPE_PARAMS, **over}, "kinds": want, "offset": offset, "limit": limit}, "candidate",
                            {"shape_params_label": CS.PARAM_LABEL, "note": "descriptions, completion rules and sources come from his text; numeric shape flags (basis engineering_candidate_not_methodologically_approved) "
                                                                      "are display parameters; a pending completion is not a failure; none of this is a signal",
                             "kind_definitions": kinds, "candles": sel, **pg})

    def op_swings(self, params):
        from core import swing_levels as SL
        f = self._frame(params)
        gap = self._need(f, 3)
        if gap:
            return self._answer("swings", {"frame": f}, "candidate", gap)
        widths = params.get("widths", P.PARAMS["pivot_widths"])
        if not isinstance(widths, list) or not widths or not all(isinstance(w, int) and not isinstance(w, bool) and 1 <= w <= 10 for w in widths):
            raise ValueError("widths must be a list of integers in [1, 10]")
        lookback = self._int(params, "lookback", 120, 3, 2000)
        per_side = self._int(params, "per_side", 6, 1, 50)
        bars = self.bars(f)
        body = SL.swing_levels(bars, lambda b: self.cid(b, f), widths, lookback, per_side)
        k1 = classify_structure(bars, self.cutoff)["state"]
        w1 = (body.get("width_1") or {}).get("d116_rule_state_on_last_80_bars", {}).get("state")
        return self._answer("swings", {"frame": f, "widths": widths, "lookback": lookback, "per_side": per_side}, "candidate",
                            {"note": "geometric swing points at each width with relations and evidence; which are structural or internal is not defined by the teacher and is not decided here; "
                                     "state per width re-applies the owner's D-116 text (approved for width 1 on daily and 60m only)",
                             "levels": body, "structure_op_state_width_1": k1, "width_1_state_agrees_with_structure_op": (w1 == k1) if w1 is not None else None})

    def op_weekly(self, params):
        n = self._int(params, "n", 12, 1, 100)
        gap = self._need(10080)
        if gap:
            return self._answer("weekly", {"n": n}, "fact", {**gap, "partial_current_week": self.partial_week})
        rows = [{"candle": self.cid(b, 10080), "o": b["o"], "h": b["h"], "l": b["l"], "c": b["c"], "v": b["v"], "days": b["days"]} for b in self.weeks[-n:]]
        part = None
        if self.partial_week:
            pw = self.partial_week
            part = {"first_day": pw["d0"], "days_so_far": pw["days"], "o": pw["o"], "h": pw["h"], "l": pw["l"], "c": pw["c"], "v": pw["v"], "status": "incomplete; not a closed weekly candle"}
        return self._answer("weekly", {"n": n}, "fact", {"weeks": table(rows), "rows_total": len(self.weeks), "rows_returned": len(rows),
                            "partial_current_week": part, "source": "completed daily candles grouped by ISO week (practice.engine.weekly_from_daily)"})

    # ----- observations.v1 -------------------------------------------------------
    def observations(self) -> Dict[str, Any]:
        if self._obs is None:
            self._obs = P.observe({f: self.frames[f] for f in (5, 15, 60, 1440)}, self.symbol, self.cutoff)
        return self._obs

    def sections(self) -> Dict[str, Dict[str, Any]]:
        """Every computed observation as a named whole section, so delivery can be all-or-nothing per section."""
        o = self.observations()
        out: Dict[str, Dict[str, Any]] = {}
        for f in (1440, 60, 15, 5):
            if self.bars(f) and len(self.bars(f)) >= 3:
                out[f"structure.{FRAME_NAME[f]}"] = {"kind": "operational_definition", "label": structure_label(f), "result": self.op_structure({"frame": f})["result"]}
        for f in (1440, 60, 15):
            if len(self.bars(f)) >= 10:
                sh = self.op_shapes({"frame": f, "n": 12, "limit": 12, "lookahead": 2})
                rows = []
                for c in sh["candles"]:
                    rows.append({"candle": c["candle"], "shapes": [{"kind": x["kind"], "basis": "candidate" if "engineering" in x["basis"] else "descriptor",
                                                                  "completion": x["completion"].get("state")} for x in c["shapes"]],
                                 "body_upper_lower_share": [c["geometry"].get("body_share"), c["geometry"].get("upper_wick_share"), c["geometry"].get("lower_wick_share")],
                                 "areas_overlapped": c["context"]["areas_overlapped_count"], "following": [x["relation"] for x in c["following"]]})
                out[f"shapes.{FRAME_NAME[f]}"] = {"kind": "candidate", "label": "numeric shape flags are engineering candidates, not from the teacher; completion rules and sources: ask op shapes",
                                                  "last_12_candles_with_a_shape": rows, "full_detail": "op shapes"}
        for f in (1440, 60):
            if len(self.bars(f)) >= 10:
                sw = self.op_swings({"frame": f, "per_side": 3})["levels"]
                comp = {}
                for wname, d in sw.items():
                    if not wname.startswith("width_"):
                        continue
                    comp[wname] = {"highs": [[x["candle"], x["price"], x.get("relation_to_previous_same_side"), x["still_unbroken_on_close"]] for x in d["highs"]],
                                   "lows": [[x["candle"], x["price"], x.get("relation_to_previous_same_side"), x["still_unbroken_on_close"]] for x in d["lows"]],
                                   "d116_state": d["d116_rule_state_on_last_80_bars"]["state"], "d116_status": "approved" if wname == "width_1" else "extension, no owner approval"}
                out[f"swings.{FRAME_NAME[f]}"] = {"kind": "candidate", "columns": ["candle", "price", "relation_to_previous_same_side", "unbroken_on_close"],
                                                  "label": "geometric swings at widths 1, 2, 3; none is called structural or internal; full evidence: op swings", "widths": comp}
        if len(self.bars(15)) >= 200:
            r = self.op_sma({"preset": TEACHER_SMA_PRESET["id"], "n": 5})
            last = self.bars(15)[-1]
            out["indicators.15m.sma200_simple"] = {"kind": "fact", "source": TEACHER_SMA_PRESET, "last_candle": self.cid(last, 15), "last_close": last["c"],
                                                   "values": r["values"], "meaning": "a measurement only; what a close above or below it means is not stated in the cited unit"}
        for name, tf in o["lower_timeframes"].items():
            out[f"lower.{name}.mother_sequences"] = tf["mother_sequences"]
            out[f"lower.{name}.candle_relations"] = tf["candle_relations"]
        for name, tf in o["higher_timeframes"].items():
            out[f"higher.{name}.swing_points"] = tf["swing_points"]
            out[f"higher.{name}.candidate_areas"] = tf["candidate_areas"]
        return out

    def op_observations(self, params):
        secs = self.sections()
        want = params.get("sections")
        if want is None:
            return self._answer("observations", {}, "fact", {"manifest": section_manifest(secs), "not_computed": P.NOT_COMPUTED, "parameters": P.PARAMS,
                                                              "how_to_get": "ask again with sections=[names]"})
        if not isinstance(want, list) or not all(isinstance(x, str) for x in want):
            raise ValueError("sections must be a list of section names")
        unknown = [x for x in want if x not in secs]
        return self._answer("observations", {"sections": want}, "fact", {"sections": {k: secs[k] for k in want if k in secs}, "unknown_sections": unknown})

    # ----- dispatch --------------------------------------------------------------
    def execute(self, requests: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        out = []
        for r in requests:
            op = str(r.get("op", ""))
            params = {k: v for k, v in r.items() if k != "op"}
            try:
                if op not in OPS:
                    raise ValueError(f"unknown op {op!r}")
                miss = [k for k in REQUIRED.get(op, []) if k not in params and not (op == "sma" and params.get("preset") == TEACHER_SMA_PRESET["id"])]
                if miss:
                    raise ValueError(f"missing required parameter(s): {miss}")
                res = getattr(self, f"op_{op}")(params)
            except (ValueError, KeyError, TypeError) as e:
                res = {"op": op, "ok": False, "error": str(e), "params": params}
            out.append({"request": r, "results": [res]})
        return out


def token_len(obj: Any, token_fn: Callable[[str], int]) -> int:
    return token_fn(json.dumps(obj, ensure_ascii=False, separators=(",", ":")))


def section_manifest(sections: Dict[str, Dict[str, Any]], token_fn: Optional[Callable[[str], int]] = None) -> List[Dict[str, Any]]:
    tf = token_fn or (lambda s: len(s) // 2)
    rows = []
    for name, sec in sections.items():
        body = sec.get("rows") or (sec.get("sequences") or {}).get("rows") or (sec.get("areas") or {}).get("rows") or (sec.get("points") or {}).get("rows") or []
        rows.append({"name": name, "kind": sec.get("kind"), "rows": len(body), "tokens": token_len(sec, tf)})
    return rows


class RealFiveMinute:
    """Adds the vendor's own 5-minute bars (5m.json) to a CausalSymbolData-style source. Nothing is synthesised: the 5-minute frame is
    only ever the real 5-minute rows, never built from larger frames, and the other frames are passed through unchanged."""

    def __init__(self, data, raw_5m):
        from core.deterministic_engine import normalize_rth_bars
        import bisect
        self._data, self._bisect = data, bisect
        self.bars_5m = normalize_rth_bars(raw_5m, 5) if raw_5m else []
        self.ends_5m = [b["end"] for b in self.bars_5m]

    def __getattr__(self, name):
        return getattr(self._data, name)

    def causal_frames(self, cutoff_ms: int):
        fr = dict(self._data.causal_frames(cutoff_ms))
        fr[5] = self.bars_5m[:self._bisect.bisect_right(self.ends_5m, cutoff_ms)]
        return fr


def load_developed_market(data_root, symbol: str, ltf_frame: int = 15):
    """The standard market source for the developed (perception) path: the V1 causal data (15m, 60m aggregated, daily) PLUS the vendor's own
    5-minute rows when `5m.json` exists. A missing 5m file gives no 5m frame (never a synthetic one); the data_gaps the model sees say so."""
    import json as _json
    from pathlib import Path as _Path
    import sys as _sys
    _sd = str(_Path(__file__).resolve().parents[1] / "scripts")
    if _sd not in _sys.path:
        _sys.path.insert(0, _sd)
    from v1_paper_trader import CausalSymbolData, load_symbol_dataset
    raw = load_symbol_dataset(_Path(data_root), symbol, ltf_frame=ltf_frame)
    base = CausalSymbolData(symbol, raw[f"{ltf_frame}m"], raw["15m"], raw["daily"], ltf_frame=ltf_frame)
    fp = _Path(data_root) / symbol / "5m.json"
    five = _json.loads(fp.read_text(encoding="utf-8")).get("bars", []) if fp.exists() else []
    return RealFiveMinute(base, five) if five else base


TEACHER_SMA_PRESET = {"id": "AAL.L5.016.06", "frame": 15, "period": 200, "type": "simple",
                      "authority": "AA_ORIGINAL lesson 5 transcript: while setting up his screens he says to add a simple 200 average to the 15-minute screen ('ربع ساعة ... وأضيف متوسط مئتين، بسيط'); the unit states a chart setting, not what to conclude from it"}


SECTION_PRIORITY = ["structure.1d", "structure.60m", "structure.15m", "structure.5m", "shapes.15m", "shapes.60m", "shapes.1d", "swings.1d", "swings.60m", "lower.15m.mother_sequences", "higher.1d.swing_points",
                    "higher.1d.candidate_areas", "higher.60m.swing_points", "higher.60m.candidate_areas", "indicators.15m.sma200_simple", "lower.15m.candle_relations",
                    "lower.5m.mother_sequences", "lower.5m.candle_relations"]


def pack_observations(view: MarketView, budget_tokens: int, token_fn: Callable[[str], int], with_ops_hint: bool = False) -> Dict[str, Any]:
    """Whole sections, in priority order, that fit `budget_tokens`; the manifest of ALL sections is always included, with each
    section marked delivered or omitted and why. Never truncates a section."""
    secs = view.sections()
    order = [n for n in SECTION_PRIORITY if n in secs] + [n for n in secs if n not in SECTION_PRIORITY]
    full_hash = digest({"schema": P.SCHEMA, "symbol": view.symbol, "cutoff_ms": view.cutoff, "sections": secs})
    man = {m["name"]: m for m in section_manifest(secs, token_fn)}
    head = {"schema": P.SCHEMA, "symbol": view.symbol, "cutoff_et": f"{datetime.fromtimestamp(view.cutoff / 1000.0, ET):%Y-%m-%d %H:%M}",
            "candle_id_format": "timeframe:candle start time, US Eastern", "not_computed": P.NOT_COMPUTED, "full_observation_sha256": full_hash[:16]}
    delivered, used = {}, 0
    manifest_cost = 0
    mrow = lambda n: {"name": n, "rows": man[n]["rows"], "tokens": man[n]["tokens"], "delivered": n in delivered}
    for _ in range(2):  # manifest size depends on delivered flags; settle in two passes
        rows = [mrow(n) for n in order]
        manifest_cost = token_len({**head, "section_manifest": rows}, token_fn)
        delivered, used = {}, manifest_cost
        for n in order:
            c = man[n]["tokens"]
            if used + c <= budget_tokens:
                delivered[n] = secs[n]
                used += c
    rows = [mrow(n) for n in order]
    omitted = [n for n in order if n not in delivered]
    block = {**head, "section_manifest": rows, "sections": delivered}
    if omitted:
        block["omitted_reason"] = "delivered:false sections did not fit the input-token bound"
        block["omitted_sections_how_to_get"] = ("ask with the observations op and sections=[names] in a market request" if with_ops_hint
                                                else "not available in this request; the bound is the limit, not the data")
    return {"block": block, "delivered": list(delivered), "omitted": omitted, "tokens": token_len(block, token_fn),
            "full_tokens": sum(m["tokens"] for m in man.values()), "full_sha256": full_hash}

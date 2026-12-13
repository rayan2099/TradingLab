"""On-demand tools for the agent at one decision cutoff. All reads are causal (bars with end <= cutoff only). A tool answer larger than the
configured result budget is REFUSED with its true size and a hint; it is never silently shortened. Every returned candle id and knowledge unit
is registered in the Episode, the only ground for later evidence and citation checks."""
from __future__ import annotations

import json
import statistics
from pathlib import Path
from typing import Any, Dict, List, Optional

from atie.contract import Episode
from core.ai_decision_provider import estimate_tokens
from core.knowledge_loop import KnowledgeTools
from core.market_tools import OPS, MarketView

TOOL_MENU = {
    "market": {"call": {"tool": "market", "symbol": "AAPL", "op": "<op>", "...": "op parameters"}, "ops": {k: v["what"] for k, v in OPS.items()},
               "note": "same causal data for every symbol; frames 5, 15, 60, 1440, 10080; an answer over the size cap is refused with its size, page with n/offset/limit"},
    "knowledge": {"call": {"tool": "knowledge", "op": "search|fetch|provenance", "query": "...", "rule_ids": ["optional rule ids from the rules tool"], "unit_id": "..."},
                  "note": "a search answers first with Abu Abdullah's own verbatim words (answer_role teacher_verbatim, mostly Arabic), then project compilations; naming rule_ids adds that rule's Arabic and English terms to your query, so an English question can reach his Arabic words. Cite what you use by unit_id (optional [start,end] character span); the host renders the exact passage"},
    "area_history": {"call": {"tool": "area_history", "symbol": "AAPL", "frame": 1440, "origin": "1d:2025-12-09", "offset": 0, "limit": 30},
                     "note": "time-ordered facts for one origin-candle area from `areas`: closes relative to its range, departure, re-entries after a close outside; no verdict"},
    "events": {"call": {"tool": "events", "symbol": "optional", "kind": "optional", "scope": "queue|history|log", "state": "optional: actionable|superseded|invalidated|historical", "offset": 0, "limit": 10},
               "note": "queue = fresh events the batch could not show; history = events that left the queue (superseded, invalidated, expired, evicted) with exact reasons; log = generic area crossings and touches kept as observations. Neutral measurements, not signals"},
    "rules": {"call": {"tool": "rules"}, "note": "every supported buy zone and bullish pattern (none preferred), what each must show, its teacher unit ids, and what else must be assessed for an ENTER"},
    "portfolio": {"call": {"tool": "portfolio"}, "note": "equity, cash, drawdown, open positions with stops and targets, pending orders, limits"},
    "journal": {"call": {"tool": "journal", "op": "recent|get", "n": 2, "offset": 0, "tick": "for get", "fields": ["optional"]}, "note": "your earlier decisions exactly as recorded (summary, notes, uncertainty, checked claims); get returns one review by its tick"},
}


DEFAULT_SHAPES_LIMIT = 5


def suggested_limit(r: Dict[str, Any], tokens: int, cap: int) -> int:
    """Rows to ask for so the same request fits the result cap, from the observed size of this answer (rows echo `limit`)."""
    cur = r.get("limit") if isinstance(r.get("limit"), int) and r.get("limit") > 0 else (DEFAULT_SHAPES_LIMIT if r.get("op") == "shapes" else 30)
    return max(1, int(cur * cap * 0.8 / max(tokens, 1)))


_CANDIDATES: Dict[Any, Dict[str, Any]] = {}


def his_words_candidates(library, rule_id: str, k: int = 2, preview: int = 110) -> List[Dict[str, Any]]:
    """Up to k of Abu Abdullah's own verbatim units that the library's bilingual terms for this rule retrieve. A retrieval result, NOT a verified
    statement that the passage supports the rule: the agent fetches the unit and judges. Only AA_ORIGINAL units are offered."""
    from core.knowledge_library import AA_ORIGINAL
    key = (id(library), rule_id)
    if key not in _CANDIDATES:
        try:
            hits = library.search(" ".join(library.expansions.get(rule_id, [])[:3]) or rule_id, k=k, authorities=(AA_ORIGINAL,), concept_ids=[rule_id])
            _CANDIDATES[key] = [{"unit_id": i, "preview": library.units[i]["text"][:preview]} for i, _ in hits]
        except Exception:
            _CANDIDATES[key] = []
    return _CANDIDATES[key]


class ToolHost:
    def __init__(self, data, library, journal, portfolio_view, cfg, cutoff_ms: int, episode: Episode, monitor=None):
        self.data, self.cfg, self.cutoff, self.ep = data, cfg, int(cutoff_ms), episode
        self.kt = KnowledgeTools(library, max_requests_per_round=10 ** 6, original_first=True) if library is not None else None
        self.journal, self.portfolio_view = journal, portfolio_view
        self._views: Dict[str, MarketView] = {}
        self.requests_made = 0
        self.symbols_requested: set = set()
        self.monitor = monitor
        self.request_log: List[Dict[str, Any]] = []        # what was asked this tick and what came back (counts only, no content): the basis for measuring investigation, never a gate
        self._attachments: List[Dict[str, str]] = []       # GTC-001: PNG chart attachments produced this tick, forwarded to a multimodal model via take_attachments()

    def _view(self, symbol: str) -> MarketView:
        if symbol not in self.data.symbols:
            raise ValueError(f"unknown symbol {symbol!r}; the universe is the one in the brief")
        if symbol not in self._views:
            self._views[symbol] = MarketView(self.data.frames_at(symbol, self.cutoff), symbol, self.cutoff)
        return self._views[symbol]

    def take_attachments(self) -> List[Dict[str, str]]:
        """Return and clear this tick's PNG chart attachments (paths/URIs only, no bytes) for a multimodal model."""
        out, self._attachments = self._attachments, []
        return out

    def _one(self, r: Dict[str, Any]) -> Dict[str, Any]:
        tool = r.get("tool")
        if tool == "events":
            if self.monitor is None:
                return {"ok": False, "error": "no event monitor in this run"}
            lim, off = r.get("limit", 10), r.get("offset", 0)
            if not all(isinstance(x, int) and not isinstance(x, bool) for x in (lim, off)) or not (1 <= lim <= 15) or off < 0:
                raise ValueError("limit must be an integer in [1, 15] and offset an integer >= 0")
            return self.monitor.browse(self.cutoff, r.get("symbol"), r.get("kind"), off, lim, str(r.get("scope", "queue")), r.get("state"))
        if tool == "area_history":
            from atie.area_history import area_history
            sym = str(r.get("symbol"))
            self.symbols_requested.add(sym)
            frame = r.get("frame")
            if frame not in (15, 60, 1440, 10080):
                raise ValueError("frame must be 15, 60, 1440 or 10080")
            lim, off = r.get("limit", 30), r.get("offset", 0)
            if not all(isinstance(x, int) and not isinstance(x, bool) for x in (lim, off)) or not (1 <= lim <= 100) or off < 0:
                raise ValueError("limit must be an integer in [1, 100] and offset an integer >= 0")
            return {"ok": True, **area_history(self._view(sym).bars(frame), frame, str(r.get("origin")), off, lim)}
        if tool == "market":
            self.symbols_requested.add(str(r.get("symbol")))
            params = {k: v for k, v in r.items() if k not in ("tool", "symbol")}
            if params.get("op") == "chart":
                if not self.cfg.multimodal_charts:
                    return {"ok": False, "error": "multimodal charts are disabled in this run"}
                from atie.chart_render import render_png
                sym = str(r.get("symbol"))
                view = self._view(sym)
                out = render_png({f: view.bars(f) for f in (10080, 1440, 60, 15)}, self.cutoff, str(Path(self.journal.path).parent / "charts"), title=sym)
                if not out:
                    return {"ok": False, "error": "no chart could be drawn; use the text tools"}
                self._attachments.append(out)
                return {"ok": True, "chart": out["name"], "note": "attached as an image for the rest of this review"}      # the local path stays on this machine
            if params.get("op") == "shapes" and "limit" not in params:
                params["limit"] = DEFAULT_SHAPES_LIMIT                 # bounded by default: a full 30-row page is 11-13K tokens (ATIE-001-LIVE-001)
            return self._view(str(r.get("symbol"))).execute([params])[0]["results"][0]
        if tool == "experience":
            if not self.cfg.experience_retrieval:
                return {"ok": False, "error": "experience retrieval is disabled in this run"}
            from core.experience_store import ExperienceStore
            store = ExperienceStore(str(Path(self.journal.path).parent / "experience.jsonl"))
            hits = store.retrieve_reviewed(str(r.get("term", "")), max_cutoff_ms=self.cutoff)
            return {"ok": True, "results": hits[: int(r.get("limit", 5))]}
        if tool == "knowledge":
            if self.kt is None:
                return {"ok": False, "error": "knowledge library not loaded in this run"}
            out = self.kt.execute([{k: v for k, v in r.items() if k != "tool"}])
            return {"ok": True, "results": out[0]["results"]}
        if tool == "rules":
            from atie.contract import MANDATORY_FOR_ENTER, RULE_ROLE_REGISTRY
            from atie.methodology import BULL_PATTERNS, BUYER_ZONES, ENGINEERING_BY_ID, SUPPORT_ONLY
            def row(rid, shows, sources):
                v = RULE_ROLE_REGISTRY.get(rid) or {}
                extra = {"engineering_reading": ENGINEERING_BY_ID[rid]} if rid in ENGINEERING_BY_ID else {}
                return {"rule_id": rid, "term_ar": v.get("term"), "must_show": shows, "teacher_units": list(sources), **extra}
            fixed = [{"rule_id": rid, "role": v["role"], "statuses": sorted(v["allowed_statuses"]), "question": v["question"], "authority": v["authority"]}
                     for rid, v in sorted(RULE_ROLE_REGISTRY.items()) if rid in MANDATORY_FOR_ENTER or rid in ("zone.prior_high", "volume.below", "method.entry")]
            return {"ok": True, "choose_one_buy_zone": [row(r, w, src) for r, (src, w) in BUYER_ZONES.items()], "choose_one_bullish_pattern": [row(r, w, src) for r, (src, w) in BULL_PATTERNS.items()],
                    "supporting_only": sorted(SUPPORT_ONLY), "always_assessed_or_disqualifying": fixed, "note": "no zone or pattern is preferred; list the one you chose as MET or OBSERVED. Read his words by unit_id with the knowledge tool",
                    "authority": "must_show and teacher_units come from the teacher; engineering_reading is the project's own number or shape, not his; 2R, 3% stop, downtrend refusal and risk limits are owner rules",
                    "search_his_words_with": {"tool": "knowledge", "op": "search", "rule_ids": ["<rule_id>"]}}
        if tool == "portfolio":
            return {"ok": True, **self.portfolio_view()}
        if tool == "journal":
            rows = self.journal.recent("decision", 10 ** 9)
            fields = r.get("fields")
            if fields is not None and not (isinstance(fields, list) and all(isinstance(x, str) for x in fields)):
                raise ValueError("fields must be a list of names")
            pick = (lambda d: {k: v for k, v in d.items() if k == "tick" or k in fields}) if fields else (lambda d: d)
            if r.get("op") == "get":
                found = [pick(d) for d in rows if d.get("tick") == r.get("tick")]
                if not found:
                    return {"ok": False, "error": f"no decision recorded for tick {r.get('tick')!r}", "recorded_ticks": [d.get("tick") for d in rows[-12:]]}
                return {"ok": True, "entries": found}
            n, offset = max(1, min(20, int(r.get("n", 5)))), max(0, int(r.get("offset", 0)))
            end = max(0, len(rows) - offset)
            return {"ok": True, "recent": [pick(d) for d in rows[max(0, end - n):end]], "offset": offset, "total": len(rows)}
        return {"ok": False, "error": f"unknown tool {tool!r}; tools: {sorted(TOOL_MENU)}"}

    def run(self, requests: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        out = []
        for i, r in enumerate(requests):
            if i >= self.cfg.max_requests_per_round:
                out.append({"request": r, "result": {"ok": False, "not_executed": f"over the {self.cfg.max_requests_per_round}-request round limit; ask again"}})
                continue
            self.requests_made += 1
            try:
                res = self._one(r) if isinstance(r, dict) else {"ok": False, "error": "request must be an object"}
            except (ValueError, KeyError, TypeError) as e:
                res = {"ok": False, "error": str(e)}
            tokens = estimate_tokens(json.dumps(res, ensure_ascii=False))
            if tokens > self.cfg.max_result_tokens:
                res = {"ok": False, "refused": "result_too_large", "tokens": tokens, "cap": self.cfg.max_result_tokens,
                       "hint": "ask for less: smaller n or limit, a narrower op, or page with offset. Nothing was cut; the data exists."}
                if isinstance(r, dict) and r.get("tool") == "market":
                    res["suggested_limit"] = suggested_limit(r, tokens, self.cfg.max_result_tokens)
            elif isinstance(r, dict) and res.get("ok", True) is not False:   # only what the model was actually shown becomes citable
                if r.get("tool") == "events":
                    self.ep.absorb(res.get("events", []), kind="events")
                self.ep.absorb(res, kind="knowledge" if r.get("tool") == "knowledge" else "market", symbol=str(r.get("symbol")) if r.get("tool") in ("market", "area_history") else None)
            if isinstance(r, dict):
                self.request_log.append({"tool": r.get("tool"), "op": r.get("op"), "symbol": r.get("symbol"), "frame": r.get("frame"), "ok": res.get("ok", True) is not False,
                                         "refused": res.get("refused"), "tokens": tokens})
            out.append({"request": r, "result": res})
        return out


def universe_overview(data, cutoff_ms: int, held: set, limit: int) -> List[Dict[str, Any]]:
    """One neutral row per symbol, alphabetical: no ranking, no selection, no opportunity score. The agent decides where to look."""
    rows = []
    for s in sorted(data.symbols)[:limit]:
        f = data.frames_at(s, cutoff_ms)
        m15, d = f.get(15, []), f.get(1440, [])
        if not m15 or len(d) < 6:
            rows.append({"symbol": s, "data": "insufficient closed bars"}); continue
        last = m15[-1]["c"]
        prev_close = d[-1]["c"] if d[-1]["et_date"] != m15[-1]["et_date"] else d[-2]["c"]
        base = d[-21:-1] if len(d) > 21 else d[:-1]
        vols = [x["v"] for x in base] or [1]
        today_v = sum(b["v"] for b in m15 if b["et_date"] == m15[-1]["et_date"])
        hi20, lo20 = max(x["h"] for x in base), min(x["l"] for x in base)
        rows.append({"symbol": s, "last": round(last, 4), "chg_vs_prev_close_pct": round((last / prev_close - 1) * 100, 2),
                     "chg_5d_pct": round((last / d[-6]["c"] - 1) * 100, 2), "above_20d_high_pct": round((last / hi20 - 1) * 100, 2),
                     "above_20d_low_pct": round((last / lo20 - 1) * 100, 2), "day_volume_vs_median_20d": round(today_v / (statistics.median(vols) or 1), 2),
                     "held": s in held})
    return rows

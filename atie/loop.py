"""ATIE-001 continuous autonomous paper-trading loop (offline-verifiable, model-agnostic).

observe -> discover -> hypothesise -> retrieve knowledge -> investigate -> evaluate -> decide -> verify risk -> paper execute -> monitor
-> manage/exit -> record outcome -> continue. One chronological clock; the model decides what to look at; the host computes, enforces,
fills and records. No reference answers, no preselected cases, no human step in the loop (`human_interventions` is a counter that this
module never increments because no code path can)."""
from __future__ import annotations

import copy
import json
import statistics
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from atie import contract as C
from atie import report as RPT
from atie.config import ATIEConfig, validate_config
from atie.journal import Journal
from atie.models import IMAGE_TOKENS, BudgetBreach, BudgetedModel, estimate_messages_tokens
from atie.economics import reward_to_risk
from atie.monitor import Monitor, NOTE as EVENT_NOTE
from atie import context as CTX
from atie import brief_memory as BM
from atie import investigation as INV
from atie import methodology as METH
from core import perception as PERC
import base64
import hashlib
from atie.replay import ET, PortfolioGuard, RealisticAccount, ReplayData, can_decide, is_tick, iso_et
from atie.tools import TOOL_MENU, ToolHost, universe_overview
from core.ai_decision_provider import estimate_tokens
from paper import RiskLimitError
from ptdp import Gate, PTDPError, ReportStore

RAW_REPLY_CAP = 20000          # a reply is journaled whole up to this size (its sha256 and true length are always kept)


SYSTEM = """You are an autonomous trading analyst operating a PAPER portfolio (no real money) on US stocks with Abu Abdullah's methodology (zones, volume, candles, patterns). You decide what to look at. Nothing here tells you which symbol or setup to choose.
Reply with ONE JSON object and nothing else, in one of two forms.
A) Ask for information: {"requests":[{"tool":"market","symbol":"AAPL","op":"structure","frame":60}, {"tool":"knowledge","op":"search","query":"..."}, {"tool":"portfolio"}, {"tool":"journal","op":"recent","n":5}]}
B) Decide for this tick: {"summary":"what you understand now","focus":["SYMBOLS you looked at"],"entries":[...],"manage":[...],"uncertainty":{"kind":"NONE|MISSING_EVIDENCE|UNRESOLVED_CONFLICT|CONFIRMED_NEGATIVE","missing":["what you could not establish"]},"notes_for_next_tick":"what to remember","observations":[{"symbol":"NVDA","frame":1440,"kind":"structure_state","value":"ESTABLISHED_UP","status":"confirmed|hypothesis|unresolved","source":"tool|event|brief|memory|inference","source_ref":"event id if source is event","evidence":["only to challenge a structure reading: the closed candle ids you read it from"]}]}
Observations (optional, recommended for every structural or numerical statement a decision rests on): one per symbol and frame, never grouped. "confirmed" = measured this tick (a tool answer, an event or the brief's symbol_context); a memory or an inference is at most a hypothesis. kind candle_value takes candle (id) and field o|h|l|c|v. The host compares confirmed values with its own measurement and rejects an event attributed to the wrong symbol; contradictions come back in the next brief. The brief's symbol_context is measured for EVERY symbol at this cutoff: use it rather than memory, but it is one engineering reading (D-116), not the teacher's, and you may dispute it. Your notes are not evidence. If you declare MISSING_EVIDENCE while tool rounds remain, investigate first.
entries (at most one per tick, long only): {"symbol","entry","stop","target","hypothesis","evidence_ids":["candle ids you were shown"],"knowledge_refs":[{"unit_id":"...","span":[start,end]?,"claim":"what it supports"}],"rule_assessments":[{"rule_id":"...","status":"..."}],"pretrade":{...}}
pretrade (Arabic narrative written by you, every analytical claim yours): trend_ar; zone{rule_id,frame:5|15|60|1440|10080,origin:["candle ids on that frame"],lo,hi,ratio (Fibonacci only),type_ar,state:"بكر|مختبرة|ملغاة",state_evidence_ar,why_ar}; seller_zone?{lo,hi,type_ar}; trigger{rule_id,tf:5|15|60,at:"id of the closed candle that completes the pattern, e.g. 15m:2025-06-02T14:45, copied from a tool answer",level:"the pattern's line",candles:["key candle first (mother, selling, buying, volume, pin, doji, engulfed or earlier low), then the rest"],pattern_low:"lowest point from the key candle to the completing one",detail_ar,relation_ar,volume_ar?}; golden_rule{kind:"positive|negation",factor_ar,how_ar}; opposing[{factor_ar,kind,blocking,why_not_blocking_ar}]; stop_reason_ar; target_rationale_ar; scenarios{positive_ar,negative_ar,neutral_ar}; reasons_ar[]; invalidate_if_ar.
Method: YOU find and choose the buy zone and the bullish pattern. Tool "rules" lists every supported zone and pattern, what each must show and the teacher units behind it; none is preferred or exclusive. The host checks only that the candles, prices and order of events you cite are real; it does not choose or grade a zone. Tool answers (areas, structure, swings, shapes) are candidate readings, not authority. A zone sits on the pattern's frame or a higher one. The stop is at or below pattern_low (his stop is that point). 5m candles exist only where the data has them.
Qualification and execution are separate: a sound setup can still be refused by the owner's execution rules below. Refusals say who they come from: [teacher] his stated requirement; [engineering reading] the project's own number or shape, not his, kept for independent review; [evidence] what you cited does not match the data; OWNER_ an owner rule.
manage: [{"position_id":1,"action":"HOLD|EXIT|TIGHTEN_STOP","new_stop":..,"reason":".."}]  (a stop can only be raised).
Facts: you cite candle ids and knowledge unit_ids that you were actually shown; the host renders quotes, assigns rule roles and statuses vocab, sizes the order and checks risk. Unknown ids are refused, never repaired. If evidence is missing, say so in uncertainty and ask for it with requests, then revise. Not trading is a valid decision. Orders fill at the next 15-minute bar open; stops may gap. Limits (host-enforced): 1% risk per trade, stop within 3% of entry, at most 3 positions, 5% drawdown halt, long only, no leverage, and gross reward-to-risk (target-entry)/(entry-stop) of at least 2.0 (owner economic policy, mechanical; the target must rest on market evidence you cite in pretrade.target_evidence {kind:candle_high|area_low|area_high,frame,ref:candle or area-origin id you were shown,price} and must not exceed that level, the host verifies it and never moves the target; the seller-zone clearance judgement stays separate and yours). Also refused: an established downtrend on 60m or daily by the D-116 measurement (owner restriction, not the teacher's rule), and a seller_zone you yourself state within 2R while marking zone.seller ABSENT.
rule_assessments must include method.stop, zone.downtrend, zone.seller and the zone and pattern ids you chose (MET or OBSERVED; DISQUALIFIERs ABSENT); an omitted one blocks the entry, the host never fills one in. knowledge_refs are optional.
Rule statuses by role: REQUIREMENT MET|NOT_MET|INSUFFICIENT; DISQUALIFIER PRESENT|ABSENT|INSUFFICIENT; OBSERVATION OBSERVED|NOT_OBSERVED|INSUFFICIENT|NA.
Events: the brief may carry `events`, neutral measurements made by a host monitor that watches every symbol at every completed 15m bar. They are not signals and say nothing about whether a trade is valid; you may ignore them, look into them, or look elsewhere. A brief of kind "event_wake" is an extra, bounded look between the hourly reviews: decide as at any tick (not trading is valid) and keep tool rounds few."""


@dataclass
class TickOutcome:
    tick_ms: int
    kind: str
    calls: int = 0
    tool_rounds: int = 0
    recovered_format: bool = False
    notes: List[str] = field(default_factory=list)
    tool_requests: List[Dict[str, Any]] = field(default_factory=list)      # what was asked this tick and whether it answered (counts only); journaled so investigation can be measured


class Examination:
    def __init__(self, cfg: ATIEConfig, data: ReplayData, library, model, out_dir: Path, gate: Gate, *, max_ticks: Optional[int] = None):
        validate_config(cfg)
        self.cfg, self.data, self.library, self.model, self.gate = cfg, data, library, model, gate
        self.out = Path(out_dir)
        self.out.mkdir(parents=True, exist_ok=True)
        self.journal = Journal(self.out / "journal.jsonl")
        from core.experience_store import ExperienceStore  # TL-KI-002: continuous experiential learning
        self.experience = ExperienceStore(self.out / "experience.jsonl")
        self._last_experience_id = None
        self._images: List[Dict[str, str]] = []
        self._pid_experience: Dict[str, str] = {}
        self._symbol_experience: Dict[str, str] = {}
        p = cfg.portfolio
        self.account = RealisticAccount(p.initial_capital_usd, fee_rate=p.costs["commission_pct"], slippage=p.costs["slippage_pct"], risk_per_trade=p.risk_per_trade,
                                        hard_drawdown=p.hard_drawdown, max_stop=p.max_stop_pct)
        self.guard = PortfolioGuard(p)
        self.prices: Dict[str, float] = {}
        self.pending_entries: Dict[str, Dict[str, Any]] = {}
        self._tick_claims: List[Dict[str, Any]] = []
        self.last_claim_check: List[Dict[str, Any]] = []
        self.prev_struct: Optional[Dict[str, Dict[str, str]]] = None
        self.pending_exits: Dict[int, Dict[str, Any]] = {}
        self.equity_curve: List[Dict[str, Any]] = []
        self.ticks: List[TickOutcome] = []
        self.stats = Counter()
        self.halt_reason: Optional[str] = None
        self.max_ticks = max_ticks
        self.human_interventions = 0
        self.planned_ticks = 0
        self.consecutive_transport = 0
        self.halted_at: Optional[int] = None
        self._closed_seen = 0
        self.citations: List[Dict[str, Any]] = []
        mc = cfg.monitor
        self.monitor: Optional[Monitor] = Monitor(data, mc.queue_max, mc.freshness_minutes * 60_000, mc.wake_kinds, mc.log_only_kinds) if mc.enabled else None
        self.last_call_ms: Optional[int] = None
        self.wakes_by_day: Counter = Counter()
        self.wake_calls = 0
        self.wake_usd = 0.0
        self._tools: Optional[ToolHost] = None
        self._tick_flags: Dict[str, Any] = {}
        self.proposal_seq = 0
        self._tick_challenges: List[Dict[str, Any]] = []
        self._review_proposals: List[Dict[str, Any]] = []
        self.invalidation: Dict[str, float] = {}
        self._delivered_now: List[Dict[str, Any]] = []
        self.monitor_report: Optional[Dict[str, Any]] = None

    # ------------------------------------------------------------------ views
    def portfolio_view(self) -> Dict[str, Any]:
        eq = self.account.equity(self.prices)
        return {"equity": round(eq, 2), "cash": round(self.account.cash, 2), "drawdown_from_peak": round(self.account.drawdown(self.prices), 4), "halted": self.account.halted,
                "positions": [{"position_id": p["id"], "symbol": p["symbol"], "qty": round(p["qty"], 4), "entry_fill": round(p["entry_fill"], 4), "stop": p["stop"], "target": p["target"],
                               "last": self.prices.get(p["symbol"]), "unrealized": round(p["qty"] * (self.prices.get(p["symbol"], p["entry_fill"]) - p["entry_fill"]), 2)} for p in self.account.positions.values()],
                "pending_orders": [{"symbol": s, "entry": v["entry"], "stop": v["stop"], "target": v["target"]} for s, v in self.pending_entries.items()],
                "closed_trades": len(self.account.closed_trades),
                "limits": {"risk_per_trade": self.cfg.portfolio.risk_per_trade, "max_open_positions": self.cfg.portfolio.max_open_positions, "hard_drawdown": self.cfg.portfolio.hard_drawdown, "max_stop_pct": self.cfg.portfolio.max_stop_pct}}

    def tool_round_cap(self, n: int) -> int:
        """Budget pacing, disclosed to the agent in the brief: spread the authorized call allowance over the planned ticks (10% held back for repairs) so the
        examination reaches its last tick instead of spending everything early. Offline (unpaid) runs are not paced."""
        cx, rem = self.cfg.context, getattr(self.model, "remaining_calls", lambda: None)()
        if rem is None or not self.planned_ticks:
            return cx.max_tool_rounds
        rem_ticks = max(1, self.planned_ticks - (n - 1))
        allowed = max(2, int(rem * 0.9 // rem_ticks))
        return max(0, min(cx.max_tool_rounds, allowed - 1))

    def brief(self, t: int, rounds: Optional[int] = None, events: Optional[List[Dict[str, Any]]] = None, wake: bool = False) -> str:
        held = {p["symbol"] for p in self.account.positions.values()} | set(self.pending_entries)
        cx = self.cfg.context
        decisions = self.journal.recent("decision", cx.memory_decisions)
        omissions = None
        if cx.compact_brief:
            mem, omissions = BM.memory_view(decisions, data=self.data, cutoff_ms=t, already_reported=self.last_claim_check)
        else:
            mem = []
            for d in decisions:
                row = {"tick": d.get("tick"), "summary": d.get("summary"), "notes": d.get("notes")}
                cl = [c for c in (d.get("observations_checked") or []) if c.get("kind") == "structure_state"][:12]
                if cl:
                    row["claims_restated_with_the_current_host_value"] = CTX.restate_claims(cl, data=self.data, cutoff_ms=t)
                mem.append(row)
        sc = CTX.structure_context(self.data, t, self.prev_struct)
        self.prev_struct = {s_: {k: v for k, v in row.items() if k in ("60m", "1d")} for s_, row in sc.items()}
        b = {"tick_et": iso_et(t), "portfolio": self.portfolio_view(), "memory": mem,
             "universe_overview": {"selection_by_host": "none; alphabetical; neutral measures only", "rows": universe_overview(self.data, t, held, self.cfg.context.brief_universe_rows)},
             "symbol_context": {"note": "host measurements at this cutoff (D-116 operational definition, owner-approved on 60m and daily only; not teacher doctrine) for EVERY symbol; your notes are not evidence, these are measurements; `changed_since_last_brief` lists flips",
                                "as_of": iso_et(t), "rows": sc},
             "claims_contradicted_or_rejected_last_tick": self.last_claim_check,
             "tools": self.tool_menu(), "limits": {"tool_rounds": self.cfg.context.max_tool_rounds if rounds is None else rounds, "requests_per_round": self.cfg.context.max_requests_per_round,
                                             "result_token_cap": self.cfg.context.max_result_tokens, "call_input_token_bound": self.cfg.context.max_input_tokens_per_call}}
        if cx.compact_brief:
            b["memory_note"], b["memory_omissions"] = BM.MEMORY_NOTE, omissions
        if self.monitor is not None:
            batch, legend = BM.compact_events(events or [], t) if cx.compact_brief else (events or [], None)
            b["kind"] = "event_wake" if wake else "scheduled_review"
            b["events"] = {"note": EVENT_NOTE, "batch": batch, "still_queued_not_shown": len(self.monitor.undelivered()),
                           "retrievable_not_proactively_delivered": self.monitor.retrievable_counts(),
                           "pull_more": {"tool": "events", "scope": "queue|history|log", "symbol": "optional", "kind": "optional", "state": "optional", "limit": 10}}
            if legend:
                b["events"]["legend"] = legend
        dump = lambda: json.dumps(b, ensure_ascii=False, separators=(",", ":"))
        opening = lambda text: estimate_tokens(SYSTEM + "\n" + text)
        text, dropped = dump(), 0
        ceiling = self.input_limit() - cx.investigation_reserve_tokens
        while cx.compact_brief and opening(text) > ceiling and BM.drop_for_reserve(mem, dropped):
            text, dropped = dump(), dropped + 1
        self.journal.append("context_budget", {"tick": iso_et(t), "opening_estimated_tokens": opening(text), "input_limit": self.input_limit(), "investigation_reserve": cx.investigation_reserve_tokens,
                                               "items_left_out_for_reserve": dropped, "over_reserve": opening(text) > ceiling, "compact": cx.compact_brief})
        return text

    def held_symbols(self) -> set:
        return set(self.pending_entries) | {p["symbol"] for p in self.account.positions.values()}

    def watch_refs(self) -> Dict[str, Dict[str, Any]]:
        out: Dict[str, Dict[str, Any]] = {}
        for sym, v in self.pending_entries.items():
            if v.get("refs"):
                out[sym] = v["refs"]
        for p in self.account.positions.values():
            if p.get("refs"):
                out[p["symbol"]] = p["refs"]
        return out

    # ------------------------------------------------------------------ context bound (one review's size limit is never a run-level halt)
    def input_limit(self) -> int:
        limit = min(self.cfg.context.max_input_tokens_per_call, getattr(self.model, "input_bound", 10 ** 9))
        return limit - len(self._images) * (IMAGE_TOKENS + 40)                  # charts travel with every later call of the review, so they are reserved here

    def extend_if_fits(self, t: int, msgs: List[Dict[str, str]], add: List[Dict[str, str]], path: str) -> bool:
        """Appends `add` only if the COMPLETE next request stays inside the input limit."""
        est = estimate_messages_tokens(msgs + add)
        if est <= self.input_limit():
            msgs.extend(add)
            return True
        self.stats["context_bound_skips"] += 1
        self.journal.append("context_bound", {"tick": iso_et(t), "path": path, "estimated_input_tokens": est, "limit": self.input_limit(), "appended": False})
        return False

    @staticmethod
    def _attach(msgs: List[Dict[str, Any]], images: List[Dict[str, str]]) -> List[Dict[str, Any]]:
        """The request with this review's charts as one extra user message in the chat-completions multi-part form (inline PNG data URIs). `msgs` itself stays text only."""
        parts: List[Dict[str, Any]] = [{"type": "text", "text": "CHARTS you asked for this review: " + ", ".join(a["name"] for a in images)}]
        parts += [{"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(Path(a["path"]).read_bytes()).decode("ascii")}} for a in images]
        return msgs + [{"role": "user", "content": parts}]

    def tool_menu(self) -> Dict[str, Any]:
        menu = dict(TOOL_MENU)
        if self.cfg.context.multimodal_charts:
            menu["chart"] = {"call": {"tool": "market", "symbol": "AAPL", "op": "chart"}, "note": "a candle picture (weekly, daily, 60m, 15m) up to this cutoff, attached for the rest of this review; candle ids and exact prices still come from the text tools"}
        if self.cfg.context.experience_retrieval:
            menu["experience"] = {"call": {"tool": "experience", "term": "..."}, "note": "reviewed earlier cases; not rules"}
        return menu

    # ------------------------------------------------------------------ one tick
    def run_tick(self, t: int, n: int, events: Optional[List[Dict[str, Any]]] = None, wake: bool = False) -> TickOutcome:
        self._review_proposals = []
        out = self._run_review(t, n, events, wake)
        self.close_proposals(t, out)
        return out

    def _run_review(self, t: int, n: int, events: Optional[List[Dict[str, Any]]] = None, wake: bool = False) -> TickOutcome:
        out, cx = TickOutcome(t, "no_decision"), self.cfg.context
        ep = C.Episode()
        tools = ToolHost(self.data, self.library, self.journal, self.portfolio_view, cx, t, ep, self.monitor)
        self._tools = tools
        self._images, self._last_experience_id = [], None
        out.tool_requests = tools.request_log
        self._tick_flags = {"nudged": False, "entry_repair": False, "tool_rounds": 0, "event_symbols": sorted({e.get("symbol") for e in events or [] if isinstance(e, dict) and e.get("symbol")})}
        rounds_cap = self.tool_round_cap(n)
        if wake:
            rounds_cap = min(rounds_cap, self.cfg.monitor.wake_tool_rounds)
        ep.absorb(events or [], kind="events")                                # candle ids the model was shown inside events are citable FOR THAT EVENT'S SYMBOL, nothing else
        msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": self.brief(t, rounds_cap, events, wake)}]
        repaired = False
        nudged = False
        entry_repaired = False
        held: Optional[Dict[str, Any]] = None           # the last valid decision that was followed up; kept if the review cannot finish the follow-up
        asked_again = False                             # the agent asked for more evidence after `held`, so `held`'s entry no longer stands as its conclusion
        if hasattr(self.model, "tag"):
            self.model.tag = iso_et(t)

        def finish(kind: str, why: str) -> TickOutcome:
            """The review ends without a newer decision. A held decision is applied (its entry only if the agent never asked for more evidence after it and the run is not halting)."""
            out.kind = kind
            if held is None:
                return out
            obj = dict(held)
            drop = bool(obj.get("entries")) and (asked_again or kind in ("model_halted", "abstain_transport"))
            if drop:
                self.journal.append("held_entry_not_executed", {"tick": iso_et(t), "symbol": str((obj["entries"][0] or {}).get("symbol")) if isinstance(obj["entries"][0], dict) else None, "why": why})
                self.proposal_status(t, self._pid(obj["entries"][0]), "not_executed", {"review_ended": kind, "why": why, "agent_had_asked_for_more_evidence": asked_again})
                obj["entries"] = []
            self._tick_flags["investigation"] = {"complete": False, "reason": why}
            self.apply_decision(t, n, obj, ep, out)
            if kind != "model_halted":
                out.kind = "decision"
            out.notes.append("investigation_incomplete: " + why)
            return out

        if estimate_tokens("\n".join(m["content"] for m in msgs)) > self.input_limit():
            self.stats["context_bound_skips"] += 1
            self.journal.append("context_bound", {"tick": iso_et(t), "path": "brief", "limit": self.input_limit(), "appended": False})
            out.kind = "abstain_context"; return out
        for rnd in range(rounds_cap + 2):
            force = rnd >= rounds_cap + 1
            if force and not self.extend_if_fits(t, msgs, [{"role": "user", "content": "TOOL_ROUNDS_EXHAUSTED: reply with your decision JSON now (form B)."}], "tool_rounds_exhausted"):
                return finish("abstain_context", "context limit before the forced decision")
            try:
                comp = self.model.complete(self._attach(msgs, self._images) if self._images else msgs, cx.max_output_tokens)
            except BudgetBreach as e:
                if str(e).startswith("INPUT_BOUND_EXCEEDED_NO_CALL_MADE"):      # this review's size, not the run's money: no call was made
                    self.stats["context_bound_skips"] += 1
                    self.journal.append("context_bound", {"tick": iso_et(t), "path": "model_refused", "detail": str(e), "limit": self.input_limit()})
                    return finish("abstain_context", "context limit")
                self.halt_reason = str(e); out.notes.append(str(e)); return finish("model_halted", "run halted: " + str(e)[:120])
            except Exception as e:                                           # provider or transport failure: infrastructure, never an intelligence failure
                self.stats["transport_errors"] += 1; self.consecutive_transport += 1
                self.journal.append("transport_error", {"tick": iso_et(t), "type": type(e).__name__, "error": str(e)[:200], "consecutive": self.consecutive_transport})
                out.notes.append(f"transport_error {type(e).__name__}")
                if self.consecutive_transport >= 2:
                    self.halt_reason = "TRANSPORT_FAILURES_TWICE_IN_A_ROW"
                    return finish("model_halted", "run halted: transport failures")
                return finish("abstain_transport", "transport failure")
            self.consecutive_transport = 0
            out.calls += 1
            try:
                form, obj, pnotes = C.parse_reply_ex(comp.text)
                if pnotes:
                    self.stats["transport_artifacts_removed"] += 1
                    self.journal.append("transport_artifact_removed", {"tick": iso_et(t), "notes": pnotes, "raw_head": (comp.text or "")[:120]})
            except C.ContractError as e:
                self.stats["malformed_replies"] += 1
                raw = comp.text or ""
                self.journal.append("malformed_reply", {"tick": iso_et(t), "error": str(e), "raw_head": raw[:200], "raw": raw[:RAW_REPLY_CAP], "raw_truncated": len(raw) > RAW_REPLY_CAP,
                                                        "raw_sha256": hashlib.sha256(raw.encode("utf-8", "replace")).hexdigest(), "raw_chars": len(raw)})
                try:                                                     # a proposal inside an unusable reply is still a proposal and is kept
                    fenced = C.FENCE.match(raw.strip())
                    attempted = json.loads(fenced.group(1) if fenced else raw.strip())
                except ValueError:
                    attempted = None
                if isinstance(attempted, dict) and isinstance(attempted.get("entries"), list) and attempted["entries"]:
                    self.record_proposal(t, attempted["entries"], raw, "written in a malformed reply")
                if repaired:
                    return finish("abstain_malformed", "malformed reply twice")   # fail closed, loop continues
                repaired = True
                add = ([{"role": "assistant", "content": comp.text}] if comp.text else []) + [{"role": "user", "content": f"FORMAT_ERROR: {e}. Reply again with one valid JSON object (form A or B). Do not add a \"type\" key; use only the keys of the forms."}]
                if not self.extend_if_fits(t, msgs, add, "format_error"):
                    return finish("abstain_context", "context limit before the format repair")
                continue
            if form == "tools":
                asked_again = asked_again or held is not None
                if force:
                    if not self.extend_if_fits(t, msgs, [{"role": "assistant", "content": comp.text}, {"role": "user", "content": "No more requests. Decide now (form B)."}], "no_more_requests"):
                        return finish("abstain_context", "context limit after the last round")
                    continue
                snap = (set(ep.candle_ids), dict(ep.units))
                res = tools.run(obj["requests"])
                add = [{"role": "assistant", "content": comp.text}, {"role": "user", "content": "RESULTS:" + json.dumps(res, ensure_ascii=False, separators=(",", ":"))}]
                out.tool_rounds += 1
                self._tick_flags["tool_rounds"] = out.tool_rounds
                self.stats["tool_requests"] += len(obj["requests"])
                charts = tools.take_attachments()
                self._images += charts
                may_follow_up = cx.coverage_follow_up and not (nudged or entry_repaired) and out.tool_rounds < rounds_cap
                keep = cx.closing_reserve_tokens if may_follow_up else 0
                size = estimate_tokens("\n".join(m["content"] for m in msgs + add))
                if size > self.input_limit() - keep:
                    ep.candle_ids, ep.units = snap                              # the model will not see these results, so nothing from them is citable
                    if charts:
                        del self._images[-len(charts):]
                        self.journal.append("chart_not_attached", {"tick": iso_et(t), "charts": [c["name"] for c in charts], "why": "context limit"})
                    self.stats["context_full"] += 1
                    used = estimate_tokens("\n".join(m["content"] for m in msgs))
                    note = (f"CONTEXT_FULL: those results would exceed the {cx.max_input_tokens_per_call}-token call bound"
                            + (" (part of it is kept for checking your decision)" if size <= self.input_limit() else "")
                            + f" and were not delivered: they need about {size - used} tokens and about {max(0, self.input_limit() - keep - used)} are free. Decide with what you have (form B) or ask for less.")
                    if not self.extend_if_fits(t, msgs, [{"role": "assistant", "content": comp.text}, {"role": "user", "content": note}], "context_full"):
                        return finish("abstain_context", "context limit: tool results not delivered")
                else:
                    msgs += add
                    if charts:
                        self.stats["charts_attached"] += len(charts)
                        self.journal.append("charts_attached", {"tick": iso_et(t), "charts": [{"name": c["name"], "sha256": c["sha256"]} for c in charts]})
                continue
            if obj.get("entries"):
                self.record_proposal(t, obj["entries"], comp.text)
            unc = obj.get("uncertainty") or {}
            cov = INV.coverage(obj, tools.request_log, self.data.symbols)
            room = out.tool_rounds < rounds_cap and rnd < rounds_cap
            missing = unc.get("kind") == "MISSING_EVIDENCE" and unc.get("missing") and not obj.get("entries")
            facts = INV.follow_up_text(cov, rounds_cap - out.tool_rounds) if cx.coverage_follow_up else None
            if not nudged and room and not obj.get("entries") and (missing or facts):            # a written proposal goes straight to the gates: no investigation message may displace it
                if missing:
                    text = (f"INVESTIGATE_NOW: you declared MISSING_EVIDENCE and still have {rounds_cap - out.tool_rounds} tool round(s) this tick. "
                            "If your tools can obtain what is missing, request it now (form A). If you judge it should not or cannot be obtained now, reply again with form B and say why in the summary. Nothing here suggests any conclusion."
                            + (" " + facts if facts else ""))
                else:
                    text = facts
                if self.extend_if_fits(t, msgs, [{"role": "assistant", "content": comp.text}, {"role": "user", "content": text}], "investigate_now" if missing else "coverage_follow_up"):
                    nudged, held, asked_again = True, obj, False
                    self._tick_flags["nudged"] = True
                    if missing:
                        self.stats["investigation_nudges"] += 1
                    if facts:
                        self.stats["coverage_nudges"] += 1
                        self.journal.append("coverage_follow_up", {"tick": iso_et(t), "facts": cov, "text": text})
                    continue
                self._tick_flags["investigation"] = {"complete": False, "reason": "follow-up not sent: context limit"}
                out.notes.append("investigation_incomplete: follow-up not sent (context limit)")
            if obj.get("entries") and cx.entry_repair_rounds > 0 and rnd < rounds_cap + 1:
                probs = [] if entry_repaired else self.entry_repair_problems(t, obj["entries"][0], ep)
                if probs:
                    add = [{"role": "assistant", "content": comp.text}, {"role": "user", "content": "ENTRY_NOT_ACCEPTABLE_AS_WRITTEN: the host found these problems with your entry, quoted exactly: " + json.dumps(probs, ensure_ascii=False)
                            + ". Nothing was changed, filled in or substituted by the host, and no price was touched. You may re-send your decision with the problems corrected only from evidence you were actually shown, "
                            "request more evidence (form A), or reply with a decision that has no entry. Risk limits and the owner economic policy are unchanged."}]
                    if self.extend_if_fits(t, msgs, add, "entry_repair"):
                        entry_repaired, held, asked_again = True, obj, False
                        self._tick_flags["entry_repair"] = True
                        self.stats["entry_repair_rounds"] += 1
                        self.journal_reply(t, comp.text, "entry_as_first_written")
                        self.journal.append("entry_repair_offered", {"tick": iso_et(t), "problems": probs})
                        continue
            if entry_repaired and obj.get("entries"):
                self.journal_reply(t, comp.text, "entry_after_repair_message")
                self.stats["entry_repairs_resent"] += 1
            out.kind = "decision"
            self.apply_decision(t, n, obj, ep, out)
            return out
        return finish("abstain_rounds", "tool rounds exhausted without a decision")

    # ------------------------------------------------------------------ investigation support (atie/investigation.py)
    def journal_reply(self, t: int, raw: str, role: str) -> None:
        raw = raw or ""
        self.journal.append("model_reply", {"tick": iso_et(t), "role": role, "raw": raw[:RAW_REPLY_CAP], "raw_truncated": len(raw) > RAW_REPLY_CAP,
                                            "raw_sha256": hashlib.sha256(raw.encode("utf-8", "replace")).hexdigest(), "raw_chars": len(raw)})

    def price_and_risk_reasons(self, sym: str, e: Dict[str, Any]) -> Tuple[List[str], bool]:
        """(reasons, below_minimum_R). Owner risk limits and the 2R economic policy, on the agent's own prices."""
        reasons = list(self.guard.refuse_reasons(self.account, sym, e["entry"], e["stop"], self.pending_entries, self.prices))
        low_r = False
        if e["target"] <= e["entry"]:
            reasons.append("target must be above entry")
        elif 0 < e["stop"] < e["entry"]:
            gross = (e["target"] - e["entry"]) / (e["entry"] - e["stop"])                  # OWNER_ECONOMIC_POLICY, prices only, costs not subtracted
            if gross < self.cfg.portfolio.min_gross_rr - 1e-12:
                low_r = True
                reasons.append(f"OWNER_ECONOMIC_POLICY: gross reward-to-risk {gross:.3f} is below the {self.cfg.portfolio.min_gross_rr}R minimum (target-entry)/(entry-stop); the target was not moved by the host")
        return reasons, low_r

    def evaluate_entry(self, t: int, e: Dict[str, Any], ep: C.Episode, claims: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        """Every reason against one proposal, by kind, with no side effects: integrity (what it cites was never shown or is false), methodology (the zone, pattern or stop claims do not hold) and
        policy (owner execution rules). Methodological qualification and execution eligibility are reported separately."""
        out: Dict[str, Any] = {"integrity": [], "methodology": [], "policy": [], "rows": [], "warnings": [], "evidence": None, "target_evidence": {}, "low_r": False, "target_evidence_failed": False,
                               "cross_symbol": False, "contradicted": False}
        sym = str(e.get("symbol"))
        if sym not in self.data.symbols:
            out["integrity"].append(f"symbol {sym!r} is not in the universe")
            return out
        ids = e.get("evidence_ids") or []
        if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
            out["integrity"].append("evidence_ids must be a list of candle ids")
            ids = []
        bad_ev = [i for i in ids if i not in ep.candle_ids]
        if bad_ev:
            out["integrity"].append(f"evidence ids not shown to the model this tick: {bad_ev[:5]}")
        shown_for = ep.candle_ids_by_symbol.get(sym, set())
        cross = [i for i in ids if i in ep.candle_ids and i not in shown_for]
        if cross:
            out["cross_symbol"] = True
            out["integrity"].append(f"cross-symbol evidence attribution: candle ids {cross[:5]} were not shown for {sym} this tick (a candle id carries no symbol: the same id exists on every symbol; they were shown for another symbol or only in notes)")
        if not ids:
            out["integrity"].append("no evidence ids cited")
        false_facts = [c for c in claims or [] if (str(c.get("verdict")).startswith("rejected_") or (c.get("verdict") == "contradicted" and c["observation"].get("kind") == "candle_value"))
                       and c["observation"].get("symbol") == sym and c.get("declared_status") == "confirmed"]          # a disputed CLASSIFICATION (structure_state) is not a false fact
        if false_facts:
            out["contradicted"] = True
            out["integrity"] += [f"the entry rests on a confirmed observation the host measurement contradicts or that is mis-attributed: {c['verdict']} {json.dumps(c['observation'], ensure_ascii=False)[:120]} host value {c.get('host_value')}" for c in false_facts[:3]]
        pt = e.get("pretrade") if isinstance(e.get("pretrade"), dict) else {}
        rows, block, warn = C.check_assessments(e.get("rule_assessments"))
        out["rows"], out["warnings"] = rows, warn
        if block or not rows:
            out["methodology"] += block or ["no rule assessments"]
        else:
            chosen = [pt.get(k).get("rule_id") if isinstance(pt.get(k), dict) else None for k in ("zone", "trigger")]
            for x in C.entry_blockers(rows, *chosen):
                policy = any(x.startswith(r + " ") for r in C.POLICY_DISQUALIFIERS)
                out["policy" if policy else "methodology"].append(x)
        evidence = METH.verify_entry(e, self.data, sym, t)
        out["evidence"] = evidence
        out["methodology"] += evidence["pattern_problems"] + evidence["zone_problems"] + evidence["stop_problems"]
        risk, out["low_r"] = self.price_and_risk_reasons(sym, e)
        out["policy"] += risk
        if self.cfg.portfolio.require_target_evidence and not risk:
            from atie.target_evidence import verify_target_evidence
            te_errs, out["target_evidence"] = verify_target_evidence(pt.get("target_evidence"), float(e["entry"]), float(e["target"]), self.data.frames_at(sym, t), sym, t)
            if te_errs:
                out["target_evidence_failed"] = True
                out["policy"] += ["OWNER_ECONOMIC_POLICY target evidence: " + r for r in te_errs]
        down = [name for frame, name in ((1440, "daily"), (60, "60m")) if CTX.measure_structure(self.data, sym, t, frame) == "ESTABLISHED_DOWN"]
        if down:
            out["policy"].append(f"OWNER_EXECUTION_RESTRICTION (D-112, D-116; not a teacher rule): established downtrend on {' and '.join(down)}; no long is executed, whatever the setup's quality")
        sz = pt.get("seller_zone")
        if isinstance(sz, dict) and METH.number(sz.get("lo")) is not None and METH.number(sz.get("hi")) is not None and 0 < e["stop"] < e["entry"]:
            says_absent = any(r["rule_id"] == "zone.seller" and r["status"] == "ABSENT" for r in rows)
            if says_absent and sz["hi"] >= e["entry"] and sz["lo"] - e["entry"] < 2 * (e["entry"] - e["stop"]):
                out["policy"].append(f"OWNER_EXECUTION_RESTRICTION: you state a seller zone from {sz['lo']} within 2R of the entry and also mark zone.seller ABSENT")
        return out

    def entry_repair_problems(self, t: int, e: Any, ep: C.Episode) -> List[str]:
        """Problems with an entry that are about its COMPLETENESS or the evidence it cites, in the exact words `try_entry` would refuse with, found WITHOUT side effects so the agent can be told once
        and may correct them from evidence it was shown. Price, risk and policy problems are never repairable here: if any would refuse the entry this returns [] and `try_entry` refuses as before
        (no target, stop or entry is ever suggested, adjusted or filled in by the host)."""
        if not isinstance(e, dict) or "symbol" not in e:
            return []
        try:
            if str(e["symbol"]) in self.data.symbols and self.price_and_risk_reasons(str(e["symbol"]), e)[0]:
                return []
            ev = self.evaluate_entry(t, e, ep)
        except Exception:
            return []
        evidence = ev["evidence"] or {}
        stop_claims = set(evidence.get("stop_problems") or [])
        out = list(ev["integrity"]) + [x for x in ev["methodology"] if x not in stop_claims and " REQUIREMENT is " not in x and " DISQUALIFIER is " not in x]
        te = [x for x in ev["policy"] if x.startswith("OWNER_ECONOMIC_POLICY target evidence")]
        out += te
        if out or ev["policy"] or stop_claims:
            return out
        pt = e.get("pretrade")
        try:
            sym = str(e["symbol"])
            rule_ids = [r["rule_id"] for r in ev["rows"] if r["status"] in C.PRESENT]
            eq = self.account.equity(self.prices)
            view = METH.report_view(pt, ev["evidence"], self.data, sym, t)
            _rep, miss = RPT.assemble(report_id=f"atie-{sym}-{t}", protocol=self.cfg.protocol_id, symbol=sym, plan=e, pt=view, analysis_ms=t, equity=eq, cash=self.account.cash,
                                      costs=self.cfg.portfolio.costs, max_risk_pct=self.cfg.portfolio.risk_per_trade, rule_ids=rule_ids, chart_to=iso_et(t))
        except Exception:
            return []
        return [f"missing or empty pretrade field (yours to write, never completed by the host): {m}" for m in miss[:8]]

    # ------------------------------------------------------------------ the proposal record: every proposal, revision, withdrawal, refusal and its reason
    @staticmethod
    def _key(e: Any) -> str:
        return json.dumps(e, sort_keys=True, ensure_ascii=False, default=str)

    def record_proposal(self, t: int, entries: List[Any], raw: str, note: str = "written") -> None:
        for e in entries[:1]:
            key = self._key(e)
            if any(p["key"] == key for p in self._review_proposals):
                continue
            self.proposal_seq += 1
            pid = f"P{self.proposal_seq:04d}"
            self._review_proposals.append({"id": pid, "key": key, "final": None})
            self.stats["proposals_written"] += 1
            self.journal.append("proposal", {"proposal_id": pid, "tick": iso_et(t), "version": len(self._review_proposals), "symbol": e.get("symbol") if isinstance(e, dict) else None, "entry_as_written": e,
                                             "other_entries_in_reply": entries[1:], "reply_sha256": hashlib.sha256((raw or "").encode("utf-8", "replace")).hexdigest(), "how": note})

    def proposal_status(self, t: int, pid: Optional[str], status: str, reasons: Any = None) -> None:
        if pid is None:
            return
        for p in getattr(self, "_review_proposals", []):
            if p["id"] == pid:
                p["final"] = status
        self.stats["proposal_" + status] += 1
        exp_id = self._pid_experience.get(pid) or self._last_experience_id          # a later fill or expiry belongs to the review that wrote the proposal
        if exp_id:
            try:
                self.experience.link_lifecycle(exp_id, "proposal_status", {"proposal_id": pid, "status": status, "reasons": reasons})
            except Exception as e:
                self.journal.append("experience_record_failure", {"tick": iso_et(t), "error": str(e)[:200]})
        self.journal.append("proposal_status", {"proposal_id": pid, "tick": iso_et(t), "status": status, "reasons": reasons})

    def _pid(self, e: Any) -> Optional[str]:
        key = self._key(e)
        return next((p["id"] for p in self._review_proposals if p["key"] == key), None)

    def close_proposals(self, t: int, out: "TickOutcome") -> None:
        """A proposal that never reached the gates is recorded as revised, withdrawn or not submitted, with the reason. None disappears."""
        open_ = [p for p in self._review_proposals if p["final"] is None]
        if not open_:
            return
        last = self.journal.recent("decision", 1)
        summary = last[-1].get("summary") if last and last[-1].get("tick") == iso_et(t) else None
        for p in open_:
            later = self._review_proposals[self._review_proposals.index(p) + 1:]
            if later:
                self.proposal_status(t, p["id"], "revised", {"replaced_by": later[-1]["id"]})
            elif summary is not None and out.kind == "decision":
                self.proposal_status(t, p["id"], "withdrawn", {"agent_said": summary, "review_notes": out.notes})
            else:
                self.proposal_status(t, p["id"], "not_submitted", {"review_ended": out.kind, "review_notes": out.notes})

    # ------------------------------------------------------------------ decision handling
    def apply_decision(self, t: int, n: int, d: Dict[str, Any], ep: C.Episode, out: TickOutcome) -> None:
        checked = CTX.check_observations(d.get("observations") or [], data=self.data, cutoff_ms=t, universe=list(self.data.symbols), shown_events=dict(ep.event_symbols))
        self._tick_claims = checked
        stored = [{"tick": iso_et(t)[5:16], "symbol": c["observation"].get("symbol"), "frame": c["observation"].get("frame"), "kind": c["observation"].get("kind"), "value": c["observation"].get("value"),
                   "declared_status": c.get("declared_status"), "effective_status": c.get("effective_status"), "verdict": c["verdict"], "source": c["observation"].get("source"), "host_value": c.get("host_value"),
                   "parsed_value": c.get("parsed_value"), "why": c.get("why"), **({"challenge_evidence": c["challenge_evidence"]} if c.get("challenge_evidence") else {})} for c in checked if isinstance(c.get("observation"), dict)]
        bad = [c for c in stored if c["verdict"] == "contradicted" or str(c["verdict"]).startswith("rejected")]
        self.stats["observations_malformed"] += sum(1 for c in stored if c["verdict"] == "malformed")
        self.stats["observations_unverifiable"] += sum(1 for c in stored if c["verdict"] == "unverifiable")
        self.stats["observations_checked"] += len(checked)
        self.stats["observations_contradicted_or_rejected"] += len(bad)
        self.last_claim_check = [c for c in stored if c["verdict"] in ("contradicted", "malformed") or str(c["verdict"]).startswith("rejected")]
        self._tick_challenges = [self.challenge_record(t, c) for c in stored if c["verdict"] == "challenged"]
        for c in self._tick_challenges:
            self.review_item(t, "structure_challenge", c["symbol"], {k: v for k, v in c.items() if k != "symbol"})
        fl = getattr(self, "_tick_flags", {}) or {}
        cov = INV.coverage(d, self._tools.request_log if self._tools is not None else [], self.data.symbols)
        basis = INV.decision_basis(d, cov, fl.get("tool_rounds", 0), bool(fl.get("entry_repair")), bool(fl.get("nudged")), fl.get("event_symbols", []))
        self.stats["basis_" + basis["label"]] += 1
        self.journal.append("decision", {"tick": iso_et(t), "n": n, "summary": d["summary"], "focus": d.get("focus") or [], "uncertainty": d.get("uncertainty"),
                                         "notes": d.get("notes_for_next_tick"), "evidence_seen": len(ep.candle_ids), "units_seen": len(ep.units), "observations_checked": stored, "basis": basis,
                                         "investigation": fl.get("investigation") or {"complete": True}})
        # TL-KI-002: auto-record the decision as a unit_linked experience
        entries0 = (d.get("entries") or [None])[0]
        cited = list((entries0 or {}).get("knowledge_refs") or d.get("knowledge_refs") or [])[:20]
        dk = "ENTER" if entries0 else ("MANAGE" if d.get("manage") else "ABSTAIN")
        try:
            rec = self.experience.record(
                decision=d.get("summary", ""),
                decision_kind=dk,
                cited_units=cited,
                observed={"symbols": d.get("focus") or [], "uncertainty": d.get("uncertainty")},
                interpretation=d.get("summary", ""),
                known_at_decision={"tick": iso_et(t), "evidence_seen": len(ep.candle_ids)},
                decision_cutoff_ms=t,
            )
            self._last_experience_id = rec["id"]
        except Exception as e:
            self.journal.append("experience_record_failure", {"tick": iso_et(t), "error": str(e)[:200]})  # never silently suppress
        if d.get("focus"):
            self.stats["focus_symbols"] += len(set(d["focus"]))
        if (d.get("uncertainty") or {}).get("kind") in ("MISSING_EVIDENCE", "UNRESOLVED_CONFLICT"):
            self.stats["uncertainty_declared"] += 1
        for mg in d.get("manage") or []:
            try:
                self.apply_manage(t, mg)
            except Exception as ex:
                self.host_exception(t, "manage", ex)
        entries = d.get("entries") or []
        if len(entries) > 1:
            self.journal.append("entry_refused", {"tick": iso_et(t), "reason": "one entry per tick; extra entries ignored", "ignored": [e.get("symbol") for e in entries[1:]]})
        if entries:
            try:
                self.try_entry(t, entries[0], ep)
            except Exception as ex:
                self.host_exception(t, "entry", ex, symbol=str(entries[0].get("symbol")) if isinstance(entries[0], dict) else None)

    def host_exception(self, t: int, where: str, ex: Exception, **extra) -> None:
        """A bug or an unexpected model-shaped value inside host code. The decision is dropped, the failure is journaled as a GATE/HOST implementation failure, the loop continues."""
        self.stats["host_exceptions"] += 1
        self.journal.append("host_exception", {"tick": iso_et(t), "where": where, "type": type(ex).__name__, "error": str(ex)[:300], **extra})

    def challenge_record(self, t: int, c: Dict[str, Any]) -> Dict[str, Any]:
        """The agent's disputed reading with the candles it named, copied with their prices so a reviewer can judge it without the run's data."""
        sym, frame = c["symbol"], c["frame"]
        bars = {PERC.candle_id(b, frame): b for b in self.data.frames_at(sym, t).get(frame, [])}
        return {"symbol": sym, "frame": frame, "host_reading_D116": c["host_value"], "agent_reading": c["value"],
                "cited_candles": [{"id": i, **{k: bars[i][k] for k in "ohlc"}} for i in c["challenge_evidence"] if i in bars]}

    def apply_manage(self, t: int, mg: Dict[str, Any]) -> None:
        pid = mg["position_id"]
        pos = self.account.positions.get(pid)
        if pos is None:
            self.journal.append("manage_refused", {"tick": iso_et(t), "position_id": pid, "reason": "no such open position"}); return
        if mg["action"] == "EXIT":
            self.pending_exits[pid] = {"decided_ms": t, "reason": mg.get("reason", "")}
            self.journal.append("exit_queued", {"tick": iso_et(t), "position_id": pid, "reason": mg.get("reason", "")})
        elif mg["action"] == "TIGHTEN_STOP":
            ns, last = mg.get("new_stop"), self.prices.get(pos["symbol"])
            if isinstance(ns, (int, float)) and ns > pos["stop"] and last is not None and ns < last:
                self.journal.append("stop_tightened", {"tick": iso_et(t), "position_id": pid, "from": pos["stop"], "to": ns, "reason": mg.get("reason", "")})
                pos["stop"] = float(ns)
            else:
                self.journal.append("manage_refused", {"tick": iso_et(t), "position_id": pid, "reason": "a stop can only be raised, and must stay below the last close"})
        elif mg["action"] == "HOLD":
            self.journal.append("position_held", {"tick": iso_et(t), "position_id": pid, "symbol": pos["symbol"], "last": self.prices.get(pos["symbol"]), "stop": pos["stop"], "target": pos["target"], "reason": mg.get("reason", "")})
        else:
            self.journal.append("manage_refused", {"tick": iso_et(t), "position_id": pid, "reason": f"unknown action {mg['action']!r}"})

    def review_item(self, t: int, kind: str, sym: str, detail: Dict[str, Any]) -> None:
        """Questions only a person can settle, kept apart from the decisions: challenges to the structure measure, downtrend refusals, and refusals resting on engineering readings. Nothing here changes a decision."""
        self.stats["review_items_" + kind] += 1
        self.journal.append("independent_review", {"tick": iso_et(t), "symbol": sym, "type": kind, **detail})

    def refuse(self, t: int, sym: str, why: Any, **extra) -> None:
        self.stats["entries_refused"] += 1
        if self.monitor is not None:
            self.monitor.mark_symbol_outcome(sym, qualified=False)
        self.journal.append("entry_refused", {"tick": iso_et(t), "symbol": sym, "reasons": why if isinstance(why, list) else [why], **extra})

    def try_entry(self, t: int, e: Dict[str, Any], ep: C.Episode) -> None:
        sym = str(e["symbol"])
        self.stats["entries_proposed"] += 1
        pid = self._pid(e)
        if self._last_experience_id:
            self._pid_experience[pid] = self._last_experience_id
        ev = self.evaluate_entry(t, e, ep, self._tick_claims)
        rows, warn = ev["rows"], ev["warnings"]
        evidence = ev["evidence"] or {}
        qualified = not ev["integrity"] and not ev["methodology"]
        self.stats["rejected_cross_symbol_evidence"] += int(ev["cross_symbol"])
        self.stats["rejected_entry_on_contradicted_claim"] += int(ev["contradicted"])
        self.stats["rejected_min_gross_rr"] += int(ev["low_r"])
        self.stats["rejected_target_evidence"] += int(ev["target_evidence_failed"])
        # a refusal resting ONLY on the project's own numbers or shapes is not a finding that the teacher's method disqualifies the setup: it is recorded as undetermined and kept for independent review
        by = {a: [x for x in ev["integrity"] + ev["methodology"] if METH.authority(x) == a] for a in ("teacher", "engineering_reading", "evidence")}
        undetermined = bool(by["engineering_reading"]) and not by["teacher"] and not by["evidence"]
        status = "qualified" if qualified else ("undetermined_engineering_reading" if undetermined else "not_qualified")
        self.stats["methodology_" + status] += 1
        self.journal.append("qualification", {"tick": iso_et(t), "symbol": sym, "proposal_id": pid,
                                              "methodology": {"qualified": None if undetermined else qualified, "status": status, "problems": ev["integrity"] + ev["methodology"], "by_authority": by,
                                                              "relied_on_engineering_readings": sorted(set((evidence.get("zone") or {}).get("relied_on_engineering_readings", []) + (evidence.get("pattern") or {}).get("relied_on_engineering_readings", []))),
                                                              "zone": evidence.get("zone"), "pattern": evidence.get("pattern"), "note": "mechanical verification of the agent's own claims; it does not judge whether the zone is a good one"},
                                              "execution": {"eligible": qualified and not ev["policy"], "owner_and_safeguard_reasons": ev["policy"]}})
        if undetermined:
            self.review_item(t, "engineering_reading_refusal", sym, {"proposal_id": pid, "readings": by["engineering_reading"]})
        if any("OWNER_EXECUTION_RESTRICTION (D-112" in x for x in ev["policy"]):
            self.review_item(t, "downtrend_refusal", sym, {"proposal_id": pid, "methodology_status": status, "reasons": [x for x in ev["policy"] if "D-112" in x],
                                                           "agent_challenges_this_review": [c for c in self._tick_challenges if c["symbol"] == sym],
                                                           "override": "none: the restriction stands (owner 2026-12-13)"})
        cites, problems = C.resolve_knowledge(e.get("knowledge_refs"), ep)
        self.citations += [{"tick": iso_et(t), "symbol": sym, **c} for c in cites]
        if problems:
            self.stats["citation_problems"] += len(problems)
            self.journal.append("citation_problems", {"tick": iso_et(t), "symbol": sym, "problems": problems, "note": "invalid citations dropped, nothing substituted"})
        reasons = ev["integrity"] + ev["methodology"] + ev["policy"]
        if reasons:
            stage = "integrity" if ev["integrity"] else ("engineering_reading" if undetermined else ("methodology" if ev["methodology"] else "policy"))
            self.proposal_status(t, pid, "refused", {"stage": stage, "reasons": reasons})
            return self.refuse(t, sym, reasons, stage=stage, assessments=rows)
        pt = METH.report_view(e["pretrade"], evidence, self.data, sym, t)          # mechanical fields only, from verified facts
        rule_ids = [r["rule_id"] for r in rows if r["status"] in C.PRESENT]
        eq = self.account.equity(self.prices)
        rep, miss = RPT.assemble(report_id=f"atie-{sym}-{t}", protocol=self.cfg.protocol_id, symbol=sym, plan=e, pt=pt, analysis_ms=t, equity=eq, cash=self.account.cash,
                                 costs=self.cfg.portfolio.costs, max_risk_pct=self.cfg.portfolio.risk_per_trade, rule_ids=rule_ids, chart_to=iso_et(t))
        review = self.gate.submit(rep, self.gate_account(eq))
        self.journal.append("ptdp_review", {"tick": iso_et(t), "symbol": sym, "ok": review.ok, "status": review.status, "errors": review.errors[:8], "missing": miss[:8], "sha256": review.sha256})
        if miss or not review.ok or review.permit is None:
            why = (miss or review.errors or ["no permit issued"])[:8]
            self.proposal_status(t, pid, "refused", {"stage": "ptdp", "reasons": why})
            return self.refuse(t, sym, why, stage="ptdp")
        self.pending_entries[sym] = {"entry": float(e["entry"]), "stop": float(e["stop"]), "target": float(e["target"]), "permit": review.permit, "decided_ms": t, "sha": review.sha256,
                                     "hypothesis": e["hypothesis"], "assessments": rows, "citations": cites, "warnings": warn, "proposal_id": pid,
                                     "analytical_invalidation": evidence["pattern"]["lowest_point"]}
        sz = pt.get("seller_zone") if isinstance(pt.get("seller_zone"), dict) else {}
        rr = reward_to_risk(float(e["entry"]), float(e["stop"]), float(e["target"]), eq, self.cfg.portfolio.costs, self.cfg.portfolio.risk_per_trade, sz.get("lo"))
        self.pending_entries[sym]["rr"] = rr
        if self._last_experience_id:
            self._symbol_experience[sym] = self._last_experience_id
        refs = {}
        for name, val in (("zone_lo", (pt.get("zone") or {}).get("lo")), ("pattern_low", (pt.get("trigger") or {}).get("pattern_low")), ("level", (pt.get("trigger") or {}).get("level"))):
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                refs[name] = float(val)
        self.pending_entries[sym]["refs"] = refs
        if self.monitor is not None:
            self.monitor.mark_symbol_outcome(sym, qualified=True)
        hist_hi = max([b["h"] for b in self.data.closed_15m(sym, t)] or [0.0])
        rr["target_evidence_verified"] = ev["target_evidence"] or {"checked": False, "reason": "require_target_evidence is off in this configuration"}
        rr["target_vs_visible_history"] = {"highest_high_in_15m_history_held": hist_hi, "target_above_every_held_high": float(e["target"]) > hist_hi,
                                           "note": "fact only: the target needs methodological and market evidence in target_rationale_ar; the host does not move it or judge it"}
        self.stats["entries_accepted"] += 1
        self.proposal_status(t, pid, "order_queued", {"ptdp_sha256": review.sha256})
        self.journal.append("entry_queued", {"tick": iso_et(t), "symbol": sym, "entry": e["entry"], "stop": e["stop"], "target": e["target"], "sha256": review.sha256, "warnings": warn, "rr": rr, "proposal_id": pid})

    def gate_account(self, eq: float):
        s = self.account.state(self.prices)
        return s

    # ------------------------------------------------------------------ bar processing
    def process_bar(self, sym: str, b: Dict[str, Any]) -> None:
        self.prices[sym] = b["c"]
        pend = self.pending_entries.get(sym)
        if pend is not None and b["t"] >= pend["decided_ms"]:
            del self.pending_entries[sym]
            if b["t"] - pend["decided_ms"] > self.cfg.context.order_valid_minutes * 60_000:
                self.stats["orders_expired"] += 1
                self.proposal_status(b["t"], pend.get("proposal_id"), "order_expired")
                self.journal.append("order_expired", {"symbol": sym, "bar_open_et": iso_et(b["t"]), "decided": iso_et(pend["decided_ms"])})
                pend = None
        if pend is not None and b["t"] >= pend["decided_ms"]:
            gap_refusal = None
            if b["o"] > pend["stop"]:
                gross_fill = (pend["target"] - b["o"]) / (b["o"] - pend["stop"])           # OWNER_ECONOMIC_POLICY re-evaluated at the ACTUAL open, prices only (the entry can gap)
                if gross_fill < self.cfg.portfolio.min_gross_rr - 1e-12:
                    gap_refusal = f"OWNER_ECONOMIC_POLICY at execution: gross reward-to-risk {gross_fill:.3f} at the open {b['o']} (planned entry {pend['entry']}) is below the {self.cfg.portfolio.min_gross_rr}R minimum; no order was placed and the target was not moved"
            if gap_refusal:
                self.stats["fills_refused"] += 1; self.stats["fills_refused_min_gross_rr_at_open"] += 1
                self.journal.append("fill_refused", {"symbol": sym, "bar_open_et": iso_et(b["t"]), "reason": gap_refusal, "planned_entry": pend["entry"], "open": b["o"]})
                self.proposal_status(b["t"], pend.get("proposal_id"), "fill_refused", gap_refusal)
                pend = None
        if pend is not None and b["t"] >= pend["decided_ms"]:
            try:
                pos = self.account.open_long(sym, b["o"], pend["stop"], pend["target"], iso_et(b["t"]), permit=pend["permit"])
                pos["hypothesis"] = pend["hypothesis"]
                pos["refs"] = pend.get("refs") or {}
                self.invalidation[sym] = pend.get("analytical_invalidation")
                self.proposal_status(b["t"], pend.get("proposal_id"), "filled", {"price": b["o"], "qty": pos["qty"]})
                if self.monitor is not None:
                    self.monitor.mark_symbol_outcome(sym, executed=True)
                self.journal.append("fill", {"symbol": sym, "bar_open_et": iso_et(b["t"]), "price": b["o"], "qty": pos["qty"], "position_id": pos["id"], "sha256": pend["sha"]})
                self.stats["fills"] += 1
            except (PTDPError, RiskLimitError) as ex:
                self.stats["fills_refused"] += 1
                self.journal.append("fill_refused", {"symbol": sym, "bar_open_et": iso_et(b["t"]), "reason": str(ex)[:200]})
                self.proposal_status(b["t"], pend.get("proposal_id"), "fill_refused", str(ex)[:200])
        for pid, ex in list(self.pending_exits.items()):
            pos = self.account.positions.get(pid)
            if pos is None:
                del self.pending_exits[pid]
            elif pos["symbol"] == sym and b["t"] >= ex["decided_ms"]:
                self.account.exit_at(pid, b["o"], "agent_exit", b["t"]); del self.pending_exits[pid]
        self.account.on_bar(sym, b, self.prices)
        while self._closed_seen < len(self.account.closed_trades):
            tr = self.account.closed_trades[self._closed_seen]; self._closed_seen += 1
            extra = {}
            level = self.invalidation.pop(tr["symbol"], None)
            if level is not None and tr["symbol"] == sym:
                extra = {"analytical_invalidation": level, "bar_closed_below_it": b["c"] < level,
                         "note": "protective execution stops on a touch; his pattern fails only on a close below the lowest point (MSG.2482)"}
            self.journal.append("outcome", {"symbol": tr["symbol"], "pnl": round(tr["pnl"], 4), "reason": tr["reason"], "entry_fill": tr["entry_fill"], "exit_fill": tr["exit_fill"], "fees": round(tr["fees"], 4), **extra})
            self.record_gate_outcome(tr)
            self.stats["closed_trades"] += 1

    def record_gate_outcome(self, tr: Dict[str, Any]) -> None:
        sha = tr.get("ptdp_report_sha256")
        if sha:
            self.gate.record_outcome(sha, {"symbol": tr["symbol"], "pnl": round(tr["pnl"], 4), "reason": tr["reason"], "exit_fill": tr["exit_fill"], "fees": round(tr["fees"], 4)})
        exp_id = self._symbol_experience.get(tr["symbol"])
        if exp_id:
            try:
                self.experience.link_lifecycle(exp_id, "fill_outcome",
                    {"symbol": tr["symbol"], "pnl": round(tr["pnl"], 4), "reason": tr["reason"],
                     "entry_fill": tr["entry_fill"], "exit_fill": tr["exit_fill"], "fees": round(tr["fees"], 4)})
            except Exception as e:
                self.journal.append("experience_record_failure", {"error": str(e)[:200]})

    # ------------------------------------------------------------------ event wake-ups
    def after_call(self, t: int, o: TickOutcome, events: Optional[List[Dict[str, Any]]]) -> None:
        """Bookkeeping after any decision call (scheduled or wake): when it happened, and which delivered events the agent actually investigated."""
        if o.calls:
            self.last_call_ms = t
        if self.monitor is None:
            return
        asked = set(self._tools.symbols_requested) if self._tools is not None else set()
        for e in events or []:
            if e["symbol"] in asked:
                self.monitor.mark_investigated(e["event_id"], t, "examined_after_delivery")
        for sym in asked - {e["symbol"] for e in events or []}:
            self.stats["symbols_examined_without_a_delivered_event"] += 1
            self.monitor.note_symbol_examined_before_delivery(sym, t)       # recorded as a fact; no event is withdrawn or credited
        self._tools = None

    def maybe_wake(self, t: int, n_ticks: int) -> None:
        mc, mon = self.cfg.monitor, self.monitor
        if not can_decide(t) or (self.max_ticks is not None and n_ticks >= self.max_ticks):
            return
        cands = mon.wake_candidates()
        if not cands:
            return
        day = iso_et(t)[:10]
        rem = getattr(self.model, "remaining_calls", lambda: None)()
        sched_left = max(0, self.planned_ticks - n_ticks)
        need = mc.wake_tool_rounds + 1
        deferred = budget = None
        if self.last_call_ms is not None and t - self.last_call_ms < mc.min_wake_gap_minutes * 60_000:
            deferred = "min_wake_gap"
        elif self.wakes_by_day[day] >= mc.max_wakes_per_day:
            deferred = "max_wakes_per_day"
        elif self.wake_calls + need > mc.max_wake_calls_total:
            budget = "max_wake_calls_total"
        elif self.wake_usd >= mc.max_wake_usd:
            budget = "max_wake_usd"
        elif getattr(self.model, "halted", None):
            budget = "model_halted"
        elif rem is not None and rem - need < sched_left * mc.reserve_calls_per_scheduled_tick:
            budget = "reserved_for_scheduled_ticks"
        if deferred:
            self.stats[f"wake_deferred_{deferred}"] += 1
            mon.note_wake_deferred(deferred)
            return
        if budget:
            n = mon.note_blocked(budget)
            if n:
                self.stats["wake_blocked_budget"] += 1
                self.journal.append("wake_skipped", {"tick": iso_et(t), "reason": budget, "events_blocked": n})
            return
        events = mon.deliver(t, mc.max_events_per_batch, mc.max_events_per_symbol_in_batch)
        self.wakes_by_day[day] += 1
        usd0 = getattr(self.model, "spent_usd", 0.0) or 0.0
        try:
            o = self.run_tick(t, n_ticks, events, wake=True)
        except Exception as ex:
            self.host_exception(t, "run_wake", ex); o = TickOutcome(t, "abstain_exception")
        o.kind = "wake:" + o.kind
        self.after_call(t, o, events)
        self.wake_calls += o.calls
        self.wake_usd += (getattr(self.model, "spent_usd", 0.0) or 0.0) - usd0
        self.stats["wakes"] += 1
        self.stats["model_calls"] += o.calls
        self.journal.append("wake", {"tick": iso_et(t), "kind": o.kind, "calls": o.calls, "events_delivered": [e["event_id"] for e in events], "notes": o.notes, "tool_requests": o.tool_requests})

    # ------------------------------------------------------------------ main loop
    def run(self) -> Dict[str, Any]:
        n_ticks = 0
        self.planned_ticks = sum(1 for e in self.data.event_times if is_tick(e, self.cfg.context.tick_minutes))
        if self.max_ticks is not None:
            self.planned_ticks = min(self.planned_ticks, self.max_ticks)
        self.journal.append("start", {"config": json.loads(self.cfg.to_json()), "model": self.model.name, "run_class": self.cfg.run_class, "events": len(self.data.event_times)})
        for t in self.data.event_times:
            for sym, b in self.data.bars_ending_at(t):
                self.process_bar(sym, b)
            eq = self.account.equity(self.prices)
            self.guard.new_bar_time(t, eq)
            self.equity_curve.append({"t": t, "equity": round(eq, 4), "positions": len(self.account.positions)})
            if self.account.halted and self.halted_at is None:
                self.halted_at = t
                self.journal.append("halt", {"at": iso_et(t), "drawdown_events": self.account.halt_events[-1:] if self.account.halt_events else []})
            if self.monitor is not None:
                try:
                    self.monitor.observe(t, self.watch_refs(), held=self.held_symbols())
                except Exception as ex:
                    self.host_exception(t, "monitor", ex)
            sched = is_tick(t, self.cfg.context.tick_minutes)
            if self.halt_reason or self.account.halted:
                continue
            if not sched:
                if self.monitor is not None and self.cfg.monitor.wake_enabled:
                    self.maybe_wake(t, n_ticks)
                continue
            if self.max_ticks is not None and n_ticks >= self.max_ticks:
                continue
            n_ticks += 1
            events = self.monitor.deliver(t, self.cfg.monitor.max_events_per_batch, self.cfg.monitor.max_events_per_symbol_in_batch) if self.monitor is not None else None
            try:
                o = self.run_tick(t, n_ticks, events)
            except Exception as ex:
                self.host_exception(t, "run_tick", ex); o = TickOutcome(t, "abstain_exception")
            self.after_call(t, o, events)
            self.ticks.append(o)
            self.journal.append("tick", {"tick": iso_et(t), "n": n_ticks, "kind": o.kind, "calls": o.calls, "tool_rounds": o.tool_rounds, "notes": o.notes, "tool_requests": o.tool_requests})
            self.stats["model_calls"] += o.calls
        last_t = self.data.event_times[-1] if self.data.event_times else 0
        for pos in list(self.account.positions.values()):                      # flat at the end, flagged
            self.account.exit_at(pos["id"], self.prices.get(pos["symbol"], pos["entry_fill"]), "end_of_examination", last_t)
        self._closed_seen = min(self._closed_seen, len(self.account.closed_trades))
        while self._closed_seen < len(self.account.closed_trades):
            tr = self.account.closed_trades[self._closed_seen]; self._closed_seen += 1
            self.journal.append("outcome", {"symbol": tr["symbol"], "pnl": round(tr["pnl"], 4), "reason": tr["reason"]})
            self.record_gate_outcome(tr)
        if self.monitor is not None:
            self.monitor.expire(last_t, force=True)       # close the books: whatever is still queued is counted, not left open
            self.monitor_report = self.monitor.report()
            self.monitor_report["wakes"] = {"count": self.stats["wakes"], "calls": self.wake_calls, "usd": round(self.wake_usd, 6), "by_day": dict(self.wakes_by_day),
                                            "deferred": {k: v for k, v in self.stats.items() if k.startswith("wake_deferred")}, "blocked_by_budget": self.stats["wake_blocked_budget"]}
            self.journal.append("monitor_report", self.monitor_report)
        res = {"ticks": n_ticks, "stats": dict(self.stats), "halt_reason": self.halt_reason, "account_halted": self.account.halted, "human_interventions": self.human_interventions,
               "journal_ok": Journal.verify(self.journal.path), "ptdp_chain_ok": self.gate.store.verify_chain()}
        try:
            n_traj = self.experience.export_trajectories(self.out / "trajectories.jsonl")
            res["trajectories_exported"] = n_traj
        except Exception as e:
            res["trajectories_error"] = str(e)[:200]
        self.journal.append("end", res)
        return res

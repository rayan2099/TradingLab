"""Minimal autonomous historical investigation runner (research decisions only, D-117).

Connects existing pieces; adds no methodology. The model picks symbols, asks for timeframes, reads raw
OHLCV and chart images, declares its own zones, submits contract-v2 decisions and revisits after the
host advances the causal replay. The host keeps every derived fact to itself: no screening signals, no
advisory events, no trend classification, no engine zones, no gate results, no future bars.

There is no order path: `submit_paper_intent` is refused and `Lab.action` is only used to advance.
There is no default controller: nothing here can start a model call unless a caller passes one.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.role_b_file_exchange import ET, REPO_ROOT, ReplayFileExchangeHost, atomic_write_json
from core.ai_decision_provider import (AI_OUTPUT_SCHEMA, build_blinded_ai_payload,
                                       format_ai_output_contract_v2)
from core.decision_turn_guard import DecisionTurnGuard, run_guarded_exchange_turn
from core.deterministic_engine import evaluate_v1_setup
from core.role_b_isolation import lock_inputs_readonly, unlock_inputs_for_staging
from core.structural_trend import build_host_structural_facts

ZONE_MATCH_TOL = 0.005   # engineering matching tolerance (same 0.5% as the levels gate), not methodology
LEVEL_FACT_TOL = 0.001   # a declared zone edge must sit on a printed price of its timeframe
COLUMNS = ["time_et", "o", "h", "l", "c", "v"]
KNOWLEDGE = "COMPACT_V1_KNOWLEDGE.md"
# Checked after each call (observed thresholds, not enforceable ceilings); a breach stops the batch.
ENVELOPE = {"input_tokens": 80_000, "output_tokens": 48_000}


def _iso(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc).isoformat()


def decorate(b: Dict[str, Any]) -> Dict[str, Any]:
    """Add the time labels the engine expects to a Lab bar."""
    return {**b, "t_iso": _iso(b["t"]), "end_iso": _iso(b["end"]),
            "et_date": datetime.fromtimestamp(b["t"] / 1000.0, tz=ET).date().isoformat()}


def lab_frames(lab: Any, symbol: str) -> Dict[int, List[Dict[str, Any]]]:
    """The host evaluates exactly the closed bars the model can request from the same Lab."""
    return {f: [decorate(b) for b in lab.chart(symbol, frame=f, limit=500)["bars"]] for f in (15, 60, 1440)}


def map_declared_zones(decision: Dict[str, Any], blinded: Dict[str, Any], frames: Dict[int, Any]):
    """Translate the model's own zone ids to the validator's ids by price, and check printed prices.

    Every BZ-/SZ- string is rewritten, so a model id can never collide with an engine id by chance.
    Returns (mapped_decision, mapping_rows). An unmatched zone is an engine disagreement, not an error.
    """
    mapping: Dict[str, str] = {}
    rows: List[Dict[str, Any]] = []
    declared = decision.get("declared_zones") if isinstance(decision.get("declared_zones"), list) else []
    for n, z in enumerate(declared, 1):
        if not isinstance(z, dict):
            continue
        zid = str(z.get("id", ""))
        prefix = "SZ" if zid.startswith("SZ-") else "BZ"
        tf = str(z.get("timeframe", ""))
        try:
            lo, hi = float(z["lo"]), float(z["hi"])
        except (KeyError, TypeError, ValueError):
            rows.append({"declared_id": zid, "error": "non-numeric lo/hi"})
            continue
        bars = frames.get({"daily": 1440, "60m": 60, "15m": 15}.get(tf, 0), [])
        printed = [b[k] for b in bars for k in "ohlc"]
        on_chart = all(any(abs(x - p) <= p * LEVEL_FACT_TOL for p in printed) for x in (lo, hi))
        pool = blinded["seller_zones" if prefix == "SZ" else "buyer_zones"]
        hits = [e for e in pool if e["timeframe"] == tf and lo > 0 and hi > 0
                and abs(e["lo"] - lo) <= lo * ZONE_MATCH_TOL and abs(e["hi"] - hi) <= hi * ZONE_MATCH_TOL]
        best = min(hits, key=lambda e: abs(e["lo"] - lo) + abs(e["hi"] - hi)) if hits else None
        mapping[zid] = best["evidence_id"] if best else f"{prefix}-UNMATCHED-{n}"
        rows.append({"declared_id": zid, "timeframe": tf, "lo": lo, "hi": hi,
                     "edges_are_printed_prices": on_chart, "engine_match": best["evidence_id"] if best else None})

    def _walk(node: Any) -> Any:
        if isinstance(node, dict):
            return {k: _walk(v) for k, v in node.items()}
        if isinstance(node, list):
            return [_walk(v) for v in node]
        if isinstance(node, str) and node[:3] in ("BZ-", "SZ-"):
            return mapping.get(node, f"{node[:2]}-UNDECLARED")
        return node

    return _walk({k: v for k, v in decision.items() if k != "declared_zones"}), rows


class ResearchExchangeHost(ReplayFileExchangeHost):
    """File exchange that serves raw causal bars only and records research decisions."""

    def __init__(self, lab: Any, ctx: Any, session_id: str, **kwargs: Any) -> None:
        kwargs.setdefault("exchange_name", "research_exchange")
        kwargs.setdefault("max_charts_per_request", 4)
        kwargs["durable_request_ledger"] = True
        kwargs["pre_stage_candidates"] = False
        super().__init__(lab, ctx, session_id, **kwargs)
        self.record_dir = ctx.pilot_root / "host_state" / "research_records" / session_id
        self.guard = DecisionTurnGuard(ctx.pilot_root / "host_state", f"research_{session_id}")
        self.current_invocation: Dict[str, Any] = {}
        self._request_asks_for_data = False
        # (cutoff, symbol) -> timeframes: served but not yet shown, and shown to a later model call
        self._frames_pending: Dict[Any, set] = {}
        self._frames_shown: Dict[Any, set] = {}

    def mark_responses_shown(self) -> None:
        """Called before each model call: what was served earlier is now readable by the model."""
        for key, frames in self._frames_pending.items():
            self._frames_shown.setdefault(key, set()).update(frames)
        self._frames_pending.clear()

    def process_request_file(self, request_file: Path) -> Dict[str, Any]:
        try:
            raw = json.loads(Path(request_file).read_text(encoding="utf-8"))
            acts = raw.get("actions") if isinstance(raw, dict) else None
        except (OSError, ValueError):
            acts = None  # the parent reports the malformed file
        self._request_asks_for_data = isinstance(acts, list) and any(
            isinstance(a, dict) and a.get("op") in ("get_chart", "get_methodology") for a in acts)
        return super().process_request_file(request_file)

    def stage_step_state(self, *, reset_turn_counter: bool = True) -> Path:
        if reset_turn_counter:
            self.turn_request_count = 0
        unlock_inputs_for_staging(self.in_dir)
        for d in (self.in_dir, self.charts_dir, self.responses_dir, self.requests_dir, self.ack_dir):
            d.mkdir(parents=True, exist_ok=True)
        (self.in_dir / KNOWLEDGE).write_bytes((REPO_ROOT / "docs" / KNOWLEDGE).read_bytes())
        state = {
            "schema": "tradinglab.research_step.v1",
            "session_id": self.session_id,
            "step_index": self.step_index,
            "cutoff_ms": self.lab.cutoff,
            "cutoff_iso": _iso(self.lab.cutoff),
            "universe": [
                {"symbol": s["symbol"], "last_price": s.get("last_price"),
                 "discontinuities": len(self._causal_discontinuities(s["symbol"]))}
                for s in self.lab.catalog() if s.get("available")
            ],
            "your_previous_decisions": self.working_memory,
            "relevant_rules_digest": self._relevant_rules_digest(),
            "limits": {
                "max_actions_this_step": self.max_requests_per_turn,
                "remaining_actions": self.max_requests_per_turn - self.turn_request_count,
                "max_charts_per_request": self.max_charts_per_request,
                "max_bars_per_chart": self.max_bars_per_chart,
                "frames_minutes": [5, 15, 60, 1440],
            },
            "ops": {
                "get_chart": {"symbol": "US:XXX", "frame": 60, "limit": 80, "render_png": True,
                              "reason": "one short line: why you need this chart"},
                "get_methodology": {"rule_ids": ["zone.broken_high"]},
                "submit_decision": {"symbol": "US:XXX", "decision": "<object matching output_contract>"},
                "finish_step": {"cutoff": self.lab.cutoff},
            },
            "output_contract": {
                "required_fields": AI_OUTPUT_SCHEMA["required_fields"] + ["contract_version", "declared_zones"],
                "nested_schema": format_ai_output_contract_v2(),
                "declared_zones": [{"id": "BZ-1 (buyer) or SZ-1 (seller)", "side": "buyer|seller",
                                    "timeframe": "daily|60m", "lo": "float", "hi": "float"}],
                "evidence_ids": "your own BZ-*/SZ-* from declared_zones; PAT-FAKEY-1 only if you verified a completed "
                                "15m bullish fakey; MKT-OBS for conclusions you derive from bars and charts",
            },
        }
        path = self.in_dir / "step_state.json"
        atomic_write_json(path, state)
        lock_inputs_readonly(self.in_dir)
        return path

    def _execute_action(self, act: Dict[str, Any], req_id: str, idx: int) -> Dict[str, Any]:
        op = act.get("op") if isinstance(act, dict) else None
        if op == "get_chart":
            out = super()._execute_action(act, req_id, idx)
            chart = out["chart"]
            out["chart"] = {
                "symbol": chart["symbol"], "frame": chart["frame"], "columns": ",".join(COLUMNS),
                "bars": [",".join([datetime.fromtimestamp(b["t"] / 1000.0, tz=ET).strftime("%Y-%m-%d %H:%M"),
                                   *(repr(round(float(b[k]), 4)) for k in "ohlc"), str(int(b["v"]))]) for b in chart["bars"]],
            }
            self._frames_pending.setdefault((self.lab.cutoff, chart["symbol"]), set()).add(chart["frame"])
            return out
        if op == "get_methodology":
            return super()._execute_action(act, req_id, idx)
        if op == "submit_decision":
            return self._record_decision(act)
        if op == "finish_step":
            if self._request_asks_for_data:
                raise ValueError("finish_step refused: this request also asks for data, which arrives only in your next round")
            if int(act.get("cutoff", -1)) != self.lab.cutoff:
                raise ValueError("Stale cutoff in finish_step")
            self.lab.agent_cutoff = self.lab.cutoff
            self.lab.log("research_step_done", {"cutoff": self.lab.cutoff})
            return {"op": op, "ok": True}
        raise ValueError(f"Unauthorized or unknown operation in a research session: {op!r}")

    def _record_decision(self, act: Dict[str, Any]) -> Dict[str, Any]:
        symbol, decision = str(act.get("symbol", "")), act.get("decision")
        if symbol not in self.lab.feeds:
            raise ValueError(f"Unknown or unavailable symbol: {symbol}")
        if not isinstance(decision, dict):
            raise ValueError("decision must be a JSON object")
        case_id = f"s{self.step_index}-{symbol.replace(':', '_')}"
        sub = self.record_dir / "submissions" / f"{case_id}.json"
        try:
            self.guard.open_turn(case_id, self.lab.cutoff, 120.0, sub)
        except RuntimeError:
            raise ValueError("a decision for this symbol is already recorded at this cutoff") from None
        # Host-side detail never travels back to the model: it would reveal derived facts.
        try:
            cut = self.lab.cutoff
            frames = lab_frames(self.lab, symbol)
            blinded = build_blinded_ai_payload(symbol, frames, cut, ltf_frame=15)
            facts = build_host_structural_facts(frames, cut)
            obs = evaluate_v1_setup(symbol, frames, cut, ltf_frame=15)
            mapped, zone_rows = map_declared_zones(decision, blinded, frames)
            sub.parent.mkdir(parents=True, exist_ok=True)
            atomic_write_json(sub, mapped)
            outcome = self.guard.accept(case_id, self.current_invocation, {**blinded, "cutoff_ms": cut}, obs, facts)
            rep = outcome.report
            shown = sorted(self._frames_shown.get((cut, symbol), ()))
            rules = decision.get("mandatory_rule_evaluation")
            pattern_status = next((r.get("status") for r in rules if isinstance(r, dict)
                                   and r.get("rule_id") == "pattern.fakey"), None) if isinstance(rules, list) else None
            atomic_write_json(self.record_dir / f"{case_id}.json", {
                "case_id": case_id, "symbol": symbol, "cutoff_ms": cut,
                "model_submission": decision,
                "model_decision": str(decision.get("decision")),
                "gated_decision": outcome.gated_decision,
                "accepted": outcome.accepted,
                # Judged against engine zones, engine pattern and the k=1 swing reading: a failure here can be
                # a disagreement with the engine, not a chart-reading error.
                "engine_relative": {"valid_schema": getattr(rep, "valid_schema", False),
                                    "entailment": getattr(rep, "entailment_overall", None),
                                    "reasons": outcome.reasons,
                                    "override_reason": getattr(rep, "override_reason", None)},
                "zone_mapping": zone_rows,
                # Diagnostic only, not a gate: was the pattern called absent without its timeframe in view?
                "investigation": {"frames_shown_at_this_cutoff": shown, "pattern_fakey_status": pattern_status,
                                  "pattern_called_absent_without_15m": pattern_status == "NOT_MET" and 15 not in shown},
                "host_only": {"structure": {k: v["state"] for k, v in facts["frames"].items()},
                              "engine_status": obs.status, "engine_reason": obs.reason_code},
                "order_executed": False,
            })
        except Exception as exc:  # noqa: BLE001
            self.guard.fence(case_id, f"host_error:{type(exc).__name__}:{exc}")
            atomic_write_json(self.record_dir / f"{case_id}.error.json", {"error": f"{type(exc).__name__}: {exc}"})
            raise ValueError("decision could not be recorded (host error)") from None
        self.working_memory[symbol] = {"cutoff_iso": _iso(self.lab.cutoff), "decision": str(decision.get("decision")),
                                       "note": str(decision.get("explanation_ar", ""))[:300]}
        return {"op": "submit_decision", "ok": True, "recorded": True}

    def advance(self, minutes: int) -> bool:
        """Move the causal replay forward; the model's next step sees only newly closed bars."""
        target = self.lab.cutoff + minutes * 60_000
        moved = False
        while self.lab.cutoff < target:
            before = self.lab.cutoff
            self.lab.action({"op": "advance"})
            if self.lab.cutoff == before:
                break
            moved = True
        if moved:
            self.step_index += 1
            self.purge_step_artifacts()
        return moved


def stop_condition(inv: Dict[str, Any]) -> Optional[str]:
    """Reasons that stop the whole batch. Analytical errors are not among them."""
    if inv.get("served_model_verified") is False:
        return "served_model_unverified"
    if inv.get("harness") == "claude_code_cli":
        billing = inv.get("billing")
        if billing is None or billing["using_overage"]:
            return "billing_unverified_or_overage"
    for key, limit in ENVELOPE.items():
        if (inv.get(key) or 0) > limit:
            return f"resource_envelope_breach_{key}"
    return None


def audit_causality(host: ResearchExchangeHost) -> None:
    """Fail before a call if any served bar is not strictly older than the cutoff."""
    limit = datetime.fromtimestamp(host.lab.cutoff / 1000.0, tz=ET).strftime("%Y-%m-%d %H:%M")
    for path in host.responses_dir.glob("*.json"):
        for result in json.loads(path.read_text(encoding="utf-8")).get("results", []):
            if "Future data" in str(result.get("error", "")) or any(
                    str(bar).split(",")[0] >= limit for bar in (result.get("chart") or {}).get("bars", [])):
                raise RuntimeError(f"future_data_leak in {path.name}")


def build_prompt(host: ResearchExchangeHost, request_id: str, request_file: Path, readable: List[Path], last_round: bool,
                 round_label: str = "") -> str:
    return (
        "You are TradingLab Role B, investigating a historical market session with Abu Abdullah's V1 methodology.\n"
        "Research only: no orders exist. Read these files and nothing else:\n"
        + "".join(f"- {p}\n" for p in readable)
        + f"Then write exactly one JSON file to {request_file} :\n"
        f'{{"request_id": "{request_id}", "cutoff_ms": {host.lab.cutoff}, "actions": [{{"op": "...", ...}}]}}\n'
        "You choose which symbols to study and which timeframes to request. Responses arrive in your next round.\n"
        "Identify structure, zones and patterns yourself from the bars and charts.\n"
        "Owner V1 restriction: ENTER only when daily and 60m structure from confirmed swings is upward or a correction "
        "inside an upward structure; mixed, sideways or too-few swings is undetermined and blocks ENTER.\n"
        "explanation_ar must be Arabic in Abu Abdullah's terms.\n"
        "You decide which timeframes are needed. An established disqualifying condition may end the investigation: "
        "record it in disqualifying_conditions. Use NOT_MET or ABSENT only for something you checked and found absent. "
        "For something you did not investigate use INSUFFICIENT and start its basis with NOT_EXAMINED; use plain "
        "INSUFFICIENT when you looked and the evidence does not settle it. Take a final decision only after examining "
        "the evidence it depends on.\n"
        f"{round_label}This round is cut off after 120 seconds and nothing is kept if it is: read all files at once, "
        "reason briefly, keep every text field short, and decide only on symbols you actually examined.\n"
        + ("This is the LAST round of this step: anything you request now is never shown to you. Submit your decisions "
           "and finish_step now.\n" if last_round
           else "Never put finish_step in the same request as get_chart or get_methodology: their answers arrive only "
           "in your next round. Send finish_step after you have read them and submitted your decisions.\n")
    )


def run_investigation(host: ResearchExchangeHost, controller: Any, *, steps: int, rounds_per_step: int,
                      advance_minutes: int) -> Dict[str, Any]:
    """One model process per round; late, failed, wrong-model or out-of-scope rounds fence the step."""
    if controller is None:
        raise ValueError("an explicit execution harness is required; there is no default model call")
    if hasattr(controller, "preflight"):
        pre = controller.preflight()
        if not pre.get("ok"):
            raise RuntimeError(f"preflight failed; nothing was invoked: {pre}")
    summary: Dict[str, Any] = {"session_id": host.session_id, "steps": [], "stopped_reason": None, "orders_executed": 0}
    for _ in range(steps):
        cutoff, step = host.lab.cutoff, host.step_index
        host.stage_step_state()
        rounds: List[Dict[str, Any]] = []
        for r in range(rounds_per_step):
            remaining = getattr(controller, "max_calls", float("inf")) - getattr(controller, "calls_made", 0)
            step_left = min(rounds_per_step - r, remaining)
            last = step_left == 1
            request_id = f"{host.session_id}_s{step}_r{r}"
            request_file = host.requests_dir / f"{request_id}.json"
            readable = [host.in_dir / KNOWLEDGE, host.in_dir / "step_state.json",
                        *sorted(host.responses_dir.glob("*.json")), *sorted(host.charts_dir.glob("*.png"))]

            if remaining <= 0:
                summary["stopped_reason"] = "call_budget_reached"
                break
            audit_causality(host)
            host.mark_responses_shown()
            label = f"Calls left for this step, including this one: {step_left}. "
            if remaining != float("inf"):
                label += f"Calls left in the whole session: {remaining}. "

            def invoke(callback, request_id=request_id, request_file=request_file, readable=readable, last=last, label=label):
                inv = controller.invoke_once(
                    request_id, request_id, build_prompt(host, request_id, request_file, readable, last, label),
                    on_finish_or_timeout=callback, read_files=readable, write_file=request_file)
                stop = stop_condition(inv)
                if inv.get("ok") and stop:
                    inv = {**inv, "ok": False, "status": stop}
                host.current_invocation = inv
                return inv

            res = run_guarded_exchange_turn(host, cutoff, invoke, final_round=last)
            inv = res["invocation"]
            rounds.append({k: inv.get(k) for k in (
                "status", "latency_seconds", "input_tokens", "uncached_input_tokens", "cache_creation_input_tokens",
                "cache_read_tokens", "output_tokens", "thinking_blocks", "thinking_chars", "max_token_recoveries",
                "tool_calls_count", "num_turns", "observed_models", "billing")}
                | {"request_written": request_file.is_file(),
                   "request_bytes": request_file.stat().st_size if request_file.is_file() else 0})
            if not res["ok"]:
                summary["stopped_reason"] = f"invocation_{inv.get('status')}"
                break
            if res["finished"]:
                break
            if not request_file.is_file():
                host.fence_current_step("no_request_written")
                break
        summary["steps"].append({"step_index": step, "cutoff_ms": cutoff, "rounds": rounds,
                                 "finished": host.lab.agent_cutoff == cutoff})
        atomic_write_json(host.record_dir / "summary.json", summary)
        if summary["stopped_reason"] or len(summary["steps"]) >= steps:
            break
        # A new cutoff needs one call to ask for data and one to read it; never open a step that cannot do both.
        left = getattr(controller, "max_calls", float("inf")) - getattr(controller, "calls_made", 0)
        if left < 2:
            summary["stopped_reason"] = "too_few_calls_to_revisit" if left == 1 else "call_budget_reached"
            break
        if not host.advance(advance_minutes):
            break
    summary["decisions_recorded"] = len(list(host.record_dir.glob("s*-*.json")))
    atomic_write_json(host.record_dir / "summary.json", summary)
    return summary

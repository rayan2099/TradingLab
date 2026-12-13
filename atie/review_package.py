"""Post-run evidence: decision-by-decision audit, failure classification, cost and autonomy report, independent-review package.
Everything here is derived from the run's own records (journal, transcripts, ledger). Mechanical categories are assigned by rule; every judgment about
perception, knowledge, investigation or reasoning is left as PENDING_INDEPENDENT_REVIEW with the evidence pointers a reviewer needs. A mechanically
rejected decision is never counted against intelligence."""
from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List

from atie import contract as C
from atie.replay import is_tick, iso_et
from core.market_tools import MarketView

REF_OPS = [{"op": "structure", "frame": 60}, {"op": "structure", "frame": 1440}, {"op": "areas", "frame": 1440}, {"op": "shapes", "frame": 15, "n": 6}]


def _jsonl(p: Path) -> List[Dict[str, Any]]:
    return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()] if Path(p).exists() else []


def _classify_refusal(r: Dict[str, Any]) -> Dict[str, Any]:
    reasons, stage = r.get("reasons") or [], r.get("stage")
    text = " ".join(map(str, reasons))
    if stage == "trigger_verification":
        cat = "MECHANICAL_TRIGGER_VERIFICATION"
    elif stage == "ptdp":
        cat = "GATE_PTDP_REPORT_REJECTION"
    elif "not evaluated" in text or "REQUIREMENT is" in text or "DISQUALIFIER is" in text or "no rule assessed" in text:
        cat = "METHODOLOGICAL_GATE_REJECTION"
    elif "evidence ids" in text or "no evidence ids" in text or "symbol not in" in text or "unknown rule_id" in text or "vocabulary" in text:
        cat = "MECHANICAL_CONTRACT_REJECTION"
    else:
        cat = "RISK_GUARD_REJECTION"
    return {"category": cat, "counts_against_intelligence": False,
            "needs_review": "a reviewer decides whether the agent's omission or status was a methodological application failure; the host rejection itself is not an intelligence failure"
            if cat == "METHODOLOGICAL_GATE_REJECTION" else "mechanical or risk rejection; review only whether the gate itself was correct"}


def build(out: Path, data, cfg, win: Dict[str, Any], model, ex, res: Dict[str, Any], ledger_state: Dict[str, Any] | None) -> Dict[str, Any]:
    out = Path(out)
    journal = [json.loads(l) for l in (out / "journal.jsonl").read_text(encoding="utf-8").splitlines()]
    calls = _jsonl(out / "transcripts.jsonl")
    by_tick_calls, by_tick_events = defaultdict(list), defaultdict(list)
    for c in calls:
        by_tick_calls[c.get("tick")].append(c)
    exec_events = []
    for r in journal:
        t = r["payload"].get("tick")
        if t:
            by_tick_events[t].append(r)
        if r["kind"] in ("fill", "fill_refused", "outcome", "order_expired", "halt", "stop_tightened"):
            exec_events.append({"seq": r["seq"], "kind": r["kind"], **r["payload"]})
    planned = [t for t in data.event_times if is_tick(t, cfg.context.tick_minutes)]
    tick_rows, failures = [], []
    for t in planned:
        lab = iso_et(t)
        cs, evs = by_tick_calls.get(lab, []), by_tick_events.get(lab, [])
        outcome = next((r["payload"] for r in evs if r["kind"] == "tick"), None)
        parsed = []
        for c in cs:
            row = {"call": c["call"], "estimated_input_tokens": c.get("estimated_input_tokens"), "usage": c.get("usage"), "finish_reason": c.get("finish_reason"), "reserved_usd": c.get("reserved_usd")}
            if "transport_error" in c:
                row["form"] = "transport_error"; row["error"] = c["transport_error"]
            else:
                try:
                    form, obj = C.parse_reply(c["reply_text"]); row["form"] = form
                    row["requests" if form == "tools" else "decision"] = obj["requests"] if form == "tools" else obj
                except C.ContractError as e:
                    row["form"] = "malformed"; row["error"] = str(e); row["reply_head"] = (c.get("reply_text") or "")[:300]
            parsed.append(row)
        decision = next((r["payload"] for r in evs if r["kind"] == "decision"), None)
        focus = sorted(set((decision or {}).get("focus") or []))
        ref = {}
        for s in focus:
            if s in data.symbols:
                try:
                    v = MarketView(data.frames_at(s, t), s, t)
                    ref[s] = [x["results"][0] if isinstance(x, dict) and "results" in x else x for x in v.execute(REF_OPS)]
                except Exception as e:                         # a reference failure never changes the audit of the agent
                    ref[s] = {"engine_reference_error": str(e)[:200]}
        tick_rows.append({"tick": lab, "tick_ms": t, "executed": outcome is not None, "tick_outcome": outcome, "model_calls": parsed,
                          "decision_summary": decision, "journal_events": [{"seq": r["seq"], "kind": r["kind"], **r["payload"]} for r in evs if r["kind"] not in ("tick",)],
                          "engine_reference_for_review_only": ref,
                          "review_sheet": {k: "PENDING_INDEPENDENT_REVIEW" for k in ("perception", "knowledge_application", "investigation", "decision", "position_management")}})
        for r in evs:
            if r["kind"] == "entry_refused":
                failures.append({"tick": lab, "symbol": r["payload"].get("symbol"), "seq": r["seq"], "reasons": r["payload"].get("reasons"), **_classify_refusal(r["payload"])})
            elif r["kind"] == "malformed_reply":
                failures.append({"tick": lab, "seq": r["seq"], "category": "MECHANICAL_CONTRACT_FAILURE", "counts_against_intelligence": False, "error": r["payload"].get("error"),
                                 "needs_review": "format failure; whether it reflects model reasoning is not inferred"})
            elif r["kind"] == "citation_problems":
                failures.append({"tick": lab, "seq": r["seq"], "category": "CITATION_MECHANICAL_PROBLEM", "counts_against_intelligence": False, "problems": r["payload"].get("problems"),
                                 "needs_review": "knowledge retrieval vs application is a reviewer judgment"})
        for r in evs:
            if r["kind"] == "transport_error":
                failures.append({"tick": lab, "seq": r["seq"], "category": "INFRASTRUCTURE_PROVIDER_OR_TRANSPORT", "counts_against_intelligence": False, "error": r["payload"].get("error"), "needs_review": "none about intelligence"})
            elif r["kind"] == "host_exception":
                failures.append({"tick": lab, "seq": r["seq"], "category": "GATE_OR_HOST_IMPLEMENTATION_FAILURE", "counts_against_intelligence": False, "where": r["payload"].get("where"),
                                 "error": r["payload"].get("error"), "needs_review": "a host-side exception while handling the agent's output; inspect whether the agent's output was valid"})
        if outcome and outcome.get("kind") == "model_halted":
            failures.append({"tick": lab, "category": "INFRASTRUCTURE_OR_BUDGET_LIMIT", "counts_against_intelligence": False, "notes": outcome.get("notes")})
    ctx_full = sum(1 for c in calls for m in c.get("messages", []) if isinstance(m.get("content"), str) and m["content"].startswith("CONTEXT_FULL"))
    tool_refusals = Counter()
    for c in calls:
        last = (c.get("messages") or [{}])[-1].get("content", "")
        if isinstance(last, str) and last.startswith("RESULTS:"):
            try:
                for item in json.loads(last[8:]):
                    r = item.get("result", {})
                    if r.get("refused"):
                        tool_refusals[r["refused"]] += 1
                    elif r.get("ok") is False:
                        tool_refusals["error"] += 1
            except json.JSONDecodeError:
                pass
    audit = {"schema": "atie.decision_audit.v1", "run_class": cfg.run_class, "window": win, "planned_ticks": len(planned), "ticks": tick_rows, "execution_events": exec_events,
             "note": "engine_reference_for_review_only is computed after the fact from the same causal frames for the reviewer; the agent never saw it."}
    fail = {"schema": "atie.failure_classification.v1", "rules": ["Mechanical, gate and budget categories are assigned by rule and never count as intelligence failures.",
                                                                 "Perception, knowledge-retrieval, methodological-application, investigation and reasoning failures are NOT classified automatically: each tick's review_sheet is PENDING_INDEPENDENT_REVIEW."],
            "counts": dict(Counter(f["category"] for f in failures)), "items": failures, "tool_refusals": dict(tool_refusals), "context_full_incidents": ctx_full}
    usage = [c.get("usage") or {} for c in calls if "usage" in c]
    pin, pout = sum(int(u.get("prompt_tokens") or 0) for u in usage), sum(int(u.get("completion_tokens") or 0) for u in usage)
    ratios = [int(c["usage"].get("prompt_tokens") or 0) / max(1, int(c.get("estimated_input_tokens") or 1)) for c in calls if "usage" in c]
    st = ledger_state or {}
    cost = {"schema": "atie.cost_and_autonomy.v1", "authorization": st.get("active_authorization_id") or (st.get("consumed_authorization_ids") or [None])[-1],
            "cap_usd": cfg.budget.cap_usd, "max_calls": cfg.budget.max_calls, "actual_calls_billed": len(usage), "transport_failures": sum(1 for c in calls if "transport_error" in c),
            "ledger_committed_usd": st.get("committed_usd"), "ledger_requests_committed": st.get("requests_committed"), "remaining_budget_usd": round(cfg.budget.cap_usd - float(st.get("committed_usd") or 0), 6),
            "remaining_calls": cfg.budget.max_calls - int(st.get("requests_committed") or 0), "prompt_tokens": pin, "completion_tokens": pout,
            "reasoning_tokens": sum(int(((c.get("usage") or {}).get("completion_tokens_details") or {}).get("reasoning_tokens") or 0) for c in calls),
            "billed_over_estimated_input_max": round(max(ratios), 4) if ratios else None, "reservation_factor": cfg.context.provider_token_safety,
            "ticks_planned": len(planned), "ticks_completed": res["ticks"], "ticks_not_run": len(planned) - res["ticks"], "halt_reason": res.get("halt_reason"), "human_interventions": res["human_interventions"],
            "malformed_replies": ex.stats.get("malformed_replies", 0), "repair_calls": sum(1 for t in ex.ticks if t.kind in ("abstain_malformed",)) + sum(1 for t in tick_rows if any(p.get("form") == "malformed" for p in t["model_calls"])),
            "tool_requests": ex.stats.get("tool_requests", 0), "tool_refusals": dict(tool_refusals), "context_full_incidents": ctx_full,
            "entries_proposed": ex.stats.get("entries_proposed", 0), "entries_accepted": ex.stats.get("entries_accepted", 0), "entries_refused": ex.stats.get("entries_refused", 0),
            "fills": ex.stats.get("fills", 0), "closed_trades": ex.stats.get("closed_trades", 0), "stats": dict(ex.stats)}
    (out / "ATIE_001_DECISION_BY_DECISION_AUDIT.json").write_text(json.dumps(audit, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    review = {"schema": "atie.independent_review.v1", "note": "for a person who did not build or run the agent: challenges to the D-116 structure reading, downtrend refusals, refusals resting only on engineering readings. Nothing here changed a decision.",
              "items": [r["payload"] for r in journal if r["kind"] == "independent_review"]}
    (out / "ATIE_INDEPENDENT_REVIEW_ITEMS.json").write_text(json.dumps(review, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    (out / "ATIE_001_FAILURE_CLASSIFICATION.json").write_text(json.dumps(fail, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    (out / "ATIE_001_COST_AND_AUTONOMY_REPORT.json").write_text(json.dumps(cost, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    sums = {}
    for f in sorted(out.rglob("*")):
        if f.is_file() and f.name != "SHA256SUMS.txt":
            sums[str(f.relative_to(out))] = hashlib.sha256(f.read_bytes()).hexdigest()
    (out / "SHA256SUMS.txt").write_text("\n".join(f"{h}  {n}" for n, h in sums.items()) + "\n")
    return {"audit": audit, "failures": fail, "cost": cost}

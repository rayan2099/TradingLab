"""ATIE-002A offline readiness: runs the INTEGRATED system (calendar-correct replay, event monitor with wakes, verbatim-first knowledge, 2.0R gate, risk limits) on synthetic
fixtures with a scripted agent. No model, no paid call, no protected or vendor market data. The artifact records ids, counts, hashes and lengths of knowledge units, never their text.
Run: PYTHONDONTWRITEBYTECODE=1 .venv/bin/python scripts/atie_002a_readiness.py [--out DIR]"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "runtime"))
from atie.config import ATIEConfig  # noqa: E402
from atie.loop import Examination  # noqa: E402
from atie.models import BudgetedModel, ScriptedModel  # noqa: E402
from atie.replay import ReplayData  # noqa: E402
from atie.tests import fixtures as F  # noqa: E402
from core import knowledge_library as K  # noqa: E402
from ptdp import Gate, ReportStore  # noqa: E402

SYMS = ["AAA", "BBB", "CCC", "DDD", "EEE", "FFF"]
ARABIC = re.compile(r"[؀-ۿ]")
LIB = Path.home() / "TradingLab_Data" / "knowledge_library"


class ReadinessAgent:
    """Scripted, reads only the messages. Looks at the first event symbol, asks for its rule list, one knowledge search by rule id, and one area history. Never enters."""

    def __init__(self):
        self.calls, self.log = 0, []

    def __call__(self, messages, n):
        self.calls += 1
        brief = json.loads(messages[1]["content"])
        last = messages[-1]["content"]
        evs = (brief.get("events") or {}).get("batch") or []
        rounds_done = sum(1 for m in messages if m["role"] == "user" and m["content"].startswith("RESULTS:"))
        self.log.append({"brief_kind": brief.get("kind"), "n_events_in_request": len(evs), "request_chars": sum(len(m["content"]) for m in messages)})
        if evs and rounds_done == 0:
            e = evs[0]
            reqs = [{"tool": "market", "symbol": e["symbol"], "op": "candles", "frame": 15, "n": 3},
                    {"tool": "knowledge", "op": "search", "query": "buyer zone retest after close above", "rule_ids": ["zone.broken_high"]}]
            area = ((e.get("facts") or {}).get("areas") or [None])[0]
            if area:
                reqs.append({"tool": "area_history", "symbol": e["symbol"], "frame": (e["facts"] or {}).get("frame", 1440), "origin": area["origin_candle"], "limit": 5})
            reqs.insert(2, {"tool": "events", "limit": 5})
            return json.dumps({"requests": reqs[:4]})
        return json.dumps({"summary": "reviewed", "focus": [], "uncertainty": {"kind": "NONE"}, "notes_for_next_tick": "n"})


def delivered_units(messages):
    out = []
    for m in messages:
        if m["role"] == "user" and m["content"].startswith("RESULTS:"):
            for it in json.loads(m["content"][8:]):
                r = it.get("request", {})
                if r.get("tool") == "knowledge":
                    for u in (it.get("result") or {}).get("results", []):
                        if isinstance(u, dict) and "unit_id" in u:
                            out.append(u)
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default=str(ROOT / "artifacts" / "atie_002a_readiness"))
    out = Path(ap.parse_args().out); out.mkdir(parents=True, exist_ok=True)
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT, capture_output=True, text=True).stdout.strip())
    td = Path(tempfile.mkdtemp())
    for i, s in enumerate(SYMS):
        F.make_symbol(td / "data", s, 40 + i, days=30)
    data = ReplayData(td / "data", SYMS)
    lib = K.load_library(LIB) if (LIB / "units.jsonl").exists() else None
    cfg = ATIEConfig()
    cfg.monitor.enabled, cfg.monitor.wake_enabled = True, True
    agent = ReadinessAgent()
    seen_messages = []

    def script(messages, n):
        seen_messages.append(json.loads(json.dumps(messages)))
        return agent(messages, n)
    ex = Examination(cfg, data, lib, BudgetedModel(ScriptedModel(script)), td / "out", Gate(ReportStore(td / "ptdp"), protocols={"atie-001": {"id": "atie-001"}}), max_ticks=20)
    res = ex.run()
    rep = ex.monitor_report

    wake_table = [{"tick_et": r["payload"]["tick"][5:16], "kinds": sorted({ex.monitor.ledger[i]["kind"] for i in r["payload"]["events_delivered"]})} for r in ex.journal.rows if r["kind"] == "wake"]
    wake_reqs = [m for m in seen_messages if json.loads(m[1]["content"]).get("kind") == "event_wake"]
    knowledge = {}
    for m in seen_messages:
        for u in delivered_units(m):
            knowledge[u["unit_id"]] = u
    arabic_verbatim = [u for u in knowledge.values() if u.get("authority") == "AA_ORIGINAL" and ARABIC.search(u.get("text", ""))]
    ev_in_requests = sum(len((json.loads(m[1]["content"]).get("events") or {}).get("batch") or []) for m in seen_messages if not m[-1]["content"].startswith("RESULTS:"))
    area_hist = sum(1 for m in seen_messages for it in (json.loads(x["content"][8:]) for x in m if x["role"] == "user" and x["content"].startswith("RESULTS:")) for r in it
                    if r.get("request", {}).get("tool") == "area_history" and r["result"].get("ok"))
    per_call = 31000 * 0.30 / 1e6 + 4096 * 1.20 / 1e6
    cx, mc = cfg.context, cfg.monitor
    sched_ticks_5_sessions = 5 * 6
    worst_sched_calls = sched_ticks_5_sessions * (cx.max_tool_rounds + 2)
    evidence = {
        "schema": "atie_002a_readiness.v1", "integrated_commit": head, "worktree_dirty_tracked_files": dirty,
        "data": "synthetic fixtures (6 symbols x 30 sessions); no vendor or protected data", "model": "ScriptedModel: no inference, USD 0.00",
        "run": {"ticks": res["ticks"], "wakes": rep["wakes"], "model_calls_scripted": agent.calls, "journal_ok": res["journal_ok"], "ptdp_chain_ok": res["ptdp_chain_ok"]},
        "monitoring_coverage": rep["coverage"], "events": {k: rep[k] for k in ("events_observed", "unique_events", "by_kind", "duplicates_dropped", "delivered", "investigated", "qualified", "executed")},
        "missed_or_dropped": {k: rep[k] for k in ("missed_expired_unseen", "missed_expired_budget_blocked", "missed_evicted_unseen", "delivered_not_investigated", "blocked_by_budget_or_limit")},
        "dispositions": rep["dispositions_at_report"], "investigation_latency_min": rep["investigation_latency_min"], "symbol_examination_split": rep["symbol_examination_split"],
        "wake_table": wake_table, "delivered_by_kind_and_frame": rep["delivered_by_kind_and_frame"],
        "wake_limits": {k: getattr(mc, k) for k in ("min_wake_gap_minutes", "max_wakes_per_day", "max_events_per_batch", "wake_tool_rounds", "max_wake_calls_total", "max_wake_usd", "freshness_minutes")},
        "knowledge_delivery": {"library_loaded": lib is not None, "units_delivered_in_model_requests": len(knowledge), "arabic_teacher_verbatim_units": len(arabic_verbatim),
                               "units": [{"unit_id": u["unit_id"], "authority": u["authority"], "answer_role": u.get("answer_role"), "chars": len(u.get("text", "")),
                                          "sha256_16": hashlib.sha256(u.get("text", "").encode()).hexdigest()[:16], "text_equals_library": bool(lib and lib.units[u["unit_id"]]["text"] == u["text"])} for u in list(knowledge.values())[:12]]},
        "request_content": {"wake_requests": len(wake_reqs), "event_items_shown_in_requests": ev_in_requests, "area_history_answers_in_requests": area_hist,
                            "market_candle_answers_in_requests": sum(1 for m in seen_messages for x in m if x["role"] == "user" and x["content"].startswith("RESULTS:") and '"op":"candles"' in x["content"] or False)},
        "risk_controls_in_force": {"long_only": cfg.portfolio.long_only, "risk_per_trade": cfg.portfolio.risk_per_trade, "max_stop_pct": cfg.portfolio.max_stop_pct, "hard_drawdown": cfg.portfolio.hard_drawdown,
                                   "max_open_positions": cfg.portfolio.max_open_positions, "max_gross_exposure_pct": cfg.portfolio.max_gross_exposure_pct, "min_gross_rr_OWNER_ECONOMIC_POLICY": cfg.portfolio.min_gross_rr},
        "maximum_execution_cost_usd": {
            "per_call_worst_case": round(per_call, 6), "basis": "31,000 input tokens x 0.30/M + 4,096 output tokens x 1.20/M (DeepSeek Flash prices used in ATIE-001), no cache credit",
            "scheduled_calls_worst_case_5_sessions_30_ticks": worst_sched_calls, "scheduled_usd_worst_case": round(worst_sched_calls * per_call, 3),
            "wake_calls_cap": mc.max_wake_calls_total, "wake_usd_cap_config": mc.max_wake_usd, "wake_usd_worst_case_at_call_cap": round(mc.max_wake_calls_total * per_call, 3),
            "wake_usd_hard_bound": round(mc.max_wake_usd + (mc.wake_tool_rounds + 2) * per_call, 3), "wake_usd_hard_bound_basis": "the USD cap is checked before a wake, so one wake (wake_tool_rounds + 2 calls at worst case) can overshoot it",
            "observed_atie_001": {"calls": 77, "usd": 0.2079, "usd_per_call": round(0.2079 / 77, 5)},
            "note": "the owner sets the call and USD ceiling; the ledger refuses beyond it. wake spending stops at min(max_wake_calls_total, max_wake_usd)."}}
    (out / "READINESS.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=1))
    print(json.dumps({k: evidence[k] for k in ("integrated_commit", "run", "monitoring_coverage", "missed_or_dropped", "investigation_latency_min", "symbol_examination_split", "request_content")}, ensure_ascii=False, indent=1))
    print("knowledge:", evidence["knowledge_delivery"]["units_delivered_in_model_requests"], "units;", evidence["knowledge_delivery"]["arabic_teacher_verbatim_units"], "Arabic verbatim")
    return evidence


if __name__ == "__main__":
    main()

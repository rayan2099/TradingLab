"""Offline before/after reproduction of the production-path deficiencies found after the TL-INT-48 sitting (docs/atie/PRODUCTION_INTELLIGENCE_CORRECTION.md).

Scripted stand-ins only: NO model, NO network, NO paid inference, NO exam material. The scenarios are newly generated synthetic fixtures (two synthetic symbols, atie/tests/fixtures.py).
Every number printed is measured from the real production loop (`atie.loop.Examination`) driven by a scripted reply function; nothing here shows how a real model behaves.
Usage: python3 -IB scripts/production_intelligence_repro.py OUT.json"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "runtime", ROOT / "core"):
    sys.path.insert(0, str(p))

from atie.contract import CANDLE_ID                         # noqa: E402
from atie.tests import agents as A                          # noqa: E402
from atie.config import ATIEConfig                          # noqa: E402
from atie.tests.test_atie import build, run as _run         # noqa: E402


def run(td, script, **kw):
    return _run(td, script, cfg=ATIEConfig(), **kw)          # production defaults (corrections ON)


def payloads(ex, kind):
    return [r["payload"] for r in ex.journal.rows if r["kind"] == kind]


def s1_premature_no_trade():
    """The agent names a symbol in `focus` and declares CONFIRMED_NEGATIVE without requesting any market evidence for it."""
    with tempfile.TemporaryDirectory() as d:
        td = Path(d)
        def agent(m, n):
            return json.dumps({"summary": "AAA looked unattractive; nothing to do", "focus": ["AAA"], "uncertainty": {"kind": "CONFIRMED_NEGATIVE", "missing": []}, "notes_for_next_tick": "n"})
        ex, res, _, _ = run(td, agent, max_ticks=3)
        dec = payloads(ex, "decision")
        return {"calls_per_tick": [t.calls for t in ex.ticks], "tool_rounds_per_tick": [t.tool_rounds for t in ex.ticks], "evidence_seen": [x["evidence_seen"] for x in dec],
                "coverage_nudges": ex.stats.get("coverage_nudges", 0), "decision_basis_recorded": all("basis" in x for x in dec),
                "basis_labels": [x.get("basis", {}).get("label") for x in dec]}


def s2_unrequested_evidence_then_investigation():
    """Evidence is available (tools exist) but unrequested. A neutral follow-up is offered once; the agent may use it."""
    with tempfile.TemporaryDirectory() as d:
        td = Path(d)
        seen_messages = []
        def agent(m, n):
            seen_messages.append([x["content"] for x in m])
            last = m[-1]["content"]
            if last.startswith("RESULTS:"):
                return json.dumps({"summary": "after looking at AAA candles: no setup", "focus": ["AAA"], "uncertainty": {"kind": "CONFIRMED_NEGATIVE", "missing": []}, "notes_for_next_tick": "n"})
            if last.startswith("COVERAGE_FACTS"):
                return json.dumps({"requests": [{"tool": "market", "symbol": "AAA", "op": "candles", "frame": 15, "n": 4}]})
            return json.dumps({"summary": "AAA nothing", "focus": ["AAA"], "uncertainty": {"kind": "CONFIRMED_NEGATIVE", "missing": []}, "notes_for_next_tick": "n"})
        ex, res, _, _ = run(td, agent, max_ticks=2)
        dec = payloads(ex, "decision")
        followups = [c[-1] for c in seen_messages if c[-1].startswith("COVERAGE_FACTS")]
        results_msgs = [c[-1] for c in seen_messages if c[-1].startswith("RESULTS:")]
        return {"calls_per_tick": [t.calls for t in ex.ticks], "tool_rounds_per_tick": [t.tool_rounds for t in ex.ticks], "followup_sent": len(followups), "followup_text_head": (followups[0][:240] if followups else None),
                "evidence_delivered_in_constructed_message": bool(results_msgs and CANDLE_ID.findall(results_msgs[0])), "evidence_seen": [x["evidence_seen"] for x in dec],
                "basis_labels": [x.get("basis", {}).get("label") for x in dec]}


def s3_evidenced_decision_not_nudged():
    """The agent examined the symbol it names: no follow-up, no extra call (the correction must not force tools)."""
    with tempfile.TemporaryDirectory() as d:
        td = Path(d)
        def agent(m, n):
            if m[-1]["content"].startswith("RESULTS:"):
                return json.dumps({"summary": "AAA 15m candles read; no setup", "focus": ["AAA"], "uncertainty": {"kind": "CONFIRMED_NEGATIVE", "missing": []}})
            return json.dumps({"requests": [{"tool": "market", "symbol": "AAA", "op": "candles", "frame": 15, "n": 4}]})
        ex, res, _, _ = run(td, agent, max_ticks=2)
        return {"calls_per_tick": [t.calls for t in ex.ticks], "coverage_nudges": ex.stats.get("coverage_nudges", 0), "basis_labels": [x.get("basis", {}).get("label") for x in payloads(ex, "decision")]}


def s4_entry_with_unshown_evidence_ids():
    """A real entry written with candle ids the model was never shown. Before: refused and the tick ends. After: one exact repair message; no price is touched by the host."""
    with tempfile.TemporaryDirectory() as d:
        td = Path(d)
        data = build(td)
        class Repairs(A.EnterOnce):
            def __call__(self, m, n):
                last = m[-1]["content"]
                if last.startswith("ENTRY_NOT_ACCEPTABLE"):
                    self.evidence_override = None
                    self.entered = False
                    self.repair_text = last
                    return super().__call__(m, n)
                return super().__call__(m, n)
        agent = Repairs(data, "AAA", 20, evidence_override=["15m:2026-03-02T10:00"], bad_unit=False)
        ex, res, _, _ = run(td, agent, data=data, max_ticks=21)
        ref = payloads(ex, "entry_refused")
        return {"entries_proposed": ex.stats["entries_proposed"], "entries_accepted": ex.stats["entries_accepted"], "entry_repair_rounds": ex.stats.get("entry_repair_rounds", 0),
                "entry_refused_reasons": [r["reasons"] for r in ref][:2], "repair_message_head": getattr(agent, "repair_text", "")[:260],
                "raw_replies_journaled": len(payloads(ex, "model_reply"))}


def s5_malformed_reply_raw_preserved():
    with tempfile.TemporaryDirectory() as d:
        td = Path(d)
        long_bad = '{"summary":"' + ("x" * 900) + '","summary":"dup"}'
        ex, res, _, _ = run(td, lambda m, n: long_bad, max_ticks=1)
        mal = payloads(ex, "malformed_reply")
        return {"malformed_records": len(mal), "raw_chars_kept": [len(x.get("raw") or x.get("raw_head") or "") for x in mal], "raw_full_field_present": all("raw" in x for x in mal),
                "raw_sha256_recorded": all("raw_sha256" in x for x in mal), "reply_chars": len(long_bad)}


def s6_tool_requests_are_journaled():
    with tempfile.TemporaryDirectory() as d:
        td = Path(d)
        def agent(m, n):
            if m[-1]["content"].startswith("RESULTS:"):
                return json.dumps({"summary": "read", "focus": ["BBB"], "uncertainty": {"kind": "NONE"}})
            return json.dumps({"requests": [{"tool": "market", "symbol": "BBB", "op": "structure", "frame": 60}, {"tool": "knowledge", "op": "search", "query": "buyer zone"}]})
        ex, res, _, _ = run(td, agent, max_ticks=2)
        t = payloads(ex, "tick")
        return {"tick_record_keys": sorted(t[0].keys()), "tool_requests_in_journal": any("tool_requests" in x for x in t), "tool_requests_first_tick": t[0].get("tool_requests")}


def main(out):
    r = {"s1_premature_no_trade_unexamined_focus": s1_premature_no_trade(), "s2_unrequested_evidence_then_investigation": s2_unrequested_evidence_then_investigation(),
         "s3_evidenced_decision_not_nudged": s3_evidenced_decision_not_nudged(), "s4_entry_with_unshown_evidence_ids": s4_entry_with_unshown_evidence_ids(),
         "s5_malformed_reply_raw_preserved": s5_malformed_reply_raw_preserved(), "s6_tool_requests_are_journaled": s6_tool_requests_are_journaled(),
         "note": "scripted stand-ins on synthetic fixtures; measures the production loop's handling, not a model's behaviour"}
    Path(out).write_text(json.dumps(r, indent=1, ensure_ascii=False))
    print(json.dumps(r, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "repro.json")

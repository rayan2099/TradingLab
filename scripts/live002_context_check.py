"""Offline context measurement on the preserved ATIE-002A-LIVE-002 records. NOT a replay and NOT a model run: no network, no provider, nothing written into the preserved evidence.

For every recorded review the opening brief is rebuilt by the chosen code tree from the recorded state (earlier journal decisions, the recorded event batch and queue counts, a flat account) and bars at or
before that review's cutoff. With the code that ran, the rebuilt text must equal the recorded one byte for byte (that validates the rebuild). Then the 2026-12-08 10:30 META review is re-executed with its three
recorded replies; past the record, FIXED STAND-IN replies (not a model) use the follow-up to request daily and 60m levels, which shows whether such a round fits.

Usage: python3 -IB scripts/live002_context_check.py CODE_ROOT RECORDS_DIR OUT.json"""
import json
import sys
import tempfile
from datetime import datetime
from pathlib import Path

code, records, out_path = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(sys.argv[3])
for p in (code, code / "runtime", code / "core"):
    sys.path.insert(0, str(p))

from atie import context as CTX                                         # noqa: E402
from atie.config import ATIEConfig                                      # noqa: E402
from atie.loop import SYSTEM, Examination                               # noqa: E402
from atie.models import BudgetedModel, Completion                       # noqa: E402
from atie.replay import ReplayData                                      # noqa: E402
from core.ai_decision_provider import estimate_tokens                   # noqa: E402
from core.knowledge_library import load_library                         # noqa: E402
from ptdp import Gate, ReportStore                                      # noqa: E402

SYMS = ["AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL"]
META_TICK = "2026-12-08T10:30:00-05:00"
T = [json.loads(l) for l in (records / "transcripts.jsonl").open(encoding="utf-8")]
J = [json.loads(l) for l in (records / "journal.jsonl").open(encoding="utf-8")]
data = ReplayData(Path.home() / "TradingLab_Data" / "alpaca_sip_live002", SYMS)
library = load_library(Path.home() / "TradingLab_Data" / "knowledge_library")
reviews = []                                                             # (tick, recorded calls) in order
for x in T:
    if not reviews or reviews[-1][0] != x["tick"]:
        reviews.append((x["tick"], []))
    reviews[-1][1].append(x)


def ms(tick):
    return int(datetime.fromisoformat(tick).timestamp() * 1000)


def dumps(v):
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"))


class Monitor:                                                           # only what brief() reads, with the recorded values
    def __init__(self, recorded):
        self.recorded = recorded

    def undelivered(self):
        return [None] * self.recorded["events"]["still_queued_not_shown"]

    def retrievable_counts(self):
        return self.recorded["events"]["retrievable_not_proactively_delivered"]


def rebuild(i, model):
    """An Examination in the recorded state just before review i, and the arguments of its brief."""
    tick, calls = reviews[i]
    recorded = json.loads(calls[0]["messages"][1]["content"])
    out_dir = Path(tempfile.mkdtemp())
    ex = Examination(ATIEConfig(), data, library, model, out_dir, Gate(ReportStore(out_dir / "ptdp")))
    ex.journal.rows = [r for r in J if r["kind"] == "decision" and r["payload"]["tick"] < tick]
    if ex.journal.rows:
        stored = ex.journal.rows[-1]["payload"]["observations_checked"]
        ex.last_claim_check = [c for c in stored if c["verdict"] in ("contradicted", "malformed") or str(c["verdict"]).startswith("rejected")]
    if i:
        sc = CTX.structure_context(data, ms(reviews[i - 1][0]), None)
        ex.prev_struct = {s: {k: v for k, v in row.items() if k in ("60m", "1d")} for s, row in sc.items()}
    ex.monitor = Monitor(recorded)
    events = recorded["events"]["batch"]
    return ex, ms(tick), recorded["limits"]["tool_rounds"], events, recorded["kind"] == "event_wake", calls[0]["messages"][1]["content"]


class Quiet:
    name = "none"

    def complete(self, m, mx):
        raise AssertionError("not called")


rows, biggest = [], None
for i, (tick, calls) in enumerate(reviews):
    ex, t, rounds, events, wake, recorded_text = rebuild(i, BudgetedModel(Quiet()))
    text = ex.brief(t, rounds, events, wake)
    b = json.loads(text)
    parts = {k: estimate_tokens(dumps(v)) for k, v in b.items()}
    parts["system prompt"] = estimate_tokens(SYSTEM)
    row = {"review": tick, "opening_tokens": estimate_tokens(SYSTEM + "\n" + text), "recorded_opening_tokens": estimate_tokens(SYSTEM + "\n" + recorded_text),
           "identical_to_recorded": text == recorded_text, "parts": parts}
    budget = [r["payload"] for r in ex.journal.rows if r["kind"] == "context_budget"]
    if budget:
        row["left_out_for_reserve"], row["over_reserve"] = budget[-1]["items_left_out_for_reserve"], budget[-1]["over_reserve"]
    rows.append(row)

# ---------------------------------------------------------------- the META review
i = [t for t, _ in reviews].index(META_TICK)
recorded_calls = reviews[i][1]
sent = []
STAND_IN = {"follow_up": {"requests": [{"tool": "market", "symbol": "META", "op": "pivots", "frame": 1440, "limit": 20}, {"tool": "market", "symbol": "META", "op": "nearby", "frame": 60}]},
            "final": {"summary": "fixed stand-in reply, not a model: it takes no position", "focus": ["META"], "uncertainty": {"kind": "NONE"}}}
roles = []


class Recorded:
    name = "recorded-then-stand-in"

    def complete(self, messages, max_output_tokens):
        n = len(sent)
        sent.append([dict(m) for m in messages])
        last = messages[-1]["content"]
        if n < len(recorded_calls):
            text, role = recorded_calls[n]["reply_text"], "recorded reply"
        elif last.startswith(("INVESTIGATE_NOW", "COVERAGE_FACTS")):
            text, role = json.dumps(STAND_IN["follow_up"]), "stand-in: level search"
        else:
            text, role = json.dumps(STAND_IN["final"]), "stand-in: decision"
        roles.append(role)
        return Completion(text, {"prompt_tokens": estimate_tokens("\n".join(m["content"] for m in messages)), "completion_tokens": estimate_tokens(text)})


model = BudgetedModel(Recorded())
ex, t, rounds, events, wake, _ = rebuild(i, model)
o = ex.run_tick(t, 13, events, wake=wake)
steps = []
for n, msgs in enumerate(sent):
    last = msgs[-1]["content"]
    steps.append({"call": n + 1, "request_tokens": model.estimate(msgs), "free_after": model.input_bound - model.estimate(msgs), "ends_with": last.split(":")[0] if not last.startswith("{") else "brief",
                  "reply": roles[n]})
results = [m["content"] for m in (sent[-1] if sent else []) if m["content"].startswith("RESULTS:")]
last_round = json.loads(results[-1][len("RESULTS:"):]) if results else []
meta = {"review": META_TICK, "input_limit": model.input_bound, "calls": steps, "outcome": o.kind, "run_halt": ex.halt_reason,
        "follow_up_sent": any(m[-1]["content"].startswith(("INVESTIGATE_NOW", "COVERAGE_FACTS")) for m in sent),
        "follow_up_round_delivered": [{"op": r["request"].get("op"), "frame": r["request"].get("frame"), "ok": r["result"].get("ok", True) is not False, "tokens": estimate_tokens(dumps(r["result"]))} for r in last_round] if len(sent) > len(recorded_calls) + 1 else [],
        "context_records": [r["payload"].get("path") for r in ex.journal.rows if r["kind"] == "context_bound"]}
res = {"code_tree": code.name, "note": "rebuild from preserved records; not a replay, no model", "reviews": rows,
       "summary": {"reviews": len(rows), "identical_to_recorded": sum(r["identical_to_recorded"] for r in rows), "opening_tokens_min": min(r["opening_tokens"] for r in rows),
                   "opening_tokens_mean": round(sum(r["opening_tokens"] for r in rows) / len(rows)), "opening_tokens_max": max(r["opening_tokens"] for r in rows)},
       "meta_review": meta}
out_path.write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
print(json.dumps({"summary": res["summary"], "meta_review": meta, "peak_parts": max(rows, key=lambda r: r["opening_tokens"])["parts"], "left_out": [r.get("left_out_for_reserve") for r in rows]}, indent=1))

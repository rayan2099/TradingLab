"""Single-review reproduction of ATIE-002A-LIVE-002 from the preserved records. NOT a replay and NOT a model run: no network, no provider, no paid inference.

One recorded review is re-executed through the loop of a chosen code tree: the recorded brief and the recorded model replies are fed back in order, the tools read only bars at or before that review's cutoff
from the data already on this machine, and the messages the loop builds are compared with the messages recorded at the time. It never writes into the preserved evidence.

Usage: python3 -IB scripts/live002_review_reproduction.py CODE_ROOT RECORDS_DIR TICK_ET [OUT.json]
e.g.   ... . artifacts/atie_002a_live_002 2026-12-08T10:30:00-05:00"""
import json
import sys
import tempfile
from datetime import datetime
from pathlib import Path

code, records, tick = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), sys.argv[3]
for p in (code, code / "runtime", code / "core"):
    sys.path.insert(0, str(p))

from atie.config import ATIEConfig                                      # noqa: E402
from atie.loop import Examination                                       # noqa: E402
from atie.models import BudgetedModel, Completion                       # noqa: E402
from atie.replay import ReplayData                                      # noqa: E402
from core.ai_decision_provider import estimate_tokens                   # noqa: E402
from core.knowledge_library import load_library                         # noqa: E402
from ptdp import Gate, ReportStore                                      # noqa: E402

SYMS = ["AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL"]
rec = [x for x in (json.loads(l) for l in (records / "transcripts.jsonl").open(encoding="utf-8")) if x.get("tick") == tick]
assert rec, "no recorded calls for that review"
brief_text = rec[0]["messages"][1]["content"]
sent = []


class Recorded:
    name = "recorded-replies"

    def complete(self, messages, max_output_tokens):
        i = len(sent)
        sent.append([dict(m) for m in messages])
        if i < len(rec):
            text = rec[i]["reply_text"]
        else:                                                           # past the recorded conversation: a fixed neutral stand-in so the review can end. It is NOT the model.
            text = json.dumps({"summary": "stand-in: no recorded reply exists past this point", "focus": [], "uncertainty": {"kind": "NONE"}})
        return Completion(text, {"prompt_tokens": estimate_tokens("\n".join(m["content"] for m in messages)), "completion_tokens": estimate_tokens(text)})


cut = int(datetime.fromisoformat(tick).timestamp() * 1000)
data = ReplayData(Path.home() / "TradingLab_Data" / "alpaca_sip_live002", SYMS)
cfg = ATIEConfig()
out_dir = Path(tempfile.mkdtemp())
model = BudgetedModel(Recorded(), input_bound=cfg.context.max_input_tokens_per_call)
ex = Examination(cfg, data, load_library(Path.home() / "TradingLab_Data" / "knowledge_library"), model, out_dir, Gate(ReportStore(out_dir / "ptdp")))
ex.brief = lambda *a, **k: brief_text
events = (json.loads(brief_text).get("events") or {}).get("batch") or []
o = ex.run_tick(cut, 13, events)

calls = []
for i, msgs in enumerate(sent):
    calls.append({"call": i + 1, "estimated_input_tokens": model.estimate(msgs), "messages": len(msgs),
                  "identical_to_recorded": i < len(rec) and [m["content"] for m in msgs] == [m["content"] for m in rec[i]["messages"]],
                  "last_message_head": msgs[-1]["content"][:60]})
dec = [r["payload"] for r in ex.journal.rows if r["kind"] == "decision"]
result = {"code_tree": code.name, "review": tick, "input_limit": model.input_bound, "recorded_calls": len(rec), "calls_built": calls, "outcome": o.kind, "notes": o.notes, "halt_reason_for_run": ex.halt_reason,
          "decision_journaled": bool(dec), "investigation": (dec[0].get("investigation") if dec else None),
          "other_journal_records": [r["kind"] for r in ex.journal.rows if r["kind"] != "decision"]}
extra = [m for m in sent[len(rec):]]
if extra:
    result["first_message_beyond_the_record"] = extra[0][-1]["content"][:900]
text = json.dumps(result, indent=1, ensure_ascii=False)
if len(sys.argv) > 4:
    Path(sys.argv[4]).write_text(text, encoding="utf-8")
print(text)

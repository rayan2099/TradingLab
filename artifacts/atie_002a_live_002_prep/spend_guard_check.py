"""Offline check of the ATIE-002A-LIVE-002 spending safeguards with the real ledger and BudgetedModel and a fake provider that bills the worst case. No network, no key."""
import json, math, sys, tempfile
from pathlib import Path
from atie.models import BudgetedModel, Completion, BudgetBreach
from core.ai_decision_provider import BudgetReservationLedger
PRICE = {"input_cache_miss": 0.30, "output": 1.20}; CAP, MAX_CALLS, BOUND, OUT = 3.00, 300, 31000, 4096
one = BOUND / 1e6 * 0.30 + OUT / 1e6 * 1.20
def run(prompt_chars, bill_full_output, label):
    class Fake:
        name = "fake"
        def complete(self, m, mx):
            est = m_est[0]
            return Completion("{}", {"prompt_tokens": math.ceil(est * 1.1), "completion_tokens": mx if bill_full_output else 1200, "total_tokens": 0})
    d = Path(tempfile.mkdtemp())
    led = BudgetReservationLedger(d / "l.json")
    m = BudgetedModel(Fake(), ledger=led, auth_id="CHECK-" + label, cap_usd=round(CAP - one, 6), max_calls=MAX_CALLS, pricing=PRICE, safety=1.10, input_bound=BOUND)
    msgs = [{"role": "user", "content": "x " * (prompt_chars // 2)}]
    m_est = [m.estimate(msgs)]
    n = 0; why = None
    while True:
        try:
            m.complete(msgs, OUT); n += 1
        except BudgetBreach as e:
            why = str(e)[:90]; break
    j = json.loads((d / "l.json").read_text()); m.close()
    return {"case": label, "estimated_input_tokens": m_est[0], "calls_made": n, "committed_usd": j["committed_usd"], "stopped_by": why, "within_usd_3": j["committed_usd"] <= CAP, "within_300": n <= MAX_CALLS}
big = None
for chars in range(20000, 200000, 1000):
    probe = BudgetedModel(type("P", (), {"name": "p"})(), input_bound=BOUND)
    if probe.estimate([{"role": "user", "content": "x " * (chars // 2)}]) * 1.1 > BOUND:
        break
    big = chars
r = [run(big, True, "worst_input_worst_output"), run(20000, False, "small_prompt_typical_output")]
print(json.dumps({"one_max_call_usd": round(one, 6), "ledger_cap_usd": round(CAP - one, 6), "cases": r}, indent=1))

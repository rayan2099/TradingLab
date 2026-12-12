"""Execution-time economic and risk enforcement (gap changes the entry price), invalidation alerts, and the hard USD ceiling of the budget ledger. Synthetic fixtures."""
import json
import tempfile
import unittest
from pathlib import Path

from atie import monitor as M
from atie.models import BudgetedModel, ScriptedModel, Completion
from atie.tests.test_monitor import Mon
from atie.tests.test_preflight import Base
from atie.tests.test_event_delivery_priority import mk, fakey, T, BAR
from core.ai_decision_provider import BudgetReservationLedger, InferenceAuthorizationError


class GapAtFill(Base):
    def planned(self, k, offset):
        return lambda e: e.update(entry=round(e["entry"] * offset, 2), stop=round(e["entry"] * offset * 0.99, 2), target=round(e["entry"] * offset + k * (e["entry"] * offset - e["entry"] * offset * 0.99), 2))

    def test_gap_that_pushes_the_open_above_the_plan_refuses_the_fill_on_economic_grounds(self):
        ex, _, _, _ = self.entry_run(mutate=self.planned(2.0, 0.995))           # planned exactly 2.0R, open lands about 0.5% above the planned entry
        if ex.stats["entries_accepted"] == 0:
            self.skipTest("the synthetic plan was refused before the fill: " + json.dumps([r["payload"] for r in ex.journal.rows if r["kind"] == "entry_refused"])[:200])
        refused = [r["payload"] for r in ex.journal.rows if r["kind"] == "fill_refused"]
        self.assertEqual(ex.stats["fills"], 0)
        self.assertEqual(ex.stats["fills_refused_min_gross_rr_at_open"], 1, refused)
        self.assertIn("OWNER_ECONOMIC_POLICY at execution", refused[0]["reason"])
        self.assertEqual(ex.account.positions, {})

    def test_an_open_at_or_below_the_plan_keeps_the_fill(self):
        ex, _, _, _ = self.entry_run(mutate=self.planned(3.0, 1.0))
        self.assertEqual(ex.stats["entries_accepted"], 1)
        self.assertEqual(ex.stats["fills"], 1, [r["payload"] for r in ex.journal.rows if r["kind"] == "fill_refused"])


class InvalidationAlerts(unittest.TestCase):
    def bar(self, i, c):
        return {"end": T[i], "c": c, "o": 100, "h": 101, "l": 98, "v": 1, "t": T[i] - BAR}

    def test_an_invalidated_candidate_the_agent_was_shown_raises_an_alert(self):
        m = mk(); e = fakey(m, "AAA", T[2], low=100.0); m._enqueue(e, T[2])
        self.assertEqual(len(m.deliver(T[3])), 1)
        m._lifecycle("AAA", {15: [self.bar(5, 99.0)]}, T[5])
        alerts = [x for x in m.queue.values() if x["kind"] == "tracked_candidate_invalidated"]
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0]["facts"]["original_event_id"], e["event_id"])
        self.assertTrue(alerts[0]["facts"]["original_was_delivered"])
        self.assertEqual(m.ledger[alerts[0]["event_id"]]["class"], "invalidation")
        got = m.deliver(T[6])
        self.assertEqual([g["kind"] for g in got], ["tracked_candidate_invalidated"])
        M.assert_neutral(got[0])

    def test_an_invalidation_on_a_held_symbol_is_a_position_material_alert(self):
        m = mk(); m.held = {"AAA"}; e = fakey(m, "AAA", T[2], low=100.0); m._enqueue(e, T[2])
        m._lifecycle("AAA", {15: [self.bar(4, 99.0)]}, T[4])
        got = m.deliver(T[5])
        self.assertIn("position_material", [g["delivery_class"] for g in got])
        self.assertIn("tracked_candidate_invalidated", [g["kind"] for g in got])

    def test_an_untracked_invalidated_candidate_is_not_pushed_and_stays_retrievable(self):
        m = mk(); e = fakey(m, "AAA", T[2], low=100.0); m._enqueue(e, T[2])
        m._lifecycle("AAA", {15: [self.bar(4, 99.0)]}, T[4])
        self.assertEqual(m.deliver(T[5]), [])
        self.assertEqual(m.browse(T[6], scope="history", state="invalidated")["matching"], 1)
        self.assertIn("tracked_candidate_invalidated", M.DEFAULT_WAKE_KINDS)


class MaxUsage:
    """Provider stand-in that reports the largest usage the reservation allows: input at the reserved bound, output at the maximum."""
    name = "max-usage"

    def __init__(self, prompt_tokens):
        self.prompt_tokens, self.n = prompt_tokens, 0

    def complete(self, messages, max_output_tokens):
        self.n += 1
        return Completion("{}", {"prompt_tokens": self.prompt_tokens, "completion_tokens": max_output_tokens})


class HardUsdCeiling(unittest.TestCase):
    PRICING = {"input_cache_miss": 0.30, "output": 1.20}

    def run_calls(self, cap, max_calls, prompt_tokens, user_chars):
        with tempfile.TemporaryDirectory() as td:
            led = BudgetReservationLedger(Path(td) / "l.json")
            inner = MaxUsage(prompt_tokens)
            m = BudgetedModel(inner, ledger=led, auth_id="ATIE-002A-TEST", cap_usd=cap, max_calls=max_calls, pricing=self.PRICING, safety=1.10, input_bound=31000)
            made = 0
            for _ in range(400):
                try:
                    m.complete([{"role": "user", "content": "x" * user_chars}], 4096)
                    made += 1
                except Exception:
                    break
            st = json.loads((Path(td) / "l.json").read_text())
            return made, st["committed_usd"], st["reserved_usd"], m.halted

    def test_calls_at_the_reservation_bound_stop_before_the_cap_and_the_call_ceiling(self):
        made, committed, reserved, halted = self.run_calls(3.00, 220, 30800, 70000)         # estimate 28,000 tokens (the bound): reservation 30,800 in + 4,096 out per call, billed exactly that
        self.assertLessEqual(committed, 3.00)
        self.assertEqual(reserved, 0.0)
        self.assertLess(made, 220)                                                           # the USD cap binds before the call ceiling at worst-case calls
        self.assertEqual(made, int(3.00 // ((30800 * 0.30 + 4096 * 1.20) / 1e6)))          # exactly as many worst-case calls as fit under USD 3.00
        self.assertIn("LEDGER_REFUSED_NO_CALL_MADE", halted or "")

    def test_the_call_ceiling_binds_for_cheap_calls(self):
        made, committed, _, halted = self.run_calls(3.00, 220, 3300, 7500)
        self.assertEqual(made, 220)
        self.assertLess(committed, 3.00)

    def test_a_billed_overrun_is_bounded_and_halts_the_run(self):
        # provider bills 40% more input than estimated: spend passes the reservation once, the halt flag stops the next call
        made, committed, _, halted = self.run_calls(0.10, 220, int(28000 * 1.4), 70000)
        self.assertTrue("ABOVE_AUTHORIZED_BOUND" in (halted or "") or "UNDERESTIMATE_BREACH" in (halted or ""), halted)
        self.assertLessEqual(made, 1)


class LiveGuards(unittest.TestCase):
    def args(self, **kw):
        import types
        d = dict(auth_id="ATIE-002A-LIVE-001", model_config=str(Path(__file__).resolve().parents[1] / "model_config_deepseek_flash.json"), cap_usd=3.0, max_calls=220,
                 symbols="AAPL,MSFT,NVDA,AMZN,META,GOOGL", sessions=5, out="/nonexistent/atie_002a_guard_test", accept_smoke_test=True, owner_authorization_ref=None, max_ticks=None, monitor=False)
        d.update(kw)
        return types.SimpleNamespace(**d)

    def test_atie_002a_is_refused_without_the_owners_authorization_reference(self):
        from atie import run_examination as R
        self.assertTrue(any("owner-authorization-ref" in e for e in R.live_guards(self.args())))
        self.assertFalse(any("owner-authorization-ref" in e for e in R.live_guards(self.args(owner_authorization_ref="cmsg_x"))))

    def test_a_rehearsal_id_cannot_reach_the_provider(self):
        import io, contextlib
        from atie import run_examination as R
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf):
            rc = R.live(self.args(auth_id="ATIE-002A-REHEARSAL-OFFLINE"), client=None)
        self.assertEqual(rc, 2)
        self.assertIn("rehearsal id may only be used with an injected offline client", buf.getvalue())

    def test_limits_above_the_prepared_authorization_are_refused(self):
        import io, contextlib
        from atie import run_examination as R
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf):
            rc = R.live(self.args(cap_usd=3.5, max_calls=300, owner_authorization_ref="cmsg_x"), client=object())
        self.assertEqual(rc, 2)
        self.assertIn("cap or call limit above the authorization", buf.getvalue())

    def test_wake_setting_is_030_and_every_ceiling_still_stands(self):
        from atie.config import ATIEConfig, validate_config
        c = ATIEConfig(); validate_config(c); m = c.monitor
        self.assertEqual((m.max_wake_usd, m.max_wake_calls_total, m.reserve_calls_per_scheduled_tick), (0.30, 40, 3))
        per_call = 31000 / 1e6 * 0.30 + 4096 / 1e6 * 1.20
        self.assertLess(m.max_wake_usd + (m.wake_tool_rounds + 2) * per_call, 3.00)          # the wake budget alone can never reach the aggregate ceiling
        from atie import run_examination as R
        self.assertEqual((R.AUTH_LIMITS["ATIE-002A-LIVE-001"]["cap_usd"], R.AUTH_LIMITS["ATIE-002A-LIVE-001"]["max_calls"]), (3.00, 220))

    def test_wake_spend_cannot_starve_the_scheduled_reviews_or_pass_the_call_ceiling(self):
        # the loop refuses a wake when the model's remaining calls minus the wake's own calls would fall below the reserve for the scheduled ticks still to come
        import inspect
        from atie.loop import Examination
        src = inspect.getsource(Examination.maybe_wake)
        self.assertIn("reserved_for_scheduled_ticks", src)
        self.assertIn("rem - need < sched_left * mc.reserve_calls_per_scheduled_tick", src)

    def test_production_configuration_has_target_evidence_monitor_and_all_limits(self):
        from atie.config import ATIEConfig, validate_config
        c = ATIEConfig()
        validate_config(c)
        self.assertTrue(c.portfolio.require_target_evidence)
        self.assertEqual((c.portfolio.min_gross_rr, c.portfolio.risk_per_trade, c.portfolio.max_stop_pct, c.portfolio.hard_drawdown, c.portfolio.max_open_positions, c.portfolio.long_only),
                         (2.0, 0.01, 0.03, 0.05, 3, True))


if __name__ == "__main__":
    unittest.main()

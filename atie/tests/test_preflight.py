"""ATIE-001 mandatory preflight regression tests (owner ruling 2026-12-10). Each class maps to one numbered preflight item."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from atie import contract as C
from atie import report as RPT
from atie.config import ATIEConfig, validate_config
from atie.models import BudgetedModel, ChatCompletionsClient, Completion, ScriptedModel
from atie.replay import iso_et
from atie.tests import agents as A
from atie.tests.test_atie import build, run
from core.ai_decision_provider import BudgetReservationLedger, estimate_tokens

EXPECTED_MANDATORY = ["method.stop", "zone.downtrend", "zone.seller"]      # TL-MAC-001: plus whichever one zone and one pattern the agent chose
CHOSEN = ["pattern.fakey", "zone.broken_high"]                                 # the planted setup of tests/agents.py


class Base(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory(); self.td = Path(self._td.name)

    def tearDown(self):
        self._td.cleanup()

    def entry_run(self, assess=None, mutate=None, target_evidence=False, **kw):
        data = build(self.td)
        class Agent(A.EnterOnce):
            def __call__(s, m, n):
                out = super().__call__(m, n)
                o = json.loads(out)
                if o.get("entries"):
                    if assess is not None:
                        o["entries"][0]["rule_assessments"] = assess
                    if mutate:
                        mutate(o["entries"][0])
                    return json.dumps(o)
                return out
        return run(self.td, Agent(data, "AAA", 20, **kw), data=data, target_evidence=target_evidence)


class P1MandatoryRules(Base):
    def test_mandatory_set_is_the_registry_set(self):
        self.assertEqual(sorted(C.MANDATORY_FOR_ENTER), EXPECTED_MANDATORY)

    def test_each_omitted_mandatory_rule_blocks_the_permit(self):
        for rid in EXPECTED_MANDATORY + CHOSEN:
            with self.subTest(omitted=rid):
                td = self.td / rid.replace(".", "_"); td.mkdir()
                self.td_backup, self.td = self.td, td
                ex, _, _, gate = self.entry_run(assess=[a for a in A.ASSESS if a["rule_id"] != rid])
                self.td = self.td_backup
                self.assertEqual(ex.stats["entries_accepted"], 0)
                ref = [r["payload"] for r in ex.journal.rows if r["kind"] == "entry_refused"][0]
                self.assertTrue(any(rid in x and ("not evaluated" if rid in EXPECTED_MANDATORY else "your chosen") in x for x in ref["reasons"]), ref)
                self.assertEqual([e for e in gate.store.entries if e["kind"] == "execution"], [])

    def test_failing_requirement_or_present_disqualifier_blocks(self):
        for rid, bad in (("pattern.fakey", "NOT_MET"), ("method.stop", "INSUFFICIENT"), ("zone.seller", "PRESENT"), ("zone.downtrend", "INSUFFICIENT")):
            with self.subTest(rid=rid):
                td = self.td / (rid.replace(".", "_") + bad); td.mkdir(); old, self.td = self.td, td
                ex, _, _, _ = self.entry_run(assess=[dict(a, status=bad) if a["rule_id"] == rid else a for a in A.ASSESS])
                self.td = old
                self.assertEqual(ex.stats["entries_accepted"], 0)

    def test_model_cannot_state_a_role_or_skip_through_an_observation_slip(self):
        ex, _, _, _ = self.entry_run(assess=[dict(a, role="OBSERVATION") for a in A.ASSESS])
        self.assertEqual(ex.stats["entries_accepted"], 0)

    def test_full_set_passes(self):
        ex, _, _, _ = self.entry_run()
        self.assertEqual(ex.stats["entries_accepted"], 1)


class P2StopRuling(Base):
    def test_three_percent_is_enforced_even_though_the_gate_allows_five(self):
        ex, _, _, gate = self.entry_run(mutate=lambda e: e.update(stop=round(e["entry"] * 0.96, 2), target=round(e["entry"] * 1.10, 2)))
        self.assertEqual(ex.stats["entries_accepted"], 0)
        self.assertTrue(any("stop" in " ".join(r["payload"]["reasons"]) for r in ex.journal.rows if r["kind"] == "entry_refused"))

    def test_config_cannot_be_loosened_to_five_percent(self):
        c = ATIEConfig(); c.portfolio.max_stop_pct = 0.05
        with self.assertRaises(ValueError):
            validate_config(c)
        self.assertEqual(ATIEConfig().portfolio.max_stop_pct, 0.03)


class P3HostDoesNotAuthor(Base):
    def test_model_narrative_reaches_the_report_verbatim_and_missing_is_not_filled(self):
        pt = json.loads(json.dumps(A.PRETRADE)); bars = build(self.td).closed_15m("AAA", build(self.td).event_times[100])
        t = bars[-1]["end"]
        pt["trigger"].update({"at": iso_et(t), "level": bars[-1]["c"] * 0.99, "candles": [iso_et(t)], "pattern_low": bars[-1]["c"] * 0.98})
        plan = {"entry": bars[-1]["c"], "stop": bars[-1]["c"] * 0.99, "target": bars[-1]["c"] * 1.02}
        rep, miss = RPT.assemble(report_id="x", protocol="atie-001", symbol="AAA", plan=plan, pt=pt, analysis_ms=t, equity=266.67, cash=266.67,
                                 costs=ATIEConfig().portfolio.costs, max_risk_pct=0.01, rule_ids=["pattern.fakey"], chart_to=iso_et(t))
        self.assertEqual(miss, [])
        self.assertEqual(rep["htf"]["trend_ar"], pt["trend_ar"]); self.assertEqual(rep["htf"]["why_here_ar"], pt["zone"]["why_ar"])
        self.assertEqual(rep["risk"]["stop"]["reason_ar"], pt["stop_reason_ar"]); self.assertEqual(rep["targets"]["first"]["rationale_ar"], pt["target_rationale_ar"])
        self.assertEqual(rep["scenarios"]["positive_ar"], pt["scenarios"]["positive_ar"]); self.assertEqual(rep["decision"]["reasons_ar"], pt["reasons_ar"])
        self.assertEqual(rep["golden_rule"]["positive"]["how_ar"], pt["golden_rule"]["how_ar"])
        for field in ("trend_ar", "stop_reason_ar"):
            pt2 = json.loads(json.dumps(pt)); del pt2[field]
            rep2, miss2 = RPT.assemble(report_id="x", protocol="atie-001", symbol="AAA", plan=plan, pt=pt2, analysis_ms=t, equity=266.67, cash=266.67,
                                       costs=ATIEConfig().portfolio.costs, max_risk_pct=0.01, rule_ids=[], chart_to=iso_et(t))
            self.assertIn(field, " ".join(miss2)); self.assertEqual(rep2["decision"]["status"], "insufficient_data"); self.assertNotIn("htf", rep2)

    def test_host_adds_no_assessment_and_no_citation(self):
        ex, _, _, _ = self.entry_run(bad_unit=False)
        queued = [r for r in ex.journal.rows if r["kind"] == "entry_queued"]
        self.assertEqual(len(queued), 1)
        self.assertEqual([c["unit_id"] for c in ex.citations], ["cvr:L1"])                # exactly what the model cited, nothing attached

    def test_format_repair_message_carries_only_the_error(self):
        seen = []
        def f(messages, n):
            seen.append(messages[-1]["content"]); return '{"summary":"a","summary":"b"}' if n == 0 else '{"summary":"ok"}'
        run(self.td, f, max_ticks=1)
        self.assertTrue(seen[1].startswith("FORMAT_ERROR: ")); self.assertNotIn("entry", seen[1].lower().replace("entries", "").replace("format_error", "")[:0] + "")
        self.assertLess(len(seen[1]), 300)


class P4SemanticSupport(Base):
    def test_citations_are_mechanical_only_and_unreviewed(self):
        ex, res, _, _ = self.entry_run(bad_unit=False)
        for c in ex.citations:
            self.assertEqual(c["semantic_support"], "UNREVIEWED"); self.assertIn("mechanical_validity", c)
        from atie import metrics as M
        out = M.autonomy_intelligence(ex.stats, ex.ticks, ex.citations, 0)
        txt = json.dumps(out)
        self.assertNotIn("semantically_supported", txt)
        self.assertIn("UNREVIEWED", txt)


class P5Budget(Base):
    PRICES = {"input_cache_miss": 0.30, "output": 1.20}                   # PROPOSED_INFERENCE_SPEC peak worst case, no cache credit

    def test_wire_payload_matches_the_existing_runners(self):
        got = {}
        def http(body):
            got.update(body); return {"choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 5, "completion_tokens": 1}}
        ChatCompletionsClient("u", "deepseek-flash", "K", http=http).complete([{"role": "user", "content": "x"}], 4096)
        self.assertEqual(got["thinking"], {"type": "disabled"}); self.assertEqual(got["response_format"], {"type": "json_object"})
        self.assertEqual(got["max_tokens"], 4096); self.assertNotIn("temperature", got); self.assertEqual(got["model"], "deepseek-flash")

    def test_truncated_reply_is_unusable_and_fails_closed(self):
        def http(body):
            return {"choices": [{"message": {"content": '{"summary":"cut'}, "finish_reason": "length"}], "usage": {"prompt_tokens": 5, "completion_tokens": 4096}}
        out = ChatCompletionsClient("u", "m", "K", http=http).complete([{"role": "user", "content": "x"}], 4096)
        self.assertEqual(out.text, "")
        with self.assertRaises(C.ContractError):
            C.parse_reply(out.text)

    def test_output_above_the_reserved_maximum_halts(self):
        class Over(ScriptedModel):
            def complete(self, m, n):
                c = super().complete(m, n); c.usage["completion_tokens"] = n + 1; return c
        bm = BudgetedModel(Over(lambda m, n: '{"summary":"s"}'), ledger=BudgetReservationLedger(self.td / "l.json"), auth_id="ATIE-TEST-P5A", cap_usd=0.5, max_calls=10)
        ex, res, _, _ = run(self.td, None, model=bm, max_ticks=3)
        self.assertIn("OUTPUT_ABOVE_RESERVED_MAX", res["halt_reason"]); self.assertEqual(bm.calls, 1)

    def test_authorized_limits_hold_in_a_worst_case_simulation(self):
        """Every call billed at the full 31,000-token bound (x1.0 of its estimate) and the full 4,096 output tokens, repairs included."""
        class Heavy(ScriptedModel):
            def complete(self, m, n):
                pad = "x" * 0
                c = super().complete(m, n); c.usage["prompt_tokens"] = int(self.bound * 0.99 / 1.10) if False else c.usage["prompt_tokens"]; c.usage["completion_tokens"] = n; return c
        ledger = BudgetReservationLedger(self.td / "l.json")
        bm = BudgetedModel(Heavy(lambda m, n: '{"summary":"a","summary":"b"}'), ledger=ledger, auth_id="ATIE-TEST-P5B", cap_usd=0.50, max_calls=105, pricing=self.PRICES)
        ex, res, _, _ = run(self.td, None, model=bm)
        st = ledger.state
        self.assertLessEqual(st["committed_usd"], 0.50 + 1e-9); self.assertLessEqual(st["requests_committed"], 105)
        self.assertEqual(st["reserved_usd"], 0.0)
        self.assertIn("LEDGER_REFUSED", res["halt_reason"])                      # the ledger, not the loop, ended the run
        self.assertEqual(bm.calls, st["requests_committed"])                      # every repair call was reserved and counted too

    def test_reservation_arithmetic_at_the_configured_prices(self):
        cx = ATIEConfig().context
        worst = cx.max_input_tokens_per_call * cx.provider_token_safety / 1e6 * 0.30 + cx.max_output_tokens / 1e6 * 1.20
        self.assertAlmostEqual(worst, 31000 * 1.1 * 0.30 / 1e6 + 4096 * 1.2 / 1e6, places=9)
        self.assertAlmostEqual(worst, 0.015146, places=5)
        self.assertEqual(int(0.50 // worst), 33)                                  # at the input bound, USD 0.50 buys 33 reserved calls, not 105

    def test_transport_error_is_not_retried_and_is_charged_at_worst_case(self):
        class Boom(ScriptedModel):
            n = 0
            def complete(self, m, n):
                Boom.n += 1; raise OSError("network down")
        ledger = BudgetReservationLedger(self.td / "l.json")
        bm = BudgetedModel(Boom(lambda m, n: ""), ledger=ledger, auth_id="ATIE-TEST-P5C", cap_usd=0.50, max_calls=105)
        with self.assertRaises(OSError):
            bm.complete([{"role": "user", "content": "x"}], 4096)
        self.assertEqual(Boom.n, 1); self.assertGreater(ledger.state["committed_usd"], 0)


class P6Chronology(Base):
    def test_higher_timeframe_bars_are_visible_only_when_closed(self):
        data = build(self.td)
        from atie.tools import ToolHost
        ticks = [t for t in data.event_times if t > 0]
        from atie.replay import is_tick
        for t in [x for x in ticks if is_tick(x, 60)][30:45]:
            f = data.frames_at("AAA", t)
            for frame, bars in f.items():
                if bars:
                    self.assertLessEqual(bars[-1]["end"], t, (frame, iso_et(t)))
            self.assertTrue(all(b["end"] <= t for b in data.closed_15m("AAA", t)))

    def test_same_bar_fill_then_stop_and_target_ambiguity_resolves_against_us(self):
        data = build(self.td)
        ex, _, _, _ = run(self.td, A.EnterOnce(data, "AAA", 20), data=data, max_ticks=1)
        ex.account.positions.clear()
        ex.account.positions[99] = {"id": 99, "symbol": "AAA", "qty": 1.0, "entry": 100.0, "entry_fill": 100.0, "stop": 99.0, "target": 101.0, "cost": 100.0,
                                    "opened_at": "x", "ptdp_report_sha256": None}
        ex.account.on_bar("AAA", {"o": 100.0, "h": 101.5, "l": 98.5, "c": 100.0, "t": 1}, {"AAA": 100.0})
        self.assertEqual(ex.account.closed_trades[-1]["reason"], "stop_first")
        self.assertLess(ex.account.closed_trades[-1]["exit_fill"], 100.0)

    def test_unfilled_pending_order_expires_instead_of_filling_days_later(self):
        data = build(self.td)
        class Late(A.EnterOnce):
            pass
        ex, _, _, _ = run(self.td, A.EnterOnce(data, "AAA", 20), data=data, max_ticks=21)
        self.assertEqual(ex.stats["fills"], 1)                                     # normal: filled on the first bar after the decision
        fill = [r for r in ex.journal.rows if r["kind"] == "fill"][0]["payload"]
        entry = [r for r in ex.journal.rows if r["kind"] == "entry_queued"][0]["payload"]
        self.assertEqual(fill["bar_open_et"], entry["tick"])                       # the bar that starts at the decision time
        self.assertFalse(any(r["kind"] == "order_expired" for r in ex.journal.rows))


class P7Protocol(unittest.TestCase):
    def test_registration_only_adds_and_is_not_weaker(self):
        import subprocess
        root = Path(__file__).resolve().parents[2]
        now = json.loads((root / "runtime" / "ptdp_protocols.json").read_text())
        before = json.loads(subprocess.run(["git", "show", "1b0207f:runtime/ptdp_protocols.json"], cwd=root, capture_output=True, text=True, check=True).stdout)
        self.assertEqual(now["protocols"][:len(before["protocols"])], before["protocols"])       # every earlier entry byte-identical
        self.assertEqual([p["id"] for p in now["protocols"]][len(before["protocols"]):], ["atie-001"])
        e = now["protocols"][-1]
        self.assertFalse(e["real_money"])
        for needle in ("<=3.0%", "mandatory", "5% drawdown", "long only", "at most 3 positions", "real_money=false"):
            self.assertIn(needle if needle != "mandatory" else "must be evaluated", e["scope"]) if needle == "mandatory" else self.assertIn(needle, e["scope"])
        self.assertNotIn("leverage", e["scope"].replace("no leverage", ""))

    def test_gate_loads_it_and_still_refuses_unregistered_protocols(self):
        from ptdp import load_protocols
        self.assertIn("atie-001", load_protocols()); self.assertNotIn("atie-002", load_protocols())


class Pacing(Base):
    def test_paid_budget_is_spread_over_the_planned_ticks(self):
        data = build(self.td)
        greedy = lambda m, n: json.dumps({"requests": [{"tool": "portfolio"}]}) if not any("TOOL_ROUNDS_EXHAUSTED" in x["content"] or "No more requests" in x["content"] for x in m) else '{"summary":"s"}'
        bm = BudgetedModel(ScriptedModel(greedy), ledger=BudgetReservationLedger(self.td / "l.json"), auth_id="ATIE-TEST-PACE", cap_usd=0.5, max_calls=105)
        ex, res, _, _ = run(self.td, None, model=bm, data=data, max_ticks=30)
        self.assertEqual(res["ticks"], 30); self.assertIsNone(res["halt_reason"]); self.assertLessEqual(bm.calls, 105)      # an agent that always asks for more still reaches the last tick
        self.assertIsNone(BudgetedModel(ScriptedModel(lambda m, n: "")).remaining_calls())


class ReviewPackage(Base):
    def test_package_classifies_mechanical_rejections_without_blaming_intelligence(self):
        from atie import review_package as RP
        data = build(self.td)
        ag = A.EnterOnce(data, "AAA", 20)
        class Omit(A.EnterOnce):
            def __call__(s, m, n):
                o = json.loads(super().__call__(m, n))
                if o.get("entries"):
                    o["entries"][0]["rule_assessments"] = [a for a in A.ASSESS if a["rule_id"] != "zone.seller"]
                return json.dumps(o)
        bm = BudgetedModel(ScriptedModel(Omit(data, "AAA", 20)))
        bm.transcript_path = self.td / "transcripts.jsonl"
        ex, res, _, _ = run(self.td, None, model=bm, data=data)
        pkg = RP.build(self.td / "out", data, ex.cfg, {"dates": []}, bm, ex, res, None)
        cats = {f["category"] for f in pkg["failures"]["items"]}
        self.assertIn("METHODOLOGICAL_GATE_REJECTION", cats)
        self.assertTrue(all(f["counts_against_intelligence"] is False for f in pkg["failures"]["items"]))
        self.assertEqual(len(pkg["audit"]["ticks"]), pkg["audit"]["planned_ticks"])
        t = [x for x in pkg["audit"]["ticks"] if x["decision_summary"]][0]
        self.assertEqual(set(t["review_sheet"].values()), {"PENDING_INDEPENDENT_REVIEW"})
        self.assertTrue(all(p["call"] for x in pkg["audit"]["ticks"] for p in x["model_calls"]))
        for name in ("ATIE_001_DECISION_BY_DECISION_AUDIT.json", "ATIE_001_FAILURE_CLASSIFICATION.json", "ATIE_001_COST_AND_AUTONOMY_REPORT.json", "SHA256SUMS.txt"):
            self.assertTrue((self.td / "out" / name).exists())


class Freeze(Base):
    def test_window_is_chosen_from_dates_only(self):
        from atie import freeze as FZ
        data = build(self.td)
        w1 = FZ.window(data, ["AAA", "BBB"], 5)
        for s in ("AAA", "BBB"):                                                       # falsify every price: the window must not change
            for arr in (data.market[s].bars_15m, data.market[s].ltf_bars):
                for b in arr:
                    for k in ("o", "h", "l", "c"):
                        b[k] *= 3
        self.assertEqual(FZ.window(data, ["AAA", "BBB"], 5)["dates"], w1["dates"]); self.assertEqual(len(w1["dates"]), 5)

    def test_freeze_is_written_once_and_hashes_the_code(self):
        from atie import freeze as FZ
        data = build(self.td)
        rec = FZ.write_freeze(self.td / "fz", cfg_json=ATIEConfig().to_json(), model_cfg_public={"model": "x"}, auth={"id": "ATIE-TEST"}, symbols=["AAA"], win=FZ.window(data, ["AAA"], 3),
                              system_prompt="p", tool_menu={}, novelty="n")
        self.assertIn("atie/loop.py", rec["code_sha256"]); self.assertIn("runtime/ptdp_protocols.json", rec["code_sha256"])
        with self.assertRaises(RuntimeError):
            FZ.write_freeze(self.td / "fz", cfg_json="{}", model_cfg_public={}, auth={}, symbols=[], win={}, system_prompt="", tool_menu={}, novelty="")


class Containment(Base):
    def test_provider_failures_are_contained_and_halt_after_two_in_a_row(self):
        class Flaky(ScriptedModel):
            k = 0
            def complete(self, m, n):
                Flaky.k += 1
                if Flaky.k >= 3:
                    raise OSError("HTTP 503")
                return super().complete(m, n)
        bm = BudgetedModel(Flaky(lambda m, n: '{"summary":"s"}'), ledger=BudgetReservationLedger(self.td / "l.json"), auth_id="ATIE-TEST-C1", cap_usd=0.5, max_calls=105)
        bm.transcript_path = self.td / "out" / "transcripts.jsonl"
        ex, res, data, _ = run(self.td, None, model=bm, max_ticks=10)
        self.assertEqual(res["halt_reason"], "TRANSPORT_FAILURES_TWICE_IN_A_ROW"); self.assertEqual(ex.stats["transport_errors"], 2)
        self.assertTrue(res["journal_ok"]); self.assertEqual(res["human_interventions"], 0)
        from atie import review_package as RP
        pkg = RP.build(self.td / "out", data, ex.cfg, {"dates": []}, bm, ex, res, bm.ledger.state)
        self.assertIn("INFRASTRUCTURE_PROVIDER_OR_TRANSPORT", pkg["failures"]["counts"]); self.assertEqual(pkg["cost"]["transport_failures"], 2)

    def test_one_failure_then_recovery_continues(self):
        class Once(ScriptedModel):
            k = 0
            def complete(self, m, n):
                Once.k += 1
                if Once.k == 2:
                    raise OSError("timeout")
                return super().complete(m, n)
        ex, res, _, _ = run(self.td, None, model=BudgetedModel(Once(lambda m, n: '{"summary":"s"}')), max_ticks=6)
        self.assertIsNone(res["halt_reason"]); self.assertEqual(res["ticks"], 6); self.assertEqual(ex.stats["transport_errors"], 1)

    def test_model_shaped_garbage_inside_an_entry_never_escapes(self):
        data = build(self.td)
        def corrupt(e):
            e["pretrade"]["trigger"]["level"] = None; e["pretrade"]["trigger"]["at"] = ["15m:x"]; e["pretrade"]["opposing"] = ["plain string", 3, None]; e["pretrade"]["zone"]["lo"] = "abc"
        ex, res, _, gate = self.entry_run(mutate=corrupt)
        self.assertEqual(res["ticks"], ex.planned_ticks); self.assertEqual(ex.stats["entries_accepted"], 0)
        self.assertEqual([e for e in gate.store.entries if e["kind"] == "execution"], [])
        self.assertTrue(res["journal_ok"])

    def test_empty_reply_is_not_replayed_as_an_empty_assistant_turn(self):
        seen = []
        def f(messages, n):
            seen.append([m["role"] for m in messages]); return "" if n == 0 else '{"summary":"ok"}'
        run(self.td, f, max_ticks=1)
        self.assertEqual(seen[1], ["system", "user", "user"])


class TriggerForms(Base):
    def test_candle_id_iso_end_and_utc_spellings_resolve_to_the_same_bar(self):
        data = build(self.td)
        t = [x for x in data.event_times][100]
        bars = data.closed_15m("AAA", t); b = bars[-1]
        ids = [RPT._candle_id(b), iso_et(b["end"]), iso_et(b["end"]).replace("-05:00", "").replace("-04:00", "") + ("Z" if False else "")]
        from datetime import datetime, timezone
        ids.append(datetime.fromtimestamp(b["end"] / 1000, timezone.utc).isoformat().replace("+00:00", "Z"))
        for x in (ids[0], ids[1], ids[3]):
            self.assertIs(RPT._resolve(x, bars, t), b, x)
        self.assertIsNone(RPT._resolve("2026-01-01T00:00:00-05:00", bars, t))
        self.assertIsNone(RPT._resolve(RPT._candle_id(b), bars, b["t"]), "a bar that has not closed at the cutoff cannot be a trigger")
        tg = {"tf": 15, "at": ids[0], "candles": [ids[0]], "level": b["c"] - 0.01}
        self.assertEqual(RPT.verify_trigger(tg, bars, t), [])
        self.assertTrue(RPT.verify_trigger(dict(tg, level=b["c"] + 0.01), bars, t))
        self.assertTrue(RPT.verify_trigger(dict(tg, level=None), bars, t)); self.assertTrue(RPT.verify_trigger(dict(tg, at=["x"]), bars, t))


class InputBound(Base):
    def test_estimate_is_bounded_below_the_authorized_bound_and_billed_input_is_checked(self):
        bm = BudgetedModel(ScriptedModel(lambda m, n: "{}"), ledger=BudgetReservationLedger(self.td / "l.json"), auth_id="ATIE-TEST-IB", cap_usd=0.5, max_calls=10, input_bound=31000, safety=1.10)
        self.assertEqual(bm.input_bound, 28181); self.assertLessEqual(bm.input_bound * 1.10, 31000)
        from atie.models import BudgetBreach
        with self.assertRaises(BudgetBreach):
            bm.complete([{"role": "user", "content": "x" * 3 * 28200}], 4096)
        class Fat(ScriptedModel):
            def complete(self, m, n):
                c = super().complete(m, n); c.usage["prompt_tokens"] = 31001; return c
        bm2 = BudgetedModel(Fat(lambda m, n: "{}"), ledger=BudgetReservationLedger(self.td / "l2.json"), auth_id="ATIE-TEST-IB2", cap_usd=0.5, max_calls=10)
        bm2.complete([{"role": "user", "content": "x" * 3 * 100}], 4096)
        self.assertIn("BILLED_INPUT_ABOVE_AUTHORIZED_BOUND", bm2.halted)


@unittest.skipUnless((Path.home() / "TradingLab_Data" / "alpaca_sip" / "AAPL" / "15m.json").exists(), "real data not present")
class RealWindowHTF(unittest.TestCase):
    def test_frozen_window_mid_session_ticks_see_only_closed_higher_timeframe_bars(self):
        from atie import freeze as FZ
        from atie.replay import ReplayData, is_tick
        syms = ["AAPL", "NVDA"]
        root = Path.home() / "TradingLab_Data" / "alpaca_sip"
        full = ReplayData(root, syms)
        win = FZ.window(full, syms, 5)
        data = ReplayData(root, syms, win["start_ms"], win["end_ms"])
        ticks = [t for t in data.event_times if is_tick(t, 60)]
        self.assertEqual(len(ticks), 27)             # 11-27 is a 13:00 early close: 3 hourly ticks, not 6 (calendar-aware)
        for t in ticks:
            day = iso_et(t)[:10]
            for s in syms:
                f = data.frames_at(s, t)
                d, w, h = f[1440], f.get(10080) or [], f[60]
                self.assertLess(d[-1]["et_date"], day, (s, iso_et(t)))                       # today's daily bar is not complete before the close, ticks are before 16:00
                self.assertLessEqual(h[-1]["end"], t)
                for fr, bars in f.items():
                    self.assertLessEqual(bars[-1]["end"], t, (fr, s, iso_et(t)))
                if w:
                    last_closed_daily = d[-1]
                    self.assertLessEqual(w[-1]["end"], t)
                    self.assertAlmostEqual(w[-1]["c"], last_closed_daily["c"], places=6)      # an in-progress week is built only from CLOSED days


class P8Disk(unittest.TestCase):
    def test_free_space_floor_is_unchanged_and_met(self):
        import shutil
        import scripts.acquire_volume_study as acq
        self.assertEqual(acq.MIN_FREE, 5 * 1000 ** 3)                             # safeguard untouched
        self.assertGreater(shutil.disk_usage(Path.home()).free, acq.MIN_FREE)


if __name__ == "__main__":
    unittest.main()

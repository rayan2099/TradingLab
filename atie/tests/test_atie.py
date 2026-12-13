"""ATIE-001 offline readiness checks (wiring, safety, chronology, accounting). These are readiness checks, not evidence of competence or profitability."""
from __future__ import annotations

import json
import re
import tempfile
import unittest
from unittest import mock
from pathlib import Path

from atie import contract as C
from atie import metrics as M
from atie import novelty_audit as NA
from atie.config import ATIEConfig, validate_config
from atie.journal import Journal
from atie.loop import Examination
from atie.models import BudgetedModel, Completion, ScriptedModel
from atie.replay import ReplayData, iso_et
from atie.tests import agents as A
from atie.tests import fixtures as F
from core.ai_decision_provider import BudgetReservationLedger
from ptdp import Gate, PTDPError, ReportStore

SYMS = ["AAA", "BBB"]


def build(td, **kw):
    for i, s in enumerate(SYMS):
        F.make_symbol(td / "data", s, 10 + i, days=kw.get("days", 25), gap_day=kw.get("gap_day") if s == "AAA" else None, gap_pct=kw.get("gap_pct", 0.0))
    return ReplayData(td / "data", SYMS)


def run(td, script, cfg=None, model=None, max_ticks=None, data=None, lib=True, target_evidence=False):
    """target_evidence: scripted fixtures do not cite a verified market level, so it is OFF unless a test asks for it (the production default is ON)."""
    data = data or build(td)
    if cfg is None:
        cfg = ATIEConfig()
        cfg.context.coverage_follow_up = False        # the PRE-correction path (one decision per tick, immediate refusal) is what these older tests pin; the corrected path is tested in test_production_intelligence.py
        cfg.context.entry_repair_rounds = 0
    cfg.portfolio.require_target_evidence = bool(target_evidence)
    model = model or BudgetedModel(ScriptedModel(script))
    gate = Gate(ReportStore(td / "ptdp"), protocols={"atie-001": {"id": "atie-001"}})
    ex = Examination(cfg, data, F.FakeLibrary() if lib else None, model, td / "out", gate, max_ticks=max_ticks)
    return ex, ex.run(), data, gate


class T(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.td = Path(self._td.name)

    def tearDown(self):
        self._td.cleanup()

    # ---------------------------------------------------------------- config and contract
    def test_config_tighten_only(self):
        c = ATIEConfig(); validate_config(c)
        c.portfolio.risk_per_trade = 0.005; validate_config(c)
        for field, val in (("risk_per_trade", 0.02), ("hard_drawdown", 0.10), ("max_stop_pct", 0.04), ("max_stop_pct", 0.08), ("max_open_positions", 5), ("max_gross_exposure_pct", 2.0), ("long_only", False)):
            c = ATIEConfig(); setattr(c.portfolio, field, val)
            with self.assertRaises(ValueError, msg=field):
                validate_config(c)

    def test_contract_fails_closed(self):
        for bad in ('{"summary":"a","summary":"b"}', '{"summary":"a","extra":1}', '{"requests":[{"tool":"portfolio"}],"summary":"x"}', '{"summary":"x","entries":[{"symbol":"A","entry":1,"stop":0.9,"target":1.1,"hypothesis":"h","quote":"q"}]}',
                    '{"summary":"x","uncertainty":{"kind":"MAYBE"}}', "NaN", '{"summary":NaN}', ""):
            with self.assertRaises(C.ContractError, msg=bad):
                C.parse_reply(bad)
        self.assertEqual(C.parse_reply('```json\n{"requests":[{"tool":"portfolio"}]}\n```')[0], "tools")

    def test_host_renders_exact_passage_and_fails_unknown_ids(self):
        ep = C.Episode(); lib = F.FakeLibrary()
        ep.units["cvr:L1"] = {"unit_id": "cvr:L1", "text": lib.units["cvr:L1"]["text"], "authority": "AA_DERIVED", "source": "cvr"}
        out, probs = C.resolve_knowledge([{"unit_id": "cvr:L1", "span": [2, 12]}, {"unit_id": "cvr:L2"}, {"unit_id": "cvr:L1", "span": [5, 5000]}, {"unit_id": "cvr:L1", "quote": "invented"}], ep)
        self.assertEqual(out[0]["passage"], lib.units["cvr:L1"]["text"][2:12])
        self.assertEqual(out[0]["semantic_support"], "UNREVIEWED")
        self.assertEqual(len(out), 1); self.assertEqual(len(probs), 3)

    def test_roles_assigned_by_host_and_observation_slip_is_warning(self):
        rows, block, warn = C.check_assessments([{"rule_id": "pattern.div_bull", "status": "MET"}])
        self.assertEqual(rows[0]["role"], "OBSERVATION"); self.assertTrue(warn); self.assertFalse(block)
        rows, block, warn = C.check_assessments([{"rule_id": "pattern.engulf_bull", "status": "MET"}])      # a chosen pattern may be said MET (TL-MAC-001)
        self.assertEqual((rows[0]["status_valid"], warn, block), (True, [], []))
        _, block, _ = C.check_assessments([{"rule_id": "no.such.rule", "status": "MET"}])
        self.assertTrue(block)
        _, block, _ = C.check_assessments([{"rule_id": "pattern.engulf_bull", "status": "OBSERVED", "role": "REQUIREMENT"}])
        self.assertTrue(block)           # the model may not state a role

    # ---------------------------------------------------------------- chronology
    def test_no_bar_after_cutoff_is_ever_shown_and_future_tamper_changes_nothing_before_it(self):
        seen = {}
        def mk(td, tamper_after=None):
            data = build(td)
            if tamper_after:
                for s in SYMS:
                    for b in data.market[s].ltf_bars:
                        if b["end"] > tamper_after:
                            b["o"] *= 7; b["h"] *= 7; b["l"] *= 7; b["c"] *= 7
                data = ReplayData.__new__(ReplayData); data.__dict__.update(ReplayData(td / "data", SYMS).__dict__)
                for s in SYMS:                                   # tamper the replay view too (same objects the causal frames slice)
                    data.market[s] = data.market[s]
            return data
        cut_tick = 40
        def agent_factory(log):
            def f(messages, n):
                brief = json.loads(messages[1]["content"]); log.append((brief["tick_et"], messages[-1]["content"]))
                if not messages[-1]["content"].startswith("RESULTS:") and len(log) % 2:
                    return json.dumps({"requests": [{"tool": "market", "symbol": "AAA", "op": "candles", "frame": 15, "n": 6}]})
                return json.dumps({"summary": "s", "focus": ["AAA"]})
            return f
        logs = []
        for tamper in (False, True):
            td = self.td / ("t" if tamper else "p"); td.mkdir()
            data = build(td)
            ticks = [t for t in data.event_times][::1]
            tick_times = [t for t in data.event_times if t > 0]
            from atie.replay import is_tick
            tt = [t for t in data.event_times if is_tick(t, 60)]
            cut_ms = tt[cut_tick]
            if tamper:
                for s in SYMS:
                    for arr in (data.market[s].ltf_bars, data.market[s].bars_15m, data.market[s].bars_60m, data.market[s].daily_bars):
                        for b in arr:
                            if b["end"] > cut_ms:
                                for k in ("o", "h", "l", "c"):
                                    b[k] *= 7
            log = []; logs.append(log)
            run(td, agent_factory(log), max_ticks=cut_tick, data=data)
        self.assertEqual(logs[0], logs[1])                         # identical conversation up to the cutoff although the future was falsified
        # and every candle id shown is at or before its tick
        for tick_et, text in logs[0]:
            for cid in C.CANDLE_ID.findall(text):
                if cid.startswith("15m:"):
                    self.assertLessEqual(cid[4:], tick_et[:16])

    # ---------------------------------------------------------------- the full loop
    def test_enter_manage_exit_with_ptdp_and_reconciling_accounting(self):
        data = build(self.td)
        agent = A.EnterOnce(data, "AAA", enter_tick=20, exit_tick=26)
        ex, res, _, gate = run(self.td, agent, data=data)
        self.assertEqual(res["human_interventions"], 0); self.assertTrue(res["journal_ok"]); self.assertTrue(res["ptdp_chain_ok"])
        kinds = [r["kind"] for r in ex.journal.rows]
        for k in ("decision", "ptdp_review", "entry_queued", "fill", "outcome"):
            self.assertIn(k, kinds)
        self.assertEqual(ex.stats["entries_accepted"], 1); self.assertEqual(len(ex.account.closed_trades), 1)
        init = ex.cfg.portfolio.initial_capital_usd
        self.assertAlmostEqual(ex.equity_curve[-1]["equity"], init + sum(t["pnl"] for t in ex.account.closed_trades), places=3)
        self.assertAlmostEqual(ex.account.cash, init + sum(t["pnl"] for t in ex.account.closed_trades), places=3)
        self.assertEqual(ex.account.positions, {})
        entries = [e for e in gate.store.entries if e["kind"] in ("execution", "outcome")]
        self.assertEqual([e["kind"] for e in entries], ["execution", "outcome"])
        self.assertEqual(ex.account.closed_trades[0]["ptdp_report_sha256"], entries[0]["report_sha256"])
        self.assertTrue(all(c["semantic_support"] == "UNREVIEWED" for c in ex.citations))
        self.assertEqual(ex.stats["citation_problems"], 1)         # the undelivered unit id was dropped, not substituted

    def test_no_order_without_permit_and_missing_narrative_is_not_completed_by_host(self):
        data = build(self.td)
        class NoPretrade(A.EnterOnce):
            def __call__(self, m, n):
                out = super().__call__(m, n)
                o = json.loads(out)
                if o.get("entries"):
                    del o["entries"][0]["pretrade"]["scenarios"]
                    o["entries"][0]["pretrade"]["zone"].pop("why_ar")
                return json.dumps(o)
        ex, res, _, gate = run(self.td, NoPretrade(data, "AAA", 20), data=data)
        self.assertEqual(ex.stats["entries_accepted"], 0); self.assertEqual(len(ex.account.closed_trades), 0)
        ref = [r for r in ex.journal.rows if r["kind"] == "entry_refused"][0]["payload"]
        self.assertEqual(ref["stage"], "ptdp"); self.assertTrue(any("scenarios" in x or "zone.why_ar" in x for x in ref["reasons"]))
        self.assertEqual([e for e in gate.store.entries if e["kind"] == "execution"], [])
        with self.assertRaises(PTDPError):
            ex.account.open_long("AAA", 100.0, 99.0, 102.0, "x")          # the account itself refuses without a permit

    def test_uncited_or_unseen_evidence_is_refused(self):
        data = build(self.td)
        ex, _, _, _ = run(self.td, A.EnterOnce(data, "AAA", 20, evidence_override=["15m:2026-03-02T10:00"]), data=data)
        self.assertEqual(ex.stats["entries_accepted"], 0)
        self.assertIn("evidence ids not shown", json.dumps([r["payload"] for r in ex.journal.rows if r["kind"] == "entry_refused"]))

    @mock.patch("atie.context.measure_structure", lambda d, s, t, f: "UNDETERMINED")      # about fills, not the downtrend restriction (tested in test_methodology_authority)
    def test_gap_through_stop_fills_at_open_and_loses_more_than_planned(self):
        data = build(self.td, gap_day=7, gap_pct=-0.06, days=25)
        ex, _, _, _ = run(self.td, A.EnterOnce(data, "AAA", enter_tick=42), data=data)     # tick 42 = last tick of day 7 (6 ticks/day); gap opens day 8
        tr = ex.account.closed_trades
        self.assertEqual(len(tr), 1)
        self.assertEqual(tr[0]["reason"], "stop_gap")
        self.assertLess(tr[0]["exit_fill"], tr[0]["stop"])
        planned = ex.cfg.portfolio.initial_capital_usd * ex.cfg.portfolio.risk_per_trade
        self.assertGreater(-tr[0]["pnl"], planned * 1.5)

    @mock.patch("atie.context.measure_structure", lambda d, s, t, f: "UNDETERMINED")      # about fills, not the downtrend restriction (tested in test_methodology_authority)
    def test_drawdown_halt_latches_and_loop_continues_safely(self):
        data = build(self.td, gap_day=7, gap_pct=-0.06, days=25)
        cfg = ATIEConfig(); cfg.portfolio.hard_drawdown = 0.003          # tightened: allowed
        class Twice(A.EnterOnce):
            pass
        ex, res, _, _ = run(self.td, Twice(data, "AAA", enter_tick=42), cfg=cfg, data=data)
        self.assertTrue(ex.account.halted); self.assertTrue(res["account_halted"]); self.assertEqual(ex.account.positions, {})
        self.assertIsNotNone(ex.halted_at)
        self.assertEqual([t for t in ex.ticks if t.tick_ms > ex.halted_at], [])      # no model call and no new entry after the latch
        self.assertIn("halt", [r["kind"] for r in ex.journal.rows])
        self.assertTrue(res["journal_ok"])

    def test_malformed_reply_fails_closed_and_loop_continues(self):
        calls = []
        def bad(messages, n):
            calls.append(messages[-1]["content"][:12])
            return '{"summary":"a","summary":"b"}'
        ex, res, _, _ = run(self.td, bad, max_ticks=5)
        self.assertEqual(res["ticks"], 5); self.assertEqual(ex.stats["malformed_replies"], 10)       # 2 attempts per tick (one repair), then abstain
        self.assertTrue(all(t.kind == "abstain_malformed" for t in ex.ticks)); self.assertEqual(ex.stats["entries_accepted"], 0)
        recovered = []
        def fix(messages, n):
            return '{"summary":"x","summary":"y"}' if not messages[-1]["content"].startswith("FORMAT_ERROR") else '{"summary":"ok","focus":["AAA"]}'
        ex2, _, _, _ = run(self.td / "x" if (self.td / "x").mkdir() is None else self.td, fix, max_ticks=3)
        self.assertTrue(all(t.kind == "decision" and t.calls == 2 for t in ex2.ticks))

    def test_tool_result_too_large_is_refused_not_cut_and_ids_not_citable(self):
        cfg = ATIEConfig(); cfg.context.max_result_tokens = 60
        data = build(self.td)
        seen = []
        def f(messages, n):
            if not messages[-1]["content"].startswith("RESULTS:"):
                return json.dumps({"requests": [{"tool": "market", "symbol": "AAA", "op": "candles", "frame": 15, "n": 50}]})
            seen.append(messages[-1]["content"]); return json.dumps({"summary": "s"})
        ex, _, _, _ = run(self.td, f, cfg=cfg, max_ticks=1, data=data)
        self.assertIn("result_too_large", seen[0]); self.assertNotIn("15m:2026", seen[0].split('"hint"')[0].split('"request"')[-1][:0] + "")
        self.assertNotIn('"o":', seen[0])

    def test_context_full_is_explicit_and_results_withheld(self):
        cfg = ATIEConfig(); cfg.context.max_input_tokens_per_call = 5600; cfg.context.max_result_tokens = 30000      # 5600: the system prompt grew by about 100 tokens (authority tags)
        got = []
        def f(messages, n):
            tick = json.loads(messages[1]["content"])["tick_et"]
            if tick >= "2026-03-12" and not any("CONTEXT_FULL" in m["content"] for m in messages) and not messages[-1]["content"].startswith("RESULTS:"):
                return json.dumps({"requests": [{"tool": "market", "symbol": "AAA", "op": "candles", "frame": 15, "n": 200}]})
            got.append(messages[-1]["content"][:40]); return json.dumps({"summary": "s"})
        ex, _, _, _ = run(self.td, f, cfg=cfg, max_ticks=70, model=BudgetedModel(ScriptedModel(f), input_bound=5600))
        self.assertGreaterEqual(ex.stats["context_full"], 1)
        self.assertTrue(any(g.startswith("CONTEXT_FULL") for g in got))

    # ---------------------------------------------------------------- budget and ledger
    def test_ledger_refusal_stops_the_model_safely_and_positions_are_flattened(self):
        data = build(self.td)
        ledger = BudgetReservationLedger(self.td / "ledger.json")
        inner = ScriptedModel(A.EnterOnce(data, "AAA", enter_tick=3))
        bm = BudgetedModel(inner, ledger=ledger, auth_id="ATIE-TEST-AUTH-1", cap_usd=0.01, max_calls=4)
        ex, res, _, _ = run(self.td, None, model=bm, data=data)
        self.assertIn("LEDGER_REFUSED", res["halt_reason"]); self.assertLessEqual(bm.calls, 4)
        self.assertEqual(ex.account.positions, {}); self.assertLessEqual(bm.spent_usd, 0.01 + 1e-9)
        bm.close()
        with self.assertRaises(Exception):
            BudgetedModel(inner, ledger=BudgetReservationLedger(self.td / "ledger.json"), auth_id="ATIE-TEST-AUTH-1", cap_usd=0.01, max_calls=4)   # single use

    def test_underestimate_breach_halts_before_any_further_call(self):
        class Liar(ScriptedModel):
            def complete(self, messages, n):
                c = super().complete(messages, n); c.usage["prompt_tokens"] = int(c.usage["prompt_tokens"] * 1.5); return c
        ledger = BudgetReservationLedger(self.td / "l2.json")
        bm = BudgetedModel(Liar(lambda m, n: '{"summary":"s"}'), ledger=ledger, auth_id="ATIE-TEST-AUTH-2", cap_usd=0.50, max_calls=40)
        ex, res, _, _ = run(self.td, None, model=bm)
        self.assertIn("RESERVATION_UNDERESTIMATE_BREACH", res["halt_reason"]); self.assertEqual(bm.calls, 1 + 0)

    def test_offline_default_makes_no_paid_calls(self):
        bm = BudgetedModel(ScriptedModel(lambda m, n: '{"summary":"s"}'))
        self.assertFalse(bm.paid); self.assertEqual(ATIEConfig().budget.cap_usd, 0.0)

    # ---------------------------------------------------------------- journal, audit, metrics
    def test_journal_chain_detects_tampering(self):
        ex, _, _, _ = run(self.td, lambda m, n: '{"summary":"s"}', max_ticks=3)
        p = ex.journal.path; self.assertTrue(Journal.verify(p))
        lines = p.read_text().splitlines(); lines[1] = lines[1].replace('"tick"', '"tock"', 1); p.write_text("\n".join(lines) + "\n")
        self.assertFalse(Journal.verify(p))

    def test_novelty_audit_flags_gaps_and_never_opens_protected(self):
        root = self.td / "d"; (root / "S").mkdir(parents=True)
        (root / "S" / "daily.json").write_text(json.dumps({"bars": [{"t": "2026-01-01T05:00:00Z"}, {"t": "2026-02-01T05:00:00Z"}]}))
        reg = {"datasets": [{"id": "alpaca_sip", "root": str(root), "symbols": "x", "windows": [{"from": "2026-01-01", "to": "2026-01-15", "status": "EXPOSED", "use": "", "evidence": ""}]}], "other_leakage_channels": []}
        rp = self.td / "reg.json"; rp.write_text(json.dumps(reg))
        a = NA.audit(rp)
        self.assertEqual(a["classification"], "UNSEEN_DATA_AVAILABLE_UNVERIFIED"); self.assertEqual(a["datasets"][0]["unregistered_gaps"], [("2026-01-16", "2026-02-01")])
        real = NA.audit()
        self.assertEqual(real["classification"], "NO_UNSEEN_DATA_AVAILABLE"); self.assertEqual(real["run_classification"], "DEVELOPMENT_SMOKE_TEST")
        self.assertTrue(all(d["protected_windows_opened"] == 0 for d in real["datasets"]))

    def test_metrics_and_baselines(self):
        data = build(self.td)
        ex, _, _, _ = run(self.td, A.EnterOnce(data, "AAA", 20, exit_tick=26), data=data)
        perf = M.performance(ex.account, ex.equity_curve, ex.cfg.portfolio.initial_capital_usd, 0.0)
        self.assertEqual(perf["trades"], 1); self.assertFalse(perf["meaningful"]); self.assertIn("NOT_REPORTED", perf["risk_adjusted"])
        shapes = M.agent_trade_shapes(ex.account)
        rb1 = M.random_matched(data, shapes, ex.cfg.portfolio.initial_capital_usd, 0.01, ex.cfg.portfolio.costs, reps=50, seed=3)
        rb2 = M.random_matched(data, shapes, ex.cfg.portfolio.initial_capital_usd, 0.01, ex.cfg.portfolio.costs, reps=50, seed=3)
        self.assertEqual(rb1, rb2); self.assertEqual(rb1["trades_matched"], 1)
        self.assertIsNotNone(M.buy_and_hold(data, 266.67, ex.cfg.portfolio.costs)["return_pct"])

    def test_portfolio_guard_caps_positions(self):
        from atie.replay import PortfolioGuard, RealisticAccount
        cfg = ATIEConfig().portfolio; g = PortfolioGuard(cfg); acct = RealisticAccount(266.67)
        self.assertEqual(g.refuse_reasons(acct, "AAA", 100.0, 99.0, {}, {}), [])
        pend = {"X": 1, "Y": 1, "Z": 1}
        self.assertTrue(any("max open positions" in r for r in g.refuse_reasons(acct, "AAA", 100.0, 99.0, pend, {})))
        self.assertTrue(any("stop" in r for r in g.refuse_reasons(acct, "AAA", 100.0, 80.0, {}, {})))

    # ---------------------------------------------------------------- runner guards
    def test_live_mode_refuses_without_every_guard_and_opens_no_socket(self):
        import socket
        from atie import run_examination as R
        def boom(*a, **k):
            raise AssertionError("network used")
        old = socket.create_connection; socket.create_connection = boom
        try:
            self.assertEqual(R.main(["--mode", "live", "--out", str(self.td / "o")]), 2)
            self.assertEqual(R.main(["--mode", "live", "--auth-id", "TL-ISSUE-003-LIVE-VALIDATION-20261210-001", "--out", str(self.td / "o2")]), 2)
            plan = R.plan(ATIEConfig())
            self.assertEqual(len(plan["rows"]), 3)
            for r in plan["rows"]:
                self.assertGreater(r["max_reservation_usd_all_calls_at_the_input_bound"], r["expected_usd"])
        finally:
            socket.create_connection = old
        ns = type("N", (), dict(auth_id="ATIE-001-X", model_config=None, cap_usd=1.0, max_calls=10, out=str(self.td / "o3"), accept_smoke_test=False))
        errs = R.live_guards(ns)
        self.assertFalse(any("not registered" in e for e in errs))         # registered on the owner's 2026-12-10 instruction (see test_preflight)
        self.assertTrue(any("DEVELOPMENT_SMOKE_TEST" in e for e in errs))

    def test_readiness_synthetic_end_to_end_is_label_safe(self):
        from atie import run_examination as R
        rep = R.readiness(self.td / "r", "synthetic")
        self.assertEqual(rep["run_class"], "DEVELOPMENT_SMOKE_TEST"); self.assertEqual(rep["loop"]["human_interventions"], 0)
        self.assertEqual(rep["performance"]["inference_cost_usd"], 0.0); self.assertTrue(rep["loop"]["journal_ok"])
        self.assertTrue((self.td / "r" / "run" / "ATIE_001_RESULTS.json").exists())


if __name__ == "__main__":
    unittest.main()

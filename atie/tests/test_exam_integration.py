"""TL-INT-48 final native integration verification: the actual CandidateFactory, the handoff's candidate_port seam, an inference-disabled BudgetedModel substitute, synthetic data only."""
import hashlib
import importlib.util
import inspect
import json
import socket
import tempfile
import threading
import unittest
from pathlib import Path

from atie import exam_wire as W
from atie import exam_view_verify as V
from atie.exam_wire_run import (CandidateFactory, OfflineBudgetedModel, RunBudget, ZeroAuthorizationModel, confine_market_service)
from atie.exam_wire_stub import ExaminerStub
from atie.models import BudgetBreach, Completion
from atie.tests.test_exam_wire import DummyLib, ExampleModel, counter_clock, make_view, market_from

HANDOFF = Path(__file__).resolve().parents[1] / "exam_handoff"
EX = HANDOFF / "examples"
NAMES = ("DUMMY_000", "DUMMY_001", "DUMMY_002", "DUMMY_003", "DUMMY_004")


def load_port():
    spec = importlib.util.spec_from_file_location("candidate_port", HANDOFF / "candidate_port.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


class Script:
    """Script-only substitute: replays the example's lookups and response fields."""

    def __init__(self, d):
        self.m = ExampleModel(d)

    def __call__(self, messages, n):
        return self.m.complete(messages, n).text


class Host:
    """Examiner-side pieces for one alias: the stub lock owner, evidence synchronization and the private audit channel."""

    def __init__(self, td, schemas, wrong_digest=False):
        self.stub, self.audit, self.synced, self.wrong = ExaminerStub(td, schemas), [], {}, wrong_digest

    def evidence_sync(self, alias, ev, blobs):
        self.synced[alias] = (ev, blobs)
        return ("0" * 64) if self.wrong else hashlib.sha256(ev).hexdigest()


class Base(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory(); self.td = Path(self._td.name)
        self.schemas = W.Schemas()

    def tearDown(self):
        self._td.cleanup()

    def factory(self, name, host=None, **kw):
        d = EX / name
        view, dg = make_view()
        host = host or Host(self.td / "host", self.schemas)
        root = self.td / "root" / name
        root.mkdir(parents=True)
        model = OfflineBudgetedModel(Script(d))
        f = CandidateFactory(root, model, view, dg, market_service=market_from(d), schemas=self.schemas, audit_channel=host.audit.append, evidence_sync=host.evidence_sync, **kw)
        return f, host, model, d, view


class FiveExchanges(Base):
    def run_one(self, name):
        port = load_port()
        d = EX / name
        view, dg = make_view()
        host = Host(self.td / "host", self.schemas)
        root = self.td / "root" / name
        root.mkdir(parents=True)
        model = OfflineBudgetedModel(Script(d))
        rpc = market_from(d)
        # the handoff's own binder: it refuses non-DUMMY aliases, a model without synthetic_only, and a non-empty root
        s = port.bind_dummy(root, name, model, view, dg, rpc, factory_class=lambda r, m, v, dgst, market_service: CandidateFactory(r, m, v, dgst, market_service=market_service, schemas=self.schemas,
                                                                                                                                  audit_channel=host.audit.append, evidence_sync=host.evidence_sync))
        self.assertIsNone(s.bind_routing((d / "routing.json").read_bytes()))
        ms = s.open((d / "1-item.json").read_bytes())                                  # open(item_bytes) -> methodSubmit bytes
        ack = host.stub.lock_method(name, ms, host.synced[name][0])
        self.assertIsNone(s.on_method_ack(ack))                                         # -> no payload
        card = host.stub.comparison_card(name, json.loads((d / "comparisonCard.json").read_bytes())["instructions"])
        cs = s.on_comparison_card(card)                                                 # -> comparisonSubmit bytes
        final = host.stub.lock_comparison(name, cs)
        self.assertIsNone(s.on_final_ack(final))                                        # -> no payload
        return s, host, model, d, ms, ack, card, cs, final, rpc

    def test_all_five_exchanges_through_the_actual_factory_and_the_handoff_binder(self):
        for name in NAMES:
            with self.subTest(name):
                s, host, model, d, ms, ack, card, cs, final, rpc = self.run_one(name)
                self.assertEqual(s.method_response, (d / "methodResponse.json").read_bytes())
                self.assertEqual(cs, (d / "comparisonSubmit.json").read_bytes())
                self.assertEqual(final, (d / "finalAck.json").read_bytes())
                # the adapter's evidence log carries the adapter's own timestamps, so methodSubmit and methodAck differ from the golden bytes by the evidence digest ONLY; the host synchronized and accepted them
                self.assertEqual(json.loads(ms)["response"], json.loads((d / "methodSubmit.json").read_bytes())["response"])
                self.assertEqual(json.loads(ack)["method_digest"], json.loads((d / "methodAck.json").read_bytes())["method_digest"])
                self.assertEqual(s._state(), "CLOSED"); self.assertEqual(model.calls, ModelCalls[name])
                self.assertFalse(model.paid)
                # evidence-log synchronization: the host received the adapter's exact bytes and blobs, and their digest equals the digest in the receipt
                ev, blobs = host.synced[name]
                self.assertEqual(hashlib.sha256(ev).hexdigest(), json.loads(ack)["evidence_log_digest"])
                self.assertTrue(all(hashlib.sha256(b).hexdigest() == h for h, b in blobs.items()))
                if name == "DUMMY_004":                                                   # delivery acknowledgements carry the SHA-256 of the delivered bytes
                    self.assertEqual(len(rpc.acks), 3)
                    for a_, e in zip(rpc.acks, [json.loads(x) for x in ev[:-1].split(b"\n") if b"market_result" in x]):
                        self.assertEqual(a_, e["payload_sha256"])
                if name == "DUMMY_002":                                                   # knowledge delivery crossed the private audit channel with ids, authority and exact text
                    k = [a for a in host.audit if a["kind"] == "knowledge_delivery"][0]
                    self.assertEqual(k["units"][0]["unit_id"], "TEST_COLOR"); self.assertEqual(k["units"][0]["authority"], "AA_ORIGINAL")
                    self.assertEqual(k["units"][0]["text_sha256"], hashlib.sha256(k["units"][0]["text"].encode()).hexdigest())

    def test_the_binder_refuses_a_real_alias_a_live_marker_or_a_used_root(self):
        port = load_port()
        view, dg = make_view()
        host = Host(self.td / "h", self.schemas)
        class NotSynthetic(OfflineBudgetedModel):
            synthetic_only = False
        rpc = market_from(EX / "DUMMY_004")
        mk = lambda r, m, v, d_, market_service: CandidateFactory(r, m, v, d_, market_service=market_service, schemas=self.schemas)
        for alias, model, prep in (("REAL_ALIAS_01", OfflineBudgetedModel(lambda m, n: ""), None), ("DUMMY_000", NotSynthetic(lambda m, n: ""), None), ("DUMMY_000", OfflineBudgetedModel(lambda m, n: ""), "used")):
            root = self.td / f"b{alias}{type(model).__name__}{prep}"
            root.mkdir()
            if prep:
                (root / "x").write_text("x")
            with self.assertRaises(RuntimeError):
                port.bind_dummy(root, alias, model, view, dg, rpc, factory_class=mk)

    def test_describe_reports_the_exact_signatures(self):
        port = load_port()
        f, host, model, d, view = self.factory("DUMMY_000")
        s = f.session("DUMMY_000")
        desc = port.describe(CandidateFactory, s)
        norm = lambda x: x.replace("'", "")
        self.assertEqual(norm(desc["on_method_ack"]), "(ack_bytes: bytes) -> Optional[bytes]")
        self.assertEqual(norm(desc["on_comparison_card"]), "(card_bytes: bytes) -> bytes")
        self.assertEqual(norm(desc["on_final_ack"]), "(final_bytes: bytes) -> Optional[bytes]")
        self.assertEqual(norm(desc["open"]), "(*args: bytes) -> bytes")
        self.assertIn("market_service", desc["factory"])


ModelCalls = {"DUMMY_000": 2, "DUMMY_001": 2, "DUMMY_002": 3, "DUMMY_003": 2, "DUMMY_004": 5}


class Synchronization(Base):
    def test_a_host_digest_that_disagrees_blocks_the_submission(self):
        host = Host(self.td / "h", self.schemas, wrong_digest=True)
        f, host, model, d, view = self.factory("DUMMY_004", host=host)
        s = f.session("DUMMY_004"); s.bind_routing((d / "routing.json").read_bytes())
        out = s.open((d / "1-item.json").read_bytes())
        self.assertEqual(json.loads(out)["code"], "DIGEST")
        self.assertEqual(s._state(), "METHOD")                                           # nothing was submitted, nothing was locked
        self.assertIsNone(s.resend_method_submit())
        self.assertTrue((s.store.dir / "incidents.jsonl").exists())

    def test_without_a_sync_callback_the_run_is_marked_unsynchronized(self):
        d = EX / "DUMMY_001"
        view, dg = make_view()
        model = OfflineBudgetedModel(Script(d))
        f = CandidateFactory(self.td / "r", model, view, dg, market_service=market_from(d), schemas=self.schemas)
        s = f.session("DUMMY_001"); s.bind_routing((d / "routing.json").read_bytes()); s.open((d / "1-item.json").read_bytes())
        self.assertIn("evidence_not_synchronized", (s.store.dir / "journal.jsonl").read_text())


class LockingDuplicatesRestartIsolation(Base):
    def drive(self, name, host=None):
        f, host, model, d, view = self.factory(name, host)
        s = f.session(name); s.bind_routing((d / "routing.json").read_bytes())
        ms = s.open((d / "1-item.json").read_bytes())
        return f, host, model, d, s, ms

    def test_duplicates_and_changed_bodies(self):
        f, host, model, d, s, ms = self.drive("DUMMY_004")
        ack = host.stub.lock_method("DUMMY_004", ms, host.synced["DUMMY_004"][0])
        self.assertIsNone(s.on_method_ack(ack)); self.assertIsNone(s.on_method_ack(ack))
        self.assertEqual(json.loads(s.open((d / "1-item.json").read_bytes()))["code"], "STATE")          # a second opening never restarts METHOD
        card = host.stub.comparison_card("DUMMY_004", "x")
        a = s.on_comparison_card(card); calls = model.calls
        self.assertEqual(s.on_comparison_card(card), a); self.assertEqual(model.calls, calls)
        changed = ms.replace(b'"observations":"', b'"observations":"Y')
        self.assertEqual(json.loads(host.stub.lock_method("DUMMY_004", changed, host.synced["DUMMY_004"][0]))["code"], "CONFLICT")
        final = host.stub.lock_comparison("DUMMY_004", a)
        self.assertIsNone(s.on_final_ack(final)); self.assertIsNone(s.on_final_ack(final))

    def test_restart_recovery_through_the_factory(self):
        f, host, model, d, s, ms = self.drive("DUMMY_004")
        r = f.recover("DUMMY_004")
        self.assertEqual(r._state(), "AWAITING_ACK"); self.assertEqual(r.resend_method_submit(), ms)
        ack = host.stub.lock_method("DUMMY_004", ms, host.synced["DUMMY_004"][0])
        self.assertIsNone(r.on_method_ack(ack))
        r2 = f.recover("DUMMY_004")
        self.assertEqual(r2._state(), "LOCKED")
        self.assertEqual(json.loads(r2.open((d / "1-item.json").read_bytes()))["code"], "STATE")

    def test_cross_session_isolation(self):
        sessions = {}
        host = Host(self.td / "host", self.schemas)
        for name in ("DUMMY_001", "DUMMY_003"):
            f, _, model, d, view = self.factory(name, host)
            s = f.session(name); s.bind_routing((d / "routing.json").read_bytes())
            sessions[name] = (s, d)
        mss = {n: s.open((d / "1-item.json").read_bytes()) for n, (s, d) in sessions.items()}
        acks = {n: host.stub.lock_method(n, mss[n], host.synced[n][0]) for n in sessions}
        sA, _ = sessions["DUMMY_001"]
        self.assertEqual(json.loads(sA.on_method_ack(acks["DUMMY_003"]))["code"], "ISOLATION")           # another alias's receipt
        self.assertEqual(json.loads(sA.bind_routing((EX / "DUMMY_003" / "routing.json").read_bytes()))["code"], "ISOLATION")
        self.assertEqual(sA._state(), "AWAITING_ACK")
        for n, (s, d) in sessions.items():                                                               # each store holds only its own alias
            blob = "".join(p.read_text(errors="ignore") for p in s.store.dir.glob("*.json*"))
            other = "DUMMY_003" if n == "DUMMY_001" else "DUMMY_001"
            self.assertNotIn(other, blob)
        self.assertNotEqual(sessions["DUMMY_001"][0].store.dir, sessions["DUMMY_003"][0].store.dir)

    def test_concurrent_sessions_do_not_interfere(self):
        host = Host(self.td / "host", self.schemas)
        out = {}
        def run(name):
            f, _, model, d, view = self.factory(name, host)
            s = f.session(name); s.bind_routing((d / "routing.json").read_bytes())
            ms = s.open((d / "1-item.json").read_bytes())
            out[name] = (s.method_response == (d / "methodResponse.json").read_bytes(), ms)
        ts = [threading.Thread(target=run, args=(n,)) for n in NAMES]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertTrue(all(v[0] for v in out.values())); self.assertEqual(len(out), 5)


class KnowledgeViewAndBudget(Base):
    def test_digest_conventions_are_named_and_the_selected_one_is_enforced(self):
        v, dg = make_view()
        d = v.all_digests()
        self.assertEqual(set(d), set(W.TeachingView.CONVENTIONS)); self.assertEqual(len(set(d.values())), 3)
        self.assertEqual(dg, d["native_v1"])
        ex = EX / "DUMMY_002"
        for conv in W.TeachingView.CONVENTIONS:
            model = OfflineBudgetedModel(Script(ex))
            f = CandidateFactory(self.td / f"c{conv}", model, v, d[conv], market_service=market_from(ex), schemas=self.schemas, view_digest_convention=conv)
            s = f.session("DUMMY_002"); s.bind_routing((ex / "routing.json").read_bytes())
            self.assertEqual(json.loads(s.open((ex / "1-item.json").read_bytes()))["alias"], "DUMMY_002")
        wrong = CandidateFactory(self.td / "w", OfflineBudgetedModel(Script(ex)), v, d["ids_sorted_lf"], market_service=market_from(ex), schemas=self.schemas, view_digest_convention="native_v1")
        s = wrong.session("DUMMY_002"); s.bind_routing((ex / "routing.json").read_bytes())
        self.assertEqual(json.loads(s.open((ex / "1-item.json").read_bytes()))["code"], "ISOLATION")

    def test_an_examiner_unit_allowlist_defines_the_view_and_the_library_is_untouched(self):
        lib = DummyLib()
        before = json.dumps(lib.units, sort_keys=True)
        v = W.TeachingView(lib, allowed_unit_ids=["TEST_COLOR"])
        self.assertEqual(v.member_ids(), ["TEST_COLOR"])
        self.assertEqual([i for i, _ in v.search("q")], ["TEST_COLOR"])
        self.assertFalse(v.ok("POLICY_1"))
        self.assertEqual(json.dumps(lib.units, sort_keys=True), before)

    def test_the_operator_verifier_prints_counts_and_digests_never_ids_or_text(self):
        lib = DummyLib()
        lib.expansions = {"r.one": ["x"], "r.two": ["y"]}
        out = V.verify(lib, ["TEST_COLOR", "NOT_THERE", "TEST_COLOR"], ["r.one", "r.nope"])
        self.assertEqual((out["distinct"], out["found_in_library"], out["missing_from_library"], out["expansions_known_to_the_library"], out["expansions_unknown"]), (2, 1, 1, 1, 1))
        blob = json.dumps(out, ensure_ascii=False)
        self.assertNotIn("NOT_THERE", blob); self.assertNotIn("TEST_COLOR", blob); self.assertNotIn("أزرق", blob)
        shown = V.verify(lib, ["NOT_THERE"], [], show_missing=True)
        self.assertEqual(shown["missing_ids"], ["NOT_THERE"])
        dg = W.TeachingView(lib, allowed_unit_ids=["TEST_COLOR"]).digest("ids_sorted_lf")
        m = V.verify(lib, ["TEST_COLOR"], [], expect_digest=dg, convention="ids_sorted_lf")
        self.assertTrue(m["selected_convention_matches"]); self.assertEqual([c for c, ok in m["expected_digest_matches"].items() if ok], ["ids_sorted_lf"])

    def test_unscreened_expansion_ids_stay_refused_and_screened_ones_pass(self):
        ex = EX / "DUMMY_002"
        class M:
            name = "m"; synthetic_only = True; paid = False; calls = 0
            def __init__(self): self.i = 0
            def complete(self, m, n):
                self.i += 1; self.calls = self.i
                if self.i == 1:
                    return Completion(json.dumps({"knowledge": {"tool": "knowledge", "op": "search", "query": "q", "rule_ids": ["r.screened"]}}), None)
                if self.i == 2:
                    return Completion(json.dumps({"knowledge": {"tool": "knowledge", "op": "search", "query": "q", "rule_ids": ["r.other"]}}), None)
                return Completion('{"response":{"observations":"x"}}', None)
        v, dg = make_view()
        f = CandidateFactory(self.td / "e", M(), v, dg, market_service=market_from(ex), schemas=self.schemas, allowed_rule_ids=["r.screened"])
        s = f.session("DUMMY_002"); s.bind_routing((ex / "routing.json").read_bytes()); s.open((ex / "1-item.json").read_bytes())
        kinds = [json.loads(e)["kind"] for e in s.store.events()]
        self.assertEqual(kinds, ["item", "knowledge_request", "knowledge_result", "knowledge_request", "refusal"])

    def test_one_run_wide_ledger_480_calls_usd_ceiling_and_zero_effective_authorization(self):
        cfg = Path(__file__).resolve().parents[1] / "model_config_deepseek_flash.json"
        rb = RunBudget(self.td / "run_ledger.json", cfg)
        d0 = rb.describe()
        self.assertEqual((d0["max_requests"], d0["usd_ceiling_proposed"], d0["authorization_bound"], d0["effective_authorization_calls"], d0["effective_authorization_usd"]), (480, 7.0, False, 0, 0.0))
        self.assertEqual(d0["ledger_cap_used"], round(7.0 - 0.014215, 6))
        z = rb.model(object())
        self.assertIsInstance(z, ZeroAuthorizationModel)
        with self.assertRaises(BudgetBreach):
            z.complete([{"role": "user", "content": "x"}], 10)
        self.assertFalse((self.td / "run_ledger.json").exists())                                         # nothing was bound or written
        class Client:
            name = "c"
            def complete(self, messages, n):
                return Completion("{}", {"prompt_tokens": 100, "completion_tokens": 10})
        m = rb.model(Client(), owner_authorization_ref="cmsg_TEST", auth_id="TL-INT-48-RUNBUDGET-TEST")
        # two different alias sessions share this ONE model and therefore one ledger
        made = 0
        for _ in range(500):
            try:
                m.complete([{"role": "user", "content": "x" * 400}], 100); made += 1
            except BudgetBreach:
                break
        self.assertEqual(made, 480)
        st = json.loads((self.td / "run_ledger.json").read_text())
        self.assertEqual((st["max_requests"], st["requests_committed"], st["reserved_usd"]), (480, 480, 0.0))
        self.assertLess(st["committed_usd"], 7.0)

    def test_the_factory_is_the_only_place_a_model_enters_and_the_default_cannot_spend(self):
        rb = RunBudget(self.td / "l2.json", Path(__file__).resolve().parents[1] / "model_config_deepseek_flash.json")
        v, dg = make_view(); ex = EX / "DUMMY_001"
        f = CandidateFactory(self.td / "z", rb.model(None), v, dg, market_service=market_from(ex), schemas=self.schemas)
        s = f.session("DUMMY_001"); s.bind_routing((ex / "routing.json").read_bytes())
        out = s.open((ex / "1-item.json").read_bytes())
        self.assertEqual(json.loads(out)["code"], "UNAVAILABLE")                                         # no authorization: the question is never answered, nothing is spent
        self.assertIn("budget_halt", (s.store.dir / "journal.jsonl").read_text())


class Confinement(Base):
    def test_only_a_transport_proxy_may_cross_into_the_candidate_runtime(self):
        class Service:                                                                                    # an examiner-side object with stores and items
            def __init__(self): self.items = {}; self.bars = {}
            def __call__(self, b): return b
        for bad in (Service(), Path("/tmp"), "/tmp/x", {"a": 1}, ["x"], None, 5):
            with self.assertRaises(W.WireError):
                confine_market_service(bad)
        confine_market_service(market_from(EX / "DUMMY_004"))
        v, dg = make_view()
        with self.assertRaises(W.WireError):
            CandidateFactory(self.td / "q", OfflineBudgetedModel(lambda m, n: ""), v, dg, market_service=Service())

    def test_no_examination_material_or_production_loop_is_reachable_from_the_adapter_modules(self):
        import subprocess, sys
        root = Path(__file__).resolve().parents[2]
        code = "import sys; sys.path.insert(0, %r); sys.path.insert(0, %r); import atie.exam_wire_run; print(sorted(m for m in sys.modules if m.startswith(('atie', 'core')) or m in ('paper', 'ptdp')))" % (str(root), str(root / "runtime"))
        loaded = set(eval(subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=root).stdout))
        for forbidden in ("atie.loop", "atie.tools", "atie.monitor", "atie.replay", "atie.report", "atie.run_examination", "atie.economics", "atie.target_evidence", "atie.context", "paper"):
            self.assertNotIn(forbidden, loaded)                                                           # no order, replay, monitor, rules, portfolio or execution path in the import closure
        src = inspect.getsource(W) + inspect.getsource(sys.modules["atie.exam_wire_run"])
        for banned in ("exam_data", "eval_set", "B003", "corpus_inventory", "reference_answer", "TESTS_PREPARED", "benchmarks", "alpaca_sip", "TradingLab_Data"):
            self.assertNotIn(banned, src.replace('Path.home() / "TradingLab_Data" / "knowledge_library"', ""))

    def test_no_network_during_a_full_exchange(self):
        orig = socket.socket
        socket.socket = lambda *a, **k: (_ for _ in ()).throw(AssertionError("network"))
        try:
            f, host, model, d, view = self.factory("DUMMY_004")
            s = f.session("DUMMY_004"); s.bind_routing((d / "routing.json").read_bytes()); s.open((d / "1-item.json").read_bytes())
        finally:
            socket.socket = orig


if __name__ == "__main__":
    unittest.main()

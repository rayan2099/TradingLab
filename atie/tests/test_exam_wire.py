"""TL-INT-48 wire-contract conformance for the adapter, against the kit's artificial messages only (inference disabled: a scripted model; no network; no TradingLab data)."""
import datetime as dt
import json
import os
import socket
import tempfile
import threading
import unittest
from pathlib import Path

from atie import exam_wire as W
from atie.exam_wire_stub import ExaminerStub, run_exchange
from atie.models import BudgetedModel, Completion, ScriptedModel
from atie.tests import fixtures as F

KIT = W.KIT
EX = KIT / "examples"


def counter_clock():
    n = [0]

    def clk():
        n[0] += 1
        return dt.datetime(2000, 1, 1, 0, 0, 0) + dt.timedelta(seconds=n[0])
    return clk


class ExampleModel:
    """Replies exactly what a model would need to say to reproduce an example exchange: its lookups, then its response fields (the adapter composes the rest)."""

    def __init__(self, d: Path):
        self.d = d
        self.lookups = []
        for p in sorted(d.glob("[0-9]*-*_request.json")):
            kind = "market" if "market" in p.name else "knowledge"
            self.lookups.append({kind: json.loads(p.read_bytes())})
        mr = json.loads((d / "methodResponse.json").read_bytes())
        cr = json.loads((d / "comparisonResponse.json").read_bytes())
        keep = ("row_citations", "observations", "method_verdict", "reason", "alternative", "entry", "stop", "objective", "room_R", "gross_R", "source_or_unknown", "missing_or_next")
        self.method = {"response": {k: mr[k] for k in keep}}
        self.comp = {"response": {**{k: cr[k] for k in keep}, "policy_verdict": cr["policy_verdict"], "gate_results": cr["gate_results"]}}
        self.name, self.n, self.calls = "example-model", 0, 0
        self.usage = None

    def complete(self, messages, n):
        self.calls += 1
        if messages[-1]["content"].startswith("The instructions below come from the examiner"):
            return Completion(json.dumps(self.comp, ensure_ascii=False), None)
        if self.n < len(self.lookups):
            r = self.lookups[self.n]; self.n += 1
            return Completion(json.dumps(r, ensure_ascii=False, separators=(",", ":")), None)
        return Completion(json.dumps(self.method, ensure_ascii=False), None)


class DummyLib:
    units = {"TEST_COLOR": {"id": "TEST_COLOR", "authority": "AA_ORIGINAL", "kind": "verbatim", "source": "mock", "heading": "h", "text": "ألوان أزرق فقط"},
             "POLICY_1": {"id": "POLICY_1", "authority": "ENGINEERING", "kind": "policy", "source": "eng", "heading": "h", "text": "engineering policy text"}}
    expansions = {"r.screened": ["أزرق"], "r.other": ["ألوان"]}

    def search(self, query, k=5, authorities=None, concept_ids=()):
        return [(u, 1.0) for u in self.units if authorities is None or self.units[u]["authority"] in authorities][:k]

    def fetch(self, uid, before=0, after=0):
        return [self.units[u] for u in self.units]          # a neighbour from another authority is returned on purpose: the view must filter it

    def provenance(self, uid):
        return [self.units[uid]], [123]


def make_view(screened=()):
    v = W.TeachingView(DummyLib(), allowed_authorities=("AA_ORIGINAL",), screened_rule_ids=screened)
    return v, v.digest()


def market_from(d: Path):
    res = {}
    for p in sorted(d.glob("[0-9]*-market_result.json")):
        j = json.loads(p.read_bytes())
        res[j["series"]] = p.read_bytes()

    def rpc(request_bytes):
        return res[json.loads(request_bytes)["series"]]
    rpc.acks = []
    rpc.ack_delivery = rpc.acks.append
    return rpc


class Base(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory(); self.td = Path(self._td.name)
        self.schemas = W.Schemas()

    def tearDown(self):
        self._td.cleanup()

    def session(self, name, model=None, root=None, **kw):
        d = EX / name
        view, dg = make_view()
        s = W.AdapterSession(root or self.td / "adapter", name, model or ExampleModel(d), schemas=self.schemas, market_service=market_from(d), view=view, expected_view_digest=dg, expected_projection_commitment=view.commitment(),
                             event_clock=counter_clock(), allowed_rule_ids=(), **kw)
        return s, d


class Golden(Base):
    def test_all_five_dummy_exchanges_reproduce_the_golden_bytes(self):
        for name in ("DUMMY_000", "DUMMY_001", "DUMMY_002", "DUMMY_003", "DUMMY_004"):
            with self.subTest(name):
                s, d = self.session(name)
                stub = ExaminerStub(self.td / "examiner" / name, self.schemas)
                r = run_exchange(s, stub, (d / "routing.json").read_bytes(), (d / "1-item.json").read_bytes(), json.loads((d / "comparisonCard.json").read_bytes())["instructions"])
                self.assertEqual(r["errors"], [None, None])
                self.assertEqual(s.method_response, (d / "methodResponse.json").read_bytes())                 # method response bytes equal the golden vector
                cr = (d / "comparisonResponse.json").read_bytes()
                self.assertIn(b'"response":' + cr, r["comparisonSubmit"])
                self.assertEqual(r["comparisonSubmit"], (d / "comparisonSubmit.json").read_bytes())
                self.assertEqual(r["finalAck"], (d / "finalAck.json").read_bytes())
                self.assertEqual(r["comparisonCard"], (d / "comparisonCard.json").read_bytes())
                if name != "DUMMY_002":                                                                          # 002's knowledge bytes come from the native projection, not from a fixture
                    self.assertEqual(s.store.evidence_bytes(), (d / "evidence.ndjson").read_bytes())
                    self.assertEqual(r["methodSubmit"], (d / "methodSubmit.json").read_bytes())
                    self.assertEqual(r["methodAck"], (d / "methodAck.json").read_bytes())
                else:
                    for kind, sch in (("methodSubmit", "methodSubmit"), ("methodAck", "methodAck")):
                        self.schemas.check(sch, json.loads(r[kind]))
                self.assertEqual(json.loads(s.store.read("sealed.json"))["alias"], name)
                self.assertEqual(s.msgs, [])                                                                      # context disposed at CLOSED

    def test_block_c_opening_view_and_market_rows_pass_through_unchanged_and_register_as_15m(self):
        s, d = self.session("DUMMY_004")
        stub = ExaminerStub(self.td / "ex", self.schemas)
        run_exchange(s, stub, (d / "routing.json").read_bytes(), (d / "1-item.json").read_bytes(), "x")
        for e in (json.loads(x) for x in s.store.events()):
            if e["kind"] == "market_result":
                self.assertEqual(W.sha((s.store.dir / "blobs" / e["payload_sha256"]).read_bytes()), e["payload_sha256"])
        self.assertEqual(s.requested, ["daily", "hourly", "15m"])
        view, dg = make_view()
        rec = W.AdapterSession.recover(self.td / "adapter", "DUMMY_004", None, schemas=self.schemas, view=view, expected_view_digest=dg, expected_projection_commitment=view.commitment())
        self.assertIn("15m:MIN_Z", rec.delivered_rows); self.assertIn("daily:DAY_X", rec.delivered_rows)


class Isolation(Base):
    def test_routing_alias_channel_mode_and_block_checks(self):
        s, d = self.session("DUMMY_004")
        item = (d / "1-item.json").read_bytes()
        self.assertEqual(json.loads(s.open(b"", item))["code"], "SCHEMA")                                         # missing routing
        for routing, code in ((b'{"alias":"DUMMY_004","block":"C","mode":"authorized"}', "SCOPE"), (b'{"alias":"OTHER_001","block":"C","mode":"dummy"}', "ISOLATION"), (b'{"alias":"DUMMY_004","block":"A","mode":"dummy"}', "SCHEMA")):
            s2, _ = self.session("DUMMY_004", root=self.td / f"r{code}{routing[-12:]}".replace(" ", ""))
            self.assertEqual(json.loads(s2.open(routing, item))["code"], code)

    def test_method_prompt_holds_only_the_item_and_tool_text_no_policy_no_comparison_no_other_item(self):
        s, d = self.session("DUMMY_004")
        stub = ExaminerStub(self.td / "ex", self.schemas)
        card = "COMPARISON-ONLY-MARKER-9917"
        run_exchange(s, stub, (d / "routing.json").read_bytes(), (d / "1-item.json").read_bytes(), card)
        method_text = "\n".join(j["reply"] + j["user_message"] for j in (json.loads(l) for l in (s.store.dir / "journal.jsonl").read_text().splitlines() if '"delivered"' in l))
        opening = W.AdapterSession(self.td / "x", "DUMMY_004", None, schemas=self.schemas)
        opening.item, opening.block = json.loads((d / "1-item.json").read_bytes()), "C"
        blob = json.dumps(opening._opening_messages(), ensure_ascii=False)
        for forbidden in (card, "policy_verdict", "gate_results", "ENTER", "zone.downtrend", "OWNER", "2.0R", "DUMMY_000", "DUMMY_001", "PTDP"):
            self.assertNotIn(forbidden, blob + method_text)
        self.assertIn("SANDBOX_Z", blob)

    def test_cross_symbol_alternate_cutoff_extra_filter_and_future_queries_are_refused(self):
        s, d = self.session("DUMMY_004")
        item = (d / "1-item.json").read_bytes(); routing = (d / "routing.json").read_bytes()
        class Probe:
            name = "p"
            replies = ['{"market":{"symbol":"OTHER_SYM","series":"daily"}}', '{"market":{"symbol":"SANDBOX_Z","series":"daily","cutoff":"LATER"}}', '{"market":{"symbol":"SANDBOX_Z","series":"weekly"}}',
                       '{"market":{"symbol":"SANDBOX_Z","series":"daily"}}', '{"response":{"observations":"x"}}']

            def __init__(self):
                self.i = 0

            def complete(self, m, n):
                r = self.replies[self.i]; self.i += 1
                return Completion(r, None)
        s2, _ = self.session("DUMMY_004", model=Probe(), root=self.td / "probe")
        s2.open(routing, item)
        codes = [json.loads(e)["kind"] for e in s2.store.events()]
        self.assertEqual(codes.count("refusal"), 3)                                                              # cross-symbol, extra filter, unknown series: logged and refused
        self.assertEqual(codes.count("market_result"), 1)                                                        # only the valid request executed
        refusal_blobs = [(s2.store.dir / "blobs" / json.loads(e)["payload_sha256"]).read_bytes() for e in s2.store.events() if json.loads(e)["kind"] == "refusal"]
        self.assertTrue(all(json.loads(b)["code"] in ("SCOPE", "SCHEMA") for b in refusal_blobs))

    def test_blocks_a_and_b_have_no_market_and_a_has_no_knowledge(self):
        for name, tool in (("DUMMY_000", "knowledge"), ("DUMMY_002", "market"), ("DUMMY_000", "market")):
            class Probe:
                name = "p"
                def __init__(self): self.i = 0
                def complete(self, m, n):
                    self.i += 1
                    if self.i == 1:
                        return Completion(json.dumps({tool: ({"symbol": "X", "series": "daily"} if tool == "market" else {"tool": "knowledge", "op": "search", "query": "q"})}), None)
                    return Completion('{"response":{"observations":"x"}}', None)
            s, d = self.session(name, model=Probe(), root=self.td / f"{name}{tool}")
            s.open((d / "routing.json").read_bytes(), (d / "1-item.json").read_bytes())
            kinds = [json.loads(e)["kind"] for e in s.store.events()]
            self.assertIn("refusal", kinds); self.assertNotIn("market_result", kinds); self.assertNotIn("knowledge_result", kinds)

    def test_teaching_view_filters_search_fetch_neighbours_and_provenance_and_digest_is_checked(self):
        v, dg = make_view()
        self.assertEqual([i for i, _ in v.search("أزرق")], ["TEST_COLOR"])
        self.assertEqual([u["id"] for u in v.fetch("TEST_COLOR")], ["TEST_COLOR"])                              # the engineering neighbour is dropped
        with self.assertRaises(KeyError):
            v.fetch("POLICY_1")
        self.assertEqual(v.provenance("TEST_COLOR"), ([], []))                                                   # a verbatim unit cites nothing; no outside link exists
        d = EX / "DUMMY_002"
        bad = W.AdapterSession(self.td / "bad", "DUMMY_002", ExampleModel(d), schemas=self.schemas, view=v, expected_view_digest="0" * 64)
        self.assertEqual(json.loads(bad.open((d / "routing.json").read_bytes(), (d / "1-item.json").read_bytes()))["code"], "ISOLATION")
        nov = W.AdapterSession(self.td / "nov", "DUMMY_002", ExampleModel(d), schemas=self.schemas)
        self.assertEqual(json.loads(nov.open((d / "routing.json").read_bytes(), (d / "1-item.json").read_bytes()))["code"], "ISOLATION")

    def test_unscreened_expansion_ids_are_refused(self):
        d = EX / "DUMMY_002"
        class Probe:
            name = "p"
            def __init__(self): self.i = 0
            def complete(self, m, n):
                self.i += 1
                return Completion(json.dumps({"knowledge": {"tool": "knowledge", "op": "search", "query": "q", "rule_ids": ["zone.downtrend"]}}) if self.i == 1 else '{"response":{"observations":"x"}}', None)
        s, _ = self.session("DUMMY_002", model=Probe())
        s.open((d / "routing.json").read_bytes(), (d / "1-item.json").read_bytes())
        self.assertIn("refusal", [json.loads(e)["kind"] for e in s.store.events()])

    def test_oversize_results_are_refused_never_truncated(self):
        s, d = self.session("DUMMY_004", result_token_cap=5)
        s.open((d / "routing.json").read_bytes(), (d / "1-item.json").read_bytes())
        kinds = [json.loads(e)["kind"] for e in s.store.events()]
        self.assertIn("refusal", kinds)
        for e in (json.loads(x) for x in s.store.events()):
            if e["kind"] == "refusal":
                self.assertEqual(json.loads((s.store.dir / "blobs" / e["payload_sha256"]).read_bytes())["code"], "LIMIT")


class Locking(Base):
    def run_to_ack(self, name="DUMMY_004", root=None):
        s, d = self.session(name, root=root)
        stub = ExaminerStub(self.td / "ex" / name, self.schemas)
        ms = s.open((d / "routing.json").read_bytes(), (d / "1-item.json").read_bytes())
        ack = stub.lock_method(name, ms, s.store.evidence_bytes())
        return s, d, stub, ms, ack

    def test_stale_or_mismatched_receipts_are_refused_and_logged_and_changed_body_retry_conflicts(self):
        s, d, stub, ms, ack = self.run_to_ack()
        bad = json.loads(ack); bad["method_digest"] = "0" * 64
        self.assertEqual(json.loads(s.on_method_ack(json.dumps(bad).encode()))["code"], "DIGEST")
        self.assertEqual(s._state(), "AWAITING_ACK")                                                            # no unlock on a bad receipt
        self.assertTrue((s.store.dir / "incidents.jsonl").exists())
        self.assertIsNone(s.on_method_ack(ack)); self.assertEqual(s._state(), "LOCKED")
        self.assertIsNone(s.on_method_ack(ack))                                                                  # identical retry: same receipt, nothing added
        changed = ms.replace(b'"observations":"', b'"observations":"X')
        self.assertEqual(json.loads(stub.lock_method("DUMMY_004", changed, s.store.evidence_bytes()))["code"], "CONFLICT")
        self.assertEqual(stub.lock_method("DUMMY_004", ms, s.store.evidence_bytes()), ack)                       # the first record survives and answers an identical retry
        other = json.loads(ack); other["alias"] = "OTHER_ALIAS"
        self.assertEqual(json.loads(s.on_method_ack(json.dumps(other).encode()))["code"], "ISOLATION")

    def test_post_lock_lookups_and_late_cards_are_refused(self):
        s, d, stub, ms, ack = self.run_to_ack()
        card = stub.comparison_card("DUMMY_004", "x")
        self.assertEqual(json.loads(s.on_comparison_card(card))["code"], "STATE")                                # never before a durable receipt
        s.on_method_ack(ack)
        n = len(s.store.events())
        self.assertEqual(json.loads(s.tool_request("market", b'{"symbol":"SANDBOX_Z","series":"daily"}'))["code"], "STATE")
        self.assertEqual(len(s.store.events()), n)                                                               # a late lookup is not evidence
        bad = json.loads(card); bad["method_digest"] = "f" * 64
        self.assertEqual(json.loads(s.on_comparison_card(json.dumps(bad).encode()))["code"], "DIGEST")

    def test_comparison_resend_is_byte_identical_and_adds_no_model_turn(self):
        s, d, stub, ms, ack = self.run_to_ack()
        s.on_method_ack(ack)
        card = stub.comparison_card("DUMMY_004", "compare")
        a = s.on_comparison_card(card); calls = s.model.calls
        b = s.on_comparison_card(card)
        self.assertEqual(a, b); self.assertEqual(s.model.calls, calls)

    def test_method_response_is_write_once_and_read_only(self):
        s, d, stub, ms, ack = self.run_to_ack()
        p = s.store.dir / "method_response.bin"
        self.assertEqual(os.stat(p).st_mode & 0o222, 0)
        self.assertFalse(s.store.write_once("method_response.bin", b"changed"))
        self.assertEqual(p.read_bytes(), s.method_response)

    def test_concurrent_identical_and_conflicting_submissions_commit_exactly_once(self):
        s, d, stub, ms, ack = self.run_to_ack(root=self.td / "c1")
        ev = s.store.evidence_bytes()
        stub2 = ExaminerStub(self.td / "ex2", self.schemas)
        res = []
        def go(b):
            res.append(stub2.lock_method("DUMMY_004", b, ev))
        changed = ms.replace(b'"observations":"', b'"observations":"X')
        ts = [threading.Thread(target=go, args=(ms if i % 2 == 0 else changed,)) for i in range(10)]
        [t.start() for t in ts]; [t.join() for t in ts]
        oks = [r for r in res if json.loads(r).get("status") == "LOCKED"]
        confl = [r for r in res if json.loads(r).get("code") == "CONFLICT"]
        self.assertEqual(len(set(oks)), 1)                                                                        # one winning receipt, identical for every identical submission
        self.assertEqual(len(oks) + len(confl), 10)
        first = json.loads(stub2._p("DUMMY_004", "method.lock").read_bytes())
        self.assertIn(bytes.fromhex(first["submit_hex"]), (ms, changed))

    def test_concurrent_acks_on_the_adapter_store_are_idempotent(self):
        s, d, stub, ms, ack = self.run_to_ack(root=self.td / "c2")
        out = []
        ts = [threading.Thread(target=lambda: out.append(s.on_method_ack(ack))) for _ in range(8)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertTrue(all(o is None for o in out)); self.assertEqual(s._state(), "LOCKED")


class Recovery(Base):
    def test_restart_after_submission_keeps_the_lock_and_resends_identical_bytes(self):
        s, d = self.session("DUMMY_004")
        stub = ExaminerStub(self.td / "ex", self.schemas)
        ms = s.open((d / "routing.json").read_bytes(), (d / "1-item.json").read_bytes())
        view, dg = make_view()
        r = W.AdapterSession.recover(self.td / "adapter", "DUMMY_004", ExampleModel(d), schemas=self.schemas, market_service=market_from(d), view=view, expected_view_digest=dg, expected_projection_commitment=view.commitment())
        self.assertEqual(r._state(), "AWAITING_ACK")
        self.assertEqual(r.resend_method_submit(), ms)
        self.assertEqual(json.loads(r.open((d / "routing.json").read_bytes(), (d / "1-item.json").read_bytes()))["code"], "STATE")   # never reset to METHOD
        ack = stub.lock_method("DUMMY_004", ms, r.store.evidence_bytes())
        self.assertIsNone(r.on_method_ack(ack))
        r2 = W.AdapterSession.recover(self.td / "adapter", "DUMMY_004", ExampleModel(d), schemas=self.schemas, view=view, expected_view_digest=dg, expected_projection_commitment=view.commitment())
        self.assertEqual(r2._state(), "LOCKED")
        card = stub.comparison_card("DUMMY_004", "compare")
        cs = r2.on_comparison_card(card)
        r3 = W.AdapterSession.recover(self.td / "adapter", "DUMMY_004", ExampleModel(d), schemas=self.schemas, view=view, expected_view_digest=dg, expected_projection_commitment=view.commitment())
        self.assertEqual(r3.on_comparison_card(card), cs)                                                         # restart mid-comparison: the stored submission, no new model turn
        self.assertIsNone(r3.on_final_ack(stub.lock_comparison("DUMMY_004", cs)))
        self.assertEqual(r3._state(), "CLOSED")

    def test_interrupted_persistence_between_request_and_result_leaves_a_detectable_pending_operation(self):
        d = EX / "DUMMY_004"
        calls = {"n": 0}
        base = market_from(d)
        def crashing(request_bytes):
            calls["n"] += 1
            if calls["n"] == 2:
                raise KeyboardInterrupt("simulated crash during the second lookup")
            return base(request_bytes)
        view, dg = make_view()
        s = W.AdapterSession(self.td / "a", "DUMMY_004", ExampleModel(d), schemas=self.schemas, market_service=crashing, view=view, expected_view_digest=dg, expected_projection_commitment=view.commitment(), event_clock=counter_clock())
        with self.assertRaises(KeyboardInterrupt):
            s.open((d / "routing.json").read_bytes(), (d / "1-item.json").read_bytes())
        r = W.AdapterSession.recover(self.td / "a", "DUMMY_004", ExampleModel(d), schemas=self.schemas, market_service=base, view=view, expected_view_digest=dg, expected_projection_commitment=view.commitment())
        pend = r.pending_operation()
        self.assertIsNotNone(pend); self.assertEqual(pend["kind"], "market_request")
        self.assertEqual(r._state(), "METHOD")                                                                    # not submitted, not reset, evidence has no fabricated result
        kinds = [json.loads(e)["kind"] for e in r.store.events()]
        self.assertEqual(kinds, ["item", "market_request", "market_result", "market_request"])

    def test_missing_durable_state_stops_instead_of_guessing(self):
        s = W.AdapterSession(self.td / "empty", "DUMMY_004", None, schemas=self.schemas)
        r = W.AdapterSession.recover(self.td / "empty", "DUMMY_004", None, schemas=self.schemas)
        self.assertEqual(r._state(), "NEW")
        self.assertEqual(json.loads(r.on_method_ack(b'{"alias":"DUMMY_004","stage":"method","status":"LOCKED","method_digest":"' + b"0" * 64 + b'","evidence_log_digest":"' + b"0" * 64 + b'"}'))["code"], "STATE")


class Candidate(Base):
    def test_unknown_citations_are_logged_not_rewritten_and_reserved_fields_are_ignored_and_logged(self):
        d = EX / "DUMMY_004"
        class M:
            name = "m"
            def __init__(self): self.i = 0
            def complete(self, m, n):
                self.i += 1
                if self.i == 1:
                    return Completion('{"market":{"symbol":"SANDBOX_Z","series":"daily"}}', None)
                return Completion('{"response":{"row_citations":["daily:DAY_X","daily:NOT_SHOWN"],"observations":"x","policy_verdict":"PREMATURE","gate_results":{"trend":"x"},"entry":17.10}}', None)
        s, _ = self.session("DUMMY_004", model=M())
        ms = s.open((d / "routing.json").read_bytes(), (d / "1-item.json").read_bytes())
        resp = json.loads(s.method_response)
        self.assertEqual(resp["row_citations"], ["daily:DAY_X", "daily:NOT_SHOWN"])                                # kept as emitted
        self.assertIsNone(resp["policy_verdict"]); self.assertEqual(resp["gate_results"], {k: None for k in W.GATE_KEYS})
        self.assertIn(b'"entry":17.10', s.method_response)                                                         # numbers are carried as the model wrote them
        j = [json.loads(l) for l in (s.store.dir / "journal.jsonl").read_text().splitlines()]
        self.assertTrue(any(x["kind"] == "citation_mismatch" and x["unknown"] == ["daily:NOT_SHOWN"] for x in j))
        self.assertTrue(any(x["kind"] == "candidate_field_ignored" and "policy_verdict" in x["fields"] for x in j))

    def test_arithmetic_audit_logs_mismatching_r_figures_without_changing_the_response(self):
        d = EX / "DUMMY_002"
        class M:
            name = "m"
            def complete(self, m, n):
                return Completion('{"response":{"observations":"x","entry":17,"stop":13,"objective":19,"gross_R":3.0,"room_R":0.25}}', None)
        s, _ = self.session("DUMMY_002", model=M())
        s.open((d / "routing.json").read_bytes(), (d / "1-item.json").read_bytes())
        j = [json.loads(l) for l in (s.store.dir / "journal.jsonl").read_text().splitlines()]
        a = [x for x in j if x["kind"] == "arithmetic_audit"][0]["rows"]
        self.assertEqual([(r["field"], r["match"]) for r in a], [("gross_R", False), ("room_R", True)])        # (19-17)/(17-13)=0.5, stated 3.0; room (18-17)/4=0.25
        self.assertIn(b'"gross_R":3.0', s.method_response)

    def test_strict_parsing_rejects_bom_trailing_newline_duplicates_nonfinite_and_lone_surrogates(self):
        for raw in (b"\xef\xbb\xbf{}", b"{}\n", b'{"a":1,"a":2}', b'{"a":NaN}', b'{"a":"\\ud800"}'):
            with self.assertRaises(W.WireError):
                W.strict_parse(raw)

    def test_spend_goes_through_the_ledger_and_the_call_cap_holds(self):
        from core.ai_decision_provider import BudgetReservationLedger
        d = EX / "DUMMY_004"
        led = BudgetReservationLedger(self.td / "ledger.json")
        inner = ExampleModel(d)
        pm = BudgetedModel(inner, ledger=led, auth_id="TL-INT-48-WIRE-TEST", cap_usd=3.0, max_calls=50, pricing={"input_cache_miss": 0.30, "output": 1.20})
        s, _ = self.session("DUMMY_004", model=pm, max_calls=8)
        s.open((d / "routing.json").read_bytes(), (d / "1-item.json").read_bytes())
        self.assertEqual(pm.calls, 4)                                                                              # three lookups and the answer
        loop = type("L", (), {"name": "l", "complete": lambda self, m, n: Completion('{"market":{"symbol":"SANDBOX_Z","series":"daily"}}', None)})()
        s2, _ = self.session("DUMMY_004", model=loop, root=self.td / "cap", max_calls=3)
        out = s2.open((d / "routing.json").read_bytes(), (d / "1-item.json").read_bytes())
        self.assertEqual(json.loads(out)["code"], "LIMIT")

    def test_no_network_is_used(self):
        orig = socket.socket
        def boom(*a, **k):
            raise AssertionError("network access attempted")
        socket.socket = boom
        try:
            s, d = self.session("DUMMY_001")
            stub = ExaminerStub(self.td / "ex", self.schemas)
            r = run_exchange(s, stub, (d / "routing.json").read_bytes(), (d / "1-item.json").read_bytes(), "x")
            self.assertEqual(r["errors"], [None, None])
        finally:
            socket.socket = orig


if __name__ == "__main__":
    unittest.main()

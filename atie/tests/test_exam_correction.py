"""Regression tests for the TL-INT-48 correction ticket (base f405b41): 1 knowledge isolation and integrity, 2 rejected-result delivery accounting, 3 capability-bound administration authorization.
Synthetic fixtures only; an inert mock signer and broker; no provider is ever contacted."""
import json
import tempfile
import threading
import unittest
from pathlib import Path

from atie import exam_authz as Z
from atie import exam_wire as W
from atie.exam_wire_run import CandidateFactory, OfflineBudgetedModel
from atie.models import BudgetBreach, Completion
from core.knowledge_library import Library
from core.ai_decision_provider import estimate_tokens
from core.knowledge_loop import KnowledgeTools

AA, DER = "AA_ORIGINAL", "AA_DERIVED"


def unit(i, text, auth=AA, source="s", group=None, **kw):
    return dict(id=i, authority=auth, source=source, kind="sample", heading=i, text=text, group=group or i, prev=None, next=None, **kw)


def ranks(lib, query, **kw):
    return [(i, round(s, 6)) for i, s in lib.search(query, **kw)]


class Isolation(unittest.TestCase):
    def build(self, extra_excluded=0, terms=None):
        members = [unit(f"m{k}", f"violet fabric thread {k} loom", source=f"src{k}") for k in range(6)] + [unit("d1", "violet fabric derived note", DER, "srcd")]
        members[0]["next"] = "x_out"                                   # a link to an unapproved neighbour
        members[1]["prev"] = "x0"
        members[2]["parent_text"] = "SECRET parent text of another message"
        outs = [unit(f"x{k}", "violet violet violet fabric fabric", AA, f"xsrc{k}", group=f"xg{k}") for k in range(extra_excluded)]
        terms = terms or {"topic.fabric": ["violet", "fabric"], "topic.texture": ["loom", "thread"]}
        full = Library(members + outs, expansions=terms)
        return full, [m["id"] for m in members]

    def test_the_index_is_detached_and_ranks_equal_a_clean_eligible_only_library_despite_50_higher_ranked_excluded_matches(self):
        full, ids = self.build(extra_excluded=50)
        view = W.TeachingView(full, allowed_unit_ids=ids, screened_rule_ids=["topic.fabric"])
        clean, _ = self.build(extra_excluded=0, terms={"topic.fabric": ["violet", "fabric"]})
        self.assertEqual(view._iso.__class__.__name__, "Library")
        for q in ("violet fabric", "thread loom", "violet"):
            for auth in ((AA,), (DER,), None):
                self.assertEqual(ranks(view, q, k=8, authorities=auth, concept_ids=["topic.fabric"]), ranks(clean, q, k=8, authorities=auth, concept_ids=["topic.fabric"]), (q, auth))
        self.assertFalse(any(i.startswith("x") for i, _ in view.search("violet fabric", k=50)))
        self.assertFalse(hasattr(view, "_lib")); self.assertFalse(hasattr(view, "__getattr__"))
        self.assertNotIn("x0", view.units)

    def test_no_outside_neighbours_metadata_or_source_text_survive(self):
        full, ids = self.build(extra_excluded=3)
        view = W.TeachingView(full, allowed_unit_ids=ids)
        self.assertIsNone(view.units["m0"]["next"]); self.assertIsNone(view.units["m1"]["prev"])
        self.assertNotIn("parent_text", view.units["m2"])
        self.assertEqual([u["id"] for u in view.fetch("m0", before=2, after=2)], ["m0"])
        self.assertEqual(view._iso.source_texts, {})
        self.assertEqual(set(view.units["m0"]) - {"id", "source", "authority", "kind", "heading", "text", "group", "prev", "next"}, set())

    def test_auto_concepts_and_explicit_ids_are_restricted_to_the_screened_terms(self):
        full, ids = self.build(extra_excluded=2)
        raw = KnowledgeTools(full, original_first=True)
        self.assertIn("topic.texture", raw.auto_concepts("texture"))                                       # the defect: the wide library selects an unscreened topic
        view = W.TeachingView(full, allowed_unit_ids=ids, screened_rule_ids=["topic.fabric"])
        kt = KnowledgeTools(view, original_first=True)
        self.assertEqual(kt.auto_concepts("texture"), []); self.assertEqual(kt.auto_concepts("fabric"), ["topic.fabric"])
        self.assertEqual(sorted(view.expansions), ["topic.fabric"])
        self.assertEqual(view.expansions["topic.fabric"], ["violet", "fabric"])                                  # exact ordered terms
        with self.assertRaises(W.WireError):
            W.TeachingView(full, allowed_unit_ids=ids, screened_rule_ids=["topic.fabric", "topic.nope"])

    def test_original_first_behaviour_and_labels_survive_with_mixed_original_and_derived_hits(self):
        full, ids = self.build(extra_excluded=5)
        view = W.TeachingView(full, allowed_unit_ids=ids, screened_rule_ids=["topic.fabric"])
        clean, _ = self.build(extra_excluded=0, terms={"topic.fabric": ["violet", "fabric"]})
        a = KnowledgeTools(view, original_first=True).execute([{"op": "search", "query": "violet fabric", "rule_ids": ["topic.fabric"]}])[0]["results"]
        b = KnowledgeTools(clean, original_first=True).execute([{"op": "search", "query": "violet fabric", "rule_ids": ["topic.fabric"]}])[0]["results"]
        units = lambda r: [(x["unit_id"], x["answer_role"], x["authority"]) for x in r if "unit_id" in x]
        self.assertEqual(units(a), units(b))
        roles = [x[1] for x in units(a)]
        self.assertEqual(roles[0], "teacher_verbatim"); self.assertIn("project_compilation_not_his_words", roles)
        self.assertEqual(roles, sorted(roles, key=lambda r: r != "teacher_verbatim"))                           # originals first

    def test_construction_fails_closed(self):
        full, ids = self.build()
        for kw, why in (({"allowed_unit_ids": ids + ["ghost"]}, "missing"), ({"allowed_unit_ids": ids + [ids[0]]}, "duplicate"), ({"allowed_unit_ids": []}, "empty"),
                        ({"allowed_unit_ids": ids, "excluded_unit_ids": [ids[0]]}, "approved and excluded"), ({"allowed_unit_ids": ids, "excluded_sources": ["src1"]}, "approved in excluded source")):
            with self.subTest(why):
                with self.assertRaises(W.WireError) as cm:
                    W.TeachingView(full, **kw)
                self.assertEqual(cm.exception.code, "ISOLATION")

    def test_the_combined_gate_blocks_every_mutation_and_native_v1_is_unchanged_where_it_cannot_see_it(self):
        full, ids = self.build(extra_excluded=1)
        good = W.TeachingView(full, allowed_unit_ids=ids, screened_rule_ids=["topic.fabric"])
        nat, com = good.digest("native_v1"), good.commitment()
        W.verify_view(good, nat, "native_v1", com)                                                             # the intact view passes
        def rebuilt(mutate, **kw):
            f, i = self.build(extra_excluded=1)
            mutate(f)
            return W.TeachingView(f, allowed_unit_ids=i, screened_rule_ids=["topic.fabric"], **kw)
        cases = {
            "source": lambda f: f.units["m1"].__setitem__("source", "other"), "kind": lambda f: f.units["m1"].__setitem__("kind", "other"), "authority": lambda f: f.units["m1"].__setitem__("authority", DER),
            "text": lambda f: f.units["m1"].__setitem__("text", "changed text"), "heading": lambda f: f.units["m1"].__setitem__("heading", "h2"),
            "link": lambda f: f.units["m2"].__setitem__("next", "m3"), "evidence_pointer": lambda f: f.units["m2"].__setitem__("msg_id", "999"),
            "term_reordered": lambda f: f.expansions.__setitem__("topic.fabric", ["fabric", "violet"]), "term_changed": lambda f: f.expansions.__setitem__("topic.fabric", ["violet", "cloth"]),
            "term_added": lambda f: f.expansions["topic.fabric"].append("extra"),
        }
        for name, mut in cases.items():
            with self.subTest(name):
                v = rebuilt(mut)
                with self.assertRaises(W.WireError):
                    W.verify_view(v, nat, "native_v1", com)
                if name in ("source", "kind", "heading", "link", "evidence_pointer", "term_reordered", "term_changed", "term_added"):
                    self.assertEqual(v.digest("native_v1"), nat, name)                                           # native_v1 cannot see it: the combined gate does
        with self.assertRaises(W.WireError):
            W.verify_view(good, nat, "native_v1", None)                                                          # no ID-only or digest-only acceptance
        with self.assertRaises(W.WireError):
            W.verify_view(None, nat, "native_v1", com)
        extra_accessible = W.TeachingView(self.build(extra_excluded=1)[0], allowed_unit_ids=ids + ["x0"], screened_rule_ids=["topic.fabric"])
        with self.assertRaises(W.WireError):
            W.verify_view(extra_accessible, nat, "native_v1", com)

    def test_native_v1_is_byte_for_byte_the_pre_correction_definition(self):
        full, ids = self.build()
        v = W.TeachingView(full, allowed_unit_ids=ids)
        import hashlib
        expect = hashlib.sha256(json.dumps([(i, full.units[i]["authority"], hashlib.sha256(full.units[i]["text"].encode()).hexdigest()) for i in sorted(ids)]).encode()).hexdigest()
        self.assertEqual(v.digest("native_v1"), expect)

    def test_a_session_and_recovery_reject_drift_and_a_missing_commitment(self):
        full, ids = self.build()
        view = W.TeachingView(full, allowed_unit_ids=ids)
        with tempfile.TemporaryDirectory() as td:
            fac = lambda commit, v=view: CandidateFactory(Path(td) / commit[:4], OfflineBudgetedModel(lambda m, n: ""), v, v.digest(), market_service=lambda b: b, expected_projection_commitment=commit)
            fac(view.commitment())
            with self.assertRaises(W.WireError):
                fac("0" * 64)
            with self.assertRaises(W.WireError):
                CandidateFactory(Path(td) / "n", OfflineBudgetedModel(lambda m, n: ""), view, view.digest(), market_service=lambda b: b)
            s = W.AdapterSession(Path(td) / "rec", "DUMMY_900", None, view=view, expected_view_digest=view.digest(), expected_projection_commitment="f" * 64)
            s.store.set_state({"stage": "METHOD", "alias": "DUMMY_900", "block": "B"})
            with self.assertRaises(W.WireError):
                W.AdapterSession.recover(Path(td) / "rec", "DUMMY_900", None, view=view, expected_view_digest=view.digest(), expected_projection_commitment="f" * 64)

    def test_the_effective_authority_composition_is_reported_not_assumed(self):
        full, ids = self.build()
        v = W.TeachingView(full, allowed_unit_ids=ids)
        self.assertEqual(v.authority_composition(), {AA: 6, DER: 1})
        self.assertEqual(v.snapshot()["authority_composition"], {AA: 6, DER: 1})


class Delivery(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory(); self.td = Path(self._td.name)

    def tearDown(self):
        self._td.cleanup()

    MARKET = b'{"symbol":"SANDBOX_Z","series":"daily","cutoff":"TEST-END","rows":[["DAY_X",5,9,4,8,30]]}'

    def session(self, cap, ack=None, audit=None, name="DUMMY_009", root=None):
        view = W.TeachingView(Library([unit("TEST_COLOR", "violet", AA, "mock")]), allowed_unit_ids=["TEST_COLOR"])
        def market(_):
            return self.MARKET
        market.acks = []
        market.ack_delivery = ack or market.acks.append
        s = W.AdapterSession(root or self.td, name, None, market_service=market, audit_channel=audit, result_token_cap=cap, view=view, expected_view_digest=view.digest(),
                             expected_projection_commitment=view.commitment())
        s.block = "C"
        s.item = {"evidence": {"symbol": "SANDBOX_Z", "cutoff": "TEST-END", "initial_view": ["MIN_Z", 1, 1, 1, 1, 1]}}
        s.store.write_once("item.json", json.dumps(s.item).encode()); s.store.write_once("routing.json", b'{"alias":"%s","block":"C","mode":"dummy"}' % name.encode())
        s.store.append_event("item", "open", json.dumps(s.item).encode())
        s._set("METHOD")
        s.kt = KnowledgeTools(view, original_first=True)
        return s, market, view

    MREQ = b'{"symbol":"SANDBOX_Z","series":"daily"}'
    KREQ = b'{"tool":"knowledge","op":"search","query":"violet"}'

    def need(self, s, kind):
        """The exact token estimate of the answer each tool would stage."""
        big = W.AdapterSession.__new__(W.AdapterSession)
        s2, _, _ = self.session(10 ** 6, root=self.td / "probe")
        out = s2.tool_request(kind, self.MREQ if kind == "market" else self.KREQ)
        return estimate_tokens(out.decode())

    def test_at_the_cap_each_tool_commits_once_and_one_token_over_each_is_refused_with_no_credit_audit_or_success_event(self):
        for kind, req in (("market", self.MREQ), ("knowledge", self.KREQ)):
            n = self.need(None, kind)
            with self.subTest(kind=kind, case="exact fit"):
                audit = []
                s, market, view = self.session(n, audit=audit.append, root=self.td / f"fit{kind}", name=f"DUMMY_1{kind[:2]}")
                out = s.tool_request(kind, req)
                self.assertTrue(json.loads(out).get("ok", True) is not False and "code" not in json.loads(out))
                import hashlib
                if kind == "market":
                    self.assertEqual(market.acks, [hashlib.sha256(out).hexdigest()])                            # matching host hash
                    self.assertEqual(list(s.delivered_rows), ["daily:DAY_X"])
                else:
                    self.assertEqual(len(audit), 1); self.assertEqual(audit[0]["delivery_sha256"], hashlib.sha256(out).hexdigest()); self.assertEqual(list(s.ep.units), ["TEST_COLOR"])
                kinds = [json.loads(e)["kind"] for e in s.store.events()]
                self.assertEqual(kinds.count(f"{kind}_result"), 1)
            with self.subTest(kind=kind, case="one token over"):
                audit = []
                s, market, view = self.session(n - 1, audit=audit.append, root=self.td / f"over{kind}", name=f"DUMMY_2{kind[:2]}")
                out = s.tool_request(kind, req)
                self.assertEqual(json.loads(out)["code"], "LIMIT")
                self.assertEqual(market.acks, []); self.assertEqual(audit, [])                                   # no success ACK, no delivery audit
                self.assertEqual(list(s.delivered_rows), []); self.assertEqual(list(s.ep.units), [])             # no new citation eligibility
                ev = [json.loads(e)["kind"] for e in s.store.events()]
                self.assertNotIn(f"{kind}_result", ev); self.assertIn("refusal", ev)                              # attempt and refusal are distinct from a success
                r = W.AdapterSession.recover(self.td / f"over{kind}", f"DUMMY_2{kind[:2]}", None, view=view, expected_view_digest=view.digest(), expected_projection_commitment=view.commitment())
                self.assertEqual((list(r.delivered_rows), list(r.ep.units)), (["15m:MIN_Z"], []))                  # nothing credited after a restart either (only the opening view)

    def test_a_failed_acknowledgement_stops_for_reconciliation_and_credits_nothing_even_after_restart(self):
        def bad_ack(_):
            raise ConnectionError("ack lost")
        s, market, view = self.session(10 ** 6, ack=bad_ack, root=self.td / "u1", name="DUMMY_3ma")
        with self.assertRaises(W.DeliveryUncertain):
            s.tool_request("market", self.MREQ)
        self.assertEqual(s._state(), "STOPPED_RECONCILE")
        self.assertEqual(list(s.delivered_rows), [])
        self.assertNotIn("market_result", [json.loads(e)["kind"] for e in s.store.events()])
        self.assertEqual(json.loads(s.tool_request("market", self.MREQ))["code"], "STATE")                      # no silent retry
        r = W.AdapterSession.recover(self.td / "u1", "DUMMY_3ma", None, view=view, expected_view_digest=view.digest(), expected_projection_commitment=view.commitment())
        p = r.pending_operation()
        self.assertEqual((p["kind"], p["delivery"]), ("market_request", "uncertain"))
        self.assertEqual(list(r.delivered_rows), ["15m:MIN_Z"])

    def test_a_failed_audit_stops_a_knowledge_delivery_and_credits_nothing(self):
        def bad_audit(_):
            raise ConnectionError("audit lost")
        s, market, view = self.session(10 ** 6, audit=bad_audit, root=self.td / "u2", name="DUMMY_4ka")
        with self.assertRaises(W.DeliveryUncertain):
            s.tool_request("knowledge", self.KREQ)
        self.assertEqual(list(s.ep.units), [])
        self.assertEqual(s._state(), "STOPPED_RECONCILE")

    def test_an_interrupted_commit_after_the_acknowledgement_is_uncertain_on_restart_and_never_double_counted(self):
        s, market, view = self.session(10 ** 6, root=self.td / "u3", name="DUMMY_5ic")
        real = s.store.append_event
        def crash(kind, rid, payload):
            if kind == "market_result":
                raise KeyboardInterrupt("crash between the acknowledgement and the result event")
            return real(kind, rid, payload)
        s.store.append_event = crash
        with self.assertRaises(KeyboardInterrupt):
            s.tool_request("market", self.MREQ)
        self.assertEqual(len(market.acks), 1)
        r = W.AdapterSession.recover(self.td / "u3", "DUMMY_5ic", None, view=view, expected_view_digest=view.digest(), expected_projection_commitment=view.commitment())
        self.assertEqual(r.pending_operation()["delivery"], "uncertain")
        self.assertNotIn("daily:DAY_X", r.delivered_rows)                                                         # only confirmed deliveries are credited
        self.assertEqual(len([e for e in r.store.events() if b"market_result" in e]), 0)

    def test_after_a_confirmed_delivery_recovery_credits_it_exactly_once(self):
        s, market, view = self.session(10 ** 6, root=self.td / "u4", name="DUMMY_6ok")
        s.tool_request("market", self.MREQ); s.tool_request("knowledge", self.KREQ)
        r = W.AdapterSession.recover(self.td / "u4", "DUMMY_6ok", None, view=view, expected_view_digest=view.digest(), expected_projection_commitment=view.commitment(), audit_channel=None)
        self.assertEqual(sorted(r.delivered_rows), ["15m:MIN_Z", "daily:DAY_X"]); self.assertEqual(list(r.ep.units), ["TEST_COLOR"])
        self.assertEqual(r.requested, ["daily"])


class Authorization(unittest.TestCase):
    NOW = 1_000_000.0

    def setUp(self):
        self._td = tempfile.TemporaryDirectory(); self.td = Path(self._td.name)
        self.signer, self.verifier = Z.MockSigner(), Z.MockVerifier()
        self.view = W.TeachingView(Library([unit("a", "violet", AA, "mock")]), allowed_unit_ids=["a"])
        self.build = Z.build_id()
        self.provider_calls = {"factory": 0, "complete": 0}
        self.clock = [self.NOW]

    def tearDown(self):
        self._td.cleanup()

    def grant(self, **kw):
        g = {"grant_id": "SYNTH-GRANT-1", "run_id": "RUN-SYNTH-1", "mode": "authorized", "aliases": ["DUMMY_001", "DUMMY_002"], "build": self.build, "view_commitment": self.view.commitment(),
             "caps": {"max_calls": Z.RUN_MAX_CALLS, "usd_ceiling": Z.RUN_USD_CEILING}, "not_before": self.NOW - 10, "expires": self.NOW + 1000, "nonce": "nonce-1"}
        g.update(kw)
        return self.signer.sign(g)

    def broker(self, state="b", max_calls=Z.RUN_MAX_CALLS, ceiling=Z.RUN_USD_CEILING, fail=False):
        calls = self.provider_calls
        class Client:
            name = "inert-provider"
            def complete(self, messages, n):
                calls["complete"] += 1
                if fail:
                    raise ConnectionError("provider down")
                return Completion("{}", {"prompt_tokens": 100, "completion_tokens": 10})
        def factory():
            calls["factory"] += 1
            return Client()
        return Z.Broker(self.td / state, self.verifier, factory, now=lambda: self.clock[0], pricing={"input_cache_miss": 0.30, "output": 1.20}, build=self.build, max_calls=max_calls, usd_ceiling=ceiling)

    def test_every_denial_makes_zero_provider_requests_and_binds_no_ledger(self):
        b = self.broker()
        bad = {"missing": None, "forged": self.grant()[:-5] + b'ff"}}', "expired": self.grant(expires=self.NOW - 1), "wrong_build": self.grant(build="0" * 64),
               "changed_view": self.grant(view_commitment="0" * 64), "wrong_cap_calls": self.grant(caps={"max_calls": 9999, "usd_ceiling": Z.RUN_USD_CEILING}),
               "wrong_cap_usd": self.grant(caps={"max_calls": Z.RUN_MAX_CALLS, "usd_ceiling": 99.0}), "not_yet": self.grant(not_before=self.NOW + 5)}
        for name, token in bad.items():
            with self.subTest(name):
                with self.assertRaises(Z.AuthzError):
                    b.redeem(token, view_commitment=self.view.commitment())
        self.assertEqual(self.provider_calls, {"factory": 0, "complete": 0}); self.assertFalse((self.td / "b" / "run_ledger.json").exists())
        self.assertEqual(len(b.denials), len(bad))

    def test_a_valid_grant_admits_one_bound_run_and_replay_is_denied(self):
        b = self.broker()
        h = b.redeem(self.grant(), view_commitment=self.view.commitment())
        self.assertEqual((h.run_id, h.mode, h.aliases), ("RUN-SYNTH-1", "authorized", ("DUMMY_001", "DUMMY_002")))
        with self.assertRaises(Z.AuthzError) as cm:
            b.redeem(self.grant(), view_commitment=self.view.commitment())
        self.assertEqual(cm.exception.reason, "replayed")
        with self.assertRaises(Z.AuthzError):
            h.model_for("DUMMY_999")                                                                           # wrong alias
        self.assertEqual(h.model_for("DUMMY_001").complete([{"role": "user", "content": "x"}], 10).text, "{}")

    def test_two_racing_consumers_only_one_wins(self):
        results = []
        def go(i):
            b = self.broker(state="race")
            try:
                b.redeem(self.grant(), view_commitment=self.view.commitment()); results.append("won")
            except Z.AuthzError as e:
                results.append(e.reason)
        ts = [threading.Thread(target=go, args=(i,)) for i in range(8)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(results.count("won"), 1); self.assertEqual(results.count("replayed"), 7)

    def test_limits_count_retries_and_failed_attempts_and_stop_before_either_limit(self):
        b = self.broker(max_calls=3, ceiling=0.05)
        h = b.redeem(self.grant(caps={"max_calls": 3, "usd_ceiling": 0.05}), view_commitment=self.view.commitment())
        m = h.model_for("DUMMY_001")
        made = 0
        for _ in range(10):
            try:
                m.complete([{"role": "user", "content": "x" * 400}], 100); made += 1
            except BudgetBreach:
                break
        self.assertEqual((made, self.provider_calls["complete"]), (3, 3))
        st = json.loads((self.td / "b" / "run_ledger.json").read_text())
        self.assertEqual((st["requests_committed"], st["reserved_usd"]), (3, 0.0)); self.assertLessEqual(st["committed_usd"], 0.05)
        # failed attempts and retries are counted too
        b2 = self.broker(state="f", max_calls=3, ceiling=0.05, fail=True)
        h2 = b2.redeem(self.grant(nonce="n2", grant_id="G2", caps={"max_calls": 3, "usd_ceiling": 0.05}), view_commitment=self.view.commitment())
        m2 = h2.model_for("DUMMY_001"); errs = 0
        for _ in range(6):
            try:
                m2.complete([{"role": "user", "content": "x" * 400}], 10)
            except BudgetBreach:
                errs += 1
            except ConnectionError:
                pass
        self.assertEqual(json.loads((self.td / "f" / "run_ledger.json").read_text())["requests_committed"], 3)  # three failed attempts consumed the three calls
        self.assertGreaterEqual(errs, 3)

    def test_the_usd_limit_stops_the_run_before_the_call_limit(self):
        b = self.broker(max_calls=480, ceiling=0.0145)
        h = b.redeem(self.grant(caps={"max_calls": 480, "usd_ceiling": 0.0145}), view_commitment=self.view.commitment())
        made = 0
        for _ in range(20):
            try:
                h.model_for("DUMMY_001").complete([{"role": "user", "content": "x" * 400}], 100); made += 1
            except BudgetBreach:
                break
        self.assertEqual((made, self.provider_calls["complete"]), (3, 3))                                       # the worst-case reservation of a fourth call would pass the ledger cap
        st = json.loads((self.td / "b" / "run_ledger.json").read_text())
        self.assertLess(made, 480); self.assertLessEqual(st["committed_usd"] + st["reserved_usd"], 0.0145 - 0.014215 + 1e-9)

    def test_the_whole_run_cap_of_480_is_enforced_with_one_ledger_across_aliases(self):
        b = self.broker()
        h = b.redeem(self.grant(), view_commitment=self.view.commitment())
        made = 0
        for i in range(500):
            try:
                h.model_for("DUMMY_001" if i % 2 else "DUMMY_002").complete([{"role": "user", "content": "x" * 400}], 100); made += 1
            except BudgetBreach:
                break
        self.assertEqual(made, 480)

    def test_reservations_survive_a_restart_and_count_against_the_limits(self):
        b = self.broker(max_calls=3, ceiling=0.05)
        h = b.redeem(self.grant(caps={"max_calls": 3, "usd_ceiling": 0.05}), view_commitment=self.view.commitment())
        # a crash in the middle of a provider call leaves a reservation unsettled
        class Crash:
            name = "c"
            def complete(self, messages, n):
                raise KeyboardInterrupt("crash during the call")
        h.model.inner = Crash()
        with self.assertRaises(KeyboardInterrupt):
            h.model_for("DUMMY_001").complete([{"role": "user", "content": "x" * 400}], 10)
        b2 = self.broker(max_calls=3, ceiling=0.05)                                                             # a new broker process on the same state
        h2 = b2.resume(self.grant(caps={"max_calls": 3, "usd_ceiling": 0.05}), view_commitment=self.view.commitment(), alias="DUMMY_001")
        made = 0
        for _ in range(5):
            try:
                h2.model_for("DUMMY_001").complete([{"role": "user", "content": "x" * 400}], 10); made += 1
            except BudgetBreach:
                break
        self.assertEqual(made, 2)                                                                                # the orphaned reservation still holds one of the three calls

    def test_resume_needs_the_same_redeemed_grant_and_denies_the_rest_including_recovery(self):
        b = self.broker()
        with self.assertRaises(Z.AuthzError) as cm:
            b.resume(self.grant(), view_commitment=self.view.commitment())
        self.assertEqual(cm.exception.reason, "never_redeemed")
        b.redeem(self.grant(), view_commitment=self.view.commitment())
        b.resume(self.grant(), view_commitment=self.view.commitment(), alias="DUMMY_001")
        for name, kw in (("expired", dict(expires=self.NOW + 1)), ("wrong_build", dict(build="1" * 64)), ("wrong_view", dict(view_commitment="2" * 64)), ("different_grant", dict(aliases=["DUMMY_001"]))):
            with self.subTest(name):
                if name == "expired":
                    self.clock[0] = self.NOW + 5
                with self.assertRaises(Z.AuthzError):
                    b.resume(self.grant(**kw), view_commitment=self.view.commitment(), alias="DUMMY_001")
                self.clock[0] = self.NOW
        with self.assertRaises(Z.AuthzError) as cm:
            b.resume(self.grant(), view_commitment=self.view.commitment(), alias="DUMMY_777")
        self.assertEqual(cm.exception.reason, "wrong_alias")

    def factory(self, handle_or_model, token, **kw):
        return CandidateFactory(self.td / "root", handle_or_model, self.view, self.view.digest(), market_service=lambda b: b, expected_projection_commitment=self.view.commitment(),
                                grant_token=token, verifier=self.verifier, now=lambda: self.clock[0], build=self.build, **kw)

    def test_the_factory_derives_the_mode_only_from_a_verified_grant_and_carries_it_to_session_and_recover(self):
        b = self.broker()
        token = self.grant()
        h = b.redeem(token, view_commitment=self.view.commitment())
        f = self.factory(h, token)
        self.assertEqual((f.mode, f.run_id, f.aliases), ("authorized", "RUN-SYNTH-1", ("DUMMY_001", "DUMMY_002")))
        s = f.session("DUMMY_001"); self.assertEqual((s.mode, s.bound_aliases, s.run_id), ("authorized", ("DUMMY_001", "DUMMY_002"), "RUN-SYNTH-1"))
        self.assertEqual(f.recover("DUMMY_001").mode, "authorized")
        with self.assertRaises(W.WireError):
            f.session("DUMMY_777")                                                                              # wrong alias
        self.assertEqual(json.loads(s.open(b'{"alias":"DUMMY_001","block":"A","mode":"dummy"}', b"{}"))["code"], "SCOPE")      # a routing mode that differs from the verified one is refused before any call
        self.assertEqual(self.provider_calls["complete"], 0)
        # no grant: dummy only, and an unrestricted switch does not exist
        import inspect
        self.assertNotIn("modes_enabled", inspect.signature(W.AdapterSession.__init__).parameters)
        d = CandidateFactory(self.td / "r2", OfflineBudgetedModel(lambda m, n: ""), self.view, self.view.digest(), market_service=lambda b: b, expected_projection_commitment=self.view.commitment())
        self.assertEqual(d.mode, "dummy")
        s2 = d.session("DUMMY_001")
        self.assertEqual(json.loads(s2.open(b'{"alias":"DUMMY_001","block":"A","mode":"authorized"}', b"{}"))["code"], "SCOPE")

    def test_the_factory_denies_forged_expired_wrong_build_changed_view_and_a_non_broker_model_in_authorized_mode_including_recovery(self):
        b = self.broker()
        token = self.grant()
        h = b.redeem(token, view_commitment=self.view.commitment())
        for name, tok in (("forged", token[:-5] + b'ff"}}'), ("wrong_build", self.grant(build="0" * 64)), ("changed_view", self.grant(view_commitment="0" * 64)), ("wrong_cap", self.grant(caps={"max_calls": 1, "usd_ceiling": 1.0}))):
            with self.subTest(name):
                with self.assertRaises(W.WireError):
                    self.factory(h, tok)
        with self.assertRaises(W.WireError):
            self.factory(OfflineBudgetedModel(lambda m, n: ""), token)                                           # authorized mode needs a broker-bound handle
        f = self.factory(h, token)
        self.clock[0] = self.NOW + 5000
        with self.assertRaises(W.WireError):
            f.recover("DUMMY_001")                                                                                # expired: denied at recovery too
        with self.assertRaises(W.WireError):
            f.session("DUMMY_001")
        self.assertEqual(self.provider_calls["complete"], 0)

    def test_dummy_mode_refuses_a_paid_looking_model(self):
        class Paid:
            synthetic_only = False
            paid = True
            def complete(self, m, n): raise AssertionError("provider")
        with self.assertRaises(W.WireError):
            CandidateFactory(self.td / "p", Paid(), self.view, self.view.digest(), market_service=lambda b: b, expected_projection_commitment=self.view.commitment())

    def test_the_superseded_runner_can_never_go_live(self):
        import io, contextlib, types
        from atie import exam_run as R
        a = types.SimpleNamespace(auth_id="TL-INT-48-R2-LIVE-001", owner_authorization_ref="cmsg_x", service="x:y", model_config="m", out="/nonexistent/q", cap_usd=6.0, max_calls=400, exclude_units=None, exclude_sources=None)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(R.live(a), 2)


if __name__ == "__main__":
    unittest.main()

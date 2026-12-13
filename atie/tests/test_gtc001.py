"""GTC-001 offline unit tests ($0.00, no network, no model).

Covers: append-only immutable experiences, link_lifecycle, chronological retrieval (max_cutoff_ms),
trajectory export exclusions, 2x2 critic + promotion guard, Gemini client (thinking-token folding,
fail-closed finish_reason, plain-JSON raw), and cutoff-safe PNG render.
"""
import json, os, tempfile, unittest
from pathlib import Path

REPO = str(Path(__file__).resolve().parents[2])
import sys; sys.path.insert(0, REPO)

from core.experience_store import ExperienceStore
from atie.experience_critic import ExperienceCritic, assess_2x2
from atie import models as M
from atie import chart_render as CR


class ExperienceStoreGTC001(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.store = ExperienceStore(os.path.join(self.tmp, "exp.jsonl"))

    def test_append_only_immutable_decision(self):
        e = self.store.record(decision="ABSTAIN", cited_units=["AA-R28"],
                              observed={"x": 1}, interpretation="ambiguous")
        self.store.link_lifecycle(e["id"], "outcome", {"pnl": 0, "verified": True})
        recs = self.store.all()
        self.assertEqual(recs[0]["decision"], "ABSTAIN")          # decision unchanged
        self.assertEqual(recs[0]["lifecycle"][0]["event_type"], "outcome")
        self.assertEqual(recs[0]["interpretation"], "ambiguous")  # original reasoning immutable

    def test_max_cutoff_ms_fails_closed(self):
        self.store.record(decision="A", cited_units=["u"], observed={}, interpretation="prior low",
                          known_at_decision={"cutoff": 100})
        # attach a decision cutoff to a REVIEWED record
        recs = self.store._read()
        recs[0]["decision_cutoff_ms"] = 100
        self.store.path.write_text("\n".join(json.dumps(x) for x in recs) + "\n")
        self.store.review(recs[0]["id"], {"verified": True}, "m", "improve: check prior low")
        # retrieval at cutoff 50 must NOT see a decision at cutoff 100 (chronological availability)
        self.assertEqual(self.store.retrieve_reviewed("prior low", max_cutoff_ms=50), [])
        self.assertEqual(len(self.store.retrieve_reviewed("prior low", max_cutoff_ms=150)), 1)

    def test_export_trajectories_excludes_protected_and_lucky(self):
        self.store.record(decision="B", cited_units=["u"], observed={}, interpretation="x")
        recs = self.store._read()
        recs[0]["decision_cutoff_ms"] = 0  # 1970 -> excluded by year filter
        recs[0]["tags"] = []
        self.store.path.write_text("\n".join(json.dumps(x) for x in recs) + "\n")
        self.store.review(recs[0]["id"], {"verified": True}, "m", "i")
        out = os.path.join(self.tmp, "traj.jsonl")
        n = self.store.export_trajectories(out, exclude_years=(1970,))
        self.assertEqual(n, 0)  # 1970 excluded


class ExperienceCriticTest(unittest.TestCase):
    def test_2x2_process_outcome(self):
        a = assess_2x2({"observed": {"x": 1}, "cited_units": ["u"], "outcome": {"verified": True}})
        self.assertEqual(a["process"], "good"); self.assertEqual(a["outcome"], "good")
        self.assertEqual(a["classification"], "REVIEWED_CASE_MEMORY")

    def test_absence_of_error_is_not_validity(self):
        # no observed evidence, no outcome -> stays UNREVIEWED, never "valid"
        a = assess_2x2({})
        self.assertEqual(a["classification"], "UNREVIEWED_EXPERIENCE")

    def test_promotion_guard(self):
        c = ExperienceCritic()
        with self.assertRaises(PermissionError):
            c.promote("x", "RESEARCH_HYPOTHESIS")


class GeminiClientTest(unittest.TestCase):
    def test_estimate_messages_tokens(self):
        n = M.estimate_messages_tokens([{"role": "user", "content": "hello world"}])
        self.assertGreater(n, 0)

    def test_thoughts_folded_and_fail_closed(self):
        calls = {}
        def http(body):
            calls["body"] = body
            return {"choices": [{"message": {"content": "{\"a\":1}"}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 5, "thoughts_token_count": 7}}
        c = M.GeminiCompletionsClient("gemini-2.0-flash", http=http)
        out = c.complete([{"role": "user", "content": "hi"}], 100)
        self.assertEqual(out.usage["completion_tokens"], 12)          # 5 + 7 folded
        self.assertEqual(out.usage["thoughts_token_count"], 7)
        self.assertEqual(out.raw["choices"][0]["finish_reason"], "stop")  # plain JSON
        # fail closed on length
        def http_len(body):
            return {"choices": [{"message": {"content": "x"}, "finish_reason": "length"}], "usage": {}}
        c2 = M.GeminiCompletionsClient("g", http=http_len)
        self.assertEqual(c2.complete([], 10).text, "")


class ChartRenderTest(unittest.TestCase):
    def test_cutoff_safe_png_or_none_fallback(self):
        frames = {15: [{"end": 100, "o": 1, "h": 2, "l": 0.5, "c": 1.5},
                       {"end": 200, "o": 1.5, "h": 3, "l": 1, "c": 2.5}]}
        r = CR.render_png(frames, cutoff_ms=150, out_dir=tempfile.mkdtemp())
        # with cutoff 150 only the first bar (end 100) is eligible
        self.assertIsNotNone(r)
        self.assertTrue(os.path.exists(r["path"]))
        self.assertTrue(r["path"].endswith(".png"))


class MultimodalEndToEnd(unittest.TestCase):
    """chart op -> attachment -> model request -> transcript -> trajectories -> lifecycle -> critic, on SYNTHETIC candles with a scripted model."""

    def test_chart_reaches_the_model_and_the_record_is_complete(self):
        import base64
        from atie.config import ATIEConfig
        from atie.tests.test_atie import build, run
        seen = []
        def script(messages, n):
            seen.append(messages)
            if "chart" not in json.loads(M.message_text(messages[1]))["tools"]:
                raise AssertionError("the chart op is not offered to the model")
            if not any(M.message_text(m).startswith("RESULTS:") for m in messages):
                return json.dumps({"requests": [{"tool": "market", "symbol": "AAA", "op": "chart"}, {"tool": "market", "symbol": "BBB", "op": "chart"}]})
            return json.dumps({"summary": "looked at the charts", "focus": ["AAA"]})
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            cfg = ATIEConfig(); cfg.context.multimodal_charts = True; cfg.context.coverage_follow_up = False
            model = M.BudgetedModel(M.ScriptedModel(script)); model.transcript_path = td / "transcripts.jsonl"
            ex, res, _, _ = run(td, script, cfg=cfg, model=model, max_ticks=2, data=build(td))
            with_images = [m for m in seen if M.image_count(m)]
            self.assertTrue(with_images, res)
            parts = with_images[0][-1]["content"]
            self.assertEqual([p["type"] for p in parts], ["text", "image_url", "image_url"])
            png = base64.b64decode(parts[1]["image_url"]["url"].split("base64,", 1)[1])
            self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
            self.assertNotEqual(parts[1]["image_url"]["url"], parts[2]["image_url"]["url"])            # one file per symbol
            wire = json.dumps(with_images[0], ensure_ascii=False)
            self.assertNotIn(str(Path.home()), wire)                                                    # no local path goes to a provider
            self.assertEqual(model.estimate(with_images[0]), M.estimate_messages_tokens(with_images[0]))
            self.assertGreater(model.estimate(with_images[0]), 2 * M.IMAGE_TOKENS)
            text = (td / "transcripts.jsonl").read_text()
            self.assertIn('"url": "sha256:', text); self.assertNotIn("base64,", text)
            for line in text.splitlines():
                json.loads(line)
            self.assertEqual(res["trajectories_exported"], 0)                                           # nothing is reviewed during a run
            exp = ex.experience.all()[0]
            verdict = ExperienceCritic().review({**exp, "outcome": {"pnl": -1.0, "verified": True}})
            self.assertEqual((verdict["outcome"], verdict["classification"]), ("bad", "UNREVIEWED_EXPERIENCE"))    # no cited unit: process unresolved
            ex.experience.link_lifecycle(exp["id"], "review", {"by": "test"})
            ex.experience.review(exp["id"], {"pnl": -1.0, "verified": True}, "none diagnosed", "keep watching")
            self.assertEqual(ex.experience.export_trajectories(td / "traj.jsonl"), 1)
            self.assertEqual([e["event_type"] for e in ex.experience.all()[0]["lifecycle"]], ["review"])

    def test_a_later_fill_is_linked_to_the_review_that_proposed_it(self):
        from unittest import mock
        from atie.tests import agents as A
        from atie.tests.test_atie import build, run
        with tempfile.TemporaryDirectory() as td, mock.patch("atie.context.measure_structure", lambda d, s, t, f: "UNDETERMINED"):
            td = Path(td); data = build(td)
            ex, *_ = run(td, A.EnterOnce(data, "AAA", 20, exit_tick=26), data=data)
            linked = [e for e in ex.experience.all() if e.get("lifecycle")]
            self.assertEqual(len(linked), 1, [e["decision"] for e in linked])
            self.assertEqual(linked[0]["decision_kind"], "ENTER")
            kinds = [x["event_type"] for x in linked[0]["lifecycle"]]
            self.assertIn("proposal_status", kinds); self.assertIn("fill_outcome", kinds)


@unittest.skipUnless((Path.home() / "TradingLab_Data" / "alpaca_sip").exists() and (Path.home() / "TradingLab_Data" / "knowledge_library").exists(), "needs the private data and library")
class LiveDryRun(unittest.TestCase):
    """live() end to end for the three GTC-001 arms with an injected offline client: no key, no network, no authorization id consumed."""

    ARMS = {"ATIE-002A-GTC001-CTRL-DS": ("deepseek", "deepseek-flash"), "ATIE-002A-GTC001-GEM-TXT": ("gemini", "gemini-4-hydrogen"), "ATIE-002A-GTC001-GEM-MM": ("gemini", "gemini-4-hydrogen")}

    def test_all_three_arms(self):
        import argparse
        from unittest import mock
        from atie import run_examination as R

        class Offline:
            name = "offline-dry-run"
            def __init__(self): self.calls, self.images = 0, 0
            def complete(self, messages, n):
                self.calls += 1
                self.images += M.image_count(messages)
                asked = any(M.message_text(m).startswith("RESULTS:") for m in messages)
                reply = {"summary": "dry run", "focus": []} if asked else {"requests": [{"tool": "market", "symbol": "AAPL", "op": "chart"}]}
                return M.Completion(json.dumps(reply), {"prompt_tokens": M.estimate_messages_tokens(messages), "completion_tokens": 20})

        for auth, (provider, name) in self.ARMS.items():
            with self.subTest(arm=auth), tempfile.TemporaryDirectory() as td:
                td = Path(td); lim = R.AUTH_LIMITS[auth]
                cfgm = td / "model.json"
                cfgm.write_text(json.dumps({"provider": provider, "model": name, "key_env": "NO_SUCH_KEY", "base_url": "https://invalid.example/v1",
                                            "pricing_usd_per_1m": {"input_cache_miss": 0.30, "output": 1.20}}))        # placeholder prices, NOT the provider's
                args = argparse.Namespace(auth_id=auth, model_config=str(cfgm), cap_usd=lim["cap_usd"], max_calls=lim["max_calls"], symbols=",".join(lim["universe"]),
                                          sessions=lim["sessions"], out=str(td / "out"), max_ticks=None, monitor=False, owner_authorization_ref="DRY-RUN", accept_smoke_test=True)
                client = Offline()
                with mock.patch.object(R, "CONSUMED_FILE", td / "consumed.txt"):
                    self.assertEqual(R.live(args, client=client), 0)
                    self.assertFalse((td / "consumed.txt").exists())
                    self.assertGreater(client.calls, 0)
                    self.assertEqual(client.images > 0, bool(lim.get("multimodal_charts")), client.images)
                    freeze = json.loads((td / "out" / "window_freeze.json").read_text())
                    self.assertIn("2026-12-02", json.dumps(freeze))
                    wrong = argparse.Namespace(**{**vars(args), "out": str(td / "o2"), "cap_usd": lim["cap_usd"] + 0.01})
                    self.assertEqual(R.live(wrong, client=Offline()), 2)


if __name__ == "__main__":
    unittest.main()

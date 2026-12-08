"""Claude Code harness adapter: offline tests with a fake CLI (no model call, $0.00)."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path

from core.claude_code_controller import ClaudeCodeController, clean_env, isolation_deny_roots, parse_stream

AUTH_OK = {"ok": True, "loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty", "subscriptionType": "pro"}


def fake_cli(path: Path, *, model="claude-sonnet-5-5", sleep=0.0, extra_read=None, write_content='{"a": 1}', answers_file=None) -> str:
    """A stand-in `claude` that emits stream-json like the real CLI and writes the requested file."""
    script = textwrap.dedent(f"""\
        #!{sys.executable}
        import json, sys, time, os
        argv = sys.argv[1:]
        prompt = sys.stdin.read()
        allow = [a for a in argv if a.startswith("Write(/")]
        target = allow[0][len("Write(/"):-1] if allow else None
        reads = [a[len("Read(/"):-1] for a in argv if a.startswith("Read(/") and not a.endswith("/**)")]
        json.dump({{"argv": argv, "env": dict(os.environ), "cwd": os.getcwd()}}, open(os.path.join(os.getcwd(), "fake_seen.json"), "w"))
        def emit(o): print(json.dumps(o), flush=True)
        emit({{"type": "system", "subtype": "init", "model": "{model}", "tools": ["Read", "Write"], "mcp_servers": []}})
        time.sleep({sleep})
        content = [{{"type": "tool_use", "id": "t1", "name": "Read", "input": {{"file_path": reads[0]}}}}]
        extra = {extra_read!r}
        if extra:
            content.append({{"type": "tool_use", "id": "t2", "name": "Read", "input": {{"file_path": extra}}}})
        emit({{"type": "assistant", "message": {{"model": "{model}", "content": content}}}})
        res = [{{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}}]
        if extra:
            res.append({{"type": "tool_result", "tool_use_id": "t2", "is_error": True, "content": "Permission denied"}})
        emit({{"type": "user", "message": {{"content": res}}}})
        content_out = {write_content!r}
        if {str(answers_file) if answers_file else None!r}:
            content_out = json.load(open({str(answers_file) if answers_file else ""!r}))[os.path.basename(target)]
        open(target, "w").write(content_out)
        emit({{"type": "assistant", "message": {{"model": "{model}", "content": [{{"type": "tool_use", "id": "t3", "name": "Write", "input": {{"file_path": target}}}}]}}}})
        emit({{"type": "result", "subtype": "success", "is_error": False, "num_turns": 3, "result": "DONE",
              "total_cost_usd": 0.01, "usage": {{"input_tokens": 1200, "cache_creation_input_tokens": 9000,
              "cache_read_input_tokens": 3000, "output_tokens": 700}}, "modelUsage": {{"{model}": {{}}}}}})
        """)
    path.write_text(script)
    path.chmod(0o755)
    return str(path)


class ClaudeCodeControllerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "case").mkdir()
        self.case_file = self.root / "case" / "packet.json"
        self.case_file.write_text("{}")
        self.sub = self.root / "sub" / "out.json"
        self.sub.parent.mkdir()
        self.secret = self.root / "sealed" / "key.json"
        self.secret.parent.mkdir()
        self.secret.write_text('{"expected": "ENTER"}')

    def _ctrl(self, cli, timeout=30, max_calls=2):
        return ClaudeCodeController(model="claude-sonnet-5-5", effort="medium", max_calls=max_calls, timeout_seconds=timeout,
                                    run_root=self.root / "runs", deny_roots=[self.secret.parent], claude_bin=cli,
                                    auth_check=lambda: AUTH_OK)

    def _call(self, ctrl, key="K1", **kw):
        events = []
        row = ctrl.invoke_once(key, "t", "prompt", read_files=[self.case_file], write_file=self.sub,
                               on_finish_or_timeout=events.append, **kw)
        return row, events

    def test_completed_call_accounting_and_command(self):
        row, events = self._call(self._ctrl(fake_cli(self.root / "c1")))
        self.assertTrue(row["ok"], row)
        self.assertEqual(events, ["completed"])
        self.assertEqual(row["observed_models"], ["claude-sonnet-5-5"])
        self.assertTrue(row["served_model_verified"])
        self.assertEqual(row["security_audit"], {"security_passed": True, "violations": [], "tool_calls_count": 2})
        self.assertEqual(row["input_tokens"], 10200)  # uncached + cache creation
        self.assertEqual(row["cache_read_tokens"], 3000)
        self.assertEqual(row["output_tokens"], 700)
        self.assertFalse(row["effort_verified"])
        seen = json.loads((Path(row["telemetry_dir"]) / "fake_seen.json").read_text())
        argv = seen["argv"]
        for flag in ("--strict-mcp-config", "--no-session-persistence"):
            self.assertIn(flag, argv)
        self.assertEqual(argv[argv.index("--tools") + 1], "Read,Write")
        self.assertEqual(argv[argv.index("--permission-mode") + 1], "dontAsk")
        self.assertEqual(argv[argv.index("--model") + 1], "claude-sonnet-5-5")
        self.assertEqual(argv[argv.index("--effort") + 1], "medium")
        self.assertIn(f"Read(/{self.secret.parent.resolve()}/**)", argv)
        settings = json.loads(argv[argv.index("--settings") + 1])
        self.assertEqual(settings["permissions"]["defaultMode"], "dontAsk")
        self.assertNotIn("--fallback-model", argv)
        # clean environment: no API key, no host-session variables
        env = seen["env"]
        self.assertNotIn("ANTHROPIC_API_KEY", env)
        self.assertFalse(any(k.startswith("CLAUDE_CODE_") and k != "CLAUDE_CODE_MAX_OUTPUT_TOKENS" and k != "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC" for k in env))
        self.assertEqual(env["CLAUDE_CODE_MAX_OUTPUT_TOKENS"], "4000")
        self.assertEqual(Path(seen["cwd"]).resolve(), Path(row["telemetry_dir"]).resolve())

    def test_out_of_scope_read_is_a_security_violation(self):
        row, events = self._call(self._ctrl(fake_cli(self.root / "c2", extra_read=str(self.secret))))
        self.assertFalse(row["ok"])
        self.assertEqual(row["status"], "terminated_security_violation")
        self.assertEqual(events, ["security_violation"])
        self.assertIn(f"Read:{self.secret}", row["security_audit"]["violations"])

    def test_wrong_served_model_is_reported(self):
        row, _ = self._call(self._ctrl(fake_cli(self.root / "c3", model="claude-haiku-5-5")))
        self.assertFalse(row["served_model_verified"])

    def test_deadline_kills_the_process_group_and_fences_first(self):
        cli = fake_cli(self.root / "c4", sleep=30)
        t0 = time.monotonic()
        row, events = self._call(self._ctrl(cli, timeout=2))
        self.assertLess(time.monotonic() - t0, 15)
        self.assertEqual(row["status"], "timeout")
        self.assertEqual(events, ["timeout"])
        self.assertTrue(row["local_process_terminated"])
        self.assertIn("does not necessarily cancel remote inference", row["note"])
        self.assertFalse(self.sub.exists())  # killed before it could write

    def test_unverified_auth_makes_no_call(self):
        cli = fake_cli(self.root / "c5")
        ctrl = ClaudeCodeController(model="m", effort="medium", max_calls=1, timeout_seconds=5, run_root=self.root / "runs",
                                    claude_bin=cli, auth_check=lambda: {"ok": False, "authMethod": "apiKey"})
        row = ctrl.invoke_once("K", "t", "p", read_files=[self.case_file], write_file=self.sub)
        self.assertEqual(row["status"], "auth_unverified")
        self.assertEqual(ctrl.calls_made, 0)
        self.assertFalse((self.root / "runs").exists())

    def test_call_cap_and_duplicates(self):
        ctrl = self._ctrl(fake_cli(self.root / "c6"), max_calls=1)
        self._call(ctrl, "A")
        with self.assertRaises(ValueError):
            self._call(ctrl, "A")
        with self.assertRaises(RuntimeError):
            self._call(ctrl, "B")

    def test_needs_explicit_case_paths(self):
        with self.assertRaises(ValueError):
            self._ctrl(fake_cli(self.root / "c7")).invoke_once("K", "t", "p")

    def test_clean_env_has_no_secrets(self):
        os.environ["ANTHROPIC_API_KEY"] = "should-not-leak"
        try:
            self.assertNotIn("ANTHROPIC_API_KEY", clean_env())
        finally:
            del os.environ["ANTHROPIC_API_KEY"]

    def test_isolation_deny_roots_cover_sealed_state_and_other_cases(self):
        pilot = self.root / "data" / "role_b_pilot"
        for d in ("owner_sealed_alt_gate", "owner_sealed_dev_v2", "role_b_workspace/inputs/alt_gate",
                  "role_b_workspace/inputs/dev_v2", "role_b_workspace/submissions/alt_gate", "role_b_workspace/submissions/dev_v2"):
            (pilot / d).mkdir(parents=True)
        (self.root / "data" / "market_data").mkdir()
        deny = {str(p) for p in isolation_deny_roots(pilot, keep={"dev_v2"})}
        for d in ("owner_sealed_alt_gate", "owner_sealed_dev_v2", "host_state", "role_b_workspace/inputs/alt_gate",
                  "role_b_workspace/submissions/alt_gate"):
            self.assertIn(str(pilot / d), deny)
        self.assertIn(str(self.root / "data" / "market_data"), deny)
        self.assertIn(str(Path.home() / ".claude"), deny)
        self.assertIn(str(Path.home() / "TradingLab-Training"), deny)
        self.assertNotIn(str(pilot / "role_b_workspace/inputs/dev_v2"), deny)

    def test_cli_that_never_starts_a_turn_is_launch_failed(self):
        cli = self.root / "dead"
        cli.write_text(f"#!{sys.executable}\nimport sys; sys.stderr.write('error: unknown option'); sys.exit(1)\n")
        cli.chmod(0o755)
        row, events = self._call(self._ctrl(str(cli)))
        self.assertEqual(row["status"], "launch_failed")
        self.assertEqual(row["assistant_events"], 0)

    def test_auxiliary_model_usage_does_not_replace_the_served_model(self):
        tel = parse_stream([
            json.dumps({"type": "assistant", "message": {"model": "claude-sonnet-5-5", "content": []}}),
            json.dumps({"type": "result", "usage": {}, "modelUsage": {"claude-sonnet-5-5": {}, "claude-haiku-5-5": {}}}),
        ], [], [])
        self.assertEqual(tel["served_models"], ["claude-sonnet-5-5"])
        self.assertEqual(tel["model_usage_keys"], ["claude-haiku-5-5", "claude-sonnet-5-5"])

    def test_preflight_failure_opens_no_turn(self):
        import core.test_decision_turn_guard as tg  # noqa: F401  (fixtures import check)
        ctrl = ClaudeCodeController(model="m", effort="medium", max_calls=1, timeout_seconds=5, run_root=self.root / "runs",
                                    claude_bin=fake_cli(self.root / "c8"), auth_check=lambda: {"ok": False})
        self.assertFalse(ctrl.preflight()["ok"])

    def test_parse_stream_ignores_noise(self):
        tel = parse_stream(["", "not json", json.dumps({"type": "result", "usage": {}})], [], [])
        self.assertEqual(tel["tool_calls_count"], 0)
        self.assertTrue(tel["has_result"])


class RunnerWithClaudeCodeHarnessTests(unittest.TestCase):
    def test_runner_passes_case_paths_and_records_harness_telemetry(self):
        from core.role_b_isolation import ensure_role_b_context, unlock_inputs_for_staging
        from core.ai_decision_provider import build_blinded_ai_payload
        import core.test_decision_turn_guard as tg

        scripts = str(Path(__file__).resolve().parents[1] / "scripts")
        if scripts not in sys.path:
            sys.path.insert(0, scripts)
        import run_dev_validation_v2 as dv
        from core.test_structural_trend import stub_facts

        orig = dv.host_facts_for
        dv.host_facts_for = lambda case: stub_facts()  # runner-mechanics stub (D-116)
        self.addCleanup(setattr, dv, "host_facts_for", orig)

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        ctx = ensure_role_b_context(root / "data" / "role_b_pilot")
        self.addCleanup(lambda: (ctx.inputs_dir.chmod(0o755), unlock_inputs_for_staging(ctx.inputs_dir)))
        cases = dv.build_cases()
        answers = {f"{c['case_id']}_decision.json": json.dumps(tg._correct_answer(c, build_blinded_ai_payload(c["case_id"], c["frames"], c["cutoff"], ltf_frame=15)))
                   for c in cases}
        answers["DV2-2_decision.json"] = answers["DV2-1_decision.json"]  # wrong on case 2: the run must stop there
        af = root / "answers.json"
        af.write_text(json.dumps(answers))
        ctrl = ClaudeCodeController(model="claude-sonnet-5-5", effort="medium", max_calls=4, timeout_seconds=30,
                                    run_root=ctx.pilot_root / "host_state" / "claude_code_runs" / "dev_v2",
                                    deny_roots=lambda: isolation_deny_roots(ctx.pilot_root, keep={"dev_v2"}),
                                    claude_bin=fake_cli(root / "fake", answers_file=af), auth_check=lambda: AUTH_OK)
        summary = dv.prepare_and_maybe_run(ctx, cases, {c["case_id"]: {"expected": c["expected"]} for c in cases},
                                           run_cases=True, controller=ctrl)
        self.assertEqual([r["case_id"] for r in summary["results"]], ["DV2-1", "DV2-2"])
        self.assertTrue(summary["results"][0]["pass"], summary["results"][0])
        self.assertFalse(summary["results"][1]["pass"])
        self.assertFalse(summary["passed"])
        self.assertEqual(ctrl.calls_made, 2)
        r0 = summary["results"][0]
        self.assertEqual(r0["harness"], "claude_code_cli")
        self.assertEqual(r0["telemetry"]["requested_effort"], "medium")
        seen = json.loads((Path(r0["telemetry"]["telemetry_dir"]) / "fake_seen.json").read_text())
        reads = [a for a in seen["argv"] if a.startswith("Read(/") and not a.endswith("/**)")]
        self.assertEqual(len(reads), 5)  # packet + three charts of this case + reading back its own submission
        self.assertTrue(all("/inputs/dev_v2/DV2_1" in a or "/inputs/dev_v2/DV2-1.json" in a or a.endswith("/submissions/dev_v2/DV2-1_decision.json)") for a in reads), reads)
        self.assertIn(f"Edit(/{(ctx.submissions_dir / 'dev_v2' / 'DV2-1_decision.json').resolve()})", seen["argv"])
        self.assertNotIn("Edit", seen["argv"])  # no bare tool-name deny that could also block Write
        self.assertIn(f"Read(/{(ctx.pilot_root / 'owner_sealed_dev_v2').resolve()}/**)", seen["argv"])


if __name__ == "__main__":
    unittest.main()

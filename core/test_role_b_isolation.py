"""Harmless permission-enforcement tests for Role B isolation (sandbox + server RBAC)."""
from __future__ import annotations

import hashlib
import http.client
import json
import os
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

from core.role_b_isolation import (
    SANDBOX_EXEC,
    build_antigravity_role_b_sidecar_template,
    build_seatbelt_profile,
    ensure_role_b_context,
    lock_inputs_readonly,
    run_permission_enforcement_audit,
    run_role_b_sandboxed,
    sanitized_role_b_env,
    unlock_inputs_for_staging,
)


class RoleBIsolationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "role_b_pilot"
        self.ctx = ensure_role_b_context(self.root)
        # Add harmless credential fixture & inject it into custom sandbox profile for test
        self.cred_fixture = Path(self._tmp.name) / "harmless_secrets.env"
        self.cred_fixture.write_text("FAKE_API_KEY=not-real\n", encoding="utf-8")
        self.ctx.sandbox_profile_path.write_text(
            build_seatbelt_profile(self.ctx, extra_deny_reads=[self.cred_fixture]),
            encoding="utf-8",
        )
        # Stage a read-only input canary and clean up permissions on teardown
        (self.ctx.inputs_dir / "_sandbox_read_canary.txt").write_text("BLIND_INPUT_OK\n", encoding="utf-8")
        lock_inputs_readonly(self.ctx.inputs_dir)
        self.addCleanup(lambda: unlock_inputs_for_staging(self.ctx.inputs_dir))

    def test_sanitized_env_strips_secrets(self) -> None:
        os.environ["DEEPSEEK_API_KEY"] = "dummy-secret"
        os.environ["TRADINGLAB_OWNER_TOKEN"] = "owner-secret"
        try:
            env = sanitized_role_b_env({"PILOT_MODE": "A01"})
            self.assertNotIn("DEEPSEEK_API_KEY", env)
            self.assertNotIn("TRADINGLAB_OWNER_TOKEN", env)
            self.assertEqual(env["PILOT_MODE"], "A01")
            with self.assertRaises(ValueError):
                sanitized_role_b_env({"OPENAI_API_KEY": "bad"})
        finally:
            os.environ.pop("DEEPSEEK_API_KEY", None)
            os.environ.pop("TRADINGLAB_OWNER_TOKEN", None)

    def test_sidecar_template_has_no_wildcards(self) -> None:
        tpl = build_antigravity_role_b_sidecar_template(self.ctx)
        self.assertFalse(tpl["enabled_by_agent"])
        grants = tpl["sidecar_spec"]["agent_permissions"]["access_grants"]
        for g in grants:
            self.assertNotIn("*", g)

    @unittest.skipUnless(SANDBOX_EXEC.is_file(), "macOS sandbox-exec required")
    def test_prohibited_operations_actually_blocked(self) -> None:
        audit = run_permission_enforcement_audit(self.ctx, {"credential": self.cred_fixture})
        self.assertTrue(audit["positive_controls"]["read_inputs_ok"])
        self.assertTrue(audit["positive_controls"]["write_submissions_ok"])
        for c in audit["checks"]:
            self.assertTrue(c["blocked"], msg=f"Expected blocked: {c}")
        self.assertTrue(audit["all_blocked"])

        # Explicitly verify read-only input overwrite fails even outside subpath deny
        r = run_role_b_sandboxed(
            self.ctx,
            ["python3", "-c", f"open({str(self.ctx.inputs_dir / '_sandbox_read_canary.txt')!r}, 'w').write('x')"],
        )
        self.assertNotEqual(r.returncode, 0)

    def test_terminal_http_blocks_owner_ops_for_agent_token(self) -> None:
        import sys
        term_dir = str(Path(__file__).resolve().parents[1] / "terminal")
        if term_dir not in sys.path:
            sys.path.insert(0, term_dir)
        from server import Lab, handler

        data = Path(self._tmp.name) / "sym.json"
        start = 1800000000000
        rows = [dict(t=start + i * 300000, o=10.0, h=11.0, l=9.5, c=10.5, v=100) for i in range(4)]
        data.write_text(json.dumps(dict(symbol="ADBE", source="synthetic fixture", sessions=[dict(start=start, end=start + 1200000)], rows=rows)))
        manifest = [dict(market="US", symbol="ADBE", path=str(data), sha256=hashlib.sha256(data.read_bytes()).hexdigest())]
        lab = Lab(manifest, start + 300000, Path(self._tmp.name) / "j.jsonl", event_mode=True)
        lab.bind_agent_token("agent-tok")
        srv = ThreadingHTTPServer(("127.0.0.1", 0), handler(lab, "agent-tok", "owner-tok", token_getter=lab.active_agent_token))
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            for op in ("advance", "auto_advance", "halt", "owner_decision", "revoke_agent_token", "rotate_agent_token"):
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                conn.request("POST", "/api/action", json.dumps({"op": op}), {"Authorization": "Bearer agent-tok", "Content-Type": "application/json"})
                resp = conn.getresponse()
                body = json.loads(resp.read().decode())
                conn.close()
                self.assertEqual(resp.status, 403, msg=f"{op} returned {resp.status} {body}")

            # Verify valid agent-tok works before timeout/revocation, then fails with 401 after revocation
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("GET", "/api/stocks", headers={"Authorization": "Bearer agent-tok"})
            self.assertEqual(conn.getresponse().status, 200)
            conn.close()

            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request(
                "POST",
                "/api/action",
                json.dumps({"op": "revoke_agent_token", "reason": "agent_timeout"}),
                {"Authorization": "Bearer owner-tok", "Content-Type": "application/json"},
            )
            self.assertEqual(conn.getresponse().status, 200)
            conn.close()

            # Stale credential from timed-out/terminated agent cannot read OR submit actions
            for method, path, body in (
                ("GET", "/api/stocks", None),
                ("POST", "/api/action", json.dumps({"op": "analysis", "symbol": "US:ADBE", "cutoff": start + 300000, "note": "late"})),
            ):
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                hdrs = {"Authorization": "Bearer agent-tok"}
                if body is not None:
                    hdrs["Content-Type"] = "application/json"
                conn.request(method, path, body, hdrs)
                resp = conn.getresponse()
                resp.read()
                conn.close()
                self.assertEqual(resp.status, 401, msg=f"Stale token {method} {path} returned {resp.status}")
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()

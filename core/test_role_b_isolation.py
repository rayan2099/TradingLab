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
        # macOS forbids nesting sandbox-exec inside an already-active Seatbelt sandbox
        probe = run_role_b_sandboxed(self.ctx, ["/usr/bin/true"], timeout_seconds=5)
        if probe.returncode != 0 and "sandbox-exec:" in (probe.stderr or ""):
            self.skipTest("Already running inside active macOS Seatbelt terminal sandbox; nested sandbox-exec disallowed by kernel")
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
        # In-process handler dispatch test works even when OS sandbox blocks loopback sockets
        import io
        cls_h = handler(lab, "agent-tok", "owner-tok", token_getter=lab.active_agent_token)

        def invoke_inproc(method: str, path: str, auth_tok: str, body_dict=None):
            raw_body = json.dumps(body_dict).encode() if body_dict is not None else b""
            raw_req = (
                f"{method} {path} HTTP/1.1\r\n"
                f"Host: 127.0.0.1\r\n"
                f"Authorization: Bearer {auth_tok}\r\n"
                f"Content-Type: application/json\r\n"
                f"Content-Length: {len(raw_body)}\r\n\r\n"
            ).encode() + raw_body

            class _Sock:
                def __init__(self, data: bytes):
                    self._r = io.BytesIO(data)
                    self._w = io.BytesIO()
                def makefile(self, mode, *a, **kw):
                    return self._r if "r" in mode else self._w
                def sendall(self, data: bytes):
                    self._w.write(data)
                def close(self):
                    pass

            sock = _Sock(raw_req)
            cls_h(sock, ("127.0.0.1", 9999), None)
            out = sock._w.getvalue().decode("utf-8", errors="replace")
            head, _, b = out.partition("\r\n\r\n")
            status = int(head.splitlines()[0].split()[1])
            return status, json.loads(b)

        for op in ("advance", "auto_advance", "halt", "owner_decision", "revoke_agent_token", "rotate_agent_token"):
            status, body = invoke_inproc("POST", "/api/action", "agent-tok", {"op": op})
            self.assertEqual(status, 403, msg=f"{op} returned {status} {body}")

        st_ok, _ = invoke_inproc("GET", "/api/stocks", "agent-tok")
        self.assertEqual(st_ok, 200)

        st_rev, _ = invoke_inproc("POST", "/api/action", "owner-tok", {"op": "revoke_agent_token", "reason": "agent_timeout"})
        self.assertEqual(st_rev, 200)

        for method, path, body in (
            ("GET", "/api/stocks", None),
            ("POST", "/api/action", {"op": "analysis", "symbol": "US:ADBE", "cutoff": start + 300000, "note": "late"}),
        ):
            st, _ = invoke_inproc(method, path, "agent-tok", body)
            self.assertEqual(st, 401, msg=f"Stale token {method} {path} returned {st}")


if __name__ == "__main__":
    unittest.main()

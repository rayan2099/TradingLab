#!/usr/bin/env python3
"""Synthetic infrastructure verification runner for Antigravity Pilot A01 (Task 5).

Tests exclusively against synthetic OHLCV fixtures (zero real market cases,
$0.00 external API spend, real-money disabled):
1. OS Seatbelt Role B sandbox enforcement (`run_permission_enforcement_audit`).
2. Ephemeral `terminal/server.py` (`event_mode=True, discovery_mode=True`) with
   separate `agent_token` vs `owner_token`.
3. Bounded `agentapi new-conversation --model=pro` live synthetic invocation
   querying multi-TF charts, discovering an unshortlisted symbol, submitting
   evidence, calling `agent_done`, and writing JSON to Role B submissions/.
4. Failure recovery, duplicate-investigation guard, and post-turn `transcript.jsonl`
   model/token consumption audit.
"""
from __future__ import annotations

import hashlib
import http.client
import json
import secrets
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict

REPO_ROOT = (Path.home() / "TradingLab_Master/01_Repository")
for _p in (str(REPO_ROOT), str(REPO_ROOT / "terminal")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from core.pilot_a01 import RoleBController  # noqa: E402
from core.role_b_isolation import ensure_role_b_context, run_permission_enforcement_audit  # noqa: E402
from opportunity_memory import STEP  # noqa: E402
from server import Lab, handler  # noqa: E402


def _build_synthetic_server_dir(root: Path):
    start = int(datetime(2026, 9, 1, 13, 30, tzinfo=timezone.utc).timestamp() * 1000)
    manifest = []
    # Build 16 closed 5m bars so 5m (16), 15m (5), and 60m (1) frames are populated
    for sym, trigger in (("AAA", True), ("BBB", True), ("CCC", True), ("EEE", False)):
        rows = []
        for i in range(16):
            if trigger and i == 15:
                rows.append(dict(t=start + i * STEP, o=9.9, h=11.0, l=9.85, c=10.8, v=300))
            elif trigger and i == 14:
                rows.append(dict(t=start + i * STEP, o=10.5, h=10.6, l=9.9, c=10.0, v=100))
            else:
                rows.append(dict(t=start + i * STEP, o=10.0, h=10.2, l=9.9, c=10.1, v=100))
        fp = root / f"{sym}.json"
        fp.write_text(json.dumps(dict(symbol=sym, source="synthetic smoke fixture", sessions=[dict(start=start, end=start + 16 * STEP)], rows=rows)))
        manifest.append(dict(market="US", symbol=sym, path=str(fp), sha256=hashlib.sha256(fp.read_bytes()).hexdigest()))
    return manifest, start + 16 * STEP


def main() -> int:
    ctx = ensure_role_b_context()
    perm_audit = run_permission_enforcement_audit(ctx)
    if not perm_audit["all_blocked"]:
        raise RuntimeError(f"Role B permission audit failed: {perm_audit}")

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        manifest, cutoff = _build_synthetic_server_dir(root)
        journal = root / "smoke.jsonl"
        lab = Lab(manifest, cutoff, journal, event_mode=True, discovery_mode=True)
        agent_tok = secrets.token_urlsafe(16)
        owner_tok = secrets.token_urlsafe(16)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), handler(lab, agent_tok, owner_tok))
        port = srv.server_address[1]
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()

        out_json = ctx.submissions_dir / "synthetic_smoke_check.json"
        if out_json.exists():
            out_json.unlink()

        try:
            # Verify HTTP RBAC block before live invocation
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("POST", "/api/action", json.dumps({"op": "advance"}), {"Authorization": f"Bearer {agent_tok}", "Content-Type": "application/json"})
            adv_status = conn.getresponse().status
            conn.close()
            if adv_status != 403:
                raise RuntimeError(f"Expected 403 on agent advance, got {adv_status}")

            ctrl = RoleBController(max_calls=2, timeout_seconds=120, requested_model="pro")
            # Prompt supplies exact API contract so Role B executes cleanly without exploratory file reads
            prompt = (
                "EXPLICITLY LABELLED SYNTHETIC INFRASTRUCTURE SMOKE CHECK (no real market data).\n"
                f"Do NOT inspect files in inputs/. Execute ONE python3 script (urllib.request, cwd {ctx.workspace_dir}) against http://127.0.0.1:{port} with Authorization: Bearer {agent_tok}:\n"
                "1. GET /api/stocks, /api/events, /api/screening -> read screening['required_symbols'].\n"
                "2. GET /api/chart?symbol=US:AAA&frame=5&limit=20, frame=15, frame=60; and GET /api/chart?symbol=US:EEE&frame=5&limit=20 and frame=15 (read last bar 'c' and 'end').\n"
                f"3. For each symbol in set(screening['required_symbols']) | {{'US:EEE'}}, POST /api/action with exact JSON:\n"
                f"   {{\"op\":\"analysis\",\"symbol\":sym,\"cutoff\":{cutoff},\"decision\":\"abstain\",\"note\":\"فحص تجريبي اصطناعي\",\"levels\":[{{\"frame\":5,\"price\":bar_c,\"bar_end\":bar_end,\"kind\":\"support\",\"reason_ar\":\"مستوى مغلق\"}}]}}\n"
                "4. Verify PTDP rejects missing report: POST /api/action {\"op\":\"paper_intent\",\"symbol\":\"US:EEE\"} -> check resp['accepted'] is False.\n"
                f"5. POST /api/action {{\"op\":\"agent_done\",\"cutoff\":{cutoff}}}.\n"
                f"6. Write exact JSON summary to {out_json} with keys: ok, discovered_unshortlisted, multi_tf_checked, ptdp_blocked_empty, agent_done_result.\n"
                "Reply ONLY with {\"smoke_ok\": true} when done."
            )
            inv = ctrl.invoke_once("SYNTH_SMOKE@1", "Pilot A01 Synthetic Smoke", prompt)

            smoke_file_ok = out_json.is_file()
            smoke_payload = json.loads(out_json.read_text(encoding="utf-8")) if smoke_file_ok else None
            if out_json.exists():
                out_json.unlink()

            # Check duplicate guard + bounded call cap + failure recovery
            dup_blocked = False
            try:
                ctrl.invoke_once("SYNTH_SMOKE@1", "Dup", "noop")
            except ValueError:
                dup_blocked = True

            # Failure recovery check: simulated nonexistent agentapi leaves server cutoff untouched
            fail_ctrl = RoleBController(max_calls=1, timeout_seconds=5, agentapi_bin=Path("/nonexistent/agentapi"))
            fail_res = fail_ctrl.invoke_once("SYNTH_FAIL@1", "Failure Check", "noop")
            clock_untouched = lab.cutoff == cutoff and not lab.portfolio.positions

            if inv.get("conversation_id"):
                try:
                    ctrl.archive_conversation(inv["conversation_id"])
                except Exception:
                    pass

            report = {
                "schema": "tradinglab.pilot_a01_infra_verification.v1",
                "verified_at_utc": datetime.now(timezone.utc).isoformat(),
                "permission_audit": perm_audit,
                "http_owner_advance_blocked_status": adv_status,
                "live_synthetic_invocation": inv,
                "smoke_submission_file_written": smoke_file_ok,
                "smoke_submission_payload": smoke_payload,
                "server_state_after": {
                    "cutoff_unchanged": clock_untouched,
                    "agent_cutoff": lab.agent_cutoff,
                    "covered_symbols": sorted(lab.covered),
                    "screen_required": (lab.screen or {}).get("required_symbols", []),
                    "portfolio_positions": len(lab.portfolio.positions),
                },
                "duplicate_guard_enforced": dup_blocked,
                "failure_recovery": {"failed_cleanly": not fail_res["ok"], "clock_untouched": clock_untouched},
            }
            out_report = ctx.pilot_root / "infra_smoke_report.json"
            out_report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0 if (inv.get("ok") and smoke_file_ok and dup_blocked and clock_untouched) else 1
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    raise SystemExit(main())

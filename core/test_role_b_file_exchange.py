"""Verification tests for the minimal host-mediated file-exchange adapter (Task 3)."""
from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from core.role_b_file_exchange import ReplayFileExchangeHost, atomic_write_json
from core.role_b_isolation import ensure_role_b_context, unlock_inputs_for_staging

import sys

TERM_DIR = str(Path(__file__).resolve().parents[1] / "terminal")
if TERM_DIR not in sys.path:
    sys.path.insert(0, TERM_DIR)
from opportunity_memory import STEP  # noqa: E402
from server import Lab  # noqa: E402


class RoleBFileExchangeTests(unittest.TestCase):
    def _build_session(self, root: Path):
        start = int(datetime(2026, 9, 1, 13, 30, tzinfo=timezone.utc).timestamp() * 1000)
        manifest = []
        # Create 16 closed bars for AAA..CCC (with engulf trigger) and unshortlisted EEE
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
            fp.write_text(json.dumps(dict(symbol=sym, source="synthetic exchange test", sessions=[dict(start=start, end=start + 16 * STEP)], rows=rows)))
            manifest.append(dict(market="US", symbol=sym, path=str(fp), sha256=hashlib.sha256(fp.read_bytes()).hexdigest()))
        # Cutoff at bar 15 end (before bar 16!) to also verify strict causal filtering
        return manifest, start + 15 * STEP, start + 16 * STEP

    def test_fenced_step_refuses_late_request_and_never_acts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ctx = ensure_role_b_context(root / "pilot")
            self.addCleanup(lambda: unlock_inputs_for_staging(ctx.inputs_dir))
            manifest, fenced_at, later = self._build_session(root)
            lab = Lab(manifest, fenced_at, root / "journal_f.jsonl", event_mode=True, discovery_mode=True)
            host = ReplayFileExchangeHost(lab, ctx, session_id="FENCE", max_requests_per_turn=20, exchange_name="fence_ex")
            host.stage_step_state()
            host.fence_current_step("deadline_expired")
            before = len(lab._journal_entries())
            late = {
                "request_id": "late_001",
                "cutoff_ms": fenced_at,
                "actions": [
                    {"op": "submit_analysis", "symbol": "US:AAA", "cutoff": fenced_at, "decision": "candidate", "note": "late"},
                    {"op": "finish_step", "cutoff": fenced_at},
                ],
            }
            unlock_inputs_for_staging(ctx.inputs_dir)
            atomic_write_json(host.requests_dir / "late_001.json", late)
            out = host.drain_pending_requests()[0]
            self.assertFalse(out["all_ok"])
            self.assertIn("fenced", out["error"])
            self.assertEqual(len(lab._journal_entries()), before)
            self.assertNotEqual(lab.agent_cutoff, fenced_at)
            # Re-submission under a new id for the same fenced step is refused too
            atomic_write_json(host.requests_dir / "late_002.json", dict(late, request_id="late_002"))
            self.assertIn("fenced", host.drain_pending_requests()[0]["error"])
            # After the clock advances, a leftover request for the old cutoff is stale-rejected
            lab.action({"op": "advance"})
            self.assertEqual(lab.cutoff, later)
            host.step_index += 1
            before_adv = len(lab._journal_entries())
            atomic_write_json(host.requests_dir / "late_003.json", dict(late, request_id="late_003"))
            res3 = host.drain_pending_requests()[0]
            self.assertFalse(res3["all_ok"])
            self.assertEqual(len(lab._journal_entries()), before_adv)
            # The fence survives a host restart and is not stored where Role B can write
            restarted = ReplayFileExchangeHost(lab, ctx, session_id="FENCE", exchange_name="fence_ex")
            self.assertIn(fenced_at, restarted.fenced_cutoffs)
            self.assertFalse(restarted.fence_dir.is_relative_to(ctx.submissions_dir))
            # The next, unfenced cutoff is still served (a fence never freezes the session)
            self.assertNotEqual(lab.cutoff, fenced_at)
            fresh = {"request_id": "fresh_001", "cutoff_ms": lab.cutoff, "actions": [{"op": "finish_step", "cutoff": lab.cutoff}]}
            atomic_write_json(restarted.requests_dir / "fresh_001.json", fresh)
            served = [r for r in restarted.drain_pending_requests() if r.get("request_id") == "fresh_001"]
            self.assertEqual(len(served), 1)
            # It reached the replay lab (which applies its own coverage rules) instead of being fenced
            self.assertEqual(served[0]["results"][0]["op"], "finish_step")
            self.assertNotIn("fenced", json.dumps(served[0]))

    def test_autonomous_multistep_discovery_and_safeguards(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ctx = ensure_role_b_context(root / "pilot")
            self.addCleanup(lambda: unlock_inputs_for_staging(ctx.inputs_dir))

            manifest, cut_15, cut_16 = self._build_session(root)
            lab = Lab(manifest, cut_15, root / "journal.jsonl", event_mode=True, discovery_mode=True)
            host = ReplayFileExchangeHost(lab, ctx, session_id="SYNTH_SESSION", max_requests_per_turn=20)
            state_path = host.stage_step_state()

            state = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(state["cutoff_ms"], cut_15)
            self.assertNotIn("eligible", json.dumps(state))
            # Verify staged step_state is read-only
            with self.assertRaises(PermissionError):
                state_path.write_text("tamper")

            # Advance 1 bar cleanly so bar 16 triggers engulfing on AAA..CCC
            lab.action({"op": "advance"})
            host.stage_step_state()
            self.assertEqual(lab.cutoff, cut_16)

            # Role B requests multi-TF charts + PNG for unshortlisted US:EEE and shortlisted US:AAA, plus methodology rule
            req1 = {
                "request_id": "req_001",
                "cutoff_ms": cut_16,
                "actions": [
                    {"op": "get_chart", "symbol": "US:EEE", "frame": 15, "limit": 20, "render_png": True},
                    {"op": "get_chart", "symbol": "US:AAA", "frame": 60, "limit": 20, "render_png": False},
                    {"op": "get_methodology", "rule_ids": ["pattern.fakey", "zone.broken_high"]},
                    {"op": "get_events"},
                ],
            }
            atomic_write_json(host.requests_dir / "req_001.json", req1)
            out1 = host.drain_pending_requests()[0]
            self.assertTrue(out1["all_ok"])
            self.assertTrue((host.in_dir / out1["results"][0]["chart_png"]).is_file())
            self.assertTrue(all(b["end"] <= cut_16 for b in out1["results"][0]["chart"]["bars"]))
            self.assertEqual(len(out1["results"][2]["rules"]), 2)

            # Duplicate request_id must be rejected cleanly
            with self.assertRaisesRegex(ValueError, "Duplicate request_id"):
                host.process_request_file(host.requests_dir / "req_001.json")

            # Stale cutoff request must fail closed
            atomic_write_json(host.requests_dir / "req_stale.json", {"request_id": "req_stale", "cutoff_ms": cut_15, "actions": [{"op": "get_events"}]})
            err_stale = host.drain_pending_requests()[0]
            self.assertFalse(err_stale["all_ok"])
            self.assertIn("Stale", err_stale["error"])

            # Unauthorized / out-of-bounds requests (advance, unknown symbol, excessive bars, missing PTDP report)
            req_bad = {
                "request_id": "req_bad",
                "cutoff_ms": cut_16,
                "actions": [
                    {"op": "advance"},
                    {"op": "get_chart", "symbol": "US:ZZZ", "frame": 15, "limit": 10},
                    {"op": "get_chart", "symbol": "US:EEE", "frame": 15, "limit": 500},
                    {"op": "submit_paper_intent", "symbol": "US:EEE", "ptdp_report": None},
                ],
            }
            atomic_write_json(host.requests_dir / "req_bad.json", req_bad)
            out_bad = host.drain_pending_requests()[0]
            self.assertFalse(out_bad["all_ok"])
            for item in out_bad["results"]:
                self.assertFalse(item["ok"])

            # Role B submits independent analysis for shortlisted symbols + unshortlisted US:EEE, then finishes step
            req_syms = set((lab.screening() or {}).get("required_symbols", [])) | {"US:EEE"}
            actions = [
                {
                    "op": "submit_analysis",
                    "symbol": s,
                    "cutoff": cut_16,
                    "decision": "abstain",
                    "note": "فحص متعدد الفواصل عبر محول الملفات",
                    "levels": [{"frame": 5, "price": 10.1 if s == "US:EEE" else 10.8, "bar_end": cut_16, "kind": "support", "reason_ar": "إغلاق"}],
                }
                for s in sorted(req_syms)
            ]
            actions.append({"op": "finish_step", "cutoff": cut_16})
            atomic_write_json(host.requests_dir / "req_002.json", {"request_id": "req_002", "cutoff_ms": cut_16, "actions": actions})
            out2 = host.drain_pending_requests()[0]
            self.assertTrue(out2["all_ok"])
            self.assertTrue(out2["results"][-1]["result"]["finalized"])
            self.assertEqual(out2["results"][-1]["result"]["independent_discoveries"], ["US:EEE"])

            # Verify compact pre-staged snapshot, relevant rules digest, working memory, and chart cap enforcement
            host_compact = ReplayFileExchangeHost(
                lab,
                ctx,
                session_id="COMPACT_TEST",
                max_requests_per_turn=10,
                max_charts_per_request=2,
                pre_stage_candidates=True,
                manifest=manifest,
            )
            step_p = host_compact.stage_step_state()
            step_obj = json.loads(step_p.read_text(encoding="utf-8"))
            self.assertTrue(len(step_obj["relevant_rules_digest"]) >= 8)
            self.assertTrue(len(step_obj["pre_staged_charts"]) >= 1)
            self.assertIn("COMPACT_V1_KNOWLEDGE.md", step_obj["methodology_files"])

            # Exceeding max_charts_per_request=2 is rejected before processing
            unlock_inputs_for_staging(ctx.inputs_dir)
            req_over_charts = {
                "request_id": "req_over_charts",
                "cutoff_ms": cut_16,
                "actions": [
                    {"op": "get_chart", "symbol": "US:EEE", "frame": 15, "limit": 10},
                    {"op": "get_chart", "symbol": "US:AAA", "frame": 15, "limit": 10},
                    {"op": "get_chart", "symbol": "US:EEE", "frame": 60, "limit": 10},
                ],
            }
            atomic_write_json(host_compact.requests_dir / "req_over_charts.json", req_over_charts)
            err_cap = host_compact.drain_pending_requests()[0]
            self.assertFalse(err_cap["all_ok"])
            self.assertIn("max_charts_per_request", err_cap["error"])

    def test_compact_evidence_packet_stale_purge_and_leak_prevention(self) -> None:
        from core.role_b_file_exchange import validate_compact_packet_safety

        with tempfile.TemporaryDirectory() as tmp:
            troot = Path(tmp)
            ctx = ensure_role_b_context(pilot_root=troot / "pilot")
            manifest, cut_15, cut_16 = self._build_session(troot)
            raw_path = Path(manifest[0]["path"])
            payload = json.loads(raw_path.read_text(encoding="utf-8"))
            # Attach causal + future discontinuity indicators cleanly
            payload["discontinuities"] = [
                {"kind": "intraday_gap", "gap_start_ms": int(payload["rows"][2]["t"])},
                {"kind": "intraday_gap", "gap_start_ms": int(payload["rows"][-1]["t"]) + 3600_000},
            ]
            atomic_write_json(raw_path, payload)
            manifest[0]["sha256"] = hashlib.sha256(raw_path.read_bytes()).hexdigest()
            start_cut = cut_15
            lab = Lab(manifest, start_cut, troot / "pkt_journal.jsonl", event_mode=True, discovery_mode=True)
            host = ReplayFileExchangeHost(
                lab,
                ctx,
                session_id="PKT_SESS",
                manifest=manifest,
                exchange_name="pkt_exchange",
            )
            # Plant stale response & chart artifacts before step 0 staging
            unlock_inputs_for_staging(ctx.inputs_dir)
            host.responses_dir.mkdir(parents=True, exist_ok=True)
            host.charts_dir.mkdir(parents=True, exist_ok=True)
            (host.responses_dir / "stale_prev.json").write_text("{}", encoding="utf-8")
            (host.charts_dir / "stale_chart.png").write_bytes(b"png")

            built = host.build_compact_evidence_packet(focus_symbols=["US:AAA"], render_charts=True)
            self.assertFalse((host.responses_dir / "stale_prev.json").exists())
            self.assertFalse((host.charts_dir / "stale_chart.png").exists())
            self.assertTrue(built["safety"]["safe"])
            self.assertLess(built["safety"]["estimated_tokens"], 5000)

            pkt = built["packet"]
            self.assertEqual(pkt["schema"], "tradinglab.role_b_compact_evidence_packet.v1")
            sym_pkt = pkt["symbols"][0]
            self.assertIn("daily", sym_pkt["htf"])
            self.assertIn("60m", sym_pkt["htf"])
            self.assertIn("15m", sym_pkt["ltf"])
            self.assertIn("5m", sym_pkt["ltf"])
            # Only the causal discontinuity (<= cutoff) appears, not the future one
            self.assertEqual(sym_pkt["missing_data_indicators"]["discontinuity_count"], 1)
            # Banned verdict key fails closed if injected
            leaked = dict(pkt, eligible=True)
            with self.assertRaisesRegex(RuntimeError, "Verdict leakage"):
                validate_compact_packet_safety(leaked, start_cut)

            # Bounded extra request with wrong step_index is refused
            stale_step_req = {
                "request_id": "pkt_bad_step",
                "step_index": 99,
                "cutoff_ms": start_cut,
                "actions": [{"op": "finish_step", "cutoff": start_cut}],
            }
            atomic_write_json(host.requests_dir / "pkt_bad_step.json", stale_step_req)
            drained = host.drain_pending_requests()
            self.assertFalse(drained[0]["all_ok"])
            self.assertIn("step_index", drained[0]["error"])


if __name__ == "__main__":
    unittest.main()

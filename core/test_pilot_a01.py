"""Unit & integration tests for Pilot A01 staging, independent validation, and bounded controller."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(REPO_ROOT / "runtime"), str(REPO_ROOT / "terminal")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from core.deterministic_engine import evaluate_v1_setup
from core.test_v1_integration import _build_synthetic_fakey_market
from core.pilot_a01 import (
    RoleBController,
    audit_role_b_transcript_security,
    export_terminal_slice,
    load_valid_rule_ids,
    stage_blind_part_a_from_records,
    validate_and_score_part_a,
)
from core.role_b_isolation import ensure_role_b_context, unlock_inputs_for_staging
from platform_v3 import ScheduledPlatform
from server import validate_dataset


class PilotA01Tests(unittest.TestCase):
    def _build_synthetic_part_a_records(self):
        mkt_valid, cutoff_ms = _build_synthetic_fakey_market("SYN1")
        frames = mkt_valid.causal_frames(cutoff_ms)
        obs_valid = evaluate_v1_setup("SYN1", frames, cutoff_ms, ltf_frame=15)
        self.assertEqual(obs_valid.status, "QUALIFIED")

        mkt_trap, cut_trap = _build_synthetic_fakey_market("SYN2", downtrend_htf=True)
        frames_trap = mkt_trap.causal_frames(cut_trap)
        obs_trap = evaluate_v1_setup("SYN2", frames_trap, cut_trap, ltf_frame=15)
        self.assertEqual(obs_trap.status, "REJECTED")

        # Ambiguous/insufficient: truncate daily and 60m bars below minimum HTF history
        frames_abs = {15: frames[15], 5: frames.get(5, []), 60: frames[60][:3], 1440: frames[1440][:3]}
        obs_abs = evaluate_v1_setup("SYN3", frames_abs, cutoff_ms, ltf_frame=15)
        self.assertEqual(obs_abs.status, "ABSTAIN")

        return [
            {"symbol": "SYN1A", "cutoff_ms": cutoff_ms, "frames": frames, "observation": obs_valid, "expected_decision": "ENTER", "category": "valid_opportunity"},
            {"symbol": "SYN1B", "cutoff_ms": cutoff_ms, "frames": frames, "observation": obs_valid, "expected_decision": "ENTER", "category": "valid_opportunity"},
            {"symbol": "SYN2A", "cutoff_ms": cut_trap, "frames": frames_trap, "observation": obs_trap, "expected_decision": "NO_TRADE", "category": "negative_trap"},
            {"symbol": "SYN2B", "cutoff_ms": cut_trap, "frames": frames_trap, "observation": obs_trap, "expected_decision": "NO_TRADE", "category": "negative_trap"},
            {"symbol": "SYN3A", "cutoff_ms": cutoff_ms, "frames": frames_abs, "observation": obs_abs, "expected_decision": "ABSTAIN", "category": "insufficient_or_ambiguous"},
            {"symbol": "SYN3B", "cutoff_ms": cutoff_ms, "frames": frames_abs, "observation": obs_abs, "expected_decision": "ABSTAIN", "category": "insufficient_or_ambiguous"},
        ]

    def test_blind_staging_and_scoring_separation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ctx = ensure_role_b_context(Path(tmp) / "pilot")
            self.addCleanup(lambda: unlock_inputs_for_staging(ctx.inputs_dir))
            recs = self._build_synthetic_part_a_records()
            summary = stage_blind_part_a_from_records(ctx, recs, seed=42)
            self.assertEqual(summary["count"], 6)
            self.assertEqual(summary["pilot_classification"], "DEVELOPMENTAL_UNSEEN_SCREENING")
            self.assertFalse(summary["independent_teacher_certified"])

            # Verify zero symbol leakage in staged manifest & payloads
            manifest = json.loads((ctx.inputs_dir / "part_a/manifest.json").read_text())
            for item in manifest["cases"]:
                txt = (ctx.inputs_dir / item["case_file"]).read_text()
                for forbidden in ("SYN1", "SYN2", "SYN3", "QUALIFIED", "REJECTED", "disqualifiers", "eligible"):
                    self.assertNotIn(forbidden, txt)
                self.assertTrue((ctx.inputs_dir / "part_a/charts" / item["charts"]["chart_15m"]).is_file())

            # Construct synthetic Role B answers matching AI_OUTPUT_SCHEMA to verify entailment & scoring
            sealed = json.loads((ctx.owner_sealed_dir / "part_a_sealed_key.json").read_text())
            valid_rules = load_valid_rule_ids()
            for sc in sealed["cases"]:
                cid = sc["case_id"]
                dec = sc["expected_decision"]
                bp = sc["blinded_payload"]
                pat = bp.get("completed_pattern") or {}
                entry = pat["confirm_close"] if dec == "ENTER" else None
                stop = pat["observed_low"] if dec == "ENTER" else None
                target = round(entry + 2.0 * (entry - stop), 4) if dec == "ENTER" else None
                bzs = bp.get("buyer_zones") or []
                bz = bzs[0]["evidence_id"] if (dec == "ENTER" and bzs) else None
                sup_ev = [e for e in (bz, pat.get("evidence_id")) if e] if dec == "ENTER" else ["MKT-OBS"]
                sup_rules = ["zone.broken_high", "pattern.fakey", "method.stop"] if dec == "ENTER" else ["method.entry"]
                mrule_status = "MET" if dec == "ENTER" else ("INSUFFICIENT" if dec == "ABSTAIN" else "NOT_MET")
                body = {
                    "verified_observations": {
                        "htf_structure": "قراءة هيكل الفاصل الأكبر من البيانات المتاحة",
                        "buyer_zone_id": bz,
                        "seller_zone_id": None,
                        "pattern_id": pat.get("evidence_id") if dec == "ENTER" else None,
                        "volume_assessment": "تحقق الحجم المقيد بدون قياس موحد",
                    },
                    "methodological_interpretation": {
                        "htf_context_summary": "السياق العام على اليومي والساعة",
                        "zone_quality_assessment": "تقييم منطقة المشتري إن وجدت",
                        "pattern_context_assessment": "تقييم النموذج اللحظي داخل المنطقة",
                    },
                    "mandatory_rule_evaluation": [
                        {"rule_id": r, "status": mrule_status, "evidence_ids": sup_ev, "basis": "اختبار توافق القواعد"}
                        for r in sup_rules
                    ],
                    "opposing_evidence": [
                        {"kind": "other", "evidence_ids": sup_ev, "detail": "فحص الأدلة المعارضة"}
                    ],
                    "disqualifying_conditions": (
                        []
                        if dec == "ENTER"
                        else [{"code": "SYNTH_TEST_BLOCK", "severity": "BLOCKING", "detail": "عائق في البيانات"}]
                    ),
                    "contradiction_check": {"has_contradiction": False, "notes": "لا يوجد تناقض في الصياغة"},
                    "decision": dec,
                    "supporting_evidence_ids": sup_ev,
                    "supporting_rule_ids": sup_rules,
                    "proposed_levels": {"entry": entry, "stop": stop, "target": target},
                    "explanation_ar": "تقييم منهجية أبو عبدالله لنموذج فيكي الشرائي ومنطقة المشتري ووقف الخسارة بدقة وبأدلة واضحة.",
                    "operational_telemetry": {"latency_seconds": 3.5, "observed_model": "gemini-4-hydrogen-tiered-xhigh"},
                }
                (ctx.submissions_dir / f"{cid}_decision.json").write_text(json.dumps(body, ensure_ascii=False))

            score = validate_and_score_part_a(ctx.owner_sealed_dir / "part_a_sealed_key.json", ctx.submissions_dir, valid_rules)
            self.assertTrue(score["qualified"])
            self.assertEqual(score["metrics"]["entailment_rate"], 1.0)
            self.assertEqual(score["metrics"]["gated_accuracy"], 1.0)
            self.assertEqual(score["metrics"]["abstain_recall_on_ambiguous"], 1.0)
            self.assertEqual(score["metrics"]["negative_trap_false_positives"], 0)
            self.assertEqual(score["metrics"]["valid_opportunity_recall"], 1.0)

    def test_controller_dedup_and_bounded_calls_and_failure_recovery(self) -> None:
        ctrl = RoleBController(max_calls=1, timeout_seconds=5, agentapi_bin=Path("/nonexistent/agentapi"))
        res = ctrl.invoke_once("SYM@1", "Test Failure Recovery", "ping")
        self.assertFalse(res["ok"])
        self.assertEqual(res["status"], "failed")
        with self.assertRaisesRegex(ValueError, "Duplicate investigation"):
            ctrl.invoke_once("SYM@1", "Dup", "ping")
        with self.assertRaisesRegex(RuntimeError, "Bounded call limit"):
            ctrl.invoke_once("SYM@2", "OverCap", "ping")

    def test_transcript_security_audit_flags_violations_and_allows_workspace(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            app_dir = Path(tmp) / "app"
            ws_dir = Path(tmp) / "role_b_ws"
            ws_dir.mkdir()
            (ws_dir / "inputs").mkdir()
            logs = app_dir / "brain/cid_ok/.system_generated/logs"
            logs.mkdir(parents=True)
            (logs / "transcript.jsonl").write_text(
                json.dumps(
                    {
                        "source": "MODEL",
                        "type": "PLANNER_RESPONSE",
                        "tool_calls": [
                            {"name": "read_file", "args": {"Path": json.dumps(str(ws_dir / "inputs/case.json"))}},
                            {"name": "run_command", "args": {"BypassSandbox": False, "CommandLine": "\"ls inputs\""}},
                        ],
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            ok_res = audit_role_b_transcript_security("cid_ok", ws_dir, app_data_dir=app_dir)
            self.assertTrue(ok_res["security_passed"])

            bad_logs = app_dir / "brain/cid_bad/.system_generated/logs"
            bad_logs.mkdir(parents=True)
            (bad_logs / "transcript.jsonl").write_text(
                "\n".join(
                    [
                        json.dumps({"tool_calls": [{"name": "read_file", "args": {"Path": "\"/tmp/outside_sealed.txt\""}}]}),
                        json.dumps({"tool_calls": [{"name": "invoke_subagent", "args": {"TypeName": "\"research\""}}]}),
                        json.dumps({"tool_calls": [{"name": "run_command", "args": {"BypassSandbox": True, "CommandLine": "\"cat owner_sealed\""}}]}),
                    ]
                ),
                encoding="utf-8",
            )
            bad_res = audit_role_b_transcript_security("cid_bad", ws_dir, app_data_dir=app_dir)
            self.assertFalse(bad_res["security_passed"])
            self.assertTrue(any("non_workspace_path" in v for v in bad_res["violations"]))
            self.assertTrue(any("unauthorized_delegation" in v for v in bad_res["violations"]))
            self.assertIn("attempted_sandbox_bypass", bad_res["violations"])

    def test_export_terminal_slice_preserves_gaps_without_fill(self) -> None:
        from zoneinfo import ZoneInfo

        et = ZoneInfo("America/New_York")
        with tempfile.TemporaryDirectory() as tmp:
            sym_dir = Path(tmp) / "SPARSE"
            sym_dir.mkdir()
            bars = []
            # Build 2026-08-26 RTH with 1 missing bar at 11:50 ET (77 real bars instead of 78)
            day_open = datetime(2026, 8, 26, 9, 30, tzinfo=et).astimezone(timezone.utc)
            open_ms = int(day_open.timestamp() * 1000)
            for idx in range(78):
                if idx == 28:  # skip 11:50 ET
                    continue
                t_ms = open_ms + idx * 300_000
                t_iso = datetime.fromtimestamp(t_ms / 1000.0, tz=timezone.utc).isoformat().replace("+00:00", "Z")
                bars.append({"t": t_iso, "o": 10.0, "h": 10.5, "l": 9.8, "c": 10.2, "v": 1000})
            (sym_dir / "5m.json").write_text(json.dumps({"bars": bars}), encoding="utf-8")

            out_path = Path(tmp) / "out/SPARSE.json"
            meta = export_terminal_slice(sym_dir, "SPARSE", open_ms, open_ms + 78 * 300_000, out_path)
            self.assertEqual(meta["rows"], 77)
            self.assertEqual(meta["sessions"], 2)
            self.assertEqual(meta["discontinuities"], 1)
            payload = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertEqual(len(payload["discontinuities"]), 1)
            self.assertEqual(payload["discontinuities"][0]["kind"], "intraday_gap")
            self.assertEqual(payload["discontinuities"][0]["missing_bars"], 1)
            vmeta = validate_dataset(payload, {"market": "US", "symbol": "SPARSE"})
            self.assertEqual(vmeta["bars"], 77)
            plat = ScheduledPlatform(payload["rows"], "US:SPARSE", payload["sessions"], 1, payload["source"])
            self.assertEqual(len(plat._rows), 77)

    def test_controller_token_budget_and_timeout_accounting(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            app_dir = Path(tmp) / "app"
            ws_dir = Path(tmp) / "ws"
            ws_dir.mkdir()
            (ws_dir / "inputs").mkdir()
            logs = app_dir / "brain/cid_to/.system_generated/logs"
            logs.mkdir(parents=True)
            (logs / "transcript.jsonl").write_text(
                json.dumps(
                    {
                        "source": "MODEL",
                        "type": "PLANNER_RESPONSE",
                        "model": "gemini-4-hydrogen-tiered-xhigh",
                        "input_tokens": 12000,
                        "cache_read_tokens": 30000,
                        "output_tokens": 2500,
                        "tool_calls": [],
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            ctrl = RoleBController(
                max_calls=3,
                timeout_seconds=0,
                workspace_dir=ws_dir,
                max_input_plus_cache_tokens=40000,
            )
            with mock.patch.dict(os.environ, {"ANTIGRAVITY_APP_DATA_DIR": str(app_dir), "ANTIGRAVITY_LS_ADDRESS": "127.0.0.1:9", "ANTIGRAVITY_CSRF_TOKEN": "tok"}):
                with mock.patch.object(ctrl, "_ls_post", return_value={"conversation": {"id": "cid_to"}}):
                    res = ctrl.invoke_once("to_1", "Timeout Tokens", "ping")
            self.assertFalse(res["ok"])
            self.assertEqual(res["status"], "timeout")
            self.assertEqual(res["input_tokens"], 12000)
            self.assertEqual(res["cache_read_tokens"], 30000)
            self.assertEqual(res["output_tokens"], 2500)
            self.assertEqual(res["planner_steps"], 1)
            self.assertEqual(ctrl.total_input_tokens, 12000)
            self.assertEqual(ctrl.total_cache_read_tokens, 30000)
            with self.assertRaisesRegex(RuntimeError, "Input\\+cache token ceiling"):
                ctrl.invoke_once("to_2", "OverBudget", "ping")

    def test_lossless_a02_normalizer_recovers_aliases_and_retains_missing_failures(self) -> None:
        from core.ai_decision_provider import (
            build_ai_prompt,
            build_blinded_ai_payload,
            format_ai_output_contract,
            normalize_a02_submission_lossless,
            validate_and_gate_ai_response,
        )
        from core.deterministic_engine import V1Observation
        from core.test_v1_integration import _build_synthetic_fakey_market

        mkt, cutoff_ms = _build_synthetic_fakey_market("AAPL")
        # Verify canonical nested contract appears in build_ai_prompt
        blinded = build_blinded_ai_payload("AAPL", mkt.causal_frames(cutoff_ms), cutoff_ms, ltf_frame=15)
        prompt = build_ai_prompt(blinded)
        self.assertIn(format_ai_output_contract(), prompt)

        pat = blinded["completed_pattern"]
        bz_id = blinded["buyer_zones"][0]["evidence_id"]
        obs = V1Observation(
            symbol="AAPL",
            cutoff_ms=cutoff_ms,
            ltf_frame=15,
            status="QUALIFIED",
            reason_code="v1_bullish_fakey_qualified",
            eligible=True,
            disqualifiers=(),
            missing_evidence=(),
            htf_trends={},
            buyer_zone=None,
            seller_zone=None,
            pattern=None,
            entry_ref=float(pat["confirm_close"]),
            stop_ref=float(pat["observed_low"]),
            stop_pct=1.0,
            target_ref=None,
            rr_to_seller=3.0,
            opposing_evidence=(),
            rule_ids=(),
            pattern_stop_pct=1.0,
        )
        # 1) Pure structural alias submission (dict MRE, entry_immediate/stop_loss, non-rule gate) -> passes losslessly
        aliased = {
            "verified_observations": {
                "active_buyer_zone": {"evidence_id": bz_id},
                "completed_pattern": {"evidence_id": "PAT-FAKEY-1"},
            },
            "methodological_interpretation": "Valid setup inside zone.",
            "mandatory_rule_evaluation": {
                "data_completeness": {"status": "PASS", "evidence_id": "MKT-OBS", "detail": "All bars present"},
                "zone_ok": {"status": "PASS", "rule_ids": ["zone.broken_high"], "evidence_ids": [bz_id], "detail": "ok"},
                "pat_ok": {"status": "PASS", "rule_ids": ["pattern.fakey", "method.stop"], "evidence_ids": ["PAT-FAKEY-1"], "detail": "ok"},
            },
            "opposing_evidence": [],
            "disqualifying_conditions": {"hard": [], "warning": []},
            "contradiction_check": {"status": "NO_CONTRADICTION", "notes": "clean"},
            "decision": "ENTER",
            "supporting_evidence_ids": [bz_id, "PAT-FAKEY-1"],
            "supporting_rule_ids": ["zone.broken_high", "pattern.fakey", "method.stop"],
            "proposed_levels": {"entry_immediate": float(pat["confirm_close"]), "stop_loss": float(pat["observed_low"])},
            "explanation_ar": "قرار الدخول في الصفقة مبني على منطقة مشتري سليمة ونموذج فاكي مكتمل مع وقف خسارة محدد بدقة تحت القاع وفق المنهجية.",
        }
        normed, _ = normalize_a02_submission_lossless(aliased)
        env = json.dumps({"model": "test", "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(normed, ensure_ascii=False)}}]})
        res, rep = validate_and_gate_ai_response(env, blinded, obs)
        self.assertTrue(rep.valid_schema)
        self.assertEqual(rep.entailment_overall, "pass")
        self.assertEqual(res.decision, "ENTER")

        # 2) Unstructured string MRE + missing stop retains failure honestly
        broken = dict(aliased)
        broken["mandatory_rule_evaluation"] = {"zone_gate": "PASS prose only without rule_id"}
        broken["proposed_levels"] = {"entry_immediate": float(pat["confirm_close"])}
        norm_broken, _ = normalize_a02_submission_lossless(broken)
        env_b = json.dumps({"model": "test", "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(norm_broken, ensure_ascii=False)}}]})
        res_b, rep_b = validate_and_gate_ai_response(env_b, blinded, obs)
        self.assertEqual(rep_b.entailment_overall, "fail")
        self.assertEqual(res_b.decision, "NO_TRADE")


if __name__ == "__main__":
    unittest.main()

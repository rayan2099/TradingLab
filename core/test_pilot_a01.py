"""Unit & integration tests for Pilot A01 staging, independent validation, and bounded controller."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from core.deterministic_engine import evaluate_v1_setup
from core.test_v1_integration import _build_synthetic_fakey_market
from core.pilot_a01 import (
    RoleBController,
    audit_role_b_transcript_security,
    load_valid_rule_ids,
    stage_blind_part_a_from_records,
    validate_and_score_part_a,
)
from core.role_b_isolation import ensure_role_b_context, unlock_inputs_for_staging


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


if __name__ == "__main__":
    unittest.main()

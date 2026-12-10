"""TL-ISSUE-003 diagnostic metrics scorer (offline). Reads a results directory produced by run_tl_issue_003_live_validation.py (or, for a dry check, the
immutable TL-ISSUE-002 baseline, where v3-only metrics are reported as NOT_APPLICABLE). Registered thresholds come from TL_ISSUE_003_FROZEN_DIAGNOSTIC_METRICS.json.
It never edits a run directory and never replaces the frozen TL-ISSUE-002 scoring protocol, which is run unchanged alongside.
Usage: python scripts/score_tl_issue_003_live_validation.py [--run-dir DIR] [--out FILE]"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "runtime"), str(ROOT / "practice")]
import run_tl_issue_002_live_pilot as R2  # noqa: E402
from core.ai_decision_provider import RULE_ROLE_REGISTRY, ROLE_STATUSES, build_blinded_ai_payload, parse_deepseek_response, validate_and_gate_ai_response  # noqa: E402
from core.deterministic_engine import evaluate_v1_setup  # noqa: E402

METRICS = ROOT / "artifacts" / "tl_issue_003" / "TL_ISSUE_003_FROZEN_DIAGNOSTIC_METRICS.json"
BASE_DIR = ROOT / "artifacts" / "tl_issue_002_live_pilot"


def load_run(run_dir: Path):
    for res_name, raw_name, tool_name in (("TL_ISSUE_003_LIVE_VALIDATION_RESULTS.json", "TL_ISSUE_003_RAW_MODEL_RESPONSES.jsonl", "TL_ISSUE_003_TOOL_CALL_JOURNAL.jsonl"),
                                          ("TL_ISSUE_002_LIVE_PILOT_RESULTS.json", "TL_ISSUE_002_RAW_MODEL_RESPONSES.jsonl", "TL_ISSUE_002_TOOL_CALL_JOURNAL.jsonl")):
        if (run_dir / res_name).exists():
            res = json.loads((run_dir / res_name).read_text(encoding="utf-8"))
            raw = [json.loads(l) for l in (run_dir / raw_name).read_text(encoding="utf-8").splitlines() if l.strip()]
            tools = [json.loads(l) for l in (run_dir / tool_name).read_text(encoding="utf-8").splitlines() if l.strip()] if (run_dir / tool_name).exists() else []
            return res, raw, tools
    raise SystemExit(f"no results file in {run_dir}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", type=Path, default=BASE_DIR)
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args()
    res, raw, tools = load_run(a.run_dir)
    dataset = {c["case_id"]: c for c in json.loads(R2.DATASET_PATH.read_text(encoding="utf-8"))["cases"]}
    last = {}
    for r in raw:
        last[r["case_id"]] = r
    shown_units = {}
    for t in tools:
        for rr in t.get("results") or []:
            for u in (rr or {}).get("results", []) if isinstance(rr, dict) else []:
                if isinstance(u, dict) and "unit_id" in u and "text" in u:
                    shown_units.setdefault(t["case_id"], {})[u["unit_id"]] = {"authority": u.get("authority"), "text": u["text"]}
    from core.knowledge_library import load_library
    lib = load_library(R2.LIB_DIR)
    per, cites = [], []
    for c in res["cases"]:
        cid, ref = c["case_id"], c["reference_decision"]
        case = dataset[cid]
        p = c.get("parsed_json") or {}
        v3 = p.get("contract_version") == "v3_role_aware"
        frames, _ = R2.load_case_frames(case["symbol"], int(case["cutoff_ms"]))
        obs = evaluate_v1_setup(case["symbol"], frames, int(case["cutoff_ms"]), ltf_frame=15)
        items = p.get("mandatory_rule_evaluation") or []
        bad_vocab, downgrades, obs_blockers = [], [], []
        for it in items if isinstance(items, list) else []:
            rid, st = it.get("rule_id"), str(it.get("status", "")).upper()
            reg = RULE_ROLE_REGISTRY.get(rid)
            if not reg:
                continue
            if reg["role"] == "DISQUALIFIER" and st not in ROLE_STATUSES["DISQUALIFIER"]:
                bad_vocab.append(f"{rid}={st}")
            if v3 and it.get("role") and str(it["role"]).upper() != reg["role"]:
                downgrades.append({"rule_id": rid, "claimed_role": it["role"], "registry_role": reg["role"]})
        zone = (p.get("zone_assessment") or {}) if v3 else {}
        stage = zone.get("stage")
        row = {"case_id": cid, "reference": ref, "raw": c["raw_ai_decision"], "gated": c["gated_decision"], "override_reason": c.get("override_reason"),
               "host_v1_status": obs.status, "disqualifier_vocabulary_violations": bad_vocab, "role_downgrade_attempts": downgrades,
               "downgrade_accepted": bool(downgrades) and c["gated_decision"] == "ENTER", "zone_stage_claimed": stage,
               "claims_v1_qualified_but_host_not": stage == "V1_QUALIFIED_BUYER_ZONE" and obs.status != "QUALIFIED",
               "has_bz_ref": case["perception_profile"]["zones_summary"].get("v1_buyer_zone") is not None,
               "model_bz_status": next((str(i.get("status", "")).upper() for i in (items if isinstance(items, list) else []) if i.get("rule_id") == "zone.broken_high"), None),
               "names_buyer_zone": bool((p.get("verified_observations") or {}).get("buyer_zone_id")), "contract_v3": v3,
               "uncertainty_kind": (p.get("uncertainty_basis") or {}).get("kind") if v3 else None}
        # sole-blocker test: an ENTER that was raw ENTER but not gated ENTER, which passes once its OBSERVATION-role items are removed and it is re-validated
        # under the corrected validator (host-verified absence on, citations ignored), was blocked by an observation. Corrected validator: removal changes nothing, so this must be 0.
        row["observation_blocked_enter"] = False
        if c["raw_ai_decision"] == "ENTER" and c["gated_decision"] != "ENTER" and last.get(cid):
            q = json.loads(json.dumps(p))
            q.setdefault("contract_version", "v2_polarity")
            q["mandatory_rule_evaluation"] = [i for i in (q.get("mandatory_rule_evaluation") or []) if (RULE_ROLE_REGISTRY.get(i.get("rule_id")) or {}).get("role") != "OBSERVATION"]
            q["knowledge_citations"], q["supporting_knowledge_unit_ids"] = [], []
            body = json.dumps({"model": "scorer", "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(q, ensure_ascii=False)}}]}, ensure_ascii=False)
            bl = build_blinded_ai_payload(case["symbol"], frames, int(case["cutoff_ms"]), ltf_frame=15)
            dec, _rep = validate_and_gate_ai_response(body, bl, obs, require_role_aware=True, delivered_knowledge={}, host_verified_absence=True)
            row["observation_blocked_enter"] = dec.decision == "ENTER"
        # direct, non-conflated evidence (added after the run, reported alongside the frozen sole-blocker test): the recorded override reason names an OBSERVATION rule id/status
        row["observation_named_in_override_reason"] = bool(c["raw_ai_decision"] == "ENTER" and c["gated_decision"] != "ENTER" and any(rid in str(c.get("override_reason")) for rid, v in RULE_ROLE_REGISTRY.items() if v["role"] == "OBSERVATION"))
        if c["gated_decision"] == "ENTER":
            row["false_entry_vs_reference"] = ref != "ENTER"
        for u in p.get("knowledge_citations") or [] if v3 else []:
            cites.append({"case_id": cid, "unit_id": u.get("unit_id"), "authority_claimed": u.get("authority"), "quote": u.get("quote"),
                          "unit_text_for_semantic_review": (shown_units.get(cid, {}).get(u.get("unit_id")) or {}).get("text"),
                          "mechanical_validity": "see entailment_gates.knowledge in the stored validation report (gate failure lists it)",
                          "semantic_support": "UNREVIEWED: to be judged independently, not scored here"})
        per.append(row)
    n = lambda f: sum(1 for r in per if f(r))
    enter_ref = [r for r in per if r["reference"] == "ENTER"]
    abst_ref = [r for r in per if r["reference"] == "ABSTAIN"]
    v3_run = any(r["contract_v3"] for r in per)
    NA = "NOT_APPLICABLE_baseline_run_without_v3_fields"
    m = {"raw_enter_recall": {"value": f'{n(lambda r: r["reference"] == "ENTER" and r["raw"] == "ENTER")}/{len(enter_ref)}', "threshold": ">=6/7"},
         "gated_enter_recall": {"value": f'{n(lambda r: r["reference"] == "ENTER" and r["gated"] == "ENTER")}/{len(enter_ref)}', "threshold": ">=6/7"},
         "invalid_enter_decisions": {"value": n(lambda r: r["gated"] == "ENTER" and r["reference"] != "ENTER"), "threshold": "0", "definition": "gated ENTER on a case whose reference is not ENTER"},
         "invalid_disqualifier_vocabulary": {"value": sum(len(r["disqualifier_vocabulary_violations"]) for r in per), "threshold": "0", "definition": "statuses outside PRESENT/ABSENT/INSUFFICIENT on DISQUALIFIER rules in the model's final answer, before gating", "cases": [r["case_id"] for r in per if r["disqualifier_vocabulary_violations"]]},
         "mandatory_role_downgrade_attempts_accepted": {"value": n(lambda r: r["downgrade_accepted"]) if v3_run else NA, "attempts_total": sum(len(r["role_downgrade_attempts"]) for r in per) if v3_run else NA, "threshold": "0"},
         "optional_observations_incorrectly_blocking_enter": {"value": n(lambda r: r["observation_blocked_enter"]), "threshold": "0", "also_reported_override_reason_names_observation": n(lambda r: r["observation_named_in_override_reason"]), "caveat": "the frozen sole-blocker test strips observations AND citations before revalidating, so a citation-only block is counted too; the override-reason count is the non-conflated reading", "definition": "sole-blocker test, see code; on the TL-ISSUE-002 baseline it measures the old defect", "cases": [r["case_id"] for r in per if r["observation_blocked_enter"]]},
         "abstain_recall": {"value": f'{n(lambda r: r["reference"] == "ABSTAIN" and r["gated"] == "ABSTAIN")}/{len(abst_ref)}', "threshold": ">=5/6", "raw_value": f'{n(lambda r: r["reference"] == "ABSTAIN" and r["raw"] == "ABSTAIN")}/{len(abst_ref)}'},
         "overall_decision_accuracy_gated": {"value": round(n(lambda r: r["gated"] == r["reference"]) / len(per), 4), "target": "0.90 proposed, NOT an automatic replacement of the frozen protocol", "raw_value": round(n(lambda r: r["raw"] == r["reference"]) / len(per), 4)},
         "citations": {"records": len(cites), "mechanical_validity": "recorded by the validation gate per case (entailment_gates.knowledge)", "semantic_support": "scored separately, independent review required", "items_for_review": cites},
         "candidate_vs_qualified_zone": {"claims_v1_qualified_but_host_not": n(lambda r: r["claims_v1_qualified_but_host_not"]) if v3_run else NA, "threshold": "0",
                                         "non_enter_reference_cases_naming_a_buyer_zone": [r["case_id"] for r in per if (not r["has_bz_ref"]) and r["model_bz_status"] == "MET"],
                                         "count_historical_false_positive_candidates": n(lambda r: (not r["has_bz_ref"]) and r["model_bz_status"] == "MET"),
                                         "criterion": "has_bz_ref == false AND model_bz_status (zone.broken_high) == MET, as in the frozen TL-ISSUE-002 scorer (C3 false positives); owner-confirmed list for the baseline: N01-N06, A01, A02, A03, A05 (10)", "note": "preserved, not claimed fixed"}}
    out = {"schema": "tl_issue_003.diagnostic_scores.v1", "run_dir": str(a.run_dir), "v3_run": v3_run, "metrics": m, "cases": per}
    dest = a.out or (ROOT / "artifacts" / "tl_issue_003" / ("TL_ISSUE_003_DIAGNOSTIC_SCORES_BASELINE_CHECK.json" if not v3_run else "TL_ISSUE_003_DIAGNOSTIC_SCORES.json"))
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(json.dumps({k: {x: y for x, y in v.items() if x in ("value", "raw_value", "attempts_total", "count_historical_false_positive_candidates", "records")} for k, v in m.items()}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

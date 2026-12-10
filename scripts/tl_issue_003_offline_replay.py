"""TL-ISSUE-003 offline replay of the TL-ISSUE-002 live pilot (run TL-ISSUE-002-LIVE-PILOT-20261210-001). $0.00, no network, no model call.

(A) ORIGINAL model outputs, never edited, through
      A1 the validator exactly as it ran in the pilot (reproduction check),
      A2 the corrected role-aware validator. The ONLY change to an original output is the added `contract_version` marker (no status, role or evidence is touched);
         absence of unlisted disqualifiers may be demonstrated by the host-verified facts.
(B) separately labelled CORRECTED-FORMAT FIXTURES (not model performance): the original output re-expressed in the v3 contract, each edit tied to a host fact in the payload.
         A fixture whose edit cannot be supported by a payload fact is left unedited (and stays blocked).
(C) a mutation battery on a fixture: legitimate optional observations pass, genuinely invalid entries stay blocked.
Writes artifacts/tl_issue_003/TL_ISSUE_003_OFFLINE_REPLAY_RESULTS.json (the pilot artifacts are read only).
"""
from __future__ import annotations

import copy
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "runtime"), str(ROOT / "practice")]

from core import ai_decision_provider as adp  # noqa: E402
from core.ai_decision_provider import (CONTRACT_V2, CONTRACT_V3, RULE_ROLE_REGISTRY, build_blinded_ai_payload, parse_deepseek_response,  # noqa: E402
                                       validate_and_gate_ai_response)
from core.deterministic_engine import evaluate_v1_setup  # noqa: E402
import run_tl_issue_002_live_pilot as R  # noqa: E402

PILOT = ROOT / "artifacts" / "tl_issue_002_live_pilot"
OUT = ROOT / "artifacts" / "tl_issue_003" / "TL_ISSUE_003_OFFLINE_REPLAY_RESULTS.json"
FOCUS = ["TL002-E02", "TL002-E04", "TL002-E05", "TL002-E06", "TL002-E07"]
RUN_ID = "TL-ISSUE-002-LIVE-PILOT-20261210-001"


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def envelope(obj) -> str:
    return json.dumps({"model": "replay", "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(obj, ensure_ascii=False)}}]}, ensure_ascii=False)


def classify_items(obj):
    """Each listed rule: registry role, claimed status, whether the status belongs to that role's vocabulary."""
    rows = []
    for it in obj.get("mandatory_rule_evaluation") or []:
        rid = it.get("rule_id")
        reg = RULE_ROLE_REGISTRY.get(rid)
        role = reg["role"] if reg else None
        st = str(it.get("status", "")).upper()
        rows.append({"rule_id": rid, "role_in_registry": role, "status": st, "status_valid_for_role": bool(reg and st in reg["allowed_statuses"]),
                     "blocks_enter_under_pilot_validator": st in ("NOT_MET", "INSUFFICIENT"),
                     "blocks_enter_under_corrected_validator": bool(reg and ((role == "REQUIREMENT" and st != "MET") or (role == "DISQUALIFIER" and st != "ABSENT")
                                                                           or not (st in reg["allowed_statuses"])))})
    return rows


def host_edit_fixture(obj, blinded):
    """Corrected-format fixture (B): v3 fields and role-correct statuses, each edit justified by a payload fact. Returns (fixture, edits)."""
    q = copy.deepcopy(obj)
    edits = []
    q["contract_version"] = CONTRACT_V3
    items = q.get("mandatory_rule_evaluation") or []
    opp = blinded.get("opposing_facts") or {}
    seller_clear = not opp.get("inside_seller_zone_ids") and (opp.get("rr_to_nearest_seller") is None or opp.get("rr_to_nearest_seller") >= 2.0)
    htf = blinded.get("htf_structure") or {}
    dirs = [(htf.get(k) or {}).get("dir") for k in ("daily_trend", "h1_trend")]
    down_clear = all(d in ("up", "sideways") for d in dirs)
    for it in items:
        rid = it.get("rule_id")
        reg = RULE_ROLE_REGISTRY.get(rid)
        if reg:
            it["role"] = reg["role"]
        if rid == "zone.seller" and str(it.get("status")).upper() in ("NOT_MET", "NA", "MET") and seller_clear:
            edits.append({"rule_id": rid, "from": it["status"], "to": "ABSENT", "evidence": f"payload opposing_facts: inside_seller_zone_ids={opp.get('inside_seller_zone_ids')}, rr_to_nearest_seller={opp.get('rr_to_nearest_seller')} (>=2.0)"})
            it["status"] = "ABSENT"
            it["evidence_ids"] = it.get("evidence_ids") or ["MKT-OBS"]
        if rid == "zone.downtrend" and str(it.get("status")).upper() in ("NA", "NOT_MET", "MET") and down_clear:
            edits.append({"rule_id": rid, "from": it["status"], "to": "ABSENT", "evidence": f"payload htf_structure daily/60m dirs={dirs} (none is 'down')"})
            it["status"] = "ABSENT"
            it["evidence_ids"] = it.get("evidence_ids") or ["MKT-OBS"]
    listed = {it.get("rule_id") for it in items}
    for rid, ok, why in (("zone.downtrend", down_clear, f"payload htf dirs={dirs}"),
                         ("zone.seller", seller_clear, f"payload opposing_facts inside={opp.get('inside_seller_zone_ids')}, rr={opp.get('rr_to_nearest_seller')}")):
        if rid not in listed and ok:
            items.append({"rule_id": rid, "role": "DISQUALIFIER", "status": "ABSENT", "evidence_ids": ["MKT-OBS"], "basis": "fixture: host fact clear"})
            edits.append({"rule_id": rid, "from": "UNLISTED", "to": "ABSENT", "evidence": why})
    zid = (obj.get("verified_observations") or {}).get("buyer_zone_id")
    zone = next((z for z in blinded.get("buyer_zones", []) if z.get("evidence_id") == zid), None)
    qualified = bool(zone and zone.get("kind") == "broken_high" and zone.get("broken_at") and zone.get("departed_at") and zone.get("htf_retested") is True)
    if qualified:
        q["zone_assessment"] = {"stage": "V1_QUALIFIED_BUYER_ZONE", "zone_id": zid, "breakout_evidence_ids": [zid], "departure_evidence_ids": [zid], "retest_evidence_ids": [zid]}
        edits.append({"field": "zone_assessment", "to": "V1_QUALIFIED_BUYER_ZONE", "evidence": f"{zid}: broken_at={zone.get('broken_at')}, departed_at={zone.get('departed_at')}, htf_retested={zone.get('htf_retested')}"})
    else:
        q["zone_assessment"] = {"stage": "CANDIDATE_AREA", "zone_id": zid, "breakout_evidence_ids": [], "departure_evidence_ids": [], "retest_evidence_ids": []}
        edits.append({"field": "zone_assessment", "to": "CANDIDATE_AREA", "evidence": "payload zone lacks full breakout, departure and retest facts"})
    q["uncertainty_basis"] = {"kind": "NONE", "detail": "fixture: rule evaluation resolved"}
    q["supporting_knowledge_unit_ids"] = []
    q["knowledge_citations"] = []
    return q, edits


def mutation_battery(base, blinded, obs):
    """(C) Mutations of a passing fixture. 'must_pass' mutations are legitimate; the rest must stay blocked."""
    def run(mut):
        o = copy.deepcopy(base)
        mut(o)
        dec, rep = validate_and_gate_ai_response(envelope(o), blinded, obs, require_role_aware=True, delivered_knowledge={})
        return {"gated": dec.decision, "errors": list(rep.errors)[:2]}

    def find(o, rid):
        return next((i for i in o["mandatory_rule_evaluation"] if i["rule_id"] == rid), None)

    def set_status(rid, st):
        def f(o):
            it = find(o, rid)
            if it is None:
                o["mandatory_rule_evaluation"].append({"rule_id": rid, "role": RULE_ROLE_REGISTRY[rid]["role"], "status": st, "evidence_ids": ["MKT-OBS"], "basis": "m"})
            else:
                it["status"] = st
        return f

    def drop(rid):
        return lambda o: o.__setitem__("mandatory_rule_evaluation", [i for i in o["mandatory_rule_evaluation"] if i["rule_id"] != rid])

    def downgrade(rid, role):
        def f(o):
            it = find(o, rid)
            it["role"] = role
        return f

    cases = [
        ("optional_observation_INSUFFICIENT (volume.definition)", True, set_status("volume.definition", "INSUFFICIENT")),
        ("optional_observation_NOT_OBSERVED", True, set_status("volume.definition", "NOT_OBSERVED")),
        ("optional_observation_NA", True, set_status("volume.definition", "NA")),
        ("optional_observation_zone.uptrend_INSUFFICIENT", True, set_status("zone.uptrend", "INSUFFICIENT")),
        ("mandatory_requirement_NOT_MET (pattern.fakey)", False, set_status("pattern.fakey", "NOT_MET")),
        ("mandatory_requirement_INSUFFICIENT (zone.broken_high)", False, set_status("zone.broken_high", "INSUFFICIENT")),
        ("mandatory_requirement_missing (method.stop)", False, drop("method.stop")),
        ("disqualifier_PRESENT (zone.seller)", False, set_status("zone.seller", "PRESENT")),
        ("disqualifier_INSUFFICIENT (zone.downtrend)", False, set_status("zone.downtrend", "INSUFFICIENT")),
        ("disqualifier_NA (zone.seller): NA must not become ABSENT", False, set_status("zone.seller", "NA")),
        ("disqualifier_NOT_MET (zone.seller): NOT_MET must not become ABSENT", False, set_status("zone.seller", "NOT_MET")),
        ("volume.below_PRESENT: genuinely mandatory volume disqualifier still blocks", False, set_status("volume.below", "PRESENT")),
        ("volume.below_downgraded_to_OBSERVATION", False, lambda o: (set_status("volume.below", "OBSERVED")(o), find(o, "volume.below").__setitem__("role", "OBSERVATION"))),
        ("mandatory_requirement_downgraded_to_OBSERVATION (pattern.fakey)", False, lambda o: (downgrade("pattern.fakey", "OBSERVATION")(o), find(o, "pattern.fakey").__setitem__("status", "NOT_OBSERVED"))),
        ("unknown_rule_id", False, lambda o: o["mandatory_rule_evaluation"].append({"rule_id": "zone.made_up", "role": "OBSERVATION", "status": "OBSERVED", "evidence_ids": ["MKT-OBS"], "basis": "m"})),
        ("invalid_vocabulary_status_for_role", False, set_status("zone.buyer", "ABSENT")),
        ("candidate_area_claimed_as_enter_basis", False, lambda o: o["zone_assessment"].__setitem__("stage", "CANDIDATE_AREA")),
        ("v1_qualified_without_retest_evidence", False, lambda o: o["zone_assessment"].__setitem__("retest_evidence_ids", [])),
        ("uncited_unknown_knowledge_unit", False, lambda o: o.update(supporting_knowledge_unit_ids=["MASTER.NOT-DELIVERED"], knowledge_citations=[{"unit_id": "MASTER.NOT-DELIVERED", "authority": "AA_ORIGINAL", "quote": "x"}])),
        ("blocking_disqualifying_condition", False, lambda o: o["disqualifying_conditions"].append({"code": "X", "severity": "BLOCKING", "detail": "x"})),
    ]
    out = []
    for name, must_pass, mut in cases:
        r = run(mut)
        out.append({"mutation": name, "expected": "ENTER passes" if must_pass else "ENTER blocked", **r, "as_expected": (r["gated"] == "ENTER") == must_pass})
    return out


def main():
    raw_rows = [json.loads(l) for l in (PILOT / "TL_ISSUE_002_RAW_MODEL_RESPONSES.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    results = json.loads((PILOT / "TL_ISSUE_002_LIVE_PILOT_RESULTS.json").read_text(encoding="utf-8"))
    dataset = {c["case_id"]: c for c in json.loads(R.DATASET_PATH.read_text(encoding="utf-8"))["cases"]}
    rec = {c["case_id"]: c for c in results["cases"]}
    last = {}
    for r in raw_rows:
        last[r["case_id"]] = r                                  # the final-round response of each case
    cases_out, first_pass_fixture = [], None
    for cid in sorted(dataset):
        case = dataset[cid]
        frames, _ = R.load_case_frames(case["symbol"], int(case["cutoff_ms"]))
        obs = evaluate_v1_setup(case["symbol"], frames, int(case["cutoff_ms"]), ltf_frame=15)
        blinded = build_blinded_ai_payload(case["symbol"], frames, int(case["cutoff_ms"]), ltf_frame=15)
        row = last.get(cid)
        if row is None:
            continue
        body = row["raw_response_body"]
        parsed = parse_deepseek_response(body)
        obj = parsed.parsed_json or {}
        a1_dec, a1 = validate_and_gate_ai_response(body, blinded, obs)
        obj2 = copy.deepcopy(obj)
        obj2["contract_version"] = CONTRACT_V2
        a2_dec, a2 = validate_and_gate_ai_response(envelope(obj2), blinded, obs, require_role_aware=True, host_verified_absence=True)
        entry = {"case_id": cid, "symbol": case["symbol"], "reference_decision": case["reference_decision"], "stratum": case["stratum"],
                 "original_output_sha256": sha(body.encode("utf-8")),
                 "pilot_recorded": {"raw": rec[cid]["raw_ai_decision"], "gated": rec[cid]["gated_decision"], "override_reason": rec[cid].get("override_reason")},
                 "A1_pilot_validator_reproduced": {"raw": a1.raw_decision, "gated": a1.gated_decision, "reproduces_pilot": a1.gated_decision == rec[cid]["gated_decision"] and a1.raw_decision == rec[cid]["raw_ai_decision"],
                                                   "failed_gates": [g for g, v in a1.entailment_gates.items() if v["verdict"] in ("overclaim", "contradicts")]},
                 "A2_corrected_validator_on_original_output": {"raw": a2.raw_decision, "gated": a2.gated_decision, "gate_overrode_ai": a2.gate_overrode_ai,
                                                               "failed_gates": [g for g, v in a2.entailment_gates.items() if v["verdict"] in ("overclaim", "contradicts")],
                                                               "errors": list(a2.errors)[:4],
                                                               "wrapper": "only a contract_version marker was added to the unmodified output; no status, role or evidence edited"}}
        if a1.raw_decision == "ENTER":
            entry["rejection_cause_items"] = classify_items(obj)
        if cid in FOCUS:
            fx, edits = host_edit_fixture(obj, blinded)
            b_dec, b = validate_and_gate_ai_response(envelope(fx), blinded, obs, require_role_aware=True, delivered_knowledge={})
            entry["B_corrected_format_fixture"] = {"label": "FIXTURE, not model performance", "gated": b_dec.decision, "gate_overrode_ai": b.gate_overrode_ai,
                                                   "failed_gates": [g for g, v in b.entailment_gates.items() if v["verdict"] in ("overclaim", "contradicts")],
                                                   "errors": list(b.errors)[:4], "edits": edits}
            if first_pass_fixture is None and b_dec.decision == "ENTER":
                first_pass_fixture = (fx, blinded, obs, cid)
        cases_out.append(entry)
    summary = {"cases_replayed": len(cases_out),
               "raw_ENTER": sum(c["A1_pilot_validator_reproduced"]["raw"] == "ENTER" for c in cases_out),
               "pilot_gated_ENTER": sum(c["A1_pilot_validator_reproduced"]["gated"] == "ENTER" for c in cases_out),
               "A2_corrected_gated_ENTER": sum(c["A2_corrected_validator_on_original_output"]["gated"] == "ENTER" for c in cases_out),
               "B_fixture_gated_ENTER_of_focus": sum(c.get("B_corrected_format_fixture", {}).get("gated") == "ENTER" for c in cases_out),
               "pilot_validator_reproduced_for_all_cases": all(c["A1_pilot_validator_reproduced"]["reproduces_pilot"] for c in cases_out),
               "non_ENTER_raw_decisions_unchanged_by_A2": all(c["A2_corrected_validator_on_original_output"]["gated"] == c["A1_pilot_validator_reproduced"]["gated"]
                                                                 for c in cases_out if c["A1_pilot_validator_reproduced"]["raw"] != "ENTER")}
    battery = mutation_battery(*first_pass_fixture[:3]) if first_pass_fixture else []
    out = {"schema": "tl_issue_003.offline_replay.v1", "baseline_run_id": RUN_ID, "baseline_artifact_dir": "artifacts/tl_issue_002_live_pilot (read only, unmodified)",
           "no_model_call": True, "cost_usd": 0.0,
           "notice": "A1/A2 re-validate recorded model outputs; B and C use labelled fixtures. None of this is live-model accuracy: do not read the B counts as model performance.",
           "summary": summary, "cases": cases_out,
           "mutation_battery_on_fixture": {"fixture_case": first_pass_fixture[3] if first_pass_fixture else None, "results": battery,
                                          "all_as_expected": all(b["as_expected"] for b in battery) if battery else False}}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(json.dumps(summary, indent=1))
    for c in cases_out:
        if c["case_id"] in FOCUS:
            print(c["case_id"], "A1", c["A1_pilot_validator_reproduced"]["gated"], "A2", c["A2_corrected_validator_on_original_output"]["gated"], c["A2_corrected_validator_on_original_output"]["errors"][:1],
                  "B", c["B_corrected_format_fixture"]["gated"], c["B_corrected_format_fixture"]["errors"][:1])
    print("battery all as expected:", out["mutation_battery_on_fixture"]["all_as_expected"], [b["mutation"] for b in battery if not b["as_expected"]])


if __name__ == "__main__":
    main()

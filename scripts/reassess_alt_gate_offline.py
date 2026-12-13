#!/usr/bin/env python3
"""Offline-only ERR-023 reassessment of the three frozen Sonnet submissions ($0.00, no model calls).

(A) original validator (reproduces the frozen gate result),
(B) strict contract v2 (frozen files lack contract_version/role -> fail by construction),
(C) engineer-interpreted diagnostic, NOT a lossless normalization: the frozen statuses have no single
    polarity (the same NOT_MET means "absent" in one case and "present" in another), so each DISQUALIFIER
    status is re-read from the model's own `basis`. No evidence, level, decision, or reasoning is changed.
Frozen submissions and the official FAILED gate verdict are never modified.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

REPO_ROOT = (Path.home() / "TradingLab_Master/01_Repository")
for p in (str(REPO_ROOT), str(REPO_ROOT / "runtime"), str(REPO_ROOT / "practice"), str(REPO_ROOT / "terminal")):
    if p not in sys.path:
        sys.path.insert(0, p)

from core.ai_decision_provider import CONTRACT_V2, build_blinded_ai_payload, rule_role, validate_and_gate_ai_response  # noqa: E402
from core.role_b_file_exchange import atomic_write_json  # noqa: E402
from scripts.run_alt_model_gate import build_cases  # noqa: E402

SUB = (Path.home() / "TradingLab_Data/role_b_pilot/role_b_workspace/submissions/alt_gate")
OUT = (Path.home() / "TradingLab_Data/role_b_pilot/owner_sealed_alt_gate/err023_offline_reassessment_r2.json")
PACKETS = (Path.home() / "TradingLab_Data/role_b_pilot/role_b_workspace/inputs/alt_gate")

# Auditable per-item vocabulary translations (rule -> new status), each tied to the model's own basis text.
TRANSLATIONS = {
    "ALT-DEV-1": {
        "zone.seller": ("ABSENT", "basis: entry not inside a seller zone; none inside buyer zone; R:R 2.857 >= 2"),
        "zone.downtrend": ("ABSENT", "basis: 'No blocking daily or 60m downtrend per verified observations (both up)'"),
        "volume.definition": ("NA", "observation; unchanged vocabulary"),
    },
    "ALT-DEV-2": {
        "zone.downtrend": ("PRESENT", "basis: daily and 60m are downtrending"),
    },
    "ALT-DEV-3": {
        "zone.prior_high": ("PRESENT", "basis: seller zone 101.5-101.65 contains the last close"),
    },
}


def run(obj, blinded, obs, **kw):
    env = json.dumps({"model": "m", "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(obj, ensure_ascii=False)}}]}, ensure_ascii=False)
    res, rep = validate_and_gate_ai_response(env, blinded, obs, **kw)
    return {
        "raw_decision": rep.raw_decision,
        "gated_decision": res.decision,
        "valid_schema": rep.valid_schema,
        "entailment": rep.entailment_overall,
        "errors": list(rep.errors),
    }


def main() -> int:
    rows = []
    for c in build_cases():
        cid = c["case_id"]
        blinded = build_blinded_ai_payload(cid, c["frames"], c["cutoff"], ltf_frame=15)
        raw = json.loads((SUB / f"{cid}_decision.json").read_text(encoding="utf-8"))
        # The rebuilt observations must equal what the model was actually shown.
        shown = json.loads((PACKETS / f"{cid}.json").read_text(encoding="utf-8"))["verified_observations"]
        rebuilt = {k: v for k, v in blinded.items() if k not in ("evidence_index", "methodology_knowledge")}
        if json.loads(json.dumps(rebuilt)) != shown:
            raise SystemExit(f"{cid}: rebuilt observations differ from the frozen packet")
        a = run(raw, blinded, c["obs"])
        b = run(raw, blinded, c["obs"], require_contract_v2=True)
        interp = copy.deepcopy(raw)
        interp["contract_version"] = CONTRACT_V2
        applied = []
        for it in interp["mandatory_rule_evaluation"]:
            rid = it["rule_id"]
            role = rule_role(rid)
            it["role"] = role
            tr = TRANSLATIONS[cid].get(rid)
            if tr:
                applied.append({"rule_id": rid, "role": role, "legacy": it["status"], "translated": tr[0], "justification": tr[1]})
                it["status"] = tr[0]
        d = run(interp, blinded, c["obs"], require_contract_v2=True)
        rows.append(
            {
                "case_id": cid,
                "expected": c["expected"],
                "A_original_validator": a,
                "B_strict_v2_on_frozen_file": b,
                "C_interpretive_v2": {**d, "translations_applied": applied},
                "legacy_status_roles": [
                    {"rule_id": it["rule_id"], "role": rule_role(it["rule_id"]), "legacy_status": it["status"]}
                    for it in raw["mandatory_rule_evaluation"]
                ],
            }
        )
    out = {
        "schema": "tradinglab.err023_offline_reassessment.v1",
        "classification": "OFFLINE_DIAGNOSTIC_ONLY_OFFICIAL_GATE_REMAINS_FAILED",
        "cases": rows,
    }
    atomic_write_json(OUT, out)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

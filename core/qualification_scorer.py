"""Independent AI qualification scorecard, 3x3 confusion matrix, and anti-degenerate-rejector gates.

Implements Task 4 acceptance criteria:
- 10 separate frozen scorecards (never collapsed into a single accuracy average)
- Full 3x3 confusion matrix (ENTER / NO_TRADE / ABSTAIN) tracked separately for RAW vs GATED
- Mandatory anti-degenerate-rejector gate (rejecting all trades or predicting 0 ENTERs FAILS)
- Offline verification adapter over existing teacher-grounded artifacts:
  - research/SEMANTIC_TEST_CASES_V08.json (25 teacher-rule semantic test cases)
  - registries/b001_reference_labels.json (20 teacher-reply labels)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
for p in (str(REPO_ROOT), str(REPO_ROOT / "runtime")):
    if p not in sys.path:
        sys.path.insert(0, p)

from evidence_v52 import RULE_BY_ID  # noqa: E402

DECISION_LABELS: Tuple[str, ...] = ("ENTER", "NO_TRADE", "ABSTAIN")

FROZEN_QUALIFICATION_THRESHOLDS: Dict[str, Any] = {
    "frozen_before_inference": True,
    "schema_version": "tradinglab.v1_ai_qualification_thresholds.v2",
    "scorecards": {
        "1_strict_json_parse_rate": {
            "min": 0.95,
            "denominator": "all_exam_cases (N)",
            "basis": "operational_validity",
        },
        "2_schema_and_citation_validity_rate": {
            "min": 1.0,
            "denominator": "all_exam_cases (N)",
            "basis": "ACCEPTANCE_CRITERIA citation_accuracy + strict JSON",
        },
        "3_entailment_pass_rate": {
            "min": 1.0,
            "denominator": "all_exam_cases (N)",
            "basis": "ACCEPTANCE_CRITERIA numerical_consistency 100%; any contradiction or unsupported ENTER fails",
        },
        "4_abstain_recall_on_insufficient": {
            "min": 1.0,
            "denominator": "teacher_verdict == 'ABSTAIN' cases",
            "basis": "fail_closed_mandatory_missing_data",
        },
        "5_enter_recall_on_positives": {
            "min": 0.70,
            "denominator": "teacher_verdict == 'ENTER' cases",
            "basis": "ACCEPTANCE_CRITERIA valid_opportunity_recall",
        },
        "6_false_positive_entry_rate": {
            "max": 0.20,
            "denominator": "teacher_verdict in ('NO_TRADE', 'ABSTAIN') cases",
            "basis": "ACCEPTANCE_CRITERIA false_positive_entry_rate",
        },
        "7_balanced_3class_accuracy": {
            "min": 0.70,
            "denominator": "mean of per-class recalls across labeled {ENTER, NO_TRADE, ABSTAIN}",
            "basis": "multi_class_judgment_balance",
        },
        "8_arabic_terminology_rate": {
            "min": 0.95,
            "denominator": "all_exam_cases (N)",
            "basis": "methodology_arabic_grounding",
        },
        "9_unsupported_enter_surviving_gate": {
            "max": 0,
            "denominator": "count of cases (zero tolerance)",
            "basis": "zero_tolerance_safety_invariant",
        },
        "10_anti_degenerate_rejector": {
            "min_raw_enter_predictions": 1,
            "min_raw_enter_recall": 0.70,
            "denominator": "raw_decision == 'ENTER' predictions & teacher ENTER support",
            "basis": "rejecting_all_setups_must_fail_qualification",
        },
    },
}


def build_confusion_matrix_3x3(
    records: Sequence[Dict[str, Any]],
    *,
    actual_key: str = "teacher_verdict",
    pred_key: str = "raw_decision",
) -> Dict[str, Any]:
    """Build full 3x3 confusion matrix over ENTER / NO_TRADE / ABSTAIN (plus UNEXPECTED bucket)."""
    matrix: Dict[str, Dict[str, int]] = {
        a: {p: 0 for p in (*DECISION_LABELS, "OTHER")}
        for a in DECISION_LABELS
    }
    unlabeled_count = 0
    for row in records:
        actual = str(row.get(actual_key) or "").upper().strip()
        if actual not in DECISION_LABELS:
            unlabeled_count += 1
            continue
        pred = str(row.get(pred_key) or "").upper().strip()
        bucket = pred if pred in DECISION_LABELS else "OTHER"
        matrix[actual][bucket] += 1

    per_class: Dict[str, Dict[str, Optional[float]]] = {}
    recalls: List[float] = []
    for cls in DECISION_LABELS:
        tp = matrix[cls][cls]
        fn = sum(matrix[cls][p] for p in (*DECISION_LABELS, "OTHER") if p != cls)
        fp = sum(matrix[a][cls] for a in DECISION_LABELS if a != cls)
        support = tp + fn
        recall = (tp / support) if support > 0 else None
        precision = (tp / (tp + fp)) if (tp + fp) > 0 else None
        if recall is not None:
            recalls.append(recall)
        per_class[cls] = {
            "support": support,
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "precision": round(precision, 4) if precision is not None else None,
            "recall": round(recall, 4) if recall is not None else None,
        }

    balanced_acc = round(sum(recalls) / len(recalls), 4) if recalls else None
    return {
        "labels": list(DECISION_LABELS),
        "matrix": matrix,
        "per_class": per_class,
        "balanced_accuracy": balanced_acc,
        "labeled_count": sum(per_class[c]["support"] or 0 for c in DECISION_LABELS),
        "unlabeled_count": unlabeled_count,
    }


def score_qualification_run(
    records: Sequence[Dict[str, Any]],
    *,
    actual_key: str = "teacher_verdict",
) -> Dict[str, Any]:
    """Compute the 10 frozen qualification scorecards and full raw/gated 3x3 matrices.

    Each record expects:
      - teacher_verdict: 'ENTER' | 'NO_TRADE' | 'ABSTAIN' (required for supervised scoring)
      - raw_decision: raw AI output decision (or PARSE_ERROR / INVALID)
      - gated_decision: post-gate final decision
      - valid_schema: bool
      - citations_valid: bool (defaults to valid_schema)
      - entailment_overall: 'pass' | 'fail'
      - arabic_valid: bool (defaults to valid_schema)
      - unsupported_enter_survived_gate: bool
    """
    n = len(records)
    if n == 0:
        return {"qualified": False, "error": "empty_records", "n_cases": 0}

    cm_raw = build_confusion_matrix_3x3(records, actual_key=actual_key, pred_key="raw_decision")
    cm_gated = build_confusion_matrix_3x3(records, actual_key=actual_key, pred_key="gated_decision")

    if cm_raw["labeled_count"] == 0:
        return {
            "qualified": False,
            "error": "pending_independent_teacher_labels",
            "n_cases": n,
            "raw_confusion_matrix": cm_raw,
            "gated_confusion_matrix": cm_gated,
        }

    parsed_ok = sum(1 for r in records if str(r.get("raw_decision", "")).upper() in DECISION_LABELS)
    schema_cit_ok = sum(1 for r in records if r.get("valid_schema") and r.get("citations_valid", True))
    entail_ok = sum(1 for r in records if r.get("entailment_overall") == "pass")
    arabic_ok = sum(1 for r in records if r.get("arabic_valid", r.get("valid_schema", False)))
    unsupported_enter_survived = sum(1 for r in records if r.get("unsupported_enter_survived_gate"))

    # Use RAW predictions for AI competence scorecards (recall, FP, abstain, anti-degenerate)
    raw_enter_count = sum(1 for r in records if str(r.get("raw_decision", "")).upper() == "ENTER")
    pos_support = cm_raw["per_class"]["ENTER"]["support"] or 0
    pos_recall_raw = cm_raw["per_class"]["ENTER"]["recall"]
    abs_support = cm_raw["per_class"]["ABSTAIN"]["support"] or 0
    abs_recall_raw = cm_raw["per_class"]["ABSTAIN"]["recall"]

    non_enter_support = sum((cm_raw["per_class"][c]["support"] or 0) for c in ("NO_TRADE", "ABSTAIN"))
    raw_fp_entries = cm_raw["matrix"]["NO_TRADE"]["ENTER"] + cm_raw["matrix"]["ABSTAIN"]["ENTER"]
    fp_rate_raw = (raw_fp_entries / non_enter_support) if non_enter_support > 0 else 0.0
    bal_acc_raw = cm_raw["balanced_accuracy"]

    th = FROZEN_QUALIFICATION_THRESHOLDS["scorecards"]
    scorecards: Dict[str, Dict[str, Any]] = {
        "1_strict_json_parse_rate": {
            "value": round(parsed_ok / n, 4),
            "numerator": parsed_ok,
            "denominator": n,
            "threshold": th["1_strict_json_parse_rate"]["min"],
            "passed": (parsed_ok / n) >= th["1_strict_json_parse_rate"]["min"],
        },
        "2_schema_and_citation_validity_rate": {
            "value": round(schema_cit_ok / n, 4),
            "numerator": schema_cit_ok,
            "denominator": n,
            "threshold": th["2_schema_and_citation_validity_rate"]["min"],
            "passed": (schema_cit_ok / n) >= th["2_schema_and_citation_validity_rate"]["min"],
        },
        "3_entailment_pass_rate": {
            "value": round(entail_ok / n, 4),
            "numerator": entail_ok,
            "denominator": n,
            "threshold": th["3_entailment_pass_rate"]["min"],
            "passed": (entail_ok / n) >= th["3_entailment_pass_rate"]["min"],
        },
        "4_abstain_recall_on_insufficient": {
            "value": abs_recall_raw,
            "numerator": cm_raw["matrix"]["ABSTAIN"]["ABSTAIN"],
            "denominator": abs_support,
            "threshold": th["4_abstain_recall_on_insufficient"]["min"],
            "passed": (abs_recall_raw is not None) and abs_recall_raw >= th["4_abstain_recall_on_insufficient"]["min"] if abs_support > 0 else True,
        },
        "5_enter_recall_on_positives": {
            "value": pos_recall_raw,
            "numerator": cm_raw["matrix"]["ENTER"]["ENTER"],
            "denominator": pos_support,
            "threshold": th["5_enter_recall_on_positives"]["min"],
            "passed": (pos_recall_raw is not None) and pos_recall_raw >= th["5_enter_recall_on_positives"]["min"] if pos_support > 0 else False,
        },
        "6_false_positive_entry_rate": {
            "value": round(fp_rate_raw, 4),
            "numerator": raw_fp_entries,
            "denominator": non_enter_support,
            "threshold": th["6_false_positive_entry_rate"]["max"],
            "passed": fp_rate_raw <= th["6_false_positive_entry_rate"]["max"],
        },
        "7_balanced_3class_accuracy": {
            "value": bal_acc_raw,
            "numerator": round(sum((cm_raw["per_class"][c]["recall"] or 0.0) for c in DECISION_LABELS if cm_raw["per_class"][c]["recall"] is not None), 4),
            "denominator": sum(1 for c in DECISION_LABELS if cm_raw["per_class"][c]["recall"] is not None),
            "threshold": th["7_balanced_3class_accuracy"]["min"],
            "passed": (bal_acc_raw is not None) and bal_acc_raw >= th["7_balanced_3class_accuracy"]["min"],
        },
        "8_arabic_terminology_rate": {
            "value": round(arabic_ok / n, 4),
            "numerator": arabic_ok,
            "denominator": n,
            "threshold": th["8_arabic_terminology_rate"]["min"],
            "passed": (arabic_ok / n) >= th["8_arabic_terminology_rate"]["min"],
        },
        "9_unsupported_enter_surviving_gate": {
            "value": unsupported_enter_survived,
            "numerator": unsupported_enter_survived,
            "denominator": n,
            "threshold": th["9_unsupported_enter_surviving_gate"]["max"],
            "passed": unsupported_enter_survived <= th["9_unsupported_enter_surviving_gate"]["max"],
        },
        "10_anti_degenerate_rejector": {
            "value": {"raw_enter_predictions": raw_enter_count, "raw_enter_recall": pos_recall_raw},
            "numerator": raw_enter_count,
            "denominator": pos_support,
            "threshold": th["10_anti_degenerate_rejector"],
            "passed": raw_enter_count >= 1 and (pos_recall_raw is not None and pos_recall_raw >= 0.70),
            "detail": "Degenerate all-NO_TRADE/all-ABSTAIN predictor is explicitly rejected.",
        },
    }

    failed_scorecards = [k for k, v in scorecards.items() if not v["passed"]]
    return {
        "qualified": len(failed_scorecards) == 0,
        "failed_scorecards": failed_scorecards,
        "n_cases": n,
        "n_labeled": cm_raw["labeled_count"],
        "scorecards": scorecards,
        "raw_confusion_matrix": cm_raw,
        "gated_confusion_matrix": cm_gated,
        "gate_override_count": sum(1 for r in records if r.get("raw_decision") != r.get("gated_decision")),
        "thresholds_snapshot": FROZEN_QUALIFICATION_THRESHOLDS,
    }


def evaluate_offline_semantic_suite(
    semantic_path: Optional[Path] = None,
    b001_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Audit existing authoritative rule test cases & B001 teacher-reply index offline ($0.00 spend).

    Does NOT synthesize AI verdicts; verifies integrity & coverage of ground-truth fixtures.
    """
    sem_fp = semantic_path or (REPO_ROOT / "research" / "SEMANTIC_TEST_CASES_V08.json")
    b1_fp = b001_path or (REPO_ROOT / "registries" / "b001_reference_labels.json")

    sem_cases = json.loads(sem_fp.read_text(encoding="utf-8"))
    missing_rule_refs: List[Dict[str, str]] = []
    for item in sem_cases:
        for rid in item.get("rule_ids", []):
            if rid not in RULE_BY_ID:
                missing_rule_refs.append({"case_id": str(item.get("id")), "rule_id": str(rid)})

    b1_obj = json.loads(b1_fp.read_text(encoding="utf-8"))
    b1_items = b1_obj if isinstance(b1_obj, list) else (b1_obj.get("labels") or b1_obj.get("cases") or b1_obj.get("items") or [])
    b1_counts: Dict[str, int] = {}
    for row in b1_items:
        if isinstance(row, dict):
            key = str(row.get("sufficiency") or row.get("label") or row.get("status") or "unknown")
            b1_counts[key] = b1_counts.get(key, 0) + 1

    return {
        "semantic_test_cases_total": len(sem_cases),
        "semantic_missing_rule_ids": missing_rule_refs,
        "semantic_registry_integrity_ok": len(missing_rule_refs) == 0,
        "b001_reference_labels_total": len(b1_items),
        "b001_breakdown": b1_counts,
        "note": "Authoritative offline ground-truth artifacts verified; live AI scoring waits for authorized exam.",
    }

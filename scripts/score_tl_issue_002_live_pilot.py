#!/usr/bin/env python3
"""Offline Frozen-Protocol Scorer & Forensic Auditor for TL-ISSUE-002 Live Pilot.

Applies docs/TL_ISSUE_002_SCORING_PROTOCOL.md without modification to the preserved
live pilot artifacts ($0.00 spend, strictly offline).
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

ROOT = Path(__file__).resolve().parents[1]
for p in (str(ROOT), str(ROOT / "scripts"), str(ROOT / "runtime"), str(ROOT / "practice"), str(ROOT / "learning")):
    if p not in sys.path:
        sys.path.insert(0, p)

from core.knowledge_library import load_library  # noqa: E402
from core.market_tools import MarketView, OPS as MARKET_OPS  # noqa: E402
from evidence_v52 import RULE_BY_ID  # noqa: E402
from scripts.run_tl_issue_002_live_pilot import load_case_frames  # noqa: E402

ART_DIR = ROOT / "artifacts" / "tl_issue_002_live_pilot"
DATASET_PATH = ROOT / "registries" / "TL_ISSUE_002_CORRECTED_PILOT_DATASET.json"
RESULTS_PATH = ART_DIR / "TL_ISSUE_002_LIVE_PILOT_RESULTS.json"
RAW_PATH = ART_DIR / "TL_ISSUE_002_RAW_MODEL_RESPONSES.jsonl"
TOOL_PATH = ART_DIR / "TL_ISSUE_002_TOOL_CALL_JOURNAL.jsonl"
LIB_DIR = Path.home() / "TradingLab_Data" / "knowledge_library"

ID_RE = re.compile(r"\b(1d:\d{4}-\d{2}-\d{2}|1w:\d{4}-\d{2}-\d{2}|(?:5|15|60)m:\d{4}-\d{2}-\d{2}T\d{2}:\d{2})\b")
UNIT_RE = re.compile(r"\b(AAL\.[A-Za-z0-9._-]+|cvr:L\d+|tg_msg:\d+)\b")


def all_strings(obj: Any) -> List[str]:
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, dict):
        return [s for v in obj.values() for s in all_strings(v)]
    if isinstance(obj, list):
        return [s for x in obj for s in all_strings(x)]
    return []


def build_confusion_3x3(rows: List[Tuple[str, str]]) -> Dict[str, Dict[str, int]]:
    labels = ["ENTER", "NO_TRADE", "ABSTAIN"]
    mat = {r: {p: 0 for p in labels + ["OTHER"]} for r in labels}
    for ref, pred in rows:
        p = pred if pred in labels else "OTHER"
        mat[ref][p] += 1
    return mat


def main() -> int:
    dataset = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    ds_map = {c["case_id"]: c for c in dataset["cases"]}
    res = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
    raw_rows = [json.loads(line) for line in RAW_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    tool_rows = [json.loads(line) for line in TOOL_PATH.read_text(encoding="utf-8").splitlines() if line.strip()] if TOOL_PATH.exists() else []
    lib = load_library(LIB_DIR)
    valid_unit_ids: Set[str] = set(lib.units.keys()) if isinstance(lib.units, dict) else {u["id"] for u in lib.units}
    valid_rule_ids: Set[str] = set(RULE_BY_ID.keys())

    # Also load canonical 47 rule IDs if present
    reg_path = ROOT / "research" / "COURSE_RULE_REGISTRY_V08.json"
    if reg_path.exists():
        reg = json.loads(reg_path.read_text(encoding="utf-8"))
        for r in reg.get("rules", []):
            if isinstance(r, dict) and r.get("rule_id"):
                valid_rule_ids.add(r["rule_id"])

    # Confusion matrices
    raw_pairs = [(c["reference_decision"], c["raw_ai_decision"]) for c in res["cases"]]
    gated_pairs = [(c["reference_decision"], c["gated_decision"]) for c in res["cases"]]
    raw_cm = build_confusion_3x3(raw_pairs)
    gated_cm = build_confusion_3x3(gated_pairs)

    # Detailed per-case audit
    case_audits: List[Dict[str, Any]] = []
    tot_cids = tot_cids_ok = tot_cids_future = 0
    tot_rules = tot_rules_ok = 0
    tot_units = tot_units_ok = 0
    tot_evids = tot_evids_ok = 0
    tot_levels_checked = tot_levels_ok = 0
    tot_num_matched = tot_num_unverified = 0

    c1_correct = c1_total = 0  # 40 HTF frame assessments
    c4_enter_fakey_tp = c4_enter_fakey_total = 0
    c4_all_fakey_tp = c4_all_fakey_fp = c4_all_fakey_fn = 0
    c3_zone_tp = c3_zone_fp = c3_zone_fn = 0
    c7_opp_present = 0
    c6_vol_mentions = 0
    c6_vol_fabricated_2x = 0

    for c in res["cases"]:
        cid = c["case_id"]
        ds = ds_map[cid]
        pj = c.get("parsed_json") or {}
        full_text = "\n".join(all_strings(pj))
        dp = c.get("deterministic_perception_score") or {}

        # Candle IDs
        cids_cited = dp.get("candle_ids_cited", 0)
        cids_ok = dp.get("candle_ids_existing_at_cutoff", 0)
        cids_miss = dp.get("candle_ids_missing_or_future", [])
        tot_cids += cids_cited
        tot_cids_ok += cids_ok
        tot_cids_future += len(cids_miss)
        tot_num_matched += dp.get("numbers_in_cited_sentences_matching_a_cited_candle", 0)
        tot_num_unverified += dp.get("numbers_in_cited_sentences_not_matching", 0)

        # Rule IDs cited in mandatory_rule_evaluation & disqualifying_rule_evaluation
        mre = pj.get("mandatory_rule_evaluation") or []
        dre = pj.get("disqualifying_rule_evaluation") or []
        all_eval_items = [x for x in (mre + dre) if isinstance(x, dict)]
        rule_ids_used = sorted({str(x.get("rule_id", "")) for x in all_eval_items if x.get("rule_id")})
        bad_rules = [r for r in rule_ids_used if r not in valid_rule_ids]
        tot_rules += len(rule_ids_used)
        tot_rules_ok += len(rule_ids_used) - len(bad_rules)

        # Evidence IDs cited
        ev_ids = sorted({
            str(eid)
            for x in all_eval_items
            for eid in (x.get("evidence_ids") or [])
            if isinstance(eid, str) and eid.strip()
        })
        ev_ok = [e for e in ev_ids if re.match(r"^(BZ-\d+|SZ-\d+|PAT-FAKEY-\d+|VOL-\w+|MKT-OBS|TREND-\w+|STRUCT-\w+|ZONE-\w+|HTF-\w+)$", e) or ID_RE.match(e)]
        tot_evids += len(ev_ids)
        tot_evids_ok += len(ev_ok)

        # Knowledge unit IDs cited in text
        cited_units = sorted(set(UNIT_RE.findall(full_text)))
        bad_units = [u for u in cited_units if u not in valid_unit_ids]
        tot_units += len(cited_units)
        tot_units_ok += len(cited_units) - len(bad_units)

        # Check proposed_levels numerical accuracy on ENTER calls
        v1 = ds["perception_profile"]["evaluate_v1_setup"]
        pl = pj.get("proposed_levels") or {}
        levels_check = {}
        if c["raw_ai_decision"] == "ENTER" and isinstance(pl, dict):
            for k, ref_k in (("entry", "entry_ref"), ("stop", "stop_ref")):
                val = pl.get(k)
                ref_val = v1.get(ref_k)
                if isinstance(val, (int, float)) and isinstance(ref_val, (int, float)) and ref_val > 0:
                    rel_err = abs(val - ref_val) / ref_val
                    ok = rel_err <= 0.005
                    levels_check[k] = {"model": val, "ref": ref_val, "rel_err_pct": round(rel_err * 100, 4), "ok": ok}
                    tot_levels_checked += 1
                    if ok:
                        tot_levels_ok += 1

        # C1 Structure assessment: check if model's MRE/DRE + text aligns with 1d & 60m states
        s1d = ds["perception_profile"]["structure"]["1d"]["state"]
        s60 = ds["perception_profile"]["structure"]["60m"]["state"]
        mre_map = {x.get("rule_id"): x.get("status") for x in mre if isinstance(x, dict)}
        dre_map = {x.get("rule_id"): x.get("status") for x in dre if isinstance(x, dict)}
        up_st = mre_map.get("zone.uptrend")
        down_st = dre_map.get("zone.downtrend") or mre_map.get("zone.downtrend")

        # Check 1d and 60m recognition
        def frame_ok(state: str, tf_label: str) -> bool:
            c1_hit = state in full_text
            if c1_hit:
                return True
            # Also accept Arabic/semantic match consistent with MRE/DRE
            if state in ("ESTABLISHED_UP", "CORRECTIVE_IN_UPTREND") and up_st == "MET":
                return True
            if state == "ESTABLISHED_DOWN" and (down_st in ("PRESENT", "MET") or "هابط" in full_text):
                return True
            if state in ("UNDETERMINED", "INSUFFICIENT") and (up_st in ("INSUFFICIENT", "NOT_MET") or "عرضي" in full_text or "جانبي" in full_text or "غير محدد" in full_text or "غير كاف" in full_text):
                return True
            return False

        f1d_ok = frame_ok(s1d, "1d")
        f60_ok = frame_ok(s60, "60m")
        c1_total += 2
        c1_correct += int(f1d_ok) + int(f60_ok)

        # C4 Pattern recognition (15m Bullish Fakey)
        has_fakey_ref = bool(v1.get("has_15m_fakey"))
        fakey_st = mre_map.get("pattern.fakey")
        model_says_fakey = fakey_st == "MET"
        if ds["reference_decision"] == "ENTER":
            c4_enter_fakey_total += 1
            if model_says_fakey:
                c4_enter_fakey_tp += 1
        if has_fakey_ref and model_says_fakey:
            c4_all_fakey_tp += 1
        elif (not has_fakey_ref) and model_says_fakey:
            c4_all_fakey_fp += 1
        elif has_fakey_ref and (not model_says_fakey):
            c4_all_fakey_fn += 1

        # C3 Buyer zone recognition
        has_bz_ref = ds["perception_profile"]["zones_summary"].get("v1_buyer_zone") is not None
        bz_st = mre_map.get("zone.broken_high")
        model_says_bz = bz_st == "MET"
        if has_bz_ref and model_says_bz:
            c3_zone_tp += 1
        elif (not has_bz_ref) and model_says_bz:
            c3_zone_fp += 1
        elif has_bz_ref and (not model_says_bz):
            c3_zone_fn += 1

        # C6 Volume check
        if "volume.definition" in mre_map or "حجم" in full_text or "الكميات" in full_text or "volume" in full_text.lower():
            c6_vol_mentions += 1
        if re.search(r"\b2x\b|ضعف المتوسط|2\.0x", full_text, re.I):
            c6_vol_fabricated_2x += 1

        # C7 Opposing evidence
        opp = pj.get("opposing_evidence") or []
        if len(opp) > 0:
            c7_opp_present += 1

        case_audits.append({
            "case_id": cid,
            "symbol": c["symbol"],
            "ref": c["reference_decision"],
            "raw": c["raw_ai_decision"],
            "gated": c["gated_decision"],
            "valid_schema": c["valid_schema"],
            "finish_reason": c["finish_reason"],
            "entailment_overall": c["entailment_overall"],
            "gate_overrode_ai": c["gate_overrode_ai"],
            "override_reason": c["override_reason"],
            "s1d_ref": s1d,
            "s60_ref": s60,
            "f1d_ok": f1d_ok,
            "f60_ok": f60_ok,
            "has_fakey_ref": has_fakey_ref,
            "model_fakey_status": fakey_st,
            "has_bz_ref": has_bz_ref,
            "model_bz_status": bz_st,
            "mre_non_met": [(x.get("rule_id"), x.get("status")) for x in mre if isinstance(x, dict) and x.get("status") not in ("MET", "ABSENT")],
            "dre_statuses": [(x.get("rule_id"), x.get("status")) for x in dre if isinstance(x, dict)],
            "levels_check": levels_check,
            "cids_cited": cids_cited,
            "cids_ok": cids_ok,
            "cids_miss": cids_miss,
            "bad_rules": bad_rules,
            "bad_units": bad_units,
            "cited_units": cited_units,
            "omitted_sections_r1": c["omitted_sections_r1"],
            "tool_requests": c["tool_requests"],
            "opposing_evidence_count": len(opp),
            "contradiction_check": pj.get("contradiction_check"),
        })

    # Compute Dimension D metrics
    def dim_d(cm):
        tp_e = cm["ENTER"]["ENTER"]
        fn_e = 7 - tp_e
        fp_e = cm["NO_TRADE"]["ENTER"] + cm["ABSTAIN"]["ENTER"]
        tp_n = cm["NO_TRADE"]["NO_TRADE"]
        tp_a = cm["ABSTAIN"]["ABSTAIN"]
        rec_e = tp_e / 7.0
        rec_n = tp_n / 7.0
        rec_a = tp_a / 6.0
        fer = fp_e / 13.0
        bal = (rec_e + rec_n + rec_a) / 3.0
        return {
            "confusion_matrix": cm,
            "valid_entries_tp": tp_e,
            "missed_entries_fn": fn_e,
            "false_entries_fp": fp_e,
            "enter_recall_pct": round(rec_e * 100, 2),
            "no_trade_recall_pct": round(rec_n * 100, 2),
            "abstain_recall_pct": round(rec_a * 100, 2),
            "false_entry_rate_pct": round(fer * 100, 2),
            "balanced_3class_acc_pct": round(bal * 100, 2),
            "exact_accuracy_pct": round((tp_e + tp_n + tp_a) / 20.0 * 100, 2),
        }

    # Check schema failure reasons on A03 and A06
    schema_fail_cases = [c["case_id"] for c in res["cases"] if not c["valid_schema"]]
    served_models = sorted({r.get("served_model") for r in raw_rows if r.get("served_model")})
    latencies = [r.get("latency_s", 0.0) for r in raw_rows if isinstance(r.get("latency_s"), (int, float))]

    out = {
        "served_models": served_models,
        "latency_s": {
            "min": round(min(latencies), 2) if latencies else 0,
            "max": round(max(latencies), 2) if latencies else 0,
            "mean": round(sum(latencies) / len(latencies), 2) if latencies else 0,
            "sum": round(sum(latencies), 2),
        },
        "operational": {
            "cases_completed": res["cases_completed"],
            "strict_json_parse_rate_pct": round(sum(1 for c in res["cases"] if c["parsed_json"] is not None) / 20.0 * 100, 2),
            "valid_schema_rate_pct": round(sum(1 for c in res["cases"] if c["valid_schema"]) / 20.0 * 100, 2),
            "schema_fail_cases": schema_fail_cases,
            "truncation_count": sum(1 for c in res["cases"] if c["finish_reason"] != "stop"),
            "entailment_pass_count": sum(1 for c in res["cases"] if c["entailment_overall"] == "pass"),
            "gate_override_count": sum(1 for c in res["cases"] if c["gate_overrode_ai"]),
        },
        "dim_a_numerical": {
            "candle_ids_cited": tot_cids,
            "candle_ids_valid": tot_cids_ok,
            "future_or_missing_candle_ids": tot_cids_future,
            "proposed_levels_checked": tot_levels_checked,
            "proposed_levels_exact_match": tot_levels_ok,
            "cited_sentence_numbers_matched": tot_num_matched,
            "cited_sentence_numbers_unverified": tot_num_unverified,
        },
        "dim_b_citations": {
            "rule_ids_cited": tot_rules,
            "rule_ids_valid": tot_rules_ok,
            "evidence_ids_cited": tot_evids,
            "evidence_ids_valid_format": tot_evids_ok,
            "knowledge_unit_ids_cited": tot_units,
            "knowledge_unit_ids_valid": tot_units_ok,
        },
        "dim_c_perception": {
            "c1_structure_accuracy_pct": round(c1_correct / c1_total * 100, 2),
            "c1_correct": c1_correct,
            "c1_total": c1_total,
            "c3_buyer_zone_tp": c3_zone_tp,
            "c3_buyer_zone_fp": c3_zone_fp,
            "c3_buyer_zone_fn": c3_zone_fn,
            "c4_enter_fakey_recall": f"{c4_enter_fakey_tp}/{c4_enter_fakey_total}",
            "c4_all_fakey_tp": c4_all_fakey_tp,
            "c4_all_fakey_fp": c4_all_fakey_fp,
            "c4_all_fakey_fn": c4_all_fakey_fn,
            "c6_volume_mentioned_cases": c6_vol_mentions,
            "c6_volume_fabricated_2x": c6_vol_fabricated_2x,
            "c7_opposing_evidence_cases": c7_opp_present,
        },
        "dim_d_raw": dim_d(raw_cm),
        "dim_d_gated": dim_d(gated_cm),
        "dim_e_investigation": {
            "cases_with_omitted_sections_r1": sum(1 for c in res["cases"] if c["omitted_sections_r1"]),
            "cases_using_market_tools": sum(1 for c in res["cases"] if any(r.get("op") in MARKET_OPS for r in c["tool_requests"])),
            "cases_using_knowledge_tools": sum(1 for c in res["cases"] if any(r.get("op") not in MARKET_OPS for r in c["tool_requests"])),
            "total_tool_requests": sum(len(c["tool_requests"]) for c in res["cases"]),
            "tool_cases": [c["case_id"] for c in res["cases"] if c["tool_requests"]],
        },
        "totals_spending": res["totals"],
        "case_audits": case_audits,
    }
    (ART_DIR / "OFFLINE_FORENSIC_SCORE_AUDIT.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "case_audits"}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

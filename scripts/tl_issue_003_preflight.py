"""TL-ISSUE-003 offline preflight ($0.00, no network, no model call, no key read).
1. token audit: the exact round-1 request of each frozen pilot case under v3_role_aware (same packing code as the live runner);
2. budget preflight: exact worst-case reservation through the real BudgetReservationLedger in a temp dir, plus replay and ceiling checks;
3. runner dry run: the live runner executed end to end against a canned in-process responder (HTTP, key and socket stubbed).
Writes artifacts/tl_issue_003/TL_ISSUE_003_TOKEN_AUDIT.json and TL_ISSUE_003_BUDGET_PREFLIGHT.json."""
from __future__ import annotations

import hashlib
import json
import math
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "runtime"), str(ROOT / "practice")]
import run_tl_issue_003_live_validation as R  # noqa: E402
from core.ai_decision_provider import BudgetReservationLedger, InferenceAuthorizationError, estimate_tokens, format_ai_output_contract_v3  # noqa: E402
from core.ai_decision_provider import build_ai_prompt as legacy_prompt  # noqa: E402
from core.knowledge_library import load_library  # noqa: E402

OUT = ROOT / "artifacts" / "tl_issue_003"
BASE = ROOT / "artifacts" / "tl_issue_002_live_pilot"
BOUND, MAX_OUT, CAP, MAX_CALLS = R.PERCEPTION_INPUT_BOUND, R.MAX_OUTPUT_TOKENS, R.CAP_USD, R.MAX_TOTAL_PAID_CALLS
PRICING = R.PRICING_PEAK
MANDATORY_FACT_SOURCES = {"zone.broken_high": "host buyer zone: kind, broken_at, departed_at, htf_retested (blinded payload)", "pattern.fakey": "blinded completed_pattern",
                          "method.stop": "blinded completed_pattern observed_low and entry/stop levels", "zone.downtrend": "host structural trend (D-116) and blinded htf_structure",
                          "zone.seller": "blinded opposing_facts and seller_zones"}


def sha(p) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def build_rows():
    cases = json.loads(R.DATASET_PATH.read_text(encoding="utf-8"))["cases"]
    base = {c["case_id"]: c for c in json.loads((BASE / "TL_ISSUE_002_LIVE_PILOT_RESULTS.json").read_text(encoding="utf-8"))["cases"]}
    lib = load_library(R.LIB_DIR)
    ct = estimate_tokens(format_ai_output_contract_v3())
    rows, packets = [], []
    for case in cases:
        p = R.build_initial_case_packet(case, lib)
        packets.append(p)
        bl, cid = p["blinded"], case["case_id"]
        prompt = p["full_r1_prompt"]
        loop_over = int(estimate_tokens(R.KNOWLEDGE_PROTOCOL.replace("{maxreq}", str(p["tools"].max_req)) + R.protocol_text(p["tools"].max_req)))
        mark = prompt.find("PERCEPTION_JSON")
        perc_tok = estimate_tokens(prompt[mark:]) - loop_over if mark >= 0 else 0
        kn_tok = sum(estimate_tokens(u["text"]) for u in p["delivered_units"].values())
        full = p["est_full_r1_tokens"]
        b = base[cid]
        bk, bo = set(b.get("knowledge_units_delivered_r1") or []), set(b.get("omitted_sections_r1") or [])
        r1_cost = full / 1e6 * PRICING["input_cache_miss"] + MAX_OUT / 1e6 * PRICING["output"]
        r2_cost = BOUND / 1e6 * PRICING["input_cache_miss"] + MAX_OUT / 1e6 * PRICING["output"]
        rows.append({"case_id": cid, "symbol": case["symbol"], "reference_decision": case["reference_decision"],
                     "r1_total_input_tokens": full, "r1_prompt_without_tool_protocol": p["est_base_tokens"],
                     "v1_prompt_with_v3_contract_no_knowledge_no_perception": estimate_tokens(R.build_ai_prompt(bl)),
                     "v1_prompt_legacy_contract_no_knowledge_no_perception": estimate_tokens(legacy_prompt(bl)),
                     "output_contract_tokens_v3": ct, "knowledge_tokens_unit_text": kn_tok, "knowledge_units_delivered": p["knowledge_units_delivered"],
                     "perception_tokens_approx": perc_tok, "perception_sections_delivered": p["perception_included"], "perception_sections_omitted": p["perception_omitted"],
                     "tool_protocol_overhead_tokens": loop_over, "remaining_capacity_r1_tokens": BOUND - full, "r1_within_31000": full <= BOUND,
                     "r1_worst_case_reservation_usd": round(r1_cost, 6), "r2_worst_case_reservation_usd_at_bound": round(r2_cost, 6),
                     "baseline": {"knowledge_units_delivered": sorted(bk), "omitted_sections": sorted(bo), "est_r1_tokens": next((r["estimated_input_tokens"] for r in [] ), None)},
                     "knowledge_units_lost_vs_baseline": sorted(bk - set(p["knowledge_units_delivered"])),
                     "knowledge_units_gained_vs_baseline": sorted(set(p["knowledge_units_delivered"]) - bk),
                     "perception_newly_omitted_vs_baseline": sorted(set(p["perception_omitted"]) - bo),
                     "perception_newly_delivered_vs_baseline": sorted(bo - set(p["perception_omitted"]))})
    return rows, packets


def calibration():
    rows = [json.loads(l) for l in (BASE / "TL_ISSUE_002_RAW_MODEL_RESPONSES.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    rat = [r["usage"]["prompt_tokens"] / r["estimated_input_tokens"] for r in rows if r.get("usage") and r.get("estimated_input_tokens")]
    big = [r["usage"]["prompt_tokens"] / r["estimated_input_tokens"] for r in rows if r.get("usage") and r.get("estimated_input_tokens", 0) > 25000]
    over = [(r["case_id"], r["round"], r["estimated_input_tokens"]) for r in rows if r.get("estimated_input_tokens", 0) > BOUND]
    return {"baseline_calls": len(rat), "billed_over_estimated_all": [round(min(rat), 3), round(sum(rat) / len(rat), 3), round(max(rat), 3)],
            "billed_over_estimated_large_requests": [round(min(big), 3), round(sum(big) / len(big), 3), round(max(big), 3)],
            "baseline_requests_over_31000_by_estimator": over, "baseline_actual_cost_usd": 0.25004, "baseline_reserved_usd_sum": 0.295651}


def reservation_simulation(rows):
    """Exact worst case through the real ledger: 20 round-1 calls at their exact estimates, 20 round-2 calls at the 31,000 bound, all at max output."""
    with tempfile.TemporaryDirectory() as td:
        led = BudgetReservationLedger(Path(td) / "ledger.json")
        led.bind_authorization(authorization_id="TL-ISSUE-003-SIMULATION", max_budget_usd=CAP, max_requests=MAX_CALLS)
        total, n = 0.0, 0
        for r in rows:
            for rnd, est in ((1, r["r1_total_input_tokens"]), (2, BOUND)):
                rid, worst = led.reserve_call(authorization_id="TL-ISSUE-003-SIMULATION", case_key=f'{r["case_id"]}:R{rnd}', phase="scored_exam", estimated_input_tokens=math.ceil(est * R.PROVIDER_TOKEN_SAFETY),
                                              max_output_tokens=MAX_OUT, pricing=PRICING, max_budget_usd=CAP, max_requests=MAX_CALLS)
                total += worst
                n += 1
                led.settle_call(rid, usage={"prompt_tokens": math.ceil(est * R.PROVIDER_TOKEN_SAFETY), "completion_tokens": MAX_OUT, "total_tokens": est + MAX_OUT}, pricing=PRICING, success=True)
        errs = {}
        try:
            led.reserve_call(authorization_id="TL-ISSUE-003-SIMULATION", case_key="x:R3", phase="scored_exam", estimated_input_tokens=1, max_output_tokens=1, pricing=PRICING, max_budget_usd=CAP, max_requests=MAX_CALLS)
        except InferenceAuthorizationError as e:
            errs["41st_call_refused"] = str(e)[:120]
        led.close_authorization()
        try:
            led.bind_authorization(authorization_id="TL-ISSUE-003-SIMULATION", max_budget_usd=CAP, max_requests=MAX_CALLS)
        except InferenceAuthorizationError as e:
            errs["replay_of_consumed_id_refused"] = str(e)[:120]
        return round(total, 6), n, errs


def dry_run(rows, factor=1.0):
    """Run the live runner for real against canned responses: no socket, no key, no HTTP. Proves wiring, bound guard, citation delivered-set, output files."""
    import socket
    import contextlib
    from core.role_aware_fixtures import v3_from_legacy
    from core.test_ai_decision_provider import _valid_ai_payload
    calls = []

    def env(obj, pt):
        return json.dumps({"model": "deepseek-flash", "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(obj, ensure_ascii=False)}}],
                           "usage": {"prompt_tokens": pt, "completion_tokens": 50, "total_tokens": pt + 50, "prompt_cache_hit_tokens": 0, "prompt_cache_miss_tokens": pt}}, ensure_ascii=False)

    def fake_http(key, messages, timeout=120):
        calls.append([dict(m) for m in messages])   # snapshot: the runner appends to the live list after the call
        text = "\n".join(m["content"] for m in messages)
        if len(calls) == 1:
            return env({"knowledge_requests": [{"op": "search", "query": "فيكي باترن"}]}, int(estimate_tokens(text) * factor)), 0.0
        return env(v3_from_legacy(_valid_ai_payload("NO_TRADE")), int(estimate_tokens(text) * factor)), 0.0

    class _Sock:
        def __enter__(self): return self
        def __exit__(self, *a): return False

    old = (R._load_deepseek_key, R.call_deepseek_http, socket.create_connection)
    R._load_deepseek_key = lambda: "dry-run-not-a-key"
    R.call_deepseek_http = fake_http
    socket.create_connection = lambda *a, **k: _Sock()
    try:
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "run"
            with contextlib.redirect_stdout(open("/dev/null", "w")):
                rc = R.execute_live_pilot(out, "TL-ISSUE-003-DRYRUN-NOT-AUTHORIZED")
            res = json.loads((out / "TL_ISSUE_003_LIVE_VALIDATION_RESULTS.json").read_text(encoding="utf-8"))
            files = sorted(p.name for p in out.iterdir())
            mx = max(estimate_tokens("\n".join(m["content"] for m in c)) for c in calls)
            led = json.loads((out / "budget_ledger.json").read_text(encoding="utf-8"))
            return {"returncode": rc, "files": files, "calls_made": len(calls), "max_estimated_input_tokens_any_call": mx, "all_calls_within_31000": mx <= BOUND,
                    "cases_completed": len(res["cases"]), "halt_reason": res.get("halt_reason"), "authorization_closed": "TL-ISSUE-003-DRYRUN-NOT-AUTHORIZED" in led.get("consumed_authorization_ids", []),
                    "second_round_tool_result_fit": [json.loads(l).get("bound_fit") for l in (out / "TL_ISSUE_003_TOOL_CALL_JOURNAL.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()], "decisions": sorted({c["gated_decision"] for c in res["cases"]})}
    finally:
        R._load_deepseek_key, R.call_deepseek_http, socket.create_connection = old


def main():
    rows, packets = build_rows()
    cal = calibration()
    est_sum = sum(r["r1_total_input_tokens"] for r in rows)
    sim_total, sim_n, sim_errs = reservation_simulation(rows)
    scale = R.PROVIDER_TOKEN_SAFETY
    real_worst = sum(r["r1_total_input_tokens"] * scale / 1e6 * PRICING["input_cache_miss"] + MAX_OUT / 1e6 * PRICING["output"] for r in rows) + \
        len(rows) * (BOUND * scale / 1e6 * PRICING["input_cache_miss"] + MAX_OUT / 1e6 * PRICING["output"])
    audit = {"schema": "tl_issue_003.token_audit.v1", "contract": "v3_role_aware", "model": R.MODEL_ID, "no_network": True, "cost_usd": 0.0, "input_bound": BOUND,
             "estimator": "core.ai_decision_provider.estimate_tokens: host heuristic used by the ledger and the bound check; NOT the provider tokenizer (see calibration)",
             "calibration_vs_baseline_billed_tokens": cal, "output_contract_tokens_v3": rows[0]["output_contract_tokens_v3"], "cases": rows,
             "summary": {"cases": len(rows), "r1_tokens_min": min(r["r1_total_input_tokens"] for r in rows), "r1_tokens_max": max(r["r1_total_input_tokens"] for r in rows), "r1_tokens_sum": est_sum,
                         "all_r1_within_31000_by_estimator": all(r["r1_within_31000"] for r in rows),
                         "knowledge_displaced_vs_baseline_cases": [r["case_id"] for r in rows if r["knowledge_units_lost_vs_baseline"]],
                         "perception_newly_omitted_cases": {r["case_id"]: r["perception_newly_omitted_vs_baseline"] for r in rows if r["perception_newly_omitted_vs_baseline"]},
                         "cases_with_any_omitted_perception": {r["case_id"]: r["perception_sections_omitted"] for r in rows if r["perception_sections_omitted"]},
                         "mandatory_condition_fact_sources": MANDATORY_FACT_SOURCES}}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "TL_ISSUE_003_TOKEN_AUDIT.json").write_text(json.dumps(audit, ensure_ascii=False, indent=1))
    dr = dry_run(rows)
    dr_breach = dry_run(rows, 1.25)   # provider bills 25% above the estimator: the run must halt, not continue
    bud = {"schema": "tl_issue_003.budget_preflight.v1", "no_network": True, "cost_usd": 0.0, "proposed_cap_usd": CAP,
           "config": {"input_bound_tokens": BOUND, "max_output_tokens": MAX_OUT, "max_rounds_per_case": R.MAX_ROUNDS, "max_total_calls": MAX_CALLS, "model": R.MODEL_ID, "endpoint": R.ENDPOINT,
                      "thinking": "disabled", "response_format": "json_object", "pricing_usd_per_1m_ledger_peak_no_cache": PRICING, "tool_result_json_chars_cap": R.MAX_TOOL_RESULT_JSON_CHARS},
           "exact_max_reservation_usd": {"ledger_simulation_40_calls": sim_total, "calls_simulated": sim_n, "round1_20_calls": round(sum(r["r1_worst_case_reservation_usd"] for r in rows), 6),
                                         "round2_20_calls_at_31000_bound": round(sum(r["r2_worst_case_reservation_usd_at_bound"] for r in rows), 6), "within_cap": sim_total <= CAP, "headroom_usd": round(CAP - sim_total, 6)},
           "if_billed_tokens_exceed_estimator": {"scale_used": scale, "basis": "reservation safety factor PROVIDER_TOKEN_SAFETY (baseline max observed ratio 1.079): every call is RESERVED at est x factor before it is made; billed tokens above the reservation halt the run", "worst_case_actual_usd": round(real_worst, 6), "within_cap": real_worst <= CAP},
           "baseline_for_comparison": {"preflight_estimate_usd": 0.568028, "actual_spend_usd": 0.25004, "note": "the baseline estimate assumed 4,000 round-2 growth and ignored the model's own round-1 reply; this estimate assumes round 2 at the full 31,000 bound"},
           "expected_actual_spend_usd_if_like_baseline": "about 0.25 to 0.29 (two round-2 calls, ~2,000 output tokens per call); not a guarantee",
           "ledger_safeguards_verified": sim_errs, "authorization": {"consumed_pilot_id": R.CONSUMED_PILOT_AUTH_ID, "reuse_refused_by_runner": True, "new_unique_owner_authorization_required": True,
                                                                       "required_id_pattern": "must contain 'TL-ISSUE-003' and differ from every consumed id", "ledger": "fresh budget_ledger.json in a new, empty output directory"},
           "runner_dry_run": dr, "runner_dry_run_underestimate_breach_factor_1.25": dr_breach, "provider_token_safety_factor": R.PROVIDER_TOKEN_SAFETY}
    (OUT / "TL_ISSUE_003_BUDGET_PREFLIGHT.json").write_text(json.dumps(bud, ensure_ascii=False, indent=1))
    print(json.dumps({"summary": audit["summary"]["all_r1_within_31000_by_estimator"], "r1_max": audit["summary"]["r1_tokens_max"], "calibration": cal["billed_over_estimated_large_requests"],
                      "reservation": bud["exact_max_reservation_usd"], "real_worst": bud["if_billed_tokens_exceed_estimator"], "safeguards": sim_errs, "dry_run": dr}, indent=1, ensure_ascii=False)[:3500])


if __name__ == "__main__":
    main()

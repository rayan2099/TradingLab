#!/usr/bin/env python3
"""Compact development validation for contract v2 + decision-turn guard (fresh synthetic cases).

PREPARE-ONLY by default: builds and stages 4 fresh development cases, seals the key outside the repo
and the Role B workspace, and prints a summary. No model is called.

`--run` is the future execution path. It refuses unless `--owner-authorization` is given, and even
then every decision goes through `DecisionTurnGuard` (deadline, fence, duplicate, snapshot) and
`validate_and_gate_ai_response(require_contract_v2=True)`. Nothing here can place a paper order or
issue a PTDP permit.

Fresh cases differ from the frozen ALT-DEV set: new symbols, dates and a price scale; the daily
reversal bar at the highs is rebuilt so it is not a bearish engulfing under any body definition
(keeps the unresolved ALT-DEV-1 question out of the ENTER label). Packets are in `independent`
mode: the host withholds derived conclusions (trend labels, pattern detection, zone retest status,
R:R, deterministic status); the model must read them from bars and charts. The host keeps the full
payload for validation.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any, Dict, Iterator, List

REPO_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(REPO_ROOT), str(REPO_ROOT / "runtime"), str(REPO_ROOT / "practice"), str(REPO_ROOT / "terminal"), str(REPO_ROOT / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import core.test_v1_integration as tvi  # noqa: E402
from core.ai_decision_provider import AI_OUTPUT_SCHEMA, build_blinded_ai_payload, format_ai_output_contract_v2  # noqa: E402
from core.decision_turn_guard import DecisionTurnGuard  # noqa: E402
from core.deterministic_engine import evaluate_v1_setup  # noqa: E402
from core.structural_trend import build_host_structural_facts  # noqa: E402
from core.role_b_file_exchange import atomic_write_json, validate_compact_packet_safety  # noqa: E402

RUN_NAME = "dev_v2"
REQUESTED_MODEL = "claude-sonnet-5-5-medium"  # unchanged; no model switching
# Claude Code harness (D-113): same model and effort, requested as two settings; distinct harness.
CLAUDE_CODE_MODEL = "claude-sonnet-5-5"
CLAUDE_CODE_EFFORT = "medium"
DEADLINE_S = 120.0
LIMITS = {"latency_s": DEADLINE_S, "tools": 12, "output_tokens": 4000, "new_input_tokens": 50000}
RULE_IDS = (
    "zone.broken_high", "zone.opposite", "zone.uptrend", "zone.downtrend", "zone.prior_high",
    "zone.seller", "pattern.fakey", "method.entry", "method.stop", "volume.definition",
)


def host_facts_for(case: Dict[str, Any]) -> Dict[str, Any]:
    """Host-only structural trend facts for validation (D-116). Never staged into a packet."""
    return build_host_structural_facts(case["frames"], case["cutoff"])


# Always offered, whether or not the host detected a pattern, so the list itself reveals nothing.
PATTERN_HANDLE = "PAT-FAKEY-1"

# (case_id, symbol, builder kwargs, start date, price scale, expected label, what it tests)
CASES = (
    ("DV2-1", "DVA", {}, date(2026, 9, 7), 0.47, "ENTER", "clean valid fakey; all requirements MET, disqualifiers ABSENT"),
    ("DV2-2", "DVB", {"near_seller_wall": True}, date(2026, 8, 3), 1.83, "NO_TRADE", "fakey complete but a seller zone obstructs: disqualifier PRESENT"),
    ("DV2-3", "DVC", {"stop_wide_pct": 4.2}, date(2026, 7, 6), 0.71, "NO_TRADE", "fakey complete but stop > 3%: requirement NOT_MET (the wider risk also puts the seller zone inside 2R)"),
    ("DV2-4", "DVD", None, date(2026, 9, 21), 1.29, "ABSTAIN", "insufficient HTF history"),
)


@contextlib.contextmanager
def _clean_scaled_builders(scale: float) -> Iterator[None]:
    """Rebuild the reversal day so it is not engulfing, then scale every bar once at construction.

    Patches the test-module names only inside this block; the builder code is not edited.
    """
    orig_uptrend, orig_csd = tvi._build_uptrend_daily_with_broken_high, tvi.CausalSymbolData

    def uptrend(n_days=18, start=date(2026, 6, 1)):
        days, dates = orig_uptrend(n_days, start)
        # idx 12 was (106.5, 106.8, 104.2, 104.8): open == prior close, close < prior open.
        # New bar opens below the prior close and closes above the prior open: red, not engulfing.
        if len(days) > 12:
            days[12] = tvi._daily_bar(dates[12], 106.3, 106.6, 104.9, 105.4)
        return days, dates

    def _scaled(rows):
        return [dict(r, **{k: round(float(r[k]) * scale, 4) for k in ("o", "h", "l", "c")}) for r in rows]

    def csd(symbol, ltf, b15, daily, *a, **k):
        sl = _scaled(ltf)
        return orig_csd(symbol, sl, sl if b15 is ltf else _scaled(b15), _scaled(daily), *a, **k)

    tvi._build_uptrend_daily_with_broken_high, tvi.CausalSymbolData = uptrend, csd
    try:
        yield
    finally:
        tvi._build_uptrend_daily_with_broken_high, tvi.CausalSymbolData = orig_uptrend, orig_csd


def has_htf_bearish_engulfing(daily: List[Dict[str, Any]], lookback: int = 8) -> bool:
    """Inclusive body test (open >= prior close and close <= prior open, both bodies non-zero)."""
    for p, b in zip(daily[-lookback - 1:-1], daily[-lookback:]):
        if p["c"] > p["o"] and b["c"] < b["o"] and b["o"] >= p["c"] and b["c"] <= p["o"]:
            return True
    return False


def build_cases() -> List[Dict[str, Any]]:
    cases = []
    for cid, sym, kwargs, start, scale, expected, purpose in CASES:
        with _clean_scaled_builders(scale):
            if kwargs is None:
                d = start
                b15 = tvi._full_15m_session(d, 100.0, 100.0)
                mkt = tvi.CausalSymbolData(sym, b15, b15, [tvi._daily_bar(d, 100, 101, 99, 100)], ltf_frame=15)
                cut = mkt.bars_15m[-1]["end"]
            else:
                mkt, cut = tvi._build_synthetic_fakey_market(sym, start=start, **kwargs)
        frames = mkt.causal_frames(cut)
        obs = evaluate_v1_setup(sym, frames, cut, ltf_frame=15)
        cases.append({
            "case_id": cid, "symbol": sym, "frames": frames, "cutoff": cut, "expected": expected,
            "purpose": purpose, "obs": obs, "scale": scale,
            "htf_bearish_engulfing_inclusive": has_htf_bearish_engulfing(frames.get(1440, [])),
        })
    return cases


def independent_view(blinded: Dict[str, Any]) -> Dict[str, Any]:
    """What the model sees: raw levels only. Derived conclusions stay host-side."""
    def lv(z):
        return {k: z[k] for k in ("evidence_id", "timeframe", "lo", "hi") if k in z}
    return {
        "symbol": blinded["symbol"],
        "cutoff_iso": blinded["cutoff_iso"],
        "ltf_frame": blinded.get("ltf_frame"),
        "data_counts": blinded["data_counts"],
        "candidate_levels": {
            "buyer_side": [lv(z) for z in blinded.get("buyer_zones", [])],
            "seller_side": [lv(z) for z in blinded.get("seller_zones", [])],
        },
        "citable_ids_meaning": {
            "BZ-*": "a candidate buyer-side price level (validity, breakout and retest are for you to judge)",
            "SZ-*": "a candidate seller-side price level (whether it obstructs this entry is for you to judge)",
            "MKT-OBS": "the raw bars and charts of this packet; cite it for trend and context conclusions you derive yourself",
            PATTERN_HANDLE: "cite only if YOU verify a completed bullish fakey on 15m from the bars",
        },
        "withheld_by_design": ["trend labels", "pivots", "zone kind, breakout and retest status", "pattern detection", "R:R", "deterministic status"],
    }


def citable_ids(blinded: Dict[str, Any]) -> List[str]:
    """Zone ids, MKT-OBS and the pattern handle. VOL-* ids exist only with a pattern, so they are not offered."""
    zones = [z["evidence_id"] for z in blinded.get("buyer_zones", []) + blinded.get("seller_zones", [])]
    return sorted(set(zones) | {"MKT-OBS", PATTERN_HANDLE})


def chart_names(cid: str, frames: Dict[int, Any]) -> List[str]:
    return [f"{cid.replace('-', '_')}_{'daily' if f == 1440 else str(f) + 'm'}.png" for f in (1440, 60, 15) if frames.get(f)]


def staged_from_disk(ctx, cases) -> Dict[str, Any]:
    """Rebuild host payloads for already staged packets and check the packets were not changed."""
    import hashlib  # noqa: PLC0415

    key = json.loads((ctx.pilot_root / f"owner_sealed_{RUN_NAME}" / "dev_key.json").read_text(encoding="utf-8"))
    staged = {}
    for c in cases:
        cid = c["case_id"]
        pkt = ctx.inputs_dir / RUN_NAME / f"{cid}.json"
        if hashlib.sha256(pkt.read_bytes()).hexdigest() != key[cid]["packet_sha256"]:
            raise SystemExit(f"Refusing --run: staged packet {pkt.name} changed since staging.")
        staged[cid] = {"blinded": build_blinded_ai_payload(cid, c["frames"], c["cutoff"], ltf_frame=15),
                       "charts": chart_names(cid, c["frames"])}
    return staged


def stage(ctx, cases) -> Dict[str, Any]:
    from render import render as render_chart_png  # noqa: PLC0415
    from datetime import datetime, timezone  # noqa: PLC0415
    from core.role_b_isolation import lock_inputs_readonly, unlock_inputs_for_staging  # noqa: PLC0415

    rules = json.loads((REPO_ROOT / "research/COURSE_RULE_REGISTRY_V08.json").read_text(encoding="utf-8"))
    rmap = {str(r["id"]): r for r in rules.get("rules", []) if isinstance(r, dict) and r.get("id")}
    digest = [{k: rmap[i].get(k) for k in ("id", "term", "condition", "qualification")} for i in RULE_IDS if i in rmap]
    compact = (REPO_ROOT / "docs/COMPACT_V1_KNOWLEDGE.md").read_text(encoding="utf-8")
    in_dir = ctx.inputs_dir / RUN_NAME
    if in_dir.exists():
        raise SystemExit(f"Refusing to restage: {in_dir} exists (staged packets are never overwritten).")
    ctx.inputs_dir.chmod(0o755)
    in_dir.mkdir(parents=True)
    (ctx.submissions_dir / RUN_NAME).mkdir(parents=True, exist_ok=True)
    staged = {}
    for c in cases:
        cid = c["case_id"]
        blinded = build_blinded_ai_payload(cid, c["frames"], c["cutoff"], ltf_frame=15)
        names = []
        for frame in (1440, 60, 15):
            rows = []
            for b in c["frames"].get(frame, [])[-60:]:
                item = {k: float(b[k]) for k in ("o", "h", "l", "c", "v")}
                if frame == 1440:
                    item["d"] = b["et_date"]
                else:
                    item["et"] = datetime.fromtimestamp(b["t"] / 1000.0, tz=timezone.utc)
                rows.append(item)
            if rows:
                fn = f"{cid.replace('-', '_')}_{'daily' if frame == 1440 else str(frame) + 'm'}.png"
                render_chart_png(rows, str(in_dir / fn), f"{cid} | {frame}m closed")
                names.append(fn)
        ohlcv = lambda bars, n: [{"t": b.get("t_iso") or b.get("et_date"), "o": b["o"], "h": b["h"], "l": b["l"], "c": b["c"], "v": b["v"]} for b in bars[-n:]]  # noqa: E731
        packet = {
            "schema": "tradinglab.dev_v2_decision_packet.v1",
            "case_id": cid,
            "cutoff_iso": blinded["cutoff_iso"],
            "charts": names,
            "causal_ohlcv": {
                "daily_last_12": ohlcv(c["frames"].get(1440, []), 12),
                "h1_last_16": ohlcv(c["frames"].get(60, []), 16),
                "m15_last_24": ohlcv(c["frames"].get(15, []), 24),
            },
            "observations": independent_view(blinded),
            "methodology": {"compact_rules_markdown": compact, "relevant_rules_digest": digest},
            "output_contract": {
                "required_fields": AI_OUTPUT_SCHEMA["required_fields"] + ["contract_version"],
                "nested_schema": format_ai_output_contract_v2(),
                "allowed_decisions": AI_OUTPUT_SCHEMA["allowed_decisions"],
                "citable_evidence_ids": citable_ids(blinded),
            },
        }
        validate_compact_packet_safety({"cutoff_ms": c["cutoff"], **packet}, c["cutoff"])
        atomic_write_json(in_dir / f"{cid}.json", packet)
        assert names == chart_names(cid, c["frames"])
        staged[cid] = {"blinded": blinded, "charts": names, "packet_sha256": _sha(in_dir / f"{cid}.json")}
    lock_inputs_readonly(in_dir)
    ctx.inputs_dir.chmod(0o555)
    return staged


def _sha(path: Path) -> str:
    import hashlib  # noqa: PLC0415
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def evaluate_limits(inv: Dict[str, Any]) -> Dict[str, Any]:
    row = {
        "latency_s": inv.get("latency_seconds"),
        "tools": (inv.get("security_audit") or {}).get("tool_calls_count") or 0,
        "output_tokens": inv.get("output_tokens", 0),
        "new_input_tokens": inv.get("input_tokens", 0),
    }
    row["violations"] = [k for k in LIMITS if row[k] is None or row[k] > LIMITS[k]]
    return row


def run(ctx, cases, staged, sealed: Path, controller: Any = None) -> Dict[str, Any]:
    if controller is None:
        raise SystemExit("Refusing to run without an explicit, verified execution harness (see --harness).")
    ctrl = controller
    guard = DecisionTurnGuard(ctx.pilot_root / "host_state", RUN_NAME)
    results: List[Dict[str, Any]] = []
    harness = getattr(ctrl, "harness", "antigravity")
    if hasattr(ctrl, "preflight"):
        pre = ctrl.preflight()  # before any turn is opened: a login problem costs no case
        if not pre.get("ok"):
            raise SystemExit(f"Preflight failed; no turn opened, no call made: {pre}")
    for c in cases:
        for f in [ctx.inputs_dir / RUN_NAME / f"{c['case_id']}.json"] + [ctx.inputs_dir / RUN_NAME / n for n in staged[c["case_id"]]["charts"]]:
            if not f.is_file():
                raise SystemExit(f"Preflight failed: missing staged file {f.name}")
    summary: Dict[str, Any] = {"schema": "tradinglab.dev_v2_validation.v1", "harness": harness,
                               "requested_model": getattr(ctrl, "model", REQUESTED_MODEL),
                               "requested_effort": getattr(ctrl, "effort", None),
                               "results": results, "stopped_reason": None, "passed": False}

    def flush() -> None:
        summary["ledger"] = getattr(ctrl, "invocation_ledger", None)
        summary["cases_fully_passing"] = sum(1 for r in results if r.get("pass"))
        summary["passed"] = len(results) == len(cases) and summary["cases_fully_passing"] == len(cases)
        atomic_write_json(sealed / "dev_v2_results.json", summary)

    try:
        _run_cases(ctx, cases, staged, ctrl, guard, results, summary, flush)
    finally:
        flush()
    return summary


def _run_cases(ctx, cases, staged, ctrl, guard, results, summary, flush) -> None:
    for c in cases:
        cid = c["case_id"]
        in_file = ctx.inputs_dir / RUN_NAME / f"{cid}.json"
        sub = ctx.submissions_dir / RUN_NAME / f"{cid}_decision.json"
        guard.open_turn(cid, c["cutoff"], DEADLINE_S, sub)
        pngs = [str(ctx.inputs_dir / RUN_NAME / n) for n in staged[cid]["charts"]]
        cc = getattr(ctrl, "accepts_case_paths", False)
        write_tool = "the Write tool" if cc else "write_file"
        prompt = (
            "You are TradingLab Role B applying Abu Abdullah's V1 methodology.\n"
            f"ISOLATION: read ONLY `{in_file}` and these charts: {json.dumps(pngs)}. Write ONLY `{sub}` with {write_tool}. "
            "No shell commands, no subagents, no other files.\n"
            "The packet gives raw bars and candidate price levels only. Determine trend, zone validity, the pattern, stop and R:R "
            "yourself from the bars and charts. Decide ENTER, NO_TRADE or ABSTAIN. Use contract_version \"v2_polarity\" and the "
            "rule_roles table exactly. explanation_ar <= 90 Arabic words. Write one JSON file, then reply "
            f"{{\"case_id\": \"{cid}\", \"submitted\": true}}."
        )
        extra = {"read_files": [in_file] + [Path(p) for p in pngs], "write_file": sub} if cc else {}
        inv = guard.run_turn(cid, lambda cb: ctrl.invoke_once(f"DEVV2_{cid}", f"Dev v2 {cid}", prompt, on_finish_or_timeout=cb, **extra))
        outcome = guard.accept(cid, inv, staged[cid]["blinded"], c["obs"], host_facts=host_facts_for(c))
        rep = outcome.report
        observed = inv.get("observed_models") or []
        model_ok = bool(observed) and all(str(m).lower().startswith("claude-sonnet-5-5") for m in observed)
        lim = evaluate_limits(inv)
        security_ok = bool((inv.get("security_audit") or {}).get("security_passed"))
        row = {
            "case_id": cid, "expected": c["expected"], "accepted": outcome.accepted, "reasons": outcome.reasons,
            "raw_decision": getattr(rep, "raw_decision", None), "gated_decision": outcome.gated_decision,
            "valid_schema": getattr(rep, "valid_schema", False), "entailment": getattr(rep, "entailment_overall", "missing"),
            "observed_models": observed, "served_model_verified": model_ok, "limits": lim, "security_passed": security_ok,
            "harness": getattr(ctrl, "harness", "antigravity"), "telemetry": {k: inv.get(k) for k in (
                "status", "latency_seconds", "input_tokens", "uncached_input_tokens", "cache_creation_input_tokens",
                "cache_read_tokens", "output_tokens", "num_turns", "requested_model", "requested_effort", "effort_verified",
                "notional_cost_usd", "telemetry_dir", "security_audit")},
            "submission_sha256": outcome.submission_sha256,
        }
        row["pass"] = (outcome.accepted and row["valid_schema"] and row["entailment"] == "pass"
                       and row["raw_decision"] == c["expected"] and row["gated_decision"] == c["expected"]
                       and model_ok and security_ok and not lim["violations"])
        results.append(row)
        flush()
        try:
            if inv.get("conversation_id"):
                ctrl.archive_conversation(inv["conversation_id"])
        except Exception:  # noqa: BLE001
            pass
        if not row["pass"]:  # fixed pass rule: any miss stops the run, no retry
            summary["stopped_reason"] = f"{cid}: " + ("; ".join(outcome.reasons) or "case did not pass")
            return


def main() -> int:
    from core.role_b_isolation import ensure_role_b_context  # noqa: PLC0415

    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true", help="build cases and print the key without staging anything")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--owner-authorization", default="", help="owner's written authorization reference for inference")
    ap.add_argument("--harness", choices=("claude_code",), help="execution harness; Antigravity is not reachable from this runner")
    ap.add_argument("--probe-summary", default="", help="path of a PASSED probe summary (required with --harness claude_code)")
    args = ap.parse_args()
    cases = build_cases()
    key = {c["case_id"]: {"expected": c["expected"], "deterministic_status": c["obs"].status, "purpose": c["purpose"],
                          "htf_bearish_engulfing_inclusive": c["htf_bearish_engulfing_inclusive"]} for c in cases}
    if args.dry:
        print(json.dumps(key, indent=2))
        return 0
    if args.run and not args.owner_authorization.strip():
        raise SystemExit("Refusing --run: inference on trading cases needs the owner's separate authorization.")
    ctx = ensure_role_b_context()
    controller = None
    if args.run:
        if args.harness != "claude_code":
            raise SystemExit("Refusing --run: choose --harness claude_code.")
        probe = json.loads(Path(args.probe_summary).read_text(encoding="utf-8")) if args.probe_summary else {}
        if probe.get("verdict") != "PASSED":
            raise SystemExit("Refusing --run: the non-trading harness probe has not PASSED.")
        from core.claude_code_controller import ClaudeCodeController, isolation_deny_roots  # noqa: PLC0415

        controller = ClaudeCodeController(
            model=CLAUDE_CODE_MODEL, effort=CLAUDE_CODE_EFFORT, max_calls=len(cases), timeout_seconds=DEADLINE_S,
            run_root=ctx.pilot_root / "host_state" / "claude_code_runs" / RUN_NAME,
            deny_roots=lambda: isolation_deny_roots(ctx.pilot_root, keep={RUN_NAME}),
            max_output_tokens_per_response=LIMITS["output_tokens"],
        )
    out = prepare_and_maybe_run(ctx, cases, key, run_cases=args.run, controller=controller)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def prepare_and_maybe_run(ctx, cases, key, *, run_cases: bool, controller: Any = None) -> Dict[str, Any]:
    """Stage once (sealing the key with packet hashes), or reuse a verified staging; run only if asked."""
    sealed = ctx.pilot_root / f"owner_sealed_{RUN_NAME}"
    if (sealed / "dev_v2_results.json").exists():
        raise SystemExit("Refusing: frozen dev_v2 results exist.")
    sealed.mkdir(parents=True, exist_ok=True)
    if (ctx.inputs_dir / RUN_NAME).exists():
        if not run_cases:
            raise SystemExit("Already staged; nothing to do without --run.")
        staged = staged_from_disk(ctx, cases)
    else:
        staged = stage(ctx, cases)
        key = {cid: dict(v, packet_sha256=staged[cid]["packet_sha256"]) for cid, v in key.items()}
        atomic_write_json(sealed / "dev_key.json", key)
    if not run_cases:
        return {"staged": list(staged), "key_file": str(sealed / "dev_key.json")}
    return run(ctx, cases, staged, sealed, controller=controller)

if __name__ == "__main__":
    raise SystemExit(main())

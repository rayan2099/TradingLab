"""ATIE-001 runner.

  python -m atie.run_examination --mode readiness --data synthetic|real [--out DIR]   offline, scripted agent, $0.00
  python -m atie.run_examination --mode plan [--sessions N]                            live-run cost table, no network
  python -m atie.run_examination --mode live --auth-id ATIE-001-... --model-config FILE ...   REFUSED unless every guard passes

`live` never starts without: an owner-issued unique id containing ATIE-001, the PTDP protocol registered in runtime/ptdp_protocols.json by an
owner-reviewed change, a model-config file, an empty output directory, a fresh ledger, and the key in the configured environment variable.
Nothing in `readiness` or `plan` reads a key or opens a socket."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
for p in (str(ROOT), str(ROOT / "runtime")):
    if p not in sys.path:
        sys.path.insert(0, p)

from atie import metrics as M  # noqa: E402
from atie import novelty_audit  # noqa: E402
from atie.config import ATIEConfig, validate_config  # noqa: E402
from atie.loop import SYSTEM, Examination  # noqa: E402
from atie.models import BudgetedModel, ChatCompletionsClient, GeminiCompletionsClient, ScriptedModel  # noqa: E402
from atie.replay import ReplayData  # noqa: E402
from core.ai_decision_provider import BudgetReservationLedger, estimate_tokens  # noqa: E402
from ptdp import Gate, ReportStore, load_protocols  # noqa: E402

CONSUMED_FILE = Path.home() / "TradingLab_Data" / "atie_consumed_auth_ids.txt"


def consumed_ids_on_disk():
    return set(CONSUMED_FILE.read_text().split()) if CONSUMED_FILE.exists() else set()


CONSUMED_IDS = {"TL-ISSUE-002-LIVE-PILOT-20261210-001", "TL-ISSUE-003-LIVE-VALIDATION-20261210-001"}


def sha256_file(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def run_and_report(cfg: ATIEConfig, data: ReplayData, library, model, out: Path, gate: Gate, *, max_ticks=None, label: str, inference_cost: float = 0.0) -> Dict[str, Any]:
    ex = Examination(cfg, data, library, model, out, gate, max_ticks=max_ticks)
    res = ex.run()
    init = cfg.portfolio.initial_capital_usd
    perf = M.performance(ex.account, ex.equity_curve, init, inference_cost)
    shapes = M.agent_trade_shapes(ex.account)
    report = {"schema": "atie.results.v1", "label": label, "run_class": cfg.run_class, "model": model.name, "loop": res, "performance": perf,
              "baselines": {"cash": {"return_pct": 0.0}, "buy_and_hold": M.buy_and_hold(data, init, cfg.portfolio.costs),
                            "random_matched": M.random_matched(data, shapes, init, cfg.portfolio.risk_per_trade, cfg.portfolio.costs, reps=200, seed=7)},
              **M.autonomy_intelligence(ex.stats, ex.ticks, ex.citations, ex.human_interventions),
              "verdict_rules": ["Development smoke test: results on exposed data are readiness evidence, never viability evidence.", "A short or profitable run is not sustainable profitability.",
                                f"Trades < {M.MIN_TRADES}: risk-adjusted metrics are not reported."],
              "config": json.loads(cfg.to_json())}
    (out / "citations.json").write_text(json.dumps(ex.citations, indent=1, ensure_ascii=False), encoding="utf-8")
    (out / "equity_curve.json").write_text(json.dumps(ex.equity_curve), encoding="utf-8")
    (out / "ATIE_001_RESULTS.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    return report


def readiness(out: Path, data_kind: str, symbols: Optional[List[str]] = None, sessions: int = 6) -> Dict[str, Any]:
    from atie.tests import agents as A
    from atie.tests import fixtures as F
    out.mkdir(parents=True, exist_ok=True)
    cfg = ATIEConfig(); validate_config(cfg)
    if data_kind == "synthetic":
        td = Path(tempfile.mkdtemp())
        syms = ["AAA", "BBB", "CCC"]
        for i, s in enumerate(syms):
            F.make_symbol(td, s, 20 + i, days=30)
        data, label, lib = ReplayData(td, syms), "SYNTHETIC_READINESS_STUB_AGENT", F.FakeLibrary()
    else:
        syms = symbols or ["AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL"]
        root = Path.home() / "TradingLab_Data" / "alpaca_sip"
        probe = ReplayData(root, syms[:1])
        end = probe.event_times[-1]
        days, seen = [], set()
        for t in reversed(probe.event_times):
            d = t // 86_400_000
            if d not in seen:
                seen.add(d); days.append(d)
            if len(days) >= sessions:
                break
        first_day = days[-1]
        start = next(t for t in probe.event_times if t // 86_400_000 == first_day)   # counts sessions, not 26-bar blocks
        data, label, lib = ReplayData(root, syms, start, end), "REAL_DATA_DEVELOPMENT_SMOKE_TEST_STUB_AGENT_NOT_A_MODEL", None
    model = BudgetedModel(ScriptedModel(A.ScriptedAgent()))                       # wiring smoke only: it never enters; a transaction is demonstrated by scripts/tl_mac_001_transaction.py
    gate = Gate(ReportStore(out / "ptdp"), protocols={cfg.protocol_id: {"id": cfg.protocol_id, "note": "readiness only; NOT registered in runtime/ptdp_protocols.json"}})
    rep = run_and_report(cfg, data, lib, model, out / "run", gate, label=label)
    rep["novelty_audit"] = novelty_audit.audit()["run_classification"]
    (out / "run" / "ATIE_001_RESULTS.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding="utf-8")
    return rep


# ----------------------------------------------------------------------------------------------------- cost plan
def per_call_worst(cfg: ATIEConfig, est_in: int) -> float:
    pr = cfg.budget.pricing_usd_per_1m
    return math.ceil(est_in * cfg.context.provider_token_safety) / 1e6 * pr["input_cache_miss"] + cfg.context.max_output_tokens / 1e6 * pr["output"]


def plan(cfg: ATIEConfig, sessions_options=(5, 10, 20), symbols_n: int = 22, measured_prompt_tokens: Optional[int] = None) -> Dict[str, Any]:
    ticks_per_day = (390 // cfg.context.tick_minutes) - (1 if 390 % cfg.context.tick_minutes == 0 else 0)
    calls_per_tick_max = cfg.context.max_tool_rounds + 2
    base_in = measured_prompt_tokens or (estimate_tokens(SYSTEM) + 1400 + 55 * symbols_n)
    rows = []
    for s in sessions_options:
        ticks = s * ticks_per_day
        worst_call = per_call_worst(cfg, cfg.context.max_input_tokens_per_call)
        worst = ticks * calls_per_tick_max * worst_call
        # expected: 2.5 calls per tick, input grows from the base by ~3,000 tokens per tool round, 1,200 output tokens per call
        exp_in = sum(base_in + 3000 * k for k in range(2)) + 0.5 * (base_in + 6000)
        exp = ticks * (exp_in / 1e6 * cfg.budget.pricing_usd_per_1m["input_cache_miss"] + 2.5 * 1200 / 1e6 * cfg.budget.pricing_usd_per_1m["output"])
        rows.append({"sessions": s, "ticks": ticks, "max_calls": ticks * calls_per_tick_max, "max_reservation_usd_all_calls_at_the_input_bound": round(worst, 2), "expected_usd": round(exp, 2),
                     "suggested_hard_cap_usd": round(max(exp * 2.0, 0.25), 2), "suggested_max_calls": int(ticks * 3.5)})
    return {"schema": "atie.live_plan_costs.v1", "pricing_usd_per_1m": cfg.budget.pricing_usd_per_1m, "pricing_note": "the ledger prices used for deepseek-flash in TL-ISSUE-002/003; ATIE is model-agnostic, replace with the selected model's prices",
            "assumptions": {"tick_minutes": cfg.context.tick_minutes, "ticks_per_day": ticks_per_day, "max_calls_per_tick": calls_per_tick_max, "input_bound_per_call": cfg.context.max_input_tokens_per_call,
                            "max_output_tokens": cfg.context.max_output_tokens, "provider_token_safety": cfg.context.provider_token_safety, "base_prompt_tokens_estimate": base_in, "symbols": symbols_n},
            "rows": rows, "note": "The ledger reserves est x 1.10 + 4,096 output before every call and refuses past the cap, so spend cannot exceed the cap; a cap below the expected value ends the run early (reported, not retried)."}


# ----------------------------------------------------------------------------------------------------- live guard
def live_guards(args) -> List[str]:
    errs = []
    if not args.auth_id or not ("ATIE-001" in args.auth_id or "ATIE-002A" in args.auth_id):
        errs.append("a new owner-issued authorization id containing 'ATIE-001' or 'ATIE-002A' is required")
    if args.auth_id in CONSUMED_IDS or args.auth_id in consumed_ids_on_disk():
        errs.append("that authorization id was already consumed")
    if args.auth_id and "ATIE-002A" in args.auth_id and not getattr(args, "owner_authorization_ref", None):
        errs.append("ATIE-002A needs --owner-authorization-ref: the id of the owner's own message that authorizes this exact run")
    try:
        if "atie-001" not in load_protocols():
            errs.append("PTDP protocol 'atie-001' is not registered in runtime/ptdp_protocols.json (owner-reviewed change required; proposal in atie/ptdp_protocol_atie001_proposal.json)")
    except Exception as e:
        errs.append(f"protocol file unreadable: {e}")
    if not args.model_config or not Path(args.model_config).exists():
        errs.append("--model-config file (base_url, model, key_env, pricing) is required")
    if not (args.cap_usd and args.cap_usd > 0) or not args.max_calls:
        errs.append("--cap-usd and --max-calls are required and must be positive")
    out = Path(args.out)
    if out.exists() and any(out.iterdir()):
        errs.append("output directory must be new or empty")
    lim = AUTH_LIMITS.get(args.auth_id) or {}
    if not lim.get("window_dates") and novelty_audit.audit()["run_classification"] == "DEVELOPMENT_SMOKE_TEST" and not args.accept_smoke_test:
        errs.append("no unseen data: the run is a DEVELOPMENT_SMOKE_TEST; pass --accept-smoke-test only on the owner's explicit decision")
    return errs


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=["readiness", "plan", "live"], required=True)
    ap.add_argument("--data", choices=["synthetic", "real"], default="synthetic")
    ap.add_argument("--out", default=str(ROOT / "artifacts" / "atie_001"))
    ap.add_argument("--sessions", type=int, default=6)
    ap.add_argument("--auth-id")
    ap.add_argument("--model-config")
    ap.add_argument("--cap-usd", type=float)
    ap.add_argument("--max-calls", type=int)
    ap.add_argument("--symbols")
    ap.add_argument("--start")
    ap.add_argument("--end")
    ap.add_argument("--max-ticks", type=int)
    ap.add_argument("--accept-smoke-test", action="store_true")
    ap.add_argument("--owner-authorization-ref", help="id of the owner's own message authorizing this run (required for ATIE-002A ids)")
    ap.add_argument("--monitor", action="store_true", help="ATIE-002A: enable the event monitor with wakes (limits from MonitorConfig; wake calls count inside --max-calls and the ledger USD cap)")
    args = ap.parse_args(argv)
    if args.mode == "plan":
        print(json.dumps(plan(ATIEConfig()), indent=1)); return 0
    if args.mode == "readiness":
        rep = readiness(Path(args.out), args.data, args.symbols.split(",") if args.symbols else None, args.sessions)
        print(json.dumps({k: rep[k] for k in ("label", "run_class", "loop", "performance")}, indent=1, default=str)); return 0
    errs = live_guards(args)
    if errs:
        print("LIVE REFUSED:\n- " + "\n- ".join(errs), file=sys.stderr); return 2
    return live(args)


_UNIVERSE = ["AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL"]
AUTH_LIMITS = {"ATIE-001-LIVE-001": {"cap_usd": 0.50, "max_calls": 105, "max_input_tokens": 31000, "max_output_tokens": 4096, "sessions": 5, "universe": _UNIVERSE, "model": "deepseek-flash"},
               # PREPARED for ATIE-002A, NOT AUTHORIZED: the limits proposed by the owner on 2026-12-12 (220 calls, USD 3.00). The runner still refuses without --owner-authorization-ref.
               "ATIE-002A-LIVE-001": {"cap_usd": 3.00, "max_calls": 220, "max_input_tokens": 31000, "max_output_tokens": 4096, "sessions": 5, "universe": _UNIVERSE, "model": "deepseek-flash", "monitor": True},
               # ATIE-002A-LIVE-002: owner authorization cmsg_01HQSEBXCPjGGo16mFvVNwDuU7D7hJ2Jg6SHYU9TYDgdfA (2026-12-13): 6 sessions 2026-12-04..11, 300 attempts, USD 3.00, monitor on, simulated only
               "ATIE-002A-LIVE-002": {"cap_usd": 3.00, "max_calls": 300, "max_input_tokens": 31000, "max_output_tokens": 4096, "sessions": 6, "universe": _UNIVERSE, "model": "deepseek-flash", "monitor": True,
                                      "data_dir": "alpaca_sip_live002", "window_last_date": "2026-12-11", "window_dates": ["2026-12-04", "2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11"], "run_class": "UNSEEN_WINDOW_REPLAY"},
               # offline dress rehearsal only: refused from the command line (needs an injected client)
               "ATIE-002A-REHEARSAL-OFFLINE": {"cap_usd": 3.00, "max_calls": 220, "max_input_tokens": 31000, "max_output_tokens": 4096, "sessions": 5, "universe": _UNIVERSE, "model": "deepseek-flash", "monitor": True},
                # GTC-001 controlled 3-arm behavioral comparison on the LOCAL alpaca_sip 5-session window (2026-11-25..12-02). NOT AUTHORIZED.
                "ATIE-002A-GTC001-CTRL-DS": {"cap_usd": 0.60, "max_calls": 130, "max_input_tokens": 31000, "max_output_tokens": 4096, "sessions": 5, "universe": _UNIVERSE, "model": "deepseek-flash", "data_dir": "alpaca_sip", "window_last_date": "2026-12-02", "run_class": "BEHAVIORAL_COMPARISON_EXPOSED_WINDOW"},
                "ATIE-002A-GTC001-GEM-TXT": {"cap_usd": 2.50, "max_calls": 130, "max_input_tokens": 31000, "max_output_tokens": 4096, "sessions": 5, "universe": _UNIVERSE, "model": "gemini-4-hydrogen", "provider": "gemini", "data_dir": "alpaca_sip", "window_last_date": "2026-12-02", "run_class": "BEHAVIORAL_COMPARISON_EXPOSED_WINDOW"},
                "ATIE-002A-GTC001-GEM-MM": {"cap_usd": 3.00, "max_calls": 130, "max_input_tokens": 31000, "max_output_tokens": 4096, "sessions": 5, "universe": _UNIVERSE, "model": "gemini-4-hydrogen", "provider": "gemini", "multimodal_charts": True, "data_dir": "alpaca_sip", "window_last_date": "2026-12-02", "run_class": "BEHAVIORAL_COMPARISON_EXPOSED_WINDOW"},
}


def live(args, client=None) -> int:
    import socket
    from atie import freeze as FZ
    from atie import review_package as RP
    lim = AUTH_LIMITS.get(args.auth_id)
    offline = client is not None                  # an injected client never reaches a provider: a dry run validates everything but consumes no authorization id
    cfgm = json.loads(Path(args.model_config).read_text())
    cfg = ATIEConfig(); cfg.budget.cap_usd, cfg.budget.max_calls = args.cap_usd, args.max_calls
    cfg.budget.pricing_usd_per_1m = cfgm["pricing_usd_per_1m"]; cfg.run_class = (lim or {}).get("run_class", "DEVELOPMENT_SMOKE_TEST")
    if getattr(args, "monitor", False) or (lim or {}).get("monitor"):
        cfg.monitor.enabled = cfg.monitor.wake_enabled = True
    cfg.context.multimodal_charts = bool((lim or {}).get("multimodal_charts"))
    validate_config(cfg)
    bad = []
    if "REHEARSAL" in (args.auth_id or "") and client is None:
        bad.append("a rehearsal id may only be used with an injected offline client, never against the provider")
    if not cfg.portfolio.require_target_evidence:
        bad.append("target-evidence enforcement is off in the production configuration")
    if "REHEARSAL" not in (args.auth_id or "") and not offline:
        dirty = FZ.git_state()["dirty_tracked_files"]
        if dirty:
            bad.append(f"the working tree has uncommitted tracked changes ({len(dirty)}); the frozen commit must be the committed code: {dirty[:3]}")
    if getattr(args, "max_ticks", None) is not None:
        bad.append("--max-ticks must not be set on a live run: observation and decision windows must be the same")
    if lim is None:
        bad.append("no recorded authorization limits for this id")
    else:
        if args.cap_usd > lim["cap_usd"] or args.max_calls > lim["max_calls"]:
            bad.append("cap or call limit above the authorization")
        if cfg.context.max_input_tokens_per_call > lim["max_input_tokens"] or cfg.context.max_output_tokens > lim["max_output_tokens"]:
            bad.append("token bounds above the authorization")
        if cfgm["model"] != lim["model"] or sorted((args.symbols or "").split(",")) != sorted(lim["universe"]) or args.sessions != lim["sessions"]:
            bad.append("model, universe or session count differs from the authorization")
        if cfgm.get("provider", "deepseek") != lim.get("provider", "deepseek"):
            bad.append("provider differs from the authorization")
    if bad:
        print("LIVE REFUSED:\n- " + "\n- ".join(bad), file=sys.stderr); return 2
    from atie.models import _secrets_file_value
    import os
    if client is None:
        if not (os.environ.get(cfgm["key_env"]) or _secrets_file_value(cfgm["key_env"])):
            print(f"LIVE REFUSED: no key in ${cfgm['key_env']}", file=sys.stderr); return 2
        try:
            with socket.create_connection((cfgm["base_url"].split("//")[1].split("/")[0], 443), timeout=5):
                pass
        except OSError as e:
            print(f"LIVE REFUSED: network unreachable before the ledger was bound: {e}", file=sys.stderr); return 2
    syms = args.symbols.split(",")
    root = Path.home() / "TradingLab_Data" / lim.get("data_dir", "alpaca_sip")
    full = ReplayData(root, syms)
    win = FZ.window(full, syms, args.sessions, lim.get("window_last_date", FZ.LAST_EXPOSED_DATE))
    if lim.get("window_dates") and win["dates"] != lim["window_dates"]:
        print(f"LIVE REFUSED: the data does not yield the authorized window {lim['window_dates']} (got {win['dates']})", file=sys.stderr); return 2
    data = ReplayData(root, syms, win["start_ms"], win["end_ms"])
    from atie.loop import SYSTEM
    from atie.tools import TOOL_MENU
    from core.knowledge_library import load_library
    lib = load_library(Path.home() / "TradingLab_Data" / "knowledge_library")
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    public = {k: v for k, v in cfgm.items() if k != "key_env"}
    freeze = FZ.write_freeze(out, cfg_json=cfg.to_json(), model_cfg_public=public, auth={"id": args.auth_id, **lim}, symbols=syms, win=win, system_prompt=SYSTEM, tool_menu=TOOL_MENU,
                             novelty=novelty_audit.audit()["classification"], run_class=cfg.run_class,
                             **({"data_note": "UNSEEN_WINDOW_REPLAY is the class declared by the authorization (the window was fetched for this run and checked absent from local files before the fetch); it is NOT established by novelty_audit, which reports registered exposure and lists this window as registered. Protected 2022/2023 partitions are not used."} if lim.get("window_dates") else {}))
    print("FROZEN", json.dumps({"window": win["dates"], "freeze_sha256": freeze["freeze_file_sha256"], "git": freeze["git"]["head"]}))
    # USD hard ceiling: the ledger refuses a call whose worst case would pass its cap, and settles at the provider's billed usage. A call billed ABOVE its reservation can pass the cap by at most that
    # excess, and the run halts at once. The ledger cap is therefore the authorized cap minus one maximum call, so the authorized figure itself cannot be passed unless one call is billed more than
    # one maximum call above its own reservation (the halt guards and the provider's max_tokens make that outside the tested envelope).
    one_max_call = cfg.context.max_input_tokens_per_call / 1e6 * cfg.budget.pricing_usd_per_1m["input_cache_miss"] + cfg.context.max_output_tokens / 1e6 * cfg.budget.pricing_usd_per_1m["output"]
    ledger_cap = round(args.cap_usd - one_max_call, 6)
    if "REHEARSAL" not in (args.auth_id or "") and not offline:
        CONSUMED_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(CONSUMED_FILE, "a") as fh:
            fh.write(args.auth_id + "\n")                           # single use: consumed from the moment the ledger is bound, whatever happens next
    ledger = BudgetReservationLedger(out / "budget_ledger.json")
    if client is None:
        client = (GeminiCompletionsClient(cfgm["model"], key_env=cfgm["key_env"], base_url=cfgm["base_url"]) if cfgm.get("provider") == "gemini"
                  else ChatCompletionsClient(cfgm["base_url"], cfgm["model"], cfgm["key_env"], name=cfgm.get("name")))
    model = BudgetedModel(client, ledger=ledger, auth_id=args.auth_id, cap_usd=ledger_cap, max_calls=args.max_calls, pricing=cfg.budget.pricing_usd_per_1m,
                          safety=cfg.context.provider_token_safety, input_bound=cfg.context.max_input_tokens_per_call)
    model.transcript_path = out / "transcripts.jsonl"
    gate = Gate(ReportStore(out / "ptdp"))
    ex = Examination(cfg, data, lib, model, out, gate)
    try:
        try:
            res = ex.run()
        except Exception as e:                                   # whatever happened, the evidence package is still built from the records on disk
            ex.journal.append("run_exception", {"type": type(e).__name__, "error": str(e)[:300]})
            res = {"ticks": len(ex.ticks), "stats": dict(ex.stats), "halt_reason": f"UNCAUGHT_EXCEPTION {type(e).__name__}: {str(e)[:200]}", "account_halted": ex.account.halted,
                   "human_interventions": ex.human_interventions, "journal_ok": False, "ptdp_chain_ok": None}
    finally:
        model.close()
    perf_report = run_report(cfg, data, ex, res, model, out, win)
    pkg = RP.build(out, data, cfg, win, model, ex, res, json.loads((out / "budget_ledger.json").read_text()))
    print(json.dumps({"loop": res, "performance": perf_report["performance"], "cost": {k: pkg["cost"][k] for k in ("actual_calls_billed", "ledger_committed_usd", "remaining_budget_usd", "ticks_completed", "ticks_planned")}}, indent=1, default=str))
    return 0


def run_report(cfg, data, ex, res, model, out: Path, win) -> Dict[str, Any]:
    init = cfg.portfolio.initial_capital_usd
    perf = M.performance(ex.account, ex.equity_curve, init, model.spent_usd)
    shapes = M.agent_trade_shapes(ex.account)
    report = {"schema": "atie.results.v1", "label": "LIVE_MODEL_" + cfg.run_class, "run_class": cfg.run_class, "model": model.name, "window": win["dates"], "loop": res, "performance": perf,
              "baselines": {"cash": {"return_pct": 0.0}, "buy_and_hold": M.buy_and_hold(data, init, cfg.portfolio.costs),
                            "random_matched": M.random_matched(data, shapes, init, cfg.portfolio.risk_per_trade, cfg.portfolio.costs, reps=200, seed=7)},
              **M.autonomy_intelligence(ex.stats, ex.ticks, ex.citations, ex.human_interventions),
              "verdict_rules": [("Short unseen-window replay: six sessions support no generalization or profitability claim." if cfg.run_class == "UNSEEN_WINDOW_REPLAY" else "Development smoke test on exposed data: no out-of-sample, generalization or profitability claim."), "P&L is not the primary evaluation."]}
    (out / "citations.json").write_text(json.dumps(ex.citations, indent=1, ensure_ascii=False), encoding="utf-8")
    (out / "equity_curve.json").write_text(json.dumps(ex.equity_curve), encoding="utf-8")
    (out / "ATIE_001_RESULTS.json").write_text(json.dumps(report, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    return report


if __name__ == "__main__":
    raise SystemExit(main())

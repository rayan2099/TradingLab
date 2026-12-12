"""TL-INT-48 examination runner. `dry` runs the adapter on dummy fixtures with a scripted model (no network, USD 0.00). `live` is REFUSED unless every guard passes:
a prepared authorization id (single use) plus --owner-authorization-ref (the owner's own authorizing message id), a clean committed tree, the examiner's service factory, the key present, and a ledger cap
of the authorized cap minus one maximum call. Nothing here is authorized yet: EXAM_AUTH_LIMITS holds PROPOSED figures that the owner has not approved."""
from __future__ import annotations

import argparse
import importlib
import json
import os
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "runtime"))
from atie.config import ATIEConfig, validate_config  # noqa: E402
from atie.exam_adapter import ExamAdapter  # noqa: E402
from atie.models import BudgetedModel, ChatCompletionsClient, ScriptedModel, _secrets_file_value  # noqa: E402
from core.ai_decision_provider import BudgetReservationLedger  # noqa: E402

CONSUMED_FILE = Path.home() / "TradingLab_Data" / "atie_consumed_auth_ids.txt"
# PROPOSED, NOT AUTHORIZED. 48 items x at most 8 calls (stage 1: up to 3 tool rounds + answer + one repair; stage 2: answer + one repair or one round) = 384 calls; USD at the maximum reservation 384 x 0.014215 = 5.46.
EXAM_AUTH_LIMITS = {"TL-INT-48-R2-LIVE-001": {"cap_usd": 6.00, "max_calls": 400, "items": 48, "max_calls_per_item": 8, "model": "deepseek-flash"}}


def consumed():
    return set(CONSUMED_FILE.read_text().split()) if CONSUMED_FILE.exists() else set()


def guards(a) -> list:
    errs = []
    lim = EXAM_AUTH_LIMITS.get(a.auth_id or "")
    if lim is None:
        errs.append("no prepared authorization limits for this id")
    else:
        if (a.cap_usd or 0) > lim["cap_usd"] or (a.max_calls or 0) > lim["max_calls"]:
            errs.append("cap or call limit above the prepared authorization")
    if not a.owner_authorization_ref:
        errs.append("--owner-authorization-ref (the owner's own authorizing message id) is required")
    if a.auth_id in consumed():
        errs.append("that authorization id was already consumed")
    if not a.service:
        errs.append("--service module:factory (the examiner's administration interface) is required")
    if not a.model_config or not Path(a.model_config).exists():
        errs.append("--model-config is required")
    if Path(a.out).exists() and any(Path(a.out).iterdir()):
        errs.append("output directory must be new or empty")
    dirty = [l for l in subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True).stdout.splitlines() if not l.startswith("??")]
    if dirty:
        errs.append(f"uncommitted tracked changes ({len(dirty)}): the candidate commit must be the committed code")
    cfg = ATIEConfig()
    if not cfg.portfolio.long_only:
        errs.append("configuration invalid")
    return errs


def write_freeze(out: Path, cfg, excl_ids, excl_sources, auth_id=None) -> dict:
    import hashlib
    from atie.exam_adapter import SYSTEM_EXAM, ALLOWED_TOOLS
    from atie.tools import TOOL_MENU
    git = lambda *x: subprocess.run(["git", *x], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    h = lambda t: hashlib.sha256(t.encode()).hexdigest()
    libp = Path.home() / "TradingLab_Data" / "knowledge_library" / "units.jsonl"
    rec = {"schema": "tl_int_48.exam_freeze.v1", "git_head": git("rev-parse", "HEAD"), "branch": git("rev-parse", "--abbrev-ref", "HEAD"), "dirty_tracked": [l for l in git("status", "--porcelain").splitlines() if not l.startswith("??")],
           "auth_id": auth_id, "config": json.loads(cfg.to_json()), "system_exam_sha256": h(SYSTEM_EXAM), "allowed_tools": list(ALLOWED_TOOLS), "tool_menu_sha256": h(json.dumps({k: TOOL_MENU[k] for k in ALLOWED_TOOLS}, sort_keys=True, ensure_ascii=False)),
           "knowledge_library_units_sha256": hashlib.sha256(libp.read_bytes()).hexdigest() if libp.exists() else None, "excluded_unit_ids": list(excl_ids), "excluded_sources": list(excl_sources),
           "code_sha256": {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in ("atie/exam_adapter.py", "atie/exam_run.py", "atie/tools.py", "atie/models.py", "core/knowledge_loop.py")}}
    (out / "exam_freeze.json").write_text(json.dumps(rec, indent=1))
    return rec


def load_service(spec: str):
    mod, fn = spec.split(":")
    return getattr(importlib.import_module(mod), fn)()


def dry(out: Path) -> dict:
    import tempfile
    from atie.tests import fixtures as F
    from atie.tests.test_exam_adapter import FixtureService, Script
    td = Path(tempfile.mkdtemp())
    svc = FixtureService(td / "d")
    ad = ExamAdapter(svc, F.FakeLibrary(), BudgetedModel(ScriptedModel(Script())), out)
    write_freeze(out, ATIEConfig(), [], [])
    ad.run_all()
    return json.loads((out / "run_summary.json").read_text())


def live(a) -> int:
    print("EXAM LIVE REFUSED: this superseded runner is permanently dry-only; live administration exists only through the capability broker (atie.exam_authz)", file=sys.stderr)
    return 2
    errs = guards(a)
    if errs:
        print("EXAM LIVE REFUSED:\n- " + "\n- ".join(errs), file=sys.stderr)
        return 2
    cfgm = json.loads(Path(a.model_config).read_text())
    if not (os.environ.get(cfgm["key_env"]) or _secrets_file_value(cfgm["key_env"])):
        print(f"EXAM LIVE REFUSED: no key in ${cfgm['key_env']}", file=sys.stderr); return 2
    try:
        with socket.create_connection((cfgm["base_url"].split("//")[1].split("/")[0], 443), timeout=5):
            pass
    except OSError as e:
        print(f"EXAM LIVE REFUSED: network unreachable before the ledger was bound: {e}", file=sys.stderr); return 2
    cfg = ATIEConfig(); validate_config(cfg)
    from core.knowledge_library import load_library
    lib = load_library(Path.home() / "TradingLab_Data" / "knowledge_library")
    excl_ids = json.loads(Path(a.exclude_units).read_text()) if a.exclude_units else []
    one_max = cfg.context.max_input_tokens_per_call / 1e6 * cfgm["pricing_usd_per_1m"]["input_cache_miss"] + cfg.context.max_output_tokens / 1e6 * cfgm["pricing_usd_per_1m"]["output"]
    CONSUMED_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(CONSUMED_FILE, "a") as fh:
        fh.write(a.auth_id + "\n")
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    ledger = BudgetReservationLedger(out / "budget_ledger.json")
    model = BudgetedModel(ChatCompletionsClient(cfgm["base_url"], cfgm["model"], cfgm["key_env"], name=cfgm.get("name")), ledger=ledger, auth_id=a.auth_id, cap_usd=round(a.cap_usd - one_max, 6),
                          max_calls=a.max_calls, pricing=cfgm["pricing_usd_per_1m"], safety=cfg.context.provider_token_safety, input_bound=cfg.context.max_input_tokens_per_call)
    model.transcript_path = out / "transcripts.jsonl"
    write_freeze(out, cfg, excl_ids, tuple(a.exclude_sources.split(",")) if a.exclude_sources else (), a.auth_id)
    ad = ExamAdapter(load_service(a.service), lib, model, out, cfg, excluded_unit_ids=excl_ids, excluded_sources=tuple(a.exclude_sources.split(",")) if a.exclude_sources else (),
                     max_calls_per_item=EXAM_AUTH_LIMITS[a.auth_id]["max_calls_per_item"])
    try:
        ad.run_all()
    finally:
        model.close()
    print(json.dumps({"items": len(ad.results), "halt": ad.halt, "calls": model.calls, "spent_usd": round(model.spent_usd, 6)}))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mode", choices=["dry", "live"], required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--auth-id"); ap.add_argument("--owner-authorization-ref"); ap.add_argument("--service"); ap.add_argument("--model-config")
    ap.add_argument("--cap-usd", type=float); ap.add_argument("--max-calls", type=int); ap.add_argument("--exclude-units"); ap.add_argument("--exclude-sources")
    a = ap.parse_args(argv)
    if a.mode == "dry":
        print(json.dumps(dry(Path(a.out)), indent=1)[:800]); return 0
    return live(a)


if __name__ == "__main__":
    raise SystemExit(main())

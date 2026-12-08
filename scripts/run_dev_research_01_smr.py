"""Continuation of development research run 01 on SMR (owner-authorized 2026-12-08): the 4 unused calls.

  python scripts/run_dev_research_01_smr.py rehearse          # offline: replay the run-01 SMR request, no model
  python scripts/run_dev_research_01_smr.py freeze            # offline: write the continuation plan
  python scripts/run_dev_research_01_smr.py run --authorized  # Claude Code CLI, subscription only, no retries
Data stays under ~/TradingLab_Data (never committed). Run 01's telemetry and records are left untouched.
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import run_dev_research_01 as r01  # noqa: E402  (sets the remaining import paths)
from core.claude_code_controller import ClaudeCodeController, isolation_deny_roots  # noqa: E402
from core.historical_investigation import ENVELOPE, KNOWLEDGE, ResearchExchangeHost, run_investigation  # noqa: E402
from core.role_b_file_exchange import Lab  # noqa: E402
from core.role_b_isolation import DEFAULT_PILOT_ROOT, ensure_role_b_context  # noqa: E402

PLAN = r01.OUT / "plan_smr.json"
SESSION, SYMBOL, MAX_CALLS = "dr01s", "SMR", 4
# one session: up to 4 rounds per cutoff; leftover calls revisit after a 60-minute advance
STEPS, ROUNDS = 4, 4
PINNED = (("knowledge_sha256", REPO / "docs" / KNOWLEDGE),
          ("runner_sha256", REPO / "core" / "historical_investigation.py"),
          ("controller_sha256", REPO / "core" / "claude_code_controller.py"))
HOST_STATE = DEFAULT_PILOT_ROOT / "host_state"


def _cutoff() -> int:
    run01 = json.loads(r01.PLAN.read_text())
    return next(s for s in run01["sessions"] if s["focal"] == SYMBOL)["cutoffs"][0]


def _host(ctx, journal: Path, session: str):
    manifest = [r01._entry(SYMBOL)]
    lab = Lab(manifest, _cutoff(), journal, discovery_mode=True)
    return ResearchExchangeHost(lab, ctx, session, manifest=manifest, max_charts_per_request=6)


def rehearse() -> None:
    """Feed the SMR part of the request that broke run 01 (its charts plus finish_step) to the corrected host, on the real SMR slice, in a temp root."""
    stream = HOST_STATE / "claude_code_runs" / "dev_research_01" / "dr01b_s0_r0" / "stream.jsonl"
    sent = next(json.loads(b["input"]["content"]) for line in stream.read_text().splitlines()
                for e in [json.loads(line)] if e.get("type") == "assistant"
                for b in e["message"]["content"] if b.get("type") == "tool_use" and b["name"] == "Write")
    sent["actions"] = [a for a in sent["actions"] if a.get("symbol", f"US:{SYMBOL}") == f"US:{SYMBOL}"]
    tmp = Path(tempfile.mkdtemp())
    host = _host(ensure_role_b_context(tmp / "pilot"), tmp / "journal.jsonl", "rehearsal")

    class Scripted:
        calls = 0

        def invoke_once(self, key, title, prompt, *, on_finish_or_timeout, read_files, write_file):
            self.calls += 1
            actions = sent["actions"] if self.calls == 1 else [{"op": "finish_step", "cutoff": host.lab.cutoff}]
            Path(write_file).write_text(json.dumps({"request_id": key, "cutoff_ms": host.lab.cutoff,
                                                    "actions": actions}))
            on_finish_or_timeout("completed")
            return {"ok": True, "status": "completed", "served_model_verified": True}

    scripted = Scripted()
    run_investigation(host, scripted, steps=1, rounds_per_step=2, advance_minutes=r01.ADVANCE_MIN)
    first = json.loads((host.responses_dir / "rehearsal_s0_r0.json").read_text())["results"]
    got = [(x["op"], x["ok"]) for x in first]
    print(json.dumps({"replayed": [a["op"] for a in sent["actions"]], "results": got, "calls": scripted.calls}))
    assert got[-1] == ("finish_step", False) and all(ok for _, ok in got[:-1]) and scripted.calls == 2
    for p in tmp.rglob("*"):
        if not p.is_symlink():
            p.chmod(0o755 if p.is_dir() else 0o644)
    shutil.rmtree(tmp)


def freeze() -> None:
    if PLAN.exists():
        raise SystemExit(f"already frozen: plan sha256={r01._sha(PLAN)}")
    plan = {"model": r01.MODEL, "effort": r01.EFFORT, "max_calls": MAX_CALLS, "deadline_s": r01.DEADLINE_S,
            "per_response_output_cap": r01.CAP, "output_target": 4000, "envelope_observed": ENVELOPE,
            "session_id": SESSION, "symbol": SYMBOL, "cutoff_ms": _cutoff(), "steps": STEPS,
            "rounds_per_step": ROUNDS, "advance_minutes": r01.ADVANCE_MIN,
            "slice_sha256": r01._entry(SYMBOL)["sha256"], **{k: r01._sha(p) for k, p in PINNED}}
    PLAN.write_text(json.dumps(plan, indent=1))
    PLAN.chmod(0o400)
    print(r01._sha(PLAN))


def run() -> None:
    plan = json.loads(PLAN.read_text())
    for key, path in PINNED:
        if plan[key] != r01._sha(path):
            raise SystemExit(f"{path.name} changed after the freeze")
    if r01._entry(SYMBOL)["sha256"] != plan["slice_sha256"]:
        raise SystemExit("data slice changed after the freeze")
    account = json.loads((Path.home() / ".claude.json").read_text()).get("oauthAccount") or {}
    if account.get("hasExtraUsageEnabled") is not False:
        raise SystemExit("paid extra usage is not verifiably off; no call made")
    ctx = ensure_role_b_context(DEFAULT_PILOT_ROOT)
    run_root = HOST_STATE / "claude_code_runs" / "dev_research_01_smr"
    if run_root.exists():
        raise SystemExit("the continuation already started; no retries")
    controller = ClaudeCodeController(
        model=r01.MODEL, effort=r01.EFFORT, max_calls=MAX_CALLS, timeout_seconds=r01.DEADLINE_S, run_root=run_root,
        deny_roots=lambda: isolation_deny_roots(ctx.pilot_root, keep={"research_exchange"}),
        max_output_tokens_per_response=r01.CAP)
    pre = controller.preflight()
    if not pre.get("ok"):
        raise SystemExit(f"auth preflight failed: {pre}")
    print("preflight", {k: pre.get(k) for k in ("authMethod", "apiProvider", "subscriptionType")}, "extra_usage=False")
    ctx.inputs_dir.chmod(0o755)
    # keep run 01's exchange files before the shared exchange folder is cleared
    archive = HOST_STATE / "exchange_archive_dev_research_01"
    for name, root in (("inputs", ctx.inputs_dir), ("submissions", ctx.submissions_dir)):
        if (root / "research_exchange").is_dir():
            shutil.copytree(root / "research_exchange", archive / name)
    journal = HOST_STATE / "research_journals" / f"{SESSION}.jsonl"
    host = _host(ctx, journal, SESSION)
    host.purge_step_artifacts(purge_requests=True)
    out = run_investigation(host, controller, steps=STEPS, rounds_per_step=ROUNDS, advance_minutes=r01.ADVANCE_MIN)
    (r01.OUT / "results_smr.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))
    print("DONE calls", controller.calls_made)


if __name__ == "__main__":
    if sys.argv[1:] == ["rehearse"]:
        rehearse()
    elif sys.argv[1:] == ["freeze"]:
        freeze()
    elif sys.argv[1:] == ["run", "--authorized"]:
        run()
    else:
        raise SystemExit(__doc__)

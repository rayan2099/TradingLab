"""Development research run 01 (owner-authorized 2026-12-08; unscored): freeze, then run at most 9 calls.

  python scripts/run_dev_research_01.py freeze            # offline: plan + anonymized review packet
  python scripts/run_dev_research_01.py run --authorized  # Claude Code CLI, subscription only
Data, plan and packet stay under ~/TradingLab_Data/research_historical/dev_run_01 (never committed).
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for p in (REPO, REPO / "scripts", REPO / "runtime", REPO / "practice", REPO / "terminal"):
    sys.path.insert(0, str(p))

import historical_dataset as hd  # noqa: E402
from core.claude_code_controller import ClaudeCodeController, isolation_deny_roots  # noqa: E402
from core.historical_investigation import ENVELOPE, KNOWLEDGE, ResearchExchangeHost, run_investigation  # noqa: E402
from core.role_b_file_exchange import ET, Lab  # noqa: E402
from core.role_b_isolation import DEFAULT_PILOT_ROOT, ensure_role_b_context  # noqa: E402

OUT = hd.OUT / "dev_run_01"
PLAN = OUT / "plan.json"
CASES_SHA = "99322c79ead12ede087052e52510513222efc7789733c6356c7a1f7228a04e4d"
MODEL, EFFORT, MAX_CALLS, DEADLINE_S, CAP = "claude-sonnet-5-5", "medium", 9, 120, 16_000
# (session id, stratum of the focal case, steps, rounds per step): 2*2 + 3 + 2 = 9 calls at most
SESSIONS = (("dr01a", "fakey_in_buyer_zone_structure_clear", 2, 2),
            ("dr01b", "fakey_in_buyer_zone_structure_not_clear", 1, 3),
            ("dr01c", "corrective_in_buyer_zone_no_pattern", 1, 2))
ADVANCE_MIN, UNIVERSE_SIZE = 60, 4


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _entry(symbol: str):
    p = hd.OUT / "dev" / "slices" / f"{symbol}.json"
    return {"market": "US", "symbol": symbol, "path": str(p), "sha256": _sha(p)}


def make_plan():
    cases_path = hd.OUT / "dev" / "development_cases.json"
    if _sha(cases_path) != CASES_SHA:
        raise SystemExit("development case list changed since it was documented")
    strata = json.loads(cases_path.read_text())["strata"]
    _, dev = hd.partitions()
    audited = [s for s in dev if (hd.OUT / "dev" / "slices" / f"{s}.json").is_file()
               and not json.loads((hd.OUT / "dev" / "slices" / f"{s}.json").read_text())["discontinuities"]]
    sessions = []
    for sid, stratum, steps, rounds in SESSIONS:
        case = strata[stratum]["cases"][0]
        focal = case["symbol"].split(":")[1]
        others = sorted((s for s in audited if s != focal), key=lambda s: hd._h(sid, s))[:UNIVERSE_SIZE - 1]
        symbols = sorted([focal, *others])
        journal = OUT / "scratch" / f"{sid}.jsonl"
        journal.parent.mkdir(parents=True, exist_ok=True)
        for f in journal.parent.glob(f"{sid}.jsonl*"):
            f.unlink()
        lab = Lab([_entry(s) for s in symbols], case["cutoff_ms"], journal, discovery_mode=True)
        cutoffs = [lab.cutoff]
        for _ in range(steps - 1):  # same stepping rule as ResearchExchangeHost.advance
            target = lab.cutoff + ADVANCE_MIN * 60_000
            while lab.cutoff < target:
                lab.action({"op": "advance"})
            cutoffs.append(lab.cutoff)
        sessions.append({"session_id": sid, "focal_stratum": stratum, "focal": focal, "symbols": symbols,
                         "cutoffs": cutoffs, "steps": steps, "rounds_per_step": rounds,
                         "slices": {s: _entry(s)["sha256"] for s in symbols}})
    return {"model": MODEL, "effort": EFFORT, "max_calls": MAX_CALLS, "deadline_s": DEADLINE_S,
            "per_response_output_cap": CAP, "output_target": 4000, "envelope_observed": ENVELOPE,
            "knowledge_sha256": _sha(REPO / "docs" / KNOWLEDGE), "sessions": sessions,
            "runner_sha256": _sha(REPO / "core" / "historical_investigation.py"),
            "controller_sha256": _sha(REPO / "core" / "claude_code_controller.py")}


# ---- anonymized packet for independent review ---------------------------------------------------
def _excerpts() -> str:
    """Teacher material only (course A and the teacher's group answers), copied verbatim with its refs."""
    lines = (REPO / "docs" / "CANDLES_VOLUME_RULES.md").read_text(encoding="utf-8").splitlines()
    wanted = ("## 1. ", "### 1.1", "### 1.2 ", "### 1.2a", "## 2. ", "### 2.1 ", "### 2.1a", "### 2.2 ", "### 2.2a",
              "## 3. ", "### 3.1 ", "### 3.1a", "### 3.1b", "### 3.3", "## 4. ", "## 5. ", "### 8.1")
    out, keep = [], False
    for n, line in enumerate(lines, 1):
        if line.startswith("## ") or line.startswith("### "):
            keep = line.startswith(wanted)
            if keep:
                out.append(f"\n<!-- source file line {n} -->")
        if keep:
            out.append(line)
    rules = json.loads((REPO / "research" / "COURSE_RULE_REGISTRY_V08.json").read_text(encoding="utf-8"))["rules"]
    table = [f"- `{r['id']}` {r['term']}: {r['condition']} | {r.get('qualification', '')} "
             f"(source lines {r['source']['lines']}, status {r['status']})" for r in rules]
    return ("# Methodology excerpts (Ahmed Abu Abdullah)\n\nMessage references (`msg N`, `g#N`) point to the "
            "course channel and practice group. These are extractions, not teacher-certified text. Some lines cite "
            "a second course (another teacher, `msg 92-138`): give those no authority.\n"
            + "\n".join(out) + "\n\n## Rule registry (extracted)\n" + "\n".join(table) + "\n")


README = """# Independent review packet

You are asked to judge each case yourself from the candles and the methodology excerpts. Nobody's earlier
answer is included. Please do not ask for one before you have finished every case.

Each case is one stock at one decision moment (the cutoff). Symbols are removed, prices and volumes are
rescaled by a constant (percentages and shapes are unchanged), and dates are replaced by session numbers
(S000 is the cutoff day, S-001 the previous session). Times are US Eastern; regular session 09:30-16:00.
Nothing after the cutoff is included.

Give two verdicts per case:
1. `source_verdict`: what the teacher's method, as excerpted, says (ENTER / NO_TRADE / WAIT / ABSTAIN).
2. `v1_verdict`: the same under the project's narrower V1 scope in `V1_SCOPE.md` (ENTER / NO_TRADE / ABSTAIN).

Reply with one JSON array, one object per case:
{"case": "CASE-01", "source_verdict": "", "v1_verdict": "", "daily_trend_reading": "", "h1_trend_reading": "",
 "buyer_zones": [{"timeframe": "", "lo": 0, "hi": 0, "why": ""}], "seller_zones": [], "entry_pattern": "",
 "entry": null, "stop": null, "reasons": "", "source_refs": [], "confidence": "low|medium|high",
 "method_questions_you_could_not_settle": ""}

Your labels are AI opinions. They are not teacher-certified.
"""

V1_SCOPE = """# V1 scope (owner and engineering restrictions; NOT the teacher's full method)
- Long only. Zone: a broken previous high on 60m or daily. Trigger: a completed bullish fakey on 15m inside it.
- Stop at the pattern low, at most 3% from the entry.
- No entry inside an unbroken seller zone, and (engineering policy) none with a seller zone nearer than 2R.
- Trend: ENTER only if daily and 60m structure is upward or a correction inside an upward structure.
  Mixed, sideways or too little structure is undetermined and blocks ENTER (owner restriction).
  How many candles confirm a swing point is for you to judge.
- ABSTAIN when the evidence is not sufficient to judge.
"""


def _packet_case(folder: Path, name: str, symbol: str, cutoff: int):
    from render import render  # noqa: PLC0415
    folder.mkdir(parents=True)
    scratch = OUT / "scratch" / f"pkt_{name}.jsonl"
    for f in scratch.parent.glob(scratch.name + "*"):
        f.unlink()
    lab = Lab([_entry(symbol)], cutoff, scratch, discovery_mode=True)
    sym = f"US:{symbol}"
    feed = lab.feeds[sym]
    daily = lab.chart(sym, 1440, 500)["bars"]
    days = sorted({datetime.fromtimestamp(b["t"] / 1000, ET).date() for b in feed.read_frame(5)})
    here = datetime.fromtimestamp((cutoff - 1) / 1000, ET).date()
    idx = {d: i - days.index(here) for i, d in enumerate(days)}
    anchor = 20 + int(hd._h("scale", name)[:6], 16) % 6000 / 100
    price = anchor / daily[0]["c"]
    vol = (1 + int(hd._h("volume", name)[:4], 16) % 400) / 100
    counts = {}
    for frame, label, keep in ((1440, "daily", 500), (60, "h1", 120), (15, "m15", 80), (5, "m5", 80)):
        bars = lab.chart(sym, frame, keep)["bars"]
        assert all(b["end"] <= cutoff for b in bars)
        rows, draw = [], []
        for b in bars:
            t = datetime.fromtimestamp(b["t"] / 1000, ET)
            tag = f"S{idx[t.date()]:+04d}" if idx[t.date()] else "S000"
            tag += "" if frame == 1440 else f" {t:%H:%M}"
            o, h, l, c = (round(b[k] * price, 3) for k in "ohlc")
            v = int(round(b["v"] * vol))
            rows.append(f"{tag},{o},{h},{l},{c},{v}")
            draw.append({"o": o, "h": h, "l": l, "c": c, "v": v, "lab": tag})
        (folder / f"{label}.csv").write_text("time,open,high,low,close,volume\n" + "\n".join(rows) + "\n")
        render(draw, str(folder / f"{label}.png"), f"{name} {label} (closed candles up to the cutoff)",
               label_fmt=lambda b: b["lab"])
        counts[label] = len(bars)
    t = datetime.fromtimestamp(cutoff / 1000, ET)
    (folder / "case.json").write_text(json.dumps({
        "case": name, "cutoff": f"S000 {t:%H:%M} ET", "closed_candles": counts,
        "missing_data": {
            "intraday_gaps": 0,
            "weekly_chart": "not provided",
            "daily_history": f"only {counts['daily']} sessions are available; older zones cannot be seen",
            "market_index_news_sector": "not provided",
            "long_moving_averages": "not provided",
        }}, indent=1))


def freeze() -> None:
    if PLAN.exists():
        raise SystemExit(f"already frozen: plan sha256={_sha(PLAN)}")
    OUT.mkdir(parents=True, exist_ok=True)
    plan = make_plan()
    pairs = sorted(((s, c) for sess in plan["sessions"] for c in sess["cutoffs"] for s in sess["symbols"]),
                   key=lambda x: hd._h("case", *x))
    packet = OUT / "review_packet"
    shutil.rmtree(packet, ignore_errors=True)
    packet.mkdir()
    mapping = {}
    for n, (symbol, cutoff) in enumerate(pairs, 1):
        name = f"CASE-{n:02d}"
        mapping[name] = {"symbol": symbol, "cutoff_ms": cutoff}
        _packet_case(packet / name, name, symbol, cutoff)
    (packet / "README_REVIEWER.md").write_text(README)
    (packet / "V1_SCOPE.md").write_text(V1_SCOPE)
    (packet / "METHOD_EXCERPTS.md").write_text(_excerpts(), encoding="utf-8")
    zipped = Path(shutil.make_archive(str(OUT / "TradingLab_review_packet_01"), "zip", packet))
    (OUT / "review_mapping.json").write_text(json.dumps(mapping, indent=1))
    plan["review_cases"] = len(pairs)
    plan["review_packet_sha256"] = _sha(zipped)
    PLAN.write_text(json.dumps(plan, indent=1))
    PLAN.chmod(0o400)
    print(json.dumps({"plan_sha256": _sha(PLAN), "review_packet_sha256": _sha(zipped), "review_cases": len(pairs),
                      "sessions": [{k: s[k] for k in ("session_id", "focal_stratum", "steps", "rounds_per_step")}
                                   for s in plan["sessions"]]}, indent=1))


def run() -> None:
    plan = json.loads(PLAN.read_text())
    for key, path in (("knowledge_sha256", REPO / "docs" / KNOWLEDGE),
                      ("runner_sha256", REPO / "core" / "historical_investigation.py"),
                      ("controller_sha256", REPO / "core" / "claude_code_controller.py")):
        if plan[key] != _sha(path):
            raise SystemExit(f"{path.name} changed after the freeze")
    account = json.loads((Path.home() / ".claude.json").read_text()).get("oauthAccount") or {}
    if account.get("hasExtraUsageEnabled") is not False:
        raise SystemExit("paid extra usage is not verifiably off; no call made")
    ctx = ensure_role_b_context(DEFAULT_PILOT_ROOT)
    host_state = ctx.pilot_root / "host_state"
    run_root = host_state / "claude_code_runs" / "dev_research_01"
    if run_root.exists():
        raise SystemExit("run 01 already started; no retries")
    controller = ClaudeCodeController(
        model=MODEL, effort=EFFORT, max_calls=MAX_CALLS, timeout_seconds=DEADLINE_S, run_root=run_root,
        deny_roots=lambda: isolation_deny_roots(ctx.pilot_root, keep={"research_exchange"}),
        max_output_tokens_per_response=CAP)
    pre = controller.preflight()
    if not pre.get("ok"):
        raise SystemExit(f"auth preflight failed: {pre}")
    print("preflight", {k: pre.get(k) for k in ("authMethod", "apiProvider", "subscriptionType")}, "extra_usage=False")
    ctx.inputs_dir.chmod(0o755)
    results = []
    for sess in plan["sessions"]:
        manifest = [_entry(s) for s in sess["symbols"]]
        assert {e["symbol"]: e["sha256"] for e in manifest} == sess["slices"]
        journal = host_state / "research_journals" / f"{sess['session_id']}.jsonl"
        journal.parent.mkdir(parents=True, exist_ok=True)
        lab = Lab(manifest, sess["cutoffs"][0], journal, discovery_mode=True)
        host = ResearchExchangeHost(lab, ctx, sess["session_id"], manifest=manifest, max_charts_per_request=6)
        host.purge_step_artifacts(purge_requests=True)
        out = run_investigation(host, controller, steps=sess["steps"], rounds_per_step=sess["rounds_per_step"],
                                advance_minutes=ADVANCE_MIN)
        results.append(out)
        (OUT / "results.json").write_text(json.dumps(results, indent=1))
        print(json.dumps({"session": sess["session_id"], "stopped": out["stopped_reason"],
                          "decisions": out["decisions_recorded"], "calls_so_far": controller.calls_made,
                          "rounds": [r for s in out["steps"] for r in s["rounds"]]}), flush=True)
        if out["stopped_reason"] and out["stopped_reason"] != "call_budget_reached":
            break
    print("DONE calls", controller.calls_made)


if __name__ == "__main__":
    if sys.argv[1:] == ["freeze"]:
        freeze()
    elif sys.argv[1:] == ["run", "--authorized"]:
        run()
    else:
        raise SystemExit(__doc__)

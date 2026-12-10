#!/usr/bin/env python3
"""TL-ISSUE-001 MINIMUM gate: the smallest set of checks that proves, offline and at $0, that the agent can reach and request
the knowledge during real operation. Exit code 0 only if every check passes. Output: registries/knowledge_minimum_checks.json.
What it cannot prove: that a live model chooses to ask for knowledge or uses it well (needs the authorised paid pilot)."""
from __future__ import annotations

import glob
import hashlib
import importlib.util
import json
import os
import random
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "runtime"), str(ROOT / "practice"), str(ROOT / "learning"), str(ROOT / "scripts")]
from core import knowledge_library as K  # noqa: E402
from core.knowledge_loop import KnowledgeLoopTransport  # noqa: E402

HOME = Path.home()
LIB = HOME / "TradingLab_Data/knowledge_library"
checks = {}


def check(name, ok, detail):
    checks[name] = {"pass": bool(ok), **detail}


def main():
    lib = K.load_library(LIB)
    rng = random.Random(20261209)
    # C1 integrity and reachability
    bad = lib.verify_integrity()
    fetched = sum(1 for uid in lib.units if lib.fetch(uid)[0]["id"] == uid)
    sample = rng.sample(list(lib.units.values()), 400)
    found = n = 0
    for u in sample:
        tf = lib.tf[u["id"]]
        if len(tf) < 4:
            continue
        q = " ".join(sorted(tf, key=lambda t: (lib.df[t], t))[:5])
        n += 1
        found += u["id"] in [x for x, _ in lib.search(q, k=10, authorities=None, per_group_cap=10)]
    check("C1_integrity_and_reachability", not bad and fetched == len(lib.units) and found / n >= 0.97,
          {"units": len(lib.units), "slice_mismatches": len(bad), "fetch_ok": fetched, "self_findable_top10_pct": round(100 * found / n, 1)})
    # C2 authority separation
    qs = [" ".join(u["text"].split()[:7]) for u in rng.sample([u for u in lib.units.values() if len(u["text"].split()) > 8], 150)]
    leaked = sum(1 for q in qs for uid, _ in lib.search(q, k=5) if lib.units[uid]["authority"] not in K.DEFAULT_AUTHORITIES)
    from core.ai_decision_provider import build_ai_prompt, build_blinded_ai_payload, AIDecisionProvider, OfflineReplayTransport, estimate_tokens
    from core.deterministic_engine import evaluate_v1_setup
    from core.test_ai_decision_provider import _envelope, _valid_ai_payload as _legacy_payload
    from core.role_aware_fixtures import v3_from_legacy
    _valid_ai_payload = lambda d: v3_from_legacy(_legacy_payload(d))    # TL-ISSUE-003: role-aware v3 fixture (NO_TRADE only)
    from core.test_v1_integration import _build_synthetic_fakey_market
    mkt, cutoff = _build_synthetic_fakey_market("SYN_MIN")
    frames = mkt.causal_frames(cutoff)
    payload = build_blinded_ai_payload("SYN_MIN", frames, cutoff, ltf_frame=15)
    ctx = K.knowledge_context(lib, payload, budget_tokens=3000, token_fn=estimate_tokens)
    ext = lib.search("RAY-L001", k=5, authorities=None)
    check("C2_authority_separation", leaked == 0 and all(u["authority"] in K.DEFAULT_AUTHORITIES for u in ctx["units"]),
          {"default_searches": len(qs), "non_AA_results_in_default_searches": leaked, "default_prompt_authorities": sorted({u["authority"] for u in ctx["units"]}),
           "units_by_authority": dict(Counter(u["authority"] for u in lib.units.values()))})
    # C3 exam protection (tweets and group messages)
    from holdout_guard import HoldoutGuard
    guard = HoldoutGuard.load(HOME / "TradingLab_Data/manifests/holdout_exclusions_v1.json")
    man = json.loads((HOME / "TradingLab_Data/manifests/tweet_exclusions_v1.json").read_text())
    hs, salt = set(man["excluded_tweet_id_hashes"]), man["salt"]
    split = json.loads((HOME / "TradingLab_Data/manifests/TradingLab_X_split_v71.json").read_text())["records"]
    stem_split = {Path(r["filename"]).stem: r["split"] for r in split}
    tweets = {str(t["id"]): t for t in json.loads(Path(glob.glob(str(HOME / "Downloads/twitter-UserTweets-*.json"))[0]).read_text())}
    tw = [u for u in lib.units.values() if u["kind"] == "verbatim_tweet"]
    tv = sum(1 for u in tw if hashlib.sha256(f"{salt}:{u['tweet_id']}".encode()).hexdigest() in hs
             or any(stem_split.get(s, "unknown") != "learning" for s in re.findall(r"/media/([\w\-]+)", json.dumps(tweets[u["tweet_id"]].get("media") or []))))
    mv = sum(1 for u in lib.units.values() if u["kind"] == "verbatim_group_message" and guard.is_held_out_id(u["msg_id"]))
    check("C3_exam_protection", tv == 0 and mv == 0, {"tweet_units": len(tw), "tweet_exposure_violations": tv, "group_messages_held_out_indexed": mv})
    # C4 request channel through the real provider (offline scripted model)
    class Seq:
        def __init__(self, o):
            self.o, self.calls = list(o), []

        def complete(self, r):
            self.calls.append(json.loads(json.dumps(r)))
            return self.o.pop(0)

    obs = evaluate_v1_setup("SYN_MIN", frames, cutoff, ltf_frame=15)
    gold = rng.choice([u for u in lib.units.values() if u["authority"] == K.AA_ORIGINAL and u["source"] == "aa_lessons_1_5_raw" and len(u["text"].split()) > 12])
    frag = " ".join(gold["text"].split()[3:9])
    ext_u = next(u for u in lib.units.values() if u["authority"] == K.EXTERNAL and len(u["text"].split()) > 10)
    ext_frag = " ".join(ext_u["text"].split()[:7])
    ask = _envelope({"knowledge_requests": [{"op": "search", "query": frag}, {"op": "search", "query": ext_frag, "all_authorities": True}, {"op": "fetch", "unit_id": gold["id"], "before": 1, "after": 1}]})
    inner = Seq([ask, _envelope(_valid_ai_payload("NO_TRADE"))])
    prov = AIDecisionProvider(transport=KnowledgeLoopTransport(inner, lib, allow_unmetered_rounds=True))
    prov.decide_with_frames(obs, frames, case_key=f"SYN_MIN:{cutoff}")
    served = json.loads(inner.calls[1]["messages"][-1]["content"].split("\n", 1)[1])
    units_served = [r for x in served for r in x["results"] if isinstance(r, dict) and r.get("unit_id")]
    exact = all(r["text"] == lib.units[r["unit_id"]]["text"] for r in units_served)
    refused = False
    try:
        KnowledgeLoopTransport(Seq([ask, _envelope(_valid_ai_payload("NO_TRADE"))]), lib).complete({"case_key": "k", "messages": [{"role": "user", "content": "x"}]})
    except Exception as e:  # noqa: BLE001
        refused = type(e).__name__ == "InferenceAuthorizationError"
    check("C4_request_channel", prov.audit_log[0]["valid_schema"] and exact and gold["id"] in {r["unit_id"] for r in units_served} and any(r["authority"] == K.EXTERNAL for r in units_served) and refused,
          {"decision_valid": prov.audit_log[0]["valid_schema"], "units_served": len(units_served), "all_exact": exact, "gold_lesson_unit_served": gold["id"] in {r["unit_id"] for r in units_served},
           "external_source_served_with_label": any(r["authority"] == K.EXTERNAL for r in units_served), "extra_round_refused_without_budget_hook": refused})
    # C5 live agent default-on vs frozen
    data = HOME / "TradingLab_Data/market_data/AAPL_5m_20261123_20261125.json"
    runs = {}
    for label, extra in (("default_on", []), ("frozen", ["--frozen"])):
        d = Path(tempfile.mkdtemp()) / "r"
        r = subprocess.run([sys.executable, str(ROOT / "runtime/agent.py"), "--data", str(data), "--out", str(d), "--advances", "3", "--headless", *extra], capture_output=True, text=True, cwd=str(ROOT))
        ev = [json.loads(l) for l in (d / "events.jsonl").read_text().splitlines()]
        rep = json.loads((d / "report.json").read_text())
        runs[label] = {"rc": r.returncode, "events": len(ev), "decisions": json.dumps(rep.get("decisions"), sort_keys=True),
                       "aa_original_hits": sum(1 for e in ev if e["action"] == "KNOWLEDGE_SEARCH" for h in e["evidence"]["hits"] if h["authority"] == "AA_ORIGINAL")}
    check("C5_live_agent", runs["default_on"]["rc"] == 0 and runs["default_on"]["aa_original_hits"] > 0 and runs["frozen"]["aa_original_hits"] == 0 and runs["default_on"]["decisions"] == runs["frozen"]["decisions"],
          {"default_on_events": runs["default_on"]["events"], "frozen_events": runs["frozen"]["events"], "aa_original_hits_default_on": runs["default_on"]["aa_original_hits"], "decisions_identical": runs["default_on"]["decisions"] == runs["frozen"]["decisions"]})
    # C6 frozen V1 prompt byte-identical
    base_src = subprocess.run(["git", "-C", str(ROOT), "show", "a8662c3:core/ai_decision_provider.py"], capture_output=True, text=True, check=True).stdout
    tmp = ROOT / "core" / "_ai_provider_base.py"
    tmp.write_text(base_src)
    try:
        spec = importlib.util.spec_from_file_location("core._ai_provider_base", tmp)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        same = mod.build_ai_prompt(mod.build_blinded_ai_payload("SYN_MIN", frames, cutoff, ltf_frame=15)) == build_ai_prompt(payload)
    finally:
        tmp.unlink(missing_ok=True)
    check("C6_frozen_v1_prompt_identical", same, {"compared_with_commit": "a8662c3"})
    # C7 existing suites
    suites = {}
    for d in ("core", "runtime", "practice"):
        r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", d, "-p", "test_*.py"], capture_output=True, text=True, cwd=str(ROOT), env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        suites[d] = (r.stderr.strip().splitlines() or [""])[-1] if r.returncode else next((l for l in r.stderr.splitlines() if l.startswith("OK")), "OK")
        suites[d + "_rc"] = r.returncode
    check("C7_existing_test_suites", all(suites[d + "_rc"] == 0 for d in ("core", "runtime", "practice")), suites)
    out = {"all_pass": all(c["pass"] for c in checks.values()), "checks": checks,
           "not_proven": "that a live model decides to request knowledge or uses it well; needs the owner-authorised paid pilot (about 3 calls, worst case under 0.05 USD)"}
    (ROOT / "registries/knowledge_minimum_checks.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({k: v["pass"] for k, v in checks.items()}), "ALL PASS" if out["all_pass"] else "FAILED")
    sys.exit(0 if out["all_pass"] else 1)


if __name__ == "__main__":
    main()

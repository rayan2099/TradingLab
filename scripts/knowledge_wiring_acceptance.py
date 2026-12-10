#!/usr/bin/env python3
"""TL-ISSUE-001 acceptance measurements on the real private library. Aggregate output only (no source text) to
registries/knowledge_wiring_acceptance.json. No model call, no network. DeepSeek verifies independently afterwards."""
from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "runtime"), str(ROOT / "practice"), str(ROOT / "learning"), str(ROOT / "scripts")]
from core import knowledge_library as K  # noqa: E402

HOME = Path.home()
LIB_DIR = Path(os.environ.get("TRADINGLAB_KNOWLEDGE_DIR", HOME / "TradingLab_Data/knowledge_library"))
CVR = (ROOT / "docs/CANDLES_VOLUME_RULES.md").read_text(encoding="utf-8").split("\n")
K5, STOP = 5, set()

# Independent sample: claims written by the second-pass auditor (DeepSeek), each with the CVR line it cited.
# Query = the auditor's own wording (English); gold = the cited line. Diverse: patterns, divergence, zones, anchors, Mod vs teacher.
CLAIMS = [
    ("shooting star geometry: long upper wick, small body at the bottom", 242, "AA"),
    ("shooting star is completed by a close below it", 242, "AA"),
    ("doji: body small versus the wicks, close below completes it", 244, "AA"),
    ("bullish doji in a buyer zone then a close above it", 402, "AA"),
    ("negative divergence price higher or equal top while RSI makes lower or equal top", 241, "AA"),
    ("how close two tops must be for a divergence, not given", 424, "ENG"),
    ("positive divergence price lower low while RSI higher low, entry on a close above", 175, "AA"),
    ("divergence is supporting evidence only for guidance, not an entry pattern", 194, "AA"),
    ("pin bar colour does not matter", 191, "AA"),
    ("seller zone drawn from the previous close to the high not the full range", 253, "AA"),
    ("prominent buying candle that price rose from then came back to", 92, "AA"),
    ("broken previous high becomes a buyer zone, mark the top's high and low", 93, "AA"),
    ("a zone can give several separate trades, one failed pattern does not cancel the zone", 411, "AA"),
    ("zone touched many times is weaker, partial invalidation", 425, "AA"),
    ("support visited many times becomes fragile and easier to break", 551, "MOD"),
    ("do not open trades against tops, a top visited for the first time, check negative divergence", 604, "AA"),
    ("find a market-maker zone on a higher timeframe, wait for price to return, enter on an intraday pattern", 21, "AA"),
    ("every example in lesson 3 has the 15 minute pattern forming inside the higher timeframe zone", 159, "AA"),
    ("divergence is a filter or score only, never an entry by itself", 370, "ENG"),
]
V1_SCOPE = {92, 93, 253, 411, 425, 604, 21, 159}   # claims about zones and entry: inside the V1 prompt's scope


def toks(text):
    return {t for t in K.tokens(re.sub(r"[`*|#_>-]", " ", text)) if len(t) >= 3}


def covers(unit_text, gold):
    g = toks(gold)
    return len(g & toks(unit_text)) / max(1, len(g)) >= 0.5


def hit(lib, uid, line, gold):
    u = lib.units[uid]
    if u["source"] == "cvr" and u["line"] - 1 <= line <= u["line_end"] + 1:
        return True
    return covers(u["text"], gold)


def main():
    out = {"library_dir": "~/TradingLab_Data/knowledge_library (private)"}
    lib = K.load_library(LIB_DIR)
    inv = json.loads((LIB_DIR / "inventory.json").read_text())
    out["inventory"] = {"units": inv["units"], "linked": [{k: v for k, v in x.items() if k != "note"} for x in inv["linked"]], "not_linked": inv["not_linked"]}
    out["units_by_authority"] = dict(Counter(u["authority"] for u in lib.units.values()))

    # ---- A reachability
    fetched = sum(1 for uid in lib.units if lib.fetch(uid)[0]["id"] == uid)
    rare = {}
    sample_fail = defaultdict(int)
    tested = Counter()
    found = Counter()
    for uid, u in lib.units.items():
        tf = lib.tf[uid]
        if len(tf) < 4:
            continue
        q = " ".join(sorted(tf, key=lambda t: (lib.df[t], t))[:5])
        tested[u["source"]] += 1
        got = {x for x, _ in lib.search(q, k=10, authorities=None, per_group_cap=10)}
        if uid in got:
            found[u["source"]] += 1
    out["reachability"] = {"units": len(lib.units), "fetch_by_id_ok": fetched,
                           "indexed_in_postings": len({uid for ps in lib.postings.values() for uid in ps}),
                           "self_findability_top10": {s: {"tested": tested[s], "found": found[s], "rate": round(found[s] / tested[s], 3)} for s in sorted(tested)},
                           "overall_self_findability": round(sum(found.values()) / max(1, sum(tested.values())), 3)}

    # ---- B text integrity
    import sqlite3
    bad_slices = lib.verify_integrity()
    con = sqlite3.connect((HOME / "Downloads/TradingLab_v03/research.sqlite").resolve().as_uri() + "?mode=ro", uri=True)
    db = {i: t for i, t in con.execute("SELECT id,text FROM messages")}
    con.close()
    msg_bad = [uid for uid, u in lib.units.items() if u["kind"] == "verbatim_group_message" and db.get(u["msg_id"]) != u["text"]]
    reg = {r["id"]: r for r in json.loads((ROOT / "research/COURSE_RULE_REGISTRY_V08.json").read_text())["rules"]}
    reg_bad = [uid for uid, u in lib.units.items() if uid.startswith("REG.") and not all(str(reg[u["rule_ids"][0]].get(k)) in u["text"] for k in ("term", "condition", "qualification") if reg[u["rule_ids"][0]].get(k))]
    openers = [u for u in lib.units.values() if u["text"].lstrip().startswith(K.CONTRAST_OPENERS)]
    out["integrity"] = {"units_checked_against_source_slice": sum(1 for u in lib.units.values() if u["source"] in lib.source_texts),
                        "slice_mismatches": len(bad_slices), "group_message_units": sum(1 for u in lib.units.values() if u["kind"] == "verbatim_group_message"),
                        "group_message_mismatches_vs_database": len(msg_bad), "registry_field_mismatches": len(reg_bad),
                        "units_opening_with_contrast_or_exception_cue": len(openers),
                        "of_which_with_previous_unit_linked": sum(1 for u in openers if u["prev"] or u["kind"] == "verbatim_group_message"),
                        "units_containing_exception_cue": sum(1 for u in lib.units.values() if u["has_exception_cue"])}
    # held-out / reserved check
    from holdout_guard import HoldoutGuard
    guard = HoldoutGuard.load(HOME / "TradingLab_Data/manifests/holdout_exclusions_v1.json")
    reserved = {json.loads(l)["id"] for l in (HOME / "Downloads/TradingLab_v03/knowledge_v10_run02/classification.jsonl").open() if json.loads(l).get("tier") == "reserved_split"}
    ids = [u["msg_id"] for u in lib.units.values() if u["kind"] == "verbatim_group_message"]
    out["protected_content_check"] = {"indexed_group_messages": len(ids), "held_out_by_guard": sum(guard.is_held_out_id(i) for i in ids),
                                      "in_reserved_split": sum(i in reserved for i in ids),
                                      "parent_text_from_held_out": sum(1 for u in lib.units.values() if u.get("parent_text") and u.get("reply_to") and (guard.is_held_out_id(u["reply_to"]) or u["reply_to"] in reserved))}

    # ---- C independent before/after retrieval
    registry_only = K.Library([u for u in lib.units.values() if u["id"].startswith("REG.")], {}, lib.expansions)
    v1_bundle = [u for u in registry_only.units.values() if u["rule_ids"][0] in __import__("core.ai_decision_provider", fromlist=["x"]).V1_METHODOLOGY_RULE_IDS]
    rows, b_before_prompt, b_before_47, b_after = [], 0, 0, 0
    top1 = 0
    per_cat = defaultdict(lambda: [0, 0])
    mod_ok = None
    for q, line, cat in CLAIMS:
        gold = CVR[line - 1]
        before_prompt = any(covers(u["text"], gold) for u in v1_bundle)
        h47 = registry_only.search(q, k=K5, authorities=None)
        before_47 = any(hit(registry_only, uid, line, gold) for uid, _ in h47)
        full = lib.search(q, k=K5, authorities=None, per_group_cap=3)
        after = any(hit(lib, uid, line, gold) for uid, _ in full)
        top1 += bool(full and hit(lib, full[0][0], line, gold))
        auth_hit = next((lib.units[uid]["authority"] for uid, _ in full if hit(lib, uid, line, gold)), None)
        default_hit = any(hit(lib, uid, line, gold) for uid, _ in lib.search(q, k=K5, per_group_cap=3))
        b_before_prompt += before_prompt
        b_before_47 += before_47
        b_after += after
        per_cat[cat][0] += after
        per_cat[cat][1] += 1
        rows.append({"claim": q, "gold_cvr_line": line, "claim_class": cat, "before_v1_prompt_bundle": before_prompt, "before_47_rule_retrieval_top5": before_47,
                     "after_library_top5": after, "authority_of_gold_hit": auth_hit, "hit_in_default_aa_only_search": default_hit})
    n = len(CLAIMS)
    out["independent_sample"] = {"n": n, "source_of_sample": "claims and cited lines written by the second-pass auditor (DeepSeek), independent of the index build",
                                 "metric": "gold line covered by a returned unit (same CVR line range or >=50% of its distinctive tokens)",
                                 "before_v1_prompt_fixed_bundle": b_before_prompt, "before_47_rule_retrieval_top5": b_before_47,
                                 "after_library_top5": b_after, "after_library_top1": top1,
                                 "after_by_class": {k: f"{v[0]}/{v[1]}" for k, v in per_cat.items()}, "items": rows}
    # authority separation on the Mod claim
    mod_row = next(r for r in rows if r["gold_cvr_line"] == 551)
    out["authority_separation"] = {"mod_claim_hit_authority_when_all_authorities": mod_row["authority_of_gold_hit"],
                                   "mod_claim_returned_in_default_aa_only_search": mod_row["hit_in_default_aa_only_search"]}

    # ---- D rule-gold regression (existing semantic cases)
    import retrieval
    cases = json.loads((ROOT / "research/SEMANTIC_TEST_CASES_V08.json").read_text())
    g_before = g_after = g_after_all = 0
    for c in cases:
        gold = set(c["rule_ids"])
        ranked = [cid for cid, _, _ in retrieval.retrieve(c["scenario"], context=None)[:K5]]
        g_before += bool(gold & set(ranked))
        hits = lib.search(c["scenario"], k=K5, concept_ids=[], authorities=None)
        got = set()
        for uid, _ in hits:
            got |= set(lib.units[uid].get("rule_ids", []))
        # library retrieval + the existing concept retriever's ids as boost (the wired configuration)
        boosted = lib.search(c["scenario"], k=K5, concept_ids=ranked[:3], authorities=None)
        got2 = set()
        for uid, _ in boosted:
            got2 |= set(lib.units[uid].get("rule_ids", []))
        g_after += bool(gold & got)
        g_after_all += bool(gold & (got | set(ranked)))
    out["rule_gold_regression"] = {"cases": len(cases), "existing_concept_retriever_top5_hits": g_before, "library_alone_hits": g_after, "union_existing_retriever_and_library_hits": g_after_all}

    # ---- E multi-source retrieval
    mq = ["stop loss maximum three percent from entry", "volume candle close above its high", "fakey false break mother candle", "buyer zone broken high resistance becomes support",
          "الدايفرجنس والمؤشر", "منطقة المشتري والدخول", "كميات عالية", "وقف الخسارة"]
    ms = []
    for q in mq:
        r = lib.search(q, k=8, authorities=None, per_source_cap=3, per_group_cap=2)
        ms.append({"query": q, "sources": sorted({lib.units[u]["source"] for u, _ in r}), "authorities": sorted({lib.units[u]["authority"] for u, _ in r})})
    out["multi_source"] = {"queries": ms, "min_sources_per_query": min(len(m["sources"]) for m in ms), "all_queries_have_3plus_sources": all(len(m["sources"]) >= 3 for m in ms)}

    # ---- F info outside the 47 rules reaches the actual model request (real provider path, offline transport)
    from core.ai_decision_provider import AIDecisionProvider, OfflineReplayTransport, V1_METHODOLOGY_RULE_IDS, build_ai_prompt, estimate_tokens, PROPOSED_INFERENCE_SPEC
    from core.deterministic_engine import evaluate_v1_setup
    from core.test_ai_decision_provider import _envelope, _valid_ai_payload as _legacy_payload
    from core.role_aware_fixtures import v3_from_legacy
    _valid_ai_payload = lambda d: v3_from_legacy(_legacy_payload(d))   # TL-ISSUE-003: developed path answers in the role-aware contract
    from core.test_v1_integration import _build_synthetic_fakey_market
    mkt, cutoff = _build_synthetic_fakey_market("SYN_ACC")
    frames = mkt.causal_frames(cutoff)
    obs = evaluate_v1_setup("SYN_ACC", frames, cutoff, ltf_frame=15)
    key = f"SYN_ACC:{cutoff}"
    tr = OfflineReplayTransport({key: _envelope(_valid_ai_payload("ENTER"))})
    prov = AIDecisionProvider(transport=tr, knowledge_library=lib)
    prov.decide_with_frames(obs, frames, case_key=key)
    def _strings(o):
        if isinstance(o, str):
            yield o
        elif isinstance(o, dict):
            for v in o.values():
                yield from _strings(v)
        elif isinstance(o, list):
            for v in o:
                yield from _strings(v)
    sent = max(_strings(tr.calls[0]), key=len)   # the prompt string of the request
    ids = prov.audit_log[0]["knowledge_unit_ids"]
    non47 = [i for i in ids if not i.startswith("REG.")]
    in_request = [i for i in ids if json.dumps(lib.units[i]["text"], ensure_ascii=False)[1:-1] in sent]
    payload_real = __import__("core.ai_decision_provider", fromlist=["x"]).build_blinded_ai_payload("SYN_ACC", frames, cutoff, ltf_frame=15)
    prompt_with = tr.calls[0]
    base_prompt = build_ai_prompt(__import__("core.ai_decision_provider", fromlist=["x"]).build_blinded_ai_payload("SYN_ACC", frames, cutoff, ltf_frame=15))
    out["prompt_delivery"] = {"units_in_model_request": len(ids), "request_prompt_chars": len(sent), "units_outside_the_47_rule_registry": len(non47),
                              "by_source": dict(Counter(lib.units[i]["source"] for i in ids)), "by_authority": dict(Counter(lib.units[i]["authority"] for i in ids)),
                              "units_whose_exact_text_is_in_the_request": len(in_request), "all_units_exact": len(in_request) == len(ids),
                              "prompt_chars_default": len(base_prompt), "request_chars_with_knowledge": len(sent),
                              "estimated_input_tokens_with_knowledge": estimate_tokens(sent), "max_input_tokens": PROPOSED_INFERENCE_SPEC["max_input_tokens_per_request"],
                              "omitted_unit_ids_count": len(prov.audit_log[0]["knowledge_omitted_unit_ids"]),
                              "v1_fixed_bundle_rules_before": len(V1_METHODOLOGY_RULE_IDS), "base_prompt_estimated_tokens": estimate_tokens(base_prompt), "knowledge_token_budget": prov.knowledge_budget_tokens}
    # gold delivery for V1-scope claims through the real prompt context (before = fixed bundle)
    ctx = K.knowledge_context(lib, payload_real, budget_tokens=prov.knowledge_budget_tokens, token_fn=estimate_tokens)
    texts = [u["text"] for u in ctx["units"]]
    deliv = []
    for q, line, cat in CLAIMS:
        gold = CVR[line - 1]
        deliv.append({"gold_cvr_line": line, "v1_scope": line in V1_SCOPE, "delivered_in_default_v1_prompt_now": any(covers(t, gold) for t in texts),
                      "delivered_before": any(covers(u["text"], gold) for u in v1_bundle)})
    out["prompt_gold_delivery"] = {"v1_scope_claims": sum(d["v1_scope"] for d in deliv), "delivered_now_v1_scope": sum(d["delivered_in_default_v1_prompt_now"] for d in deliv if d["v1_scope"]),
                                   "delivered_before_v1_scope": sum(d["delivered_before"] for d in deliv if d["v1_scope"]),
                                   "delivered_now_all": sum(d["delivered_in_default_v1_prompt_now"] for d in deliv), "delivered_before_all": sum(d["delivered_before"] for d in deliv),
                                   "note": "claims outside the V1 pattern scope (shooting star, doji, divergence) are not pushed into the V1 prompt by design; they are reachable by search/fetch", "items": deliv}

    # ---- G regression
    tmp = ROOT / "core" / "_ai_provider_base.py"
    base_src = subprocess.run(["git", "-C", str(ROOT), "show", "a8662c3:core/ai_decision_provider.py"], capture_output=True, text=True, check=True).stdout
    tmp.write_text(base_src)
    try:
        spec = importlib.util.spec_from_file_location("core._ai_provider_base", tmp)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        payload = mod.build_blinded_ai_payload("SYN_ACC", frames, cutoff, ltf_frame=15)
        identical = mod.build_ai_prompt(payload) == build_ai_prompt(payload)
    finally:
        tmp.unlink(missing_ok=True)
    out["regression"] = {"default_prompt_byte_identical_to_a8662c3": bool(identical)}
    data = HOME / "TradingLab_Data/market_data/AAPL_5m_20261123_20261125.json"
    if data.exists():
        import agent as A
        from terminal import load
        rows_, sha_ = load(data)
        heads = {}
        for label, kn in (("without_library", None), ("with_library", lib)):
            d = Path(tempfile.mkdtemp()) / "r"
            ag = A.Agent(A.Platform(rows_, sha_, 78), d, [], 3, knowledge=kn)
            while not ag.done:
                ag.step()
            rep = json.loads((d / "report.json").read_text())
            heads[label] = {"decisions": rep["decisions"], "events": len(ag.events), "knowledge_events": sum(e["action"].startswith("KNOWLEDGE") for e in ag.events),
                            "aa_hits_in_first_search": next(([h["authority"] for h in e["evidence"]["hits"]] for e in ag.events if e["action"] == "KNOWLEDGE_SEARCH"), None)}
        out["regression"]["agent_decisions_identical_with_and_without_library"] = heads["without_library"]["decisions"] == heads["with_library"]["decisions"]
        out["regression"]["agent_events"] = {k: {kk: vv for kk, vv in v.items() if kk != "decisions"} for k, v in heads.items()}
    # ---- H on-demand requests through the isolated loop wrapper (frozen V1 prompt/schema untouched)
    from core.knowledge_loop import KnowledgeLoopTransport

    class Scripted:
        def __init__(self, outs):
            self.outs, self.calls = list(outs), []

        def complete(self, req):
            self.calls.append(json.loads(json.dumps(req)))
            return self.outs.pop(0)

    ask = _envelope({"knowledge_requests": [{"op": "search", "query": "الفيكي باترن شمعة الأم"}, {"op": "search", "query": "stop loss below the pattern low", "all_authorities": True},
                                           {"op": "provenance", "unit_id": next(uid for uid, c in lib.cites.items() if c["indexed"])}]})
    inner = Scripted([ask, _envelope(_valid_ai_payload("ENTER"))])
    loop = KnowledgeLoopTransport(inner, lib, max_rounds=2, allow_unmetered_rounds=True)
    prov2 = AIDecisionProvider(transport=loop)
    dec = prov2.decide_with_frames(obs, frames, case_key=key)
    second = inner.calls[1]["messages"][-1]["content"]
    served = json.loads(second.split("\n", 1)[1])
    served_units = [r for x in served for r in x["results"] if isinstance(r, dict) and r.get("unit_id")]
    exact = sum(1 for r in served_units if r["text"] == lib.units[r["unit_id"]]["text"])
    out["request_channel"] = {"calls_to_model": len(inner.calls), "decision_parsed": dec.decision, "valid_schema": prov2.audit_log[0]["valid_schema"],
                              "units_served_on_request": len(served_units), "units_exact_text": exact, "sources_served": sorted({r["source"] for r in served_units}),
                              "authorities_served": sorted({r["authority"] for r in served_units}),
                              "units_outside_47_rules": sum(1 for r in served_units if not r["unit_id"].startswith("REG.")),
                              "first_prompt_identical_to_frozen_plus_protocol": inner.calls[0]["messages"][0]["content"].startswith(base_prompt),
                              "refuses_unmetered_extra_round_by_default": None}
    from core.ai_decision_provider import InferenceAuthorizationError
    try:
        KnowledgeLoopTransport(Scripted([ask, _envelope(_valid_ai_payload("ENTER"))]), lib).complete({"case_key": "k", "messages": [{"role": "user", "content": "x"}]})
        out["request_channel"]["refuses_unmetered_extra_round_by_default"] = False
    except InferenceAuthorizationError:
        out["request_channel"]["refuses_unmetered_extra_round_by_default"] = True

    # ---- I default-on live agent vs frozen baseline (CLI entry point)
    if data.exists():
        res_dirs = {}
        for label, extra in (("default_on", []), ("frozen", ["--frozen"])):
            d = Path(tempfile.mkdtemp()) / "r"
            env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
            r = subprocess.run([sys.executable, str(ROOT / "runtime/agent.py"), "--data", str(data), "--out", str(d), "--advances", "3", "--headless", *extra], capture_output=True, text=True, env=env, cwd=str(ROOT))
            ev = [json.loads(l) for l in (d / "events.jsonl").read_text().splitlines()] if (d / "events.jsonl").exists() else []
            rep = json.loads((d / "report.json").read_text()) if (d / "report.json").exists() else {}
            res_dirs[label] = {"decisions_identical_key": json.dumps(rep.get("decisions"), sort_keys=True)[:0] or hash(json.dumps(rep.get("decisions"), sort_keys=True)), "returncode": r.returncode, "events": len(ev), "knowledge_events": sum(e.get("action", "").startswith("KNOWLEDGE") for e in ev), "stderr_tail": r.stderr[-200:]}
        out["live_agent_default"] = res_dirs
        out["live_agent_default"]["decisions_identical"] = res_dirs["default_on"].pop("decisions_identical_key") == res_dirs["frozen"].pop("decisions_identical_key")
    p = ROOT / "registries/knowledge_wiring_acceptance.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(json.dumps({k: v for k, v in out.items() if k in ("reachability", "integrity", "protected_content_check", "authority_separation", "rule_gold_regression", "multi_source", "prompt_delivery", "regression")}, ensure_ascii=False, indent=1)[:6000])
    print(json.dumps({k: v for k, v in out["independent_sample"].items() if k != "items"}, ensure_ascii=False, indent=1))
    print(json.dumps({k: v for k, v in out["prompt_gold_delivery"].items() if k != "items"}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

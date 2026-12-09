#!/usr/bin/env python3
"""TL-ISSUE-001: compare an owner-supplied lessons transcript with the indexed one, measure what is new, flag possible
transcription errors WITHOUT correcting them, and prove retrieval of the whole text. Public output is aggregate only
(registries/lesson_source_comparison.json); anything with transcript text goes to the private knowledge directory."""
from __future__ import annotations

import json
import os
import random
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "runtime"), str(ROOT / "practice"), str(ROOT / "scripts")]
from core import knowledge_library as K  # noqa: E402

LIB = Path(os.environ.get("TRADINGLAB_KNOWLEDGE_DIR", Path.home() / "TradingLab_Data/knowledge_library"))
NEW = Path(sys.argv[1]) if len(sys.argv) > 1 else LIB / "sources/owner_message_lessons_1-5_2026-12-09.md"
OLD = LIB / "sources/abu_abdullah_lessons_1-5_raw.md"


def words(t):
    return [w for w in K.tokens(t)]


def edit1(a, b):
    if abs(len(a) - len(b)) > 1 or a == b:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    s, l = (a, b) if len(a) < len(b) else (b, a)
    i = 0
    while i < len(s) and s[i] == l[i]:
        i += 1
    return s[i:] == l[i + 1:]


def main():
    new, old = NEW.read_text(encoding="utf-8"), OLD.read_text(encoding="utf-8")
    anchor = old.split("\n")[1][:60]
    cut = new.find(anchor)
    preface, body = new[:cut], new[cut:]
    old_body = old[old.find(anchor):]
    # paragraph level
    np_, op_ = [p for p in body.split("\n") if p.strip()], [p for p in old_body.split("\n") if p.strip()]
    os_ = Counter(op_)
    exact = sum(1 for p in np_ if os_[p] > 0)
    # word-shingle containment both ways (order-insensitive, 6-grams)
    def sh(t, n=6):
        w = words(t)
        return Counter(tuple(w[i:i + n]) for i in range(len(w) - n + 1)), len(w)
    ns, nw = sh(body)
    osh, ow = sh(old_body)
    in_old = sum(min(c, osh[g]) for g, c in ns.items())
    in_new = sum(min(c, ns[g]) for g, c in osh.items())
    res = {"new_file_chars": len(new), "preface_chars_owner_instructions_not_knowledge": len(preface), "new_transcript_chars": len(body), "old_transcript_chars": len(old_body),
           "new_transcript_words": nw, "old_transcript_words": ow,
           "paragraphs_new": len(np_), "paragraphs_identical_to_indexed": exact, "paragraph_identity_pct": round(100 * exact / len(np_), 2),
           "body_identical_string": body.strip() == old_body.strip(),
           "shingle6_share_of_new_found_in_indexed_pct": round(100 * in_old / max(1, sum(ns.values())), 2),
           "shingle6_share_of_indexed_found_in_new_pct": round(100 * in_new / max(1, sum(osh.values())), 2),
           "new_knowledge_chars_beyond_indexed": 0 if body.strip() == old_body.strip() else None,
           "missing_from_new_chars_vs_indexed": 0 if body.strip() == old_body.strip() else None}
    # coverage: how much of the owner's transcript text sits inside indexed units (exact slices)
    lib = K.load_library(LIB)
    units = [u for u in lib.units.values() if u["source"] == "aa_lessons_1_5_raw" and u["kind"] != "owner_note" and u["text"].strip()]
    cov = [False] * len(body)
    pos = 0
    found_units = 0
    for u in sorted(units, key=lambda u: u["start"]):
        i = body.find(u["text"], max(0, pos - 5000))
        if i < 0:
            i = body.find(u["text"])
        if i >= 0:
            found_units += 1
            for j in range(i, i + len(u["text"])):
                cov[j] = True
            pos = i
    nonws = [i for i, ch in enumerate(body) if not ch.isspace()]
    res["availability"] = {"units": len(units), "units_whose_exact_text_is_in_the_owner_file": found_units,
                           "owner_file_non_whitespace_chars_inside_units_pct": round(100 * sum(cov[i] for i in nonws) / len(nonws), 3),
                           "chars_not_in_any_unit": sum(1 for i in nonws if not cov[i])}
    # retrieval proof: 400 random 6-word fragments from the owner's file; gold = the unit containing the fragment
    rng = random.Random(20261209)
    ws = [(m.group(0), m.start()) for m in re.finditer(r"\S+", body)]
    def gold_of(frag):
        return next((u["id"] for u in units if frag in u["text"]), None)
    trials, hit1, hit5, ctx_ok = 0, 0, 0, 0
    miss = []
    for _ in range(400):
        i = rng.randrange(0, len(ws) - 12)
        frag = " ".join(w for w, _ in ws[i + 3:i + 9])
        g = gold_of(frag)
        if not g:
            continue
        trials += 1
        got = [uid for uid, _ in lib.search(frag, k=5, authorities=(K.AA_ORIGINAL,), per_group_cap=5)]
        hit1 += bool(got and got[0] == g)
        hit5 += g in got
        if g not in got:
            miss.append(g)
        chain = lib.fetch(g, before=1, after=1)
        ctx_ok += (chain[[c["id"] for c in chain].index(g)]["text"] in body) and all(c["text"] in body for c in chain)
    res["retrieval_6word_fragments"] = {"trials": trials, "hit@1": hit1, "hit@5": hit5, "recall@1_pct": round(100 * hit1 / trials, 1), "recall@5_pct": round(100 * hit5 / trials, 1),
                                        "neighbour_context_exact_in_owner_file": ctx_ok}
    # real run path: scripted request loop and default prompt context
    from core.knowledge_loop import KnowledgeLoopTransport, KnowledgeTools
    served_ok = served_n = 0
    tools = KnowledgeTools(lib, k=3)
    for _ in range(60):
        i = rng.randrange(0, len(ws) - 12)
        frag = " ".join(w for w, _ in ws[i + 3:i + 9])
        g = gold_of(frag)
        if not g:
            continue
        out = tools.execute([{"op": "search", "query": frag}])[0]["results"]
        served_n += 1
        served_ok += any(r.get("unit_id") == g and r["text"] in body for r in out)
    res["request_tool_search"] = {"trials": served_n, "gold_served_with_exact_text": served_ok}

    # real run paths: (1) the V1 provider through the request-loop wrapper, (2) the live agent CLI (default-on)
    import subprocess, tempfile
    from core.ai_decision_provider import AIDecisionProvider
    from core.deterministic_engine import evaluate_v1_setup
    from core.test_ai_decision_provider import _envelope, _valid_ai_payload
    from core.test_v1_integration import _build_synthetic_fakey_market

    class Seq:
        def __init__(self, o):
            self.o, self.calls = list(o), []

        def complete(self, r):
            self.calls.append(json.loads(json.dumps(r)))
            return self.o.pop(0)

    prov_ok = prov_n = 0
    for k in range(5):
        i = rng.randrange(0, len(ws) - 12)
        frag = " ".join(w for w, _ in ws[i + 3:i + 9])
        g = gold_of(frag)
        if not g:
            continue
        m, c = _build_synthetic_fakey_market(f"SYN_L{k}")
        fr = m.causal_frames(c)
        obs = evaluate_v1_setup(f"SYN_L{k}", fr, c, ltf_frame=15)
        inner = Seq([_envelope({"knowledge_requests": [{"op": "search", "query": frag}]}), _envelope(_valid_ai_payload("NO_TRADE"))])
        pv = AIDecisionProvider(transport=KnowledgeLoopTransport(inner, lib, allow_unmetered_rounds=True))
        pv.decide_with_frames(obs, fr, case_key=f"SYN_L{k}:{c}")
        served = json.loads(inner.calls[1]["messages"][-1]["content"].split("\n", 1)[1])[0]["results"]
        prov_n += 1
        prov_ok += any(r.get("unit_id") == g and r["text"] in body for r in served) and pv.audit_log[0]["valid_schema"]
    data = Path.home() / "TradingLab_Data/market_data/AAPL_5m_20261123_20261125.json"
    agent = {}
    if data.exists():
        d = Path(tempfile.mkdtemp()) / "r"
        subprocess.run([sys.executable, str(ROOT / "runtime/agent.py"), "--data", str(data), "--out", str(d), "--advances", "3", "--headless"], capture_output=True, text=True, cwd=str(ROOT))
        cnt = Counter()
        for l in (d / "events.jsonl").read_text().splitlines():
            e = json.loads(l)
            if e["action"] == "KNOWLEDGE_SEARCH":
                for h in e["evidence"]["hits"]:
                    cnt[h["source"]] += 1
        agent = {"hits_by_source_in_default_run": dict(cnt), "lesson_text_hits": cnt.get("aa_lessons_1_5_raw", 0)}
    res["real_run_path"] = {"provider_request_loop": {"trials": prov_n, "gold_lesson_unit_served_exact_and_decision_valid": prov_ok}, "live_agent_default": agent}

    # possible transcription errors: flags only, never corrected
    toks = [(m.group(0), m.start()) for m in re.finditer(r"[؀-ۿA-Za-z0-9]+", body)]
    norm = [K.normalize(t) for t, _ in toks]
    freq = Counter(norm)
    common = [w for w, c in freq.items() if c >= 8 and len(w) >= 4]
    by_len = {}
    for w in common:
        by_len.setdefault(len(w), []).append(w)
    near = []
    for i, w in enumerate(norm):
        if freq[w] == 1 and len(w) >= 4:
            for L in (len(w) - 1, len(w), len(w) + 1):
                for c in by_len.get(L, ()):
                    if edit1(w, c):
                        near.append((i, toks[i][0], c))
                        break
    reps = [(i, toks[i][0]) for i in range(1, len(norm)) if norm[i] == norm[i - 1] and len(norm[i]) >= 3]
    variants = {"فيكي": ["فيكي", "فيقي", "فيكى", "فاكي", "فيجي"], "شوتنج ستار": ["شوتنج", "شوتنق", "شوتينج"], "دوجي": ["دوجي", "دوجى", "دوجه"],
                "ديفرجنس": ["ديفرجنس", "دايفرجنس", "ديفيرجنس", "دايفرجنيس"], "إنجلفنج": ["انجلفنج", "إنجلفنج", "انغلفنغ", "انجلفينج", "انجلفنق"], "بن بار": ["بن بار", "بينبار", "بنبار"]}
    var_counts = {k: {v: len(re.findall(re.escape(K.normalize(v)), K.normalize(body))) for v in vs} for k, vs in variants.items()}
    long_runs = [len(p) for p in body.split("\n") if len(p) > 6000]
    res["possible_transcription_flags"] = {
        "note": "flags only; nothing corrected. Speech repetitions are normal in a spoken lecture and may not be errors.",
        "single_use_words_one_edit_from_a_frequent_word": len(near), "immediate_word_repetitions": len(reps),
        "term_spelling_variant_counts": var_counts, "paragraphs_over_6000_chars_without_breaks": len(long_runs),
        "sentence_punctuation_density_per_1000_chars": round(1000 * len(re.findall(r"[.،؟!]", body)) / max(1, len(body)), 1)}
    private = {"near_misspellings": [{"word": w, "close_to_frequent": c, "context": body[max(0, toks[i][1] - 40):toks[i][1] + 60]} for i, w, c in near[:400]],
               "repetitions": [{"word": w, "context": body[max(0, toks[i][1] - 30):toks[i][1] + 50]} for i, w in reps[:200]]}
    (LIB / "transcription_flags_private.json").write_text(json.dumps(private, ensure_ascii=False, indent=1))
    (ROOT / "registries/lesson_source_comparison.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

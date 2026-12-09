#!/usr/bin/env python3
"""TL-ISSUE-001: acceptance for the linked X (tweet) source. Aggregate output only (registries/tweet_link_acceptance.json)."""
from __future__ import annotations

import glob
import hashlib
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
sys.path[:0] = [str(ROOT), str(ROOT / "runtime"), str(ROOT / "practice"), str(ROOT / "scripts")]
from core import knowledge_library as K  # noqa: E402
from core.knowledge_loop import KnowledgeTools  # noqa: E402

HOME = Path.home()
LIB = HOME / "TradingLab_Data/knowledge_library"


def main():
    lib = K.load_library(LIB)
    tweets = json.loads(Path(glob.glob(str(HOME / "Downloads/twitter-UserTweets-*.json"))[0]).read_text())
    by_id = {str(t["id"]): t for t in tweets}
    units = {u["tweet_id"]: u for u in lib.units.values() if u["kind"] == "verbatim_tweet"}
    res = {"tweets_in_file": len(tweets), "indexed_tweet_units": len(units)}
    # 1 exact text
    res["text_integrity"] = {"checked": len(units), "mismatches_vs_source_json": sum(1 for tid, u in units.items() if by_id[tid]["full_text"] != u["text"])}
    # 2 independent exposure re-check (re-implemented here, not importing the deriver)
    man = json.loads((HOME / "TradingLab_Data/manifests/tweet_exclusions_v1.json").read_text())
    hs, salt = set(man["excluded_tweet_id_hashes"]), man["salt"]
    split = json.loads((HOME / "TradingLab_Data/manifests/TradingLab_X_split_v71.json").read_text())["records"]
    stem_split = {Path(r["filename"]).stem: r["split"] for r in split}
    tid_split = {}
    for r in split:
        for t in r.get("tweet_ids", []):
            tid_split.setdefault(str(t), set()).add(r["split"])
    bad_group = {str(r["group"]) for r in split if r["split"] != "learning"}
    viol = Counter()
    for tid, u in units.items():
        t = by_id[tid]
        if hashlib.sha256(f"{salt}:{tid}".encode()).hexdigest() in hs:
            viol["in_exclusion_manifest"] += 1
        stems = set(re.findall(r"/media/([\w\-]+)", json.dumps(t.get("media") or [])))
        if any(stem_split.get(s, "unknown") != "learning" for s in stems):
            viol["has_image_not_in_learning_split_or_unknown"] += 1
        if tid_split.get(tid, {"learning"}) - {"learning"}:
            viol["tweet_id_in_non_learning_split"] += 1
        if tid in bad_group:
            viol["is_a_non_learning_group_id"] += 1
    res["exposure_recheck_on_indexed_tweets"] = {"violations": dict(viol), "violations_total": sum(viol.values()), "excluded_by_manifest": man["count"]}
    kinds = Counter("with_image_learning_split" if t.get("media") else "text_only" for tid, t in by_id.items() if tid in units)
    res["indexed_composition"] = dict(kinds)
    # 3 reachability
    res["reachability"] = {"fetch_by_id_ok": sum(1 for u in units.values() if lib.fetch(u["id"])[0]["id"] == u["id"])}
    rng = random.Random(7)
    sample = rng.sample(list(units.values()), 600)
    ok1 = ok5 = n = anyok = ambiguous = 0
    ws_ = lambda t: ' '.join(t.split())
    texts = [ws_(u['text']) for u in units.values()]
    for u in sample:
        w = u["text"].split()
        if len(w) < 6:
            continue
        i = rng.randrange(0, len(w) - 5)
        frag = " ".join(w[i:i + 6])
        got = [x for x, _ in lib.search(frag, k=5, authorities=(K.AA_ORIGINAL,), per_group_cap=5)]
        n += 1
        dup = sum(1 for t in texts if frag in t) > 1
        ambiguous += dup
        anyok += any(frag in ws_(lib.units[x]["text"]) for x in got)
        ok1 += bool(got and u["id"] in got[:1])
        ok5 += u["id"] in got
    res["fragment_retrieval_6_words"] = {"trials": n, "recall@1_pct": round(100 * ok1 / n, 1), "recall@5_pct": round(100 * ok5 / n, 1), "fragment_found_in_some_top5_unit_pct": round(100 * anyok / n, 1), "fragments_shared_by_several_tweets_pct": round(100 * ambiguous / n, 1)}
    # 4 coverage
    tot_chars = sum(len(t["full_text"] or "") for t in tweets if not t["retweeted_status"] and len((t["full_text"] or "").strip()) >= 15)
    res["coverage"] = {"original_tweet_chars": tot_chars, "indexed_chars": sum(len(u["text"]) for u in units.values()), "indexed_share_pct": round(100 * sum(len(u["text"]) for u in units.values()) / tot_chars, 1),
                       "tweets_withheld_as_exam_exposed_or_uncertain": man["count"]}
    # 5 real run path
    tools = KnowledgeTools(lib, k=3)
    served = served_ok = 0
    for u in rng.sample(list(units.values()), 80):
        w = u["text"].split()
        if len(w) < 6:
            continue
        frag = " ".join(w[:6])
        out = tools.execute([{"op": "search", "query": frag}])[0]["results"]
        served += 1
        served_ok += any(r.get("unit_id") == u["id"] and r["text"] == by_id[u["tweet_id"]]["full_text"] for r in out)
    res["request_tool_search"] = {"trials": served, "gold_tweet_served_with_exact_text": served_ok}
    data = HOME / "TradingLab_Data/market_data/AAPL_5m_20261123_20261125.json"
    if data.exists():
        d = Path(tempfile.mkdtemp()) / "r"
        subprocess.run([sys.executable, str(ROOT / "runtime/agent.py"), "--data", str(data), "--out", str(d), "--advances", "3", "--headless"], capture_output=True, text=True, cwd=str(ROOT))
        c = Counter()
        for l in (d / "events.jsonl").read_text().splitlines():
            e = json.loads(l)
            if e["action"] == "KNOWLEDGE_SEARCH":
                for h in e["evidence"]["hits"]:
                    c[h["source"]] += 1
        res["live_agent_default_hits_by_source"] = dict(c)
    p = ROOT / "registries/tweet_link_acceptance.json"
    p.write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
